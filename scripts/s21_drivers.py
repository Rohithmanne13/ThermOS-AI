"""P9 / O3 / RQ3: what drives Bengaluru's surface heat — OLS, GWR, MGWR vs RF/XGBoost + SHAP (spatial CV).

Targets (OBSERVED, never SR output): day = Landsat pre-monsoon median composite (single-channel LST, 100 m);
night = ECOSTRESS night pre-monsoon composite (70 m -> 100 m area-weighted).
Units: 100 m cells inside the GBA boundary (ML); 500 m grid and 369 wards (OLS/GWR/MGWR comparison).
Usage: s21_drivers.py [table|ml|gwr|shap|all]
"""
import json
import sys
import warnings
import multiprocessing as mp

import joblib
import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
from rasterio.features import rasterize

from thermos.config import D, G, REPO, cfg
from thermos.rio import read, read_stack, write, reproject_array
from thermos.stats.drivers import (PROPOSAL_2D, PROPOSAL_3D, ADDED, GROUPS, NICE, focal_mean, distance_to, vif_prune,
                                   spatial_folds, ale_1d, breakpoint, aoa_index)

warnings.simplefilter("ignore")
SEED = cfg()["seed"]
TAB = REPO / "reports" / "tables"
DD = D("processed", "drivers", "x").parent
c100, c10 = G("city100"), G("city10")
aoi = D("processed", "aoi.gpkg")
FEATS = PROPOSAL_2D + PROPOSAL_3D + ADDED


# ------------------------------------------------------------------ feature table
def build_table():
    s, n = read_stack(D("processed", "features", "static_city100.tif"))
    S = {k: s[i] for i, k in enumerate(n)}
    p, pn = read_stack(D("processed", "features", "spec_pm2024_city100.tif"))
    P = {k: p[i] for i, k in enumerate(pn)}
    lulc_p = D("processed", "lulc", "lulc_best_city10.tif")
    if lulc_p.exists():
        lu = read(lulc_p)
        frac = lambda c: (lu == c).reshape(c100.height, 10, c100.width, 10).mean(axis=(1, 3)).astype("float32")
        imperv, water, water10 = frac(1), frac(5), lu == 5
    else:
        imperv, water = S["wc_built"], S["wc_water"]
        water10 = read(D("processed", "static", "worldcover2021_city10.tif")) == 80
    parks = gpd.read_file(D("processed", "osm", "osm.gpkg"), layer="parks")
    parks = parks[parks.area >= 1e4]
    park10 = rasterize(parks.geometry, out_shape=c10.shape, transform=c10.transform, fill=0, default_value=1).astype(bool)
    dist = lambda m: distance_to(m, 10).reshape(c100.height, 10, c100.width, 10).mean(axis=(1, 3))
    F = dict(ndvi=P["ndvi"], ndbi=P["ndbi"], mndwi=P["mndwi"], imperv=imperv, bldg_h_mean=S["bldg_h_mean"],
             bldg_vol=S["bldg_vol"], svf=S["svf"], canopy_h_tree=S["canopy_h_tree"], albedo=P["albedo"],
             canopy_cover=S["canopy_cover"], canopy_cover_300m=focal_mean(S["canopy_cover"], 3),
             canopy_cover_500m=focal_mean(S["canopy_cover"], 5), water_frac=water, water_frac_500m=focal_mean(water, 5),
             dist_water_m=dist(water10), dist_park_m=dist(park10), bldg_frac=S["bldg_frac"], elev=S["elev"], tpi=S["tpi"])
    sh = D("processed", "morph", "shadow_mean_city5.tif")
    F["shadow_frac"] = read(sh).reshape(c100.height, 20, c100.width, 20).mean(axis=(1, 3)) if sh.exists() else np.full(c100.shape, np.nan, "float32")
    ir = D("processed", "morph", "irr_morning_city10.tif")
    F["irr_morning"] = read(ir).reshape(c100.height, 10, c100.width, 10).mean(axis=(1, 3)) if ir.exists() else np.full(c100.shape, np.nan, "float32")
    # targets
    day = read(D("processed", "lst", "comp_pm_2023_2025_lst_sc_region100.tif"), 1)[100:490, 100:510]
    dan = read(D("processed", "lst", "comp_pm_2023_2025_lst_sc_region100.tif"), 2)[100:490, 100:510]
    n70 = D("processed", "ecostress", "eco_night_premonsoon_region70.tif")
    r70 = G("region70")
    night = reproject_array(read(n70, 1), r70.transform, r70.crs, c100, "average")
    nan_ = reproject_array(read(n70, 2), r70.transform, r70.crs, c100, "average")
    city = gpd.read_file(aoi, layer="city")
    cm = rasterize(city.geometry, out_shape=c100.shape, transform=c100.transform, fill=0, default_value=1).astype(bool)
    wards = gpd.read_file(aoi, layer="wards369")
    wid = rasterize(((g, int(w)) for g, w in zip(wards.geometry, wards.wid)), out_shape=c100.shape, transform=c100.transform, fill=0)
    xs, ys = c100.xy()
    rr, cc = np.mgrid[0:c100.height, 0:c100.width]
    df = pd.DataFrame({k: v[cm] for k, v in F.items()})
    df["lst_day"], df["lst_day_anom"], df["lst_night"], df["lst_night_anom"] = day[cm], dan[cm], night[cm], nan_[cm]
    df["x"], df["y"], df["row"], df["col"], df["wid"] = xs[cm], ys[cm], rr[cm], cc[cm], wid[cm]
    df = df.replace([np.inf, -np.inf], np.nan)
    feats = [f for f in FEATS if df[f].notna().mean() > 0.9]
    df = df.dropna(subset=feats + ["lst_day"]).reset_index(drop=True)
    df.to_parquet(DD / "table_city100.parquet")
    json.dump(feats, open(DD / "features.json", "w"))
    print("cells", len(df), "features", len(feats), flush=True)
    df[feats + ["lst_day", "lst_night"]].corr(method="spearman").to_csv(TAB / "drivers_spearman_matrix.csv")


def load_table():
    return pd.read_parquet(DD / "table_city100.parquet"), json.load(open(DD / "features.json"))


def block_size():
    p = TAB / "spatial_variogram_range.json"
    r = json.load(open(p))["practical_range_m"] if p.exists() else 2000
    return float(np.clip(r, 1000, 4000))


# ------------------------------------------------------------------ ML at 100 m (random vs spatial CV)
def cmd_ml():
    import optuna
    import xgboost as xgb
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.linear_model import LinearRegression
    from sklearn.metrics import mean_squared_error, r2_score, mean_absolute_error
    from sklearn.model_selection import KFold
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    df, feats = load_table()
    B = block_size()
    rows = []
    for target in ["lst_day", "lst_night"]:
        d = df.dropna(subset=[target]).reset_index(drop=True)
        X, y = d[feats], d[target].values
        sfolds, grp = spatial_folds(d.x.values, d.y.values, B, 5, SEED)
        rfolds = list(KFold(5, shuffle=True, random_state=SEED).split(X))

        def objective(trial):
            prm = dict(n_estimators=trial.suggest_int("n_estimators", 300, 1200), max_depth=trial.suggest_int("max_depth", 3, 9),
                       learning_rate=trial.suggest_float("learning_rate", 0.01, 0.15, log=True),
                       subsample=trial.suggest_float("subsample", 0.6, 1.0), colsample_bytree=trial.suggest_float("colsample_bytree", 0.5, 1.0),
                       min_child_weight=trial.suggest_float("min_child_weight", 1, 30, log=True), reg_lambda=trial.suggest_float("reg_lambda", 0.1, 10, log=True))
            e = []
            for tr, te in sfolds[:3]:          # inner spatial CV on 3 folds
                m = xgb.XGBRegressor(**prm, tree_method="hist", device="cuda", random_state=SEED).fit(X.iloc[tr], y[tr])
                e.append(mean_squared_error(y[te], m.predict(X.iloc[te])) ** 0.5)
            return np.mean(e)
        st = optuna.create_study(direction="minimize", sampler=optuna.samplers.TPESampler(seed=SEED))
        st.optimize(objective, n_trials=30)
        best = st.best_params
        json.dump(best, open(DD / f"xgb_params_{target}.json", "w"), indent=2)
        models = {"OLS": lambda: LinearRegression(),
                  "RF": lambda: RandomForestRegressor(400, min_samples_leaf=3, max_features=0.5, n_jobs=8, random_state=SEED),
                  "XGBoost": lambda: xgb.XGBRegressor(**best, tree_method="hist", device="cuda", random_state=SEED),
                  "XGBoost (no 3-D)": lambda: xgb.XGBRegressor(**best, tree_method="hist", device="cuda", random_state=SEED),
                  "XGBoost (+coords)": lambda: xgb.XGBRegressor(**best, tree_method="hist", device="cuda", random_state=SEED)}
        for name, mk in models.items():
            cols = [f for f in feats if f not in PROPOSAL_3D + ["bldg_frac", "shadow_frac", "irr_morning"]] if "no 3-D" in name else feats + (["x", "y"] if "coords" in name else [])
            for cvname, folds in [("random 5-fold", rfolds), ("spatial block 5-fold", sfolds)]:
                oof = np.full(len(y), np.nan)
                for tr, te in folds:
                    m = mk().fit(d[cols].iloc[tr], y[tr])
                    oof[te] = m.predict(d[cols].iloc[te])
                rows.append(dict(target=target, model=name, cv=cvname, r2=r2_score(y, oof), rmse=mean_squared_error(y, oof) ** 0.5,
                                 mae=mean_absolute_error(y, oof), n=len(y), block_m=B if "spatial" in cvname else np.nan))
                print(target, name, cvname, round(rows[-1]["r2"], 3), round(rows[-1]["rmse"], 3), flush=True)
        final = xgb.XGBRegressor(**best, tree_method="hist", device="cuda", random_state=SEED).fit(X, y)
        final.save_model(DD / f"xgb_{target}.json")
        joblib.dump(dict(features=feats, params=best), DD / f"xgb_{target}_meta.joblib")
        # residual spatial autocorrelation of the spatial-CV OLS / XGB predictions is computed in cmd_gwr()
        # Area of applicability for later counterfactuals
        imp = final.feature_importances_
        di, thr = aoa_index(X.values, X.values, imp / imp.sum(), grp)
        np.save(DD / f"aoa_train_{target}.npy", np.array([thr]))
    pd.DataFrame(rows).to_csv(TAB / "drivers_model_comparison_100m.csv", index=False)


# ------------------------------------------------------------------ OLS / GWR / MGWR on 500 m grid and wards
def cmd_gwr():
    import statsmodels.api as sm
    import xgboost as xgb
    from libpysal.weights import KNN, Queen
    from esda.moran import Moran
    from mgwr.gwr import GWR, MGWR
    from mgwr.sel_bw import Sel_BW
    from sklearn.metrics import r2_score, mean_squared_error
    df, feats = load_table()
    # lake effect enters as log distance to water: water_frac_500m is exactly 0 in ~72 % of units, which makes local
    # GWR designs singular
    df["log_dist_water"] = np.log1p(df["dist_water_m"])
    base = ["ndvi", "imperv", "albedo", "bldg_h_mean", "bldg_vol", "svf", "canopy_cover_300m", "log_dist_water", "elev"]
    base = [f for f in base if f in feats or f == "log_dist_water"]
    out, coefs = [], {}
    wards = gpd.read_file(aoi, layer="wards369")
    for target in ["lst_day", "lst_night"]:
        for unit in ["grid1km", "wards"]:   # MGWR cost ~ n^2 per backfitting iteration: 1 km units (~800) keep it tractable
            if unit == "grid1km":
                df["u"] = (df.row // 10) * 1000 + (df.col // 10) + 1
            else:
                df["u"] = df.wid
            d = df[df.u > 0].groupby("u")[base + [target, "x", "y"]].mean().dropna().reset_index()
            cols = vif_prune(d, base, 7.0)
            # predictors that are exactly constant over large areas (e.g. zero building height / water outside the core)
            # make local GWR designs singular -> drop those with a modal-value share > 25 %
            cols = [c for c in cols if d[c].round(6).value_counts(normalize=True).iloc[0] <= 0.25]
            Xs = ((d[cols] - d[cols].mean()) / d[cols].std()).values
            ys = ((d[target] - d[target].mean()) / d[target].std()).values.reshape(-1, 1)
            coords = d[["x", "y"]].values
            ols = sm.OLS(ys, sm.add_constant(Xs)).fit()
            w = KNN.from_array(coords, k=8); w.transform = "r"
            mi = lambda r: Moran(r.ravel(), w, permutations=199)
            bmin = max(60, 8 * (len(cols) + 1))   # local designs need many more neighbours than parameters (else singular)
            with mp.Pool(4) as pool:
                bw = Sel_BW(coords, ys, Xs).search(bw_min=bmin, pool=pool)
                gwr = GWR(coords, ys, Xs, bw).fit(pool=pool)
                sel = Sel_BW(coords, ys, Xs, multi=True)
                sel.search(multi_bw_min=[bmin], tol_multi=1e-4, max_iter_multi=100, pool=pool)
                mg = MGWR(coords, ys, Xs, sel).fit(pool=pool)
            bwci = mg.get_bws_intervals(sel)
            # XGBoost at the same unit (spatial CV) for a like-for-like comparison
            sf, _ = spatial_folds(d.x.values, d.y.values, block_size() * (2 if unit == "grid1km" else 3), 5, SEED)
            oof = np.zeros(len(d))
            for tr, te in sf:
                m = xgb.XGBRegressor(n_estimators=400, max_depth=4, learning_rate=0.05, subsample=0.8, random_state=SEED).fit(Xs[tr], ys[tr].ravel())
                oof[te] = m.predict(Xs[te])
            for name, res, r2, aicc in [("OLS", ols.resid, ols.rsquared, getattr(ols, "aic", np.nan)),
                                        ("GWR", gwr.resid_response, gwr.R2, gwr.aicc), ("MGWR", mg.resid_response, mg.R2, mg.aicc),
                                        ("XGBoost (spatial CV)", ys.ravel() - oof, r2_score(ys, oof), np.nan)]:
                m_ = mi(np.asarray(res))
                out.append(dict(target=target, unit=unit, model=name, n=len(d), r2=r2, aicc=aicc,
                                rmse_std=float(np.sqrt(np.mean(np.asarray(res) ** 2))),
                                resid_moran_I=m_.I, resid_moran_p=m_.p_sim, gwr_bandwidth=bw if name == "GWR" else np.nan))
            bwt = pd.DataFrame(dict(variable=["intercept"] + cols, mgwr_bandwidth=np.asarray(sel.bw[0]).ravel(), ci_low=[c[0] for c in bwci], ci_high=[c[1] for c in bwci]))
            bwt.to_csv(TAB / f"mgwr_bandwidths_{target}_{unit}.csv", index=False)
            tv = mg.filter_tvals()
            cdf = pd.DataFrame(mg.params, columns=["b_intercept"] + [f"b_{c}" for c in cols])
            for j, c in enumerate(["intercept"] + cols):
                cdf[f"sig_{c}"] = tv[:, j] != 0
            cdf["local_r2_gwr"] = np.asarray(gwr.localR2).ravel()   # mgwr has no local R2 for multiple bandwidths
            cdf["u"], cdf["x"], cdf["y"] = d.u.values, d.x.values, d.y.values
            cdf.to_parquet(DD / f"mgwr_{target}_{unit}.parquet")
            gdf = gpd.GeoDataFrame(cdf, geometry=gpd.points_from_xy(cdf.x, cdf.y), crs=c100.crs)
            if unit == "wards":
                gdf = wards[["wid", "ward_name", "geometry"]].merge(cdf.drop(columns=["x", "y"]), left_on="wid", right_on="u")
            else:
                from shapely.geometry import box
                gdf["geometry"] = [box(x - 500, y - 500, x + 500, y + 500) for x, y in zip(cdf.x, cdf.y)]   # approx. 1 km cell
            gdf.to_file(DD / "mgwr_coefficients.gpkg", layer=f"{target}_{unit}", driver="GPKG")
            print(target, unit, "OLS R2", round(ols.rsquared, 3), "GWR R2", round(gwr.R2, 3), "MGWR R2", round(mg.R2, 3),
                  "bws", np.round(np.asarray(sel.bw[0]).ravel(), 0), flush=True)
    pd.DataFrame(out).to_csv(TAB / "drivers_ols_gwr_mgwr.csv", index=False)


# ------------------------------------------------------------------ SHAP, thresholds, maps, triangulation
def cmd_shap():
    import shap
    import xgboost as xgb
    df, feats = load_table()
    summ, thr_rows, grp_rows = [], [], []
    for target in ["lst_day", "lst_night"]:
        d = df.dropna(subset=[target]).reset_index(drop=True)
        m = xgb.XGBRegressor(); m.load_model(DD / f"xgb_{target}.json")
        X = d[feats]
        ex = shap.TreeExplainer(m)
        sv = ex(X)
        V = sv.values
        np.save(DD / f"shap_{target}.npy", V.astype("float32"))
        imp = pd.DataFrame(dict(feature=feats, label=[NICE.get(f, f) for f in feats], mean_abs_shap=np.abs(V).mean(0)))
        imp["target"] = target
        summ.append(imp.sort_values("mean_abs_shap", ascending=False))
        for gname, cols in GROUPS.items():
            idx = [feats.index(c) for c in cols if c in feats]
            if idx:
                grp_rows.append(dict(target=target, group=gname, mean_abs_grouped_shap=np.abs(V[:, idx].sum(1)).mean()))
        # interaction values on a sample
        sub = X.sample(min(2000, len(X)), random_state=SEED)
        iv = ex.shap_interaction_values(sub)
        inter = np.abs(iv).mean(0)
        np.fill_diagonal(inter, 0)
        I = pd.DataFrame(inter, index=feats, columns=feats)
        I.to_csv(TAB / f"shap_interactions_{target}.csv")
        # thresholds on SHAP dependence + ALE
        for f in ["canopy_cover", "canopy_cover_300m", "imperv", "bldg_h_mean", "svf", "ndvi", "albedo", "bldg_vol", "water_frac_500m"]:
            if f not in feats:
                continue
            x, y = X[f].values, V[:, feats.index(f)]
            rs = np.random.default_rng(SEED).choice(len(x), min(6000, len(x)), replace=False)
            bp = breakpoint(x[rs], y[rs], n_boot=60)
            z, ale = ale_1d(m, X.sample(min(8000, len(X)), random_state=SEED), f)
            pd.DataFrame(dict(x=z, ale=ale)).to_csv(DD / f"ale_{target}_{f}.csv", index=False)
            thr_rows.append(dict(target=target, feature=NICE.get(f, f), **bp,
                                 total_effect_range_k=float(np.percentile(y, 95) - np.percentile(y, 5))))
        # maps: SHAP per key feature + dominant (largest positive) driver
        H, W = c100.shape
        for f in ["imperv", "canopy_cover_300m", "albedo", "bldg_vol", "svf", "ndvi", "water_frac_500m", "elev"]:
            if f in feats:
                a = np.full((H, W), np.nan, "float32"); a[d.row, d.col] = V[:, feats.index(f)]
                write(DD / f"shapmap_{target}_{f}.tif", a, c100)
        groups = list(GROUPS)
        GV = np.stack([V[:, [feats.index(c) for c in GROUPS[gname] if c in feats]].sum(1) if any(c in feats for c in GROUPS[gname]) else np.zeros(len(d)) for gname in groups], 1)
        dom = np.full((H, W), 0, "uint8"); dom[d.row, d.col] = (np.argmax(GV, 1) + 1).astype("uint8")
        write(DD / f"dominant_driver_{target}.tif", dom, c100, nodata=0, dtype="uint8", tags={"classes": json.dumps(groups)})
    pd.concat(summ).to_csv(TAB / "shap_global_importance.csv", index=False)
    pd.DataFrame(grp_rows).to_csv(TAB / "shap_grouped_importance.csv", index=False)
    pd.DataFrame(thr_rows).to_csv(TAB / "shap_thresholds.csv", index=False)
    print(pd.DataFrame(thr_rows).round(3).to_string(), flush=True)
    triangulate(df, feats)


def triangulate(df, feats):
    """SHAP vs MGWR: Spearman correlation between the 1 km mean SHAP of a variable and MGWR's local partial
    effect (beta_j(u) * standardised x_j) for the same 1 km cells."""
    from scipy.stats import spearmanr
    rows = []
    for target in ["lst_day", "lst_night"]:
        p = DD / f"mgwr_{target}_grid1km.parquet"
        if not p.exists():
            continue
        mg = pd.read_parquet(p)
        d = df.dropna(subset=[target]).reset_index(drop=True)
        V = np.load(DD / f"shap_{target}.npy")
        d["u"] = (d.row // 10) * 1000 + (d.col // 10) + 1
        for c in [c[2:] for c in mg.columns if c.startswith("b_") and c != "b_intercept"]:
            if c not in feats:
                continue
            d["shap"] = V[:, feats.index(c)]
            agg = d.groupby("u").agg(shap=("shap", "mean"), x=(c, "mean"))
            z = (agg.x - agg.x.mean()) / agg.x.std()
            j = mg.set_index("u").reindex(agg.index)
            eff = j[f"b_{c}"] * z
            ok = eff.notna()
            r, pv = spearmanr(agg.shap[ok], eff[ok])
            rows.append(dict(target=target, variable=NICE.get(c, c), spearman_r=r, p=pv, n=int(ok.sum())))
    pd.DataFrame(rows).to_csv(TAB / "shap_vs_mgwr_triangulation.csv", index=False)
    print(pd.DataFrame(rows).round(3).to_string())


def cmd_geoshapley():
    """GeoShapley (Li 2024) on a sample: separates intrinsic location effect from feature effects."""
    import xgboost as xgb
    from geoshapley import GeoShapleyExplainer
    df, feats = load_table()
    df["log_dist_water"] = np.log1p(df["dist_water_m"])
    cols = [f for f in ["imperv", "ndvi", "albedo", "bldg_vol", "svf", "canopy_cover_300m", "log_dist_water", "elev"] if f in df]
    rows = []
    for target in ["lst_day", "lst_night"]:
        d = df.dropna(subset=[target] + cols).sample(1200, random_state=SEED).reset_index(drop=True)
        X = d[cols + ["x", "y"]]                       # GeoShapley expects the two coordinates as the last columns
        m = xgb.XGBRegressor(n_estimators=500, max_depth=5, learning_rate=0.05, subsample=0.8, random_state=SEED).fit(X, d[target])
        gs = GeoShapleyExplainer(m.predict, X.sample(60, random_state=SEED))
        r = gs.explain(X.iloc[:400], n_jobs=2)
        prim = np.asarray(r.primary); geo = np.asarray(r.geo).ravel(); inter = np.asarray(r.geo_intera)
        for j, c in enumerate(cols):
            rows.append(dict(target=target, feature=NICE.get(c, c), mean_abs_primary=float(np.abs(prim[:, j]).mean()),
                             mean_abs_geo_interaction=float(np.abs(inter[:, j]).mean())))
        rows.append(dict(target=target, feature="GEO (intrinsic location)", mean_abs_primary=float(np.abs(geo).mean()),
                         mean_abs_geo_interaction=np.nan))
        print(target, "done", flush=True)
    out = pd.DataFrame(rows)
    out.to_csv(TAB / "geoshapley.csv", index=False)
    print(out.round(3).to_string())

if __name__ == "__main__":
    w = sys.argv[1] if len(sys.argv) > 1 else "all"
    if w in ("table", "all"):
        build_table()
    if w in ("ml", "all"):
        cmd_ml()
    if w in ("gwr", "all"):
        cmd_gwr()
    if w in ("shap", "all"):
        cmd_shap()
    if w in ("geoshapley", "all"):
        try:
            cmd_geoshapley()
        except Exception as e:
            print("geoshapley skipped:", repr(e)[:200])
