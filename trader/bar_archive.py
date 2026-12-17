#!/usr/bin/env python3
"""Persistent, append-only local bar archive for /workspace/trader.

Yahoo Finance only serves ~60 days of 15-minute bars and ~5-7 days of 5-minute bars.
Without archiving to disk, older sessions disappear as time rolls forward.

This module maintains /workspace/trader/data_archive/ using gzip-compressed CSVs:
  data_archive/daily/<sym>.csv.gz            Daily OHLCV (QQQ, TQQQ, SQQQ, VIX, VIX3M, NQ=F, ES=F, leaders, ...)
  data_archive/intra_15m/<sym>.csv.gz        15m RTH OHLCV (QQQ, TQQQ, SQQQ, plus VIX/futures if available)
  data_archive/intra_15m_leaders/<sym>.csv.gz 15m RTH OHLCV for mega-cap leaders + SMH
  data_archive/intra_5m/<sym>.csv.gz         5m RTH OHLCV (QQQ, TQQQ, SQQQ)
  data_archive/intra_5m_ext/<sym>.csv.gz     5m extended-hours OHLCV (QQQ, TQQQ, SQQQ)
  data_archive/macro/cboe_<series>.csv.gz    Cboe daily vol series
  data_archive/macro/fred_<series>.csv.gz    FRED macro series
  data_archive/macro/dix.csv.gz              SqueezeMetrics DIX/GEX
  data_archive/manifest.json                 Summary of archived ranges, row counts, and sync times

All merges are strictly append-only (union on timestamp index, keep="last" on overlapping
bars so finalized bars update while older bars outside Yahoo's rolling window are never lost).
"""
import argparse
import datetime as dt
import glob as glob_mod
import json
import os
import sys
import warnings
from zoneinfo import ZoneInfo

warnings.filterwarnings("ignore")
import pandas as pd

BASE = os.path.dirname(os.path.abspath(__file__))
CACHE_DIR = os.path.join(BASE, "data_cache")
ARCHIVE_DIR = os.path.join(BASE, "data_archive")
ET = ZoneInfo("America/New_York")
ET_STR = "America/New_York"

OHLCV_COLS = ["Open", "High", "Low", "Close", "Volume"]

DAILY_SYMS = [
    "QQQ", "TQQQ", "SQQQ", "^VIX", "^VIX3M", "^VXN", "NQ=F", "ES=F",
    "^TNX", "DX-Y.NYB", "SMH", "HYG", "IEF",
    "NVDA", "MSFT", "AAPL", "AMZN", "META", "GOOGL", "AVGO", "TSLA",
]
INTRA_CORE_SYMS = ["QQQ", "TQQQ", "SQQQ"]
INTRA_EXTRA_SYMS = ["^VIX", "NQ=F", "ES=F"]
LEADERS_SYMS = ["NVDA", "MSFT", "AAPL", "AMZN", "META", "GOOGL", "AVGO", "TSLA", "SMH"]

DATASETS_PKL = [
    ("daily", "daily.pkl", False),
    ("intra_15m", "intra_15m.pkl", True),
    ("intra_15m_leaders", "intra_15m_leaders.pkl", True),
    ("intra_5m", "intra_5m.pkl", True),
    ("intra_5m_ext", "intra_5m_ext.pkl", True),
]


def encode_symbol(sym: str) -> str:
    return sym.replace("^", "__CARET__").replace("=", "__EQ__").replace("/", "__SLASH__")


def decode_symbol(name: str) -> str:
    if name.endswith(".csv.gz"):
        name = name[:-7]
    return name.replace("__CARET__", "^").replace("__EQ__", "=").replace("__SLASH__", "/")


def normalize_index(df: pd.DataFrame, intraday: bool) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(columns=OHLCV_COLS)
    out = df.copy()
    if intraday:
        idx = pd.to_datetime(out.index, utc=True).tz_convert(ET_STR)
    else:
        idx = pd.to_datetime(out.index)
        if idx.tz is not None:
            idx = idx.tz_convert(ET_STR).tz_localize(None)
        idx = idx.normalize()
    out.index = idx
    out.index.name = "timestamp"
    cols = [c for c in OHLCV_COLS if c in out.columns]
    out = out[cols].apply(pd.to_numeric, errors="coerce")
    out = out.dropna(how="all")
    out = out[~out.index.duplicated(keep="last")].sort_index()
    return out


def merge_frames(existing: pd.DataFrame | None, incoming: pd.DataFrame | None, intraday: bool) -> pd.DataFrame:
    """Append-only union merge: keeps all historical timestamps from existing, updates overlaps with incoming."""
    a = normalize_index(existing, intraday) if existing is not None and not existing.empty else pd.DataFrame(columns=OHLCV_COLS)
    b = normalize_index(incoming, intraday) if incoming is not None and not incoming.empty else pd.DataFrame(columns=OHLCV_COLS)
    if a.empty:
        return b
    if b.empty:
        return a
    combined = pd.concat([a, b], axis=0)
    combined = combined[~combined.index.duplicated(keep="last")].sort_index()
    return combined


def read_bar_file(path: str, intraday: bool) -> pd.DataFrame:
    if not os.path.exists(path):
        return pd.DataFrame(columns=OHLCV_COLS)
    df = pd.read_csv(path, index_col=0)
    return normalize_index(df, intraday)


def write_bar_file(path: str, df: pd.DataFrame) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp.{os.getpid()}"
    df.to_csv(tmp, compression="gzip")
    os.replace(tmp, path)


def read_series_file(path: str) -> pd.Series:
    if not os.path.exists(path):
        return pd.Series(dtype=float)
    df = pd.read_csv(path, index_col=0)
    if df.empty:
        return pd.Series(dtype=float)
    s = pd.to_numeric(df.iloc[:, 0], errors="coerce").dropna()
    idx = pd.to_datetime(s.index)
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    s.index = idx.normalize()
    s = s[~s.index.duplicated(keep="last")].sort_index()
    return s


def write_series_file(path: str, s: pd.Series, name: str = "value") -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp.{os.getpid()}"
    df = s.to_frame(name=name)
    df.index.name = "date"
    df.to_csv(tmp, compression="gzip")
    os.replace(tmp, path)


def merge_series(existing: pd.Series | None, incoming: pd.Series | None) -> pd.Series:
    parts = []
    for s in (existing, incoming):
        if s is not None and len(s):
            s2 = pd.to_numeric(s, errors="coerce").dropna()
            idx = pd.to_datetime(s2.index)
            if idx.tz is not None:
                idx = idx.tz_localize(None)
            s2.index = idx.normalize()
            parts.append(s2)
    if not parts:
        return pd.Series(dtype=float)
    out = pd.concat(parts)
    out = out[~out.index.duplicated(keep="last")].sort_index()
    return out


def _split_ohlcv_dict(d: dict | None) -> dict[str, pd.DataFrame]:
    if not d or "Close" not in d:
        return {}
    out = {}
    for sym in d["Close"].columns:
        cols = {}
        for f in OHLCV_COLS:
            if f in d and sym in d[f]:
                cols[f] = d[f][sym]
        if cols:
            df = pd.DataFrame(cols).dropna(how="all")
            if not df.empty:
                out[str(sym)] = df
    return out


def import_cache_dir(cache_dir: str, archive_dir: str = ARCHIVE_DIR) -> dict:
    """Merge all .pkl files from a data_cache directory into data_archive (append-only)."""
    stats = {}
    if not os.path.isdir(cache_dir):
        return stats

    for ds_name, pkl_name, intraday in DATASETS_PKL:
        pkl_path = os.path.join(cache_dir, pkl_name)
        if not os.path.exists(pkl_path):
            continue
        try:
            raw = pd.read_pickle(pkl_path)
        except Exception:
            continue
        by_sym = _split_ohlcv_dict(raw)
        ds_dir = os.path.join(archive_dir, ds_name)
        added_rows = 0
        for sym, df in by_sym.items():
            fpath = os.path.join(ds_dir, f"{encode_symbol(sym)}.csv.gz")
            ex = read_bar_file(fpath, intraday)
            before = len(ex)
            merged = merge_frames(ex, df, intraday)
            if len(merged) > 0:
                write_bar_file(fpath, merged)
                added_rows += max(0, len(merged) - before)
        stats[ds_name] = {"symbols": len(by_sym), "new_rows": added_rows}

    # Macro series: cboe.pkl, fred.pkl, dix.pkl
    macro_dir = os.path.join(archive_dir, "macro")
    for prefix, pkl_name in [("cboe", "cboe.pkl"), ("fred", "fred.pkl")]:
        pkl_path = os.path.join(cache_dir, pkl_name)
        if not os.path.exists(pkl_path):
            continue
        try:
            raw = pd.read_pickle(pkl_path)
        except Exception:
            continue
        if isinstance(raw, dict):
            for k, s in raw.items():
                if isinstance(s, pd.Series) and len(s):
                    fpath = os.path.join(macro_dir, f"{prefix}_{encode_symbol(str(k))}.csv.gz")
                    ex = read_series_file(fpath)
                    merged = merge_series(ex, s)
                    if len(merged):
                        write_series_file(fpath, merged, name=str(k))

    dix_path = os.path.join(cache_dir, "dix.pkl")
    if os.path.exists(dix_path):
        try:
            dix = pd.read_pickle(dix_path)
            if isinstance(dix, pd.DataFrame) and not dix.empty:
                fpath = os.path.join(macro_dir, "dix.csv.gz")
                if os.path.exists(fpath):
                    ex = pd.read_csv(fpath, index_col=0)
                    ex.index = pd.to_datetime(ex.index).normalize()
                else:
                    ex = pd.DataFrame()
                inc = dix.copy()
                inc.index = pd.to_datetime(inc.index)
                if inc.index.tz is not None:
                    inc.index = inc.index.tz_localize(None)
                inc.index = inc.index.normalize()
                merged = pd.concat([ex, inc], axis=0) if not ex.empty else inc
                merged = merged[~merged.index.duplicated(keep="last")].sort_index()
                os.makedirs(macro_dir, exist_ok=True)
                tmp = f"{fpath}.tmp.{os.getpid()}"
                merged.to_csv(tmp, compression="gzip")
                os.replace(tmp, fpath)
        except Exception:
            pass

    return stats


def _yf_download_by_sym(symbols: list[str], period: str, interval: str, prepost: bool = False) -> dict[str, pd.DataFrame]:
    import yfinance as yf
    out = {}
    if not symbols:
        return out
    try:
        df = yf.download(
            symbols,
            period=period,
            interval=interval,
            auto_adjust=(interval == "1d"),
            prepost=prepost,
            progress=False,
            group_by="column",
            threads=True,
        )
    except Exception:
        return out
    if df is None or df.empty:
        return out
    if isinstance(df.columns, pd.MultiIndex):
        for sym in symbols:
            cols = {}
            for f in OHLCV_COLS:
                if (f, sym) in df.columns:
                    cols[f] = df[(f, sym)]
            if cols:
                sub = pd.DataFrame(cols).dropna(how="all")
                if not sub.empty:
                    out[sym] = sub
    else:
        # Single symbol response
        cols = {f: df[f] for f in OHLCV_COLS if f in df.columns}
        if cols:
            sub = pd.DataFrame(cols).dropna(how="all")
            if not sub.empty:
                out[symbols[0]] = sub
    return out


def fetch_yfinance_into_archive(archive_dir: str = ARCHIVE_DIR) -> dict:
    """Pull fresh Yahoo Finance bars (daily, 15m, 15m leaders, 5m, 5m ext) and merge append-only."""
    jobs = [
        ("daily", DAILY_SYMS, "3y", "1d", False, False),
        ("intra_15m", INTRA_CORE_SYMS + INTRA_EXTRA_SYMS, "60d", "15m", False, True),
        ("intra_15m_leaders", LEADERS_SYMS, "60d", "15m", False, True),
        ("intra_5m", INTRA_CORE_SYMS, "5d", "5m", False, True),
        ("intra_5m_ext", INTRA_CORE_SYMS, "5d", "5m", True, True),
    ]
    report = {}
    for ds_name, syms, period, interval, prepost, intraday in jobs:
        fetched = _yf_download_by_sym(syms, period=period, interval=interval, prepost=prepost)
        ds_dir = os.path.join(archive_dir, ds_name)
        new_rows = 0
        for sym, df in fetched.items():
            fpath = os.path.join(ds_dir, f"{encode_symbol(sym)}.csv.gz")
            ex = read_bar_file(fpath, intraday)
            before = len(ex)
            merged = merge_frames(ex, df, intraday)
            if len(merged):
                write_bar_file(fpath, merged)
                new_rows += max(0, len(merged) - before)
        report[ds_name] = {"fetched_symbols": len(fetched), "new_rows": new_rows}
    return report


def build_manifest(archive_dir: str = ARCHIVE_DIR) -> dict:
    manifest = {
        "synced_at": dt.datetime.now(ET).isoformat(),
        "datasets": {},
        "macro": {},
    }
    for ds_name, _, intraday in DATASETS_PKL:
        ds_dir = os.path.join(archive_dir, ds_name)
        if not os.path.isdir(ds_dir):
            continue
        syms_info = {}
        all_days = set()
        for fn in sorted(os.listdir(ds_dir)):
            if not fn.endswith(".csv.gz"):
                continue
            sym = decode_symbol(fn)
            df = read_bar_file(os.path.join(ds_dir, fn), intraday)
            if df.empty:
                continue
            days = sorted({t.date() for t in df.index})
            if sym in ("QQQ", "TQQQ", "SQQQ") or ds_name == "intra_15m_leaders":
                all_days.update(days)
            syms_info[sym] = {
                "rows": int(len(df)),
                "sessions": len(days),
                "first": str(days[0]),
                "last": str(days[-1]),
            }
        sorted_days = sorted(all_days)
        manifest["datasets"][ds_name] = {
            "symbol_count": len(syms_info),
            "sessions": len(sorted_days),
            "first": str(sorted_days[0]) if sorted_days else None,
            "last": str(sorted_days[-1]) if sorted_days else None,
            "symbols": syms_info,
        }

    macro_dir = os.path.join(archive_dir, "macro")
    if os.path.isdir(macro_dir):
        for fn in sorted(os.listdir(macro_dir)):
            if not fn.endswith(".csv.gz"):
                continue
            key = fn[:-7]
            p = os.path.join(macro_dir, fn)
            if key == "dix":
                df = pd.read_csv(p, index_col=0)
                manifest["macro"]["dix"] = {
                    "rows": int(len(df)),
                    "first": str(df.index.min())[:10] if len(df) else None,
                    "last": str(df.index.max())[:10] if len(df) else None,
                }
            else:
                s = read_series_file(p)
                manifest["macro"][key] = {
                    "rows": int(len(s)),
                    "first": str(s.index.min().date()) if len(s) else None,
                    "last": str(s.index.max().date()) if len(s) else None,
                }

    os.makedirs(archive_dir, exist_ok=True)
    mpath = os.path.join(archive_dir, "manifest.json")
    tmp = f"{mpath}.tmp.{os.getpid()}"
    with open(tmp, "w") as f:
        json.dump(manifest, f, indent=2)
    os.replace(tmp, mpath)
    return manifest


def sync_bars(
    archive_dir: str = ARCHIVE_DIR,
    cache_dir: str = CACHE_DIR,
    fetch: bool = False,
    include_backups: bool = False,
    backup_glob: str = "/workspace/trader-backup-*/data_cache",
) -> dict:
    """Sync historical bars into the persistent append-only archive.

    Order of merge (oldest -> newest so freshest bars win on overlap):
      1. Optional historical backup caches (sorted chronologically)
      2. Current data_cache/
      3. Optional live Yahoo Finance fetch
    """
    os.makedirs(archive_dir, exist_ok=True)
    summary = {"backups_imported": 0, "cache_imported": False, "yf_fetched": False}

    if include_backups:
        bdirs = sorted(glob_mod.glob(backup_glob))
        dev_cache = "/workspace/trader-dev/data_cache"
        if os.path.isdir(dev_cache) and dev_cache not in bdirs:
            bdirs.insert(0, dev_cache)
        for bd in bdirs:
            import_cache_dir(bd, archive_dir)
            summary["backups_imported"] += 1

    if cache_dir and os.path.isdir(cache_dir):
        summary["cache_stats"] = import_cache_dir(cache_dir, archive_dir)
        summary["cache_imported"] = True

    if fetch:
        summary["yf_stats"] = fetch_yfinance_into_archive(archive_dir)
        summary["yf_fetched"] = True

    manifest = build_manifest(archive_dir)
    summary["manifest"] = manifest
    return summary


def _rth_filter(bars: dict[str, pd.DataFrame] | None) -> dict[str, pd.DataFrame] | None:
    if not bars:
        return bars
    out = {}
    for sym, df in bars.items():
        if df is None or df.empty:
            out[sym] = df
            continue
        t = df.index.time
        mask = (t >= dt.time(9, 30)) & (t < dt.time(16, 0))
        out[sym] = df.loc[mask]
    return out


def load_archive(archive_dir: str = ARCHIVE_DIR, cache_dir: str | None = CACHE_DIR) -> dict:
    """Load the full archived dataset in the exact dict shape expected by signals.py / backtest.py.

    If cache_dir exists, merges any newer unsynced bars from data_cache/ in memory on top of the archive.
    """
    def load_ds(ds_name: str, pkl_name: str, intraday: bool, syms_filter: list[str] | None = None) -> dict[str, pd.DataFrame]:
        out: dict[str, pd.DataFrame] = {}
        ds_dir = os.path.join(archive_dir, ds_name)
        if os.path.isdir(ds_dir):
            for fn in sorted(os.listdir(ds_dir)):
                if not fn.endswith(".csv.gz"):
                    continue
                sym = decode_symbol(fn)
                if syms_filter and sym not in syms_filter:
                    continue
                df = read_bar_file(os.path.join(ds_dir, fn), intraday)
                if not df.empty:
                    out[sym] = df
        if cache_dir:
            pkl_path = os.path.join(cache_dir, pkl_name)
            if os.path.exists(pkl_path):
                try:
                    raw = pd.read_pickle(pkl_path)
                    for sym, df in _split_ohlcv_dict(raw).items():
                        if syms_filter and sym not in syms_filter:
                            continue
                        out[sym] = merge_frames(out.get(sym), df, intraday)
                except Exception:
                    pass
        return out

    daily_by_sym = load_ds("daily", "daily.pkl", False)
    daily_close = pd.DataFrame({sym: df["Close"] for sym, df in daily_by_sym.items() if "Close" in df.columns}).sort_index()

    bars15 = _rth_filter(load_ds("intra_15m", "intra_15m.pkl", True, syms_filter=INTRA_CORE_SYMS))
    bars5 = _rth_filter(load_ds("intra_5m", "intra_5m.pkl", True, syms_filter=INTRA_CORE_SYMS))
    bars5_ext = load_ds("intra_5m_ext", "intra_5m_ext.pkl", True, syms_filter=INTRA_CORE_SYMS)
    leaders15 = _rth_filter(load_ds("intra_15m_leaders", "intra_15m_leaders.pkl", True))

    macro_dir = os.path.join(archive_dir, "macro")
    cboe, fred = {}, {}
    if os.path.isdir(macro_dir):
        for fn in sorted(os.listdir(macro_dir)):
            if not fn.endswith(".csv.gz"):
                continue
            p = os.path.join(macro_dir, fn)
            if fn.startswith("cboe_"):
                k = decode_symbol(fn[5:])
                cboe[k] = read_series_file(p)
            elif fn.startswith("fred_"):
                k = decode_symbol(fn[5:])
                fred[k] = read_series_file(p)

    # Merge any fresher macro data from cache_dir in memory
    if cache_dir:
        for target, pkl_name in [(cboe, "cboe.pkl"), (fred, "fred.pkl")]:
            p = os.path.join(cache_dir, pkl_name)
            if os.path.exists(p):
                try:
                    raw = pd.read_pickle(p)
                    if isinstance(raw, dict):
                        for k, s in raw.items():
                            if isinstance(s, pd.Series) and len(s):
                                target[k] = merge_series(target.get(k), s)
                except Exception:
                    pass

    dix = None
    dix_arc = os.path.join(macro_dir, "dix.csv.gz")
    if os.path.exists(dix_arc):
        dix = pd.read_csv(dix_arc, index_col=0)
        dix.index = pd.to_datetime(dix.index).normalize()
    if cache_dir and os.path.exists(os.path.join(cache_dir, "dix.pkl")):
        try:
            inc = pd.read_pickle(os.path.join(cache_dir, "dix.pkl"))
            if isinstance(inc, pd.DataFrame) and not inc.empty:
                inc = inc.copy()
                inc.index = pd.to_datetime(inc.index)
                if inc.index.tz is not None:
                    inc.index = inc.index.tz_localize(None)
                inc.index = inc.index.normalize()
                dix = pd.concat([dix, inc], axis=0) if dix is not None and not dix.empty else inc
                dix = dix[~dix.index.duplicated(keep="last")].sort_index()
        except Exception:
            pass

    return dict(
        daily_close=daily_close,
        bars15=bars15 or None,
        bars5=bars5 or None,
        bars15_ext=None,
        bars5_ext=bars5_ext or None,
        leaders15=leaders15 or None,
        cboe=cboe or None,
        fred=fred or None,
        dix=dix,
    )


def format_manifest(manifest: dict) -> str:
    lines = [f"Bar Archive synced_at: {manifest.get('synced_at')}"]
    for ds_name, info in manifest.get("datasets", {}).items():
        lines.append(
            f"  {ds_name:18s}: {info['sessions']:3d} sessions ({info['first']} -> {info['last']}), "
            f"{info['symbol_count']} symbols"
        )
    if manifest.get("macro"):
        lines.append(f"  macro             : {len(manifest['macro'])} series archived")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description="Sync persistent append-only market bar archive.")
    ap.add_argument("--fetch", action="store_true", help="Also fetch fresh bars from Yahoo Finance")
    ap.add_argument("--bootstrap-backups", action="store_true", help="Ingest historical /workspace/trader-backup-*/data_cache directories")
    ap.add_argument("--archive-dir", default=ARCHIVE_DIR)
    ap.add_argument("--cache-dir", default=CACHE_DIR)
    ap.add_argument("--json", action="store_true", help="Print manifest as JSON")
    args = ap.parse_args()

    res = sync_bars(
        archive_dir=args.archive_dir,
        cache_dir=args.cache_dir,
        fetch=args.fetch,
        include_backups=args.bootstrap_backups,
    )
    if args.json:
        print(json.dumps(res["manifest"], indent=2))
    else:
        print(format_manifest(res["manifest"]))


if __name__ == "__main__":
    main()
