"""Sell-stop rule (Nicholas 2026-11-27, weekly retro P1): ONE plain regular-hours sell-stop on the held tactical position."""
import json, os, shutil, subprocess, sys
import pytest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(HERE, "guard.py")
REG = "2026-11-30T10:00:00-05:00"   # Monday, regular session


def _state(tq=1.0, sym="TQQQ", cost_per=47.98, open_stops=None):
    pos = {"TQQQ": {"qty": 0.0, "cost": 0.0}, "SQQQ": {"qty": 0.0, "cost": 0.0}}
    pos[sym] = {"qty": tq, "cost": round(tq * cost_per, 4)}
    tac = {"TQQQ": {"qty": 0.0, "cost": 0.0, "opened": None}, "SQQQ": {"qty": 0.0, "cost": 0.0, "opened": None}}
    tac[sym] = {"qty": tq, "cost": round(tq * cost_per, 4), "opened": REG}
    return {"expected_cash": 55.0, "positions": pos, "sleeves": {"core": {}, "tactical": tac},
            "day": "2026-11-30", "day_open_equity": 103.0, "day_open_source": "explicit",
            "open_stops": open_stops or {}}


@pytest.fixture
def sdir(tmp_path, monkeypatch):
    shutil.copy(os.path.join(HERE, "config.json"), tmp_path / "config.json")
    (tmp_path / "state.json").write_text(json.dumps(_state()))
    monkeypatch.setenv("TRADER_DIR", str(tmp_path)); monkeypatch.setenv("GUARD_NOW", REG)
    return tmp_path


def run(*args):
    p = subprocess.run([sys.executable, GUARD, *args], capture_output=True, text=True, env=os.environ.copy())
    return p.returncode, p.stdout + p.stderr


BASE = {"side": "sell", "symbol": "TQQQ", "order-type": "stop_market", "stop-price": "47.26", "quantity": "1",
        "cash": "55", "buying-power": "55", "unleveraged-buying-power": "55", "equity": "103",
        "day-open-equity": "103", "account-type": "limited_margin", "bid": "48.00", "ask": "48.03",
        "session": "regular", "time-in-force": "gfd"}


def chk(held=("TQQQ=1",), open_stops=("TQQQ=0",), **over):
    d = dict(BASE); d.update(over)
    args = ["check"]
    for k, v in d.items():
        if v is not None:
            args += [f"--{k}", str(v)]
    for h in held or []:
        args += ["--held", h]
    for o in open_stops or []:
        args += ["--open-stops", o]
    return run(*args)


def ok(r): assert r[0] == 0 and "APPROVED" in r[1], r[1]
def no(r, needle): assert r[0] == 1 and "BLOCKED" in r[1] and needle.lower() in r[1].lower(), r[1]


# ---- accept ----
def test_sell_stop_ok(sdir): ok(chk())
def test_sell_stop_alias_regular_hours(sdir): ok(chk(session="regular_hours"))
def test_sell_stop_ok_when_paused(sdir):
    st = json.loads((sdir / "state.json").read_text()); st["paused"] = True; st["pause_reason"] = "t"
    (sdir / "state.json").write_text(json.dumps(st)); ok(chk())
def test_sell_stop_sqqq_ok(sdir):
    (sdir / "state.json").write_text(json.dumps(_state(sym="SQQQ", cost_per=20.0)))
    ok(chk(symbol="SQQQ", held=["SQQQ=1"], open_stops=["SQQQ=0"], **{"stop-price": "19.70", "bid": "20.00", "ask": "20.01"}))
def test_sell_stop_whole_part_of_fractional_position(sdir):
    (sdir / "state.json").write_text(json.dumps(_state(tq=1.6)))
    ok(chk(held=["TQQQ=1.6"]))

# ---- reject ----
def test_buy_stop_blocked(sdir): no(chk(side="buy"), "no buy-stop")
def test_stop_limit_blocked(sdir): no(chk(**{"order-type": "stop_limit", "limit-price": "47.0"}), "stop_limit")
def test_trailing_stop_blocked(sdir): no(chk(**{"order-type": "trailing_stop"}), "trailing")
def test_bracket_class_blocked(sdir): no(chk(**{"order-class": "bracket"}), "bracket")
def test_oco_class_blocked(sdir): no(chk(**{"order-class": "oco"}), "oco")
def test_other_symbol_blocked(sdir): no(chk(symbol="QQQ", held=["QQQ=1"]), "allowlist")
def test_option_asset_blocked(sdir): no(chk(**{"asset-class": "option"}), "asset class")
def test_fractional_qty_blocked(sdir):
    (sdir / "state.json").write_text(json.dumps(_state(tq=1.6)))
    no(chk(quantity="1.6", held=["TQQQ=1.6"]), "whole")
def test_missing_qty_blocked(sdir): no(chk(quantity=None, dollars="47.26"), "whole-share")
def test_qty_above_held_blocked(sdir): no(chk(quantity="2"), "would be a short")
def test_not_held_blocked(sdir): no(chk(held=["TQQQ=0"]), "no tqqq held")
def test_not_tactical_position_blocked(sdir):
    st = _state(); st["sleeves"]["tactical"]["TQQQ"] = {"qty": 0.0, "cost": 0.0, "opened": None}
    st["sleeves"]["core"] = {"TQQQ": {"qty": 1.0, "cost": 47.98}}
    (sdir / "state.json").write_text(json.dumps(st)); no(chk(), "tactical position")
def test_stop_at_or_above_bid_blocked(sdir): no(chk(**{"stop-price": "48.00"}), "below the current bid")
def test_stop_far_below_blocked(sdir): no(chk(**{"stop-price": "40.00"}), "more than")
def test_missing_stop_price_blocked(sdir): no(chk(**{"stop-price": None, "dollars": "47"}), "--stop-price required")
def test_extended_session_blocked(sdir): no(chk(session="extended"), "regular hours only")
def test_all_day_session_blocked(sdir): no(chk(session="all_day"), "regular hours only")
def test_gtc_blocked(sdir): no(chk(**{"time-in-force": "gtc"}), "time_in_force")
def test_premarket_clock_blocked(sdir, monkeypatch):
    monkeypatch.setenv("GUARD_NOW", "2026-11-30T08:00:00-05:00"); no(chk(), "regular session is open")
def test_after_hours_blocked(sdir, monkeypatch):
    monkeypatch.setenv("GUARD_NOW", "2026-11-30T16:30:00-05:00"); no(chk(), "now closed")
def test_last_minutes_blocked(sdir, monkeypatch):
    monkeypatch.setenv("GUARD_NOW", "2026-11-30T15:57:00-05:00"); no(chk(), "last 5 min")
def test_sqqq_after_cutoff_blocked(sdir, monkeypatch):
    (sdir / "state.json").write_text(json.dumps(_state(sym="SQQQ", cost_per=20.0)))
    monkeypatch.setenv("GUARD_NOW", "2026-11-30T15:51:00-05:00")
    no(chk(symbol="SQQQ", held=["SQQQ=1"], open_stops=["SQQQ=0"], **{"stop-price": "19.70", "bid": "20.00", "ask": "20.01"}), "3:50")
def test_open_stop_at_broker_blocked(sdir): no(chk(open_stops=["TQQQ=1"]), "already has 1 open stop")
def test_open_stops_arg_required(sdir): no(chk(open_stops=None), "--open-stops")
def test_open_stop_in_state_blocked(sdir):
    (sdir / "state.json").write_text(json.dumps(_state(open_stops={"TQQQ": {"order_id": "s1", "qty": 1.0}})))
    no(chk(), "state shows open stop")
def test_margin_account_blocked(sdir): no(chk(**{"account-type": "margin"}), "margin")
def test_disabled_in_config(sdir):
    c = json.loads((sdir / "config.json").read_text()); c["sell_stop"]["enabled"] = False
    (sdir / "config.json").write_text(json.dumps(c)); no(chk(), "disabled")

# ---- double-sell protection on ordinary sells ----
LIMIT_SELL = {"order-type": "limit", "limit-price": "48.00", "stop-price": None, "dollars": "48.00", "time-in-force": None}
def test_limit_sell_blocked_while_stop_open(sdir):
    (sdir / "state.json").write_text(json.dumps(_state(open_stops={"TQQQ": {"order_id": "s1", "qty": 1.0}})))
    no(chk(open_stops=None, **LIMIT_SELL), "cancel the sell-stop first")
def test_limit_sell_blocked_when_broker_shows_stop(sdir):
    no(chk(open_stops=["TQQQ=1"], **LIMIT_SELL), "cancel the sell-stop first")
def test_limit_sell_ok_without_stop(sdir): ok(chk(open_stops=None, **LIMIT_SELL))
def test_fractional_remainder_sell_ok_beside_stop(sdir):
    (sdir / "state.json").write_text(json.dumps(_state(tq=1.6, open_stops={"TQQQ": {"order_id": "s1", "qty": 1.0}})))
    ok(chk(held=["TQQQ=1.6"], open_stops=None, **{"order-type": "market", "stop-price": None, "quantity": "0.6",
                                                  "dollars": "28.8", "time-in-force": None, "ask": "48.01"}))

# ---- record: stop lifecycle ----
def _rec(order, why=None):
    args = ["record", "--order-json", json.dumps(order), "--sleeve", "tactical"]
    if why: args += ["--why", json.dumps(why)]
    return run(*args)

STOP = {"id": "stop-1", "symbol": "TQQQ", "side": "sell", "type": "stop_market", "stop_price": "47.26",
        "quantity": "1", "state": "confirmed", "cumulative_quantity": "0"}

def test_record_stop_open_then_cancel(sdir):
    rc, out = _rec(STOP, {"plain": "Protective stop 1.5% under entry."}); assert rc == 0, out
    st = json.loads((sdir / "state.json").read_text())
    assert st["open_stops"]["TQQQ"]["order_id"] == "stop-1" and st["open_stops"]["TQQQ"]["qty"] == 1.0
    assert st["positions"]["TQQQ"]["qty"] == 1.0
    last = json.loads((sdir / "trades.jsonl").read_text().strip().splitlines()[-1])
    assert last["kind"] == "sell_stop" and last["why"]["plain"].startswith("Protective")
    rc, out = _rec({**STOP, "state": "cancelled"}); assert rc == 0, out
    assert not (sdir / "signals_state.json").exists()   # a cancel is not a stop-out
    st = json.loads((sdir / "state.json").read_text()); assert "TQQQ" not in st["open_stops"]
    ok(chk())   # can place a fresh stop after the cancel is recorded

def test_record_stop_fill_closes_position(sdir):
    _rec(STOP)
    rc, out = _rec({**STOP, "state": "filled", "cumulative_quantity": "1", "average_price": "47.20"}); assert rc == 0, out
    st = json.loads((sdir / "state.json").read_text())
    assert "TQQQ" not in st["open_stops"] and st["positions"]["TQQQ"]["qty"] == 0.0
    assert st["sleeves"]["tactical"]["TQQQ"]["qty"] == 0.0 and st["tactical_today"]["losses"] == 1
    ss = json.loads((sdir / "signals_state.json").read_text())
    assert ss["cooldown"]["TQQQ"].startswith("2026-11-30T10:00")

def test_record_legacy_trigger_shape(sdir):
    rc, out = _rec({"id": "s2", "symbol": "TQQQ", "side": "sell", "type": "market", "trigger": "stop",
                    "stop_price": "47.26", "quantity": "1", "state": "queued"}); assert rc == 0, out
    st = json.loads((sdir / "state.json").read_text()); assert st["open_stops"]["TQQQ"]["order_id"] == "s2"

def test_stopplan(sdir):
    rc, out = run("stopplan", "--symbol", "TQQQ", "--stop-pct", "1.5", "--held", "1", "--bid", "48.0")
    d = json.loads(out); assert rc == 0 and d["qty"] == 1 and d["stop_price"] == 47.26 and d["action"] == "place sell-stop"

def test_stopplan_breached(sdir):
    rc, out = run("stopplan", "--symbol", "TQQQ", "--stop-pct", "1.5", "--held", "1", "--bid", "47.0")
    assert rc == 1 and "exit now" in out

def test_stopplan_under_one_share(sdir):
    (sdir / "state.json").write_text(json.dumps(_state(tq=0.6)))
    rc, out = run("stopplan", "--symbol", "TQQQ", "--stop-pct", "1.5"); assert rc == 1 and "software stop only" in out

# ---- record: unsellable dust after a stop fill (retro 2026-12-04) ----
def _flat_sqqq_state():
    st = _state(tq=0.0, sym="SQQQ", cost_per=44.0)
    st["day"] = "2026-11-30"; st["tactical_today"] = {"day": "2026-11-30", "pnl": 0.0, "losses": 0, "round_trips": 0}
    return st

def _fill(oid, side, qty, px, **kw):
    return {"id": oid, "symbol": "SQQQ", "side": side, "type": kw.get("type", "market"), "state": "filled",
            "quantity": str(qty), "cumulative_quantity": str(qty), "average_price": str(px),
            **({"stop_price": kw["stop_price"]} if "stop_price" in kw else {})}

def test_stop_fill_leaving_dust_closes_round_trip_and_counts_loss(sdir):
    """12/04: buys 1 + 0.840324 + 0.166605 SQQQ, broker stop sold 2 @ 43.8211 leaving 0.006929 ($0.30, below the
    $1 order minimum). The loss must count (3rd loss of the day -> tactical day stop) and the next buy is a new trip."""
    (sdir / "state.json").write_text(json.dumps(_flat_sqqq_state()))
    for o in (_fill("b1", "buy", 1, 44.46, type="limit"), _fill("b2", "buy", 0.840324, 44.5185),
              _fill("b3", "buy", 0.166605, 44.5963)):
        assert _rec(o)[0] == 0
    rc, out = _rec(_fill("s1", "sell", 2, 43.8211, stop_price="43.83")); assert rc == 0, out
    st = json.loads((sdir / "state.json").read_text())
    tt = st["tactical_today"]; sp = st["sleeves"]["tactical"]["SQQQ"]
    assert tt["round_trips"] == 1 and tt["losses"] == 1, tt
    assert abs(sp["qty"] - 0.006929) < 1e-6 and sp["rt_counted"] is True
    ss = json.loads((sdir / "signals_state.json").read_text()); assert "SQQQ" in ss["cooldown"]
    # re-entry on top of the dust opens a new round trip; selling everything later counts it once (a win here)
    assert _rec(_fill("b4", "buy", 1, 44.415, type="limit"))[0] == 0
    st = json.loads((sdir / "state.json").read_text()); assert "rt_counted" not in st["sleeves"]["tactical"]["SQQQ"]
    assert _rec(_fill("s2", "sell", 1.006929, 44.77))[0] == 0
    st = json.loads((sdir / "state.json").read_text()); tt = st["tactical_today"]
    assert tt["round_trips"] == 2 and tt["losses"] == 1, tt
    assert st["sleeves"]["tactical"]["SQQQ"]["qty"] == 0.0

def test_partial_sell_leaving_sellable_remainder_is_not_a_round_trip(sdir):
    (sdir / "state.json").write_text(json.dumps(_flat_sqqq_state()))
    _rec(_fill("b1", "buy", 1.5, 44.0))
    _rec(_fill("s1", "sell", 1, 43.5))   # 0.5 sh ~ $21.75 left: still a live position
    st = json.loads((sdir / "state.json").read_text())
    assert st["tactical_today"]["round_trips"] == 0 and "rt_counted" not in st["sleeves"]["tactical"]["SQQQ"]
