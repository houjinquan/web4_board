"""宏观刷新编排与独立 status 文件。"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from api.refresh_service import indicator_label_id
from api.refresh_stamps import macro_tab_is_fresh, read_stamps, remember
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
        "skipped": [],
        "skipped_only": False,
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


MACRO_TABS = ("rates", "inflation", "labor", "growth")


def _finish_macro_skipped(data_dir: Path, *, total: int, skipped: list[str], scope: str, tab: str | None) -> None:
    write_macro_refresh_status(
        data_dir,
        {
            **idle_macro_refresh_status(),
            "state": "done",
            "scope": scope,
            "market_id": tab,
            "skipped": skipped,
            "skipped_only": True,
            "progress": {"done": total, "total": total},
            "started_at_bj": _now_bj(),
            "finished_at_bj": _now_bj(),
        },
    )


def run_macro_refresh(data_dir: Path, *, tab: str | None = None, force: bool = False) -> None:
    """本机 ingest（若开）+ 重建 cache；仅月/季/周等非日度宏观，或指定 tab。"""
    if tab and not force and macro_tab_is_fresh(read_stamps(data_dir), tab):
        _finish_macro_skipped(
            data_dir,
            total=len(iter_raw_series_for_tab(tab)),
            skipped=[f"macro:{tab}"],
            scope="macro_tab",
            tab=tab,
        )
        return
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
        remember(data_dir, macro_tabs=[tab], rates=tab == "rates")
        return

    stamps = read_stamps(data_dir)
    fresh_tabs = [] if force else [name for name in MACRO_TABS if macro_tab_is_fresh(stamps, name)]
    non_daily = iter_raw_series(frequencies=MACRO_NON_DAILY_FREQUENCIES)
    skip_ids: set[str] = set()
    for name in fresh_tabs:
        for series in iter_raw_series_for_tab(name):
            if series.frequency in MACRO_NON_DAILY_FREQUENCIES:
                skip_ids.add(series.id)
    series_list = [series for series in non_daily if series.id not in skip_ids]
    total = len(non_daily)
    skipped_count = total - len(series_list)
    skipped = [f"macro:{name}" for name in fresh_tabs]
    if not series_list:
        _finish_macro_skipped(data_dir, total=total, skipped=skipped, scope="macro", tab=None)
        return
    write_macro_refresh_status(
        data_dir,
        {
            **idle_macro_refresh_status(),
            "state": "running",
            "scope": "macro",
            "page": "macro",
            "item_id": _first_indicator_id(series_list),
            "skipped": skipped,
            "progress": {"done": skipped_count, "total": total},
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
            only_ids={series.id for series in series_list},
            progress_offset=skipped_count,
            progress_total=total,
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
    remember(
        data_dir,
        macro_tabs=[name for name in MACRO_TABS if name not in fresh_tabs],
    )


def run_macro_rebuild(data_dir: Path, *, tab: str | None = None, force: bool = False) -> None:
    """仅按 parquet 重建 cache（阿里云）。"""
    stamps = read_stamps(data_dir)
    if tab and not force and macro_tab_is_fresh(stamps, tab):
        _finish_macro_skipped(
            data_dir,
            total=1,
            skipped=[f"macro:{tab}"],
            scope="macro_tab",
            tab=tab,
        )
        return
    fresh_tabs = [] if force or tab else [name for name in MACRO_TABS if macro_tab_is_fresh(stamps, name)]
    if not tab and fresh_tabs and len(fresh_tabs) == len(MACRO_TABS):
        _finish_macro_skipped(
            data_dir,
            total=1,
            skipped=[f"macro:{name}" for name in fresh_tabs],
            scope="macro",
            tab=None,
        )
        return
    write_macro_refresh_status(
        data_dir,
        {
            **idle_macro_refresh_status(),
            "state": "running",
            "scope": "macro_tab" if tab else "macro",
            "market_id": tab,
            "skipped": [f"macro:{name}" for name in fresh_tabs],
            "progress": {"done": 0, "total": 1},
            "started_at_bj": _now_bj(),
        },
    )
    ran_tabs = [tab] if tab else [name for name in MACRO_TABS if name not in fresh_tabs]
    try:
        if tab:
            rebuild_macro_tab_cache(tab, data_dir)
        elif fresh_tabs:
            for name in ran_tabs:
                rebuild_macro_tab_cache(name, data_dir)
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
    remember(
        data_dir,
        macro_tabs=[name for name in ran_tabs if name],
        rates=tab == "rates",
    )
