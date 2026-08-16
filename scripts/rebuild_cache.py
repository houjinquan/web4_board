"""不打外网，按已有 parquet 重建全部 cache。"""

from config import PROJECT_ROOT, load_markets
from metrics.build_cache import (
    rebuild_market_cache,
    rebuild_summary,
    write_market_cache,
    write_summary_cache,
)


def main() -> None:
    """遍历全部市场写 cache，再写 summary。"""
    data_dir = PROJECT_ROOT / "data"
    for market in load_markets():
        write_market_cache(data_dir, rebuild_market_cache(market.id, data_dir))
    write_summary_cache(data_dir, rebuild_summary(data_dir))
    print("cache rebuilt")


if __name__ == "__main__":
    main()
