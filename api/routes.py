"""看板只读 API 与管理员刷新入口。"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request

from api.auth import verify_admin
from api.refresh_service import (
    BOARDS,
    NoLaggingMarkets,
    build_vol_refresh_plan,
    execute_vol_refresh_plan,
    idle_refresh_status,
    read_refresh_last,
    read_refresh_status,
    reconcile_refresh_status,
    request_refresh_cancel,
    write_refresh_status,
)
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
from metrics.series import chart_range_codes
from metrics.strategy_windows import (
    B_V_LINK,
    MARKET_STRATEGY_OVERLAYS,
    PV_BOOKS,
    market_window_metrics,
    pack_market_windows,
)
from storage.file_lock import RefreshLock

router = APIRouter(prefix="/api", tags=["api"])

_MACRO_TAB_ALIASES = {
    "rates": ["rates", "Rates & liquidity", "利率与流动性", "利率與流動性", "金利・流動性", "금리·유동성"],
    "inflation": ["inflation", "Inflation", "通胀", "通脹", "インフレ", "인플레이션"],
    "labor": [
        "就业",
        "就業",
        "雇用",
        "고용",
        "增长",
        "增長",
        "成長",
        "성장",
        "就业和增长",
        "就業和增長",
        "Labor & growth",
        "雇用と成長",
        "고용과 성장",
        "Labor",
    ],
    "supply": ["supply", "Equity supply", "股权供应", "股權供應", "株式供給", "주식 공급"],
    "capex": [
        "capex",
        "Capex",
        "Capital expenditure",
        "资本开支",
        "資本開支",
        "設備投資",
        "자본지출",
        "자본 지출",
    ],
    "cn": ["cn", "China", "中国宏观", "中國宏觀", "中国マクロ", "중국 매크로"],
}
_CN_FAMILY_ALIASES = {
    "margin": ["margin", "融资融券", "融資融券", "Margin trading", "信用取引", "신용거래"],
    "ipo": ["ipo", "IPO"],
    "holder": ["holder", "股东增减持", "股東增減持", "Shareholder changes", "株主の増減", "주주 지분 변동"],
}


def _macro_route_tab(tab: str) -> str:
    return "labor" if tab == "growth" else tab


def _exact_macro_tab(needle: str) -> str | None:
    if not needle:
        return None
    for tab, labels in _MACRO_TAB_ALIASES.items():
        if any(needle == str(label).casefold() for label in labels):
            return tab
    return None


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
            route_tab = _macro_route_tab(tab)
            for ind in list(group.get("indicators") or []) + list(group.get("summary_rows") or []):
                if not isinstance(ind, dict) or not ind.get("id"):
                    continue
                series_id = ind.get("series_id") or ind["id"]
                family = ind.get("family") or ind.get("family_id")
                href = (
                    f"#/macro/{route_tab}/{family}"
                    if family
                    else f"#/macro/i/{series_id}"
                )
                macro.append(
                    {
                        "id": series_id,
                        "label": ind.get("title") or ind.get("name") or series_id,
                        "tab": tab,
                        "family": family,
                        "href": href,
                    }
                )
            for fam in group.get("families") or []:
                if not isinstance(fam, dict) or not fam.get("id"):
                    continue
                primary = fam.get("primary_series_id") or fam["id"]
                fam_id = str(fam["id"])
                family_href = f"#/macro/{route_tab}/{fam_id}"
                label = fam.get("title") or fam.get("name") or fam_id
                if tab == "supply" and fam_id == "market":
                    label = "Market 全市场"
                macro.append(
                    {
                        "id": fam_id,
                        "label": label,
                        "tab": tab,
                        "family": fam_id,
                        "href": family_href,
                    }
                )
                # Also searchable via primary series id when family label is opaque.
                if primary and primary != fam_id:
                    macro.append(
                        {
                            "id": primary,
                            "label": fam.get("title") or fam.get("name") or primary,
                            "tab": tab,
                            "family": fam_id,
                            "href": family_href,
                        }
                    )
    for tab, labels in _MACRO_TAB_ALIASES.items():
        macro.append(
            {
                "id": tab,
                "label": " ".join(labels),
                "tab": tab,
                "href": f"#/macro/{tab}",
            }
        )
    for family, labels in _CN_FAMILY_ALIASES.items():
        macro.append(
            {
                "id": family,
                "label": " ".join(labels),
                "tab": "cn",
                "family": family,
                "href": f"#/macro/cn/{family}",
            }
        )
    options = [{"id": sym, "label": sym} for sym in option_chip_tickers()]
    result = search_board(q, markets=markets, macro=macro, options=options)
    needle = q.strip().casefold()
    tab = _exact_macro_tab(needle)
    if tab and needle not in {"labor", "growth"}:
        label = next((item["label"] for item in macro if item.get("href") == f"#/macro/{tab}"), tab)
        result["macro"] = [{"id": tab, "label": str(label), "href": f"#/macro/{tab}"}]
    return result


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


def _variant_name(overlay: str) -> str:
    return overlay.split("_", 1)[1]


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
    if overlay not in MARKET_STRATEGY_OVERLAYS:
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
                metrics = market_window_metrics(payload, overlay, range)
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
        vol_change_1d_pct=payload.get("vol_change_1d_pct"),
        vol_change_5d=payload.get("vol_change_5d"),
        vol_percentile=payload.get("vol_percentile"),
        vol_percentile_5y=payload.get("vol_percentile_5y"),
        percentile_window_years=payload.get("percentile_window_years"),
        term_ratio_last=payload.get("term_ratio_last"),
        term_ratio_change_1d_pct=payload.get("term_ratio_change_1d_pct"),
        term_ratio_percentile=payload.get("term_ratio_percentile"),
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
    primary = next((tok for tok in tokens if tok in MARKET_STRATEGY_OVERLAYS), "")
    if primary in PV_BOOKS:
        blob = series.get("p_v_link") or {}
        book = blob.get(PV_BOOKS[primary]) or {}
        pv_markers = book.get("markers") or []
        pv_holds = book.get("holds") or []
        pv_status = {
            "overlay": primary,
            "position": book.get("position") or "flat",
            "cell": book.get("cell") or "none",
            "warmup": bool(book.get("warmup")),
        }
        pv_daily = blob.get("daily") or {}
    elif primary == B_V_LINK:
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
        # Pack from ALL so P_V_LINK **Return window** slices carry pre-window positions.
        pack_series = payload.get("series_by_range", {}).get("ALL") or series
        strategy_windows = pack_market_windows(pack_series, range)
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
        base_vol_close=series.get("base_vol_close") or [],
        term_ratio=series.get("term_ratio") or [],
        term_ratio_change_pct=series.get("term_ratio_change_pct") or [],
        vol_l1_pct=series.get("vol_l1_pct") or [],
        vol_l3_pct=series.get("vol_l3_pct") or [],
        base_vol_l1_pct=series.get("base_vol_l1_pct") or [],
        base_vol_l3_pct=series.get("base_vol_l3_pct") or [],
        term_ratio_l1_pct=series.get("term_ratio_l1_pct") or [],
        term_ratio_l3_pct=series.get("term_ratio_l3_pct") or [],
        term_ratio_change_l1_pct=series.get("term_ratio_change_l1_pct") or [],
        term_ratio_change_l3_pct=series.get("term_ratio_change_l3_pct") or [],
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
    )


def _refresh_lock(request: Request) -> RefreshLock:
    """与 data_dir 同机：`data/.refresh.lock`。测试用临时目录时互不干扰。"""
    return RefreshLock(_data_dir(request) / ".refresh.lock")


def _run_refresh_job(
    lock: RefreshLock,
    data_dir: Path,
    scope: str,
    market_id: str | None,
    force: bool = False,
) -> None:
    """后台任务：按 VolRefreshPlan 执行（Ingest 或 Rebuild）。结束时必须释放锁。"""
    settings = load_settings()
    try:
        plan = build_vol_refresh_plan(
            data_dir,
            scope=scope,
            market_id=market_id,
            force=force,
        )
        execute_vol_refresh_plan(plan, data_dir, settings)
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
    data_dir = _data_dir(request)
    lock = _refresh_lock(request)
    if not lock.acquire(timeout=0):
        current = read_refresh_status(data_dir)
        raise HTTPException(status_code=409, detail=current)

    # 亚盘与单标的一样始终强制，忽略客户端 force=false。
    job_force = True if body.scope in {"market", "asia"} else bool(body.force)
    try:
        plan = build_vol_refresh_plan(
            data_dir,
            scope=body.scope,
            market_id=body.market_id,
            force=job_force,
        )
    except NoLaggingMarkets:
        lock.release()
        raise HTTPException(status_code=400, detail="no_lagging") from None
    except ValueError as exc:
        lock.release()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    started = {
        **idle_refresh_status(),
        "state": "running",
        "scope": body.scope,
        "market_id": body.market_id,
        "page": plan.page,
        "item_id": plan.item_id,
        "skipped": plan.skipped,
        "progress": {"done": 0, "total": plan.progress_total},
        "started_at_bj": datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M:%S"),
    }
    write_refresh_status(data_dir, started)
    background_tasks.add_task(
        _run_refresh_job,
        lock,
        data_dir,
        body.scope,
        body.market_id,
        job_force,
    )
    return RefreshStatusResponse(**started)
