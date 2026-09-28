# -*- coding: utf-8 -*-
"""Tests for metrics.options_signals: signal_universe, compute_stored_signals, apply_signal_update.

Import order matters:
  1. stdlib / board packages (triggers board's ingest.yahoo etc. while web4_option is
     not yet on sys.path, so board packages win)
  2. sys.path.insert for web4_option (added AFTER board imports are cached in sys.modules,
     so board packages keep precedence but web4_option is available for web4_option_path)
  3. web4_option functions are imported INSIDE web4_option_path blocks only, never at
     module level (board.storage has no option_store; importing outside the block fails).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

# ── 1. Board imports (no web4_option on sys.path yet) ───────────────────────
import ingest.macro_orchestrator  # noqa: F401  — cache board ingest/scripts/storage
import ingest.yahoo  # noqa: F401
import storage.file_lock  # noqa: F401
from config import load_settings
from metrics.options_cache import web4_option_path
from metrics.options_signals import (
    apply_signal_update,
    compute_stored_signals,
    signal_universe,
)

# ── 2. Add web4_option root AFTER board modules are cached ───────────────────
_OPTION_ROOT = (Path(__file__).resolve().parents[2] / "web4_option").resolve()
if str(_OPTION_ROOT) not in sys.path:
    sys.path.insert(0, str(_OPTION_ROOT))

# ── Constants ────────────────────────────────────────────────────────────────
TICKER = "USAR"


# ── Helpers ──────────────────────────────────────────────────────────────────

def _make_prices(dates) -> pd.DataFrame:
    """Return minimal OHLCV DataFrame."""
    n = len(dates)
    close = pd.Series(range(100, 100 + n), dtype=float)
    return pd.DataFrame(
        {
            "Date": list(dates),
            "open": close - 0.5,
            "high": close + 1.0,
            "low": close - 1.0,
            "close": close,
            "volume": 1_000_000.0,
        }
    )


def _make_options(dates) -> pd.DataFrame:
    """Return option columns (all numeric) for given dates."""
    n = len(dates)
    close = pd.Series(range(100, 100 + n), dtype=float)
    return pd.DataFrame(
        {
            "Date": list(dates),
            "Close Price": close,
            "Option Volume Total": [500_000.0] * n,
            "Option Volume Put-Call Ratio": [1.0] * n,
            "Call Volume": [250_000.0] * n,
            "Put Volume": [250_000.0] * n,
            "OI Total": [1_000_000.0] * n,
            "OI Put-Call Ratio": [0.8] * n,
            "Call OI": [556_000.0] * n,
            "Put OI": [444_000.0] * n,
        }
    )


def _setup_4d_option_5d_price(tmp_path: Path):
    """Write 5 days of prices and 4 days of options; return (dates_5, dates_4)."""
    dates_5 = pd.bdate_range("2026-01-02", periods=5)
    dates_4 = dates_5[:4]
    data_root = tmp_path / "data"
    # upsert_option_columns lazily imports preprocess.preprocess – must run inside context
    with web4_option_path(_OPTION_ROOT):
        from storage.option_store import (  # noqa: WPS433
            upsert_option_columns,
            upsert_price_columns,
        )
        upsert_price_columns(TICKER, _make_prices(dates_5), data_root=data_root)
        upsert_option_columns(TICKER, _make_options(dates_4), data_root=data_root)
    return dates_5, dates_4


# ── Tests ────────────────────────────────────────────────────────────────────


def test_price_only_day_not_in_universe(tmp_path: Path) -> None:
    """Day 5 (price only, no options) must be excluded from signal_universe."""
    dates_5, _dates_4 = _setup_4d_option_5d_price(tmp_path)

    with web4_option_path(_OPTION_ROOT):
        from storage.option_store import read_stored_frame  # noqa: WPS433
        frame = read_stored_frame(TICKER, data_root=tmp_path / "data")

    universe = signal_universe(frame)
    day5 = pd.Timestamp(dates_5[4]).normalize()

    assert day5 not in set(universe["Date"]), "Price-only day must not appear in universe"
    assert len(universe) == 4, f"Expected 4 option days, got {len(universe)}"


def test_incremental_keeps_existing_signal_and_matches_full_on_new_day(
    tmp_path: Path,
) -> None:
    """Incremental write for day 5 must NOT touch day 1; day 5 must match full recompute."""
    dates_5, dates_4 = _setup_4d_option_5d_price(tmp_path)
    settings = load_settings()
    data_root = tmp_path / "data"
    day1 = pd.Timestamp(dates_4[0]).normalize()
    day5 = pd.Timestamp(dates_5[4]).normalize()

    # --- Full update over 4 option days ---
    apply_signal_update(TICKER, new_dates=None, option_root=tmp_path, settings=settings)

    # --- Freeze day 1 to FLAT ---
    with web4_option_path(_OPTION_ROOT):
        from storage.option_store import assign_columns_for_dates  # noqa: WPS433
        frozen_df = pd.DataFrame({"Date": [day1], "signal_p_option_link_v1": ["FLAT"]})
        assign_columns_for_dates(TICKER, frozen_df, [day1], data_root=data_root)

    # --- Add option data for day 5 then incremental update ---
    with web4_option_path(_OPTION_ROOT):
        from storage.option_store import upsert_option_columns  # noqa: WPS433
        upsert_option_columns(TICKER, _make_options([day5]), data_root=data_root)
    apply_signal_update(TICKER, new_dates=[day5], option_root=tmp_path, settings=settings)

    # --- Read final state ---
    with web4_option_path(_OPTION_ROOT):
        from storage.option_store import read_stored_frame, signal_columns  # noqa: WPS433
        result_frame = read_stored_frame(TICKER, data_root=data_root)
        sig_cols = signal_columns()

    result_frame["Date"] = pd.to_datetime(result_frame["Date"]).dt.normalize()

    # Day 1 must still be FLAT (incremental must not have overwritten it)
    day1_row = result_frame[result_frame["Date"] == day1]
    assert len(day1_row) == 1
    assert day1_row["signal_p_option_link_v1"].iloc[0] == "FLAT", (
        "Incremental update must not overwrite frozen day-1 signal"
    )

    # Day 5 must match compute_stored_signals on the full 5-day universe
    universe_5 = signal_universe(result_frame)
    expected = compute_stored_signals(
        universe_5, TICKER, option_root=tmp_path, settings=settings
    )
    expected["Date"] = pd.to_datetime(expected["Date"]).dt.normalize()
    expected_day5 = expected[expected["Date"] == day5]
    assert len(expected_day5) == 1, "Expected a row for day 5 in full-recompute result"

    day5_row = result_frame[result_frame["Date"] == day5]
    assert len(day5_row) == 1, "Day 5 must be present after incremental update"

    for col in sig_cols:
        stored_val = day5_row[col].iloc[0]
        expected_val = expected_day5[col].iloc[0]
        both_na = pd.isna(stored_val) and pd.isna(expected_val)
        assert stored_val == expected_val or both_na, (
            f"Mismatch in {col}: stored={stored_val!r}, expected={expected_val!r}"
        )


def test_full_update_overwrites_frozen_signal(tmp_path: Path) -> None:
    """Full update (new_dates=None) must overwrite any previously stored signal."""
    dates_5, dates_4 = _setup_4d_option_5d_price(tmp_path)
    settings = load_settings()
    data_root = tmp_path / "data"
    day1 = pd.Timestamp(dates_4[0]).normalize()

    # --- Initial full update ---
    apply_signal_update(TICKER, new_dates=None, option_root=tmp_path, settings=settings)

    # Record what compute gives for day 1
    with web4_option_path(_OPTION_ROOT):
        from storage.option_store import read_stored_frame  # noqa: WPS433
        frame = read_stored_frame(TICKER, data_root=data_root)

    universe = signal_universe(frame)
    expected = compute_stored_signals(
        universe, TICKER, option_root=tmp_path, settings=settings
    )
    expected["Date"] = pd.to_datetime(expected["Date"]).dt.normalize()
    expected_day1_sig = expected[expected["Date"] == day1]["signal_p_option_link_v1"].iloc[0]

    # --- Freeze with obviously fake value ---
    with web4_option_path(_OPTION_ROOT):
        from storage.option_store import assign_columns_for_dates  # noqa: WPS433
        frozen_df = pd.DataFrame(
            {"Date": [day1], "signal_p_option_link_v1": ["FROZEN_FAKE"]}
        )
        assign_columns_for_dates(TICKER, frozen_df, [day1], data_root=data_root)

    # Verify freeze
    with web4_option_path(_OPTION_ROOT):
        from storage.option_store import read_stored_frame as rsf  # noqa: WPS433
        check = rsf(TICKER, data_root=data_root)
    check["Date"] = pd.to_datetime(check["Date"]).dt.normalize()
    assert check[check["Date"] == day1]["signal_p_option_link_v1"].iloc[0] == "FROZEN_FAKE"

    # --- Full update must overwrite FROZEN_FAKE ---
    apply_signal_update(TICKER, new_dates=None, option_root=tmp_path, settings=settings)

    with web4_option_path(_OPTION_ROOT):
        from storage.option_store import read_stored_frame as rsf2  # noqa: WPS433
        result_frame = rsf2(TICKER, data_root=data_root)
    result_frame["Date"] = pd.to_datetime(result_frame["Date"]).dt.normalize()

    actual_day1_sig = result_frame[result_frame["Date"] == day1][
        "signal_p_option_link_v1"
    ].iloc[0]
    assert actual_day1_sig == expected_day1_sig, (
        f"Full update must overwrite frozen signal: expected {expected_day1_sig!r}, "
        f"got {actual_day1_sig!r}"
    )


def test_apply_signal_update_target_cols_only_does_not_raise(tmp_path: Path) -> None:
    """Parquet with TARGET_COLS only (no close, no signals) must return [] and stay clean."""
    data_root = tmp_path / "data"
    dates = pd.bdate_range("2026-01-02", periods=3)
    with web4_option_path(_OPTION_ROOT):
        from storage.option_store import (  # noqa: WPS433
            read_stored_frame,
            signal_columns,
            write_ticker_parquet,
        )

        write_ticker_parquet(TICKER, _make_options(dates), data_root=data_root)

    written = apply_signal_update(
        TICKER, new_dates=None, option_root=tmp_path, settings=load_settings()
    )
    assert written == []

    with web4_option_path(_OPTION_ROOT):
        from storage.option_store import read_stored_frame, signal_columns  # noqa: WPS433

        frame = read_stored_frame(TICKER, data_root=data_root)
        sig_cols = signal_columns()

    assert "close" not in frame.columns
    assert not any(c.startswith("signal_") for c in frame.columns)
    assert not any(c in frame.columns for c in sig_cols)


def test_missing_signal_columns_backfill_all_universe_dates(tmp_path: Path) -> None:
    """No stored signal columns + incremental new_dates=[last] writes every universe date."""
    dates = pd.bdate_range("2026-01-02", periods=3)
    data_root = tmp_path / "data"
    settings = load_settings()
    last = pd.Timestamp(dates[-1]).normalize()

    opts = _make_options(dates)
    prices = _make_prices(dates)
    frame = opts.merge(prices, on="Date", how="outer")
    with web4_option_path(_OPTION_ROOT):
        from storage.option_store import write_ticker_parquet, signal_columns  # noqa: WPS433

        write_ticker_parquet(TICKER, frame, data_root=data_root)
        sig_cols = signal_columns()
    assert not any(c in frame.columns for c in sig_cols)

    written = apply_signal_update(
        TICKER, new_dates=[last], option_root=tmp_path, settings=settings
    )
    written_norm = {pd.Timestamp(d).normalize() for d in written}
    expected = {pd.Timestamp(d).normalize() for d in dates}
    assert written_norm == expected, (
        f"uninitialized signals must write every universe date, got {written_norm}"
    )

    with web4_option_path(_OPTION_ROOT):
        from storage.option_store import read_stored_frame  # noqa: WPS433

        result = read_stored_frame(TICKER, data_root=data_root)
    result["Date"] = pd.to_datetime(result["Date"]).dt.normalize()
    for day in dates:
        row = result[result["Date"] == pd.Timestamp(day).normalize()]
        assert len(row) == 1
        assert pd.notna(row["signal_p_option_link_v1"].iloc[0])


def test_all_null_signal_columns_backfill_all_universe_dates(tmp_path: Path) -> None:
    """All-null planted signal columns are still uninitialized; FLAT/LONG_BIAS are not."""
    dates = pd.bdate_range("2026-01-02", periods=3)
    data_root = tmp_path / "data"
    settings = load_settings()
    last = pd.Timestamp(dates[-1]).normalize()

    opts = _make_options(dates)
    prices = _make_prices(dates)
    frame = opts.merge(prices, on="Date", how="outer")
    with web4_option_path(_OPTION_ROOT):
        from storage.option_store import signal_columns, write_ticker_parquet  # noqa: WPS433

        for col in signal_columns():
            frame[col] = pd.NA
        write_ticker_parquet(TICKER, frame, data_root=data_root)

    written = apply_signal_update(
        TICKER, new_dates=[last], option_root=tmp_path, settings=settings
    )
    written_norm = {pd.Timestamp(d).normalize() for d in written}
    expected = {pd.Timestamp(d).normalize() for d in dates}
    assert written_norm == expected, (
        f"all-null signal columns must backfill every universe date, got {written_norm}"
    )
