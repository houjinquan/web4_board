"""Yahoo ^TNX 作为 10Y 收益率最后兜底。"""

from __future__ import annotations

import logging

import pandas as pd
import yfinance as yf

logger = logging.getLogger(__name__)


def fetch_yahoo_tnx(start: str) -> pd.DataFrame:
    """下载 ^TNX Close 作为 10Y yield %。"""
    try:
        raw = yf.download("^TNX", start=start, progress=False, auto_adjust=False)
    except Exception as exc:
        logger.warning("Yahoo ^TNX failed: %s", exc)
        return pd.DataFrame(columns=["date", "value", "source"])
    if raw is None or raw.empty:
        return pd.DataFrame(columns=["date", "value", "source"])
    close = raw["Close"]
    if isinstance(close, pd.DataFrame):
        close = close.iloc[:, 0]
    df = pd.DataFrame({"date": close.index, "value": close.to_numpy()})
    df["date"] = pd.to_datetime(df["date"]).dt.tz_localize(None).dt.normalize()
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df = df.dropna(subset=["value"])
    df["source"] = "yahoo"
    return df.reset_index(drop=True)
