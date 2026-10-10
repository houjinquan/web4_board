"""刷新编排：拉数或仅重建 cache，并写入 refresh_status.json。"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from config import MarketConfig, Settings, load_markets, load_settings
from ingest.ifund import CN_MARKET_IDS
from ingest.macro_orchestrator import (
    MACRO_DAILY_FREQUENCIES,
    iter_raw_series,
    refresh_all_macro,
)
from ingest.orchestrator import refresh_market, refresh_margin_overlay
from metrics.build_cache import rebuild_market_cache, rebuild_summary, write_market_cache, write_summary_cache
from scripts.sync_to_aliyun import maybe_auto_sync
from storage.file_lock import write_json_atomic
from storage.ohlc_audit import audit_all, warn_if_unhealthy

logger = logging.getLogger(__name__)

BOARDS = ("index", "term", "us_equity", "asset", "bond")


def _now_bj() -> str:
    return datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M:%S")


def _status_path(data_dir: Path) -> Path:
    return data_dir / "cache" / "refresh_status.json"


def idle_refresh_status() -> dict:
    """空闲状态模板，刷新开始时在此基础上改 state。"""
    return {
        "state": "idle",
        "scope": None,
        "market_id": None,
        "board": None,
        "progress": {"done": 0, "total": 0},
        "started_at_bj": None,
        "finished_at_bj": None,
        "error": None,
        "failed_market": None,
        "page": None,
        "item_id": None,
    }


def read_refresh_status(data_dir: Path) -> dict:
    """读刷新进度；文件不存在视为 idle。"""
    path = _status_path(data_dir)
    if not path.exists():
        return idle_refresh_status()
    return json.loads(path.read_text(encoding="utf-8"))


def write_refresh_status(data_dir: Path, payload: dict) -> None:
    """原子写入进度，避免前端读到半截 JSON。"""
    write_json_atomic(_status_path(data_dir), payload)


def reconcile_refresh_status(data_dir: Path, *, lock_held: bool) -> dict:
    """running 但锁已释放：视为空闲并写回，避免前端无限转圈。"""
    payload = read_refresh_status(data_dir)
    if payload.get("state") == "running" and not lock_held:
        idle = idle_refresh_status()
        write_refresh_status(data_dir, idle)
        return idle
    return payload


def indicator_label_id(raw_id: str) -> str:
    """raw 序列对应的看板指标 id，用来显示中文名。没有指标时退回 raw id。"""
    from config import load_macro

    for ind in load_macro().indicators:
        if ind.raw == raw_id:
            return ind.id
    return raw_id


def _mark_current(
    data_dir: Path,
    *,
    page: str,
    item_id: str | None,
    done: int,
    total: int,
) -> None:
    current = read_refresh_status(data_dir)
    current["page"] = page
    current["item_id"] = item_id
    current["progress"] = {"done": done, "total": total}
    write_refresh_status(data_dir, current)


def refresh_all_total() -> int:
    """波动率全量刷新步数：全部市场 + 日度利率 raw 序列。"""
    return len(load_markets()) + len(iter_raw_series(frequencies=MACRO_DAILY_FREQUENCIES))


def _markets_for_board(board: str) -> list[MarketConfig]:
    if board not in BOARDS:
        raise ValueError(f"unknown board: {board}")
    return [m for m in load_markets() if m.board == board]


def _refresh_daily_rates(data_dir: Path, *, progress_offset: int, progress_total: int) -> None:
    """日度利率接在已完成的市场步数之后，本身不触发同步。"""

    def progress_cb(done: int, total: int) -> None:
        current = read_refresh_status(data_dir)
        current["progress"] = {"done": done, "total": total}
        write_refresh_status(data_dir, current)

    def on_rate_start(series, done: int, total: int) -> None:
        _mark_current(
            data_dir,
            page="rates",
            item_id=indicator_label_id(series.id),
            done=done,
            total=total,
        )

    refresh_all_macro(
        data_dir,
        frequencies=MACRO_DAILY_FREQUENCIES,
        auto_sync=False,
        progress_cb=progress_cb,
        on_item_start=on_rate_start,
        progress_offset=progress_offset,
        progress_total=progress_total,
    )


def refresh_board_total(board: str) -> int:
    """一块情绪板的刷新步数。指数板在市场之后再加日度利率。"""
    total = len(_markets_for_board(board))
    if board == "index":
        total += len(iter_raw_series(frequencies=MACRO_DAILY_FREQUENCIES))
    return total


def run_refresh_all(data_dir: Path, settings: Settings | None = None) -> None:
    """本机：先刷融资 overlay，再逐市场 ingest，再日度利率，最后写 summary 并 scp。"""
    settings = settings or load_settings()
    markets = load_markets()
    n_markets = len(markets)
    n_rates = len(iter_raw_series(frequencies=MACRO_DAILY_FREQUENCIES))
    total = n_markets + n_rates
    first_market = markets[0].id if markets else None
    write_refresh_status(
        data_dir,
        {
            **idle_refresh_status(),
            "state": "running",
            "scope": "all",
            "page": "vol",
            "item_id": first_market,
            "progress": {"done": 0, "total": total},
            "started_at_bj": _now_bj(),
        },
    )
    done = 0
    refresh_margin_overlay(data_dir, settings, mode="intraday")
    for market in markets:
        _mark_current(data_dir, page="vol", item_id=market.id, done=done, total=total)
        ok = refresh_market(market, data_dir, settings, mode="intraday")
        if not ok:
            write_refresh_status(
                data_dir,
                {
                    **read_refresh_status(data_dir),
                    "state": "failed",
                    "failed_market": market.id,
                    "error": f"refresh failed for {market.id}",
                    "finished_at_bj": _now_bj(),
                },
            )
            raise RuntimeError(f"refresh failed for {market.id}")
        done += 1
        current = read_refresh_status(data_dir)
        current["progress"] = {"done": done, "total": total}
        write_refresh_status(data_dir, current)

    _refresh_daily_rates(data_dir, progress_offset=n_markets, progress_total=total)
    write_summary_cache(data_dir, rebuild_summary(data_dir, settings))
    for msg in warn_if_unhealthy(audit_all(data_dir)):
        logger.warning(msg)
    maybe_auto_sync(data_dir)
    write_refresh_status(
        data_dir,
        {
            **read_refresh_status(data_dir),
            "state": "done",
            "progress": {"done": total, "total": total},
            "finished_at_bj": _now_bj(),
        },
    )


def run_refresh_board(board: str, data_dir: Path, settings: Settings | None = None) -> None:
    """本机：只刷该情绪板的市场。指数板随后刷日度利率，个股和资产板不刷。"""
    settings = settings or load_settings()
    markets = _markets_for_board(board)
    n_markets = len(markets)
    n_rates = (
        len(iter_raw_series(frequencies=MACRO_DAILY_FREQUENCIES)) if board == "index" else 0
    )
    total = n_markets + n_rates
    first_market = markets[0].id if markets else None
    write_refresh_status(
        data_dir,
        {
            **idle_refresh_status(),
            "state": "running",
            "scope": "board",
            "board": board,
            "page": "vol",
            "item_id": first_market,
            "progress": {"done": 0, "total": total},
            "started_at_bj": _now_bj(),
        },
    )
    done = 0
    if any(market.id in CN_MARKET_IDS for market in markets):
        refresh_margin_overlay(data_dir, settings, mode="intraday")
    for market in markets:
        _mark_current(data_dir, page="vol", item_id=market.id, done=done, total=total)
        ok = refresh_market(market, data_dir, settings, mode="intraday")
        if not ok:
            write_refresh_status(
                data_dir,
                {
                    **read_refresh_status(data_dir),
                    "state": "failed",
                    "failed_market": market.id,
                    "error": f"refresh failed for {market.id}",
                    "finished_at_bj": _now_bj(),
                },
            )
            raise RuntimeError(f"refresh failed for {market.id}")
        done += 1
        current = read_refresh_status(data_dir)
        current["progress"] = {"done": done, "total": total}
        write_refresh_status(data_dir, current)

    if board == "index":
        _refresh_daily_rates(data_dir, progress_offset=n_markets, progress_total=total)
    write_summary_cache(data_dir, rebuild_summary(data_dir, settings))
    for msg in warn_if_unhealthy(audit_all(data_dir)):
        logger.warning(msg)
    maybe_auto_sync(data_dir)
    write_refresh_status(
        data_dir,
        {
            **read_refresh_status(data_dir),
            "state": "done",
            "progress": {"done": total, "total": total},
            "finished_at_bj": _now_bj(),
        },
    )


def run_refresh_market(market_id: str, data_dir: Path, settings: Settings | None = None) -> None:
    """本机刷新单个市场；A 股市场会顺带刷融资比。"""
    settings = settings or load_settings()
    market = next((m for m in load_markets() if m.id == market_id), None)
    if market is None:
        raise ValueError(f"unknown market_id: {market_id}")
    write_refresh_status(
        data_dir,
        {
            **idle_refresh_status(),
            "state": "running",
            "scope": "market",
            "market_id": market_id,
            "page": "vol",
            "item_id": market_id,
            "progress": {"done": 0, "total": 1},
            "started_at_bj": _now_bj(),
        },
    )
    if market_id in CN_MARKET_IDS:
        refresh_margin_overlay(data_dir, settings, mode="intraday")
    ok = refresh_market(market, data_dir, settings, mode="intraday")
    if not ok:
        write_refresh_status(
            data_dir,
            {
                **read_refresh_status(data_dir),
                "state": "failed",
                "failed_market": market_id,
                "error": f"refresh failed for {market_id}",
                "finished_at_bj": _now_bj(),
            },
        )
        raise RuntimeError(f"refresh failed for {market_id}")
    write_refresh_status(
        data_dir,
        {
            **read_refresh_status(data_dir),
            "progress": {"done": 1, "total": 1},
        },
    )
    write_summary_cache(data_dir, rebuild_summary(data_dir, settings))
    maybe_auto_sync(data_dir)
    write_refresh_status(
        data_dir,
        {
            **read_refresh_status(data_dir),
            "state": "done",
            "finished_at_bj": _now_bj(),
        },
    )


def run_rebuild_all(data_dir: Path, settings: Settings | None = None) -> None:
    """阿里云路径：不打外网，按已有 parquet 重建全部 cache。"""
    settings = settings or load_settings()
    markets = load_markets()
    total = len(markets)
    write_refresh_status(
        data_dir,
        {
            **idle_refresh_status(),
            "state": "running",
            "scope": "all",
            "progress": {"done": 0, "total": total},
            "started_at_bj": _now_bj(),
        },
    )
    done = 0
    for market in markets:
        _mark_current(data_dir, page="vol", item_id=market.id, done=done, total=total)
        cache = rebuild_market_cache(market.id, data_dir, settings)
        write_market_cache(data_dir, cache)
        done += 1
        current = read_refresh_status(data_dir)
        current["progress"] = {"done": done, "total": total}
        write_refresh_status(data_dir, current)
    write_summary_cache(data_dir, rebuild_summary(data_dir, settings))
    write_refresh_status(
        data_dir,
        {
            **read_refresh_status(data_dir),
            "state": "done",
            "finished_at_bj": _now_bj(),
        },
    )


def run_rebuild_board(board: str, data_dir: Path, settings: Settings | None = None) -> None:
    """阿里云路径：不打外网，只按该情绪板已有 parquet 重建 cache。"""
    settings = settings or load_settings()
    markets = _markets_for_board(board)
    total = len(markets)
    first_market = markets[0].id if markets else None
    write_refresh_status(
        data_dir,
        {
            **idle_refresh_status(),
            "state": "running",
            "scope": "board",
            "board": board,
            "page": "vol",
            "item_id": first_market,
            "progress": {"done": 0, "total": total},
            "started_at_bj": _now_bj(),
        },
    )
    done = 0
    for market in markets:
        _mark_current(data_dir, page="vol", item_id=market.id, done=done, total=total)
        cache = rebuild_market_cache(market.id, data_dir, settings)
        write_market_cache(data_dir, cache)
        done += 1
        current = read_refresh_status(data_dir)
        current["progress"] = {"done": done, "total": total}
        write_refresh_status(data_dir, current)
    write_summary_cache(data_dir, rebuild_summary(data_dir, settings))
    write_refresh_status(
        data_dir,
        {
            **read_refresh_status(data_dir),
            "state": "done",
            "finished_at_bj": _now_bj(),
        },
    )


def run_rebuild_market(market_id: str, data_dir: Path, settings: Settings | None = None) -> None:
    """阿里云路径：只重建指定市场 cache，并刷新 summary。"""
    settings = settings or load_settings()
    market = next((m for m in load_markets() if m.id == market_id), None)
    if market is None:
        raise ValueError(f"unknown market_id: {market_id}")
    write_refresh_status(
        data_dir,
        {
            **idle_refresh_status(),
            "state": "running",
            "scope": "market",
            "market_id": market_id,
            "page": "vol",
            "item_id": market_id,
            "progress": {"done": 0, "total": 1},
            "started_at_bj": _now_bj(),
        },
    )
    cache = rebuild_market_cache(market.id, data_dir, settings)
    write_market_cache(data_dir, cache)
    write_refresh_status(
        data_dir,
        {
            **read_refresh_status(data_dir),
            "progress": {"done": 1, "total": 1},
        },
    )
    write_summary_cache(data_dir, rebuild_summary(data_dir, settings))
    write_refresh_status(
        data_dir,
        {
            **read_refresh_status(data_dir),
            "state": "done",
            "finished_at_bj": _now_bj(),
        },
    )
