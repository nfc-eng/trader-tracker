# Improvement backlog (retro memory)
Ranked by expected $ impact x confidence. Status: untested / tested-rejected (numbers) / applied / reverted / deferred.
Backtest = 15m replay of live signals.decide, $100 start, 7 bp slippage, 59 sessions 2026-09-25 -> 2026-12-17 unless noted.
Current baseline (before 12/17 change): +10.31% / Sharpe 2.65 / MaxDD -3.25%. Halves split at 2026-11-05 (first half ends 11-04).
After 12/17 change (hold -0.20): +10.68% / Sharpe 2.75 / MaxDD -3.03%.
Scratch for 12/17 tests: /workspace/retro17/ (harness.py, runvar.py, mkvar*.py, variant copies v_*, equity curves eq_*.csv).

## Ranked list (after 2026-12-17 retro)
| # | Idea | Status | Evidence / numbers | Next step |
|---|---|---|---|---|
| 1 | No new regular-session tactical entries after 14:30 ET (late-entry cutoff) | tested 12/17: passes bar but small; deferred behind hold change | +10.52% / DD -3.25%; halves +$0.11 / +$0.21; with hold -0.20 combined +10.89% / DD -3.03%, halves +$0.34 / +$0.57; 3 bp +12.79, 10 bp +8.38, 15 bp +4.81 vs current 12.61/8.15/4.54. Only 3 replay days change (10/01 +0.12, 11/18 +0.07, 11/20 +0.01). Live 12/09 late SQQQ 15:20 lost ~-$1.25 | Re-test tomorrow on top; apply if it still clears alone and combined and more late-entry evidence appears |
| 2 | Wider exit hold band: hold -0.10 -> -0.20 | **applied 2026-12-17** | +10.68% / Sharpe 2.75 / DD -3.03%; halves +$0.22 / +$0.36; plateau -0.18..-0.30 identical; 12/07 retro had rejected as noise (+0.21 pp) | Watch live score-flip exits (see changes.md) |
| 3 | More aggressive conviction sizing (full size at score 0.65 instead of 0.70) | tested 12/17: rejected | 0.65: +11.06% but DD -3.50% (0.25 pp worse), first half -$0.20; 0.60: +11.43% DD -3.78% (0.53 pp worse -> fails DD bar); 0.50: +12.71% DD -4.47%, first half -$0.62; 0.80 (smaller): +8.92% | Revisit 0.65 only if DD improves with more data |
| 4 | Entry threshold 0.30 (from 0.28) | tested 12/17: rejected (fragile) | +11.27% / DD -3.28%, halves -$0.14 / +$0.96; neighbour 0.32 +9.04%, 0.25 +9.04% -> isolated spike; 0.28 revert-trigger check runs through 12/18 | Leave; review after 12/18 weekly check |
| 5 | Profit protection / breakeven exit after +0.7% (12/16 idea) | tested 12/17: rejected | arm +0.7 exit <=0: +5.74% DD -3.43; +1.0: +6.77; +1.5: +8.08; +2.0: +8.35; +1.0 lock +0.3: +3.71; +1.5 lock +0.5: +4.60 DD -4.03 (vs +10.31) | Drop unless new live give-back evidence |
| 6 | Trailing exit from peak | tested 12/17: rejected | trail 0.7 after +1.0: +3.30; 1.0 after +1.5: +6.58; 1.5 after +2.0: +10.00 (halves 0.00 / -$0.31) | Drop |
| 7 | TP trim: skip trim / trim only 25% / later TP | tested 12/17: rejected | no trim +9.91; trim 25% +10.07; tp_mult 1.5 +8.94; 2.5 +9.42; 3.0 +9.90 | Drop |
| 8 | No add-on after a TP trim (today 10:07 trim, 10:17 + 10:33 re-buys) | tested 12/17: rejected | no add-on after trim +7.94 (halves 0 / -$2.38); only while > +1% above cost +9.17; only while > +2% +9.90. The re-buys were profitable on trend days | Drop; the churn costs little |
| 9 | Gap block variants | tested 12/17: keep current | no gap block +4.78; 0.75%/90m +9.12; 1.0%/60m +8.84; 1.0%/120m +8.71 (current 1.0%/90m +10.31) | Keep |
| 10 | Stop floor 1.25% | tested 12/17: rejected | +9.08% / DD -3.56% | Drop |
| 11 | Re-entry cooldown 15 / 60 min | tested 12/17: no gain | 15: identical; 60: +9.95 | Drop |
| 12 | Rebalance minimum $2 / $5 (from $3) | tested 12/17: no gain | $2 +10.27; $5 +9.68 | Drop |
| 13 | Exit hold -0.05 / -0.15 | tested 12/17: rejected | -0.05 +10.43 DD -3.53; -0.15 +10.43 | Drop |
| 14 | Research bias hysteresis (12/15 idea) | untested (not backtestable: research not modelled in backtest.py) | 12/15 est. cost ~$0.45; today research stayed bullish 0.55 all day (no flips) | Needs research history replay |
| 15 | Premarket sleeve cap / pause (proposal P-PM) | open proposal, weakened | live premarket 2W/6L -$3.20 through 12/11; 12/15 premarket TQQQ +$0.01; 12/16 -$0.02; 12/17 premarket TQQQ entry won (part of +$3.26) | Weekly retro |
| 16 | Duplicate routine fires / X 429 rate limits | process, not fixable by retro (schedules) | 12/17: 17 duplicate fires of 101 log lines; X 429 at 07:05, 08:17, 08:33 | Routine owner |
