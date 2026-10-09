# -*- coding: utf-8 -*-
"""策略试参 API：仅本机管理员可预览和保留。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from api.auth import data_dir_of, ingest_enabled, verify_admin
from backtest.config import STRATEGIES
from backtest.tune import TuneLockError, compare_tune, keep_tune_value
from config import CONFIG_DIR, load_markets, load_settings
from storage.parquet_store import read_bars
from strategy.tune_params import TUNE_RANGES, tune_catalog, validate_tune_value

router = APIRouter(prefix="/api/tune", tags=["tune"])

TUNE_MARKET_IDS = (
    "us_spx_vix", "us_ndx_vxn", "jp_n225_jniv", "hk_hsi_vhsi",
    "hk_hscei_vhscei", "cn_50etf_qvix", "cn_300etf_qvix",
)


class TunePreviewIn(BaseModel):
    parameter: str
    value: Any
    markets: list[str]
    strategies: list[str]


class TuneKeepIn(BaseModel):
    parameter: str
    value: Any


def require_local_admin(user: dict = Depends(verify_admin)) -> dict:
    if not ingest_enabled():
        raise HTTPException(status_code=403, detail="local_only")
    return user


def _tune_market_ids() -> list[str]:
    loaded = {market.id for market in load_markets()}
    return [market_id for market_id in TUNE_MARKET_IDS if market_id in loaded]


def _ordered_request(markets: list[str], strategies: list[str]) -> tuple[list[str], list[str]]:
    if not markets or not strategies:
        raise HTTPException(status_code=400, detail="empty_selection")
    known = _tune_market_ids()
    unknown = [market_id for market_id in markets if market_id not in known]
    if unknown:
        raise HTTPException(status_code=400, detail="unknown_market")
    bad = [name for name in strategies if name not in STRATEGIES]
    if bad:
        raise HTTPException(status_code=400, detail="unknown_strategy")
    chosen = set(markets)
    books = set(strategies)
    return (
        [market_id for market_id in known if market_id in chosen],
        [name for name in STRATEGIES if name in books],
    )


@router.get("/catalog")
def get_catalog(_user: dict = Depends(require_local_admin)) -> dict:
    settings = load_settings()
    return {
        "parameters": tune_catalog(settings),
        "markets": [{"id": market_id} for market_id in _tune_market_ids()],
        "strategies": list(STRATEGIES),
        "ranges": list(TUNE_RANGES),
    }


@router.post("/preview")
def post_preview(
    body: TunePreviewIn,
    request: Request,
    _user: dict = Depends(require_local_admin),
) -> dict:
    try:
        validate_tune_value(body.parameter, body.value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    market_ids, strategies = _ordered_request(body.markets, body.strategies)
    data_dir = data_dir_of(request)
    bars = {market_id: read_bars(market_id, data_dir) for market_id in market_ids}
    return compare_tune(
        bars,
        settings=load_settings(),
        parameter=body.parameter,
        value=body.value,
        market_ids=market_ids,
        strategies=strategies,
    )


@router.post("/keep")
def post_keep(
    body: TuneKeepIn,
    request: Request,
    _user: dict = Depends(require_local_admin),
) -> dict:
    try:
        written = keep_tune_value(
            Path(CONFIG_DIR) / "settings.json",
            data_dir_of(request),
            body.parameter,
            body.value,
        )
    except TuneLockError as exc:
        raise HTTPException(status_code=409, detail="refresh_locked") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"parameter": body.parameter, "value": written}
