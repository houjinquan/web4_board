from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient

from api.macro_refresh_service import MACRO_TABS, run_macro_rebuild, run_macro_refresh
from api.main import create_app
from ingest.company_cash import COMPANY_FAMILY_TICKERS


def test_macro_tabs_include_supply():
    assert "supply" in MACRO_TABS
    assert MACRO_TABS[MACRO_TABS.index("supply") + 1] == "capex"


def test_rebuild_mode_does_not_fetch_efa(tmp_path, monkeypatch):
    called = {"efa": False, "cash": False}

    def mark_efa(*_a, **_k):
        called["efa"] = True
        return pd.DataFrame(columns=["date", "value", "source"])

    def mark_cash(*_a, **_k):
        called["cash"] = True
        return pd.DataFrame()

    monkeypatch.setattr("ingest.macro_efa.fetch_efa_series", mark_efa)
    monkeypatch.setattr("ingest.macro_orchestrator.fetch_efa_series", mark_efa)
    monkeypatch.setattr("ingest.company_cash.refresh_company_cash", mark_cash)
    monkeypatch.setattr("ingest.macro_orchestrator.refresh_company_cash", mark_cash)
    monkeypatch.setenv("WEB4_BOARD_REFRESH_INGEST", "0")
    monkeypatch.setattr("api.macro_refresh_service.maybe_auto_sync", lambda *a, **k: None)

    run_macro_rebuild(tmp_path, tab="supply", force=True)

    assert called["efa"] is False
    assert called["cash"] is False


def test_supply_refresh_walks_twelve_cash_tickers(tmp_path, monkeypatch):
    fetched = []
    cash = []

    def fake_fetch(series, start, data_dir, **kwargs):
        fetched.append(series.id)
        return pd.DataFrame()

    def fake_cash(ticker, data_dir):
        cash.append(ticker)
        return pd.DataFrame()

    monkeypatch.setattr("ingest.macro_orchestrator.ingest_enabled", lambda: True)
    monkeypatch.setattr("ingest.macro_orchestrator.maybe_auto_sync", lambda *a, **k: None)
    monkeypatch.setattr("ingest.macro_orchestrator.fetch_one_raw", fake_fetch)
    monkeypatch.setattr("ingest.macro_orchestrator.refresh_company_cash", fake_cash)
    monkeypatch.setattr("api.macro_refresh_service.maybe_auto_sync", lambda *a, **k: None)
    monkeypatch.setattr("api.macro_refresh_service.refresh_cn_macro", lambda *a, **k: None)

    run_macro_refresh(tmp_path, tab="supply", force=True)

    assert set(fetched) >= {"eq_net", "eq_ipo", "eq_seo"}
    assert "dgs10" not in fetched
    assert cash == list(COMPANY_FAMILY_TICKERS)
    assert len(cash) == 12


def test_header_macro_refresh_walks_twelve_then_china(tmp_path, monkeypatch):
    order = []

    def fake_cash(ticker, data_dir):
        order.append(f"cash:{ticker}")
        return pd.DataFrame()

    def fake_cn(*_a, **_k):
        order.append("cn")

    def fake_fetch(series, start, data_dir, **kwargs):
        if not order or order[-1] != "macro":
            order.append("macro")
        return pd.DataFrame()

    monkeypatch.setattr("ingest.macro_orchestrator.ingest_enabled", lambda: True)
    monkeypatch.setattr("ingest.macro_orchestrator.maybe_auto_sync", lambda *a, **k: None)
    monkeypatch.setattr("ingest.macro_orchestrator.fetch_one_raw", fake_fetch)
    monkeypatch.setattr("ingest.macro_orchestrator.refresh_company_cash", fake_cash)
    monkeypatch.setattr("api.macro_refresh_service.refresh_cn_macro", fake_cn)
    monkeypatch.setattr("api.macro_refresh_service.maybe_auto_sync", lambda *a, **k: None)

    run_macro_refresh(tmp_path, tab=None, force=True)

    assert "macro" in order
    cash_start = order.index("macro") + 1
    assert order[cash_start:cash_start + 12] == [f"cash:{t}" for t in COMPANY_FAMILY_TICKERS]
    assert order[-1] == "cn"


def test_options_prices_job_does_not_import_company_cash():
    text = Path("api/options_refresh_service.py").read_text(encoding="utf-8")
    assert "refresh_company_cash" not in text
    assert "company_cash" not in text


def test_labor_tab_refresh_fetches_labor_and_growth(tmp_path, monkeypatch):
    fetched = []

    def fake_fetch(series, start, data_dir, **kwargs):
        fetched.append(series.id)
        return pd.DataFrame()

    monkeypatch.setattr("ingest.macro_orchestrator.ingest_enabled", lambda: True)
    monkeypatch.setattr("ingest.macro_orchestrator.maybe_auto_sync", lambda *a, **k: None)
    monkeypatch.setattr("ingest.macro_orchestrator.fetch_one_raw", fake_fetch)
    monkeypatch.setattr("ingest.macro_orchestrator.rebuild_macro_tab_cache", lambda *a, **k: None)
    monkeypatch.setattr("api.macro_refresh_service.maybe_auto_sync", lambda *a, **k: None)

    run_macro_refresh(tmp_path, tab="labor", force=True)

    assert set(fetched) >= {"payems", "gdpc1"}


def test_labor_tab_narrow_sync_includes_growth_cache(tmp_path, monkeypatch):
    sync_calls = []

    monkeypatch.setattr("ingest.macro_orchestrator.ingest_enabled", lambda: False)
    monkeypatch.setattr("ingest.macro_orchestrator.maybe_auto_sync", lambda *a, **k: None)
    monkeypatch.setattr("ingest.macro_orchestrator.rebuild_macro_tab_cache", lambda *a, **k: None)
    monkeypatch.setattr(
        "api.macro_refresh_service.maybe_auto_sync",
        lambda *a, **k: sync_calls.append(k),
    )

    run_macro_refresh(tmp_path, tab="labor", force=True)

    assert len(sync_calls) == 1
    rels = sync_calls[0]["relpaths"]
    assert "cache/macro/families/labor.json" in rels
    assert "cache/macro/families/growth.json" in rels


def test_growth_tab_refresh_stamps_labor_and_growth(tmp_path, monkeypatch):
    from api.refresh_stamps import read_stamps

    monkeypatch.setattr("ingest.macro_orchestrator.ingest_enabled", lambda: False)
    monkeypatch.setattr("ingest.macro_orchestrator.maybe_auto_sync", lambda *a, **k: None)
    monkeypatch.setattr("api.macro_refresh_service.maybe_auto_sync", lambda *a, **k: None)

    def fake_refresh_tab(data_dir, tab, **kwargs):
        from ingest.macro_orchestrator import rebuild_macro_tab_cache
        rebuild_macro_tab_cache(tab, data_dir)

    monkeypatch.setattr("api.macro_refresh_service.refresh_macro_tab", fake_refresh_tab)
    monkeypatch.setenv("WEB4_BOARD_REFRESH_INGEST", "0")

    run_macro_refresh(tmp_path, tab="growth", force=True)
    stamps = read_stamps(tmp_path)
    macro_tabs = stamps.get("macro_tabs") or {}
    assert macro_tabs.get("labor")
    assert macro_tabs.get("growth")


def test_rates_tab_refresh_skips_daily_yields(tmp_path, monkeypatch):
    fetched = []
    monkeypatch.setattr("ingest.macro_orchestrator.ingest_enabled", lambda: True)
    monkeypatch.setattr("ingest.macro_orchestrator.maybe_auto_sync", lambda *a, **k: None)
    monkeypatch.setattr(
        "ingest.macro_orchestrator.fetch_one_raw",
        lambda series, start, data_dir, **k: fetched.append(series.id) or __import__("pandas").DataFrame(),
    )
    monkeypatch.setattr("api.macro_refresh_service.maybe_auto_sync", lambda *a, **k: None)
    from api.macro_refresh_service import run_macro_refresh
    run_macro_refresh(tmp_path, tab="rates", force=True)
    assert "dgs10" not in fetched


def test_labor_growth_refresh_202_uses_combined_series_count(tmp_path, monkeypatch):
    from ingest.macro_orchestrator import (
        iter_raw_series_for_labor_growth_panels,
        iter_raw_series_for_tab,
    )

    combined = len(iter_raw_series_for_labor_growth_panels())
    labor_only = len(iter_raw_series_for_tab("labor"))
    growth_only = len(iter_raw_series_for_tab("growth"))
    assert combined > labor_only
    assert combined > growth_only

    monkeypatch.setenv("WEB4_BOARD_ADMIN_EMAIL", "boss@example.com")
    monkeypatch.setattr("api.macro_routes.run_macro_refresh", lambda *a, **k: None)
    monkeypatch.setattr("api.macro_routes.run_macro_rebuild", lambda *a, **k: None)
    monkeypatch.setattr("api.macro_routes.ingest_enabled", lambda: True)
    client = TestClient(create_app(data_dir=tmp_path))
    token = client.post(
        "/api/auth/register",
        json={"email": "boss@example.com", "password": "password1"},
    ).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    for tab in ("labor", "growth"):
        r = client.post(
            "/api/macro/refresh",
            json={"tab": tab, "force": True},
            headers=headers,
        )
        assert r.status_code == 202, tab
        assert r.json()["progress"]["total"] == combined
        assert r.json()["progress"]["total"] != labor_only
        assert r.json()["skipped"] == []


def test_labor_refresh_202_skips_only_when_both_tabs_fresh(tmp_path, monkeypatch):
    from api.refresh_stamps import remember, today_bj
    from ingest.macro_orchestrator import LABOR_GROWTH_PANEL_TABS, iter_raw_series_for_labor_growth_panels

    combined = len(iter_raw_series_for_labor_growth_panels())
    remember(tmp_path, macro_tabs=["labor"])
    monkeypatch.setenv("WEB4_BOARD_ADMIN_EMAIL", "boss@example.com")
    monkeypatch.setattr("api.macro_routes.run_macro_refresh", lambda *a, **k: None)
    monkeypatch.setattr("api.macro_routes.run_macro_rebuild", lambda *a, **k: None)
    monkeypatch.setattr("api.macro_routes.ingest_enabled", lambda: True)
    client = TestClient(create_app(data_dir=tmp_path))
    token = client.post(
        "/api/auth/register",
        json={"email": "boss@example.com", "password": "password1"},
    ).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    labor_only_fresh = client.post(
        "/api/macro/refresh",
        json={"tab": "labor", "force": False},
        headers=headers,
    )
    assert labor_only_fresh.status_code == 202
    assert labor_only_fresh.json()["progress"]["total"] == combined
    assert labor_only_fresh.json()["skipped"] == []

    remember(tmp_path, macro_tabs=list(LABOR_GROWTH_PANEL_TABS))
    assert today_bj()
    both_fresh = client.post(
        "/api/macro/refresh",
        json={"tab": "growth", "force": False},
        headers=headers,
    )
    assert both_fresh.status_code == 202
    assert both_fresh.json()["progress"]["total"] == combined
    assert set(both_fresh.json()["skipped"]) == {"macro:labor", "macro:growth"}


def test_macro_refresh_accepts_supply_tab(tmp_path, monkeypatch):

    monkeypatch.setenv("WEB4_BOARD_ADMIN_EMAIL", "boss@example.com")
    monkeypatch.setattr("api.macro_routes.run_macro_refresh", lambda *a, **k: None)
    monkeypatch.setattr("api.macro_routes.run_macro_rebuild", lambda *a, **k: None)
    monkeypatch.setattr("api.macro_routes.ingest_enabled", lambda: True)
    client = TestClient(create_app(data_dir=tmp_path))
    token = client.post(
        "/api/auth/register",
        json={"email": "boss@example.com", "password": "password1"},
    ).json()["token"]
    r = client.post(
        "/api/macro/refresh",
        json={"tab": "supply", "force": True},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 202
    assert r.json()["state"] == "running"
    assert r.json()["market_id"] == "supply"
