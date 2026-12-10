#!/usr/bin/env bash
# wait for the buildings job, then canopy (memory-heavy, sequential), then resume Landsat
cd "$(dirname "$0")/.."
while pgrep -f "^/home/rohith/micromamba/envs/thermos/bin/python scripts/s05_static.py buildings" > /dev/null; do sleep 15; done
echo "$(date) buildings finished" >> logs/queue.log
[ -f /home/rohith/thermos-data/processed/static/canopy_region5.tif ] || GDAL_CACHEMAX=128 bin/tpy scripts/s05_static.py canopy > logs/s05_canopy.log 2>&1
echo "$(date) canopy finished" >> logs/queue.log
GDAL_CACHEMAX=128 bin/tpy scripts/s01_landsat.py 4 > logs/s01_landsat.log 2>&1
echo "$(date) landsat finished" >> logs/queue.log
