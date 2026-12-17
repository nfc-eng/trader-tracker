"""QQQ price vs session VWAP. +0.3% above -> full bull vote."""
from signals import out
NAME, LAYER = "vwap", "intraday"
def compute(ctx):
    b = ctx.today
    if b is None or len(b) == 0 or b["Volume"].sum() <= 0: return None
    tp = (b["High"] + b["Low"] + b["Close"]) / 3
    vwap = float((tp * b["Volume"]).sum() / b["Volume"].sum())
    d = ctx.qqq_last / vwap - 1
    return out(NAME, LAYER, d, d / 0.003, 1.0, vwap=round(vwap, 2))
