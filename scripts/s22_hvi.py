"""P10 / O4 / RQ4a: ward-level heat-vulnerability index (369 GBA wards).

Population: WorldPop R2025A 2025 (100 m) redistributed within each ward by residential building volume
            (dasymetric, ward totals preserved) ; age shares (under-5, 65+) from WorldPop 2025 1 km age structures.
Indicators (direction):
  exposure    : night LST mean & p90 (+), day LST mean & p90 (+), share of area UTFVI 'worse/worst' (+)
  population  : population density 2025 (+), heat-exposed population (night LST > city p75) (+)
  sensitivity : under-5 share (+), 65+ share (+), Census-2011 SC/ST share (+, socio-economic marginalisation)
  adaptive    : canopy cover (−), share of residents within 300 m walk of a park/lake (−), distance to health care (+)
HVI-core     = proposal definition (day + night exposure + population), weighted overlay
HVI-extended = all indicators; weights = equal | AHP (CR reported) | PCA; raster (100 m) vs vector overlay compared
Uncertainty  : 1000 Dirichlet weight draws -> median rank + 90 % rank interval; Sobol indices (SALib)
Outputs: processed/hvi/hvi_wards.gpkg, hvi_100m.tif, population_dasymetric_10m.tif ; reports/tables/hvi_*.csv
"""
import json
import warnings

import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
from rasterio.features import rasterize
from rasterio.warp import reproject, transform_bounds
from rasterio.windows import from_bounds, Window
from scipy.stats import spearmanr, rankdata

from thermos.config import D, G, REPO, cfg
from thermos.rio import read, read_stack, write, reproject_array, RS

warnings.simplefilter("ignore")
SEED = cfg()["seed"]
TAB = REPO / "reports" / "tables"
HD = D("processed", "hvi", "x").parent
c10, c100 = G("city10"), G("city100")
aoi = D("processed", "aoi.gpkg")
wards = gpd.read_file(aoi, layer="wards369")
city = gpd.read_file(aoi, layer="city")
WP = D("raw", "worldpop", "x").parent


def wp_density_to(path, g):
    """persons per target cell from a WorldPop count raster (geographic) via density + average resampling."""
    with rasterio.open(path) as ds:
        b = transform_bounds(g.crs, ds.crs, *g.bounds, densify_pts=21)
        w = from_bounds(*b, transform=ds.transform).round_offsets().round_lengths()
        w = Window(w.col_off - 2, w.row_off - 2, w.width + 4, w.height + 4)
        a = ds.read(1, window=w, masked=True).filled(0).astype("float64")
        st = rasterio.windows.transform(w, ds.transform)
        lat = st.f + (np.arange(a.shape[0]) + 0.5) * st.e
        R = 6371008.8
        area = (np.deg2rad(st.a) * R * np.cos(np.deg2rad(lat)))[:, None] * (np.deg2rad(-st.e) * R)
        o = np.zeros(g.shape, "float32")
        reproject((a / area).astype("float32"), o, src_transform=st, src_crs=ds.crs, dst_transform=g.transform,
                  dst_crs=g.crs, resampling=RS["average"])
    return o * g.res * g.res


def ward_raster(g):
    return rasterize(((geom, int(w)) for geom, w in zip(wards.geometry, wards.wid)), out_shape=g.shape, transform=g.transform, fill=0).astype("int32")


# ------------------------------------------------------------------ population (dasymetric)
def population():
    pop100_wp = wp_density_to(WP / "ind_pop_2025_CN_100m_R2025A_v1.tif", c100)
    w10 = ward_raster(c10)
    w100 = ward_raster(c100)
    s, n = read_stack(D("processed", "features", "static_city10.tif"))
    vol = np.nan_to_num(s[n.index("bldg_vol")])                     # m3 per m2 at 10 m
    lu = gpd.read_file(D("processed", "osm", "osm.gpkg"), layer="landuse")
    nonres = lu[lu.landuse.isin(["industrial", "commercial", "retail", "institutional", "military", "railway"])]
    nr = rasterize(nonres.geometry, out_shape=c10.shape, transform=c10.transform, fill=0, default_value=1).astype(bool)
    lcz_p = D("processed", "lcz", "lcz_cnn_city100.tif")
    if lcz_p.exists():
        l = read(lcz_p)
        nr |= np.isin(np.repeat(np.repeat(l, 10, 0), 10, 1), [8, 10])
    wgt = np.where(nr, 0.1 * vol, vol)                               # non-residential volume down-weighted
    wp_ward = np.bincount(w100.ravel(), weights=pop100_wp.ravel(), minlength=wards.wid.max() + 1)
    wsum = np.bincount(w10.ravel(), weights=wgt.ravel(), minlength=wards.wid.max() + 1)
    pop10 = np.where(w10 > 0, wp_ward[w10] * wgt / np.maximum(wsum[w10], 1e-9), 0).astype("float32")
    write(HD / "population_dasymetric_10m.tif", pop10, c10, band_names=["persons_2025"])
    pop100 = pop10.reshape(c100.height, 10, c100.width, 10).sum(axis=(1, 3))
    m = (w100 > 0)
    r = spearmanr(pop100[m], pop100_wp[m]).correlation
    # age shares from the 1 km age structures
    tot1k = wp_density_to(WP / "ind_pop_2025_1km_ua.tif", c100)
    grp = {"under5": ["00", "01"], "age65plus": ["65", "70", "75", "80", "85", "90"]}
    shares = {}
    for k, codes in grp.items():
        a = sum(wp_density_to(WP / f"ind_t_{c}_2025_1km.tif", c100) for c in codes)
        shares[k] = np.where(tot1k > 0, a / np.maximum(tot1k, 1e-9), np.nan).astype("float32")
    write(HD / "population_100m.tif", np.stack([pop100, pop100_wp, shares["under5"], shares["age65plus"]]), c100,
          band_names=["persons_dasymetric", "persons_worldpop", "share_under5", "share_65plus"])
    json.dump(dict(worldpop_2025_city_total=float(pop100_wp[m].sum()), dasymetric_total=float(pop100[m].sum()),
                   spearman_dasymetric_vs_worldpop_100m=float(r)), open(TAB / "hvi_population_check.json", "w"), indent=2)
    print("population 2025 (WorldPop, GBA):", round(float(pop100_wp[m].sum())), "spearman vs dasymetric:", round(r, 3), flush=True)
    return pop10, pop100, shares


# ------------------------------------------------------------------ access (network if possible)
def access_distance(targets: gpd.GeoDataFrame, g) -> np.ndarray:
    """Distance (m) from every cell to the nearest target along the OSM walk network (Euclidean fallback)."""
    from scipy.ndimage import distance_transform_edt
    try:
        import osmnx as ox
        import networkx as nx
        Gw = ox.load_graphml(D("processed", "osm", "walk.graphml"))
        Gu = ox.convert.to_undirected(Gw)
        Gp = ox.project_graph(Gu, to_crs=g.crs)
        nodes = ox.graph_to_gdfs(Gp, edges=False)
        pts = targets.geometry.representative_point()
        src = set(ox.distance.nearest_nodes(Gp, pts.x.values, pts.y.values))
        dist = nx.multi_source_dijkstra_path_length(Gp, src, weight="length")
        nodes["d"] = nodes.index.map(dist).astype(float)
        nodes = nodes.dropna(subset=["d"])
        xs, ys = g.xy()
        from scipy.spatial import cKDTree
        tree = cKDTree(np.column_stack([nodes.geometry.x, nodes.geometry.y]))
        dd, ii = tree.query(np.column_stack([xs.ravel(), ys.ravel()]))
        out = (nodes.d.values[ii] + dd).reshape(g.shape).astype("float32")
        return out
    except Exception as e:
        print("network access failed, Euclidean fallback:", repr(e)[:120])
        m = rasterize(targets.geometry, out_shape=g.shape, transform=g.transform, fill=0, default_value=1).astype(bool)
        return (distance_transform_edt(~m) * g.res).astype("float32")


# ------------------------------------------------------------------ AHP
def ahp(A):
    vals, vecs = np.linalg.eig(A)
    k = int(np.argmax(vals.real))
    w = np.abs(vecs[:, k].real); w /= w.sum()
    n = A.shape[0]
    ci = (vals.real[k] - n) / (n - 1)
    ri = {3: 0.58, 4: 0.90, 5: 1.12, 6: 1.24, 7: 1.32, 8: 1.41}[n]
    return w, ci / ri


DIMS = ["night_exposure", "day_exposure", "population_sensitivity", "lack_of_adaptive_capacity"]
# Pairwise judgements (Saaty 1–9). Rationale: night-time heat (no nocturnal relief) is the strongest documented
# driver of heat mortality; exposure and people are co-equal in risk = hazard x exposure; adaptive capacity moderates.
AHP_MATRIX = np.array([[1, 2, 1, 3],
                       [1 / 2, 1, 1 / 2, 2],
                       [1, 2, 1, 3],
                       [1 / 3, 1 / 2, 1 / 3, 1]], dtype=float)


def minmax(x, positive=True):
    x = np.asarray(x, float)
    lo, hi = np.nanmin(x), np.nanmax(x)
    z = (x - lo) / (hi - lo) if hi > lo else np.zeros_like(x)
    return z if positive else 1 - z


def main():
    pop10, pop100, shares = population()
    hs = pd.read_csv(TAB / "ward_heat_stats.csv")
    W = wards.merge(hs[[c for c in hs.columns if c not in ("ward_id", "ward_name", "Corporation")]], on="wid", how="left")
    w100 = ward_raster(c100)
    nW = wards.wid.max() + 1
    bc = lambda a, wts=None: np.bincount(w100.ravel(), weights=(a if wts is None else a * wts).ravel(), minlength=nW)
    pop_w = bc(pop100)
    W["pop2025"] = pop_w[W.wid]
    W["pop_density"] = W.pop2025 / W.area_km2
    for k, v in shares.items():
        W[k] = (bc(np.nan_to_num(v), pop100) / np.maximum(pop_w, 1))[W.wid]
    W["scst_share"] = (W.SC_P + W.ST_P) / W.TOT_P
    night = read(D("processed", "lst10", "lst10_night_premonsoon_resnet.tif"), 1)
    thr = np.nanpercentile(night[pop10 > 0], 75)
    hot = np.where(np.isfinite(night) & (night > thr), pop10, 0)
    W["heat_exposed_pop"] = np.bincount(ward_raster(c10).ravel(), weights=hot.ravel(), minlength=nW)[W.wid]
    s, n = read_stack(D("processed", "features", "static_city100.tif"))
    can = s[n.index("canopy_cover")]
    W["canopy_cover"] = (bc(np.nan_to_num(can)) / np.maximum(np.bincount(w100.ravel(), minlength=nW), 1))[W.wid]
    osm = D("processed", "osm", "osm.gpkg")
    parks = gpd.read_file(osm, layer="parks"); parks = parks[parks.area >= 5000]
    water = gpd.read_file(osm, layer="water"); water = water[water.area >= 5000]
    green_blue = pd.concat([parks[["geometry"]], water[["geometry"]]])
    d_park = access_distance(green_blue, c100)
    W["park_access_share"] = (bc((d_park <= 300).astype(float), pop100) / np.maximum(pop_w, 1))[W.wid]
    hosp = gpd.read_file(osm, layer="hospitals")
    d_h = access_distance(hosp, c100)
    W["dist_health_m"] = (bc(d_h, pop100) / np.maximum(pop_w, 1))[W.wid]
    write(HD / "access_100m.tif", np.stack([d_park, d_h]), c100, band_names=["walk_dist_park_lake_m", "walk_dist_health_m"])

    IND = {  # name: (dimension, positive direction)
        "night_lst_mean": ("night_exposure", True), "night_lst_p90": ("night_exposure", True),
        "day_lst_mean": ("day_exposure", True), "day_lst_p90": ("day_exposure", True), "day_utfvi_worse_share": ("day_exposure", True),
        "pop_density": ("population_sensitivity", True), "heat_exposed_pop": ("population_sensitivity", True),
        "under5": ("population_sensitivity", True), "age65plus": ("population_sensitivity", True), "scst_share": ("population_sensitivity", True),
        "canopy_cover": ("lack_of_adaptive_capacity", False), "park_access_share": ("lack_of_adaptive_capacity", False),
        "dist_health_m": ("lack_of_adaptive_capacity", True)}
    IND = {k: v for k, v in IND.items() if k in W and W[k].notna().mean() > 0.9}
    Z = pd.DataFrame({k: minmax(W[k].fillna(W[k].median()), pos) for k, (_, pos) in IND.items()})
    Z.corr(method="spearman").to_csv(TAB / "hvi_indicator_correlations.csv")
    dims = {d: [k for k, (dd, _) in IND.items() if dd == d] for d in DIMS}
    Dm = pd.DataFrame({d: Z[c].mean(1) for d, c in dims.items() if c})
    w_ahp, cr = ahp(AHP_MATRIX)
    weights = {"equal": np.ones(4) / 4, "ahp": w_ahp}
    # PCA weights (SoVI-style): loadings of components with eigenvalue > 1 weighted by explained variance
    from sklearn.decomposition import PCA
    pca = PCA().fit((Dm - Dm.mean()) / Dm.std())
    k = max(1, int((pca.explained_variance_ > 1).sum()))
    wp = np.abs(pca.components_[:k]).T @ pca.explained_variance_ratio_[:k]
    weights["pca"] = wp / wp.sum()
    for d in Dm.columns:
        W[f"dim_{d}"] = Dm[d].values          # 0–1 dimension scores (used by the dashboard's live re-weighting)
    for name, w in weights.items():
        W[f"hvi_ext_{name}"] = Dm.values @ w
    # HVI-core (proposal): day + night exposure + population density, equal weights
    W["hvi_core"] = (Z[["night_lst_mean", "day_lst_mean"]].mean(1) * 2 / 3 + Z["pop_density"] / 3).values
    W["hvi"] = W.hvi_ext_ahp
    W["hvi_class"] = pd.qcut(W.hvi, 5, labels=["Very low", "Low", "Moderate", "High", "Very high"])
    W["hvi_rank"] = rankdata(-W.hvi, method="min").astype(int)
    # Monte-Carlo weight uncertainty
    rng = np.random.default_rng(SEED)
    draws = rng.dirichlet(100 * w_ahp, 1000)
    R = np.array([rankdata(-(Dm.values @ d), method="min") for d in draws])
    W["rank_median"] = np.median(R, 0).astype(int)
    W["rank_p05"], W["rank_p95"] = np.percentile(R, 5, 0).astype(int), np.percentile(R, 95, 0).astype(int)
    W["p_top20"] = (R <= 20).mean(0)
    # Sobol sensitivity of each ward's HVI to the 4 weights (weights renormalised inside the model)
    from SALib.sample import sobol as ssob
    from SALib.analyze import sobol as asob
    prob = dict(num_vars=4, names=DIMS, bounds=[[0.5 * w, 1.5 * w] for w in w_ahp])
    X = ssob.sample(prob, 512, calc_second_order=False, seed=SEED)
    Xn = X / X.sum(1, keepdims=True)
    Y = Xn @ Dm.values.T
    top = np.argsort(-W.hvi.values)[:20]
    S1 = np.mean([asob.analyze(prob, Y[:, j], calc_second_order=False, seed=SEED)["ST"] for j in top], 0)
    pd.DataFrame(dict(dimension=DIMS, ahp_weight=w_ahp, sobol_total_index_top20=S1)).to_csv(TAB / "hvi_weights_sobol.csv", index=False)
    # raster (100 m) weighted overlay vs vector: build indicator rasters where available at 100 m
    rast = {}
    day = read(D("processed", "lst10", "lst10_day_resnet.tif"), 1).reshape(c100.height, 10, c100.width, 10).mean(axis=(1, 3))
    nig = night.reshape(c100.height, 10, c100.width, 10).mean(axis=(1, 3))
    dens = pop100 / 0.01
    rast = dict(night_exposure=minmax(nig), day_exposure=minmax(day), population_sensitivity=minmax(np.log1p(dens)),
                lack_of_adaptive_capacity=np.nanmean(np.stack([minmax(can, False), minmax(np.minimum(d_park, 3000))]), 0))
    H = sum(w_ahp[i] * np.nan_to_num(rast[d]) for i, d in enumerate(DIMS))
    H[w100 == 0] = np.nan
    write(HD / "hvi_100m.tif", H.astype("float32"), c100, band_names=["hvi_raster_overlay"])
    W["hvi_raster_mean"] = (np.bincount(w100.ravel(), weights=np.nan_to_num(H).ravel(), minlength=nW) / np.maximum(np.bincount(w100.ravel(), minlength=nW), 1))[W.wid]
    comp = {f"{a} vs {b}": spearmanr(W[a], W[b]).correlation for a, b in
            [("hvi_ext_ahp", "hvi_ext_equal"), ("hvi_ext_ahp", "hvi_ext_pca"), ("hvi_ext_ahp", "hvi_core"), ("hvi_ext_ahp", "hvi_raster_mean")]}
    json.dump(dict(ahp_weights=dict(zip(DIMS, w_ahp)), ahp_CR=cr, pca_weights=dict(zip(DIMS, weights["pca"])),
                   spearman=comp, heat_exposed_threshold_night_c=float(thr)), open(TAB / "hvi_summary.json", "w"), indent=2)
    W.drop(columns="geometry").to_csv(TAB / "hvi_wards.csv", index=False)
    W.to_file(HD / "hvi_wards.gpkg", driver="GPKG")
    W.to_file(REPO / "outputs" / "vectors" / "hvi_wards.gpkg", driver="GPKG")
    cols = ["hvi_rank", "ward_name", "Corporation", "hvi", "rank_p05", "rank_p95", "p_top20", "night_lst_mean", "day_lst_mean",
            "pop_density", "age65plus", "canopy_cover", "park_access_share"]
    W.sort_values("hvi", ascending=False)[[c for c in cols if c in W]].head(20).to_csv(TAB / "hvi_top20.csv", index=False)
    print("AHP weights", dict(zip(DIMS, np.round(w_ahp, 3))), "CR", round(cr, 3))
    print(comp)
    print(W.sort_values("hvi", ascending=False)[[c for c in cols if c in W]].head(10).round(3).to_string())


if __name__ == "__main__":
    main()
