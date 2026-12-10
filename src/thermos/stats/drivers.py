"""Driver-modelling utilities (plan §P9): feature table, VIF pruning, spatial CV, ALE, thresholds, AOA."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.ndimage import distance_transform_edt, uniform_filter
from sklearn.model_selection import GroupKFold

PROPOSAL_2D = ["ndvi", "ndbi", "mndwi", "imperv"]
PROPOSAL_3D = ["bldg_h_mean", "bldg_vol", "svf", "canopy_h_tree"]
ADDED = ["albedo", "canopy_cover", "canopy_cover_300m", "canopy_cover_500m", "water_frac", "water_frac_500m",
         "dist_water_m", "dist_park_m", "bldg_frac", "elev", "tpi", "shadow_frac", "irr_morning"]
GROUPS = {"2-D surface (proposal)": PROPOSAL_2D, "3-D form (proposal)": PROPOSAL_3D,
          "albedo": ["albedo"], "vegetation (added)": ["canopy_cover", "canopy_cover_300m", "canopy_cover_500m"],
          "water/park proximity": ["water_frac", "water_frac_500m", "dist_water_m", "dist_park_m"],
          "terrain": ["elev", "tpi"], "solar/shading": ["shadow_frac", "irr_morning"], "density": ["bldg_frac"]}
NICE = {"ndvi": "NDVI", "ndbi": "NDBI", "mndwi": "MNDWI", "imperv": "Imperviousness", "bldg_h_mean": "Building height",
        "bldg_vol": "Building volume density", "svf": "Sky view factor", "canopy_h_tree": "Canopy height",
        "albedo": "Albedo", "canopy_cover": "Canopy cover", "canopy_cover_300m": "Canopy cover (300 m)",
        "canopy_cover_500m": "Canopy cover (500 m)", "water_frac": "Water fraction", "water_frac_500m": "Water fraction (500 m)",
        "dist_water_m": "Distance to water", "dist_park_m": "Distance to park", "bldg_frac": "Building plan fraction",
        "elev": "Elevation", "tpi": "Topographic position", "shadow_frac": "Shadow fraction (overpass)",
        "irr_morning": "Morning irradiance"}


def focal_mean(a, k):
    v = np.isfinite(a)
    s = uniform_filter(np.where(v, a, 0.0), k, mode="nearest")
    n = uniform_filter(v.astype(float), k, mode="nearest")
    with np.errstate(all="ignore"):
        return (s / n).astype("float32")


def distance_to(mask: np.ndarray, res: float) -> np.ndarray:
    if not mask.any():
        return np.full(mask.shape, np.nan, "float32")
    return (distance_transform_edt(~mask) * res).astype("float32")


def vif_prune(df: pd.DataFrame, cols: list[str], thr: float = 7.0, keep_first: list[str] | None = None) -> list[str]:
    from statsmodels.stats.outliers_influence import variance_inflation_factor
    cols = list(cols)
    while True:
        X = (df[cols] - df[cols].mean()) / df[cols].std()
        v = [variance_inflation_factor(X.values, i) for i in range(len(cols))]
        i = int(np.argmax(v))
        if v[i] <= thr:
            return cols
        if keep_first and cols[i] in keep_first and len([c for c in cols if c not in keep_first]) > 0:
            cand = [(vv, c) for vv, c in zip(v, cols) if c not in keep_first]
            cols.remove(max(cand)[1])
        else:
            cols.pop(i)


def spatial_folds(x, y, block_m: float, k: int = 5, seed: int = 0):
    bid = (np.floor(x / block_m).astype(int) * 100000 + np.floor(y / block_m).astype(int))
    rng = np.random.default_rng(seed)
    ub = np.unique(bid)
    perm = {b: i for i, b in enumerate(rng.permutation(ub))}
    grp = np.array([perm[b] for b in bid])
    return list(GroupKFold(k).split(x, groups=grp)), grp


def ale_1d(model, X: pd.DataFrame, feat: str, bins: int = 20):
    """First-order accumulated local effects (Apley & Zhu 2020)."""
    z = np.unique(np.quantile(X[feat], np.linspace(0, 1, bins + 1)))
    idx = np.clip(np.digitize(X[feat], z[1:-1]), 0, len(z) - 2)
    eff = np.zeros(len(z) - 1)
    for k in range(len(z) - 1):
        m = idx == k
        if m.sum() == 0:
            continue
        lo, hi = X[m].copy(), X[m].copy()
        lo[feat], hi[feat] = z[k], z[k + 1]
        eff[k] = np.mean(model.predict(hi) - model.predict(lo))
    ale = np.concatenate([[0], np.cumsum(eff)])
    w = np.bincount(idx, minlength=len(z) - 1)
    centre = np.sum(((ale[:-1] + ale[1:]) / 2) * w) / w.sum()
    return z, ale - centre


def breakpoint(x, y, n_boot: int = 100, seed: int = 0):
    """One-breakpoint segmented regression (piecewise-regression package) + bootstrap CI of the breakpoint."""
    import piecewise_regression as pw
    out = dict(breakpoint=np.nan, ci_low=np.nan, ci_high=np.nan, slope_before=np.nan, slope_after=np.nan, davies_p=np.nan)
    try:
        f = pw.Fit(x, y, n_breakpoints=1, n_boot=0)
        r = f.get_results()
        if not r["converged"]:
            return out
        est = r["estimates"]
        out.update(breakpoint=est["breakpoint1"]["estimate"], slope_before=est["alpha1"]["estimate"],
                   slope_after=est["alpha2"]["estimate"], davies_p=r.get("davies", np.nan))
    except Exception:
        return out
    rng = np.random.default_rng(seed)
    bs = []
    for _ in range(n_boot):
        i = rng.integers(0, len(x), len(x))
        try:
            ff = pw.Fit(x[i], y[i], n_breakpoints=1, n_boot=0, start_values=[out["breakpoint"]])
            rr = ff.get_results()
            if rr["converged"]:
                bs.append(rr["estimates"]["breakpoint1"]["estimate"])
        except Exception:
            pass
    if len(bs) >= 20:
        out["ci_low"], out["ci_high"] = np.percentile(bs, [2.5, 97.5])
    return out


def aoa_index(X_train: np.ndarray, X_new: np.ndarray, weights: np.ndarray, folds_grp: np.ndarray):
    """Area of applicability (Meyer & Pebesma 2021): dissimilarity index DI = d_min / mean pairwise training distance,
    threshold = upper whisker of cross-validated training DIs."""
    from sklearn.neighbors import NearestNeighbors
    mu, sd = X_train.mean(0), X_train.std(0) + 1e-9
    A = (X_train - mu) / sd * weights
    B = (X_new - mu) / sd * weights
    rng = np.random.default_rng(0)
    s = A[rng.choice(len(A), min(2000, len(A)), replace=False)]
    dbar = np.mean(np.sqrt(((s[:, None] - s[None]) ** 2).sum(-1))[np.triu_indices(len(s), 1)])
    di_tr = np.empty(len(A))
    for gid in np.unique(folds_grp):
        m = folds_grp == gid
        nn = NearestNeighbors(n_neighbors=1).fit(A[~m])
        di_tr[m] = nn.kneighbors(A[m])[0][:, 0] / dbar
    q1, q3 = np.percentile(di_tr, [25, 75])
    thr = q3 + 1.5 * (q3 - q1)
    nn = NearestNeighbors(n_neighbors=1).fit(A)
    di = nn.kneighbors(B)[0][:, 0] / dbar
    return di, thr
