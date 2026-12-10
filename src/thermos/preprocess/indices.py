"""Spectral indices (plan §P2.4). Inputs are surface reflectance arrays (0–1)."""
from __future__ import annotations

import numpy as np


def nd(a, b):
    with np.errstate(all="ignore"):
        return ((a - b) / (a + b)).astype("float32")


def ndvi(nir, red):
    return nd(nir, red)


def ndbi(swir1, nir):
    return nd(swir1, nir)


def mndwi(green, swir1):
    return nd(green, swir1)


def ndwi(green, nir):
    return nd(green, nir)


def savi(nir, red, L=0.5):
    with np.errstate(all="ignore"):
        return ((1 + L) * (nir - red) / (nir + red + L)).astype("float32")


def bsi(swir1, red, nir, blue):
    with np.errstate(all="ignore"):
        return (((swir1 + red) - (nir + blue)) / ((swir1 + red) + (nir + blue))).astype("float32")


def albedo_liang(blue, red, nir, swir1, swir2):
    """Liang (2001) narrow-to-broadband shortwave albedo (Landsat TM/ETM+ coefficients; applied to S2/L8 equivalents)."""
    return (0.356 * blue + 0.130 * red + 0.373 * nir + 0.085 * swir1 + 0.072 * swir2 - 0.0018).astype("float32")


def s2_indices(stack: np.ndarray, names: list[str]) -> dict[str, np.ndarray]:
    b = {n: stack[i] for i, n in enumerate(names)}
    return dict(ndvi=ndvi(b["nir"], b["red"]), ndbi=ndbi(b["swir1"], b["nir"]), mndwi=mndwi(b["green"], b["swir1"]),
                ndwi=ndwi(b["green"], b["nir"]), savi=savi(b["nir"], b["red"]), bsi=bsi(b["swir1"], b["red"], b["nir"], b["blue"]),
                albedo=albedo_liang(b["blue"], b["red"], b["nir"], b["swir1"], b["swir2"]))
