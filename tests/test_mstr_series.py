# -*- coding: utf-8 -*-
from __future__ import annotations

import pandas as pd
from fastapi.testclient import TestClient

from api.main import create_app
from ingest.mstr import mstr_parquet_path
from metrics.build_cache import rebuild_market_cache, rebuild_summary, write_market_cache, write_summary_cache
from storage.parquet_store import upsert_bars


def _seed_ibit(tmp_path, *, with_mstr: bool = True):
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
    if with_mstr:
        mstr = pd.DataFrame(
            {
                "date": dates,
                "open": [200 + i for i in range(40)],
                "high": [201 + i for i in range(40)],
                "low": [199 + i for i in range(40)],
                "close": [200.5 + i for i in range(40)],
            }
        )
        path = mstr_parquet_path(tmp_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        mstr.to_parquet(path, index=False)
    cache = rebuild_market_cache("us_ibit_bitvx", tmp_path)
    write_market_cache(tmp_path, cache)
    write_summary_cache(tmp_path, rebuild_summary(tmp_path))


def test_ibit_series_includes_mstr_pair_windows(tmp_path):
    _seed_ibit(tmp_path, with_mstr=True)
    client = TestClient(create_app(data_dir=tmp_path))
    body = client.get(
        "/api/markets/us_ibit_bitvx/series?range=ALL&overlays=p_v_link_ol"
    ).json()
    assert body["mstr_available"] is True
    assert len(body["mstr_close"]) == len(body["dates"])
    assert any(v is not None for v in body["mstr_close"])
    pair = body["mstr_strategy_windows"]["p_v_link_ol"]["ALL"]
    assert "ibit_curve" in pair and "mstr_curve" in pair
    assert "ibit_metrics" in pair and "mstr_metrics" in pair
    assert len(pair["ibit_curve"]) == len(body["dates"])
    assert len(pair["mstr_curve"]) == len(body["dates"])


def test_ibit_series_without_mstr_file(tmp_path):
    _seed_ibit(tmp_path, with_mstr=False)
    client = TestClient(create_app(data_dir=tmp_path))
    body = client.get(
        "/api/markets/us_ibit_bitvx/series?range=ALL&overlays=p_v_link_ol"
    ).json()
    assert body["mstr_available"] is False
    assert body["mstr_strategy_windows"] == {}


def test_other_market_has_no_mstr_pair(tmp_path):
    df = pd.DataFrame(
        {
            "date": pd.date_range("2026-01-01", periods=30, freq="B"),
            "underlying_close": [100 + i * 0.5 for i in range(30)],
            "vol_close": [20 + i * 0.1 for i in range(30)],
            "source": ["test"] * 30,
        }
    )
    upsert_bars("us_spx_vix", df, tmp_path)
    cache = rebuild_market_cache("us_spx_vix", tmp_path)
    write_market_cache(tmp_path, cache)
    write_summary_cache(tmp_path, rebuild_summary(tmp_path))
    client = TestClient(create_app(data_dir=tmp_path))
    body = client.get(
        "/api/markets/us_spx_vix/series?range=3M&overlays=p_v_link_ol"
    ).json()
    assert body.get("mstr_available") in (False, None)
    assert body.get("mstr_strategy_windows") in ({}, None)
