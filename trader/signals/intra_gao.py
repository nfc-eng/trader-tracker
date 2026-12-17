"""Gao et al. last-half-hour momentum (first 30m return predicts last 30m). FAILED OOS in our tests -> weight 0.1, active >=15:30."""
import datetime as dt
from signals import out
NAME, LAYER = "gao_last_half", "intraday"
def compute(ctx):
    b = ctx.today; pc = ctx.prev_close
    if b is None or len(b) == 0 or not pc or ctx.now.time() < dt.time(15, 30): return out(NAME, LAYER, 0, 0, 0, info="inactive")
    first = b[b.index.time < dt.time(10, 0)]
    if len(first) == 0: return None
    r = float(first["Close"].iloc[-1]) / pc - 1
    return out(NAME, LAYER, r, r / 0.005, 0.1)
