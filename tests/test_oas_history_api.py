"""OAS Daily history API for options tab."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api.main import create_app


def _plant_oas_parquet(option_root: Path, ticker: str = "MP") -> Path:
    base = option_root / "data" / "oas_daily" / "parquet"
    base.mkdir(parents=True, exist_ok=True)
    path = base / f"{ticker}.parquet"
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-10-22", "2026-10-23"]),
            "price": [10.0, 10.5],
            "max_pain": [11.0, 12.0],
            "atm_iv": [0.5, 0.55],
            "atm_iv_7d": [0.4, 0.42],
            "atm_iv_30d": [0.5, 0.55],
            "atm_iv_90d": [0.6, 0.58],
            "gex_assumed": [-1.0, -2.0],
            "gex_long_oi": [10.0, 20.0],
            "dex_put_minus_call": [1.0, 2.0],
            "vega_exp_assumed": [1.0, 1.0],
            "vega_exp_long_oi": [3.0, 4.0],
            "vanna_assumed": [1.0, 1.0],
            "vanna_long_oi": [5.0, 6.0],
            "charm_flow_assumed": [1.0, 1.0],
            "charm_flow_long_oi": [7.0, 8.0],
            "vomma_assumed": [1.0, 1.0],
            "vomma_long_oi": [9.0, 10.0],
            "put_call": [0.6, 0.7],
            "expected_move": [0.04, 0.05],
            "hv_20d": [0.3, 0.31],
            "hv_60d": [0.35, 0.36],
            "iv_rank": [0.4, 0.41],
            "iv_percentile": [0.2, 0.21],
            "vwiv": [0.45, 0.46],
            "skew_25d": [-0.01, -0.02],
            "skew_10d": [-0.03, -0.04],
            "call_iv_25d": [0.52, 0.53],
            "put_iv_25d": [0.51, 0.52],
            "term_structure": [0.01, 0.02],
            "gamma_concentration": [0.1, 0.12],
            "dividend_yield": [None, None],
            "risk_free_rate": [0.04, 0.04],
            "spread": [0.01, 0.01],
            "call_volume": [100.0, 110.0],
            "put_volume": [80.0, 90.0],
            "call_oi": [1000.0, 1100.0],
            "put_oi": [900.0, 950.0],
        }
    )
    df.to_parquet(path, index=False)
    return path


def test_oas_history_missing_returns_empty_payload(tmp_path, monkeypatch):
    option_root = tmp_path / "web4_option"
    option_root.mkdir()
    monkeypatch.setenv("WEB4_OPTION_ROOT", str(option_root))
    client = TestClient(create_app(data_dir=tmp_path / "board_data"))
    r = client.get("/api/options/QQQ/oas-history")
    assert r.status_code == 200
    body = r.json()
    assert body["missing"] is True
    assert body["ticker"] == "QQQ"
    assert body["dates"] == []
    assert body["columns"] == {}


def test_oas_history_reads_parquet(tmp_path, monkeypatch):
    option_root = tmp_path / "web4_option"
    _plant_oas_parquet(option_root, "MP")
    monkeypatch.setenv("WEB4_OPTION_ROOT", str(option_root))
    client = TestClient(create_app(data_dir=tmp_path / "board_data"))
    body = client.get("/api/options/MP/oas-history").json()
    assert body["missing"] is False
    assert body["ticker"] == "MP"
    assert body["dates"] == ["2026-10-22", "2026-10-23"]
    assert "price" in body["columns"]
    assert len(body["columns"]["price"]) == 2
    assert body["columns"]["price"][-1] == pytest.approx(10.5)
    assert body["columns"]["gex_long_oi"][-1] == pytest.approx(20.0)
    assert body["columns"]["vega_exp_long_oi"][-1] == pytest.approx(4.0)
    assert body["columns"]["atm_iv_7d"][-1] == pytest.approx(0.42)
    assert body["columns"]["hv_60d"][-1] == pytest.approx(0.36)
    assert body["columns"]["iv_percentile"][-1] == pytest.approx(0.21)
    assert body["columns"]["skew_10d"][-1] == pytest.approx(-0.04)
    assert body["columns"]["gamma_concentration"][-1] == pytest.approx(0.12)
    assert body["as_of"] == "2026-10-23"


def test_oas_snaps_returns_card_fields_without_full_history(tmp_path, monkeypatch):
    """Overview/home cards only need last-day price/IV/max_pain (+1d deltas)."""
    option_root = tmp_path / "web4_option"
    _plant_oas_parquet(option_root, "MP")
    _plant_oas_parquet(option_root, "QQQ")
    monkeypatch.setenv("WEB4_OPTION_ROOT", str(option_root))
    client = TestClient(create_app(data_dir=tmp_path / "board_data"))

    body = client.get("/api/options/oas-snaps?tickers=MP,QQQ,MISSING").json()
    assert body["snaps"]
    by_id = {row["ticker"]: row for row in body["snaps"]}

    mp = by_id["MP"]
    assert mp["missing"] is False
    assert mp["as_of"] == "2026-10-23"
    assert mp["price"] == pytest.approx(10.5)
    assert mp["price_change_1d"] == pytest.approx(0.5)
    assert mp["price_change_1d_pct"] == pytest.approx(5.0)
    assert mp["atm_iv"] == pytest.approx(0.55)
    assert mp["iv_change_1d_pp"] == pytest.approx(5.0)
    assert mp["iv_change_1d_pct"] == pytest.approx(10.0)
    assert mp["max_pain"] == pytest.approx(12.0)
    assert "dates" not in mp
    assert "columns" not in mp
    assert "gates" not in mp

    assert by_id["QQQ"]["missing"] is False
    assert by_id["MISSING"]["missing"] is True
    assert by_id["MISSING"]["price"] is None


def test_oas_snaps_defaults_to_chip_tickers(tmp_path, monkeypatch):
    option_root = tmp_path / "web4_option"
    _plant_oas_parquet(option_root, "SPY")
    monkeypatch.setenv("WEB4_OPTION_ROOT", str(option_root))
    monkeypatch.setattr(
        "api.options_routes.option_chip_tickers",
        lambda: ["SPY", "QQQ"],
    )
    client = TestClient(create_app(data_dir=tmp_path / "board_data"))

    body = client.get("/api/options/oas-snaps").json()
    tickers = [row["ticker"] for row in body["snaps"]]
    assert tickers == ["SPY", "QQQ"]
    assert body["snaps"][0]["missing"] is False
    assert body["snaps"][1]["missing"] is True


def test_options_overview_uses_oas_snaps_not_full_history():
    """Regression: hub cards must not fan out /oas-history (multi-MB + gates)."""
    root = Path(__file__).resolve().parents[1] / "web" / "js"
    home = (root / "home.js").read_text(encoding="utf-8")
    overview = (root / "overview.js").read_text(encoding="utf-8")
    assert "/api/options/oas-snaps" in home
    assert "loadOasSnaps" in overview
    assert "oas-history" not in overview
    assert "Promise.all(list.map((ticker) => loadOasSnap(ticker)))" not in overview
    assert "Promise.all(HOME_OPTION_TICKERS.map((ticker) => loadOasSnap(ticker)))" not in home
