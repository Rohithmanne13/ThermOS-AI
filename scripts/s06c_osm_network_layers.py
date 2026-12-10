"""OSM street layers for the 10 m site-feasibility masks (s23) -> osm.gpkg layers 'roads_drive' and 'footpaths'.

Built from the networks that s06_osm.py saves (processed/osm/drive.graphml, walk.graphml), EPSG:32643, columns highway + geometry:
  roads_drive = every edge of the drivable network;
  footpaths   = walk-network edges whose highway tag includes footway, path, steps, pedestrian, track or living_street
                (footways, paths, lake bunds and steps that the drive network does not contain).
This reproduces the layers used in the 27 Nov 2026 run exactly (470,888 / 44,226 edges; 29,840.4 / 3,463.9 km).
Skips if both layers exist; pass --force to rebuild. Each graph needs ~2 GB RAM, so they are loaded one at a time.
"""
import gc
import sys

import osmnx as ox
import pyogrio

from thermos.config import D

FOOT = "footway|path|steps|pedestrian|track|living_street"
osm_dir = D("processed", "osm", "x").parent
gpkg = osm_dir / "osm.gpkg"

have = set(pyogrio.list_layers(gpkg)[:, 0]) if gpkg.exists() else set()
if {"roads_drive", "footpaths"} <= have and "--force" not in sys.argv:
    print("roads_drive and footpaths already exist (use --force to rebuild)")
    sys.exit(0)


def edges(name):
    G = ox.load_graphml(osm_dir / f"{name}.graphml")
    e = ox.graph_to_gdfs(G, nodes=False)[["highway", "geometry"]].reset_index(drop=True)
    del G
    gc.collect()
    e["highway"] = e.highway.astype(str)
    return e.to_crs(32643)


rd = edges("drive")
rd.to_file(gpkg, layer="roads_drive", driver="GPKG")
print("roads_drive", len(rd), f"{rd.length.sum() / 1e3:.1f} km", flush=True)
del rd
gc.collect()

wk = edges("walk")
fp = wk[wk.highway.str.contains(FOOT)].reset_index(drop=True)
del wk
fp.to_file(gpkg, layer="footpaths", driver="GPKG")
print("footpaths", len(fp), f"{fp.length.sum() / 1e3:.1f} km", flush=True)
