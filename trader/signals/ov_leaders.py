"""Mega-cap leadership / breadth overlay (added 2026-11-27, "more data sources").

Inputs: the 8 Nasdaq-100 leaders (NVDA MSFT AAPL AMZN META GOOGL AVGO TSLA) + SMH, day % change vs prior close.
  live      -> ctx.live_context (sources.py Yahoo spark summary, <= 10 min old; includes premarket prices)
  backtest  -> ctx.leaders15 (15-minute RTH bars, data_cache/intra_15m_leaders.pkl), bars completed by `now` only
Use: SIZE-ONLY, cuts only (never adds size, never votes unless PARAMS['weight'] > 0, never touches stops/guard):
  long  x cut when breadth <= 2/8 up AND weighted leader move <= -thr  (QQQ rally not confirmed by the leaders)
  short x cut when breadth >= 6/8 up AND weighted leader move >= +thr  (fading broad mega-cap strength)
Backtest 2026-11-27 (59 sessions 09-04 -> 11-27, BACKTEST.md "Leaders overlay"): the size cut did not help
(cut 0.85: -0.57% vs -0.53% baseline, MaxDD -7.30 vs -7.27; cut 0.70 worse) and voting hurt badly (w0.5: -2.34%;
w1.0: -6.42%). So the shipped default is INFORMATIONAL: cut=1.0 (no-op), weight=0. The reading is logged in the
decision signals + why notes. Re-test before turning the cut or the vote on."""
import datetime as dt
import pandas as pd
from signals import out, clip
NAME, LAYER = "leaders", "overlay"
LEADERS = ["NVDA", "MSFT", "AAPL", "AMZN", "META", "GOOGL", "AVGO", "TSLA"]
LEADER_W = {"NVDA": 9.0, "MSFT": 8.0, "AAPL": 8.0, "AMZN": 5.5, "META": 4.0, "GOOGL": 6.0, "AVGO": 5.0, "TSLA": 3.5}
PARAMS = dict(cut=1.0, lo_breadth=0.25, hi_breadth=0.75, thr_pct=0.3, weight=0.0, vote_scale_pct=1.0, live_max_age_min=10)


def from_bars(bars, now):
    """Leaders summary from 15m bars completed by `now` (day move vs the prior session's last close)."""
    if not bars: return None
    d = now.date(); mv = {}
    for s in LEADERS + ["SMH"]:
        df = bars.get(s)
        if df is None or not len(df): continue
        c = df["Close"].dropna()
        c = c[c.index + pd.Timedelta(minutes=15) <= now]
        prev, today = c[c.index.date < d], c[c.index.date == d]
        if len(prev) and len(today):
            mv[s] = (float(today.iloc[-1]) / float(prev.iloc[-1]) - 1) * 100
    lead = {s: v for s, v in mv.items() if s in LEADER_W}
    if len(lead) < 6: return None
    w = sum(LEADER_W[s] for s in lead)
    o = dict(leaders_up=sum(v > 0 for v in lead.values()), leaders_n=len(lead),
             leaders_wavg_pct=round(sum(lead[s] * LEADER_W[s] for s in lead) / w, 3))
    o["leaders_breadth"] = round(o["leaders_up"] / o["leaders_n"], 3)
    if "SMH" in mv: o["smh_pct"] = round(mv["SMH"], 3)
    return o


def _live(ctx):
    lc = getattr(ctx, "live_context", None) or {}
    if not lc or "leaders_breadth" not in lc: return None
    try:
        age = (ctx.now - dt.datetime.fromisoformat(lc["_fetched_at"])).total_seconds() / 60
    except Exception:
        return None
    return lc if -2 <= age <= PARAMS["live_max_age_min"] else None


def compute(ctx):
    p = PARAMS
    s = None if ctx.backtest else _live(ctx)
    src = "live"
    if s is None:
        s, src = from_bars(getattr(ctx, "leaders15", None), ctx.now), "bars15"
    if not s:
        return out(NAME, LAYER, None, 0, 0, info="no leaders data")
    b, wv = float(s["leaders_breadth"]), float(s["leaders_wavg_pct"])
    mL = mS = 1.0; info = []
    if b <= p["lo_breadth"] and wv <= -p["thr_pct"]:
        mL = p["cut"]; info.append(f"leaders weak ({s.get('leaders_up')}/{s.get('leaders_n')} up, {wv:+.2f}%) -> soften long")
    if b >= p["hi_breadth"] and wv >= p["thr_pct"]:
        mS = p["cut"]; info.append(f"leaders strong ({s.get('leaders_up')}/{s.get('leaders_n')} up, {wv:+.2f}%) -> soften SQQQ")
    return out(NAME, LAYER, round(b, 3), clip(wv / p["vote_scale_pct"]), p["weight"], size_mult_long=mL, size_mult_short=mS,
               leaders_wavg_pct=round(wv, 3), smh_pct=s.get("smh_pct"), source=src, info="; ".join(info))
