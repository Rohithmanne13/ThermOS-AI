"""Accuracy assessment (plan §P3.6): confusion matrix, OA, UA/PA, F1, macro-F1, Cohen's kappa,
quantity/allocation disagreement (Pontius & Millones 2011), Olofsson et al. (2014) area-adjusted accuracy and
area estimates with 95 % CIs, pairwise McNemar tests (Foody 2004), WUDAPT-style LCZ metrics.
"""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd
from scipy.stats import chi2


def confusion(ref, pred, labels) -> np.ndarray:
    """Rows = map (predicted) class, columns = reference class (remote-sensing convention)."""
    idx = {c: i for i, c in enumerate(labels)}
    m = np.zeros((len(labels), len(labels)), dtype=np.int64)
    for r, p in zip(ref, pred):
        if r in idx and p in idx:
            m[idx[p], idx[r]] += 1
    return m


def metrics(cm: np.ndarray, labels, names=None) -> dict:
    n = cm.sum()
    oa = np.trace(cm) / n
    ua = np.diag(cm) / np.maximum(cm.sum(1), 1)          # user's  (precision, row)
    pa = np.diag(cm) / np.maximum(cm.sum(0), 1)          # producer's (recall, column)
    f1 = np.where(ua + pa > 0, 2 * ua * pa / np.maximum(ua + pa, 1e-12), 0)
    pe = (cm.sum(0) * cm.sum(1)).sum() / n ** 2
    kappa = (oa - pe) / (1 - pe)
    p = cm / n
    q = np.abs(p.sum(1) - p.sum(0)).sum() / 2            # quantity disagreement
    a = (1 - oa) - q                                      # allocation disagreement
    names = names or [str(l) for l in labels]
    per = pd.DataFrame({"class": names, "users_acc": ua, "producers_acc": pa, "f1": f1,
                        "n_map": cm.sum(1), "n_ref": cm.sum(0)})
    return dict(n=int(n), oa=float(oa), kappa=float(kappa), macro_f1=float(f1.mean()),
                quantity_disagreement=float(q), allocation_disagreement=float(a), per_class=per)


def olofsson(cm: np.ndarray, map_area_px: np.ndarray, pixel_area: float, names) -> dict:
    """Stratified estimators (strata = map classes). cm rows=map, cols=ref (counts from the stratified sample)."""
    W = map_area_px / map_area_px.sum()
    n_i = cm.sum(1).astype(float)
    p = (W[:, None] * cm / np.maximum(n_i[:, None], 1))   # estimated area proportions p_ij
    oa = np.trace(p)
    ua = np.diag(p) / np.maximum(p.sum(1), 1e-12)
    pa = np.diag(p) / np.maximum(p.sum(0), 1e-12)
    area_prop = p.sum(0)
    # standard errors (Olofsson et al. 2014, eqs. 5, 10)
    se_prop = np.sqrt(((W[:, None] ** 2) * (cm / np.maximum(n_i[:, None], 1)) * (1 - cm / np.maximum(n_i[:, None], 1))
                       / np.maximum(n_i[:, None] - 1, 1)).sum(0))
    se_oa = np.sqrt((W ** 2 * ua * (1 - ua) / np.maximum(n_i - 1, 1)).sum())
    A = map_area_px.sum() * pixel_area
    df = pd.DataFrame({"class": names, "map_area_km2": map_area_px * pixel_area / 1e6,
                       "adj_area_km2": area_prop * A / 1e6, "adj_area_ci95_km2": 1.96 * se_prop * A / 1e6,
                       "users_acc_adj": ua, "producers_acc_adj": pa})
    return dict(oa_adj=float(oa), oa_ci95=float(1.96 * se_oa), table=df)


def mcnemar(ref, pred_a, pred_b) -> tuple[float, float, int, int]:
    """Continuity-corrected McNemar test on paired correct/incorrect outcomes."""
    ca, cb = (np.asarray(pred_a) == np.asarray(ref)), (np.asarray(pred_b) == np.asarray(ref))
    f12, f21 = int(np.sum(ca & ~cb)), int(np.sum(~ca & cb))
    if f12 + f21 == 0:
        return 0.0, 1.0, f12, f21
    stat = (abs(f12 - f21) - 1) ** 2 / (f12 + f21)
    return float(stat), float(chi2.sf(stat, 1)), f12, f21


def mcnemar_table(ref, preds: dict) -> pd.DataFrame:
    rows = []
    for (a, pa), (b, pb) in itertools.combinations(preds.items(), 2):
        s, p, f12, f21 = mcnemar(ref, pa, pb)
        rows.append(dict(model_a=a, model_b=b, a_right_b_wrong=f12, a_wrong_b_right=f21, chi2=s, p_value=p))
    return pd.DataFrame(rows)


def olofsson_sample_size(W, U, target_se=0.01) -> int:
    S = np.sqrt(np.asarray(U) * (1 - np.asarray(U)))
    return int(np.ceil((np.sum(np.asarray(W) * S) / target_se) ** 2))


# ---- WUDAPT LCZ metrics ----
URBAN = list(range(1, 11))


def lcz_metrics(ref, pred, weights: np.ndarray | None = None) -> dict:
    ref, pred = np.asarray(ref), np.asarray(pred)
    oa = float(np.mean(ref == pred))
    u = np.isin(ref, URBAN)
    oa_u = float(np.mean(ref[u] == pred[u])) if u.any() else np.nan
    oa_bu = float(np.mean(np.isin(ref, URBAN) == np.isin(pred, URBAN)))
    out = dict(oa=oa, oa_u=oa_u, oa_bu=oa_bu)
    if weights is not None:
        out["oa_w"] = float(np.mean([weights[r - 1, p - 1] for r, p in zip(ref, pred)]))
    return out
