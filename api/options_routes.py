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
    idle_options_prices_refresh_status,
    read_options_prices_refresh_last,
    read_options_prices_refresh_status,
    reconcile_options_prices_refresh_status,
    request_options_prices_refresh_cancel,
    run_options_prices_rebuild,
    write_options_prices_refresh_status,
)
from api.schemas import (
    OptionsOasSnap,
    OptionsOasSnapsResponse,
    OptionsSeriesResponse,
    OptionsSummaryResponse,
    RefreshLastResponse,
    RefreshStatusResponse,
    StrategyReturnRow,
    StrategyReturnTableResponse,
)
import pandas as pd

from config import PROJECT_ROOT, load_donchian, load_settings, load_turtle
from metrics.oas_history import empty_oas_history, read_oas_daily_history, read_oas_daily_snaps
from metrics.oas_strategy import OAS_PROFILES, build_oas_overlay
from metrics.options_cache import (
    default_option_root,
    option_chip_tickers,
    option_default_ticker,
    option_price_universe_tickers,
)
from metrics.series import _empty_donchian, _empty_turtle, chart_range_codes
from metrics.window_return import (
    build_fill_windows,
    build_marker_windows,
    build_signal_windows,
    window_metrics,
)
from strategy.donchian import compute_donchian
from strategy.turtle import compute_turtle
from storage.file_lock import RefreshLock

router = APIRouter(prefix="/api", tags=["options"])

_SIGNAL_KEYS = ("signal", "patterns", "score", "reason_cn")


class OptionsRefreshRequest(BaseModel):
    """POST /api/options/refresh/prices：全量或单个 ticker。"""
    ticker: str | None = Field(default=None, description="Omit to rebuild the full price universe")
    force: bool = False


def _data_dir(request: Request | None = None, override: Path | None = None) -> Path:
    if override is not None:
        return override
    if request is not None and hasattr(request.app.state, "data_dir"):
        return request.app.state.data_dir
    return PROJECT_ROOT / "data"


def _read_json(path: Path) -> dict:
    if not path.exists():
        raise HTTPException(status_code=503, detail="Options cache not ready; run jobs.options_cache_rebuild")
    return json.loads(path.read_text(encoding="utf-8"))


def _cache_file_missing(path: Path) -> bool:
    """只读文件开头的 missing 标记，避免为了子标签把整份序列读进内存。"""
    if not path.is_file():
        return True
    try:
        with path.open("r", encoding="utf-8") as handle:
            head = handle.read(256)
    except OSError:
        return True
    if '"missing":true' in head or '"missing": true' in head:
        return True
    if '"missing":false' in head or '"missing": false' in head:
        return False
    return True


def normalize_options_markers(raw: Any) -> dict[str, list[dict[str, Any]]]:
    if isinstance(raw, dict):
        return {
            "p_option_link_v1": list(raw.get("p_option_link_v1") or []),
            "p_option_link_v2": list(raw.get("p_option_link_v2") or []),
        }
    return {"p_option_link_v1": [], "p_option_link_v2": []}


def normalize_options_daily(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    daily = dict(raw)
    for key in ("p_option_link_v1", "p_option_link_v2"):
        if key not in daily or not isinstance(daily[key], dict):
            daily[key] = {k: [] for k in _SIGNAL_KEYS}
    return daily


def _price_present(series: dict) -> bool:
    closes = ((series.get("ohlc") or {}).get("close") or [])
    return any(value is not None for value in closes)


def _bars_from_series(series: dict) -> pd.DataFrame | None:
    if not _price_present(series):
        return None
    ohlc = series.get("ohlc") or {}
    closes = ohlc.get("close") or []
    return pd.DataFrame({
        "date": series.get("dates") or [],
        "underlying_open": ohlc.get("open") or closes,
        "underlying_high": ohlc.get("high") or closes,
        "underlying_low": ohlc.get("low") or closes,
        "underlying_close": closes,
    })


def _channel_books(series: dict) -> tuple[dict, dict]:
    """缓存里已有指数组通道时直接用；旧缓存按正股 OHLC 现算。没有价格时给空列表。"""
    donchian = series.get("donchian") if isinstance(series.get("donchian"), dict) else None
    turtle = series.get("turtle") if isinstance(series.get("turtle"), dict) else None
    if donchian and turtle:
        return donchian, turtle
    bars = _bars_from_series(series)
    if bars is None:
        return donchian or _empty_donchian(), turtle or _empty_turtle()
    if not donchian:
        donchian = compute_donchian(bars, load_donchian("index"))
    if not turtle:
        turtle = compute_turtle(bars, load_turtle("index"))
    return donchian, turtle


def _chart_for(donchian: dict, turtle: dict, profile: str) -> dict:
    name = profile.split("_", 1)[1]
    if profile.startswith("donchian_"):
        book = donchian.get(name) or {}
        return {"upper": book.get("upper") or [], "lower": book.get("lower") or []}
    if profile.startswith("turtle_"):
        book = turtle.get(name) or {}
        return {
            "entry_upper": book.get("entry_upper") or [],
            "entry_lower": book.get("entry_lower") or [],
            "exit_upper": book.get("exit_upper") or [],
            "exit_lower": book.get("exit_lower") or [],
            "stop": book.get("stop") or [],
        }
    return {}


def _options_strategy_windows(series: dict, range_code: str) -> dict[str, Any]:
    """v1/v2 按信号重放，唐奇安按 marker，海龟按成交。"""
    dates = series.get("dates") or []
    ohlc = series.get("ohlc") or {}
    closes = ohlc.get("close") or []
    windows = series.get("range_windows") or {}
    daily = normalize_options_daily(series.get("daily"))
    out: dict[str, Any] = {}
    for key in ("p_option_link_v1", "p_option_link_v2"):
        block = daily.get(key) or {}
        out[key] = build_signal_windows(
            dates,
            closes,
            block.get("signal") or [],
            block.get("patterns") or [],
            block.get("score") or [],
            block.get("reason_cn") or [],
            windows,
            range_code,
        )
    donchian, turtle = _channel_books(series)
    for name in ("mid", "long"):
        book = donchian.get(name) or {}
        out[f"donchian_{name}"] = build_marker_windows(
            dates, closes, book.get("markers") or [], windows, range_code
        )
        fills = (turtle.get(name) or {}).get("fills") or []
        turtle_book = turtle.get(name) or {}
        out[f"turtle_{name}"] = build_fill_windows(
            dates,
            ohlc.get("open") or closes,
            ohlc.get("high") or closes,
            ohlc.get("low") or closes,
            closes,
            fills,
            windows,
            range_code,
            carried_shares=float(turtle_book.get("carried_shares") or 0.0),
            carried_units=int(turtle_book.get("carried_units") or 0),
        )
    return out


def _options_prices_lock(request: Request) -> RefreshLock:
    return RefreshLock(_data_dir(request) / ".options_prices_refresh.lock")


def _run_options_prices_job(
    lock: RefreshLock,
    data_dir: Path,
    ticker: str | None,
    force: bool = False,
) -> None:
    try:
        run_options_prices_rebuild(data_dir, ticker=ticker, force=force)
    except Exception as exc:  # noqa: BLE001
        current = read_options_prices_refresh_status(data_dir)
        if current.get("state") == "running":
            write_options_prices_refresh_status(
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


def _summary_from_disk(data_dir: Path, payload: dict | None = None) -> dict:
    """子标签以磁盘上的标的为准；没有价格缓存的记入 missing。"""
    tickers = option_chip_tickers()
    cached = payload or {}
    out_dir = data_dir / "cache" / "options"
    missing = [ticker for ticker in tickers if _cache_file_missing(out_dir / f"{ticker}.json")]
    return {
        "generated_at_bj": cached.get("generated_at_bj") or "",
        "default": option_default_ticker(tickers),
        "tickers": tickers,
        "as_of": cached.get("as_of"),
        "missing": missing,
        "option_root": cached.get("option_root"),
    }


@router.get("/options", response_model=OptionsSummaryResponse)
def options_summary(request: Request) -> OptionsSummaryResponse:
    data_dir = _data_dir(request)
    path = data_dir / "cache" / "options" / "summary.json"
    cached = None
    if path.exists():
        try:
            cached = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            cached = None
    return OptionsSummaryResponse(**_summary_from_disk(data_dir, cached))


@router.get("/options/refresh/prices/status", response_model=RefreshStatusResponse)
def options_prices_refresh_status(request: Request) -> RefreshStatusResponse:
    data_dir = _data_dir(request)
    lock = _options_prices_lock(request)
    payload = reconcile_options_prices_refresh_status(data_dir, lock_held=lock.is_held())
    return RefreshStatusResponse(**payload)


@router.post("/options/refresh/prices/cancel", response_model=RefreshStatusResponse)
def options_prices_refresh_cancel(
    request: Request,
    _admin: dict = Depends(verify_admin),
) -> RefreshStatusResponse:
    data_dir = _data_dir(request)
    return RefreshStatusResponse(**request_options_prices_refresh_cancel(data_dir))


@router.get("/options/refresh/prices/last", response_model=RefreshLastResponse)
def options_prices_refresh_last(request: Request) -> RefreshLastResponse:
    return RefreshLastResponse(**read_options_prices_refresh_last(_data_dir(request)))


@router.post("/options/refresh/prices", response_model=RefreshStatusResponse, status_code=202)
def options_prices_refresh_start(
    request: Request,
    background_tasks: BackgroundTasks,
    body: OptionsRefreshRequest | None = None,
    _admin: dict = Depends(verify_admin),
) -> RefreshStatusResponse:
    tickers = option_price_universe_tickers()
    ticker = (body.ticker.upper().strip() if body and body.ticker else None)
    force = bool(body.force) if body else False
    if ticker and ticker not in tickers:
        raise HTTPException(status_code=400, detail="Unknown options ticker")

    data_dir = _data_dir(request)
    lock = _options_prices_lock(request)
    if not lock.acquire(timeout=0):
        current = read_options_prices_refresh_status(data_dir)
        raise HTTPException(status_code=409, detail=current)

    started = {
        **idle_options_prices_refresh_status(),
        "state": "running",
        "scope": "options_prices_ticker" if ticker else "options_prices",
        "page": "options_prices",
        "item_id": ticker or (tickers[0] if tickers else None),
        "market_id": ticker,
        "progress": {"done": 0, "total": 1 if ticker else len(tickers)},
        "started_at_bj": datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M:%S"),
    }
    write_options_prices_refresh_status(data_dir, started)
    background_tasks.add_task(_run_options_prices_job, lock, data_dir, ticker, force)
    return RefreshStatusResponse(**started)


_OPTION_PROFILES = (
    "p_option_link_v1",
    "p_option_link_v2",
    *OAS_PROFILES,
    "donchian_mid",
    "donchian_long",
    "turtle_mid",
    "turtle_long",
)
_CHANNEL_PROFILES = _OPTION_PROFILES[4:]


@router.get("/options/oas-snaps", response_model=OptionsOasSnapsResponse)
def options_oas_snaps(
    tickers: str | None = Query(
        default=None,
        description="Comma-separated tickers; omit to use option chip watchlist",
    ),
) -> OptionsOasSnapsResponse:
    """Lightweight card snaps for options overview / home (not full OAS history)."""
    if tickers and tickers.strip():
        symbols = [part.strip().upper() for part in tickers.split(",") if part.strip()]
    else:
        symbols = [str(t).upper() for t in option_chip_tickers()]
    # Preserve order while dropping blanks / dupes.
    seen: set[str] = set()
    ordered: list[str] = []
    for symbol in symbols:
        if not symbol or symbol in seen:
            continue
        seen.add(symbol)
        ordered.append(symbol)
    snaps = read_oas_daily_snaps(ordered, option_root=default_option_root())
    return OptionsOasSnapsResponse(snaps=[OptionsOasSnap(**row) for row in snaps])


@router.get("/options/strategy-returns", response_model=StrategyReturnTableResponse)
def options_strategy_returns(
    request: Request,
    profile: str = Query(),
    range: str = Query(default="6M", alias="range"),
) -> StrategyReturnTableResponse:
    """期权芯片上每个标的在选定策略和区间上的指标。"""
    if profile not in _OPTION_PROFILES:
        raise HTTPException(status_code=400, detail="Invalid profile")
    if range not in chart_range_codes(load_settings()):
        raise HTTPException(status_code=400, detail="Invalid range")
    rows: list[StrategyReturnRow] = []
    data_dir = _data_dir(request)
    for ticker in option_chip_tickers():
        metrics = None
        path = data_dir / "cache" / "options" / f"{ticker}.json"
        if path.is_file():
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                payload = None
            series_by_range = (payload or {}).get("series_by_range") or {}
            series = series_by_range.get("ALL") or series_by_range.get(range)
            if isinstance(series, dict):
                if profile in _CHANNEL_PROFILES and not _price_present(series):
                    metrics = None
                else:
                    packed = _options_strategy_windows(series, range)
                    if profile in OAS_PROFILES:
                        packed.update(build_oas_overlay(ticker, series, range_code=range)["windows"])
                    metrics = window_metrics(packed.get(profile) or {}, range)
        rows.append(StrategyReturnRow(id=ticker, metrics=metrics))
    return StrategyReturnTableResponse(
        board="options",
        strategy=profile,
        range=range,
        rows=rows,
    )


@router.get("/options/{ticker}/oas-history")
def options_oas_history(ticker: str) -> dict[str, Any]:
    """OAS Daily history for Options History chart/table (independent parquet lane)."""
    symbol = ticker.upper().strip()
    payload = read_oas_daily_history(symbol, option_root=default_option_root())
    if payload is None:
        return empty_oas_history(symbol)
    return payload


@router.get("/options/{ticker}", response_model=OptionsSeriesResponse)
def options_series(
    ticker: str,
    request: Request,
    range: str = Query(default="6M", alias="range"),
    profile: str = Query(default=""),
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
    donchian, turtle = _channel_books(series)
    chart = _chart_for(donchian, turtle, profile) if profile in _CHANNEL_PROFILES else {}
    oas = build_oas_overlay(symbol, series, range_code=range)
    markers = normalize_options_markers(series.get("markers"))
    markers.update(oas["markers"])
    daily = normalize_options_daily(series.get("daily"))
    daily["oas_gates"] = oas["gates"]
    windows = _options_strategy_windows(series, range)
    windows.update(oas["windows"])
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
        markers=markers,
        daily=daily,
        option_missing=list(series.get("option_missing") or []),
        source=payload.get("source") or "",
        as_of=payload.get("as_of"),
        missing=bool(payload.get("missing")),
        range_windows=series.get("range_windows") or {},
        strategy_windows=windows,
        donchian=donchian,
        turtle=turtle,
        strategy_chart=chart,
    )
