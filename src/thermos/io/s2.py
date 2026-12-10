"""Sentinel-2 L2A seasonal median composites on a master grid (Planetary Computer + odc-stac).

Cloud masking uses the Scene Classification Layer (SCL). Cloud Score+ is an Earth-Engine-only product;
gee/s2_cloudscoreplus.js gives the GEE alternative. Processing baseline >= 04.00 (from 25 Jan 2022) adds a
+1000 DN offset, which is removed here (BOA_ADD_OFFSET = -1000).
"""
from __future__ import annotations

import datetime as dt

import dask
import numpy as np
import planetary_computer as pc
from odc.geo.geobox import GeoBox
from odc.stac import load
from pyproj import Transformer

from ..config import Grid
from .stac import search

BANDS = ["B02", "B03", "B04", "B05", "B06", "B07", "B08", "B8A", "B11", "B12"]
NAMES = ["blue", "green", "red", "re1", "re2", "re3", "nir", "nir2", "swir1", "swir2"]
BAD_SCL = [0, 1, 3, 8, 9, 10]  # no-data, saturated/defective, cloud shadow, cloud medium, cloud high, thin cirrus


def grid_bbox_ll(grid: Grid) -> list[float]:
    t = Transformer.from_crs(grid.crs, "EPSG:4326", always_xy=True)
    x0, y0, x1, y1 = grid.bounds
    xs, ys = t.transform([x0, x1, x0, x1], [y0, y0, y1, y1])
    return [min(xs), min(ys), max(xs), max(ys)]


def composite(grid: Grid, start: str, end: str, max_cloud: float = 20, chunks: int = 512,
              workers: int = 4) -> tuple[np.ndarray, list[str], int]:
    """Median composite (float32 reflectance, NaN where never clear) + valid-observation count band."""
    items = search("sentinel-2-l2a", bbox=grid_bbox_ll(grid), datetime=f"{start}/{end}",
                   query={"eo:cloud_cover": {"lt": max_cloud}})
    if not items:
        raise RuntimeError(f"no S2 items {start}..{end}")
    gbox = GeoBox((grid.height, grid.width), grid.transform, grid.crs)

    def _load(bands):
        # load per band with freshly signed URLs: Planetary Computer SAS tokens expire during long composites,
        # and odc-stac (fail_on_error=False) would otherwise return silent all-nodata bands
        return load(items, bands=bands, geobox=gbox, chunks={"x": chunks, "y": chunks}, groupby="solar_day",
                    resampling={"SCL": "nearest", "*": "bilinear"}, patch_url=lambda u: pc.sign(u.split("?")[0]), fail_on_error=True)

    with dask.config.set(scheduler="threads", num_workers=workers):
        scl = _load(["SCL"])
        times = scl.time.values.astype("datetime64[D]").astype(object)
        good = (~scl.SCL.isin(BAD_SCL) & (scl.SCL > 0)).compute()
    offs = np.array([1000.0 if t >= dt.date(2022, 1, 25) else 0.0 for t in times], dtype="float32")
    out = []
    nvalid = good.sum("time").values.astype("float32")
    for b in BANDS:
        for attempt in range(3):
            try:
                with dask.config.set(scheduler="threads", num_workers=workers):
                    ds = _load([b])
                    v = ds[b].astype("float32")
                    v = v.where(good.values & (v > 0))
                    v = (v - offs[:, None, None]) / 10000.0
                    med = v.median("time", skipna=True).compute().values.astype("float32")
                break
            except Exception:
                if attempt == 2:
                    raise
        if np.isnan(med).mean() > 0.9:
            raise RuntimeError(f"band {b} came back empty")
        out.append(np.clip(med, 0, 1.5))
    arr = np.stack(out + [nvalid])
    arr[:-1, nvalid == 0] = np.nan
    return arr, NAMES + ["n_valid"], len(set(times))
