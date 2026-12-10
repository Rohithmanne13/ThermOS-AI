"""Guided thermal super-resolution networks (plan §P6.3).

Both models take the bicubic-upsampled coarse LST (1 channel) plus a guidance stack (G channels) on the target grid
and predict a residual that is added to the upsampled LST (residual learning).

GuidedResNet  : two-branch (thermal / guidance) EDSR-style residual CNN, no batch-norm.
GuidedSwinIR  : lightweight SwinIR-style transformer (Liang et al. 2021) in upscale=1 mode: shallow conv ->
                residual Swin transformer blocks (window self-attention, shifted windows) -> conv reconstruction.
Losses        : L1 + λ1 (1 − SSIM) + λ2 · L1(AvgPool_s(pred), coarse)  — the last term is the physical
                aggregation-consistency constraint (coarse pixel = mean of its sub-pixels).
"""
from __future__ import annotations

import math

import torch
import torch.nn as nn
import torch.nn.functional as F


# ---------------------------------------------------------------- CNN
class ResBlock(nn.Module):
    def __init__(self, c, scale=0.1):
        super().__init__()
        self.body = nn.Sequential(nn.Conv2d(c, c, 3, padding=1), nn.ReLU(inplace=True), nn.Conv2d(c, c, 3, padding=1))
        self.scale = scale

    def forward(self, x):
        return x + self.scale * self.body(x)


class GuidedResNet(nn.Module):
    def __init__(self, n_guid: int, c: int = 64, n_blocks: int = 16, dropout: float = 0.0):
        super().__init__()
        self.t_head = nn.Sequential(nn.Conv2d(1, c // 2, 3, padding=1), nn.ReLU(inplace=True))
        self.g_head = nn.Sequential(nn.Conv2d(n_guid, c // 2, 3, padding=1), nn.ReLU(inplace=True),
                                    nn.Conv2d(c // 2, c // 2, 3, padding=1), nn.ReLU(inplace=True))
        self.body = nn.Sequential(*[ResBlock(c) for _ in range(n_blocks)], nn.Conv2d(c, c, 3, padding=1))
        self.drop = nn.Dropout2d(dropout) if dropout > 0 else nn.Identity()
        self.tail = nn.Conv2d(c, 1, 3, padding=1)

    def forward(self, lst_up, guid):
        f = torch.cat([self.t_head(lst_up), self.g_head(guid)], 1)
        f = f + self.body(f)
        return lst_up + self.tail(self.drop(f))


# ---------------------------------------------------------------- Swin (compact re-implementation)
def window_partition(x, ws):
    B, H, W, C = x.shape
    x = x.view(B, H // ws, ws, W // ws, ws, C).permute(0, 1, 3, 2, 4, 5)
    return x.reshape(-1, ws * ws, C)


def window_reverse(w, ws, H, W):
    B = int(w.shape[0] / (H * W / ws / ws))
    x = w.view(B, H // ws, W // ws, ws, ws, -1).permute(0, 1, 3, 2, 4, 5)
    return x.reshape(B, H, W, -1)


class WindowAttention(nn.Module):
    def __init__(self, dim, ws, heads):
        super().__init__()
        self.ws, self.heads = ws, heads
        self.scale = (dim // heads) ** -0.5
        self.qkv = nn.Linear(dim, dim * 3)
        self.proj = nn.Linear(dim, dim)
        self.rpb = nn.Parameter(torch.zeros((2 * ws - 1) ** 2, heads))
        nn.init.trunc_normal_(self.rpb, std=0.02)
        c = torch.stack(torch.meshgrid(torch.arange(ws), torch.arange(ws), indexing="ij")).flatten(1)
        rel = (c[:, :, None] - c[:, None, :]).permute(1, 2, 0) + (ws - 1)
        self.register_buffer("rpi", rel[..., 0] * (2 * ws - 1) + rel[..., 1], persistent=False)

    def forward(self, x, mask=None):
        Bw, N, C = x.shape
        qkv = self.qkv(x).reshape(Bw, N, 3, self.heads, C // self.heads).permute(2, 0, 3, 1, 4)
        q, k, v = qkv[0], qkv[1], qkv[2]
        bias = self.rpb[self.rpi.view(-1)].view(N, N, -1).permute(2, 0, 1)            # (heads, N, N)
        if mask is None:
            o = F.scaled_dot_product_attention(q, k, v, attn_mask=bias[None].to(q.dtype))
        else:
            # broadcast (not copy) the bias + shift mask over the batch: q -> (B, nW, heads, N, d)
            nW = mask.shape[0]
            sh = lambda t: t.view(Bw // nW, nW, self.heads, N, -1)
            m = (bias[None] + mask[:, None]).to(q.dtype)[None]                        # (1, nW, heads, N, N)
            o = F.scaled_dot_product_attention(sh(q), sh(k), sh(v), attn_mask=m).view(Bw, self.heads, N, -1)
        return self.proj(o.transpose(1, 2).reshape(Bw, N, C))


class SwinLayer(nn.Module):
    def __init__(self, dim, heads, ws, shift, mlp_ratio=2.0):
        super().__init__()
        self.ws, self.shift = ws, shift
        self.n1, self.n2 = nn.LayerNorm(dim), nn.LayerNorm(dim)
        self.attn = WindowAttention(dim, ws, heads)
        h = int(dim * mlp_ratio)
        self.mlp = nn.Sequential(nn.Linear(dim, h), nn.GELU(), nn.Linear(h, dim))

    def _mask(self, H, W, device):
        if self.shift == 0:
            return None
        img = torch.zeros((1, H, W, 1), device=device)
        cnt = 0
        for hs in (slice(0, -self.ws), slice(-self.ws, -self.shift), slice(-self.shift, None)):
            for wsl in (slice(0, -self.ws), slice(-self.ws, -self.shift), slice(-self.shift, None)):
                img[:, hs, wsl, :] = cnt
                cnt += 1
        mw = window_partition(img, self.ws).squeeze(-1)
        m = mw[:, None, :] - mw[:, :, None]
        return m.masked_fill(m != 0, -100.0).masked_fill(m == 0, 0.0)

    def forward(self, x, H, W):
        B, L, C = x.shape
        s = x
        x = self.n1(x).view(B, H, W, C)
        if self.shift:
            x = torch.roll(x, (-self.shift, -self.shift), (1, 2))
        w = window_partition(x, self.ws)
        w = self.attn(w, self._mask(H, W, x.device))
        x = window_reverse(w, self.ws, H, W)
        if self.shift:
            x = torch.roll(x, (self.shift, self.shift), (1, 2))
        x = s + x.reshape(B, L, C)
        return x + self.mlp(self.n2(x))


class RSTB(nn.Module):
    def __init__(self, dim, depth, heads, ws):
        super().__init__()
        self.layers = nn.ModuleList([SwinLayer(dim, heads, ws, 0 if i % 2 == 0 else ws // 2) for i in range(depth)])
        self.conv = nn.Conv2d(dim, dim, 3, padding=1)

    def forward(self, x):
        B, C, H, W = x.shape
        t = x.flatten(2).transpose(1, 2)
        for l in self.layers:
            t = l(t, H, W)
        return x + self.conv(t.transpose(1, 2).view(B, C, H, W))


class GuidedSwinIR(nn.Module):
    def __init__(self, n_guid: int, dim: int = 60, depths=(6, 6, 6, 6), heads=6, ws: int = 8):
        super().__init__()
        self.ws = ws
        self.head = nn.Conv2d(1 + n_guid, dim, 3, padding=1)
        self.blocks = nn.Sequential(*[RSTB(dim, d, heads, ws) for d in depths])
        self.norm_conv = nn.Conv2d(dim, dim, 3, padding=1)
        self.tail = nn.Sequential(nn.Conv2d(dim, dim, 3, padding=1), nn.LeakyReLU(0.2, True), nn.Conv2d(dim, 1, 3, padding=1))

    def forward(self, lst_up, guid):
        x = torch.cat([lst_up, guid], 1)
        H, W = x.shape[-2:]
        ph, pw = (-H) % self.ws, (-W) % self.ws
        if ph or pw:
            x = F.pad(x, (0, pw, 0, ph), mode="reflect")
        f = self.head(x)
        f = f + self.norm_conv(self.blocks(f))
        out = self.tail(f)[..., :H, :W]
        return lst_up + out


# ---------------------------------------------------------------- losses
def ssim(x, y, mask=None, C1=0.01 ** 2, C2=0.03 ** 2, win=7):
    """Mean SSIM on standardised fields (data range ~ few units)."""
    pad = win // 2
    mu_x = F.avg_pool2d(x, win, 1, pad)
    mu_y = F.avg_pool2d(y, win, 1, pad)
    sxx = F.avg_pool2d(x * x, win, 1, pad) - mu_x ** 2
    syy = F.avg_pool2d(y * y, win, 1, pad) - mu_y ** 2
    sxy = F.avg_pool2d(x * y, win, 1, pad) - mu_x * mu_y
    s = ((2 * mu_x * mu_y + C1) * (2 * sxy + C2)) / ((mu_x ** 2 + mu_y ** 2 + C1) * (sxx + syy + C2))
    if mask is not None:
        return (s * mask).sum() / mask.sum().clamp(min=1)
    return s.mean()


def sr_loss(pred, hr, mask, lr, lr_mask, factor, w_ssim=0.2, w_cons=0.5):
    l1 = (torch.abs(pred - hr) * mask).sum() / mask.sum().clamp(min=1)
    loss = l1
    if w_ssim > 0:
        p = torch.where(mask > 0, pred, hr)
        loss = loss + w_ssim * (1 - ssim(p, torch.nan_to_num(hr), mask))
    if w_cons > 0:
        agg = F.avg_pool2d(pred, factor)
        cons = (torch.abs(agg - lr) * lr_mask).sum() / lr_mask.sum().clamp(min=1)
        loss = loss + w_cons * cons
    return loss, l1.detach()


def count_params(m: nn.Module) -> int:
    return sum(p.numel() for p in m.parameters() if p.requires_grad)
