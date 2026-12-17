#!/usr/bin/env python3
"""Fetch free market inputs into data_cache/. Every source is optional; failures are reported, not fatal.

Outputs:
  data_cache/daily.pkl       DataFrame dict {Open,High,Low,Close,Volume} x symbols (3y daily, yfinance)
  data_cache/intra_5m.pkl    QQQ/TQQQ/SQQQ 5-minute bars, last 5 days (incl. today), tz America/New_York, REGULAR session only
  data_cache/intra_15m.pkl   same, 15-minute, last 60 days (regular session only)
  data_cache/intra_5m_ext.pkl  5-minute bars INCLUDING pre/post-market (prepost=True, 4:00-20:00 ET), last 5 days.
                             Used only for premarket runs (premarket_gap / premarket_trend, TQQQ/SQQQ price fallback).
                             Kept as a separate file so regular-session modules keep reading the prepost=False bars
                             exactly as before (signals.py also RTH-filters them defensively).
  data_cache/fred.pkl        dict of FRED series (T10Y3M, BAMLH0A0HYM2, NFCI, DFF)
  data_cache/cboe.pkl        Cboe VIX/VIX9D/VIX3M/VIX6M/VVIX/SKEW/VXN daily closes
  data_cache/dix.pkl         SqueezeMetrics DIX/GEX (SPX)
Daily-close sources refresh at most every 6h (use --full to force); intraday refreshes every run.
  data_cache/intra_15m_leaders.pkl  NVDA MSFT AAPL AMZN META GOOGL AVGO TSLA SMH 15m RTH bars, 60 days (hourly refresh)
  data_cache/context.json    sources.py: live futures/VIX9D-VIX-VIX3M/10y/DXY/leaders/semis/RSP + Cboe put/call,
                             USD econ calendar, mega-cap earnings, RSS headlines (all fail-soft, parallel, <= 6 s)
  data_cache/manifest.json   per-source status, row counts, last timestamp

NOTE — Robinhood MCP data (called by Trader directly, not from this script; no API key on the box):
  user-Robinhood.get_equity_quotes(symbols=[QQQ,TQQQ,SQQQ])  -> real-time bid/ask/last (authoritative for orders)
  user-Robinhood.get_equity_historicals(...)                 -> OHLCV bars (backup if yfinance fails)
  user-Robinhood.get_index_quotes / get_index_historicals    -> NDX / VIX index levels
  user-Robinhood.get_equity_technical_indicators             -> RSI/SMA etc. as a cross-check
  Pass the live QQQ quote into signals.py with --qqq-last / --qqq-bid / --qqq-ask to override stale yfinance prices.
"""
import json, os, sys, time, io, warnings, datetime as dt
warnings.filterwarnings("ignore")
import pandas as pd

BASE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(BASE, "data_cache")
os.makedirs(CACHE, exist_ok=True)
DAILY = ["QQQ", "TQQQ", "SQQQ", "^VIX", "^VIX3M", "^VXN", "NQ=F", "^TNX", "DX-Y.NYB", "SMH", "HYG", "IEF"]
INTRA = ["QQQ", "TQQQ", "SQQQ"]
LEADERS15 = ["NVDA", "MSFT", "AAPL", "AMZN", "META", "GOOGL", "AVGO", "TSLA", "SMH"]  # ov_leaders backtest/fallback bars
LEADERS_HOURS = 1  # leaders 15m bars refresh at most hourly (live readings come from sources.py every run)
FRED = ["NFCI", "WALCL", "WTREGEN", "RRPONTSYD", "T10Y3M", "BAMLH0A0HYM2", "DFF"]  # fetched SERIALLY (FRED throttles parallel)
CBOE = ["VIX", "VIX9D", "VIX3M", "VIX6M", "VVIX", "SKEW", "VXN"]
SLOW_HOURS = 6  # daily-close sources refresh at most every 6h unless --full
ET = "America/New_York"


def _yf():
    import yfinance as yf
    return yf


def fetch_daily(man):
    yf = _yf()
    try:
        df = yf.download(DAILY, period="3y", interval="1d", auto_adjust=True, progress=False, group_by="column", threads=True)
        out = {}
        for f in ["Open", "High", "Low", "Close", "Volume"]:
            out[f] = df[f]
        pd.to_pickle(out, os.path.join(CACHE, "daily.pkl"))
        for s in DAILY:
            c = out["Close"][s].dropna() if s in out["Close"] else pd.Series(dtype=float)
            man[f"daily:{s}"] = {"ok": len(c) > 0, "rows": int(len(c)), "last": str(c.index[-1].date()) if len(c) else None,
                                 "last_close": float(c.iloc[-1]) if len(c) else None}
    except Exception as e:
        man["daily"] = {"ok": False, "error": repr(e)[:300]}


def fetch_intra(man, interval, period, name, prepost=False):
    yf = _yf()
    try:
        df = yf.download(INTRA, period=period, interval=interval, auto_adjust=False, prepost=prepost,
                         progress=False, group_by="column", threads=True)
        if df.index.tz is None:
            df.index = df.index.tz_localize("UTC")
        df.index = df.index.tz_convert(ET)
        out = {f: df[f] for f in ["Open", "High", "Low", "Close", "Volume"]}
        pd.to_pickle(out, os.path.join(CACHE, f"{name}.pkl"))
        c = out["Close"]["QQQ"].dropna()
        man[name] = {"ok": len(c) > 0, "rows": int(len(c)), "last": str(c.index[-1]) if len(c) else None}
    except Exception as e:
        man[name] = {"ok": False, "error": repr(e)[:300]}


def fetch_leaders15(man):
    """Mega-cap leaders + SMH 15-minute RTH bars, last 60 days (one yfinance call, ~1 s). For signals/ov_leaders.py."""
    yf = _yf()
    try:
        df = yf.download(LEADERS15, period="60d", interval="15m", auto_adjust=False, prepost=False,
                         progress=False, group_by="column", threads=True, timeout=10)
        if df.index.tz is None:
            df.index = df.index.tz_localize("UTC")
        df.index = df.index.tz_convert(ET)
        out = {f: df[f] for f in ["Open", "High", "Low", "Close", "Volume"]}
        n = int(out["Close"].notna().any(axis=1).sum())
        if n == 0:
            raise ValueError("empty")
        pd.to_pickle(out, os.path.join(CACHE, "intra_15m_leaders.pkl"))
        man["leaders15"] = {"ok": True, "rows": n, "last": str(out["Close"].dropna(how="all").index[-1])}
    except Exception as e:
        man["leaders15"] = {"ok": False, "error": repr(e)[:200]}


def fetch_context(man):
    """sources.py: live futures/VIX term/10y/DXY/leaders (every run, ~0.2 s) + cached put/call, calendar, earnings,
    RSS headlines. Parallel, 6 s wall-clock cap, keeps last good copy. See sources.py."""
    try:
        import sources
        _c, st = sources.refresh()
        for k, v in st.items():
            if not k.startswith("_"):
                man[f"ctx:{k}"] = v
        man["ctx_elapsed_s"] = st.get("_elapsed_s")
    except Exception as e:
        man["ctx"] = {"ok": False, "error": repr(e)[:200]}


def _get(url, timeout=15):
    import requests
    r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=timeout)
    r.raise_for_status()
    return r.text


def fetch_fred(man):
    out = {}
    for sid in FRED:
        try:
            d = pd.read_csv(io.StringIO(_get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}"))); d.columns = ["date", "v"]
            s = pd.to_numeric(d.set_index(pd.to_datetime(d["date"]))["v"], errors="coerce").dropna()
            out[sid] = s
            man[f"fred:{sid}"] = {"ok": True, "rows": int(len(s)), "last": str(s.index[-1].date()), "value": float(s.iloc[-1])}
        except Exception as e:
            man[f"fred:{sid}"] = {"ok": False, "error": repr(e)[:200]}
        time.sleep(0.4)
    old = os.path.join(CACHE, "fred.pkl")
    if os.path.exists(old):  # keep last good copy of any series that failed this time
        try:
            prev = pd.read_pickle(old)
            for k, v in prev.items():
                out.setdefault(k, v)
        except Exception:
            pass
    pd.to_pickle(out, os.path.join(CACHE, "fred.pkl"))


def fetch_cboe(man):
    """Cboe official daily index closes (VIX term structure, VVIX, VXN, SKEW). Used for vol regime / sizing."""
    out = {}
    for sym in CBOE:
        try:
            d = pd.read_csv(io.StringIO(_get(f"https://cdn-api.cboe.com/api/global/us_indices/daily_prices/{sym}_History.csv")))
            d.columns = [c.strip().upper() for c in d.columns]
            col = "CLOSE" if "CLOSE" in d.columns else d.columns[-1]
            s = pd.to_numeric(d.set_index(pd.to_datetime(d["DATE"]))[col], errors="coerce").dropna()
            if sym == "VVIX":
                s = s[s.index >= "2006-04-01"]
            out[sym] = s
            man[f"cboe:{sym}"] = {"ok": True, "rows": int(len(s)), "last": str(s.index[-1].date()), "value": float(s.iloc[-1])}
        except Exception as e:
            man[f"cboe:{sym}"] = {"ok": False, "error": repr(e)[:200]}
    pd.to_pickle(out, os.path.join(CACHE, "cboe.pkl"))


def fetch_dix(man):
    """SqueezeMetrics public DIX/GEX (SPX). GEX = vol-regime input (negative GEX -> wider ranges). DIX lag 1 day."""
    try:
        d = pd.read_csv(io.StringIO(_get("https://squeezemetrics.com/monitor/static/DIX.csv")))
        d["date"] = pd.to_datetime(d["date"]); d = d.set_index("date")[["price", "dix", "gex"]]
        pd.to_pickle(d, os.path.join(CACHE, "dix.pkl"))
        man["squeeze:DIX"] = {"ok": True, "rows": int(len(d)), "last": str(d.index[-1].date()),
                              "dix": float(d["dix"].iloc[-1]), "gex": float(d["gex"].iloc[-1])}
    except Exception as e:
        man["squeeze:DIX"] = {"ok": False, "error": repr(e)[:200]}


def _fresh(name, hours):
    p = os.path.join(CACHE, name)
    return os.path.exists(p) and (time.time() - os.path.getmtime(p)) < hours * 3600


def main():
    t0 = time.time()
    old = {}
    mp = os.path.join(CACHE, "manifest.json")
    if os.path.exists(mp):
        try:
            old = json.load(open(mp))
        except Exception:
            old = {}
    man = {"fetched_at": dt.datetime.now(dt.timezone.utc).astimezone().isoformat()}
    full = "--full" in sys.argv
    slow = [("daily.pkl", fetch_daily, "daily:"), ("cboe.pkl", fetch_cboe, "cboe:"),
            ("fred.pkl", fetch_fred, "fred:"), ("dix.pkl", fetch_dix, "squeeze:")]
    for fname, fn, prefix in slow:
        if not full and _fresh(fname, SLOW_HOURS) and any(k.startswith(prefix) and v.get("ok") for k, v in old.items() if isinstance(v, dict)):
            man.update({k: dict(v, cached=True) for k, v in old.items() if k.startswith(prefix)})
        else:
            fn(man)
    fetch_intra(man, "5m", "5d", "intra_5m")
    fetch_intra(man, "15m", "60d", "intra_15m")
    fetch_intra(man, "5m", "5d", "intra_5m_ext", prepost=True)  # pre/post-market bars for premarket runs
    if not full and _fresh("intra_15m_leaders.pkl", LEADERS_HOURS) and old.get("leaders15", {}).get("ok"):
        man["leaders15"] = dict(old["leaders15"], cached=True)
    else:
        fetch_leaders15(man)
    fetch_context(man)
    man["elapsed_s"] = round(time.time() - t0, 1)
    with open(os.path.join(CACHE, "manifest.json"), "w") as f:
        json.dump(man, f, indent=2)
    bad = [k for k, v in man.items() if isinstance(v, dict) and not v.get("ok")]
    print(json.dumps({"data_ok": len(bad) == 0, "failed_sources": bad, "elapsed_s": man["elapsed_s"],
                      "qqq_last_daily": man.get("daily:QQQ", {}).get("last"),
                      "intra_5m_last": man.get("intra_5m", {}).get("last")}))
    return 0  # never fail the run; signals.py degrades gracefully


if __name__ == "__main__":
    sys.exit(main())
