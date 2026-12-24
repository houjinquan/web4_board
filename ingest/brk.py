# -*- coding: utf-8 -*-
"""BRK-B price history. Split-adjusted, not a sentiment market."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pandas as pd
import yfinance as yf

from config import Settings, load_settings
from ingest.yahoo import _normalize_yahoo_ohlc

BRK_SYMBOL = "BRK-B"
BRK_HISTORY_START = "1996-05-09"


def brk_parquet_path(data_dir: Path) -> Path:
    return Path(data_dir) / "parquet" / "brk_b.parquet"


def read_brk(data_dir: Path) -> pd.DataFrame:
    path = brk_parquet_path(data_dir)
    if not path.exists():
        return pd.DataFrame(columns=["date", "open", "high", "low", "close"])
    frame = pd.read_parquet(path)
    frame["date"] = pd.to_datetime(frame["date"]).dt.normalize()
    return frame.sort_values("date").reset_index(drop=True)


def _fetch(start: str) -> pd.DataFrame:
    raw = yf.download(BRK_SYMBOL, start=start, progress=False, auto_adjust=True)
    frame = _normalize_yahoo_ohlc(raw, BRK_SYMBOL)
    if frame.empty:
        raise RuntimeError("BRK-B download empty")
    out = frame.reset_index()
    out["date"] = pd.to_datetime(out["date"]).dt.normalize()
    keep = [col for col in ("date", "open", "high", "low", "close") if col in out.columns]
    return out[keep].dropna(subset=["close"]).sort_values("date").reset_index(drop=True)


def refresh_brk_price(
    data_dir: Path,
    settings: Settings | None = None,
    *,
    force_full: bool = False,
) -> None:
    """Pull split-adjusted BRK-B and merge it into data/parquet/brk_b.parquet."""
    settings = settings or load_settings()
    existing = read_brk(data_dir)
    if existing.empty or force_full:
        start = BRK_HISTORY_START
    else:
        last = pd.Timestamp(existing["date"].iloc[-1]).date()
        start = (last - timedelta(days=int(settings.ingest_overlap_days))).isoformat()
    incoming = _fetch(start)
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
    path = brk_parquet_path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    merged.to_parquet(path, index=False)
