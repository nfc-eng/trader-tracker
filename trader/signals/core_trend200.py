"""CORE rule D (1/3): QQQ vs 200d SMA with +/-2% hysteresis band. Live price used as today's close."""
import numpy as np
from signals import out
NAME, LAYER = "trend200_band", "core"
def band_state(closes, n=200, b=0.02):
    sma = closes.rolling(n).mean(); st = 0
    for p, m in zip(closes.values, sma.values):
        if np.isnan(m): continue
        if p > m * (1 + b): st = 1
        elif p < m * (1 - b): st = -1
        elif st == 0: st = 1 if p > m else -1
    return st, float(sma.iloc[-1])
def compute(ctx):
    c = ctx.qqq_daily_with_live()
    if c is None or len(c) < 201: return None
    st, sma = band_state(c)
    p = float(c.iloc[-1])
    return out(NAME, LAYER, p / sma - 1, st, 1.0, state="BULL" if st > 0 else "BEAR", sma200=round(sma, 2),
               enter_above=round(sma * 1.02, 2), exit_below=round(sma * 0.98, 2), price=round(p, 2))
