#!/usr/bin/env bash
# One-shot: refresh data, compute decision, show guard status.
# Usage: bash /workspace/trader/run.sh [signals.py args, e.g. --cash 100 --equity 100 --tqqq-qty 0 --sqqq-qty 0
#        --qqq-last 680.1 --tqqq-bid 57.6 --tqqq-ask 57.65 --sqqq-bid 42.4 --sqqq-ask 42.45 --implied-move-pct 1.6]
set -u
cd "$(dirname "$0")"
PY=/workspace/venv/bin/python
# Self-heal after a box replacement wipes the venv (2026-11-30 retro); falls back to python3 if the rebuild fails.
bash ./setup_venv.sh --check >/dev/null 2>&1 || { echo "--- venv"; bash ./setup_venv.sh; }
[ -x "$PY" ] || PY=$(command -v python3)
echo "=== $(TZ=America/New_York date '+%a %Y-%m-%d %H:%M ET') ==="
echo "--- data";    timeout 120 $PY data.py || echo '{"data_ok": false, "error": "data.py failed/timed out - using cache"}'
echo "--- decision"; timeout 120 $PY signals.py --compact "$@" || echo '{"error": "signals.py failed - DO NOT TRADE on signals this run"}'
echo "--- guard";   $PY guard.py status
if [ -f alerts.jsonl ]; then echo "--- last alerts"; tail -n 3 alerts.jsonl; fi
