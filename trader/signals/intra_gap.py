"""Opening gap (fade). FAILED out of sample in research -> tiny weight 0.1."""
from signals import out
NAME, LAYER = "gap_fade", "intraday"
def compute(ctx):
    b = ctx.today; pc = ctx.prev_close
    if b is None or len(b) == 0 or not pc: return None
    g = float(b["Open"].iloc[0]) / pc - 1
    return out(NAME, LAYER, g, -g / 0.01, 0.1)
