"""P4 / O1b: Local Climate Zone mapping (100 m) with deep learning.

1. Rule-based LCZ labels from measured morphology (Open Buildings 2.5D heights/fractions, canopy, WorldCover)
   following Stewart & Oke (2012) Table 3 class definitions  -> lcz_rule_city100.tif
2. Training areas (TAs): homogeneous 3x3 neighbourhoods grouped into connected polygons (>= 4 cells);
   exported as GPKG + KML (ready for upload to the WUDAPT LCZ Generator, lcz-generator.rub.de)
3. Classifiers, evaluated with 25 bootstrap runs of a 70/30 polygon-level split (WUDAPT protocol):
     RF   : WUDAPT-style random forest on per-cell spectral statistics (mean + SD of 10 m S2 bands/indices)
     CNN  : ResNet-18 on 32x32 S2 patches (10 m) around each 100 m cell — (a) from scratch, (b) ImageNet-
            initialised (So2Sat LCZ42 pre-training is no longer anonymously downloadable), (c) + 3-D channels
4. 3x3 majority filter; LCZ map 100 m; Stewart–Oke plausibility; K-means morphology clusters (ref [4]) vs LCZ (ARI)
Usage: s17_lcz.py [rule|rf|cnn|map|check|all]
"""
import json
import sys
import warnings

import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
import torch
import torch.nn as nn
import timm
from rasterio.features import rasterize, shapes
from scipy.ndimage import label as cc_label, generic_filter
from shapely.geometry import shape
from sklearn.cluster import KMeans
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import adjusted_rand_score, silhouette_score, cohen_kappa_score, f1_score
from sklearn.preprocessing import StandardScaler

from thermos.config import D, G, REPO, cfg
from thermos.classify.lcz import rule_based, LCZ_LABELS, LCZ_COLORS, similarity_weights, plausibility
from thermos.classify.accuracy import lcz_metrics
from thermos.rio import read, read_stack, write

warnings.simplefilter("ignore")
SEED = cfg()["seed"]
g100, g10 = G("city100"), G("city10")
PAD = 16
OUTD = D("processed", "lcz", "x").parent
TAB = REPO / "reports" / "tables"


def static100():
    a, n = read_stack(D("processed", "features", "static_city100.tif"))
    return {k: a[i] for i, k in enumerate(n)}


def cmd_rule():
    s = static100()
    lulc_p = D("processed", "lulc", "lulc_best_city10.tif")
    if lulc_p.exists():   # impervious = built-up LULC fraction (10 m -> 100 m)
        lu = read(lulc_p)
        built = (lu == 1).reshape(g100.height, 10, g100.width, 10).mean(axis=(1, 3))
    else:
        built = s["wc_built"]
    bsf = np.clip(s["bldg_frac"], 0, 1)
    isf = np.clip(built - bsf, 0, 1)
    fp = np.where(s["bldg_count_km2"] > 0, bsf * 1e6 / np.maximum(s["bldg_count_km2"], 1e-6), 0)   # mean footprint m2
    code = rule_based(bsf, s["bldg_h_mean"], isf, np.maximum(s["canopy_cover"], s["wc_tree"]), s["wc_shrub"],
                      s["wc_grass"] + s["wc_crop"] + s["wc_wetland"], s["wc_bare"], s["wc_water"], fp)
    city = gpd.read_file(D("processed", "aoi.gpkg"), layer="city_buf2k")
    inside = rasterize(city.geometry, out_shape=g100.shape, transform=g100.transform, fill=0, default_value=1).astype(bool)
    code[~inside] = 0
    write(OUTD / "lcz_rule_city100.tif", code, g100, nodata=0, dtype="uint8")
    np.save(OUTD / "isf.npy", isf)
    # training areas: homogeneous 3x3 + connected components >= 4 cells
    homo = generic_filter(code.astype(float), lambda v: float(np.all(v == v[4]) and v[4] > 0), size=3, mode="constant")
    ta = np.where(homo > 0, code, 0).astype("uint8")
    polys = []
    for c in range(1, 18):
        lab, n = cc_label(ta == c)
        for k in range(1, n + 1):
            m = lab == k
            if m.sum() < 4:
                continue
            for geom, v in shapes(m.astype("uint8"), mask=m, transform=g100.transform):
                polys.append(dict(lcz=c, name=LCZ_LABELS[c - 1], n_cells=int(m.sum()), geometry=shape(geom)))
    tas = gpd.GeoDataFrame(polys, crs=g100.crs)
    tas["poly_id"] = np.arange(len(tas))
    tas.to_file(OUTD / "lcz_training_areas.gpkg", driver="GPKG")
    tas.to_crs(4326).rename(columns={"lcz": "Name"})[["Name", "geometry"]].assign(Name=lambda d: d.Name.astype(str)).to_file(
        REPO / "outputs" / "lcz_training_areas_wudapt.kml", driver="KML")
    print("TA polygons per class:\n", tas.groupby("name").size(), flush=True)
    print("rule-based class shares:", {LCZ_LABELS[c - 1]: round(float((code == c).sum() / (code > 0).sum()), 3) for c in range(1, 18) if (code == c).any()})


def ta_cells():
    tas = gpd.read_file(OUTD / "lcz_training_areas.gpkg")
    pid = rasterize(((g, i + 1) for i, g in enumerate(tas.geometry)), out_shape=g100.shape, transform=g100.transform, fill=0).astype(int)
    rr, cc = np.nonzero(pid > 0)
    lab = tas.lcz.values[pid[rr, cc] - 1]
    return pd.DataFrame(dict(row=rr, col=cc, poly=pid[rr, cc] - 1, lcz=lab))


def cell_stats():
    """Per-100 m-cell mean & SD of the 10 m spectral stack (WUDAPT-style features)."""
    a, n = read_stack(D("processed", "features", "spec_pm2024_city10.tif"))
    H, W = g100.shape
    b = a[:, : H * 10, : W * 10].reshape(len(n), H, 10, W, 10)
    mean, sd = np.nanmean(b, axis=(2, 4)), np.nanstd(b, axis=(2, 4))
    wi = D("processed", "features", "spec_wi2025_region100.tif")
    feats = [mean, sd]
    names = [f"{x}_mean" for x in n] + [f"{x}_sd" for x in n]
    if wi.exists():   # second season (winter) — multi-temporal like WUDAPT
        w, wn = read_stack(wi)
        r0, c0 = int((G("region100").y1 - g100.y1) / 100), int((g100.x0 - G("region100").x0) / 100)
        feats.append(w[:, r0:r0 + H, c0:c0 + W]); names += [f"{x}_wi" for x in wn]
    return np.concatenate(feats).astype("float32"), names


def boot_splits(df, n=25, frac=0.7):
    rng = np.random.default_rng(SEED)
    polys = df.groupby("poly").lcz.first()
    out = []
    for _ in range(n):
        tr = []
        for c, p in polys.groupby(polys):
            ids = p.index.values
            k = max(1, int(round(frac * len(ids)))) if len(ids) > 1 else 1
            tr += list(rng.choice(ids, size=k, replace=False))
        out.append(np.isin(df.poly.values, tr))
    return out


def evaluate(ref, pred):
    W = similarity_weights()
    m = lcz_metrics(ref, pred, W)
    m["kappa"] = float(cohen_kappa_score(ref, pred))
    m["macro_f1"] = float(f1_score(ref, pred, average="macro"))
    return m


def cmd_rf():
    df = ta_cells()
    X, names = cell_stats()
    Xc = np.nan_to_num(X[:, df.row, df.col].T)
    res = []
    for k, tr in enumerate(boot_splits(df)):
        if (~tr).sum() == 0:
            continue
        rf = RandomForestClassifier(300, n_jobs=8, random_state=k, class_weight="balanced").fit(Xc[tr], df.lcz.values[tr])
        res.append(evaluate(df.lcz.values[~tr], rf.predict(Xc[~tr])))
    R = pd.DataFrame(res)
    R.agg(["mean", "std"]).T.to_csv(TAB / "lcz_rf_bootstrap.csv")
    print("RF bootstrap:\n", R.agg(["mean", "std"]).T.round(3), flush=True)
    rf = RandomForestClassifier(300, n_jobs=8, random_state=SEED, class_weight="balanced").fit(Xc, df.lcz.values)
    full = np.nan_to_num(X.reshape(X.shape[0], -1).T)
    pred = rf.predict(full).reshape(g100.shape).astype("uint8")
    rule = read(OUTD / "lcz_rule_city100.tif")
    pred[rule == 0] = 0
    write(OUTD / "lcz_rf_city100.tif", pred, g100, nodata=0, dtype="uint8")


# ------------------------------------------------------------------ CNN
class Patches(torch.utils.data.Dataset):
    def __init__(self, cube, rows, cols, y=None, aug=False):
        self.cube, self.rows, self.cols, self.y, self.aug = cube, rows, cols, y, aug

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, i):
        r, c = self.rows[i] * 10 + 5 + PAD, self.cols[i] * 10 + 5 + PAD   # cell centre on the padded 10 m cube
        x = self.cube[:, r - 16:r + 16, c - 16:c + 16]
        if self.aug:
            k = np.random.randint(4)
            x = np.rot90(x, k, axes=(1, 2))
            if np.random.rand() < 0.5:
                x = x[:, :, ::-1]
        x = torch.from_numpy(np.ascontiguousarray(x, dtype=np.float32))
        return (x, int(self.y[i]) - 1) if self.y is not None else x


def load_cube(with3d: bool, ssl4eo: bool = False):
    if ssl4eo:   # 13-band SSL4EO order B1..B12 incl. B8A; bands absent from L2A composites (B1, B9, B10) are proxied
        a, n = read_stack(D("processed", "s2", "s2_pm2024_city10.tif"))
        b = {k: a[i] for i, k in enumerate(n)}
        order = ["blue", "blue", "green", "red", "re1", "re2", "re3", "nir", "nir2", "nir2", "swir1", "swir1", "swir2"]
        a = np.stack([b[k] for k in order])
    else:
        a, n = read_stack(D("processed", "features", "spec_pm2024_city10.tif"))
    chans = [a]
    if with3d:
        keep = ["bldg_frac", "bldg_h_mean", "canopy_cover", "canopy_h_mean", "svf"]
        with rasterio.open(D("processed", "features", "static_city10.tif")) as ds:      # read only the 5 bands needed
            sn = list(ds.descriptions)
            chans.append(np.stack([ds.read(sn.index(k) + 1) for k in keep]).astype("float32"))
    cube = np.concatenate(chans).astype("float32"); del chans
    for i in range(cube.shape[0]):
        v = cube[i]
        m, s_ = np.nanmean(v), np.nanstd(v)
        cube[i] = np.nan_to_num((v - m) / (s_ if s_ > 0 else 1))
    return np.pad(cube, ((0, 0), (PAD, PAD), (PAD, PAD)), mode="reflect")   # padded so edge cells fit


def make_net(in_ch, pretrained):
    if pretrained == "ssl4eo":   # geospatial foundation model: SSL4EO-S12 MoCo ResNet-18 (TorchGeo)
        from torchgeo.models import ResNet18_Weights, resnet18
        net = resnet18(weights=ResNet18_Weights.SENTINEL2_ALL_MOCO)
        net.reset_classifier(17)
        return net
    return timm.create_model("resnet18", pretrained=pretrained, in_chans=in_ch, num_classes=17)


def train_cnn(cube, df, tr, pretrained, epochs=25, seed=0):
    torch.manual_seed(seed)
    dev = "cuda"
    net = make_net(cube.shape[0], pretrained).to(dev)
    ds = Patches(cube, df.row.values[tr], df.col.values[tr], df.lcz.values[tr], aug=True)
    counts = np.bincount(df.lcz.values[tr], minlength=18)[1:].astype(float)
    w = torch.tensor(np.where(counts > 0, counts.sum() / (17 * np.maximum(counts, 1)), 0), dtype=torch.float32, device=dev)
    dl = torch.utils.data.DataLoader(ds, batch_size=64, shuffle=True, num_workers=0, drop_last=True)
    opt = torch.optim.AdamW(net.parameters(), 3e-4 if pretrained else 1e-3, weight_decay=1e-4)
    sch = torch.optim.lr_scheduler.CosineAnnealingLR(opt, epochs)
    lossf = nn.CrossEntropyLoss(weight=w, label_smoothing=0.05)
    for ep in range(epochs):
        net.train()
        for x, y in dl:
            x, y = x.to(dev), y.to(dev)
            with torch.autocast("cuda", dtype=torch.float16):
                loss = lossf(net(x), y)
            opt.zero_grad(); loss.backward(); opt.step()
        sch.step()
    return net


@torch.no_grad()
def predict_cnn(net, cube, rows, cols):
    net.eval()
    ds = Patches(cube, rows, cols)
    dl = torch.utils.data.DataLoader(ds, batch_size=256)
    out = []
    for x in dl:
        with torch.autocast("cuda", dtype=torch.float16):
            out.append(net(x.cuda()).float().softmax(1).cpu().numpy())
    return np.concatenate(out)


def cmd_cnn():
    df = ta_cells()
    variants = {"cnn_scratch_s2": (False, False), "cnn_imagenet_s2": (False, True), "cnn_imagenet_s2_3d": (True, True),
                "cnn_ssl4eo_s2 (foundation model)": (False, "ssl4eo")}
    splits = boot_splits(df, n=5)                 # 5 bootstrap runs per variant (GPU time); RF uses 25
    allres = {}
    import gc
    cube = None
    for name, (with3d, pre) in variants.items():
        cube = None; gc.collect()
        cube = load_cube(with3d, ssl4eo=(pre == "ssl4eo"))
        res = []
        for k, tr in enumerate(splits):
            net = train_cnn(cube, df, tr, pre, epochs=20, seed=k)
            p = predict_cnn(net, cube, df.row.values[~tr], df.col.values[~tr]).argmax(1) + 1
            res.append(evaluate(df.lcz.values[~tr], p))
            print(name, k, res[-1], flush=True)
        allres[name] = pd.DataFrame(res).agg(["mean", "std"]).T
    pd.concat(allres, axis=1).to_csv(TAB / "lcz_cnn_ablation.csv")
    print(pd.concat(allres, axis=1).round(3), flush=True)
    # final model: best variant, all TAs
    best = max(allres, key=lambda k: allres[k].loc["oa", "mean"])
    with3d, pre = variants[best]
    cube = None; gc.collect()
    cube = load_cube(with3d, ssl4eo=(pre == "ssl4eo"))
    net = train_cnn(cube, df, np.ones(len(df), bool), pre, epochs=25)
    rr, cc = np.mgrid[0:g100.height, 0:g100.width]
    prob = predict_cnn(net, cube, rr.ravel(), cc.ravel())
    code = (prob.argmax(1) + 1).reshape(g100.shape).astype("uint8")
    rule = read(OUTD / "lcz_rule_city100.tif")
    code[rule == 0] = 0
    write(OUTD / "lcz_cnn_raw_city100.tif", code, g100, nodata=0, dtype="uint8")
    write(OUTD / "lcz_cnn_prob_city100.tif", prob.max(1).reshape(g100.shape).astype("float32"), g100)
    # 3x3 majority filter (WUDAPT post-processing)
    from scipy.stats import mode
    f = generic_filter(code.astype(float), lambda v: mode(v[v > 0], keepdims=False).mode if (v > 0).any() else 0, size=3)
    f = np.where(code > 0, f, 0).astype("uint8")
    write(OUTD / "lcz_cnn_city100.tif", f, g100, nodata=0, dtype="uint8")
    json.dump(dict(best_variant=best), open(OUTD / "lcz_best.json", "w"))
    print("final LCZ map written with", best, flush=True)


def cmd_check():
    s = static100()
    code = read(OUTD / "lcz_cnn_city100.tif")
    isf = np.load(OUTD / "isf.npy")
    bsf = s["bldg_frac"]
    psf = np.clip(1 - bsf - isf, 0, 1)
    h = np.where(code <= 10, s["bldg_h_mean"], s["canopy_h_tree"])
    pl = plausibility(code, s["svf"], bsf, isf, psf, h)
    pd.DataFrame(pl).T.to_csv(TAB / "lcz_stewart_oke_plausibility.csv")
    print(pd.DataFrame(pl).T.round(2), flush=True)
    # K-means morphology clustering (ref [4]) vs LCZ
    city = code > 0
    F = np.stack([bsf, s["bldg_h_mean"], s["bldg_h_sd"], s["svf"], s["canopy_cover"], isf])[:, city].T
    F = StandardScaler().fit_transform(np.nan_to_num(F))
    rows = []
    for k in range(4, 11):
        km = KMeans(k, n_init=10, random_state=SEED).fit(F)
        sil = silhouette_score(F, km.labels_, sample_size=min(5000, len(F)), random_state=SEED)
        rows.append(dict(k=k, silhouette=sil, ari_vs_lcz=adjusted_rand_score(code[city], km.labels_)))
    R = pd.DataFrame(rows)
    R.to_csv(TAB / "lcz_kmeans_vs_lcz.csv", index=False)
    kbest = int(R.sort_values("silhouette", ascending=False).k.iloc[0])
    km = KMeans(kbest, n_init=10, random_state=SEED).fit(F)
    lab = np.zeros(g100.shape, "uint8"); lab[city] = km.labels_ + 1
    write(OUTD / "morph_kmeans_city100.tif", lab, g100, nodata=0, dtype="uint8")
    print(R.round(3), "best k", kbest, flush=True)
    # agreement between rule-based, RF and CNN maps
    rule, rf = read(OUTD / "lcz_rule_city100.tif"), read(OUTD / "lcz_rf_city100.tif")
    m = city & (rule > 0) & (rf > 0)
    agree = dict(cnn_vs_rule=float((code[m] == rule[m]).mean()), cnn_vs_rf=float((code[m] == rf[m]).mean()),
                 rf_vs_rule=float((rf[m] == rule[m]).mean()))
    json.dump(agree, open(TAB / "lcz_map_agreement.json", "w"), indent=2)
    print(agree)


if __name__ == "__main__":
    w = sys.argv[1] if len(sys.argv) > 1 else "all"
    if w in ("rule", "all"):
        cmd_rule()
    if w in ("rf", "all"):
        cmd_rf()
    if w in ("cnn", "all"):
        cmd_cnn()
    if w in ("check", "all"):
        cmd_check()
