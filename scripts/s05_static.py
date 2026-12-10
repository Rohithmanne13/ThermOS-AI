"""P1: static layers onto master grids.

  worldcover : ESA WorldCover 2021 (v200) + 2020 (v100) -> city10 (class) + region100 (class fractions)
  esri       : Esri/IO annual 10 m LULC 2023 + 2017 -> city10
  dem        : Copernicus GLO-30 -> region30, region100, city10, region5
  jrc        : JRC Global Surface Water (occurrence, extent, change, seasonality, recurrence, transitions) -> city10, region30
  buildings  : Google Open Buildings 2.5D Temporal (2023, 2016), 4 m overview -> region5
               bands: presence (mean prob), height_pw (presence-weighted mean height), height_max, frac_count (sum)
  canopy     : Meta/WRI 1 m canopy height -> region5 (mean, max, cover fraction h>=3 m)
  worldpop   : WorldPop R2025A 2025/2017 totals + 2025 age groups -> region100 (persons per cell)
Usage: s05_static.py <job> [<job> ...]
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import rasterio
import requests
from rasterio.warp import reproject, transform_bounds
from rasterio.windows import from_bounds, Window

from thermos.config import D, G, Grid
from thermos.io.stac import search, signed
from thermos.rio import read_to_grid, write, block_reduce, RS

BBOX = [77.30, 12.70, 77.95, 13.30]
region100 = G("region100")
region5 = region100.with_res(5, "region5")
city10 = G("city10")


def job_worldcover():
    for it in search("esa-worldcover", bbox=BBOX):
        yr = "2021" if "2021" in it.id else "2020"
        it = signed(it)
        a = read_to_grid(it.assets["map"].href, city10, resampling="nearest", dtype="uint8")
        write(D("processed", "static", f"worldcover{yr}_city10.tif"), a, city10, nodata=0, dtype="uint8")
        g10 = region100.with_res(10, "region10")
        r = read_to_grid(it.assets["map"].href, g10, resampling="nearest", dtype="uint8")
        classes = [10, 20, 30, 40, 50, 60, 80, 90]
        fr = np.stack([block_reduce((r == c).astype("float32"), 10, np.nanmean, 0) for c in classes])
        write(D("processed", "static", f"worldcover{yr}_frac_region100.tif"), fr, region100,
              band_names=[f"wc{c}" for c in classes])
        print("worldcover", yr, flush=True)


def job_esri():
    for it in search("io-lulc-annual-v02", bbox=BBOX):
        yr = it.id.split("-")[-1]
        if yr not in ("2017", "2023"):
            continue
        it = signed(it)
        a = read_to_grid(it.assets["data"].href, city10, resampling="nearest", dtype="uint8")
        write(D("processed", "static", f"esri_lulc{yr}_city10.tif"), a, city10, nodata=0, dtype="uint8")
        print("esri", yr, flush=True)


def job_dem():
    items = [signed(i) for i in search("cop-dem-glo-30", bbox=BBOX)]
    from rasterio.merge import merge
    srcs = [rasterio.open(i.assets["data"].href) for i in items]
    mos, tr = merge(srcs)
    crs = srcs[0].crs
    from thermos.rio import reproject_array
    for gname, rs in [("region30", "bilinear"), ("region100", "average"), ("city10", "bilinear")]:
        g = G(gname)
        out = reproject_array(mos[0], tr, crs, g, rs)
        write(D("processed", "static", f"dem_{gname}.tif"), out, g)
    out = reproject_array(mos[0], tr, crs, region5, "bilinear")
    write(D("processed", "static", "dem_region5.tif"), out, region5)
    print("dem", flush=True)


def job_jrc():
    it = signed(search("jrc-gsw", bbox=BBOX)[0])
    bands = ["occurrence", "extent", "change", "seasonality", "recurrence", "transitions"]
    for gname in ["city10", "region30"]:
        g = G(gname)
        arr = np.stack([read_to_grid(it.assets[b].href, g, resampling="nearest", dtype="float32") for b in bands])
        write(D("processed", "static", f"jrc_gsw_{gname}.tif"), arr, g, band_names=bands)
    print("jrc", flush=True)


def ob_tiles(year: int):
    m = requests.get(f"https://storage.googleapis.com/open-buildings-temporal-data/v1/manifests/3b_EPSG_32643_{year}_06_30.json", timeout=120).json()
    pre = m["uriPrefix"].replace("gs://", "https://storage.googleapis.com/")
    # 2016 is only needed for the city-scale natural experiment -> city extent; 2023 covers the whole region
    x0, y0, x1, y1 = region5.bounds if year != 2016 else G("city10").bounds
    out = []
    for ts in m["tilesets"]:
        for s in ts["sources"]:
            a = s["affineTransform"]
            tx0, ty1 = a["translateX"], a["translateY"]
            tx1, ty0 = tx0 + s["dimensions"]["width"] * a["scaleX"], ty1 + s["dimensions"]["height"] * a["scaleY"]
            if tx1 > x0 and tx0 < x1 and ty1 > y0 and ty0 < y1:
                out.append(pre + s["uris"][0])
    return out


def job_buildings():
    for year in (2023, 2016):
        path = D("processed", "static", f"ob{year}_region5.tif")
        if path.exists():
            continue
        tiles = ob_tiles(year)
        print("open buildings", year, len(tiles), "tiles", flush=True)
        prof = region5.profile(count=4)
        tmp = path.with_suffix(".tmp.tif")
        with rasterio.open(tmp, "w+", **prof) as dst:
            dst.descriptions = ("presence", "height_pw", "height_max", "frac_count")

            def one(url):
                with rasterio.open(url, OVERVIEW_LEVEL=11) as ds:   # 4 m level (3125 x 3125)
                    a = ds.read().astype("float32")
                    st = ds.transform
                a[a == -99] = np.nan
                c, h, p = a[0], a[1], a[2]
                b = transform_bounds(ds.crs, region5.crs, *ds.bounds) if False else (st.c, st.f + st.e * a.shape[1], st.c + st.a * a.shape[2], st.f)
                win = from_bounds(*b, transform=region5.transform).round_offsets().round_lengths()
                win = win.intersection(Window(0, 0, region5.width, region5.height))
                wt = rasterio.windows.transform(win, region5.transform)
                res = []
                for arr, rs in [(p, "average"), (h * p, "average"), (h, "max"), (c, "sum")]:
                    o = np.full((int(win.height), int(win.width)), np.nan, "float32")
                    reproject(arr, o, src_transform=st, src_crs=region5.crs, src_nodata=np.nan, dst_transform=wt,
                              dst_crs=region5.crs, dst_nodata=np.nan, resampling=RS[rs])
                    res.append(o)
                pav, hpav, hmax, csum = res
                with np.errstate(all="ignore"):
                    hpw = np.where(pav > 0.02, hpav / pav, 0.0)
                return win, np.stack([pav, hpw, hmax, csum])

            # sequential: one 4 m tile (~120 MB) at a time keeps memory low on a 7.7 GB WSL VM
            for k, url in enumerate(tiles, 1):
                win, blk = one(url)
                old = dst.read(window=win)
                blk = np.where(np.isfinite(blk), blk, old)
                dst.write(blk.astype("float32"), window=win)
                del blk, old
                print(f"  tile {k}/{len(tiles)}", flush=True)
        tmp.rename(path)


def job_canopy():
    path = D("processed", "static", "canopy_region5.tif")
    vrt = D("raw", "canopy", "chm.vrt")
    import subprocess
    subprocess.run(["gdalbuildvrt", str(vrt), str(D("raw", "canopy", "123303310.tif")), str(D("raw", "canopy", "123303312.tif"))], check=True)
    prof = region5.profile(count=3)
    tmp = path.with_suffix(".tmp.tif")
    B = 2000
    with rasterio.open(vrt) as src, rasterio.open(tmp, "w", **prof) as dst:
        dst.descriptions = ("canopy_h_mean", "canopy_h_max", "canopy_cover")
        for r0 in range(0, region5.height, B):
            for c0 in range(0, region5.width, B):
                win = Window(c0, r0, min(B, region5.width - c0), min(B, region5.height - r0))
                wt = rasterio.windows.transform(win, region5.transform)
                wb = rasterio.windows.bounds(win, region5.transform)
                sb = transform_bounds(region5.crs, src.crs, *wb, densify_pts=21)
                sw = from_bounds(*sb, transform=src.transform).round_offsets().round_lengths()
                sw = sw.intersection(Window(0, 0, src.width, src.height))
                a = src.read(1, window=sw).astype("float32")
                st = rasterio.windows.transform(sw, src.transform)
                outs = []
                for arr, rs in [(a, "average"), (a, "max"), ((a >= 3).astype("float32"), "average")]:
                    o = np.full((int(win.height), int(win.width)), np.nan, "float32")
                    reproject(arr, o, src_transform=st, src_crs=src.crs, dst_transform=wt, dst_crs=region5.crs,
                              dst_nodata=np.nan, resampling=RS[rs])
                    outs.append(o)
                dst.write(np.stack(outs), window=win)
            print("  canopy row", r0, flush=True)
    tmp.rename(path)
    print("canopy done", flush=True)


WP = "https://data.worldpop.org/GIS"


def wp_to_grid(url, g: Grid):
    """Persons per target cell: resample density (persons/m^2) with 'average', multiply by cell area."""
    with rasterio.open("/vsicurl/" + url) as ds:
        b = transform_bounds(g.crs, ds.crs, *g.bounds, densify_pts=21)
        w = from_bounds(*b, transform=ds.transform).round_offsets().round_lengths()
        w = Window(w.col_off - 2, w.row_off - 2, w.width + 4, w.height + 4)
        a = ds.read(1, window=w, masked=True).filled(0).astype("float64")
        st = rasterio.windows.transform(w, ds.transform)
        lat = st.f + (np.arange(a.shape[0]) + 0.5) * st.e
        R = 6371008.8
        area = (np.deg2rad(st.a) * R * np.cos(np.deg2rad(lat)))[:, None] * (np.deg2rad(-st.e) * R)
        dens = (a / area).astype("float32")
        o = np.zeros(g.shape, "float32")
        reproject(dens, o, src_transform=st, src_crs=ds.crs, dst_transform=g.transform, dst_crs=g.crs,
                  resampling=RS["average"])
        return o * g.res * g.res


def job_worldpop():
    out = {}
    for yr in (2025, 2017):
        url = f"{WP}/Population/Global_2015_2030/R2025A/{yr}/IND/v1/100m/constrained/ind_pop_{yr}_CN_100m_R2025A_v1.tif"
        out[f"pop{yr}"] = wp_to_grid(url, region100)
        print("worldpop", yr, round(float(out[f'pop{yr}'].sum())), flush=True)
    ages = {"under5": ["00", "01"], "age60plus": ["60", "65", "70", "75", "80", "85", "90"], "age65plus": ["65", "70", "75", "80", "85", "90"]}
    cache = {}
    for grp, codes in ages.items():
        s = np.zeros(region100.shape, "float32")
        for c in codes:
            if c not in cache:
                url = f"{WP}/AgeSex_structures/Global_2015_2030/R2025A/2025/IND/v1/100m/constrained/ind_t_{c}_2025_CN_100m_R2025A_v1.tif"
                cache[c] = wp_to_grid(url, region100)
            s += cache[c]
        out[grp] = s
        print("age", grp, round(float(s.sum())), flush=True)
    names = list(out)
    write(D("processed", "static", "worldpop_region100.tif"), np.stack([out[n] for n in names]), region100, band_names=names)


JOBS = dict(worldcover=job_worldcover, esri=job_esri, dem=job_dem, jrc=job_jrc, buildings=job_buildings,
            canopy=job_canopy, worldpop=job_worldpop)

if __name__ == "__main__":
    for j in sys.argv[1:]:
        print("==", j, flush=True)
        JOBS[j]()
