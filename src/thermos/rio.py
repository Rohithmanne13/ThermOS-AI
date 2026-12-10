"""Raster helpers: read anything onto a master grid, aggregate, write COG-style GeoTIFFs."""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.vrt import WarpedVRT
from rasterio.warp import reproject

from .config import Grid

# Sensible GDAL defaults for remote COGs.
os.environ.setdefault("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR")
os.environ.setdefault("GDAL_HTTP_MULTIRANGE", "NO")
os.environ.setdefault("GDAL_HTTP_MULTIPLEX", "YES")      # HTTP/2: many tile requests in flight (big win on a high-latency link)
os.environ.setdefault("GDAL_HTTP_VERSION", "2")
os.environ.setdefault("GDAL_NUM_THREADS", "ALL_CPUS")
os.environ.setdefault("GDAL_HTTP_MERGE_CONSECUTIVE_RANGES", "YES")
os.environ.setdefault("CPL_VSIL_CURL_ALLOWED_EXTENSIONS", ".tif,.TIF,.tiff,.vrt,.jp2,.hdf")
os.environ.setdefault("GDAL_HTTP_MAX_RETRY", "5")
os.environ.setdefault("GDAL_HTTP_RETRY_DELAY", "2")
os.environ.setdefault("VSI_CACHE", "TRUE")

RS = {
    "nearest": Resampling.nearest, "bilinear": Resampling.bilinear, "cubic": Resampling.cubic,
    "average": Resampling.average, "mode": Resampling.mode, "max": Resampling.max,
    "min": Resampling.min, "sum": Resampling.sum, "q3": Resampling.q3,
}


def read_to_grid(src, grid: Grid, band: int | list[int] = 1, resampling: str = "bilinear",
                 src_nodata=None, dtype="float32") -> np.ndarray:
    """Warp a raster (path/URL/open dataset) onto `grid`. Returns float array with NaN for nodata."""
    own = not hasattr(src, "read")
    ds = rasterio.open(src) if own else src
    try:
        nod = src_nodata if src_nodata is not None else ds.nodata
        kw = dict(crs=grid.crs, transform=grid.transform, width=grid.width, height=grid.height,
                  resampling=RS[resampling], dtype=ds.dtypes[0])
        if nod is not None:
            with WarpedVRT(ds, src_nodata=nod, nodata=nod, **kw) as vrt:
                arr = vrt.read(band, masked=True)
        else:
            # No nodata declared (e.g. ECOSTRESS uint8 masks where 0 is a valid value):
            # use an alpha band to mask only the area outside the source footprint.
            with WarpedVRT(ds, add_alpha=True, **kw) as vrt:
                data = vrt.read(band)
                alpha = vrt.read(vrt.count)
            arr = np.ma.masked_array(data, mask=np.broadcast_to(alpha == 0, data.shape))
        out = arr.astype(dtype).filled(np.nan) if np.issubdtype(np.dtype(dtype), np.floating) else arr.filled(0).astype(dtype)
        return out
    finally:
        if own:
            ds.close()


def reproject_array(arr: np.ndarray, src_transform, src_crs, grid: Grid, resampling="bilinear") -> np.ndarray:
    out = np.full(grid.shape, np.nan, dtype="float32")
    reproject(arr.astype("float32"), out, src_transform=src_transform, src_crs=src_crs, src_nodata=np.nan,
              dst_transform=grid.transform, dst_crs=grid.crs, dst_nodata=np.nan, resampling=RS[resampling])
    return out


def block_reduce(arr: np.ndarray, f: int, func=np.nanmean, min_valid: float = 0.5) -> np.ndarray:
    """Aggregate by an integer factor (exact nesting). Cells with < min_valid fraction of valid pixels -> NaN."""
    h, w = arr.shape
    H, W = int(np.ceil(h / f)), int(np.ceil(w / f))
    pad = np.full((H * f, W * f), np.nan, dtype="float32")
    pad[:h, :w] = arr
    blk = pad.reshape(H, f, W, f).transpose(0, 2, 1, 3).reshape(H, W, f * f)
    valid = np.isfinite(blk).mean(axis=2)
    with np.errstate(all="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            out = func(blk, axis=2).astype("float32")
    out[valid < min_valid] = np.nan
    return out


def block_fraction(mask: np.ndarray, f: int) -> np.ndarray:
    """Fraction of True pixels per block (NaN-aware: mask may be float with NaN)."""
    return block_reduce(mask.astype("float32"), f, np.nanmean, min_valid=0.01)


def write(path, arr: np.ndarray, grid: Grid, nodata=np.nan, band_names: list[str] | None = None,
          tags: dict | None = None, dtype: str | None = None) -> Path:
    """Write a 2-D or 3-D array on `grid` as a tiled, compressed GeoTIFF with overviews."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    a = arr if arr.ndim == 3 else arr[None]
    dt = dtype or str(a.dtype)
    if dt == "float64":
        dt = "float32"
    prof = grid.profile(dtype=dt, count=a.shape[0], nodata=nodata)
    if not dt.startswith("float"):
        prof["predictor"] = 2
    tmp = path.with_suffix(".tmp.tif")
    with rasterio.open(tmp, "w", **prof) as dst:
        dst.write(a.astype(dt))
        if band_names:
            for i, n in enumerate(band_names, 1):
                dst.set_band_description(i, n)
        if tags:
            dst.update_tags(**{k: str(v) for k, v in tags.items()})
        facs = [f for f in (2, 4, 8, 16, 32) if min(grid.width, grid.height) // f >= 64]
        if facs:
            dst.build_overviews(facs, Resampling.average if dt.startswith("float") else Resampling.nearest)
    os.replace(tmp, path)
    return path


def read(path, band: int | None = None) -> np.ndarray:
    with rasterio.open(path) as ds:
        if band is None and ds.count == 1:
            band = 1
        a = ds.read(band, masked=True)
    if np.issubdtype(a.dtype, np.floating):
        return a.filled(np.nan).astype("float32")
    return a.filled(0)


def read_stack(path) -> tuple[np.ndarray, list[str]]:
    with rasterio.open(path) as ds:
        a = ds.read(masked=True).astype("float32").filled(np.nan)
        names = [ds.descriptions[i] or f"b{i+1}" for i in range(ds.count)]
    return a, names
