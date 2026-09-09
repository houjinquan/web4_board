from datetime import date, timedelta

import pandas as pd
import pytest

from config import load_settings
from storage.parquet_store import incremental_start, last_bar_date, read_bars, upsert_bars


def test_upsert_idempotent(tmp_path):
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-08-08", "2026-08-09"]),
            "underlying_close": [100.0, 101.0],
            "vol_close": [20.0, 21.0],
            "source": ["yahoo", "yahoo"],
        }
    )
    upsert_bars("us_spx_vix", df, tmp_path)
    upsert_bars(
        "us_spx_vix",
        df.iloc[[1]].assign(vol_close=22.0),
        tmp_path,
    )
    out = read_bars("us_spx_vix", tmp_path)
    assert len(out) == 2
    row = out.loc[out["date"] == pd.Timestamp("2026-08-09"), "vol_close"].iloc[0]
    assert row == 22.0


def test_upsert_keeps_optional_ohlc(tmp_path):
    first = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-08-08"]),
            "underlying_close": [100.0],
            "vol_close": [20.0],
            "source": ["yahoo"],
        }
    )
    upsert_bars("us_spx_vix", first, tmp_path)
    early = read_bars("us_spx_vix", tmp_path)
    assert "underlying_open" in early.columns
    second = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-08-09"]),
            "underlying_close": [101.0],
            "underlying_open": [100.5],
            "underlying_high": [102.0],
            "underlying_low": [99.5],
            "vol_close": [21.0],
            "vol_open": [20.5],
            "vol_high": [21.5],
            "vol_low": [20.0],
            "source": ["yahoo"],
        }
    )
    upsert_bars("us_spx_vix", second, tmp_path)
    out = read_bars("us_spx_vix", tmp_path)
    assert len(out) == 2
    row = out.loc[out["date"] == pd.Timestamp("2026-08-09")].iloc[0]
    assert row["underlying_open"] == 100.5
    assert pd.isna(out.loc[out["date"] == pd.Timestamp("2026-08-08"), "underlying_open"].iloc[0])


def _sample_bars(day: str) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "date": pd.to_datetime([day]),
            "underlying_close": [100.0],
            "vol_close": [20.0],
            "source": ["ifund"],
        }
    )


def test_incremental_start_empty_uses_backfill(tmp_path):
    start = incremental_start(tmp_path, "us_spx_vix")
    full = date.today() - timedelta(days=365 * load_settings().backfill_years)
    assert pd.Timestamp(start).normalize() == pd.Timestamp(full.isoformat()).normalize()


def test_incremental_start_existing_uses_overlap(tmp_path):
    today = date.today()
    last = today - timedelta(days=10)
    upsert_bars("us_spx_vix", _sample_bars(last.isoformat()), tmp_path)
    start = incremental_start(tmp_path, "us_spx_vix")
    expected = (last - timedelta(days=load_settings().ingest_overlap_days)).isoformat()
    assert start == expected
    assert last_bar_date("us_spx_vix", tmp_path) == pd.Timestamp(last).normalize()


def test_needs_ohlc_backfill_when_vol_open_missing(tmp_path):
    from storage.parquet_store import needs_ohlc_backfill

    upsert_bars("us_spx_vix", _sample_bars("2026-08-08"), tmp_path)
    df = read_bars("us_spx_vix", tmp_path)
    assert needs_ohlc_backfill(df) is True


def test_needs_ohlc_backfill_false_when_complete():
    from storage.parquet_store import needs_ohlc_backfill

    df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-08-08"]),
            "underlying_open": [100.0],
            "underlying_high": [101.0],
            "underlying_low": [99.0],
            "underlying_close": [100.5],
            "vol_open": [20.0],
            "vol_high": [21.0],
            "vol_low": [19.5],
            "vol_close": [20.5],
            "source": ["yahoo"],
        }
    )
    assert needs_ohlc_backfill(df) is False


def test_incremental_start_force_full_ignores_existing(tmp_path):
    today = date.today()
    upsert_bars("us_spx_vix", _sample_bars((today - timedelta(days=2)).isoformat()), tmp_path)
    start = incremental_start(tmp_path, "us_spx_vix", force_full=True)
    full = today - timedelta(days=365 * load_settings().backfill_years)
    assert pd.Timestamp(start).normalize() == pd.Timestamp(full.isoformat()).normalize()
