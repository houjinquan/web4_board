"""宏观刷新编排与独立 status 文件。"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from api.refresh_service import indicator_label_id
from ingest.macro_orchestrator import (
    MACRO_NON_DAILY_FREQUENCIES,
    iter_raw_series,
    iter_raw_series_for_tab,
    refresh_all_macro,
    refresh_macro_tab,
)
from metrics.build_macro_cache import rebuild_all_macro_cache, rebuild_macro_tab_cache
from storage.file_lock import write_json_atomic


def _now_bj() -> str:
    return datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M:%S")


def _status_path(data_dir: Path) -> Path:
    return data_dir / "cache" / "macro_refresh_status.json"


def idle_macro_refresh_status() -> dict:
    return {
        "state": "idle",
        "scope": None,
        "market_id": None,
        "progress": {"done": 0, "total": 0},
        "started_at_bj": None,
        "finished_at_bj": None,
        "error": None,
        "failed_market": None,
        "page": None,
        "item_id": None,
    }


def read_macro_refresh_status(data_dir: Path) -> dict:
    path = _status_path(data_dir)
    if not path.exists():
        return idle_macro_refresh_status()
    return json.loads(path.read_text(encoding="utf-8"))


def write_macro_refresh_status(data_dir: Path, payload: dict) -> None:
    write_json_atomic(_status_path(data_dir), payload)


def reconcile_macro_refresh_status(data_dir: Path, *, lock_held: bool) -> dict:
    payload = read_macro_refresh_status(data_dir)
    if payload.get("state") == "running" and not lock_held:
        idle = idle_macro_refresh_status()
        write_macro_refresh_status(data_dir, idle)
        return idle
    return payload


def _mark_macro(data_dir: Path, *, item_id: str | None, done: int, total: int) -> None:
    current = read_macro_refresh_status(data_dir)
    current["page"] = "macro"
    current["item_id"] = item_id
    current["progress"] = {"done": done, "total": total}
    write_macro_refresh_status(data_dir, current)


def _first_indicator_id(series_list) -> str | None:
    if not series_list:
        return None
    return indicator_label_id(series_list[0].id)


def run_macro_refresh(data_dir: Path, *, tab: str | None = None) -> None:
    """本机 ingest（若开）+ 重建 cache；仅月/季/周等非日度宏观，或指定 tab。"""
    if tab:
        series_list = iter_raw_series_for_tab(tab)
        total = len(series_list)
        write_macro_refresh_status(
            data_dir,
            {
                **idle_macro_refresh_status(),
                "state": "running",
                "scope": "macro_tab",
                "market_id": tab,
                "page": "macro",
                "item_id": _first_indicator_id(series_list),
                "progress": {"done": 0, "total": total},
                "started_at_bj": _now_bj(),
            },
        )

        def progress_cb(done: int, tot: int) -> None:
            current = read_macro_refresh_status(data_dir)
            current["progress"] = {"done": done, "total": tot}
            write_macro_refresh_status(data_dir, current)

        def on_item_start(series, done: int, tot: int) -> None:
            _mark_macro(data_dir, item_id=indicator_label_id(series.id), done=done, total=tot)

        try:
            refresh_macro_tab(
                data_dir,
                tab,
                progress_cb=progress_cb,
                on_item_start=on_item_start,
            )
        except Exception as exc:
            write_macro_refresh_status(
                data_dir,
                {
                    **read_macro_refresh_status(data_dir),
                    "state": "failed",
                    "error": str(exc),
                    "finished_at_bj": _now_bj(),
                },
            )
            raise
        write_macro_refresh_status(
            data_dir,
            {
                **read_macro_refresh_status(data_dir),
                "state": "done",
                "progress": {"done": total, "total": total},
                "finished_at_bj": _now_bj(),
            },
        )
        return

    series_list = iter_raw_series(frequencies=MACRO_NON_DAILY_FREQUENCIES)
    total = len(series_list)
    write_macro_refresh_status(
        data_dir,
        {
            **idle_macro_refresh_status(),
            "state": "running",
            "scope": "macro",
            "page": "macro",
            "item_id": _first_indicator_id(series_list),
            "progress": {"done": 0, "total": total},
            "started_at_bj": _now_bj(),
        },
    )

    def progress_cb(done: int, tot: int) -> None:
        current = read_macro_refresh_status(data_dir)
        current["progress"] = {"done": done, "total": tot}
        write_macro_refresh_status(data_dir, current)

    def on_item_start(series, done: int, tot: int) -> None:
        _mark_macro(data_dir, item_id=indicator_label_id(series.id), done=done, total=tot)

    try:
        refresh_all_macro(
            data_dir,
            progress_cb=progress_cb,
            on_item_start=on_item_start,
            frequencies=MACRO_NON_DAILY_FREQUENCIES,
        )
    except Exception as exc:
        write_macro_refresh_status(
            data_dir,
            {
                **read_macro_refresh_status(data_dir),
                "state": "failed",
                "error": str(exc),
                "finished_at_bj": _now_bj(),
            },
        )
        raise
    write_macro_refresh_status(
        data_dir,
        {
            **read_macro_refresh_status(data_dir),
            "state": "done",
            "progress": {"done": total, "total": total},
            "finished_at_bj": _now_bj(),
        },
    )


def run_macro_rebuild(data_dir: Path, *, tab: str | None = None) -> None:
    """仅按 parquet 重建 cache（阿里云）。"""
    write_macro_refresh_status(
        data_dir,
        {
            **idle_macro_refresh_status(),
            "state": "running",
            "scope": "macro_tab" if tab else "macro",
            "market_id": tab,
            "progress": {"done": 0, "total": 1},
            "started_at_bj": _now_bj(),
        },
    )
    try:
        if tab:
            rebuild_macro_tab_cache(tab, data_dir)
        else:
            rebuild_all_macro_cache(data_dir)
    except Exception as exc:
        write_macro_refresh_status(
            data_dir,
            {
                **read_macro_refresh_status(data_dir),
                "state": "failed",
                "error": str(exc),
                "finished_at_bj": _now_bj(),
            },
        )
        raise
    write_macro_refresh_status(
        data_dir,
        {
            **read_macro_refresh_status(data_dir),
            "state": "done",
            "progress": {"done": 1, "total": 1},
            "finished_at_bj": _now_bj(),
        },
    )
