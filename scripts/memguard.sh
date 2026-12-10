#!/usr/bin/env bash
# Memory watchdog: WSL has 7.7 GB; if MemAvailable drops below a threshold, terminate the largest ThermOS python
# job (all jobs are restartable / idempotent) instead of letting the whole WSL VM die.
LIMIT_MB=${1:-600}
LOG=$(dirname "$0")/../logs/memguard.log
while true; do
  avail=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
  if [ "$avail" -lt "$LIMIT_MB" ]; then
    pid=$(ps -eo pid,rss,args --sort=-rss | awk '/micromamba\/envs\/thermos\/bin\/python/ {print $1; exit}')
    if [ -n "$pid" ]; then
      echo "$(date '+%F %T') MemAvailable=${avail}MB -> SIGTERM $(ps -o args= -p $pid | cut -c1-120)" >> "$LOG"
      kill "$pid"; sleep 20
    fi
  fi
  sleep 3
done
