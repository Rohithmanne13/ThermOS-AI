"""Part F extensions. Usage: s24_extensions.py <name> [...]
  fieldkit   E1  field-validation kit: upcoming Landsat 8/9 overpass dates, homogeneous candidate sites, protocol,
                 data sheet; `fieldcheck` compares team readings with the satellite LST once collected
  timeseries E4  urbanisation & heat 2000–2025 from Landsat 5/7/8/9 (built-up share + urban–rural LST per epoch)
  routes     E11 heat-aware walking routes (shortest vs coolest path on the OSM walk network)
  cooling    E12 park & lake cooling intensity / distance from buffer rings (day & night 10 m LST)
  airtemp    E13 ERA5-Land air temperature, humidity -> heat index; LST vs air temperature relation
  energy     E14 cooling-degree-hours and indicative cool-roof cooling-energy saving of the optimised plan
  dataset    E16 ThermOS-BLR SR benchmark release package (+ Zenodo metadata)
  s1         E18 Sentinel-1 RTC VV/VH composite (10 m) and its added value for LULC
  view3d     3-D city view (pydeck HTML): buildings extruded by height, coloured by 10 m day LST
"""
import json
import sys
import warnings
from datetime import date, timedelta

import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio

from thermos.config import D, G, REPO
from thermos.rio import read, read_stack, write, block_reduce, reproject_array

warnings.simplefilter("ignore")
TAB = REPO / "reports" / "tables"
OUT = REPO / "outputs"
P = D("processed", "x").parent
c10, c100 = G("city10"), G("city100")
aoi = D("processed", "aoi.gpkg")


# ---------------------------------------------------------------- E1
def fieldkit():
    kit = OUT / "field_kit"; kit.mkdir(parents=True, exist_ok=True)
    # WRS-2 path 144: Landsat 8 and 9 each revisit every 16 days, offset by 8 days (anchors = observed acquisitions)
    rows = []
    for sat, anchor in [("Landsat 8", date(2025, 12, 10)), ("Landsat 9", date(2025, 12, 18))]:
        d = anchor
        while d <= date(2027, 3, 31):
            if d >= date(2026, 11, 27):
                rows.append(dict(date=d.isoformat(), weekday=d.strftime("%A"), satellite=sat, overpass_ist="≈10:40–10:45",
                                 measure_window_ist="10:25–10:55"))
            d += timedelta(days=16)
    ov = pd.DataFrame(rows).sort_values("date")
    ov.to_csv(kit / "landsat_overpass_dates.csv", index=False)
    lu = read(P / "lulc" / "lulc_best_city10.tif") if (P / "lulc" / "lulc_best_city10.tif").exists() else None
    sites = []
    if lu is not None:
        names = {1: "paved/built (parking lot, rooftop, road junction)", 2: "dense tree canopy (park)", 3: "grass / playground",
                 4: "bare soil / open ground", 5: "lake surface (measure from shore)"}
        H, W = c100.shape
        blk = lu[: H * 10, : W * 10].reshape(H, 10, W, 10)
        for k, nm in names.items():
            share = (blk == k).mean(axis=(1, 3))
            from scipy.ndimage import minimum_filter
            homo = minimum_filter(share, 3)                    # 300 x 300 m neighbourhood homogeneity
            rr, cc = np.unravel_index(np.argsort(-homo.ravel())[:40], homo.shape)
            picked = []
            for r, c in zip(rr, cc):
                if homo[r, c] < 0.7 or any(abs(r - a) < 15 and abs(c - b) < 15 for a, b in picked):
                    continue
                picked.append((r, c))
                if len(picked) == 4:
                    break
            for r, c in picked:
                x, y = c100.x0 + (c + 0.5) * 100, c100.y1 - (r + 0.5) * 100
                sites.append(dict(surface=nm, homogeneity_300m=float(homo[r, c]), x=x, y=y))
        S = gpd.GeoDataFrame(sites, geometry=gpd.points_from_xy([s["x"] for s in sites], [s["y"] for s in sites]), crs=c100.crs)
        S["site_id"] = [f"S{i+1:02d}" for i in range(len(S))]
        S = S.to_crs(4326)
        S["lat"], S["lon"] = S.geometry.y.round(6), S.geometry.x.round(6)
        S["google_maps"] = [f"https://www.google.com/maps?q={a},{b}" for a, b in zip(S.lat, S.lon)]
        S.to_file(kit / "candidate_sites.gpkg", driver="GPKG")
        S.drop(columns=["geometry", "x", "y"]).to_csv(kit / "candidate_sites.csv", index=False)
    sheet = pd.DataFrame(columns=["site_id", "date", "time_ist", "reading_no", "surface_temp_c", "emissivity_setting",
                                  "air_temp_c", "sky (clear/hazy/cloudy)", "shade (sun/shade)", "surface_notes", "photo_file", "observer"])
    sheet.to_csv(kit / "data_sheet_template.csv", index=False)
    (kit / "PROTOCOL.md").write_text(f"""# ThermOS AI — field validation protocol (Extension E1)

**Goal:** compare hand-held surface-temperature readings with the satellite LST (Landsat 100 m and the 10 m map)
on the same morning, at homogeneous sites.

**Equipment:** an infrared thermometer (₹1.5–3k, set emissivity 0.95; 0.98 for water/grass), optional phone thermal
camera, a phone with GPS (Google Maps "drop pin"), this sheet (`data_sheet_template.csv`).

**When:** on a Landsat overpass date from `landsat_overpass_dates.csv` (next one: {ov.iloc[0].date} {ov.iloc[0].satellite}),
only if the sky is clear. Measure between **10:25 and 10:55 IST** (overpass ≈10:40). Check the forecast the evening before.

**Where:** sites in `candidate_sites.csv` (open the Google Maps link). Each is a ≥ 300 × 300 m homogeneous patch of one surface
type (paved, trees, grass, bare, water). Pick 3–4 sites close together so two teams can cover 8–10 sites.

**How (per site):**
1. Stand in the middle of the patch; note GPS, time, sky, shade.
2. Take **9 readings** on a 3 × 3 grid ~10 m apart, holding the thermometer ~1 m above and perpendicular to the surface.
3. Photograph the surface; record air temperature in the shade if you have a thermometer.
4. Enter each reading as a row in the sheet (reading_no 1–9).

**Afterwards:** save the sheet as `outputs/field_kit/field_readings.csv` and run
`bin/tpy scripts/s24_extensions.py fieldcheck` — it downloads that day's Landsat scene, computes LST and compares.

**Caveat (write in the report):** a point reading samples a few cm² while a Landsat pixel is 100 m; differences of
2–4 K are normal. That is why we use homogeneous sites and average 9 readings.
""")
    print("field kit:", len(ov), "overpass dates,", len(sites), "sites")


def fieldcheck():
    kit = OUT / "field_kit"
    f = kit / "field_readings.csv"
    if not f.exists():
        print("no field_readings.csv yet — collect data first"); return
    R = pd.read_csv(f)
    S = pd.read_csv(kit / "candidate_sites.csv")
    m = R.groupby(["site_id", "date"]).surface_temp_c.mean().reset_index().merge(S, on="site_id")
    rows = []
    for d, grp in m.groupby("date"):
        sc = pd.read_csv(P / "lst" / "scenes_lst.csv")
        hit = sc[sc.date == d]
        if hit.empty:
            print("scene for", d, "not processed yet — run s01_landsat.py and s10_landsat_lst.py first"); continue
        a = read(P / "lst" / f"{hit.id.iloc[0]}_region30.tif", 2) - 273.15
        g30 = G("region30")
        pts = gpd.GeoSeries(gpd.points_from_xy(grp.lon, grp.lat), crs=4326).to_crs(g30.crs)
        for (_, r), p in zip(grp.iterrows(), pts):
            ci, ri = int((p.x - g30.x0) / 30), int((g30.y1 - p.y) / 30)
            rows.append(dict(site_id=r.site_id, date=d, field_c=r.surface_temp_c, landsat_sc_c=float(np.nanmean(a[ri - 1:ri + 2, ci - 1:ci + 2]))))
    out = pd.DataFrame(rows)
    out["diff"] = out.landsat_sc_c - out.field_c
    out.to_csv(TAB / "field_validation.csv", index=False)
    print(out, "\nbias", out["diff"].mean(), "rmse", np.sqrt((out["diff"] ** 2).mean()))


# ---------------------------------------------------------------- E4
def timeseries():
    from thermos.io.stac import search, signed
    from thermos.rio import read_to_grid
    from thermos.preprocess.indices import ndvi, ndbi, mndwi
    g30 = G("region30")
    city = gpd.read_file(aoi, layer="city")
    ring = gpd.read_file(aoi, layer="rural_ring")
    from rasterio.features import rasterize
    cm = rasterize(city.geometry, out_shape=g30.shape, transform=g30.transform, fill=0, default_value=1).astype(bool)
    rm = rasterize(ring.geometry, out_shape=g30.shape, transform=g30.transform, fill=0, default_value=1).astype(bool)
    epochs = {2000: ["landsat-5", "landsat-7"], 2005: ["landsat-5"], 2010: ["landsat-5"], 2015: ["landsat-8"],
              2020: ["landsat-8"], 2025: ["landsat-8", "landsat-9"]}
    rows = []
    for yr, plats in epochs.items():
        items = []
        for y in (yr - 1, yr, yr + 1):
            items += search("landsat-c2-l2", datetime=f"{y}-01-01/{y}-05-31", query={"landsat:wrs_path": {"eq": "144"}, "landsat:wrs_row": {"eq": "051"},
                                                                                    "platform": {"in": plats}, "eo:cloud_cover": {"lt": 10}})
        items = [i for i in items if i.datetime.month in (2, 3, 4)]       # same dry-season window for every epoch
        if not items:
            continue
        # closest year, then closest to mid-March (phenology-matched), then least cloud
        doy = lambda i: abs(i.datetime.timetuple().tm_yday - 74)
        it = signed(sorted(items, key=lambda i: (abs(i.datetime.year - yr), doy(i) // 15, i.properties["eo:cloud_cover"]))[0])
        st_key = "lwir" if "lwir" in it.assets else "lwir11"
        b = {k: read_to_grid(it.assets[k].href, g30, resampling="nearest") * 2.75e-05 - 0.2 for k in ["green", "red", "nir08", "swir16"]}
        st = read_to_grid(it.assets[st_key].href, g30, resampling="nearest") * 0.00341802 + 149.0 - 273.15
        qa = read_to_grid(it.assets["qa_pixel"].href, g30, resampling="nearest", dtype="int32", src_nodata=1)
        clear = ((qa & 0b11110) == 0) & (qa != 0)
        nd, nb, mw = ndvi(b["nir08"], b["red"]), ndbi(b["swir16"], b["nir08"]), mndwi(b["green"], b["swir16"])
        built = (nb > 0) & (nd < 0.25) & (mw < 0)                 # index-based built-up rule, applied identically to every epoch
        v = clear & np.isfinite(st)
        stc = st - np.nanmedian(st[v & rm])
        rows.append(dict(epoch=yr, scene=it.id, date=it.datetime.date().isoformat(), built_share_city=float(built[cm & v].mean()),
                         built_share_ring=float(built[rm & v].mean()), lst_city_minus_ring_k=float(np.nanmean(stc[cm & v])),
                         ndvi_city=float(np.nanmean(nd[cm & v]))))
        write(D("processed", "timeseries", f"built_lst_{yr}_region30.tif"), np.stack([built.astype("float32"), np.where(v, stc, np.nan)]), g30,
              band_names=["built", "lst_minus_rural_median"])
        print(rows[-1], flush=True)
    pd.DataFrame(rows).to_csv(TAB / "timeseries_2000_2025.csv", index=False)


# ---------------------------------------------------------------- E11
def routes(n_pairs=200, alpha=3.0):
    import osmnx as ox
    import networkx as nx
    Gw = ox.load_graphml(D("processed", "osm", "walk.graphml"))
    Gp = ox.project_graph(Gw, to_crs=c10.crs)
    lst = read(P / "lst10" / "lst10_day_resnet.tif", 1)
    lo, hi = np.nanpercentile(lst, 5), np.nanpercentile(lst, 95)
    for u, v, k, d in Gp.edges(keys=True, data=True):
        x = (Gp.nodes[u]["x"] + Gp.nodes[v]["x"]) / 2; y = (Gp.nodes[u]["y"] + Gp.nodes[v]["y"]) / 2
        c, r = int((x - c10.x0) / 10), int((c10.y1 - y) / 10)
        t = lst[r, c] if 0 <= r < c10.height and 0 <= c < c10.width and np.isfinite(lst[r, c]) else (lo + hi) / 2
        d["lst"] = float(t)
        d["heat_cost"] = d["length"] * (1 + alpha * np.clip((t - lo) / (hi - lo), 0, 1))
    st = gpd.read_file(D("processed", "osm", "osm.gpkg"), layer="stations")
    st = st[st.geometry.notna()].copy(); st["geometry"] = st.geometry.representative_point()
    nodes = ox.graph_to_gdfs(Gp, edges=False)
    rng = np.random.default_rng(0)
    rows, keep = [], []
    src = ox.distance.nearest_nodes(Gp, st.geometry.x.values, st.geometry.y.values)
    for s in rng.choice(src, size=min(n_pairs, len(src) * 5), replace=True):
        sx, sy = Gp.nodes[s]["x"], Gp.nodes[s]["y"]
        dd = np.hypot(nodes.geometry.x - sx, nodes.geometry.y - sy)
        cand = nodes.index[(dd > 800) & (dd < 1500)]
        if len(cand) == 0:
            continue
        t = rng.choice(cand)
        try:
            p1 = nx.shortest_path(Gp, s, t, weight="length"); p2 = nx.shortest_path(Gp, s, t, weight="heat_cost")
        except nx.NetworkXNoPath:
            continue
        def stats(p):
            e = [min(Gp.get_edge_data(a, b).values(), key=lambda z: z["length"]) for a, b in zip(p[:-1], p[1:])]
            L = sum(z["length"] for z in e); T = sum(z["length"] * z["lst"] for z in e) / max(L, 1)
            return L, T
        L1, T1 = stats(p1); L2, T2 = stats(p2)
        rows.append(dict(length_shortest_m=L1, length_cool_m=L2, detour_pct=100 * (L2 / L1 - 1), lst_shortest=T1, lst_cool=T2, cooling_k=T1 - T2))
        if len(keep) < 15:
            keep.append((p1, p2))
    R = pd.DataFrame(rows)
    R.to_csv(TAB / "cool_routes.csv", index=False)
    from shapely.geometry import LineString
    geo = []
    for i, (p1, p2) in enumerate(keep):
        for kind, p in [("shortest", p1), ("coolest", p2)]:
            geo.append(dict(route=i, kind=kind, geometry=LineString([(Gp.nodes[n]["x"], Gp.nodes[n]["y"]) for n in p])))
    gpd.GeoDataFrame(geo, crs=c10.crs).to_file(OUT / "vectors" / "cool_routes_examples.gpkg", driver="GPKG")
    print(R.describe().round(2))


# ---------------------------------------------------------------- E12
def cooling():
    from rasterio.features import rasterize
    osm = D("processed", "osm", "osm.gpkg")
    parks = gpd.read_file(osm, layer="parks"); parks = parks[parks.area >= 1e4].copy(); parks["kind"] = "park"
    water = gpd.read_file(osm, layer="water"); water = water[water.area >= 2e4].copy(); water["kind"] = "lake"
    city = gpd.read_file(aoi, layer="city").geometry.iloc[0]
    blue_green = pd.concat([parks, water])[["kind", "name", "geometry"]]
    blue_green = blue_green[blue_green.intersects(city)].reset_index(drop=True)
    blue_green["area_ha"] = blue_green.area / 1e4
    rings = [0, 30, 60, 90, 120, 180, 240, 300, 400, 500]
    maps = {"day": read(P / "lst10" / "lst10_day_resnet.tif", 1), "night": read(P / "lst10" / "lst10_night_premonsoon_resnet.tif", 1)}
    other = rasterize(blue_green.geometry, out_shape=c10.shape, transform=c10.transform, fill=0, default_value=1).astype(bool)
    rows = []
    for i, r in blue_green.iterrows():
        rec = dict(id=i, kind=r.kind, name=r["name"], area_ha=r.area_ha)
        geom = r.geometry
        x0, y0, x1, y1 = geom.buffer(510).bounds
        c0, r0 = max(0, int((x0 - c10.x0) / 10)), max(0, int((c10.y1 - y1) / 10))
        c1, r1 = min(c10.width, int((x1 - c10.x0) / 10) + 1), min(c10.height, int((c10.y1 - y0) / 10) + 1)
        if c1 <= c0 or r1 <= r0:
            continue
        tr = rasterio.transform.from_origin(c10.x0 + c0 * 10, c10.y1 - r0 * 10, 10, 10)
        sh = (r1 - r0, c1 - c0)
        inside = rasterize([geom], out_shape=sh, transform=tr, fill=0, default_value=1).astype(bool)
        from scipy.ndimage import distance_transform_edt
        dist = distance_transform_edt(~inside) * 10
        oth = other[r0:r1, c0:c1] & ~inside
        for dn, A in maps.items():
            a = A[r0:r1, c0:c1]
            tin = np.nanmean(a[inside]) if inside.any() else np.nan
            prof = [np.nanmean(a[(dist > lo) & (dist <= hi) & ~oth]) for lo, hi in zip(rings[:-1], rings[1:])]
            rec[f"{dn}_lst_inside"] = tin
            # intensity = far-field (300-500 m rings) minus inside: > 0 cooling, < 0 the feature is warmer (lakes at night)
            far = np.nanmean(prof[-2:])
            rec[f"{dn}_cooling_intensity_k"] = far - tin if np.isfinite(tin) else np.nan
            # distance of influence = first ring where the profile flattens (|gradient| < 0.05 K per ring), either sign
            g = np.diff(prof)
            k = next((j for j, v in enumerate(g) if np.isfinite(v) and abs(v) < 0.05), len(g))
            rec[f"{dn}_cooling_distance_m"] = rings[1:][k]
        rows.append(rec)
    R = pd.DataFrame(rows)
    R.to_csv(TAB / "park_lake_cooling.csv", index=False)
    summ = R.groupby("kind")[[c for c in R.columns if "cooling" in c]].median().round(2)
    summ.to_csv(TAB / "park_lake_cooling_summary.csv")
    # park-size threshold: cooling intensity vs log(area)
    from scipy.stats import spearmanr
    rho = spearmanr(np.log(R.area_ha), R.day_cooling_intensity_k, nan_policy="omit")
    json.dump(dict(spearman_logarea_vs_day_PCI=float(rho.correlation), p=float(rho.pvalue), n=len(R)), open(TAB / "park_lake_cooling_stats.json", "w"), indent=2)
    print(summ, rho)


# ---------------------------------------------------------------- E13
def heat_index(t_c, rh):
    """NOAA Rothfusz heat index (°C in/out)."""
    T = t_c * 9 / 5 + 32
    HI = (-42.379 + 2.04901523 * T + 10.14333127 * rh - 0.22475541 * T * rh - 6.83783e-3 * T ** 2 - 5.481717e-2 * rh ** 2
          + 1.22874e-3 * T ** 2 * rh + 8.5282e-4 * T * rh ** 2 - 1.99e-6 * T ** 2 * rh ** 2)
    HI = np.where(T < 80, 0.5 * (T + 61 + (T - 68) * 1.2 + rh * 0.094), HI)
    return (HI - 32) * 5 / 9


def airtemp():
    g = pd.read_parquet(D("processed", "era5", "era5_grid_2023_2025.parquet"))
    g["time_ist"] = g.time + pd.Timedelta(hours=5, minutes=30)
    g["hi"] = heat_index(g.temperature_2m, g.relative_humidity_2m)
    pm = g[g.time_ist.dt.month.isin([3, 4, 5])]
    daily = pm.groupby([pm.time_ist.dt.date, "lat", "lon"]).agg(tmax=("temperature_2m", "max"), tmin=("temperature_2m", "min"), himax=("hi", "max")).reset_index()
    clim = daily.groupby(["lat", "lon"])[["tmax", "tmin", "himax"]].mean().reset_index()
    clim.to_csv(TAB / "era5_premonsoon_climatology_grid.csv", index=False)
    # Landsat LST (1 km) vs ERA5-Land 2 m air temperature at the overpass hour, per grid point and scene
    sc = pd.read_csv(P / "lst" / "scenes_lst.csv")
    r1k = G("region1000")
    from pyproj import Transformer
    tf = Transformer.from_crs(4326, r1k.crs, always_xy=True)
    rows = []
    for s in sc.itertuples():
        f = P / "lst" / f"{s.id}_region1000.tif"
        if not f.exists():
            continue
        a = read(f, 2) - 273.15
        t = pd.Timestamp(s.datetime_ist) - pd.Timedelta(hours=5, minutes=30)
        h = g[(g.time == t.floor("h"))]
        for q in h.itertuples():
            x, y = tf.transform(q.lon, q.lat)
            c, r = int((x - r1k.x0) / 1000), int((r1k.y1 - y) / 1000)
            if 0 <= r < r1k.height and 0 <= c < r1k.width and np.isfinite(a[r, c]):
                rows.append(dict(scene=s.id, lat=q.lat, lon=q.lon, lst_c=a[r, c], t2m_c=q.temperature_2m))
    R = pd.DataFrame(rows)
    R.to_csv(TAB / "lst_vs_airtemp.csv", index=False)
    if len(R) > 10:
        r = np.corrcoef(R.lst_c, R.t2m_c)[0, 1]
        json.dump(dict(n=len(R), pearson_r=float(r), mean_lst_minus_t2m=float((R.lst_c - R.t2m_c).mean()),
                       premonsoon_mean_daily_tmax=float(clim.tmax.mean()), premonsoon_mean_daily_heat_index_max=float(clim.himax.mean())),
                  open(TAB / "airtemp_summary.json", "w"), indent=2)
        print("LST vs T2m r =", round(r, 3), "mean LST−T2m", round((R.lst_c - R.t2m_c).mean(), 2))


# ---------------------------------------------------------------- E14
def energy():
    import yaml
    cost = yaml.safe_load(open(REPO / "configs" / "costs.yaml"))
    e = pd.read_parquet(D("processed", "era5", "era5_points_hourly.parquet"))
    e = e[e.site == "city_centre"].copy()
    e["year"] = e.time.dt.year
    cdh = e.assign(cdh=np.clip(e.temperature_2m - 26.0, 0, None)).groupby("year").cdh.sum()
    cdh.to_csv(TAB / "cooling_degree_hours_base26.csv")
    # indicative cool-roof saving: Δabsorbed solar = Δα · SSRD ; transmitted to the top floor ≈ U/h_out ≈ 0.12 (uninsulated RCC)
    ssrd = e[e.year == 2024].shortwave_radiation.sum() / 1000.0          # kWh/m²/yr (hourly W/m² summed)
    if not ssrd > 0:   # hourly radiation absent from the cached point table -> daily ERA5 totals from the Open-Meteo archive
        import requests
        cache = D("processed", "era5", "ssrd_daily_2024_city_centre.json")
        if not cache.exists():
            r = requests.get("https://archive-api.open-meteo.com/v1/archive", timeout=60,
                             params=dict(latitude=12.97, longitude=77.59, start_date="2024-01-01", end_date="2024-12-31",
                                         daily="shortwave_radiation_sum", timezone="Asia/Kolkata"))
            r.raise_for_status(); cache.write_text(r.text)
        daily = json.loads(cache.read_text())["daily"]["shortwave_radiation_sum"]   # MJ m-2 day-1
        ssrd = float(np.nansum(np.array(daily, dtype=float))) / 3.6                    # -> kWh m-2 yr-1
    plan = D("processed", "optim", "plan_main.parquet")
    roof_m2 = 0.0
    if plan.exists():
        p = pd.read_parquet(plan)
        roof_m2 = float(p[p.type == "cool_roofs"].cost.sum() / cost["cool_roofs"]["cost_per_m2"])
    d_alpha = cost["cool_roofs"]["albedo_new"] - 0.20
    heat_kwh = d_alpha * ssrd * 0.12 * roof_m2
    elec_kwh = heat_kwh / 3.0                                             # air-conditioner COP ≈ 3, only where AC is used
    out = dict(annual_ssrd_kwh_m2=float(ssrd), plan_cool_roof_m2=roof_m2, delta_albedo=d_alpha, assumed_transmission_factor=0.12,
               avoided_roof_heat_gain_kwh_per_yr=float(heat_kwh), electricity_saving_kwh_per_yr_if_all_air_conditioned=float(elec_kwh),
               note="order-of-magnitude estimate; real savings depend on insulation, occupancy and AC penetration",
               cdh_trend_per_decade=float(np.polyfit(cdh.index, cdh.values, 1)[0] * 10))
    json.dump(out, open(TAB / "energy_estimate.json", "w"), indent=2)
    print(out)


# ---------------------------------------------------------------- E16
def dataset():
    import shutil, zipfile
    rel = OUT / "release" / "ThermOS-BLR_v1"; rel.mkdir(parents=True, exist_ok=True)
    srd = P / "sr"
    for f in ["day_hr.npy", "day_meta.json", "day_scenes.csv", "day_testblock.npy", "night_hr.npy", "night_meta.json", "night_scenes.csv", "night_testblock.npy"]:
        if (srd / f).exists():
            shutil.copy(srd / f, rel / f)
    for f in srd.glob("*_guid_*.npy"):
        shutil.copy(f, rel / f.name)
    (rel / "README.md").write_text("""# ThermOS-BLR v1 — thermal super-resolution benchmark for Bengaluru

* `day_hr.npy`  (S, H, W) Landsat 8/9 single-channel LST (°C) at 100 m on the `region100` grid (EPSG:32643; see day_meta.json)
* `night_hr.npy` ECOSTRESS night LST (°C) at 70 m on `region70`
* `*_guid_<season>.npy` standardised guidance stacks (channel order in `*_meta.json`), `*_scenes.csv` scene list
* `*_testblock.npy` spatial hold-out mask used in the paper; temporal hold-out = last year in `*_scenes.csv`
Low-resolution inputs are block means (×10 day, ×7 night). Licence: CC BY 4.0, inheriting the source licences
(USGS Landsat public domain; NASA ECOSTRESS; Copernicus Sentinel-2; Google Open Buildings CC BY 4.0; Meta/WRI CC BY 4.0;
ESA WorldCover CC BY 4.0; JRC GSW). Cite the ThermOS AI paper / CITATION.cff.
""")
    json.dump({"metadata": {"title": "ThermOS-BLR v1: thermal super-resolution benchmark for Bengaluru (Landsat & ECOSTRESS)",
                            "upload_type": "dataset", "license": "cc-by-4.0", "keywords": ["land surface temperature", "super-resolution", "Bengaluru", "ECOSTRESS", "Landsat"],
                            "creators": [{"name": n} for n in ["Manne, Rohith Sai", "Sunnapu, Suhith Reddy", "Attuluri, Aakash", "Chandala, Tharun Sai Pranav"]],
                            "description": "Training/evaluation pairs and guidance stacks used by ThermOS AI."}},
              open(rel / "zenodo_metadata.json", "w"), indent=2)
    z = OUT / "release" / "ThermOS-BLR_v1.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in rel.iterdir():
            zf.write(f, f.name)
    print("release", z, round(z.stat().st_size / 1e6, 1), "MB")


# ---------------------------------------------------------------- E18
def s1():
    import dask
    import planetary_computer as pc
    from odc.geo.geobox import GeoBox
    from odc.stac import load
    from thermos.io.stac import search
    from thermos.io.s2 import grid_bbox_ll
    items = search("sentinel-1-rtc", bbox=grid_bbox_ll(c10), datetime="2024-03-01/2024-05-31")
    gb = GeoBox((c10.height, c10.width), c10.transform, c10.crs)
    ds = load(items, bands=["vv", "vh"], geobox=gb, chunks={"x": 1024, "y": 1024}, groupby="solar_day", patch_url=pc.sign, fail_on_error=False)
    with dask.config.set(scheduler="threads", num_workers=4):
        vv = ds.vv.where(ds.vv > 0).median("time").compute().values
        vh = ds.vh.where(ds.vh > 0).median("time").compute().values
    db = lambda a: (10 * np.log10(a)).astype("float32")
    write(D("processed", "static", "s1_pm2024_city10.tif"), np.stack([db(vv), db(vh), db(vh) - db(vv)]), c10, band_names=["vv_db", "vh_db", "vh_vv_ratio_db"])
    # added value: RF with vs without S1 on the LULC samples
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.metrics import accuracy_score, cohen_kappa_score
    smp = pd.read_csv(P / "lulc" / "samples.csv")
    X = np.load(P / "lulc" / "sample_X.npy")
    S1 = np.stack([db(vv), db(vh), db(vh) - db(vv)])[:, smp.row, smp.col].T
    ok = np.isfinite(S1).all(1) & np.isfinite(X).all(1)
    tr = (smp.split == "train").values & ok; te = (smp.split == "test").values & ok
    res = {}
    for name, F in [("S2 only", X), ("S2 + S1", np.hstack([X, S1]))]:
        m = RandomForestClassifier(400, n_jobs=8, random_state=0, class_weight="balanced_subsample").fit(F[tr], smp.label[tr])
        p = m.predict(F[te])
        res[name] = dict(oa=float(accuracy_score(smp.label[te], p)), kappa=float(cohen_kappa_score(smp.label[te], p)))
    json.dump(res, open(TAB / "lulc_s1_added_value.json", "w"), indent=2)
    print(res)


# ---------------------------------------------------------------- 3-D view
def view3d(cx=777500, cy=1435000, half=1500):
    import pydeck as pdk
    from rasterio.features import shapes
    from shapely.geometry import shape
    from rasterio.windows import Window
    r5 = G("region100").with_res(5, "region5")
    c0, r0 = int((cx - half - r5.x0) / 5), int((r5.y1 - (cy + half)) / 5)
    n = int(2 * half / 5)
    with rasterio.open(P / "static" / "ob2023_region5.tif") as ds:
        pres = ds.read(1, window=Window(c0, r0, n, n)); h = ds.read(2, window=Window(c0, r0, n, n))
        tr = ds.window_transform(Window(c0, r0, n, n))
    mask = pres > 0.5
    from scipy.ndimage import label
    lab, k = label(mask)
    polys = []
    for geom, v in shapes(lab.astype("int32"), mask=mask, transform=tr):
        m = lab == int(v)
        polys.append(dict(geometry=shape(geom), height=float(np.nanmean(h[m]))))
    B = gpd.GeoDataFrame(polys, crs=r5.crs)
    lst = read(P / "lst10" / "lst10_day_resnet.tif", 1)
    cent = B.geometry.centroid
    cc, rr = ((cent.x - c10.x0) / 10).astype(int), ((c10.y1 - cent.y) / 10).astype(int)
    B["lst"] = lst[rr.clip(0, c10.height - 1), cc.clip(0, c10.width - 1)]
    lo, hi = np.nanpercentile(B.lst, 5), np.nanpercentile(B.lst, 95)
    from matplotlib import colormaps
    cm = colormaps["inferno"]
    B["color"] = [[int(255 * x) for x in cm(np.clip((t - lo) / (hi - lo), 0, 1))[:3]] for t in B.lst.fillna(lo)]
    B = B.to_crs(4326)
    B["coords"] = [[list(map(list, g.exterior.coords))] for g in B.geometry]
    layer = pdk.Layer("PolygonLayer", B[["coords", "height", "color", "lst"]], get_polygon="coords", extruded=True,
                      get_elevation="height", elevation_scale=1.5, get_fill_color="color", pickable=True)
    view = pdk.ViewState(latitude=float(B.geometry.centroid.y.mean()), longitude=float(B.geometry.centroid.x.mean()), zoom=14.5, pitch=50, bearing=-20)
    deck = pdk.Deck(layers=[layer], initial_view_state=view, tooltip={"text": "height {height} m\nLST {lst} °C"}, map_style=None)
    deck.to_html(str(OUT / "3d_city_view.html"))
    print("3-D view:", len(B), "buildings ->", OUT / "3d_city_view.html")


JOBS = dict(fieldkit=fieldkit, fieldcheck=fieldcheck, timeseries=timeseries, routes=routes, cooling=cooling, airtemp=airtemp,
            energy=energy, dataset=dataset, s1=s1, view3d=view3d)
if __name__ == "__main__":
    for j in sys.argv[1:]:
        print("==", j, flush=True)
        try:
            JOBS[j]()
        except Exception as e:
            import traceback; traceback.print_exc()
