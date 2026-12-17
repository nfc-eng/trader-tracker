#!/usr/bin/env python3
"""Hard-rule enforcement hook for the $100 Robinhood "MCP" account.

Every order MUST pass `guard.py check` (exit 0, prints APPROVED) before review/place.
Every placed order MUST be logged with `guard.py record`.

Commands:
  check   --side buy|sell --symbol SYM --dollars D [--quantity Q] --cash C --buying-power BP
          --equity E [--day-open-equity E0] --account-type cash|limited_margin|margin
          [--order-type limit|market] [--limit-price P] [--bid B] [--ask A]
          [--session regular|extended] [--asset-class equity] [--order-class simple]
          (--session extended = premarket whole-share LIMIT orders with market_hours=extended_hours;
           requires --quantity, buy qty <= premarket.max_shares; all_day/24h is blocked)
          [--held TQQQ=0.5 --held SQQQ=0] [--unleveraged-buying-power UBP] [--pending-deposits X]
          Sell-stop (Nicholas 2026-11-27): --order-type stop_market --side sell --stop-price S --quantity N (whole)
          --session regular --time-in-force gfd --open-stops SYM=K (open stop count for SYM from get_equity_orders).
          Only ONE plain sell-stop per held tactical position, regular hours only, stop below the bid.
          Other sells are blocked if they plus the open stop's shares would exceed the held quantity (cancel first).
  stopplan --symbol SYM --stop-pct P [--held N] [--bid B]
          (prints whole-share qty + stop price for the tactical position: avg cost x (1 - P/100))
  record  --order-json '<json or @file>' [--sleeve core|tactical]
          [--why '<json or @file>' | --why-file PATH]
          (append/update trades.jsonl, update state.json; optional public why note)
  pause   [--reason TEXT]
  resume
  status  [--equity E]  (shows open_stops; first status/check of a new ET day resets the day counters and day_open_equity)
  newday  --equity E   (set today's open equity explicitly)
Exit codes: 0 approved/ok, 1 blocked, 2 usage error.
Paths: TRADER_DIR env (default: this file's folder).
"""
import argparse, json, os, sys, datetime as dt
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
BASE = os.environ.get("TRADER_DIR", os.path.dirname(os.path.abspath(__file__)))
CFG_PATH = os.path.join(BASE, "config.json")
STATE_PATH = os.path.join(BASE, "state.json")
TRADES_PATH = os.path.join(BASE, "trades.jsonl")
ALERTS_PATH = os.path.join(BASE, "alerts.jsonl")
SYMS_ALL = ("TQQQ", "SQQQ")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mktcal  # noqa: E402  (code dir, not TRADER_DIR)
import why as why_mod  # noqa: E402
SESSION_ALIASES = {"regular": "regular", "regular_hours": "regular", "extended": "extended", "extended_hours": "extended",
                   "all_day": "all_day", "all_day_hours": "all_day"}


def now_et():
    s = os.environ.get("GUARD_NOW")  # test hook: ISO timestamp
    return dt.datetime.fromisoformat(s).astimezone(ET) if s else dt.datetime.now(ET)


def today():
    return now_et().date().isoformat()


def load_cfg():
    with open(CFG_PATH) as f:
        return json.load(f)


def default_state(cfg):
    return {"paused": False, "pause_reason": "", "day": None, "day_open_equity": None,
            "trades_today": 0, "orders_today": 0, "last_trade_day": None,
            "expected_cash": cfg["starting_capital"], "net_external_flows": 0.0,
            "positions": {s: {"qty": 0.0, "cost": 0.0} for s in SYMS_ALL},
            "realized_pnl": 0.0, "recorded_order_ids": {}, "open_stops": {},
            "sleeves": {"core": {}, "tactical": {}},
            "tactical_today": {"day": None, "pnl": 0.0, "losses": 0, "round_trips": 0}}


def load_state(cfg):
    if os.path.exists(STATE_PATH):
        with open(STATE_PATH) as f:
            st = json.load(f)
        d = default_state(cfg)
        d.update(st)
        return d
    return default_state(cfg)


def save_state(st):
    tmp = STATE_PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(st, f, indent=2, sort_keys=True)
    os.replace(tmp, STATE_PATH)


def alert(msg):
    with open(ALERTS_PATH, "a") as f:
        f.write(json.dumps({"ts": now_et().isoformat(), "alert": msg}) + "\n")


def _estimate_equity(st):
    """Best offline estimate of equity: tracked cash + positions at cost (exact when flat)."""
    return round(st.get("expected_cash", 0.0) + sum(p.get("cost", 0.0) for p in st.get("positions", {}).values()), 2)


def roll_day(st, equity=None, day_open=None):
    """Reset per-day counters (and day_open_equity) on a new ET date. Returns True if a new day was started.
    day_open_equity on a new day = explicit day_open, else live equity, else an estimate (cash + cost).
    An explicit day_open equal to YESTERDAY's stored value is treated as stale (that is how Friday's 103.80
    leaked into Monday) and replaced by live equity when available."""
    d = today()
    if st.get("day") != d:
        prev = st.get("day_open_equity")
        if day_open is not None and prev is not None and equity is not None and abs(day_open - prev) < 1e-6 \
                and abs(equity - prev) > 1e-6:
            day_open = None
        st["day"] = d
        st["trades_today"] = 0
        st["orders_today"] = 0
        st["tactical_today"] = {"day": d, "pnl": 0.0, "losses": 0, "round_trips": 0}
        if day_open is not None:
            st["day_open_equity"], st["day_open_source"] = day_open, "explicit"
        elif equity is not None:
            st["day_open_equity"], st["day_open_source"] = equity, "live_equity"
        else:
            st["day_open_equity"], st["day_open_source"] = _estimate_equity(st), "estimate"
        return True
    if st.get("day_open_equity") is None:
        st["day_open_equity"] = day_open if day_open is not None else equity
        st["day_open_source"] = "explicit" if day_open is not None else ("live_equity" if equity is not None else None)
    elif st.get("day_open_source") == "estimate" and st.get("trades_today", 0) == 0:
        # upgrade a status-time estimate (cash + cost) once with a live figure, but only early in the day so a late
        # first check can't reset the daily-loss baseline after a drop
        now = now_et(); mto = mktcal.minutes_to_open(now)
        early = mktcal.session_name(now) == "premarket" or (mto is not None and -15 <= mto <= 0)
        if day_open is not None and day_open != st["day_open_equity"]:
            st["day_open_equity"], st["day_open_source"] = day_open, "explicit"
        elif equity is not None and early:
            st["day_open_equity"], st["day_open_source"] = equity, "live_equity"
    return False


def parse_held(items):
    held = {s: 0.0 for s in SYMS_ALL}
    for it in items or []:
        k, _, v = it.partition("=")
        held[k.strip().upper()] = float(v)
    return held


STOP_TYPES = ("stop_market", "stop_limit", "stop", "stop_loss", "trailing_stop", "trailing_stop_market",
              "trailing_stop_limit")
OPEN_ORDER_STATES = ("new", "queued", "confirmed", "unconfirmed", "partially_filled", "placed", "pending")


def is_stop_type(otype):
    t = (otype or "").lower()
    return t in STOP_TYPES or "stop" in t or "trail" in t


def is_dust(qty, price, cfg):
    """True if a leftover position is too small to sell (value below the $ minimum order guard enforces)."""
    try:
        return qty > 1e-9 and float(price) > 0 and qty * float(price) < float(cfg.get("min_order_dollars", 1.0))
    except (TypeError, ValueError):
        return False


def open_stop_qty(st, sym, broker_counts=None):
    """Shares tied up in an open sell-stop for sym (state book). broker_counts = {SYM: n open stops} from --open-stops."""
    o = (st.get("open_stops") or {}).get(sym)
    return float(o.get("qty") or 0.0) if o else 0.0


def _stop_fill_cooldown(sym, flat):
    """A broker sell-stop fill counts as a tactical stop: start signals.py's 30-min re-entry cooldown
    (signals_state.json cooldown[sym]) and clear the trim-once flag when the position is flat."""
    path = os.path.join(BASE, "signals_state.json")
    try:
        ss = json.load(open(path)) if os.path.exists(path) else {}
    except (OSError, ValueError):
        ss = {}
    ss.setdefault("cooldown", {})[sym] = now_et().isoformat()
    if flat:
        ss["tp_trimmed"] = {k: v for k, v in (ss.get("tp_trimmed") or {}).items() if k != sym}
    with open(path, "w") as f:
        json.dump(ss, f)


def _check_sell_stop(a, cfg, st, R, clock, session, held, bid, mid):
    """Nicholas 2026-11-27 (weekly retro P1): ONE plain sell-stop on the held tactical position, regular hours only."""
    ss = cfg.get("sell_stop", {})
    side = (a.side or "").lower(); sym = (a.symbol or "").upper(); otype = (a.order_type or "").lower()
    tif = (getattr(a, "time_in_force", None) or "gfd").lower()
    if not ss.get("enabled", False):
        R.append("sell-stop orders disabled in config.json (sell_stop.enabled=false)"); return
    if "trail" in otype:
        R.append(f"order type '{otype}' blocked: no trailing stops"); return
    if side != "sell":
        R.append(f"order type '{otype}' blocked for side '{side}': only sell-stops (no buy-stop)"); return
    if otype != ss.get("order_type", "stop_market"):
        R.append(f"order type '{otype}' blocked: only plain {ss.get('order_type', 'stop_market')} sell-stops"); return
    if session != "regular":
        R.append("sell-stop: regular hours only (market_hours=regular_hours; never extended/all_day)")
    if clock != "regular":
        R.append(f"sell-stop: may only be placed while the regular session is open (now {clock}); premarket uses the software stop")
    if tif not in ss.get("time_in_force", ["gfd"]):
        R.append(f"sell-stop: time_in_force '{tif}' not allowed (allowed {ss.get('time_in_force', ['gfd'])}; no GTC)")
    mtc = mktcal.minutes_to_close(now_et())
    if clock == "regular" and mtc is not None:
        if mtc < ss.get("no_new_stop_last_minutes", 5):
            R.append(f"sell-stop: no new stops in the last {ss.get('no_new_stop_last_minutes', 5)} min before the close")
        if sym == "SQQQ" and mtc <= ss.get("sqqq_cutoff_minutes_before_close", 10):
            R.append("sell-stop: SQQQ must be flat by 3:50 PM ET — no new SQQQ stop after the flatten cutoff")
    q = a.quantity
    if q is None:
        R.append("sell-stop: whole-share --quantity required (Robinhood stop orders take whole shares only)")
    elif abs(q - round(q)) > 1e-9 or q < 1:
        R.append(f"sell-stop: quantity {q} must be a whole number of shares >= 1 (no fractional stops)")
    else:
        bq = held.get(sym, 0.0)
        tq = float(((st.get("sleeves") or {}).get("tactical") or {}).get(sym, {}).get("qty") or 0.0)
        if bq <= 1e-9:
            R.append(f"sell-stop: no {sym} held (pass --held {sym}=QTY) — a stop must protect a held position")
        elif q > bq + 1e-6:
            R.append(f"sell-stop: quantity {q:g} > held {bq:g} — would be a short")
        if q > tq + 1e-6:
            R.append(f"sell-stop: quantity {q:g} > tactical position {tq:g} — stops only protect the held tactical position")
    sp = getattr(a, "stop_price", None)
    if sp is None or sp <= 0:
        R.append("sell-stop: --stop-price required")
    elif bid and mid:
        if sp >= bid:
            R.append(f"sell-stop: stop {sp} must be below the current bid {bid} (it would trigger immediately)")
        maxd = ss.get("max_distance_pct", 10.0)
        if sp < bid * (1 - maxd / 100.0):
            R.append(f"sell-stop: stop {sp} is more than {maxd}% below the bid {bid} — check the stop level")
    oc = getattr(a, "open_stops", None)
    if oc is None:
        R.append(f"sell-stop: pass --open-stops {sym}=N (count of open stop orders for {sym} from get_equity_orders)")
    else:
        n = parse_held(oc).get(sym, 0.0)
        if n >= 1:
            R.append(f"sell-stop: {sym} already has {int(n)} open stop order(s) at Robinhood — max {ss.get('max_open_per_position', 1)}; cancel/replace instead")
    so = (st.get("open_stops") or {}).get(sym)
    if so:
        R.append(f"sell-stop: state shows open stop {so.get('order_id')} for {sym} — record its final state "
                 "(cancelled/filled) with guard.py record before placing another")


def check(a, cfg, st):
    """Return (approved: bool, reasons: list[str], alerts: list[str])."""
    R, AL = [], []
    pol = cfg["order_policy"]
    side = (a.side or "").lower()
    sym = (a.symbol or "").upper()
    otype = (a.order_type or "limit").lower()
    raw_session = (a.session or "regular").lower()
    session = SESSION_ALIASES.get(raw_session, raw_session)
    clock = mktcal.session_name(now_et())   # premarket | regular | closed
    ext = session == "extended"
    pm = cfg.get("premarket", {})
    acct = (a.account_type or "").lower()
    asset = (a.asset_class or "equity").lower()
    oclass = (a.order_class or "simple").lower()
    held = parse_held(a.held)
    dollars = float(a.dollars) if a.dollars is not None else None
    is_buy = side == "buy"
    is_stop = is_stop_type(otype)
    if is_stop and dollars is None and a.quantity and getattr(a, "stop_price", None):
        dollars = a.quantity * a.stop_price

    # --- structural rules (block everything) ---
    if side not in ("buy", "sell"):
        R.append(f"side '{side}' not allowed (buy/sell only; no short/sell_short/cover)")
    if sym not in cfg["allowed_symbols"]:
        R.append(f"symbol {sym} not in allowlist {cfg['allowed_symbols']}")
    if asset in pol["blocked_asset_classes"] or asset != "equity":
        R.append(f"asset class '{asset}' blocked (no options/crypto/futures/event contracts)")
    if oclass in pol["blocked_order_classes"] or oclass != "simple":
        R.append(f"order class '{oclass}' blocked (no advanced/OCO/bracket orders)")
    if is_stop:
        pass   # handled by _check_sell_stop below (plain regular-hours sell-stop only)
    elif otype in pol["blocked_order_types"] or otype not in pol["allowed_order_types"]:
        R.append(f"order type '{otype}' blocked")
    if acct not in cfg["allowed_account_types"]:
        R.append(f"account type '{acct}' not allowed (allowed: {cfg['allowed_account_types']})")
        if acct == "margin":
            AL.append("Account reports type=margin: margin trading is forbidden. All trading blocked.")
    if dollars is None or dollars < cfg["min_order_dollars"]:
        R.append(f"order dollars {dollars} below minimum ${cfg['min_order_dollars']}")
    if st.get("orders_today", 0) >= cfg["max_trades_per_day"]:
        R.append(f"max orders per day reached ({cfg['max_trades_per_day']}) — runaway protection")

    # --- price / order-type policy ---
    bid, ask = a.bid, a.ask
    mid = (bid + ask) / 2 if (bid and ask and bid > 0 and ask > 0) else None
    if mid is None:
        R.append("bid and ask required (from get_equity_quotes) to validate price")
    else:
        spread_pct = (ask - bid) / mid * 100
        if otype == "limit":
            max_dev = pol.get("extended_limit_max_dev_from_mid_pct", pol["limit_max_dev_from_mid_pct"]) if ext \
                else pol["limit_max_dev_from_mid_pct"]
            if a.limit_price is None:
                R.append("limit order needs --limit-price")
            else:
                dev = abs(a.limit_price - mid) / mid * 100
                if dev > max_dev:
                    R.append(f"limit {a.limit_price} is {dev:.2f}% from mid {mid:.4f} (> {max_dev}%{' extended' if ext else ''})")
            if a.quantity is not None and abs(a.quantity - round(a.quantity)) > 1e-9:
                R.append("limit orders must be whole shares on Robinhood")
        elif otype == "market":
            if not pol.get("fractional_market_exception"):
                R.append("market orders disabled (limit_orders_only)")
            if session != "regular":
                R.append("market orders only allowed in regular hours")
            if spread_pct > pol["fractional_market_max_spread_pct"]:
                R.append(f"spread {spread_pct:.2f}% too wide for a fractional market order (> {pol['fractional_market_max_spread_pct']}%)")
    if is_stop:
        _check_sell_stop(a, cfg, st, R, clock, session, held, bid, mid)
    if session not in ("regular", "extended", "all_day"):
        R.append(f"unknown session '{raw_session}'")
    # --- session rules (clock from mktcal; GUARD_NOW in tests) ---
    if session == "all_day":
        R.append("all_day / 24-hour (overnight) session not approved — premarket uses --session extended (7:00-9:30 ET)")
    if otype == "market" and clock != "regular":
        R.append(f"market/fractional orders only during regular hours by the clock (now {clock}) — Robinhood would queue it")
    if ext:
        if not pm.get("enabled", True):
            R.append("premarket trading disabled in config.json")
        if clock not in ("premarket", "regular"):
            R.append(f"extended-session orders only in premarket (7:00-9:30 ET trading days) or regular hours; now {clock}")
        if otype != "limit":
            R.append("extended session: limit orders only (market orders only allowed in regular hours)")
        if a.quantity is None:
            R.append("extended session: whole-share --quantity required (no dollar/fractional orders outside regular hours)")
        elif abs(a.quantity - round(a.quantity)) > 1e-9 or a.quantity < 1:
            R.append(f"extended session: quantity {a.quantity} must be a whole number of shares >= 1")
        elif is_buy and a.quantity > pm.get("max_shares", 2) + 1e-9:
            R.append(f"extended session: buy quantity {a.quantity:g} > premarket max {pm.get('max_shares', 2)} shares")
    elif session == "regular" and otype == "limit" and clock == "premarket":
        R.append("regular_hours limit order before the open would queue to 9:30 — use --session extended (market_hours=extended_hours)")

    # --- margin / leverage / deposit detection ---
    cash, bp, eq = a.cash, a.buying_power, a.equity
    if cash is None or bp is None or eq is None:
        R.append("cash, buying-power and equity are all required")
    else:
        if bp > cash + cfg["margin_bp_tolerance"]:
            msg = f"buying_power {bp:.2f} > cash {cash:.2f} + {cfg['margin_bp_tolerance']}: margin/borrowing appears enabled"
            if is_buy:
                R.append(msg + " — all buys blocked")
            AL.append(msg)
        if a.unleveraged_buying_power is not None and bp > a.unleveraged_buying_power + cfg["margin_bp_tolerance"]:
            msg = f"buying_power {bp:.2f} > unleveraged_buying_power {a.unleveraged_buying_power:.2f}: leverage detected"
            if is_buy:
                R.append(msg + " — buys blocked")
            AL.append(msg)
        exp_cash = st.get("expected_cash", cfg["starting_capital"])
        # cash may legitimately be >= expected only through recorded sells; anything beyond tolerance = deposit
        if cash > exp_cash + cfg["deposit_tolerance"]:
            msg = (f"cash {cash:.2f} exceeds tracked cash {exp_cash:.2f} by >${cfg['deposit_tolerance']}: "
                   "possible external deposit or unrecorded sell — blocked until reconciled")
            R.append(msg); AL.append(msg)
        if a.pending_deposits and a.pending_deposits > 0 and st.get("pending_deposit_baseline") is not None \
                and a.pending_deposits > st["pending_deposit_baseline"] + cfg["deposit_tolerance"]:
            msg = f"new pending deposit detected ({a.pending_deposits:.2f}) — we never add money"
            R.append(msg); AL.append(msg)
        # Equivalent equity form: expected_equity = expected_cash + (equity - cash) [broker position value],
        # i.e. starting_capital + realized P&L + unrealized P&L. The cash test above is exactly that check.

        if is_buy and dollars is not None:
            usable = cash * (1 - cfg["cash_buffer_pct"] / 100.0)
            if otype == "limit" and a.limit_price and a.quantity:
                dollars = max(dollars, a.limit_price * a.quantity)
            if dollars > cash:
                R.append(f"buy ${dollars:.2f} > settled cash ${cash:.2f}")
            elif ext and dollars > usable:
                R.append(f"extended buy ${dollars:.2f} > cash minus {cfg['cash_buffer_pct']}% buffer (${usable:.2f})")
            elif otype == "market" and dollars > usable:
                R.append(f"market buy ${dollars:.2f} > cash minus {cfg['cash_buffer_pct']}% buffer (${usable:.2f})")
            if dollars > eq:
                R.append(f"buy ${dollars:.2f} > equity ${eq:.2f}")
            if dollars > bp:
                R.append(f"buy ${dollars:.2f} > buying power ${bp:.2f}")
            # floor
            if eq < cfg["floor_pause_equity"]:
                R.append(f"equity ${eq:.2f} below floor ${cfg['floor_pause_equity']}: buys blocked, pausing")
                AL.append(f"Equity ${eq:.2f} fell below ${cfg['floor_pause_equity']} floor — trading paused")
            # daily loss limit
            d0 = a.day_open_equity if a.day_open_equity is not None else st.get("day_open_equity")
            if d0:
                dd = (eq / d0 - 1) * 100
                if dd <= -cfg["daily_loss_limit_pct"]:
                    R.append(f"down {dd:.1f}% from day open ${d0:.2f} (limit -{cfg['daily_loss_limit_pct']}%): no new buys today")
            # never hold both
            other = "SQQQ" if sym == "TQQQ" else "TQQQ"
            if held.get(other, 0) > 1e-9:
                R.append(f"cannot buy {sym} while holding {other} ({held[other]}) — sell {other} first")
    if is_buy and st.get("paused"):
        R.append(f"PAUSED ({st.get('pause_reason','')}): only sells allowed")
    if not is_buy and side == "sell":
        q = held.get(sym, 0.0)
        if q <= 1e-9:
            R.append(f"sell {sym} but held quantity is 0 (pass --held {sym}=QTY) — no short selling")
        elif a.quantity is not None and a.quantity > q + 1e-6:
            R.append(f"sell quantity {a.quantity} > held {q} — would be a short")
        elif mid and dollars is not None and a.quantity is None and dollars > q * mid * 1.01 + 0.05:
            R.append(f"sell ${dollars:.2f} > position value ~${q*mid:.2f} — would be a short")
        # double-sell protection: an ordinary sell plus the open sell-stop must not exceed the held quantity
        if not is_stop and q > 1e-9:
            sq = open_stop_qty(st, sym)
            bn = parse_held(getattr(a, "open_stops", None)).get(sym, 0.0) if getattr(a, "open_stops", None) else 0.0
            if sq <= 0 and bn >= 1:
                sq = q  # broker shows an open stop the book doesn't know; assume it covers the position
            sell_q = a.quantity if a.quantity is not None else ((dollars or 0) / mid if mid else 0.0)
            if sq > 0 and sell_q + sq > q + 1e-6:
                R.append(f"open sell-stop on {sym} covers {sq:g} sh; selling {sell_q:g} more would exceed held {q:g} — "
                         "cancel the sell-stop first (then record the cancel), or sell only the uncovered remainder")
    return (len(R) == 0), R, AL


def cmd_check(a):
    cfg = load_cfg(); st = load_state(cfg)
    roll_day(st, equity=a.equity, day_open=a.day_open_equity)
    if st.get("pending_deposit_baseline") is None and a.pending_deposits is not None:
        st["pending_deposit_baseline"] = a.pending_deposits
    ok, R, AL = check(a, cfg, st)
    if a.pending_deposits is not None and st.get("pending_deposit_baseline") is not None:
        st["pending_deposit_baseline"] = min(st["pending_deposit_baseline"], a.pending_deposits)
    # auto-pause on floor breach
    if a.equity is not None and a.equity < cfg["floor_pause_equity"] and not st["paused"]:
        st["paused"] = True; st["pause_reason"] = f"equity {a.equity:.2f} < floor {cfg['floor_pause_equity']}"
    for m in AL:
        alert(m)
    save_state(st)
    if ok:
        print("APPROVED", json.dumps({"side": a.side, "symbol": a.symbol, "dollars": a.dollars}))
        return 0
    print("BLOCKED")
    for r in R:
        print(" -", r)
    for m in AL:
        print("ALERT:", m)
    return 1


def _load_order(s):
    if s.startswith("@"):
        with open(s[1:]) as f:
            s = f.read()
    o = json.loads(s)
    return o.get("data", o).get("order", o.get("data", o)) if isinstance(o, dict) else o


def cmd_record(a):
    why_obj, why_err = _load_why(a)
    if why_err:
        print(why_err, file=sys.stderr)
        return 2
    cfg = load_cfg(); st = load_state(cfg); roll_day(st)
    o = _load_order(a.order_json)
    oid = str(o.get("id") or o.get("order_id") or o.get("ref_id") or f"local-{now_et().timestamp()}")
    sym = (o.get("symbol") or "").upper(); side = (o.get("side") or "").lower()
    state = (o.get("state") or "placed").lower()
    fq = float(o.get("cumulative_quantity") or o.get("filled_quantity") or 0)
    ap = o.get("average_price") or o.get("avg_price")
    notional = float(o.get("executed_notional") or 0) or (fq * float(ap) if ap else 0.0)
    prev = st["recorded_order_ids"].get(oid, {"filled_qty": 0.0, "notional": 0.0})
    dq, dn = fq - prev["filled_qty"], notional - prev["notional"]
    sleeve = (getattr(a, "sleeve", None) or o.get("sleeve") or "tactical").lower()
    if sleeve not in ("core", "tactical"):
        sleeve = "tactical"
    if sym in SYMS_ALL and (abs(dq) > 0 or abs(dn) > 0):
        pos = st["positions"].setdefault(sym, {"qty": 0.0, "cost": 0.0})
        pos_avg_before = pos["cost"] / pos["qty"] if pos["qty"] > 1e-12 else 0.0
        if side == "buy":
            pos["qty"] += dq; pos["cost"] += dn; st["expected_cash"] -= dn
        elif side == "sell":
            avg = pos["cost"] / pos["qty"] if pos["qty"] > 1e-12 else 0.0
            st["realized_pnl"] += dn - avg * dq
            pos["cost"] -= avg * dq; pos["qty"] -= dq; st["expected_cash"] += dn
            if pos["qty"] < 1e-9:
                pos["qty"] = 0.0; pos["cost"] = 0.0
        # per-sleeve book (core | tactical)
        sl = st.setdefault("sleeves", {"core": {}, "tactical": {}}).setdefault(sleeve, {})
        sp = sl.setdefault(sym, {"qty": 0.0, "cost": 0.0, "opened": None})
        if side == "buy":
            if sp["qty"] <= 1e-9 or sp.get("rt_counted"):
                # flat, or only unsellable dust left from a counted round trip -> this buy opens a NEW round trip
                sp["opened"] = now_et().isoformat(); sp.pop("rt_counted", None)
            sp["qty"] += dq; sp["cost"] += dn
        elif side == "sell" and dq > 0:
            savg = sp["cost"] / sp["qty"] if sp["qty"] > 1e-12 else (pos_avg_before if pos_avg_before else 0.0)
            pnl = dn - savg * dq
            sp["cost"] -= savg * min(dq, sp["qty"]); sp["qty"] = max(0.0, sp["qty"] - dq)
            # Retro 2026-12-04: a remainder worth < min_order_dollars cannot be sold (guard blocks it), so the round
            # trip is over even though the book still shows dust (12/04 11:55 stop fill left 0.006929 SQQQ = $0.30,
            # the loss was never counted and the "3 losses -> tactical done" rule did not fire).
            closed = sp["qty"] < 1e-9 or is_dust(sp["qty"], dn / dq, cfg)
            if sleeve == "tactical":
                tt = st["tactical_today"]; tt["pnl"] = round(tt["pnl"] + pnl, 6)
                if closed and not sp.get("rt_counted"):
                    tt["round_trips"] += 1
                    if pnl < 0: tt["losses"] += 1
            if sp["qty"] < 1e-9:
                sp["qty"] = 0.0; sp["cost"] = 0.0; sp["opened"] = None; sp.pop("rt_counted", None)
            elif closed:
                sp["rt_counted"] = True
    new = oid not in st["recorded_order_ids"]
    if new:
        st["orders_today"] = st.get("orders_today", 0) + 1
    if fq > 0 and prev["filled_qty"] == 0:
        st["trades_today"] = st.get("trades_today", 0) + 1
        st["last_trade_day"] = today()
    st["recorded_order_ids"][oid] = {"filled_qty": fq, "notional": notional, "state": state, "day": today()}
    rec = {"ts": now_et().isoformat(), "order_id": oid, "symbol": sym, "side": side, "state": state, "sleeve": sleeve,
           "filled_qty": fq, "avg_price": ap, "notional": round(notional, 4), "update": not new, "raw": o}
    otype_raw = str(o.get("type") or o.get("order_type") or "").lower()
    trig = str(o.get("trigger") or "").lower()
    try:
        has_sp = float(o.get("stop_price") or 0) > 0
    except (TypeError, ValueError):
        has_sp = False
    if is_stop_type(otype_raw) or trig == "stop" or has_sp:
        rec["kind"] = "sell_stop"
        rec["stop_price"] = o.get("stop_price")
        ostops = st.setdefault("open_stops", {})
        if state in OPEN_ORDER_STATES:
            oq = float(o.get("quantity") or 0) - fq
            ostops[sym] = {"order_id": oid, "qty": max(oq, 0.0), "stop_price": o.get("stop_price"), "state": state,
                           "since": (ostops.get(sym) or {}).get("since") or now_et().isoformat()}
        elif (ostops.get(sym) or {}).get("order_id") == oid:
            ostops.pop(sym, None)
        if dq > 0 and side == "sell":
            _pq = st["positions"].get(sym, {}).get("qty", 0.0)
            _stop_fill_cooldown(sym, flat=_pq < 1e-9 or is_dust(_pq, dn / dq, cfg))
    if why_obj is not None:
        rec["why"] = why_obj
    with open(TRADES_PATH, "a") as f:
        f.write(json.dumps(rec) + "\n")
    st["expected_cash"] = round(st["expected_cash"], 6)
    save_state(st)
    print("RECORDED", json.dumps({k: rec[k] for k in ("order_id", "symbol", "side", "state", "filled_qty", "notional")}
                                 | ({"kind": "sell_stop", "open_stops": st.get("open_stops", {})} if rec.get("kind") else {})),
          "trades_today=%d expected_cash=%.2f why=%d" % (st["trades_today"], st["expected_cash"], int("why" in rec)))
    return 0


def _load_why(a):
    """Return (sanitized_why_or_None, err_message_or_None). Exit-2 usage errors come back as err."""
    raw, path = getattr(a, "why", None), getattr(a, "why_file", None)
    if raw and path:
        return None, "USAGE: pass only one of --why or --why-file"
    if not raw and not path:
        return None, None
    obj, err = why_mod.load_why_json(path if path else raw, from_file=bool(path))
    if err:
        return None, err
    cleaned = why_mod.sanitize_why(obj)
    if obj is not None and cleaned is None:
        print("NOTE: --why was empty after sanitizing (forbidden or invalid fields stripped); recording without why",
              file=sys.stderr)
    return cleaned, None


def cmd_pause(a):
    cfg = load_cfg(); st = load_state(cfg)
    st["paused"] = True; st["pause_reason"] = a.reason or "manual"
    save_state(st); alert(f"PAUSED: {st['pause_reason']}"); print("PAUSED", st["pause_reason"]); return 0


def cmd_resume(a):
    cfg = load_cfg(); st = load_state(cfg)
    st["paused"] = False; st["pause_reason"] = ""
    save_state(st); print("RESUMED"); return 0


def cmd_newday(a):
    cfg = load_cfg(); st = load_state(cfg)
    st["day"] = None; st["day_open_equity"] = None; roll_day(st, equity=a.equity); save_state(st)
    print("DAY", st["day"], "open_equity", st["day_open_equity"]); return 0


def cmd_status(a):
    cfg = load_cfg(); st = load_state(cfg)
    if roll_day(st, equity=getattr(a, "equity", None)):
        save_state(st)   # persist the new-day reset so status never reports yesterday's day_open_equity
    out = {k: st[k] for k in ("paused", "pause_reason", "day", "day_open_equity", "trades_today",
                              "orders_today", "last_trade_day", "expected_cash", "realized_pnl", "positions",
                              "sleeves", "tactical_today", "open_stops")}
    out["traded_today"] = st.get("trades_today", 0) > 0
    out["day_open_source"] = st.get("day_open_source")
    out["session_now"] = mktcal.session_name(now_et())
    print(json.dumps(out, indent=2)); return 0


def cmd_stopplan(a):
    """Whole-share sell-stop plan for the held tactical position: qty = floor(min(tactical qty, held)),
    stop = round(avg cost x (1 - stop_pct/100), 2). Prints JSON; exit 1 if nothing to protect or already breached."""
    cfg = load_cfg(); st = load_state(cfg)
    sym = a.symbol.upper()
    sp = ((st.get("sleeves") or {}).get("tactical") or {}).get(sym, {})
    tq, cost = float(sp.get("qty") or 0), float(sp.get("cost") or 0)
    bq = a.held if a.held is not None else tq
    qty = int(min(tq, bq) + 1e-6)
    avg = cost / tq if tq > 1e-12 else 0.0
    stop = round(avg * (1 - a.stop_pct / 100.0), 2) if avg else None
    out = {"symbol": sym, "qty": qty, "avg_cost": round(avg, 4), "stop_pct": a.stop_pct, "stop_price": stop,
           "fractional_remainder": round(min(tq, bq) - qty, 6), "open_stop": (st.get("open_stops") or {}).get(sym)}
    rc = 0
    if qty < 1 or not stop:
        out["action"] = "none: less than 1 whole tactical share — software stop only"; rc = 1
    elif a.bid is not None and stop >= a.bid:
        out["action"] = "stop level already at/above bid — exit now via the software stop (sell), do not place a stop"; rc = 1
    else:
        out["action"] = "place sell-stop" if not out["open_stop"] else "open stop exists — cancel/replace only if qty or stop changed"
    print(json.dumps(out)); return rc


def build_parser():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    c = sp.add_parser("check")
    c.add_argument("--side", required=True); c.add_argument("--symbol", required=True)
    c.add_argument("--dollars", type=float); c.add_argument("--quantity", type=float)
    c.add_argument("--cash", type=float); c.add_argument("--buying-power", type=float)
    c.add_argument("--unleveraged-buying-power", type=float)
    c.add_argument("--equity", type=float); c.add_argument("--day-open-equity", type=float)
    c.add_argument("--account-type", required=True)
    c.add_argument("--order-type", default="limit"); c.add_argument("--limit-price", type=float)
    c.add_argument("--bid", type=float); c.add_argument("--ask", type=float)
    c.add_argument("--session", default="regular"); c.add_argument("--asset-class", default="equity")
    c.add_argument("--order-class", default="simple"); c.add_argument("--held", action="append")
    c.add_argument("--pending-deposits", type=float)
    c.add_argument("--stop-price", type=float); c.add_argument("--time-in-force", default="gfd")
    c.add_argument("--open-stops", action="append", help="SYM=N open stop orders for SYM (from get_equity_orders)")
    r = sp.add_parser("record"); r.add_argument("--order-json", required=True)
    r.add_argument("--sleeve", choices=["core", "tactical"], help="which sleeve the order belongs to (default tactical)")
    r.add_argument("--why", help="public why JSON object, or @file (optional; omitted on older records)")
    r.add_argument("--why-file", help="path to a public why JSON object (alternative to --why)")
    pa = sp.add_parser("pause"); pa.add_argument("--reason", default="manual")
    sp.add_parser("resume"); stp = sp.add_parser("status"); stp.add_argument("--equity", type=float)
    nd = sp.add_parser("newday"); nd.add_argument("--equity", type=float, required=True)
    pl = sp.add_parser("stopplan"); pl.add_argument("--symbol", required=True)
    pl.add_argument("--stop-pct", type=float, required=True); pl.add_argument("--held", type=float)
    pl.add_argument("--bid", type=float)
    return p


def main(argv=None):
    a = build_parser().parse_args(argv)
    return {"check": cmd_check, "record": cmd_record, "pause": cmd_pause, "resume": cmd_resume,
            "status": cmd_status, "newday": cmd_newday, "stopplan": cmd_stopplan}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
