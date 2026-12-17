"""PREMARKET only: QQQ vs premarket VWAP (4:00 ET -> now) blended with last-30-min premarket momentum.
Yahoo premarket bars often carry Volume=0 -> falls back to a time-weighted average (TWAP) of typical price.
+0.3% above VWAP -> full bull vote. Inactive (weight 0) in the regular session."""
from signals import out
NAME, LAYER = "premarket_trend", "intraday"
def compute(ctx):
    if getattr(ctx, "session", None) != "premarket": return out(NAME, LAYER, 0, 0, 0, info="inactive (premarket only)")
    b = getattr(ctx, "pre", None)
    if b is None or len(b) < 3: return None
    tp = (b["High"] + b["Low"] + b["Close"]) / 3
    w = b["Volume"].fillna(0) if b["Volume"].fillna(0).sum() > 0 else tp * 0 + 1.0
    vwap = float((tp * w).sum() / w.sum()); kind = "vwap" if b["Volume"].fillna(0).sum() > 0 else "twap"
    d = ctx.qqq_last / vwap - 1
    t30 = b[b.index >= b.index[-1] - __import__("pandas").Timedelta(minutes=30)]
    m30 = ctx.qqq_last / float(t30["Open"].iloc[0]) - 1 if len(t30) else 0.0
    vote = 0.6 * (d / 0.003) + 0.4 * (m30 / 0.003)
    return out(NAME, LAYER, d, vote, 1.0, pm_vwap=round(vwap, 2), mom30=round(m30, 5), bars=int(len(b)), avg_kind=kind)
