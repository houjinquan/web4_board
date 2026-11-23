# -*- coding: utf-8 -*-
"""Follower markets can reuse another market's local vol columns."""
from __future__ import annotations

import pandas as pd

from config import get_market, load_settings
from ingest.orchestrator import fetch_market_bars
from storage.parquet_store import upsert_bars


def test_yinn_uses_local_hscei_vol(tmp_path, monkeypatch):
    dates = pd.date_range("2020-01-02", periods=80, freq="B")
    hscei = pd.DataFrame(
        {
            "date": dates,
            "underlying_close": [10000 + i for i in range(80)],
            "underlying_open": [10000 + i for i in range(80)],
            "underlying_high": [10010 + i for i in range(80)],
            "underlying_low": [9990 + i for i in range(80)],
            "vol_close": [20 + i * 0.01 for i in range(80)],
            "vol_open": [20 + i * 0.01 for i in range(80)],
            "vol_high": [21 + i * 0.01 for i in range(80)],
            "vol_low": [19 + i * 0.01 for i in range(80)],
            "source": ["test"] * 80,
        }
    )
    upsert_bars("hk_hscei_vhscei", hscei, tmp_path)

    yinn_u = pd.DataFrame(
        {
            "date": dates,
            "open": [10 + i * 0.1 for i in range(80)],
            "high": [10.5 + i * 0.1 for i in range(80)],
            "low": [9.5 + i * 0.1 for i in range(80)],
            "close": [10.2 + i * 0.1 for i in range(80)],
            "volume": [1_000_000] * 80,
        }
    ).set_index("date")

    monkeypatch.setattr(
        "ingest.orchestrator.fetch_yahoo_ohlc",
        lambda symbol, start, end=None: yinn_u if symbol == "YINN" else pd.DataFrame(),
    )
    monkeypatch.setattr(
        "ingest.orchestrator.fetch_yahoo_series",
        lambda *a, **k: pd.Series(dtype=float),
    )

    market = get_market("us_yinn_vhscei")
    result = fetch_market_bars(market, load_settings(), mode="backfill", data_dir=tmp_path)
    assert result.ok
    assert len(result.bars) == 80
    assert "market_ref:hk_hscei_vhscei" in str(result.bars["source"].iloc[0])
    assert float(result.bars["vol_close"].iloc[0]) == 20.0
