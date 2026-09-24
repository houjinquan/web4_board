"""美股期权 tab 只读 API + 管理员刷新（Yahoo OHLC / options cache）。"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from api.auth import verify_admin
from api.options_refresh_service import (
    idle_options_refresh_status,
    read_options_refresh_status,
    reconcile_options_refresh_status,
    run_options_rebuild,
    write_options_refresh_status,
)
from api.schemas import OptionsSeriesResponse, OptionsSummaryResponse, RefreshStatusResponse
from config import PROJECT_ROOT, load_settings
from metrics.options_cache import DEFAULT_OPTION_TICKER, OPTION_TICKERS
from metrics.series import chart_range_codes
from storage.file_lock import RefreshLock

router = APIRouter(prefix="/api", tags=["options"])

_SIGNAL_KEYS = ("signal", "patterns", "score", "reason_cn")


class OptionsRefreshRequest(BaseModel):
    """POST /api/options/refresh：全量或单个 ticker。"""
    ticker: str | None = Field(default=None, description="Omit to rebuild all watchlist tickers")


def _data_dir(request: Request | None = None, override: Path | None = None) -> Path:
    if override is not None:
        return override
    if request is not None and hasattr(request.app.state, "data_dir"):
        return request.app.state.data_dir
    return PROJECT_ROOT / "data"


def _read_json(path: Path) -> dict:
    if not path.exists():
        raise HTTPException(status_code=503, detail="Options cache not ready; run jobs.options_rebuild")
    return json.loads(path.read_text(encoding="utf-8"))


def normalize_options_markers(raw: Any) -> dict[str, list[dict[str, Any]]]:
    """Coerce legacy list markers to strategy1/strategy2 dict (pre-dual-track cache)."""
    if isinstance(raw, list):
        return {"strategy1": raw, "strategy2": []}
    if isinstance(raw, dict):
        out: dict[str, list[dict[str, Any]]] = {}
        for key in ("strategy1", "strategy2"):
            val = raw.get(key)
            out[key] = val if isinstance(val, list) else []
        return out
    return {"strategy1": [], "strategy2": []}


def normalize_options_daily(raw: Any) -> dict[str, Any]:
    """Ensure daily.strategy1/strategy2 exist; lift flat signal keys into strategy1."""
    if not isinstance(raw, dict):
        return {}
    daily = dict(raw)
    if "strategy1" not in daily and any(k in daily for k in _SIGNAL_KEYS):
        daily["strategy1"] = {k: daily.get(k) or [] for k in _SIGNAL_KEYS}
    if "strategy1" not in daily:
        daily["strategy1"] = {k: [] for k in _SIGNAL_KEYS}
    elif not isinstance(daily["strategy1"], dict):
        daily["strategy1"] = {k: [] for k in _SIGNAL_KEYS}
    if "strategy2" not in daily or not isinstance(daily["strategy2"], dict):
        daily["strategy2"] = {k: [] for k in _SIGNAL_KEYS}
    return daily


def _options_lock(request: Request) -> RefreshLock:
    return RefreshLock(_data_dir(request) / ".options_refresh.lock")


def _run_options_job(lock: RefreshLock, data_dir: Path, ticker: str | None) -> None:
    try:
        run_options_rebuild(data_dir, ticker=ticker)
    except Exception as exc:  # noqa: BLE001
        current = read_options_refresh_status(data_dir)
        if current.get("state") == "running":
            write_options_refresh_status(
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


@router.get("/options", response_model=OptionsSummaryResponse)
def options_summary(request: Request) -> OptionsSummaryResponse:
    path = _data_dir(request) / "cache" / "options" / "summary.json"
    if not path.exists():
        return OptionsSummaryResponse(
            generated_at_bj="",
            default=DEFAULT_OPTION_TICKER,
            tickers=list(OPTION_TICKERS),
            as_of=None,
            missing=list(OPTION_TICKERS),
        )
    payload = _read_json(path)
    return OptionsSummaryResponse(**payload)


@router.get("/options/refresh/status", response_model=RefreshStatusResponse)
def options_refresh_status(request: Request) -> RefreshStatusResponse:
    data_dir = _data_dir(request)
    lock = _options_lock(request)
    payload = reconcile_options_refresh_status(data_dir, lock_held=lock.is_held())
    return RefreshStatusResponse(**payload)


@router.post("/options/refresh", response_model=RefreshStatusResponse, status_code=202)
def options_refresh_start(
    request: Request,
    background_tasks: BackgroundTasks,
    body: OptionsRefreshRequest | None = None,
    _admin: dict = Depends(verify_admin),
) -> RefreshStatusResponse:
    ticker = (body.ticker.upper().strip() if body and body.ticker else None)
    if ticker and ticker not in OPTION_TICKERS:
        raise HTTPException(status_code=400, detail="Unknown options ticker")

    data_dir = _data_dir(request)
    lock = _options_lock(request)
    if not lock.acquire(timeout=0):
        current = read_options_refresh_status(data_dir)
        raise HTTPException(status_code=409, detail=current)

    started = {
        **idle_options_refresh_status(),
        "state": "running",
        "scope": "options_ticker" if ticker else "options",
        "market_id": ticker,
        "progress": {"done": 0, "total": 1 if ticker else len(OPTION_TICKERS)},
        "started_at_bj": datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M:%S"),
    }
    write_options_refresh_status(data_dir, started)
    background_tasks.add_task(_run_options_job, lock, data_dir, ticker)
    return RefreshStatusResponse(**started)


@router.get("/options/{ticker}", response_model=OptionsSeriesResponse)
def options_series(
    ticker: str,
    request: Request,
    range: str = Query(default="6M", alias="range"),
) -> OptionsSeriesResponse:
    settings = load_settings()
    if range not in chart_range_codes(settings):
        raise HTTPException(status_code=400, detail="Invalid range")
    symbol = ticker.upper().strip()
    path = _data_dir(request) / "cache" / "options" / f"{symbol}.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Unknown ticker or options cache missing")
    payload = _read_json(path)
    series = (payload.get("series_by_range") or {}).get(range)
    if not series:
        raise HTTPException(status_code=404, detail="Series not found")
    return OptionsSeriesResponse(
        ticker=payload.get("ticker") or symbol,
        range=range,
        dates=series.get("dates") or [],
        ohlc=series.get("ohlc") or {},
        ohlc_available=bool(series.get("ohlc_available")),
        volume=series.get("volume") or [],
        call_oi=series.get("call_oi") or [],
        put_oi=series.get("put_oi") or [],
        oi_pcr=series.get("oi_pcr") or [],
        vol_pcr=series.get("vol_pcr") or [],
        donchian_upper=series.get("donchian_upper") or [],
        donchian_lower=series.get("donchian_lower") or [],
        markers=normalize_options_markers(series.get("markers")),
        daily=normalize_options_daily(series.get("daily")),
        source=payload.get("source") or "",
        as_of=payload.get("as_of"),
        missing=bool(payload.get("missing")),
    )
