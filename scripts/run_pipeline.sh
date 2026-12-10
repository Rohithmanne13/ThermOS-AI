#!/usr/bin/env bash
# Restartable end-to-end pipeline. Each step writes logs/done/<step>; finished steps are skipped on rerun.
# Stops at the first failing step (fix it, then rerun this script). Safe after a laptop/WSL restart.
cd "$(dirname "$0")/.."
mkdir -p logs/done
P=bin/tpy
step () {           # step <name> <command...>
  local n=$1; shift
  [ -f logs/done/$n ] && { echo "skip $n"; return 0; }
  echo "$(date '+%F %T') START $n" | tee -a logs/pipeline.log
  if "$@" > logs/step_$n.log 2>&1; then
    touch logs/done/$n; echo "$(date '+%F %T') DONE  $n" | tee -a logs/pipeline.log
  else
    echo "$(date '+%F %T') FAIL  $n (see logs/step_$n.log)" | tee -a logs/pipeline.log; exit 1
  fi
}
pgrep -f "^bash scripts/memguard.sh" >/dev/null || (setsid nohup scripts/memguard.sh 700 >/dev/null 2>&1 &)

step lst_retrieval      $P scripts/s10_landsat_lst.py
step lst_composites     $P scripts/s11_lst_composites.py
step eco_composites     $P scripts/s13_ecostress_composites.py
step grass_morph        $P scripts/s15_morphology.py grass
step svf_check          $P scripts/s15_morphology.py check
for g in city100 city70 region70 region100 city10; do step static_$g $P scripts/s14_features.py static $g; done
step s2_rebuild         bash -c "bin/tpy scripts/s03_s2.py city && bin/tpy scripts/s03_s2.py region"
for g in region100 region70 city10 city100 city70; do step spec_$g $P scripts/s14_features.py spec $g; done
step lulc_prep          $P scripts/s16_lulc.py prep
step lulc_classic       $P scripts/s16_lulc.py classic
step lulc_unet          $P scripts/s16_lulc.py unet
step lulc_eval          $P scripts/s16_lulc.py eval
step lcz_rule           $P scripts/s17_lcz.py rule
step lcz_rf             $P scripts/s17_lcz.py rf
step lcz_cnn            $P scripts/s17_lcz.py cnn
step lcz_check          $P scripts/s17_lcz.py check
step sr_build_day       $P scripts/s18_sr.py build day
step sr_build_night     $P scripts/s18_sr.py build night
step sr_train_day       $P scripts/s18_sr.py train day resnet --iters 3000
step sr_train_night     $P scripts/s18_sr.py train night resnet --iters 3000
step sr_train_swinir    $P scripts/s18_sr.py train day swinir --iters 2500
step sr_train_no3d      $P scripts/s18_sr.py train day resnet --drop3d --iters 2000
step sr_train_nophys    $P scripts/s18_sr.py train day resnet --nophys --iters 2000
step sr_train_seed1     $P scripts/s18_sr.py train day resnet --seed 1 --iters 2000
step sr_train_seed2     $P scripts/s18_sr.py train day resnet --seed 2 --iters 2000
step sr_eval_day        $P scripts/s18_sr.py eval day
step sr_eval_night      $P scripts/s18_sr.py eval night
step sr_infer_day       $P scripts/s18_sr.py infer day
step sr_infer_night     $P scripts/s18_sr.py infer night
step sr_crossscale      $P scripts/s18_sr.py crossscale
step heat               $P scripts/s19_heat.py
step spatial_stats      $P scripts/s20_spatial_stats.py
step drivers_table      $P scripts/s21_drivers.py table
step drivers_ml         $P scripts/s21_drivers.py ml
step drivers_gwr        $P scripts/s21_drivers.py gwr
step drivers_shap       $P scripts/s21_drivers.py shap
step drivers_geoshap    $P scripts/s21_drivers.py geoshapley
step hvi                $P scripts/s22_hvi.py
step osm_network        $P scripts/s06c_osm_network_layers.py   # roads_drive + footpaths for feasibility (skips if present)
step plan_candidates    $P scripts/s23_scenarios.py candidates
step plan_benefits      $P scripts/s23_scenarios.py benefits
step plan_optimise      $P scripts/s23_scenarios.py optimise
step plan_nsga          $P scripts/s23_scenarios.py nsga
step plan_natural       $P scripts/s23_scenarios.py natural
step modis_daily        $P scripts/s04_modis.py daily
step gee_splitwindow    $P scripts/s09_gee_optional.py splitwindow
step gee_globallcz      $P scripts/s09_gee_optional.py globallcz
step ext_all            $P scripts/s24_extensions.py fieldkit timeseries routes cooling airtemp energy dataset s1 view3d
step app_data           $P scripts/s26_app_data.py
step figures            $P scripts/s27_figures.py
step qgis               bin/qpy scripts/s28_qgis.py
echo "$(date '+%F %T') PIPELINE COMPLETE" | tee -a logs/pipeline.log
