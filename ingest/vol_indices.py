"""亚洲波动率指数：Yahoo 优先，失败走 Investing 兜底链。"""

from __future__ import annotations

import re

import httpx
import pandas as pd

from ingest.base import IngestResult
from ingest.investing_hk import fetch_investing_vol_series, parse_investing_rendered_table
from ingest.yahoo import fetch_yahoo_series


def parse_investing_table(html: str) -> pd.DataFrame:
    """兼容旧测试：解析 Investing 历史表 HTML。"""
    return parse_investing_rendered_table(html)


def fetch_investing_vol(slug: str, start: str) -> IngestResult:
    """Investing API + Playwright 链（港/日波动率）。"""
    return fetch_investing_vol_series(slug, start)


def fetch_vol_for_market(
    vol_symbol: str,
    fallbacks: list,
    start: str,
) -> IngestResult:
    """Yahoo 波动率失败时按 markets.json 的 fallbacks 逐个试 Investing。"""
    try:
        s = fetch_yahoo_series(vol_symbol, start)
        if not s.empty:
            df = pd.DataFrame({"date": s.index, "vol_close": s.values})
            return IngestResult(
                df,
                {"vol_close": float(s.iloc[-1])},
                "yahoo",
                True,
            )
    except Exception:
        pass

    for fb in fallbacks:
        if fb.provider == "investing" and fb.slug:
            result = fetch_investing_vol(fb.slug, start)
            if result.ok:
                return result
    return IngestResult(pd.DataFrame(), None, "none", False, "all vol sources failed")


def merge_underlying_vol(
    underlying: pd.DataFrame,
    vol: pd.DataFrame,
    source: str,
    forward_fill_limit: int = 3,
) -> pd.DataFrame:
    """标的与波动率按日期外连接，vol 可有限向前填充以对齐交易日。"""
    u = underlying.copy()
    v = vol.copy()
    u["date"] = pd.to_datetime(u["date"]).dt.normalize()
    v["date"] = pd.to_datetime(v["date"]).dt.normalize()
    merged = pd.merge(u, v[["date", "vol_close"]], on="date", how="outer")
    merged = merged.sort_values("date")
    merged["vol_close"] = merged["vol_close"].ffill(limit=forward_fill_limit)
    merged["underlying_close"] = merged["underlying_close"].ffill(limit=1)
    merged = merged.dropna(subset=["underlying_close", "vol_close"])
    merged["source"] = source
    return merged.reset_index(drop=True)
