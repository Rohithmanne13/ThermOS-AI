"""P5.5: ECOSTRESS composites on region70 (and city70 sub-window).

Filters: view zenith (city mean) <= 40°, city valid fraction >= 0.4, plausible LST, robust outlier removal
(|scene anomaly| > 12 K -> residual cloud).
Bins (IST): night 21:00–03:00, afternoon 13:00–16:00, morning 09:00–11:30.
Composites: median anomaly (scene − city median), median absolute (°C), n_obs — for pre-monsoon (Mar–May) and
dry season (Dec–May), all years 2018–2025.
Outputs: processed/ecostress/eco_<bin>_<season>_region70.tif, overpass list csv.
"""
import warnings

import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
from rasterio.features import rasterize

from thermos.config import D, G, cfg
from thermos.rio import write

warnings.simplefilter("ignore")
g = G("region70")
C = cfg()["ecostress"]
city = gpd.read_file(D("processed", "aoi.gpkg"), layer="city")
cm = rasterize(city.geometry, out_shape=g.shape, transform=g.transform, fill=0, default_value=1).astype(bool)

# rebuild the overpass table from each saved file's own metadata tags (robust to restarted downloads)
import glob, json as _json
_rows = []
for f in glob.glob(str(D("raw", "ecostress", "x").parent / "2*.tif")):
    try:
        with rasterio.open(f) as ds:
            _rows.append(_json.loads(ds.tags().get("meta", "{}")))
    except Exception:
        print("skip unreadable", f)
ov = pd.DataFrame(_rows)
ov = ov[(ov.kept == True)].copy()
ov = ov[(ov.vza_city_mean <= C["max_view_zenith"]) & (ov.city_valid_frac >= 0.4)]
h = ov.hour_ist


def binname(x):
    if x >= 21 or x < 3:
        return "night"
    if 13 <= x < 16:
        return "afternoon"
    if 9 <= x < 11.5:
        return "morning"
    return "other"


ov["bin"] = h.apply(binname)
ov.to_csv(D("processed", "ecostress", "overpasses_used.csv"), index=False)
print(ov.groupby(["bin"]).size())

SEAS = {"premonsoon": [3, 4, 5], "dry": [12, 1, 2, 3, 4, 5], "all": list(range(1, 13))}
for b in ["night", "afternoon", "morning"]:
    for sname, months in SEAS.items():
        sel = ov[(ov.bin == b) & ov.month.isin(months)]
        if len(sel) < 3:
            continue
        S = []
        for k in sel.key:
            with rasterio.open(D("raw", "ecostress", f"{k}.tif")) as ds:
                a = ds.read(1)
                wat = ds.read(3)
            S.append(a - 273.15)
        S = np.stack(S)
        med = np.nanmedian(np.where(cm[None], S, np.nan).reshape(len(S), -1), axis=1)
        A = S - med[:, None, None]
        A[np.abs(A) > 12] = np.nan
        S = np.where(np.isfinite(A), S, np.nan)
        out = np.stack([np.nanmedian(S, 0), np.nanmedian(A, 0), np.nanpercentile(S, 90, 0), np.isfinite(S).sum(0).astype("float32")])
        write(D("processed", "ecostress", f"eco_{b}_{sname}_region70.tif"), out, g,
              band_names=["lst_c_median", "lst_anom_median", "lst_c_p90", "n_obs"],
              tags={"keys": ",".join(sel.key), "n": len(sel)})
        print(b, sname, "overpasses", len(sel), "city median of composite (C):", round(float(np.nanmedian(out[0][cm])), 2), flush=True)
