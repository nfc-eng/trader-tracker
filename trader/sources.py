#!/usr/bin/env python3
"""Extra free/keyless market context (added 2026-11-27, Nicholas: "more data sources").

Every fetch is FAIL-SOFT: short timeouts, all sources fetched in parallel under one wall-clock budget,
last good copy kept on failure (marked stale). Never raises. Output: data_cache/context.json

Sources (each verified from the box on 2026-11-27):
  live     Yahoo spark batch (1 HTTP call, ~0.2 s): NQ=F, ES=F futures; ^VIX9D/^VIX/^VIX3M (live term structure);
           ^TNX (10y), DX-Y.NYB (dollar); mega-cap leaders NVDA MSFT AAPL AMZN META GOOGL AVGO TSLA; SMH, SOXX;
           RSP (equal-weight S&P breadth proxy); QQQ.  Refreshed EVERY run (cache 3 min).
  pcr      Cboe daily options market statistics JSON (total / index / equity / ETP put-call ratios). Cache 6 h.
  calendar ForexFactory weekly JSON (nfs.faireconomy.media) -> USD High/Medium events this week. Cache 6 h.
  earnings Nasdaq earnings calendar API, next 7 weekdays, filtered to mega-cap leaders + QQQ top names. Cache 12 h.
  news     Public RSS: CNBC markets, MarketWatch top stories, Yahoo Finance headlines for QQQ/NVDA/^NDX. Cache 20 min.
Leaders 15-minute bars for the backtest/engine live in data_cache/intra_15m_leaders.pkl (written by data.py).
"""
import json, os, re, time, datetime as dt, concurrent.futures as cf
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

BASE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(BASE, "data_cache")
PATH = os.path.join(CACHE, "context.json")
ET = ZoneInfo("America/New_York")
YUA = {"User-Agent": "Mozilla/5.0"}   # Yahoo 429s some full browser UAs from this box; the short UA works (same as data.py)
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}
LEADERS = ["NVDA", "MSFT", "AAPL", "AMZN", "META", "GOOGL", "AVGO", "TSLA"]
# approximate Nasdaq-100 weights (%), only used to weight the leaders' average move
LEADER_W = {"NVDA": 9.0, "MSFT": 8.0, "AAPL": 8.0, "AMZN": 5.5, "META": 4.0, "GOOGL": 6.0, "AVGO": 5.0, "TSLA": 3.5}
LIVE_SYMS = ["NQ=F", "ES=F", "^VIX9D", "^VIX", "^VIX3M", "^TNX", "DX-Y.NYB", "QQQ", "SMH", "SOXX", "RSP"] + LEADERS
EARN_WATCH = set(LEADERS) | {"GOOG", "NFLX", "COST", "ADBE", "AMD", "PEP", "CSCO", "QCOM", "INTC", "TXN", "AMAT", "MU", "LRCX", "ORCL", "CRM", "PANW"}
TTL = {"live": 3 * 60, "pcr": 6 * 3600, "calendar": 6 * 3600, "earnings": 12 * 3600, "news": 20 * 60}
TIMEOUT = 4.0       # per HTTP request
BUDGET = 6.0        # wall-clock for the whole refresh (sources run in parallel)
RSS = [("CNBC", "https://www.cnbc.com/id/100003114/device/rss/rss.html"),
       ("MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_marketpulse"),
       ("Yahoo Finance", "https://feeds.finance.yahoo.com/rss/2.0/headline?s=QQQ,NVDA,%5ENDX&region=US&lang=en-US")]


def _get(url, params=None, timeout=TIMEOUT, as_json=False, headers=None):
    import requests
    r = requests.get(url, params=params, headers=headers or UA, timeout=timeout)
    r.raise_for_status()
    return r.json() if as_json else r.text


def _pct(a, b):
    try:
        return round((float(a) / float(b) - 1) * 100, 3) if a is not None and b else None
    except (TypeError, ValueError, ZeroDivisionError):
        return None


# ----------------------------------------------------------------------------- fetchers (return dict or raise)
def fetch_live():
    prm = {"symbols": ",".join(LIVE_SYMS), "range": "1d", "interval": "5m", "includePrePost": "true"}
    try:
        j = _get("https://query1.finance.yahoo.com/v7/finance/spark", params=prm, as_json=True, headers=YUA, timeout=3.0)
    except Exception:   # 429/5xx on query1 -> one retry on the mirror host
        j = _get("https://query2.finance.yahoo.com/v7/finance/spark", params=prm, as_json=True, headers=YUA, timeout=3.0)
    q = {}
    for x in (j.get("spark") or {}).get("result") or []:
        resp = (x.get("response") or [{}])[0]
        m = resp.get("meta") or {}
        closes = [c for c in (((resp.get("indicators") or {}).get("quote") or [{}])[0].get("close") or []) if c is not None]
        ts = resp.get("timestamp") or []
        last = closes[-1] if closes else m.get("regularMarketPrice")
        prev = m.get("chartPreviousClose") or m.get("previousClose")
        ago30 = closes[-7] if len(closes) >= 7 else None
        q[x["symbol"]] = {"last": last, "prev_close": prev, "chg_pct": _pct(last, prev), "chg_30m_pct": _pct(last, ago30),
                          "time": dt.datetime.fromtimestamp(ts[-1], ET).isoformat() if ts else None}
    if not q:
        raise ValueError("empty spark result")
    return {"quotes": q, "summary": summarize_live(q)}


def summarize_live(q):
    """Compact readings derived from live quotes (pure; used by tests and the engine)."""
    g = lambda s, k="chg_pct": (q.get(s) or {}).get(k)
    lead = {s: g(s) for s in LEADERS if g(s) is not None}
    out = {}
    if lead:
        up = sum(1 for v in lead.values() if v > 0)
        w = sum(LEADER_W[s] for s in lead)
        out.update(leaders_up=up, leaders_n=len(lead), leaders_breadth=round(up / len(lead), 3),
                   leaders_wavg_pct=round(sum(lead[s] * LEADER_W[s] for s in lead) / w, 3),
                   leaders_best=max(lead, key=lead.get), leaders_worst=min(lead, key=lead.get))
    for k, s in (("nq_fut_pct", "NQ=F"), ("es_fut_pct", "ES=F"), ("qqq_pct", "QQQ"), ("smh_pct", "SMH"), ("soxx_pct", "SOXX"),
                 ("rsp_pct", "RSP"), ("dxy_pct", "DX-Y.NYB")):
        if g(s) is not None: out[k] = g(s)
    if g("NQ=F", "chg_30m_pct") is not None: out["nq_fut_30m_pct"] = g("NQ=F", "chg_30m_pct")
    if g("SMH") is not None and g("QQQ") is not None: out["semis_vs_qqq_pct"] = round(g("SMH") - g("QQQ"), 3)
    tnx, tnx_prev = (q.get("^TNX") or {}).get("last"), (q.get("^TNX") or {}).get("prev_close")
    if tnx is not None:
        out["tnx"] = round(float(tnx), 3)
        if tnx_prev: out["tnx_chg_bp"] = round((float(tnx) - float(tnx_prev)) * 100, 1)   # ^TNX quotes the yield in %
    v9, v, v3 = ((q.get(s) or {}).get("last") for s in ("^VIX9D", "^VIX", "^VIX3M"))
    if v: out["vix_live"] = round(float(v), 2)
    if v9 and v: out["vix9d_vix"] = round(float(v9) / float(v), 3)
    if v and v3: out["vix_vix3m_live"] = round(float(v) / float(v3), 3)
    return out


def fetch_pcr(today=None):
    """Cboe daily options stats for the most recent weekday with data (published after the close)."""
    d = today or dt.datetime.now(ET).date()
    last_err = None
    for k in range(0, 6):
        day = d - dt.timedelta(days=k)
        if day.weekday() >= 5: continue
        try:
            j = _get(f"https://cdn.cboe.com/data/us/options/market_statistics/daily/{day.isoformat()}_daily_options", as_json=True)
        except Exception as e:
            last_err = e; continue
        r = {x.get("name", ""): x.get("value") for x in j.get("ratios") or []}
        def f(name):
            try: return float(r[name])
            except (KeyError, TypeError, ValueError): return None
        out = {"date": day.isoformat(), "total": f("TOTAL PUT/CALL RATIO"), "index": f("INDEX PUT/CALL RATIO"),
               "equity": f("EQUITY PUT/CALL RATIO"), "etp": f("EXCHANGE TRADED PRODUCTS PUT/CALL RATIO")}
        if out["total"] is not None:
            return out
    raise ValueError(f"no Cboe put/call data: {last_err!r}"[:200])


def fetch_calendar(now=None):
    now = now or dt.datetime.now(ET)
    rows = _get("https://nfs.faireconomy.media/ff_calendar_thisweek.json", as_json=True)
    ev = []
    for r in rows:
        if r.get("country") != "USD" or r.get("impact") not in ("High", "Medium"): continue
        try:
            t = dt.datetime.fromisoformat(r["date"]).astimezone(ET)
        except Exception:
            continue
        ev.append({"time": t.isoformat(), "name": str(r.get("title", ""))[:80], "impact": r["impact"].lower(),
                   "forecast": r.get("forecast") or None, "previous": r.get("previous") or None})
    ev.sort(key=lambda e: e["time"])
    return {"week_of": now.date().isoformat(), "usd_events": ev}


def fetch_earnings(now=None, days=7):
    now = now or dt.datetime.now(ET)
    out, d, n, errs = [], now.date(), 0, 0
    with cf.ThreadPoolExecutor(4) as ex:
        dates = []
        while len(dates) < days:
            if d.weekday() < 5: dates.append(d)
            d += dt.timedelta(days=1)
        futs = {ex.submit(_get, "https://api.nasdaq.com/api/calendar/earnings", {"date": x.isoformat()}, TIMEOUT, True): x for x in dates}
        for fu in cf.as_completed(futs, timeout=BUDGET):
            x = futs[fu]
            try:
                rows = ((fu.result().get("data") or {}).get("rows")) or []
            except Exception:
                errs += 1; continue
            for r in rows:
                if r.get("symbol") in EARN_WATCH:
                    out.append({"date": x.isoformat(), "symbol": r["symbol"], "when": (r.get("time") or "").replace("time-", "") or None})
    if errs == len(dates):
        raise ValueError("nasdaq earnings: all requests failed")
    out.sort(key=lambda e: (e["date"], e["symbol"]))
    return {"from": now.date().isoformat(), "days": days, "watch": out}


MARKET_WORDS = re.compile(r"\b(stock|stocks|market|markets|nasdaq|s&p|dow|futures|fed|powell|warsh|rate|rates|yield|yields|treasur\w*|"
                          r"inflation|cpi|pce|jobs|payroll\w*|gdp|tariff\w*|earnings|guidance|chip\w*|semiconductor\w*|ai|"
                          r"nvidia|nvda|microsoft|apple|amazon|meta|alphabet|google|broadcom|tesla|qqq|tech|selloff|rally|"
                          r"recession|dollar|oil|bond|bonds|vix|volatility|china|opec)\b", re.I)


def relevant(title):
    return bool(MARKET_WORDS.search(title or ""))


def parse_rss(xml, source, max_items=8):
    import xml.etree.ElementTree as ElT
    items = []
    root = ElT.fromstring(xml)
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        pub = it.findtext("pubDate")
        try:
            t = parsedate_to_datetime(pub).astimezone(ET).isoformat() if pub else None
        except Exception:
            t = None
        if title and link.startswith("http") and relevant(title):
            items.append({"headline": title[:200], "source": source, "url": link, "time": t})
        if len(items) >= max_items: break
    return items


def fetch_news():
    items, errs = [], 0
    with cf.ThreadPoolExecutor(len(RSS)) as ex:
        futs = {ex.submit(_get, u): s for s, u in RSS}
        for fu in cf.as_completed(futs, timeout=BUDGET):
            try:
                items += parse_rss(fu.result(), futs[fu])
            except Exception:
                errs += 1
    if not items:
        raise ValueError("no RSS items")
    items.sort(key=lambda x: x.get("time") or "", reverse=True)
    return {"headlines": items[:20], "feeds_failed": errs}


FETCHERS = {"live": fetch_live, "pcr": fetch_pcr, "calendar": fetch_calendar, "earnings": fetch_earnings, "news": fetch_news}


# ----------------------------------------------------------------------------- cache
def load(path=PATH):
    try:
        return json.load(open(path))
    except Exception:
        return {}


def age_s(entry, now_ts=None):
    try:
        return (now_ts or time.time()) - float(entry["fetched_ts"])
    except Exception:
        return None


def refresh(path=PATH, force=False, only=None, budget=BUDGET, fetchers=None):
    """Refresh stale sources in parallel within `budget` seconds. Returns (context, status). Never raises."""
    t0 = time.time()
    fetchers = fetchers or FETCHERS
    ctx = load(path)
    status = {}
    due = [k for k in fetchers if (only is None or k in only) and
           (force or age_s(ctx.get(k) or {}) is None or age_s(ctx.get(k) or {}) >= TTL.get(k, 600))]
    for k in fetchers:
        if k not in due and k in ctx:
            status[k] = {"ok": True, "cached": True, "age_s": round(age_s(ctx[k]) or 0)}
    if due:
        ex = cf.ThreadPoolExecutor(len(due))
        futs = {ex.submit(fetchers[k]): k for k in due}
        done, pending = cf.wait(futs, timeout=budget)
        for fu in futs:
            k = futs[fu]
            if fu in done and fu.exception() is None:
                ctx[k] = {"ok": True, "fetched_ts": time.time(), "fetched_at": dt.datetime.now(ET).isoformat(), "data": fu.result()}
                status[k] = {"ok": True}
            else:
                err = "timeout" if fu in pending else repr(fu.exception())[:160]
                if k in ctx:
                    ctx[k] = dict(ctx[k], ok=False, stale=True, error=err)
                status[k] = {"ok": False, "error": err, "kept_old": k in ctx}
        ex.shutdown(wait=False, cancel_futures=True)   # never wait on a hung source
    ctx["updated"] = dt.datetime.now(ET).isoformat()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(ctx, f, indent=1, default=str)
        os.replace(tmp, path)
    except Exception as e:
        status["_write"] = {"ok": False, "error": repr(e)[:120]}
    status["_elapsed_s"] = round(time.time() - t0, 2)
    return ctx, status


def fresh(ctx, key, max_age_s):
    e = (ctx or {}).get(key) or {}
    a = age_s(e)
    return e.get("data") if (a is not None and a <= max_age_s and e.get("data") is not None) else None


def compact(ctx=None, now=None):
    """Small, public-safe summary for the decision JSON / why notes / research brief."""
    ctx = load() if ctx is None else ctx
    now = now or dt.datetime.now(ET)
    out = {}
    live = fresh(ctx, "live", 15 * 60)
    if live: out.update(live.get("summary") or {})
    pcr = fresh(ctx, "pcr", 4 * 86400)
    if pcr:
        out["pcr_total"], out["pcr_equity"], out["pcr_date"] = pcr.get("total"), pcr.get("equity"), pcr.get("date")
    cal = fresh(ctx, "calendar", 2 * 86400)
    if cal:
        up = [e for e in cal.get("usd_events", []) if e["time"] >= now.isoformat()[:16] and e["impact"] == "high"]
        out["next_usd_high_events"] = [f"{e['time'][5:16].replace('T', ' ')} ET {e['name']}" for e in up[:4]]
    ear = fresh(ctx, "earnings", 2 * 86400)
    if ear:
        out["megacap_earnings"] = [f"{e['date'][5:]} {e['symbol']} {e['when'] or ''}".strip() for e in ear.get("watch", [])[:6]]
    news = fresh(ctx, "news", 3 * 3600)
    if news:
        out["headlines"] = news.get("headlines", [])[:6]
    out["sources_ok"] = sorted(k for k in FETCHERS if (ctx.get(k) or {}).get("ok"))
    return out


# ForexFactory rates some market-moving releases only "Medium" (ISM Manufacturing/Services PMI, 10:00 ET).
# 2026-12-01 retro: ISM Mfg was missed by the research brief and only added to events.json at 09:56 ET.
# These names are flagged as missing like High-impact rows (flag only - a run still verifies and adds them).
WATCH_MEDIUM = ("ISM Manufacturing PMI", "ISM Services PMI")


def _watched(e):
    return e.get("impact") == "high" or (e.get("impact") == "medium" and any(
        str(e.get("name", "")).lower().startswith(w.lower()) for w in WATCH_MEDIUM))


def events_missing(ctx, events_path=os.path.join(BASE, "events.json"), now=None):
    """USD High-impact (+ WATCH_MEDIUM) calendar events this week (from now on) NOT in events.json -> add them by hand."""
    now = now or dt.datetime.now(ET)
    cal = fresh(ctx, "calendar", 2 * 86400) or {}
    try:
        have = json.load(open(events_path)).get("events", [])
    except Exception:
        have = []
    keys = {(e.get("date"), str(e.get("time", ""))[:5]) for e in have}
    miss = []
    for e in cal.get("usd_events", []):
        if not _watched(e) or e["time"] < now.isoformat()[:16]: continue
        t = dt.datetime.fromisoformat(e["time"])
        if (t.date().isoformat(), t.strftime("%H:%M")) not in keys:
            miss.append(f"{t.date().isoformat()} {t.strftime('%H:%M')} ET {e['name']}")
    return miss


if __name__ == "__main__":
    import sys
    c, st = refresh(force="--full" in sys.argv)
    print(json.dumps({"status": st, "summary": compact(c), "events_missing": events_missing(c)}, indent=1, default=str))
