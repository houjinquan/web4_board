"""亚盘窗口内增量刷新（手跑 CLI；日内自动调度已废弃）。"""

from __future__ import annotations

import logging

from jobs.backfill_all import _run_group
from jobs.schedule import in_asia_window

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")


def main() -> None:
    """不在亚盘时段则直接退出。"""
    if not in_asia_window():
        return
    raise SystemExit(_run_group("asia", mode="intraday"))


if __name__ == "__main__":
    main()
