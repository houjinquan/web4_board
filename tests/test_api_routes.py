import json

import pandas as pd
from fastapi.testclient import TestClient

from api.main import create_app
from metrics.build_cache import rebuild_market_cache, rebuild_summary, write_market_cache, write_summary_cache
from storage.parquet_store import upsert_bars


def _seed(tmp_path):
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


def test_summary_requires_auth(tmp_path, monkeypatch):
    monkeypatch.setenv("WEB4_BOARD_USER", "u")
    monkeypatch.setenv("WEB4_BOARD_PASSWORD", "p")
    _seed(tmp_path)
    app = create_app(data_dir=tmp_path)
    client = TestClient(app)
    assert client.get("/api/summary").status_code == 401
    r = client.get("/api/summary", auth=("u", "p"))
    assert r.status_code == 200


def test_series_has_realized_vol(tmp_path, monkeypatch):
    monkeypatch.setenv("WEB4_BOARD_USER", "u")
    monkeypatch.setenv("WEB4_BOARD_PASSWORD", "p")
    _seed(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.get("/api/markets/us_spx_vix/series?range=3M", auth=("u", "p"))
    body = r.json()
    assert "realized_vol_pct" in body
    assert "divergence_markers" in body


def test_summary_has_job_group_and_regime(tmp_path, monkeypatch):
    monkeypatch.setenv("WEB4_BOARD_USER", "u")
    monkeypatch.setenv("WEB4_BOARD_PASSWORD", "p")
    _seed(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.get("/api/summary", auth=("u", "p"))
    body = r.json()
    assert r.headers.get("cache-control") == "no-store"
    assert "regime" in body
    assert body["regime"]["code"] in {"no_data", "high_panic", "low_vol", "divergent"}
    assert body["markets"][0]["job_group"] in {"us", "asia"}


def test_series_6m_and_ohlc_fields(tmp_path, monkeypatch):
    monkeypatch.setenv("WEB4_BOARD_USER", "u")
    monkeypatch.setenv("WEB4_BOARD_PASSWORD", "p")
    _seed(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.get("/api/markets/us_spx_vix/series?range=6M", auth=("u", "p"))
    assert r.status_code == 200
    body = r.json()
    assert "source" in body
    assert "as_of" in body
    assert "underlying_ohlc" in body
    assert "vol_ohlc_available" in body


def test_detail_has_stats(tmp_path, monkeypatch):
    monkeypatch.setenv("WEB4_BOARD_USER", "u")
    monkeypatch.setenv("WEB4_BOARD_PASSWORD", "p")
    _seed(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.get("/api/markets/us_spx_vix", auth=("u", "p"))
    body = r.json()
    assert "1M" in body["stats_by_window"]
    assert "vol_zone" in body["market_regime"]


def test_refresh_market_returns_202(tmp_path, monkeypatch):
    monkeypatch.setenv("WEB4_BOARD_USER", "u")
    monkeypatch.setenv("WEB4_BOARD_PASSWORD", "p")
    _seed(tmp_path)

    def fake_refresh(market, data_dir, settings=None, mode="intraday"):
        return True

    monkeypatch.setattr("api.refresh_service.refresh_market", fake_refresh)
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.post(
        "/api/refresh",
        json={"scope": "market", "market_id": "us_spx_vix"},
        auth=("u", "p"),
    )
    assert r.status_code == 202
    assert r.json()["state"] == "running"


def test_refresh_invalid_market_400(tmp_path, monkeypatch):
    monkeypatch.setenv("WEB4_BOARD_USER", "u")
    monkeypatch.setenv("WEB4_BOARD_PASSWORD", "p")
    _seed(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.post(
        "/api/refresh",
        json={"scope": "market", "market_id": "nope"},
        auth=("u", "p"),
    )
    assert r.status_code == 400


def test_refresh_status_idle(tmp_path, monkeypatch):
    monkeypatch.setenv("WEB4_BOARD_USER", "u")
    monkeypatch.setenv("WEB4_BOARD_PASSWORD", "p")
    _seed(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.get("/api/refresh/status", auth=("u", "p"))
    assert r.status_code == 200
    assert r.json()["state"] == "idle"
