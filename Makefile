# ThermOS AI — reproducible pipeline. Every target is idempotent (outputs that exist are skipped/overwritten safely).
PY := bin/tpy
QPY := bin/qpy

.PHONY: all data features lulc lcz lst sr heat stats drivers hvi plan app maps paper test clean-tiles

all: data lst features lulc lcz sr heat stats drivers hvi plan app maps

data:            ## P0–P1 acquisition (open data + Earthdata)
	$(PY) scripts/s00_aoi_grids.py
	$(PY) scripts/s01_landsat.py 4
	$(PY) scripts/s02_ecostress.py 6
	$(PY) scripts/s03_s2.py all
	$(PY) scripts/s04_modis.py 8day
	$(PY) scripts/s05_static.py worldcover esri dem jrc buildings canopy
	$(PY) scripts/s06_osm.py
	$(PY) scripts/s06b_osm_exclusions.py     # osm.gpkg 'no_go'
	$(PY) scripts/s06c_osm_network_layers.py  # osm.gpkg 'roads_drive', 'footpaths' (site feasibility)
	$(PY) scripts/s08_era5.py

lst:             ## P5 LST retrieval, composites, MODIS climatology, ECOSTRESS composites
	$(PY) scripts/s10_landsat_lst.py
	$(PY) scripts/s04_modis.py daily
	$(PY) scripts/s11_lst_composites.py
	$(PY) scripts/s12_modis_climatology.py
	$(PY) scripts/s13_ecostress_composites.py
	$(PY) scripts/s10b_lst_validation.py      # methods vs USGS, same-day MODIS/ECOSTRESS, lake check

features:        ## P7 3-D morphology (GRASS + numba) and feature stacks
	$(PY) scripts/s15_morphology.py dsm
	$(PY) scripts/s15_morphology.py svf
	$(PY) scripts/s15_morphology.py grass
	$(PY) scripts/s15_morphology.py check
	$(PY) scripts/s14_features.py all

lulc:            ## P3 LULC (RF, SVM, MLC, HBC, U-Net) + accuracy
	$(PY) scripts/s16_lulc.py all
	$(PY) scripts/s16b_vhr_chips.py fetch && $(PY) scripts/s16b_vhr_chips.py sheets   # VHR chips for photo-interpretation
	$(PY) scripts/s16_lulc.py human          # accuracy vs reports/validation/lulc_validation_points.csv label_final

lcz:             ## P4 LCZ (rule-based TAs, RF, CNN) + plausibility
	$(PY) scripts/s17_lcz.py all

sr:              ## P6 guided thermal super-resolution (train, evaluate, infer)
	$(PY) scripts/s18_sr.py build day
	$(PY) scripts/s18_sr.py build night
	$(PY) scripts/s18_sr.py train day resnet
	$(PY) scripts/s18_sr.py train day swinir --iters 2500
	$(PY) scripts/s18_sr.py train day resnet --drop3d --iters 2000
	$(PY) scripts/s18_sr.py train day resnet --nophys --iters 2000
	$(PY) scripts/s18_sr.py train day resnet --seed 1 --iters 2000
	$(PY) scripts/s18_sr.py train night resnet
	$(PY) scripts/s18_sr.py eval day
	$(PY) scripts/s18_sr.py eval night
	$(PY) scripts/s18_sr.py infer day
	$(PY) scripts/s18_sr.py infer night
	$(PY) scripts/s18_sr.py crossscale

heat:            ## P6.5–6.6 SUHI + UTFVI
	$(PY) scripts/s19_heat.py

stats:           ## P8 spatial autocorrelation
	$(PY) scripts/s20_spatial_stats.py

drivers:         ## P9 OLS/GWR/MGWR vs XGBoost + SHAP
	$(PY) scripts/s21_drivers.py all

hvi:             ## P10 heat-vulnerability index
	$(PY) scripts/s22_hvi.py

plan:            ## P11 counterfactuals + optimisation + natural experiment
	$(PY) scripts/s23_scenarios.py all

app:             ## P12 dashboard data + run
	$(PY) scripts/s26_app_data.py
	$(PY) scripts/s26b_ward_insights.py   # ward effects, improvement options, lakes & parks layer

maps:            ## P13 publication figures + QGIS layouts/atlas
	$(PY) scripts/s27_figures.py
	$(QPY) scripts/s28_qgis.py

gee:             ## optional Earth Engine extras (needs `earthengine authenticate`)
	$(PY) scripts/s09_gee_optional.py all

serve:
	bin/web    # website + API on http://localhost:8000

api:
	$(PY) -m uvicorn api.main:app --port 8000

test:
	$(PY) -m pytest -q tests
