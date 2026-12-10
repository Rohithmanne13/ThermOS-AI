"""P1/P2: Landsat 8/9 Collection-2 Level-2 acquisition on the Landsat-aligned 30 m region grid.

For every scene of WRS-2 path/row 144/051 in the dry months (Dec–May) of 2014–2025:
  * cloud mask from QA_PIXEL bits 1–4 (dilated cloud, cirrus, cloud, shadow) + 2-pixel dilation
  * keep scenes whose city clear fraction >= 0.5
  * save a 15-band float32 stack: SR (blue..swir22), ST (K), TRAD, URAD, DRAD, ATRAN, EMIS (USGS), ST_QA,
    clear-mask — all physical units (scale/offset applied)
Writes raw/landsat/<id>.tif and raw/landsat/scenes.csv
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import timedelta

import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
from rasterio.features import rasterize
from scipy.ndimage import binary_dilation

from thermos.config import cfg, D, G
from thermos.io.stac import search, signed
from thermos.rio import read_to_grid, write

C = cfg()
g30 = G("region30")
city = gpd.read_file(D("processed", "aoi.gpkg"), layer="city")
city_mask = rasterize(city.geometry, out_shape=g30.shape, transform=g30.transform, fill=0, default_value=1).astype(bool)

ASSETS = [("blue", 2.75e-05, -0.2), ("green", 2.75e-05, -0.2), ("red", 2.75e-05, -0.2), ("nir08", 2.75e-05, -0.2),
          ("swir16", 2.75e-05, -0.2), ("swir22", 2.75e-05, -0.2), ("lwir11", 0.00341802, 149.0),
          ("trad", 0.001, 0), ("urad", 0.001, 0), ("drad", 0.001, 0), ("atran", 0.0001, 0), ("emis", 0.0001, 0),
          ("qa", 0.01, 0)]
NAMES = ["blue", "green", "red", "nir", "swir1", "swir2", "st_k", "trad", "urad", "drad", "atran", "emis_usgs", "st_qa_k", "clear"]
MONTHS = {12, 1, 2, 3, 4, 5}
outdir = D("raw", "landsat", "x").parent


def process(item):
    out = outdir / f"{item.id}.tif"
    meta = dict(id=item.id, platform=item.properties["platform"], datetime_utc=item.datetime.isoformat(),
                datetime_ist=(item.datetime + timedelta(hours=5, minutes=30)).strftime("%Y-%m-%d %H:%M"),
                date=(item.datetime + timedelta(hours=5, minutes=30)).strftime("%Y-%m-%d"),
                cloud_cover=item.properties.get("eo:cloud_cover"), sun_azimuth=item.properties.get("view:sun_azimuth"),
                sun_elevation=item.properties.get("view:sun_elevation"))
    if out.exists():
        with rasterio.open(out) as ds:
            meta.update(json.loads(ds.tags().get("meta", "{}")))
        return meta
    it = signed(item)
    qa = read_to_grid(it.assets["qa_pixel"].href, g30, resampling="nearest", dtype="int32", src_nodata=1)
    fill = (qa & 1) == 1
    cloud = (qa & 0b11110) != 0
    cloud = binary_dilation(cloud, iterations=2)
    clear = (~cloud) & (~fill) & (qa != 0)
    cf = float(clear[city_mask].mean())
    meta.update(city_clear_frac=round(cf, 4), region_clear_frac=round(float(clear.mean()), 4))
    if cf < 0.5:
        meta["kept"] = False
        return meta
    meta["kept"] = True
    # stream band-by-band to disk (keeps peak memory ~2 bands per worker)
    tmp = out.with_suffix(".tmp.tif")
    prof = g30.profile(count=len(NAMES))
    with rasterio.open(tmp, "w", **prof) as dst:
        for i, (key, sc, off) in enumerate(ASSETS, 1):
            a = read_to_grid(it.assets[key].href, g30, resampling="nearest")
            a = (a * sc + off).astype("float32")
            a[~clear] = np.nan
            dst.write(a, i)
            dst.set_band_description(i, NAMES[i - 1])
            del a
        dst.write(clear.astype("float32"), len(NAMES))
        dst.set_band_description(len(NAMES), "clear")
        dst.update_tags(meta=json.dumps(meta))
    tmp.rename(out)
    return meta


if __name__ == "__main__":
    y0, y1 = 2014, C["landsat"]["years"][1]
    items = []
    for yy in range(y0, y1 + 1):          # one search per year: the 12-year query times out upstream
        items += search("landsat-c2-l2", datetime=f"{yy}-01-01/{yy}-12-31",
                        query={"landsat:wrs_path": {"eq": "144"}, "landsat:wrs_row": {"eq": "051"},
                               "platform": {"in": ["landsat-8", "landsat-9"]}, "eo:cloud_cover": {"lt": 40}})
    items = [i for i in items if (i.datetime + timedelta(hours=5, minutes=30)).month in MONTHS]
    print("candidate scenes:", len(items), flush=True)
    rows = []
    with ThreadPoolExecutor(max_workers=int(sys.argv[1]) if len(sys.argv) > 1 else 6) as ex:
        futs = {ex.submit(process, it): it.id for it in items}
        for k, f in enumerate(as_completed(futs), 1):
            try:
                m = f.result()
                rows.append(m)
                print(f"[{k}/{len(items)}] {m['id']} clear={m.get('city_clear_frac')} kept={m.get('kept')}", flush=True)
            except Exception as e:
                print("FAILED", futs[f], repr(e)[:200], flush=True)
    df = pd.DataFrame(rows).sort_values("datetime_utc")
    df.to_csv(outdir / "scenes.csv", index=False)
    print(df.kept.value_counts())
