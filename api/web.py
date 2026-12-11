"""ThermOS AI website: serves the single-page web app (app/web), map tiles, data, figures and downloads, plus small
JSON endpoints used by the site (Ask ThermOS, validation labelling, headline summary).

Run:  bin/tpy -m uvicorn api.main:app --port 8000   ->  http://localhost:8000
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

REPO = Path(__file__).resolve().parents[1]
WEB = REPO / "app" / "web"
DATA = REPO / "app" / "static" / "data"
TILES = REPO / "app" / "static" / "tiles"
VAL = REPO / "reports" / "validation"
DOWNLOADS = {  # whitelisted files offered on the About page
    "report": REPO / "reports" / "report" / "ThermOS_AI_Report.pdf",
    "paper": REPO / "reports" / "paper_igarss" / "ThermOS_IGARSS2027.pdf",
    "slides": REPO / "reports" / "slides" / "ThermOS_AI_Slides.pptx",
    "atlas": REPO / "outputs" / "maps" / "atlas_ward_profiles.pdf",
    "dataset": REPO / "outputs" / "release" / "ThermOS-BLR_v1.zip",
    "plan": REPO / "outputs" / "vectors" / "cooling_plan_main.gpkg",
    "hvi": REPO / "outputs" / "vectors" / "hvi_wards.gpkg",
}
CLASSES = ["Built-up", "Tree canopy", "Low vegetation", "Bare", "Water"]
ROLES = ["label_annotator1", "label_annotator2", "label_final"]


class AskIn(BaseModel):
    q: str


class UnitsIn(BaseModel):
    units: list[str]


class WardSimIn(BaseModel):
    n_trees: int = 0
    roof_m2: float = 0
    lake_ha: float = 0


class WardPlanIn(BaseModel):
    budget_lakh: float
    types: list[str] = ["trees", "cool_roofs", "lakes"]
    night_weight: float = 0.6


class LabelIn(BaseModel):
    point_id: int
    role: str
    label: str


def _ward_table() -> pd.DataFrame:
    import geopandas as gpd
    W = gpd.read_file(DATA / "wards.geojson").drop(columns="geometry")
    for c in W.columns:
        if W[c].dtype == object:
            W[c] = W[c].astype(str)
    return W


# ------------------------------------------------------------------ Ask ThermOS
SAFE_SQL = re.compile(r"(?is)^\s*(select|with)\b")
BAD_SQL = re.compile(r"(?i)\b(insert|update|delete|drop|create|alter|attach|copy|pragma|install|load|export|import)\b")


def _keyword(q: str) -> dict:
    ql = q.lower()
    n = int(m.group(1)) if (m := re.search(r"\b(\d{1,3})\b", ql)) else 10
    corp = next((c for c in ["central", "east", "north", "south", "west"] if c in ql), None)
    where = f" WHERE lower(Corporation) = '{corp}'" if corp else ""
    if "night" in ql and any(k in ql for k in ("hot", "warm", "heat")):
        return {"sql": f"SELECT ward_name, Corporation, round(night_lst_mean, 2) AS night_temp_c FROM wards{where} ORDER BY night_lst_mean DESC LIMIT {n}",
                "explanation": f"The {n} wards with the warmest nights (mean night land surface temperature, °C)."}
    if any(k in ql for k in ("hot", "warm", "heat")) and "vulnerab" not in ql:
        return {"sql": f"SELECT ward_name, Corporation, round(day_lst_mean, 2) AS day_temp_c FROM wards{where} ORDER BY day_lst_mean DESC LIMIT {n}",
                "explanation": f"The {n} wards with the hottest daytime surface (mean day land surface temperature, °C)."}
    if "vulnerab" in ql or "risk" in ql:
        return {"sql": f"SELECT ward_name, Corporation, round(hvi, 3) AS heat_vulnerability, hvi_rank AS vulnerability_rank FROM wards{where} ORDER BY hvi DESC LIMIT {n}",
                "explanation": f"The {n} most heat-vulnerable wards (Heat Vulnerability Index, 0–1)."}
    if any(k in ql for k in ("tree", "canopy", "green")):
        return {"sql": f"SELECT ward_name, Corporation, round(canopy_cover * 100, 1) AS tree_cover_pct FROM wards{where} ORDER BY canopy_cover ASC LIMIT {n}",
                "explanation": f"The {n} wards with the least tree canopy."}
    if any(k in ql for k in ("people", "population", "dense", "crowd")):
        return {"sql": f"SELECT ward_name, Corporation, round(pop2025) AS population_2025, round(pop_density) AS people_per_km2 FROM wards{where} ORDER BY pop_density DESC LIMIT {n}",
                "explanation": f"The {n} most densely populated wards (2025 estimate)."}
    if any(k in ql for k in ("plan", "cool", "spend", "budget")):
        return {"sql": f"SELECT ward_name, Corporation, round(spend_lakh, 1) AS plan_spend_lakh, round(dT_day, 3) AS day_change_k, round(dT_night, 3) AS night_change_k FROM wards{where} ORDER BY spend_lakh DESC NULLS LAST LIMIT {n}",
                "explanation": f"Where the optimised ₹50 crore cooling plan spends most, and the predicted temperature change."}
    if "corporation" in ql or "zone" in ql or "average" in ql:
        return {"sql": "SELECT Corporation, COUNT(*) AS wards, round(AVG(day_lst_mean), 2) AS day_temp_c, round(AVG(night_lst_mean), 2) AS night_temp_c, round(AVG(hvi), 3) AS heat_vulnerability FROM wards GROUP BY 1 ORDER BY heat_vulnerability DESC",
                "explanation": "Average heat and vulnerability for each of the five city corporations."}
    return {"sql": "", "explanation": "Try asking about: hottest wards (day or night), most vulnerable wards, least tree cover, "
                                      "most crowded wards, where the cooling plan spends, or averages by corporation. "
                                      "You can add a number (\"top 5\") or a corporation (\"in the East\")."}


def _claude(q: str, schema: str) -> dict:
    import anthropic
    system = (f"Translate questions about Bengaluru's 369 GBA wards into ONE DuckDB SQL SELECT over table `wards`. Columns: {schema}. "
              "Units: *_lst_* in °C; hvi 0–1 (higher = more vulnerable), hvi_rank 1 = most vulnerable; pop2025 persons; fractions 0–1 for "
              "canopy_cover, park_access_share, age65plus, under5, scst_share; dT_day/dT_night = predicted change (°C) under the ₹50 crore plan. "
              "SELECT only, always include ward_name, LIMIT 25 unless aggregating. If unanswerable return sql=\"\" and explain.")
    out_schema = {"type": "object", "additionalProperties": False, "required": ["sql", "explanation"],
                  "properties": {"sql": {"type": "string"}, "explanation": {"type": "string"}}}
    resp = anthropic.Anthropic().beta.messages.create(
        model="claude-opus-5-5", max_tokens=4000, system=system,
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": out_schema}},
        betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        messages=[{"role": "user", "content": q}])
    if resp.stop_reason == "refusal":
        return {"sql": "", "explanation": "The model declined this request."}
    return json.loads("".join(b.text for b in resp.content if b.type == "text"))


def attach(app: FastAPI) -> None:
    W = _ward_table()
    has_key = bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))

    from fastapi import Response

    TRANSPARENT_PNG = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4"
        b"\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
    )

    @app.get("/tiles/{layer}/{z}/{x}/{y}.png", include_in_schema=False)
    def get_tile(layer: str, z: int, x: int, y: int):
        p = TILES / layer / str(z) / str(x) / f"{y}.png"
        if p.is_file():
            return FileResponse(p, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})
        return Response(content=TRANSPARENT_PNG, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})
    app.mount("/data", StaticFiles(directory=DATA), name="data")
    app.mount("/fig", StaticFiles(directory=REPO / "reports" / "figures"), name="fig")
    app.mount("/maps", StaticFiles(directory=REPO / "outputs" / "maps"), name="maps")
    app.mount("/chips", StaticFiles(directory=VAL / "chips"), name="chips")
    app.mount("/assets", StaticFiles(directory=WEB), name="assets")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(WEB / "index.html")

    @app.get("/download/{key}", include_in_schema=False)
    def download(key: str):
        p = DOWNLOADS.get(key)
        if not p or not p.exists():
            raise HTTPException(404, "not available")
        return FileResponse(p, filename=p.name)

    @app.get("/api/downloads")
    def downloads():
        return {k: {"name": p.name, "mb": round(p.stat().st_size / 1e6, 1)} for k, p in DOWNLOADS.items() if p.exists()}

    @app.post("/api/ask")
    def ask(a: AskIn):
        import duckdb
        q = a.q.strip()[:400]
        mode = "keyword"
        try:
            out = _claude(q, ", ".join(f"{c} ({t})" for c, t in zip(W.columns, W.dtypes))) if has_key else _keyword(q)
            mode = "claude" if has_key else "keyword"
        except Exception:
            out = _keyword(q)
        sql = (out.get("sql") or "").strip()
        rows, cols = [], []
        if sql:
            if not SAFE_SQL.match(sql) or BAD_SQL.search(sql):
                return {"mode": mode, "explanation": "Only read-only questions are allowed.", "sql": "", "columns": [], "rows": []}
            con = duckdb.connect(); con.register("wards", W)
            df = con.execute(sql).df()
            cols, rows = list(df.columns), json.loads(df.to_json(orient="values"))
        return {"mode": mode, "explanation": out.get("explanation", ""), "sql": sql, "columns": cols, "rows": rows}

    # ------------------------------------------------------------- validation labelling
    def _labels() -> pd.DataFrame:
        return pd.read_csv(VAL / "lulc_validation_points.csv", dtype=str).fillna("")

    @app.get("/api/labels/next")
    def label_next(role: str = "label_annotator1"):
        if role not in ROLES:
            raise HTTPException(400, "bad role")
        df = _labels()
        todo = df[df[role] == ""]
        done = int(len(df) - len(todo))
        if todo.empty:
            return {"done": done, "total": len(df), "point": None}
        r = todo.iloc[0]
        return {"done": done, "total": len(df), "classes": CLASSES,
                "point": {"point_id": int(r.point_id), "lat": float(r.lat), "lon": float(r.lon),
                          "chip": f"/chips/pt_{int(r.point_id):04d}.png",
                          "annotator1": r.label_annotator1, "annotator2": r.label_annotator2}}

    @app.post("/api/labels")
    def label_save(x: LabelIn):
        if x.role not in ROLES or x.label not in CLASSES + ["unclear"]:
            raise HTTPException(400, "bad role or label")
        df = _labels()
        m = df.point_id.astype(int) == x.point_id
        if not m.any():
            raise HTTPException(404, "unknown point")
        df.loc[m, x.role] = x.label
        df.to_csv(VAL / "lulc_validation_points.csv", index=False)
        return {"ok": True}

    # ------------------------------------------------------------- ward insights & ward planner
    EFF = json.loads((DATA / "ward_effects.json").read_text()) if (DATA / "ward_effects.json").exists() else {}
    OPT = pd.read_parquet(DATA / "ward_options.parquet") if (DATA / "ward_options.parquet").exists() else pd.DataFrame()
    if len(OPT):
        OPT = OPT[OPT.benefit > 0]

    # exact 10 m feasibility (bit 1 trees, 2 cool roofs, 4 lake restoration) — see scripts/s23_scenarios.py feasibility_masks
    import rasterio
    from rasterio.features import rasterize, shapes
    from pyproj import Transformer
    from shapely.geometry import shape, mapping
    from shapely.ops import transform as stransform
    from thermos.config import data_root
    OPTD = data_root() / "processed" / "optim"
    FEAS, FT, LAKE = None, None, None
    try:
        if (OPTD / "feasible_10m.tif").exists() and (OPTD / "lake_restorable_10m.tif").exists():
            with rasterio.open(OPTD / "feasible_10m.tif") as ds:
                FEAS, FT = ds.read(1), ds.transform
            with rasterio.open(OPTD / "lake_restorable_10m.tif") as ds:
                LAKE = ds.read(1)
    except Exception:
        pass
    import geopandas as gpd
    WG = gpd.read_file(DATA / "wards.geojson").to_crs(32643).set_index("wid")
    TO_LL = Transformer.from_crs(32643, 4326, always_xy=True).transform
    BIT = {"trees": 1, "cool_roofs": 2, "lakes": 4}

    def _polys(mask, r0, c0, props):
        """Polygons (lon/lat) of the True pixels of `mask`, whose top-left pixel is (r0, c0) on the 10 m grid."""
        if not mask.any():
            return []
        tr = FT * rasterio.Affine.translation(c0, r0)
        return [{"type": "Feature", "properties": props, "geometry": mapping(stransform(TO_LL, shape(g)))}
                for g, v in shapes(mask.astype("uint8"), mask=mask, transform=tr) if v]

    def _ward_window(wid):
        g = WG.loc[wid].geometry
        x0, y0, x1, y1 = g.bounds
        c0, r0 = max(int((x0 - FT.c) // 10), 0), max(int((FT.f - y1) // 10), 0)
        c1, r1 = min(int((x1 - FT.c) // 10) + 1, FEAS.shape[1]), min(int((FT.f - y0) // 10) + 1, FEAS.shape[0])
        inside = rasterize([g], out_shape=(r1 - r0, c1 - c0), transform=FT * rasterio.Affine.translation(c0, r0), fill=0, dtype="uint8").astype(bool)
        return r0, r1, c0, c1, inside

    def _unit_polys(units: list[str]):
        """Exact pixels of the chosen units, traced once per type in pixel space (no seams between 100 m blocks)."""
        feats, blocks = [], {}
        for u in dict.fromkeys(units):
            t, key = u.split(":")
            if t == "lake":
                ids = np.nonzero(LAKE == int(key))
                if len(ids[0]):
                    r0, r1, c0, c1 = ids[0].min(), ids[0].max() + 1, ids[1].min(), ids[1].max() + 1
                    feats += _polys(LAKE[r0:r1, c0:c1] == int(key), r0, c0, {"type": "lakes"})
            else:
                blocks.setdefault(t, []).append(tuple(map(int, key.split("_"))))
        for t, rc in blocks.items():
            rr, cc = np.array(rc).T
            r0, c0 = rr.min() * 10, cc.min() * 10
            m = np.zeros(((rr.max() + 1) * 10 - r0, (cc.max() + 1) * 10 - c0), bool)
            for r, c in rc:
                m[r * 10 - r0:(r + 1) * 10 - r0, c * 10 - c0:(c + 1) * 10 - c0] = True
            m &= (FEAS[r0:r0 + m.shape[0], c0:c0 + m.shape[1]] & BIT[t]) > 0
            feats += _polys(m, r0, c0, {"type": t})
        return {"type": "FeatureCollection", "features": feats}

    import numpy as np

    @app.get("/api/ward/{wid}")
    def ward_info(wid: int):
        o = OPT[OPT.wid == wid]
        levels = []
        for (t, lev), g in o.groupby(["type", "level"]):
            levels.append(dict(type=t, level=float(lev), units=int(len(g)), cost_lakh=round(float(g.cost.sum() / 1e5), 1),
                               dT_day=round(float(g.dT_day_ward.sum()), 3), dT_night=round(float(g.dT_night_ward.sum()), 3),
                               unit_ids=g.unit.tolist()))
        return {"effects": EFF.get(str(wid), {}), "options": levels}

    @app.get("/api/ward/{wid}/feasible")
    def ward_feasible(wid: int):
        """All places in the ward where each intervention is physically possible (exact 10 m pixels)."""
        if FEAS is None:
            return {"type": "FeatureCollection", "features": [], "area_ha": {}}
        r0, r1, c0, c1, inside = _ward_window(wid)
        sub = FEAS[r0:r1, c0:c1]
        feats = []
        for t, b in BIT.items():
            feats += _polys(((sub & b) > 0) & inside, r0, c0, {"type": t})
        area = {t: round(float((((sub & b) > 0) & inside).sum()) * 100 / 1e4, 2) for t, b in BIT.items()}   # hectares
        return {"type": "FeatureCollection", "features": feats, "area_ha": area}

    @app.post("/api/sites")
    def sites(x: UnitsIn):
        if FEAS is None:
            return {"type": "FeatureCollection", "features": []}
        return _unit_polys(x.units[:5000])

    # ------------------------------------------------------------- "what if I do this much?" simulator
    SIM, SIM_ERR = None, None
    try:
        from api.simulate import Simulator
        _hs = json.loads((REPO / "reports" / "tables" / "hvi_summary.json").read_text())
        _wg = gpd.read_file(DATA / "wards.geojson")
        SIM = Simulator(_hs, dict(zip(_wg.wid.astype(int), _wg.ward_name.astype(str))),
                        {int(r.wid): {"day": float(r.day_lst_mean), "night": float(r.night_lst_mean)} for r in _wg.itertuples()},
                        pd.read_parquet(DATA / "ward_options.parquet"))
        del _wg
    except Exception as e:   # no made-up numbers: the ward simulator endpoints report this error instead
        SIM_ERR = f"{type(e).__name__}: {e}"
        print(f"[ThermOS] ward simulator unavailable -> {SIM_ERR}", flush=True)

    def _need_sim():
        if SIM is None:
            raise HTTPException(503, f"Ward simulator unavailable ({SIM_ERR}). Check THERMOS_DATA and that the pipeline outputs exist.")

    @app.get("/api/ward/{wid}/capacity")
    def ward_capacity(wid: int):
        _need_sim()
        return SIM.capacity(wid)

    @app.post("/api/ward/{wid}/simulate")
    def ward_simulate(wid: int, x: WardSimIn):
        _need_sim()
        cap = SIM.capacity(wid)
        a = SIM.allocation(wid, min(max(x.n_trees, 0), cap["max_trees"]), min(max(x.roof_m2, 0), cap["max_roof_m2"]),
                           min(max(x.lake_ha, 0), cap["max_lake_ha"]))
        return SIM.run(wid, a)

    @app.post("/api/ward/{wid}/plan")
    def ward_plan(wid: int, x: WardPlanIn):
        _need_sim()
        import numpy as np
        import scipy.sparse as sp
        from scipy.optimize import Bounds, LinearConstraint, milp
        o = OPT[(OPT.wid == wid) & OPT.type.isin(x.types)].reset_index(drop=True)
        if o.empty:
            return {"units": [], "cost_lakh": 0, "dT_day": 0, "dT_night": 0, "mix": {}}
        gain = -(x.night_weight * o.dT_night_ward + (1 - x.night_weight) * o.dT_day_ward).values   # ward-mean cooling
        units, idx = np.unique(o.unit.values, return_inverse=True)
        n = len(o)
        cons = [LinearConstraint(sp.csr_matrix(o.cost.values[None, :]), 0, x.budget_lakh * 1e5),
                LinearConstraint(sp.csr_matrix((np.ones(n), (idx, np.arange(n))), shape=(len(units), n)), 0, 1)]
        res = milp(-np.maximum(gain, 0), constraints=cons, integrality=np.ones(n), bounds=Bounds(0, 1), options=dict(time_limit=10))
        if res.x is None:
            res = milp(-np.maximum(gain, 0), constraints=cons, integrality=np.zeros(n), bounds=Bounds(0, 1))
            res.x = np.floor(res.x + 1e-9)
        p = o[res.x > 0.5]
        alloc = {"trees": [], "cool_roofs": [], "lakes": []}
        for u in p.itertuples():
            t, key = u.unit.split(":")
            if t == "lake":
                rr, cc = np.nonzero((SIM.wid == wid) & (SIM.lake_cap_m2 > 0))
                alloc["lakes"] += [(int(a), int(b), float(SIM.lake_cap_m2[a, b] * u.level)) for a, b in zip(rr, cc)]
            else:
                r, c = map(int, key.split("_"))
                cap = SIM.tree_cap_m2 if t == "trees" else SIM.roof_cap_m2
                area = min(u.level * 1e4, cap[r, c]) if t == "trees" else cap[r, c] * u.level
                alloc[t].append((r, c, float(area)))
        sim = SIM.run(wid, alloc)
        return {"sim": sim, "units": json.loads(p[["unit", "type", "level", "lon", "lat", "cost"]].round(6).to_json(orient="records")),
                "cost_lakh": round(float(p.cost.sum() / 1e5), 1), "dT_day": round(float(p.dT_day_ward.sum()), 3),
                "dT_night": round(float(p.dT_night_ward.sum()), 3),
                "mix": {t: round(float(g.cost.sum() / 1e5), 1) for t, g in p.groupby("type")}}

    @app.get("/api/tables")
    def tables():
        return sorted(p.name for p in (DATA / "tables").iterdir() if p.suffix in (".csv", ".json"))

    @app.get("/api/status")
    def status():
        return {"ask_mode": "claude" if has_key else "keyword"}