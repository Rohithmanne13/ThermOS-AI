"""P5.4 / P6.5: MODIS day–night SUHI climatology, diurnal picture and 2003–2025 trends (RQ1).

QC: keep mandatory-QA = 00 (good) or (01 and LST error <= 2 K).
Urban 1-km cells: >= 50 % inside the GBA boundary and WorldCover built-up >= 30 %.
Rural reference: cells in the 2–12 km ring with built-up < 10 %, water < 10 %, |elev − urban median| <= 50 m.
Outputs (processed/modis/): suhii_obs.csv, suhii_season_year.csv, suhii_trends.csv, view_time_drift.csv,
                            clim_<season>_<platform>_<daynight>_region1000.tif
"""
import warnings

import numpy as np
import pandas as pd
import geopandas as gpd
import pymannkendall as mk
import xarray as xr
from rasterio.features import rasterize

from thermos.config import D, G, cfg
from thermos.rio import read, write, block_reduce, reproject_array

warnings.simplefilter("ignore")
g = G("region1000")
ds = xr.open_dataset(D("processed", "modis", "modis_11A2_region1000.nc"))
# MODIS STAC items carry start/end datetimes only -> composite start date from the item id (e.g. MOD11A2.A2024105...)
_ids = [str(i) for i in ds.item.values]
ds = ds.assign_coords(time=("obs", pd.to_datetime([f"{i.split('.')[1][1:5]}-01-01" for i in _ids]) +
                                   pd.to_timedelta([int(i.split('.')[1][5:8]) - 1 for i in _ids], unit="D")))

aoi = D("processed", "aoi.gpkg")
city = gpd.read_file(aoi, layer="city")
ring = gpd.read_file(aoi, layer="rural_ring")
g100 = G("region100")
cityfrac = block_reduce(rasterize(city.geometry, out_shape=g100.shape, transform=g100.transform, fill=0, default_value=1).astype("float32"), 10, np.nanmean, 0)
ringfrac = block_reduce(rasterize(ring.geometry, out_shape=g100.shape, transform=g100.transform, fill=0, default_value=1).astype("float32"), 10, np.nanmean, 0)
wc = read(D("processed", "static", "worldcover2021_frac_region100.tif"), None) if False else None
import rasterio
with rasterio.open(D("processed", "static", "worldcover2021_frac_region100.tif")) as s:
    names = list(s.descriptions)
    built100 = s.read(names.index("wc50") + 1)
    water100 = s.read(names.index("wc80") + 1)
built = block_reduce(built100, 10, np.nanmean, 0)
water = block_reduce(water100, 10, np.nanmean, 0)
dem = block_reduce(read(D("processed", "static", "dem_region100.tif")), 10, np.nanmean, 0)
urban = (cityfrac >= 0.5) & (built >= 0.30)
zu = np.nanmedian(dem[urban])
rural = (ringfrac >= 0.5) & (built < 0.10) & (water < 0.10) & (np.abs(dem - zu) <= 50)
print("urban cells", urban.sum(), "rural cells", rural.sum(), "urban median elev", round(zu, 1))
write(D("processed", "modis", "urban_rural_mask_region1000.tif"), (urban * 1 + rural * 2).astype("float32"), g,
      band_names=["1=urban,2=rural"])


def qc_ok(qc):
    # QC == 0 (best quality) is stored as nodata in the COGs, so NaN QC on a produced LST pixel means "good"
    q = np.nan_to_num(qc, nan=0).astype("uint8")
    mand = q & 0b11
    err = (q >> 6) & 0b11
    return (mand == 0) | ((mand == 1) & (err <= 1))


rows = []
for dn in ["day", "night"]:
    L = ds[f"lst_{dn}"].values - 273.15
    ok = qc_ok(ds[f"qc_{dn}"].values) & np.isfinite(L)
    L = np.where(ok, L, np.nan)
    vt = ds[f"view_time_{dn}"].values
    for k in range(L.shape[0]):
        u, r = L[k][urban], L[k][rural]
        if np.isfinite(u).mean() < 0.6 or np.isfinite(r).mean() < 0.6:
            continue
        rows.append(dict(time=pd.Timestamp(ds.time.values[k]), platform=str(ds.platform.values[k]), daynight=dn,
                         lst_urban=np.nanmean(u), lst_rural=np.nanmean(r), suhii=np.nanmean(u) - np.nanmean(r),
                         view_time=np.nanmedian(vt[k][urban])))
obs = pd.DataFrame(rows)
obs["year"], obs["month"] = obs.time.dt.year, obs.time.dt.month
SEAS = {m: s for s, ms in cfg()["seasons"].items() for m in ms}
obs["season"] = obs.month.map(SEAS)
obs.to_csv(D("processed", "modis", "suhii_obs.csv"), index=False)

sy = obs.groupby(["platform", "daynight", "season", "year"]).agg(suhii=("suhii", "mean"), lst_urban=("lst_urban", "mean"),
                                                                   lst_rural=("lst_rural", "mean"), n=("suhii", "size"),
                                                                   view_time=("view_time", "median")).reset_index()
sy.to_csv(D("processed", "modis", "suhii_season_year.csv"), index=False)

tr = []
for (p, dn, s), d in sy.groupby(["platform", "daynight", "season"]):
    d = d.sort_values("year")
    for var in ["suhii", "lst_urban", "lst_rural"]:
        if len(d) >= 8:
            r = mk.original_test(d[var].values)
            tr.append(dict(platform=p, daynight=dn, season=s, variable=var, n_years=len(d), trend=r.trend, p=r.p,
                           sen_slope_per_decade=r.slope * 10, mean=d[var].mean()))
pd.DataFrame(tr).to_csv(D("processed", "modis", "suhii_trends.csv"), index=False)

obs.groupby(["platform", "daynight", "year"]).view_time.median().reset_index().to_csv(
    D("processed", "modis", "view_time_drift.csv"), index=False)

# climatology maps (2019–2025), per season x platform x day/night
t = pd.to_datetime(ds.time.values)
for dn in ["day", "night"]:
    L = ds[f"lst_{dn}"].values - 273.15
    L = np.where(qc_ok(ds[f"qc_{dn}"].values), L, np.nan)
    for s, months in cfg()["seasons"].items():
        for p in ["terra", "aqua"]:
            sel = (t.year >= 2019) & np.isin(t.month, months) & (ds.platform.values == p)
            if sel.sum() == 0:
                continue
            m = np.nanmean(L[sel], 0)
            n = np.isfinite(L[sel]).sum(0).astype("float32")
            write(D("processed", "modis", f"clim_{s}_{p}_{dn}_region1000.tif"), np.stack([m, n]), g,
                  band_names=["lst_c_mean", "n_obs"])
summ = obs[obs.year >= 2019].groupby(["platform", "daynight", "season"]).suhii.agg(["mean", "std", "count"]).round(2)
print(summ)
summ.to_csv(D("processed", "modis", "suhii_summary_2019_2025.csv"))
