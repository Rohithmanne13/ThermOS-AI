"""P6 / O2 / RQ2: guided deep thermal super-resolution — day (Landsat) and night (ECOSTRESS).

DAY   train/eval on region100 (HR = Landsat single-channel LST 100 m, LR = 1 km block means, ×10)
      apply 100 m -> 10 m on the city (per focal scene, then composited)
NIGHT train/eval on region70  (HR = ECOSTRESS night LST 70 m, LR = 490 m block means, ×7)
      apply 70 m -> 10 m on the city (night composite)
Hold-outs: checkerboard of 8 km city blocks (spatial) + all scenes of the last year (temporal) + 2 validation scenes.
Usage:
  s18_sr.py build {day|night}
  s18_sr.py train {day|night} {resnet|swinir} [--drop3d|--dropcanopy|--nophys] [--seed N] [--iters N]
  s18_sr.py eval {day|night}
  s18_sr.py infer {day|night}
  s18_sr.py crossscale
"""
import argparse
import glob
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
import torch
from rasterio.features import rasterize

from thermos.config import D, G, REPO, Grid
from thermos.rio import read_stack, write, read
from thermos.sr.pipeline import (GUIDANCE, THREE_D, CANOPY, SceneSet, SRConfig, train, predict_field, metrics,
                                 standardize, drop_channels, make_model, consistency_correct, block_mean_valid)
from thermos.sr.baselines import METHODS, upsample

warnings.simplefilter("ignore")
SRD = D("processed", "sr", "x").parent
TAB = REPO / "reports" / "tables"
TAB.mkdir(parents=True, exist_ok=True)
SPEC = ["ndvi", "ndbi", "mndwi", "albedo", "nir", "swir1", "red"]


def load_guidance(spec_path, static_path):
    a, n = read_stack(spec_path)
    b, m = read_stack(static_path)
    d = {**{k: a[i] for i, k in enumerate(n)}, **{k: b[i] for i, k in enumerate(m)}}
    return np.stack([d[k] for k in GUIDANCE]).astype("float32")


def season_tag(month, year):
    if month in (3, 4, 5):
        return f"pm{year}"
    if month in (1, 2):
        return f"wi{year}"
    if month == 12:
        return f"wi{year + 1}"
    return None


def city_window(region: Grid, city: Grid):
    r0 = int(round((region.y1 - city.y1) / region.res)); c0 = int(round((city.x0 - region.x0) / region.res))
    return slice(r0, r0 + city.height), slice(c0, c0 + city.width)


# ------------------------------------------------------------------ build
def build(domain):
    if domain == "day":
        g, f = G("region100"), 10
        sc = pd.read_csv(D("processed", "lst", "scenes_lst.csv"))
        sc = sc[sc.year >= 2017]
        hr, tags, meta = [], [], []
        for r in sc.itertuples():
            t = season_tag(r.month, r.year)
            sp = D("processed", "features", f"spec_{t}_region100.tif")
            if t is None or not sp.exists():
                continue
            with rasterio.open(D("processed", "lst", f"{r.id}_region100.tif")) as ds:
                a = ds.read(list(ds.descriptions).index("lst_sc") + 1) - 273.15
            if np.isfinite(a).mean() < 0.5:
                continue
            hr.append(a); tags.append(t); meta.append(dict(id=r.id, date=r.date, year=r.year, month=r.month, tag=t))
        static = D("processed", "features", "static_region100.tif")
        spec = {t: D("processed", "features", f"spec_{t}_region100.tif") for t in set(tags)}
    else:
        g, f = G("region70"), 7
        ov = pd.read_csv(D("processed", "ecostress", "overpasses_used.csv"))
        ov = ov[(ov.bin == "night") & ov.month.isin([12, 1, 2, 3, 4, 5])]
        hr, tags, meta = [], [], []
        for r in ov.itertuples():
            with rasterio.open(D("raw", "ecostress", f"{r.key}.tif")) as ds:
                a = ds.read(1) - 273.15
            if np.isfinite(a).mean() < 0.5:
                continue
            hr.append(a); tags.append("dry2024"); meta.append(dict(id=r.key, date=r.date_ist, year=r.year, month=r.month, tag="dry2024", hour=r.hour_ist))
        static = D("processed", "features", "static_region70.tif")
        spec = {"dry2024": D("processed", "features", "spec_dry2024_region70.tif")}
    H, W = (g.height // f) * f, (g.width // f) * f            # crop to an exact multiple of the factor
    hr = np.stack(hr)[:, :H, :W].astype("float32")
    raw = {t: load_guidance(p, static)[:, :H, :W] for t, p in spec.items()}
    stats = {}
    pool = np.concatenate([v.reshape(len(GUIDANCE), -1) for v in raw.values()], 1)
    for i, n in enumerate(GUIDANCE):
        x = pool[i][np.isfinite(pool[i])]
        stats[n] = (float(x.mean()), float(x.std())) if len(x) else (0.0, 1.0)
    for t, v in raw.items():
        np.save(SRD / f"{domain}_guid_{t}.npy", standardize(v, GUIDANCE, stats).astype("float16"))
        np.save(SRD / f"{domain}_guidraw_{t}.npy", v.astype("float32"))
    np.save(SRD / f"{domain}_hr.npy", hr)
    json.dump(dict(stats=stats, factor=f, grid=g.name, H=H, W=W), open(SRD / f"{domain}_meta.json", "w"), indent=2)
    pd.DataFrame(meta).to_csv(SRD / f"{domain}_scenes.csv", index=False)
    # hold-out design: checkerboard of ~8 km city blocks (aligned to the coarse grid) + last year temporal hold-out
    city = gpd.read_file(D("processed", "aoi.gpkg"), layer="city")
    cm = rasterize(city.geometry, out_shape=g.shape, transform=g.transform, fill=0, default_value=1).astype(bool)[:H, :W]
    bs = 8 * f if domain == "day" else 16 * f
    rr, cc = np.mgrid[0:H, 0:W]
    test_block = (((rr // bs) + (cc // bs)) % 2 == 0) & cm
    np.save(SRD / f"{domain}_testblock.npy", test_block)
    np.save(SRD / f"{domain}_citymask.npy", cm)
    print(domain, "scenes", len(hr), "grid", (H, W), "test-block px", int(test_block.sum()), flush=True)


def load(domain):
    meta = json.load(open(SRD / f"{domain}_meta.json"))
    sc = pd.read_csv(SRD / f"{domain}_scenes.csv")
    hr = np.load(SRD / f"{domain}_hr.npy")
    tags = sorted(set(sc.tag))
    guid = {t: np.load(SRD / f"{domain}_guid_{t}.npy").astype("float32") for t in tags}
    gidx = np.array([t for t in sc.tag])
    tb = np.load(SRD / f"{domain}_testblock.npy")
    cm = np.load(SRD / f"{domain}_citymask.npy")
    last = sc.year.max()
    test_t = np.nonzero((sc.year == last).values)[0]
    rest = np.nonzero((sc.year < last).values)[0]
    rng = np.random.default_rng(7)
    val = rng.choice(rest, size=min(3, max(1, len(rest) // 10)), replace=False)
    trn = np.setdiff1d(rest, val)
    return meta, sc, hr, guid, gidx, tb, cm, trn, val, test_t


def make_val_fn(data, meta, tb, domain):
    f = meta["factor"]

    def val_fn(model, scenes):
        errs = []
        for s in scenes:
            lr = data.lr[s]
            p = predict_field(model, lr, data.guid[data.gidx[s]], f, ibp_iters=0)
            m = np.isfinite(data.hr[s]) & ~tb
            errs.append(np.sqrt(np.nanmean((p[m] - data.hr[s][m]) ** 2)))
        return float(np.mean(errs))
    return val_fn


def cmd_train(domain, arch, drop, nophys, seed, iters):
    meta, sc, hr, guid, gidx, tb, cm, trn, val, test_t = load(domain)
    f = meta["factor"]
    dropl = THREE_D if drop == "3d" else CANOPY if drop == "canopy" else []
    if dropl:
        guid = {t: drop_channels(v, GUIDANCE, dropl) for t, v in guid.items()}
    data = SceneSet(hr, gidx, guid, f, loss_mask=~tb)
    cfg = SRConfig(domain=domain, arch=arch, factor=f, patch=80 if domain == "day" else 112,
                   batch=16 if arch == "resnet" else 8, iters=iters, drop=dropl, w_cons=0.0 if nophys else 0.5, seed=seed)
    model = train(cfg, data, trn, val, make_val_fn(data, meta, tb, domain), SRD / f"log_{cfg.name}.json")
    torch.save(model.state_dict(), SRD / f"model_{cfg.name}.pt")
    print("saved", cfg.name, flush=True)


# ------------------------------------------------------------------ evaluation (RQ2)
def load_model(name, n_guid):
    arch = "swinir" if "swinir" in name else "resnet"
    m = make_model(arch, n_guid).cuda()
    m.load_state_dict(torch.load(SRD / f"model_{name}.pt", map_location="cuda"))
    return m.eval()


def cmd_eval(domain):
    meta, sc, hr, guid, gidx, tb, cm, trn, val, test_t = load(domain)
    f = meta["factor"]
    raw = {t: np.load(SRD / f"{domain}_guidraw_{t}.npy") for t in guid}
    data = SceneSet(hr, gidx, guid, f, loss_mask=~tb)
    models = {}
    for p in sorted(glob.glob(str(SRD / f"model_{domain}_*.pt"))):
        name = Path(p).stem.replace("model_", "")
        models[name] = load_model(name, len(GUIDANCE))
    # evaluation set: spatial hold-out blocks for train-period scenes + whole city for the temporal hold-out year
    evals = [(s, tb) for s in np.concatenate([trn, val])] + [(s, cm) for s in test_t]
    rows, ens_cache = [], {}
    nd_i = GUIDANCE.index("ndvi")
    for k, (s, mask) in enumerate(evals):
        lr = data.lr[s]
        truth = hr[s]
        Gs = guid[gidx[s]]
        Gr = raw[gidx[s]]
        kind = "temporal" if s in test_t else "spatial"
        preds = {}
        for mname, fn in METHODS.items():
            if mname == "atprk" and k % 3:     # ATPRK is the slowest baseline: every 3rd scene
                continue
            try:
                preds[mname] = fn(lr, np.nan_to_num(Gr if mname in ("tsharp", "distrad") else Gs), f, ndvi_idx=nd_i)
            except Exception as e:
                print("baseline fail", mname, repr(e)[:80])
        for name, m in models.items():
            dropl = THREE_D if "no3d" in name else CANOPY if "nocanopy" in name else []
            Gm = drop_channels(Gs, GUIDANCE, dropl) if dropl else Gs
            preds[name] = predict_field(m, lr, Gm, f, ibp_iters=5)
        seeds = [n for n in preds if n.startswith(f"{domain}_resnet") and ("_s" in n or n == f"{domain}_resnet") and "no" not in n]
        if len(seeds) >= 2:
            preds[f"{domain}_resnet_ensemble"] = np.mean([preds[n] for n in seeds], 0)
        for mname, p in preds.items():
            mt = metrics(p, truth, mask & np.isfinite(truth))
            if mt:
                rows.append(dict(scene=sc.id.iloc[s], date=sc.date.iloc[s], holdout=kind, method=mname, **mt))
        if k < 3:
            np.savez_compressed(SRD / f"eval_example_{domain}_{k}.npz", truth=truth, lr=lr, mask=mask,
                                **{m: p.astype("float32") for m, p in preds.items()})
        print(f"eval {domain} {k+1}/{len(evals)} {kind}", flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(TAB / f"sr_{domain}_eval_per_scene.csv", index=False)
    summ = []
    rng = np.random.default_rng(0)
    for (hold, mname), d in df.groupby(["holdout", "method"]):
        row = dict(holdout=hold, method=mname, n_scenes=len(d))
        for col in ["rmse", "mae", "bias", "r2", "ssim", "psnr", "grad_corr"]:
            v = d[col].values
            bs = [rng.choice(v, len(v)).mean() for _ in range(1000)]
            row[col] = v.mean(); row[col + "_ci95"] = 1.96 * np.std(bs)
        summ.append(row)
    S = pd.DataFrame(summ).sort_values(["holdout", "rmse"])
    S.to_csv(TAB / f"sr_{domain}_benchmark.csv", index=False)
    print(S[["holdout", "method", "n_scenes", "rmse", "mae", "ssim", "r2"]].round(3).to_string(), flush=True)
    # paired Wilcoxon tests of every method vs bicubic (RMSE per scene)
    from scipy.stats import wilcoxon
    tests = []
    for hold, d in df.groupby("holdout"):
        piv = d.pivot_table(index="scene", columns="method", values="rmse")
        for mname in piv.columns:
            if mname == "bicubic":
                continue
            x = piv[[mname, "bicubic"]].dropna()
            if len(x) >= 5:
                st, p = wilcoxon(x[mname], x["bicubic"])
                tests.append(dict(holdout=hold, method=mname, n=len(x), median_rmse_diff=float((x[mname] - x["bicubic"]).median()), p_value=p))
    pd.DataFrame(tests).to_csv(TAB / f"sr_{domain}_wilcoxon_vs_bicubic.csv", index=False)


# ------------------------------------------------------------------ inference to 10 m
def city10_guidance(stats, grid: Grid, base: Grid):
    """Guidance on `grid` (city10 or the ECOSTRESS-aligned city10e) built from city10 stacks by integer shifts."""
    a, n = read_stack(D("processed", "features", "spec_pm2024_city10.tif"))
    b, m = read_stack(D("processed", "features", "static_city10.tif"))
    d = {**{k: a[i] for i, k in enumerate(n)}, **{k: b[i] for i, k in enumerate(m)}}
    Gc = np.stack([d[k] for k in GUIDANCE]).astype("float32")
    if grid.name != base.name:
        dr = int(round((grid.y1 - base.y1) / 10)); dc = int(round((base.x0 - grid.x0) / 10))
        out = np.full((Gc.shape[0], grid.height, grid.width), np.nan, "float32")
        out[:, dr:dr + base.height, dc:dc + base.width] = Gc[:, : grid.height - dr, : grid.width - dc]
        Gc = out
    return standardize(Gc, GUIDANCE, stats)


def cmd_infer(domain):
    meta = json.load(open(SRD / f"{domain}_meta.json"))
    stats = meta["stats"]
    c10 = G("city10")
    names = [Path(p).stem.replace("model_", "") for p in glob.glob(str(SRD / f"model_{domain}_resnet*.pt")) if "no" not in Path(p).stem]
    models = {n: load_model(n, len(GUIDANCE)) for n in names}
    sw = SRD / f"model_{domain}_swinir.pt"
    if sw.exists():
        models[f"{domain}_swinir"] = load_model(f"{domain}_swinir", len(GUIDANCE))
    OUT = D("processed", "lst10", "x").parent
    if domain == "day":
        Gc = city10_guidance(stats, c10, c10)
        sc = pd.read_csv(D("processed", "lst", "scenes_lst.csv"))
        foc = sc[sc.month.isin([3, 4, 5]) & sc.year.isin([2023, 2024, 2025]) & (sc.city_clear >= 0.7)]
        rs, cs = city_window(G("region100"), G("city100"))
        # per-scene predictions go to on-disk memmaps (18 scenes x 5 models x 64 MB would not fit in RAM)
        tmp = OUT / "_tmp_day"; tmp.mkdir(parents=True, exist_ok=True)
        H, W, N = c10.height, c10.width, len(foc)
        mm = {n: np.lib.format.open_memmap(tmp / f"{n}.npy", "w+", "float32", (N, H, W)) for n in models}
        for i, r in enumerate(foc.itertuples()):
            with rasterio.open(D("processed", "lst", f"{r.id}_region100.tif")) as ds:
                lr = ds.read(list(ds.descriptions).index("lst_sc") + 1)[rs, cs] - 273.15
            for n, m in models.items():
                mm[n][i] = predict_field(m, lr, Gc, 10, ibp_iters=5)
            print("day scene", r.id, flush=True)
        for v in mm.values():
            v.flush()
        del Gc; import gc; gc.collect()
        main = f"{domain}_resnet"
        meds = {}
        for n, S in mm.items():
            scene_med = np.array([np.nanmedian(S[i]) for i in range(N)], "float32")
            med = np.full((H, W), np.nan, "float32"); anom = med.copy()
            for r0 in range(0, H, 256):
                blk = np.asarray(S[:, r0:r0 + 256])
                med[r0:r0 + 256] = np.nanmedian(blk, 0)
                anom[r0:r0 + 256] = np.nanmedian(blk - scene_med[:, None, None], 0)
            write(OUT / f"lst10_day_{n.replace('day_', '')}.tif", np.stack([med, anom]), c10,
                  band_names=["lst_c_median", "lst_anom_median"], tags={"scenes": ",".join(foc.id)})
            if n.startswith("day_resnet"):
                meds[n] = med
            print("composite", n, flush=True)
        if len(meds) >= 2:
            sd = np.full((H, W), np.nan, "float32")
            for r0 in range(0, H, 256):
                sd[r0:r0 + 256] = np.std(np.stack([m_[r0:r0 + 256] for m_ in meds.values()]), 0)
            write(OUT / "lst10_day_uncertainty.tif", sd, c10, band_names=["ensemble_sd_c"])
        del mm, meds; gc.collect()
        import shutil; shutil.rmtree(tmp, ignore_errors=True)
        Gc = city10_guidance(stats, c10, c10)
        # best single clear date
        best = foc.sort_values("city_clear", ascending=False).iloc[0]
        with rasterio.open(D("processed", "lst", f"{best.id}_region100.tif")) as ds:
            lr = ds.read(list(ds.descriptions).index("lst_sc") + 1)[rs, cs] - 273.15
        write(OUT / f"lst10_day_single_{best.date}.tif", predict_field(models[main], lr, Gc, 10), c10, tags={"scene": best.id})
    else:
        r70, c70 = G("region70"), G("city70")
        c10e = Grid("city10e", c70.x0, c70.y1, 10.0, c70.width * 7, c70.height * 7)
        Ge = city10_guidance(stats, c10e, c10)
        rs, cs = city_window(r70, c70)
        for season in ["premonsoon", "dry"]:
            p = D("processed", "ecostress", f"eco_night_{season}_region70.tif")
            if not p.exists():
                continue
            with rasterio.open(p) as ds:
                lr = ds.read(1)[rs, cs]
                an = ds.read(2)[rs, cs]
            for n, m in models.items():
                pe = predict_field(m, lr, Ge, 7, ibp_iters=5)
                pa = predict_field(m, an, Ge, 7, ibp_iters=5)
                dr, dc = int(round((c10e.y1 - c10.y1) / 10)), int(round((c10.x0 - c10e.x0) / 10))
                crop = lambda x: x[dr:dr + c10.height, dc:dc + c10.width]
                write(OUT / f"lst10_night_{season}_{n.replace('night_', '')}.tif", np.stack([crop(pe), crop(pa)]), c10,
                      band_names=["lst_c_median", "lst_anom_median"])
                print("night", season, n, flush=True)


def cmd_crossscale():
    """Day model (trained 1 km -> 100 m on Landsat) applied to ECOSTRESS morning scenes 700 m -> 70 m."""
    meta = json.load(open(SRD / "day_meta.json"))
    stats = meta["stats"]
    m = load_model("day_resnet", len(GUIDANCE))
    g = G("region70")
    raw = load_guidance(D("processed", "features", "spec_dry2024_region70.tif"), D("processed", "features", "static_region70.tif"))
    H, W = (g.height // 10) * 10, (g.width // 10) * 10
    Gs = standardize(raw[:, :H, :W], GUIDANCE, stats)
    ov = pd.read_csv(D("processed", "ecostress", "overpasses_used.csv"))
    ov = ov[(ov.bin == "morning")]
    rows = []
    for r in ov.itertuples():
        with rasterio.open(D("raw", "ecostress", f"{r.key}.tif")) as ds:
            hr = ds.read(1)[:H, :W] - 273.15
        if np.isfinite(hr).mean() < 0.6:
            continue
        lr = block_mean_valid(hr, 10)
        mask = np.isfinite(hr)
        for name, p in [("bicubic", upsample(lr, 10)), ("day_resnet", predict_field(m, lr, Gs, 10))]:
            mt = metrics(p, hr, mask)
            if mt:
                rows.append(dict(scene=r.key, method=name, **mt))
    df = pd.DataFrame(rows)
    df.to_csv(TAB / "sr_crossscale_ecostress_morning.csv", index=False)
    print(df.groupby("method")[["rmse", "mae", "ssim", "r2"]].mean().round(3))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd"); ap.add_argument("domain", nargs="?", default="day"); ap.add_argument("arch", nargs="?", default="resnet")
    ap.add_argument("--drop3d", action="store_true"); ap.add_argument("--dropcanopy", action="store_true")
    ap.add_argument("--nophys", action="store_true"); ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--iters", type=int, default=3000)
    a = ap.parse_args()
    if a.cmd == "build":
        build(a.domain)
    elif a.cmd == "train":
        cmd_train(a.domain, a.arch, "3d" if a.drop3d else "canopy" if a.dropcanopy else None, a.nophys, a.seed, a.iters)
    elif a.cmd == "eval":
        cmd_eval(a.domain)
    elif a.cmd == "infer":
        cmd_infer(a.domain)
    elif a.cmd == "crossscale":
        cmd_crossscale()
