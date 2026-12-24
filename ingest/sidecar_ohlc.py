# -*- coding: utf-8 -*-
"""Shared Yahoo OHLC sidecar parquet reader, fetcher, and incremental refresher."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from pathlib import Path

import pandas as pd
import yfinance as yf

from config import Settings, load_settings
from ingest.yahoo import _normalize_yahoo_ohlc

SIDECAR_OHLC_COLUMNS = ("date", "open", "high", "low", "close")


def read_sidecar_ohlc(path: Path) -> pd.DataFrame:
    """Read a sidecar OHLC parquet file sorted by normalized date."""
    if not path.exists():
        return pd.DataFrame(columns=list(SIDECAR_OHLC_COLUMNS))
    frame = pd.read_parquet(path)
    frame["date"] = pd.to_datetime(frame["date"]).dt.normalize()
    return frame.sort_values("date").reset_index(drop=True)


def fetch_yahoo_sidecar(symbol: str, start: str) -> pd.DataFrame:
    """Download split/dividend-adjusted daily OHLC for ``symbol`` from Yahoo Finance."""
    raw = yf.download(symbol, start=start, progress=False, auto_adjust=True)
    frame = _normalize_yahoo_ohlc(raw, symbol)
    if frame.empty:
        raise RuntimeError(f"{symbol} download empty")
    out = frame.reset_index()
    out["date"] = pd.to_datetime(out["date"]).dt.normalize()
    keep = [col for col in SIDECAR_OHLC_COLUMNS if col in out.columns]
    return out[keep].dropna(subset=["close"]).sort_values("date").reset_index(drop=True)


def refresh_sidecar_ohlc(
    symbol: str,
    path: Path,
    history_start: str,
    settings: Settings | None = None,
    *,
    force_full: bool = False,
    fetcher: Callable[[str], pd.DataFrame] | None = None,
) -> None:
    """Incrementally fetch and merge a Yahoo OHLC sidecar parquet file."""
    settings = settings or load_settings()
    existing = read_sidecar_ohlc(path)
    if existing.empty or force_full:
        start = history_start
    else:
        last = pd.Timestamp(existing["date"].iloc[-1]).date()
        start = (last - timedelta(days=int(settings.ingest_overlap_days))).isoformat()
    incoming = fetcher(start) if fetcher is not None else fetch_yahoo_sidecar(symbol, start)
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
    path.parent.mkdir(parents=True, exist_ok=True)
    merged.to_parquet(path, index=False)
