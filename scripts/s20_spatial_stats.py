"""P8 / RQ1: spatial autocorrelation of urban heat — Moran's I, LISA, Getis-Ord Gi*, bivariate LISA, correlogram,
semivariogram (sets the spatial-CV block size), MAUP comparison across three zonings.

Units:   GBA wards (369, Queen contiguity) · 500 m grid (KNN-8) · H3 resolution-9 hexagons (KNN-6)
Weights: row-standardised; a distance-band alternative is reported for sensitivity.
Inference: 999 conditional permutations; Benjamini–Hochberg FDR at 5 % for local statistics.
Outputs: processed/stats/units.gpkg (layers wards/grid500/hex9 with LISA & Gi* fields), reports/tables/spatial_*.csv
"""
import json
import warnings

import h3
import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
from rasterio.features import rasterize
from shapely.geometry import Polygon, box
from libpysal.weights import Queen, KNN, DistanceBand
from esda.moran import Moran, Moran_Local, Moran_Local_BV, Moran_BV
from esda.getisord import G_Local
from statsmodels.stats.multitest import multipletests

from thermos.config import D, G, REPO
from thermos.rio import read, read_stack

warnings.simplefilter("ignore")
TAB = REPO / "reports" / "tables"
SD = D("processed", "stats", "x").parent
aoi = D("processed", "aoi.gpkg")
c10, c100 = G("city10"), G("city100")
city = gpd.read_file(aoi, layer="city")
wards = gpd.read_file(aoi, layer="wards369")


def zonal_mean(units: gpd.GeoDataFrame, arr: np.ndarray, g) -> np.ndarray:
    lab = rasterize(((geom, i + 1) for i, geom in enumerate(units.geometry)), out_shape=g.shape, transform=g.transform, fill=0).astype("int32")
    v = np.isfinite(arr) & (lab > 0)
    s = np.bincount(lab[v], weights=arr[v], minlength=len(units) + 1)
    n = np.bincount(lab[v], minlength=len(units) + 1)
    with np.errstate(all="ignore"):
        return (s / n)[1:]


def build_units():
    x0, y0, x1, y1 = city.total_bounds
    cells = [box(x, y, x + 500, y + 500) for x in np.arange(np.floor(x0 / 500) * 500, x1, 500)
             for y in np.arange(np.floor(y0 / 500) * 500, y1, 500)]
    grid = gpd.GeoDataFrame(geometry=cells, crs=city.crs)
    grid = grid[grid.intersection(city.geometry.iloc[0]).area > 0.5 * 500 * 500].reset_index(drop=True)
    cl = city.to_crs(4326).geometry.iloc[0]
    hexes = h3.geo_to_cells(cl.__geo_interface__, 9)
    hx = gpd.GeoDataFrame({"h3": list(hexes)}, geometry=[Polygon([(lng, lat) for lat, lng in h3.cell_to_boundary(h)]) for h in hexes],
                          crs=4326).to_crs(city.crs)
    return {"wards": wards.copy(), "grid500": grid, "hex9": hx}


def variables():
    v = {}
    for name, p, band in [("lst_day", D("processed", "lst10", "lst10_day_resnet.tif"), 1),
                          ("lst_night", D("processed", "lst10", "lst10_night_premonsoon_resnet.tif"), 1),
                          ("utfvi_day", D("processed", "heat", "utfvi_day_city10.tif"), 1)]:
        if p.exists():
            v[name] = (read(p, band), c10)
    s, n = read_stack(D("processed", "features", "static_city100.tif"))
    v["bldg_vol"] = (s[n.index("bldg_vol")], c100)
    v["canopy_cover"] = (s[n.index("canopy_cover")], c100)
    return v


def weights(name, gdf):
    if name == "wards":
        from shapely.geometry import MultiPolygon, GeometryCollection
        from shapely import make_valid
        def _poly(g):  # keep polygonal parts only (make_valid / overlays can leave GeometryCollections)
            g = make_valid(g)
            if isinstance(g, GeometryCollection):
                ps = [p for p in g.geoms if p.geom_type in ("Polygon", "MultiPolygon")]
                g = MultiPolygon([q for p in ps for q in (p.geoms if p.geom_type == "MultiPolygon" else [p])])
            return g
        gdf = gdf.set_geometry(gdf.geometry.apply(_poly))
        w = Queen.from_dataframe(gdf, use_index=False, silence_warnings=True)
        if w.islands:
            w = KNN.from_dataframe(gdf, k=4)
    else:
        w = KNN.from_dataframe(gdf, k=8 if name == "grid500" else 6)
    w.transform = "r"
    return w


def semivariogram(field: np.ndarray, res: float, lags_m=(100, 200, 300, 500, 750, 1000, 1500, 2000, 3000, 4000, 5000)):
    out = []
    rng = np.random.default_rng(0)
    for L in lags_m:
        k = int(round(L / res))
        g = []
        for dy, dx in [(0, k), (k, 0)]:
            a, b = field[: field.shape[0] - dy, : field.shape[1] - dx], field[dy:, dx:]
            m = np.isfinite(a) & np.isfinite(b)
            if m.sum() > 100:
                d = (a[m] - b[m])
                g.append(0.5 * np.mean(d ** 2))
        out.append(dict(lag_m=L, gamma=np.mean(g) if g else np.nan))
    return pd.DataFrame(out)


units = build_units()
vars_ = variables()
summary, maup = [], []
for uname, gdf in units.items():
    for vn, (arr, g) in vars_.items():
        gdf[vn] = zonal_mean(gdf, arr, g)
    gdf = gdf.dropna(subset=[k for k in vars_ if k.startswith("lst")]).reset_index(drop=True)
    w = weights(uname, gdf)
    for vn in [k for k in vars_ if k.startswith(("lst", "utfvi"))]:
        y = gdf[vn].values
        mi = Moran(y, w, permutations=999)
        lisa = Moran_Local(y, w, permutations=999, seed=1, n_jobs=1, keep_simulations=False)
        gi = G_Local(y, w, star=True, permutations=999, seed=1, n_jobs=1, keep_simulations=False)
        sig_l = multipletests(lisa.p_sim, 0.05, "fdr_bh")[0]
        sig_g = multipletests(gi.p_sim, 0.05, "fdr_bh")[0]
        q = np.where(sig_l, lisa.q, 0)
        gdf[f"{vn}_lisa"] = pd.Categorical(q).rename_categories({0: "ns", 1: "HH", 2: "LH", 3: "LL", 4: "HL"}) if False else \
            np.select([q == 1, q == 2, q == 3, q == 4], ["HH", "LH", "LL", "HL"], "ns")
        gdf[f"{vn}_gi_z"] = gi.Zs
        gdf[f"{vn}_gi_bin"] = np.select([sig_g & (gi.Zs > 0), sig_g & (gi.Zs < 0)], ["hot", "cold"], "ns")
        # distance-band sensitivity (threshold = max nearest-neighbour distance so nobody is an island)
        try:
            cent = np.column_stack([gdf.geometry.centroid.x, gdf.geometry.centroid.y])
            from scipy.spatial import cKDTree
            dmax = cKDTree(cent).query(cent, 2)[0][:, 1].max()
            wd = DistanceBand(cent, threshold=dmax * 1.01, binary=False, alpha=-1.0, silence_warnings=True); wd.transform = "r"
            mi_d = Moran(y, wd, permutations=999).I
        except Exception:
            mi_d = np.nan
        summary.append(dict(unit=uname, variable=vn, n=len(y), moran_I=mi.I, z=mi.z_sim, p_sim=mi.p_sim, moran_I_distband=mi_d,
                            HH=int((q == 1).sum()), LL=int((q == 3).sum()), HL=int((q == 4).sum()), LH=int((q == 2).sum()),
                            gi_hot=int((gdf[f"{vn}_gi_bin"] == "hot").sum()), gi_cold=int((gdf[f"{vn}_gi_bin"] == "cold").sum())))
        print(uname, vn, "I =", round(mi.I, 3), "p", mi.p_sim, flush=True)
    # bivariate LISA (heat vs form)
    for a, b in [("lst_night", "bldg_vol"), ("lst_day", "canopy_cover")]:
        if a in gdf and b in gdf:
            bv = Moran_Local_BV(gdf[a].values, gdf[b].values, w, permutations=999, seed=1, n_jobs=1, keep_simulations=False)
            sig = multipletests(bv.p_sim, 0.05, "fdr_bh")[0]
            q = np.where(sig, bv.q, 0)
            gdf[f"bv_{a}_{b}"] = np.select([q == 1, q == 2, q == 3, q == 4], ["HH", "LH", "LL", "HL"], "ns")
            gb = Moran_BV(gdf[a].values, gdf[b].values, w, permutations=999)
            summary.append(dict(unit=uname, variable=f"BV {a} ~ {b}", n=len(gdf), moran_I=gb.I, z=gb.z_sim, p_sim=gb.p_sim))
    units[uname] = gdf
    gdf.to_file(SD / "units.gpkg", layer=uname, driver="GPKG")

S = pd.DataFrame(summary)
S.to_csv(TAB / "spatial_autocorrelation_summary.csv", index=False)
print(S.round(3).to_string())

# MAUP: does the ward-level picture agree with finer zonings? share of hex HH hotspots inside HH wards
if "lst_night_lisa" in units["wards"] and "lst_night_lisa" in units["hex9"]:
    hw = gpd.sjoin(units["hex9"].assign(geometry=units["hex9"].centroid)[["lst_night_lisa", "geometry"]],
                   units["wards"][["lst_night_lisa", "geometry"]], predicate="within", lsuffix="hex", rsuffix="ward")
    maup = dict(hex_HH=int((hw.lst_night_lisa_hex == "HH").sum()),
                hex_HH_in_ward_HH=int(((hw.lst_night_lisa_hex == "HH") & (hw.lst_night_lisa_ward == "HH")).sum()),
                note="share of fine-scale (H3 r9) night hot-spot hexes that fall inside ward-level HH clusters")
    json.dump(maup, open(TAB / "spatial_maup_overlap.json", "w"), indent=2)
    print(maup)

# correlogram (grid) + semivariogram of observed 100 m day LST (sets CV block size)
g = units["grid500"]
w = weights("grid500", g)
cent = np.column_stack([g.geometry.centroid.x, g.geometry.centroid.y])
cor = []
for d in [600, 1000, 1500, 2000, 3000, 4000, 6000, 8000]:
    wd = DistanceBand(cent, threshold=d, binary=True, silence_warnings=True)
    wd.transform = "r"
    for vn in ["lst_day", "lst_night"]:
        if vn in g:
            cor.append(dict(distance_m=d, variable=vn, moran_I=Moran(g[vn].values, wd, permutations=99).I))
pd.DataFrame(cor).to_csv(TAB / "spatial_correlogram.csv", index=False)
day100 = read(D("processed", "lst", "comp_pm_2023_2025_lst_sc_region100.tif"), 1)[100:490, 100:510]
sv = semivariogram(day100, 100.0)
sv.to_csv(TAB / "spatial_semivariogram_day100.csv", index=False)
sill = sv.gamma.max()
rng_m = float(sv.lag_m[sv.gamma >= 0.95 * sill].min())
json.dump(dict(practical_range_m=rng_m, sill=float(sill)), open(TAB / "spatial_variogram_range.json", "w"), indent=2)
print("variogram practical range (m):", rng_m)
