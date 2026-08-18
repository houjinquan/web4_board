"""A 股融资买入/成交额比 parquet。"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

MARGIN_FILENAME = "cn_margin_buy_to_turnover.parquet"
REQUIRED = ("date", "ratio_pct", "source")


def _path(data_dir: Path) -> Path:
    return data_dir / "parquet" / MARGIN_FILENAME


def last_margin_date(data_dir: Path) -> pd.Timestamp | None:
    """融资比 parquet 最晚日期；空表返回 None。"""
    df = read_margin_ratio(data_dir)
    if df.empty or "date" not in df.columns:
        return None
    last = df["date"].max()
    return None if pd.isna(last) else pd.Timestamp(last).normalize()


def read_margin_ratio(data_dir: Path) -> pd.DataFrame:
    """读 cn_margin_buy_to_turnover.parquet。"""
    path = _path(data_dir)
    if not path.exists():
        return pd.DataFrame(columns=list(REQUIRED))
    df = pd.read_parquet(path)
    df["date"] = pd.to_datetime(df["date"]).dt.normalize()
    return df.sort_values("date").reset_index(drop=True)


def upsert_margin_ratio(df: pd.DataFrame, data_dir: Path) -> None:
    """按 date 去重合并融资比。"""
    if df.empty:
        return
    incoming = df.copy()
    for col in REQUIRED:
        if col not in incoming.columns:
            raise ValueError(f"Missing column {col}")
    incoming["date"] = pd.to_datetime(incoming["date"]).dt.normalize()
    existing = read_margin_ratio(data_dir)
    merged = incoming if existing.empty else pd.concat([existing, incoming], ignore_index=True)
    merged = merged.drop_duplicates(subset=["date"], keep="last")
    merged = merged.sort_values("date").reset_index(drop=True)
    path = _path(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    merged.to_parquet(path, index=False)
