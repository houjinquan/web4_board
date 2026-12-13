# -*- coding: utf-8 -*-
"""策略试参 API：仅本机管理员可预览和保留。"""

from __future__ import annotations

from dataclasses import replace

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from pydantic import BaseModel

from api.auth import data_dir_of, ingest_enabled, verify_admin
from backtest.config import STRATEGIES
from backtest.tune import (
    _channel_settings,
    compare_channel,
    compare_tune,
    markets_for_group,
    read_tune_status,
    reconcile_tune_status,
    run_tune_keep,
)
from config import PV_LINK_GROUPS, load_donchian, load_p_v_link, load_settings, load_turtle
from storage.file_lock import RefreshLock
from storage.parquet_store import read_bars
from strategy.tune_params import (
    INDEX_DEFAULT_MARKETS,
    REPORT_ONLY_RANGES,
    TUNE_RANGES,
    tune_catalog,
)

router = APIRouter(prefix="/api/tune", tags=["tune"])


class TunePreviewIn(BaseModel):
    group: str
    overrides: dict[str, int]
    markets: list[str]
    strategies: list[str]
    family: str = "p_v_link"
    variant: str = ""


class TuneKeepIn(BaseModel):
    group: str
    overrides: dict[str, int]
    family: str = "p_v_link"
    variant: str = ""


def require_local_admin(user: dict = Depends(verify_admin)) -> dict:
    if not ingest_enabled():
        raise HTTPException(status_code=403, detail="local_only")
    return user


def _group_or_400(group: str) -> str:
    if group not in PV_LINK_GROUPS:
        raise HTTPException(status_code=400, detail="unknown_group")
    return group


def _draft_for(group: str, overrides: dict[str, int]):
    _group_or_400(group)
    settings = replace(load_settings(), p_v_link=load_p_v_link(group))
    try:
        from backtest.tune import settings_with_overrides

        return settings_with_overrides(settings, overrides)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _ordered_request(group: str, markets: list[str], strategies: list[str]) -> tuple[list[str], list[str]]:
    if not markets or not strategies:
        raise HTTPException(status_code=400, detail="empty_selection")
    known = [market.id for market in markets_for_group(group)]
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


def _defaults(group: str, market_ids: list[str]) -> dict:
    if group == "index":
        markets = [market_id for market_id in INDEX_DEFAULT_MARKETS if market_id in market_ids]
    else:
        markets = list(market_ids)
    return {"markets": markets, "strategies": list(STRATEGIES)}


def _family_or_400(family: str) -> str:
    if family not in {"p_v_link", "donchian", "turtle"}:
        raise HTTPException(status_code=400, detail="unknown_family")
    return family


def _variant_or_400(variant: str) -> str:
    if variant not in {"mid", "long"}:
        raise HTTPException(status_code=400, detail="unknown_strategy")
    return variant


@router.get("/catalog")
def get_catalog(
    group: str = Query(default="index"),
    family: str = Query(default="p_v_link"),
    variant: str = Query(default="mid"),
    _user: dict = Depends(require_local_admin),
) -> dict:
    group = _group_or_400(group)
    family = _family_or_400(family)
    markets = markets_for_group(group)
    market_ids = [market.id for market in markets]
    if family == "p_v_link":
        settings = replace(load_settings(), p_v_link=load_p_v_link(group))
        return {
            "group": group,
            "family": family,
            "variant": "",
            "groups": list(PV_LINK_GROUPS),
            "parameters": tune_catalog(settings),
            "markets": [{"id": market.id, "board": market.board} for market in markets],
            "strategies": list(STRATEGIES),
            "ranges": list(TUNE_RANGES),
            "report_only_ranges": list(REPORT_ONLY_RANGES),
            "defaults": _defaults(group, market_ids),
        }
    chosen = _variant_or_400(variant)
    if family == "donchian":
        book = getattr(load_donchian(group), chosen)
        parameters = [{"key": "n", "value": book.n, "min": 2, "max": 250}]
    else:
        book = getattr(load_turtle(group), chosen)
        parameters = [
            {"key": "entry_n", "value": book.entry_n, "min": 2, "max": 250},
            {"key": "exit_n", "value": book.exit_n, "min": 2, "max": 250},
        ]
    defaults = _defaults(group, market_ids)
    defaults["strategies"] = [chosen]
    return {
        "group": group,
        "family": family,
        "variant": chosen,
        "groups": list(PV_LINK_GROUPS),
        "parameters": parameters,
        "markets": [{"id": market.id, "board": market.board} for market in markets],
        "strategies": ["mid", "long"],
        "ranges": list(TUNE_RANGES),
        "report_only_ranges": list(REPORT_ONLY_RANGES),
        "defaults": defaults,
    }


@router.post("/preview")
def post_preview(
    body: TunePreviewIn,
    request: Request,
    _user: dict = Depends(require_local_admin),
) -> dict:
    family = _family_or_400(body.family)
    if family != "p_v_link":
        variant = _variant_or_400(body.variant or (body.strategies[0] if body.strategies else ""))
        try:
            _channel_settings(body.group, family, variant, body.overrides, None)
        except (KeyError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        market_ids, _strategies = _ordered_request(body.group, body.markets, ["ls"])
        del _strategies
        data_dir = data_dir_of(request)
        bars = {market_id: read_bars(market_id, data_dir) for market_id in market_ids}
        return compare_channel(
            bars,
            group=body.group,
            family=family,
            variant=variant,
            overrides=body.overrides,
            market_ids=market_ids,
        )
    settings = replace(load_settings(), p_v_link=load_p_v_link(_group_or_400(body.group)))
    try:
        from backtest.tune import settings_with_overrides

        settings_with_overrides(settings, body.overrides)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    market_ids, strategies = _ordered_request(body.group, body.markets, body.strategies)
    data_dir = data_dir_of(request)
    bars = {market_id: read_bars(market_id, data_dir) for market_id in market_ids}
    return compare_tune(
        bars,
        settings=settings,
        overrides=body.overrides,
        market_ids=market_ids,
        strategies=strategies,
    )


def _run_keep_job(
    lock: RefreshLock,
    data_dir,
    group: str,
    overrides: dict[str, int],
    family: str = "p_v_link",
    variant: str = "",
) -> None:
    try:
        run_tune_keep(
            data_dir, group, overrides, lock_held_by_caller=True, family=family, variant=variant
        )
    finally:
        lock.release()


@router.post("/keep", status_code=202)
def post_keep(
    body: TuneKeepIn,
    request: Request,
    background_tasks: BackgroundTasks,
    _user: dict = Depends(require_local_admin),
) -> dict:
    family = _family_or_400(body.family)
    variant = ""
    if family == "p_v_link":
        _draft_for(body.group, body.overrides)
    else:
        variant = _variant_or_400(body.variant)
        try:
            _channel_settings(body.group, family, variant, body.overrides, None)
        except (KeyError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    data_dir = data_dir_of(request)
    lock = RefreshLock(data_dir / ".refresh.lock")
    if not lock.acquire(timeout=0):
        raise HTTPException(status_code=409, detail="refresh_locked")
    background_tasks.add_task(_run_keep_job, lock, data_dir, body.group, body.overrides, family, variant)
    status = read_tune_status(data_dir)
    status.update(
        {
            "state": "running",
            "group": body.group,
            "progress": status.get("progress") or {"done": 0, "total": 0},
            "error": None,
        }
    )
    return status


@router.get("/status")
def get_status(
    request: Request,
    _user: dict = Depends(require_local_admin),
) -> dict:
    data_dir = data_dir_of(request)
    lock = RefreshLock(data_dir / ".refresh.lock")
    return reconcile_tune_status(data_dir, lock_held=lock.is_held())
