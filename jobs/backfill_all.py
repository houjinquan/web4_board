"""全市场回填，以及按 asia/us 分组的盘中刷新。"""

from __future__ import annotations

import logging
from pathlib import Path

from config import PROJECT_ROOT, load_markets, load_settings
from ingest.ifund import CN_MARKET_IDS
from ingest.orchestrator import maybe_refresh_margin_for_group, refresh_market, refresh_margin_overlay
from metrics.build_cache import rebuild_summary, write_summary_cache
from scripts.sync_to_aliyun import maybe_auto_sync
from storage.file_lock import RefreshLock
from storage.ohlc_audit import audit_all, warn_if_unhealthy

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def _data_dir() -> Path:
    return PROJECT_ROOT / "data"


def _log_ohlc_warnings(data_dir: Path) -> None:
    for msg in warn_if_unhealthy(audit_all(data_dir)):
        logger.warning(msg)


def _run_group(job_group: str, mode: str = "intraday") -> int:
    """刷新某一 job_group 的市场；抢不到锁则跳过。"""
    settings = load_settings()
    lock_path = PROJECT_ROOT / settings.refresh_lock_path
    lock = RefreshLock(lock_path)
    if not lock.acquire(timeout=0):
        logger.info("Another refresh is running; skip.")
        return 0
    try:
        data_dir = _data_dir()
        # 亚盘/美盘定时增量不拉 50ETF、300ETF，也不拉融资比。backfill 模式仍两者都拉。
        if mode != "intraday":
            maybe_refresh_margin_for_group(job_group, data_dir, settings, mode)
        markets = [m for m in load_markets() if m.job_group == job_group]
        if mode == "intraday":
            markets = [m for m in markets if m.id not in CN_MARKET_IDS]
        for market in markets:
            ok = refresh_market(market, data_dir, settings, mode=mode)
            logger.info("refresh %s -> %s", market.id, "ok" if ok else "stale/fail")
        summary = rebuild_summary(data_dir, settings)
        write_summary_cache(data_dir, summary)
        _log_ohlc_warnings(data_dir)
        maybe_auto_sync(data_dir)
        return 0
    finally:
        lock.release()


def main() -> None:
    """首次或补历史：backfill 全部市场 + 融资 overlay，成功后自动同步。"""
    settings = load_settings()
    lock = RefreshLock(PROJECT_ROOT / settings.refresh_lock_path)
    if not lock.acquire(timeout=0):
        logger.info("Another refresh is running; skip.")
        return
    try:
        data_dir = _data_dir()
        refresh_margin_overlay(data_dir, settings, mode="backfill")
        for market in load_markets():
            ok = refresh_market(market, data_dir, settings, mode="backfill")
            logger.info("backfill %s -> %s", market.id, "ok" if ok else "fail")
        write_summary_cache(data_dir, rebuild_summary(data_dir, settings))
        _log_ohlc_warnings(data_dir)
        maybe_auto_sync(data_dir)
    finally:
        lock.release()


if __name__ == "__main__":
    main()
