"""美盘窗口内刷新（由任务计划每 30 分钟调用）。"""

from __future__ import annotations

import logging
import sys

from jobs.backfill_all import _run_group
from jobs.schedule import in_us_window

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")


def main() -> None:
    """不在美盘时段则直接退出。"""
    if not in_us_window():
        return
    raise SystemExit(_run_group("us", mode="intraday"))


if __name__ == "__main__":
    main()
