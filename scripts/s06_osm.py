"""P1: OpenStreetMap layers for the region (osmnx / Overpass). © OpenStreetMap contributors, ODbL.

Layers in processed/osm/osm.gpkg: parks, water, landuse, hospitals, schools, stations, bus_stops,
buildings_levels; plus networks: walk.graphml, drive.graphml
"""
import geopandas as gpd
import osmnx as ox
import pandas as pd

from thermos.config import D

ox.settings.requests_timeout = 600
ox.settings.max_query_area_size = 25e8
ox.settings.use_cache = True
# overpass-api.de is unreachable from this network; maps.mail.ru runs an up-to-date public Overpass mirror
ox.settings.overpass_url = "https://maps.mail.ru/osm/tools/overpass/api"
ox.settings.overpass_rate_limit = False
ox.settings.cache_folder = str(D("raw", "osm", "cache", "x").parent)

region = gpd.read_file(D("processed", "aoi.gpkg"), layer="region").to_crs(4326).geometry.iloc[0]
city = gpd.read_file(D("processed", "aoi.gpkg"), layer="city_buf2k").to_crs(4326).geometry.iloc[0]
out = D("processed", "osm", "osm.gpkg")

LAYERS = {
    "parks": ({"leisure": ["park", "garden", "playground", "nature_reserve", "pitch", "golf_course"],
               "landuse": ["grass", "recreation_ground", "forest", "meadow", "village_green", "cemetery"],
               "natural": ["wood", "scrub", "grassland"]}, region),
    "water": ({"natural": ["water", "wetland"], "water": True, "landuse": ["reservoir", "basin"]}, region),
    "landuse": ({"landuse": ["industrial", "commercial", "retail", "residential", "institutional", "military",
                             "railway", "construction", "brownfield", "farmland", "quarry"]}, region),
    "hospitals": ({"amenity": ["hospital", "clinic", "doctors"], "healthcare": True}, region),
    "schools": ({"amenity": ["school", "college", "university", "kindergarten"]}, region),
    "stations": ({"railway": ["station", "halt"], "public_transport": ["station"]}, region),
    "bus_stops": ({"highway": "bus_stop"}, city),
    "buildings_levels": ({"building:levels": True}, city),
    "parking": ({"amenity": "parking"}, city),
}

for name, (tags, poly) in LAYERS.items():
    try:
        g = ox.features_from_polygon(poly, tags=tags)
        g = g.reset_index()
        keep = [c for c in ["element", "id", "name", "leisure", "landuse", "natural", "water", "amenity", "healthcare",
                            "railway", "public_transport", "station", "highway", "building", "building:levels",
                            "height", "geometry"] if c in g.columns]
        g = g[keep].copy()
        for c in g.columns:
            if c != "geometry":
                g[c] = g[c].astype(str)
        if name in ("parks", "water", "landuse"):
            g = g[g.geometry.geom_type.isin(["Polygon", "MultiPolygon"])]
        g = g.to_crs(32643)
        g.to_file(out, layer=name, driver="GPKG")
        print(name, len(g), flush=True)
    except Exception as e:
        print("FAILED", name, repr(e)[:200], flush=True)

for nt in ["walk", "drive"]:
    try:
        G = ox.graph_from_polygon(city, network_type=nt, simplify=True)
        ox.save_graphml(G, D("processed", "osm", f"{nt}.graphml"))
        print(nt, G.number_of_nodes(), G.number_of_edges(), flush=True)
    except Exception as e:
        print("FAILED graph", nt, repr(e)[:200], flush=True)
