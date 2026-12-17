"""10y yield (^TNX) 20d change: decline = mild bullish confirmation only; 5d spike > +20bp = cut long size."""
from signals import out
NAME, LAYER = "tnx20d", "overlay"
def compute(ctx):
    s = ctx.daily_col("^TNX")
    if s is None or len(s) < 21: return None
    ch20 = float(s.iloc[-1] - s.iloc[-21]); ch5 = float(s.iloc[-1] - s.iloc[-6])  # ^TNX is in percent
    vote = 0.3 if ch20 < 0 else 0.0
    mult = 0.8 if ch5 > 0.20 else 1.0
    return out(NAME, LAYER, ch20, vote, 0.3, size_mult_long=mult, chg5d=round(ch5, 3))
