"""P1/P2: Sentinel-2 composites.

  city10   : pre-monsoon 2024 (main 10 m analysis composite), pre-monsoon 2017 (natural-experiment baseline)
  region100: pre-monsoon and winter of every year 2017–2025 (SR-training guidance, matched to Landsat season-year)
Usage: s03_s2.py [city|region|all]
"""
import sys

from thermos.config import D, G
from thermos.io.s2 import composite
from thermos.rio import write

JOBS_CITY = [("pm2024", "2024-03-01", "2024-05-31", 20), ("pm2017", "2017-03-01", "2017-05-31", 15)]
JOBS_REGION = []
for y in range(2017, 2026):
    JOBS_REGION.append((f"pm{y}", f"{y}-03-01", f"{y}-05-31", 30))
    JOBS_REGION.append((f"wi{y}", f"{y-1}-12-01", f"{y}-02-28", 30))

JOBS_R70 = [("dry2024", "2023-12-01", "2024-05-31", 20)]   # static guidance for the night SR model (70 m)

what = sys.argv[1] if len(sys.argv) > 1 else "all"
todo = []
if what in ("region", "all"):
    todo += [("region100", *j) for j in JOBS_REGION]
if what in ("region70", "all"):
    todo += [("region70", *j) for j in JOBS_R70]
if what in ("city", "all"):
    todo += [("city10", *j) for j in JOBS_CITY]

for gname, tag, a, b, mc in todo:
    out = D("processed", "s2", f"s2_{tag}_{gname}.tif")
    if out.exists():
        print("exists", out.name, flush=True)
        continue
    g = G(gname)
    arr, names, n = composite(g, a, b, max_cloud=mc, chunks=512 if g.res < 50 else 2048)
    write(out, arr, g, band_names=names, tags={"period": f"{a}..{b}", "n_dates": n, "max_cloud": mc})
    print(f"wrote {out.name}  dates={n}", flush=True)
