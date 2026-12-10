"""Thermal SR data handling, training, tiled inference, consistency correction and metrics (plan §P6)."""
from __future__ import annotations

import json
import math
import time
from dataclasses import dataclass, field

import numpy as np
import torch
import torch.nn.functional as F

from .baselines import fill_nan_nearest, block_mean
from .models import GuidedResNet, GuidedSwinIR, sr_loss

GUIDANCE = ["ndvi", "ndbi", "mndwi", "albedo", "nir", "swir1", "red", "bldg_frac", "bldg_h_mean", "bldg_vol",
            "canopy_cover", "canopy_h_mean", "svf", "tpi", "water_occ", "wc_built", "wc_tree", "wc_bare", "wc_water"]
THREE_D = ["bldg_frac", "bldg_h_mean", "bldg_vol", "canopy_cover", "canopy_h_mean", "svf"]
CANOPY = ["canopy_cover", "canopy_h_mean"]


def standardize(G: np.ndarray, names: list[str], stats: dict) -> np.ndarray:
    out = np.empty_like(G, dtype="float32")
    for i, n in enumerate(names):
        m, s = stats[n]
        out[i] = np.nan_to_num((G[i] - m) / (s if s > 0 else 1.0), nan=0.0, posinf=0.0, neginf=0.0)
    return out


def drop_channels(G: np.ndarray, names: list[str], drop: list[str]) -> np.ndarray:
    G = G.copy()
    for n in drop:
        if n in names:
            G[names.index(n)] = 0.0       # zeroed (== the training mean after standardisation)
    return G


@dataclass
class SRConfig:
    domain: str = "day"            # day | night
    arch: str = "resnet"           # resnet | swinir
    factor: int = 10
    patch: int = 80
    batch: int = 16
    iters: int = 3000
    lr: float = 2e-4
    w_ssim: float = 0.2
    w_cons: float = 0.5
    drop: list = field(default_factory=list)   # guidance channels removed (ablations)
    seed: int = 0
    tag: str = ""

    @property
    def name(self):
        t = f"{self.domain}_{self.arch}"
        if self.drop:
            t += "_no" + ("3d" if set(self.drop) == set(THREE_D) else "canopy" if set(self.drop) == set(CANOPY) else "x")
        if self.w_cons == 0:
            t += "_nophys"
        if self.seed:
            t += f"_s{self.seed}"
        return t + self.tag


def make_model(arch: str, n_guid: int):
    if arch == "resnet":
        return GuidedResNet(n_guid, c=64, n_blocks=16)
    if arch == "swinir":
        return GuidedSwinIR(n_guid, dim=60, depths=(4, 4), heads=6, ws=8)
    raise ValueError(arch)


class SceneSet:
    """Holds HR scenes (S,H,W in °C), per-scene guidance index, standardised guidance stacks, loss mask."""

    def __init__(self, hr: np.ndarray, gidx: np.ndarray, guid: dict, factor: int, loss_mask: np.ndarray):
        self.hr, self.gidx, self.guid, self.f = hr, gidx, guid, factor
        self.loss_mask = loss_mask        # (H, W) bool: pixels allowed in the training loss (test blocks excluded)
        S, H, W = hr.shape
        self.lr = np.stack([block_mean_valid(hr[s], factor) for s in range(S)])
        self.mu = np.array([np.nanmean(l) for l in self.lr], "float32")
        self.sd = np.array([max(np.nanstd(l), 0.3) for l in self.lr], "float32")

    def sample(self, scenes: np.ndarray, n: int, patch: int, rng) -> tuple[torch.Tensor, ...]:
        f = self.f
        S, H, W = self.hr.shape
        L, G, Y, M, LRp, LRm = [], [], [], [], [], []
        tries = 0
        while len(L) < n and tries < n * 50:
            tries += 1
            s = scenes[rng.integers(len(scenes))]
            r = rng.integers(0, (H - patch) // f + 1) * f
            c = rng.integers(0, (W - patch) // f + 1) * f
            hr = self.hr[s, r:r + patch, c:c + patch]
            m = np.isfinite(hr) & self.loss_mask[r:r + patch, c:c + patch]
            if m.mean() < 0.5:
                continue
            lr = self.lr[s, r // f:(r + patch) // f, c // f:(c + patch) // f]
            if np.isfinite(lr).mean() < 0.7:
                continue
            ln = (lr - self.mu[s]) / self.sd[s]
            L.append(fill_nan_nearest(ln)); LRm.append(np.isfinite(ln)); LRp.append(np.nan_to_num(ln))
            Y.append(np.nan_to_num((hr - self.mu[s]) / self.sd[s])); M.append(m)
            G.append(self.guid[self.gidx[s]][:, r:r + patch, c:c + patch])
        t = lambda a, d=torch.float32: torch.from_numpy(np.stack(a).astype("float32"))[:, None] if np.stack(a).ndim == 3 else torch.from_numpy(np.stack(a).astype("float32"))
        lr_t = t(L)
        lr_up = F.interpolate(lr_t, scale_factor=f, mode="bicubic", align_corners=False)
        return lr_up, t(G), t(Y), t(M), t(LRp), t(LRm)


def block_mean_valid(a: np.ndarray, f: int, min_valid: float = 0.7) -> np.ndarray:
    H, W = a.shape
    b = a[: H // f * f, : W // f * f].reshape(H // f, f, W // f, f)
    v = np.isfinite(b).mean(axis=(1, 3))
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        m = np.nanmean(b, axis=(1, 3))
    m[v < min_valid] = np.nan
    return m.astype("float32")


@torch.no_grad()
def predict_field(model, lr_c: np.ndarray, G: np.ndarray, f: int, tile: int = 480, overlap: int = 40,
                  device="cuda", ibp_iters: int = 5) -> np.ndarray:
    """Full-field prediction (°C) from a coarse field lr_c (h,w) and standardised guidance G (C, h*f, w*f).
    Tiled with overlap, then iterative back-projection so every coarse cell's mean equals the observation."""
    model.eval()
    mu, sd = float(np.nanmean(lr_c)), max(float(np.nanstd(lr_c)), 0.3)
    ln = fill_nan_nearest((lr_c - mu) / sd)
    up = F.interpolate(torch.from_numpy(ln.astype("float32"))[None, None], scale_factor=f, mode="bicubic",
                       align_corners=False)[0, 0].numpy()
    H, W = up.shape
    out = np.zeros((H, W), "float32")
    wsum = np.zeros((H, W), "float32")
    step = tile - 2 * overlap
    ramp = np.ones(tile, "float32")
    ramp[:overlap] = np.linspace(0.05, 1, overlap)
    ramp[-overlap:] = np.linspace(1, 0.05, overlap)
    for r0 in range(0, max(1, H - 2 * overlap), step):
        for c0 in range(0, max(1, W - 2 * overlap), step):
            r1, c1 = min(H, r0 + tile), min(W, c0 + tile)
            ra, ca = max(0, r1 - tile), max(0, c1 - tile)
            x = torch.from_numpy(up[ra:r1, ca:c1][None, None]).to(device)
            g = torch.from_numpy(G[:, ra:r1, ca:c1][None].astype("float32")).to(device)
            with torch.autocast("cuda", dtype=torch.float16):
                p = model(x, g).float()[0, 0].cpu().numpy()
            w = np.outer(ramp[: r1 - ra], ramp[: c1 - ca]) if (r1 - ra == tile and c1 - ca == tile) else np.ones((r1 - ra, c1 - ca), "float32")
            out[ra:r1, ca:c1] += p * w
            wsum[ra:r1, ca:c1] += w
    pred = out / np.maximum(wsum, 1e-6) * sd + mu
    return consistency_correct(pred, lr_c, f, ibp_iters)


def consistency_correct(pred: np.ndarray, lr_c: np.ndarray, f: int, iters: int = 5) -> np.ndarray:
    """Iterative back-projection: add the bicubically up-sampled coarse residual until block means match."""
    if iters <= 0:
        return pred
    p = pred.copy()
    for _ in range(iters):
        r = lr_c - block_mean(p, f)
        r = np.where(np.isfinite(r), r, 0.0)
        p = p + F.interpolate(torch.from_numpy(r.astype("float32"))[None, None], scale_factor=f, mode="bicubic",
                              align_corners=False)[0, 0].numpy()[: p.shape[0], : p.shape[1]]
    return p


def train(cfg: SRConfig, data: SceneSet, train_scenes, val_scenes, val_fn, log_path, device="cuda"):
    torch.manual_seed(cfg.seed); np.random.seed(cfg.seed)
    rng = np.random.default_rng(cfg.seed)
    torch.cuda.set_per_process_memory_fraction(0.85)
    n_guid = next(iter(data.guid.values())).shape[0]
    model = make_model(cfg.arch, n_guid).to(device)
    opt = torch.optim.AdamW(model.parameters(), cfg.lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, cfg.lr, total_steps=cfg.iters, pct_start=0.05)
    scaler = torch.amp.GradScaler()
    best, best_state, hist = math.inf, None, []
    t0 = time.time()
    for it in range(1, cfg.iters + 1):
        model.train()
        lr_up, G, Y, M, LR, LRm = [t.to(device) for t in data.sample(train_scenes, cfg.batch, cfg.patch, rng)]
        with torch.autocast("cuda", dtype=torch.float16):
            p = model(lr_up, G)
        loss, l1 = sr_loss(p.float(), Y, M, LR, LRm, cfg.factor, cfg.w_ssim, cfg.w_cons)
        opt.zero_grad(set_to_none=True)
        scaler.scale(loss).backward()
        scaler.unscale_(opt)
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        scaler.step(opt); scaler.update(); sched.step()
        if it % 250 == 0 or it == cfg.iters:
            v = val_fn(model, val_scenes)
            hist.append(dict(iter=it, loss=float(loss), l1=float(l1), val_rmse=v, minutes=(time.time() - t0) / 60))
            if v < best:
                best, best_state = v, {k: x.detach().cpu().clone() for k, x in model.state_dict().items()}
            print(f"[{cfg.name}] it {it} loss {float(loss):.4f} val_rmse {v:.3f} best {best:.3f} ({(time.time()-t0)/60:.1f} min)", flush=True)
    model.load_state_dict(best_state)
    json.dump(dict(config=cfg.__dict__, history=hist, best_val_rmse=best), open(log_path, "w"), indent=2, default=str)
    return model


# ---------------------------------------------------------------- metrics
def metrics(pred: np.ndarray, truth: np.ndarray, mask: np.ndarray) -> dict:
    from skimage.metrics import structural_similarity
    from scipy.ndimage import sobel
    m = mask & np.isfinite(pred) & np.isfinite(truth)
    if m.sum() < 50:
        return {}
    d = pred[m] - truth[m]
    t = truth[m]
    rng = float(np.percentile(t, 99) - np.percentile(t, 1)) or 1.0
    tf = np.where(m, truth, np.nanmean(t))
    pf = np.where(m, pred, np.nanmean(t))
    _, smap = structural_similarity(tf, pf, data_range=rng, full=True, win_size=7)
    gt = np.hypot(sobel(tf, 0), sobel(tf, 1))
    gp = np.hypot(sobel(pf, 0), sobel(pf, 1))
    inner = m.copy()
    inner[[0, -1], :] = False; inner[:, [0, -1]] = False
    return dict(rmse=float(np.sqrt(np.mean(d ** 2))), mae=float(np.mean(np.abs(d))), bias=float(np.mean(d)),
                r2=float(1 - np.sum(d ** 2) / np.sum((t - t.mean()) ** 2)), ssim=float(smap[m].mean()),
                psnr=float(20 * np.log10(rng / np.sqrt(np.mean(d ** 2)))),
                grad_corr=float(np.corrcoef(gt[inner], gp[inner])[0, 1]), n=int(m.sum()))
