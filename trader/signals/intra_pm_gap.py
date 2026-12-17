"""PREMARKET only: QQQ gap vs prior regular close (continuation, not fade). -1% -> full bear vote.
Inactive (weight 0) in the regular session, so regular-session scores are unchanged."""
from signals import out
NAME, LAYER = "premarket_gap", "intraday"
def compute(ctx):
    if getattr(ctx, "session", None) != "premarket": return out(NAME, LAYER, 0, 0, 0, info="inactive (premarket only)")
    pc = ctx.prev_close
    if not pc or not ctx.qqq_last: return None
    g = ctx.qqq_last / pc - 1
    return out(NAME, LAYER, g, g / 0.01, 1.0, prev_close=round(pc, 2))
