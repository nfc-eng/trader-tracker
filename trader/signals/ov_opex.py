"""Monthly OPEX Friday (3rd Friday) weakness -> cut tactical TQQQ size that day (no SQQQ flip)."""
from signals import out
NAME, LAYER = "opex_friday", "overlay"
def is_opex(d):
    return d.weekday() == 4 and 15 <= d.day <= 21
def compute(ctx):
    d = ctx.now.date()
    if is_opex(d): return out(NAME, LAYER, 1, 0, 0, size_mult_long=0.5, info="monthly OPEX Friday")
    wk = d.weekday() <= 4 and 15 <= d.day + (4 - d.weekday()) <= 21
    return out(NAME, LAYER, 0, 0, 0, info="OPEX week" if wk else "")
