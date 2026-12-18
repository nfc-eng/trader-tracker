# Teeter technical specification

Last updated: 2026-12-17

This file is the exact specification behind the public `/system` page. `data/system.json` (`schema_version` 1) is the plain-English copy that page renders. When a signal, a rule, a data source, or a backtest tool changes, edit both files in the same change. Bump `last_updated` on the JSON (the top level and every section that changed) and the stamp at the top of this file. Prepend a changelog entry in both places, newest first.

The public page explains the same system without module codes, basis points, or formula notation. Names that differ are noted below so the two files can be updated together.

## Sync map

| This file | `data/system.json` |
| --- | --- |
| Data sources | `sections.data_sources` |
| Signals and strategy | `sections.signals` |
| Backtesting | `sections.backtesting` |
| Runtime | `sections.runtime` |
| Changelog | `changelog` |
| What the bot can hold | `holds` (public only; TQQQ, SQQQ, and cash do not change with a rule edit) |

Section shape stays stable: each block has `title`, `nav`, `last_updated`, and `summary`. Adding a field is fine. Renaming or removing a field is a schema change and means bumping `schema_version`.

`slippage_bp` stays an array of basis points. The public page divides each value by 100 and shows a percent. Do not put the letters "bp" in the public strings.

## Data sources

`sections.data_sources.last_updated`: 2026-12-17

What a pass can see. None of these is an order.

| Spec name | Public name | Cadence | What it is |
| --- | --- | --- | --- |
| Robinhood quotes | Robinhood live prices | Every 5 minutes | Live quotes, plus the QQQ option straddle. The straddle is the implied move, and it can widen a stop. |
| Yahoo Finance bars | Yahoo price history | Every 5 minutes, and daily | Intraday and daily bars for the score, and the history the archive keeps. |
| Futures and breadth | Futures and big tech | Every 5 minutes | NQ and ES futures, and whether the mega-cap tech leaders are moving with the tape. |
| Cboe volatility | Cboe fear gauges | Every 5 minutes, ratios after the close | VIX term structure, and index, equity, and fund put/call ratios. |
| FRED | FRED rates and stress | As published, read each pass | Yields, Fed liquidity (the balance sheet, the Treasury account, and reverse repo), and the NFCI. |
| Calendars | Calendars | Through the session | Economic releases, and earnings for the mega-caps and the Nasdaq-100. |
| Research brief | Hourly research note | About once an hour | One note with a bias and a confidence. Later passes use it to size a trade. |
| Wires | Breaking news | Hourly, and when a headline lands | Financial RSS, and breaking posts on X. |

## Signals and strategy

`sections.signals.last_updated`: 2026-12-17

Two layers. A slow filter decides whether the core sleeve may hold TQQQ for weeks. A fast sleeve trades the day. Only the fast sleeve is on.

### Core Rule D

Public name: Long-term hold. Status: `off` (Off, in cash).

A calm-bull filter. All three readings must agree, or this sleeve holds cash. It never holds SQQQ. It is reconsidered at 3:30 pm ET. It has been off since Nov 16.

| Reading | Public name | Rule |
| --- | --- | --- |
| Trend | Uptrend | QQQ against its 200-day average, with a 2% band. |
| Calm | Calm swings | 20-day realized volatility under 30%. |
| Conditions | Less stress | The NFCI below its 13-week average. |

### Tactical sleeve

Public name: Day trading. Status: `live`.

Intraday TQQQ or SQQQ, flat by the close, up to a 95% cap. A positive score leans TQQQ. A negative score can lean SQQQ only when the slow trend is down and the core sleeve is flat.

### Weighted composite

Public name: One combined score.

One signed score for the tactical sleeve. Positive leans TQQQ. Negative leans SQQQ. Core Rule D is not this score. The public page does not print absolute-value bars; it says "at least 0.40 in that same direction" for `|score| >= 0.40`.

#### Regular session

Public group name: After the open. Votes after the open.

| Module | Public name | Role |
| --- | --- | --- |
| 15-minute trend | Short-term direction | Short-term direction of QQQ. |
| Momentum | Since the open | The move since the cash open. |
| VWAP | Today's average price | Whether price is holding the session average. |
| Opening range | First 30 minutes | A break of the first 30 minutes, from 10:00 am ET. |
| Fast RSI | Stretched moves | A 2-period RSI on 15-minute bars. |
| Gap fade | Opening jump | A small vote to fade the opening gap. The 90-minute block is the hard rule. |
| Last half hour | Last half hour | A small vote, and only after 3:30 pm ET. |

#### Premarket

Public group name: Before the open. These stand in for the open-only votes before 9:30 am ET.

| Module | Public name | Role |
| --- | --- | --- |
| Premarket gap | Gap before the open | QQQ against the prior close. |
| Premarket trend | Drift before the open | VWAP and the short push before the open. |
| Release reaction | Reaction to a release | The move after a scheduled print, while that window is open. |

#### Size and blocks

Public group name: Size, and when to stand aside. These change size or keep the bot out. Breadth is logged and does not vote.

| Module | Public name | Role |
| --- | --- | --- |
| Volatility regime | How wild the day is | VIX term structure and the implied move. They change size, not direction. |
| Yields | Interest rates | A falling 10-year yield leans slightly long. A sharp rise cuts long size. |
| Fed liquidity | Money at the Fed | A 13-week drop in net liquidity cuts long size. |
| Five-day reversal | The last five days | After a drop, lean long. After a surge, do not chase. |
| Calendar | The calendar | A high-impact event can flatten or cut size. Options-expiration Friday cuts long size. |
| Mega-cap breadth | Big tech together | How many leaders agree. Read and logged. It does not vote. |
| Research brief | The hourly note | Bias and confidence change size. They do not open a trade on their own. |

### Rules

Thresholds below are the live spec. Public rule titles are the `rules[].name` strings in the JSON.

#### Entry threshold

Public name: Score needed to enter. Status: `pending` (Pending weekly review).

- Regular session: `|score|` at least 0.28. Positive is TQQQ. Negative is SQQQ.
- Premarket stays at 0.35.
- SQQQ also needs a downtrend on the slow filter, and the core sleeve flat.

#### Entry confirmation

Public name: Wait for confirmation. Status: `live`.

- The score from 10–30 minutes earlier must point the same way by at least 0.05.
- If that earlier score is missing, there is no new entry.
- This gates new regular-session entries. Add-ons, exits, stops, and premarket do not use it.

#### 90-minute opening gap block

Public name: Sit out large opening gaps. Status: `live`.

- In the first 90 minutes of the regular session, do not open a new trade against a QQQ opening gap of 1% or more.
- No SQQQ into a gap up of that size. No TQQQ into a gap down of that size.
- Holds, add-ons, exits, and premarket are unchanged.

#### 90-minute late-day entry cutoff

Public name: No new trades late in the day. Status: `watch`.

- No new entries and no add-ons after 2:30 pm ET (12:30 pm MT).
- That is 90 minutes before the 4:00 pm close.
- Stops, trims, exits, and the flatten still run.

#### Exit hold band

Public name: Do not exit on a small flip. Status: `watch`.

- A long exits when the score falls to −0.20 or below.
- A short exits when the score rises to +0.20 or above.
- The old line was ±0.10. The wider band is there to cut whipsaw exits.

#### Winner-confirmed scaling

Public name: Add to confirmed winners. Status: `watch`.

- Only a position the bot already holds.
- It is up at least 2.0%, and `|score|` is still at least 0.40.
- The target may scale up to 85% of the 95% tactical cap.

#### Stop, sell-stop, and cooldown

Public name: Loss limit and a pause. Status: `live`.

- The stop is at least 1.5%, and wider when the expected 15-minute move is larger.
- A broker sell-stop sits under the open position.
- After a stop, the next entry waits 30 minutes.

#### Take-profit trim

Public name: Sell half on a big gain. Status: `live`.

- At twice the stop, sell half. With a 1.5% stop, that is 3%.
- The trim fires once per position.
- The rest follows the stop and the exit. An add-on does not re-arm the trim.

#### End-of-day flatten

Public name: Out before the close. Status: `live`.

- SQQQ is out by 3:50 pm ET and does not stay overnight.
- Tactical TQQQ is flattened too while Core Rule D is off.

#### Premarket

Public name: Before the open. Status: `live`.

- From 7:00 am ET until the open. The core sleeve does not change.
- Limit orders only, for 1 whole share, or 2 when conviction is high.
- The entry threshold stays at 0.35.

### Risk limits

| Limit | Rule |
| --- | --- |
| Symbols | TQQQ or SQQQ only. A check in front of the broker refuses options, crypto, and every other symbol. |
| No extra capital | The account is not topped up, and it does not borrow. |
| Tactical cap | No tactical position larger than 95% of the account. |
| Core cap | If Core Rule D were on, it would hold at most 80% in TQQQ, and never SQQQ. |
| Three losses | After three losing round trips, no new trade that day. |
| Heat | Size comes down when volatility is elevated, into a high-impact event, and when the hourly brief disagrees. |

## Backtesting

`sections.backtesting.last_updated`: 2026-12-17

The same decision engine as the live loop, replayed on an append-only archive. The Dec 17 rules together are reported at +16.33%, with a max drawdown of −3.03%. Those three rules are still on watch. A replay is not a promise about the next session.

### Archive

Bars are appended and not rewritten, so a replay only sees what was known at the time.

- 15-minute sessions: 76 (`archive.sessions_15m`)
- Daily sessions: 769 (`archive.sessions_daily`)

### Slippage sweep

`slippage_bp`: 3, 7, 10, and 15 basis points.

| Basis points | Shown on the public page |
| --- | --- |
| 3 | 0.03% |
| 7 | 0.07% |
| 10 | 0.10% |
| 15 | 0.15% |

The late-day cutoff stays ahead at 3, 7, 10, and 15 bp.

### Regimes

Spec names: Up trend, Down trend, Chop.

Public `regimes` strings: Rising markets, Falling markets, Sideways markets.

### Methods

| Method | What it does |
| --- | --- |
| Full-sequence replay | The archived tape runs through the same decision engine the live loop uses. |
| Live-window replay | The same engine, on the window the live book has actually traded. |
| Regime split | Results are broken out for an up trend, a down trend, and chop. |

### Evidence

| Check | Result | Detail |
| --- | --- | --- |
| Opening-gap block | pass | +3.88% to +9.34%. Max drawdown −3.31%. Live. |
| Entry confirmation | pass | +3.03% to +4.62%. Max drawdown −5.60% to −5.05%. Live. |
| Take-profit trim | pass | 59-day replay −3.44% to +0.31%. Live. |
| Slippage sweep | pass | The late-day cutoff stays ahead at 3, 7, 10, and 15 bp. |
| Exit hold band | watch | +10.31% to +10.68%. Max drawdown −3.25% to −3.03%. |
| Winner scaling | watch | +10.68% to +16.01% on its own. |
| Threshold 0.28 | watch | +5.41% to +8.07%. Pending weekly review. |
| Combined book | watch | +16.33%. Max drawdown −3.03%. |

`evidence[].result` is one of `pass`, `fail`, `watch`, `gap`.

### Still open

| Gap | Detail |
| --- | --- |
| Holdout and walk-forward | The published replays are not a held-out window, and they are not a walk-forward. |
| Intrabar stops and next-open fills | Stops and fills are not yet modeled inside the bar, or at the next open. |
| Multi-year minute history | The archive is 76 fifteen-minute sessions and 769 daily sessions, not a multi-year minute tape. |

## Runtime

`sections.runtime.last_updated`: 2026-12-17

Three clocks. The order path is the 5-minute loop, from 7:00 am to 4:00 pm ET.

### Every 5 minutes

Window: 7:00 am–4:00 pm ET. Before 9:30 am ET the premarket rules apply. The loop does not change. `primary`: true.

The spec loop has seven steps. The public page shows six. "Execution" and "Logging & broker sell-stop" are one public step, "Place the trade and the protective stop".

| # | Spec step | Public step | What happens |
| --- | --- | --- | --- |
| 1 | Stop check | Check stops | If a position is through its stop, that exit happens before anything else. |
| 2 | Broker snapshot & quote pull | Read prices and the account | Read the broker snapshot and live quotes, including the QQQ straddle for the implied move. |
| 3 | Market, macro & news ingest | Gather the market and the news | Take in bars, futures, breadth, volatility, yields, the calendar, and headlines since the last pass. |
| 4 | Signal engine | Score the setup | Build the score. Core Rule D and the tactical sleeve each say what they would hold. |
| 5 | Safety check & broker preview | Run the safety checks | Refuse anything other than TQQQ or SQQQ, then preview the order. |
| 6 | Execution | Place the trade and the protective stop | Send the order only when the score, the clock, and the risk limits agree. |
| 7 | Logging & broker sell-stop | (folded into step 6) | Write the decision down, and place or refresh the broker sell-stop under an open position. |

### About once an hour

While the trading loop is running.

| Spec step | Public step | What happens |
| --- | --- | --- |
| Read the wires | Read the news | Financial RSS, X, and the economic and earnings calendars. |
| Write the brief | Write the note | One note: a bias, and a confidence. |
| Hand it to size | Use it for size | Later passes use that note when they size a trade. They still require the score. |

### After the close

Once a day.

| Spec step | Public step | What happens |
| --- | --- | --- |
| Flatten | Close the day trades | Be out by the close. SQQQ does not stay overnight. |
| Archive the session | Save the day | Append the day's bars. Leave older bars as they were. |
| Update this page | Update the notes | If a signal, rule, data source, or backtest tool changed, edit `data/system.json` and this file. |

## Changelog

Newest first. Status values: `live`, `watch`, `pending`, `off`.

### 2026-12-17 — Winner-confirmed scaling

Status: `watch`. Public title: Can add to a winner.

Scale up to 85% of the tactical cap when a held position is up at least 2.0% and `|score|` is at least 0.40. Backtest +10.68% to +16.01% on its own, +16.33% combined with the late-day cutoff. Max drawdown −3.03%.

### 2026-12-17 — 90-minute late-day entry cutoff

Status: `watch`. Public title: No new trades after 2:30 pm.

No new entries or add-ons after 2:30 pm ET (12:30 pm MT). Backtest +10.68% to +11.22% on its own, +16.33% combined. It stays ahead at 3, 7, 10, and 15 bp of slippage.

### 2026-12-17 — Wider exit hold band

Status: `watch`. Public title: A wider line before exiting.

Widened the score-flip exit from ±0.10 to ±0.20 to cut whipsaw exits. Backtest +10.31% to +10.68%. Max drawdown −3.25% to −3.03%.

### 2026-12-16 — 90-minute opening gap block

Status: `live`. Public title: Sit out a large opening gap.

Block a new regular-session entry against a QQQ opening gap of 1% or more during the first 90 minutes. Backtest +3.88% to +9.34%. Max drawdown −3.31%.

### 2026-12-04 — Lower regular-session entry threshold

Status: `pending`. Public title: A lower bar after the open.

Lowered the regular-session entry from 0.35 to 0.28. Premarket stays at 0.35. Backtest +5.41% to +8.07%. Max drawdown −3.65% to −3.31%.

### 2026-12-02 — Entry confirmation

Status: `live`. Public title: A new trade needs a second look.

A new entry needs a same-direction score of at least 0.05 from 10–30 minutes earlier, so a one-bar spike cannot open a trade. Backtest +3.03% to +4.62%. Max drawdown −5.60% to −5.05%.

### 2026-11-25 — Single take-profit trim per position

Status: `live`. Public title: Sell half a winner only once.

The 2× stop half trim can fire only once per position, so a winner is not halved again and again. On a 59-day backtest, −3.44% to +0.31%.
