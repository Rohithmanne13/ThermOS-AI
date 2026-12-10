import streamlit as st

from common import page_setup, DATA

page_setup("Pipeline & data")
st.markdown("""
```
DATA (open, no paywalls) ─► cloud masking · atmospheric correction · co-registration ─► master grids (EPSG:32643; 5/10/70/100 m, 1 km)
   │
   ├─ O1  LULC: RF · SVM · U-Net · MLC · Hybrid Bayesian Classifier      LCZ: rule-based TAs · RF (WUDAPT-style) · ResNet-18 CNN
   ├─ O2  LST: USGS ST · single-channel RTE (own emissivity) · mono-window · split-window (GEE)  ─►  guided SR (ResNet / SwinIR)
   │         day 1 km→100 m (train) → 100 m→10 m ; night 490 m→70 m (train) → 70 m→10 m      ─►  SUHI (3 definitions) · UTFVI
   ├─ 3-D GRASS GIS: r.skyview · r.sunmask (overpass sun angles) · r.sun morning irradiance ; Open Buildings 2.5D + Meta canopy
   ├─ P8  Moran's I · LISA · Gi* (FDR) · bivariate LISA · correlogram · variogram · MAUP (wards / 500 m / H3)
   ├─ O3  OLS · GWR · MGWR vs RF · XGBoost (Optuna, spatial block CV) ─► SHAP (global, grouped, interactions, maps, thresholds)
   ├─ O4  dasymetric WorldPop 2025 · AHP / equal / PCA weighting · Monte-Carlo rank uncertainty · Sobol
   └─ O5  feasible sites ─► counterfactual ΔLST (spill-over) ─► ILP (HiGHS) · greedy · NSGA-II ─► plan, Pareto, budget curve
                                                               └─ validation: area of applicability · natural experiment 2016→2024
```
""")
st.subheader("Datasets")
st.markdown("""
| Dataset | Use | Access |
|---|---|---|
| Landsat 8/9 Collection-2 L2 (incl. TRAD/URAD/DRAD/ATRAN) | LST, LULC (30 m), SR training | Microsoft Planetary Computer STAC |
| Sentinel-2 L2A | 10 m composites, indices, albedo, SR guidance | Planetary Computer |
| MODIS MOD11A2/MYD11A2 v061 | 2003–2025 day/night SUHI climatology & trends | Planetary Computer |
| ECOSTRESS ECO_L2T_LSTE v002 (70 m) | night LST, night SR, cross-scale test | NASA LP DAAC (Earthdata) |
| Google Open Buildings 2.5D Temporal (2016, 2023) | heights, volume, SVF/shadows | Google Cloud Storage |
| Meta/WRI 1 m canopy height | canopy cover/height | AWS open data |
| ESA WorldCover 2020/2021, Esri 10 m LULC | reference labels, fractions | Planetary Computer |
| WorldPop R2025A (100 m, 1 km age structures) | population, under-5, 65+ | WorldPop |
| Census 2011 ward population / SC / ST | via GBA delimitation layer | OpenCity (Bharatlas mirror) |
| ERA5-Land / ERA5 | air temperature, water vapour | Open-Meteo archive |
| OpenStreetMap | parks, lakes, land use, roads, health care, stations | Overpass |
| GBA 369 wards (2025) & BBMP 198 wards | reporting units | OpenCity / DataMeet |
| Copernicus DEM GLO-30, JRC Global Surface Water | terrain, lake history | Planetary Computer |
| NRSC Bhuvan KA_LULC | independent consistency check | Bhuvan WMS |
""")
p = DATA / "tables" / "data_inventory.csv"
if p.exists():
    import pandas as pd
    st.dataframe(pd.read_csv(p), hide_index=True)
