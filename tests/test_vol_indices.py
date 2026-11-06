from pathlib import Path

import pandas as pd

from config import SourceSpec
from ingest.vol_indices import (
    fill_vol_date_gaps,
    merge_underlying_vol,
    parse_investing_table,
    rename_ohlc_prefix,
)


def test_parse_investing_historical():
    html = Path("tests/fixtures/vhsi_sample.html").read_text(encoding="utf-8")
    df = parse_investing_table(html)
    assert "date" in df.columns and "vol_close" in df.columns
    assert len(df) >= 1


def test_merge_underlying_vol_keeps_ohlc():
    u = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-08-10"]),
            "underlying_open": [100.0],
            "underlying_high": [102.0],
            "underlying_low": [99.0],
            "underlying_close": [101.0],
        }
    )
    v = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-08-10"]),
            "vol_open": [19.0],
            "vol_high": [20.0],
            "vol_low": [18.5],
            "vol_close": [19.5],
        }
    )
    out = merge_underlying_vol(u, v, "investing")
    row = out.iloc[0]
    assert row["underlying_high"] == 102.0
    assert row["vol_open"] == 19.0
    assert row["vol_high"] == 20.0
    assert row["vol_low"] == 18.5
    assert row["vol_close"] == 19.5


def test_rename_ohlc_prefix_keeps_underlying_volume():
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-08-03"]),
            "open": [1.0],
            "high": [2.0],
            "low": [0.5],
            "close": [1.5],
            "volume": [10.0],
        }
    )
    out = rename_ohlc_prefix(df, "underlying")
    assert out.iloc[0]["underlying_volume"] == 10.0


def test_merge_underlying_vol_does_not_invent_weekend_underlying():
    u = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-06-26"]),
            "underlying_open": [7500.0],
            "underlying_high": [7600.0],
            "underlying_low": [7400.0],
            "underlying_close": [7460.84],
        }
    )
    v = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-06-26", "2026-06-27"]),
            "vol_close": [20.0, 21.0],
        }
    )
    out = merge_underlying_vol(u, v, "investing_api:x")
    assert list(out["date"].dt.strftime("%Y-%m-%d")) == ["2026-06-26"]
    assert len(out) == 1


def test_merge_underlying_vol_no_trailing_ffill_past_vol_end():
    """标的已有新交易日、波动率序列未到时，不得用昨日 OHLC 冒充今日。"""
    u = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-11-04", "2026-11-05"]),
            "underlying_close": [7688.0, 7353.0],
        }
    )
    v = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-11-04"]),
            "vol_open": [19.20],
            "vol_high": [19.22],
            "vol_low": [16.57],
            "vol_close": [16.61],
        }
    )
    out = merge_underlying_vol(u, v, "cboe:VIX")
    assert list(out["date"].dt.strftime("%Y-%m-%d")) == ["2026-11-04"]
    assert float(out.iloc[0]["vol_close"]) == 16.61


def test_fill_vol_date_gaps_uses_yahoo_for_missing_day(monkeypatch):
    primary = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-11-04"]),
            "vol_open": [19.20],
            "vol_high": [19.22],
            "vol_low": [16.57],
            "vol_close": [16.61],
        }
    )

    def fake_yahoo(symbol, start, end=None):
        idx = pd.to_datetime(["2026-11-04", "2026-11-05"])
        idx.name = "date"
        return pd.DataFrame(
            {
                "open": [19.20, 17.14],
                "high": [19.22, 28.36],
                "low": [16.57, 16.70],
                "close": [16.61, 28.18],
            },
            index=idx,
        )

    monkeypatch.setattr("ingest.vol_indices.fetch_yahoo_ohlc", fake_yahoo)
    bars, label = fill_vol_date_gaps(
        primary,
        "cboe:VIX",
        [SourceSpec(provider="yahoo", symbol="^VIX")],
        "2026-11-01",
        pd.to_datetime(["2026-11-04", "2026-11-05"]),
    )
    assert "yahoo" in label
    by = bars.set_index("date")
    assert float(by.loc[pd.Timestamp("2026-11-04")]["vol_close"]) == 16.61
    assert float(by.loc[pd.Timestamp("2026-11-05")]["vol_close"]) == 28.18
    assert float(by.loc[pd.Timestamp("2026-11-05")]["vol_high"]) == 28.36
    assert by.loc[pd.Timestamp("2026-11-04")]["vol_source"] == "cboe:VIX"
    assert by.loc[pd.Timestamp("2026-11-05")]["vol_source"] == "yahoo"
