#!/usr/bin/env python3
"""Honest quick backtests for both sleeves. Writes results to stdout (copied into BACKTEST.md).
A) CORE rule D, daily, real TQQQ 2010-02+ and synthetic 3x 1986+ (data: /workspace/tqqq_sqqq), core capped at 80%.
B) TACTICAL: replays signals.decide() every 15 min on the last ~60 days of yfinance 15m bars (same code as live)."""
import sys, os, json, datetime as dt, warnings
warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
BASE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, BASE)
from zoneinfo import ZoneInfo
ET = ZoneInfo("America/New_York")

def metrics(ret):
    eq = (1 + ret).cumprod(); yrs = (ret.index[-1] - ret.index[0]).days / 365.25
    return dict(CAGR=round(100 * (eq.iloc[-1] ** (1 / yrs) - 1), 1), MaxDD=round(100 * (eq / eq.cummax() - 1).min(), 1),
                Sharpe=round(ret.mean() / ret.std() * np.sqrt(252), 2), end_of_100=round(100 * eq.iloc[-1], 0))

def core_backtest():
    R = "/workspace/tqqq_sqqq"
    px = pd.read_pickle(f"{R}/data/prices.pkl")["Close"]
    nd = px["^NDX"].dropna(); r = nd.pct_change()
    rf = (px["^IRX"].reindex(nd.index).ffill() / 100 / 252).shift(1).fillna(0)
    nf = pd.read_csv(f"{R}/data/NFCI.csv"); nf.columns = ["d", "v"]; nf["d"] = pd.to_datetime(nf["d"])
    nf = pd.to_numeric(nf.set_index("d")["v"], errors="coerce").dropna()
    nfok = (nf < nf.rolling(13).mean()).astype(float)
    nfok = nfok.reindex(nd.index.union(nfok.index)).ffill().reindex(nd.index).shift(5).fillna(0) > 0  # ~1wk publication lag
    sma = nd.rolling(200).mean(); st = np.zeros(len(nd)); cur = 0
    for i, (p, m) in enumerate(zip(nd.values, sma.values)):
        if np.isnan(m): continue
        if p > m * 1.02: cur = 1
        elif p < m * 0.98: cur = -1
        elif cur == 0: cur = 1 if p > m else -1
        st[i] = cur
    rv = r.rolling(20).std() * np.sqrt(252)
    on = pd.Series((st > 0), index=nd.index) & (rv < 0.30) & nfok
    synthL = 3 * r - 2.5 * rf
    realL = px["TQQQ"].pct_change().reindex(nd.index)
    out = {}
    for name, L, a in [("real TQQQ 2010-02+", realL, "2010-02-12"), ("synthetic 1986+", synthL, "1986-06-01"),
                       ("real TQQQ 2016+ (test)", realL, "2016-01-01"), ("real 2022", realL, "2022-01-01")]:
        for w in (1.0, 0.8):
            h = on.shift(1).fillna(False).astype(float) * w   # decided at close t (3:30 proxy), held t+1
            turn = h.diff().abs().fillna(0)
            ret = (h * L + (1 - h) * rf - turn * 0.001).loc[a:] if name != "real 2022" else (h * L + (1 - h) * rf - turn * 0.001).loc["2022-01-01":"2022-12-31"]
            out[f"{name} | core {int(w*100)}%"] = dict(metrics(ret.dropna()), pct_in=round(100 * (h.loc[ret.index] > 0).mean()),
                                                       switches_yr=round((turn.loc[ret.index] > 0).sum() / ((ret.index[-1] - ret.index[0]).days / 365.25), 1))
    out["current rule D"] = dict(on=bool(on.iloc[-1]), trend_state=int(st[-1]), rv20=round(float(rv.iloc[-1]), 3))
    return out

def tactical_backtest(params=None, disable=(), label="live rules"):
    import importlib.util
    spec = importlib.util.spec_from_file_location("engine", os.path.join(BASE, "signals.py"))
    S = importlib.util.module_from_spec(spec); spec.loader.exec_module(S)
    c = S.load_cache()
    if disable:
        orig = S.run_modules
        S.run_modules = lambda ctx, disabled=(): orig(ctx, disabled=disable)
    b15 = c["bars15"]
    idx = b15["QQQ"].index
    days = sorted({t.date() for t in idx})
    book = {"positions": {"TQQQ": {"qty": 0.0, "cost": 0.0}, "SQQQ": {"qty": 0.0, "cost": 0.0}},
            "sleeves": {"core": {}, "tactical": {}}, "tactical_today": {}, "trades_today": 0, "day": None}
    cash = 100.0; slip = 0.0007  # 7 bp per side (half-spread + impact)
    trades, rts, sstate = [], [], {}
    daily_eq = {}
    def px_at(sym, t):
        s = b15[sym]["Close"]; s = s[s.index + pd.Timedelta(minutes=15) <= t].dropna()
        return float(s.iloc[-1])
    for d in days[1:]:
        book["day"] = d.isoformat(); book["trades_today"] = 0
        book["tactical_today"] = {"day": d.isoformat(), "pnl": 0.0, "losses": 0, "round_trips": 0}
        times = [dt.datetime.combine(d, dt.time(9, 45), tzinfo=ET) + dt.timedelta(minutes=15 * k) for k in range(25)]
        for now in times:
            if not len(b15["QQQ"][(b15["QQQ"].index.date == d)]): break
            prices = {s: {"bid": px_at(s, now), "ask": px_at(s, now), "last": px_at(s, now)} for s in ("TQQQ", "SQQQ")}
            hq = {s: book["positions"][s]["qty"] for s in prices}
            eq = cash + sum(hq[s] * prices[s]["last"] for s in prices)
            ctx = S.Ctx(now, c["daily_close"], b15, None, c["cboe"], c["fred"], c["dix"], None, None, backtest=True,
                        leaders15=c.get("leaders15"))
            dec = S.decide(ctx, {"cash": cash, "equity": eq}, book, prices, sstate, params)
            if dec["stop_hit"]: sstate.setdefault("cooldown", {})[dec["stop_hit"]] = now.isoformat()
            S.record_score(sstate, now, dec["tactical"]["score"])   # entry-confirmation history (same as live main())
            sstate["tp_trimmed"] = dec.get("tp_trimmed", {})
            for o in dec["orders"]:
                s, p = o["symbol"], prices[o["symbol"]]["last"]
                pos = book["positions"][s]; sl = book["sleeves"].setdefault(o["sleeve"], {}).setdefault(s, {"qty": 0.0, "cost": 0.0})
                if o["side"] == "buy":
                    fp = p * (1 + slip); q = min(o["dollars"], cash) / fp
                    if q * fp < 1: continue
                    cash -= q * fp; pos["qty"] += q; pos["cost"] += q * fp; sl["qty"] += q; sl["cost"] += q * fp
                else:
                    if pos["qty"] <= 1e-12: continue
                    fp = p * (1 - slip); q = min(pos["qty"], o["quantity"]) if o.get("quantity") else min(pos["qty"], o["dollars"] / p)
                    avg = pos["cost"] / pos["qty"]; pnl = q * (fp - avg)
                    cash += q * fp; pos["qty"] -= q; pos["cost"] -= q * avg
                    sq = min(q, sl["qty"]); sl["qty"] -= sq; sl["cost"] = max(0.0, sl["cost"] - sq * avg)
                    if o["sleeve"] == "tactical":
                        tt = book["tactical_today"]; tt["pnl"] += pnl
                        if sl["qty"] < 1e-9: tt["round_trips"] += 1; tt["losses"] += pnl < 0
                    rts.append(dict(day=str(d), sym=s, pnl=pnl, sleeve=o["sleeve"], forced=o.get("forced", False)))
                    if pos["qty"] < 1e-9: pos["qty"] = 0.0; pos["cost"] = 0.0
                    if sl["qty"] < 1e-9: sl["qty"] = 0.0; sl["cost"] = 0.0
                book["trades_today"] += 1
                trades.append(dict(t=str(now), side=o["side"], sym=s, dollars=o["dollars"], sleeve=o["sleeve"], forced=o.get("forced", False)))
        close_t = dt.datetime.combine(d, dt.time(16, 0), tzinfo=ET)
        daily_eq[d] = cash + sum(book["positions"][s]["qty"] * px_at(s, close_t) for s in ("TQQQ", "SQQQ"))
    globals()["LAST_TRADES"] = trades; globals()["LAST_RTS"] = rts
    eqs = pd.Series(daily_eq); r = eqs.pct_change().dropna()
    rt = pd.DataFrame(rts) if rts else pd.DataFrame(columns=["pnl", "sym", "forced", "sleeve"])
    qqq = c["daily_close"]["QQQ"].dropna(); qd = qqq[(qqq.index.date >= days[1]) & (qqq.index.date <= days[-1])]
    return dict(label=label, days=len(eqs), start=str(days[1]), end=str(days[-1]), end_equity=round(float(eqs.iloc[-1]), 2),
                total_ret_pct=round(100 * (eqs.iloc[-1] / 100 - 1), 2), maxdd_pct=round(100 * (eqs / eqs.cummax() - 1).min(), 2),
                trades=len(trades), trades_per_day=round(len(trades) / len(eqs), 2),
                round_trips=len(rt), win_rate=round(100 * (rt["pnl"] > 0).mean(), 1) if len(rt) else None,
                realized_tactical=round(rt[rt.sleeve == "tactical"]["pnl"].sum(), 2) if len(rt) else 0,
                realized_core=round(rt[rt.sleeve == "core"]["pnl"].sum(), 2) if len(rt) else 0,
                tactical_sells=int((rt.sleeve == "tactical").sum()) if len(rt) else 0,
                tactical_win_rate=round(100 * (rt[rt.sleeve == "tactical"]["pnl"] > 0).mean(), 1) if len(rt) else None,
                pnl_sqqq=round(rt[rt.sym == "SQQQ"]["pnl"].sum(), 2) if len(rt) else 0,
                forced_trades=int(sum(t["forced"] for t in trades)),
                qqq_same_period_pct=round(100 * (qd.iloc[-1] / qd.iloc[0] - 1), 2) if len(qd) > 1 else None,
                tqqq_bh_pct=round(100 * (c["daily_close"]["TQQQ"].dropna().loc[str(days[1]):str(days[-1])].iloc[-1] / c["daily_close"]["TQQQ"].dropna().loc[str(days[1]):str(days[-1])].iloc[0] - 1), 2))

if __name__ == "__main__":
    if "--tactical-only" not in sys.argv:
        print("## CORE"); [print(k, v) for k, v in core_backtest().items()]
    print("\n## TACTICAL (15m replay of signals.decide)")
    print(tactical_backtest())
    print(tactical_backtest(disable=("ov_vol_regime", "vol_regime", "reversal5d", "tnx20d", "net_liquidity_13w", "opex_friday", "events"), label="no overlays"))
    print(tactical_backtest(params=dict(entry=0.55), label="stricter entry 0.55"))
    print(tactical_backtest(params=dict(entry=99, forced_min=0.0), label="core only (no tactical, no forced)"))
    print(tactical_backtest(params=dict(tact_cap_dollars=100, tact_cap_pct=1.0), label="tactical uncapped (all-in, for scale)"))
