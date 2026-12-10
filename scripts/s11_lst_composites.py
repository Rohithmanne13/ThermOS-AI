"""P5/P6 input: Landsat LST seasonal composites (plan §4.4 compositing rule).

anomaly = scene LST − scene city median ; composite = per-pixel median over scenes (typical spatial pattern)
also absolute median LST (°C), 90th percentile, number of observations.
Seasons: pre-monsoon (Mar–May) and winter (Dec–Feb) of the focal years 2023–2025; plus pre-monsoon 2016–2017
(natural-experiment baseline). Method = lst_sc (our single-channel; see s10 comparison), lst_usgs also kept.
Output: processed/lst/comp_<season>_<years>_<method>_<grid>.tif ; best single pre-monsoon scene list.
"""
import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
from rasterio.features import rasterize

from thermos.config import D, G
from thermos.rio import write

sc = pd.read_csv(D("processed", "lst", "scenes_lst.csv"))
SETS = {
    "pm_2023_2025": (sc.month.isin([3, 4, 5])) & sc.year.isin([2023, 2024, 2025]),
    "wi_2023_2025": (sc.month.isin([12, 1, 2])) & sc.year.isin([2023, 2024, 2025]),
    "pm_2016_2017": (sc.month.isin([3, 4, 5])) & sc.year.isin([2016, 2017]),
    "pm_2014_2025": (sc.month.isin([3, 4, 5])),
}
city = gpd.read_file(D("processed", "aoi.gpkg"), layer="city")

for gname in ["region30", "region100", "region1000"]:
    g = G(gname)
    cm = rasterize(city.geometry, out_shape=g.shape, transform=g.transform, fill=0, default_value=1, all_touched=gname == "region1000").astype(bool)
    for sname, sel in SETS.items():
        ids = sc[sel & (sc.city_clear >= 0.7)].id.tolist()
        if len(ids) < 2:
            print("skip", sname, gname, len(ids))
            continue
        for method in ["lst_sc", "lst_usgs"]:
            paths = [D("processed", "lst", f"{i}_{gname}.tif") for i in ids]
            with rasterio.open(paths[0]) as ds:
                bi = list(ds.descriptions).index(method) + 1
            med_city = []
            for pth in paths:                      # per-scene city median (one band in memory at a time)
                with rasterio.open(pth) as ds:
                    a = ds.read(bi) - 273.15
                med_city.append(np.nanmedian(a[cm]))
            med_city = np.array(med_city)
            out = np.full((5, g.height, g.width), np.nan, "float32")
            R = 200                                   # row strips keep memory bounded on the 30 m grid
            for r0 in range(0, g.height, R):
                r1 = min(g.height, r0 + R)
                S = np.stack([rasterio.open(pth).read(bi, window=((r0, r1), (0, g.width))) - 273.15 for pth in paths]).astype("float32")
                A = S - med_city[:, None, None]
                with np.errstate(all="ignore"):
                    import warnings
                    warnings.simplefilter("ignore")
                    out[:, r0:r1] = np.stack([np.nanmedian(S, 0), np.nanmedian(A, 0), np.nanpercentile(S, 90, 0), np.nanmean(S, 0),
                                              np.isfinite(S).sum(0).astype("float32")])
            write(D("processed", "lst", f"comp_{sname}_{method}_{gname}.tif"), out, g,
                  band_names=["lst_c_median", "lst_anom_median", "lst_c_p90", "lst_c_mean", "n_obs"],
                  tags={"scenes": ",".join(ids), "city_median_per_scene": ",".join(f"{m:.2f}" for m in med_city)})
            print(gname, sname, method, "scenes", len(ids), flush=True)

# best single clear pre-monsoon scene (for single-date maps & shadows)
pm = sc[sc.month.isin([3, 4, 5]) & sc.year.isin([2023, 2024, 2025])].sort_values("city_clear", ascending=False)
pm.head(10).to_csv(D("processed", "lst", "best_premonsoon_scenes.csv"), index=False)
print(pm.head(5)[["id", "date", "city_clear", "lst_sc_city"]])
