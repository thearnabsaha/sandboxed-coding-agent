#!/usr/bin/env bash
# Rebuild the project venv after a box reset (D15/D16). Path is fixed by eval/swebench.py (ROOT/.venv).
set -euo pipefail
cd "$(dirname "$0")/.."
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt
.venv/bin/python -m pytest -q tests | tail -n1
