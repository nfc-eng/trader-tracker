"""CORE rule D (2/3): QQQ 20-day realized vol (annualized) must be < 30%."""
import numpy as np
from signals import out
NAME, LAYER = "rv20", "core"
def compute(ctx):
    c = ctx.qqq_daily_with_live()
    if c is None or len(c) < 22: return None
    rv = float(c.pct_change().tail(20).std() * np.sqrt(252))
    return out(NAME, LAYER, rv, 1 if rv < 0.30 else -1, 1.0, ok=rv < 0.30, threshold=0.30)
