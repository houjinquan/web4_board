from __future__ import annotations

import logging
import sys

from jobs.backfill_all import _run_group
from jobs.schedule import in_asia_window

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")


def main() -> None:
    if not in_asia_window():
        return
    raise SystemExit(_run_group("asia", mode="intraday"))


if __name__ == "__main__":
    main()
