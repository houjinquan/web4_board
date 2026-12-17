"""宏观只读 API 与管理员刷新。"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request

from api.auth import ingest_enabled, verify_admin
from api.macro_refresh_service import (
    MACRO_TABS,
    idle_macro_refresh_status,
    read_macro_refresh_status,
    reconcile_macro_refresh_status,
    request_macro_refresh_cancel,
    run_macro_rebuild,
    run_macro_refresh,
    write_macro_refresh_status,
)
from api.refresh_stamps import macro_tab_is_fresh, read_stamps
from api.schemas import (
    MacroFamilyDetailResponse,
    MacroIndicatorDetailResponse,
    MacroRefreshRequest,
    MacroSummaryResponse,
    RefreshStatusResponse,
)
from config import PROJECT_ROOT, get_macro_family, load_macro
from metrics.build_cn_macro_cache import build_cn_payload
from ingest.company_cash import CAPEX_TAB_TICKERS, COMPANY_FAMILY_TICKERS
from ingest.macro_orchestrator import (
    LABOR_GROWTH_PANEL_TABS,
    MACRO_NON_DAILY_FREQUENCIES,
    iter_raw_series,
    iter_raw_series_for_labor_growth_panels,
    iter_raw_series_for_tab,
)
from storage.file_lock import RefreshLock

router = APIRouter(prefix="/api/macro", tags=["macro"])


def _data_dir(request: Request) -> Path:
    if hasattr(request.app.state, "data_dir"):
        return Path(request.app.state.data_dir)
    return PROJECT_ROOT / "data"


def _read_json(path: Path) -> dict:
    if not path.exists():
        raise HTTPException(status_code=503, detail="Macro cache not ready")
    return json.loads(path.read_text(encoding="utf-8"))


def _macro_lock(request: Request) -> RefreshLock:
    return RefreshLock(_data_dir(request) / ".macro_refresh.lock")


def _run_macro_job(
    lock: RefreshLock,
    data_dir: Path,
    tab: str | None = None,
    force: bool = False,
) -> None:
    try:
        if ingest_enabled():
            run_macro_refresh(data_dir, tab=tab, force=force)
        else:
            run_macro_rebuild(data_dir, tab=tab, force=force)
    except Exception as exc:
        current = read_macro_refresh_status(data_dir)
        if current.get("state") == "running":
            write_macro_refresh_status(
                data_dir,
                {
                    **current,
                    "state": "failed",
                    "error": str(exc),
                    "finished_at_bj": datetime.now(ZoneInfo("Asia/Shanghai")).strftime(
                        "%Y-%m-%d %H:%M:%S"
                    ),
                },
            )
    finally:
        lock.release()


@router.get("/cn")
def cn_macro(request: Request) -> dict:
    path = _data_dir(request) / "cache" / "macro" / "cn.json"
    if path.exists():
        return _read_json(path)
    return build_cn_payload(_data_dir(request))


@router.get("/summary", response_model=MacroSummaryResponse)
def macro_summary(request: Request) -> MacroSummaryResponse:
    payload = _read_json(_data_dir(request) / "cache" / "macro" / "summary.json")
    return MacroSummaryResponse(**payload)


@router.get("/indicators/{indicator_id}", response_model=MacroIndicatorDetailResponse)
def macro_indicator(indicator_id: str, request: Request) -> MacroIndicatorDetailResponse:
    path = _data_dir(request) / "cache" / "macro" / "indicators" / f"{indicator_id}.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Unknown indicator or cache missing")
    payload = _read_json(path)
    return MacroIndicatorDetailResponse(**payload)


@router.get("/families/{family_id}", response_model=MacroFamilyDetailResponse)
def macro_family(family_id: str, request: Request) -> MacroFamilyDetailResponse:
    path = _data_dir(request) / "cache" / "macro" / "families" / f"{family_id}.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Unknown family or cache missing")
    payload = _read_json(path)
    try:
        payload["combo_chart"] = get_macro_family(family_id).combo_chart
    except KeyError:
        payload.setdefault("combo_chart", False)
    return MacroFamilyDetailResponse(**payload)


@router.get("/refresh/status", response_model=RefreshStatusResponse)
def macro_refresh_status(request: Request) -> RefreshStatusResponse:
    data_dir = _data_dir(request)
    lock = _macro_lock(request)
    payload = reconcile_macro_refresh_status(data_dir, lock_held=lock.is_held())
    return RefreshStatusResponse(**payload)


@router.post("/refresh/cancel", response_model=RefreshStatusResponse)
def macro_refresh_cancel(
    request: Request,
    _admin: dict = Depends(verify_admin),
) -> RefreshStatusResponse:
    data_dir = _data_dir(request)
    return RefreshStatusResponse(**request_macro_refresh_cancel(data_dir))


@router.post("/refresh", response_model=RefreshStatusResponse, status_code=202)
def macro_refresh_start(
    request: Request,
    background_tasks: BackgroundTasks,
    body: MacroRefreshRequest | None = None,
    _admin: dict = Depends(verify_admin),
) -> RefreshStatusResponse:
    data_dir = _data_dir(request)
    lock = _macro_lock(request)
    if not lock.acquire(timeout=0):
        current = read_macro_refresh_status(data_dir)
        raise HTTPException(status_code=409, detail=current)

    tab = body.tab if body else None
    force = bool(body.force) if body else False
    known_tabs = {f.tab for f in load_macro().families} | {"cn", "supply", "capex"}
    if tab and tab not in known_tabs:
        lock.release()
        raise HTTPException(status_code=400, detail=f"Unknown macro tab: {tab}")

    labor_growth = tab in LABOR_GROWTH_PANEL_TABS
    if labor_growth:
        total = len(iter_raw_series_for_labor_growth_panels())
    elif tab:
        total = len(iter_raw_series_for_tab(tab))
        if tab == "supply":
            total += len(COMPANY_FAMILY_TICKERS)
        elif tab == "capex":
            total += len(CAPEX_TAB_TICKERS)
    else:
        total = len(iter_raw_series(frequencies=MACRO_NON_DAILY_FREQUENCIES)) + len(
            COMPANY_FAMILY_TICKERS
        )
    stamps = read_stamps(data_dir)
    macro_tabs = MACRO_TABS
    if force:
        skipped: list[str] = []
    elif labor_growth:
        skipped = (
            [f"macro:{name}" for name in LABOR_GROWTH_PANEL_TABS]
            if all(macro_tab_is_fresh(stamps, name) for name in LABOR_GROWTH_PANEL_TABS)
            else []
        )
    elif tab == "capex":
        skipped = []
    elif tab:
        skipped = [f"macro:{tab}"] if macro_tab_is_fresh(stamps, tab) else []
    else:
        skipped = [f"macro:{name}" for name in macro_tabs if macro_tab_is_fresh(stamps, name)]
    started = {
        **idle_macro_refresh_status(),
        "state": "running",
        "scope": "macro_tab" if tab else "macro",
        "market_id": tab,
        "skipped": skipped,
        "progress": {"done": 0, "total": total},
        "started_at_bj": datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M:%S"),
    }
    write_macro_refresh_status(data_dir, started)
    background_tasks.add_task(_run_macro_job, lock, data_dir, tab, force)
    return RefreshStatusResponse(**started)
