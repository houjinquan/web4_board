# -*- coding: utf-8 -*-
"""MSTR price history. Split-adjusted, sidecar for us_ibit_bitvx only."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import yfinance as yf

from config import Settings, load_settings
from ingest.yahoo import _normalize_yahoo_ohlc

MSTR_SYMBOL = "MSTR"


def mstr_parquet_path(data_dir: Path) -> Path:
    return Path(data_dir) / "parquet" / "mstr.parquet"


def read_mstr(data_dir: Path) -> pd.DataFrame:
    path = mstr_parquet_path(data_dir)
    if not path.exists():
        return pd.DataFrame(columns=["date", "open", "high", "low", "close"])
    frame = pd.read_parquet(path)
    frame["date"] = pd.to_datetime(frame["date"]).dt.normalize()
    return frame.sort_values("date").reset_index(drop=True)


def _fetch(start: str) -> pd.DataFrame:
    raw = yf.download(MSTR_SYMBOL, start=start, progress=False, auto_adjust=True)
    frame = _normalize_yahoo_ohlc(raw, MSTR_SYMBOL)
    if frame.empty:
        raise RuntimeError("MSTR download empty")
    out = frame.reset_index()
    out["date"] = pd.to_datetime(out["date"]).dt.normalize()
    keep = [col for col in ("date", "open", "high", "low", "close") if col in out.columns]
    return out[keep].dropna(subset=["close"]).sort_values("date").reset_index(drop=True)


def refresh_mstr_price(data_dir: Path, settings: Settings | None = None) -> None:
    """Pull split-adjusted MSTR and merge it into data/parquet/mstr.parquet."""
    settings = settings or load_settings()
    existing = read_mstr(data_dir)
    today = date.today()
    if existing.empty:
        start = (today - timedelta(days=365 * int(settings.backfill_years))).isoformat()
    else:
        last = pd.Timestamp(existing["date"].iloc[-1]).date()
        start = (last - timedelta(days=int(settings.ingest_overlap_days))).isoformat()
    incoming = _fetch(start)
    if existing.empty:
        merged = incoming
    else:
        merged = pd.concat([existing, incoming], ignore_index=True)
        merged["date"] = pd.to_datetime(merged["date"]).dt.normalize()
        merged = (
            merged.sort_values("date")
            .drop_duplicates("date", keep="last")
            .reset_index(drop=True)
        )
    path = mstr_parquet_path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    merged.to_parquet(path, index=False)
