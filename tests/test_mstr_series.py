# -*- coding: utf-8 -*-
"""IBIT series no longer carries the MSTR sidecar pair payload."""
from __future__ import annotations

import pandas as pd
from fastapi.testclient import TestClient

from api.main import create_app
from metrics.build_cache import rebuild_market_cache, rebuild_summary, write_market_cache, write_summary_cache
from storage.parquet_store import upsert_bars


def _seed_ibit(tmp_path):
    dates = pd.date_range("2024-01-02", periods=40, freq="B")
    df = pd.DataFrame(
        {
            "date": dates,
            "underlying_close": [100 + i * 0.5 for i in range(40)],
            "underlying_open": [100 + i * 0.5 for i in range(40)],
            "underlying_high": [101 + i * 0.5 for i in range(40)],
            "underlying_low": [99 + i * 0.5 for i in range(40)],
            "vol_close": [40 + i * 0.1 for i in range(40)],
            "source": ["test"] * 40,
        }
    )
    upsert_bars("us_ibit_bitvx", df, tmp_path)
    cache = rebuild_market_cache("us_ibit_bitvx", tmp_path)
    write_market_cache(tmp_path, cache)
    write_summary_cache(tmp_path, rebuild_summary(tmp_path))


def test_ibit_series_has_no_mstr_pair_payload(tmp_path):
    _seed_ibit(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    body = client.get(
        "/api/markets/us_ibit_bitvx/series?range=ALL&overlays=p_v_link_ol"
    ).json()
    assert body.get("mstr_available") in (False, None)
    assert body.get("mstr_close") in ([], None)
    assert body.get("mstr_strategy_windows") in ({}, None)
