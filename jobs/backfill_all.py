from __future__ import annotations

import logging
from pathlib import Path

from config import PROJECT_ROOT, load_markets, load_settings
from ingest.orchestrator import refresh_market
from metrics.build_cache import rebuild_summary, write_summary_cache
from storage.file_lock import RefreshLock

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def _data_dir() -> Path:
    return PROJECT_ROOT / "data"


def _run_group(job_group: str, mode: str = "intraday") -> int:
    settings = load_settings()
    lock_path = PROJECT_ROOT / settings.refresh_lock_path
    lock = RefreshLock(lock_path)
    if not lock.acquire(timeout=0):
        logger.info("Another refresh is running; skip.")
        return 0
    try:
        data_dir = _data_dir()
        markets = [m for m in load_markets() if m.job_group == job_group]
        for market in markets:
            ok = refresh_market(market, data_dir, settings, mode=mode)
            logger.info("refresh %s -> %s", market.id, "ok" if ok else "stale/fail")
        summary = rebuild_summary(data_dir, settings)
        write_summary_cache(data_dir, summary)
        return 0
    finally:
        lock.release()


def main() -> None:
    settings = load_settings()
    lock = RefreshLock(PROJECT_ROOT / settings.refresh_lock_path)
    if not lock.acquire(timeout=0):
        logger.info("Another refresh is running; skip.")
        return
    try:
        data_dir = _data_dir()
        for market in load_markets():
            ok = refresh_market(market, data_dir, settings, mode="backfill")
            logger.info("backfill %s -> %s", market.id, "ok" if ok else "fail")
        write_summary_cache(data_dir, rebuild_summary(data_dir, settings))
    finally:
        lock.release()


if __name__ == "__main__":
    main()
