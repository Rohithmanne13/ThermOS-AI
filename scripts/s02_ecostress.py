"""P1/P5.5: ECOSTRESS L2T LSTE v002 (70 m) acquisition for Bengaluru, Jul 2018 – Dec 2025.

Each overpass (tiles 43PGQ + 43PHQ) is placed on the ECOSTRESS-aligned region70 grid (nearest — no resampling of
GQ pixels; HQ only fills the far-east strip). Cloud layer read first; overpasses with < 50 % clear city are skipped.
Saved stack: lst_k, cloud, water, view_zenith, qc, lst_err  ->  raw/ecostress/<YYYYmmddTHHMMSS>.tif + overpasses.csv
"""
import json
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
import pandas as pd
import geopandas as gpd
from rasterio.features import rasterize

from thermos.io.earthdata import cmr_granules, eco_parse, eco_layer_url
from thermos.config import D, G
from thermos.rio import read_to_grid, write

g = G("region70")
city = gpd.read_file(D("processed", "aoi.gpkg"), layer="city")
cmask = rasterize(city.geometry, out_shape=g.shape, transform=g.transform, fill=0, default_value=1).astype(bool)
outdir = D("raw", "ecostress", "x").parent
LAYERS = ["LST", "cloud", "water", "view_zenith", "QC", "LST_err"]


def read_layer(entries, layer, dtype="float32"):
    """Mosaic the layer from the overpass' tiles onto region70 (GQ first, HQ fills gaps)."""
    out = None
    for e in sorted(entries, key=lambda e: e["tile"] != "43PGQ"):
        u = eco_layer_url(e["entry"], layer)
        if u is None:
            continue
        a = read_to_grid(u, g, resampling="nearest", dtype="float32")
        out = a if out is None else np.where(np.isfinite(out), out, a)
    return out


SKIP = outdir / "_rejected.jsonl"
_rej = {}
if SKIP.exists():
    for line in open(SKIP):
        m = json.loads(line); _rej[m["key"]] = m


def process(key, entries):
    p = outdir / f"{key}.tif"
    if key in _rej:
        return _rej[key]
    ist = entries[0]["ist"]
    meta = dict(key=key, utc=entries[0]["utc"].isoformat(), ist=ist.strftime("%Y-%m-%d %H:%M"), hour_ist=ist.hour + ist.minute / 60,
                date_ist=ist.strftime("%Y-%m-%d"), month=ist.month, year=ist.year, tiles="+".join(sorted(e["tile"] for e in entries)))
    if p.exists():
        meta["kept"] = True
        return meta
    cloud = read_layer(entries, "cloud")
    lst = None
    if cloud is None:
        meta["kept"] = False
        return meta
    clear = (cloud == 0)
    cf = float(clear[cmask].mean())
    meta["city_clear_frac"] = round(cf, 4)
    if cf < 0.5:
        meta["kept"] = False
        with open(SKIP, "a") as fh:
            fh.write(json.dumps(meta) + "\n")
        return meta
    stack = {"cloud": cloud}
    # bandwidth-saving: only LST + view zenith are needed downstream (water comes from JRC GSW); the
    # water / QC / LST_err slots are kept (NaN) so the 6-band file layout stays the same.
    for L in ["LST", "view_zenith"]:
        a = read_layer(entries, L)
        stack[L] = a if a is not None else np.full(g.shape, np.nan, "float32")
    for L in ["water", "QC", "LST_err"]:
        stack[L] = np.full(g.shape, np.nan, "float32")
    lst = stack["LST"]
    lst[(cloud != 0) | ~np.isfinite(cloud)] = np.nan
    lst[(lst < 250) | (lst > 345)] = np.nan
    meta["city_valid_frac"] = round(float(np.isfinite(lst)[cmask].mean()), 4)
    meta["vza_city_mean"] = round(float(np.nanmean(np.where(cmask, stack["view_zenith"], np.nan))), 2)
    meta["kept"] = meta["city_valid_frac"] >= 0.4
    if meta["kept"]:
        arr = np.stack([lst, stack["cloud"], stack["water"], stack["view_zenith"], stack["QC"], stack["LST_err"]])
        write(p, arr.astype("float32"), g, band_names=["lst_k", "cloud", "water", "view_zenith", "qc", "lst_err"],
              tags={"meta": json.dumps(meta)})
    return meta


if __name__ == "__main__":
    ents = cmr_granules("ECO_L2T_LSTE", "002", "77.40,12.78,77.85,13.20", "2018-07-01T00:00:00Z,2025-12-31T23:59:59Z", cache=outdir / "_cmr.json")
    print("granules:", len(ents), flush=True)
    groups = defaultdict(list)
    for e in ents:
        m = eco_parse(e["title"])
        if m["tile"] not in ("43PGQ", "43PHQ"):
            continue
        m["entry"] = e
        groups[m["utc"].strftime("%Y%m%dT%H%M")].append(m)
    print("overpasses:", len(groups), flush=True)
    rows = []
    with ThreadPoolExecutor(max_workers=int(sys.argv[1]) if len(sys.argv) > 1 else 8) as ex:
        futs = {ex.submit(process, k, v): k for k, v in groups.items()}
        for i, f in enumerate(as_completed(futs), 1):
            try:
                m = f.result()
                rows.append(m)
                if i % 25 == 0 or m.get("kept"):
                    print(f"[{i}/{len(groups)}] {m['key']} ist={m['ist']} clear={m.get('city_clear_frac')} kept={m.get('kept')}", flush=True)
            except Exception as e:
                print("FAILED", futs[f], repr(e)[:200], flush=True)
    df = pd.DataFrame(rows).sort_values("utc")
    df.to_csv(outdir / "overpasses.csv", index=False)
    print(df.kept.value_counts())
