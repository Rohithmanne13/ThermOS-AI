"""U-Net LULC segmentation on the 10 m Sentinel-2 composite (plan §P3.4).

Encoder: ResNet-34 (ImageNet weights, first conv adapted to 16 input channels by segmentation-models-pytorch).
Labels: consensus reference raster (0 = unlabelled -> ignored); train/val split by the same 2 km blocks as RF/SVM.
Loss: cross-entropy (ignore_index) + Dice; AdamW + cosine; mixed precision; flips/rot90 augmentation.
"""
from __future__ import annotations

import numpy as np
import segmentation_models_pytorch as smp
import torch
import torch.nn.functional as F

IGN = 255


def train_unet(X: np.ndarray, y: np.ndarray, train_mask: np.ndarray, val_mask: np.ndarray, epochs: int = 30,
               iters_per_epoch: int = 150, tile: int = 256, batch: int = 8, seed: int = 0, log=print):
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    dev = "cuda"
    torch.cuda.set_per_process_memory_fraction(0.85)
    C, H, W = X.shape
    lab = np.where(y > 0, y - 1, IGN).astype("int64")
    ytr = np.where(train_mask, lab, IGN)
    yva = np.where(val_mask, lab, IGN)
    model = smp.Unet("resnet34", encoder_weights="imagenet", in_channels=C, classes=5).to(dev)
    opt = torch.optim.AdamW(model.parameters(), 3e-4, weight_decay=1e-4)
    sch = torch.optim.lr_scheduler.CosineAnnealingLR(opt, epochs * iters_per_epoch)
    dice = smp.losses.DiceLoss("multiclass", ignore_index=IGN)
    ce = torch.nn.CrossEntropyLoss(ignore_index=IGN)
    scaler = torch.amp.GradScaler()
    best, best_state = -1, None
    for ep in range(epochs):
        model.train()
        for _ in range(iters_per_epoch):
            xb, yb = [], []
            while len(xb) < batch:
                r, c = rng.integers(0, H - tile), rng.integers(0, W - tile)
                yy = ytr[r:r + tile, c:c + tile]
                if (yy != IGN).mean() < 0.02:
                    continue
                xx = X[:, r:r + tile, c:c + tile]
                k = rng.integers(4)
                xx, yy = np.rot90(xx, k, (1, 2)), np.rot90(yy, k)
                if rng.random() < 0.5:
                    xx, yy = xx[:, :, ::-1], yy[:, ::-1]
                xb.append(np.ascontiguousarray(xx)); yb.append(np.ascontiguousarray(yy))
            xt = torch.from_numpy(np.stack(xb)).to(dev)
            yt = torch.from_numpy(np.stack(yb)).to(dev)
            with torch.autocast("cuda", dtype=torch.float16):
                out = model(xt)
                loss = ce(out, yt) + dice(out, yt)
            opt.zero_grad(set_to_none=True)
            scaler.scale(loss).backward(); scaler.step(opt); scaler.update(); sch.step()
        acc = evaluate_pixels(model, X, yva, tile=512)
        log(f"[unet] epoch {ep+1}/{epochs} loss {float(loss):.4f} val pixel-acc {acc:.4f}")
        if acc > best:
            best, best_state = acc, {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
    model.load_state_dict(best_state)
    return model, best


@torch.no_grad()
def predict(model, X: np.ndarray, tile: int = 512, overlap: int = 64, return_prob: bool = False):
    model.eval()
    C, H, W = X.shape
    acc = np.zeros((5, H, W), "float32")
    cnt = np.zeros((H, W), "float32")
    step = tile - overlap
    for r0 in range(0, H, step):
        for c0 in range(0, W, step):
            r1, c1 = min(H, r0 + tile), min(W, c0 + tile)
            ra, ca = max(0, r1 - tile), max(0, c1 - tile)
            x = torch.from_numpy(X[None, :, ra:r1, ca:c1]).cuda()
            ph, pw = (-x.shape[2]) % 32, (-x.shape[3]) % 32
            x = F.pad(x, (0, pw, 0, ph), mode="reflect")
            with torch.autocast("cuda", dtype=torch.float16):
                p = model(x).float().softmax(1)[0, :, : r1 - ra, : c1 - ca].cpu().numpy()
            acc[:, ra:r1, ca:c1] += p
            cnt[ra:r1, ca:c1] += 1
    prob = acc / np.maximum(cnt, 1)
    cls = (prob.argmax(0) + 1).astype("uint8")
    return (cls, prob) if return_prob else cls


def evaluate_pixels(model, X, yva, tile=512):
    m = yva != IGN
    if m.sum() == 0:
        return float("nan")
    # evaluate on a bounding window of the validation pixels to save time
    rr, cc = np.nonzero(m)
    r0, r1, c0, c1 = rr.min(), rr.max() + 1, cc.min(), cc.max() + 1
    pred = predict(model, X[:, r0:r1, c0:c1], tile=tile) - 1
    mm = m[r0:r1, c0:c1]
    return float((pred[mm] == yva[r0:r1, c0:c1][mm]).mean())
