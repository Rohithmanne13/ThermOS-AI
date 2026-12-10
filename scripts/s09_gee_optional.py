"""Optional Google Earth Engine extras (run after `earthengine authenticate` + `earthengine set_project <id>`).

  splitwindow : Landsat 8/9 Collection-2 TOA B10/B11 brightness temperatures for the focal scenes -> split-window LST
                (Jiménez-Muñoz et al. 2014) with our emissivities + ERA5 water vapour; compared with single-channel
  dynworld    : Dynamic World V1 built/tree probabilities (pre-monsoon 2024 mean) for the city at 10 m
  cloudscore  : Sentinel-2 Cloud Score+ masked median (pre-monsoon 2024) for comparison with the SCL-masked composite
  globallcz   : Demuzere et al. (2022) global LCZ map (LCZ_Filter) for the city at 100 m (benchmark for our CNN)
Each export is downloaded with ee.Image.getDownloadURL in tiles (no Drive needed).
Usage: s09_gee_optional.py [splitwindow|dynworld|cloudscore|globallcz|all]
"""
import io
import json
import sys
import zipfile

import numpy as np
import pandas as pd
import requests
import rasterio

from thermos.config import D, G, REPO
from thermos.rio import write, read, reproject_array

TAB = REPO / "reports" / "tables"


def init():
    import ee
    cred = json.load(open(__import__("os").path.expanduser("~/.config/earthengine/credentials")))
    ee.Initialize(project=cred.get("project"))
    return ee


def download(ee, img, grid, name, scale=None):
    """Pull an ee.Image onto `grid` exactly (crs + affine) with ee.data.computePixels, in tiles under the 48 MB limit."""
    bands = img.bandNames().getInfo()
    img = img.toFloat()
    out = np.full((len(bands), grid.height, grid.width), np.nan, "float32")
    T = 512
    for r0 in range(0, grid.height, T):
        for c0 in range(0, grid.width, T):
            h, w = min(T, grid.height - r0), min(T, grid.width - c0)
            x0, y1 = grid.x0 + c0 * grid.res, grid.y1 - r0 * grid.res
            req = {"expression": img, "fileFormat": "NUMPY_NDARRAY",
                   "grid": {"dimensions": {"width": w, "height": h},
                            "affineTransform": {"scaleX": grid.res, "shearX": 0, "translateX": x0,
                                                "shearY": 0, "scaleY": -grid.res, "translateY": y1},
                            "crsCode": grid.crs}}
            for k in range(4):
                try:
                    arr = ee.data.computePixels(req)
                    break
                except Exception:
                    if k == 3:
                        raise
                    import time; time.sleep(5 * (k + 1))
            for i, b in enumerate(bands):
                out[i, r0:r0 + h, c0:c0 + w] = arr[b]
    return out


def splitwindow():
    ee = init()
    from thermos.lst.retrieval import split_window, emissivity_ndvi_thm, EMIS
    sc = pd.read_csv(D("processed", "lst", "scenes_lst.csv"))
    foc = sc[sc.month.isin([3, 4, 5]) & sc.year.isin([2023, 2024, 2025]) & (sc.city_clear >= 0.7)]
    era = pd.read_parquet(D("processed", "era5", "era5_points_hourly.parquet"))
    era = era[era.site == "city_centre"].set_index("time").sort_index()
    g = G("region30")
    rows = []
    for r in foc.itertuples():
        coll = "LANDSAT/LC09/C02/T1_TOA" if "LC09" in r.id else "LANDSAT/LC08/C02/T1_TOA"
        # TOA product IDs carry a processing date the L2 ID lacks: match by acquisition date + WRS path/row instead
        d0 = pd.Timestamp(r.date)
        col = (ee.ImageCollection(coll).filterDate(str(d0.date()), str((d0 + pd.Timedelta(days=1)).date()))
               .filter(ee.Filter.eq("WRS_PATH", 144)).filter(ee.Filter.eq("WRS_ROW", 51)))
        if col.size().getInfo() == 0:
            print("no TOA scene for", r.id, flush=True); continue
        img = col.first()
        bt = download(ee, ee.Image(img).select(["B10", "B11"]), g, r.id)
        with rasterio.open(D("processed", "lst", f"{r.id}_region30.tif")) as ds:
            nd = ds.read(5); lst_sc = ds.read(2)
        e10 = emissivity_ndvi_thm(nd, "b10"); e11 = emissivity_ndvi_thm(nd, "b11")
        t = pd.Timestamp(r.datetime_ist) - pd.Timedelta(hours=5, minutes=30)
        _wv = era["total_column_integrated_water_vapour"].dropna()
        _ti = pd.DatetimeIndex(_wv.index).as_unit("ns").asi8          # same time unit (ns) on both sides of the interpolation
        w = float(np.interp(pd.Timestamp(t).as_unit("ns").value, _ti, _wv.values)) / 10.0   # kg m-2 -> g cm-2
        sw = split_window(bt[0], bt[1], e10, e11, w)
        write(D("processed", "lst", f"{r.id}_splitwindow_region30.tif"), sw, g)
        d = (sw - lst_sc)[np.isfinite(sw) & np.isfinite(lst_sc)]
        rows.append(dict(id=r.id, wv_gcm2=w, bias_sw_minus_sc=float(d.mean()), rmse_sw_sc=float(np.sqrt((d ** 2).mean()))))
        print(rows[-1], flush=True)
    pd.DataFrame(rows).to_csv(TAB / "lst_splitwindow_vs_singlechannel.csv", index=False)


def dynworld():
    ee = init()
    g = G("city10")
    dw = ee.ImageCollection("GOOGLE/DYNAMICWORLD/V1").filterDate("2024-03-01", "2024-06-01") \
        .filterBounds(ee.Geometry.Rectangle(list(g.bounds), g.crs, False)).select(["built", "trees", "water", "bare", "grass", "crops"]).mean()
    a = download(ee, dw, g, "dw")
    write(D("processed", "static", "dynamicworld_pm2024_city10.tif"), a, g, band_names=["built", "trees", "water", "bare", "grass", "crops"])


def cloudscore():
    ee = init()
    g = G("city10")
    cs = ee.ImageCollection("GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED")
    s2 = ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED").filterDate("2024-03-01", "2024-06-01") \
        .filterBounds(ee.Geometry.Rectangle(list(g.bounds), g.crs, False)).linkCollection(cs, ["cs_cdf"]) \
        .map(lambda im: im.select(["B2", "B3", "B4", "B8", "B11", "B12"]).updateMask(im.select("cs_cdf").gte(0.60)).divide(10000))
    a = download(ee, s2.median(), g, "cs")
    write(D("processed", "s2", "s2_pm2024_cloudscoreplus_city10.tif"), a, g, band_names=["blue", "green", "red", "nir", "swir1", "swir2"])


def globallcz():
    ee = init()
    g = G("city100")
    l = ee.ImageCollection("RUB/RUBCLIM/LCZ/global_lcz_map/latest").mosaic().select("LCZ_Filter")
    a = download(ee, l, g, "lcz")
    write(D("processed", "lcz", "lcz_global_demuzere_city100.tif"), a[0].astype("uint8"), g, nodata=0, dtype="uint8")
    ours = read(D("processed", "lcz", "lcz_cnn_city100.tif"))
    m = (ours > 0) & (a[0] > 0)
    from thermos.classify.accuracy import lcz_metrics
    from thermos.classify.lcz import similarity_weights
    json.dump(lcz_metrics(a[0][m].astype(int), ours[m].astype(int), similarity_weights()), open(TAB / "lcz_vs_global_map.json", "w"), indent=2)


if __name__ == "__main__":
    w = sys.argv[1] if len(sys.argv) > 1 else "all"
    for name, fn in [("splitwindow", splitwindow), ("dynworld", dynworld), ("cloudscore", cloudscore), ("globallcz", globallcz)]:
        if w in (name, "all"):
            try:
                fn()
            except Exception as e:
                print(name, "failed:", repr(e)[:300])
