"""Public trade "why" notes for trades.jsonl (and the public tracker).

A why object is optional, safe to omit, and must never contain account numbers,
cash, buying power, or equity. Guard sanitizes whatever a run passes; signals.py
builds a ready-made draft (score + key signals + research headlines) that a run
can hand to `guard.py record --why`.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime

MAX_PLAIN = 400
MAX_REASON = 400
MAX_SIGNALS = 12
MAX_NEWS = 6
MAX_SIGNAL_KEY = 40
MAX_SIGNAL_VAL = 80
MAX_HEADLINE = 240
MAX_SOURCE = 80
MAX_URL = 400
MAX_TIME = 64

# Exact key names (normalized: lower, hyphen/space -> underscore) that must never
# appear in a published why object.
_FORBIDDEN_KEYS = {
    "cash", "expected_cash", "settled_cash", "unsettled_cash", "unsettled_funds",
    "equity", "day_open_equity", "open_equity", "total_value", "portfolio_value",
    "net_liquidation", "buying_power", "buyingpower",
    "unleveraged_buying_power", "unleveraged_buyingpower",
    "account", "account_number", "account_no", "account_id", "account_type",
    "acct", "acct_number", "pending_deposits", "pending_deposit", "deposit",
    "starting_capital",
}

_FORBIDDEN_KEY_RE = re.compile(
    r"(account[\s_-]*(number|id|no)|buying[\s_-]*power|unleveraged[\s_-]*buying"
    r"|day[\s_-]*open[\s_-]*equity|expected[\s_-]*cash|pending[\s_-]*deposits?)",
    re.I,
)
_LABELED_FIELD_RE = re.compile(
    r"\b(cash|equity|buying[\s_-]*power|account[\s_-]*(number|id|no))\s*[:=]\s*\$?-?\d",
    re.I,
)
_ACCOUNTISH_RE = re.compile(r"\b\d{7,}\b")
_HTTP_RE = re.compile(r"^https?://", re.I)
# Post/status ids (X/Twitter snowflakes are 18-19 digits) are allowed in URLs; real account numbers are not.
_LONG_ID_MIN = 15
_URL_DIGITS_RE = re.compile(r"\d{7,}")
_URL_ACCOUNT_PARAM_RE = re.compile(r"[?&#;](acct|account|account[_-]?(number|id|no))=", re.I)


def _known_account_numbers():
    """Account numbers from config.json (never published, even inside a longer digit run)."""
    try:
        cfg = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")))
        vals = [cfg.get("account_number")] + list(cfg.get("account_numbers") or [])
        return tuple(str(v) for v in vals if v and len(str(v)) >= 6)
    except Exception:
        return ()


_KNOWN_ACCTS = _known_account_numbers()

# Compact signal keys, in the order we prefer to publish (filled up to MAX_SIGNALS,
# after research_bias / research_conf / stop_pct / tp_pct).
SIGNAL_PRIORITY = (
    "trend15m", "vwap", "orb30", "rsi2_15m", "intraday_mom", "gap_fade",
    "premarket_gap", "premarket_trend", "premarket_reaction", "vol_regime",
    "reversal5d", "gao_last_half", "events", "tnx20d", "leaders",
)
# Market-context keys (sources.py via decision["context"]) published after flags, before module signals.
CONTEXT_PRIORITY = ("nq_fut_pct", "leaders_breadth", "vix9d_vix")
CONTEXT_KEYS = ("nq_fut_pct", "es_fut_pct", "nq_fut_30m_pct", "leaders_breadth", "leaders_up", "leaders_wavg_pct",
                "smh_pct", "soxx_pct", "semis_vs_qqq_pct", "rsp_pct", "tnx", "tnx_chg_bp", "dxy_pct", "vix_live",
                "vix9d_vix", "vix_vix3m_live", "pcr_total", "pcr_equity", "pcr_date")

_BIAS_WORD = {1: "bullish", -1: "bearish", 0: "neutral",
              "1": "bullish", "-1": "bearish", "0": "neutral",
              "bullish": "bullish", "bull": "bullish",
              "bearish": "bearish", "bear": "bearish",
              "neutral": "neutral"}


def _norm_key(k):
    return re.sub(r"[\s-]+", "_", str(k).strip().lower())


def key_is_forbidden(k):
    n = _norm_key(k)
    return n in _FORBIDDEN_KEYS or bool(_FORBIDDEN_KEY_RE.search(n))


def _redact_accountish(s):
    return _ACCOUNTISH_RE.sub("[redacted]", s)


def _is_accountish_number(v):
    if isinstance(v, bool):
        return False
    if isinstance(v, int):
        return abs(v) >= 1_000_000
    if isinstance(v, float) and v.is_integer():
        return abs(v) >= 1_000_000
    return False


def _clean_text(s, max_len):
    if s is None:
        return None
    s = "".join(ch for ch in str(s) if ch.isprintable() or ch in "\t")
    s = " ".join(s.split())
    s = _redact_accountish(s)
    if _LABELED_FIELD_RE.search(s) or _FORBIDDEN_KEY_RE.search(s):
        return None
    s = s[:max_len].strip()
    return s or None


def _clean_url(u):
    if not u:
        return None
    u = str(u).strip()
    if not _HTTP_RE.match(u):
        return None
    u = u[:MAX_URL]
    # reject URLs that smuggle account identifiers
    if _LABELED_FIELD_RE.search(u) or _URL_ACCOUNT_PARAM_RE.search(u):
        return None
    if any(a in u for a in _KNOWN_ACCTS):
        return None
    for run in _URL_DIGITS_RE.findall(u):
        # 7-14 digits look like an account number -> drop; 15+ digits are post ids (x.com/i/status/<id>) -> keep
        if len(run) < _LONG_ID_MIN:
            return None
    return u


def _clean_time(t):
    """Keep only ISO-8601 datetimes that include a timezone offset (or Z)."""
    if t is None:
        return None
    s = str(t).strip()
    if not s or len(s) > MAX_TIME + 16:
        return None
    try:
        parsed = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return s.replace("Z", "+00:00")[:MAX_TIME]


def _clean_signal_value(v):
    if v is None or isinstance(v, (dict, list, tuple)):
        return None
    if isinstance(v, bool):
        return v
    if isinstance(v, int):
        return None if _is_accountish_number(v) else v
    if isinstance(v, float):
        if _is_accountish_number(v):
            return None
        return round(v, 6)
    return _clean_text(v, MAX_SIGNAL_VAL)


def sanitize_news(items):
    """Return at most MAX_NEWS sanitized {headline, source, url, time} dicts."""
    out = []
    if not isinstance(items, (list, tuple)):
        return out
    for it in items:
        if not isinstance(it, dict):
            continue
        hl = _clean_text(it.get("headline"), MAX_HEADLINE)
        if not hl:
            continue
        rec = {"headline": hl}
        src = _clean_text(it.get("source"), MAX_SOURCE)
        if src:
            rec["source"] = src
        url = _clean_url(it.get("url"))
        if url:
            rec["url"] = url
        tm = _clean_time(it.get("time"))
        if tm:
            rec["time"] = tm
        out.append(rec)
        if len(out) >= MAX_NEWS:
            break
    return out


def sanitize_signals(signals):
    """Return at most MAX_SIGNALS sanitized {key: number or short text} items."""
    if not isinstance(signals, dict):
        return {}
    out = {}
    for k, v in signals.items():
        if not isinstance(k, str) or key_is_forbidden(k):
            continue
        key = _clean_text(k, MAX_SIGNAL_KEY)
        if not key or key_is_forbidden(key):
            continue
        val = _clean_signal_value(v)
        if val is None:
            continue
        out[key] = val
        if len(out) >= MAX_SIGNALS:
            break
    return out


def sanitize_why(obj):
    """Validate and sanitize a why object. Returns a dict, or None to omit.

    A bare string is treated as `plain`. Non-object, non-string input returns None.
    Unknown top-level keys are dropped. Forbidden keys/values are stripped.
    """
    if obj is None:
        return None
    if isinstance(obj, str):
        obj = {"plain": obj}
    if not isinstance(obj, dict):
        return None
    out = {}
    plain = _clean_text(obj.get("plain"), MAX_PLAIN) if "plain" in obj and obj.get("plain") is not None else None
    if plain:
        out["plain"] = plain
    reason = _clean_text(obj.get("reason"), MAX_REASON) if obj.get("reason") is not None else None
    if reason:
        out["reason"] = reason
    if "score" in obj and obj["score"] is not None:
        try:
            sc = float(obj["score"])
        except (TypeError, ValueError):
            sc = None
        if sc is not None and not _is_accountish_number(sc) and sc == sc:  # not NaN
            out["score"] = round(sc, 6)
    sigs = sanitize_signals(obj.get("signals") or {})
    if sigs:
        out["signals"] = sigs
    news = sanitize_news(obj.get("news") or [])
    if news:
        out["news"] = news
    return out or None


def _signal_compact(sig):
    """Pick a short numeric or text value from a signal module result."""
    for k in ("value", "vote", "state"):
        if k in sig and sig[k] is not None and not isinstance(sig[k], (dict, list)):
            v = _clean_signal_value(sig[k])
            if v is not None:
                return v
    return None


def _default_plain(decision):
    tac = decision.get("tactical") or {}
    score = tac.get("score")
    score_s = f"{score:+.2f}" if isinstance(score, (int, float)) else "n/a"
    session = decision.get("session") or "regular"
    orders = decision.get("orders") or []
    reasons = decision.get("reasons") or []
    stop_hit = decision.get("stop_hit")
    reason_blob = " ".join(str(r) for r in reasons).lower()
    if stop_hit:
        sp = tac.get("stop_pct")
        stop_s = f"{sp}% " if isinstance(sp, (int, float)) else ""
        return f"Exiting {stop_hit} after the {stop_s}stop was hit (tactical score {score_s})."
    if orders and ("take-profit" in reason_blob or "trim" in reason_blob or any(o.get("take_profit") for o in orders)):
        sym = orders[0].get("symbol") or tac.get("current") or "the position"
        tp = tac.get("take_profit_pct")
        tp_s = f"{tp}% " if isinstance(tp, (int, float)) else ""
        return f"Trimming {sym} at the {tp_s}take-profit (tactical score {score_s})."
    if orders:
        o = orders[0]
        side = (o.get("side") or "").lower()
        sym = o.get("symbol") or "TQQQ"
        verb = "Buying" if side == "buy" else "Selling"
        extra = " This is the forced end-of-day minimum trade." if o.get("forced") else ""
        if side == "buy":
            return f"{verb} {sym} in the {session} session because the tactical score is {score_s}.{extra}"
        return f"{verb} {sym} in the {session} session (tactical score {score_s}).{extra}"
    target = decision.get("target") or "CASH"
    return f"No new order: target is {target} with a tactical score of {score_s} in the {session} session."


def _default_reason(decision):
    tac = decision.get("tactical") or {}
    parts = []
    if isinstance(tac.get("score"), (int, float)):
        parts.append(f"score {tac['score']:+.3f}")
    flags = tac.get("flags") or []
    if flags:
        # flags are short technical tokens (e.g. sqqq_high_fear); drop forbidden ones
        kept = [f for f in flags if isinstance(f, str) and not key_is_forbidden(f)]
        if kept:
            parts.append("flags " + ",".join(kept[:6]))
    for r in decision.get("reasons") or []:
        cleaned = _clean_text(r, 160)
        if cleaned:
            parts.append(cleaned)
        if len(parts) >= 4:
            break
    return _clean_text("; ".join(parts), MAX_REASON) if parts else None


def why_draft(decision, plain=None, reason=None, news=None):
    """Build a ready-made why object from a decide() result (or a similar dict).

    Always includes score (when present) and up to 12 compact signal keys.
    Does not copy account, cash, buying power, or equity. Optional `plain`,
    `reason`, and `news` override the generated defaults. The result is already
    sanitized and can be passed straight to `guard.py record --why`.
    """
    decision = decision or {}
    tac = decision.get("tactical") or {}
    research = tac.get("research") or decision.get("research") or {}

    signals = {}
    if research:
        bias = research.get("bias")
        word = _BIAS_WORD.get(bias, _BIAS_WORD.get(str(bias).lower() if bias is not None else None))
        if word:
            signals["research_bias"] = word
        if research.get("confidence") is not None:
            try:
                signals["research_conf"] = round(float(research["confidence"]), 4)
            except (TypeError, ValueError):
                pass
    if tac.get("stop_pct") is not None:
        try:
            signals["stop_pct"] = round(float(tac["stop_pct"]), 4)
        except (TypeError, ValueError):
            pass
    if tac.get("take_profit_pct") is not None:
        try:
            signals["tp_pct"] = round(float(tac["take_profit_pct"]), 4)
        except (TypeError, ValueError):
            pass
    flags = tac.get("flags") or []
    if flags:
        kept = [f for f in flags if isinstance(f, str) and not key_is_forbidden(f)]
        if kept:
            signals["flags"] = ",".join(kept[:6])[:MAX_SIGNAL_VAL]

    ctxd = decision.get("context") or {}
    for k in CONTEXT_PRIORITY:
        if len(signals) >= MAX_SIGNALS:
            break
        v = _clean_signal_value(ctxd.get(k)) if isinstance(ctxd, dict) else None
        if v is not None:
            signals[k] = v

    by = {}
    for s in decision.get("signals") or []:
        if isinstance(s, dict) and s.get("name"):
            by[s["name"]] = s
    for name in SIGNAL_PRIORITY:
        if len(signals) >= MAX_SIGNALS:
            break
        if name in by:
            val = _signal_compact(by[name])
            if val is not None:
                signals[name] = val

    if news is None:
        news = research.get("headlines") or research.get("news") or decision.get("news")

    draft = {
        "plain": plain if plain is not None else _default_plain(decision),
        "reason": reason if reason is not None else _default_reason(decision),
        "score": tac.get("score"),
        "signals": signals,
        "news": news or [],
    }
    return sanitize_why(draft)


def load_why_json(s, from_file=False):
    """Parse a why argument. `s` is JSON text, or `@path` when from_file is False.
    Returns (obj, err) where err is a usage message or None. obj may still need
    sanitize_why (caller does that)."""
    if s is None:
        return None, None
    raw = s
    if not from_file and isinstance(s, str) and s.startswith("@"):
        path = s[1:]
        try:
            with open(path) as f:
                raw = f.read()
        except OSError as e:
            return None, f"USAGE: cannot read --why file {path}: {e}"
    if from_file:
        try:
            with open(s) as f:
                raw = f.read()
        except OSError as e:
            return None, f"USAGE: cannot read --why-file {s}: {e}"
    if isinstance(raw, (dict, list)):
        return raw, None
    raw = (raw or "").strip()
    if not raw:
        return None, None
    try:
        return json.loads(raw), None
    except json.JSONDecodeError as e:
        return None, f"USAGE: --why is not valid JSON: {e}"


DEFAULT_BRIEF_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "research", "latest.json")


def sanitize_context(ctx):
    """Keep only known numeric/short-text market-context keys (+ short lists of event/earnings strings)."""
    out = {}
    if not isinstance(ctx, dict):
        return out
    for k in CONTEXT_KEYS:
        v = _clean_signal_value(ctx.get(k))
        if v is not None:
            out[k] = v
    for k in ("next_usd_high_events", "megacap_earnings", "events_missing_from_events_json"):
        vals = ctx.get(k)
        if isinstance(vals, (list, tuple)):
            kept = [c for c in (_clean_text(x, 80) for x in vals[:6]) if c]
            if kept:
                out[k] = kept
    return out


def auto_context():
    """Current sources.py snapshot (cached; never raises) for save_research_brief(context="auto")."""
    try:
        import sources
        c = sources.load()
        out = sources.compact(c)
        out.pop("headlines", None)
        miss = sources.events_missing(c)
        if miss:
            out["events_missing_from_events_json"] = miss
        return out
    except Exception:
        return {}


def save_research_brief(bias, confidence, updated, headlines=None, path=DEFAULT_BRIEF_PATH, context=None):
    """Write research/latest.json (bias, confidence, updated, headlines).

    The hourly research routine should call this (or write the same shape itself)
    so 5-minute runs can cite the headlines the brief relied on. Optional
    `context` = market snapshot (e.g. `signals.market_context()`), sanitized to
    known keys. No account numbers, cash, buying power, or equity.
    """
    if path is None:
        raise ValueError("path is required")
    word = _BIAS_WORD.get(bias, _BIAS_WORD.get(str(bias).lower() if bias is not None else None))
    if not word:
        raise ValueError("bias must be bullish, bearish, or neutral (or +1/-1/0)")
    try:
        conf = max(0.0, min(1.0, float(confidence)))
    except (TypeError, ValueError) as e:
        raise ValueError("confidence must be a number") from e
    tm = _clean_time(updated)
    if not tm:
        raise ValueError("updated must be an ISO datetime with a timezone offset")
    rec = {"bias": word, "confidence": conf, "updated": tm, "headlines": sanitize_news(headlines or [])}
    if isinstance(context, str) and context == "auto":
        context = auto_context()
    if context:
        c = sanitize_context(context)
        if c:
            rec["context"] = c
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(rec, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)
    return rec
