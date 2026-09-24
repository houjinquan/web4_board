"""不打外网，按已有 parquet 重建全部市场 cache + summary。

Usage:
  python -m jobs.markets_cache_rebuild
"""

from config import PROJECT_ROOT, load_markets
from metrics.build_cache import (
    rebuild_market_cache,
    rebuild_summary,
    write_market_cache,
    write_summary_cache,
)


def main() -> None:
    """遍历全部市场写 cache，再写 summary。"""
    data_dir = (PROJECT_ROOT / "data").resolve()
    markets = load_markets()
    print(f"data_dir={data_dir}", flush=True)
    print(f"markets={','.join(market.id for market in markets)}", flush=True)
    for market in markets:
        payload = rebuild_market_cache(market.id, data_dir)
        write_market_cache(data_dir, payload)
        print(
            f"{market.id} as_of={payload.get('as_of')} stale={payload.get('stale')}",
            flush=True,
        )
    summary = rebuild_summary(data_dir)
    write_summary_cache(data_dir, summary)
    cards = summary.get("markets") or []
    print(
        f"done generated_at_bj={summary.get('generated_at_bj')} markets={len(cards)}",
        flush=True,
    )


if __name__ == "__main__":
    main()
