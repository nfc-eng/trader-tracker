"""Pluggable signal modules.

Each module defines:
    NAME  = "short_name"
    LAYER = "core" | "intraday" | "overlay"
    def compute(ctx) -> dict  with keys:
        name, layer, value (raw reading), vote (-1..1, + = bullish QQQ), weight (>=0),
        optional: size_mult_long, size_mult_short (sizing multipliers, default 1),
                  flags (list[str], e.g. "no_sqqq"), info (str)
Return None (or vote=0, weight=0) when data is missing. Modules must only use data in ctx
(ctx is time-truncated in backtests -> no look-ahead).

To plug in a new research finding: drop a file here; it is auto-discovered. Set weight 0 to
log a reading without letting it vote. Disable a module via config.json "disabled_signals".
"""
import importlib, pkgutil, os

def discover():
    mods = []
    for m in sorted(pkgutil.iter_modules([os.path.dirname(__file__)]), key=lambda x: x.name):
        if m.name.startswith("_"):
            continue
        mod = importlib.import_module(f"signals.{m.name}")
        if hasattr(mod, "compute"):
            mods.append(mod)
    return mods

def clip(x, lo=-1.0, hi=1.0):
    try:
        return float(max(lo, min(hi, x)))
    except Exception:
        return 0.0

def out(name, layer, value, vote, weight, **kw):
    d = {"name": name, "layer": layer, "value": None if value is None else (round(float(value), 6) if isinstance(value, (int, float)) else value),
         "vote": round(clip(vote), 4), "weight": float(weight)}
    d.update(kw)
    return d
