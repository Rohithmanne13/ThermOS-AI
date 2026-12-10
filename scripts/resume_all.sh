#!/usr/bin/env bash
# Resume every acquisition step after a WSL restart (all steps idempotent). Memory-safe ordering.
cd "$(dirname "$0")/.."
mkdir -p logs; D=/home/rohith/thermos-data
find $D -name "*.tmp.tif" -delete
pgrep -f "memguard.sh" >/dev/null || (setsid nohup scripts/memguard.sh 700 >/dev/null 2>&1 &)
nohup bin/tpy scripts/s02_ecostress.py 6 > logs/s02_ecostress.log 2>&1 &
nohup bash -c "bin/tpy scripts/s03_s2.py region; bin/tpy scripts/s03_s2.py region70; bin/tpy scripts/s03_s2.py city" > logs/s03_s2.log 2>&1 &
[ -f $D/processed/osm/drive.graphml ] || nohup bin/tpy scripts/s06_osm.py > logs/s06_osm.log 2>&1 &
nohup bash -c "[ -f $D/processed/static/canopy_region5.tif ] || GDAL_CACHEMAX=128 bin/tpy scripts/s05_static.py canopy > logs/s05_canopy.log 2>&1; GDAL_CACHEMAX=128 bin/tpy scripts/s01_landsat.py 4 > logs/s01_landsat.log 2>&1" > /dev/null 2>&1 &
echo resumed
