"""Build options tab cache from web4_option stored parquet."""

from __future__ import annotations

import json
import logging
import math
import os
import sys
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator
from zoneinfo import ZoneInfo

_log = logging.getLogger(__name__)

import numpy as np
import pandas as pd

from config import PROJECT_ROOT, Settings, load_donchian, load_settings, load_turtle
from metrics.series import (
    _empty_donchian,
    _empty_turtle,
    _slice_donchian,
    _slice_turtle,
    chart_range_codes,
    range_window_bounds,
    slice_bars_by_range,
)
from strategy.donchian import compute_donchian
from strategy.turtle import compute_turtle
import strategy.p_v_link as board_p_v_link

compute_p_v_link = board_p_v_link.compute_p_v_link
donchian_upper_lower = board_p_v_link.donchian_upper_lower
true_atr = board_p_v_link.true_atr

GEOMETRY_DAILY_KEYS = [
    "price_state",
    "price_state_days",
    "price_atr_down",
    "price_atr_up",
    "narrative",
    "price_move_5d_atr",
    "price_move_5d_ok",
    "w_pct",
]

DEFAULT_OPTION_TICKER = "QQQ"
# Folder names under web4_option/data that must never become chip tickers.
_NON_TICKER_DATA_DIRS = frozenset({"inbox", "parquet", "oas_daily"})
_BLOCKED_OPTION_TICKERS = frozenset({"OAS_DAILY"})
DONCHIAN_N = 20
SIGNAL_KEYS = ["signal", "patterns", "score", "reason_cn"]
OPTION_PROFILES = ("p_option_link_v1", "p_option_link_v2")

DAILY_FEATURE_KEYS = [
    "VolPCR",
    "OIPCR",
    "VolMed5_L1",
    "VolMed5_L3",
    "OIMed5_L1",
    "OIMed5_L3",
    "VolPCR_L1",
    "VolPCR_L3",
    "OI_Vol_Div5_Rel",
    "OIPCR_JumpPct",
    "Vol_OI_GapPct",
    "PCRAbs_L1",
    "PCRAbs_L3",
    "Ret20",
    "DownDays5",
    "DistFrom20HighPct",
    "BothOI_UpDays5",
    "CallOI_UpDays3",
    "CallOI_ChgMean3",
    *GEOMETRY_DAILY_KEYS,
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


def _option_package_root(config_root: Path) -> Path:
    """Locate web4_option Python modules when config data lives in a test root."""
    if (config_root / "config" / "universe.py").is_file():
        return config_root
    return (PROJECT_ROOT.parent / "web4_option").resolve()


def load_option_watchlist(option_root: Path | None = None) -> list[str]:
    """Canonical option chips, validated against the configured market universe."""
    root = (option_root or default_option_root()).resolve()
    with web4_option_path(_option_package_root(root)):
        from config.universe import (  # noqa: WPS433
            assert_chips_subset,
            load_option_chips,
        )

        assert_chips_subset(root=root)
        return load_option_chips(root=root)


def option_price_universe_tickers(option_root: Path | None = None) -> list[str]:
    """Deduplicated market-union ticker list used for option price coverage."""
    root = (option_root or default_option_root()).resolve()
    with web4_option_path(_option_package_root(root)):
        from config.universe import resolve_markets  # noqa: WPS433

        return resolve_markets("all", root=root)


def list_stored_option_tickers(option_root: Path | None = None) -> list[str]:
    """标的目录或 parquet 里实际存在的期权代码，按字母序。"""
    root = (option_root or default_option_root()).resolve()
    data_root = root / "data"
    if not data_root.is_dir():
        return []
    try:
        with web4_option_path(root):
            from config.tickers import discover_stored_tickers  # noqa: WPS433

            return [
                sym for sym in discover_stored_tickers(data_root)
                if str(sym).upper() not in _BLOCKED_OPTION_TICKERS
            ]
    except Exception:  # noqa: BLE001
        _log.warning("discover_stored_tickers failed; scanning %s locally", data_root, exc_info=True)
    tickers: set[str] = set()
    parquet_dir = data_root / "parquet"
    if parquet_dir.is_dir():
        for path in parquet_dir.glob("*.parquet"):
            sym = path.stem.upper()
            if sym not in _BLOCKED_OPTION_TICKERS:
                tickers.add(sym)
    for folder in data_root.iterdir():
        if (
            folder.is_dir()
            and folder.name not in _NON_TICKER_DATA_DIRS
            and not folder.name.startswith(".")
        ):
            sym = folder.name.upper()
            if sym not in _BLOCKED_OPTION_TICKERS:
                tickers.add(sym)
    return sorted(tickers)


def option_chip_tickers(option_root: Path | None = None) -> list[str]:
    """子标签名单：严格按 option_chips.json 顺序（含尚无本地数据的标的）。"""
    return load_option_watchlist(option_root)


def option_default_ticker(tickers: list[str]) -> str:
    if DEFAULT_OPTION_TICKER in tickers:
        return DEFAULT_OPTION_TICKER
    return tickers[0] if tickers else DEFAULT_OPTION_TICKER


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


def attach_p_v_link_geometry(aligned: pd.DataFrame, settings: Settings) -> pd.DataFrame:
    """用 ATR 冒充波动率列，让只有 OHLC 的表也能跑看板 P_V_LINK，再按日期左连接几何列。

    必须在 ``web4_option_path`` 上下文之外调用，否则 ``strategy`` 会解析到 option 包。
    """
    work = aligned.copy()
    atr_n = int(settings.p_v_link.atr_n)
    bars = build_vol_proxy_bars(work, atr_n)
    s1 = compute_p_v_link(bars, settings)
    geo = pd.DataFrame({"Date": pd.to_datetime(s1["dates"])})
    for key in GEOMETRY_DAILY_KEYS:
        geo[key] = s1["daily"][key]
    work["Date"] = pd.to_datetime(work["Date"]).dt.normalize()
    geo["Date"] = pd.to_datetime(geo["Date"]).dt.normalize()
    out = work.merge(geo, on="Date", how="left")
    return out


@contextmanager
def web4_option_path(option_root: Path) -> Iterator[None]:
    """Prefer web4_option packages over board same-named top-level packages.

    While active, ``strategy`` resolves to *option*'s package (see
    ``_OPTION_PKG_PREFIXES``). Board P_V_LINK must be imported and bound
    *before* entering this context (e.g. ``board_p_v_link`` above);
    never ``import strategy.p_v_link`` inside the ``with`` block.
    ``attach_p_v_link_geometry`` must run outside this context.
    """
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


def _nullable_value(value: Any) -> Any:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        if not math.isfinite(value):
            return None
        return float(value)
    if isinstance(value, str):
        return value if value else None
    return value


def _tolist_float(series: pd.Series) -> list[float | None]:
    return [_nullable_float(v) for v in series]


def _tolist_str(series: pd.Series) -> list[str | None]:
    return [_nullable_str(v) for v in series]


def _tolist_value(series: pd.Series) -> list[Any]:
    return [_nullable_value(v) for v in series]


def _signal_side(signal: str | None) -> str | None:
    if signal == "LONG_BIAS":
        return "long"
    if signal == "SHORT_BIAS":
        return "short"
    if signal == "WAIT_VOL":
        return "wait"
    return None


def _markers_from_signals(dates: list[str], signals: list[str | None]) -> list[dict[str, str]]:
    markers: list[dict[str, str]] = []
    for d, sig in zip(dates, signals):
        s = _nullable_str(sig) or "FLAT"
        side = _signal_side(s)
        if not side:
            continue
        markers.append(
            {
                "date": d,
                "side": side,
                "signal": s,
            }
        )
    return markers


def load_option_features(ticker: str, option_root: Path) -> pd.DataFrame:
    """Load preprocessed features without signals (requires web4_option on path)."""
    with web4_option_path(option_root):
        from features.pipeline import load_features  # noqa: WPS433

        features = load_features(ticker, data_root=option_root / "data")
        features["CallOI_ChgMean3"] = features["CallOI_Chg"].rolling(3, min_periods=1).mean()
        return features


load_option_frame = load_option_features


def _read_stored_frame(ticker: str, data_root: Path) -> pd.DataFrame:
    """Read the stored parquet frame for *ticker* from *data_root/parquet/*.

    Returns an empty DataFrame when the file does not exist.
    Delegates to web4_option's ``read_stored_frame`` when the package is
    importable; falls back to a direct pandas read otherwise.
    """
    try:
        with web4_option_path(default_option_root()):
            from storage.option_store import read_stored_frame  # noqa: WPS433
            return read_stored_frame(ticker, data_root)
    except Exception:  # noqa: BLE001
        _log.warning(
            "_read_stored_frame: web4_option read_stored_frame unavailable for %s; "
            "falling back to direct pandas read",
            ticker,
            exc_info=True,
        )
    # Fallback: read parquet directly
    parquet_path = data_root / "parquet" / f"{ticker.upper()}.parquet"
    if not parquet_path.exists():
        return pd.DataFrame()
    try:
        df = pd.read_parquet(parquet_path)
        if df.empty:
            return pd.DataFrame()
        df["Date"] = pd.to_datetime(df["Date"], errors="coerce").dt.normalize()
        return df
    except Exception:  # noqa: BLE001
        _log.warning(
            "_read_stored_frame: failed to read parquet for %s at %s",
            ticker,
            parquet_path,
            exc_info=True,
        )
        return pd.DataFrame()


def _attach_daily_features(
    priced: pd.DataFrame,
    universe: pd.DataFrame,
) -> pd.DataFrame:
    """Compute option daily features from *universe* and left-join to *priced*.

    Uses ``process_bars`` + ``build_features`` from web4_option.  If those
    packages are unavailable the original *priced* is returned unchanged so
    DAILY_FEATURE_KEYS columns remain absent (``_slice_payload`` fills them
    as ``None``).
    """
    try:
        with web4_option_path(default_option_root()):
            from ingest.optioncharts_csv import TARGET_COLS  # noqa: WPS433
            from preprocess.preprocess import process_bars  # noqa: WPS433
            from features.pipeline import build_features  # noqa: WPS433

            feat_input = universe.copy()
            feat_input["Close Price"] = feat_input["close"]
            for col in TARGET_COLS:
                if col not in feat_input.columns:
                    feat_input[col] = pd.NA

            processed = process_bars(feat_input[TARGET_COLS])
            features_df = build_features(processed)

        features_df["Date"] = pd.to_datetime(features_df["Date"]).dt.normalize()
        non_geo = [
            k for k in DAILY_FEATURE_KEYS
            if k not in GEOMETRY_DAILY_KEYS and k in features_df.columns
        ]
        if non_geo:
            priced = priced.merge(
                features_df[["Date"] + non_geo],
                on="Date",
                how="left",
            )
    except Exception:  # noqa: BLE001
        _log.warning(
            "_attach_daily_features: feature computation failed; "
            "daily feature columns will be absent",
            exc_info=True,
        )
    return priced


def _stock_bars(priced: pd.DataFrame) -> pd.DataFrame:
    """期权缓存里的价格列就是正股 OHLC。"""
    close = priced["close"].astype(float)
    return pd.DataFrame({
        "date": priced["Date"],
        "underlying_open": priced["open"].astype(float) if "open" in priced.columns else close,
        "underlying_high": priced["high"].astype(float) if "high" in priced.columns else close,
        "underlying_low": priced["low"].astype(float) if "low" in priced.columns else close,
        "underlying_close": close,
    })


def _attach_index_channels(
    series: dict,
    full_donchian: dict | None,
    full_turtle: dict | None,
) -> dict:
    dates = series.get("dates") or []
    series["donchian"] = _slice_donchian(full_donchian, dates) if full_donchian else _empty_donchian()
    series["turtle"] = _slice_turtle(full_turtle, dates) if full_turtle else _empty_turtle()
    return series


def _slice_payload(frame: pd.DataFrame, range_code: str, settings: Settings) -> dict:
    bars = frame.rename(columns={"Date": "date"})
    window = slice_bars_by_range(bars, range_code, settings)
    if window.empty:
        empty_daily: dict[str, Any] = {key: [] for key in DAILY_FEATURE_KEYS}
        for profile in OPTION_PROFILES:
            empty_daily[profile] = {key: [] for key in SIGNAL_KEYS}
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
            "option_missing": [],
            "markers": {profile: [] for profile in OPTION_PROFILES},
            "daily": empty_daily,
            "range_windows": {},
        }

    # option_missing: True when Option Volume Total is null (price-only day)
    if "Option Volume Total" in window.columns:
        option_missing: list[bool] = [bool(pd.isna(v)) for v in window["Option Volume Total"]]
    else:
        option_missing = [True] * len(window)

    dates = [pd.Timestamp(d).strftime("%Y-%m-%d") for d in window["date"]]
    ohlc = {
        "open": _tolist_float(window["open"]),
        "high": _tolist_float(window["high"]),
        "low": _tolist_float(window["low"]),
        "close": _tolist_float(window["close"]),
    }

    markers: dict[str, list[dict[str, str]]] = {profile: [] for profile in OPTION_PROFILES}

    daily: dict[str, Any] = {}
    for key in DAILY_FEATURE_KEYS:
        daily[key] = _tolist_value(window[key]) if key in window.columns else [None] * len(window)

    for profile in OPTION_PROFILES:
        profile_daily: dict[str, list] = {}
        for key in SIGNAL_KEYS:
            col = f"{key}_{profile}"
            if key == "signal":
                # Null signal → "FLAT" (price-only days have no stored signal)
                if col in window.columns:
                    raw = _tolist_str(window[col])
                    profile_daily[key] = ["FLAT" if v is None else v for v in raw]
                else:
                    profile_daily[key] = ["FLAT"] * len(window)
            elif key in ("patterns", "reason_cn"):
                profile_daily[key] = (
                    _tolist_str(window[col]) if col in window.columns else [None] * len(window)
                )
            else:
                profile_daily[key] = (
                    _tolist_float(window[col]) if col in window.columns else [None] * len(window)
                )
        daily[profile] = profile_daily
        markers[profile] = _markers_from_signals(dates, profile_daily["signal"])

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
        "option_missing": option_missing,
        "markers": markers,
        "daily": daily,
        "range_windows": range_window_bounds(dates, settings) if range_code == "ALL" else {},
    }


def build_ticker_cache(
    ticker: str,
    option_root: Path | None = None,
    settings: Settings | None = None,
) -> dict:
    """Full cache document for one ticker (all chart ranges).

    Reads exclusively from the web4_option parquet store; never fetches live
    price data.  Signal columns (``signal_p_option_link_v1`` etc.) are read
    directly from the stored frame – ``build_daily_signals`` is never called
    on this path.

    Price-only rows (rows where ``Option Volume Total`` is null) are included
    in every range payload; their ``option_missing`` flag is ``True`` and
    their option/signal values are ``None`` / ``"FLAT"``.
    """
    settings = settings or load_settings()
    option_root = (option_root or default_option_root()).resolve()
    ticker = ticker.upper().strip()
    source = "parquet"
    series_by_range: dict[str, dict] = {}

    # ------------------------------------------------------------------
    # Step 1 – read the stored frame (all columns, all dates)
    # ------------------------------------------------------------------
    frame = _read_stored_frame(ticker, option_root / "data")

    # ------------------------------------------------------------------
    # Step 2 – filter to rows that have a close price, sort ascending
    # ------------------------------------------------------------------
    if not frame.empty and "close" in frame.columns:
        frame["Date"] = pd.to_datetime(frame["Date"], errors="coerce").dt.normalize()
        priced = frame[frame["close"].notna()].copy().sort_values("Date").reset_index(drop=True)
    else:
        priced = pd.DataFrame()

    # ------------------------------------------------------------------
    # Step 3 – empty / no-close-data path
    # ------------------------------------------------------------------
    if priced.empty:
        missing = True
        as_of = None
        empty_cols = [
            "Date",
            "open",
            "high",
            "low",
            "close",
            "volume",
            "Call OI",
            "Put OI",
            "OI Put-Call Ratio",
            "Option Volume Put-Call Ratio",
            "Option Volume Total",
            "donchian_upper",
            "donchian_lower",
            *[f"{k}_{profile}" for profile in OPTION_PROFILES for k in SIGNAL_KEYS],
            *DAILY_FEATURE_KEYS,
        ]
        empty_df = pd.DataFrame(columns=empty_cols)
        for range_code in chart_range_codes(settings):
            series_by_range[range_code] = _attach_index_channels(
                _slice_payload(empty_df, range_code, settings), None, None
            )
        return {
            "ticker": ticker,
            "as_of": as_of,
            "source": source,
            "missing": missing,
            "series_by_range": series_by_range,
        }

    # ------------------------------------------------------------------
    # Step 4 – Donchian channels on all priced rows
    # ------------------------------------------------------------------
    upper, lower = donchian_upper_lower(
        priced["high"].astype(float),
        priced["low"].astype(float),
        DONCHIAN_N,
    )
    priced["donchian_upper"] = upper
    priced["donchian_lower"] = lower

    # ------------------------------------------------------------------
    # Step 5 – daily option features via process_bars + build_features
    #           Only universe rows (Option Volume Total non-null) are fed
    #           to build_features; non-universe dates get None.
    # ------------------------------------------------------------------
    from metrics.options_signals import signal_universe  # noqa: WPS433 (late import avoids circular)

    universe = signal_universe(frame)
    if not universe.empty:
        priced = _attach_daily_features(priced, universe)

    # ------------------------------------------------------------------
    # Step 6 – P_V_LINK geometry (price_state, narrative, …)
    # ------------------------------------------------------------------
    priced = attach_p_v_link_geometry(priced, settings)

    # ------------------------------------------------------------------
    # Step 7 – signal columns are already in *priced* (from stored frame);
    #           no build_daily_signals call needed.
    # ------------------------------------------------------------------
    as_of = pd.Timestamp(priced["Date"].iloc[-1]).strftime("%Y-%m-%d")
    missing = False
    stock = _stock_bars(priced)
    full_donchian = compute_donchian(stock, load_donchian("index"))
    full_turtle = compute_turtle(stock, load_turtle("index"))

    for range_code in chart_range_codes(settings):
        series_by_range[range_code] = _attach_index_channels(
            _slice_payload(priced, range_code, settings),
            full_donchian,
            full_turtle,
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
    listed = [t.upper() for t in (summary_tickers or option_chip_tickers(option_root))]
    rebuild = [t.upper() for t in (tickers or listed)]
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
        "default": option_default_ticker(listed),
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
