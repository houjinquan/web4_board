"""Rebuild options board cache from web4_option + Yahoo OHLC.

Daily data updates: `web4_option` `ingest update` already calls this after success.
Use this CLI when strategy / feature logic changed and you need a full or
selective cache rebuild without re-ingesting OptionCharts exports.

Usage:
  python -m jobs.options_cache_rebuild
  python -m jobs.options_cache_rebuild --ticker QQQ
  WEB4_OPTION_ROOT=/path/to/web4_option python -m jobs.options_cache_rebuild
"""

from __future__ import annotations

import argparse
from pathlib import Path

from config import PROJECT_ROOT, load_settings
from metrics.options_cache import (
    OPTION_TICKERS,
    default_option_root,
    write_options_cache,
)


def main(argv: list[str] | None = None) -> int:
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
    args = parser.parse_args(argv)

    settings = load_settings()
    data_dir = (args.data_dir or (PROJECT_ROOT / "data")).resolve()
    option_root = (args.option_root or default_option_root()).resolve()
    tickers = [t.upper() for t in args.tickers] if args.tickers else list(OPTION_TICKERS)

    print(f"option_root={option_root}", flush=True)
    print(f"data_dir={data_dir}", flush=True)
    print(f"tickers={','.join(tickers)}", flush=True)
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
