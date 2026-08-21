"""宏观 raw 序列 parquet：date + value + source。"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from config import Settings, load_settings

REQUIRED_COLUMNS = ("date", "value", "source")


def _parquet_path(data_dir: Path, series_id: str) -> Path:
    return data_dir / "parquet" / "macro" / "raw" / f"{series_id}.parquet"


def read_macro_series(series_id: str, data_dir: Path) -> pd.DataFrame:
    """读 data/parquet/macro/raw/{id}.parquet；不存在返回空表。"""
    path = _parquet_path(data_dir, series_id)
    if not path.exists():
        return pd.DataFrame(columns=list(REQUIRED_COLUMNS))
    df = pd.read_parquet(path)
    df["date"] = pd.to_datetime(df["date"]).dt.normalize()
    return df.sort_values("date").reset_index(drop=True)


def last_macro_date(series_id: str, data_dir: Path) -> pd.Timestamp | None:
    """parquet 最晚观测日；空表返回 None。"""
    df = read_macro_series(series_id, data_dir)
    if df.empty or "date" not in df.columns:
        return None
    last = df["date"].max()
    return None if pd.isna(last) else pd.Timestamp(last).normalize()


def macro_overlap_days(frequency: str, settings: Settings | None = None) -> int:
    """频次感知 overlap（天）。unknown → monthly(93)。"""
    settings = settings or load_settings()
    freq = (frequency or "monthly").strip().lower()
    if freq == "daily":
        return max(int(settings.ingest_overlap_days), 0)
    if freq == "weekly":
        return 28
    if freq == "quarterly":
        return 400
    return 93


def macro_incremental_start(
    series_id: str,
    data_dir: Path,
    *,
    frequency: str,
    force_full: bool = False,
    settings: Settings | None = None,
) -> str:
    """已有 parquet 时 last_date - overlap；空表或 force_full 用 backfill_years 地板。"""
    settings = settings or load_settings()
    end = date.today()
    full_start = end - timedelta(days=365 * settings.backfill_years)
    if force_full:
        return full_start.isoformat()
    last = last_macro_date(series_id, data_dir)
    if last is None:
        return full_start.isoformat()
    overlap = macro_overlap_days(frequency, settings)
    inc_start = last.date() - timedelta(days=overlap)
    return max(inc_start, full_start).isoformat()


def upsert_macro_series(series_id: str, df: pd.DataFrame, data_dir: Path) -> None:
    """按 date 去重，后到的行覆盖同日旧行。"""
    if df.empty:
        return
    incoming = df.copy()
    for col in REQUIRED_COLUMNS:
        if col not in incoming.columns:
            raise ValueError(f"Missing column {col}")
    incoming["date"] = pd.to_datetime(incoming["date"]).dt.normalize()
    incoming["value"] = pd.to_numeric(incoming["value"], errors="coerce")
    incoming["source"] = incoming["source"].astype(str)
    incoming = incoming.dropna(subset=["value"])

    existing = read_macro_series(series_id, data_dir)
    if existing.empty:
        merged = incoming
    else:
        merged = pd.concat([existing, incoming], ignore_index=True)
        merged = merged.drop_duplicates(subset=["date"], keep="last")
    merged = merged.sort_values("date").reset_index(drop=True)

    path = _parquet_path(data_dir, series_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    merged[list(REQUIRED_COLUMNS)].to_parquet(path, index=False)
