# -*- coding: utf-8 -*-
"""Hidden inverse ETF price history (YANG / SPXU / SQQQ). Split/dividend-adjusted."""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

import pandas as pd

from config import Settings
from ingest.sidecar_ohlc import (
    fetch_yahoo_sidecar,
    read_sidecar_ohlc,
    refresh_sidecar_ohlc,
)

# market_id -> (main_symbol, inverse_symbol)
INVERSE_LEG_PAIRS: dict[str, tuple[str, str]] = {
    "us_yinn_vhscei": ("YINN", "YANG"),
    "us_upro_vix": ("UPRO", "SPXU"),
    "us_tqqq_vix": ("TQQQ", "SQQQ"),
}
INVERSE_ETF_HISTORY_START = "2009-01-01"


def inverse_etf_symbol(market_id: str) -> str | None:
    pair = INVERSE_LEG_PAIRS.get(market_id)
    return pair[1] if pair else None


def main_etf_symbol(market_id: str) -> str | None:
    pair = INVERSE_LEG_PAIRS.get(market_id)
    return pair[0] if pair else None


def inverse_etf_parquet_path(symbol: str, data_dir: Path) -> Path:
    return Path(data_dir) / "parquet" / f"{symbol.lower()}.parquet"


def inverse_etf_relpath(market_id: str) -> str | None:
    symbol = inverse_etf_symbol(market_id)
    if not symbol:
        return None
    return f"parquet/{symbol.lower()}.parquet"


def read_inverse_etf(symbol: str, data_dir: Path) -> pd.DataFrame:
    return read_sidecar_ohlc(inverse_etf_parquet_path(symbol, data_dir))


def _fetch(symbol: str, start: str) -> pd.DataFrame:
    return fetch_yahoo_sidecar(symbol, start)


def refresh_inverse_etf_price(
    symbol: str,
    data_dir: Path,
    settings: Settings | None = None,
    *,
    force_full: bool = False,
) -> None:
    """Pull split/dividend-adjusted inverse ETF OHLC and merge into parquet."""
    refresh_sidecar_ohlc(
        symbol,
        inverse_etf_parquet_path(symbol, data_dir),
        INVERSE_ETF_HISTORY_START,
        settings,
        force_full=force_full,
        fetcher=lambda start: _fetch(symbol, start),
    )


def refresh_inverse_etfs_for_markets(
    market_ids: Sequence[str],
    data_dir: Path,
    settings: Settings | None = None,
    *,
    force_full: bool = False,
) -> list[str]:
    """Refresh all unique inverse ETFs needed by ``market_ids``. Returns refreshed symbols."""
    refreshed: list[str] = []
    seen: set[str] = set()
    for market_id in market_ids:
        symbol = inverse_etf_symbol(market_id)
        if not symbol or symbol in seen:
            continue
        seen.add(symbol)
        refresh_inverse_etf_price(symbol, data_dir, settings, force_full=force_full)
        refreshed.append(symbol)
    return refreshed
