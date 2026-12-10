"""P5.4: MODIS LST (MOD11A2 Terra + MYD11A2 Aqua, v061, 8-day, 1 km) for 2003–2025 on region1000,
plus daily MOD11A1/MYD11A1 for the Landsat acquisition dates (cross-sensor validation).

Stored raw DN-derived physical values + QC so filtering choices stay explicit:
  lst_day/lst_night (K, NaN = not produced), qc_day/qc_night (uint8 bits), view_time_day/night (h, local solar)
Output: processed/modis/modis_11A2_region1000.nc, processed/modis/modis_11A1_landsat_dates.nc
"""
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
import pandas as pd
import xarray as xr

from thermos.config import D, G
from thermos.io.stac import search, signed
from thermos.rio import read_to_grid

g = G("region1000")
BBOX = [77.30, 12.70, 77.95, 13.30]
VARS = [("LST_Day_1km", "lst_day", 0.02), ("QC_Day", "qc_day", 1), ("Day_view_time", "view_time_day", 0.1),
        ("LST_Night_1km", "lst_night", 0.02), ("QC_Night", "qc_night", 1), ("Night_view_time", "view_time_night", 0.1)]


def read_item(it):
    it = signed(it)
    out = {}
    for asset, name, sc in VARS:
        a = read_to_grid(it.assets[asset].href, g, resampling="nearest", dtype="float32")
        if name.startswith("lst"):
            a = np.where(a > 0, a * sc, np.nan)
        elif name.startswith("view"):
            a = np.where(a < 255, a * sc, np.nan)
        out[name] = a.astype("float32")
    return it.id, it.datetime, out


def run(collection, datetime, items=None):
    items = items or search(collection, bbox=BBOX, datetime=datetime)
    items = [i for i in items if "h25v07" in i.id]
    print(collection, len(items), "items", flush=True)
    recs = []
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = [ex.submit(read_item, i) for i in items]
        for k, f in enumerate(as_completed(futs), 1):
            try:
                recs.append(f.result())
            except Exception as e:
                print("fail", repr(e)[:150], flush=True)
            if k % 200 == 0:
                print(k, flush=True)
    recs.sort(key=lambda r: (r[1], r[0]))
    ids = [r[0] for r in recs]
    plat = np.array(["terra" if i.startswith("MOD") else "aqua" for i in ids])
    t = pd.to_datetime([r[1] for r in recs]).tz_localize(None)
    xs, ys = g.xy()
    ds = xr.Dataset({k: (("obs", "y", "x"), np.stack([r[2][k] for r in recs])) for _, k, _ in VARS},
                    coords=dict(obs=np.arange(len(recs)), time=("obs", t), platform=("obs", plat), item=("obs", ids),
                                x=xs[0], y=ys[:, 0]))
    ds.attrs.update(crs=g.crs, grid=g.name, source=collection)
    return ds


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "8day"
    if which == "8day":
        out = D("processed", "modis", "modis_11A2_region1000.nc")
        parts = []
        for y0, y1 in [(2003, 2008), (2009, 2014), (2015, 2020), (2021, 2025)]:
            parts.append(run("modis-11A2-061", f"{y0}-01-01/{y1}-12-31"))
        ds = xr.concat(parts, "obs")
        ds["obs"] = np.arange(ds.sizes["obs"])
        ds.to_netcdf(out, encoding={v: {"zlib": True} for v in ds.data_vars})
        print("wrote", out, ds.sizes, flush=True)
    else:  # daily for Landsat dates
        sc = pd.read_csv(D("raw", "landsat", "scenes.csv"))
        sc = sc[sc.kept == True]
        items = []
        for d in sorted(set(sc.date)):
            items += search("modis-11A1-061", bbox=BBOX, datetime=f"{d}/{d}")
        ds = run("modis-11A1-061", None, items=items)
        out = D("processed", "modis", "modis_11A1_landsat_dates.nc")
        ds.to_netcdf(out, encoding={v: {"zlib": True} for v in ds.data_vars})
        print("wrote", out, ds.sizes)
