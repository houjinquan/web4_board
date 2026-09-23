"""Build options tab cache from web4_option bars + Yahoo OHLC."""

from __future__ import annotations

import json
import math
import os
import sys
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator
from zoneinfo import ZoneInfo

import pandas as pd

from config import PROJECT_ROOT, Settings, load_settings
from ingest.yahoo import fetch_yahoo_ohlc
from metrics.series import chart_range_codes, slice_bars_by_range
from metrics.strategy1 import compute_strategy1, donchian_upper_lower, true_atr

GEOMETRY_DAILY_KEYS = [
    "price_state",
    "price_state_days",
    "price_atr_down",
    "price_atr_up",
    "narrative",
    "price_move_5d_atr",
    "price_move_5d_ok",
]

OPTION_TICKERS = ["QQQ", "SPY", "USAR", "MP", "RKLB"]
DEFAULT_OPTION_TICKER = "QQQ"
DONCHIAN_N = 20

DAILY_FEATURE_KEYS = [
    "signal",
    "patterns",
    "score",
    "reason_cn",
    "VolPCR",
    "OIPCR",
    "VolMed5_Pctile",
    "OIMed5_Pctile",
    "OI_Vol_Div5_Rel",
    "OIPCR_JumpPct",
    "Vol_OI_GapPct",
    "PCR_AbsDiff_Pctile",
    "VolPCR_Pctile",
    "PricePctileToDate",
    "Ret20",
    "DownDays5",
    "DistFrom20HighPct",
    "Range20Pctile",
    "BothOI_UpDays5",
    "CallOI_UpDays3",
    "CallOI_ChgMean3",
]

_OPTION_PKG_PREFIXES = (
    "config",
    "storage",
    "features",
    "strategy",
    "patterns",
    "preprocess",
    "ingest",
    "validation",
    "labels",
    "report",
    "backtest",
)


def default_option_root() -> Path:
    env = os.environ.get("WEB4_OPTION_ROOT", "").strip()
    if env:
        return Path(env).expanduser().resolve()
    return (PROJECT_ROOT.parent / "web4_option").resolve()


def build_vol_proxy_bars(aligned: pd.DataFrame, atr_n: int) -> pd.DataFrame:
    high = aligned["high"].astype(float)
    low = aligned["low"].astype(float)
    close = aligned["close"].astype(float)
    atr = true_atr(high, low, close, atr_n)
    return pd.DataFrame(
        {
            "date": pd.to_datetime(aligned["Date"]).dt.normalize(),
            "underlying_open": aligned["open"].astype(float),
            "underlying_high": high,
            "underlying_low": low,
            "underlying_close": close,
            "vol_close": atr,
            "vol_high": atr,
            "vol_low": atr,
        }
    )


def attach_strategy1_geometry(aligned: pd.DataFrame, settings: Settings) -> pd.DataFrame:
    work = aligned.copy()
    atr_n = int(settings.strategy1.atr_n)
    bars = build_vol_proxy_bars(work, atr_n)
    s1 = compute_strategy1(bars, settings)
    geo = pd.DataFrame({"Date": pd.to_datetime(s1["dates"])})
    for key in GEOMETRY_DAILY_KEYS:
        geo[key] = s1["daily"][key]
    work["Date"] = pd.to_datetime(work["Date"]).dt.normalize()
    geo["Date"] = pd.to_datetime(geo["Date"]).dt.normalize()
    out = work.merge(geo, on="Date", how="left")
    return out


@contextmanager
def web4_option_path(option_root: Path) -> Iterator[None]:
    """Temporarily prefer web4_option packages over board ``config``/``storage``/``ingest``."""
    root = str(option_root.resolve())
    saved = {
        key: sys.modules.pop(key)
        for key in list(sys.modules)
        if any(key == prefix or key.startswith(prefix + ".") for prefix in _OPTION_PKG_PREFIXES)
    }
    inserted = False
    if root not in sys.path:
        sys.path.insert(0, root)
        inserted = True
    try:
        yield
    finally:
        for key in list(sys.modules):
            if any(key == prefix or key.startswith(prefix + ".") for prefix in _OPTION_PKG_PREFIXES):
                sys.modules.pop(key, None)
        if inserted:
            try:
                sys.path.remove(root)
            except ValueError:
                pass
        sys.modules.update(saved)


def _nullable_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def _nullable_str(value: Any) -> str | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    text = str(value)
    return text if text else None


def _tolist_float(series: pd.Series) -> list[float | None]:
    return [_nullable_float(v) for v in series]


def _tolist_str(series: pd.Series) -> list[str | None]:
    return [_nullable_str(v) for v in series]


def _signal_side(signal: str | None) -> str | None:
    if signal == "LONG_BIAS":
        return "long"
    if signal == "SHORT_BIAS":
        return "short"
    if signal == "WAIT_VOL":
        return "wait"
    return None


def load_option_frame(ticker: str, option_root: Path) -> pd.DataFrame:
    """Features + daily signals for one ticker (requires web4_option on path)."""
    with web4_option_path(option_root):
        from features.pipeline import load_features  # noqa: WPS433
        from strategy.signals import build_daily_signals  # noqa: WPS433

        features = load_features(ticker, data_root=option_root / "data")
        signals = build_daily_signals(features, ticker=ticker)
        merged = features.merge(signals, on="Date", how="left")
        merged["CallOI_ChgMean3"] = merged["CallOI_Chg"].rolling(3, min_periods=1).mean()
        return merged


def _align_with_yahoo(option_df: pd.DataFrame, ticker: str) -> pd.DataFrame:
    work = option_df.copy()
    work["Date"] = pd.to_datetime(work["Date"]).dt.normalize()
    start = (work["Date"].min() - pd.Timedelta(days=7)).strftime("%Y-%m-%d")
    yahoo = fetch_yahoo_ohlc(ticker, start=start)
    if yahoo.empty:
        raise RuntimeError(f"Yahoo OHLC empty for {ticker}")
    yahoo = yahoo.reset_index().rename(columns={"date": "Date"})
    yahoo["Date"] = pd.to_datetime(yahoo["Date"]).dt.normalize()
    joined = work.merge(yahoo, on="Date", how="inner", suffixes=("", "_yahoo"))
    if joined.empty:
        raise RuntimeError(f"No overlapping dates for {ticker}")
    joined = joined.sort_values("Date").reset_index(drop=True)
    upper, lower = donchian_upper_lower(
        joined["high"].astype(float),
        joined["low"].astype(float),
        DONCHIAN_N,
    )
    joined["donchian_upper"] = upper
    joined["donchian_lower"] = lower
    return joined


def _slice_payload(frame: pd.DataFrame, range_code: str, settings: Settings) -> dict:
    bars = frame.rename(columns={"Date": "date"})
    window = slice_bars_by_range(bars, range_code, settings)
    if window.empty:
        return {
            "dates": [],
            "ohlc": {"open": [], "high": [], "low": [], "close": []},
            "ohlc_available": False,
            "volume": [],
            "call_oi": [],
            "put_oi": [],
            "oi_pcr": [],
            "vol_pcr": [],
            "donchian_upper": [],
            "donchian_lower": [],
            "markers": [],
            "daily": {key: [] for key in DAILY_FEATURE_KEYS},
        }

    dates = [pd.Timestamp(d).strftime("%Y-%m-%d") for d in window["date"]]
    ohlc = {
        "open": _tolist_float(window["open"]),
        "high": _tolist_float(window["high"]),
        "low": _tolist_float(window["low"]),
        "close": _tolist_float(window["close"]),
    }
    markers: list[dict[str, str]] = []
    for _, row in window.iterrows():
        signal = _nullable_str(row.get("signal")) or "FLAT"
        side = _signal_side(signal)
        if not side:
            continue
        markers.append(
            {
                "date": pd.Timestamp(row["date"]).strftime("%Y-%m-%d"),
                "side": side,
                "signal": signal,
            }
        )

    daily: dict[str, list] = {}
    for key in DAILY_FEATURE_KEYS:
        if key in ("signal", "patterns", "reason_cn"):
            daily[key] = _tolist_str(window[key]) if key in window.columns else [None] * len(window)
        else:
            daily[key] = _tolist_float(window[key]) if key in window.columns else [None] * len(window)

    return {
        "dates": dates,
        "ohlc": ohlc,
        "ohlc_available": True,
        "volume": _tolist_float(window["volume"]),
        "call_oi": _tolist_float(window["Call OI"]),
        "put_oi": _tolist_float(window["Put OI"]),
        "oi_pcr": _tolist_float(window["OI Put-Call Ratio"]),
        "vol_pcr": _tolist_float(window["Option Volume Put-Call Ratio"]),
        "donchian_upper": _tolist_float(window["donchian_upper"]),
        "donchian_lower": _tolist_float(window["donchian_lower"]),
        "markers": markers,
        "daily": daily,
    }


def build_ticker_cache(
    ticker: str,
    option_root: Path | None = None,
    settings: Settings | None = None,
) -> dict:
    """Full cache document for one ticker (all chart ranges)."""
    settings = settings or load_settings()
    option_root = (option_root or default_option_root()).resolve()
    ticker = ticker.upper().strip()
    as_of = None
    source = "option+yahoo"
    missing = False
    series_by_range: dict[str, dict] = {}

    try:
        option_df = load_option_frame(ticker, option_root)
        aligned = _align_with_yahoo(option_df, ticker)
        as_of = pd.Timestamp(aligned["Date"].iloc[-1]).strftime("%Y-%m-%d")
        for range_code in chart_range_codes(settings):
            series_by_range[range_code] = _slice_payload(aligned, range_code, settings)
    except Exception as exc:  # noqa: BLE001
        missing = True
        source = f"error:{exc}"
        for range_code in chart_range_codes(settings):
            series_by_range[range_code] = _slice_payload(
                pd.DataFrame(
                    columns=[
                        "Date",
                        "open",
                        "high",
                        "low",
                        "close",
                        "volume",
                        "Call OI",
                        "Put OI",
                        "Option Volume Put-Call Ratio",
                        "donchian_upper",
                        "donchian_lower",
                        "signal",
                    ]
                ),
                range_code,
                settings,
            )

    return {
        "ticker": ticker,
        "as_of": as_of,
        "source": source,
        "missing": missing,
        "series_by_range": series_by_range,
    }


def write_options_cache(
    data_dir: Path,
    tickers: list[str] | None = None,
    option_root: Path | None = None,
    settings: Settings | None = None,
    *,
    summary_tickers: list[str] | None = None,
) -> dict:
    """Rebuild ``data/cache/options/`` per-ticker JSON + summary.

    ``tickers`` = which files to rebuild now.
    ``summary_tickers`` = chip list in summary (default full watchlist), so a
    partial rebuild after ingest does not drop other symbols from the UI.
    """
    settings = settings or load_settings()
    option_root = (option_root or default_option_root()).resolve()
    rebuild = [t.upper() for t in (tickers or OPTION_TICKERS)]
    listed = [t.upper() for t in (summary_tickers or OPTION_TICKERS)]
    out_dir = Path(data_dir) / "cache" / "options"
    out_dir.mkdir(parents=True, exist_ok=True)

    for ticker in rebuild:
        payload = build_ticker_cache(ticker, option_root=option_root, settings=settings)
        (out_dir / f"{ticker}.json").write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )

    missing: list[str] = []
    as_of_dates: list[str] = []
    for ticker in listed:
        path = out_dir / f"{ticker}.json"
        if not path.exists():
            missing.append(ticker)
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            missing.append(ticker)
            continue
        if payload.get("missing"):
            missing.append(ticker)
        elif payload.get("as_of"):
            as_of_dates.append(str(payload["as_of"]))

    summary = {
        "generated_at_bj": datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M:%S"),
        "default": DEFAULT_OPTION_TICKER,
        "tickers": listed,
        "as_of": max(as_of_dates) if as_of_dates else None,
        "missing": missing,
        "option_root": str(option_root),
        "rebuilt": rebuild,
    }
    (out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return summary
