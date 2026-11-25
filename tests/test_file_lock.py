import json

from storage.file_lock import RefreshLock, write_json_atomic


def test_lock_exclusive(tmp_path):
    lock_path = tmp_path / "refresh.lock"
    with RefreshLock(lock_path):
        second = RefreshLock(lock_path)
        assert second.acquire(timeout=0) is False


def test_lock_is_held_tracks_file(tmp_path):
    lock = RefreshLock(tmp_path / "refresh.lock")
    assert lock.is_held() is False
    assert lock.acquire(timeout=0) is True
    try:
        assert lock.is_held() is True
        assert RefreshLock(tmp_path / "refresh.lock").is_held() is True
    finally:
        lock.release()
    assert lock.is_held() is False


def test_write_json_atomic_retries_winerror5(tmp_path, monkeypatch):
    path = tmp_path / "card.json"
    path.write_text("{}", encoding="utf-8")
    calls = {"n": 0}
    real_replace = __import__("os").replace

    def flaky_replace(src, dst):
        calls["n"] += 1
        if calls["n"] < 3:
            err = PermissionError(13, "Access is denied")
            err.winerror = 5
            raise err
        return real_replace(src, dst)

    monkeypatch.setattr("storage.file_lock.os.replace", flaky_replace)
    monkeypatch.setattr("storage.file_lock.time.sleep", lambda *_a, **_k: None)

    write_json_atomic(path, {"ok": True}, retries=5, retry_delay_sec=0.01)
    assert json.loads(path.read_text(encoding="utf-8")) == {"ok": True}
    assert calls["n"] == 3


def test_write_json_atomic_falls_back_when_replace_stuck(tmp_path, monkeypatch):
    path = tmp_path / "card.json"
    path.write_text("{}", encoding="utf-8")

    def always_deny(_src, _dst):
        err = PermissionError(13, "Access is denied")
        err.winerror = 5
        raise err

    monkeypatch.setattr("storage.file_lock.os.replace", always_deny)
    monkeypatch.setattr("storage.file_lock.time.sleep", lambda *_a, **_k: None)

    write_json_atomic(path, {"fallback": 1}, retries=2, retry_delay_sec=0.01)
    assert json.loads(path.read_text(encoding="utf-8")) == {"fallback": 1}
    assert not path.with_suffix(path.suffix + ".tmp").exists()
