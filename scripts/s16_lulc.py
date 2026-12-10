"""P3 / O1a: LULC classification on the 10 m city grid — RF, SVM, U-Net, Gaussian MLC, Hybrid Bayesian Classifier.

Reference data
  * training + provisional test labels = consensus of ESA WorldCover 2021 and Esri 10 m LULC 2023 (crosswalked to
    5 classes) that also pass spectral sanity rules and are spatially homogeneous (3x3). Training and test labels
    come from DISJOINT 2 km blocks (70/30) so there is no spatial leakage.
  * an independent stratified-random validation sample (Olofsson design) is exported for HUMAN labelling
    (reports/validation/lulc_validation_points.gpkg + chips); s16b_lulc_accuracy.py recomputes accuracy from it.
Outputs: processed/lulc/*  and reports/tables/lulc_*.csv
Usage: s16_lulc.py [prep|classic|unet|eval|all]
"""
import json
import sys
import warnings

import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
from joblib import Parallel, delayed
from rasterio.features import rasterize
from scipy.ndimage import minimum_filter, maximum_filter
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import GridSearchCV, GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

from thermos.config import D, G, REPO, cfg
from thermos.classify.lulc import (CLASSES, NAMES, WC2TH, ESRI2TH, pixel_features, GaussianMLC, fcls, remap)
from thermos.rio import read, read_stack, write, reproject_array

warnings.simplefilter("ignore")
SEED = cfg()["seed"]
rng = np.random.default_rng(SEED)
g = G("city10")
OUTD = D("processed", "lulc", "x").parent
TAB = REPO / "reports" / "tables"
TAB.mkdir(parents=True, exist_ok=True)
S2 = D("processed", "s2", "s2_pm2024_city10.tif")


def load_bands(rows=None):
    with rasterio.open(S2) as ds:
        names = list(ds.descriptions)
        win = None if rows is None else rasterio.windows.Window(0, rows[0], ds.width, rows[1] - rows[0])
        a = ds.read(window=win).astype("float32")
    return {n: a[i] for i, n in enumerate(names) if n != "n_valid"}


def features_rows(r0, r1, pad=4):
    a0, a1 = max(0, r0 - pad), min(g.height, r1 + pad)
    X, names = pixel_features(load_bands((a0, a1)))
    return X[:, r0 - a0: r0 - a0 + (r1 - r0)], names


def block_ids(size_m=2000):
    xs, ys = g.xy()
    bx = ((xs - g.x0) // size_m).astype(int)
    by = ((g.y1 - ys) // size_m).astype(int)
    return (by * 1000 + bx).astype("int32")


# ------------------------------------------------------------------ prep
def prep():
    wc = remap(read(D("processed", "static", "worldcover2021_city10.tif")), WC2TH)
    es = remap(read(D("processed", "static", "esri_lulc2023_city10.tif")), ESRI2TH)
    b = load_bands()
    from thermos.preprocess.indices import ndvi, mndwi, bsi, ndbi
    nd, mw, bs, nb = ndvi(b["nir"], b["red"]), mndwi(b["green"], b["swir1"]), bsi(b["swir1"], b["red"], b["nir"], b["blue"]), ndbi(b["swir1"], b["nir"])
    agree = (wc == es) & (wc > 0)
    rule = np.zeros_like(wc, dtype=bool)
    rule |= (wc == 1) & (nd < 0.35) & (mw < 0.05)
    rule |= (wc == 2) & (nd > 0.45)
    rule |= (wc == 3) & (nd > 0.20) & (nd < 0.70)
    rule |= (wc == 4) & (nd < 0.30) & (mw < 0.0)
    rule |= (wc == 5) & ((mw > 0.0) | (nd < 0.05))
    lab = np.where(agree & rule, wc, 0).astype("uint8")
    # 3x3 homogeneity: keep a pixel only if all neighbours carry the same consensus label
    homo = (minimum_filter(lab, 3) == maximum_filter(lab, 3)) & (lab > 0)
    cons = np.where(homo, lab, 0).astype("uint8")
    city = gpd.read_file(D("processed", "aoi.gpkg"), layer="city_buf2k")
    inside = rasterize(city.geometry, out_shape=g.shape, transform=g.transform, fill=0, default_value=1).astype(bool)
    cons[~inside] = 0
    write(OUTD / "consensus_ref_city10.tif", cons, g, nodata=0, dtype="uint8")
    blk = block_ids()
    ub = np.unique(blk)
    test_blocks = set(rng.choice(ub, size=int(0.3 * len(ub)), replace=False).tolist())
    is_test = np.isin(blk, list(test_blocks))
    write(OUTD / "split_blocks_city10.tif", np.where(is_test, 2, 1).astype("uint8"), g, nodata=0, dtype="uint8")
    rows = []
    for split, mask, n in [("train", ~is_test, 5000), ("test", is_test, 400)]:
        for c in CLASSES:
            rr, cc = np.nonzero((cons == c) & mask)
            if len(rr) == 0:
                continue
            k = rng.choice(len(rr), size=min(n, len(rr)), replace=False)
            for i in k:
                rows.append((split, c, int(rr[i]), int(cc[i]), int(blk[rr[i], cc[i]])))
    smp = pd.DataFrame(rows, columns=["split", "label", "row", "col", "block"])
    smp.to_csv(OUTD / "samples.csv", index=False)
    print(smp.groupby(["split", "label"]).size().unstack(), flush=True)
    # stats of consensus coverage
    json.dump({"consensus_frac_of_city": float((cons > 0)[inside].mean()),
               "agree_wc_esri_frac": float(agree[inside].mean())}, open(OUTD / "consensus_stats.json", "w"), indent=2)


def sample_features(smp):
    out = np.zeros((len(smp), 0), "float32")
    feats = None
    CH = 400
    for r0 in range(0, g.height, CH):
        r1 = min(g.height, r0 + CH)
        sel = smp[(smp.row >= r0) & (smp.row < r1)]
        if len(sel) == 0:
            continue
        X, names = features_rows(r0, r1)
        if feats is None:
            feats = np.full((len(smp), X.shape[0]), np.nan, "float32")
        feats[sel.index.values] = X[:, sel.row.values - r0, sel.col.values].T
    return feats, names


# ------------------------------------------------------------------ classic classifiers
def classic():
    smp = pd.read_csv(OUTD / "samples.csv")
    X, names = sample_features(smp)
    ok = np.isfinite(X).all(1)
    smp, X = smp[ok].reset_index(drop=True), X[ok]
    np.save(OUTD / "sample_X.npy", X); json.dump(names, open(OUTD / "feature_names.json", "w"))
    tr = (smp.split == "train").values
    Xtr, ytr, gtr = X[tr], smp.label.values[tr], smp.block.values[tr]
    models = {}
    rf = RandomForestClassifier(n_estimators=400, max_features="sqrt", min_samples_leaf=1, n_jobs=8,
                                class_weight="balanced_subsample", random_state=SEED, oob_score=True).fit(Xtr, ytr)
    print("RF OOB", round(rf.oob_score_, 4), flush=True)
    models["RF"] = rf
    # SVM: RBF, tuned with spatial (block) CV on a balanced subsample
    sub = np.concatenate([rng.choice(np.nonzero(ytr == c)[0], size=min(1500, (ytr == c).sum()), replace=False) for c in CLASSES])
    pipe = make_pipeline(StandardScaler(), SVC(kernel="rbf", probability=False, random_state=SEED))
    gs = GridSearchCV(pipe, {"svc__C": [1, 10, 100], "svc__gamma": [0.01, 0.05, 0.2]},
                      cv=GroupKFold(4), n_jobs=6).fit(Xtr[sub], ytr[sub], groups=gtr[sub])
    print("SVM best", gs.best_params_, round(gs.best_score_, 4), flush=True)
    models["SVM"] = gs.best_estimator_
    sc = StandardScaler().fit(Xtr)
    mlc = GaussianMLC().fit(sc.transform(Xtr), ytr)
    models["MLC"] = (sc, mlc)
    import joblib
    joblib.dump(models, OUTD / "models_classic.joblib")
    pd.DataFrame({"feature": names, "rf_importance": rf.feature_importances_}).sort_values(
        "rf_importance", ascending=False).to_csv(TAB / "lulc_rf_feature_importance.csv", index=False)
    hbc_priors(smp, X)
    predict_maps(models)


def landsat_sr_composite():
    """Median Landsat 8/9 SR (6 bands) for pre-monsoon 2024 on region30 (the 'supplemental' HBC dataset)."""
    sc = pd.read_csv(D("processed", "lst", "scenes_lst.csv"))
    ids = sc[(sc.year == 2024) & sc.month.isin([3, 4, 5]) & (sc.city_clear >= 0.6)].id.tolist()
    S = []
    for i in ids:
        with rasterio.open(D("raw", "landsat", f"{i}.tif")) as ds:
            S.append(ds.read([1, 2, 3, 4, 5, 6]))
    return np.nanmedian(np.stack(S), 0).astype("float32"), len(ids)


def hbc_priors(smp, X):
    g30 = G("region30")
    L, n = landsat_sr_composite()
    cons = read(OUTD / "consensus_ref_city10.tif")
    frac = np.stack([reproject_array((cons == c).astype("float32"), g.transform, g.crs, g30, "average") for c in CLASSES])
    E = []
    for k, c in enumerate(CLASSES):
        pure = frac[k] >= 0.95
        E.append(np.nanmedian(L[:, pure], axis=1))
    E = np.stack(E, 1)                                   # (6 bands, 5 classes)
    city = gpd.read_file(D("processed", "aoi.gpkg"), layer="city_buf2k")
    m = rasterize(city.geometry, out_shape=g30.shape, transform=g30.transform, fill=0, default_value=1).astype(bool)
    pix = L[:, m].T
    ab = np.zeros((5, *g30.shape), "float32") * np.nan
    res = Parallel(n_jobs=12)(delayed(fcls)(chunk, E) for chunk in np.array_split(pix, 48))
    ab[:, m] = np.concatenate(res).T
    write(OUTD / "hbc_abundance_region30.tif", ab, g30, band_names=[f"ab_{n}" for n in NAMES])
    pri = np.stack([reproject_array(a, g30.transform, g30.crs, g, "bilinear") for a in ab])
    pri = np.clip(np.nan_to_num(pri, nan=0.2), 0.02, 1.0)
    pri = pri / pri.sum(0, keepdims=True)
    write(OUTD / "hbc_priors_city10.tif", pri, g, band_names=[f"prior_{n}" for n in NAMES])
    pd.DataFrame(E, index=["blue", "green", "red", "nir", "swir1", "swir2"], columns=NAMES).to_csv(TAB / "hbc_endmembers.csv")
    print("HBC priors from FCLS unmixing of", n, "Landsat scenes", flush=True)


def _predict_chunk(models, r0, r1, prior):
    X, _ = features_rows(r0, r1)
    F, H, W = X.shape
    Xf = X.reshape(F, -1).T
    ok = np.isfinite(Xf).all(1)
    out = {k: np.zeros(H * W, "uint8") for k in ["RF", "SVM", "MLC", "HBC"]}
    if ok.any():
        xo = Xf[ok]
        out["RF"][ok] = models["RF"].predict(xo)
        out["SVM"][ok] = models["SVM"].predict(xo)
        sc, mlc = models["MLC"]
        z = sc.transform(xo)
        out["MLC"][ok] = mlc.predict(z)
        lp = np.log(prior.reshape(5, -1).T[ok])
        out["HBC"][ok] = mlc.predict(z, log_prior=lp)
    return r0, r1, {k: v.reshape(H, W) for k, v in out.items()}


def predict_maps(models=None):
    import joblib
    models = models or joblib.load(OUTD / "models_classic.joblib")
    prior = read(OUTD / "hbc_priors_city10.tif") if False else rasterio.open(OUTD / "hbc_priors_city10.tif").read()
    maps = {k: np.zeros(g.shape, "uint8") for k in ["RF", "SVM", "MLC", "HBC"]}
    CH = 100
    res = Parallel(n_jobs=3, backend="loky")(
        delayed(_predict_chunk)(models, r0, min(g.height, r0 + CH), prior[:, r0:min(g.height, r0 + CH)]) for r0 in range(0, g.height, CH))
    for r0, r1, d in res:
        for k in maps:
            maps[k][r0:r1] = d[k]
    for k, a in maps.items():
        write(OUTD / f"lulc_{k.lower()}_city10.tif", a, g, nodata=0, dtype="uint8")
        print("map", k, np.bincount(a.ravel(), minlength=6)[1:] / max(1, (a > 0).sum()), flush=True)


# ------------------------------------------------------------------ U-Net
def unet():
    import torch
    from thermos.classify.unet import train_unet, predict as unet_predict
    X = np.concatenate([features_rows(r0, min(g.height, r0 + 500))[0][:16] for r0 in range(0, g.height, 500)], axis=1)
    mu = np.nanmean(X.reshape(X.shape[0], -1), 1)[:, None, None]
    sd = np.nanstd(X.reshape(X.shape[0], -1), 1)[:, None, None]
    X = np.nan_to_num((X - mu) / np.where(sd > 0, sd, 1)).astype("float32")
    cons = read(OUTD / "consensus_ref_city10.tif")
    split = read(OUTD / "split_blocks_city10.tif")
    model, best = train_unet(X, cons, split == 1, split == 2, epochs=30, iters_per_epoch=150, log=lambda s: print(s, flush=True))
    torch.save(model.state_dict(), OUTD / "unet_lulc.pt")
    cls, prob = unet_predict(model, X, return_prob=True)
    write(OUTD / "lulc_unet_city10.tif", cls, g, nodata=0, dtype="uint8")
    write(OUTD / "lulc_unet_prob_city10.tif", prob.max(0).astype("float32"), g, band_names=["max_class_prob"])
    print("U-Net best val pixel accuracy", round(best, 4), flush=True)


# ------------------------------------------------------------------ accuracy assessment + exports
def evaluate():
    from thermos.classify.accuracy import confusion, metrics, olofsson, mcnemar_table, olofsson_sample_size
    smp = pd.read_csv(OUTD / "samples.csv")
    te = smp[smp.split == "test"].reset_index(drop=True)
    models = [m for m in ["RF", "SVM", "UNET", "MLC", "HBC"] if (OUTD / f"lulc_{m.lower()}_city10.tif").exists()]
    maps = {m: read(OUTD / f"lulc_{m.lower()}_city10.tif") for m in models}
    preds = {m: a[te.row, te.col] for m, a in maps.items()}
    rows, per = [], []
    for m, p in preds.items():
        cm = confusion(te.label.values, p, CLASSES)
        mt = metrics(cm, CLASSES, NAMES)
        rows.append(dict(model=m, n=mt["n"], oa=mt["oa"], kappa=mt["kappa"], macro_f1=mt["macro_f1"],
                         quantity_dis=mt["quantity_disagreement"], allocation_dis=mt["allocation_disagreement"]))
        pc = mt["per_class"]; pc["model"] = m; per.append(pc)
        pd.DataFrame(cm, index=[f"map_{n}" for n in NAMES], columns=[f"ref_{n}" for n in NAMES]).to_csv(TAB / f"lulc_confusion_{m.lower()}.csv")
    S = pd.DataFrame(rows).sort_values("oa", ascending=False)
    S.to_csv(TAB / "lulc_accuracy_summary.csv", index=False)
    pd.concat(per).to_csv(TAB / "lulc_accuracy_per_class.csv", index=False)
    mcnemar_table(te.label.values, preds).to_csv(TAB / "lulc_mcnemar.csv", index=False)
    print(S.round(4).to_string(), flush=True)
    best = S.model.iloc[0]
    import shutil
    shutil.copy(OUTD / f"lulc_{best.lower()}_city10.tif", OUTD / "lulc_best_city10.tif")
    json.dump(dict(best_model=best), open(OUTD / "lulc_best.json", "w"))
    bm = maps[best]
    city = gpd.read_file(D("processed", "aoi.gpkg"), layer="city")
    inside = rasterize(city.geometry, out_shape=g.shape, transform=g.transform, fill=0, default_value=1).astype(bool)
    area_px = np.array([((bm == c) & inside).sum() for c in CLASSES])
    # Olofsson area-adjusted estimates with the (provisional) consensus test sample used as the stratified sample
    cm = confusion(te.label.values, preds[best], CLASSES)
    ol = olofsson(cm, area_px, 100.0, NAMES)
    ol["table"].to_csv(TAB / "lulc_olofsson_area_estimates.csv", index=False)
    # agreement of the best map with WorldCover 2021 / Esri 2023 (consistency, not accuracy)
    wc = remap(read(D("processed", "static", "worldcover2021_city10.tif")), WC2TH)
    es = remap(read(D("processed", "static", "esri_lulc2023_city10.tif")), ESRI2TH)
    agr = {}
    for name, ref in [("ESA WorldCover 2021", wc), ("Esri 10 m LULC 2023", es)]:
        mm = inside & (ref > 0) & (bm > 0)
        cmx = confusion(ref[mm][::50], bm[mm][::50], CLASSES)
        mt = metrics(cmx, CLASSES, NAMES)
        agr[name] = dict(agreement=mt["oa"], kappa=mt["kappa"])
    # independent validation sample (Olofsson design, stratified by map class) for HUMAN labelling
    W_ = area_px / area_px.sum()
    U = S.set_index("model").loc[best, "oa"] * np.ones(5)
    n_tot = max(500, olofsson_sample_size(W_, np.clip(U, 0.7, 0.95), 0.015))
    n_cls = np.maximum(75, np.round(n_tot * (0.5 * W_ + 0.5 / 5))).astype(int)
    vrows = []
    for c, k in zip(CLASSES, n_cls):
        rr, cc = np.nonzero((bm == c) & inside)
        sel = rng.choice(len(rr), size=min(k, len(rr)), replace=False)
        for i in sel:
            vrows.append(dict(map_class=int(c), map_name=NAMES[c - 1], row=int(rr[i]), col=int(cc[i])))
    V = pd.DataFrame(vrows).sample(frac=1, random_state=SEED).reset_index(drop=True)
    V["point_id"] = np.arange(1, len(V) + 1)
    xs = g.x0 + (V.col + 0.5) * 10; ys = g.y1 - (V.row + 0.5) * 10
    VG = gpd.GeoDataFrame(V.drop(columns="map_class").assign(label_annotator1="", label_annotator2="", label_final=""),
                          geometry=gpd.points_from_xy(xs, ys), crs=g.crs)
    vdir = REPO / "reports" / "validation"; vdir.mkdir(parents=True, exist_ok=True)
    VG.to_file(vdir / "lulc_validation_points.gpkg", driver="GPKG")
    VG.drop(columns="geometry").assign(x_utm=xs, y_utm=ys, lon=VG.to_crs(4326).geometry.x, lat=VG.to_crs(4326).geometry.y).to_csv(vdir / "lulc_validation_points.csv", index=False)
    V.to_csv(OUTD / "validation_sample.csv", index=False)
    # Bhuvan (NRSC) consistency check on a 300-point subset of the validation sample
    bh = bhuvan_check(VG.head(300))
    json.dump(dict(best_model=best, agreement_reference_maps=agr, olofsson_oa_adj=ol["oa_adj"], olofsson_oa_ci95=ol["oa_ci95"],
                   validation_sample_size=len(V), bhuvan=bh, note="accuracy uses consensus reference labels from disjoint blocks; "
                   "replace with the human-labelled validation sample via s16_lulc.py human"),
              open(TAB / "lulc_summary.json", "w"), indent=2, default=float)
    ward_class_stats(bm)


def bhuvan_check(pts):
    """Query NRSC Bhuvan KA_LULC (WMS GetFeatureInfo) at sample points and compare with the map (crosswalked)."""
    import time, requests
    url = "https://bhuvan-vec1.nrsc.gov.in/bhuvan/wms"
    ll = pts.to_crs(4326)
    out = []
    for (i, r), geom in zip(pts.iterrows(), ll.geometry):
        d = 0.0005
        prm = dict(service="WMS", version="1.1.1", request="GetFeatureInfo", layers="basemap:KA_LULC", query_layers="basemap:KA_LULC",
                   styles="", srs="EPSG:4326", bbox=f"{geom.x-d},{geom.y-d},{geom.x+d},{geom.y+d}", width=3, height=3, x=1, y=1,
                   info_format="application/json", feature_count=1)
        try:
            js = requests.get(url, params=prm, timeout=30, headers={"User-Agent": "Mozilla/5.0"}).json()
            f = js["features"]
            out.append(dict(point_id=r.point_id, map_name=r.map_name, bhuvan_l1=f[0]["properties"].get("DESCR_1") if f else None,
                            bhuvan_l2=f[0]["properties"].get("DESCR_2") if f else None))
        except Exception:
            out.append(dict(point_id=r.point_id, map_name=r.map_name, bhuvan_l1="ERR", bhuvan_l2=None))
        time.sleep(0.3)
    B = pd.DataFrame(out)
    B.to_csv(TAB / "lulc_bhuvan_points.csv", index=False)
    from thermos.classify.lulc import BHUVAN2TH
    B["bh_th"] = B.bhuvan_l1.map(lambda s: NAMES[BHUVAN2TH[s] - 1] if isinstance(s, str) and s in BHUVAN2TH else None)
    v = B.dropna(subset=["bh_th"])
    return dict(n_queried=len(B), n_with_bhuvan_class=len(v), agreement=float((v.bh_th == v.map_name).mean()) if len(v) else None,
                classes_seen=B.bhuvan_l1.value_counts().to_dict())


def ward_class_stats(bm):
    wards = gpd.read_file(D("processed", "aoi.gpkg"), layer="wards369")
    wid = rasterize(((geom, int(w)) for geom, w in zip(wards.geometry, wards.wid)), out_shape=g.shape, transform=g.transform, fill=0)
    rows = []
    for c in CLASSES:
        cnt = np.bincount(wid[bm == c].ravel(), minlength=wards.wid.max() + 1)
        rows.append(cnt)
    tot = np.bincount(wid.ravel(), minlength=wards.wid.max() + 1)
    df = pd.DataFrame({f"share_{n.split()[0].lower()}": r / np.maximum(tot, 1) for n, r in zip(NAMES, rows)})
    df["wid"] = np.arange(len(tot))
    df = wards[["wid", "ward_name", "Corporation"]].merge(df, on="wid")
    df.to_csv(TAB / "lulc_ward_class_shares.csv", index=False)


def human():
    """Recompute accuracy from the human-labelled validation sample (reports/validation/lulc_validation_points.csv,
    column label_final = one of the 5 class names)."""
    from thermos.classify.accuracy import confusion, metrics, olofsson
    V = pd.read_csv(REPO / "reports" / "validation" / "lulc_validation_points.csv")
    V = V[V.label_final.isin(NAMES)]
    if len(V) < 50:
        print("fewer than 50 labelled points — label more first"); return
    ref = V.label_final.map({n: i + 1 for i, n in enumerate(NAMES)}).values
    res = []
    for m in ["RF", "SVM", "UNET", "MLC", "HBC"]:
        p = OUTD / f"lulc_{m.lower()}_city10.tif"
        if p.exists():
            a = read(p)
            mt = metrics(confusion(ref, a[V.row, V.col], CLASSES), CLASSES, NAMES)
            res.append(dict(model=m, n=mt["n"], oa=mt["oa"], kappa=mt["kappa"], macro_f1=mt["macro_f1"]))
    pd.DataFrame(res).to_csv(TAB / "lulc_accuracy_human_validation.csv", index=False)
    print(pd.DataFrame(res).round(4))


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what in ("prep", "all"):
        prep()
    if what in ("classic", "all"):
        classic()
    if what == "predict":
        predict_maps()
    if what in ("unet", "all"):
        unet()
    if what in ("eval", "all"):
        evaluate()
    if what == "human":
        human()
