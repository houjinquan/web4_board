"""Shared RefreshJobStatus module."""

from __future__ import annotations

from api.refresh_job_status import RefreshJobStatus, idle_refresh_job_status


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
