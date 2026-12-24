# -*- coding: utf-8 -*-
"""BRK-B price history. Split-adjusted, not a sentiment market."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from config import Settings
from ingest.sidecar_ohlc import (
    fetch_yahoo_sidecar,
    read_sidecar_ohlc,
    refresh_sidecar_ohlc,
)

BRK_SYMBOL = "BRK-B"
BRK_HISTORY_START = "1996-05-09"


def brk_parquet_path(data_dir: Path) -> Path:
    return Path(data_dir) / "parquet" / "brk_b.parquet"


def read_brk(data_dir: Path) -> pd.DataFrame:
    return read_sidecar_ohlc(brk_parquet_path(data_dir))


def _fetch(start: str) -> pd.DataFrame:
    return fetch_yahoo_sidecar(BRK_SYMBOL, start)


def refresh_brk_price(
    data_dir: Path,
    settings: Settings | None = None,
    *,
    force_full: bool = False,
) -> None:
    """Pull split-adjusted BRK-B and merge it into data/parquet/brk_b.parquet."""
    refresh_sidecar_ohlc(
        BRK_SYMBOL,
        brk_parquet_path(data_dir),
        BRK_HISTORY_START,
        settings,
        force_full=force_full,
        fetcher=_fetch,
    )
