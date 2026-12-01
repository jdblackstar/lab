#!/usr/bin/env bash
# Run pytest in every lab environment and shared package that defines pyproject.toml
# and a tests/ tree. Add new ones under environments/<name>/ or packages/<name>/ with
# tests/; no workflow edit required.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

shopt -s nullglob
any=0
for env_dir in environments/*/ packages/*/; do
  [[ -f "${env_dir}pyproject.toml" ]] || continue
  [[ -d "${env_dir}tests" ]] || continue
  any=1
  echo "==> pytest ${env_dir%/}"
  (cd "$env_dir" && uv -q sync --extra dev && uv run pytest tests/ -q)
done
shopt -u nullglob

if [[ "$any" -eq 0 ]]; then
  echo "No environments with pyproject.toml + tests/ found; nothing to run." >&2
  exit 1
fi
