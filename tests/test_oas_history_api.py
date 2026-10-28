"""OAS Daily history API for options tab."""

from __future__ import annotations

from contextlib import contextmanager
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
            "iv_rank": [0.4, 0.41],
            "vwiv": [0.45, 0.46],
            "skew_25d": [-0.01, -0.02],
            "term_structure": [0.01, 0.02],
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
    assert body["as_of"] == "2026-10-23"


def test_options_refresh_oas_failure_does_not_fail_job(tmp_path, monkeypatch):
    from api.options_refresh_service import read_options_refresh_status, run_options_rebuild

    monkeypatch.setenv("WEB4_OPTION_ROOT", str(tmp_path / "web4_option"))
    monkeypatch.setattr(
        "api.options_refresh_service.refresh_option_prices",
        lambda *a, **k: {"ok": ["USAR"], "failed": [], "skipped": []},
    )
    monkeypatch.setattr(
        "api.options_refresh_service.write_options_cache",
        lambda *a, **k: None,
    )
    monkeypatch.setattr(
        "api.options_refresh_service.option_chip_tickers",
        lambda: ["USAR"],
    )

    def boom(*a, **k):
        raise RuntimeError("oas down")

    monkeypatch.setattr(
        "api.options_refresh_service._best_effort_oas_daily_update",
        boom,
    )

    run_options_rebuild(tmp_path, ticker="USAR", force=True)
    status = read_options_refresh_status(tmp_path)
    assert status["state"] == "done"
    assert not status.get("error")


def test_best_effort_oas_uses_web4_option_path(tmp_path, monkeypatch):
    from api import options_refresh_service as svc

    entered: list[Path] = []
    runs: list[tuple] = []

    @contextmanager
    def fake_path(root):
        entered.append(Path(root).resolve())
        yield

    class Ok:
        status = "ok"
        error = None

    def fake_run(ticker, *, root=None, **kwargs):
        runs.append((str(ticker).upper(), Path(root) if root else None))
        return Ok()

    monkeypatch.setattr(svc, "web4_option_path", fake_path)
    monkeypatch.setattr(svc, "_run_oas_daily_update", fake_run)

    option_root = (tmp_path / "web4_option").resolve()
    option_root.mkdir()
    svc._best_effort_oas_daily_update(option_root, "mp")
    assert entered == [option_root]
    assert runs == [("MP", option_root / "data" / "oas_daily")]
