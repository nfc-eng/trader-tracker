"""PREMARKET only: post-release reaction signal for events marked premarket=true & trade_reaction=true.
After the release's flat window ends (e.g. 08:40 ET for 08:30 Core PCE + GDP), measures QQQ move from
the last pre-release 5m bar (~08:29) to ctx.qqq_last. If |move| >= 0.30%, votes strongly in that direction."""
import datetime as dt
from zoneinfo import ZoneInfo
from signals import out
from signals.ov_events import load as load_events

NAME, LAYER = "premarket_reaction", "intraday"
ET = ZoneInfo("America/New_York")
THRESH = 0.003


def compute(ctx):
    if getattr(ctx, "session", None) != "premarket":
        return out(NAME, LAYER, 0, 0, 0, info="inactive (premarket only)")
    now = ctx.now
    active_ev = None
    for e in load_events():
        if e.get("date") != now.date().isoformat() or not e.get("premarket") or not e.get("trade_reaction"):
            continue
        t = dt.datetime.fromisoformat(f"{e['date']}T{e['time']}").replace(tzinfo=ET)
        b = t + dt.timedelta(minutes=e.get("post_min", 15))
        if now > b:
            active_ev = (e, t)
    if active_ev is None:
        return out(NAME, LAYER, 0, 0, 0, info="no active reaction window")
    e, t = active_ev
    b_df = getattr(ctx, "pre", None)
    if b_df is None or len(b_df) == 0 or not getattr(ctx, "qqq_last", None):
        return None
    pre_bars = b_df[b_df.index < t]
    if len(pre_bars) == 0:
        return None
    ref_px = float(pre_bars["Close"].iloc[-1])
    if ref_px <= 0:
        return None
    move = ctx.qqq_last / ref_px - 1
    if abs(move) >= THRESH:
        vote = 1.0 if move > 0 else -1.0
        return out(NAME, LAYER, move, vote, 2.5, ref_px=round(ref_px, 2), event=e["name"])
    return out(NAME, LAYER, move, 0, 0, ref_px=round(ref_px, 2), event=e["name"],
               info=f"move {move * 100:+.2f}% < 0.30%")
