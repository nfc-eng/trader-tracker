"""Benchmark attach: alignment, salvage, and the public-file checks. No network."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import export

UTC = timezone.utc


def bars_ignore_the_rest_of_the_payload():
    opened = int(datetime(2026, 11, 16, 14, 30, tzinfo=UTC).timestamp())
    payload = {"chart": {"result": [{
        "meta": {"instrumentType": "ETF", "longName": "SPDR S&P 500", "symbol": "SPY"},
        "timestamp": [opened, opened + 300],
        "indicators": {"quote": [{"close": [100.5, None]}]},
    }]}}
    bars = export.bars_from_chart(payload, "5m")
    assert bars == [(datetime(2026, 11, 16, 14, 35, tzinfo=UTC), 100.5)]
    assert bars[0][1] == 100.5


def no_lookahead():
    done = datetime(2026, 11, 16, 14, 35, tzinfo=UTC)
    bars = [(done, 100.0), (done + timedelta(minutes=5), 110.0)]
    assert export.price_at(bars, done) == 100.0
    assert export.price_at(bars, done - timedelta(seconds=1)) is None
    assert export.price_at(bars, done + timedelta(minutes=2)) == 100.0
    assert export.price_at(bars, done + timedelta(minutes=5)) == 110.0


def failed_fetch_keeps_saved_prices():
    equity = {"points": [
        {"t": "2026-11-16T09:37-05:00", "v": 100},
        {"t": "2026-11-16T10:00-05:00", "v": 101},
    ]}
    previous = {"points": [{"t": "2026-11-16T09:37-05:00", "v": 100, "b": 750.25}]}

    def boom(start, end, interval):
        raise RuntimeError("down")

    n = export.attach_benchmark(equity, previous, fetch=boom)
    assert n == 1
    assert equity["points"][0]["b"] == 750.25
    assert "b" not in equity["points"][1]
    assert equity["benchmark"]["symbol"] == "SPY"
    assert equity["benchmark"]["label"] == "S&P 500"
    blob = json.dumps(equity)
    assert export.privacy_failures(blob) == []
    for word in ("instrument", "deposit", "buying_power", "account_number"):
        assert word not in blob


def empty_fetch_omits_the_series():
    equity = {
        "points": [
            {"t": "2026-11-16T09:37-05:00", "v": 100, "b": 1},
            {"t": "2026-11-16T10:00-05:00", "v": 101, "b": 1},
        ],
        "benchmark": {"symbol": "SPY"},
    }

    def empty(start, end, interval):
        return []

    assert export.attach_benchmark(equity, None, fetch=empty) == 0
    assert "benchmark" not in equity
    assert "b" not in equity["points"][0]


def five_minute_beats_a_saved_price():
    calls = []

    def fetch(start, end, interval):
        calls.append(interval)
        if interval == "1h":
            raise AssertionError("hourly bars are only for gaps")
        return [(datetime(2026, 11, 16, 16, 0, tzinfo=UTC), 10.0)]

    equity = {"points": [
        {"t": "2026-11-16T11:00-05:00", "v": 100},
        {"t": "2026-11-16T12:00-05:00", "v": 101},
    ]}
    previous = {"points": [{"t": "2026-11-16T11:00-05:00", "b": 1}]}
    export.attach_benchmark(equity, previous, fetch=fetch)
    assert calls == ["5m"]
    assert equity["points"][0]["b"] == 10.0
    assert equity["points"][1]["b"] == 10.0
    assert "1-hour" not in equity["benchmark"]["align"]


def hour_bar_fills_what_five_minutes_missed():
    def fetch(start, end, interval):
        if interval == "5m":
            return [(datetime(2026, 11, 16, 20, 0, tzinfo=UTC), 20.0)]
        return [(datetime(2026, 11, 16, 14, 30, tzinfo=UTC), 14.0)]

    equity = {"points": [
        {"t": "2026-11-16T09:37-05:00", "v": 100},
        {"t": "2026-11-16T15:00-05:00", "v": 106},
    ]}
    export.attach_benchmark(equity, None, fetch=fetch)
    assert equity["points"][0]["b"] == 14.0
    assert equity["points"][1]["b"] == 20.0
    assert "1-hour" in equity["benchmark"]["align"]


def saved_price_beats_the_hour_bar():
    calls = []

    def fetch(start, end, interval):
        calls.append(interval)
        if interval == "5m":
            return [(datetime(2026, 11, 16, 20, 0, tzinfo=UTC), 20.0)]
        raise AssertionError("saved price should cover the gap")

    equity = {"points": [
        {"t": "2026-11-16T09:37-05:00", "v": 100},
        {"t": "2026-11-16T15:00-05:00", "v": 106},
    ]}
    previous = {"points": [{"t": "2026-11-16T09:37-05:00", "b": 7.5}]}
    export.attach_benchmark(equity, previous, fetch=fetch)
    assert calls == ["5m"]
    assert equity["points"][0]["b"] == 7.5
    assert equity["points"][1]["b"] == 20.0


if __name__ == "__main__":
    for fn in (
        bars_ignore_the_rest_of_the_payload,
        no_lookahead,
        failed_fetch_keeps_saved_prices,
        empty_fetch_omits_the_series,
        five_minute_beats_a_saved_price,
        hour_bar_fills_what_five_minutes_missed,
        saved_price_beats_the_hour_bar,
    ):
        fn()
    print("benchmark tests ok")
