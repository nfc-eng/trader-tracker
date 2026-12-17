"""RSI(2) on 15m QQQ closes: <10 oversold bounce (+), >90 overbought (-)."""
from signals import out
NAME, LAYER = "rsi2_15m", "intraday"
def compute(ctx):
    c = ctx.hist15
    if c is None or len(c) < 10: return None
    d = c.diff(); u = d.clip(lower=0).ewm(alpha=0.5, adjust=False).mean(); dn = (-d.clip(upper=0)).ewm(alpha=0.5, adjust=False).mean()
    rsi = float(100 - 100 / (1 + u.iloc[-1] / dn.iloc[-1])) if dn.iloc[-1] > 0 else 100.0
    v = 1 if rsi < 10 else (-1 if rsi > 90 else 0)
    return out(NAME, LAYER, rsi, v, 0.75)
