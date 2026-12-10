"""LULC classification on the 10 m city grid (plan §P3): RF, SVM, U-Net, Gaussian MLC and the Hybrid Bayesian
Classifier (HBC, ref [3]: MLC with pixel-wise class priors from fully-constrained unmixing of a coarser,
spectrally different dataset — here Landsat 30 m surface reflectance).

Classes: 1 Built-up · 2 Tree canopy · 3 Low vegetation · 4 Bare/soil/rock/construction · 5 Water
"""
from __future__ import annotations

import numpy as np
from scipy.ndimage import uniform_filter
from scipy.optimize import nnls

CLASSES = [1, 2, 3, 4, 5]
NAMES = ["Built-up", "Tree canopy", "Low vegetation", "Bare", "Water"]
COLORS = ["#d7301f", "#1a9850", "#a6d96a", "#d9b365", "#2b83ba"]

# crosswalks from reference products to the ThermOS 5-class scheme
WC2TH = {10: 2, 20: 3, 30: 3, 40: 3, 50: 1, 60: 4, 80: 5, 90: 3, 95: 2, 100: 3}
ESRI2TH = {1: 5, 2: 2, 4: 3, 5: 3, 7: 1, 8: 4, 11: 3}
BHUVAN2TH = {"Built-up": 1, "Built-Up": 1, "Built up": 1, "Built Up": 1, "Builtup": 1, "Forest": 2, "Agriculture": 3, "Agricultural Land": 3,
             "Grass/Grazing": 3, "Grassland": 3, "Wastelands": 4, "Barren/unculturable/Wastelands": 4,
             "Water bodies": 5, "Waterbodies": 5, "Wetlands": 5}


def remap(a: np.ndarray, table: dict) -> np.ndarray:
    out = np.zeros(a.shape, dtype="uint8")
    for k, v in table.items():
        out[a == k] = v
    return out


def pixel_features(b: dict, extra: dict | None = None) -> tuple[np.ndarray, list[str]]:
    """Per-pixel feature cube (F, H, W): S2 bands, indices, NIR texture (local SD 3x3/7x7), optional extras."""
    feats, names = [], []
    for k in ["blue", "green", "red", "re1", "re2", "re3", "nir", "nir2", "swir1", "swir2"]:
        if k in b:
            feats.append(b[k]); names.append(k)
    from ..preprocess.indices import ndvi, ndbi, mndwi, ndwi, bsi, albedo_liang
    feats += [ndvi(b["nir"], b["red"]), ndbi(b["swir1"], b["nir"]), mndwi(b["green"], b["swir1"]),
              ndwi(b["green"], b["nir"]), bsi(b["swir1"], b["red"], b["nir"], b["blue"]),
              albedo_liang(b["blue"], b["red"], b["nir"], b["swir1"], b["swir2"])]
    names += ["ndvi", "ndbi", "mndwi", "ndwi", "bsi", "albedo"]
    nir = np.nan_to_num(b["nir"], nan=np.nanmean(b["nir"]))
    for k in (3, 7):
        m = uniform_filter(nir, k)
        sd = np.sqrt(np.maximum(uniform_filter(nir * nir, k) - m * m, 0))
        feats.append(sd.astype("float32")); names.append(f"nir_sd{k}")
    for k, v in (extra or {}).items():
        feats.append(v.astype("float32")); names.append(k)
    return np.stack(feats).astype("float32"), names


# ---------------- Gaussian maximum likelihood + HBC ----------------
class GaussianMLC:
    def __init__(self, reg: float = 1e-4):
        self.reg = reg

    def fit(self, X, y):
        self.classes_ = np.unique(y)
        self.mu, self.icov, self.logdet = [], [], []
        for c in self.classes_:
            Xc = X[y == c]
            mu = Xc.mean(0)
            cov = np.cov(Xc, rowvar=False) + self.reg * np.eye(X.shape[1]) * np.trace(np.cov(Xc, rowvar=False)) / X.shape[1]
            sign, ld = np.linalg.slogdet(cov)
            self.mu.append(mu); self.icov.append(np.linalg.inv(cov)); self.logdet.append(ld)
        return self

    def loglik(self, X) -> np.ndarray:
        out = np.empty((X.shape[0], len(self.classes_)), dtype="float64")
        for k in range(len(self.classes_)):
            d = X - self.mu[k]
            out[:, k] = -0.5 * np.einsum("ij,jk,ik->i", d, self.icov[k], d) - 0.5 * self.logdet[k]
        return out

    def predict(self, X, log_prior: np.ndarray | None = None) -> np.ndarray:
        ll = self.loglik(X)
        if log_prior is not None:
            ll = ll + log_prior
        return self.classes_[np.argmax(ll, 1)]


def fcls(pixels: np.ndarray, E: np.ndarray, delta: float = 1e3) -> np.ndarray:
    """Fully-constrained least-squares unmixing (non-negative + sum-to-one via the augmented-row trick).
    pixels: (N, B) ; E: (B, K) endmember matrix -> abundances (N, K)."""
    B, K = E.shape
    Ea = np.vstack([E, delta * np.ones((1, K))])
    out = np.zeros((pixels.shape[0], K), dtype="float32")
    for i, x in enumerate(pixels):
        if not np.all(np.isfinite(x)):
            out[i] = np.nan
            continue
        out[i], _ = nnls(Ea, np.append(x, delta))
    return out
