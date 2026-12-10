"""NASA Earthdata (LP DAAC) access through GDAL using the user's ~/.netrc (never read by this code)."""
from __future__ import annotations

import datetime as dt
import os
import time

import requests

os.environ.setdefault("GDAL_HTTP_NETRC", "YES")
os.environ.setdefault("GDAL_HTTP_COOKIEFILE", os.path.expanduser("~/.urs_cookies"))
os.environ.setdefault("GDAL_HTTP_COOKIEJAR", os.path.expanduser("~/.urs_cookies"))

CMR = "https://cmr.earthdata.nasa.gov/search/granules.json"


def cmr_granules(short_name: str, version: str, bbox: str, temporal: str, cache=None) -> list[dict]:
    import json
    from pathlib import Path
    if cache and Path(cache).exists():
        return json.load(open(cache))
    out, page = [], 1
    while True:
        for k in range(8):
            try:
                r = requests.get(CMR, params=dict(short_name=short_name, version=version, bounding_box=bbox,
                                                  temporal=temporal, page_size=2000, page_num=page), timeout=180)
                r.raise_for_status()
                e = r.json()["feed"]["entry"]
                break
            except Exception:
                time.sleep(10 * (k + 1))
        else:
            raise RuntimeError("CMR unavailable")
        out += e
        if len(e) < 2000:
            if cache:
                json.dump(out, open(cache, "w"))
            return out
        page += 1


def eco_parse(title: str) -> dict:
    # ECOv002_L2T_LSTE_<orbit>_<scene>_<tile>_<YYYYMMDDTHHMMSS>_<build>_<ver>
    p = title.split("_")
    t = dt.datetime.strptime(p[6], "%Y%m%dT%H%M%S")
    ist = t + dt.timedelta(hours=5, minutes=30)
    return dict(title=title, orbit=p[3], scene=p[4], tile=p[5], utc=t, ist=ist)


def eco_layer_url(entry: dict, layer: str) -> str | None:
    for l in entry.get("links", []):
        h = l.get("href", "")
        if h.startswith("https") and h.endswith(f"_{layer}.tif"):
            return h
    return None
