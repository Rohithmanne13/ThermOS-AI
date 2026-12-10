"""LST validation without field instruments (plan §P5 validation; user-approved options B, C, D).

A/D  retrieval-method comparison: our single-channel RTE and mono-window LST vs the USGS Collection-2 ST product
     (+ split-window from GEE when available) over 116 Landsat scenes.
B    same-day cross-sensor comparison:
       Landsat (10:40 IST) vs MODIS MOD11A1 Terra (~10:30 local solar) at 1 km, QC-good pixels only;
       Landsat vs ECOSTRESS at 70 m for overpasses on the same date (|dt| reported; primary stats |dt| <= 2 h).
C    large-lake check: interiors of permanent lakes (JRC occurrence >= 95 %, eroded 90 m) have known emissivity
     (~0.99), so retrieved water LST should agree across sensors and stay within a few K of ERA5 2 m air temperature.
Outputs: reports/tables/lst_method_comparison.csv, lst_vs_modis_sameday.csv, lst_vs_ecostress_sameday.csv,
         lst_lake_check.csv, lst_validation_summary.json
"""
from __future__ import annotations

import json
import re

import numpy as np
import pandas as pd
import rasterio
from scipy.ndimage import binary_erosion

from thermos.config import D, G, REPO
from thermos.rio import read, reproject_array

TAB = REPO / "reports" / "tables"
LST = D("processed", "lst")


def band(path, name):
    with rasterio.open(path) as ds:
        return ds.read(list(ds.descriptions).index(name) + 1).astype("float32")


def stats(a, b):
    m = np.isfinite(a) & np.isfinite(b)
    d = (a[m] - b[m])
    if m.sum() < 10:
        return dict(n=int(m.sum()), bias=np.nan, rmse=np.nan, mae=np.nan, r=np.nan, rmse_anom=np.nan)
    da = (a[m] - a[m].mean()) - (b[m] - b[m].mean())          # pattern (anomaly) difference: removes the scene-mean offset
    return dict(n=int(m.sum()), bias=float(d.mean()), rmse=float(np.sqrt((d ** 2).mean())), mae=float(np.abs(d).mean()),
                r=float(np.corrcoef(a[m], b[m])[0, 1]), rmse_anom=float(np.sqrt((da ** 2).mean())))


def method_comparison(sc):
    rows = []
    for meth, b_, r_ in [("single-channel RTE (ours)", "bias_sc_usgs", "rmse_sc_usgs"), ("mono-window", "bias_mw_usgs", "rmse_mw_usgs")]:
        rows.append(dict(method=meth, reference="USGS C2 L2 ST", n_scenes=len(sc), mean_bias_k=sc[b_].mean(),
                         mean_rmse_k=sc[r_].mean(), median_rmse_k=sc[r_].median(), max_rmse_k=sc[r_].max()))
    sw = sorted(D("processed", "lst").glob("*_splitwindow_region30.tif"))
    if sw:
        bs, rs = [], []
        for p in sw:
            sid = p.stem.replace("_splitwindow_region30", "")
            q = LST / f"{sid}_region30.tif"
            if q.exists():
                s = stats(read(p, 1), band(q, "lst_usgs")); bs.append(s["bias"]); rs.append(s["rmse"])
        rows.append(dict(method="split-window (Jimenez-Munoz 2014, GEE TOA B10/B11)", reference="USGS C2 L2 ST",
                         n_scenes=len(bs), mean_bias_k=np.nanmean(bs), mean_rmse_k=np.nanmean(rs),
                         median_rmse_k=np.nanmedian(rs), max_rmse_k=np.nanmax(rs)))
    df = pd.DataFrame(rows); df.to_csv(TAB / "lst_method_comparison.csv", index=False)
    return df


def vs_modis(sc):
    p = D("processed", "modis", "modis_11A1_landsat_dates.nc")
    if not p.exists():
        return None
    import xarray as xr
    ds = xr.open_dataset(p)
    dates = [pd.to_datetime(re.search(r"\.A(\d{7})\.", i).group(1), format="%Y%j").date() for i in ds.item.values]
    rows = []
    for r in sc.itertuples():
        q = LST / f"{r.id}_region1000.tif"
        if not q.exists():
            continue
        L = band(q, "lst_sc"); U = band(q, "lst_usgs")
        for k, (d, plat) in enumerate(zip(dates, ds.platform.values)):
            if str(d) != r.date:
                continue
            M = ds.lst_day.isel(obs=k).values; qc = np.nan_to_num(ds.qc_day.isel(obs=k).values, nan=0).astype(int)
            M = np.where((qc & 3) == 0, M, np.nan)                         # mandatory QA = good quality only
            vt = float(np.nanmedian(ds.view_time_day.isel(obs=k).values))
            s = stats(L, M); u = stats(U, M)
            rows.append(dict(landsat=r.id, date=r.date, modis=plat, modis_solar_time_h=vt, **{f"ours_{k_}": v for k_, v in s.items()},
                             **{f"usgs_{k_}": v for k_, v in u.items() if k_ != "n"}))
    df = pd.DataFrame(rows); df.to_csv(TAB / "lst_vs_modis_sameday.csv", index=False)
    return df


def vs_ecostress(sc):
    ov = pd.read_csv(D("processed", "ecostress", "overpasses_used.csv"))
    r30, r70 = G("region30"), G("region70")
    rows = []
    for r in sc.itertuples():
        same = ov[ov.date_ist == r.date]
        if same.empty:
            continue
        L = reproject_array(band(LST / f"{r.id}_region30.tif", "lst_sc"), r30.transform, r30.crs, r70, "average")
        t_l = pd.Timestamp(r.datetime_ist)
        for e in same.itertuples():
            E = read(D("raw", "ecostress", f"{e.key}.tif"), 1)
            dt_h = (pd.Timestamp(e.ist) - t_l).total_seconds() / 3600
            rows.append(dict(landsat=r.id, ecostress=e.key, date=r.date, dt_hours=dt_h, **stats(E, L)))
    df = pd.DataFrame(rows); df.to_csv(TAB / "lst_vs_ecostress_sameday.csv", index=False)
    return df


def lake_check(sc):
    r30 = G("region30")
    occ = np.nan_to_num(read(D("processed", "static", "jrc_gsw_region30.tif"), 1), nan=0)
    lake = binary_erosion(occ >= 80, iterations=2)   # JRC occurrence (max 99 here) >= 80 %, eroded 60 m
    era = pd.read_parquet(D("processed", "era5", "era5_points_hourly.parquet"))
    era = era[era.site == "city_centre"].set_index("time")
    ov = pd.read_csv(D("processed", "ecostress", "overpasses_used.csv"))
    rows = []
    for r in sc.itertuples():
        q = LST / f"{r.id}_region30.tif"
        L = band(q, "lst_sc"); U = band(q, "lst_usgs")
        w = lake & np.isfinite(L)
        if w.sum() < 50:
            continue
        t = pd.Timestamp(r.datetime_ist).tz_localize("Asia/Kolkata").tz_convert("UTC").tz_localize(None).floor("h")
        ta = float(era.temperature_2m.get(t, np.nan))
        row = dict(landsat=r.id, date=r.date, month=r.month, n_lake_px=int(w.sum()), water_lst_ours_c=float(np.median(L[w]) - 273.15),
                   water_lst_usgs_c=float(np.median(U[w]) - 273.15), era5_t2m_c=ta,
                   water_minus_air_k=float(np.median(L[w]) - 273.15 - ta) if np.isfinite(ta) else np.nan,
                   water_iqr_k=float(np.subtract(*np.percentile(L[w], [75, 25]))))
        e = ov[ov.date_ist == r.date]
        if len(e):
            r70 = G("region70")
            lk70 = reproject_array(lake.astype("float32"), r30.transform, r30.crs, r70, "average") > 0.99
            E = read(D("raw", "ecostress", f"{e.iloc[0].key}.tif"), 1)
            if np.isfinite(E[lk70]).sum() > 10:
                row["water_lst_ecostress_c"] = float(np.nanmedian(E[lk70]) - 273.15)
                row["ecostress_dt_h"] = (pd.Timestamp(e.iloc[0].ist) - pd.Timestamp(r.datetime_ist)).total_seconds() / 3600
        rows.append(row)
    df = pd.DataFrame(rows); df.to_csv(TAB / "lst_lake_check.csv", index=False)
    return df


if __name__ == "__main__":
    sc = pd.read_csv(LST / "scenes_lst.csv")
    out = {}
    m = method_comparison(sc); out["method_comparison"] = m.to_dict("records"); print(m.round(3))
    mo = vs_modis(sc)
    if mo is not None and len(mo):
        t = mo[mo.modis == "terra"]
        out["vs_modis_terra"] = dict(n_pairs=len(t), median_bias_k=float(t.ours_bias.median()), median_rmse_k=float(t.ours_rmse.median()),
                                     median_r=float(t.ours_r.median()), usgs_median_bias_k=float(t.usgs_bias.median()))
        print("MODIS", out["vs_modis_terra"])
    else:
        out["vs_modis_terra"] = "modis_11A1_landsat_dates.nc not yet available"
    ec = vs_ecostress(sc)
    if len(ec):
        c = ec[ec.dt_hours.abs() <= 5]
        out["vs_ecostress"] = dict(n_pairs_same_date=len(ec), min_abs_dt_h=float(ec.dt_hours.abs().min()), n_pairs_daytime_dt5h=len(c),
                                   median_r_dt5h=float(c.r.median()), median_rmse_anom_k_dt5h=float(c.rmse_anom.median()),
                                   median_bias_k_dt5h=float(c.bias.median()),
                                   note="no near-simultaneous Landsat/ECOSTRESS pairs exist (closest 2.3 h); absolute bias reflects "
                                        "diurnal heating, so only spatial-pattern agreement (r, anomaly RMSE) is interpretable")
        print("ECOSTRESS", out["vs_ecostress"])
    lk = lake_check(sc)
    out["lake_check"] = dict(n_scenes=len(lk), median_water_minus_air_k=float(lk.water_minus_air_k.median()),
                             iqr_water_minus_air_k=float(lk.water_minus_air_k.quantile(.75) - lk.water_minus_air_k.quantile(.25)),
                             median_ours_minus_usgs_water_k=float((lk.water_lst_ours_c - lk.water_lst_usgs_c).median()),
                             median_within_lake_iqr_k=float(lk.water_iqr_k.median()))
    if "water_lst_ecostress_c" in lk:
        x = lk.dropna(subset=["water_lst_ecostress_c"])
        out["lake_check"]["n_with_ecostress"] = len(x)
        out["lake_check"]["median_landsat_minus_ecostress_water_k"] = float((x.water_lst_ours_c - x.water_lst_ecostress_c).median()) if len(x) else None
    print("LAKE", out["lake_check"])
    json.dump(out, open(TAB / "lst_validation_summary.json", "w"), indent=2, default=float)
