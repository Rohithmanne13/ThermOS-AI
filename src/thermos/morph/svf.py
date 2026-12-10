"""Fast sky-view-factor and cast-shadow kernels (numba), mirroring GRASS r.skyview / r.sunmask.

SVF definition (Zakšek et al. 2011; same as GRASS r.skyview):  SVF = 1 − (1/n) Σ_i sin(γ_i),
γ_i = max(0, horizon elevation angle in direction i within `max_dist`).
Used for the region-wide 5 m SVF (SR-training guidance); the official city product comes from GRASS and the two
are cross-validated in scripts/s15_morphology.py.
"""
from __future__ import annotations

import numpy as np
from numba import njit, prange


@njit(parallel=True, fastmath=True, cache=True)
def svf_numba(dsm: np.ndarray, res: float, ndir: int = 16, max_dist: float = 100.0) -> np.ndarray:
    H, W = dsm.shape
    out = np.full((H, W), np.nan, dtype=np.float32)
    nstep = int(max_dist / res)
    dx = np.empty(ndir)
    dy = np.empty(ndir)
    for k in range(ndir):
        a = 2.0 * np.pi * k / ndir
        dx[k] = np.sin(a)
        dy[k] = -np.cos(a)
    for r in prange(H):
        for c in range(W):
            z0 = dsm[r, c]
            if not np.isfinite(z0):
                continue
            s = 0.0
            for k in range(ndir):
                best = 0.0
                for st in range(1, nstep + 1):
                    rr = int(round(r + dy[k] * st))
                    cc = int(round(c + dx[k] * st))
                    if rr < 0 or rr >= H or cc < 0 or cc >= W:
                        break
                    z = dsm[rr, cc]
                    if not np.isfinite(z):
                        continue
                    d = st * res
                    t = (z - z0) / d
                    if t > best:
                        best = t
                s += best / np.sqrt(1.0 + best * best)  # sin(atan(t))
            out[r, c] = 1.0 - s / ndir
    return out


@njit(parallel=True, fastmath=True, cache=True)
def shadow_numba(dsm: np.ndarray, res: float, sun_az_deg: float, sun_el_deg: float, max_dist: float = 300.0) -> np.ndarray:
    """1 where the cell is in cast shadow for the given sun position (azimuth clockwise from north)."""
    H, W = dsm.shape
    out = np.zeros((H, W), dtype=np.float32)
    az = np.deg2rad(sun_az_deg)
    tan_el = np.tan(np.deg2rad(sun_el_deg))
    dx = np.sin(az)
    dy = -np.cos(az)
    nstep = int(max_dist / res)
    for r in prange(H):
        for c in range(W):
            z0 = dsm[r, c]
            if not np.isfinite(z0):
                out[r, c] = np.nan
                continue
            for st in range(1, nstep + 1):
                rr = int(round(r + dy * st))
                cc = int(round(c + dx * st))
                if rr < 0 or rr >= H or cc < 0 or cc >= W:
                    break
                z = dsm[rr, cc]
                if np.isfinite(z) and (z - z0) > st * res * tan_el:
                    out[r, c] = 1.0
                    break
    return out
