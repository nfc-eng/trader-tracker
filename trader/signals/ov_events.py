"""Scheduled event risk (events.json). High impact -> tactical flat in [t-pre, t+post]; no tactical overnight hold
into a premarket release next morning or an after-close event (e.g. NVDA earnings). Medium -> tactical x0.5.
Premarket releases (premarket=true, e.g. 8:30 CPI/PCE) get the same windows during the PREMARKET session (7:00-9:30 ET).
Events with trade_reaction=true (e.g. Core PCE + GDP) skip the post-release 0.5x chop cut so reaction trades can size cleanly."""
import json, os, datetime as dt
from zoneinfo import ZoneInfo
from signals import out
import mktcal
NAME, LAYER = "events", "overlay"
ET = ZoneInfo("America/New_York")
RUN_LEAD_MIN = 5   # one run interval (checklist: runs every 5 min)
PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "events.json")
def load():
    try: return json.load(open(PATH))["events"]
    except Exception: return []
def compute(ctx):
    now = ctx.now; flags, info, mult = [], [], 1.0
    nxt = mktcal.next_trading_day(now.date())
    for e in load():
        t = dt.datetime.fromisoformat(f"{e['date']}T{e['time']}").replace(tzinfo=ET)
        d = t.date()
        in_pm = getattr(ctx, "session", None) == "premarket"   # premarket releases matter once we trade premarket
        a = t - dt.timedelta(minutes=e.get("pre_min", 30)); b = t + dt.timedelta(minutes=e.get("post_min", 15))
        if d == now.date() and (not e.get("premarket") or in_pm) and not e.get("overnight"):
            # Retro 2026-12-04: runs fire every ~5 min with jitter (08:16, 08:23, 08:30 on NFP day), so the "08:25 flat"
            # run never happened and the position was sold after the print. A high-impact window that starts before
            # the next run (< RUN_LEAD_MIN away) flattens now, so we are flat by t-pre as the rule intends.
            lead = e["impact"] == "high" and now < a and (a - now) < dt.timedelta(minutes=RUN_LEAD_MIN)
            if a <= now <= b or lead:
                if e["impact"] == "high":
                    flags.append("tactical_flat")
                    info.append(f"in window: {e['name']}" if not lead else f"window starts before next run: {e['name']}")
                else: mult *= 0.5; info.append(f"medium event window: {e['name']}")
            elif now < a and (a - now) <= dt.timedelta(minutes=20) and e["impact"] == "high":
                mins = int((t - now).total_seconds() // 60)
                flags.append("no_new_tactical"); info.append(f"{e['name']} in ~{mins} min")
        # overnight exposure: after-close event today, or premarket release on next trading day
        if e["impact"] == "high" and ((d == now.date() and e.get("overnight")) or (d == nxt and e.get("premarket"))):
            flags.append("no_tactical_overnight"); info.append(f"overnight risk: {e['name']} {e['date']} {e['time']}")
        if d == now.date() and e.get("premarket") and e["impact"] == "high" and not e.get("trade_reaction"):
            if now > b and now.time() < dt.time(10, 0):
                mult *= 0.5; info.append(f"post-release chop: {e['name']}")
    return out(NAME, LAYER, len(info), 0, 0, size_mult_long=mult, size_mult_short=mult, flags=sorted(set(flags)), info="; ".join(info))
