"""宏观刷新编排与独立 status 文件。"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from api.refresh_service import indicator_label_id
from api.refresh_stamps import macro_tab_is_fresh, read_stamps, remember
from ingest.cn_macro import refresh_cn_macro
from ingest.macro_orchestrator import (
    MACRO_NON_DAILY_FREQUENCIES,
    iter_raw_series,
    iter_raw_series_for_tab,
    refresh_all_macro,
    refresh_macro_tab,
)
from metrics.build_macro_cache import rebuild_all_macro_cache, rebuild_macro_tab_cache
from scripts.sync_to_aliyun import macro_refresh_relpaths, maybe_auto_sync
from storage.file_lock import write_json_atomic


class MacroRefreshCancelled(Exception):
    """宏观刷新在序列边界响应取消。"""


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
        "cancel_requested": False,
    }


def request_macro_refresh_cancel(data_dir: Path) -> dict:
    current = read_macro_refresh_status(data_dir)
    if current.get("state") != "running":
        return current
    current["cancel_requested"] = True
    write_macro_refresh_status(data_dir, current)
    return current


def mark_macro_refresh_cancelled(data_dir: Path) -> None:
    current = read_macro_refresh_status(data_dir)
    write_macro_refresh_status(
        data_dir,
        {
            **current,
            "state": "cancelled",
            "cancel_requested": False,
            "finished_at_bj": _now_bj(),
        },
    )


def raise_if_macro_cancelled(data_dir: Path) -> None:
    if read_macro_refresh_status(data_dir).get("cancel_requested"):
        raise MacroRefreshCancelled()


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
    raise_if_macro_cancelled(data_dir)
    current = read_macro_refresh_status(data_dir)
    current["page"] = "macro"
    current["item_id"] = item_id
    current["progress"] = {"done": done, "total": total}
    write_macro_refresh_status(data_dir, current)


def _running_macro_payload(data_dir: Path, payload: dict) -> dict:
    if read_macro_refresh_status(data_dir).get("cancel_requested"):
        payload = {**payload, "cancel_requested": True}
    return payload


def _first_indicator_id(series_list) -> str | None:
    if not series_list:
        return None
    return indicator_label_id(series_list[0].id)


MACRO_TABS = ("rates", "inflation", "labor", "growth")
CN_TAB = "cn"


def _sync_macro_success(
    data_dir: Path,
    *,
    tab: str | None = None,
    raw_ids: list[str] | None = None,
    include_cn: bool = False,
    full_macro_cache: bool = False,
) -> None:
    """盖章后窄同步宏观域；每轮 job 只应调用一次。"""
    maybe_auto_sync(
        data_dir,
        relpaths=macro_refresh_relpaths(
            data_dir,
            tab=tab,
            raw_ids=raw_ids,
            include_cn=include_cn,
            full_macro_cache=full_macro_cache,
        ),
    )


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


def _run_cn_only(data_dir: Path, *, force: bool) -> None:
    """只拉中国宏观三块。"""
    if not force and macro_tab_is_fresh(read_stamps(data_dir), CN_TAB):
        _finish_macro_skipped(
            data_dir,
            total=1,
            skipped=[f"macro:{CN_TAB}"],
            scope="macro_tab",
            tab=CN_TAB,
        )
        return
    write_macro_refresh_status(
        data_dir,
        _running_macro_payload(
            data_dir,
            {
                **idle_macro_refresh_status(),
                "state": "running",
                "scope": "macro_tab",
                "market_id": CN_TAB,
                "page": "macro",
                "item_id": "cn_macro",
                "progress": {"done": 0, "total": 1},
                "started_at_bj": _now_bj(),
            },
        ),
    )
    try:
        raise_if_macro_cancelled(data_dir)
        refresh_cn_macro(data_dir, auto_sync=False)
    except MacroRefreshCancelled:
        mark_macro_refresh_cancelled(data_dir)
        return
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
    remember(data_dir, macro_tabs=[CN_TAB])
    _sync_macro_success(data_dir, tab=CN_TAB, include_cn=True)


def run_macro_refresh(data_dir: Path, *, tab: str | None = None, force: bool = False) -> None:
    """本机 ingest（若开）+ 重建 cache；仅月/季/周等非日度宏观，或指定 tab。"""
    if tab == CN_TAB:
        _run_cn_only(data_dir, force=force)
        return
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
            _running_macro_payload(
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
            ),
        )

        def progress_cb(done: int, tot: int) -> None:
            current = read_macro_refresh_status(data_dir)
            current["progress"] = {"done": done, "total": tot}
            write_macro_refresh_status(data_dir, current)

        def on_item_start(series, done: int, tot: int) -> None:
            _mark_macro(data_dir, item_id=indicator_label_id(series.id), done=done, total=tot)

        try:
            raise_if_macro_cancelled(data_dir)
            refresh_macro_tab(
                data_dir,
                tab,
                progress_cb=progress_cb,
                on_item_start=on_item_start,
                auto_sync=False,
            )
        except MacroRefreshCancelled:
            mark_macro_refresh_cancelled(data_dir)
            return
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
        _sync_macro_success(
            data_dir,
            tab=tab,
            raw_ids=[series.id for series in series_list],
        )
        return

    stamps = read_stamps(data_dir)
    fresh_tabs = [] if force else [name for name in MACRO_TABS if macro_tab_is_fresh(stamps, name)]
    cn_fresh = (not force) and macro_tab_is_fresh(stamps, CN_TAB)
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
    if cn_fresh:
        skipped.append(f"macro:{CN_TAB}")
    if not series_list and cn_fresh:
        _finish_macro_skipped(data_dir, total=total, skipped=skipped, scope="macro", tab=None)
        return
    if not series_list:
        _run_cn_only(data_dir, force=force)
        return
    write_macro_refresh_status(
        data_dir,
        _running_macro_payload(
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
        ),
    )

    def progress_cb(done: int, tot: int) -> None:
        current = read_macro_refresh_status(data_dir)
        current["progress"] = {"done": done, "total": tot}
        write_macro_refresh_status(data_dir, current)

    def on_item_start(series, done: int, tot: int) -> None:
        _mark_macro(data_dir, item_id=indicator_label_id(series.id), done=done, total=tot)

    try:
        raise_if_macro_cancelled(data_dir)
        refresh_all_macro(
            data_dir,
            progress_cb=progress_cb,
            on_item_start=on_item_start,
            frequencies=MACRO_NON_DAILY_FREQUENCIES,
            only_ids={series.id for series in series_list},
            progress_offset=skipped_count,
            progress_total=total,
            auto_sync=False,
        )
        if not cn_fresh:
            raise_if_macro_cancelled(data_dir)
            _mark_macro(data_dir, item_id="cn_macro", done=total, total=total)
            refresh_cn_macro(data_dir, auto_sync=False)
    except MacroRefreshCancelled:
        mark_macro_refresh_cancelled(data_dir)
        return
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
    stamped = [name for name in MACRO_TABS if name not in fresh_tabs]
    if not cn_fresh:
        stamped.append(CN_TAB)
    remember(data_dir, macro_tabs=stamped)
    _sync_macro_success(
        data_dir,
        raw_ids=[series.id for series in series_list],
        include_cn=not cn_fresh,
        full_macro_cache=True,
    )


def run_macro_rebuild(data_dir: Path, *, tab: str | None = None, force: bool = False) -> None:
    """仅按 parquet 重建 cache（阿里云）。"""
    stamps = read_stamps(data_dir)
    if tab == CN_TAB and not force and macro_tab_is_fresh(stamps, CN_TAB):
        _finish_macro_skipped(
            data_dir,
            total=1,
            skipped=[f"macro:{CN_TAB}"],
            scope="macro_tab",
            tab=CN_TAB,
        )
        return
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
    cn_fresh = bool(tab) or ((not force) and macro_tab_is_fresh(stamps, CN_TAB))
    if not tab and fresh_tabs and len(fresh_tabs) == len(MACRO_TABS) and cn_fresh:
        _finish_macro_skipped(
            data_dir,
            total=1,
            skipped=[f"macro:{name}" for name in fresh_tabs] + [f"macro:{CN_TAB}"],
            scope="macro",
            tab=None,
        )
        return
    write_macro_refresh_status(
        data_dir,
        _running_macro_payload(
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
        ),
    )
    ran_tabs = [tab] if tab else [name for name in MACRO_TABS if name not in fresh_tabs]
    if not tab and not cn_fresh:
        ran_tabs.append(CN_TAB)
    try:
        raise_if_macro_cancelled(data_dir)
        if tab:
            rebuild_macro_tab_cache(tab, data_dir)
        elif fresh_tabs:
            for name in ran_tabs:
                raise_if_macro_cancelled(data_dir)
                rebuild_macro_tab_cache(name, data_dir)
        else:
            rebuild_all_macro_cache(data_dir)
    except MacroRefreshCancelled:
        mark_macro_refresh_cancelled(data_dir)
        return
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
