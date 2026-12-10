"""P0: clean ward layers, build AOI polygons (city, buffers, rural ring) and freeze the master grids.

Outputs
  data/processed/aoi.gpkg  (layers: wards369, wards198, city, city_buf2k, region, rural_ring)
  configs/grids.json       (city10, city70, city100, region30, region100, region1000)
"""
import numpy as np
import pandas as pd
import geopandas as gpd
import planetary_computer as pc
import pystac_client
import rasterio
from shapely import make_valid

from thermos.config import cfg, D, OUT, CRS, grid_from_bounds, save_grids, Grid

C = cfg()
crs = CRS()

# ---------- wards ----------
w369 = gpd.read_file(D(C["wards"]["gba369"])).to_crs(crs)
w369["geometry"] = w369.geometry.apply(make_valid)
w369 = w369.explode(index_parts=False).dissolve(by="id2", as_index=False, aggfunc="first") if w369.geometry.geom_type.isin(["GeometryCollection"]).any() else w369
num = ["TOT_P", "TOT_M", "TOT_F", "SC_P", "SC_M", "SC_F", "ST_P", "ST_M", "ST_F", "low_range", "high_range", "ward_id", "corporation_id"]
for c in num:
    if c in w369:
        w369[c] = pd.to_numeric(w369[c], errors="coerce")
keep = ["ward_id", "ward_name", "Corporation", "corporation_id", "Assembly", "ac_no", "zone_name",
        "TOT_P", "TOT_M", "TOT_F", "SC_P", "ST_P", "geometry"]
w369 = w369[[c for c in keep if c in w369]].copy()
w369["wid"] = np.arange(1, len(w369) + 1)                  # stable integer id 1..369
w369["area_km2"] = w369.area / 1e6
w369["pop_dens_2011"] = w369.TOT_P / w369.area_km2
print("GBA wards:", len(w369), "area km2:", round(w369.area_km2.sum(), 1), "pop (delimitation, Census-2011 based):", int(w369.TOT_P.sum()))

w198 = gpd.read_file(D(C["wards"]["bbmp198"])).to_crs(crs)
w198["geometry"] = w198.geometry.apply(make_valid)
for c in ["WARD_NO", "POP_M", "POP_F", "POP_SC", "POP_ST", "POP_TOTAL", "AREA_SQ_KM"]:
    w198[c] = pd.to_numeric(w198[c], errors="coerce")
w198 = w198[["WARD_NO", "WARD_NAME", "ASS_CONST1", "POP_M", "POP_F", "POP_SC", "POP_ST", "POP_TOTAL", "geometry"]]
print("BBMP 198 wards:", len(w198), "Census 2011 pop:", int(w198.POP_TOTAL.sum()))

# ---------- AOI polygons ----------
city = gpd.GeoDataFrame(geometry=[w369.union_all().buffer(0)], crs=crs)
city_buf2k = gpd.GeoDataFrame(geometry=city.buffer(C["extents"]["city10_buffer_m"]), crs=crs)
region = gpd.GeoDataFrame(geometry=city.buffer(C["extents"]["region_buffer_m"]), crs=crs)
r0, r1 = C["rural_ring_m"]
ring = gpd.GeoDataFrame(geometry=city.buffer(r1).difference(city.buffer(r0)), crs=crs)

aoi = D("processed", "aoi.gpkg")
for name, g in [("wards369", w369), ("wards198", w198), ("city", city), ("city_buf2k", city_buf2k),
                ("region", region), ("rural_ring", ring)]:
    g.to_file(aoi, layer=name, driver="GPKG")
w369.to_file(OUT("vectors", "gba_wards_369.gpkg"), driver="GPKG")

# ---------- grids ----------
snap = C["extents"]["snap_m"]
city10 = grid_from_bounds("city10", city_buf2k.total_bounds, 10, snap, crs)
city100 = Grid("city100", city10.x0, city10.y1, 100, city10.width // 10, city10.height // 10, crs)
# 70 m grids aligned to the ECOSTRESS L2T MGRS tile 43PGQ lattice (UL = 699960, 1500000) so ECOSTRESS pixels
# are never resampled; 699960 is a multiple of 10 m, so every 70 m cell nests exactly 7x7 city10 cells.
EX0, EY1 = 699960.0, 1500000.0


def eco_grid(name, bounds):
    minx, miny, maxx, maxy = bounds
    x0 = EX0 + np.floor((minx - EX0) / 70) * 70
    y1 = EY1 - np.floor((EY1 - maxy) / 70) * 70
    return Grid(name, float(x0), float(y1), 70.0, int(np.ceil((maxx - x0) / 70)), int(np.ceil((y1 - miny) / 70)), crs)


city70 = eco_grid("city70", city10.bounds)
region100 = grid_from_bounds("region100", region.total_bounds, 100, snap, crs)
region1000 = Grid("region1000", region100.x0, region100.y1, 1000, region100.width // 10, region100.height // 10, crs)

# Landsat native 30 m alignment, read from a real Collection-2 L2 scene of path/row 144/51
cat = pystac_client.Client.open("https://planetarycomputer.microsoft.com/api/stac/v1", modifier=pc.sign_inplace)
items = list(cat.search(collections=["landsat-c2-l2"], query={"landsat:wrs_path": {"eq": f"{C['landsat']['wrs_path']:03d}"},
                                                             "landsat:wrs_row": {"eq": f"{C['landsat']['wrs_row']:03d}"},
                                                             "platform": {"in": ["landsat-8", "landsat-9"]}},
                        datetime="2024-03-01/2024-05-31", max_items=3).items())
with rasterio.open(items[0].assets["lwir11"].href) as ds:
    t = ds.transform
    print("Landsat item", items[0].id, ds.crs, t.c, t.f, "res", t.a)
    ox, oy = t.c % 30, t.f % 30
mx0, my0, mx1, my1 = region.total_bounds
x0 = np.floor((mx0 - ox) / 30) * 30 + ox
y1 = np.ceil((my1 - oy) / 30) * 30 + oy
region30 = Grid("region30", float(x0), float(y1), 30, int(np.ceil((mx1 - x0) / 30)), int(np.ceil((y1 - my0) / 30)), crs)

region70 = eco_grid("region70", region100.bounds)
region490 = Grid("region490", region70.x0, region70.y1, 490.0, int(np.ceil(region70.width / 7)), int(np.ceil(region70.height / 7)), crs)

G = {g.name: g for g in [city10, city70, city100, region30, region70, region100, region490, region1000]}
save_grids(G)
for g in G.values():
    print(f"{g.name:11s} res={g.res:>6} shape={g.shape} bounds={tuple(round(b) for b in g.bounds)}")
