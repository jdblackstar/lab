#!/usr/bin/env bash
# Run pytest in every lab environment and shared package that defines pyproject.toml
# and a tests/ tree. Add new ones under environments/<name>/ or packages/<name>/ with
# tests/; no workflow edit required.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

shopt -s nullglob
any=0
fail=0
for env_dir in environments/*/ packages/*/; do
  [[ -f "${env_dir}pyproject.toml" ]] || continue
  [[ -d "${env_dir}tests" ]] || continue
  any=1
  echo "==> pytest ${env_dir%/}"
  if (cd "$env_dir" && uv sync --extra dev); then
    if (cd "$env_dir" && uv run pytest tests/ -ra); then
      echo "PASS ${env_dir%/}"
    else
      echo "FAILED pytest ${env_dir%/}"
      fail=1
    fi
  else
    echo "FAILED sync ${env_dir%/}"
    fail=1
  fi
done
shopt -u nullglob

if [[ "$any" -eq 0 ]]; then
  echo "No environments with pyproject.toml + tests/ found; nothing to run." >&2
  exit 1
fi
if [[ "$fail" -ne 0 ]]; then
  echo "Some environments failed." >&2
  exit 1
fi
