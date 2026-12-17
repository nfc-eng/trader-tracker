#!/usr/bin/env bash
# Recreate /workspace/venv if it is missing or broken (box replacements wipe it; 2026-11-30 ~12:25 ET).
# Safe to run any time: it only installs packages from requirements.txt. Never touches orders or state.
# Usage: bash /workspace/trader/setup_venv.sh [--check]   (--check: exit 0 if healthy, 1 if not; installs nothing)
set -u
cd "$(dirname "$0")"
VENV=${TRADER_VENV:-/workspace/venv}
ok() { [ -x "$VENV/bin/python" ] && "$VENV/bin/python" -c "import pandas, numpy, yfinance, requests" >/dev/null 2>&1; }
if ok; then
  [ "${1:-}" = "--check" ] || "$VENV/bin/python" -c "import pytest" >/dev/null 2>&1 || timeout 120 "$VENV/bin/python" -m pip install -q pytest
  echo '{"venv_ok": true}'; exit 0
fi
[ "${1:-}" = "--check" ] && { echo '{"venv_ok": false}'; exit 1; }
echo "venv missing/broken -> rebuilding $VENV" >&2
[ -x "$VENV/bin/python" ] || python3 -m venv "$VENV" || { echo '{"venv_ok": false, "error": "python3 -m venv failed"}'; exit 1; }
timeout 240 "$VENV/bin/python" -m pip install -q -r requirements.txt || { echo '{"venv_ok": false, "error": "pip install failed"}'; exit 1; }
ok && { echo '{"venv_ok": true, "rebuilt": true}'; exit 0; }
echo '{"venv_ok": false, "error": "imports still failing"}'; exit 1
