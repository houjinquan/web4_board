# -*- coding: utf-8 -*-
"""scope=lagging：只强制重刷 as_of 落后的日度 vol 市场，跳过已对齐项。"""
from __future__ import annotations

from pathlib import Path

from api.refresh_service import (
    lagging_market_ids,
    plan_vol_steps,
    read_refresh_last,
    read_refresh_status,
    run_refresh_lagging,
)
from api.refresh_stamps import read_stamps, remember
from config import load_markets
from ingest.base import RefreshOutcome
from metrics.build_cache import write_market_cache


def _quiet(monkeypatch):
    monkeypatch.setattr("api.refresh_service.maybe_auto_sync", lambda *a, **k: None)
    monkeypatch.setattr("api.refresh_service.warn_if_unhealthy", lambda *a, **k: [])
    monkeypatch.setattr("api.refresh_service.audit_all", lambda *a, **k: [])
    monkeypatch.setattr("api.refresh_service.refresh_brk_price", lambda *a, **k: None)
    monkeypatch.setattr("api.refresh_service.refresh_all_macro", lambda *a, **k: None)
    monkeypatch.setattr(
        "api.refresh_service.rebuild_summary",
        lambda *a, **k: {"as_of": "2026-01-01", "markets": []},
    )
    monkeypatch.setattr("api.refresh_service.write_summary_cache", lambda *a, **k: None)
    monkeypatch.setattr("api.refresh_service.write_market_cache", lambda *a, **k: None)
    monkeypatch.setattr(
        "api.refresh_service.rebuild_market_cache",
        lambda *a, **k: {"id": a[0] if a else "x", "as_of": "2026-01-01"},
    )


def _write_as_of(data_dir: Path, market_id: str, as_of: str | None) -> None:
    write_market_cache(
        data_dir,
        {
            "id": market_id,
            "display_name": market_id,
            "as_of": as_of,
            "stale": False,
            "vol_last": 1.0,
        },
    )


def test_lagging_market_ids_uses_cache_as_of(tmp_path):
    markets = [m for m in load_markets() if m.id in {"us_spx_vix", "us_aapl_vxapl", "hk_hsi_vhsi"}]
    _write_as_of(tmp_path, "us_spx_vix", "2025-12-02")
    _write_as_of(tmp_path, "us_aapl_vxapl", "2025-11-30")
    _write_as_of(tmp_path, "hk_hsi_vhsi", "2025-12-02")
    ids = lagging_market_ids(markets, tmp_path, bj_today="2025-12-03")
    assert "us_aapl_vxapl" in ids
    assert "hk_hsi_vhsi" in ids
    assert "us_spx_vix" not in ids


def test_plan_vol_steps_force_market_ids_ignores_stamps(tmp_path):
    markets = [m for m in load_markets() if m.id in {"us_spx_vix", "us_aapl_vxapl"}]
    remember(tmp_path, markets=["us_aapl_vxapl", "us_spx_vix"])
    steps = plan_vol_steps(
        markets,
        read_stamps(tmp_path),
        force=False,
        include_rates=False,
        force_market_ids={"us_aapl_vxapl"},
    )
    by_id = {s.item_id: s for s in steps}
    assert by_id["us_aapl_vxapl"].skip is False
    assert by_id["us_spx_vix"].skip is True


def test_run_refresh_lagging_only_runs_lagging_and_stamps(monkeypatch, tmp_path):
    _quiet(monkeypatch)
    daily = [m for m in load_markets() if m.id in {"us_spx_vix", "us_aapl_vxapl"}]
    monkeypatch.setattr(
        "api.refresh_service.markets_for_daily_refresh",
        lambda markets=None: list(daily),
    )
    monkeypatch.setattr("api.refresh_service.load_markets", lambda: list(daily))
    _write_as_of(tmp_path, "us_spx_vix", "2025-12-02")
    _write_as_of(tmp_path, "us_aapl_vxapl", "2025-11-30")
    remember(tmp_path, markets=["us_spx_vix", "us_aapl_vxapl"])
    called: list[str] = []

    def fake_refresh(market, *a, **k):
        called.append(market.id)
        return RefreshOutcome(True)

    monkeypatch.setattr("api.refresh_service.refresh_market", fake_refresh)
    monkeypatch.setattr(
        "api.refresh_service.lagging_market_ids",
        lambda markets, data_dir, bj_today=None: [m.id for m in markets if m.id == "us_aapl_vxapl"],
    )
    run_refresh_lagging(tmp_path)
    assert called == ["us_aapl_vxapl"]
    last = read_refresh_last(tmp_path)
    assert last["scope"] == "lagging"
    assert last["succeeded"] == ["us_aapl_vxapl"]
    assert "market:us_spx_vix" in last["skipped"]
    assert last["failed"] == []
    assert last["force"] is False
    stamps = read_stamps(tmp_path)
    assert stamps["markets"]["us_aapl_vxapl"]
    status = read_refresh_status(tmp_path)
    assert status["state"] == "done"
    assert status["scope"] == "lagging"
