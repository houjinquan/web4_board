"""把 parquet 日线导出为 Excel。"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from config import PROJECT_ROOT, load_markets
from storage.parquet_store import read_bars


def export_market(market_id: str, data_dir: Path, out_dir: Path) -> Path:
    """导出单个市场到 data/export/{id}.xlsx。"""
    df = read_bars(market_id, data_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{market_id}.xlsx"
    df.to_excel(out_path, index=False)
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Export parquet to Excel")
    parser.add_argument("--market", default="all", help="market id or all")
    args = parser.parse_args()
    data_dir = PROJECT_ROOT / "data"
    out_dir = data_dir / "export"
    if args.market == "all":
        for m in load_markets():
            path = export_market(m.id, data_dir, out_dir)
            print(path)
    else:
        print(export_market(args.market, data_dir, out_dir))


if __name__ == "__main__":
    main()
