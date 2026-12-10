"""Publication figures for the report, the IGARSS paper and the slides -> reports/figures/*.png (300 dpi).
Each figure is skipped gracefully if its inputs are not yet available."""
import json
import traceback
import warnings

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio

from thermos.config import D, G, REPO
from thermos.rio import read, read_stack
from thermos.viz.maps import show_raster, north_arrow, scale_bar, clean, categorical_legend, cat_image, extent
from thermos.classify.lulc import NAMES as LN, COLORS as LC
from thermos.classify.lcz import LCZ_LABELS, LCZ_COLORS

warnings.simplefilter("ignore")
FIG = REPO / "reports" / "figures"
FIG.mkdir(parents=True, exist_ok=True)
TAB = REPO / "reports" / "tables"
P = D("processed", "x").parent
aoi = D("processed", "aoi.gpkg")
wards = gpd.read_file(aoi, layer="wards369")
city = gpd.read_file(aoi, layer="city")
ring = gpd.read_file(aoi, layer="rural_ring")
c10, c100 = G("city10"), G("city100")
FIGS = {}


def fig(name):
    def deco(f):
        FIGS[name] = f
        return f
    return deco


def save(f, name):
    f.savefig(FIG / f"{name}.png", bbox_inches="tight")
    plt.close(f)
    print("figure", name, flush=True)


@fig("fig01_study_area")
def f01():
    dem = read(P / "static" / "dem_region100.tif")
    r100 = G("region100")
    f, ax = plt.subplots(figsize=(6.5, 6))
    from matplotlib.colors import LightSource
    hs = LightSource(315, 45).hillshade(np.nan_to_num(dem, nan=np.nanmean(dem)), vert_exag=4, dx=100, dy=100)
    ax.imshow(hs, extent=extent(r100), cmap="gray", alpha=0.6)
    im = ax.imshow(dem, extent=extent(r100), cmap="terrain", alpha=0.45, vmin=780, vmax=980)
    ring.plot(ax=ax, facecolor="#9ecae1", alpha=0.25, edgecolor="#3182bd", lw=0.5)
    corp = wards.dissolve("Corporation")
    cols = dict(zip(sorted(corp.index), ["#e41a1c", "#377eb8", "#4daf4a", "#984ea3", "#ff7f00"]))
    wards.boundary.plot(ax=ax, color="#333", lw=0.15)
    for k, g in corp.iterrows():
        gpd.GeoSeries([g.geometry]).boundary.plot(ax=ax, color=cols[k], lw=1.2)
        c = g.geometry.representative_point()
        ax.text(c.x, c.y, k, fontsize=7, fontweight="bold", ha="center", color=cols[k])
    cb = plt.colorbar(im, ax=ax, fraction=0.035, pad=0.01); cb.set_label("Elevation (m, Copernicus GLO-30)")
    ax.set_title("Greater Bengaluru Authority: 369 wards, 5 corporations, 2–12 km rural reference ring")
    clean(ax); north_arrow(ax); scale_bar(ax, 10)
    save(f, "fig01_study_area")


@fig("fig02_modis_suhi")
def f02():
    obs = pd.read_csv(P / "modis" / "suhii_obs.csv", parse_dates=["time"])
    f, axs = plt.subplots(1, 2, figsize=(10, 3.6), gridspec_kw=dict(width_ratios=[1.1, 1.5]))
    order = ["premonsoon", "monsoon", "postmonsoon", "winter"]
    s = obs[obs.year >= 2019].groupby(["season", "platform", "daynight"]).suhii.agg(["mean", "std"]).reset_index()
    x = np.arange(4); wdt = 0.2
    for i, (p, dn, col) in enumerate([("terra", "day", "#fdae61"), ("aqua", "day", "#d7191c"), ("terra", "night", "#abd9e9"), ("aqua", "night", "#2c7bb6")]):
        d = s[(s.platform == p) & (s.daynight == dn)].set_index("season").reindex(order)
        axs[0].bar(x + (i - 1.5) * wdt, d["mean"], wdt, yerr=d["std"], color=col, label=f"{p.title()} {dn} ({'10:30' if p=='terra' and dn=='day' else '13:30' if p=='aqua' and dn=='day' else '22:30' if p=='terra' else '01:30'})", capsize=1.5, error_kw=dict(lw=0.5))
    axs[0].axhline(0, color="k", lw=0.6); axs[0].set_xticks(x); axs[0].set_xticklabels(["Pre-monsoon", "Monsoon", "Post-monsoon", "Winter"])
    axs[0].set_ylabel("SUHII = LST urban − rural (K)"); axs[0].legend(fontsize=6, ncol=2); axs[0].set_title("(a) Day–night flip (MODIS 2019–2025)")
    y = obs[(obs.season == "premonsoon")].groupby(["year", "platform", "daynight"]).suhii.mean().reset_index()
    for (p, dn), d in y.groupby(["platform", "daynight"]):
        axs[1].plot(d.year, d.suhii, "o-", ms=2.5, lw=1, label=f"{p} {dn}")
        if len(d) > 5:
            import pymannkendall as mk
            r = mk.original_test(d.suhii.values)
            axs[1].plot(d.year, r.intercept + r.slope * (d.year - d.year.min()), "--", lw=0.7, color=axs[1].lines[-1].get_color())
    axs[1].axhline(0, color="k", lw=0.6); axs[1].set_ylabel("Pre-monsoon SUHII (K)"); axs[1].legend(fontsize=6, ncol=2)
    axs[1].set_title("(b) 2003–2025 trends (dashed: Sen's slope)")
    save(f, "fig02_modis_suhi")


@fig("fig03_scales")
def f03():
    """Same neighbourhood at MODIS 1 km, Landsat 100 m and ThermOS 10 m (problem-statement figure)."""
    r1000, r100 = G("region1000"), G("region100")
    clim = read(P / "modis" / "clim_premonsoon_terra_day_region1000.tif", 1)
    l100 = read(P / "lst" / "comp_pm_2023_2025_lst_sc_region100.tif", 1)
    l10 = read(P / "lst10" / "lst10_day_resnet.tif", 1)
    cx, cy, half = 777500, 1435000, 4000     # central Bengaluru window (8 x 8 km)
    win = [cx - half, cx + half, cy - half, cy + half]
    f, axs = plt.subplots(1, 3, figsize=(11, 3.8))
    vals = l10[np.isfinite(l10)]
    vmin, vmax = np.percentile(vals, 2), np.percentile(vals, 98)
    for ax, (a, g, t) in zip(axs, [(clim, r1000, "MODIS 1 km"), (l100, r100, "Landsat 100 m"), (l10, c10, "ThermOS AI 10 m")]):
        a = a - np.nanmedian(a) + np.nanmedian(vals)
        ax.imshow(a, extent=extent(g), cmap="inferno", vmin=vmin, vmax=vmax, interpolation="nearest")
        ax.set_xlim(win[0], win[1]); ax.set_ylim(win[2], win[3]); ax.set_title(t); clean(ax)
    scale_bar(axs[2], 2); north_arrow(axs[2])
    f.suptitle("Same 8 × 8 km of central Bengaluru, pre-monsoon daytime LST (level-matched)", y=1.02)
    save(f, "fig03_scales")


@fig("fig04_lst10_day_night")
def f04():
    d = read(P / "lst10" / "lst10_day_resnet.tif", 1)
    n = read(P / "lst10" / "lst10_night_premonsoon_resnet.tif", 1)
    f, axs = plt.subplots(1, 2, figsize=(11, 5))
    for ax, a, t in [(axs[0], d, "Day (~10:40 IST), pre-monsoon 2023–2025"), (axs[1], n, "Night (21:00–03:00 IST), pre-monsoon")]:
        v = a[np.isfinite(a)]
        show_raster(ax, a, c10, "inferno", np.percentile(v, 2), np.percentile(v, 98), t, "LST (°C)", boundary=city)
    north_arrow(axs[1]); scale_bar(axs[1], 10)
    save(f, "fig04_lst10_day_night")


@fig("fig05_sr_benchmark")
def f05():
    f, axs = plt.subplots(1, 2, figsize=(10, 3.4))
    for ax, dom in zip(axs, ["day", "night"]):
        p = TAB / f"sr_{dom}_benchmark.csv"
        if not p.exists():
            continue
        b = pd.read_csv(p)
        b = b[b.holdout == "spatial"].sort_values("rmse")
        ax.barh(b.method, b.rmse, xerr=b.rmse_ci95, color=["#d7301f" if m.startswith(dom) else "#999" for m in b.method])
        ax.set_xlabel("RMSE (°C), spatial hold-out blocks"); ax.set_title(f"({'a' if dom=='day' else 'b'}) {dom.title()} SR benchmark")
        for i, (r, s) in enumerate(zip(b.rmse, b.ssim)):
            ax.text(r + 0.02, i, f"SSIM {s:.2f}", va="center", fontsize=6)
    save(f, "fig05_sr_benchmark")


@fig("fig06_sr_examples")
def f06():
    p = P / "sr" / "eval_example_day_0.npz"
    z = np.load(p)
    keys = [k for k in ["truth", "bicubic", "tsharp", "rf", "atprk", "day_resnet", "day_swinir"] if k in z]
    m = z["mask"]
    rr, cc = np.nonzero(m)
    r0, c0 = rr.min(), cc.min()
    win = (slice(r0, r0 + 80), slice(c0, c0 + 80))
    vals = z["truth"][win][np.isfinite(z["truth"][win])]
    f, axs = plt.subplots(1, len(keys), figsize=(2.1 * len(keys), 2.4))
    for ax, k in zip(axs, keys):
        ax.imshow(z[k][win], cmap="inferno", vmin=np.percentile(vals, 2), vmax=np.percentile(vals, 98))
        ax.set_title({"truth": "Landsat 100 m (truth)", "day_resnet": "Guided ResNet", "day_swinir": "Guided SwinIR"}.get(k, k.upper() if len(k) < 7 else k))
        clean(ax, crs_note=False)
    f.suptitle("Reduced-resolution test (1 km → 100 m) on a hold-out block — 8 × 8 km", y=1.05)
    save(f, "fig06_sr_examples")


@fig("fig07_lst_by_lcz")
def f07():
    t = pd.read_csv(TAB / "lst_by_lcz.csv")
    f, axs = plt.subplots(1, 2, figsize=(10, 3.6), sharey=False)
    for ax, dn in zip(axs, ["day", "night"]):
        d = t[t.daynight == dn].copy()
        d["code"] = d.lcz.map({l: i for i, l in enumerate(LCZ_LABELS)})
        d = d.sort_values("code")
        ax.bar(range(len(d)), d.delta_vs_lczD_k, yerr=d.lst_sd, color=[LCZ_COLORS[c] for c in d.code], edgecolor="#333", lw=0.3, capsize=1.5, error_kw=dict(lw=0.4))
        ax.set_xticks(range(len(d))); ax.set_xticklabels([l.split(" ")[0] for l in d.lcz], fontsize=7)
        ax.axhline(0, color="k", lw=0.6); ax.set_ylabel("ΔLST vs LCZ D (K)"); ax.set_title(f"{dn.title()}: LST by Local Climate Zone")
    save(f, "fig07_lst_by_lcz")


@fig("fig08_hotspots")
def f08():
    g = gpd.read_file(P / "stats" / "units.gpkg", layer="wards")
    pal = {"HH": "#d7191c", "LL": "#2c7bb6", "HL": "#fdae61", "LH": "#abd9e9", "ns": "#f0f0f0"}
    f, axs = plt.subplots(1, 3, figsize=(12, 4.4))
    for ax, col, t in [(axs[0], "lst_day_lisa", "LISA — day LST"), (axs[1], "lst_night_lisa", "LISA — night LST")]:
        if col in g:
            g.plot(ax=ax, color=g[col].map(pal), edgecolor="#777", lw=0.1); ax.set_title(t); clean(ax)
    categorical_legend(axs[1], list(pal.values()), ["High-High", "Low-Low", "High-Low", "Low-High", "n.s."], loc="lower left")
    if "lst_night_gi_bin" in g:
        gp = {"hot": "#d7191c", "cold": "#2c7bb6", "ns": "#f0f0f0"}
        g.plot(ax=axs[2], color=g.lst_night_gi_bin.map(gp), edgecolor="#777", lw=0.1); axs[2].set_title("Getis-Ord Gi* — night LST (FDR 5 %)"); clean(axs[2])
        categorical_legend(axs[2], list(gp.values()), ["Hot spot", "Cold spot", "n.s."], loc="lower left")
    north_arrow(axs[2]); scale_bar(axs[2], 10)
    save(f, "fig08_hotspots")


@fig("fig09_shap")
def f09():
    s = pd.read_csv(TAB / "shap_global_importance.csv")
    f, axs = plt.subplots(1, 2, figsize=(11, 4.2), gridspec_kw=dict(wspace=0.75))   # room for the night labels
    for ax, t in zip(axs, ["lst_day", "lst_night"]):
        d = s[s.target == t].sort_values("mean_abs_shap").tail(12)
        ax.barh(d.label, d.mean_abs_shap, color="#d7301f" if t == "lst_day" else "#2c7bb6")
        ax.set_xlabel("mean |SHAP| (K)"); ax.set_title(f"{'Day' if t=='lst_day' else 'Night'} LST drivers (XGBoost + TreeSHAP)")
    save(f, "fig09_shap")


@fig("fig10_thresholds")
def f10():
    import xgboost as xgb
    df = pd.read_parquet(P / "drivers" / "table_city100.parquet")
    feats = json.load(open(P / "drivers" / "features.json"))
    th = pd.read_csv(TAB / "shap_thresholds.csv")
    sel = [("lst_day", "canopy_cover_300m", "Canopy cover (300 m)"), ("lst_day", "imperv", "Imperviousness"),
           ("lst_night", "bldg_vol", "Building volume density"), ("lst_day", "albedo", "Albedo")]
    f, axs = plt.subplots(1, 4, figsize=(13, 3.2))
    for ax, (t, feat, lab) in zip(axs, sel):
        if feat not in feats:
            continue
        V = np.load(P / "drivers" / f"shap_{t}.npy")
        d = df.dropna(subset=[t])
        x, y = d[feat].values, V[:, feats.index(feat)]
        i = np.random.default_rng(0).choice(len(x), min(5000, len(x)), replace=False)
        ax.scatter(x[i], y[i], s=1.5, alpha=0.3, color="#555")
        r = th[(th.target == t) & (th.feature == lab)]
        if len(r) and np.isfinite(r.breakpoint.iloc[0]):
            bp = r.breakpoint.iloc[0]
            ax.axvline(bp, color="#d7301f", lw=1)
            if np.isfinite(r.ci_low.iloc[0]):
                ax.axvspan(r.ci_low.iloc[0], r.ci_high.iloc[0], color="#d7301f", alpha=0.15)
            ax.text(bp, ax.get_ylim()[1] * 0.85, f" break {bp:.2f}", color="#d7301f", fontsize=7)
        ax.axhline(0, color="k", lw=0.5); ax.set_xlabel(lab); ax.set_ylabel("SHAP (K)"); ax.set_title(f"{'Day' if t=='lst_day' else 'Night'}")
    save(f, "fig10_thresholds")


@fig("fig11_mgwr")
def f11():
    import fiona
    layers = fiona.listlayers(P / "drivers" / "mgwr_coefficients.gpkg")
    lay = "lst_day_grid500" if "lst_day_grid500" in layers else layers[0]
    g = gpd.read_file(P / "drivers" / "mgwr_coefficients.gpkg", layer=lay)
    vars_ = [c[2:] for c in g.columns if c.startswith("b_") and c != "b_intercept"][:4]
    f, axs = plt.subplots(1, len(vars_), figsize=(3.2 * len(vars_), 3.4))
    for ax, v in zip(np.atleast_1d(axs), vars_):
        col = g[f"b_{v}"].where(g[f"sig_{v}"])
        m = np.nanmax(np.abs(col)) or 1
        g.assign(c=col).plot(ax=ax, column="c", cmap="RdBu_r", vmin=-m, vmax=m, missing_kwds=dict(color="#e0e0e0"), legend=True,
                             legend_kwds=dict(shrink=0.6))
        ax.set_title(f"MGWR β: {v}"); clean(ax)
    save(f, "fig11_mgwr")


@fig("fig12_hvi")
def f12():
    W = gpd.read_file(P / "hvi" / "hvi_wards.gpkg")
    f, axs = plt.subplots(1, 2, figsize=(11, 4.8), gridspec_kw=dict(width_ratios=[1.2, 1]))
    W.plot(ax=axs[0], column="hvi", cmap="YlOrRd", scheme="Quantiles", k=5, legend=True, edgecolor="#555", lw=0.1,
           legend_kwds=dict(loc="lower left", fontsize=6, title="HVI quintile"))
    for _, r in W.sort_values("hvi", ascending=False).head(8).iterrows():
        c = r.geometry.representative_point(); axs[0].text(c.x, c.y, str(r.ward_name)[:14], fontsize=5)
    axs[0].set_title("Ward heat-vulnerability index (AHP)"); clean(axs[0]); north_arrow(axs[0]); scale_bar(axs[0], 10)
    t = W.sort_values("rank_median").head(25)
    axs[1].errorbar(t.rank_median, range(len(t)), xerr=[t.rank_median - t.rank_p05, t.rank_p95 - t.rank_median], fmt="o", ms=3, color="#bd0026", lw=0.8)
    axs[1].set_yticks(range(len(t))); axs[1].set_yticklabels(t.ward_name.astype(str), fontsize=6); axs[1].invert_yaxis()
    axs[1].set_xlabel("Rank (median, 5–95 % over 1000 weightings)"); axs[1].set_title("Rank uncertainty — top 25")
    save(f, "fig12_hvi")


@fig("fig13_optimisation")
def f13():
    sc = pd.read_csv(TAB / "plan_strategy_comparison.csv")
    bc = pd.read_csv(TAB / "plan_budget_curve.csv")
    f, axs = plt.subplots(1, 3, figsize=(13, 3.6))
    s = sc.sort_values("benefit")
    axs[0].barh(s.plan, s.benefit / s.benefit.max(), color=["#d7301f" if "ILP" in p or "NSGA" in p else "#999" for p in s.plan])
    axs[0].set_xlabel("Vulnerability-weighted cooling (relative)"); axs[0].set_title("(a) Same budget, different strategies")
    b = bc[bc.get("scenario").isna()] if "scenario" in bc else bc.drop_duplicates("budget_crore", keep="first")   # later rows = cost sensitivity
    axs[1].plot(b.budget_crore, b.benefit, "o-", color="#2c7bb6"); axs[1].set_xlabel("Budget (₹ crore)"); axs[1].set_ylabel("Benefit")
    axs[1].set_title("(b) Diminishing returns")
    pf = TAB / "plan_nsga2_pareto.csv"
    if pf.exists():
        p = pd.read_csv(pf)
        axs[2].scatter(p.vw_cooling_day, p.vw_cooling_night, c=p.cost_cr, cmap="viridis", s=12)
        axs[2].ticklabel_format(style="sci", scilimits=(0, 0), useOffset=False); axs[2].tick_params(axis="x", labelrotation=30)
        axs[2].set_xlabel("Day cooling (vuln.-weighted)"); axs[2].set_ylabel("Night cooling (vuln.-weighted)"); axs[2].set_title("(c) NSGA-II Pareto front")
    save(f, "fig13_optimisation")


@fig("fig14_plan_map")
def f14():
    dn = read(P / "optim" / "plan_dT_night_100m.tif")
    pl = gpd.read_file(P / "optim" / "plan_main.gpkg")
    f, ax = plt.subplots(figsize=(6.5, 6))
    show_raster(ax, np.where(dn < -0.005, dn, np.nan), c100, "Blues_r", -0.6, 0, "Optimised ₹50 crore plan: predicted night ΔLST", "ΔLST (K)", boundary=city)
    cols = {"trees": "#1a9850", "cool_roofs": "#4575b4", "lakes": "#00bcd4"}
    for t, g in pl.groupby("type"):
        g.plot(ax=ax, markersize=1.5, color=cols.get(t, "k"), label=t.replace("_", " "))
    ax.legend(fontsize=6, loc="lower right"); north_arrow(ax); scale_bar(ax, 10)
    save(f, "fig14_plan_map")


@fig("fig15_natural_experiment")
def f15():
    z = np.load(P / "optim" / "natural_experiment_points.npz")
    r = json.load(open(TAB / "natural_experiment.json"))
    f, ax = plt.subplots(figsize=(4.2, 4))
    ch = z["changed"]
    ax.scatter(z["pred"][~ch], z["obs"][~ch], s=1, alpha=0.15, color="#999", label="unchanged cells")
    ax.scatter(z["pred"][ch], z["obs"][ch], s=3, alpha=0.6, color="#d7301f", label="land changed 2016/17→2023/25")
    lim = np.nanpercentile(np.abs(np.r_[z["pred"], z["obs"]]), 99)
    ax.plot([-lim, lim], [-lim, lim], "k--", lw=0.6); ax.set_xlim(-lim, lim); ax.set_ylim(-lim, lim)
    c = r["changed cells"]
    ax.set_xlabel("Model-predicted ΔLST (K)"); ax.set_ylabel("Observed ΔLST (K)")
    ax.set_title(f"Natural experiment: r = {c['pearson_r']:.2f}, sign agreement {c['sign_agreement']:.0%}")
    ax.legend(fontsize=6)
    save(f, "fig15_natural_experiment")


@fig("fig16_lulc_lcz")
def f16():
    lu = read(P / "lulc" / "lulc_best_city10.tif")
    lz = read(P / "lcz" / "lcz_cnn_city100.tif")
    f, axs = plt.subplots(1, 2, figsize=(12, 5.5))
    axs[0].imshow(cat_image(lu, LC), extent=extent(c10), interpolation="nearest"); axs[0].set_title("LULC 10 m (2024 pre-monsoon)")
    city.boundary.plot(ax=axs[0], color="k", lw=0.4); categorical_legend(axs[0], LC, LN, loc="lower left"); clean(axs[0])
    axs[1].imshow(cat_image(lz, LCZ_COLORS), extent=extent(c100), interpolation="nearest"); axs[1].set_title("Local Climate Zones 100 m (CNN)")
    city.boundary.plot(ax=axs[1], color="k", lw=0.4)
    present = sorted(set(np.unique(lz)) - {0})
    categorical_legend(axs[1], [LCZ_COLORS[i - 1] for i in present], [LCZ_LABELS[i - 1] for i in present], loc="lower left", fontsize=5)
    clean(axs[1]); north_arrow(axs[1]); scale_bar(axs[1], 10)
    save(f, "fig16_lulc_lcz")


@fig("fig17_3d_form")
def f17():
    s, n = read_stack(P / "features" / "static_city10.tif")
    f, axs = plt.subplots(1, 3, figsize=(14, 4.6))
    for ax, k, cm, lab, vmax in [(axs[0], "bldg_h_mean", "magma", "Mean building height (m)", 20), (axs[1], "svf", "cividis", "Sky view factor", 1),
                                 (axs[2], "canopy_cover", "Greens", "Tree canopy cover", 1)]:
        a = s[n.index(k)]
        show_raster(ax, a, c10, cm, 0 if k != "svf" else 0.4, vmax, lab, "", boundary=city)
    north_arrow(axs[2]); scale_bar(axs[2], 10)
    save(f, "fig17_3d_form")


if __name__ == "__main__":
    import sys
    only = sys.argv[1:]
    for name, f in FIGS.items():
        if only and name not in only:
            continue
        try:
            f()
        except Exception as e:
            print("skip", name, "->", repr(e)[:150])
