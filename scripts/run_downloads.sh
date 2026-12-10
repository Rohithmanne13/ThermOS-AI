#!/usr/bin/env bash
# Restartable acquisition launcher (every step skips outputs that already exist / resumes partial downloads).
cd "$(dirname "$0")/.."
mkdir -p logs
D=/home/rohith/thermos-data
find $D -name "*.tmp.tif" -delete
GDAL_CACHEMAX=128 nohup bin/tpy scripts/s01_landsat.py 4 > logs/s01_landsat.log 2>&1 &
nohup bin/tpy scripts/s02_ecostress.py 4 > logs/s02_ecostress.log 2>&1 &
nohup bin/tpy scripts/s03_s2.py region > logs/s03_s2_region.log 2>&1 &
nohup bin/tpy scripts/s04_modis.py 8day > logs/s04_modis.log 2>&1 &
[ -f $D/processed/osm/drive.graphml ] || nohup bin/tpy scripts/s06_osm.py > logs/s06_osm.log 2>&1 &
( cd $D/raw/canopy && for q in 123303310 123303312; do curl -s --retry 10 -C - -o $q.tif "https://dataforgood-fb-data.s3.amazonaws.com/forests/v1/alsgedi_global_v6_float/chm/$q.tif"; done; echo ok > _complete ) > /dev/null 2>&1 &
# WorldPop's server ignores HTTP range requests, so no resume: download to .part and rename when complete
WP=https://data.worldpop.org/GIS
[ -f $D/raw/worldpop/_complete ] || ( mkdir -p $D/raw/worldpop && cd $D/raw/worldpop && \
  { [ -f ind_pop_2025_CN_100m_R2025A_v1.tif ] || { curl -s --retry 10 -o p.part $WP/Population/Global_2015_2030/R2025A/2025/IND/v1/100m/constrained/ind_pop_2025_CN_100m_R2025A_v1.tif && mv p.part ind_pop_2025_CN_100m_R2025A_v1.tif; }; } && \
  for c in 00 01 60 65 70 75 80 85 90; do curl -s --retry 10 -o ind_t_${c}_2025_1km.tif $WP/AgeSex_structures/Global_2015_2030/R2025A/2025/IND/v1/1km_ua/constrained/ind_t_${c}_2025_CN_1km_R2025A_UA_v1.tif; done && \
  curl -s --retry 10 -o ind_pop_2025_1km_ua.tif $WP/Population/Global_2015_2030/R2025A/2025/IND/v1/1km_ua/constrained/ind_pop_2025_CN_1km_R2025A_UA_v1.tif && echo ok > _complete ) > /dev/null 2>&1 &
echo "launched"
