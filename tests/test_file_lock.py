from storage.file_lock import RefreshLock


def test_lock_exclusive(tmp_path):
    lock_path = tmp_path / "refresh.lock"
    with RefreshLock(lock_path):
        second = RefreshLock(lock_path)
        assert second.acquire(timeout=0) is False
