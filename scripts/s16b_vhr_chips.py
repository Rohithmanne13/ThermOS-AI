"""VHR image chips for the LULC validation sample (AI-assisted photo-interpretation, disclosed as such).

Source: Esri World Imagery basemap (public XYZ tiles, ~0.6 m at zoom 18 over Bengaluru; vintage 2022-2024,
not date-matched to the 2024 S2 composite — stated as a limitation). Each chip is 120 m x 120 m centred on the
validation pixel; the 10 m map pixel is boxed (red) and a 30 m neighbourhood is dashed (yellow).
The map label is NOT shown (blind interpretation). Contact sheets of 30 chips go to reports/validation/chips/.

usage: s16b_vhr_chips.py fetch | sheets
"""
from __future__ import annotations

import io
import math
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from PIL import Image, ImageDraw, ImageFont

from thermos.config import D, REPO

Z = 18
URL = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
TILES = D("raw", "vhr_tiles"); TILES.mkdir(parents=True, exist_ok=True)
VAL = REPO / "reports" / "validation"
CH = VAL / "chips"; CH.mkdir(parents=True, exist_ok=True)
S = requests.Session(); S.headers["User-Agent"] = "thermos-academic-validation/1.0"
CHIP_M, PX = 120.0, 240


def lonlat_to_px(lon, lat, z=Z):
    n = 2 ** z
    x = (lon + 180) / 360 * n * 256
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n * 256
    return x, y


def tile(x, y):
    p = TILES / f"{Z}_{x}_{y}.jpg"
    if not p.exists():
        for k in range(4):
            try:
                r = S.get(URL.format(z=Z, x=x, y=y), timeout=30)
                r.raise_for_status(); p.write_bytes(r.content); break
            except Exception:
                time.sleep(2 * (k + 1))
    return Image.open(p).convert("RGB") if p.exists() else Image.new("RGB", (256, 256), (60, 60, 60))


def chip(lon, lat):
    mpp = 156543.03392 * math.cos(math.radians(lat)) / 2 ** Z      # metres per pixel at zoom Z
    half = CHIP_M / 2 / mpp
    cx, cy = lonlat_to_px(lon, lat)
    x0, y0, x1, y1 = cx - half, cy - half, cx + half, cy + half
    tx0, ty0, tx1, ty1 = int(x0 // 256), int(y0 // 256), int(x1 // 256), int(y1 // 256)
    mos = Image.new("RGB", ((tx1 - tx0 + 1) * 256, (ty1 - ty0 + 1) * 256))
    for tx in range(tx0, tx1 + 1):
        for ty in range(ty0, ty1 + 1):
            mos.paste(tile(tx, ty), ((tx - tx0) * 256, (ty - ty0) * 256))
    im = mos.crop((int(x0 - tx0 * 256), int(y0 - ty0 * 256), int(x1 - tx0 * 256), int(y1 - ty0 * 256))).resize((PX, PX))
    d = ImageDraw.Draw(im); s = PX / CHIP_M; c = PX / 2
    b = 5 * s; d.rectangle([c - b, c - b, c + b, c + b], outline=(255, 0, 0), width=2)          # 10 m pixel
    b3 = 15 * s
    for i in range(int(c - b3), int(c + b3), 6):                                                # dashed 30 m box
        for (xa, ya, xb, yb) in [(i, c - b3, i + 3, c - b3), (i, c + b3, i + 3, c + b3), (c - b3, i, c - b3, i + 3), (c + b3, i, c + b3, i + 3)]:
            d.line([xa, ya, xb, yb], fill=(255, 230, 0), width=1)
    return im


def fetch():
    V = pd.read_csv(VAL / "lulc_validation_points.csv")
    def one(r):
        p = CH / f"pt_{int(r.point_id):04d}.png"
        if not p.exists():
            chip(r.lon, r.lat).save(p)
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(one, V.itertuples()))
    print("chips", len(list(CH.glob("pt_*.png"))))


def sheets(ncol=6, nrow=5):
    V = pd.read_csv(VAL / "lulc_validation_points.csv").sort_values("point_id")
    ids = list(V.point_id.astype(int)); per = ncol * nrow
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", 22)
    except Exception:
        font = ImageFont.load_default()
    for k in range(0, len(ids), per):
        sh = Image.new("RGB", (ncol * (PX + 6), nrow * (PX + 6)), (255, 255, 255))
        d = ImageDraw.Draw(sh)
        for j, pid in enumerate(ids[k:k + per]):
            x, y = (j % ncol) * (PX + 6), (j // ncol) * (PX + 6)
            sh.paste(Image.open(CH / f"pt_{pid:04d}.png"), (x, y))
            d.rectangle([x, y, x + 62, y + 28], fill=(0, 0, 0)); d.text((x + 4, y + 2), str(pid), fill=(255, 255, 255), font=font)
        sh.save(CH / f"sheet_{k // per + 1:02d}.jpg", quality=88)
    print("sheets", (len(ids) + per - 1) // per)


if __name__ == "__main__":
    {"fetch": fetch, "sheets": sheets}[sys.argv[1]]()
