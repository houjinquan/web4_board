"""Shared RefreshJobStatus: progress/cancel/reconcile for vol, macro, options."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from storage.file_lock import write_json_atomic


def _now_bj() -> str:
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
                "finished_at_bj": _now_bj(),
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
