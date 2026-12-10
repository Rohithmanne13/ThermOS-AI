"""Regression-based thermal downscaling baselines (plan §P6.3, RQ2).

All functions take the coarse LST field `lr` (h, w), guidance at fine scale `G` (C, H, W) with H = f*h, W = f*w,
and return the fine-scale estimate (H, W). Residual correction (adding back the interpolated coarse residual) is
applied as in the original methods so that the coarse-scale observation is honoured.

bicubic  : plain bicubic interpolation of the coarse field
tsharp   : Agam et al. (2007) — LST = a + b·fc, fc = 1 − ((NDVImax − NDVI)/(NDVImax − NDVImin))^0.625
distrad  : Kustas et al. (2003) — LST = a + b·NDVI + c·NDVI²
rf       : Hutengs & Vohland (2016) — random-forest regression on all guidance variables
atprk    : Wang et al. (2015) area-to-point regression kriging — linear regression trend + area-to-point kriging of
           the coarse residuals. Because all coarse blocks are identical squares on a regular lattice, the ATPK
           weights depend only on the sub-pixel position, so the kriging reduces to f² small convolutions.
"""
from __future__ import annotations

import numpy as np
import torch
import torch.nn.functional as F
from scipy.optimize import curve_fit
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression


def fill_nan_nearest(a: np.ndarray) -> np.ndarray:
    from scipy.ndimage import distance_transform_edt
    m = ~np.isfinite(a)
    if not m.any():
        return a
    if m.all():
        return np.zeros_like(a)
    idx = distance_transform_edt(m, return_distances=False, return_indices=True)
    return a[tuple(idx)]


def upsample(lr: np.ndarray, f: int, mode="bicubic") -> np.ndarray:
    t = torch.from_numpy(fill_nan_nearest(lr).astype("float32"))[None, None]
    return F.interpolate(t, scale_factor=f, mode=mode, align_corners=False)[0, 0].numpy()


def block_mean(a: np.ndarray, f: int) -> np.ndarray:
    H, W = a.shape
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return np.nanmean(a[: H // f * f, : W // f * f].reshape(H // f, f, W // f, f), axis=(1, 3))


def bicubic(lr, G, f, **_):
    return upsample(lr, f)


def _resid_correct(pred_fine, pred_coarse, lr, f):
    r = lr - pred_coarse
    return pred_fine + upsample(np.where(np.isfinite(r), r, 0), f)


def tsharp(lr, G, f, ndvi_idx=0, **_):
    nd = G[ndvi_idx]
    lo, hi = np.nanpercentile(nd, 1), np.nanpercentile(nd, 99)
    fc = 1 - np.clip((hi - nd) / max(hi - lo, 1e-6), 0, 1) ** 0.625
    fcc = block_mean(fc, f)
    ok = np.isfinite(fcc) & np.isfinite(lr)
    b, a = np.polyfit(fcc[ok], lr[ok], 1)
    return _resid_correct(a + b * fc, a + b * fcc, lr, f)


def distrad(lr, G, f, ndvi_idx=0, **_):
    nd = G[ndvi_idx]
    ndc = block_mean(nd, f)
    ok = np.isfinite(ndc) & np.isfinite(lr)
    c2, c1, c0 = np.polyfit(ndc[ok], lr[ok], 2)
    return _resid_correct(c0 + c1 * nd + c2 * nd ** 2, c0 + c1 * ndc + c2 * ndc ** 2, lr, f)


def _design(G, f=None):
    X = G if f is None else np.stack([block_mean(g, f) for g in G])
    return np.nan_to_num(X.reshape(X.shape[0], -1).T)


def rf(lr, G, f, seed=0, **_):
    Xc = _design(G, f)
    y = lr.ravel()
    ok = np.isfinite(y)
    m = RandomForestRegressor(n_estimators=200, min_samples_leaf=3, n_jobs=8, random_state=seed).fit(Xc[ok], y[ok])
    fine = m.predict(_design(G)).reshape(G.shape[1:])
    coarse = m.predict(Xc).reshape(lr.shape)
    return _resid_correct(fine, coarse, lr, f)


# ---------------- ATPRK ----------------
def _exp_cov(h, sill, rng):
    return sill * np.exp(-3.0 * h / rng)


def _fit_variogram(res: np.ndarray, max_lag: int = 8):
    """Empirical isotropic semivariogram on the coarse lattice (lags in coarse cells) + exponential fit."""
    lags, gam = [], []
    for L in range(1, max_lag + 1):
        d = []
        for dy, dx in [(0, L), (L, 0)]:
            a, b = res[: res.shape[0] - dy, : res.shape[1] - dx], res[dy:, dx:]
            v = np.isfinite(a) & np.isfinite(b)
            if v.sum() > 20:
                d.append(0.5 * np.mean((a[v] - b[v]) ** 2))
        if d:
            lags.append(L); gam.append(np.mean(d))
    lags, gam = np.array(lags, float), np.array(gam, float)
    if len(lags) < 3:
        return float(np.nanvar(res)), 3.0, 0.0
    f = lambda h, n, s, r: n + s * (1 - np.exp(-3 * h / r))
    try:
        (n, s, r), _ = curve_fit(f, lags, gam, p0=[gam[0] * 0.2, gam[-1], 3.0],
                                 bounds=([0, 1e-6, 0.3], [np.inf, np.inf, 50]))
    except Exception:
        n, s, r = gam[0] * 0.2, gam[-1], 3.0
    return float(s), float(r), float(n)


def atpk_weights(f: int, sill: float, rng_coarse: float, radius: int = 2, sub: int = 4):
    """Simple-kriging ATPK weights for each of the f×f sub-positions using a (2r+1)² block neighbourhood.
    Point covariance = exponential with range expressed in coarse-cell units (block-fitted, regularised approx.)."""
    n = 2 * radius + 1
    offs = [(i, j) for i in range(-radius, radius + 1) for j in range(-radius, radius + 1)]
    u = (np.arange(sub) + 0.5) / sub - 0.5                  # sub-points inside a unit block
    P = np.array([(a, b) for a in u for b in u])             # (sub², 2)

    def cbb(di, dj):
        q = P[None, :, :] - (P[:, None, :] + np.array([di, dj]))
        return _exp_cov(np.hypot(q[..., 0], q[..., 1]), sill, rng_coarse).mean()

    Cbb = np.array([[cbb(a[0] - b[0], a[1] - b[1]) for b in offs] for a in offs]) + 1e-9 * np.eye(n * n)
    W = np.zeros((f, f, n, n), "float32")
    for si in range(f):
        for sj in range(f):
            pt = np.array([(si + 0.5) / f - 0.5, (sj + 0.5) / f - 0.5])
            cbp = np.array([_exp_cov(np.hypot(*(P + np.array(o) - pt).T), sill, rng_coarse).mean() for o in offs])
            W[si, sj] = np.linalg.solve(Cbb, cbp).reshape(n, n)
    return W


def atprk(lr, G, f, radius=2, **_):
    Xc = _design(G, f)
    y = lr.ravel()
    ok = np.isfinite(y)
    reg = LinearRegression().fit(Xc[ok], y[ok])
    trend_f = reg.predict(_design(G)).reshape(G.shape[1:])
    trend_c = reg.predict(Xc).reshape(lr.shape)
    res = lr - trend_c
    sill, rng_c, nug = _fit_variogram(res)
    W = atpk_weights(f, sill, rng_c, radius)
    r0 = np.nan_to_num(res - np.nanmean(res))
    rp = np.pad(r0, radius, mode="reflect")
    t = torch.from_numpy(rp.astype("float32"))[None, None]
    out = np.zeros((lr.shape[0], f, lr.shape[1], f), "float32")
    for si in range(f):
        for sj in range(f):
            k = torch.from_numpy(W[si, sj])[None, None]
            out[:, si, :, sj] = F.conv2d(t, k)[0, 0].numpy()
    resid_fine = out.reshape(lr.shape[0] * f, lr.shape[1] * f) + np.nanmean(res)
    return trend_f + resid_fine


METHODS = {"bicubic": bicubic, "tsharp": tsharp, "distrad": distrad, "rf": rf, "atprk": atprk}
