"""按市场全窗 backfill 修复标的 OHLC（默认不自动 sync）。"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from config import PROJECT_ROOT, get_market, load_markets, load_settings
from ingest.orchestrator import refresh_market
from metrics.build_cache import rebuild_summary, write_summary_cache
from scripts.sync_to_aliyun import maybe_auto_sync
from storage.file_lock import RefreshLock

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def _data_dir() -> Path:
    return PROJECT_ROOT / "data"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Repair underlying OHLC via full-window backfill (no auto-sync by default)"
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--all", action="store_true", help="repair all markets")
    group.add_argument("--market", help="single market id")
    parser.add_argument(
        "--sync",
        action="store_true",
        help="scp to Aliyun after repair (default: off)",
    )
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
            logger.info("repair %s -> %s", market.id, "ok" if ok else "fail")
            ok_all = ok_all and ok

        write_summary_cache(data_dir, rebuild_summary(data_dir, settings))
        if args.sync:
            maybe_auto_sync(data_dir)
        return 0 if ok_all else 1
    finally:
        lock.release()


if __name__ == "__main__":
    raise SystemExit(main())
