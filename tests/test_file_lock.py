from storage.file_lock import RefreshLock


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
