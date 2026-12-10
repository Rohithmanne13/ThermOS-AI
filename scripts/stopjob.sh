#!/usr/bin/env bash
# stop a ThermOS python job by script-name fragment without matching the calling shell
frag="$1"
for pid in $(pgrep -f "^/home/rohith/micromamba/envs/thermos/bin/python scripts/"); do
  if ps -o args= -p "$pid" | grep -q -- "$frag"; then kill "$pid" && echo "stopped $pid ($(ps -o args= -p $pid 2>/dev/null | cut -c1-80))"; fi
done
