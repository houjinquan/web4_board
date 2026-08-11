from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from api.auth import verify_basic
from api.schemas import (
    MarketDetailResponse,
    MarketSummaryItem,
    SeriesResponse,
    SummaryResponse,
)
from config import PROJECT_ROOT, load_markets, load_settings

router = APIRouter(prefix="/api", tags=["api"])


def _data_dir(request: Request | None = None, override: Path | None = None) -> Path:
    if override is not None:
        return override
    if request is not None and hasattr(request.app.state, "data_dir"):
        return request.app.state.data_dir
    return PROJECT_ROOT / "data"


def _read_json(path: Path) -> dict:
    if not path.exists():
        raise HTTPException(status_code=503, detail="Cache not ready; run backfill first")
    return json.loads(path.read_text(encoding="utf-8"))


@router.get("/health")
def health(_user: str = Depends(verify_basic)) -> dict:
    return {"status": "ok"}


@router.get("/summary", response_model=SummaryResponse)
def summary(
    request: Request,
    _user: str = Depends(verify_basic),
) -> SummaryResponse:
    payload = _read_json(_data_dir(request) / "cache" / "summary.json")
    return SummaryResponse(**payload)


@router.get("/markets")
def markets(_user: str = Depends(verify_basic)) -> list[dict]:
    return [
        {
            "id": m.id,
            "display_name": m.display_name,
            "timezone": m.timezone,
            "job_group": m.job_group,
        }
        for m in load_markets()
    ]


@router.get("/markets/{market_id}", response_model=MarketDetailResponse)
def market_detail(
    market_id: str,
    request: Request,
    _user: str = Depends(verify_basic),
) -> MarketDetailResponse:
    path = _data_dir(request) / "cache" / "markets" / f"{market_id}.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Unknown market or cache missing")
    payload = _read_json(path)
    return MarketDetailResponse(
        id=payload["id"],
        display_name=payload.get("display_name", market_id),
        timezone=payload.get("timezone", ""),
        stale=payload.get("stale", False),
        source=payload.get("source", ""),
        as_of=payload.get("as_of"),
        vol_last=payload.get("vol_last"),
        vol_change_5d=payload.get("vol_change_5d"),
        vol_percentile=payload.get("vol_percentile"),
        percentile_window_years=payload.get("percentile_window_years"),
        underlying_return_window=payload.get("underlying_return_window"),
        underlying_return_1m=payload.get("underlying_return_1m"),
        market_regime=payload.get("market_regime"),
        stats_by_window=payload.get("stats_by_window") or {},
        divergence=payload.get("divergence", {"code": "none", "message": ""}),
    )


@router.get("/markets/{market_id}/series", response_model=SeriesResponse)
def market_series(
    market_id: str,
    request: Request,
    range: str = Query(default="3M", alias="range"),
    overlays: str = Query(default=""),
    _user: str = Depends(verify_basic),
) -> SeriesResponse:
    settings = load_settings()
    if range not in settings.range_trading_days:
        raise HTTPException(status_code=400, detail="Invalid range")
    path = _data_dir(request) / "cache" / "markets" / f"{market_id}.json"
    payload = _read_json(path)
    series = payload.get("series_by_range", {}).get(range)
    if not series:
        raise HTTPException(status_code=404, detail="Series not found")
    markers = series.get("divergence_markers", [])
    if "divergence" not in overlays.split(","):
        markers = []
    return SeriesResponse(
        range=range,
        dates=series["dates"],
        vol=series["vol"],
        underlying_return_pct=series["underlying_return_pct"],
        realized_vol_pct=series["realized_vol_pct"],
        divergence_markers=markers,
        source=payload.get("source", ""),
        as_of=payload.get("as_of"),
        underlying_ohlc=series.get("underlying_ohlc") or {},
        vol_ohlc=series.get("vol_ohlc") or {},
        underlying_ohlc_available=bool(series.get("underlying_ohlc_available")),
        vol_ohlc_available=bool(series.get("vol_ohlc_available")),
    )
