import pandas as pd
import pytest

from storage.parquet_store import read_bars, upsert_bars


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
