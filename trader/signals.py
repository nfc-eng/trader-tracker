#!/usr/bin/env python3
"""Decision engine: CORE sleeve (rule D) + TACTICAL sleeve (intraday) for TQQQ / SQQQ / cash.

Usage (live; pass Robinhood MCP values so sizing uses the real account):
  python signals.py --cash 100 --equity 100 --tqqq-qty 0 --sqqq-qty 0 \
      --qqq-last 680.1 --tqqq-bid 57.6 --tqqq-ask 57.65 --sqqq-bid 42.4 --sqqq-ask 42.45 [--implied-move-pct 1.6]
  python signals.py --now 2026-11-13T15:30:00-05:00     # replay a time with cached data
Without account args it uses state.json (guard book) and yfinance prices.
Output: JSON decision on stdout (also written to last_decision.json). A ready-made public `why` draft is included in the decision and written to last_why.json (pass it to `guard.py record --why @.../last_why.json`; `--why-draft` prints only that object).

CORE  (<= core_max_pct of equity, default 80%): rule D from /workspace/tqqq_sqqq/live_signal.py —
      QQQ 200d SMA +/-2% hysteresis BULL AND RV20 < 30% AND NFCI < 13w avg -> core in TQQQ, else cash.
      Changes only at the 3:30 PM ET run (30 min before close; 12:30 on early-close days). Never SQQQ. No stop.
TACTICAL (<= 95% equity scaled by conviction: score 0.28 -> ~0.4x, 0.35 -> ~half, 0.7+ -> full; Nicholas allowed up to full capital 2026-11-17): intraday score from signals/ modules; several trades a day.
      TQQQ when score >= +0.28 (premarket +0.35); SQQQ only if score <= -0.28 (premarket -0.35) AND core trend BEAR AND core flat AND no 'no_sqqq'
      flag; SQQQ flat by 3:50 PM ET, never overnight. Tactical TQQQ rides overnight only if core rule is ON and
      no overnight event. Per-trade stop max(1.5%, 1x expected 15-min ETF move); take-profit trim at 2x stop once per position (remainder follows stop/exit; add-on buys do not re-arm).
      Day stop after 3 losing tactical round trips or -$8 tactical P&L. Research brief scales size (research_mult).
FORCED: if no trade today by the 3:30 run -> tactical $5 in signal direction (or a $5 core rebalance).
PREMARKET (Nicholas 2026-11-24): 7:00-9:30 ET on NYSE trading days. Tactical entries/exits/stops/take-profit only
      (core never changes premarket). Votes: premarket gap vs prior close, premarket VWAP/momentum, 15m trend/RSI2
      (prior sessions), overlays, research brief; modules that need the regular open (ORB30, VWAP, gap fade,
      momentum-from-open, Gao) are skipped. Orders are WHOLE-SHARE LIMIT legs with market_hours=extended_hours
      (buy at ask, sell at bid, capped within premarket_limit_max_dev_pct of mid): 1 share at entry conviction,
      2 shares (premarket_max_shares) only when |score| x size mult x research mult >= premarket_high_conviction;
      never more than the tactical $ size or cash minus buffer. Fractional remainders wait for the regular session.
"""
import argparse, json, os, re, sys, math, datetime as dt, warnings
warnings.filterwarnings("ignore")
from zoneinfo import ZoneInfo
import pandas as pd, numpy as np

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import mktcal
from signals import discover  # package signals/ (directory wins over this file name)
import why as why_mod
why_draft = why_mod.why_draft
save_research_brief = why_mod.save_research_brief

ET = ZoneInfo("America/New_York")
CACHE = os.path.join(BASE, "data_cache")
P = dict(core_max_pct=0.80, tact_cap_dollars=100.0, tact_cap_pct=0.95, entry=0.28, hold=-0.20, min_tact=5.0,
         stop_floor_pct=1.5, stop_mult_15m=1.0, tp_mult=2.0, day_max_losses=3, day_max_loss_dollars=8.0,
         rebalance_min=3.0, forced_min=5.0, cash_buffer_pct=1.5, reentry_cooldown_min=30,
         research_up=0.25, research_down=0.6, sqqq_high_fear_mult=0.5, tp_once=True,
         premarket_max_shares=2, premarket_high_conviction=0.7, premarket_limit_max_dev_pct=0.5,
         entry_confirm_level=0.05, entry_confirm_min_age=10, entry_confirm_max_age=30,
         entry_premarket=0.35, gap_block_pct=1.0, gap_block_min=90,
         win_scale_pnl_pct=2.0, win_scale_score=0.40, win_scale_cap_frac=0.85,
         late_entry_cutoff_min=90)
# win_scale_* (2026-12-17 evening): on a held regular-session tactical position already up >= +2.0% with |score| >= 0.40,
# scale target up to 85% of cap so confirmed trend days deploy capital without risking extra size on chop days.
# late_entry_cutoff_min (2026-12-17 evening): block new regular-session tactical entries and add-ons in the final 90 min
# before close (after 14:30 ET on normal days). Stops, TP trims, exits, EOD flatten, and forced daily trade are unchanged.
# hold (retro 2026-12-17): a held tactical position exits on a score flip only when the score crosses -/+0.20 against it
# (TQQQ exit at score <= -0.20, SQQQ exit at score >= +0.20; was -/+0.10). Score-flip exits at +/-0.10-0.20 were often whipsaws.
# 15m replay 2026-09-25..12-17: +10.31% -> +10.68%, MaxDD -3.25% -> -3.03%; plateau -0.18..-0.30. Entries, add-ons, stops, TP unchanged.
# entry_confirm_* (retro 2026-12-02): a NEW regular-session tactical entry needs the engine score from a run
# 10-30 min earlier (same ET day, regular session) to already lean the same way by >= entry_confirm_level
# (TQQQ: ref >= +0.05, SQQQ: ref <= -0.05). Blocks one-bar score spikes (12/02 09:56 TQQQ, 10:26 SQQQ). Missing ref -> no
# new entry. Premarket, holds, add-ons, exits and stops are unchanged. entry_confirm_level=None disables it.
# gap_block_* (retro 2026-12-16): in the first gap_block_min minutes after the 09:30 open, a NEW regular-session tactical
# entry AGAINST an opening gap of >= gap_block_pct % (QQQ open vs prior close) is blocked: no SQQQ entry on a >= +1% gap-up,
# no TQQQ entry on a <= -1% gap-down before 11:00 ET. Repeated costly fades (11/10, 12/10, 12/16). 15m replay 09-24..12-16:
# +3.88% -> +9.34%, MaxDD -3.31% -> -3.31%. Holds, add-ons, exits, stops and premarket unchanged. gap_block_pct=None disables.
# entry / entry_premarket (weekly retro 2026-12-04): regular-session entry/add-on threshold |score| >= 0.28 (was 0.35;
# 15-min replay 09-14..12-04 +5.41%/Sharpe 1.50/DD -3.65% -> +8.07%/2.08/-3.31%, better in both halves, last 4w/2w,
# and at 10/15 bp slippage). Premarket keeps 0.35 (premarket replay: 0.28 worse, +$1.16 -> +$0.80).


def _load_premarket_cfg():
    """Engine/premarket knobs live in config.json (guard reads the same file) -> keep engine + guard in sync."""
    try:
        cfg = json.load(open(os.path.join(BASE, "config.json")))
        pm, pol, tac = cfg.get("premarket", {}), cfg.get("order_policy", {}), cfg.get("tactical", {})
        if "max_shares" in pm: P["premarket_max_shares"] = int(pm["max_shares"])
        if "high_conviction_score" in pm: P["premarket_high_conviction"] = float(pm["high_conviction_score"])
        if "extended_limit_max_dev_from_mid_pct" in pol: P["premarket_limit_max_dev_pct"] = float(pol["extended_limit_max_dev_from_mid_pct"])
        if "sqqq_high_fear_mult" in cfg: P["sqqq_high_fear_mult"] = float(cfg["sqqq_high_fear_mult"])
        elif "sqqq_high_fear_mult" in tac: P["sqqq_high_fear_mult"] = float(tac["sqqq_high_fear_mult"])
    except Exception:
        pass
_load_premarket_cfg()


# ----------------------------------------------------------------------------- context
class Ctx:
    def __init__(self, now, daily_close, bars15, bars5=None, cboe=None, fred=None, dix=None,
                 qqq_last=None, implied_move_pct=None, backtest=False, bars5_ext=None, bars15_ext=None,
                 leaders15=None, live_context=None):
        """bars15/bars5 must be REGULAR-SESSION bars (load_cache() returns them RTH-filtered).
        bars5_ext/bars15_ext (incl. pre/post) are only used to build `pre` = today's premarket QQQ bars."""
        self.now, self.backtest, self.cboe, self.fred, self.dix = now, backtest, cboe, fred, dix
        self.session = mktcal.session_name(now)
        self.implied_move_pct = implied_move_pct
        # extra sources (2026-11-27): leaders 15m bars (backtestable) + live context summary (sources.py; live only)
        self.leaders15 = leaders15
        self.live_context = None if backtest else live_context
        d = now.date()
        dc = daily_close.copy(); dc.index = pd.to_datetime(dc.index).tz_localize(None).normalize()
        self._daily = dc[dc.index.date < d]                    # completed sessions only
        q15 = bars15["QQQ"] if isinstance(bars15, dict) else bars15
        # bars that have COMPLETED by `now` (bar label = start time)
        def done(df, minutes):
            return df[df.index + pd.Timedelta(minutes=minutes) <= now]
        h15 = done(q15, 15).dropna()
        self.hist15 = h15["Close"]
        src = bars5["QQQ"] if (bars5 is not None and len(done(bars5["QQQ"], 5)[lambda x: x.index.date == d])) else None
        tb = done(src, 5) if src is not None else h15
        self.today = tb[tb.index.date == d] if len(tb) else None
        if self.today is not None and len(self.today) == 0: self.today = None
        self.pre = None
        if self.session == "premarket":
            for ext, mins in ((bars5_ext, 5), (bars15_ext, 15)):
                q = ext.get("QQQ") if isinstance(ext, dict) else ext
                if q is None or not len(q): continue
                pb = done(q, mins).dropna()
                pb = pb[(pb.index.date == d) & (pb.index.hour * 60 + pb.index.minute < 9 * 60 + 30)]
                if len(pb): self.pre = pb; break
        if self.pre is not None:   # premarket: 15m trend/RSI2 see completed premarket 15m closes after prior RTH bars
            pc15 = self.pre["Close"].resample("15min", label="left").last().dropna()
            pc15 = pc15[pc15.index + pd.Timedelta(minutes=15) <= now]
            if len(pc15): self.hist15 = pd.concat([self.hist15, pc15])
        last_bar = float(self.today["Close"].iloc[-1]) if self.today is not None else (
            float(self.pre["Close"].iloc[-1]) if self.pre is not None else None)
        self.qqq_last = qqq_last or last_bar or float(self._daily["QQQ"].dropna().iloc[-1])
        self.prev_close = float(self._daily["QQQ"].dropna().iloc[-1]) if len(self._daily) else None

    def qqq_daily_with_live(self):
        c = self._daily["QQQ"].dropna()
        if self.today is not None or mktcal.is_open(self.now) or self.session == "premarket":
            c = pd.concat([c, pd.Series([self.qqq_last], index=[pd.Timestamp(self.now.date())])])
        return c

    def daily_col(self, sym):
        return self._daily[sym].dropna() if sym in self._daily else None


def load_cache():
    rd = lambda n: pd.read_pickle(os.path.join(CACHE, n)) if os.path.exists(os.path.join(CACHE, n)) else None
    daily = rd("daily.pkl"); i15 = rd("intra_15m.pkl"); i5 = rd("intra_5m.pkl"); i5x = rd("intra_5m_ext.pkl")
    def split(d):
        if d is None: return None
        return {s: pd.DataFrame({f: d[f][s] for f in ["Open", "High", "Low", "Close", "Volume"]}).dropna(how="all")
                for s in d["Close"].columns}
    b15, b5 = split(i15), split(i5)
    # RTH filter is a no-op on the prepost=False caches; it protects the RTH modules if extended bars ever leak in.
    try:
        lead = rth_bars(split(rd("intra_15m_leaders.pkl")))
    except Exception:
        lead = None
    return dict(daily_close=daily["Close"], bars15=rth_bars(b15), bars5=rth_bars(b5), bars15_ext=None, bars5_ext=split(i5x),
                cboe=rd("cboe.pkl"), fred=rd("fred.pkl"), dix=rd("dix.pkl"), leaders15=lead, live_context=load_live_context())


def load_live_context():
    """sources.py live summary (+ its fetch time as _fetched_at) or None. Never raises."""
    try:
        import sources
        e = sources.load().get("live") or {}
        if not e.get("data"): return None
        d = dict(e["data"].get("summary") or {})
        d["_fetched_at"] = e.get("fetched_at")
        return d
    except Exception:
        return None


def market_context():
    """Public-safe market context (futures, VIX term, 10y/DXY, leaders, put/call, calendar, earnings) for the
    decision JSON, why notes and research brief. Informational. Never raises."""
    try:
        import sources
        c = sources.load()
        out = sources.compact(c)
        out.pop("headlines", None)
        miss = sources.events_missing(c)
        if miss: out["events_missing_from_events_json"] = miss
        return out
    except Exception as e:
        return {"error": repr(e)[:120]}


def rth_bars(bars):
    """Keep only regular-session bars (9:30 -> close, early closes honored) so RTH modules (ORB30, VWAP, gap,
    momentum-from-open, 15m trend/RSI2) never see pre/post-market bars."""
    if bars is None: return None
    out = {}
    for sym, df in bars.items():
        if df is None or not len(df): out[sym] = df; continue
        idx = df.index; dates = idx.date; mins = idx.hour * 60 + idx.minute
        keep = np.zeros(len(df), dtype=bool)
        for day in pd.unique(dates):
            ss = mktcal.session(day)
            if not ss: continue
            o, c = ss[0].hour * 60 + ss[0].minute, ss[1].hour * 60 + ss[1].minute
            keep |= (dates == day) & (mins >= o) & (mins < c)
        out[sym] = df[keep]
    return out


def run_modules(ctx, disabled=()):
    res = []
    for m in discover():
        if getattr(m, "NAME", "") in disabled: continue
        try:
            r = m.compute(ctx)
        except Exception as e:
            r = {"name": getattr(m, "NAME", m.__name__), "layer": getattr(m, "LAYER", "?"), "value": None, "vote": 0,
                 "weight": 0, "error": repr(e)[:160]}
        if r: res.append(r)
    return res


# ----------------------------------------------------------------------------- research brief
RESEARCH = os.path.join(BASE, "research", "latest.md")
RESEARCH_JSON = os.path.join(BASE, "research", "latest.json")
_BIAS = {"bullish": 1, "bull": 1, "bearish": -1, "bear": -1, "neutral": 0}

def _research_json_path(md_path, json_path=None):
    if json_path:
        return json_path
    root, _ext = os.path.splitext(md_path)
    return root + ".json"


def _parse_research_header(bias, confidence, updated, now, max_age_min):
    """Return {bias, confidence, age_min} or None if unparseable/stale/future."""
    bkey = str(bias).lower().strip() if bias is not None else ""
    if bkey in ("1", "+1"):
        bkey = "bullish"
    elif bkey in ("-1",):
        bkey = "bearish"
    elif bkey in ("0",):
        bkey = "neutral"
    if bkey not in _BIAS:
        try:
            if int(bias) in (1, -1, 0):
                bkey = {1: "bullish", -1: "bearish", 0: "neutral"}[int(bias)]
            else:
                return None
        except (TypeError, ValueError):
            return None
    try:
        upd = dt.datetime.fromisoformat(str(updated).replace("Z", "+00:00"))
        if upd.tzinfo is None:
            upd = upd.replace(tzinfo=ET)
        conf = max(0.0, min(1.0, float(confidence)))
    except (TypeError, ValueError):
        return None
    age = (now - upd).total_seconds() / 60
    if age < -5 or age > max_age_min:
        return None
    return {"bias": _BIAS[bkey], "confidence": conf, "age_min": round(age, 1)}


def _load_research_json(path, now, max_age_min):
    """Parse research/latest.json. Returns dict with optional header fields + headlines, or None."""
    try:
        data = json.load(open(path))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    headlines = why_mod.sanitize_news(data.get("headlines") or data.get("news") or [])
    header = None
    if data.get("updated") is not None and (data.get("bias") is not None or data.get("confidence") is not None):
        header = _parse_research_header(data.get("bias"), data.get("confidence"), data.get("updated"), now, max_age_min)
        if header is None:
            # stale or invalid structured brief: do not cite its headlines either
            return None
    return {"header": header, "headlines": headlines}


def load_research(now, path=RESEARCH, max_age_min=90, json_path=None):
    """Parse the hourly brief.

    Markdown (`latest.md`) first line `BIAS: x CONFIDENCE: y UPDATED: iso` remains the
    size-multiplier source (same contract as before). The sibling `latest.json` (bias,
    confidence, updated, headlines) is written by the research routine so runs can cite
    the headlines the brief relied on. Returns {bias, confidence, age_min[, headlines]}
    or None if missing, unparseable, stale, or from the future.
    """
    parsed = None
    try:
        txt = open(path).read()
    except OSError:
        txt = None
    if txt:
        m = re.search(r"BIAS:\s*(\w+)\s+CONFIDENCE:\s*([0-9.]+)\s+UPDATED:\s*(\S+)", txt)
        if m:
            parsed = _parse_research_header(m.group(1), m.group(2), m.group(3), now, max_age_min)
    j = _load_research_json(_research_json_path(path, json_path), now, max_age_min)
    if parsed is None and j and j.get("header"):
        parsed = dict(j["header"])
    if parsed is None:
        return None
    if j and j.get("headlines"):
        parsed = dict(parsed)
        parsed["headlines"] = j["headlines"]
    return parsed


def research_mult(research, direction, p):
    """Size multiplier for a tactical trade in `direction` (+1 TQQQ, -1 SQQQ). Agreement scales up to
    1+research_up*conf, disagreement down to 1-research_down*conf, neutral/missing = 1. Final size is still
    clamped to the tactical cap, and this never touches stops, exits, or guard limits."""
    if not research or research["bias"] == 0:
        return 1.0
    c = research["confidence"]
    return 1.0 + p["research_up"] * c if research["bias"] == direction else max(0.0, 1.0 - p["research_down"] * c)


# ----------------------------------------------------------------------------- entry confirmation history
def record_score(sstate, now, score, keep=60):
    """Append this regular-session run's tactical score to sstate['score_hist'] (today's ET date only).
    Called by main() (live, only without --now) and backtest.py after each decide(); decide() itself stays pure."""
    if sstate is None or not mktcal.is_open(now):
        return
    d = now.astimezone(ET).date().isoformat()
    h = [x for x in (sstate.get("score_hist") or []) if str(x[0])[:10] == d]
    h.append([now.astimezone(ET).isoformat(), round(float(score), 4)])
    sstate["score_hist"] = h[-keep:]


def ref_score(sstate, now, min_age, max_age):
    """Latest recorded same-ET-day regular-session score whose age is within [min_age, max_age] minutes, else None."""
    d = now.astimezone(ET).date().isoformat(); best = None
    for t, sc in (sstate or {}).get("score_hist") or []:
        if str(t)[:10] != d:
            continue
        age = (now - dt.datetime.fromisoformat(t)).total_seconds() / 60
        if min_age - 1e-9 <= age <= max_age + 1e-9 and (best is None or t > best[0]):
            best = (t, sc, age)
    return best


# ----------------------------------------------------------------------------- decision
def decide(ctx, acct, book, prices, sstate=None, params=None, research=None):
    """acct: {cash, equity}; book: guard state.json dict; prices: {TQQQ: {bid,ask,last}, SQQQ: {...}}.
    Returns decision dict. Pure function (no I/O) so the backtest uses identical logic."""
    p = dict(P, **(params or {})); now = ctx.now; sstate = sstate if sstate is not None else {}
    reasons, sig = [], run_modules(ctx)
    by = {s["name"]: s for s in sig}
    cash, equity = float(acct["cash"]), float(acct["equity"])
    px = {s: (prices[s].get("last") or (prices[s]["bid"] + prices[s]["ask"]) / 2) for s in ("TQQQ", "SQQQ")}
    sl = book.get("sleeves", {"core": {}, "tactical": {}})
    hq = {s: float(acct.get(f"{s.lower()}_qty", book.get("positions", {}).get(s, {}).get("qty", 0.0))) for s in px}
    core_q = {s: float(sl.get("core", {}).get(s, {}).get("qty", 0.0)) for s in px}
    tact_q = {s: max(0.0, hq[s] - core_q[s]) for s in px}      # broker qty not in core book -> tactical
    core_q = {s: min(core_q[s], hq[s]) for s in px}
    core_val = core_q["TQQQ"] * px["TQQQ"]
    tact_q = {k: (v if v * px[k] > 0.25 else 0.0) for k, v in tact_q.items()}   # ignore dust < $0.25
    tsym = "TQQQ" if tact_q["TQQQ"] > 1e-9 else ("SQQQ" if tact_q["SQQQ"] > 1e-9 else None)
    tval = tact_q[tsym] * px[tsym] if tsym else 0.0
    tcost = None
    if tsym:
        b = sl.get("tactical", {}).get(tsym, {})
        tcost = b["cost"] / b["qty"] if b.get("qty", 0) > 1e-9 else None
    tpnl_pct = (px[tsym] / tcost - 1) * 100 if (tsym and tcost) else 0.0

    sess = mktcal.session(now.date()); open_now = mktcal.is_open(now)
    session = mktcal.session_name(now); pre = session == "premarket"; active = open_now or pre
    ent = p["entry_premarket"] if (pre and p.get("entry_premarket") is not None) else p["entry"]
    mtc = mktcal.minutes_to_close(now) if sess else None
    core_run = open_now and mtc is not None and mtc <= 30.5
    eod_run = open_now and mtc is not None and mtc <= 15.5

    # ---- CORE (rule D) ----
    t200, rv, nf = by.get("trend200_band"), by.get("rv20"), by.get("nfci_easing")
    core_on = bool(t200 and rv and nf and t200["vote"] > 0 and rv["vote"] > 0 and nf["vote"] > 0)
    core_bear_trend = bool(t200 and t200["vote"] < 0)
    if core_run:
        core_target = p["core_max_pct"] * equity if core_on else 0.0
        reasons.append(f"CORE decision run: rule D {'ON' if core_on else 'OFF'} -> core target ${core_target:.2f}")
    else:
        core_target = core_val
        reasons.append(f"CORE holds ${core_val:.2f} (changes only at the 3:30 PM ET run; rule D now {'ON' if core_on else 'OFF'})")

    # ---- TACTICAL ----
    voters = [s for s in sig if s["layer"] in ("intraday", "overlay") and s.get("weight", 0) > 0]
    W = sum(s["weight"] for s in voters)
    score = sum(s["vote"] * s["weight"] for s in voters) / W if W else 0.0
    mL = float(np.prod([s.get("size_mult_long", 1.0) for s in sig]))
    mS = float(np.prod([s.get("size_mult_short", 1.0) for s in sig]))
    flags = sorted({f for s in sig for f in s.get("flags", [])})
    vr = by.get("vol_regime", {})
    move15 = float(vr.get("tqqq_15m_move_pct", 1.0))
    stop_pct = max(p["stop_floor_pct"], p["stop_mult_15m"] * move15); tp_pct = p["tp_mult"] * stop_pct
    cap = min(p["tact_cap_dollars"], p["tact_cap_pct"] * equity)
    tt = book.get("tactical_today", {}) if book.get("tactical_today", {}).get("day") == now.date().isoformat() else {}
    day_stopped = tt.get("losses", 0) >= p["day_max_losses"] or tt.get("pnl", 0.0) <= -p["day_max_loss_dollars"]
    mS_eff = mS * (p["sqqq_high_fear_mult"] if "sqqq_high_fear" in flags else 1.0)
    sqqq_ok = (score <= -ent and core_bear_trend and core_q["TQQQ"] < 1e-9 and core_target < 1e-9
               and "no_sqqq" not in flags and mS_eff > 0 and mtc is not None and mtc > 30)
    rL, rS = research_mult(research, 1, p), research_mult(research, -1, p)
    if research:
        reasons.append(f"RESEARCH brief: bias {research['bias']:+d} conf {research['confidence']:.2f} ({research['age_min']} min old) -> size x{rL:.2f} TQQQ / x{rS:.2f} SQQQ")
    def size_long(sc): return min(cap, max(0.0, cap * min(1.0, sc / 0.7) * mL * rL))
    def size_short(sc): return min(cap, max(0.0, cap * min(1.0, -sc / 0.7) * mS_eff * rS))
    cool = sstate.get("cooldown", {})
    def cooling(sym):
        t = cool.get(sym)
        return bool(t) and (now - dt.datetime.fromisoformat(t)).total_seconds() < p["reentry_cooldown_min"] * 60

    t_sym, t_dollars, stop_hit = tsym, tval, None
    entry_confirm = None
    # take-profit trim fires once per tactical position (retro 2026-11-25: it re-fired every run on the halving residual)
    tp_done = {k: v for k, v in (sstate.get("tp_trimmed") or {}).items() if k == tsym}
    tp_now = None
    pm_shares = 0  # premarket whole-share cap for this run's buy (1 normal, 2 high conviction)
    if not active:
        reasons.append("market closed: preview only, no orders")
    else:
        if pre: reasons.append("PREMARKET session: tactical only, whole-share limit orders (extended_hours); core unchanged")
        if tsym and tcost and tpnl_pct <= -stop_pct:
            t_dollars = 0.0; stop_hit = tsym; reasons.append(f"TACTICAL stop: {tsym} {tpnl_pct:+.2f}% <= -{stop_pct:.2f}%")
        elif tsym and tcost and tpnl_pct >= tp_pct and not (p["tp_once"] and tp_done.get(tsym)):
            t_dollars = tval / 2; tp_now = tsym; reasons.append(f"TACTICAL take-profit trim: {tsym} {tpnl_pct:+.2f}% >= {tp_pct:.2f}%")
        elif tsym == "TQQQ":
            late_cut = open_now and p.get("late_entry_cutoff_min") is not None and mtc is not None and mtc <= p["late_entry_cutoff_min"]
            if score >= ent and not day_stopped and "no_new_tactical" not in flags:
                if late_cut:
                    t_dollars = tval
                    reasons.append(f"TACTICAL add-on blocked: <= {p['late_entry_cutoff_min']} min to close (late_entry_cutoff)")
                else:
                    base_sz = size_long(score)
                    ws_pnl = p.get("win_scale_pnl_pct")
                    if open_now and ws_pnl is not None and tcost and tpnl_pct >= ws_pnl and abs(score) >= p.get("win_scale_score", 0.40):
                        boosted = min(cap, max(base_sz, cap * p.get("win_scale_cap_frac", 0.85)))
                        if boosted > base_sz + 1e-9:
                            reasons.append(f"TACTICAL winner scale-up: TQQQ {tpnl_pct:+.2f}% >= +{ws_pnl:.1f}% and score {score:+.2f} -> target ${boosted:.2f}")
                        base_sz = boosted
                    t_dollars = max(base_sz, min(tval, cap))
            elif score > p["hold"]: t_dollars = tval
            else: t_dollars = 0.0; reasons.append(f"TACTICAL exit TQQQ: score {score:+.2f} <= {p['hold']}")
        elif tsym == "SQQQ":
            late_cut = open_now and p.get("late_entry_cutoff_min") is not None and mtc is not None and mtc <= p["late_entry_cutoff_min"]
            if score <= -ent and not day_stopped and "no_sqqq" not in flags and mS_eff > 0:
                if late_cut:
                    t_dollars = tval
                    reasons.append(f"TACTICAL add-on blocked: <= {p['late_entry_cutoff_min']} min to close (late_entry_cutoff)")
                else:
                    base_sz = size_short(score)
                    ws_pnl = p.get("win_scale_pnl_pct")
                    if open_now and ws_pnl is not None and tcost and tpnl_pct >= ws_pnl and abs(score) >= p.get("win_scale_score", 0.40):
                        boosted = min(cap, max(base_sz, cap * p.get("win_scale_cap_frac", 0.85)))
                        if boosted > base_sz + 1e-9:
                            reasons.append(f"TACTICAL winner scale-up: SQQQ {tpnl_pct:+.2f}% >= +{ws_pnl:.1f}% and score {score:+.2f} -> target ${boosted:.2f}")
                        base_sz = boosted
                    t_dollars = max(base_sz, min(tval, cap))
            elif score < -p["hold"]: t_dollars = tval
            else: t_dollars = 0.0; reasons.append(f"TACTICAL exit SQQQ: score {score:+.2f} >= {-p['hold']}")
        else:
            blocked_new = day_stopped or "no_new_tactical" in flags or "tactical_flat" in flags or eod_run
            if open_now and p.get("late_entry_cutoff_min") is not None and mtc is not None and mtc <= p["late_entry_cutoff_min"] and not blocked_new and abs(score) >= ent:
                blocked_new = True
                reasons.append(f"TACTICAL entry blocked: <= {p['late_entry_cutoff_min']} min to close (late_entry_cutoff)")
            lvl = p.get("entry_confirm_level")
            if lvl is not None and open_now and not blocked_new and abs(score) >= ent:
                ref = ref_score(sstate, now, p["entry_confirm_min_age"], p["entry_confirm_max_age"])
                ok = ref is not None and (ref[1] >= lvl if score > 0 else ref[1] <= -lvl)
                entry_confirm = {"ref_score": ref[1] if ref else None, "ref_age_min": round(ref[2], 1) if ref else None,
                                 "need": f"{'>=' if score > 0 else '<='} {lvl if score > 0 else -lvl:+.2f}", "confirmed": ok}
                if not ok:
                    blocked_new = True
                    reasons.append("TACTICAL entry not confirmed: score %+.2f now, but %s -> no new entry this run" % (
                        score, f"score {ref[2]:.0f} min ago was {ref[1]:+.2f} (need {entry_confirm['need']})" if ref
                        else f"no regular-session score {p['entry_confirm_min_age']}-{p['entry_confirm_max_age']} min old yet"))
            gb = p.get("gap_block_pct")
            if gb is not None and open_now and not blocked_new and abs(score) >= ent \
                    and getattr(ctx, "today", None) is not None and getattr(ctx, "prev_close", None):
                gap = (float(ctx.today["Open"].iloc[0]) / ctx.prev_close - 1) * 100
                mso = (now - now.replace(hour=9, minute=30, second=0, microsecond=0)).total_seconds() / 60
                if mso < p["gap_block_min"] and ((gap >= gb and score < 0) or (gap <= -gb and score > 0)):
                    blocked_new = True
                    reasons.append("TACTICAL entry blocked: %s against a %+.2f%% opening gap in the first %d min (gap_block, retro 2026-12-16)" % (
                        "SQQQ" if score < 0 else "TQQQ", gap, p["gap_block_min"]))
            if not blocked_new and score >= ent and core_q["SQQQ"] < 1e-9 and not cooling("TQQQ"):
                t_sym, t_dollars = "TQQQ", size_long(score); reasons.append(f"TACTICAL entry TQQQ: score {score:+.2f}, size x{mL:.2f}")
            elif not blocked_new and sqqq_ok and not cooling("SQQQ"):
                t_sym, t_dollars = "SQQQ", size_short(score)
                hf = f"; high-fear size x{mS_eff:.2f}" if "sqqq_high_fear" in flags else ""
                reasons.append(f"TACTICAL entry SQQQ (bear trend + bear intraday{hf}): score {score:+.2f}")
            else:
                t_sym, t_dollars = None, 0.0
            if t_sym and t_dollars < p["min_tact"]:
                reasons.append(f"tactical size ${t_dollars:.2f} < ${p['min_tact']} -> skip"); t_sym, t_dollars = None, 0.0
        if pre and t_sym and t_dollars > tval + 1e-9:   # premarket buy: whole shares only
            d_ = 1 if t_sym == "TQQQ" else -1
            eff = abs(score) * (mL if d_ > 0 else mS_eff) * (rL if d_ > 0 else rS)
            pm_shares = p["premarket_max_shares"] if eff >= p["premarket_high_conviction"] else 1
            ask_ = prices[t_sym].get("ask") or px[t_sym]
            held_whole = int(math.floor(tact_q[t_sym] + 1e-9))
            pm_shares = max(0, min(pm_shares, p["premarket_max_shares"] - held_whole))
            afford = int(math.floor(max(0.0, t_dollars - tval) / ask_ + 1e-9)) if ask_ else 0
            n = min(pm_shares, afford)
            reasons.append(f"PREMARKET sizing: effective conviction {eff:.2f} (|score| x size x research; high >= {p['premarket_high_conviction']}) "
                           f"-> cap {pm_shares} sh; tactical ${t_dollars - tval:.2f} affords {afford} sh @ {ask_:.2f} -> {n} sh")
            if n < 1:
                reasons.append("PREMARKET: tactical size cannot afford 1 whole share -> no buy"); t_dollars = tval
                if tval < 1e-9: t_sym = None
            else:
                pm_shares = n; t_dollars = tval + n * ask_
        if "tactical_flat" in flags and t_sym:
            t_dollars = 0.0; reasons.append("event window: tactical flat")
        if day_stopped and t_sym and t_dollars > tval: t_dollars = tval
        if day_stopped: reasons.append(f"TACTICAL day stop (losses {tt.get('losses',0)}, P&L ${tt.get('pnl',0):.2f}): no new tactical risk")
        # end of day
        if t_sym == "SQQQ" and mtc is not None and mtc <= 15.5:
            t_dollars = 0.0; reasons.append("SQQQ must be flat by 3:50 PM ET — never overnight")
        if t_sym == "TQQQ" and eod_run:
            keep = core_on and "no_tactical_overnight" not in flags
            if not keep: t_dollars = 0.0
            reasons.append(f"EOD: tactical TQQQ {'held overnight (core ON, overnight drift)' if keep else 'flattened (core OFF or overnight event)'}")

    # ---- combine ----
    tgt = {"TQQQ": core_target + (t_dollars if t_sym == "TQQQ" else 0.0), "SQQQ": t_dollars if t_sym == "SQQQ" else 0.0}
    if tgt["TQQQ"] > 0 and tgt["SQQQ"] > 0:  # never both
        tgt["SQQQ"] = 0.0; reasons.append("never hold both: SQQQ target dropped")
    cur = {s: hq[s] * px[s] for s in px}
    orders = []
    if active:
        legs = []  # (symbol, sleeve, delta_dollars, full_close_qty)
        if core_run and not pre:
            cd = core_target - core_val
            if (core_target < 1e-9 and core_val > 0.25) or (core_val < 0.25 and core_target >= p["rebalance_min"]) \
                    or abs(cd) >= max(p["rebalance_min"], 0.05 * equity):
                legs.append(("TQQQ", "core", cd, core_q["TQQQ"] if core_target < 1e-9 else None))
        for sym in ("TQQQ", "SQQQ"):
            tcur = tval if tsym == sym else 0.0
            ttgt = t_dollars if t_sym == sym else 0.0
            td = ttgt - tcur
            if (ttgt < 1e-9 and tcur > 0.25) or abs(td) >= p["rebalance_min"] or (stop_hit == sym and tcur > 0.25) \
                    or (pre and td > 1e-9 and pm_shares >= 1):
                legs.append((sym, "tactical", td, tact_q[sym] if ttgt < 1e-9 else None))
        # net opposite-direction legs on the same symbol
        net = {}
        for sym, sl_, dlt, fq in legs:
            if sym in net and np.sign(net[sym][0][1]) != np.sign(dlt):
                tot = net[sym][0][1] + dlt; big = max(net[sym] + [(sl_, dlt, fq)], key=lambda x: abs(x[1]))
                net[sym] = [(big[0], tot, None)]
            else:
                net.setdefault(sym, []).append((sl_, dlt, fq))
        sells = [(sym, sl_, dlt, fq) for sym, L in net.items() for sl_, dlt, fq in L if dlt < -1e-9]
        buys = [(sym, sl_, dlt, fq) for sym, L in net.items() for sl_, dlt, fq in L if dlt > 1e-9]
        for sym, sl_, dlt, fq in sells:
            orders.append(dict(side="sell", symbol=sym, dollars=round(-dlt, 2), quantity=round(fq, 6) if fq else None,
                               close_position=bool(fq), sleeve=sl_))
        avail = (cash + sum(o["dollars"] for o in orders)) * (1 - p["cash_buffer_pct"] / 100)
        for sym, sl_, dlt, fq in sorted(buys, key=lambda x: x[1] != "core"):
            amt = min(dlt, avail)
            if pre and sym == t_sym and sl_ == "tactical":
                ask_ = prices[sym].get("ask") or px[sym]
                n = min(pm_shares, int(math.floor(avail / ask_ + 1e-9)) if ask_ else 0)
                if n < 1:
                    reasons.append(f"PREMARKET: cash minus buffer ${avail:.2f} cannot buy 1 {sym} @ {ask_:.2f} -> no buy"); continue
                amt = round(n * ask_, 2)
            if amt >= 1.0:
                avail -= amt
                orders.append(dict(side="buy", symbol=sym, dollars=round(amt, 2), quantity=None, close_position=False, sleeve=sl_))
        if any(o["side"] == "buy" and o["symbol"] == "SQQQ" for o in orders) and (cur["TQQQ"] > 0.25 and not any(
                o["side"] == "sell" and o["symbol"] == "TQQQ" and o["close_position"] for o in orders)):
            orders = [o for o in orders if not (o["side"] == "buy" and o["symbol"] == "SQQQ")]
            reasons.append("never hold both: SQQQ buy dropped")
        # forced daily trade
        traded = book.get("trades_today", 0) > 0 and book.get("day") == now.date().isoformat()
        forced_window = open_now and mtc is not None and mtc <= 30.5 and (mtc > 15.5 or core_on)
        if not traded and not orders and forced_window:
            f_sqqq = (score < 0 and core_bear_trend and "no_sqqq" not in flags and mS_eff > 0 and mtc > 15.5 and cur["TQQQ"] < 1e-9)
            fs = "SQQQ" if f_sqqq else "TQQQ"
            if fs == "TQQQ" and cur["SQQQ"] > 1e-9:
                orders.append(dict(side="sell", symbol="SQQQ", dollars=round(cur["SQQQ"], 2), quantity=round(hq["SQQQ"], 6), close_position=True, sleeve="tactical", forced=True))
            elif cash * (1 - p["cash_buffer_pct"] / 100) >= p["forced_min"]:
                orders.append(dict(side="buy", symbol=fs, dollars=p["forced_min"], quantity=None, close_position=False, sleeve="tactical", forced=True))
            elif cur["TQQQ"] >= p["forced_min"]:
                orders.append(dict(side="sell", symbol="TQQQ", dollars=p["forced_min"], quantity=None, close_position=False, sleeve="core", forced=True))
            reasons.append("FORCED daily trade: no trade yet today by the 3:30 PM ET run -> minimum $5 trade")
    if pre:
        kept = []
        for o in orders:
            o.update(premarket_order_plan(o, prices[o["symbol"]], p, pm_shares, held_qty=hq[o["symbol"]]))
            if o.get("note"): reasons.append(o["note"])
            if o["legs"]: kept.append(o)
        orders = kept
    else:
        for o in orders:
            o.update(order_plan(o, prices[o["symbol"]]))

    target = "TQQQ" if tgt["TQQQ"] > 0.5 else ("SQQQ" if tgt["SQQQ"] > 0.5 else "CASH")
    conviction = round(min(1.0, (0.6 if core_on else 0.0) + 0.4 * min(1.0, abs(score) / 0.7)), 3) if target != "CASH" else round(min(1.0, abs(score)), 3)
    return {
        "as_of": now.isoformat(), "session": session, "market_open": open_now, "minutes_to_close": None if mtc is None else round(mtc, 1),
        "core_decision_run": core_run, "eod_run": eod_run,
        "target": target, "target_dollars": {k: round(v, 2) for k, v in tgt.items()}, "conviction": conviction,
        "core": {"rule_D_on": core_on, "target_dollars": round(core_target, 2), "current_dollars": round(core_val, 2),
                 "trend": t200 and t200.get("state"), "rv20": rv and rv.get("value"), "nfci_minus_avg13": nf and nf.get("value")},
        "tactical": {"score": round(score, 3), "symbol": t_sym, "target_dollars": round(t_dollars, 2), "current": tsym,
                     "current_dollars": round(tval, 2), "pnl_pct": round(tpnl_pct, 2), "cap": round(cap, 2),
                     "size_mult_long": round(mL, 3), "size_mult_short": round(mS_eff, 3), "research": research, "research_mult": {"TQQQ": round(rL, 3), "SQQQ": round(rS, 3)}, "stop_pct": round(stop_pct, 2), "entry_confirm": entry_confirm,
                     "take_profit_pct": round(tp_pct, 2), "entry": ent, "day_stopped": day_stopped, "sqqq_eligible": sqqq_ok, "flags": flags},
        "account": {"cash": cash, "equity": equity, "holdings_qty": hq, "prices": px},
        "orders": orders, "stop_hit": stop_hit, "signals": sig, "reasons": reasons,
        "tp_trimmed": ({**tp_done, tp_now: True} if tp_now else tp_done) if active else (sstate.get("tp_trimmed") or {}),
    }


def order_plan(o, q):
    """Robinhood rules: limit orders = whole shares only; fractional/dollar orders = market+gfd+regular hours.
    Prefer whole-share limit; use fractional market (guard exception, tight spread) for the remainder."""
    bid, ask = q.get("bid"), q.get("ask"); last = q.get("last") or ((bid + ask) / 2 if bid and ask else None)
    mid = (bid + ask) / 2 if bid and ask else last
    if o["side"] == "buy":
        lim = round(min(ask or last, mid * 1.002), 2) if mid else None
        whole = int(o["dollars"] // lim) if lim else 0
        rem = o["dollars"] - whole * (lim or 0)
    else:
        lim = round(max(bid or last, mid * 0.998), 2) if mid else None
        qty = o["quantity"] if o.get("quantity") else (o["dollars"] / mid if mid else 0)
        whole = int(math.floor(qty + 1e-9)); rem = (qty - whole) * (mid or 0)
    plan = {"ref_price": mid, "legs": []}
    if whole >= 1:
        plan["legs"].append({"type": "limit", "quantity": str(whole), "limit_price": f"{lim:.2f}", "time_in_force": "gfd"})
    if rem >= 1.0:
        leg = {"type": "market", "time_in_force": "gfd", "market_hours": "regular_hours"}
        if o["side"] == "buy": leg["dollar_amount"] = f"{rem:.2f}"
        else: leg["quantity"] = f"{(qty - whole):.6f}"
        plan["legs"].append(leg)
    elif o["side"] == "sell" and o.get("close_position") and rem > 0:
        plan["legs"].append({"type": "market", "time_in_force": "gfd", "market_hours": "regular_hours", "quantity": f"{(qty - whole):.6f}"})
    return plan


def premarket_order_plan(o, q, p=P, max_buy_shares=None, held_qty=None):
    """Extended-hours legs: Robinhood executes only WHOLE-SHARE LIMIT orders outside regular hours.
    Buy limit at the ask, sell limit at the bid, each kept within premarket_limit_max_dev_pct of mid (guard rule).
    Buy qty <= premarket_max_shares and <= dollars/limit. A fractional remainder of a sell is left for the
    regular session (noted in `note`)."""
    bid, ask = q.get("bid"), q.get("ask"); last = q.get("last") or ((bid + ask) / 2 if bid and ask else None)
    mid = (bid + ask) / 2 if bid and ask else last
    plan = {"ref_price": mid, "legs": [], "session": "extended"}
    if not mid:
        plan["note"] = f"PREMARKET: no quote for {o['symbol']} -> no order"; return plan
    dev = p["premarket_limit_max_dev_pct"] / 100
    cap = int(p["premarket_max_shares"] if max_buy_shares is None else min(max_buy_shares, p["premarket_max_shares"]))
    if o["side"] == "buy":
        lim = round(min(ask or mid, mid * (1 + dev)), 2)
        n = min(cap, int(math.floor(o["dollars"] / lim + 1e-9)))
        if n < 1:
            plan["note"] = f"PREMARKET: ${o['dollars']:.2f} cannot buy 1 whole {o['symbol']} @ {lim:.2f} -> no order"; return plan
        o["dollars"] = round(n * lim, 2)
    else:
        lim = round(max(bid or mid, mid * (1 - dev)), 2)
        qty = o["quantity"] if o.get("quantity") else o["dollars"] / mid
        n = int(math.floor(qty + (1e-9 if o.get("quantity") else 1e-3)))   # $-sized trims: absorb mid rounding
        if held_qty is not None: n = min(n, int(math.floor(held_qty + 1e-9)))
        rem = max(0.0, qty - n)
        if n < 1:
            plan["note"] = (f"PREMARKET: {o['symbol']} sell of {qty:.6f} sh is fractional only -> cannot sell premarket; "
                            "left for the regular session (fractional market sell at 9:30)"); return plan
        if rem > 1e-6:
            plan["note"] = f"PREMARKET: selling {n} whole {o['symbol']}; fractional remainder {rem:.6f} sh left for the regular session"
            o["close_position"] = False; o["remainder_qty_for_regular"] = round(rem, 6)
        o["quantity"] = n; o["dollars"] = round(n * lim, 2)
    plan["legs"].append({"type": "limit", "quantity": str(n), "limit_price": f"{lim:.2f}", "time_in_force": "gfd",
                         "market_hours": "extended_hours"})
    return plan


# ----------------------------------------------------------------------------- CLI
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--now"); ap.add_argument("--cash", type=float); ap.add_argument("--equity", type=float)
    ap.add_argument("--tqqq-qty", type=float); ap.add_argument("--sqqq-qty", type=float)
    ap.add_argument("--qqq-last", type=float); ap.add_argument("--implied-move-pct", type=float)
    for s in ("tqqq", "sqqq"):
        ap.add_argument(f"--{s}-bid", type=float); ap.add_argument(f"--{s}-ask", type=float); ap.add_argument(f"--{s}-last", type=float)
    ap.add_argument("--compact", action="store_true", help="omit per-signal detail")
    ap.add_argument("--why-draft", action="store_true",
                    help="print the ready-made why object (score + key signals) instead of the full decision")
    a = ap.parse_args()
    now = dt.datetime.fromisoformat(a.now).astimezone(ET) if a.now else dt.datetime.now(ET)
    c = load_cache()
    ctx = Ctx(now, c["daily_close"], c["bars15"], c["bars5"], c["cboe"], c["fred"], c["dix"], a.qqq_last, a.implied_move_pct,
              bars5_ext=c["bars5_ext"], bars15_ext=c["bars15_ext"], leaders15=c.get("leaders15"), live_context=c.get("live_context"))
    book = json.load(open(os.path.join(BASE, "state.json"))) if os.path.exists(os.path.join(BASE, "state.json")) else {}
    sp = os.path.join(BASE, "signals_state.json")
    sstate = json.load(open(sp)) if os.path.exists(sp) else {}
    prices = {}
    for s in ("TQQQ", "SQQQ"):
        b5src = c["bars5_ext"] if ctx.session == "premarket" else c["bars5"]
        b5 = b5src.get(s) if b5src else None
        b5 = b5[b5.index + pd.Timedelta(minutes=5) <= now] if b5 is not None else None
        last = getattr(a, f"{s.lower()}_last") or (float(b5["Close"].dropna().iloc[-1]) if b5 is not None and len(b5) else float(c["daily_close"][s].dropna().iloc[-1]))
        bid, ask = getattr(a, f"{s.lower()}_bid"), getattr(a, f"{s.lower()}_ask")
        prices[s] = {"bid": bid or last, "ask": ask or last, "last": last if not (bid and ask) else (bid + ask) / 2}
    eq_guess = book.get("expected_cash", 100.0) + sum(book.get("positions", {}).get(s, {}).get("qty", 0) * prices[s]["last"] for s in prices)
    acct = {"cash": a.cash if a.cash is not None else book.get("expected_cash", 100.0),
            "equity": a.equity if a.equity is not None else eq_guess}
    if a.tqqq_qty is not None: acct["tqqq_qty"] = a.tqqq_qty
    if a.sqqq_qty is not None: acct["sqqq_qty"] = a.sqqq_qty
    d = decide(ctx, acct, book, prices, sstate, research=load_research(ctx.now))
    d["context"] = market_context()   # informational only (does not change orders)
    d["why"] = why_draft(d)
    if d["stop_hit"]:
        sstate.setdefault("cooldown", {})[d["stop_hit"]] = now.isoformat()
    dirty = False
    if d["stop_hit"] or d.get("tp_trimmed", {}) != (sstate.get("tp_trimmed") or {}):
        sstate["tp_trimmed"] = d.get("tp_trimmed", {}); dirty = True
    if not a.now and mktcal.is_open(now):   # live regular-session run: keep the score history for entry confirmation
        record_score(sstate, now, d["tactical"]["score"]); dirty = True
    if dirty:
        json.dump(sstate, open(sp, "w"))
    with open(os.path.join(BASE, "last_decision.json"), "w") as f:
        json.dump(d, f, indent=2, default=str)
    why_path = os.path.join(BASE, "last_why.json")
    with open(why_path, "w") as f:
        json.dump(d.get("why") or {}, f, indent=2, default=str)
        f.write("\n")
    if a.why_draft:
        print(json.dumps(d.get("why") or {}, indent=2, default=str))
        return
    if a.compact:
        d = {k: v for k, v in d.items() if k != "signals"}
        d["signals"] = [{k: s.get(k) for k in ("name", "value", "vote", "weight")} for s in json.load(open(os.path.join(BASE, "last_decision.json")))["signals"]]
    print(json.dumps(d, indent=1, default=str))


if __name__ == "__main__":
    main()
