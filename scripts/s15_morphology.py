"""P7: 3-D urban morphology.

1. DSM (5 m, region) = Copernicus DEM + max(Open Buildings 2023 height_max, Meta canopy height_max)
2. SVF region-wide (numba replica of r.skyview: 16 directions, 100 m)            -> morph/svf_region5.tif
3. GRASS GIS on the city window (5 m):
     r.skyview (official SVF product)                                              -> morph/svf_grass_city5.tif
     r.sunmask for every focal pre-monsoon Landsat scene (sun az/el from metadata) -> morph/shadow_mean_city5.tif
     r.sun (mode 1, -s shading) beam irradiance at 07:00..10:00 local solar time, day 105 (10 m) -> morph/irr_morning_city10.tif
4. Cross-validation GRASS vs numba SVF (r, RMSE, bias)                             -> morph/svf_crosscheck.json
Usage: s15_morphology.py [dsm|svf|grass|check|all]
"""
import json
import os
import subprocess
import sys
import time

import numpy as np
import pandas as pd
import rasterio
from rasterio.windows import Window

from thermos.config import D, G, REPO
from thermos.features import R5
from thermos.morph.svf import svf_numba, shadow_numba
from thermos.rio import write, read

city10 = G("city10")
city5 = city10.with_res(5, "city5")
CO, RO = int((city5.x0 - R5.x0) / 5), int((R5.y1 - city5.y1) / 5)


def build_dsm():
    with rasterio.open(D("processed", "static", "ob2023_region5.tif")) as ob, \
         rasterio.open(D("processed", "static", "canopy_region5.tif")) as cp, \
         rasterio.open(D("processed", "static", "dem_region5.tif")) as dm:
        dem = dm.read(1)
        hb = np.nan_to_num(ob.read(3), nan=0.0)     # height_max
        pb = np.nan_to_num(ob.read(1), nan=0.0)     # presence
        hb = np.where(pb >= 0.3, hb, 0.0)            # only confident building pixels raise the surface
        hc = np.nan_to_num(cp.read(2), nan=0.0)     # canopy max height
        ndsm = np.maximum(hb, hc).astype("float32")
    write(D("processed", "morph", "ndsm_region5.tif"), ndsm, R5)
    write(D("processed", "morph", "dsm_region5.tif"), (dem + ndsm).astype("float32"), R5)
    print("dsm written", flush=True)


def svf_region():
    dsm = read(D("processed", "morph", "dsm_region5.tif"))
    t = time.time()
    s = svf_numba(dsm.astype("float32"), 5.0, 16, 100.0)
    print("numba SVF region5", dsm.shape, round(time.time() - t, 1), "s", flush=True)
    write(D("processed", "morph", "svf_region5.tif"), s, R5)


GRASS_SCRIPT = r'''
import os, json, sys
import grass.script as gs
p = json.loads(os.environ["THERMOS_GRASS_JOB"])
if not gs.find_file("dsm", element="cell")["name"]:
    gs.run_command("r.import", input=p["dsm"], output="dsm", overwrite=True, quiet=True)
gs.run_command("g.region", raster="dsm")
# SVF exactly as the r.skyview addon computes it, but with core modules only:
# r.horizon (16 directions, 100 m) -> SVF = 1 - mean(sin(horizon angle)), negative angles clipped to 0
hz = gs.list_strings("raster", pattern="hor_*")
if len(hz) < 16:
    gs.run_command("r.horizon", elevation="dsm", step=22.5, maxdistance=100, output="hor", flags="d", nprocs=8, overwrite=True, quiet=True)
    hz = gs.list_strings("raster", pattern="hor_*")
expr = " + ".join(f"sin(max(0, {h.split('@')[0]}))" for h in hz)
gs.mapcalc(f"svf = 1.0 - ({expr}) / {len(hz)}.0", overwrite=True, quiet=True)
print("horizon directions:", len(hz))
gs.run_command("r.out.gdal", flags="f", input="svf", output=p["svf_out"], format="GTiff", type="Float32", createopt="COMPRESS=DEFLATE,TILED=YES", overwrite=True, quiet=True)
names = []
# GRASS reference shadow for one scene on a central 4 x 4 km window (r.sunmask is single-threaded and very slow
# on the 65 M-pixel city grid); the numba replica computes every scene for the whole city and is checked against it
gs.run_command("g.region", n=1437000, s=1433000, w=775500, e=779500, res=5)
for k, (az, el) in enumerate(p["suns"][:1]):
    n = f"sh{k}"
    gs.run_command("r.sunmask", elevation="dsm", output=n, altitude=el, azimuth=az, overwrite=True, quiet=True)
    gs.mapcalc(f"{n}_b = if(isnull({n}), 0, 1)", overwrite=True, quiet=True)
    names.append(f"{n}_b")
gs.run_command("r.series", input=",".join(names), output="shadow_mean", method="average", overwrite=True, quiet=True)
gs.run_command("r.out.gdal", flags="f", input="shadow_mean", output=p["shadow_out"].replace(".tif", "_grassref.tif"), format="GTiff", type="Float32", overwrite=True, quiet=True)
gs.run_command("g.region", raster="dsm")
# r.sun morning beam irradiance on a 10 m DSM (max-aggregated so buildings still cast shade)
gs.run_command("g.region", raster="dsm", res=10)
gs.run_command("r.resamp.stats", input="dsm", output="dsm10", method="maximum", overwrite=True, quiet=True)
gs.run_command("r.slope.aspect", elevation="dsm10", slope="slope10", aspect="aspect10", overwrite=True, quiet=True)
beams = []
for h in p["hours"]:
    n = "beam_" + str(h).replace(".", "_")
    gs.run_command("r.sun", elevation="dsm10", slope="slope10", aspect="aspect10", day=p["doy"], time=h,
                   beam_rad=n, nprocs=p["nprocs"], overwrite=True, quiet=True)
    beams.append(n)
gs.mapcalc("irr_morning = " + " + ".join(beams), overwrite=True, quiet=True)
gs.run_command("r.out.gdal", flags="f", input="irr_morning", output=p["irr_out"], format="GTiff", type="Float32", createopt="COMPRESS=DEFLATE,TILED=YES", overwrite=True, quiet=True)
print("grass done")
'''


def grass_city():
    # DSM city window (+150 m margin so horizons near the edge are complete)
    m = 30
    win = Window(CO - m, RO - m, city5.width + 2 * m, city5.height + 2 * m)
    with rasterio.open(D("processed", "morph", "dsm_region5.tif")) as ds:
        a = ds.read(1, window=win)
        tr = ds.window_transform(win)
        prof = ds.profile.copy()
    prof.update(width=a.shape[1], height=a.shape[0], transform=tr)
    dsm_city = D("processed", "morph", "dsm_city5_margin.tif")
    with rasterio.open(dsm_city, "w", **prof) as o:
        o.write(a, 1)
    sc = pd.read_csv(D("processed", "lst", "scenes_lst.csv"))
    foc = sc[sc.month.isin([3, 4, 5]) & sc.year.isin([2023, 2024, 2025]) & (sc.city_clear >= 0.7)]
    suns = [[float(r.sun_az), float(r.sun_elev)] for r in foc.itertuples()]
    job = dict(dsm=str(dsm_city), svf_out=str(D("processed", "morph", "svf_grass_city5_margin.tif")),
               shadow_out=str(D("processed", "morph", "shadow_mean_city5_margin.tif")),
               irr_out=str(D("processed", "morph", "irr_morning_city10_margin.tif")),
               suns=suns, hours=[7.0, 8.0, 9.0, 10.0], doy=105, nprocs=8)
    pdir = D("grassdb", "x").parent
    proj = pdir / "thermos"
    env = dict(os.environ, THERMOS_GRASS_JOB=json.dumps(job))
    if not proj.exists():
        subprocess.run([str(REPO / "bin" / "grassx"), "-c", "EPSG:32643", str(proj), "-e"], check=True, env=env)
    scr = D("processed", "morph", "grass_job.py")
    scr.write_text(GRASS_SCRIPT)
    t = time.time()
    subprocess.run([str(REPO / "bin" / "grassx"), str(proj / "PERMANENT"), "--exec", "python", str(scr)], check=True, env=env)
    print("GRASS city job", round(time.time() - t), "s", flush=True)
    # all focal scenes: numba replica of r.sunmask (same ray-casting), cross-checked against the GRASS scene-0 map
    with rasterio.open(dsm_city) as ds:
        dsm = ds.read(1).astype("float32")
    acc = np.zeros(dsm.shape, "float32"); sh0 = None    # running mean: 18 full-size scenes would need ~5 GB
    for k, (az, el) in enumerate(suns):
        s_k = shadow_numba(dsm, 5.0, az, el, 300.0)
        acc += np.nan_to_num(s_k)
        if k == 0:
            sh0 = s_k
    sh = [sh0]
    with rasterio.open(D("processed", "morph", "shadow_mean_city5_margin_grassref.tif")) as gr, rasterio.open(dsm_city) as ds:
        g_sh0 = gr.read(1)
        c0 = int(round((gr.transform.c - ds.transform.c) / 5)); r0 = int(round((ds.transform.f - gr.transform.f) / 5))
    n_sh0 = sh[0][r0:r0 + g_sh0.shape[0], c0:c0 + g_sh0.shape[1]]
    m = 70                                          # ignore a 350 m margin (rays leave the GRASS window)
    a, b = g_sh0[m:-m, m:-m], n_sh0[m:-m, m:-m]
    v = np.isfinite(a) & np.isfinite(b)
    agree = float(((a[v] > 0.5) == (b[v] > 0.5)).mean())
    json.dump(dict(scene0_pixel_agreement_grass_vs_numba=agree, n_scenes=len(suns)), open(D("processed", "morph", "shadow_crosscheck.json"), "w"), indent=2)
    print("shadow agreement GRASS vs numba (scene 0):", round(agree, 4), flush=True)
    with rasterio.open(dsm_city) as ds:
        prof = ds.profile
    prof.update(dtype="float32", nodata=np.nan)
    with rasterio.open(D("processed", "morph", "shadow_mean_city5_margin.tif"), "w", **prof) as o:
        o.write((acc / len(suns)).astype("float32"), 1)
    # crop margins back to the exact city grids
    for src, dst, g, mm in [("svf_grass_city5_margin.tif", "svf_grass_city5.tif", city5, m),
                            ("shadow_mean_city5_margin.tif", "shadow_mean_city5.tif", city5, m),
                            ("irr_morning_city10_margin.tif", "irr_morning_city10.tif", city10, m // 2)]:
        with rasterio.open(D("processed", "morph", src)) as ds:
            arr = ds.read(1, window=Window(mm, mm, g.width, g.height), boundless=True, fill_value=np.nan)
        write(D("processed", "morph", dst), arr.astype("float32"), g)


def crosscheck():
    """GRASS r.horizon-based SVF vs the numba replica, on the full city window (exact pixel alignment)."""
    with rasterio.open(D("processed", "morph", "svf_grass_city5_margin.tif")) as g, rasterio.open(D("processed", "morph", "svf_region5.tif")) as n:
        c0 = int(round((g.transform.c - n.transform.c) / 5)); r0 = int(round((n.transform.f - g.transform.f) / 5))
        gsv = g.read(1)
        nsv = n.read(1, window=Window(c0, r0, g.width, g.height), boundless=True, fill_value=np.nan)
    m = 25                                                   # drop the 125 m edge where horizons are truncated
    gsv, nsv = gsv[m:-m, m:-m], nsv[m:-m, m:-m]
    v = np.isfinite(gsv) & np.isfinite(nsv)
    d = nsv[v] - gsv[v]
    res = dict(n=int(v.sum()), pearson_r=float(np.corrcoef(nsv[v], gsv[v])[0, 1]), rmse=float(np.sqrt(np.mean(d ** 2))),
               bias=float(np.mean(d)), grass_mean=float(gsv[v].mean()), numba_mean=float(nsv[v].mean()))
    json.dump(res, open(D("processed", "morph", "svf_crosscheck.json"), "w"), indent=2)
    print(res)


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what in ("dsm", "all"):
        build_dsm()
    if what in ("svf", "all"):
        svf_region()
    if what in ("grass", "all"):
        grass_city()
    if what in ("check", "all"):
        crosscheck()
