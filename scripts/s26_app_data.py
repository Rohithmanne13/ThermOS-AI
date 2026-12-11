"""P12: package data for the Streamlit dashboard (app/static/...).

* XYZ PNG tiles (EPSG:3857, zoom 10–14) for every raster layer, rendered with fixed colour ramps
* simplified GeoJSON (EPSG:4326): wards (all indicators), LISA/Gi* units, cooling plan
* tables (reports/tables -> app/static/data/tables), benefits (top units, with lon/lat) for the live optimiser
* findings.md: headline numbers generated from the result tables
"""
import glob
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
from matplotlib import colormaps
from matplotlib.colors import to_rgba, to_hex

from thermos.config import D, REPO, G
from thermos.classify.lulc import NAMES as LULC_NAMES, COLORS as LULC_COLORS
from thermos.classify.lcz import LCZ_LABELS, LCZ_COLORS

APP = REPO / "app" / "static"
TILES = APP / "tiles"
DATA = APP / "data"
(DATA / "tables").mkdir(parents=True, exist_ok=True)
E = Path.home() / "micromamba" / "envs" / "thermos" / "bin"
P = D("processed", "x").parent


def render(src, band, out_png_tif, cmap=None, vmin=None, vmax=None, categories=None):
    with rasterio.open(src) as ds:
        a = ds.read(band).astype("float32")
        prof = ds.profile
        if ds.nodata is not None and not np.isnan(ds.nodata):
            a[a == ds.nodata] = np.nan
    rgba = np.zeros((4, *a.shape), "uint8")
    if categories:
        for val, col in categories.items():
            m = a == val
            r, g, b, _ = to_rgba(col)
            rgba[0][m], rgba[1][m], rgba[2][m], rgba[3][m] = int(r * 255), int(g * 255), int(b * 255), 230
    else:
        cm = colormaps[cmap]
        z = np.clip((a - vmin) / (vmax - vmin), 0, 1)
        c = (cm(np.nan_to_num(z)) * 255).astype("uint8")
        rgba[:3] = np.moveaxis(c[..., :3], -1, 0)
        rgba[3] = np.where(np.isfinite(a), 220, 0)
    prof.update(count=4, dtype="uint8", nodata=None, compress="deflate", photometric="RGB")
    prof.pop("predictor", None)
    with rasterio.open(out_png_tif, "w", **prof) as dst:
        dst.write(rgba)
        dst.colorinterp = [rasterio.enums.ColorInterp.red, rasterio.enums.ColorInterp.green, rasterio.enums.ColorInterp.blue, rasterio.enums.ColorInterp.alpha]


def tile(layer, src, band=1, **kw):
    out = TILES / layer
    if out.exists():
        shutil.rmtree(out)
    with tempfile.TemporaryDirectory() as td:
        t1, t2 = Path(td) / "rgba.tif", Path(td) / "merc.tif"
        render(src, band, t1, **kw)
        subprocess.run([str(E / "gdalwarp"), "-q", "-t_srs", "EPSG:3857", "-r", "near", "-of", "GTiff", str(t1), str(t2)], check=True)
        subprocess.run([str(E / "gdal2tiles"), "--xyz", "-q", "-z", "10-14", "-w", "none", "--processes=4", str(t2), str(out)], check=True)


LAYERS = {}


def add(layer, src, title, group, band=1, cmap="inferno", vmin=None, vmax=None, units="", note="", categories=None, names=None):
    src = Path(src)
    if not src.exists():
        print("skip (missing)", layer, src.name)
        return
    if categories is None and (vmin is None or vmax is None):
        with rasterio.open(src) as ds:
            a = ds.read(band).astype("float32")
        a = a[np.isfinite(a)]
        vmin, vmax = (float(np.percentile(a, 2)), float(np.percentile(a, 98))) if vmin is None else (vmin, vmax)
    tile(layer, src, band, cmap=cmap, vmin=vmin, vmax=vmax, categories=categories)
    meta = dict(title=title, group=group, units=units, note=note)
    if categories:
        meta.update(type="categorical", names=names, colors=list(categories.values()))
    else:
        meta.update(type="continuous", vmin=vmin, vmax=vmax, colors=[to_hex(colormaps[cmap](x)) for x in np.linspace(0, 1, 7)])
    LAYERS[layer] = meta
    print("tiled", layer, flush=True)


def rasters():
    L10 = P / "lst10"
    add("lst_day_10m", L10 / "lst10_day_resnet.tif", "Day LST 10 m (pre-monsoon median, °C)", "heat", units="°C",
        note="Guided ResNet super-resolution of Landsat 100 m LST, median of the 2023–2025 pre-monsoon scenes (~10:40 IST).")
    add("lst_night_10m", L10 / "lst10_night_premonsoon_resnet.tif", "Night LST 10 m (pre-monsoon median, °C)", "heat", units="°C",
        note="Guided ResNet super-resolution of the ECOSTRESS 70 m night composite (21:00–03:00 IST).")
    add("lst_day_unc", L10 / "lst10_day_uncertainty.tif", "Day LST 10 m — ensemble uncertainty (SD, °C)", "heat", cmap="viridis", units="°C")
    add("lst_day_obs100", P / "lst" / "comp_pm_2023_2025_lst_sc_region100.tif", "Day LST observed (Landsat 100 m, °C)", "heat", units="°C")
    add("lst_night_obs70", P / "ecostress" / "eco_night_premonsoon_region70.tif", "Night LST observed (ECOSTRESS 70 m, °C)", "heat", units="°C")
    add("suhi_night_10m", P / "heat" / "suhi_night_city10.tif", "Night LST minus rural reference (°C)", "heat", cmap="RdBu_r", vmin=-4, vmax=4, units="°C")
    add("suhi_day_10m", P / "heat" / "suhi_day_city10.tif", "Day LST minus rural reference (°C)", "heat", cmap="RdBu_r", vmin=-8, vmax=8, units="°C")
    ut = {1: "#1a9850", 2: "#91cf60", 3: "#d9ef8b", 4: "#fee08b", 5: "#fc8d59", 6: "#d73027"}
    un = ["None (excellent)", "Weak (good)", "Middle (normal)", "Strong (bad)", "Stronger (worse)", "Strongest (worst)"]
    add("utfvi_day", P / "heat" / "utfvi_day_city10.tif", "UTFVI day (ecological evaluation)", "heat", band=2, categories=ut, names=un)
    add("utfvi_night", P / "heat" / "utfvi_night_city10.tif", "UTFVI night (ecological evaluation)", "heat", band=2, categories=ut, names=un)
    add("lulc", P / "lulc" / "lulc_best_city10.tif", "Land use / land cover 10 m (best classifier)", "land",
        categories={i + 1: c for i, c in enumerate(LULC_COLORS)}, names=LULC_NAMES)
    add("lcz", P / "lcz" / "lcz_cnn_city100.tif", "Local Climate Zones 100 m (CNN)", "land",
        categories={i + 1: c for i, c in enumerate(LCZ_COLORS)}, names=LCZ_LABELS)
    st = P / "features" / "static_city10.tif"
    if st.exists():
        with rasterio.open(st) as ds:
            nm = list(ds.descriptions)
        for b, title, cmap, units in [("bldg_h_mean", "Mean building height (m)", "magma", "m"), ("canopy_cover", "Tree canopy cover", "Greens", "fraction"),
                                     ("svf", "Sky view factor", "cividis", "0–1"), ("bldg_vol", "Building volume density (m³/m²)", "magma", "m³/m²")]:
            add(f"form_{b}", st, title, "form", band=nm.index(b) + 1, cmap=cmap, units=units)
    sp = P / "features" / "spec_pm2024_city10.tif"
    if sp.exists():
        with rasterio.open(sp) as ds:
            nm = list(ds.descriptions)
        add("form_albedo", sp, "Broadband albedo (Sentinel-2, Liang 2001)", "form", band=nm.index("albedo") + 1, cmap="Greys_r", units="0–1")
        add("form_ndvi", sp, "NDVI (Sentinel-2, pre-monsoon 2024)", "form", band=nm.index("ndvi") + 1, cmap="YlGn", units="")
    for t in ["lst_day", "lst_night"]:
        for f, title in [("imperv", "Imperviousness"), ("canopy_cover_300m", "Canopy cover (300 m)"), ("albedo", "Albedo"),
                         ("bldg_vol", "Building volume"), ("svf", "Sky view factor"), ("ndvi", "NDVI")]:
            add(f"shap_{t}_{f}", P / "drivers" / f"shapmap_{t}_{f}.tif", f"SHAP of {title} — {'day' if t == 'lst_day' else 'night'} (°C)",
                "drivers", cmap="RdBu_r", vmin=-2, vmax=2, units="°C")
        dd = P / "drivers" / f"dominant_driver_{t}.tif"
        if dd.exists():
            with rasterio.open(dd) as ds:
                groups = json.loads(ds.tags().get("classes", "[]"))
            pal = ["#e41a1c", "#984ea3", "#ffff33", "#4daf4a", "#377eb8", "#a65628", "#ff7f00", "#f781bf"]
            add(f"dominant_{t}", dd, f"Dominant heat driver — {'day' if t == 'lst_day' else 'night'}", "drivers",
                categories={i + 1: pal[i % len(pal)] for i in range(len(groups))}, names=groups)
    add("plan_dT_night", P / "optim" / "plan_dT_night_100m.tif", "Optimised plan: night LST change (°C)", "plan", cmap="Blues_r", vmin=-1.0, vmax=0, units="°C")
    add("plan_dT_day", P / "optim" / "plan_dT_day_100m.tif", "Optimised plan: day LST change (°C)", "plan", cmap="Blues_r", vmin=-2.0, vmax=0, units="°C")
    add("hvi_100m", P / "hvi" / "hvi_100m.tif", "Heat-vulnerability (100 m raster overlay)", "people", cmap="YlOrRd", units="0–1")
    (DATA / "layers.json").write_text(json.dumps(LAYERS, indent=2))


def vectors():
    W = gpd.read_file(P / "hvi" / "hvi_wards.gpkg")
    for extra in ["lulc_ward_class_shares.csv", "plan_ward_summary.csv"]:
        p = REPO / "reports" / "tables" / extra
        if p.exists():
            t = pd.read_csv(p).drop(columns=[c for c in ["ward_name", "Corporation", "hvi", "hvi_class"] if c in pd.read_csv(p, nrows=1).columns], errors="ignore")
            W = W.merge(t, on="wid", how="left")
    W = W.to_crs(4326)
    W["geometry"] = W.geometry.simplify(0.00003)
    for c in W.columns:
        if W[c].dtype.name == "category":
            W[c] = W[c].astype(str)
    W.to_file(DATA / "wards.geojson", driver="GeoJSON")
    u = P / "stats" / "units.gpkg"
    if u.exists():
        for lay in ["wards", "grid500", "hex9"]:
            g = gpd.read_file(u, layer=lay).to_crs(4326)
            keep = [c for c in g.columns if c.endswith(("_lisa", "_gi_bin", "_gi_z")) or c in ("ward_name", "geometry", "lst_day", "lst_night")]
            g[keep].to_file(DATA / f"units_{lay}.geojson", driver="GeoJSON")
    pl = P / "optim" / "plan_main.gpkg"
    if pl.exists():
        gpd.read_file(pl).to_crs(4326).to_file(DATA / "plan_main.geojson", driver="GeoJSON")
    B = P / "optim" / "benefits.parquet"
    if B.exists():
        b = pd.read_parquet(B)
        b = b[b.benefit > 0].sort_values("bcr", ascending=False).groupby("type").head(20000)
        c100 = G("city100")
        pts = gpd.GeoSeries(gpd.points_from_xy(c100.x0 + (b.col + 0.5) * 100, c100.y1 - (b.row + 0.5) * 100), crs=c100.crs).to_crs(4326)
        b["lon"], b["lat"] = pts.x.values, pts.y.values
        b.to_parquet(DATA / "benefits_top.parquet")


def tables():
    for p in glob.glob(str(REPO / "reports" / "tables" / "*")):
        shutil.copy(p, DATA / "tables")
    for p in [P / "modis" / "suhii_summary_2019_2025.csv", P / "modis" / "suhii_trends.csv"]:
        if p.exists():
            shutil.copy(p, DATA / "tables")


def findings():
    T = REPO / "reports" / "tables"
    out = []
    try:
        s = pd.read_csv(P / "modis" / "suhii_summary_2019_2025.csv")
        pm = s[(s.season == "premonsoon")]
        d = pm[pm.daynight == "day"]["mean"].mean(); n = pm[pm.daynight == "night"]["mean"].mean()
        out.append(f"- **Day–night flip (MODIS 2019–2025, pre-monsoon):** the city is **{d:+.1f} K** relative to its rural ring by day "
                   f"(surface *cool* island, as Shastri et al. 2017 found for Indian cities) but **{n:+.1f} K** warmer at night.")
        t = pd.read_csv(P / "modis" / "suhii_trends.csv")
        r = t[(t.platform == "aqua") & (t.daynight == "night") & (t.season == "premonsoon") & (t.variable == "suhii")]
        if len(r):
            out.append(f"- **The night heat island is growing:** pre-monsoon night SUHII trend {r.sen_slope_per_decade.iloc[0]:+.2f} K/decade "
                       f"(Aqua MODIS 2003–2025, Mann–Kendall p = {r.p.iloc[0]:.3f}).")
    except Exception:
        pass
    for f, txt in [("sr_day_benchmark.csv", "day"), ("sr_night_benchmark.csv", "night")]:
        p = T / f
        if p.exists():
            b = pd.read_csv(p)
            b = b[b.holdout == "spatial"] if "spatial" in set(b.holdout) else b
            best = b.sort_values("rmse").iloc[0]; bic = b[b.method == "bicubic"]
            if len(bic):
                out.append(f"- **10 m {txt} super-resolution:** best = {best.method} (RMSE {best.rmse:.2f} °C, SSIM {best.ssim:.3f}) vs bicubic "
                           f"RMSE {bic.rmse.iloc[0]:.2f} °C on spatial hold-out blocks.")
    p = T / "shap_global_importance.csv"
    if p.exists():
        s = pd.read_csv(p)
        for t in ["lst_day", "lst_night"]:
            top = s[s.target == t].sort_values("mean_abs_shap", ascending=False).head(3).label.tolist()
            out.append(f"- **Top {'day' if t == 'lst_day' else 'night'} drivers (SHAP):** {', '.join(top)}.")
    p = T / "hvi_top20.csv"
    if p.exists():
        h = pd.read_csv(p)
        out.append(f"- **Most heat-vulnerable wards:** {', '.join(h.ward_name.head(5).astype(str))}.")
    p = T / "plan_strategy_comparison.csv"
    if p.exists():
        c = pd.read_csv(p).set_index("plan")
        if "ILP (equity 40%)" in c.index and "Random" in c.index:
            a, r = c.loc["ILP (equity 40%)"], c.loc["Random"]
            out.append(f"- **Optimised ₹{a.cost_cr:.0f} crore plan** delivers {a.benefit / max(r.benefit, 1e-9):.1f}× the vulnerability-weighted "
                       f"cooling of a random plan of equal cost; mean night cooling in the most vulnerable wards {a.dT_night_top_quintile:+.2f} K.")
    (DATA / "findings.md").write_text("\n".join(out) if out else "_Results pending._")
    print("\n".join(out))


if __name__ == "__main__":
    tables()
    vectors()
    rasters()
    findings()
