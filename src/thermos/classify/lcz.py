"""Local Climate Zones (Stewart & Oke 2012, ref [5]) — rule-based labelling from measured morphology,
property-range plausibility check, official colour palette, simplified WUDAPT similarity weights."""
from __future__ import annotations

import numpy as np

LCZ_CODES = list(range(1, 18))                 # 1..10 built, 11..17 = A..G
LCZ_LABELS = ["1 Compact high-rise", "2 Compact mid-rise", "3 Compact low-rise", "4 Open high-rise",
              "5 Open mid-rise", "6 Open low-rise", "7 Lightweight low-rise", "8 Large low-rise",
              "9 Sparsely built", "10 Heavy industry", "A Dense trees", "B Scattered trees", "C Bush, scrub",
              "D Low plants", "E Bare rock or paved", "F Bare soil or sand", "G Water"]
LCZ_COLORS = ["#8c0000", "#d10000", "#ff0000", "#bf4d00", "#ff6600", "#ff9955", "#faee05", "#bcbcbc", "#ffccaa",
              "#555555", "#006a00", "#00aa00", "#648525", "#b9db79", "#000000", "#fbf7ae", "#6a6aff"]

# Stewart & Oke (2012) Table 3 ranges (SVF, building surface fraction %, impervious %, pervious %, height m).
# Transcribed from the paper; None = not constrained.  Verify against the original table before citing values.
SO_RANGES = {
    1: dict(svf=(0.2, 0.4), bsf=(40, 60), isf=(40, 60), psf=(0, 10), h=(25, 999)),
    2: dict(svf=(0.3, 0.6), bsf=(40, 70), isf=(30, 50), psf=(0, 20), h=(10, 25)),
    3: dict(svf=(0.2, 0.6), bsf=(40, 70), isf=(20, 50), psf=(0, 30), h=(3, 10)),
    4: dict(svf=(0.5, 0.7), bsf=(20, 40), isf=(30, 40), psf=(30, 40), h=(25, 999)),
    5: dict(svf=(0.5, 0.8), bsf=(20, 40), isf=(30, 50), psf=(20, 40), h=(10, 25)),
    6: dict(svf=(0.6, 0.9), bsf=(20, 40), isf=(20, 50), psf=(30, 60), h=(3, 10)),
    7: dict(svf=(0.2, 0.5), bsf=(60, 90), isf=(0, 20), psf=(0, 30), h=(2, 4)),
    8: dict(svf=(0.7, 1.0), bsf=(30, 50), isf=(40, 50), psf=(0, 20), h=(3, 10)),
    9: dict(svf=(0.8, 1.0), bsf=(10, 20), isf=(0, 20), psf=(60, 80), h=(3, 10)),
    10: dict(svf=(0.6, 0.9), bsf=(20, 30), isf=(20, 40), psf=(40, 50), h=(5, 15)),
    11: dict(svf=(0.0, 0.4), bsf=(0, 10), isf=(0, 10), psf=(90, 100), h=None),
    12: dict(svf=(0.5, 0.8), bsf=(0, 10), isf=(0, 10), psf=(90, 100), h=None),
    13: dict(svf=(0.7, 0.9), bsf=(0, 10), isf=(0, 10), psf=(90, 100), h=None),
    14: dict(svf=(0.9, 1.0), bsf=(0, 10), isf=(0, 10), psf=(90, 100), h=None),
    15: dict(svf=(0.9, 1.0), bsf=(0, 10), isf=(90, 100), psf=(0, 10), h=None),
    16: dict(svf=(0.9, 1.0), bsf=(0, 10), isf=(0, 10), psf=(90, 100), h=None),
    17: dict(svf=(0.9, 1.0), bsf=(0, 10), isf=(0, 10), psf=(90, 100), h=None),
}


def rule_based(bsf, h, isf, tree, shrub, lowveg, bare, water, footprint_m2):
    """Morphology-based LCZ assignment per 100 m cell (fractions 0..1, height m). Returns uint8 codes 1..17."""
    out = np.full(bsf.shape, 14, dtype="uint8")                     # default: D low plants
    nat = bsf < 0.10
    out[nat & (lowveg >= 0.3)] = 14
    out[nat & (shrub >= 0.4)] = 13
    out[nat & (bare >= 0.5)] = 16
    out[nat & (isf >= 0.5)] = 15
    out[nat & (tree >= 0.3)] = 12
    out[nat & (tree >= 0.6)] = 11
    b = ~nat
    hi, mid, low = h >= 25, (h >= 10) & (h < 25), h < 10
    compact, opn, sparse = bsf >= 0.40, (bsf >= 0.20) & (bsf < 0.40), (bsf >= 0.10) & (bsf < 0.20)
    out[b & compact & hi] = 1
    out[b & compact & mid] = 2
    out[b & compact & low] = 3
    out[b & opn & hi] = 4
    out[b & opn & mid] = 5
    out[b & opn & low] = 6
    out[b & sparse] = 9
    out[b & (bsf >= 0.6) & (h < 4.5)] = 7
    out[b & (bsf >= 0.25) & low & (footprint_m2 >= 800)] = 8
    out[water >= 0.6] = 17
    return out


def similarity_weights() -> np.ndarray:
    """Simplified WUDAPT-style similarity for weighted accuracy (1 same; 0.5 same morphology family; 0.25 built-
    built / natural-natural; 0 built-natural). Bechtel et al. (2017) use a tuned matrix — this is an approximation."""
    W = np.zeros((17, 17))
    fam = {1: "c", 2: "c", 3: "c", 4: "o", 5: "o", 6: "o", 7: "c", 8: "l", 9: "o", 10: "l",
           11: "t", 12: "t", 13: "v", 14: "v", 15: "b", 16: "b", 17: "w"}
    for i in range(1, 18):
        for j in range(1, 18):
            if i == j:
                W[i - 1, j - 1] = 1
            elif fam[i] == fam[j]:
                W[i - 1, j - 1] = 0.5
            elif (i <= 10) == (j <= 10):
                W[i - 1, j - 1] = 0.25
    return W


def plausibility(code, svf, bsf, isf, psf, h) -> dict:
    """Share of cells of each LCZ whose measured properties fall inside the Stewart & Oke ranges."""
    res = {}
    for c, r in SO_RANGES.items():
        m = code == c
        if m.sum() < 5:
            continue
        checks = []
        for key, val, scale in [("svf", svf, 1), ("bsf", bsf, 100), ("isf", isf, 100), ("psf", psf, 100), ("h", h, 1)]:
            if r.get(key) is None:
                continue
            lo, hi = r[key]
            v = val[m] * scale
            tol = 0.1 * (hi - lo if hi < 900 else lo)
            checks.append(((v >= lo - tol) & (v <= hi + tol)).mean())
        res[LCZ_LABELS[c - 1]] = dict(n=int(m.sum()), share_within=float(np.mean(checks)),
                                      **{k: float(np.mean(x)) for k, x in zip(["svf", "bsf", "isf", "psf", "h"], [svf[m], bsf[m], isf[m], psf[m], h[m]])})
    return res
