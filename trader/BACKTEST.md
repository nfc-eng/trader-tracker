# Backtests (honest) — generated Sat 2026-11-14 (data through Fri 2026-11-13 close)
Reproduce: `/workspace/venv/bin/python backtest.py` (raw output in `BACKTEST_raw.txt`). Core research: `/workspace/tqqq_sqqq/RESULTS.md`.

## A. CORE sleeve — rule D (QQQ 200d ±2% band + RV20<30% + NFCI < 13w avg → TQQQ, else cash)
Signal at the close (proxy for the 3:30 PM ET decision), 10 bp per unit traded, cash earns T-bill. NFCI here = revised data lagged 5 days.

| Sample | Core 100% CAGR / MaxDD / Sharpe | Core 80% (our cap) CAGR / MaxDD / Sharpe | % time in TQQQ | switches/yr |
|---|---|---|---|---|
| Real TQQQ 2010-02 → 2026-11 | 25.5% / −44.1% / 0.85 | 21.4% / −36.9% / 0.86 | 51% | 4.7 |
| Real TQQQ 2016+ (out-of-sample) | 28.0% / −36.5% / 0.88 | 23.6% / −29.5% / 0.90 | 50% | 5.0 |
| Synthetic 3x 1986+ (incl. dot-com, GFC) | 17.1% / −59.3% / 0.63 | 15.3% / −49.9% / 0.65 | 42% | 4.7 |
| 2022 bear year | +2.0% (all cash) | +2.0% | 0% | 0 |

Caveats (from RESULTS.md): with **as-published (real-time) NFCI** the max drawdown was **−52%** (2018-19) instead of ~−37–44%; plan for a −50% worst case. ~310 configs were tried; deflated-Sharpe probability ≈ 0.8 — credible, not proven. SQQQ instead of cash lost money in all 130+ variants (A-LS: −3.6% CAGR, −93% DD), so the core never uses SQQQ.
Bootstrap (real TQQQ 2016+, real-time D): P($100 touches $50) ≈ 1.5% in 1 yr / 4% in 3 yrs; P(touches $80) ≈ 30% in 1 yr.

**Today:** rule D is OFF (QQQ 679.89 vs SMA200 681.20 → BEAR; enter above 694.82; RV20 35.4% > 30%; NFCI −0.462 vs 13w avg −0.508 → tightening). Core = cash.

## B. TACTICAL sleeve — replay of the live `signals.decide()` every 15 min
Data: yfinance 15-minute bars, 59 sessions 2026-08-24 → 2026-11-13 (only ~60 days available free). Fills at the decision bar close ±7 bp. $100 start, tactical cap min($20, 20% equity), core rule D active in the same sim, forced $5 trade if no trade by 3:30.

| Variant | End equity | Return | MaxDD | trades/day | tactical realized P&L | tactical win rate | forced trades |
|---|---|---|---|---|---|---|---|
| **Live rules (core + tactical)** | $99.88 | −0.12% | −5.4% | 2.5 | **+$1.40** | 54% | 24 |
| Core only (no tactical, no forced) | $100.31 | +0.31% | −4.6% | 0.03 | — | — | 0 |
| No overlays (vol/5d/TNX/liquidity/OPEX/events off) | $100.29 | +0.29% | −6.2% | 2.7 | +$1.36 | 50% | 16 |
| Stricter entry (score ≥ 0.55) | $99.65 | −0.35% | −5.3% | 3.3 | +$0.46 | 40% | 35 |
| Tactical uncapped (all-in, scale check only) | $104.36 | +4.36% | −6.6% | 2.8 | +$5.62 | 54% | 22 |
Same period: QQQ −3.6%, TQQQ buy-and-hold −16.3%.

Honest read:
- The tactical sleeve made **+$1.40 on a ≤$20 sleeve over 59 days** — about break-even after costs and statistically indistinguishable from zero (≈70 round trips, 54% wins). Most of the gain came from intraday SQQQ on down days in a falling tape (Oct–Nov). There is **no proven intraday edge**; the research (signals.md, momentum/RESULTS.md) found ORB, Gao last-half-hour, gap fades, FOMC/CPI drift and sector ratios fail out of sample. The sleeve exists because Nicholas wants several trades a day; it is size-capped so it cannot hurt much.
- Interactions cost money: forced trades and tactical flips around the core cost ~$1–2 vs core-only in this window. Expect the forced daily $5 trade to be a small, steady drag (~2 × 7 bp × $5 per day ≈ $0.01/day plus noise).
- Overlays (vol regime, 5d reversal, TNX, liquidity, OPEX, events) didn't change much over 60 days; they cut long size into a high-VXN tape (×0.34 today). They're kept because they were validated on daily data over many years (options.md, signals.md, macro_news.md), not because of this window.
- 60 days of 15m data is far too short to tune anything: no parameter was optimized on it. Alpaca's free SIP minute data (2016+) would allow a real intraday test (needs a free key).
- Not modeled: Robinhood order-placement latency (an agent run takes minutes), partial fills, fractional market-order slippage on wide spreads, the 15-minute schedule drifting.

## Leaders overlay (signals/ov_leaders.py) — 2026-11-27
Data: yfinance 15m RTH bars for NVDA MSFT AAPL AMZN META GOOGL AVGO TSLA SMH, 59 sessions 2026-09-04 → 2026-11-27, same replay as section B (current live rules). Breadth = leaders up on the day; weighted move uses approximate NDX weights.

| Variant | End equity | Return | MaxDD | trades/day | tactical win rate | tactical P&L |
|---|---|---|---|---|---|---|
| Baseline (leaders off) | $99.47 | −0.53% | −7.27% | 3.31 | 42.9% | +$1.43 |
| Size cut 0.85 when leaders disagree (thr 0.3%) | $99.43 | −0.57% | −7.30% | 3.31 | 42.9% | +$1.39 |
| Size cut 0.70 (thr 0.3%) | $99.27 | −0.73% | −7.31% | 3.31 | 42.9% | +$1.22 |
| Size cut 0.85 (thr 0.5%) | $99.44 | −0.56% | −7.29% | 3.29 | 42.9% | +$1.40 |
| Vote weight 0.5 + cut 0.85 | $97.66 | −2.34% | −8.05% | 3.41 | 37.1% | −$0.34 |
| Vote weight 1.0 + cut 0.85 | $93.58 | −6.42% | −7.17% | 3.12 | 31.8% | −$4.45 |

Verdict: no variant improved the return; voting on leader momentum hurt a lot (it mostly duplicates QQQ momentum, which the intraday modules already count). Shipped as **informational** (weight 0, cut 1.0 = no size effect). Futures, live VIX term structure, 10y/DXY, put/call, calendar, earnings and RSS headlines (sources.py) have no intraday history here, so they are context only (decision `context`, why notes, research brief).

## Weekly retro 2026-12-04 — entry threshold (regular session 0.35 → 0.28, premarket stays 0.35)
15-min replay of signals.decide, 2026-09-14 → 12-04, 7 bp slippage (harness /workspace/retro-20261204/bt.py, scratch /workspace/weekly-20261204/):
| entry | return | Sharpe | max DD | 1st half | 2nd half | last 4w | last 2w | 12/04 |
|---|---|---|---|---|---|---|---|---|
| 0.20 | +6.65% | 1.72 | −3.32% | +0.49% | +6.13% | +3.86% | +3.74% | +0.84% |
| 0.25 | +7.35% | 1.91 | −3.23% | +0.39% | +6.93% | +4.43% | +4.28% | +0.84% |
| **0.28 (new)** | **+8.07%** | **2.08** | **−3.31%** | +0.33% | +7.72% | +5.66% | +5.32% | +0.83% |
| 0.30 | +8.22% | 2.17 | −3.40% | +0.06% | +8.16% | +6.09% | +4.99% | +0.83% |
| 0.32 | +7.69% | 2.07 | −3.32% | +0.36% | +7.30% | +5.48% | +3.80% | −0.85% |
| 0.35 (old) | +5.41% | 1.50 | −3.65% | +0.18% | +5.21% | +3.65% | +3.59% | −0.87% |
| 0.40 | +3.34% | 0.97 | −3.84% | | | +1.82% | +2.39% | |
Slippage: 10 bp 0.28 +6.21%/1.64/−3.82% vs 0.35 +3.59%/1.03/−4.23%; 15 bp 0.28 +2.99%/0.85/−4.79% vs 0.35 +0.42%/0.19/−5.23%.
Premarket 5-min replay (33 sessions): 0.35 +$1.16/Sharpe 0.68/DD −2.60%; 0.28 +$0.80/0.47/−2.82% → premarket keeps 0.35 (`entry_premarket`).
Entry confirmation still helps at 0.28 (off: +7.97%/1.97/−4.18%). Caveat: most of the gain is in the weeks ending 11/20 and 12/04 (59 days, 74 trips).
