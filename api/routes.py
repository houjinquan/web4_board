"""看板只读 API 与管理员刷新入口。"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request

from api.auth import ingest_enabled, verify_admin
from api.refresh_service import (
    BOARDS,
    idle_refresh_status,
    plan_vol_steps,
    read_refresh_last,
    read_refresh_status,
    reconcile_refresh_status,
    markets_for_daily_refresh,
    refresh_all_total,
    refresh_board_total,
    request_refresh_cancel,
    run_rebuild_all,
    run_rebuild_board,
    run_rebuild_market,
    run_refresh_all,
    run_refresh_board,
    run_refresh_market,
    skip_keys,
    write_refresh_status,
)
from api.refresh_stamps import read_stamps
from api.schemas import (
    MarketDetailResponse,
    RefreshLastResponse,
    RefreshRequest,
    RefreshStatusResponse,
    SeriesResponse,
    StrategyReturnRow,
    StrategyReturnTableResponse,
    SummaryResponse,
)
from api.search import search_board
from config import PROJECT_ROOT, load_markets, load_settings
from metrics.options_cache import option_chip_tickers
from metrics.mstr_pair import (
    joint_rebase_curves,
    markers_from_turtle_fills,
    metrics_from_rebased_curve,
    simulate_mstr_marker_window,
)
from metrics.series import IBIT_MSTR_MARKET_ID, chart_range_codes
from metrics.window_return import (
    build_fill_windows,
    build_marker_windows,
    build_stored_equity_windows,
    window_metrics,
)
from storage.file_lock import RefreshLock

router = APIRouter(prefix="/api", tags=["api"])


def _data_dir(request: Request | None = None, override: Path | None = None) -> Path:
    """解析数据根目录：测试覆盖 > app.state.data_dir > 项目 data/。"""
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
def health() -> dict:
    """存活探测，部署脚本用 HTTP 200 确认服务起来。"""
    return {"status": "ok"}


@router.get("/search")
def search(request: Request, q: str = Query(default="")) -> dict:
    """Global header search: markets, macro indicators/families, option tickers."""
    markets = [
        {"id": m.id, "display_name": m.display_name, "board": getattr(m, "board", None)}
        for m in load_markets()
    ]
    macro: list[dict] = []
    macro_path = _data_dir(request) / "cache" / "macro" / "summary.json"
    if macro_path.is_file():
        try:
            payload = json.loads(macro_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            payload = {}
        for group in payload.get("groups") or []:
            if not isinstance(group, dict):
                continue
            tab = str(group.get("id") or "rates")
            for ind in list(group.get("indicators") or []) + list(group.get("summary_rows") or []):
                if not isinstance(ind, dict) or not ind.get("id"):
                    continue
                series_id = ind.get("series_id") or ind["id"]
                macro.append(
                    {
                        "id": series_id,
                        "label": ind.get("title") or ind.get("name") or series_id,
                        "tab": tab,
                        "family": ind.get("family") or ind.get("family_id"),
                        "href": f"#/macro/i/{series_id}",
                    }
                )
            for fam in group.get("families") or []:
                if not isinstance(fam, dict) or not fam.get("id"):
                    continue
                primary = fam.get("primary_series_id") or fam["id"]
                macro.append(
                    {
                        "id": fam["id"],
                        "label": fam.get("title") or fam.get("name") or fam["id"],
                        "tab": tab,
                        "family": fam["id"],
                        "href": f"#/macro/{tab}",
                    }
                )
                # Also searchable via primary series id when family label is opaque.
                if primary and primary != fam["id"]:
                    macro.append(
                        {
                            "id": primary,
                            "label": fam.get("title") or fam.get("name") or primary,
                            "tab": tab,
                            "family": fam["id"],
                            "href": f"#/macro/i/{primary}",
                        }
                    )
    options = [{"id": sym, "label": sym} for sym in option_chip_tickers()]
    return search_board(q, markets=markets, macro=macro, options=options)


@router.get("/summary", response_model=SummaryResponse)
def summary(request: Request) -> SummaryResponse:
    """首页：全球 Regime 文案 + 各市场卡片。"""
    payload = _read_json(_data_dir(request) / "cache" / "summary.json")
    return SummaryResponse(**payload)


@router.get("/markets")
def markets() -> list[dict]:
    """市场元数据（id / 显示名 / 时区 / 亚美分组），不依赖 cache。"""
    return [
        {
            "id": m.id,
            "display_name": m.display_name,
            "timezone": m.timezone,
            "job_group": m.job_group,
            "board": m.board,
        }
        for m in load_markets()
    ]


_PV_BOOKS = {
    "p_v_link_os": "short",
    "p_v_link_ol": "long",
    "p_v_link_ls": "ls",
}
_B_V_LINK = "b_v_link"
_CHANNEL_OVERLAYS = ("donchian_mid", "donchian_long", "turtle_mid", "turtle_long")
_SENTIMENT_OVERLAYS = (*_PV_BOOKS, _B_V_LINK, *_CHANNEL_OVERLAYS)


def _ohlc_columns(series: dict) -> tuple[list, list, list, list]:
    ohlc = series.get("underlying_ohlc") or {}
    return (
        ohlc.get("open") or [],
        ohlc.get("high") or [],
        ohlc.get("low") or [],
        ohlc.get("close") or [],
    )


def _variant_name(overlay: str) -> str:
    return overlay.split("_", 1)[1]


def _strategy_windows_for_series(series: dict, range_code: str) -> dict:
    """情绪板七条策略的区间收益。唐奇安按 marker，海龟按成交。"""
    dates = series.get("dates") or []
    opens, highs, lows, closes = _ohlc_columns(series)
    bounds = series.get("range_windows") or {}
    windows: dict = {}
    blob = series.get("p_v_link") or {}
    narratives = (blob.get("daily") or {}).get("narrative") or []
    for overlay, book_key in _PV_BOOKS.items():
        book = blob.get(book_key) or {}
        windows[overlay] = build_marker_windows(
            dates,
            closes,
            book.get("markers") or [],
            bounds,
            range_code,
            narratives=narratives,
        )
    donchian = series.get("donchian") or {}
    for name in ("mid", "long"):
        book = donchian.get(name) or {}
        windows[f"donchian_{name}"] = build_marker_windows(
            dates, closes, book.get("markers") or [], bounds, range_code
        )
    turtle = series.get("turtle") or {}
    for name in ("mid", "long"):
        book = turtle.get(name) or {}
        windows[f"turtle_{name}"] = build_fill_windows(
            dates, opens, highs, lows, closes, book.get("fills") or [], bounds, range_code,
            carried_shares=float(book.get("carried_shares") or 0.0),
            carried_units=int(book.get("carried_units") or 0),
        )
    bv = series.get("b_v_link") or {}
    if bv.get("equity"):
        windows[_B_V_LINK] = build_stored_equity_windows(
            dates,
            bv.get("equity") or [],
            bv.get("sleeve") or [],
            closes,
            bv.get("trades") or [],
            bounds,
            range_code,
        )
    return windows


def _markers_for_mstr_overlay(series: dict, overlay: str) -> list[dict]:
    if overlay in _PV_BOOKS:
        book = (series.get("p_v_link") or {}).get(_PV_BOOKS[overlay]) or {}
        return list(book.get("markers") or [])
    if overlay.startswith("donchian_"):
        book = (series.get("donchian") or {}).get(_variant_name(overlay)) or {}
        return list(book.get("markers") or [])
    if overlay.startswith("turtle_"):
        book = (series.get("turtle") or {}).get(_variant_name(overlay)) or {}
        return markers_from_turtle_fills(book.get("fills") or [])
    return []


def _mstr_window_slice(
    dates: list,
    bounds: dict,
    range_code: str,
    key: str,
) -> slice:
    raw = bounds.get(key) if bounds else None
    if isinstance(raw, (list, tuple)) and len(raw) >= 2 and dates:
        start = max(0, int(raw[0]))
        end = max(start, min(len(dates) - 1, int(raw[1])))
        return slice(start, end + 1)
    return slice(0, len(dates))


def _mstr_strategy_windows_for_series(series: dict, strategy_windows: dict, range_code: str) -> dict:
    """Build paired IBIT/MSTR curves for us_ibit_bitvx; nests by range like strategy_windows."""
    if not series.get("mstr_available"):
        return {}
    dates = list(series.get("dates") or [])
    mstr_closes = list(series.get("mstr_close") or [])
    ibit_closes = list((series.get("underlying_ohlc") or {}).get("close") or [])
    bounds = series.get("range_windows") or {}
    out: dict = {}
    for overlay, by_range in strategy_windows.items():
        if overlay == _B_V_LINK or not isinstance(by_range, dict):
            continue
        markers = _markers_for_mstr_overlay(series, overlay)
        out[overlay] = {}
        for key, packed in by_range.items():
            sl = _mstr_window_slice(dates, bounds, range_code, key)
            window_dates = dates[sl]
            window_mstr = mstr_closes[sl]
            window_ibit = ibit_closes[sl]
            date_set = set(window_dates)
            window_markers = [m for m in markers if str(m.get("date")) in date_set]
            mstr_packed = simulate_mstr_marker_window(window_dates, window_mstr, window_markers)
            ibit_curve = list((packed or {}).get("curve") or [])
            mstr_curve = list(mstr_packed.get("curve") or [])
            ibit_rebased, mstr_rebased = joint_rebase_curves(
                ibit_curve, mstr_curve, window_ibit, window_mstr
            )
            out[overlay][key] = {
                "ibit_curve": ibit_rebased,
                "mstr_curve": mstr_rebased,
                "ibit_metrics": metrics_from_rebased_curve(ibit_rebased, window_dates),
                "mstr_metrics": metrics_from_rebased_curve(mstr_rebased, window_dates),
            }
    return out


def _strategy_chart(series: dict, overlay: str) -> dict:
    if overlay.startswith("donchian_"):
        book = (series.get("donchian") or {}).get(_variant_name(overlay)) or {}
        return {"upper": book.get("upper") or [], "lower": book.get("lower") or []}
    if overlay.startswith("turtle_"):
        book = (series.get("turtle") or {}).get(_variant_name(overlay)) or {}
        return {
            "entry_upper": book.get("entry_upper") or [],
            "entry_lower": book.get("entry_lower") or [],
            "exit_upper": book.get("exit_upper") or [],
            "exit_lower": book.get("exit_lower") or [],
            "stop": book.get("stop") or [],
        }
    return {}


def _channel_book(series: dict, overlay: str) -> dict:
    family = "donchian" if overlay.startswith("donchian_") else "turtle"
    return (series.get(family) or {}).get(_variant_name(overlay)) or {}


def _market_window_metrics(payload: dict, overlay: str, range_code: str) -> dict | None:
    """优先 ALL 序列，否则用该区间自己的切片。账本或序列缺失时返回 None。"""
    series_by_range = payload.get("series_by_range") or {}
    series = series_by_range.get("ALL") or series_by_range.get(range_code)
    if not isinstance(series, dict):
        return None
    dates = series.get("dates") or []
    bounds = series.get("range_windows") or {}
    if overlay in _PV_BOOKS:
        book = (series.get("p_v_link") or {}).get(_PV_BOOKS[overlay]) or {}
        if not book:
            return None
        packed = build_marker_windows(dates, (series.get("underlying_ohlc") or {}).get("close") or [], book.get("markers") or [], bounds, range_code)
    elif overlay == _B_V_LINK:
        book = series.get("b_v_link") or {}
        if not book.get("equity"):
            return None
        packed = build_stored_equity_windows(
            dates,
            book.get("equity") or [],
            book.get("sleeve") or [],
            (series.get("underlying_ohlc") or {}).get("close") or [],
            book.get("trades") or [],
            bounds,
            range_code,
        )
    else:
        book = _channel_book(series, overlay)
        if not book:
            return None
        if overlay.startswith("turtle_"):
            opens, highs, lows, closes = _ohlc_columns(series)
            packed = build_fill_windows(
                dates, opens, highs, lows, closes, book.get("fills") or [], bounds, range_code,
                carried_shares=float(book.get("carried_shares") or 0.0),
                carried_units=int(book.get("carried_units") or 0),
            )
        else:
            packed = build_marker_windows(dates, (series.get("underlying_ohlc") or {}).get("close") or [], book.get("markers") or [], bounds, range_code)
    return window_metrics(packed, range_code)


@router.get("/boards/{board}/strategy-returns", response_model=StrategyReturnTableResponse)
def board_strategy_returns(
    board: str,
    request: Request,
    overlay: str = Query(),
    range: str = Query(default="1Y", alias="range"),
) -> StrategyReturnTableResponse:
    """当前情绪板每个子标的在选定策略和区间上的指标。"""
    if board not in BOARDS:
        raise HTTPException(status_code=400, detail="Invalid board")
    if overlay not in _SENTIMENT_OVERLAYS:
        raise HTTPException(status_code=400, detail="Invalid overlay")
    if range not in chart_range_codes(load_settings()):
        raise HTTPException(status_code=400, detail="Invalid range")
    rows: list[StrategyReturnRow] = []
    data_dir = _data_dir(request)
    for market in load_markets():
        if market.board != board:
            continue
        metrics = None
        path = data_dir / "cache" / "markets" / f"{market.id}.json"
        if path.is_file():
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                payload = None
            if isinstance(payload, dict):
                metrics = _market_window_metrics(payload, overlay, range)
        rows.append(StrategyReturnRow(id=market.id, metrics=metrics))
    return StrategyReturnTableResponse(
        board=board,
        strategy=overlay,
        range=range,
        rows=rows,
    )


@router.get("/markets/{market_id}", response_model=MarketDetailResponse)
def market_detail(
    market_id: str,
    request: Request,
) -> MarketDetailResponse:
    """详情页仪表盘：最新 vol、分位、分窗口统计、背离，不含长序列。"""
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
        vol_percentile_5y=payload.get("vol_percentile_5y"),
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
) -> SeriesResponse:
    """主图/K 线序列，只读 cache。`overlays` 按 token 过滤背离点或 P_V_LINK 账本。"""
    settings = load_settings()
    if range not in chart_range_codes(settings):
        raise HTTPException(status_code=400, detail="Invalid range")
    path = _data_dir(request) / "cache" / "markets" / f"{market_id}.json"
    payload = _read_json(path)
    if payload.get("p_v_link_ledger") != "tr":
        raise HTTPException(
            status_code=409,
            detail="market cache missing p_v_link_ledger=tr; rebuild market cache",
        )
    series = payload.get("series_by_range", {}).get(range)
    if not series:
        raise HTTPException(status_code=404, detail="Series not found")
    tokens = [t for t in overlays.split(",") if t]
    markers = series.get("divergence_markers", [])
    if "divergence" not in tokens:
        markers = []
    pv_markers: list = []
    pv_holds: list = []
    pv_status: dict = {}
    pv_daily: dict = {}
    strategy_chart: dict = {}
    primary = next((tok for tok in tokens if tok in _SENTIMENT_OVERLAYS), "")
    if primary in _PV_BOOKS:
        blob = series.get("p_v_link") or {}
        book = blob.get(_PV_BOOKS[primary]) or {}
        pv_markers = book.get("markers") or []
        pv_holds = book.get("holds") or []
        pv_status = {
            "overlay": primary,
            "position": book.get("position") or "flat",
            "cell": book.get("cell") or "none",
            "warmup": bool(book.get("warmup")),
        }
        pv_daily = blob.get("daily") or {}
    elif primary == _B_V_LINK:
        blob = series.get("p_v_link") or {}
        book = series.get("b_v_link") or {}
        pv_markers = book.get("markers") or []
        pv_holds = book.get("holds") or []
        pv_status = {
            "overlay": primary,
            "position": book.get("position") or "flat",
            "cell": book.get("cell") or "none",
            "warmup": bool(book.get("warmup")),
        }
        pv_daily = blob.get("daily") or {}
    elif primary:
        book = _channel_book(series, primary)
        pv_markers = book.get("fills") if primary.startswith("turtle_") else book.get("markers") or []
        pv_markers = pv_markers or []
        pv_status = {"overlay": primary, "position": "flat", "cell": "none", "warmup": False}
        strategy_chart = _strategy_chart(series, primary)
    strategy_windows: dict = {}
    if primary:
        strategy_windows = _strategy_windows_for_series(series, range)
    mstr_available = bool(series.get("mstr_available")) if market_id == IBIT_MSTR_MARKET_ID else False
    mstr_close = list(series.get("mstr_close") or []) if market_id == IBIT_MSTR_MARKET_ID else []
    mstr_strategy_windows: dict = {}
    if market_id == IBIT_MSTR_MARKET_ID and primary and mstr_available:
        mstr_strategy_windows = _mstr_strategy_windows_for_series(series, strategy_windows, range)
    return SeriesResponse(
        range=range,
        dates=series["dates"],
        vol=series["vol"],
        underlying_volume=series.get("underlying_volume") or [],
        underlying_return_pct=series["underlying_return_pct"],
        realized_vol_pct=series.get("realized_vol_pct") or [],
        atr=series.get("atr") or [],
        divergence_markers=markers,
        source=payload.get("source", ""),
        as_of=payload.get("as_of"),
        underlying_ohlc=series.get("underlying_ohlc") or {},
        vol_ohlc=series.get("vol_ohlc") or {},
        underlying_ohlc_available=bool(series.get("underlying_ohlc_available")),
        vol_ohlc_available=bool(series.get("vol_ohlc_available")),
        margin_dates=series.get("margin_dates") or [],
        margin_values=series.get("margin_values") or [],
        margin_source=series.get("margin_source") or "",
        margin_excited_line=float(series.get("margin_excited_line") or 10.0),
        p_v_link_markers=pv_markers,
        p_v_link_holds=pv_holds,
        p_v_link_status=pv_status,
        p_v_link_daily=pv_daily,
        range_windows=series.get("range_windows") or {},
        strategy_windows=strategy_windows,
        strategy_chart=strategy_chart,
        mstr_close=mstr_close,
        mstr_available=mstr_available,
        mstr_strategy_windows=mstr_strategy_windows,
    )


def _refresh_lock(request: Request) -> RefreshLock:
    """与 data_dir 同机：`data/.refresh.lock`。测试用临时目录时互不干扰。"""
    return RefreshLock(_data_dir(request) / ".refresh.lock")


def _run_refresh_job(
    lock: RefreshLock,
    data_dir: Path,
    scope: str,
    market_id: str | None,
    board: str | None = None,
    force: bool = False,
) -> None:
    """后台任务：本机 ingest，阿里云只 rebuild。结束时必须释放锁。"""
    settings = load_settings()
    try:
        if not ingest_enabled():
            if scope == "all":
                run_rebuild_all(data_dir, settings, force=force)
            elif scope == "board":
                run_rebuild_board(board or "", data_dir, settings, force=force)
            else:
                run_rebuild_market(market_id or "", data_dir, settings)
        elif scope == "all":
            run_refresh_all(data_dir, settings, force=force)
        elif scope == "board":
            run_refresh_board(board or "", data_dir, settings, force=force)
        else:
            run_refresh_market(market_id or "", data_dir, settings)
    except Exception as exc:
        current = read_refresh_status(data_dir)
        if current.get("state") in {"cancelled"}:
            pass
        elif current.get("state") == "running":
            write_refresh_status(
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


@router.get("/refresh/status", response_model=RefreshStatusResponse)
def refresh_status(request: Request) -> RefreshStatusResponse:
    """前端轮询刷新进度（idle / running / done / done_with_errors / failed / cancelled）。无锁的 running 会收成 idle。"""
    data_dir = _data_dir(request)
    lock = _refresh_lock(request)
    payload = reconcile_refresh_status(data_dir, lock_held=lock.is_held())
    return RefreshStatusResponse(**payload)


@router.get("/refresh/last", response_model=RefreshLastResponse)
def refresh_last(request: Request) -> RefreshLastResponse:
    """最近一次波动率刷新结果（成功盖章 / 失败 / 跳过）。"""
    return RefreshLastResponse(**read_refresh_last(_data_dir(request)))


@router.post("/refresh/cancel", response_model=RefreshStatusResponse)
def refresh_cancel(
    request: Request,
    _admin: dict = Depends(verify_admin),
) -> RefreshStatusResponse:
    """请求中止波动率刷新；空闲时幂等成功。"""
    data_dir = _data_dir(request)
    payload = request_refresh_cancel(data_dir)
    return RefreshStatusResponse(**payload)


@router.post("/refresh", response_model=RefreshStatusResponse, status_code=202)
def refresh_start(
    body: RefreshRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    _admin: dict = Depends(verify_admin),
) -> RefreshStatusResponse:
    """管理员触发刷新。抢不到锁返回 409。"""
    if body.scope == "market":
        if not body.market_id:
            raise HTTPException(status_code=400, detail="market_id required")
        known = {m.id for m in load_markets()}
        if body.market_id not in known:
            raise HTTPException(status_code=400, detail="Unknown market_id")
    if body.scope == "board":
        if not body.board:
            raise HTTPException(status_code=400, detail="board required")
        if body.board not in BOARDS:
            raise HTTPException(status_code=400, detail="Unknown board")

    data_dir = _data_dir(request)
    lock = _refresh_lock(request)
    if not lock.acquire(timeout=0):
        current = read_refresh_status(data_dir)
        raise HTTPException(status_code=409, detail=current)

    markets = load_markets()
    first_market = markets[0].id if markets else None
    if body.scope == "all":
        scoped = markets_for_daily_refresh(markets)
        include_rates = True
        item_id = scoped[0].id if scoped else first_market
        page = scoped[0].board if scoped else "vol"
        total = refresh_all_total()
    elif body.scope == "board":
        scoped = markets_for_daily_refresh([m for m in markets if m.board == body.board])
        include_rates = body.board == "index"
        item_id = scoped[0].id if scoped else None
        page = body.board or "vol"
        total = refresh_board_total(body.board or "")
    else:
        scoped = [m for m in markets if m.id == body.market_id]
        include_rates = False
        item_id = body.market_id
        page = scoped[0].board if scoped else "vol"
        total = 1
    skipped: list[str] = []
    if body.scope != "market" and not body.force:
        skipped = skip_keys(
            plan_vol_steps(
                scoped,
                read_stamps(data_dir),
                force=False,
                include_rates=include_rates,
            )
        )
    started = {
        **idle_refresh_status(),
        "state": "running",
        "scope": body.scope,
        "market_id": body.market_id,
        "board": body.board,
        "page": page,
        "item_id": item_id,
        "skipped": skipped,
        "progress": {"done": 0, "total": total},
        "started_at_bj": datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M:%S"),
    }
    write_refresh_status(data_dir, started)
    background_tasks.add_task(
        _run_refresh_job,
        lock,
        data_dir,
        body.scope,
        body.market_id,
        body.board,
        body.force,
    )
    return RefreshStatusResponse(**started)
