# Recovery / picking up from scratch

This folder is a partial backup of `/workspace/trader`, the TQQQ/SQQQ trading toolkit. It lives in the public `nfc-eng/trader-tracker` repo and is kept out of the Vercel deployment by the root `.vercelignore`.

Restore it to `/workspace/trader` and rebuild the environment:

```
git clone https://github.com/nfc-eng/trader-tracker.git /tmp/trader-tracker
cp -a /tmp/trader-tracker/trader /workspace/trader
cd /workspace/trader
bash setup_venv.sh                              # creates /workspace/venv from requirements.txt
/workspace/venv/bin/python -m pytest -q tests   # needs the files listed below, which are not in this backup
bash run.sh                                     # refresh data, compute a decision, show guard status
```

## Not in this backup

Because this repo is public, files that hold the account number, cash or buying power figures, order IDs or raw broker responses were left out:

- `config.json`: account, allowlist and hard limits used by `guard.py`. Guard and the engine will not run correctly without it.
- `state.json`: guard state (paused flag, day counters, open sell-stops, recorded fills).
- `trades.jsonl` and `alerts.jsonl`: fill history and alerts.
- `log.md`: run log.
- `README.md` and `checklist.md`: toolkit overview and the 5-minute procedure.
- The daily and weekly files in `retro/`. `retro/index.md`, `retro/backlog.md` and `retro/changes.md` are included.
- Tests that use account or cash fixtures: `tests/test_guard.py`, `tests/test_premarket.py`, `tests/test_signals.py`, `tests/test_sources.py`, `tests/test_why.py`.

Also left out, because runs recreate them: `data_cache/`, `data_archive/`, `tmp/`, `research/tmp/`, `last_*.json`, `order_*.json`, `why_*.json`, `tmp_*`, `exit_why.json` and `__pycache__/`.

Before trading after a restore, rebuild `config.json` and `state.json`, and check them against the live account positions and open orders.
