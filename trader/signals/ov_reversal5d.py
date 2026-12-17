"""5-day QQQ reversal (weekly horizon): after a 5d drop favor long; after a 5d rally don't chase (cut long size)."""
from signals import out
NAME, LAYER = "reversal5d", "overlay"
def compute(ctx):
    c = ctx.qqq_daily_with_live()
    if c is None or len(c) < 6: return None
    r = float(c.iloc[-1] / c.iloc[-6] - 1)
    if r <= -0.03: return out(NAME, LAYER, r, 0.5, 0.5, size_mult_long=1.0, info="5d washout -> favor long")
    if r >= 0.03: return out(NAME, LAYER, r, -0.25, 0.5, size_mult_long=0.7, info="5d surge -> don't chase")
    return out(NAME, LAYER, r, 0, 0.5)
