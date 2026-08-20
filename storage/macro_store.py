"""宏观 raw 序列 parquet：date + value + source。"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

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
