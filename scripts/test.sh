#!/usr/bin/env bash
# Runs the tests. Arguments go to pytest, for example: scripts/test.sh tests/test_cli.py
set -euo pipefail
cd "$(dirname "$0")/.."

[ -x .venv/bin/pytest ] || scripts/setup.sh
exec .venv/bin/pytest "$@"
