"""Feature engineering on the master grids (plan §P2.4, §P2.6, §P7.3).

All 3-D metrics are aggregated from the 5 m region grid ("region5": Open Buildings 2.5D + Meta canopy + DEM) to any
target grid whose origin lies on the 5 m lattice (city10, city70, region70, city100, region100) using exactly the
same formulas, so SR training (coarse) and inference (fine) see consistent guidance.
"""
from __future__ import annotations

import warnings
from pathlib import Path

import numpy as np
import rasterio
from rasterio.windows import Window

from .config import D, G, Grid

R5 = G("region100").with_res(5, "region5")


def _offsets(target: Grid, src: Grid) -> tuple[int, int, int]:
    f = target.res / src.res
    assert abs(f - round(f)) < 1e-9, (target.name, src.name)
    co = (target.x0 - src.x0) / src.res
    ro = (src.y1 - target.y1) / src.res
    assert abs(co - round(co)) < 1e-9 and abs(ro - round(ro)) < 1e-9, "target origin not on source lattice"
    return int(round(f)), int(round(co)), int(round(ro))


def aggregate_file(path, bands: list[int], target: Grid, src: Grid = R5, rows_per_chunk: int | None = None):
    """Yield (row_slice, dict band->4-D blocks (R, f, W, f)) chunks of the source aligned to target cells."""
    f, co, ro = _offsets(target, src)
    R = rows_per_chunk or max(1, 4000 // f)
    with rasterio.open(path) as ds:
        for r0 in range(0, target.height, R):
            r1 = min(target.height, r0 + R)
            win = Window(co, ro + r0 * f, target.width * f, (r1 - r0) * f)
            blk = {}
            for b in bands:
                a = ds.read(b, window=win, boundless=True, fill_value=np.nan).astype("float32")
                blk[b] = a.reshape(r1 - r0, f, target.width, f)
            yield slice(r0, r1), blk


def three_d_features(target: Grid, year: int = 2023) -> dict[str, np.ndarray]:
    """Building + canopy + terrain metrics on `target` from the 5 m layers."""
    ob = D("processed", "static", f"ob{year}_region5.tif")
    cp = D("processed", "static", "canopy_region5.tif")
    dm = D("processed", "static", "dem_region5.tif")
    H, W = target.shape
    out = {k: np.full((H, W), np.nan, "float32") for k in
           ["bldg_frac", "bldg_h_mean", "bldg_h_max", "bldg_vol", "bldg_count_km2", "bldg_h_sd",
            "canopy_cover", "canopy_h_mean", "canopy_h_tree", "canopy_vol", "elev"]}
    area_km2 = (target.res ** 2) / 1e6
    warnings.simplefilter("ignore", RuntimeWarning)
    for (rs, b), (_, c), (_, d) in zip(aggregate_file(ob, [1, 2, 3, 4], target),
                                       aggregate_file(cp, [1, 2, 3], target),
                                       aggregate_file(dm, [1], target)):
        p, hpw, hmax, cnt = b[1], b[2], b[3], b[4]
        p = np.nan_to_num(p, nan=0.0)
        hpw = np.nan_to_num(hpw, nan=0.0)
        out["bldg_frac"][rs] = np.nanmean(p, axis=(1, 3))
        sp = p.sum(axis=(1, 3))
        out["bldg_h_mean"][rs] = np.where(sp > 1e-3, (hpw * p).sum(axis=(1, 3)) / np.maximum(sp, 1e-6), 0.0)
        out["bldg_h_max"][rs] = np.nanmax(np.nan_to_num(hmax, nan=0), axis=(1, 3))
        out["bldg_vol"][rs] = np.nanmean(p * hpw, axis=(1, 3))
        # the 4 m overview AVERAGES the 0.5 m fractional counts over 64 pixels -> multiply by (4/0.5)^2 to get counts
        out["bldg_count_km2"][rs] = np.nansum(cnt, axis=(1, 3)) * 64.0 / area_km2
        hb = np.where(p > 0.5, hpw, np.nan)
        out["bldg_h_sd"][rs] = np.nan_to_num(np.nanstd(hb, axis=(1, 3)), nan=0.0)
        hm, hx, cv = c[1], c[2], c[3]
        out["canopy_cover"][rs] = np.nanmean(cv, axis=(1, 3))
        out["canopy_h_mean"][rs] = np.nanmean(hm, axis=(1, 3))
        ht = np.where(cv >= 0.5, hx, np.nan)
        out["canopy_h_tree"][rs] = np.nan_to_num(np.nanmean(ht, axis=(1, 3)), nan=0.0)
        out["canopy_vol"][rs] = np.nanmean(hm * cv, axis=(1, 3))
        out["elev"][rs] = np.nanmean(d[1], axis=(1, 3))
    return out


def svf_feature(target: Grid) -> np.ndarray | None:
    p = D("processed", "morph", "svf_region5.tif")
    if not p.exists():
        return None
    out = np.full(target.shape, np.nan, "float32")
    for rs, b in aggregate_file(p, [1], target):
        out[rs] = np.nanmean(b[1], axis=(1, 3))
    return out


def tpi(elev: np.ndarray, res: float, radius_m: float = 500) -> np.ndarray:
    from scipy.ndimage import uniform_filter
    k = max(3, int(round(2 * radius_m / res)) | 1)
    e = np.where(np.isfinite(elev), elev, np.nanmean(elev))
    return (elev - uniform_filter(e, k, mode="nearest")).astype("float32")


WC_CLASSES = {10: "wc_tree", 20: "wc_shrub", 30: "wc_grass", 40: "wc_crop", 50: "wc_built", 60: "wc_bare", 80: "wc_water", 90: "wc_wetland"}


def worldcover_fracs(target: Grid) -> dict[str, np.ndarray]:
    """WorldCover 2021 class fractions on target (from a 10 m region raster)."""
    from .rio import read
    p = D("processed", "static", "worldcover2021_region10.tif")
    if not p.exists():
        from .io.stac import search, signed
        from .rio import read_to_grid, write
        it = [signed(i) for i in search("esa-worldcover", bbox=[77.3, 12.7, 77.95, 13.3]) if "2021" in i.id][0]
        g10 = G("region100").with_res(10, "region10")
        write(p, read_to_grid(it.assets["map"].href, g10, resampling="nearest", dtype="uint8"), g10, nodata=0, dtype="uint8")
    g10 = G("region100").with_res(10, "region10")
    f, co, ro = _offsets(target, g10) if target.res >= 10 else (1, 0, 0)
    out = {}
    with rasterio.open(p) as ds:
        win = Window(co, ro, target.width * f, target.height * f)
        a = ds.read(1, window=win, boundless=True, fill_value=0)
    a = a.reshape(target.height, f, target.width, f)
    for c, n in WC_CLASSES.items():
        out[n] = (a == c).mean(axis=(1, 3)).astype("float32")
    return out


def jrc_occurrence(target: Grid) -> np.ndarray:
    from .rio import read, reproject_array
    src = G("region30")
    a = read(D("processed", "static", "jrc_gsw_region30.tif"), 1)
    a = np.nan_to_num(a, nan=0.0)
    return reproject_array(a, src.transform, src.crs, target, "average")


def spectral_features(s2_path: Path, target: Grid) -> dict[str, np.ndarray]:
    """S2 bands + indices; if the composite is finer than target it is block-averaged (exact nesting required)."""
    from .preprocess.indices import s2_indices
    from .rio import read_stack, reproject_array
    with rasterio.open(s2_path) as ds:
        sg = Grid("s2", ds.transform.c, ds.transform.f, ds.transform.a, ds.width, ds.height)
    arr, names = read_stack(s2_path)
    if abs(sg.res - target.res) > 1e-6 or sg.x0 != target.x0 or sg.y1 != target.y1:
        arr = np.stack([reproject_array(a, sg.transform, target.crs, target, "average") for a in arr])
    b = {n: arr[i] for i, n in enumerate(names)}
    out = {k: b[k] for k in ["blue", "green", "red", "nir", "swir1", "swir2"]}
    out.update(s2_indices(arr, names))
    return out


GUIDANCE = ["ndvi", "ndbi", "mndwi", "albedo", "nir", "swir1", "red", "bldg_frac", "bldg_h_mean", "bldg_vol",
            "canopy_cover", "canopy_h_mean", "svf", "tpi", "water_occ", "wc_built", "wc_tree", "wc_bare", "wc_water"]
