# -*- coding: utf-8 -*-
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


def test_refresh_asset_board_pulls_mstr(monkeypatch, tmp_path):
    from api.refresh_service import run_refresh_board

    mstr_calls: list[str] = []
    _stub_common(monkeypatch)
    monkeypatch.setattr(
        "api.refresh_service.refresh_mstr_price",
        lambda *a, **k: mstr_calls.append("mstr"),
    )
    run_refresh_board("asset", tmp_path)
    assert mstr_calls == ["mstr"]
    assert read_refresh_status(tmp_path)["state"] == "done"


def test_refresh_index_board_skips_mstr(monkeypatch, tmp_path):
    from api.refresh_service import run_refresh_board

    mstr_calls: list[str] = []
    _stub_common(monkeypatch)
    monkeypatch.setattr(
        "api.refresh_service.refresh_mstr_price",
        lambda *a, **k: mstr_calls.append("mstr"),
    )
    run_refresh_board("index", tmp_path)
    assert mstr_calls == []


def test_refresh_ibit_market_pulls_mstr(monkeypatch, tmp_path):
    from api.refresh_service import run_refresh_market

    mstr_calls: list[str] = []
    _stub_common(monkeypatch)
    monkeypatch.setattr(
        "api.refresh_service.refresh_mstr_price",
        lambda *a, **k: mstr_calls.append("mstr"),
    )
    run_refresh_market("us_ibit_bitvx", tmp_path)
    assert mstr_calls == ["mstr"]
