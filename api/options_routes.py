"""美股期权 tab 只读 API。"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request

from api.schemas import OptionsSeriesResponse, OptionsSummaryResponse
from config import PROJECT_ROOT, load_settings
from metrics.options_cache import DEFAULT_OPTION_TICKER, OPTION_TICKERS
from metrics.series import chart_range_codes

router = APIRouter(prefix="/api", tags=["options"])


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
        markers=series.get("markers") or [],
        daily=series.get("daily") or {},
        source=payload.get("source") or "",
        as_of=payload.get("as_of"),
        missing=bool(payload.get("missing")),
    )
