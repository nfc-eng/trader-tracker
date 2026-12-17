"""QQQ return since today's open (intraday momentum). +0.5% -> full bull vote."""
from signals import out
NAME, LAYER = "intraday_mom", "intraday"
def compute(ctx):
    b = ctx.today
    if b is None or len(b) == 0: return None
    r = ctx.qqq_last / float(b["Open"].iloc[0]) - 1
    return out(NAME, LAYER, r, r / 0.005, 1.0)
