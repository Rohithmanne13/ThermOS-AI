"""P5.2: LST retrieval for every kept Landsat scene + aggregation to 100 m / 1 km + method comparison.

Per scene (region30): lst_usgs (C2 L2 ST, single-channel, ASTER-GED emissivity), lst_sc (our RTE single-channel:
USGS per-pixel TRAD/ATRAN/URAD/DRAD + our NDVI-threshold emissivity with JRC water / WorldCover built overrides),
lst_mw (Qin mono-window, tau=ATRAN, T0 = ERA5-Land 2 m air temperature at overpass), emissivity, ndvi, bt10.
Aggregated (area-weighted mean, >=60 % clear) to region100 and region1000.
Outputs: processed/lst/<id>_region30.tif, _region100.tif, _region1000.tif ; processed/lst/scenes_lst.csv
"""
import glob
import json
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
from rasterio.features import rasterize

from thermos.config import D, G
from thermos.io.stac import search, signed
from thermos.lst.retrieval import emissivity_ndvi_thm, single_channel_rte, mono_window, brightness_temperature_from_trad
from thermos.preprocess.indices import ndvi as f_ndvi, mndwi as f_mndwi
from thermos.rio import read_to_grid, write, reproject_array, read

g30, g100, g1000 = G("region30"), G("region100"), G("region1000")
city = gpd.read_file(D("processed", "aoi.gpkg"), layer="city")
cm30 = rasterize(city.geometry, out_shape=g30.shape, transform=g30.transform, fill=0, default_value=1).astype(bool)

# ancillary masks on region30
wc_path = D("processed", "static", "worldcover2021_region30.tif")
if not wc_path.exists():
    it = [signed(i) for i in search("esa-worldcover", bbox=[77.3, 12.7, 77.95, 13.3]) if "2021" in i.id][0]
    write(wc_path, read_to_grid(it.assets["map"].href, g30, resampling="mode", dtype="uint8"), g30, nodata=0, dtype="uint8")
wc = read(wc_path)
built = wc == 50
jrc = read(D("processed", "static", "jrc_gsw_region30.tif"), 1)  # occurrence %
water_perm = np.nan_to_num(jrc, nan=0) >= 50

era = pd.read_parquet(D("processed", "era5", "era5_points_hourly.parquet"))
era = era[era.site == "city_centre"].set_index("time").sort_index()


def t_air_at(utc: pd.Timestamp) -> float:
    s = era["temperature_2m"]
    t = utc.tz_localize(None) if utc.tzinfo else utc
    s = s.dropna()
    ti = pd.DatetimeIndex(s.index).as_unit("ns").asi8        # same time unit (ns) on both sides of the interpolation
    return float(np.interp(pd.Timestamp(t).as_unit("ns").value, ti, s.values)) + 273.15


def agg(a, valid, g_to):
    v = reproject_array(np.where(valid, a, np.nan), g30.transform, g30.crs, g_to, "average")
    f = reproject_array(valid.astype("float32"), g30.transform, g30.crs, g_to, "average")
    v[~(f >= 0.6)] = np.nan
    return v


rows = []
for f in sorted(glob.glob(str(D("raw", "landsat", "x").parent / "L*_T1.tif"))):
    sid = Path(f).stem
    with rasterio.open(f) as ds:
        meta = json.loads(ds.tags()["meta"])
        b = {ds.descriptions[i]: ds.read(i + 1) for i in range(ds.count)}
    out30 = D("processed", "lst", f"{sid}_region30.tif")
    clear = b["clear"] > 0.5
    nd = f_ndvi(b["nir"], b["red"])
    water = water_perm | (f_mndwi(b["green"], b["swir1"]) > 0.15)
    emis = emissivity_ndvi_thm(nd, "b10", water=water, built=built, red=b["red"])
    plat = meta["platform"]
    lst_sc = single_channel_rte(b["trad"], b["atran"], b["urad"], b["drad"], emis, plat)
    bt10 = brightness_temperature_from_trad(b["trad"], plat)
    utc = pd.Timestamp(meta["datetime_utc"])
    t0 = t_air_at(utc)
    lst_mw = mono_window(bt10, emis, b["atran"], t0)
    lst_usgs = b["st_k"]
    v = clear & np.isfinite(lst_usgs) & np.isfinite(lst_sc)
    for a in (lst_sc, lst_mw, lst_usgs, emis, nd, bt10):
        a[~v] = np.nan
    write(out30, np.stack([lst_usgs, lst_sc, lst_mw, emis, nd, bt10]), g30,
          band_names=["lst_usgs", "lst_sc", "lst_mw", "emis_own", "ndvi", "bt10"], tags={"meta": json.dumps(meta)})
    for gname, gg in [("region100", g100), ("region1000", g1000)]:
        arr = np.stack([agg(x, v, gg) for x in (lst_usgs, lst_sc, lst_mw, nd)] +
                       [reproject_array(v.astype("float32"), g30.transform, g30.crs, gg, "average")])
        write(D("processed", "lst", f"{sid}_{gname}.tif"), arr, gg,
              band_names=["lst_usgs", "lst_sc", "lst_mw", "ndvi", "valid_frac"], tags={"meta": json.dumps(meta)})
    vc = v & cm30
    d_sc, d_mw = (lst_sc - lst_usgs)[vc], (lst_mw - lst_usgs)[vc]
    rows.append(dict(id=sid, date=meta["date"], datetime_ist=meta["datetime_ist"], platform=plat,
                     month=int(meta["date"][5:7]), year=int(meta["date"][:4]),
                     city_clear=meta.get("city_clear_frac"), sun_elev=meta["sun_elevation"], sun_az=meta["sun_azimuth"],
                     t_air_k=round(t0, 2), atran_city=float(np.nanmean(np.where(vc, b["atran"], np.nan))),
                     lst_usgs_city=float(np.nanmean(lst_usgs[vc])), lst_sc_city=float(np.nanmean(lst_sc[vc])),
                     lst_mw_city=float(np.nanmean(lst_mw[vc])),
                     bias_sc_usgs=float(np.mean(d_sc)), rmse_sc_usgs=float(np.sqrt(np.mean(d_sc ** 2))),
                     bias_mw_usgs=float(np.mean(d_mw)), rmse_mw_usgs=float(np.sqrt(np.mean(d_mw ** 2))),
                     emis_own_city=float(np.nanmean(emis[vc])), emis_usgs_city=float(np.nanmean(np.where(vc, b["emis_usgs"], np.nan)))))
    print(sid, f"USGS={rows[-1]['lst_usgs_city']-273.15:.2f}C SC={rows[-1]['lst_sc_city']-273.15:.2f}C "
               f"MW={rows[-1]['lst_mw_city']-273.15:.2f}C bias(SC-USGS)={rows[-1]['bias_sc_usgs']:.2f}K", flush=True)

pd.DataFrame(rows).sort_values("date").to_csv(D("processed", "lst", "scenes_lst.csv"), index=False)
