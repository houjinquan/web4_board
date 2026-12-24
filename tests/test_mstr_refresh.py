# -*- coding: utf-8 -*-
"""Asset/IBIT refresh no longer pulls the MSTR sidecar parquet."""
from __future__ import annotations

from api.refresh_service import read_refresh_status


def _stub_common(monkeypatch):
    monkeypatch.setattr("api.refresh_service.refresh_market", lambda *a, **k: True)
    monkeypatch.setattr("api.refresh_service.refresh_brk_price", lambda *a, **k: None)
    monkeypatch.setattr("api.refresh_service.refresh_margin_overlay", lambda *a, **k: None)
    monkeypatch.setattr("api.refresh_service.refresh_all_macro", lambda *a, **k: None)
    monkeypatch.setattr("api.refresh_service.maybe_auto_sync", lambda *a, **k: None)
    monkeypatch.setattr(
        "api.refresh_service.rebuild_summary",
        lambda *a, **k: {"as_of": "2026-01-01", "markets": []},
    )
    monkeypatch.setattr("api.refresh_service.write_summary_cache", lambda *a, **k: None)
    monkeypatch.setattr("api.refresh_service.audit_all", lambda *a, **k: [])
    monkeypatch.setattr("api.refresh_service.warn_if_unhealthy", lambda *a, **k: [])
    monkeypatch.setattr(
        "api.refresh_service.rebuild_market_cache",
        lambda *a, **k: {"id": a[0] if a else "x", "series_by_range": {}, "p_v_link_ledger": "tr"},
    )
    monkeypatch.setattr("api.refresh_service.write_market_cache", lambda *a, **k: None)


def test_refresh_asset_markets_do_not_call_mstr_sidecar(monkeypatch, tmp_path):
    from api import refresh_service
    from api.refresh_service import run_refresh_market
    from config import load_markets

    _stub_common(monkeypatch)
    assert not hasattr(refresh_service, "refresh_mstr_price")
    asset_ids = [m.id for m in load_markets() if m.board == "asset"]
    assert asset_ids
    for mid in asset_ids:
        run_refresh_market(mid, tmp_path)
    assert read_refresh_status(tmp_path)["state"] == "done"


def test_refresh_ibit_market_does_not_call_mstr_sidecar(monkeypatch, tmp_path):
    from api import refresh_service
    from api.refresh_service import run_refresh_market

    _stub_common(monkeypatch)
    assert not hasattr(refresh_service, "refresh_mstr_price")
    run_refresh_market("us_ibit_bitvx", tmp_path)
    assert read_refresh_status(tmp_path)["state"] == "done"
