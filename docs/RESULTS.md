# ThermOS AI — final results and deliverables index (run completed 27 Nov 2026)

All numbers come from `reports/tables/` (86 tables) and were produced by `scripts/run_pipeline.sh` (49 steps, all complete).

## 1. Headline findings

| Theme | Result |
|---|---|
| **Day–night flip** | MODIS 2019–2025, pre-monsoon: by day the city is **−1.3 K** relative to its rural ring (a surface *cool* island, because the rural surroundings are dry). At night it is **+2.3 K** (a heat island). |
| **Growing night heat island** | Pre-monsoon night SUHII: **+0.46 K per decade** (Aqua MODIS 2003–2025, Mann–Kendall p < 0.001). |
| **10 m SUHI (ours)** | Built-up ≥50 % vs matched rural ring: day **−0.89 K**, night **+1.20 K**. LCZ-based (built LCZ 1–10 vs LCZ D): day −0.43 K, night +1.06 K. |
| **LST by LCZ** | Water is 8.6 K cooler than LCZ D by day; dense trees (A) are 4.1 K cooler; compact low-rise (3) is 0.5 K warmer by day and **1.45 K warmer at night** (Kruskal–Wallis p ≈ 0). |
| **10 m day super-resolution** | SwinIR **RMSE 0.86 K**, SSIM 0.85, R² 0.87, vs bicubic 1.69 K, RF 1.36 K, TsHARP 1.40 K, ATPRK 1.65 K and DisTrad 1.88 K (spatial hold-out, 75 scenes). On the temporal hold-out the gap is similar: 0.83 vs 1.65 K. |
| **10 m night super-resolution** | ResNet 0.57 K vs bicubic 0.59 K (night LST is smooth, so the gain is small, as expected). |
| **SR ablations** | Without 3-D features: 0.91 K (worse). Without the physics loss: 0.87 K. Seeds: 0.87–0.89 K. A model trained on one sensor/time does **not** transfer to ECOSTRESS morning scenes (worse than bicubic), which is why the night model is trained separately. |
| **Spatial clustering** | Moran's I, night LST: wards 0.74, 500 m grid 0.83, H3 0.90. Day LST: 0.39 / 0.51 / 0.63 (all p = 0.001). The heat-island pattern is strongly clustered. Variogram practical range: 4 km. |
| **Drivers (XGBoost + SHAP)** | Day, spatial-block CV R² **0.82** (0.80 without 3-D features). Top day drivers: NDBI, imperviousness, canopy cover (300 m), NDVI. Top night drivers: building plan fraction, elevation, albedo. |
| **Thresholds** | Daytime cooling flips sign at NDVI ≈ **0.20**. Imperviousness effect changes slope at **0.66**. Sky-view factor breakpoint **0.87**. |
| **MGWR** | Ward-level R²: day **0.91**, night **0.90**, vs OLS 0.78 / 0.56, so the driver effects vary strongly over space. SHAP and MGWR agree on the main drivers (e.g. SVF ρ = 0.93, NDVI ρ = 0.90 by day; imperviousness ρ = 0.96 at night). |
| **GeoShapley** | An intrinsic location effect remains: 0.28 K by day and the largest single term at night (0.38 K), pointing to drivers not captured, such as topography and cold-air drainage. |
| **Heat vulnerability** | AHP (CR = 0.004) agrees with equal and PCA weights (Spearman 0.96). Most vulnerable wards: Nele Maheshwaramma Temple Ward, Rajeshwarinagar, Sangolli Rayanna, Dayanand Nagara, Bandi Reddy Circle (mostly the West corporation). |
| **Optimised cooling plan (₹50 crore)** | Equity-constrained ILP over physically feasible 10 m sites: 2,519 sites, 39 % of spend in very-high-HVI wards. It gives **7.8×** the vulnerability-weighted cooling of a random plan, 8.8× hottest-first and 1.4× a uniform per-ward split. Local cooling reaches **−4.1 K** by day; city-wide mean changes are small (−0.05 K day). Sites: trees only on open grassy ground; cool roofs only on mapped roofs; lake restoration only on empty former lake bed ≥ 0.25 ha (none remains open inside the wards). Trees give the most cooling per rupee; cool roofs add the most night cooling per unit; lakes act by day. |
| **Natural experiment** | For cells whose land cover changed between 2017 and 2024, predicted vs observed LST change: **r = 0.73**, sign agreement 72 %, slope 0.80. This supports the pattern, but the mean predicted change (−0.80 K) is larger than observed (−0.16 K), so absolute cooling is likely overstated. |
| **Park and lake cooling** | Lakes cool by day **4.6 K** (influence ~400 m); parks **0.6 K** (~300 m). At night the effects are small (0.1–0.2 K). Larger parks cool more (ρ = 0.17, p < 10⁻¹³). |
| **Cool walking routes** | Over 200 station-to-destination pairs, the heat-aware route is 4 % longer and on average 0.8 K cooler (up to 4.3 K). |
| **Long-term change (2000–2025)** | In every dry-season epoch since 2000, the city is 2–4 K cooler than its rural ring by day. |

## 2. Validation (no field campaign)

| Check | Result |
|---|---|
| LST: our single-channel RTE vs USGS ST (116 scenes) | bias **+0.12 K**, RMSE **0.94 K** |
| Mono-window / split-window vs USGS | RMSE 2.73 K / 2.35 K (ours is the most accurate) |
| Large-lake check (known emissivity) | Water LST is within **+0.6 K** of ERA5 air temperature (median of 116 scenes). Ours vs USGS over water: −0.01 K. |
| Same-day MODIS Terra (119 pairs) | spatial r 0.71. Landsat reads ~3.7 K warmer, and the USGS product shows the same offset (+4.2 K), so this is a sensor/emissivity difference, not a retrieval error. |
| ECOSTRESS (same date, ≥2.3 h apart) | pattern r 0.67, anomaly RMSE 1.8 K |
| LULC, consensus test labels | SVM OA 96.2 % (optimistic) |
| **LULC, independent 545-point VHR sample (AI-assisted, blind)** | SVM **OA 70.6 %**, κ 0.62. On the 370 unambiguous points: **81.4 %**. Main error: "low vegetation" mapped where trees or scrub are present. |
| LULC vs WorldCover / Esri / Bhuvan | 70 % / 67 % / 44 % agreement (crosswalk-limited) |
| LCZ CNN (SSL4EO foundation model) | OA 0.90, OA_BU 0.99, κ 0.86. Sentinel-1 features raise RF OA from 0.88 to 0.93. Agreement with the global LCZ map: 31 %. |
| GRASS vs numba morphology | SVF r = 0.999 (RMSE 0.011); shadow agreement 1.0 |

## 3. Deliverables index

| Deliverable | Location |
|---|---|
| Course report (PDF + LaTeX) | `reports/report/ThermOS_AI_Report.pdf` |
| IGARSS 2027 4-page paper (PDF + LaTeX) | `reports/paper_igarss/ThermOS_IGARSS2027.pdf` |
| Slides (short, 15 slides) | `reports/slides/ThermOS_AI_Slides.pptx` |
| Viva deck (13 slides, plain words; notes = script + likely TA questions; also copied to `../GIS_Presentation.pptx`) | `reports/slides/ThermOS_AI_Viva.pptx` (generator `reports/slides/build/build_deck_viva.js`) |
| Full 15-minute presentation (23 slides + 5 backup, timed speaker notes) | `reports/slides/ThermOS_AI_Presentation_15min.pptx` (generator `reports/slides/build/build_deck_full.js`) |
| Viva Q&A sheet | `docs/VIVA_QA.md` |
| README (how to run, data licences) | `README.md` |
| Figures (17) | `reports/figures/` |
| Tables (86) | `reports/tables/` |
| QGIS project, 14 print layouts, 369-ward atlas | `qgis/thermos.qgz`, `outputs/maps/*.pdf|png`, `outputs/maps/atlas_ward_profiles.pdf` |
| Website (10 pages + Ask ThermOS, full glossary; ward "Improve this ward" simulator: choose trees / m² of cool roof / ha of lake or a budget → day & night ward temperature before→after, local cooling, hectares cooled, people benefiting incl. children & elderly, neighbouring wards, CO₂, A/C savings, cooling map) | `bin/web` → http://localhost:8000 |
| REST API | same server → http://localhost:8000/docs |
| 10 m LST maps (day, night, uncertainty) | `/home/rohith/thermos-data/processed/lst10/` |
| Vector outputs (plan, HVI wards, routes) | `outputs/vectors/` |
| 3-D city view | `outputs/3d_city_view.html` |
| Field kit (E1) | `outputs/field_kit/` |
| Dataset release (E16, Zenodo-ready) | `outputs/release/ThermOS-BLR_v1.zip` |
| LULC validation sample + VHR chips | `reports/validation/` |
| Code, tests, CI, Docker | `src/`, `scripts/`, `tests/`, `.github/workflows/ci.yml`, `Dockerfile` |
