"""亚盘定时增量跳过 A 股两只和融资比；全量回填仍包含。"""

from __future__ import annotations


class _Lock:
    def acquire(self, timeout: float = 0) -> bool:
        return True

    def release(self) -> None:
        return None


def _patch_job(monkeypatch, tmp_path, called: list[str], margin: list[str]) -> None:
    monkeypatch.setattr("jobs.backfill_all.RefreshLock", lambda path: _Lock())
    monkeypatch.setattr("jobs.backfill_all._data_dir", lambda: tmp_path)
    monkeypatch.setattr(
        "jobs.backfill_all.refresh_market",
        lambda market, *a, **k: called.append(market.id) or True,
    )
    monkeypatch.setattr(
        "jobs.backfill_all.maybe_refresh_margin_for_group",
        lambda *a, **k: margin.append("group"),
    )
    monkeypatch.setattr(
        "jobs.backfill_all.refresh_margin_overlay",
        lambda *a, **k: margin.append("overlay"),
    )
    monkeypatch.setattr("jobs.backfill_all.rebuild_summary", lambda *a, **k: {})
    monkeypatch.setattr("jobs.backfill_all.write_summary_cache", lambda *a, **k: None)
    monkeypatch.setattr("jobs.backfill_all._log_ohlc_warnings", lambda *a, **k: None)
    monkeypatch.setattr("jobs.backfill_all.maybe_auto_sync", lambda *a, **k: None)


def test_asia_intraday_skips_cn_and_margin(monkeypatch, tmp_path):
    from jobs.backfill_all import _run_group

    called: list[str] = []
    margin: list[str] = []
    _patch_job(monkeypatch, tmp_path, called, margin)

    assert _run_group("asia", mode="intraday") == 0
    assert "hk_hsi_vhsi" in called
    assert "cn_50etf_qvix" not in called
    assert "cn_300etf_qvix" not in called
    assert margin == []


def test_backfill_all_still_includes_cn_and_margin(monkeypatch, tmp_path):
    from jobs.backfill_all import main

    called: list[str] = []
    margin: list[str] = []
    _patch_job(monkeypatch, tmp_path, called, margin)

    main()
    assert "cn_50etf_qvix" in called
    assert "cn_300etf_qvix" in called
    assert margin == ["overlay"]
