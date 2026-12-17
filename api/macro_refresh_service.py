"""宏观刷新编排与独立 status 文件。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from api.refresh_job_status import RefreshJobStatus
from api.refresh_service import indicator_label_id
from api.refresh_stamps import macro_tab_is_fresh, read_stamps, remember
from ingest.capex_tables import CapexTableError
from ingest.cn_macro import refresh_cn_macro
from ingest.company_cash import CAPEX_TAB_TICKERS, COMPANY_FAMILY_TICKERS
from ingest.macro_orchestrator import (
    LABOR_GROWTH_PANEL_TABS,
    MACRO_NON_DAILY_FREQUENCIES,
    iter_raw_series,
    iter_raw_series_for_labor_growth_panels,
    iter_raw_series_for_tab,
    refresh_all_macro,
    refresh_labor_growth_panels,
    refresh_macro_tab,
    should_refresh_company_cash,
)
from metrics.build_macro_cache import rebuild_all_macro_cache, rebuild_macro_tab_cache
from scripts.sync_to_aliyun import macro_refresh_relpaths, maybe_auto_sync


class MacroRefreshCancelled(Exception):
    """宏观刷新在序列边界响应取消。"""


_MACRO_STATUS = RefreshJobStatus(
    "macro_refresh_status.json",
    cancelled_exc=MacroRefreshCancelled,
)


def _now_bj() -> str:
    return datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M:%S")


def _status_path(data_dir: Path) -> Path:
    return _MACRO_STATUS.path(data_dir)


def idle_macro_refresh_status() -> dict:
    return _MACRO_STATUS.idle()


def request_macro_refresh_cancel(data_dir: Path) -> dict:
    return _MACRO_STATUS.request_cancel(data_dir)


def mark_macro_refresh_cancelled(data_dir: Path) -> None:
    _MACRO_STATUS.mark_cancelled(data_dir)


def raise_if_macro_cancelled(data_dir: Path) -> None:
    _MACRO_STATUS.raise_if_cancelled(data_dir)


def read_macro_refresh_status(data_dir: Path) -> dict:
    return _MACRO_STATUS.read(data_dir)


def write_macro_refresh_status(data_dir: Path, payload: dict) -> None:
    _MACRO_STATUS.write(data_dir, payload)


def reconcile_macro_refresh_status(data_dir: Path, *, lock_held: bool) -> dict:
    return _MACRO_STATUS.reconcile(data_dir, lock_held=lock_held)


def _mark_macro(data_dir: Path, *, item_id: str | None, done: int, total: int) -> None:
    raise_if_macro_cancelled(data_dir)
    current = read_macro_refresh_status(data_dir)
    current["page"] = "macro"
    current["item_id"] = item_id
    current["progress"] = {"done": done, "total": total}
    write_macro_refresh_status(data_dir, current)


def _running_macro_payload(data_dir: Path, payload: dict) -> dict:
    return _MACRO_STATUS.preserve_cancel(data_dir, payload)


def _first_indicator_id(series_list) -> str | None:
    if not series_list:
        return None
    return indicator_label_id(series_list[0].id)


MACRO_TABS = ("rates", "inflation", "labor", "growth", "supply", "capex")
CN_TAB = "cn"


def _sync_macro_success(
    data_dir: Path,
    *,
    tab: str | None = None,
    tabs: list[str] | None = None,
    raw_ids: list[str] | None = None,
    include_cn: bool = False,
    full_macro_cache: bool = False,
) -> None:
    """盖章后窄同步宏观域；每轮 job 只应调用一次。"""
    cache_tabs = tabs
    if cache_tabs is None and tab in LABOR_GROWTH_PANEL_TABS:
        cache_tabs = list(LABOR_GROWTH_PANEL_TABS)
    maybe_auto_sync(
        data_dir,
        relpaths=macro_refresh_relpaths(
            data_dir,
            tab=tab,
            tabs=cache_tabs,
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
    if tab in LABOR_GROWTH_PANEL_TABS and not force:
        stamps = read_stamps(data_dir)
        if all(macro_tab_is_fresh(stamps, name) for name in LABOR_GROWTH_PANEL_TABS):
            _finish_macro_skipped(
                data_dir,
                total=len(iter_raw_series_for_labor_growth_panels()),
                skipped=[f"macro:{name}" for name in LABOR_GROWTH_PANEL_TABS],
                scope="macro_tab",
                tab=tab,
            )
            return
    elif tab and tab != "capex" and not force and macro_tab_is_fresh(read_stamps(data_dir), tab):
        _finish_macro_skipped(
            data_dir,
            total=len(iter_raw_series_for_tab(tab)),
            skipped=[f"macro:{tab}"],
            scope="macro_tab",
            tab=tab,
        )
        return
    if tab:
        series_list = (
            iter_raw_series_for_labor_growth_panels()
            if tab in LABOR_GROWTH_PANEL_TABS
            else iter_raw_series_for_tab(tab)
        )
        total = len(series_list)
        if tab == "supply":
            total += len(COMPANY_FAMILY_TICKERS)
        elif tab == "capex":
            total += len(CAPEX_TAB_TICKERS)
        capex_tables_only = (
            tab == "capex"
            and not force
            and macro_tab_is_fresh(read_stamps(data_dir), tab)
        )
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
            raise_if_macro_cancelled(data_dir)
            current = read_macro_refresh_status(data_dir)
            current["progress"] = {"done": done, "total": tot}
            write_macro_refresh_status(data_dir, current)

        def on_item_start(series, done: int, tot: int) -> None:
            _mark_macro(data_dir, item_id=indicator_label_id(series.id), done=done, total=tot)

        try:
            raise_if_macro_cancelled(data_dir)
            if tab in LABOR_GROWTH_PANEL_TABS:
                refresh_labor_growth_panels(
                    data_dir,
                    progress_cb=progress_cb,
                    on_item_start=on_item_start,
                    auto_sync=False,
                )
            elif capex_tables_only:
                rebuild_macro_tab_cache("capex", data_dir)
            else:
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
        stamped_tabs = list(LABOR_GROWTH_PANEL_TABS) if tab in LABOR_GROWTH_PANEL_TABS else [tab]
        remember(data_dir, macro_tabs=stamped_tabs, rates=tab == "rates")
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
    cash_total = len(COMPANY_FAMILY_TICKERS) if should_refresh_company_cash(
        frequencies=MACRO_NON_DAILY_FREQUENCIES,
        only_ids={series.id for series in series_list},
    ) else 0
    total += cash_total
    skipped_count = len(non_daily) - len(series_list)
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
        raise_if_macro_cancelled(data_dir)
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
    if tab and tab != "capex" and not force and macro_tab_is_fresh(stamps, tab):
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
    warnings: list[str] = []
    try:
        raise_if_macro_cancelled(data_dir)
        if tab:
            rebuild_macro_tab_cache(tab, data_dir)
        elif fresh_tabs:
            for name in ran_tabs:
                raise_if_macro_cancelled(data_dir)
                try:
                    rebuild_macro_tab_cache(name, data_dir)
                except CapexTableError as exc:
                    if name != "capex":
                        raise
                    warnings.append(str(exc))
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
            **({"warnings": warnings} if warnings else {}),
        },
    )
    remember(
        data_dir,
        macro_tabs=[name for name in ran_tabs if name and not (warnings and name == "capex")],
        rates=tab == "rates",
    )
