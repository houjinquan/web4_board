"""宏观刷新收尾只做一次窄同步。"""

from pathlib import Path

from api.macro_refresh_service import run_macro_refresh
from ingest.macro_orchestrator import iter_raw_series_for_tab


def test_run_macro_refresh_tab_narrow_sync_once(tmp_path: Path, monkeypatch):
    sync_calls: list[dict] = []
    orch_sync: list[bool] = []

    def fake_tab(data_dir, tab, **kwargs):
        orch_sync.append(bool(kwargs.get("auto_sync", True)))
        (data_dir / "cache" / "macro").mkdir(parents=True, exist_ok=True)
        (data_dir / "cache" / "macro" / "summary.json").write_text("{}", encoding="utf-8")

    monkeypatch.setattr("api.macro_refresh_service.refresh_macro_tab", fake_tab)
    monkeypatch.setattr(
        "api.macro_refresh_service.maybe_auto_sync",
        lambda *a, **k: sync_calls.append({"args": a, "kwargs": k}),
    )

    run_macro_refresh(tmp_path, tab="rates", force=True)

    assert orch_sync == [False]
    assert len(sync_calls) == 1
    relpaths = sync_calls[0]["kwargs"]["relpaths"]
    raw_ids = {s.id for s in iter_raw_series_for_tab("rates")}
    synced_raw = {Path(r).stem for r in relpaths if r.startswith("parquet/macro/raw/")}
    assert raw_ids <= synced_raw
    assert "cache/refresh_stamps.json" in relpaths
    assert "cache/macro/summary.json" in relpaths
    assert "cache/summary.json" not in relpaths


def test_run_macro_refresh_cn_narrow_sync(tmp_path: Path, monkeypatch):
    sync_calls: list[dict] = []

    def fake_cn(data_dir, **kwargs):
        assert kwargs.get("auto_sync") is False
        (data_dir / "cache" / "macro").mkdir(parents=True, exist_ok=True)
        (data_dir / "cache" / "macro" / "cn.json").write_text("{}", encoding="utf-8")

    monkeypatch.setattr("api.macro_refresh_service.refresh_cn_macro", fake_cn)
    monkeypatch.setattr(
        "api.macro_refresh_service.maybe_auto_sync",
        lambda *a, **k: sync_calls.append({"args": a, "kwargs": k}),
    )

    run_macro_refresh(tmp_path, tab="cn", force=True)

    assert len(sync_calls) == 1
    relpaths = sync_calls[0]["kwargs"]["relpaths"]
    assert "parquet/cn_macro/margin.parquet" in relpaths
    assert "cache/macro/cn.json" in relpaths
    assert "cache/refresh_stamps.json" in relpaths
    assert "cache/summary.json" not in relpaths
