# ThermOS AI — explainable GeoAI for high-resolution urban heat mapping in Bengaluru

**DAS 703 Geographic Information Systems · IIIT Bangalore**
Manne Rohith Sai (BT2024144) · Sunnapu Suhith Reddy (BT2024066) · Attuluri Aakash (BT2024208) · Chandala Tharun Sai Pranav (BT2024168)

ThermOS AI maps land-surface temperature (LST) in Bengaluru at **10 m, by day and by night**. It explains *why*
places are hot (2-D and 3-D urban form, vegetation, water) and who is most exposed (heat-vulnerability index).
It then plans **where cooling interventions give the most benefit per rupee** (trees, cool roofs, lake restoration)
under a budget and an equity constraint. Everything runs from open data, and the full run is a single restartable pipeline.

> **Dataset:** the ThermOS-BLR v1 super-resolution benchmark (298 MB, CC BY 4.0) is on the
> [Releases page](https://github.com/Rohithmanne13/ThermOS-AI/releases/tag/data-v1.0) (not in the git tree).
>
> Final results, the deliverables index and the headline numbers are in [`docs/RESULTS.md`](docs/RESULTS.md)
> (generated at the end of the run). Build status is in [`docs/STATUS.md`](docs/STATUS.md).

---

## 1. Objectives (from the proposal) → where they are implemented

| # | Objective | Scripts | Main outputs |
|---|---|---|---|
| O1 | LULC (RF, SVM, MLC, Hybrid Bayesian, U-Net) and Local Climate Zones (rule-based, RF, CNN incl. SSL4EO foundation model) | `s16_lulc.py`, `s16b_vhr_chips.py`, `s17_lcz.py` | `processed/lulc/*.tif`, `processed/lcz/*.tif`, `reports/tables/lulc_*`, `lcz_*` |
| O2 | LST retrieval (single-channel RTE, mono-window, split-window), ECOSTRESS night LST, **guided deep super-resolution to 10 m**, SUHI/UTFVI | `s10`–`s13`, `s10b_lst_validation.py`, `s18_sr.py`, `s19_heat.py` | `processed/lst10/lst10_day_*.tif`, `lst10_night_*.tif`, `reports/tables/sr_*`, `lst_*` |
| — | 3-D morphology in **GRASS GIS** (sky-view factor `r.horizon`, shadows `r.sunmask`, irradiance `r.sun`) | `s15_morphology.py` | `processed/morph/*` |
| — | Spatial statistics (Moran's I, LISA, Gi*, bivariate LISA, MAUP, variograms) | `s20_spatial_stats.py` | `reports/tables/spatial_*` |
| O3 | Driver attribution: OLS → GWR/MGWR → XGBoost (spatial-block CV) → SHAP, ALE, thresholds, GeoShapley | `s21_drivers.py` | `reports/tables/drivers_*` |
| O4 | Heat-vulnerability index (dasymetric population, AHP/equal/PCA weights, Monte-Carlo + Sobol sensitivity) | `s22_hvi.py` | `reports/tables/hvi_*`, ward layer |
| O5 | Counterfactual cooling scenarios and optimisation (ILP, greedy, NSGA-II Pareto front), natural experiment; exact 10 m site feasibility; per-ward "what if" simulator (joint re-prediction with the heat models) | `s23_scenarios.py`, `api/simulate.py` | `reports/tables/plan_*` |
| — | Web-GIS website (MapLibre + Chart.js single-page app: 10 pages + *Ask ThermOS*, glossary of every abbreviation), REST API (FastAPI), QGIS print layouts + ward atlas | `app/web/`, `api/`, `s26`–`s28` | `outputs/` |
| E1–E18 | Extensions: field kit, 2000–2025 change, foundation model, cool walking routes, park/lake cooling distance, air temperature/heat index, cooling energy, dataset release, Sentinel-1, 3-D view | `s24_extensions.py` | `reports/tables/` (`cool_routes.csv`, `park_lake_cooling*.csv`, `airtemp_summary.json`, `lst_vs_airtemp.csv`, `energy_estimate.json`, `timeseries_2000_2025.csv`, `lulc_s1_added_value.json`), `outputs/` |

## 2. Quick start

```bash
# environments (micromamba/conda): thermos (Python 3.11 + GDAL + PyTorch), grass (GRASS 8.5), qgis (QGIS 3.44 LTR)
micromamba env create -f environment.yml
# open data needs no login; ECOSTRESS needs a free NASA Earthdata account in ~/.netrc;
# optional GEE products need `earthengine authenticate`

make all            # or the restartable runner (resumes after crashes / reboots):
scripts/run_pipeline.sh            # markers in logs/done/, per-step logs in logs/step_*.log
make test           # unit tests (tests/test_core.py)

# website (all pages + cooling planner + API) — one command
bin/web                                        # http://localhost:8000   (API docs: /docs)
# legacy Streamlit dashboard (optional): bin/tpy -m streamlit run app/Home.py
```

Launchers: `bin/tpy` (Python with `PYTHONPATH=src`), `bin/grassx` (GRASS), `bin/qpy` (PyQGIS).
The data root is set in `configs/project.yaml` (default `/home/rohith/thermos-data`); the `THERMOS_DATA` environment variable overrides it. Master grids (EPSG:32643) are in `configs/grids.json`.
Hardware used: 8 GB RAM WSL2 (7.6 GiB usable), RTX 3050 (6 GB). `scripts/memguard.sh` protects the VM when memory runs low.

## 3. Repository layout

```
configs/      project.yaml (AOI, seasons, Landsat path/row) · grids.json (master grids) · costs.yaml (intervention costs, budgets)
src/thermos/  config, rio (grid-exact I/O), io/ (STAC, Earthdata, S2), lst/, classify/ (LULC, LCZ, U-Net, accuracy),
              sr/ (models, baselines, pipeline), morph/ (numba SVF/shadow), stats/, viz/
scripts/      s00…s28 numbered pipeline steps (see table above) · run_pipeline.sh · memguard.sh
app/web/      website (HTML/CSS/JS: MapLibre maps, Chart.js) · app/ (legacy Streamlit) · api/ FastAPI backend
qgis/         QGIS styles, project, layouts and atlas
reports/      report/ (course report LaTeX + PDF) · paper_igarss/ (4-page IGARSS 2027 paper) · slides/ · figures/ · tables/ · validation/
docs/         STATUS.md · RESULTS.md · VIVA_QA.md
tests/        unit tests (a CI workflow, .github/workflows/ci.yml, exists locally but is not yet enabled on GitHub)
```

## 4. Data sources and licences

| Dataset | Use | Access | Licence |
|---|---|---|---|
| Landsat 8/9 Collection-2 L2 (USGS), path 144 row 51, 2014–2025 | day LST, reflectance | Microsoft Planetary Computer | public domain (USGS) |
| ECOSTRESS ECO_L2T_LSTE v002 (NASA JPL), 2018–2025 | night, morning and afternoon LST at 70 m | NASA Earthdata (CMR) | NASA open data |
| MODIS MOD11A2/MYD11A2, MOD11A1/MYD11A1 v061 | 2003–2025 SUHI climatology, same-day validation | Planetary Computer | NASA open data |
| Sentinel-2 L2A (Copernicus) | 10 m spectral guidance, LULC/LCZ | Planetary Computer | Copernicus open licence |
| Sentinel-1 RTC (Copernicus) | E18 radar features | Planetary Computer | Copernicus open licence |
| ESA WorldCover 2020/2021 | reference map, features | Planetary Computer | CC-BY 4.0 |
| Esri 10 m Annual LULC (Impact Observatory) | reference map | Planetary Computer | CC-BY 4.0 |
| Google Dynamic World, Cloud Score+ | reference map, cloud masking | Google Earth Engine | CC-BY 4.0 |
| Google Open Buildings 2.5D Temporal (2016, 2023) | building height and fraction (3-D form) | GCS public bucket | CC-BY 4.0 |
| Meta/WRI High-Resolution Canopy Height | tree canopy height and cover | AWS open data | CC-BY 4.0 |
| Copernicus DEM GLO-30 | terrain, TPI | Planetary Computer | Copernicus DEM licence (free) |
| JRC Global Surface Water | water occurrence, lake masks | Planetary Computer | free with attribution (EC JRC) |
| WorldPop R2025A 100 m | dasymetric population | data.worldpop.org | CC-BY 4.0 |
| OpenStreetMap | parks, water, land use, hospitals, street network | Overpass (mirror) | ODbL 1.0 |
| ERA5 / ERA5-Land via Open-Meteo | air temperature, humidity, radiation | open-meteo.com | CC-BY 4.0 (Copernicus) |
| GBA/BBMP ward boundaries (369 and 198 wards) | administrative units | Bharatlas mirror of OpenCity | ODbL |
| Bhuvan (NRSC) KA LULC 1:50k | consistency check only (WMS GetFeatureInfo) | bhuvan.nrsc.gov.in | NRSC terms (not redistributed) |
| Esri World Imagery | AI-assisted photo-interpretation of validation points | public tile service | Esri terms; chips are for validation only and **not redistributed** in the dataset release |

## 5. Validation (no field campaign; all disclosed)

- **LST retrieval**: our single-channel RTE vs the USGS ST product over 116 scenes (bias ≈ 0.1 K, RMSE ≈ 0.9 K). We also compared it with the mono-window
  and split-window methods; same-day MODIS Terra; ECOSTRESS (spatial-pattern agreement only, because no near-simultaneous pairs exist); and a
  **large-lake check** (water emissivity is known: water LST is within ≈0.6 K of ERA5 air temperature). See `reports/tables/lst_*`.
- **Super-resolution**: Wald's protocol with spatial and temporal hold-outs, six baselines, bootstrap CIs and Wilcoxon tests (`reports/tables/sr_*`).
- **LULC**: consensus test labels in disjoint 2 km blocks (optimistic), plus an **independent 545-point stratified sample photo-interpreted blind by
  an AI model (Claude Opus 5.5) from ~0.6 m Esri imagery** (`reports/validation/`, 175 points flagged as mixed). Olofsson area-adjusted
  estimates, McNemar tests, and agreement with WorldCover, Esri, Dynamic World and Bhuvan. The AI labels are not a substitute for expert or field labels.
  `app/pages/9_Validation_Labelling.py` and the field kit (`s24_extensions.py fieldkit`) let a person re-label or field-check the points.

## 6. Reproducibility notes

- Every step writes to fixed master grids, so all layers are pixel-aligned. Writes are atomic (tmp + rename), and restarts skip finished steps.
- Random seeds are fixed (`SEED = 42`). Spatial-block cross-validation is used throughout to avoid spatial leakage.
- *Ask ThermOS* uses Claude for text-to-SQL when `ANTHROPIC_API_KEY` is set, and a deterministic keyword mode otherwise (used here).

## 7. Licence and citation

Code: MIT (`LICENSE`). Derived data products: CC-BY 4.0, following the most restrictive input licence (ODbL for the OSM-derived vectors).
Please cite with `CITATION.cff`.
