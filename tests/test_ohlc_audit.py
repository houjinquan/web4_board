from pathlib import Path

import pandas as pd

from storage.ohlc_audit import audit_market
from storage.parquet_store import upsert_bars


def test_audit_market_counts_bad_rows(tmp_path):
    upsert_bars(
        "hk_hscei_vhscei",
        pd.DataFrame(
            {
                "date": pd.to_datetime(["2026-06-26", "2026-06-27"]),
                "underlying_open": [7400.0, pd.NA],
                "underlying_high": [7500.0, pd.NA],
                "underlying_low": [7300.0, pd.NA],
                "underlying_close": [7450.0, 7460.84],
                "underlying_volume": [1.0, pd.NA],
                "vol_close": [20.0, 21.0],
                "source": ["yahoo", "yahoo"],
            }
        ),
        tmp_path,
    )
    report = audit_market("hk_hscei_vhscei", tmp_path)
    assert report["rows"] == 2
    assert report["bad_rows"] == 1
    assert report["bad_samples"] == ["2026-06-27"]
    assert report["ohlc_coverage"] == 0.5
    assert 0.0 <= report["volume_coverage"] <= 1.0


def test_warn_if_unhealthy_flags_1y_gap():
    from storage.ohlc_audit import warn_if_unhealthy

    msgs = warn_if_unhealthy(
        [
            {
                "market_id": "hk_hsi_vhsi",
                "bad_rows": 0,
                "ohlc_coverage_1y": 0.99,
                "ohlc_coverage": 1.0,
            },
        ]
    )
    assert any("hk_hsi_vhsi" in m for m in msgs)
