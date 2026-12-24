"""宏观只读 API 与管理员刷新。"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request

from api.auth import ingest_enabled, verify_admin
from api.macro_refresh_service import (
    MACRO_LANE,
    MACRO_TABS,
    run_macro_rebuild,
    run_macro_refresh,
)
from api.refresh_job_status import now_bj
from api.refresh_stamps import macro_tab_is_fresh, read_stamps
from api.schemas import (
    MacroFamilyDetailResponse,
    MacroIndicatorDetailResponse,
    MacroRefreshRequest,
    MacroSummaryResponse,
    RefreshStatusResponse,
)
from config import PROJECT_ROOT, get_macro_family
from metrics.build_cn_macro_cache import build_cn_payload
from ingest.company_cash import COMPANY_FAMILY_TICKERS
from ingest.macro_orchestrator import (
    MACRO_NON_DAILY_FREQUENCIES,
    iter_raw_series,
)

router = APIRouter(prefix="/api/macro", tags=["macro"])


def _data_dir(request: Request) -> Path:
    if hasattr(request.app.state, "data_dir"):
        return Path(request.app.state.data_dir)
    return PROJECT_ROOT / "data"


def _read_json(path: Path) -> dict:
    if not path.exists():
        raise HTTPException(status_code=503, detail="Macro cache not ready")
    return json.loads(path.read_text(encoding="utf-8"))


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
    return RefreshStatusResponse(**MACRO_LANE.reconcile_status(_data_dir(request)))


@router.post("/refresh/cancel", response_model=RefreshStatusResponse)
def macro_refresh_cancel(
    request: Request,
    _admin: dict = Depends(verify_admin),
) -> RefreshStatusResponse:
    return RefreshStatusResponse(**MACRO_LANE.request_cancel(_data_dir(request)))


@router.post("/refresh", response_model=RefreshStatusResponse, status_code=202)
def macro_refresh_start(
    request: Request,
    background_tasks: BackgroundTasks,
    body: MacroRefreshRequest | None = None,
    _admin: dict = Depends(verify_admin),
) -> RefreshStatusResponse:
    data_dir = _data_dir(request)
    lock = MACRO_LANE.acquire_or_409(data_dir)

    force = bool(body.force) if body else False
    total = len(iter_raw_series(frequencies=MACRO_NON_DAILY_FREQUENCIES)) + len(
        COMPANY_FAMILY_TICKERS
    )
    stamps = read_stamps(data_dir)
    if force:
        skipped: list[str] = []
    else:
        skipped = [f"macro:{name}" for name in MACRO_TABS if macro_tab_is_fresh(stamps, name)]
    started = {
        **MACRO_LANE.status.idle(),
        "state": "running",
        "scope": "macro",
        "skipped": skipped,
        "progress": {"done": 0, "total": total},
        "started_at_bj": now_bj(),
    }
    MACRO_LANE.status.write(data_dir, started)

    def _run() -> None:
        if ingest_enabled():
            run_macro_refresh(data_dir, force=force)
        else:
            run_macro_rebuild(data_dir, force=force)

    background_tasks.add_task(MACRO_LANE.run_job, lock, data_dir, _run)
    return RefreshStatusResponse(**started)
