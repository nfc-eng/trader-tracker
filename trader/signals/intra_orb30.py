"""First-30-minute opening range break (active from 10:00 ET)."""
from signals import out
NAME, LAYER = "orb30", "intraday"
def compute(ctx):
    b = ctx.today
    if b is None: return None
    first = b[b.index.time < __import__("datetime").time(10, 0)]
    if len(first) == 0 or ctx.now.time() < __import__("datetime").time(10, 0): return out(NAME, LAYER, 0, 0, 0, info="before 10:00")
    hi, lo, p = float(first["High"].max()), float(first["Low"].min()), ctx.qqq_last
    v = 1 if p > hi else (-1 if p < lo else 0)
    return out(NAME, LAYER, v, v, 1.0, or_high=round(hi, 2), or_low=round(lo, 2))
