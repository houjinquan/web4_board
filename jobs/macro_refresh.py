"""本机宏观刷新入口：python -m jobs.macro_refresh [--force-full] [--daily|--all]

默认只刷非日度（通胀/就业/增长等）；日度利率随波动率刷新。
"""

from __future__ import annotations

import argparse
import logging
import sys

from config import PROJECT_ROOT
from ingest.cn_macro import refresh_cn_macro
from ingest.macro_orchestrator import (
    MACRO_DAILY_FREQUENCIES,
    MACRO_NON_DAILY_FREQUENCIES,
    refresh_all_macro,
)

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Refresh macro raw series + rebuild cache")
    p.add_argument(
        "--force-full",
        action="store_true",
        help="Pull full history from 1939-01-01 and keep empty→fallback semantics",
    )
    scope = p.add_mutually_exclusive_group()
    scope.add_argument(
        "--daily",
        action="store_true",
        help="Only daily series (rates / liquidity)",
    )
    scope.add_argument(
        "--all",
        action="store_true",
        help="All frequencies (daily + non-daily)",
    )
    return p.parse_args(argv)


def frequencies_for_args(args: argparse.Namespace) -> frozenset[str] | None:
    if args.all:
        return None
    if args.daily:
        return MACRO_DAILY_FREQUENCIES
    return MACRO_NON_DAILY_FREQUENCIES


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    data_dir = PROJECT_ROOT / "data"
    frequencies = frequencies_for_args(args)
    pull_cn = not args.daily
    try:
        refresh_all_macro(
            data_dir,
            force_full=bool(args.force_full),
            frequencies=frequencies,
            auto_sync=not pull_cn,
        )
        if pull_cn:
            refresh_cn_macro(data_dir)
    except Exception as exc:
        logger.error("macro refresh failed: %s", exc)
        return 1
    scope = "all" if frequencies is None else ("daily" if args.daily else "non-daily")
    logger.info(
        "macro refresh done (%s)%s",
        scope,
        " (force-full)" if args.force_full else "",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
