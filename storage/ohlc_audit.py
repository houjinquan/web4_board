"""标的 OHLC 缺测审计（不含波动率指数 OHLC）。"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from storage.parquet_store import (
    ohlc_coverage_since,
    ohlc_row_coverage,
    read_bars,
    underlying_bad_mask,
    volume_coverage,
)


def audit_market(market_id: str, data_dir: Path, sample_limit: int = 20) -> dict:
    df = read_bars(market_id, data_dir)
    if df.empty:
        return {
            "market_id": market_id,
            "rows": 0,
            "bad_rows": 0,
            "bad_pct": 0.0,
            "bad_first": None,
            "bad_last": None,
            "bad_samples": [],
            "ohlc_coverage": 0.0,
            "ohlc_coverage_1y": 0.0,
            "volume_coverage": 0.0,
        }
    mask = underlying_bad_mask(df)
    bad = df.loc[mask]
    samples = [
        pd.Timestamp(d).date().isoformat() for d in bad["date"].tolist()[:sample_limit]
    ]
    since = pd.Timestamp(date.today() - timedelta(days=365))
    n = len(df)
    b = int(mask.sum())
    return {
        "market_id": market_id,
        "rows": n,
        "bad_rows": b,
        "bad_pct": float(b / n) if n else 0.0,
        "bad_first": None
        if bad.empty
        else pd.Timestamp(bad["date"].min()).date().isoformat(),
        "bad_last": None
        if bad.empty
        else pd.Timestamp(bad["date"].max()).date().isoformat(),
        "bad_samples": samples,
        "ohlc_coverage": ohlc_row_coverage(df, "underlying"),
        "ohlc_coverage_1y": ohlc_coverage_since(df, since),
        "volume_coverage": volume_coverage(df),
    }


def audit_all(data_dir: Path, market_ids: list[str] | None = None) -> list[dict]:
    from config import load_markets

    ids = market_ids or [m.id for m in load_markets()]
    return [audit_market(mid, data_dir) for mid in ids]


def warn_if_unhealthy(reports: list[dict]) -> list[str]:
    """坏行或近 1Y OHLC 未满时返回警告文案（不抛错）。"""
    msgs: list[str] = []
    for r in reports:
        bad = int(r.get("bad_rows") or 0)
        cov_1y = float(r.get("ohlc_coverage_1y") or 0.0)
        if bad > 0 or cov_1y < 1.0:
            msgs.append(
                f"ohlc unhealthy {r.get('market_id')}: bad={bad} ohlc_1y={cov_1y}"
            )
    return msgs
