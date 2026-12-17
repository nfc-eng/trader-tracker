"""Fed net liquidity (WALCL - WTREGEN(TGA) - RRPONTSYD) 13-week change -> TACTICAL sizing tilt only.
Rising -> x1.0 and small bull vote; falling -> long x0.8. Units: WALCL/WTREGEN $mn, RRP $bn."""
import pandas as pd, datetime as dt
from signals import out
NAME, LAYER = "net_liquidity_13w", "overlay"
def compute(ctx):
    f = ctx.fred or {}
    w, t, r = f.get("WALCL"), f.get("WTREGEN"), f.get("RRPONTSYD")
    if w is None or t is None or r is None: return None
    idx = w.index
    nl = (w - t.reindex(idx, method="ffill") - r.reindex(r.index.union(idx)).ffill().reindex(idx) * 1000).dropna() / 1000  # $bn
    if ctx.backtest: nl = nl[nl.index.date <= (ctx.now.date() - dt.timedelta(days=3))]
    if len(nl) < 14: return None
    ch = float(nl.iloc[-1] - nl.iloc[-14])
    return out(NAME, LAYER, ch, 0.2 if ch > 0 else -0.2, 0.3, size_mult_long=1.0 if ch > 0 else 0.8,
               net_liq_bn=round(float(nl.iloc[-1]), 1), as_of=str(nl.index[-1].date()))
