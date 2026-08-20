"""本机宏观刷新入口：python -m jobs.macro_refresh"""

from __future__ import annotations

import logging
import sys

from config import PROJECT_ROOT
from ingest.macro_orchestrator import refresh_all_macro

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def main() -> int:
    data_dir = PROJECT_ROOT / "data"
    try:
        refresh_all_macro(data_dir)
    except Exception as exc:
        logger.error("macro refresh failed: %s", exc)
        return 1
    logger.info("macro refresh done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
