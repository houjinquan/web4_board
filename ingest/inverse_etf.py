# -*- coding: utf-8 -*-
"""Hidden inverse ETF price history (YANG / SPXU / SQQQ). Split/dividend-adjusted."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Sequence

import pandas as pd
import yfinance as yf

from config import Settings, load_settings
from ingest.yahoo import _normalize_yahoo_ohlc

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
    path = inverse_etf_parquet_path(symbol, data_dir)
    if not path.exists():
        return pd.DataFrame(columns=["date", "open", "high", "low", "close"])
    frame = pd.read_parquet(path)
    frame["date"] = pd.to_datetime(frame["date"]).dt.normalize()
    return frame.sort_values("date").reset_index(drop=True)


def _fetch(symbol: str, start: str) -> pd.DataFrame:
    raw = yf.download(symbol, start=start, progress=False, auto_adjust=True)
    frame = _normalize_yahoo_ohlc(raw, symbol)
    if frame.empty:
        raise RuntimeError(f"{symbol} download empty")
    out = frame.reset_index()
    out["date"] = pd.to_datetime(out["date"]).dt.normalize()
    keep = [col for col in ("date", "open", "high", "low", "close") if col in out.columns]
    return out[keep].dropna(subset=["close"]).sort_values("date").reset_index(drop=True)


def refresh_inverse_etf_price(
    symbol: str,
    data_dir: Path,
    settings: Settings | None = None,
    *,
    force_full: bool = False,
) -> None:
    """Pull split/dividend-adjusted inverse ETF OHLC and merge into parquet."""
    settings = settings or load_settings()
    existing = read_inverse_etf(symbol, data_dir)
    if existing.empty or force_full:
        start = INVERSE_ETF_HISTORY_START
    else:
        last = pd.Timestamp(existing["date"].iloc[-1]).date()
        start = (last - timedelta(days=int(settings.ingest_overlap_days))).isoformat()
    incoming = _fetch(symbol, start)
    if existing.empty or force_full:
        merged = incoming
    else:
        merged = pd.concat([existing, incoming], ignore_index=True)
        merged["date"] = pd.to_datetime(merged["date"]).dt.normalize()
        merged = (
            merged.sort_values("date")
            .drop_duplicates("date", keep="last")
            .reset_index(drop=True)
        )
    path = inverse_etf_parquet_path(symbol, data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    merged.to_parquet(path, index=False)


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
