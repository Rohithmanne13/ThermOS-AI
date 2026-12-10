"""OSM areas where trees / lakes cannot be placed (airfields, rail lines, stadiums, tracks) -> osm.gpkg layer 'no_go'."""
import geopandas as gpd
import osmnx as ox

from thermos.config import D

ox.settings.requests_timeout = 600
ox.settings.overpass_url = "https://maps.mail.ru/osm/tools/overpass/api"
ox.settings.overpass_rate_limit = False
ox.settings.cache_folder = str(D("raw", "osm", "cache", "x").parent)
city = gpd.read_file(D("processed", "aoi.gpkg"), layer="city_buf2k").to_crs(4326).geometry.iloc[0]
g = ox.features_from_polygon(city, tags={"aeroway": ["aerodrome", "runway", "taxiway", "apron", "helipad"],
                                         "railway": ["rail", "light_rail", "subway", "platform"],
                                         "leisure": ["stadium", "track", "sports_centre"]})
g = g.reset_index()
keep = [c for c in ["element", "id", "name", "aeroway", "railway", "leisure", "geometry"] if c in g.columns]
g = g[keep]
for c in keep:
    if c != "geometry":
        g[c] = g[c].astype(str)
g.to_file(D("processed", "osm", "osm.gpkg"), layer="no_go", driver="GPKG")
print(len(g), {k: int((g[k] != "nan").sum()) for k in ["aeroway", "railway", "leisure"] if k in g})
