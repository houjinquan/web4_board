# -*- coding: utf-8 -*-
"""Incremental and full signal writes for option tickers.

Public API
----------
signal_universe(frame)
    Filter stored frame to rows suitable for signal computation (has option
    volume AND close price), sorted ascending by Date.

compute_stored_signals(universe, ticker, option_root, settings)
    Run the full option→feature→signal pipeline on *universe*; return a
    DataFrame with ``Date`` + ``signal_columns()`` columns.

apply_signal_update(ticker, new_dates, option_root, settings)
    Write signals to the parquet store; return the list of dates actually
    written.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from config import Settings, load_settings
from metrics.options_cache import (
    attach_p_v_link_geometry,  # board binding – must be called OUTSIDE web4_option_path
    default_option_root,  # noqa: F401  (re-exported for callers)
    web4_option_path,
)

# ---------------------------------------------------------------------------
# Public functions
# ---------------------------------------------------------------------------


def signal_universe(frame: pd.DataFrame) -> pd.DataFrame:
    """Return rows where Option Volume Total *and* close are non-null.

    Date is normalised to midnight.  Result is sorted ascending by Date.
    Missing ``close`` / ``Option Volume Total`` yields an empty frame with
    the caller's columns (Date normalised when present); never raises.
    """
    df = frame.copy()
    if "Date" in df.columns:
        df["Date"] = pd.to_datetime(df["Date"], errors="coerce").dt.normalize()
    if (
        "close" not in df.columns
        or "Option Volume Total" not in df.columns
        or "Date" not in df.columns
    ):
        return df.iloc[0:0].reset_index(drop=True)
    mask = (
        df["Date"].notna()
        & df["Option Volume Total"].notna()
        & df["close"].notna()
    )
    return df[mask].sort_values("Date").reset_index(drop=True)


def compute_stored_signals(
    universe: pd.DataFrame,
    ticker: str,
    option_root: Path,
    settings: Settings,
) -> pd.DataFrame:
    """Compute signals for every row in *universe*.

    Parameters
    ----------
    universe:
        Output of ``signal_universe()`` – contains both TARGET_COLS (option
        data) and PRICE_COLS (open/high/low/close/volume).
    ticker:
        Upper-cased ticker symbol passed to ``build_daily_signals``.
    option_root:
        Project root of web4_option (parent of ``data/``).  Also the path
        added to sys.path by ``web4_option_path``.
    settings:
        Board-side ``Settings`` object (used by ``attach_p_v_link_geometry``).

    Returns
    -------
    DataFrame with columns: ``Date``, ``price_atr_up_max``, then ``signal_columns()``.
    """
    # Step 1 – make bars; set Close Price = close for process_bars
    bars = universe.copy()
    bars["Close Price"] = bars["close"]

    # Step 2 – preprocess and compute option features inside web4_option_path
    with web4_option_path(option_root):
        from ingest.optioncharts_csv import TARGET_COLS  # noqa: WPS433
        from preprocess.preprocess import process_bars  # noqa: WPS433
        from features.pipeline import build_features  # noqa: WPS433

        price_cols = ["open", "high", "low", "close", "volume"]
        keep = [c for c in list(TARGET_COLS) + price_cols if c in bars.columns]
        processed = process_bars(bars[keep])
        features = build_features(processed)  # sorted ascending after _ensure_ascending

    # Step 3 – OHLC already rides through process_bars. Fill any that dropped.
    _OHLCV_COLS = ["Date", "open", "high", "low", "close", "volume"]
    features["Date"] = pd.to_datetime(features["Date"]).dt.normalize()
    features = features.sort_values("Date").reset_index(drop=True)
    missing = [c for c in _OHLCV_COLS if c != "Date" and c not in features.columns]
    if missing:
        ohlcv = universe[["Date", *missing]].copy()
        ohlcv["Date"] = pd.to_datetime(ohlcv["Date"]).dt.normalize()
        features = features.merge(ohlcv, on="Date", how="left")

    # Step 4 – attach P_V_LINK geometry OUTSIDE web4_option_path
    #          (uses the board binding imported at module level)
    features = attach_p_v_link_geometry(features, settings)

    # Step 5 – build strategy signals INSIDE web4_option_path
    with web4_option_path(option_root):
        from strategy.p_option_link_v1 import build_daily_signals as build_v1  # noqa: WPS433
        from strategy.p_option_link_v2 import build_daily_signals as build_v2  # noqa: WPS433
        from storage.option_store import signal_columns  # noqa: WPS433

        sig1 = build_v1(features, ticker=ticker)
        sig2 = build_v2(features, ticker=ticker)
        _sig_cols = signal_columns()

    # Step 6 – rename to signal_columns() convention
    _ALL_KEYS = ["signal", "patterns", "score", "reason", "reason_cn"]
    level = sig1[["Date", "price_atr_up_max"]].copy()
    sig1 = sig1.drop(columns=["price_atr_up_max"]).rename(
        columns={k: f"{k}_p_option_link_v1" for k in _ALL_KEYS}
    )
    sig2 = sig2.drop(columns=["price_atr_up_max"]).rename(
        columns={k: f"{k}_p_option_link_v2" for k in _ALL_KEYS}
    )

    result = sig1.merge(sig2, on="Date", how="outer").merge(level, on="Date", how="left")
    result["score_p_option_link_v1"] = result["score_p_option_link_v1"].astype(float)
    result["score_p_option_link_v2"] = result["score_p_option_link_v2"].astype(float)

    return result[["Date", "price_atr_up_max"] + _sig_cols]


def apply_signal_update(
    ticker: str,
    new_dates: list[pd.Timestamp] | None,
    option_root: Path,
    settings: Settings | None = None,
) -> list[pd.Timestamp]:
    """Write option signals into the parquet store for *ticker*.

    Parameters
    ----------
    ticker:
        Ticker symbol (case-insensitive, stored upper-case).
    new_dates:
        ``None`` → full overwrite of all dates in signal universe.
        ``list`` → incremental: only dates in this list that also appear in
        the universe are written.  If signal columns are absent or all-null
        the value is ignored and all universe dates are written.
    option_root:
        Project root of web4_option (parent of ``data/``).
    settings:
        Board ``Settings``; loaded from disk when not provided.

    Returns
    -------
    List of ``pd.Timestamp`` dates that were actually written.
    """
    settings = settings or load_settings()
    data_root = option_root / "data"

    # --- Read stored frame and determine which signal columns already exist ---
    with web4_option_path(option_root):
        from storage.option_store import read_stored_frame  # noqa: WPS433
        from storage.option_store import signal_columns  # noqa: WPS433

        frame = read_stored_frame(ticker, data_root=data_root)
        sig_cols = signal_columns()

    universe = signal_universe(frame)

    # --- Decide which dates to (re)write ---
    present_sig = [c for c in sig_cols if c in frame.columns]
    signals_uninitialized = (not present_sig) or all(
        frame[c].isna().all() for c in present_sig
    )
    if signals_uninitialized:
        # Absent or all-null signal columns – write the full universe
        write_dates: list[pd.Timestamp] = list(universe["Date"])
    elif new_dates is None:
        # Full overwrite requested
        write_dates = list(universe["Date"])
    else:
        # Incremental: intersect requested dates with universe dates
        universe_dates = set(universe["Date"])
        write_dates = [
            pd.Timestamp(d).normalize()
            for d in new_dates
            if pd.Timestamp(d).normalize() in universe_dates
        ]

    if not write_dates:
        return []

    # --- Compute fresh signals for the whole universe (keeps history context) ---
    fresh = compute_stored_signals(
        universe, ticker, option_root=option_root, settings=settings
    )

    # --- Write only the requested dates back to the store ---
    with web4_option_path(option_root):
        from storage.option_store import assign_columns_for_dates  # noqa: WPS433

        assign_columns_for_dates(ticker, fresh, write_dates, data_root=data_root)

    return write_dates
