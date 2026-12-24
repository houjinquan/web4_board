from datetime import date, timedelta

import pandas as pd
import pytest

from config import load_settings
from storage.parquet_store import (
    incremental_start,
    last_bar_date,
    merge_bars_frames,
    needs_ohlc_backfill,
    ohlc_coverage_since,
    read_bars,
    underlying_bad_mask,
    upsert_bars,
    volume_coverage,
)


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
    start = incremental_start(tmp_path, "us_dji_vxd")
    full = date.today() - timedelta(days=365 * load_settings().backfill_years)
    assert pd.Timestamp(start).normalize() == pd.Timestamp(full.isoformat()).normalize()


def test_incremental_start_empty_uses_market_history_start(tmp_path):
    assert incremental_start(tmp_path, "us_spx_vix") == "1990-01-02"
    assert incremental_start(tmp_path, "us_spx_vixmo") == "1990-01-02"


def test_incremental_start_existing_uses_overlap(tmp_path):
    today = date.today()
    last = today - timedelta(days=10)
    upsert_bars("us_spx_vix", _sample_bars(last.isoformat()), tmp_path)
    start = incremental_start(tmp_path, "us_spx_vix")
    expected = (last - timedelta(days=load_settings().ingest_overlap_days)).isoformat()
    assert start == expected
    assert last_bar_date("us_spx_vix", tmp_path) == pd.Timestamp(last).normalize()


def test_needs_ohlc_backfill_when_underlying_incomplete(tmp_path):
    upsert_bars("us_spx_vix", _sample_bars("2026-08-08"), tmp_path)
    df = read_bars("us_spx_vix", tmp_path)
    assert needs_ohlc_backfill(df) is True


def test_needs_ohlc_backfill_false_when_complete():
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


def test_needs_ohlc_backfill_ignores_vol_gaps():
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-08-08"]),
            "underlying_open": [100.0],
            "underlying_high": [101.0],
            "underlying_low": [99.0],
            "underlying_close": [100.5],
            "vol_close": [20.5],
            "source": ["yahoo"],
        }
    )
    assert needs_ohlc_backfill(df) is False


def test_needs_ohlc_backfill_when_underlying_incomplete_even_if_vol_ok():
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-08-08"]),
            "underlying_close": [100.5],
            "vol_open": [20.0],
            "vol_high": [21.0],
            "vol_low": [19.5],
            "vol_close": [20.5],
            "source": ["yahoo"],
        }
    )
    assert needs_ohlc_backfill(df) is True


def test_heal_start_uses_lookback(tmp_path):
    from storage.parquet_store import heal_start

    today = date.today()
    last = today - timedelta(days=10)
    upsert_bars("us_spx_vix", _sample_bars(last.isoformat()), tmp_path)
    settings = load_settings()
    start = heal_start(tmp_path, "us_spx_vix", settings)
    expected = (last - timedelta(days=settings.ohlc_heal_lookback_days)).isoformat()
    floor = (today - timedelta(days=365 * settings.backfill_years)).isoformat()
    assert start == max(expected, floor)


def test_incremental_start_force_full_ignores_existing(tmp_path):
    today = date.today()
    upsert_bars("us_dji_vxd", _sample_bars((today - timedelta(days=2)).isoformat()), tmp_path)
    start = incremental_start(tmp_path, "us_dji_vxd", force_full=True)
    full = today - timedelta(days=365 * load_settings().backfill_years)
    assert pd.Timestamp(start).normalize() == pd.Timestamp(full.isoformat()).normalize()

    upsert_bars("us_spx_vix", _sample_bars((today - timedelta(days=2)).isoformat()), tmp_path)
    assert incremental_start(tmp_path, "us_spx_vix", force_full=True) == "1990-01-02"


def test_merge_preserves_ohlc_when_incoming_close_only():
    """正式日线遇无成交量 close-only：标的锁定，波动率仍可更新。"""
    existing = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-06-27"]),
            "underlying_open": [7400.0],
            "underlying_high": [7500.0],
            "underlying_low": [7300.0],
            "underlying_close": [7450.0],
            "underlying_volume": [1.2e9],
            "vol_close": [20.0],
            "source": ["yahoo"],
        }
    )
    incoming = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-06-27"]),
            "underlying_close": [7460.84],
            "vol_close": [21.0],
            "source": ["investing_api:x"],
        }
    )
    out = merge_bars_frames(existing, incoming)
    row = out.iloc[0]
    assert row["underlying_open"] == 7400.0
    assert row["underlying_high"] == 7500.0
    assert row["underlying_low"] == 7300.0
    assert row["underlying_close"] == 7450.0
    assert row["underlying_volume"] == 1.2e9
    assert row["vol_close"] == 21.0


def test_drop_unconfirmed_vol_clones(tmp_path):
    from storage.parquet_store import drop_unconfirmed_vol_clones, read_bars, upsert_bars

    upsert_bars(
        "us_spx_vixeq",
        pd.DataFrame(
            {
                "date": pd.to_datetime(["2026-11-04", "2026-11-05"]),
                "underlying_close": [7688.0, 7353.0],
                "vol_close": [41.21, 41.21],
                "source": ["yahoo|cboe", "yahoo|cboe"],
            }
        ),
        tmp_path,
    )
    # 只确认 11-04 → 11-05 克隆应删
    n = drop_unconfirmed_vol_clones(
        "us_spx_vixeq",
        tmp_path,
        {pd.Timestamp("2026-11-04")},
    )
    assert n == 1
    out = read_bars("us_spx_vixeq", tmp_path)
    assert list(out["date"].dt.strftime("%Y-%m-%d")) == ["2026-11-04"]


def test_merge_vol_block_all_or_nothing_no_splice():
    """有 vol_close 时整组替换；禁止新 close 拼旧 O/H/L。"""
    existing = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-11-05"]),
            "underlying_close": [26629.0],
            "vol_open": [27.52],
            "vol_high": [27.59],
            "vol_low": [24.95],
            "vol_close": [25.08],
            "source": ["yahoo|yahoo"],
        }
    )
    incoming = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-11-05"]),
            "underlying_close": [26629.0],
            "vol_open": [26.27],
            "vol_high": [38.66],
            "vol_low": [26.27],
            "vol_close": [38.26],
            "source": ["yahoo|cboe"],
        }
    )
    row = merge_bars_frames(existing, incoming).iloc[0]
    assert float(row["vol_open"]) == 26.27
    assert float(row["vol_high"]) == 38.66
    assert float(row["vol_low"]) == 26.27
    assert float(row["vol_close"]) == 38.26

    close_only = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-11-05"]),
            "underlying_close": [26629.0],
            "vol_close": [38.26],
            "source": ["yahoo|yahoo"],
        }
    )
    row2 = merge_bars_frames(existing, close_only).iloc[0]
    assert float(row2["vol_close"]) == 38.26
    assert pd.isna(row2["vol_high"])
    assert pd.isna(row2["vol_low"])
    assert pd.isna(row2["vol_open"])


def test_merge_fills_missing_high_from_incoming():
    existing = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-06-27"]),
            "underlying_close": [7460.84],
            "vol_close": [20.0],
            "source": ["yahoo"],
        }
    )
    incoming = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-06-27"]),
            "underlying_open": [7400.0],
            "underlying_high": [7500.0],
            "underlying_low": [7300.0],
            "underlying_close": [7460.84],
            "vol_close": [20.0],
            "source": ["yahoo"],
        }
    )
    row = merge_bars_frames(existing, incoming).iloc[0]
    assert row["underlying_high"] == 7500.0


def test_merge_keeps_effective_volume_over_zero():
    existing = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-06-27"]),
            "underlying_close": [100.0],
            "underlying_volume": [500.0],
            "vol_close": [20.0],
            "source": ["yahoo"],
        }
    )
    incoming = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-06-27"]),
            "underlying_close": [100.0],
            "underlying_volume": [0.0],
            "vol_close": [20.0],
            "source": ["yahoo"],
        }
    )
    assert merge_bars_frames(existing, incoming).iloc[0]["underlying_volume"] == 500.0


def test_merge_settled_underlying_not_demoted_by_zero_volume_snapshot():
    """正成交量正式日线不能被后到的 0 量快照改开高低收。"""
    existing = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-10-22"]),
            "underlying_open": [64539.36],
            "underlying_high": [64866.44],
            "underlying_low": [62907.84],
            "underlying_close": [62907.84],
            "underlying_volume": [153_300_000.0],
            "vol_close": [35.97],
            "source": ["yahoo|yahoo"],
        }
    )
    incoming = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-10-22"]),
            "underlying_open": [64539.36],
            "underlying_high": [64866.44],
            "underlying_low": [63882.77],
            "underlying_close": [63917.43],
            "underlying_volume": [0.0],
            "vol_close": [36.5],
            "source": ["yahoo|yahoo"],
        }
    )
    row = merge_bars_frames(existing, incoming).iloc[0]
    assert row["underlying_close"] == 62907.84
    assert row["underlying_low"] == 62907.84
    assert row["underlying_volume"] == 153_300_000.0
    assert row["vol_close"] == 36.5


def test_merge_zero_volume_snapshots_overwrite_each_other():
    existing = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-10-22"]),
            "underlying_open": [64539.36],
            "underlying_high": [64600.0],
            "underlying_low": [64000.0],
            "underlying_close": [64100.0],
            "underlying_volume": [0.0],
            "vol_close": [32.0],
            "source": ["yahoo|yahoo"],
        }
    )
    incoming = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-10-22"]),
            "underlying_open": [64539.36],
            "underlying_high": [64866.44],
            "underlying_low": [63882.77],
            "underlying_close": [63917.43],
            "underlying_volume": [0.0],
            "vol_close": [33.0],
            "source": ["yahoo|yahoo"],
        }
    )
    row = merge_bars_frames(existing, incoming).iloc[0]
    assert row["underlying_close"] == 63917.43
    assert row["underlying_low"] == 63882.77
    assert row["vol_close"] == 33.0


def test_merge_settled_incoming_overwrites_provisional():
    existing = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-10-22"]),
            "underlying_open": [64539.36],
            "underlying_high": [64866.44],
            "underlying_low": [63882.77],
            "underlying_close": [63917.43],
            "underlying_volume": [0.0],
            "vol_close": [32.18],
            "source": ["yahoo|yahoo"],
        }
    )
    incoming = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-10-22"]),
            "underlying_open": [64539.36],
            "underlying_high": [64866.44],
            "underlying_low": [62907.84],
            "underlying_close": [62907.84],
            "underlying_volume": [153_300_000.0],
            "vol_close": [35.97],
            "source": ["yahoo|yahoo"],
        }
    )
    row = merge_bars_frames(existing, incoming).iloc[0]
    assert row["underlying_close"] == 62907.84
    assert row["underlying_volume"] == 153_300_000.0
    assert row["vol_close"] == 35.97


def test_upsert_close_only_does_not_wipe_ohlc(tmp_path):
    full = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-06-27"]),
            "underlying_open": [1.0],
            "underlying_high": [3.0],
            "underlying_low": [0.5],
            "underlying_close": [2.0],
            "vol_close": [10.0],
            "source": ["yahoo"],
        }
    )
    upsert_bars("hk_hscei_vhscei", full, tmp_path)
    upsert_bars(
        "hk_hscei_vhscei",
        pd.DataFrame(
            {
                "date": pd.to_datetime(["2026-06-27"]),
                "underlying_close": [2.5],
                "vol_close": [11.0],
                "source": ["yahoo"],
            }
        ),
        tmp_path,
    )
    row = read_bars("hk_hscei_vhscei", tmp_path).iloc[0]
    assert row["underlying_open"] == 1.0
    assert row["underlying_close"] == 2.5


def test_underlying_bad_mask_and_coverages():
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2025-01-02", "2026-06-27"]),
            "underlying_open": [1.0, pd.NA],
            "underlying_high": [2.0, pd.NA],
            "underlying_low": [0.5, pd.NA],
            "underlying_close": [1.5, 7460.84],
            "underlying_volume": [100.0, pd.NA],
            "vol_close": [10.0, 20.0],
            "source": ["yahoo", "yahoo"],
        }
    )
    mask = underlying_bad_mask(df)
    assert list(mask.astype(bool)) == [False, True]
    assert volume_coverage(df) == 0.5
    assert ohlc_coverage_since(df, pd.Timestamp("2026-01-01")) == 0.0


def test_merge_preserves_underlying_source():
    from storage.parquet_store import merge_bars_frames

    existing = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-06-26"]),
            "underlying_close": [1.0],
            "vol_close": [2.0],
            "underlying_source": ["yahoo"],
            "vol_source": ["yahoo"],
            "source": ["yahoo|yahoo"],
        }
    )
    incoming = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-06-26"]),
            "underlying_close": [1.1],
            "vol_close": [2.1],
            "underlying_source": [pd.NA],
            "vol_source": ["investing_api:x"],
            "source": ["investing_api:x"],
        }
    )
    row = merge_bars_frames(existing, incoming).iloc[0]
    assert row["underlying_source"] == "yahoo"
    assert row["vol_source"] == "investing_api:x"
    assert row["source"] == "yahoo|investing_api:x"


def test_drop_underlying_bad_rows(tmp_path):
    from storage.parquet_store import drop_underlying_bad_rows

    upsert_bars(
        "hk_hscei_vhscei",
        pd.DataFrame(
            {
                "date": pd.to_datetime(["2026-06-26", "2026-06-27"]),
                "underlying_open": [1.0, pd.NA],
                "underlying_high": [2.0, pd.NA],
                "underlying_low": [0.5, pd.NA],
                "underlying_close": [1.5, 7460.84],
                "vol_close": [10.0, 20.0],
                "source": ["yahoo", "investing"],
            }
        ),
        tmp_path,
    )
    n = drop_underlying_bad_rows("hk_hscei_vhscei", tmp_path)
    assert n == 1
    out = read_bars("hk_hscei_vhscei", tmp_path)
    assert len(out) == 1
    assert out.iloc[0]["date"] == pd.Timestamp("2026-06-26")
