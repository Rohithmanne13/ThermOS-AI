# ThermOS AI — build status (final, 27 Nov 2026)

**All work is complete.** The pipeline ran 49 of 49 steps (`logs/pipeline.log`: PIPELINE COMPLETE). All 12 unit tests pass. All 11 dashboard pages load, and the API was tested.
Results and the deliverables index are in `docs/RESULTS.md`.

## Parts (plan P0–P14) — all ✅
P0 environment and grids · P1 acquisition (Landsat 116, ECOSTRESS 184, MODIS 2003–25, S2, Open Buildings, canopy, WorldPop, OSM, ERA5, GEE)
· P2 pre-processing · P3 LULC (RF/SVM/MLC/HBC/U-Net) · P4 LCZ (rules/RF/CNN incl. SSL4EO) · P5 LST retrieval, composites, MODIS climatology,
ECOSTRESS night · P6 10 m super-resolution (day and night, 6 baselines, ablations) · P7 GRASS 3-D morphology · P8 SUHI/UTFVI
· P9 spatial statistics · P10 drivers (OLS/GWR/MGWR/XGBoost/SHAP/GeoShapley) · P11 HVI · P12 dashboard + API · P13 scenarios and optimisation
· P14 QGIS layouts and atlas, report, paper, slides

## Extensions — all ✅
E1 field kit · E4 2000–2025 change · E7 foundation-model LCZ · E11 cool routes · E12 park/lake cooling · E13 air temperature
· E14 cooling energy · E16 dataset release · E17 Ask ThermOS (keyword mode; no API key) · E18 Sentinel-1 · 3-D city view · all others listed in the plan

## Validation (no human tasks, per user decision)
- LULC: 545-point stratified sample photo-interpreted blind by Claude from Esri VHR chips (`reports/validation/`, disclosed as AI-assisted),
  plus agreement with WorldCover, Esri, Dynamic World and Bhuvan.
- LST: USGS ST, mono-window and split-window comparison; same-day MODIS; same-date ECOSTRESS; large-lake physical check.

## Fixes made during the final run (for the record)
- ERA5 time interpolation in s10/s09 compared µs with ns timestamps, so it returned a constant value. Fixed. Mono-window corrected exactly (`s10c`); split-window re-run.
- Memory: LCZ CNN, SR inference (memmaps), plan candidates and spatial statistics were all made to fit in 8 GB.
- MGWR runs at 1 km (798 cells); the lake effect enters as log distance to water.
- Benefits unit-index bug in s23; E12 night cooling metric; E14 shortwave from Open-Meteo; E4 phenology-matched scenes.
- QGIS: footer, legend, layer order; API/dashboard ILP fallback (LP relaxation) with a bounded problem size.

- 2026-11-27: intervention sites re-derived at exact 10 m feasibility (buildings, all streets/footpaths, water & lake footprints, airfields, rail, pitches, playgrounds, farmland excluded; every rule checked on VHR imagery). Plan re-optimised: 2,519 sites, 7.8x random. No open former lake bed remains inside the wards.
- 2026-11-27: ward page "Improve this ward": user-chosen amounts (trees, m² cool roof, ha lake) or budget → joint model re-prediction (api/simulate.py) with full impact metrics and day/night cooling map.
