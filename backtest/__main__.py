# -*- coding: utf-8 -*-
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backtest.config import BacktestConfig
from backtest.export_excel import write_excel
from backtest.runner import run_all_markets
from config import PROJECT_ROOT, load_settings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Strategy1 backtest: short/long/ls/ls_rev_all × close/tr × markets"
    )
    parser.add_argument(
        "--market",
        default="all",
        help="market id or 'all'",
    )
    parser.add_argument(
        "--start",
        type=date.fromisoformat,
        default=None,
        metavar="YYYY-MM-DD",
        help="hard-truncate bars to date >= START (omit = full history)",
    )
    parser.add_argument(
        "--fee-bps",
        type=float,
        default=5.0,
        help="one-way fee in basis points (reverse = 2x)",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="output directory (default: data/backtest)",
    )
    args = parser.parse_args(argv)

    out_dir = args.out_dir or (PROJECT_ROOT / "data" / "backtest")
    out_dir.mkdir(parents=True, exist_ok=True)
    cfg = BacktestConfig(fee_bps=args.fee_bps)
    settings = load_settings()
    market_ids = None if args.market == "all" else [args.market]

    payload = run_all_markets(
        settings=settings,
        cfg=cfg,
        market_ids=market_ids,
        start=args.start,
    )
    json_path = out_dir / "summary.json"
    json_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, default=str) + "\n",
        encoding="utf-8",
    )
    xlsx_path = write_excel(payload, out_dir / "comparison.xlsx")
    n = len(payload.get("rows") or [])
    print(f"wrote {n} rows → {json_path}")
    print(f"wrote {xlsx_path}")
    if payload.get("skipped"):
        print(f"skipped: {payload['skipped']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
