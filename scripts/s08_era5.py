"""P1: ERA5-Land (2 m air temperature, humidity, radiation, wind) and ERA5 column water vapour, hourly,
via the Open-Meteo historical archive (ERA5/ERA5-Land reanalysis; no account needed).

  * city-centre point and a rural-ring point, 2014-01-01 .. 2025-12-31 (all hours)
  * a 0.1° grid of points over the region for 2023-2025 (spatial air-temperature context, E13)
Output: processed/era5/era5_points_hourly.parquet, processed/era5/era5_grid_2023_2025.parquet
"""
import time

import numpy as np
import pandas as pd
import requests

from thermos.config import D

API = "https://archive-api.open-meteo.com/v1/archive"
VARS_L = "temperature_2m,relative_humidity_2m,dew_point_2m,shortwave_radiation,wind_speed_10m,soil_temperature_0_to_7cm"


def get(lat, lon, start, end, hourly, model):
    for k in range(5):
        try:
            r = requests.get(API, params=dict(latitude=lat, longitude=lon, start_date=start, end_date=end,
                                              hourly=hourly, models=model, timezone="GMT"), timeout=300)
            r.raise_for_status()
            js = r.json()
            js = js if isinstance(js, list) else [js]
            out = []
            for j in js:
                df = pd.DataFrame(j["hourly"])
                df["lat"], df["lon"] = j["latitude"], j["longitude"]
                out.append(df)
            return pd.concat(out)
        except Exception as e:
            print("retry", k, repr(e)[:120], flush=True)
            time.sleep(10 * (k + 1))
    raise RuntimeError("open-meteo failed")


pts = {"city_centre": (12.97, 77.59), "rural_ring_w": (12.95, 77.35)}
frames = []
for name, (la, lo) in pts.items():
    for y0, y1 in [(2014, 2017), (2018, 2021), (2022, 2025)]:
        a = get(la, lo, f"{y0}-01-01", f"{y1}-12-31", VARS_L, "era5_land")
        w = get(la, lo, f"{y0}-01-01", f"{y1}-12-31", "total_column_integrated_water_vapour", "era5")
        a = a.merge(w[["time", "total_column_integrated_water_vapour"]], on="time", how="left")
        a["site"] = name
        frames.append(a)
        print(name, y0, y1, len(a), flush=True)
df = pd.concat(frames)
df["time"] = pd.to_datetime(df["time"])
df.to_parquet(D("processed", "era5", "era5_points_hourly.parquet"))

lats = np.round(np.arange(12.75, 13.26, 0.1), 2)
lons = np.round(np.arange(77.35, 77.86, 0.1), 2)
LA, LO = np.meshgrid(lats, lons)
g = get(",".join(map(str, LA.ravel())), ",".join(map(str, LO.ravel())), "2023-01-01", "2025-12-31",
        "temperature_2m,relative_humidity_2m", "era5_land")
g["time"] = pd.to_datetime(g["time"])
g.to_parquet(D("processed", "era5", "era5_grid_2023_2025.parquet"))
print("grid", g.shape)
