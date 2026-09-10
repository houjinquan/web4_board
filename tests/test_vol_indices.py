from pathlib import Path

import pandas as pd

from ingest.vol_indices import merge_underlying_vol, parse_investing_table, rename_ohlc_prefix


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
