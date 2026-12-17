"""NYSE trading calendar helpers (regular session, holidays, early closes). Verify each new year at nyse.com."""
import datetime as dt
from zoneinfo import ZoneInfo
ET = ZoneInfo("America/New_York")
HOLIDAYS = {
    # 2026
    "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19", "2026-07-03",
    "2026-09-07", "2026-11-26", "2026-12-25",
    # 2027
    "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31", "2027-06-18", "2027-07-05",
    "2027-09-06", "2027-11-25", "2027-12-24",
}
EARLY_CLOSE = {"2026-11-27": dt.time(13, 0), "2026-12-24": dt.time(13, 0), "2027-11-26": dt.time(13, 0)}

def is_trading_day(d):
    return d.weekday() < 5 and d.isoformat() not in HOLIDAYS

def session(d):
    """(open, close) ET times or None if closed."""
    if not is_trading_day(d):
        return None
    return dt.time(9, 30), EARLY_CLOSE.get(d.isoformat(), dt.time(16, 0))

def minutes_to_close(now):
    s = session(now.date())
    if not s: return None
    close = dt.datetime.combine(now.date(), s[1], tzinfo=ET)
    return (close - now).total_seconds() / 60

def is_open(now):
    s = session(now.date())
    return bool(s) and s[0] <= now.time() < s[1]

def next_trading_day(d):
    d = d + dt.timedelta(days=1)
    while not is_trading_day(d):
        d += dt.timedelta(days=1)
    return d

# ---- extended-hours sessions (Robinhood extended hours: premarket 7:00-9:30 ET, after-hours to 20:00) ----
PREMARKET_START = dt.time(7, 0)   # Nicholas 2026-11-24: trade premarket from 7:00 AM ET on NYSE trading days

def _et(now):
    return now.astimezone(ET) if now.tzinfo else now.replace(tzinfo=ET)

def is_premarket(now, start=PREMARKET_START):
    """True 7:00 <= t < 9:30 ET on an NYSE trading day (early-close days included; holidays/weekends excluded)."""
    now = _et(now); s = session(now.date())
    return bool(s) and start <= now.time() < s[0]

def session_name(now, start=PREMARKET_START):
    """'premarket' | 'regular' | 'closed' (after-hours counts as closed: we never trade it)."""
    now = _et(now)
    if is_open(now): return "regular"
    if is_premarket(now, start): return "premarket"
    return "closed"

def minutes_to_open(now):
    now = _et(now); s = session(now.date())
    if not s: return None
    return (dt.datetime.combine(now.date(), s[0], tzinfo=ET) - now).total_seconds() / 60
