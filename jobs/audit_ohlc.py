"""审计 7 对行情 parquet 的标的 OHLC 缺测。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from config import PROJECT_ROOT, load_markets
from storage.ohlc_audit import audit_all, audit_market


def _data_dir() -> Path:
    return PROJECT_ROOT / "data"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit underlying OHLC gaps")
    parser.add_argument("--market", help="single market id")
    args = parser.parse_args(argv)

    data_dir = _data_dir()
    try:
        if args.market:
            ids = {m.id for m in load_markets()}
            if args.market not in ids:
                print(f"unknown market: {args.market}", file=sys.stderr)
                return 1
            reports = [audit_market(args.market, data_dir)]
        else:
            reports = audit_all(data_dir)
    except Exception as exc:  # noqa: BLE001
        print(f"audit failed: {exc}", file=sys.stderr)
        return 1

    for r in reports:
        print(
            f"{r['market_id']}: rows={r['rows']} bad={r['bad_rows']} "
            f"({r['bad_pct']:.1%}) ohlc={r['ohlc_coverage']:.1%} "
            f"ohlc_1y={r['ohlc_coverage_1y']:.1%} vol={r['volume_coverage']:.1%} "
            f"bad_range={r['bad_first']}..{r['bad_last']}"
        )
        if r["bad_samples"]:
            print(f"  samples: {', '.join(r['bad_samples'])}")

    out = data_dir / "cache" / "ohlc_audit.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(reports, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
