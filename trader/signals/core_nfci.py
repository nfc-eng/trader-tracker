"""CORE rule D (3/3): Chicago Fed NFCI below its 13-week average (financial conditions easing)."""
from signals import out
NAME, LAYER = "nfci_easing", "core"
def compute(ctx):
    s = ctx.fred.get("NFCI") if ctx.fred else None
    if s is None or len(s) < 13: return None
    s = s[s.index.date < ctx.now.date()] if ctx.backtest else s
    if len(s) < 13: return None
    last, avg = float(s.iloc[-1]), float(s.tail(13).mean())
    return out(NAME, LAYER, last - avg, 1 if last < avg else -1, 1.0, ok=last < avg, nfci=last, avg13=round(avg, 4),
               as_of=str(s.index[-1].date()))
