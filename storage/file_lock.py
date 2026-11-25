"""跨进程刷新锁与原子写 JSON。"""

from __future__ import annotations

import json
import os
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


class RefreshLock:
    """用独占创建锁文件实现互斥，避免本机任务与网页刷新同时跑。"""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._fd: int | None = None

    def acquire(self, timeout: float = 0) -> bool:
        """timeout=0 表示立即失败（API 用来返回 409）。"""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.time() + timeout
        while True:
            try:
                self._fd = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_RDWR)
                os.write(self._fd, str(os.getpid()).encode())
                return True
            except FileExistsError:
                if time.time() >= deadline:
                    return False
                time.sleep(0.05)

    def is_held(self) -> bool:
        """锁文件存在则视为占用（含崩溃残留）。"""
        return self.path.exists()

    def release(self) -> None:
        """关闭 fd 并删除锁文件。"""
        if self._fd is not None:
            os.close(self._fd)
            self._fd = None
        try:
            self.path.unlink(missing_ok=True)
        except OSError:
            pass

    def __enter__(self) -> RefreshLock:
        if not self.acquire(timeout=0):
            raise RuntimeError(f"Could not acquire lock: {self.path}")
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.release()


def write_json_atomic(
    path: Path,
    payload: dict,
    *,
    retries: int = 12,
    retry_delay_sec: float = 0.05,
) -> None:
    """先写 .tmp 再 replace，避免读到半截 cache。

    Windows 上目标文件若被 API/杀软短暂打开，``os.replace`` 会抛 WinError 5；
    短重试通常即可；仍失败则退回直接覆盖写入（保证刷新不因锁失败）。
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    tmp.write_text(text, encoding="utf-8")
    attempts = max(int(retries), 1)
    last_err: OSError | None = None
    for attempt in range(attempts):
        try:
            os.replace(tmp, path)
            return
        except OSError as exc:
            # WinError 5 / PermissionError：目标被占用；其它 OSError 也重试一轮再决定
            winerr = getattr(exc, "winerror", None)
            if not isinstance(exc, PermissionError) and winerr not in (5, 32):
                raise
            last_err = exc
            if attempt + 1 >= attempts:
                break
            time.sleep(retry_delay_sec * (attempt + 1))
    try:
        path.write_text(text, encoding="utf-8")
        tmp.unlink(missing_ok=True)
    except OSError:
        if last_err is not None:
            raise last_err
        raise
