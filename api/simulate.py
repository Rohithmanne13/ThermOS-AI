"""Ward intervention simulator for the website ("Improve this ward").

Given the AMOUNT a user wants to do in one ward — number of trees, m² of roof to coat, hectares of old lake bed to
restore — this module
  1. places the amount on the ward's physically feasible 10 m sites (s23 feasibility masks), best places first
     (highest predicted cooling per rupee for the ward), never more than fits in a 100 m cell;
  2. changes the 100 m feature grids exactly as the planning pipeline does (s23 apply_grid_changes: canopy, imperviousness,
     NDVI/NDBI/SVF via the city's own relationships, albedo, water, and the 300/500 m focal features, so effects spill over);
  3. re-runs the trained day and night XGBoost heat models on every cell within 600 m of the ward (joint, not additive);
  4. reports what changes: ward-average day/night temperature before → after, strongest local cooling, hectares cooled by
     ≥ 0.1 / 0.5 / 1 °C, people living in cooled places (incl. children < 5 and people 65+), people in the city's hottest
     night areas before → after, neighbouring wards that also benefit, cost, indicative CO₂ uptake and A/C electricity saved,
     and the cooling map (100 m cells) for day and night.
Model-based estimates (correlational); see the report for validation (natural experiment r = 0.73).
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
import xgboost as xgb
from pyproj import Transformer

REPO = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("s23", REPO / "scripts" / "s23_scenarios.py")
S23 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S23)

COST = S23.COST
TREE_M2 = COST["trees"]["canopy_m2_per_tree"]            # 30 m² mature crown per tree
TREE_COST = COST["trees"]["cost_per_tree"]               # ₹4,000 per tree incl. guard + 3 years care
ROOF_COST = COST["cool_roofs"]["cost_per_m2"]            # ₹300 / m²
LAKE_COST = COST["lakes"]["cost_per_ha"]                 # ₹50 lakh / ha
ALB_NEW = COST["cool_roofs"]["albedo_new"]
CO2_PER_TREE_KG = 21.0                                   # indicative uptake of a mature urban tree (kg CO₂ / yr)
SSRD_KWH_M2 = 1989.0                                     # ERA5 2024 solar radiation, Bengaluru (kWh / m² / yr)
ROOF_TRANSMISSION, AC_COP = 0.12, 3.0                    # uninsulated RCC roof; air-conditioner COP (as in E14)
MARGIN = 6                                               # cells (600 m) around the ward that are re-predicted


class Simulator:
    def __init__(self, hvi_summary: dict, ward_names: dict, ward_display: dict, ward_opts: pd.DataFrame):
        D = S23.D
        self.df, self.feats, self.models = S23.load()
        self.rel = json.load(open(S23.OD / "delta_relations.json"))
        H, W = S23.H, S23.W
        self.H, self.W = H, W
        self.base = {f: S23.to_grid(self.df, f) for f in self.feats}
        rows, cols = self.df.row.values, self.df.col.values
        p0 = S23.predict_grid(self.models, self.feats, self.base, rows, cols)
        self.p0 = {t: S23.to_grid(self.df.assign(v=v), "v") for t, v in p0.items()}
        self.obs_night = S23.to_grid(self.df, "lst_night")
        self.wid = S23.to_grid(self.df, "wid", 0).astype(int)
        cand = S23.read_stack(S23.OD / "candidates_100m.tif")[0]
        self.tree_cap_m2 = np.nan_to_num(cand[0]) * 0.8 * 1e4            # ≤ 80 % of the cell's feasible open ground
        self.roof_cap_m2 = np.nan_to_num(cand[1])                         # eligible roof m² per cell
        self.lake_cap_m2 = np.nan_to_num(cand[2]) * 1e4                   # restorable old lake bed m² per cell
        with rasterio.open(D("processed", "hvi", "population_100m.tif")) as ds:
            pop, _, u5, o65 = ds.read()
        self.pop = np.nan_to_num(pop); self.u5 = self.pop * np.nan_to_num(u5); self.o65 = self.pop * np.nan_to_num(o65)
        self.hot_thr = float(hvi_summary.get("heat_exposed_threshold_night_c", 23.52))
        self.names, self.display = ward_names, ward_display
        c100 = S23.c100
        self.x0, self.y1 = c100.x0, c100.y1
        self.to_ll = Transformer.from_crs(c100.crs, "EPSG:4326", always_xy=True)
        # priority of each cell within its ward: predicted ward cooling per rupee at the lowest level (from s26b options)
        o = ward_opts.copy()
        o["rc"] = o.unit.str.split(":").str[1]
        o["gain"] = -(COST["night_weight"] * o.dT_night_ward + (1 - COST["night_weight"]) * o.dT_day_ward) / o.cost.clip(lower=1)
        self.prio = {t: o[o.type == t].sort_values("level").drop_duplicates("rc").set_index("rc").gain.to_dict()
                     for t in ["trees", "cool_roofs", "lakes"]}

    # -------------------------------------------------------------- capacity of a ward
    def cells(self, wid: int):
        r, c = np.nonzero(self.wid == wid)
        return r, c

    def capacity(self, wid: int) -> dict:
        r, c = self.cells(wid)
        t = float(self.tree_cap_m2[r, c].sum()); rf = float(self.roof_cap_m2[r, c].sum()); lk = float(self.lake_cap_m2[r, c].sum())
        return dict(max_trees=int(t // TREE_M2), max_roof_m2=int(rf), max_lake_ha=round(lk / 1e4, 2),
                    open_ground_ha=round(float(self.tree_cap_m2[r, c].sum()) / 0.8 / 1e4, 2),
                    roof_total_m2=int(rf), cost_per_tree=TREE_COST, cost_per_roof_m2=ROOF_COST, cost_per_lake_ha=LAKE_COST)

    # -------------------------------------------------------------- allocation of amounts to cells (best first)
    def _fill(self, wid, t, amount_m2, cap):
        r, c = self.cells(wid)
        capv = cap[r, c]; keep = capv > 0
        r, c, capv = r[keep], c[keep], capv[keep]
        pr = self.prio.get(t, {})
        score = np.array([pr.get(f"{a}_{b}", -1e9) for a, b in zip(r, c)])
        order = np.argsort(-score)
        alloc, left = [], float(amount_m2)
        for i in order:
            if left <= 0:
                break
            a = min(capv[i], left); left -= a
            alloc.append((int(r[i]), int(c[i]), float(a)))
        return alloc

    def allocation(self, wid, n_trees=0, roof_m2=0, lake_ha=0):
        return {"trees": self._fill(wid, "trees", n_trees * TREE_M2, self.tree_cap_m2),
                "cool_roofs": self._fill(wid, "cool_roofs", roof_m2, self.roof_cap_m2),
                "lakes": self._fill(wid, "lakes", lake_ha * 1e4, self.lake_cap_m2)}

    # -------------------------------------------------------------- simulate
    def run(self, wid: int, alloc: dict) -> dict:
        H, W = self.H, self.W
        d_can = np.zeros((H, W), "float32"); d_alb = np.zeros((H, W), "float32"); d_wat = np.zeros((H, W), "float32")
        for r, c, a in alloc["trees"]:
            d_can[r, c] += a / 1e4
        alb = np.nan_to_num(self.base["albedo"])
        for r, c, a in alloc["cool_roofs"]:
            d_alb[r, c] += (a / 1e4) * max(ALB_NEW - alb[r, c], 0)
        for r, c, a in alloc["lakes"]:
            d_wat[r, c] += a / 1e4
        trees = sum(a for *_, a in alloc["trees"]) / TREE_M2
        roof = sum(a for *_, a in alloc["cool_roofs"]); lake = sum(a for *_, a in alloc["lakes"]) / 1e4
        cost = trees * TREE_COST + roof * ROOF_COST + lake * LAKE_COST
        wr, wc = self.cells(wid)
        out = dict(amounts=dict(trees=int(round(trees)), canopy_ha=round(trees * TREE_M2 / 1e4, 2), roof_m2=int(round(roof)),
                                lake_ha=round(lake, 2)), cost_lakh=round(cost / 1e5, 1))
        if not (d_can.any() or d_alb.any() or d_wat.any()):
            return {**out, "empty": True}
        g = S23.apply_grid_changes(self.base, d_can, d_alb, d_wat, self.rel)
        r0, r1 = max(wr.min() - MARGIN, 0), min(wr.max() + MARGIN + 1, H)
        c0, c1 = max(wc.min() - MARGIN, 0), min(wc.max() + MARGIN + 1, W)
        win = np.zeros((H, W), bool); win[r0:r1, c0:c1] = True
        win &= np.isfinite(self.p0["lst_day"]) & np.isfinite(g["ndvi"])
        rr, cc = np.nonzero(win)
        pr = S23.predict_grid(self.models, self.feats, g, rr, cc)
        dd = pr["lst_day"] - self.p0["lst_day"][rr, cc]
        dn = pr["lst_night"] - self.p0["lst_night"][rr, cc]
        dd[np.abs(dd) < 0.005] = 0; dn[np.abs(dn) < 0.005] = 0
        inw = self.wid[rr, cc] == wid
        pop, u5, o65 = self.pop[rr, cc], self.u5[rr, cc], self.o65[rr, cc]
        cooled = (dd <= -0.1) | (dn <= -0.1)
        obs_n = self.obs_night[rr, cc]
        hot_before = (obs_n >= self.hot_thr); hot_after = ((obs_n + dn) >= self.hot_thr)
        ha = lambda m: round(float(m.sum()), 1)                       # 100 m cells = 1 ha each
        disp = self.display.get(wid, {})
        # neighbouring wards that also benefit
        nb = []
        wids = self.wid[rr, cc]
        for w in np.unique(wids[(wids > 0) & (wids != wid)]):
            m = wids == w
            md, mn = float(dd[m].mean()), float(dn[m].mean())
            if min(md, mn) <= -0.005:
                nb.append(dict(wid=int(w), ward=self.names.get(int(w), str(w)), dT_day=round(md, 3), dT_night=round(mn, 3),
                               cooled_ha=ha(((dd <= -0.1) | (dn <= -0.1)) & m)))
        nb.sort(key=lambda x: min(x["dT_day"], x["dT_night"]))
        cellsfc = []
        for k in np.nonzero((dd != 0) | (dn != 0))[0]:
            x0 = self.x0 + cc[k] * 100; y1 = self.y1 - rr[k] * 100
            xs, ys = self.to_ll.transform([x0, x0 + 100, x0 + 100, x0, x0], [y1, y1, y1 - 100, y1 - 100, y1])
            cellsfc.append({"type": "Feature", "properties": {"d": round(float(dd[k]), 3), "n": round(float(dn[k]), 3), "in": bool(inw[k])},
                            "geometry": {"type": "Polygon", "coordinates": [[[round(a, 6), round(b, 6)] for a, b in zip(xs, ys)]]}})
        roof_kwh = float(sum((a) * max(ALB_NEW - alb[r, c], 0) for r, c, a in alloc["cool_roofs"])) * SSRD_KWH_M2 * ROOF_TRANSMISSION / AC_COP
        out.update(
            empty=False,
            ward=dict(day_before=disp.get("day"), night_before=disp.get("night"),
                      dT_day=round(float(dd[inw].mean()), 3), dT_night=round(float(dn[inw].mean()), 3)),
            local=dict(max_day=round(float(dd.min()), 2), max_night=round(float(dn.min()), 2)),
            area_ha={"day": {"0.1": ha(dd <= -0.1), "0.5": ha(dd <= -0.5), "1.0": ha(dd <= -1.0)},
                     "night": {"0.1": ha(dn <= -0.1), "0.5": ha(dn <= -0.5), "1.0": ha(dn <= -1.0)},
                     "in_ward": ha(cooled & inw), "outside_ward": ha(cooled & ~inw)},
            people=dict(benefit=int(pop[cooled].sum()), children_u5=int(u5[cooled].sum()), elderly_65=int(o65[cooled].sum()),
                        hot_night_before=int(pop[hot_before & inw].sum()), hot_night_after=int(pop[hot_after & inw].sum())),
            neighbours=nb[:8],
            extras=dict(co2_t_per_yr=round(trees * CO2_PER_TREE_KG / 1000, 1), ac_kwh_per_yr=int(roof_kwh)),
            cells={"type": "FeatureCollection", "features": cellsfc},
            units=[f"{t}:{r}_{c}" for t, v in alloc.items() for r, c, _ in v],
        )
        return out
