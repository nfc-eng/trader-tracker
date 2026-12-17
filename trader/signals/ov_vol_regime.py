"""Options/vol regime -> SIZING, not direction (per options research).
- VXN/VIX >= 90th pct of history: mild long size cut (x0.88)
- VIX/VIX3M > 1 (backwardation): mild long cut (x0.88) + flag sqqq_high_fear (half-size SQQQ in engine)
- SqueezeMetrics GEX < 0: wider ranges, size x0.85 both sides
- VVIX > 120: size x0.90 both sides
- extreme VIX (>=30 or >=95th pct 10y): long x0.85 + flag sqqq_high_fear (half-size SQQQ in engine)
- Floor (config tactical.vol_regime_floor, default 0.65) prevents stacked cuts from starving entries.
Also computes expected 15-minute TQQQ move (from VXN, or from --implied-move-pct straddle) for stop widths."""
import json, os
import numpy as np
from signals import out
NAME, LAYER = "vol_regime", "overlay"
_CFG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config.json")


def _vol_floor(default=0.65):
    try:
        cfg = json.load(open(_CFG))
        return float(cfg.get("tactical", {}).get("vol_regime_floor", cfg.get("vol_regime_floor", default)))
    except Exception:
        return default


def _last(s, ctx):
    if s is None or len(s) == 0: return None
    if ctx.backtest: s = s[s.index.date < ctx.now.date()]
    return None if len(s) == 0 else s


def compute(ctx):
    cb = ctx.cboe or {}
    vix, vix3m, vxn, vvix = (_last(cb.get(k), ctx) for k in ("VIX", "VIX3M", "VXN", "VVIX"))
    if vix is None: vix = _last(ctx.daily_col("^VIX"), ctx)
    if vix3m is None: vix3m = _last(ctx.daily_col("^VIX3M"), ctx)
    if vxn is None: vxn = _last(ctx.daily_col("^VXN"), ctx)
    mL, mS, flags, info = 1.0, 1.0, [], []
    rd = {}
    if vix is not None and vxn is not None:
        ratio = (vxn / vix.reindex(vxn.index)).dropna()
        if len(ratio) > 250:
            r, pct = float(ratio.iloc[-1]), float((ratio <= ratio.iloc[-1]).mean())
            rd.update(vxn_vix=round(r, 3), vxn_vix_pct=round(pct, 3))
            if pct >= 0.90: mL *= 0.88; info.append(f"VXN/VIX {r:.2f} at {pct:.0%} pct -> soften long")
    if vix is not None and vix3m is not None:
        ts = float(vix.iloc[-1] / vix3m.iloc[-1]); rd["vix_vix3m"] = round(ts, 3)
        if ts > 1.0:
            mL *= 0.88
            flags.append("sqqq_high_fear")
            info.append("VIX curve inverted -> soften long, SQQQ high-fear half-size")
    if vix is not None and len(vix) > 250:
        vl, vp = float(vix.iloc[-1]), float((vix.tail(2520) <= vix.iloc[-1]).mean())
        rd.update(vix=round(vl, 2), vix_pct_10y=round(vp, 3))
        if vl >= 30 or vp >= 0.95:
            flags.append("sqqq_high_fear")
            mL *= 0.85
            info.append(f"extreme VIX {vl:.1f} -> soften long, SQQQ high-fear half-size")
    dix = ctx.dix
    if dix is not None and len(dix):
        d = dix[dix.index.date < ctx.now.date()] if ctx.backtest else dix
        if len(d):
            g = float(d["gex"].iloc[-1]); rd["gex_bn"] = round(g / 1e9, 2)
            if g < 0: mL *= 0.85; mS *= 0.85; info.append("GEX negative -> wider ranges")
    if vvix is not None:
        v = float(vvix.iloc[-1]); rd["vvix"] = round(v, 1)
        if v > 120: mL *= 0.90; mS *= 0.90
    floor = _vol_floor()
    mL = max(floor, mL)
    mS = max(floor, mS)
    # expected moves
    if ctx.implied_move_pct:  # QQQ ATM straddle % of spot for today ~ 0.8 sigma
        qd = ctx.implied_move_pct / 100 / 0.8; src = "straddle"
    elif vxn is not None:
        qd = float(vxn.iloc[-1]) / 100 / np.sqrt(252); src = "VXN"
    else:
        qd = 0.015; src = "default"
    rd.update(qqq_daily_sigma_pct=round(qd * 100, 3), tqqq_15m_move_pct=round(qd * 3 / np.sqrt(26) * 100, 3), move_source=src)
    return out(NAME, LAYER, rd.get("vxn_vix"), 0, 0, size_mult_long=round(mL, 3), size_mult_short=round(mS, 3),
               flags=sorted(set(flags)), info="; ".join(info), **rd)
