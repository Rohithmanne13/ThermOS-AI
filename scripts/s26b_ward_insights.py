"""Ward-level insights for the website (ward report "what cools this ward now" + "improve this ward").

Outputs (app/static/data/):
  ward_effects.json   per ward: mean SHAP contribution (°C, vs a typical Bengaluru 100 m cell) of factor groups, day & night
  ward_options.parquet per ward, intervention type and level: units, cost, predicted ward-mean and best-cell ΔLST + unit locations
  bluegreen.geojson   lakes (>= 2 ha) and parks (>= 1 ha) with their measured cooling intensity and reach (E12)
"""
import json

import geopandas as gpd
import numpy as np
import pandas as pd
from pyproj import Transformer

from thermos.config import D, G, REPO

APPD = REPO / "app" / "static" / "data"
DD = D("processed", "drivers")
c100 = G("city100")
GROUPS = {
    "trees": ["canopy_cover", "canopy_cover_300m", "canopy_cover_500m", "canopy_h_tree", "ndvi"],
    "water": ["water_frac", "water_frac_500m", "dist_water_m", "mndwi"],
    "parks": ["dist_park_m"],
    "buildings": ["bldg_h_mean", "bldg_vol", "bldg_frac", "svf", "shadow_frac", "irr_morning"],
    "paving": ["imperv", "ndbi"],
    "reflectivity": ["albedo"],
    "terrain": ["elev", "tpi"],
}


def effects():
    df = pd.read_parquet(DD / "table_city100.parquet")
    feats = json.load(open(DD / "features.json"))
    out = {}
    for t in ["lst_day", "lst_night"]:
        V = np.load(DD / f"shap_{t}.npy")
        d = df.dropna(subset=[t]).reset_index(drop=True)
        g = pd.DataFrame({k: V[:, [feats.index(f) for f in fs if f in feats]].sum(1) for k, fs in GROUPS.items()})
        g["wid"] = d.wid.values
        m = g[g.wid > 0].groupby("wid").mean()
        for wid, r in m.iterrows():
            out.setdefault(int(wid), {})[t] = {k: round(float(v), 3) for k, v in r.items()}
    # context: ward canopy / water proximity for plain-language sentences
    ctx = df[df.wid > 0].groupby("wid").agg(dist_water=("dist_water_m", "median"), dist_park=("dist_park_m", "median"),
                                            canopy=("canopy_cover", "mean"), imperv=("imperv", "mean"), n_cells=("row", "size"))
    for wid, r in ctx.iterrows():
        out.setdefault(int(wid), {})["context"] = {k: round(float(v), 3) for k, v in r.items()}
    json.dump(out, open(APPD / "ward_effects.json", "w"))
    print("ward_effects", len(out))
    return ctx


def options(ctx):
    B = pd.read_parquet(D("processed", "optim", "benefits.parquet"))
    B = B[B.wid > 0].copy()
    tr = Transformer.from_crs(c100.crs, "EPSG:4326", always_xy=True)
    B["lon"], B["lat"] = tr.transform(c100.x0 + (B.col.values + 0.5) * 100, c100.y1 - (B.row.values + 0.5) * 100)
    n = ctx.n_cells.reindex(B.wid).values
    # ward-mean change ≈ sum of each unit's neighbourhood ΔT over the ward's 100 m cells (additive approximation)
    B["dT_day_ward"], B["dT_night_ward"] = B.dT_day_sum / n, B.dT_night_sum / n
    keep = ["wid", "type", "level", "unit", "lon", "lat", "cost", "dT_day_sum", "dT_night_sum", "dT_day_ward", "dT_night_ward", "benefit"]
    B[keep].to_parquet(APPD / "ward_options.parquet", index=False)
    print("ward_options rows", len(B))


def bluegreen():
    osm = D("processed", "osm", "osm.gpkg")
    aoi = D("processed", "aoi.gpkg")
    parks = gpd.read_file(osm, layer="parks"); parks = parks[parks.area >= 1e4].copy(); parks["kind"] = "park"
    water = gpd.read_file(osm, layer="water"); water = water[water.area >= 2e4].copy(); water["kind"] = "lake"
    city = gpd.read_file(aoi, layer="city").geometry.iloc[0]
    bg = pd.concat([parks, water])[["kind", "name", "geometry"]]
    bg = bg[bg.intersects(city)].reset_index(drop=True)          # identical selection/order to s24 cooling() -> ids match
    st = pd.read_csv(REPO / "reports" / "tables" / "park_lake_cooling.csv")
    bg = bg.reset_index().rename(columns={"index": "id"}).merge(st.drop(columns=["kind", "name"]), on="id", how="left")
    bg["geometry"] = bg.geometry.simplify(4)
    bg = bg.to_crs(4326)
    cols = ["id", "kind", "name", "area_ha", "day_cooling_intensity_k", "day_cooling_distance_m", "night_cooling_intensity_k", "geometry"]
    for c in cols[3:-1]:
        bg[c] = bg[c].astype(float).round(2)
    bg["name"] = bg["name"].fillna("")
    bg[cols].to_file(APPD / "bluegreen.geojson", driver="GeoJSON", COORDINATE_PRECISION=6)
    print("bluegreen", len(bg), bg.kind.value_counts().to_dict())


if __name__ == "__main__":
    ctx = effects()
    options(ctx)
    bluegreen()
