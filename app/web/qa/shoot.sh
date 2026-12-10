#!/usr/bin/env bash
# usage: shoot.sh <route> <name> [width] [height]
E="/mnt/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"
W=${3:-1440}; H=${4:-900}
timeout 120 "$E" --headless=new --disable-gpu --hide-scrollbars --window-size=$W,$H --virtual-time-budget=25000 \
  --user-data-dir='C:\Users\rohit\AppData\Local\Temp\thermos_qa' \
  --screenshot="C:\\Users\\rohit\\Downloads\\GIS_Project\\thermos-ai\\app\\web\\qa\\$2.png" "http://localhost:8000/#/$1" >/dev/null 2>&1
echo "$2 $(stat -c %s $2.png 2>/dev/null)"
