#!/usr/bin/env bash
# Checks lint and formatting. With --fix, it corrects what it can.
set -euo pipefail
cd "$(dirname "$0")/.."

[ -x .venv/bin/ruff ] || scripts/setup.sh
if [ "${1:-}" = "--fix" ]; then
  .venv/bin/ruff check --fix .
  .venv/bin/ruff format .
else
  .venv/bin/ruff check .
  .venv/bin/ruff format --check .
fi
