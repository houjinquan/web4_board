"""Shared RefreshJobStatus module."""

from __future__ import annotations

from api.refresh_job_status import (
    RefreshJobStatus,
    RefreshLane,
    RefreshLastStore,
    idle_refresh_job_status,
)


class _Boom(Exception):
    pass


def test_idle_template_includes_board():
    idle = idle_refresh_job_status()
    assert idle["board"] is None
    assert idle["cancel_requested"] is False
    assert idle["progress"] == {"done": 0, "total": 0}


def test_three_lanes_share_idle_shape_and_isolate_files(tmp_path):
    vol = RefreshJobStatus("refresh_status.json", cancelled_exc=_Boom)
    macro = RefreshJobStatus("macro_refresh_status.json", cancelled_exc=_Boom)
    options = RefreshJobStatus("options_prices_refresh_status.json", cancelled_exc=_Boom)

    vol.write(tmp_path, {**vol.idle(), "state": "running", "scope": "all"})
    macro.write(tmp_path, {**macro.idle(), "state": "running", "scope": "macro"})
    options.write(tmp_path, {**options.idle(), "state": "running", "scope": "options_prices"})

    assert vol.read(tmp_path)["scope"] == "all"
    assert macro.read(tmp_path)["scope"] == "macro"
    assert options.read(tmp_path)["scope"] == "options_prices"
    assert set(vol.idle()) == set(macro.idle()) == set(options.idle())


def test_cancel_reconcile_and_raise(tmp_path):
    job = RefreshJobStatus("refresh_status.json", cancelled_exc=_Boom)
    job.write(tmp_path, {**job.idle(), "state": "running"})
    got = job.request_cancel(tmp_path)
    assert got["cancel_requested"] is True

    try:
        job.raise_if_cancelled(tmp_path)
        raise AssertionError("expected _Boom")
    except _Boom:
        pass

    job.mark_cancelled(tmp_path)
    assert job.read(tmp_path)["state"] == "cancelled"
    assert job.read(tmp_path)["cancel_requested"] is False

    job.write(tmp_path, {**job.idle(), "state": "running"})
    idle = job.reconcile(tmp_path, lock_held=False)
    assert idle["state"] == "idle"


def test_refresh_last_store_defaults_and_roundtrip(tmp_path):
    store = RefreshLastStore("test_last.json", extra_defaults={"board": None})
    empty = store.read(tmp_path)
    assert empty["state"] is None
    assert empty["board"] is None
    assert empty["succeeded"] == []

    store.write(tmp_path, {**empty, "state": "done", "succeeded": ["us_spx_vix"], "extra_ignored": 1})
    got = store.read(tmp_path)
    assert got["state"] == "done"
    assert got["succeeded"] == ["us_spx_vix"]
    assert "extra_ignored" not in got


def test_refresh_lane_run_job_marks_failed_and_releases_lock(tmp_path):
    status = RefreshJobStatus("lane_status.json", cancelled_exc=_Boom)
    lane = RefreshLane(status, ".lane.lock")
    lock = lane.acquire_or_409(tmp_path)
    status.write(tmp_path, {**status.idle(), "state": "running"})

    def _fail():
        raise RuntimeError("boom")

    lane.run_job(lock, tmp_path, _fail)
    assert not lane.lock(tmp_path).is_held()
    got = status.read(tmp_path)
    assert got["state"] == "failed"
    assert got["error"] == "boom"
    assert got["finished_at_bj"] is not None


def test_rebuild_all_skips_brk_and_inverse_etf_network_sidecars(tmp_path, monkeypatch):
    from api import refresh_service as rs

    calls: list[str] = []
    monkeypatch.setattr(rs, "refresh_brk_price", lambda *a, **k: calls.append("brk"))
    monkeypatch.setattr(rs, "refresh_inverse_etfs_for_markets", lambda *a, **k: calls.append("inv"))
    monkeypatch.setattr(rs, "rebuild_market_cache", lambda mid, *a, **k: {"market_id": mid})
    monkeypatch.setattr(rs, "write_market_cache", lambda *a, **k: None)
    monkeypatch.setattr(rs, "rebuild_summary", lambda *a, **k: {"markets": []})
    monkeypatch.setattr(rs, "write_summary_cache", lambda *a, **k: None)
    monkeypatch.setattr(rs, "_refresh_daily_rates", lambda *a, **k: None)
    monkeypatch.setattr(rs, "rebuild_term_caches", lambda *a, **k: [])

    rs.run_rebuild_all(tmp_path, force=True)
    assert calls == []
