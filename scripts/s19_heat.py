"""P6.5–6.6 / RQ1: surface-UHI intensity (three definitions), UTFVI, LST by LCZ, ward heat statistics.

Day   = Landsat pre-monsoon composite (observed, 100 m) + SR 10 m map
Night = ECOSTRESS night pre-monsoon composite (observed, 70 m) + SR 10 m map
SUHII definitions
  (a) urban–rural: urban = built LCZ (1–10) cells inside GBA; rural = 2–12 km ring with WorldCover built < 10 %,
      water < 10 %, |elevation − urban median| <= 50 m  (Peng et al. 2012 / Chakraborty & Lee 2019 spirit)
  (b) LCZ-based: mean LST of each LCZ minus LCZ D (low plants)            (Stewart & Oke 2012)
  (c) ward-level: ward mean LST minus the rural reference
UTFVI = (Ts − Tmean)/Ts with Ts in kelvin (Liu & Zhang 2011 thresholds), classes 1–6
Outputs: processed/heat/*.tif, reports/tables/{suhi_*,lst_by_lcz*,utfvi_*,ward_heat_stats}.csv
"""
import itertools
import warnings

import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
from rasterio.features import rasterize
from scipy.stats import kruskal, mannwhitneyu
from statsmodels.stats.multitest import multipletests

from thermos.config import D, G, REPO
from thermos.classify.lcz import LCZ_LABELS
from thermos.rio import read, read_stack, write, reproject_array, block_reduce

warnings.simplefilter("ignore")
TAB = REPO / "reports" / "tables"
HD = D("processed", "heat", "x").parent
aoi = D("processed", "aoi.gpkg")
city = gpd.read_file(aoi, layer="city")
ring = gpd.read_file(aoi, layer="rural_ring")
wards = gpd.read_file(aoi, layer="wards369")


def mask_of(gdf, g, all_touched=False):
    return rasterize(gdf.geometry, out_shape=g.shape, transform=g.transform, fill=0, default_value=1, all_touched=all_touched).astype(bool)


def rural_mask(g):
    with rasterio.open(D("processed", "features", f"static_{g.name}.tif")) as ds:
        n = list(ds.descriptions)
        built = ds.read(n.index("wc_built") + 1); water = ds.read(n.index("wc_water") + 1); elev = ds.read(n.index("elev") + 1)
    cm = mask_of(city, g)
    zu = np.nanmedian(elev[cm & (built > 0.5)])
    return mask_of(ring, g) & (built < 0.10) & (water < 0.10) & (np.abs(elev - zu) <= 50), cm & (built >= 0.5), elev


UTFVI_BREAKS = [-np.inf, 0, 0.005, 0.010, 0.015, 0.020, np.inf]
UTFVI_NAMES = ["None (excellent)", "Weak (good)", "Middle (normal)", "Strong (bad)", "Stronger (worse)", "Strongest (worst)"]


def utfvi(t_c, m):
    tk = t_c + 273.15
    u = (tk - np.nanmean(tk[m])) / tk
    cls = np.digitize(u, UTFVI_BREAKS[1:-1]) + 1
    cls = np.where(np.isfinite(u), cls, 0).astype("uint8")
    return u.astype("float32"), cls


rows_def = []
# ---------------- (a) urban–rural on observed composites
obs = {"day": (D("processed", "lst", "comp_pm_2023_2025_lst_sc_region100.tif"), G("region100")),
       "night": (D("processed", "ecostress", "eco_night_premonsoon_region70.tif"), G("region70"))}
for dn, (p, g) in obs.items():
    if not p.exists():
        continue
    t = read(p, 1)
    rur, urb, _ = rural_mask(g) if g.name == "region100" else (None, None, None)
    if g.name == "region70":
        # derive masks from region100 static via nearest reprojection
        r100 = G("region100")
        rm, um, _ = rural_mask(r100)
        rur = reproject_array(rm.astype("float32"), r100.transform, r100.crs, g, "nearest") > 0.5
        urb = reproject_array(um.astype("float32"), r100.transform, r100.crs, g, "nearest") > 0.5
    tu, tr_ = np.nanmean(t[urb]), np.nanmean(t[rur])
    rows_def.append(dict(definition="urban-rural (built>=50% in GBA vs matched rural ring)", daynight=dn, source=p.name,
                         lst_urban_c=tu, lst_rural_c=tr_, suhii_k=tu - tr_, n_urban=int(urb.sum()), n_rural=int(rur.sum())))

# ---------------- (b) LCZ-based on observed 100 m composites (night: 70 m composite aggregated to 100 m)
lcz = read(D("processed", "lcz", "lcz_cnn_city100.tif"))
c100 = G("city100")
lcz_rows, kw_rows, pair_rows = [], [], []
day100 = read(D("processed", "lst", "comp_pm_2023_2025_lst_sc_region100.tif"), 1)[100:490, 100:510]
night70 = D("processed", "ecostress", "eco_night_premonsoon_region70.tif")
night100 = reproject_array(read(night70, 1), G("region70").transform, G("region70").crs, c100, "average") if night70.exists() else None
for dn, field in [("day", day100), ("night", night100)]:
    if field is None:
        continue
    groups = {}
    for c in range(1, 18):
        v = field[(lcz == c) & np.isfinite(field)]
        if len(v) >= 10:
            groups[c] = v
    ref = groups.get(14, np.array([np.nan]))
    for c, v in groups.items():
        lcz_rows.append(dict(daynight=dn, lcz=LCZ_LABELS[c - 1], n_cells=len(v), lst_mean_c=v.mean(), lst_sd=v.std(),
                             lst_p10=np.percentile(v, 10), lst_p90=np.percentile(v, 90), delta_vs_lczD_k=v.mean() - np.nanmean(ref)))
    H, p = kruskal(*groups.values())
    kw_rows.append(dict(daynight=dn, kruskal_H=H, p_value=p, k_groups=len(groups)))
    pairs = list(itertools.combinations(groups, 2))
    ps = [mannwhitneyu(groups[a], groups[b]).pvalue for a, b in pairs]
    rej, padj, _, _ = multipletests(ps, method="holm")
    for (a, b), pv, pa, r in zip(pairs, ps, padj, rej):
        pair_rows.append(dict(daynight=dn, lcz_a=LCZ_LABELS[a - 1], lcz_b=LCZ_LABELS[b - 1], p_raw=pv, p_holm=pa, significant=bool(r)))
    rows_def.append(dict(definition="LCZ-based (mean of built LCZ 1-10 minus LCZ D)", daynight=dn, source="lcz_cnn_city100",
                         lst_urban_c=np.mean(np.concatenate([groups[c] for c in groups if c <= 10])),
                         lst_rural_c=np.nanmean(ref), suhii_k=np.mean(np.concatenate([groups[c] for c in groups if c <= 10])) - np.nanmean(ref)))
pd.DataFrame(lcz_rows).to_csv(TAB / "lst_by_lcz.csv", index=False)
pd.DataFrame(kw_rows).to_csv(TAB / "lst_by_lcz_kruskal.csv", index=False)
pd.DataFrame(pair_rows).to_csv(TAB / "lst_by_lcz_pairwise_holm.csv", index=False)

# ---------------- 10 m maps: UTFVI + SUHI relative to the rural reference ; ward statistics
c10 = G("city10")
cm10 = mask_of(city, c10)
maps = {"day": D("processed", "lst10", "lst10_day_resnet.tif"), "night": D("processed", "lst10", "lst10_night_premonsoon_resnet.tif")}
wid = rasterize(((geom, int(w)) for geom, w in zip(wards.geometry, wards.wid)), out_shape=c10.shape, transform=c10.transform, fill=0).astype("int32")
ward_stats = wards[["wid", "ward_id", "ward_name", "Corporation"]].copy()
for dn, p in maps.items():
    if not p.exists():
        continue
    t = read(p, 1)
    u, cls = utfvi(t, cm10 & np.isfinite(t))
    write(HD / f"utfvi_{dn}_city10.tif", np.stack([u, cls.astype("float32")]), c10, band_names=["utfvi", "utfvi_class"])
    urow = next((r for r in rows_def if r["daynight"] == dn and r["definition"].startswith("urban-rural")), None)
    rural_ref = urow["lst_rural_c"] if urow else np.nan
    write(HD / f"suhi_{dn}_city10.tif", (t - rural_ref).astype("float32"), c10, band_names=["lst_minus_rural_k"])
    cls_c = cls[cm10]
    pd.DataFrame(dict(utfvi_class=UTFVI_NAMES, share=[(cls_c == k).mean() for k in range(1, 7)])).to_csv(TAB / f"utfvi_{dn}_classes.csv", index=False)
    hot = t >= np.nanpercentile(t[cm10], 90)
    df = pd.DataFrame(dict(wid=wid[cm10], t=t[cm10], hot=hot[cm10], worst=(cls[cm10] >= 5))).dropna()
    agg = df.groupby("wid").agg(lst_mean=("t", "mean"), lst_p90=("t", lambda x: np.percentile(x, 90)),
                                hot_decile_share=("hot", "mean"), utfvi_worse_share=("worst", "mean"))
    agg["suhii"] = agg.lst_mean - rural_ref
    agg.columns = [f"{dn}_{c}" for c in agg.columns]
    ward_stats = ward_stats.merge(agg, left_on="wid", right_index=True, how="left")
ward_stats.to_csv(TAB / "ward_heat_stats.csv", index=False)
pd.DataFrame(rows_def).to_csv(TAB / "suhi_definitions.csv", index=False)
print(pd.DataFrame(rows_def).round(2).to_string())
if "day_lst_mean" in ward_stats:
    for dn in ["day", "night"]:
        c = f"{dn}_lst_mean"
        if c in ward_stats:
            print(dn, "ward LST range (C):", round(ward_stats[c].min(), 2), "->", round(ward_stats[c].max(), 2),
                  "IQR", round(ward_stats[c].quantile(.75) - ward_stats[c].quantile(.25), 2))
