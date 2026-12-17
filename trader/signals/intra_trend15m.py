"""15-minute trend: EMA8 vs EMA21 of QQQ 15m closes (spans prior sessions)."""
from signals import out
NAME, LAYER = "trend15m", "intraday"
def compute(ctx):
    c = ctx.hist15
    if c is None or len(c) < 30: return None
    e8, e21 = c.ewm(span=8).mean().iloc[-1], c.ewm(span=21).mean().iloc[-1]
    d = float(e8 / e21 - 1)
    return out(NAME, LAYER, d, d / 0.002, 1.0)
