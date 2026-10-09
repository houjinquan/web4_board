import json

import pytest

from backtest.tune import TuneLockError, keep_tune_value
from config import CONFIG_DIR
from storage.file_lock import RefreshLock


def _copy_settings(tmp_path):
    dest = tmp_path / "settings.json"
    dest.write_bytes((CONFIG_DIR / "settings.json").read_bytes())
    return dest


def test_keep_rolls_back_when_rebuild_fails(tmp_path, monkeypatch):
    dest = _copy_settings(tmp_path)
    before = dest.read_bytes()

    def boom(*_args, **_kwargs):
        raise RuntimeError("rebuild failed")

    monkeypatch.setattr("backtest.tune.rebuild_market_cache", boom)
    with pytest.raises(RuntimeError, match="rebuild failed"):
        keep_tune_value(dest, tmp_path, "atr_n", 30)
    assert dest.read_bytes() == before


def test_keep_writes_only_one_key(tmp_path, monkeypatch):
    dest = _copy_settings(tmp_path)
    original = json.loads(dest.read_text(encoding="utf-8"))
    monkeypatch.setattr("backtest.tune.rebuild_market_cache", lambda *_a, **_k: {"id": "x"})
    monkeypatch.setattr("backtest.tune.rebuild_summary", lambda *_a, **_k: {"markets": []})
    monkeypatch.setattr("backtest.tune.write_market_cache", lambda *_a, **_k: None)
    monkeypatch.setattr("backtest.tune.write_summary_cache", lambda *_a, **_k: None)
    assert keep_tune_value(dest, tmp_path, "atr_n", 30) == 30
    updated = json.loads(dest.read_text(encoding="utf-8"))
    original["p_v_link"]["atr_n"] = 30
    assert updated == original


def test_keep_refuses_when_refresh_lock_held(tmp_path):
    dest = _copy_settings(tmp_path)
    before = dest.read_bytes()
    lock = RefreshLock(tmp_path / ".refresh.lock")
    assert lock.acquire()
    try:
        with pytest.raises(TuneLockError):
            keep_tune_value(dest, tmp_path, "atr_n", 30)
        assert dest.read_bytes() == before
    finally:
        lock.release()
