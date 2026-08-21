"""本机宏观刷新入口：python -m jobs.macro_refresh [--force-full]"""

from __future__ import annotations

import argparse
import logging
import sys

from config import PROJECT_ROOT
from ingest.macro_orchestrator import refresh_all_macro

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Refresh macro raw series + rebuild cache")
    p.add_argument(
        "--force-full",
        action="store_true",
        help="Pull full backfill_years window and keep empty→fallback semantics",
    )
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    data_dir = PROJECT_ROOT / "data"
    try:
        refresh_all_macro(data_dir, force_full=bool(args.force_full))
    except Exception as exc:
        logger.error("macro refresh failed: %s", exc)
        return 1
    logger.info("macro refresh done%s", " (force-full)" if args.force_full else "")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
