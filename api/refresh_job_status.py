"""Shared RefreshLane: status, last-run store, file lock, and background job runner."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import HTTPException

from storage.file_lock import RefreshLock, write_json_atomic


def now_bj() -> str:
    return datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M:%S")


def idle_refresh_job_status() -> dict:
    """Unified idle template for every refresh lane (includes board=None)."""
    return {
        "state": "idle",
        "scope": None,
        "market_id": None,
        "board": None,
        "progress": {"done": 0, "total": 0},
        "started_at_bj": None,
        "finished_at_bj": None,
        "error": None,
        "failed_market": None,
        "page": None,
        "item_id": None,
        "skipped": [],
        "skipped_only": False,
        "cancel_requested": False,
    }


class RefreshJobStatus:
    """One parameterized status module: file path + cancelled exception type."""

    def __init__(self, filename: str, *, cancelled_exc: type[BaseException]) -> None:
        self.filename = filename
        self.cancelled_exc = cancelled_exc

    def path(self, data_dir: Path) -> Path:
        return data_dir / "cache" / self.filename

    def idle(self) -> dict:
        return idle_refresh_job_status()

    def read(self, data_dir: Path) -> dict:
        path = self.path(data_dir)
        if not path.exists():
            return self.idle()
        return json.loads(path.read_text(encoding="utf-8"))

    def write(self, data_dir: Path, payload: dict) -> None:
        write_json_atomic(self.path(data_dir), payload)

    def request_cancel(self, data_dir: Path) -> dict:
        current = self.read(data_dir)
        if current.get("state") != "running":
            return current
        current["cancel_requested"] = True
        self.write(data_dir, current)
        return current

    def mark_cancelled(self, data_dir: Path) -> None:
        current = self.read(data_dir)
        self.write(
            data_dir,
            {
                **current,
                "state": "cancelled",
                "cancel_requested": False,
                "finished_at_bj": now_bj(),
            },
        )

    def raise_if_cancelled(self, data_dir: Path) -> None:
        if self.read(data_dir).get("cancel_requested"):
            raise self.cancelled_exc()

    def reconcile(self, data_dir: Path, *, lock_held: bool) -> dict:
        payload = self.read(data_dir)
        if payload.get("state") == "running" and not lock_held:
            idle = self.idle()
            self.write(data_dir, idle)
            return idle
        return payload

    def preserve_cancel(self, data_dir: Path, payload: dict) -> dict:
        """When rewriting a running status, keep an already-requested cancel."""
        if self.read(data_dir).get("cancel_requested"):
            return {**payload, "cancel_requested": True}
        return payload


class RefreshLastStore:
    """Parameterized last-run summary store for a refresh lane."""

    _BASE_KEYS: tuple[str, ...] = (
        "started_at_bj",
        "finished_at_bj",
        "scope",
        "market_id",
        "force",
        "state",
        "succeeded",
        "failed",
        "skipped",
    )

    def __init__(
        self,
        filename: str,
        *,
        extra_defaults: dict[str, Any] | None = None,
    ) -> None:
        self.filename = filename
        self._extra_defaults = dict(extra_defaults or {})

    def path(self, data_dir: Path) -> Path:
        return data_dir / "cache" / self.filename

    def empty(self) -> dict:
        base: dict[str, Any] = {
            "started_at_bj": None,
            "finished_at_bj": None,
            "scope": None,
            "market_id": None,
            "force": False,
            "state": None,
            "succeeded": [],
            "failed": [],
            "skipped": [],
        }
        for key, val in self._extra_defaults.items():
            base[key] = list(val) if isinstance(val, list) else val
        return base

    def read(self, data_dir: Path) -> dict:
        path = self.path(data_dir)
        base = self.empty()
        if not path.exists():
            return base
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return base
        if not isinstance(raw, dict):
            return base
        return {**base, **{k: raw[k] for k in base if k in raw}}

    def write(self, data_dir: Path, payload: dict) -> None:
        write_json_atomic(self.path(data_dir), payload)


class RefreshLane:
    """Deep refresh lane owning status, optional last-run store, file lock, and worker."""

    def __init__(
        self,
        status: RefreshJobStatus,
        lock_filename: str,
        *,
        last: RefreshLastStore | None = None,
    ) -> None:
        self.status = status
        self.lock_filename = lock_filename
        self.last = last

    def lock(self, data_dir: Path) -> RefreshLock:
        return RefreshLock(data_dir / self.lock_filename)

    def reconcile_status(self, data_dir: Path) -> dict:
        return self.status.reconcile(data_dir, lock_held=self.lock(data_dir).is_held())

    def request_cancel(self, data_dir: Path) -> dict:
        return self.status.request_cancel(data_dir)

    def acquire_or_409(self, data_dir: Path) -> RefreshLock:
        lock = self.lock(data_dir)
        if not lock.acquire(timeout=0):
            raise HTTPException(status_code=409, detail=self.status.read(data_dir))
        return lock

    def run_job(
        self,
        lock: RefreshLock,
        data_dir: Path,
        runner: Callable[[], None],
    ) -> None:
        """Execute a background refresh runner, marking failed on unhandled error and releasing lock."""
        try:
            runner()
        except Exception as exc:  # noqa: BLE001
            current = self.status.read(data_dir)
            if current.get("state") == "running":
                self.status.write(
                    data_dir,
                    {
                        **current,
                        "state": "failed",
                        "error": str(exc),
                        "finished_at_bj": now_bj(),
                    },
                )
        finally:
            lock.release()
