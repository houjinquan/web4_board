from jobs import repair_ohlc as mod


def _patch_common(tmp_path, monkeypatch, called):
    monkeypatch.setattr(mod, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(mod, "_data_dir", lambda: tmp_path)
    (tmp_path / "data").mkdir(parents=True, exist_ok=True)

    class _M:
        id = "hk_hscei_vhscei"

    monkeypatch.setattr(mod, "get_market", lambda mid: _M())
    monkeypatch.setattr(
        mod,
        "load_settings",
        lambda: type(
            "S",
            (),
            {"refresh_lock_path": "data/.refresh.lock"},
        )(),
    )

    class _Lock:
        def acquire(self, timeout=0):
            return True

        def release(self):
            return None

    monkeypatch.setattr(mod, "RefreshLock", lambda path: _Lock())

    def fake_refresh(market, data_dir, settings=None, mode="intraday"):
        called["modes"].append(mode)
        return True

    monkeypatch.setattr(mod, "refresh_market", fake_refresh)
    monkeypatch.setattr(mod, "rebuild_summary", lambda *a, **k: {})
    monkeypatch.setattr(mod, "write_summary_cache", lambda *a, **k: None)
    monkeypatch.setattr(
        mod,
        "maybe_auto_sync",
        lambda *a, **k: called.__setitem__("sync", called["sync"] + 1),
    )


def test_repair_ohlc_calls_backfill_without_sync(tmp_path, monkeypatch):
    called = {"modes": [], "sync": 0}
    _patch_common(tmp_path, monkeypatch, called)
    assert mod.main(["--market", "hk_hscei_vhscei"]) == 0
    assert called["modes"] == ["backfill"]
    assert called["sync"] == 0


def test_repair_ohlc_sync_flag(tmp_path, monkeypatch):
    called = {"modes": [], "sync": 0}
    _patch_common(tmp_path, monkeypatch, called)
    assert mod.main(["--market", "hk_hscei_vhscei"]) == 0
    assert called["sync"] == 0
    assert mod.main(["--market", "hk_hscei_vhscei", "--sync"]) == 0
    assert called["sync"] == 1
