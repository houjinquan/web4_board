"""市场日线 parquet：date + 标的/波动率收盘（及可选 OHLC）。"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from config import Settings, load_settings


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


def ohlc_row_coverage(df: pd.DataFrame, prefix: str) -> float:
    """有收盘的行里，开高低收齐全的比例。"""
    close_col = f"{prefix}_close"
    cols = [f"{prefix}_open", f"{prefix}_high", f"{prefix}_low", close_col]
    if df.empty or any(c not in df.columns for c in cols):
        return 0.0
    has_close = df[close_col].notna()
    n = int(has_close.sum())
    if n == 0:
        return 0.0
    return float(df.loc[has_close, cols].notna().all(axis=1).mean())


def needs_ohlc_backfill(df: pd.DataFrame, min_coverage: float = 0.8) -> bool:
    """标的或波动率 OHLC 覆盖不足时，刷新应全量回填。"""
    if df.empty:
        return False
    return (
        ohlc_row_coverage(df, "underlying") < min_coverage
        or ohlc_row_coverage(df, "vol") < min_coverage
    )


def _parquet_path(data_dir: Path, market_id: str) -> Path:
    return data_dir / "parquet" / f"{market_id}.parquet"


def last_bar_date(market_id: str, data_dir: Path) -> pd.Timestamp | None:
    """parquet 最晚交易日；空表返回 None。"""
    df = read_bars(market_id, data_dir)
    if df.empty or "date" not in df.columns:
        return None
    last = df["date"].max()
    return None if pd.isna(last) else pd.Timestamp(last).normalize()


def incremental_start(
    data_dir: Path,
    *market_ids: str,
    force_full: bool = False,
    last: pd.Timestamp | None = None,
    settings: Settings | None = None,
) -> str:
    """已有 parquet 时只拉最近 overlap 窗口；空表或 force_full 才全量 backfill。"""
    settings = settings or load_settings()
    end = date.today()
    full_start = end - timedelta(days=365 * settings.backfill_years)
    if force_full:
        return full_start.isoformat()
    dates = [d for d in [last, *[last_bar_date(mid, data_dir) for mid in market_ids]] if d is not None]
    if not dates:
        return full_start.isoformat()
    overlap = max(int(settings.ingest_overlap_days), 0)
    inc_start = (max(dates).date() - timedelta(days=overlap))
    return max(inc_start, full_start).isoformat()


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
