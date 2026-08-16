"""市场日线 parquet：date + 标的/波动率收盘（及可选 OHLC）。"""

from __future__ import annotations

from pathlib import Path

import pandas as pd


REQUIRED_COLUMNS = ("date", "underlying_close", "vol_close", "source")
OPTIONAL_OHLC = (
    "underlying_open",
    "underlying_high",
    "underlying_low",
    "vol_open",
    "vol_high",
    "vol_low",
)


def _ensure_ohlc(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for col in OPTIONAL_OHLC:
        if col not in out.columns:
            out[col] = pd.NA
    return out


def _parquet_path(data_dir: Path, market_id: str) -> Path:
    return data_dir / "parquet" / f"{market_id}.parquet"


def read_bars(market_id: str, data_dir: Path) -> pd.DataFrame:
    """读 data/parquet/{market_id}.parquet；不存在返回空表。"""
    path = _parquet_path(data_dir, market_id)
    if not path.exists():
        return pd.DataFrame(columns=list(REQUIRED_COLUMNS))
    df = pd.read_parquet(path)
    df["date"] = pd.to_datetime(df["date"]).dt.normalize()
    return df.sort_values("date").reset_index(drop=True)


def upsert_bars(market_id: str, df: pd.DataFrame, data_dir: Path) -> None:
    """按 date 去重，后到的行覆盖同日旧行。"""
    if df.empty:
        return
    incoming = df.copy()
    for col in REQUIRED_COLUMNS:
        if col not in incoming.columns:
            raise ValueError(f"Missing column {col}")
    incoming["date"] = pd.to_datetime(incoming["date"]).dt.normalize()
    incoming = _ensure_ohlc(incoming)

    existing = read_bars(market_id, data_dir)
    if existing.empty:
        merged = incoming
    else:
        existing = _ensure_ohlc(existing)
        merged = pd.concat([existing, incoming], ignore_index=True)
        merged = merged.drop_duplicates(subset=["date"], keep="last")
    merged = merged.sort_values("date").reset_index(drop=True)

    path = _parquet_path(data_dir, market_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    merged.to_parquet(path, index=False)
