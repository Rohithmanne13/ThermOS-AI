"""Project configuration: paths, CRS and the master grids (see plan §4)."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, asdict
from functools import lru_cache
from pathlib import Path

import numpy as np
import yaml
from affine import Affine

REPO = Path(__file__).resolve().parents[2]
CONFIG_FILE = REPO / "configs" / "project.yaml"


@lru_cache
def cfg() -> dict:
    with open(CONFIG_FILE) as f:
        return yaml.safe_load(f)


def data_root() -> Path:
    """configs/project.yaml data_root, unless the THERMOS_DATA environment variable overrides it."""
    return Path(os.environ.get("THERMOS_DATA") or cfg()["data_root"])


def D(*parts) -> Path:
    """Path under the data root, creating parent folders."""
    p = data_root().joinpath(*parts)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def OUT(*parts) -> Path:
    """Path under the repo outputs folder (deliverables), creating parent folders."""
    p = REPO.joinpath(cfg()["outputs_dir"], *parts)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def CRS() -> str:
    return cfg()["crs"]


@dataclass(frozen=True)
class Grid:
    """A north-up raster grid in the project CRS."""
    name: str
    x0: float          # west edge
    y1: float          # north edge
    res: float
    width: int
    height: int
    crs: str = "EPSG:32643"

    @property
    def transform(self) -> Affine:
        return Affine(self.res, 0, self.x0, 0, -self.res, self.y1)

    @property
    def shape(self) -> tuple[int, int]:
        return (self.height, self.width)

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        return (self.x0, self.y1 - self.height * self.res, self.x0 + self.width * self.res, self.y1)

    def coarsen(self, factor: int, name: str | None = None) -> "Grid":
        return Grid(name or f"{self.name}_x{factor}", self.x0, self.y1, self.res * factor,
                    int(np.ceil(self.width / factor)), int(np.ceil(self.height / factor)), self.crs)

    def with_res(self, res: float, name: str) -> "Grid":
        """Same origin, different resolution (extent rounded up)."""
        w = int(np.ceil(self.width * self.res / res))
        h = int(np.ceil(self.height * self.res / res))
        return Grid(name, self.x0, self.y1, res, w, h, self.crs)

    def xy(self) -> tuple[np.ndarray, np.ndarray]:
        """Cell-centre coordinate arrays (2-D)."""
        xs = self.x0 + (np.arange(self.width) + 0.5) * self.res
        ys = self.y1 - (np.arange(self.height) + 0.5) * self.res
        return np.meshgrid(xs, ys)

    def profile(self, dtype="float32", count=1, nodata=np.nan) -> dict:
        return dict(driver="GTiff", dtype=dtype, count=count, nodata=nodata, width=self.width,
                    height=self.height, crs=self.crs, transform=self.transform, tiled=True,
                    blockxsize=256, blockysize=256, compress="deflate", predictor=2 if dtype.startswith(("int", "uint")) else 3,
                    BIGTIFF="IF_SAFER")


def grid_from_bounds(name: str, bounds, res: float, snap: float, crs: str = "EPSG:32643") -> Grid:
    minx, miny, maxx, maxy = bounds
    x0 = np.floor(minx / snap) * snap
    x1 = np.ceil(maxx / snap) * snap
    y0 = np.floor(miny / snap) * snap
    y1 = np.ceil(maxy / snap) * snap
    return Grid(name, float(x0), float(y1), float(res), int(round((x1 - x0) / res)), int(round((y1 - y0) / res)), crs)


GRIDS_FILE = REPO / "configs" / "grids.json"


def save_grids(grids: dict[str, Grid]) -> None:
    with open(GRIDS_FILE, "w") as f:
        json.dump({k: asdict(v) for k, v in grids.items()}, f, indent=2)


@lru_cache
def grids() -> dict[str, Grid]:
    with open(GRIDS_FILE) as f:
        return {k: Grid(**v) for k, v in json.load(f).items()}


def G(name: str) -> Grid:
    return grids()[name]
