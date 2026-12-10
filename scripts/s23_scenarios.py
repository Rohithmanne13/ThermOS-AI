"""P11 / O5 / RQ4b: counterfactual cooling scenarios + budget-constrained optimisation + validation.

Interventions (100 m units unless stated)
  trees      : +10/+20/+30 pp canopy cover, capped by the exact 10 m feasible open grassy ground (see feasibility_masks)
  cool roofs : coat 25/50/100 % of eligible roof area (albedo -> 0.60)
  lakes      : restore 50/100 % of each lake's restorable area (former lake bed now empty land >= 0.25 ha) + 30 m tree belt
Feature deltas use relationships estimated from the city's own data (e.g. NDVI ~ canopy), and focal features
(300/500 m) are updated so each unit also cools its neighbours (spillover). ΔLST = f(X') − f(X) with the day/night
XGBoost models of s21; benefit = Σ pop · HVI · (w_n·cooling_night + (1−w_n)·cooling_day)  [vulnerability-weighted person-K].
Optimisers: ILP (multiple-choice knapsack, HiGHS) · lazy greedy · NSGA-II (pymoo, full model in the loop);
baselines: random, hottest-first, most-vulnerable-first, uniform-per-ward, single-intervention plans.
Validation: area of applicability; bootstrap model ensemble for ΔT CIs; natural experiment 2016/17 -> 2023/25.
Usage: s23_scenarios.py [candidates|benefits|optimise|nsga|natural|all]
"""
import json
import sys
import warnings

import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
import scipy.sparse as sp
import xgboost as xgb
import yaml
from rasterio.features import rasterize
from scipy.ndimage import uniform_filter, distance_transform_edt
from scipy.optimize import milp, LinearConstraint, Bounds

from thermos.config import D, G, REPO, cfg
from thermos.rio import read, read_stack, write
from thermos.stats.drivers import focal_mean, aoa_index

warnings.simplefilter("ignore")
SEED = cfg()["seed"]
TAB = REPO / "reports" / "tables"
OD = D("processed", "optim", "x").parent
DD = D("processed", "drivers", "x").parent
COST = yaml.safe_load(open(REPO / "configs" / "costs.yaml"))
c10, c100 = G("city10"), G("city100")
H, W = c100.shape


def load():
    df = pd.read_parquet(DD / "table_city100.parquet")
    feats = json.load(open(DD / "features.json"))
    models = {}
    for t in ["lst_day", "lst_night"]:
        m = xgb.XGBRegressor(); m.load_model(DD / f"xgb_{t}.json"); models[t] = m
    return df, feats, models


def to_grid(df, col, fill=np.nan):
    a = np.full((H, W), fill, "float32"); a[df.row.values, df.col.values] = df[col].values
    return a


# ------------------------------------------------------------------ candidates
def feasibility_masks(lu, bldg_frac, canopy):
    """Exact 10 m feasibility (bit 1 = tree planting, 2 = cool roof, 4 = lake restoration), from real data:
    buildings = Google Open Buildings 2.5D 2023 (5 m presence >= 0.5 in any sub-pixel) or building fraction >= 0.25;
    roads = OSM drive network + footpaths/lake bunds + rail/metro lines, rasterised (all touched) and widened by one pixel on each side;
    no-go areas = OSM airfields/runways/aprons, stadiums, tracks, sports centres, platforms, sports pitches, playgrounds,
    golf courses, military, railway land and quarries; water = mapped water or JRC occurrence >= 25 %.
    Trees: LULC low vegetation only (bare includes paving), not on OSM farmland or construction sites, outside lake footprints (incl. reed beds, islands) and old lake beds.
    Lakes: old lake bed (JRC max extent) that is now open land, outside buildings/roads/islands, within 30 m of a lake >= 2 ha."""
    from scipy.ndimage import binary_dilation, label
    from rasterio.windows import Window
    osm = D("processed", "osm", "osm.gpkg")
    with rasterio.open(D("processed", "static", "ob2023_region5.tif")) as ds:     # region5 is offset by exactly 2000 px
        pres = ds.read(1, window=Window(2000, 2000, c10.width * 2, c10.height * 2))
    pres = np.nan_to_num(pres) >= 0.5
    bld = pres.reshape(c10.height, 2, c10.width, 2).any(axis=(1, 3)) | (np.nan_to_num(bldg_frac) >= 0.25)
    del pres
    rd = gpd.read_file(osm, layer="roads_drive")
    major = rd.highway.str.contains("motorway|trunk|primary|secondary")
    ng = gpd.read_file(osm, layer="no_go").to_crs(c10.crs)
    rails = ng[ng.geom_type.str.contains("Line")].geometry
    burn = lambda geoms: rasterize(((g, 1) for g in geoms), out_shape=c10.shape, transform=c10.transform, fill=0,
                                   all_touched=True, dtype="uint8").astype(bool)
    # every pixel a street passes through (10 m covers a 6–12 m street); major roads and rail widened by one pixel each side
    foot = gpd.read_file(osm, layer="footpaths", columns=["geometry"]).geometry          # footways, paths, lake bunds, steps
    road = burn(list(rd[~major].geometry) + list(foot)) | binary_dilation(burn(list(rd[major].geometry) + list(rails)), iterations=1)
    del rd
    parks = gpd.read_file(osm, layer="parks").to_crs(c10.crs)
    lu_osm = gpd.read_file(osm, layer="landuse").to_crs(c10.crs)
    polys = list(ng[ng.geom_type.str.contains("Polygon")].geometry)
    polys += list(parks[parks.leisure.isin(["pitch", "playground", "golf_course"])].geometry)
    polys += list(lu_osm[lu_osm.landuse.isin(["military", "railway", "quarry"])].geometry)
    nogo = rasterize(((g, 1) for g in polys if g is not None and not g.is_empty), out_shape=c10.shape, transform=c10.transform,
                     fill=0, dtype="uint8").astype(bool)
    jrc = read_stack(D("processed", "static", "jrc_gsw_city10.tif"))[0]
    water = (lu == 5) | (np.nan_to_num(jrc[0]) >= 25)
    # whole lake footprints incl. marsh/reed beds and islands (polygon exteriors, holes filled) — never planted
    from shapely.geometry import Polygon, MultiPolygon
    wp = gpd.read_file(osm, layer="water").to_crs(c10.crs)
    fill = lambda g: Polygon(g.exterior) if g.geom_type == "Polygon" else MultiPolygon([Polygon(q.exterior) for q in g.geoms]) if g.geom_type == "MultiPolygon" else g
    lakebed = rasterize(((fill(g), 1) for g in wp.geometry if g is not None and g.geom_type in ("Polygon", "MultiPolygon")),
                        out_shape=c10.shape, transform=c10.transform, fill=0, dtype="uint8").astype(bool)
    ext = np.nan_to_num(jrc[1]) > 0                          # JRC maximum water extent 1984–2021 (old lake beds)
    # trees only on vegetated open ground (LULC low vegetation): "bare" also contains paved plazas and car parks
    farm = rasterize(((g, 1) for g in lu_osm[lu_osm.landuse.isin(["farmland", "construction"])].geometry if g is not None),
                     out_shape=c10.shape, transform=c10.transform, fill=0, dtype="uint8").astype(bool)   # crops / active building sites
    tree = (lu == 3) & (np.nan_to_num(canopy) < 0.4) & ~bld & ~road & ~nogo & ~water & ~lakebed & ~ext & ~farm
    lab, n = label(tree)                                       # drop specks: at least 3 connected pixels (300 m²)
    size = np.bincount(lab.ravel()); tree &= size[lab] >= 3
    roof = bld & (np.nan_to_num(bldg_frac) >= 0.3)
    islands = lakebed & ~rasterize(((g, 1) for g in wp.geometry if g is not None and g.geom_type in ("Polygon", "MultiPolygon")),
                                   out_shape=c10.shape, transform=c10.transform, fill=0, dtype="uint8").astype(bool)
    lake_ok = ext & ~water & ~lakebed & ~bld & ~road & ~nogo & ~islands & np.isin(lu, [3, 4])   # only land lost from the lake
    lab, n = label(lake_ok); size = np.bincount(lab.ravel()); lake_ok &= size[lab] >= 25   # real parcels >= 0.25 ha, no slivers (in-city candidates fell on unmapped lake walkways)
    return tree, roof, lake_ok, dict(building_km2=bld.sum() / 1e4, road_km2=road.sum() / 1e4, nogo_km2=nogo.sum() / 1e4)


def candidates():
    lu = read(D("processed", "lulc", "lulc_best_city10.tif"))
    with rasterio.open(D("processed", "features", "static_city10.tif")) as ds:     # only the 2 bands needed (RAM)
        _n = list(ds.descriptions)
        S = {k: ds.read(_n.index(k) + 1) for k in ["bldg_frac", "canopy_cover"]}
    plant, roof, restorable, info = feasibility_masks(lu, S["bldg_frac"], S["canopy_cover"])
    agg = lambda a: a.reshape(H, 10, W, 10).mean(axis=(1, 3))
    plant_frac = agg(plant.astype("float32"))
    roof_m2 = agg((roof * np.nan_to_num(S["bldg_frac"])).astype("float32")) * 1e4 * COST["cool_roofs"]["eligible_share_of_roof"]
    water_poly = gpd.read_file(D("processed", "osm", "osm.gpkg"), layer="water")
    water_poly = water_poly[water_poly.area >= 2e4].reset_index(drop=True)   # lakes >= 2 ha
    lake_id = rasterize(((g, i + 1) for i, g in enumerate(water_poly.buffer(30).geometry)), out_shape=c10.shape, transform=c10.transform, fill=0).astype("int32")
    restorable &= lake_id > 0
    lk = pd.DataFrame(dict(lake=lake_id[restorable]))
    lakes = lk.groupby("lake").size().rename("restorable_px").reset_index()
    lakes["restorable_ha"] = lakes.restorable_px * 100 / 1e4
    lakes = lakes[lakes.restorable_ha >= 0.5].reset_index(drop=True)
    lakes["name"] = water_poly.name.reindex(lakes.lake - 1).values
    restorable &= np.isin(lake_id, lakes.lake.values)
    write(OD / "candidates_100m.tif", np.stack([plant_frac, roof_m2, agg(restorable.astype("float32"))]), c100,
          band_names=["plantable_frac", "eligible_roof_m2", "restorable_water_frac"])
    write(OD / "lake_restorable_10m.tif", np.where(restorable, lake_id, 0).astype("int32"), c10, nodata=0, dtype="int32")
    feas = (plant * 1 + roof * 2 + restorable * 4).astype("uint8")
    write(OD / "feasible_10m.tif", feas, c10, nodata=0, dtype="uint8", band_names=["bit1_tree_bit2_roof_bit4_lake"])
    lakes.to_csv(OD / "lakes.csv", index=False)
    json.dump(dict(plantable_km2=float(plant.sum() / 1e4), roof_km2=float(roof.sum() / 1e4), lake_restorable_ha=float(restorable.sum() / 100),
                   restorable_lakes=int(len(lakes)), **{k: float(v) for k, v in info.items()}),
              open(REPO / "reports" / "tables" / "plan_feasibility.json", "w"), indent=2)
    print("plantable km2", round(plant.sum() / 1e4, 2), "roof km2", round(roof.sum() / 1e4, 2), "eligible roof km2", round(roof_m2.sum() / 1e6, 2),
          "restorable lakes", len(lakes), "ha", round(restorable.sum() / 100, 1), info, flush=True)


# ------------------------------------------------------------------ feature-delta model
def delta_relations(df):
    """Empirical partial relationships used to translate an intervention into feature changes."""
    from sklearn.linear_model import LinearRegression
    rel = {}
    for tgt, cols in [("ndvi", ["canopy_cover", "imperv", "water_frac"]), ("ndbi", ["canopy_cover", "imperv", "water_frac"]),
                      ("mndwi", ["water_frac", "canopy_cover", "imperv"]), ("svf", ["canopy_cover", "bldg_h_mean", "bldg_frac"])]:
        if tgt in df and all(c in df for c in cols):
            d = df[cols + [tgt]].dropna()
            m = LinearRegression().fit(d[cols], d[tgt])
            rel[tgt] = dict(zip(cols, m.coef_))
    json.dump(rel, open(OD / "delta_relations.json", "w"), indent=2, default=float)
    return rel


def apply_grid_changes(base: dict, d_can: np.ndarray, d_alb: np.ndarray, d_wat: np.ndarray, rel: dict) -> dict:
    """Return modified full grids (dict of 2-D arrays) for simultaneous changes on the whole grid."""
    g = {k: v.copy() for k, v in base.items()}
    g["canopy_cover"] = np.clip(g["canopy_cover"] + d_can, 0, 1)
    g["canopy_h_tree"] = np.where(d_can > 0.02, np.maximum(g["canopy_h_tree"], 8.0), g["canopy_h_tree"])
    g["water_frac"] = np.clip(g["water_frac"] + d_wat, 0, 1)
    g["imperv"] = np.clip(g["imperv"] - 0.5 * d_can - d_wat, 0, 1)
    for idx in ["ndvi", "ndbi", "mndwi", "svf"]:
        if idx in rel and idx in g:
            r = rel[idx]
            g[idx] = g[idx] + r.get("canopy_cover", 0) * d_can + r.get("water_frac", 0) * d_wat + r.get("imperv", 0) * (-0.5 * d_can - d_wat)
    g["albedo"] = g["albedo"] + d_alb
    g["canopy_cover_300m"] = focal_mean(g["canopy_cover"], 3)
    g["canopy_cover_500m"] = focal_mean(g["canopy_cover"], 5)
    g["water_frac_500m"] = focal_mean(g["water_frac"], 5)
    if d_wat.max() > 0:
        wm = g["water_frac"] > 0.3
        g["dist_water_m"] = np.minimum(g["dist_water_m"], (distance_transform_edt(~wm) * 100).astype("float32"))
    return g


def predict_grid(models, feats, grids, rows, cols):
    X = pd.DataFrame({f: grids[f][rows, cols] for f in feats})
    return {t: m.predict(X) for t, m in models.items()}


# ------------------------------------------------------------------ marginal benefits per unit (with spillover)
def benefits():
    df, feats, models = load()
    rel = delta_relations(df)
    cand, cn = read_stack(OD / "candidates_100m.tif")
    plant, roof_m2, rest = cand
    hvi = gpd.read_file(D("processed", "hvi", "hvi_wards.gpkg"))[["wid", "hvi", "hvi_class"]]
    pop100 = read(D("processed", "hvi", "population_100m.tif"), 1)
    wid = to_grid(df, "wid", 0).astype(int)
    hmap = dict(zip(hvi.wid, hvi.hvi))
    hv = np.vectorize(lambda w: hmap.get(w, 0.0))(wid).astype("float32")
    weight = pop100 * hv
    base = {f: to_grid(df, f) for f in feats}
    rows, cols = df.row.values, df.col.values
    p0 = predict_grid(models, feats, base, rows, cols)
    wn = COST["night_weight"]
    out = []
    # tree and roof units: each 100 m cell; marginal effect evaluated on its 5x5 neighbourhood
    K = 2
    offs = [(dr, dc) for dr in range(-K, K + 1) for dc in range(-K, K + 1)]
    for itype, levels in [("trees", [0.10, 0.20, 0.30]), ("cool_roofs", [0.25, 0.50, 1.00])]:
        for lev in levels:
            if itype == "trees":
                amt = np.minimum(lev, plant * 0.8)                     # canopy-cover increase (fraction of cell)
                d_can, d_alb = amt, np.zeros_like(amt)
                cost = amt * 1e4 * COST["trees"]["cost_per_m2_canopy"]
            else:
                area = roof_m2 * lev
                d_alb = (area / 1e4) * np.clip(COST["cool_roofs"]["albedo_new"] - base["albedo"], 0, None)
                d_can = np.zeros_like(d_alb)
                cost = area * COST["cool_roofs"]["cost_per_m2"]
            ok = (cost[rows, cols] > 1e5) & np.isfinite(base["albedo"][rows, cols])
            ur, uc = rows[ok], cols[ok]
            # build neighbourhood rows: unit u modifies its own cell (direct) and focal features of neighbours
            recs_r, recs_c, recs_u = [], [], []
            for dr, dc in offs:
                rr, cc = ur + dr, uc + dc
                m = (rr >= 0) & (rr < H) & (cc >= 0) & (cc < W)
                recs_r.append(rr[m]); recs_c.append(cc[m]); recs_u.append(np.arange(len(ur))[m])   # U = index among candidate units
            R, Cc, U = np.concatenate(recs_r), np.concatenate(recs_c), np.concatenate(recs_u)
            valid = np.isfinite(base["ndvi"][R, Cc])
            R, Cc, U = R[valid], Cc[valid], U[valid]
            X = pd.DataFrame({f: base[f][R, Cc] for f in feats})
            same = (R == ur[U]) & (Cc == uc[U])
            dc_u, da_u = d_can[ur[U], uc[U]], d_alb[ur[U], uc[U]]
            dist = np.maximum(np.abs(R - ur[U]), np.abs(Cc - uc[U]))
            X.loc[same, "canopy_cover"] = np.clip(X.loc[same, "canopy_cover"] + dc_u[same], 0, 1)
            if "canopy_h_tree" in X:
                X.loc[same & (dc_u > 0.02), "canopy_h_tree"] = np.maximum(X.loc[same & (dc_u > 0.02), "canopy_h_tree"], 8.0)
            for idx in ["ndvi", "ndbi", "svf"]:
                if idx in rel and idx in X:
                    X.loc[same, idx] += rel[idx].get("canopy_cover", 0) * dc_u[same] - 0.5 * rel[idx].get("imperv", 0) * dc_u[same]
            if "imperv" in X:
                X.loc[same, "imperv"] = np.clip(X.loc[same, "imperv"] - 0.5 * dc_u[same], 0, 1)
            X.loc[same, "albedo"] += da_u[same]
            if "canopy_cover_300m" in X:
                X.loc[dist <= 1, "canopy_cover_300m"] += dc_u[dist <= 1] / 9
            if "canopy_cover_500m" in X:
                X.loc[dist <= 2, "canopy_cover_500m"] += dc_u[dist <= 2] / 25
            idx_cell = {(r, c): i for i, (r, c) in enumerate(zip(rows, cols))}
            ci = np.array([idx_cell.get((r, c), -1) for r, c in zip(R, Cc)])
            good = ci >= 0
            res = {}
            for t, m in models.items():
                pred = m.predict(X[good])
                res[t] = pred - p0[t][ci[good]]
            dT_day = np.bincount(U[good], weights=res["lst_day"], minlength=ok.sum())
            dT_nig = np.bincount(U[good], weights=res["lst_night"], minlength=ok.sum())
            wgt_cells = weight[R[good], Cc[good]]
            ben = np.bincount(U[good], weights=-(wn * res["lst_night"] + (1 - wn) * res["lst_day"]) * wgt_cells, minlength=ok.sum())
            uu = np.nonzero(ok)[0]
            out.append(pd.DataFrame(dict(unit=[f"{itype}:{r}_{c}" for r, c in zip(rows[uu], cols[uu])], type=itype, level=lev,
                                         row=rows[uu], col=cols[uu], wid=wid[rows[uu], cols[uu]], cost=cost[rows[uu], cols[uu]],
                                         dT_day_sum=dT_day, dT_night_sum=dT_nig, benefit=ben,
                                         d_canopy=d_can[rows[uu], cols[uu]], d_albedo=d_alb[rows[uu], cols[uu]])))
            print(itype, lev, "units", ok.sum(), "mean ΔT_day (own+spill, K·cells)", round(float(np.mean(dT_day)), 4), flush=True)
    # lakes: whole-lake units, joint evaluation on the full grid
    lakes = pd.read_csv(OD / "lakes.csv")
    lk10 = read(OD / "lake_restorable_10m.tif")
    for lev in [0.5, 1.0]:
        for r in lakes.itertuples():
            m10 = (lk10 == r.lake)
            wfrac = m10.reshape(H, 10, W, 10).mean(axis=(1, 3)) * lev
            ring = (uniform_filter((wfrac > 0).astype(float), 3) > 0) & (wfrac == 0)
            d_can = np.where(ring, 0.15, 0.0).astype("float32")
            g = apply_grid_changes(base, d_can, np.zeros_like(d_can), wfrac.astype("float32"), rel)
            sel = (uniform_filter((wfrac > 0).astype(float), 11) > 0)[rows, cols]
            pr = predict_grid(models, feats, {f: g[f] for f in feats}, rows[sel], cols[sel])
            dd, dn = pr["lst_day"] - p0["lst_day"][sel], pr["lst_night"] - p0["lst_night"][sel]
            ben = float(np.sum(-(wn * dn + (1 - wn) * dd) * weight[rows[sel], cols[sel]]))
            cost = r.restorable_ha * lev * COST["lakes"]["cost_per_ha"] + d_can.sum() * 1e4 * COST["trees"]["cost_per_m2_canopy"]
            rc = np.argwhere(wfrac > 0).mean(0).astype(int) if (wfrac > 0).any() else (0, 0)
            out.append(pd.DataFrame([dict(unit=f"lake:{r.lake}", type="lakes", level=lev, row=rc[0], col=rc[1], wid=wid[rc[0], rc[1]],
                                          cost=cost, dT_day_sum=float(dd.sum()), dT_night_sum=float(dn.sum()), benefit=ben,
                                          d_canopy=0.0, d_albedo=0.0)]))
    B = pd.concat(out, ignore_index=True)
    B["bcr"] = B.benefit / B.cost.clip(lower=1)
    B.to_parquet(OD / "benefits.parquet")
    print(B.groupby(["type", "level"]).agg(n=("unit", "size"), cost_cr=("cost", lambda x: x.sum() / 1e7),
                                            benefit=("benefit", "sum"), mean_bcr=("bcr", "mean")).round(4))


# ------------------------------------------------------------------ joint evaluation of a plan
def plan_grids(plan: pd.DataFrame, base, rel):
    d_can = np.zeros((H, W), "float32"); d_alb = np.zeros((H, W), "float32"); d_wat = np.zeros((H, W), "float32")
    t = plan[plan.type == "trees"]; d_can[t.row.values, t.col.values] += t.d_canopy.values
    r = plan[plan.type == "cool_roofs"]; d_alb[r.row.values, r.col.values] += r.d_albedo.values
    lk = plan[plan.type == "lakes"]
    if len(lk):
        lk10 = read(OD / "lake_restorable_10m.tif")
        for u in lk.itertuples():
            lid = int(u.unit.split(":")[1])
            wf = (lk10 == lid).reshape(H, 10, W, 10).mean(axis=(1, 3)) * u.level
            ring = (uniform_filter((wf > 0).astype(float), 3) > 0) & (wf == 0)
            d_wat += wf.astype("float32"); d_can += np.where(ring, 0.15, 0).astype("float32")
    return apply_grid_changes(base, np.minimum(d_can, 1), d_alb, np.minimum(d_wat, 1), rel)


def evaluate_plan(plan, df, feats, models, base, rel, p0, weight, hv_by_wid, top_wids):
    g = plan_grids(plan, base, rel)
    rows, cols = df.row.values, df.col.values
    pr = predict_grid(models, feats, g, rows, cols)
    dd, dn = pr["lst_day"] - p0["lst_day"], pr["lst_night"] - p0["lst_night"]
    wn = COST["night_weight"]
    w = weight[rows, cols]
    ben = float(np.sum(-(wn * dn + (1 - wn) * dd) * w))
    pop = w / np.maximum(hv_by_wid[df.wid.values], 1e-9)
    tq = np.isin(df.wid.values, top_wids)
    return dict(cost_cr=plan.cost.sum() / 1e7, benefit=ben, mean_dT_day=float(dd.mean()), mean_dT_night=float(dn.mean()),
                min_dT_day=float(dd.min()), pop_weighted_dT_night=float(np.sum(dn * pop) / np.sum(pop)),
                dT_night_top_quintile=float(dn[tq].mean()), dT_day_top_quintile=float(dd[tq].mean()),
                spend_share_top_quintile=float(plan[plan.wid.isin(top_wids)].cost.sum() / max(plan.cost.sum(), 1))), dd, dn


def solve_ilp(B: pd.DataFrame, budget, equity_share, top_wids, time_limit=120):
    B = B[B.benefit > 0].reset_index(drop=True)
    # keep the best ratios to bound problem size
    B = B.sort_values("bcr", ascending=False).groupby("type").head(15000).reset_index(drop=True)
    n = len(B)
    units, idx = np.unique(B.unit.values, return_inverse=True)
    A_b = sp.csr_matrix(B.cost.values[None, :])
    A_one = sp.csr_matrix((np.ones(n), (idx, np.arange(n))), shape=(len(units), n))
    cons = [LinearConstraint(A_b, 0, budget), LinearConstraint(A_one, 0, 1)]
    if equity_share > 0:
        A_e = sp.csr_matrix((B.cost.values * B.wid.isin(top_wids).values)[None, :])
        cons.append(LinearConstraint(A_e, equity_share * budget * 0.98, np.inf))
    res = milp(-B.benefit.values, constraints=cons, integrality=np.ones(n), bounds=Bounds(0, 1),
               options=dict(time_limit=time_limit, mip_rel_gap=1e-3))
    x = (res.x > 0.5) if res.x is not None else np.zeros(n, bool)
    return B[x].copy(), res


def greedy(B, budget):
    B = B[B.benefit > 0].sort_values("bcr", ascending=False)
    chosen, spent, used = [], 0.0, set()
    for r in B.itertuples():
        if r.unit in used or spent + r.cost > budget:
            continue
        chosen.append(r.Index); used.add(r.unit); spent += r.cost
    return B.loc[chosen].copy()


def optimise():
    df, feats, models = load()
    rel = json.load(open(OD / "delta_relations.json"))
    B = pd.read_parquet(OD / "benefits.parquet")
    hvi = gpd.read_file(D("processed", "hvi", "hvi_wards.gpkg"))
    top_wids = hvi[hvi.hvi_class == "Very high"].wid.values
    base = {f: to_grid(df, f) for f in feats}
    rows, cols = df.row.values, df.col.values
    p0 = predict_grid(models, feats, base, rows, cols)
    pop100 = read(D("processed", "hvi", "population_100m.tif"), 1)
    hmap = np.zeros(hvi.wid.max() + 1); hmap[hvi.wid.values] = hvi.hvi.values
    wid = to_grid(df, "wid", 0).astype(int)
    weight = pop100 * hmap[wid]
    budget = COST["default_budget_crore"] * 1e7
    rng = np.random.default_rng(SEED)
    plans = {}
    plans["ILP (equity 40%)"], res = solve_ilp(B, budget, COST["equity_share_top_quintile"], top_wids)
    plans["ILP (no equity)"], _ = solve_ilp(B, budget, 0, top_wids)
    plans["Greedy benefit/cost"] = greedy(B, budget)
    best_lvl = B.sort_values("benefit", ascending=False).drop_duplicates("unit")
    plans["Random"] = greedy(best_lvl.sample(frac=1, random_state=SEED).assign(bcr=lambda d: rng.random(len(d))), budget)
    hot = df.set_index(["row", "col"]).lst_day
    bl = best_lvl.assign(heat=[hot.get((r, c), np.nan) for r, c in zip(best_lvl.row, best_lvl.col)])
    plans["Hottest-first"] = greedy(bl.assign(bcr=bl.heat.fillna(-99)), budget)
    plans["Most-vulnerable-first"] = greedy(bl.assign(bcr=hmap[bl.wid.values]), budget)
    per_w = budget / max(1, bl.wid.nunique())
    plans["Uniform per ward"] = pd.concat([greedy(d, per_w) for _, d in bl.groupby("wid")])
    for t in ["trees", "cool_roofs", "lakes"]:
        sub = B[B.type == t]
        if len(sub):
            plans[f"{t.replace('_', ' ').title()} only (ILP)"], _ = solve_ilp(sub, budget, 0, top_wids)
    rows_out = []
    for name, pl in plans.items():
        ev, dd, dn = evaluate_plan(pl, df, feats, models, base, rel, p0, weight, hmap, top_wids)
        add = float(pl.benefit.sum())
        ev.update(plan=name, n_units=len(pl), additive_benefit=add, additivity_gap=(ev["benefit"] - add) / max(abs(add), 1e-9),
                  trees_canopy_ha=float((pl[pl.type == "trees"].d_canopy * 1).sum()),
                  roof_km2=float(pl[pl.type == "cool_roofs"].cost.sum() / COST["cool_roofs"]["cost_per_m2"] / 1e6),
                  lakes=int((pl.type == "lakes").sum()))
        rows_out.append(ev)
        if name == "ILP (equity 40%)":
            write(OD / "plan_dT_day_100m.tif", to_grid(df.assign(v=dd), "v"), c100)
            write(OD / "plan_dT_night_100m.tif", to_grid(df.assign(v=dn), "v"), c100)
            pl.to_parquet(OD / "plan_main.parquet")
            g = gpd.GeoDataFrame(pl, geometry=gpd.points_from_xy(c100.x0 + (pl.col + 0.5) * 100, c100.y1 - (pl.row + 0.5) * 100), crs=c100.crs)
            g.to_file(OD / "plan_main.gpkg", driver="GPKG")
            g.to_file(REPO / "outputs" / "vectors" / "cooling_plan_main.gpkg", driver="GPKG")
            wtab = pd.DataFrame(dict(wid=df.wid, dT_day=dd, dT_night=dn)).groupby("wid").mean()
            spend = pl.groupby("wid").cost.sum() / 1e5
            wtab = hvi[["wid", "ward_name", "Corporation", "hvi", "hvi_class"]].merge(wtab, on="wid").merge(spend.rename("spend_lakh"), on="wid", how="left")
            wtab.to_csv(TAB / "plan_ward_summary.csv", index=False)
        print(name, {k: round(v, 4) if isinstance(v, float) else v for k, v in ev.items() if k in ("benefit", "mean_dT_day", "mean_dT_night", "dT_night_top_quintile", "spend_share_top_quintile")}, flush=True)
    pd.DataFrame(rows_out).to_csv(TAB / "plan_strategy_comparison.csv", index=False)
    # budget curve (ILP with equity) + cost sensitivity ±50 %
    curve = []
    for bc in COST["budgets_crore"]:
        pl, _ = solve_ilp(B, bc * 1e7, COST["equity_share_top_quintile"], top_wids, time_limit=60)
        ev, _, _ = evaluate_plan(pl, df, feats, models, base, rel, p0, weight, hmap, top_wids)
        curve.append(dict(budget_crore=bc, **ev))
    for f in [0.5, 1.5]:
        Bs = B.copy()
        Bs.loc[Bs.type == "cool_roofs", "cost"] *= f
        Bs["bcr"] = Bs.benefit / Bs.cost
        pl, _ = solve_ilp(Bs, budget, COST["equity_share_top_quintile"], top_wids, time_limit=60)
        ev, _, _ = evaluate_plan(pl, df, feats, models, base, rel, p0, weight, hmap, top_wids)
        curve.append(dict(budget_crore=COST["default_budget_crore"], scenario=f"cool-roof cost x{f}", **ev,
                          share_roofs=float(pl[pl.type == "cool_roofs"].cost.sum() / pl.cost.sum())))
    pd.DataFrame(curve).to_csv(TAB / "plan_budget_curve.csv", index=False)
    # equity: Gini of per-capita night cooling across wards for the main plan
    w = pd.read_csv(TAB / "plan_ward_summary.csv")
    x = np.sort(-w.dT_night.fillna(0).values)
    gini = 1 - 2 * np.sum(np.cumsum(x) / x.sum()) / len(x) + 1 / len(x) if x.sum() > 0 else np.nan
    # AOA of the modified feature vectors (main plan)
    pl = plans["ILP (equity 40%)"]
    g = plan_grids(pl, base, rel)
    Xn = pd.DataFrame({f: g[f][rows, cols] for f in feats}).values
    imp = models["lst_day"].feature_importances_
    from thermos.stats.drivers import spatial_folds
    _, grp = spatial_folds(df.x.values, df.y.values, 2000, 5, SEED)
    di, thr = aoa_index(df[feats].values, Xn, imp / imp.sum(), grp)
    changed = np.abs(Xn - df[feats].values).sum(1) > 1e-6
    json.dump(dict(gini_night_cooling=gini, aoa_threshold=float(thr), share_changed_cells_outside_aoa=float((di[changed] > thr).mean()),
                   n_changed_cells=int(changed.sum())), open(TAB / "plan_equity_aoa.json", "w"), indent=2, default=float)
    print("Gini", gini, "outside AOA", float((di[changed] > thr).mean()))


def nsga():
    """NSGA-II on the top candidate units (full model in the loop): maximise day and night vulnerability-weighted cooling
    under the budget -> Pareto front."""
    from pymoo.core.problem import ElementwiseProblem
    from pymoo.algorithms.moo.nsga2 import NSGA2
    from pymoo.operators.sampling.rnd import BinaryRandomSampling
    from pymoo.operators.crossover.pntx import TwoPointCrossover
    from pymoo.operators.mutation.bitflip import BitflipMutation
    from pymoo.optimize import minimize
    df, feats, models = load()
    rel = json.load(open(OD / "delta_relations.json"))
    B = pd.read_parquet(OD / "benefits.parquet")
    cand = B[B.benefit > 0].sort_values("bcr", ascending=False).drop_duplicates("unit").head(1500).reset_index(drop=True)
    hvi = gpd.read_file(D("processed", "hvi", "hvi_wards.gpkg"))
    hmap = np.zeros(hvi.wid.max() + 1); hmap[hvi.wid.values] = hvi.hvi.values
    base = {f: to_grid(df, f) for f in feats}
    rows, cols = df.row.values, df.col.values
    p0 = predict_grid(models, feats, base, rows, cols)
    pop100 = read(D("processed", "hvi", "population_100m.tif"), 1)
    wvec = (pop100 * hmap[to_grid(df, "wid", 0).astype(int)])[rows, cols]
    budget = COST["default_budget_crore"] * 1e7

    class P(ElementwiseProblem):
        def __init__(self):
            super().__init__(n_var=len(cand), n_obj=2, n_ieq_constr=1, xl=0, xu=1, vtype=bool)

        def _evaluate(self, x, out, *a, **k):
            pl = cand[x.astype(bool)]
            g = plan_grids(pl, base, rel)
            pr = predict_grid(models, feats, g, rows, cols)
            out["F"] = [float(np.sum((pr["lst_day"] - p0["lst_day"]) * wvec)), float(np.sum((pr["lst_night"] - p0["lst_night"]) * wvec))]
            out["G"] = [pl.cost.sum() - budget]

    init = np.zeros((40, len(cand)), bool)
    rng = np.random.default_rng(SEED)
    for i in range(40):
        perm = rng.permutation(len(cand)); spent = 0
        for j in perm:
            if spent + cand.cost[j] <= budget * rng.uniform(0.6, 1.0):
                init[i, j] = True; spent += cand.cost[j]
    algo = NSGA2(pop_size=40, sampling=init, crossover=TwoPointCrossover(), mutation=BitflipMutation(prob=1 / len(cand) * 5),
                 eliminate_duplicates=True)
    res = minimize(P(), algo, ("n_gen", 60), seed=SEED, verbose=False)
    F = pd.DataFrame(-res.F, columns=["vw_cooling_day", "vw_cooling_night"])
    F["cost_cr"] = [cand[x.astype(bool)].cost.sum() / 1e7 for x in res.X]
    F.to_csv(TAB / "plan_nsga2_pareto.csv", index=False)
    print(F.round(2).to_string())


# ------------------------------------------------------------------ natural experiment
def natural():
    """Epoch-consistent model (features available for both 2016/17 and 2023/25) trained on 2023/25, applied to
    2016/17 features; predicted ΔLST compared with observed ΔLST (anomaly composites) where land changed."""
    from sklearn.ensemble import HistGradientBoostingRegressor
    c100w = (slice(100, 490), slice(100, 510))
    s23, n23 = read_stack(D("processed", "features", "static_city100.tif"))
    s16, n16 = read_stack(D("processed", "features", "static_2016_city100.tif"))
    p24, pn = read_stack(D("processed", "features", "spec_pm2024_city100.tif"))
    p17, _ = read_stack(D("processed", "features", "spec_pm2017_city100.tif"))
    es = {y: read(D("processed", "static", f"esri_lulc{y}_city10.tif")) for y in (2017, 2023)}
    frac = lambda a, c: (a == c).reshape(H, 10, W, 10).mean(axis=(1, 3))
    def epoch(s, n, p, e):
        return dict(ndvi=p[pn.index("ndvi")], ndbi=p[pn.index("ndbi")], mndwi=p[pn.index("mndwi")], albedo=p[pn.index("albedo")],
                    bldg_frac=s[n.index("bldg_frac")], bldg_h_mean=s[n.index("bldg_h_mean")], bldg_vol=s[n.index("bldg_vol")],
                    built=frac(e, 7), trees=frac(e, 2), water=frac(e, 1), elev=s23[n23.index("elev")])
    A, Bp = epoch(s23, n23, p24, es[2023]), epoch(s16, n16, p17, es[2017])
    lst_new = read(D("processed", "lst", "comp_pm_2023_2025_lst_sc_region100.tif"), 2)[c100w]
    lst_old = read(D("processed", "lst", "comp_pm_2016_2017_lst_sc_region100.tif"), 2)[c100w]
    cols = list(A)
    city = rasterize(gpd.read_file(D("processed", "aoi.gpkg"), layer="city").geometry, out_shape=c100.shape, transform=c100.transform, fill=0, default_value=1).astype(bool)
    XA = np.stack([A[c] for c in cols], -1)[city]; XB = np.stack([Bp[c] for c in cols], -1)[city]
    y = lst_new[city]
    ok = np.isfinite(XA).all(1) & np.isfinite(XB).all(1) & np.isfinite(y) & np.isfinite(lst_old[city])
    m = HistGradientBoostingRegressor(max_iter=500, learning_rate=0.05, random_state=SEED).fit(XA[ok], y[ok])
    pred_d = m.predict(XA[ok]) - m.predict(XB[ok])
    obs_d = y[ok] - lst_old[city][ok]
    chg = (np.abs(XA[ok][:, cols.index("bldg_frac")] - XB[ok][:, cols.index("bldg_frac")]) > 0.08) | \
          (np.abs(XA[ok][:, cols.index("trees")] - XB[ok][:, cols.index("trees")]) > 0.2) | \
          (np.abs(XA[ok][:, cols.index("water")] - XB[ok][:, cols.index("water")]) > 0.2)
    from scipy.stats import pearsonr, spearmanr
    out = {}
    for name, sel in [("all cells", np.ones_like(chg)), ("changed cells", chg)]:
        r = pearsonr(pred_d[sel], obs_d[sel])
        slope = np.polyfit(pred_d[sel], obs_d[sel], 1)[0]
        out[name] = dict(n=int(sel.sum()), pearson_r=float(r[0]), p=float(r[1]), spearman=float(spearmanr(pred_d[sel], obs_d[sel])[0]),
                         slope_obs_on_pred=float(slope), sign_agreement=float(np.mean(np.sign(pred_d[sel]) == np.sign(obs_d[sel]))),
                         mean_pred=float(pred_d[sel].mean()), mean_obs=float(obs_d[sel].mean()))
    json.dump(out, open(TAB / "natural_experiment.json", "w"), indent=2, default=float)
    np.savez_compressed(OD / "natural_experiment_points.npz", pred=pred_d, obs=obs_d, changed=chg)
    print(json.dumps(out, indent=2, default=float))


if __name__ == "__main__":
    w = sys.argv[1] if len(sys.argv) > 1 else "all"
    if w in ("candidates", "all"):
        candidates()
    if w in ("benefits", "all"):
        benefits()
    if w in ("optimise", "all"):
        optimise()
    if w in ("nsga", "all"):
        nsga()
    if w in ("natural", "all"):
        natural()
