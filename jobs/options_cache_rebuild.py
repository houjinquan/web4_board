"""Rebuild options board cache from web4_option parquet; reads price from parquet.

Default: full signal rebuild (--mode full).  Does NOT fetch from Yahoo.

Usage:
  python -m jobs.options_cache_rebuild
  python -m jobs.options_cache_rebuild --ticker QQQ
  python -m jobs.options_cache_rebuild --mode incremental --new-date 2026-01-05
  WEB4_OPTION_ROOT=/path/to/web4_option python -m jobs.options_cache_rebuild
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from config import PROJECT_ROOT, load_settings
from ingest.yahoo import fetch_yahoo_ohlc  # imported here so tests can patch this name; never called
from metrics.options_cache import (
    default_option_root,
    option_chip_tickers,
    write_options_cache,
)
from metrics.options_signals import apply_signal_update


def main(argv: list[str] | None = None) -> int:
    """重建期权信号列，再写 JSON 缓存。不从 Yahoo 拉行情。

    ``full`` 忽略 ``--new-date``，重写信号宇宙里的全部日期；
    ``incremental`` 只写 ``--new-date``。信号列缺失或全空时，增量也会写成全量。
    全部标的都 missing 时返回 1。
    """
    parser = argparse.ArgumentParser(description="Rebuild web4_board options tab cache")
    parser.add_argument(
        "--ticker",
        action="append",
        dest="tickers",
        help="Limit to ticker(s); repeatable. Default: all watchlist tickers.",
    )
    parser.add_argument(
        "--option-root",
        type=Path,
        default=None,
        help="web4_option project root (default: WEB4_OPTION_ROOT or ../web4_option)",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="Board data dir (default: <project>/data)",
    )
    parser.add_argument(
        "--mode",
        choices=["full", "incremental"],
        default="full",
        help="Signal rebuild mode: 'full' overwrites all dates (default); "
             "'incremental' writes only the dates given via --new-date.",
    )
    parser.add_argument(
        "--new-date",
        action="append",
        dest="new_date",
        metavar="YYYY-MM-DD",
        help="Date to write in incremental mode; repeatable.",
    )
    args = parser.parse_args(argv)

    settings = load_settings()
    data_dir = (args.data_dir or (PROJECT_ROOT / "data")).resolve()
    option_root = (args.option_root or default_option_root()).resolve()
    tickers = (
        [t.upper() for t in args.tickers]
        if args.tickers
        else option_chip_tickers(option_root)
    )

    # Determine new_dates from mode
    if args.mode == "full":
        new_dates_arg: list[pd.Timestamp] | None = None
    else:
        new_dates_arg = [pd.Timestamp(d) for d in (args.new_date or [])]

    print(f"option_root={option_root}", flush=True)
    print(f"data_dir={data_dir}", flush=True)
    print(f"tickers={','.join(tickers)}", flush=True)
    print(f"mode={args.mode}", flush=True)

    # Step 1 – write signals for each ticker
    for ticker in tickers:
        apply_signal_update(
            ticker,
            new_dates=new_dates_arg,
            option_root=option_root,
            settings=settings,
        )

    # Step 2 – build the JSON cache from the (now-updated) parquet store
    summary = write_options_cache(
        data_dir,
        tickers=tickers,
        option_root=option_root,
        settings=settings,
    )
    missing = summary.get("missing") or []
    print(
        f"done as_of={summary.get('as_of')} "
        f"generated_at_bj={summary.get('generated_at_bj')} "
        f"missing={missing or '[]'}",
        flush=True,
    )
    return 1 if missing and len(missing) == len(tickers) else 0


if __name__ == "__main__":
    raise SystemExit(main())
