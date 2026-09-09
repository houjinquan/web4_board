from pathlib import Path

import pandas as pd

from ingest.vol_indices import merge_underlying_vol, parse_investing_table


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
