"""Unit tests for the physics, statistics and optimisation building blocks (run: bin/tpy -m pytest -q tests)."""
import numpy as np
import pytest

from thermos.lst.retrieval import (planck, planck_inverse, single_channel_rte, split_window, emissivity_ndvi_thm,
                                   K, fractional_vegetation, mono_window)
from thermos.preprocess.indices import ndvi, ndbi, mndwi, albedo_liang
from thermos.classify.accuracy import confusion, metrics, olofsson, mcnemar
from thermos.config import Grid, grid_from_bounds
from thermos.rio import block_reduce


def test_planck_roundtrip():
    k = K["landsat-8"]
    T = np.array([280.0, 300.0, 320.0])
    L = planck(T, k["K1_10"], k["K2_10"])
    assert np.allclose(planck_inverse(L, k["K1_10"], k["K2_10"]), T, atol=1e-3)


def test_single_channel_perfect_atmosphere():
    """With tau=1, no path radiance and emissivity 1 the retrieved LST equals the brightness temperature."""
    k = K["landsat-8"]
    T = np.full((2, 2), 305.0)
    L = planck(T, k["K1_10"], k["K2_10"])
    lst = single_channel_rte(L, np.ones_like(T), np.zeros_like(T), np.zeros_like(T), np.ones_like(T))
    assert np.allclose(lst, 305.0, atol=1e-2)


def test_single_channel_emissivity_raises_lst():
    k = K["landsat-8"]
    L = planck(np.full(3, 300.0), k["K1_10"], k["K2_10"])
    t1 = single_channel_rte(L, np.ones(3), np.zeros(3), np.zeros(3), np.full(3, 0.99))
    t2 = single_channel_rte(L, np.ones(3), np.zeros(3), np.zeros(3), np.full(3, 0.95))
    assert np.all(t2 > t1) and np.all(t1 > 300.0)


def test_split_window_identity_when_bands_equal():
    # equal brightness temperatures, emissivity 1, no Δε: LST = T10 + c0
    out = split_window(np.array([300.0]), np.array([300.0]), np.array([1.0]), np.array([1.0]), np.array([2.0]))
    assert np.allclose(out, 300.0 - 0.268)


def test_emissivity_bounds_and_water():
    nd = np.linspace(-0.2, 0.9, 50)
    e = emissivity_ndvi_thm(nd, "b10", water=nd < 0)
    assert e.min() >= 0.95 and e.max() <= 1.0
    assert np.all(e[nd < 0] == pytest.approx(0.991))
    assert fractional_vegetation(np.array([0.2, 0.5, 0.9])).tolist() == [0.0, 1.0, 1.0]


def test_mono_window_reasonable():
    t = mono_window(np.array([300.0]), np.array([0.97]), np.array([0.85]), np.array([303.0]))
    assert 295 < t[0] < 320


def test_indices_ranges():
    assert ndvi(np.array([0.5]), np.array([0.1]))[0] == pytest.approx(0.6667, 1e-3)
    assert ndbi(np.array([0.3]), np.array([0.3]))[0] == 0
    assert mndwi(np.array([0.1]), np.array([0.05]))[0] > 0
    a = albedo_liang(*(np.array([0.1]),) * 5)
    assert 0 < a[0] < 0.2


def test_grid_nesting():
    g10 = grid_from_bounds("a", (764123, 1418456, 804900, 1456700), 10, 1000)
    g100 = Grid("b", g10.x0, g10.y1, 100, g10.width // 10, g10.height // 10)
    assert g10.x0 % 1000 == 0 and g10.y1 % 1000 == 0
    assert g10.width == g100.width * 10
    a = np.arange(400, dtype="float32").reshape(20, 20)
    b = block_reduce(a, 10)
    assert b.shape == (2, 2) and b[0, 0] == pytest.approx(a[:10, :10].mean())


def test_accuracy_metrics_and_olofsson():
    ref = np.array([1, 1, 2, 2, 3, 3, 3, 1])
    pred = np.array([1, 2, 2, 2, 3, 1, 3, 1])
    cm = confusion(ref, pred, [1, 2, 3])
    m = metrics(cm, [1, 2, 3])
    assert m["oa"] == pytest.approx(6 / 8)
    assert m["quantity_disagreement"] + m["allocation_disagreement"] == pytest.approx(1 - m["oa"])
    o = olofsson(cm, np.array([100, 50, 50]), 1.0, ["a", "b", "c"])
    assert 0 < o["oa_adj"] <= 1
    s, p, f12, f21 = mcnemar(ref, pred, ref)
    assert f12 == 0 and f21 == 2


def test_ilp_knapsack():
    import scipy.sparse as sp
    from scipy.optimize import milp, LinearConstraint, Bounds
    benefit = np.array([10.0, 7.0, 5.0, 3.0]); cost = np.array([5.0, 4.0, 3.0, 1.0])
    res = milp(-benefit, constraints=[LinearConstraint(sp.csr_matrix(cost[None, :]), 0, 8)], integrality=np.ones(4), bounds=Bounds(0, 1))
    x = res.x > 0.5
    assert benefit[x].sum() == 15 and cost[x].sum() <= 8   # {0,2} and {1,2,3} are both optimal (15)


def test_atprk_preserves_coarse_mean():
    from thermos.sr.baselines import atprk, block_mean
    rng = np.random.default_rng(0)
    G = rng.normal(size=(3, 40, 40)).astype("float32")
    fine = 2 * G[0] + rng.normal(scale=0.1, size=(40, 40))
    lr = block_mean(fine, 4)
    out = atprk(lr, G, 4, radius=1)
    assert out.shape == (40, 40)
    assert np.corrcoef(block_mean(out, 4).ravel(), lr.ravel())[0, 1] > 0.95


def test_sr_models_shapes():
    torch = pytest.importorskip("torch")
    from thermos.sr.models import GuidedResNet, GuidedSwinIR
    x, g = torch.randn(2, 1, 40, 40), torch.randn(2, 5, 40, 40)
    assert GuidedResNet(5, c=16, n_blocks=2)(x, g).shape == (2, 1, 40, 40)
    assert GuidedSwinIR(5, dim=24, depths=(2,), heads=4)(x, g).shape == (2, 1, 40, 40)
