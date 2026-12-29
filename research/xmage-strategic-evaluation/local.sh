#!/usr/bin/env bash
# Run from the checked-out XMage project with its own pinned dependencies.
set -euo pipefail
study="$(cd "$(dirname "$0")" && pwd)"
env_dir="$(cd "$study/../../environments/xmage_poc" && pwd)"
export PYTHONPATH="$env_dir:$study/../../packages/ratings"
# A locked hsperfdata file can put a VM diagnostic on the JSON stdout channel.
export JAVA_TOOL_OPTIONS="${JAVA_TOOL_OPTIONS:--XX:ActiveProcessorCount=1 -XX:+UseSerialGC -XX:TieredStopAtLevel=1 -XX:-UsePerfData -Xmx512m}"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
mkdir -p "$study/private"
cd "$env_dir"
exec nice -n 12 .venv/bin/python -u "$study/$@"
