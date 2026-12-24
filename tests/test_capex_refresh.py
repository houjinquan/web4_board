import json
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient

from api.macro_refresh_service import MACRO_TABS, run_macro_rebuild, run_macro_refresh
from api.main import create_app
from ingest.company_cash import CAPEX_TAB_TICKERS, COMPANY_FAMILY_TICKERS, capex_cache_id
from ingest.macro_orchestrator import iter_raw_series_for_tab
from metrics.build_macro_cache import rebuild_macro_tab_cache
from scripts.sync_to_aliyun import macro_tab_cache_relpaths
from storage.company_cash_store import write_company_cash


def _write_cash(ticker: str, data_dir: Path, capex: float) -> None:
    write_company_cash(
        ticker,
        pd.DataFrame(
            {
                "period_end": ["2025-12-31", "2026-03-31"],
                "ocf": [40.0, 41.0],
                "capex": [30.0, capex],
                "gap": [10.0, 41.0 - capex],
                "net_share_issuance": [1.0, 2.0],
                "source": ["sec", "sec"],
            }
        ),
        data_dir,
    )


def test_macro_tabs_place_capex_after_supply():
    assert MACRO_TABS[MACRO_TABS.index("supply") + 1] == "capex"


def test_capex_refresh_walks_six_cash_tickers(tmp_path, monkeypatch):
    cash = []

    def fake_cash(ticker, data_dir):
        cash.append(ticker)
        return pd.DataFrame()

    monkeypatch.setattr("ingest.macro_orchestrator.ingest_enabled", lambda: True)
    monkeypatch.setattr("ingest.macro_orchestrator.maybe_auto_sync", lambda *a, **k: None)
    monkeypatch.setattr("ingest.macro_orchestrator.refresh_company_cash", fake_cash)
    monkeypatch.setattr("api.macro_refresh_service.maybe_auto_sync", lambda *a, **k: None)

    run_macro_refresh(tmp_path, tab="capex", force=True)

    assert cash == list(CAPEX_TAB_TICKERS)


def test_capex_same_day_refresh_rebuilds_tables(tmp_path, monkeypatch):
    from api.refresh_stamps import remember

    rebuilt = []
    remember(tmp_path, macro_tabs=["capex"])
    monkeypatch.setattr(
        "api.macro_refresh_service.rebuild_macro_tab_cache",
        lambda tab, data_dir: rebuilt.append(tab),
    )
    monkeypatch.setattr("ingest.macro_orchestrator.ingest_enabled", lambda: True)
    run_macro_refresh(tmp_path, tab="capex", force=False)
    assert "capex" in rebuilt


def test_capex_same_day_refresh_skips_sec_yahoo(tmp_path, monkeypatch):
    from api.refresh_stamps import remember

    cash = []
    remember(tmp_path, macro_tabs=["capex"])
    monkeypatch.setattr("ingest.macro_orchestrator.ingest_enabled", lambda: True)
    monkeypatch.setattr("ingest.macro_orchestrator.maybe_auto_sync", lambda *a, **k: None)
    monkeypatch.setattr(
        "ingest.macro_orchestrator.refresh_company_cash",
        lambda ticker, data_dir: cash.append(ticker) or pd.DataFrame(),
    )
    monkeypatch.setattr(
        "api.macro_refresh_service.rebuild_macro_tab_cache",
        lambda tab, data_dir: None,
    )
    monkeypatch.setattr("api.macro_refresh_service.maybe_auto_sync", lambda *a, **k: None)
    run_macro_refresh(tmp_path, tab="capex", force=False)
    assert cash == []


def test_capex_rebuild_same_day_reloads_tables(tmp_path, monkeypatch):
    from api.refresh_stamps import remember

    rebuilt = []
    remember(tmp_path, macro_tabs=["capex"])
    monkeypatch.setattr(
        "api.macro_refresh_service.rebuild_macro_tab_cache",
        lambda tab, data_dir: rebuilt.append(tab),
    )
    monkeypatch.setattr("api.macro_refresh_service.maybe_auto_sync", lambda *a, **k: None)
    run_macro_rebuild(tmp_path, tab="capex", force=False)
    assert "capex" in rebuilt


def test_rebuild_mode_does_not_fetch_capex_cash(tmp_path, monkeypatch):
    called = {"cash": False}

    def mark_cash(*_a, **_k):
        called["cash"] = True
        return pd.DataFrame()

    monkeypatch.setattr("ingest.company_cash.refresh_company_cash", mark_cash)
    monkeypatch.setattr("ingest.macro_orchestrator.refresh_company_cash", mark_cash)
    monkeypatch.setenv("WEB4_BOARD_REFRESH_INGEST", "0")
    monkeypatch.setattr("api.macro_refresh_service.maybe_auto_sync", lambda *a, **k: None)

    run_macro_rebuild(tmp_path, tab="capex", force=True)

    assert called["cash"] is False


def test_daily_rates_refresh_skips_company_cash(tmp_path, monkeypatch):
    from ingest.macro_orchestrator import MACRO_DAILY_FREQUENCIES, refresh_all_macro

    cash = []
    monkeypatch.setattr("ingest.macro_orchestrator.ingest_enabled", lambda: True)
    monkeypatch.setattr("ingest.macro_orchestrator.maybe_auto_sync", lambda *a, **k: None)
    monkeypatch.setattr(
        "ingest.macro_orchestrator.fetch_one_raw",
        lambda *a, **k: pd.DataFrame(),
    )
    monkeypatch.setattr(
        "ingest.macro_orchestrator.refresh_company_cash",
        lambda ticker, data_dir: cash.append(ticker) or pd.DataFrame(),
    )
    monkeypatch.setattr("ingest.macro_orchestrator.rebuild_all_macro_cache", lambda *a, **k: None)
    refresh_all_macro(
        tmp_path,
        ingest=True,
        frequencies=MACRO_DAILY_FREQUENCIES,
        auto_sync=False,
    )
    assert cash == []


def test_macro_refresh_totals_full_scope_not_capex_tab(tmp_path, monkeypatch):
    from ingest.macro_orchestrator import MACRO_NON_DAILY_FREQUENCIES, iter_raw_series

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
        json={"force": True},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 202
    assert r.json()["state"] == "running"
    raw = len(iter_raw_series(frequencies=MACRO_NON_DAILY_FREQUENCIES))
    assert r.json()["progress"]["total"] == raw + len(COMPANY_FAMILY_TICKERS)


def test_supply_tab_cache_relpaths_include_capex_json():
    rels = macro_tab_cache_relpaths("supply")
    for ticker in COMPANY_FAMILY_TICKERS:
        assert f"parquet/company_cash/{ticker}.parquet" in rels
        assert f"cache/macro/families/{ticker}.json" in rels
    for ticker in CAPEX_TAB_TICKERS:
        assert f"cache/macro/families/{capex_cache_id(ticker)}.json" in rels
    assert "cache/macro/families/six.json" in rels


def test_capex_tab_cache_relpaths_include_six_and_supply_json():
    rels = macro_tab_cache_relpaths("capex")
    for ticker in CAPEX_TAB_TICKERS:
        assert f"parquet/company_cash/{ticker}.parquet" in rels
        assert f"cache/macro/families/{capex_cache_id(ticker)}.json" in rels
        assert f"cache/macro/families/{ticker}.json" in rels
    assert "cache/macro/families/six.json" in rels
    assert "parquet/company_cash/AAPL.parquet" not in rels
    assert "cache/macro/families/AAPL.json" not in rels


def _stale_cash_summary(tmp_path: Path) -> None:
    summary_dir = tmp_path / "cache" / "macro"
    summary_dir.mkdir(parents=True)
    stale = {
        "id": "GOOGL",
        "charts": [{"series_id": "capex", "latest": 1.0}],
    }
    (summary_dir / "summary.json").write_text(
        json.dumps(
            {
                "groups": [
                    {"id": "supply", "families": [stale], "indicators": []},
                    {"id": "capex", "families": [stale], "indicators": []},
                ]
            }
        ),
        encoding="utf-8",
    )


def test_supply_tab_rebuild_keeps_capex_summary_current(tmp_path):
    _stale_cash_summary(tmp_path)
    _write_cash("GOOGL", tmp_path, capex=77.0)
    payload = rebuild_macro_tab_cache("supply", tmp_path)
    capex = next(g for g in payload["groups"] if g["id"] == "capex")
    googl = next(f for f in capex["families"] if f["id"] == "GOOGL")
    capex_chart = next(c for c in googl["charts"] if c["series_id"] == "capex")
    assert capex_chart["latest"] == 77.0
    supply = next(g for g in payload["groups"] if g["id"] == "supply")
    assert any(f["id"] == "GOOGL" for f in supply["families"])


def test_capex_tab_rebuild_keeps_supply_summary_current(tmp_path):
    _stale_cash_summary(tmp_path)
    _write_cash("GOOGL", tmp_path, capex=88.0)
    payload = rebuild_macro_tab_cache("capex", tmp_path)
    supply = next(g for g in payload["groups"] if g["id"] == "supply")
    googl = next(f for f in supply["families"] if f["id"] == "GOOGL")
    capex_chart = next(c for c in googl["charts"] if c["series_id"] == "capex")
    assert capex_chart["latest"] == 88.0
    capex = next(g for g in payload["groups"] if g["id"] == "capex")
    assert [f["id"] for f in capex["families"]][:1] == ["six"]
