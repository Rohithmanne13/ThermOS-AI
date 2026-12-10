# ThermOS AI — viva preparation (likely questions, short answers)

Numbers marked † come from `docs/RESULTS.md`, the final run summary. Quote them from there.

## A. Problem and scope
1. **What does ThermOS AI do, in one sentence?**
   It maps day and night land-surface temperature in Bengaluru at 10 m, explains what drives it, finds who is most vulnerable, and picks the
   cooling interventions that give the most cooling per rupee under a budget and an equity constraint.
2. **Why Bengaluru?**
   It is a fast-growing tropical highland city with ~200 lakes and rapid loss of trees and lakes. Daytime surface heat there is unusual: MODIS
   shows a daytime *cool* island in pre-monsoon (dry rural surroundings), but a clear night-time heat island (+2.3 K) that grows +0.46 K/decade.
3. **Why 10 m?**
   Interventions (a row of trees, a roof, a lakeside park) act at street and building scale. Landsat's 100 m thermal band, resampled to 30 m, blurs them.
4. **LST vs air temperature?**
   LST is the skin temperature of the surface seen by the sensor; air temperature is measured at 2 m. They are related but not the same. We
   estimate air temperature and heat index separately (E13), using ERA5 and LST, and we never present LST as air temperature.

## B. Data
5. **Which sensors and why?**
   - Landsat 8/9 TIRS: the best day thermal resolution with a long record.
   - ECOSTRESS: night and morning overpasses at 70 m, which Landsat cannot give.
   - MODIS: daily, 20-year context and same-day validation.
   - Sentinel-2: 10 m guidance for super-resolution.
   - Open Buildings 2.5D and Meta canopy height: 3-D form.
6. **How many scenes?**
   116 usable Landsat scenes (2014–2025, 30 rejected for cloud), 184 ECOSTRESS overpasses (51 night), and 2,090 MODIS 8-day observations.
7. **How did you handle clouds?**
   - Landsat: QA_PIXEL bits plus a city-clear fraction threshold.
   - Sentinel-2: SCL classes 0/1/3/8/9/10, with a median composite.
   - ECOSTRESS: the cloud mask plus a ≥60 % clear filter.
   - MODIS: mandatory QC = good.
8. **Why so many grids?**
   Every product is warped once onto a master grid (EPSG:32643: 10/30/70/100/1000 m, nested where possible), so all layers are pixel-aligned
   and aggregation is exact area-weighting.

## C. LST retrieval
9. **How is LST retrieved?**
   - Single-channel radiative-transfer equation with the USGS atmospheric parameters (τ, L↑, L↓) and our own NDVI-threshold emissivity.
   - Also mono-window, and split-window (B10/B11, Jiménez-Muñoz 2014) through GEE.
10. **How do you know it is right without field data?**
   - Against USGS ST over 116 scenes: bias ≈ 0.1 K, RMSE ≈ 0.9 K.
   - Lake check: water has known emissivity, and water LST sits within ~0.6 K of ERA5 air temperature (median of 116 scenes). Ours vs USGS over water: −0.01 K.
   - Same-day MODIS Terra comparison†.
   - ECOSTRESS: spatial-pattern agreement (r ≈ 0.67 for the 2–5 h pairs). There are no simultaneous pairs, so absolute bias is not interpretable.
11. **What are SUHI and UTFVI?**
   - SUHI intensity = urban minus rural LST. We report several definitions (rural ring, non-urban LCZ D, water excluded) because the number depends on the definition.
   - UTFVI = (Ts − Tmean)/Ts, in kelvin; it gives ecological-evaluation classes.

## D. Super-resolution (the core GeoAI contribution)
12. **How do you train a model to make 10 m LST when no 10 m LST exists?**
   - Wald's protocol: degrade Landsat 100 m LST to 1 km and train the network to recover 100 m, guided by 100 m Sentinel-2 / 3-D features.
   - Then apply the same scale ratio (10×) from 100 m to 10 m with 10 m guidance.
   - Night: ECOSTRESS 490 m → 70 m, then 70 m → 10 m.
13. **Architecture?**
   - A guided residual CNN (1.23 M parameters) that takes the bicubic LST plus 19 guidance channels.
   - A SwinIR-light transformer variant.
   - Loss: L1 + 0.2(1−SSIM) + 0.5 × physical consistency (the block-mean of the output must equal the coarse LST).
   - Inference: iterative back-projection enforces that consistency exactly.
14. **Results?**
   - Day spatial hold-out: SwinIR RMSE 0.86 K and ResNet ensemble 0.86 K, vs bicubic 1.69 K, TsHARP 1.40 K, RF 1.36 K, ATPRK 1.65 K, DisTrad 1.88 K.
   - All differences vs bicubic are significant (Wilcoxon). R² rises from 0.52 to 0.87.
   - Night: ResNet 0.57 K vs bicubic 0.59 K (small gain, because night LST is smooth).
15. **Ablations?**
   - Removing 3-D features worsens RMSE (0.87 → 0.91 K).
   - Removing the physics-consistency loss: 0.87 K vs 0.87 K (small effect in training, but it guarantees energy conservation at inference).
   - Seeds 0/1/2 give a 0.87–0.89 K spread.
16. **Scale-transfer assumption?**
   Wald's protocol assumes the relationship learned from 1 km→100 m holds at 100 m→10 m. We test it in two ways:
   - Cross-scale: the day model applied to ECOSTRESS 700 m → 70 m.
   - Cross-sensor: same-day ECOSTRESS vs super-resolved Landsat.
   We report the uncertainty (ensemble SD map) and do not claim exact 10 m truth.

## E. LULC and LCZ
17. **Classifiers?**
   RF, SVM (RBF), Gaussian MLC, the Hybrid Bayesian Classifier (MLC with pixel-wise priors from FCLS unmixing of Landsat), and a U-Net (ResNet-34).
18. **Accuracy?**
   - Consensus test labels (disjoint 2 km blocks): SVM 96.2 %, HBC 96.0 %, MLC 95.8 %, U-Net 89.0 %, RF 87.4 %.
   - Independent 545-point stratified sample photo-interpreted blind from ~0.6 m imagery: SVM OA 70.6 % (κ 0.62), 81.4 % on the 370 unambiguous points.
   - The main confusion is mapped "low vegetation" that is actually tree canopy or scrub.
   - We report both, and the Olofsson area-adjusted estimates.
19. **Who labelled the validation points?**
   An AI model (Claude), blind to the map label, from Esri World Imagery chips. This is disclosed as AI-assisted. The labelling page and field kit
   let a person re-label or field-check every point.
20. **What are LCZs?**
   Stewart & Oke's 17 Local Climate Zones (compact high-rise … water). We mapped them with WUDAPT-style training areas and RF (25 bootstrap
   runs), and with a CNN on Sentinel-2 (+3-D) patches. The SSL4EO-pretrained foundation model performed best (OA 0.90, OA_BU 0.99).
   We check plausibility against S&O Table 3 property ranges.

## F. 3-D morphology (GRASS GIS)
21. **Why GRASS?**
   - It provides tested raster algorithms: `r.horizon` for horizon angles, giving sky-view factor = 1 − mean(sin γ) over 16 directions; `r.sunmask` for shadows; `r.sun` for irradiance.
   - We replicated the SVF and shadows in numba for speed. The numba version agrees with GRASS: SVF r = 0.999, shadow agreement 1.0.
22. **Why does SVF matter?**
   Low SVF traps long-wave radiation at night (warmer nights) but shades streets by day. It is a key 3-D driver.

## G. Spatial statistics and drivers
23. **Why Moran's I / LISA / Gi\*?**
   To show that heat is spatially clustered (not random), and to locate statistically significant hot-spots (Gi\* with FDR correction).
24. **What is MAUP and how did you handle it?**
   The Modifiable Areal Unit Problem: results change with zoning and scale. We repeat Moran's I, LISA and Gi\* on three zonings: the 369 wards, a 500 m grid (2,861 cells) and H3 resolution-9 hexagons (6,631), and fit MGWR on both wards and a 1 km grid. Night Moran's I is 0.74 / 0.83 / 0.90 on the three zonings, so clustering is robust, but only 395 of the 1,214 fine-scale (H3) night hot-spot hexes fall inside ward-level hot-spot clusters: ward maps hide much of the fine-scale pattern.
25. **Why GWR/MGWR?**
   OLS assumes one global relationship. MGWR lets each driver have its own spatial bandwidth (local vs regional effects).
26. **Why XGBoost + SHAP if you already have MGWR?**
   XGBoost captures non-linearities and interactions; SHAP gives per-pixel additive attributions. We use spatial-block CV (no leakage),
   ALE for effect shapes, piecewise regression for thresholds (e.g., a canopy cover above which cooling saturates), and GeoShapley for location effects.
27. **What is the AOA?**
   Area of Applicability (Meyer & Pebesma). It flags pixels whose feature combination lies outside the training data, where predictions should not be trusted.
28. **Main drivers?†**
   By day (mean |SHAP|): NDBI, imperviousness, canopy cover within 300 m and NDVI, then building plan fraction and sky-view factor. Cooling sets in above NDVI ≈ 0.20, and the imperviousness effect changes slope at 0.66.
   At night: building plan fraction, elevation and albedo, then MNDWI, topographic position and building volume — stored heat in the built mass and cold-air drainage to low ground. The night model is weaker (spatial-CV R² 0.52 vs 0.82 by day).

## H. Vulnerability and planning
29. **How is HVI built?**
   - Three dimensions: exposure (LST day/night), sensitivity (population density, elderly/young proxies) and adaptive capacity (canopy, hospital access, water).
   - Population is dasymetric (WorldPop × built-up).
   - Weights: AHP, equal and PCA. Uncertainty: Dirichlet Monte-Carlo, with Sobol indices for weight sensitivity.
30. **How do you choose interventions?**
   - Candidates are exact 10 m feasible pixels: trees only on open grassy ground (never on buildings, roads, footpaths, water, lake beds, playgrounds, airfields, rail or farmland); cool roofs only on mapped building roofs (Open Buildings); lake restoration only on former lake bed (JRC) that is still empty land ≥ 0.25 ha. Costs: ₹133/m² canopy, ₹300/m² roof, ₹50 lakh/ha lake.
   - Inside the 369 wards no former lake bed is still open land (it is built over or paved), so the site says lake expansion is not possible there — rather than drawing lakes on roads or houses.
   - Cooling benefits come from re-running the trained driver model on modified features (a counterfactual).
   - Integer linear programming (HiGHS; a multiple-choice knapsack, at most one level per site) maximises vulnerability-weighted cooling, Σ pop × HVI × (0.6 ΔT night + 0.4 ΔT day), under budgets of ₹10–250 crore. Equity is a **constraint**, not a weight: at least 40 % of the spend must go to the most vulnerable fifth of wards. It costs only 0.25 % of total benefit at ₹50 crore.
   - NSGA-II gives the day–night cooling Pareto front; greedy benefit/cost is a baseline (2.3 % below the ILP).
31. **Is the counterfactual causal?**
   No. It is model-based. As a sanity check we ran a *natural experiment*: for the 13,171 100 m cells whose land cover really changed between 2016/17 and 2023/25, the model's predicted LST change is compared with the observed change.
   The pattern agrees (r = 0.73, 72 % sign agreement, slope 0.80), but the model over-predicts the size: mean predicted −0.80 K vs observed −0.16 K. So treat absolute cooling numbers as upper-end estimates. The model was also trained on the 2023/25 data it is checked against, so this is supporting evidence, not proof.

## I. Systems
32. **What is in the web application?**
   A FastAPI back end with a MapLibre GL + Chart.js front end (`bin/web`, http://localhost:8000), with pre-rendered XYZ tiles. Eleven pages: Overview, Heat map (day/night, land cover, city form, swipe comparison), Hotspots, Ward report, Causes of heat, Who is at risk (live HVI re-weighting), How accurate?, Cooling planner (live city-wide ILP for any budget, equity share and mix, with the chosen 10 m sites), Ask ThermOS, Help validate (labelling) and About & data.
   The API also has `/wards`, `/simulate` and `/api/ward/{id}/simulate|plan|capacity`. Publication maps are QGIS print layouts, plus a 369-ward atlas. The older Streamlit prototype (`app/Home.py`) is kept for reference only.
32b. **How does the "Improve this ward" simulator work?**
   The user picks trees, m² of cool roof or ha of lake restoration (or asks for the best mix for a budget, a ward-level ILP). The amount is placed on the ward's feasible 10 m sites, best cells first by predicted cooling per rupee. The 100 m feature grids are changed exactly as in the city plan (canopy, imperviousness, NDVI/NDBI/SVF, albedo, water and the 300/500 m focal features), and the day and night XGBoost models re-predict every cell within 600 m of the ward together, so spill-over into neighbours is included and effects are not just added up.
   It reports the ward-mean day/night change, strongest local cooling, hectares cooled by ≥ 0.1/0.5/1 K, residents in cooled cells (children < 5, people 65+), neighbouring wards that benefit, cost, CO₂ uptake (21 kg/tree/yr) and A/C electricity saved (reflected solar × 0.12 roof transmission ÷ COP 3).
   Example: in the most vulnerable ward (Nele Maheshwaramma Temple, HVI rank 1) only 184 trees fit, so the best ₹50 lakh mix is 125 trees + ~15,000 m² of cool roof: −0.06 K by day and −0.13 K at night on the ward mean, up to −0.66 K locally at night.
   Limits: same models, so same caveats (correlational; magnitudes likely overstated, see Q31). If the data or models cannot load it shows an error, never placeholder numbers.
33. **Ask ThermOS?**
   Natural-language questions over the ward tables. It uses Claude text-to-SQL (DuckDB) when an API key is present, and a keyword mode otherwise (no key was used).
34. **Reproducibility?**
   A restartable pipeline (`scripts/run_pipeline.sh`, 49 steps with done-markers), a Makefile, 12 unit tests, fixed seeds (42), a Dockerfile for the website and an environment.yml. A CI workflow is written but has not run yet, because the project is not yet in a git repository.

## J. Limitations (say these before they ask)
- No field LST or air-temperature campaign; validation is cross-sensor plus physical checks.
- 10 m LST is a *statistical downscaling* constrained to conserve coarse-scale energy, not an observation.
- Landsat overpasses happen only at ~10:40 IST. Night maps come from ECOSTRESS, which has an irregular overpass time.
- The AI-assisted LULC labels are not expert or field labels. The low-vegetation and tree confusion lowers the independent accuracy to ~71 %.
- Intervention benefits are model-based (correlational), with uncertainty from the model ensemble.
- Population and vulnerability proxies are coarse (WorldPop, ward level), and the ward boundaries mix 2001/2011-era layers.
