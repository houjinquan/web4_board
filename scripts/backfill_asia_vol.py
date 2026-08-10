"""Backfill only Asia vol pairs that previously failed."""
from __future__ import annotations

import logging

from config import PROJECT_ROOT, get_market, load_settings
from ingest.orchestrator import refresh_market
from metrics.build_cache import rebuild_summary, write_summary_cache

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)

TARGETS = ["jp_n225_jniv", "hk_hsi_vhsi", "hk_hscei_vhscei"]


def main() -> None:
    settings = load_settings()
    data_dir = PROJECT_ROOT / "data"
    for mid in TARGETS:
        market = get_market(mid)
        ok = refresh_market(market, data_dir, settings, mode="backfill")
        logger.info("backfill %s -> %s", mid, "ok" if ok else "fail")
    write_summary_cache(data_dir, rebuild_summary(data_dir, settings))
    logger.info("summary refreshed")


if __name__ == "__main__":
    main()
