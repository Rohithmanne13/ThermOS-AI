"""P2/P7: write feature stacks.

static_<grid>.tif : 3-D (Open Buildings 2023 + canopy) metrics, elevation, TPI, SVF, JRC water occurrence,
                    WorldCover class fractions — for region100, region70, city100, city70, city10
spec_<tag>_<grid>.tif : S2 bands + indices for each S2 composite that exists on that grid
Also writes static_2016_<grid>.tif (Open Buildings 2016) for the natural-experiment validation.
Usage: s14_features.py [static|spec|all] [grid ...]
"""
import glob
import sys
from pathlib import Path

import numpy as np

from thermos.config import D, G
from thermos.features import three_d_features, svf_feature, tpi, worldcover_fracs, jrc_occurrence, spectral_features
from thermos.rio import write

GRIDS = ["region100", "region70", "city100", "city70", "city10"]
what = sys.argv[1] if len(sys.argv) > 1 else "all"
grids = sys.argv[2:] or GRIDS


def static(gname, year=2023):
    g = G(gname)
    f = three_d_features(g, year)
    if year == 2023:
        s = svf_feature(g)
        f["svf"] = s if s is not None else np.full(g.shape, np.nan, "float32")
        f["tpi"] = tpi(f["elev"], g.res, 500)
        f["water_occ"] = jrc_occurrence(g) / 100.0
        f.update(worldcover_fracs(g))
    names = list(f)
    tag = "" if year == 2023 else f"_{year}"
    write(D("processed", "features", f"static{tag}_{gname}.tif"), np.stack([f[n] for n in names]), g, band_names=names)
    print("static", year, gname, g.shape, flush=True)


def spec(gname):
    g = G(gname)
    for p in sorted(glob.glob(str(D("processed", "s2", "x").parent / f"s2_*_{gname}.tif"))):
        tag = Path(p).stem.split("_")[1]
        out = D("processed", "features", f"spec_{tag}_{gname}.tif")
        if out.exists():
            continue
        f = spectral_features(Path(p), g)
        names = list(f)
        write(out, np.stack([f[n] for n in names]), g, band_names=names)
        print("spec", tag, gname, flush=True)
    # city100 / city70 spectral derived from every city10 composite (2024, 2017, ...) by exact block averaging
    if gname in ("city100", "city70"):
        for src in sorted(glob.glob(str(D("processed", "s2", "x").parent / "s2_*_city10.tif"))):
            tag = Path(src).stem.split("_")[1]
            out = D("processed", "features", f"spec_{tag}_{gname}.tif")
            if not out.exists():
                f = spectral_features(Path(src), g)
                write(out, np.stack(list(f.values())), g, band_names=list(f))
                print("spec", tag, gname, "(from city10)", flush=True)

for gname in grids:
    if what in ("static", "all"):
        static(gname)
        if gname in ("city100", "region100", "city10"):
            static(gname, 2016)
    if what in ("spec", "all"):
        spec(gname)
