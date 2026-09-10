"""按市场全窗 backfill 修复标的 OHLC（不自动 sync）。"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from config import PROJECT_ROOT, get_market, load_markets, load_settings
from ingest.orchestrator import refresh_market
from metrics.build_cache import rebuild_summary, write_summary_cache
from storage.file_lock import RefreshLock
from storage.parquet_store import drop_underlying_bad_rows

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def _data_dir() -> Path:
    return PROJECT_ROOT / "data"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Repair underlying OHLC via full-window backfill (no auto-sync)"
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--all", action="store_true", help="repair all markets")
    group.add_argument("--market", help="single market id")
    args = parser.parse_args(argv)

    settings = load_settings()
    lock = RefreshLock(PROJECT_ROOT / settings.refresh_lock_path)
    if not lock.acquire(timeout=0):
        logger.info("Another refresh is running; skip.")
        return 0

    try:
        data_dir = _data_dir()
        if args.all:
            markets = load_markets()
        else:
            try:
                markets = [get_market(args.market)]
            except KeyError:
                print(f"unknown market: {args.market}", file=sys.stderr)
                return 1

        ok_all = True
        for market in markets:
            ok = refresh_market(market, data_dir, settings, mode="backfill")
            dropped = drop_underlying_bad_rows(market.id, data_dir)
            if dropped:
                logger.info("dropped %s underlying-incomplete rows for %s", dropped, market.id)
                # 脏行删掉后重建该市场 cache
                from metrics.build_cache import rebuild_market_cache, write_market_cache

                cache = rebuild_market_cache(market.id, data_dir, settings)
                write_market_cache(data_dir, cache)
            logger.info("repair %s -> %s", market.id, "ok" if ok else "fail")
            ok_all = ok_all and ok

        write_summary_cache(data_dir, rebuild_summary(data_dir, settings))
        return 0 if ok_all else 1
    finally:
        lock.release()


if __name__ == "__main__":
    raise SystemExit(main())
