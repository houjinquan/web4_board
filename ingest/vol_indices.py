"""亚洲波动率指数：Yahoo 优先，失败走 Investing 兜底链。"""

from __future__ import annotations

import re

import httpx
import pandas as pd

from ingest.base import IngestResult
from ingest.investing_hk import fetch_investing_vol_series, parse_investing_rendered_table
from ingest.yahoo import fetch_yahoo_ohlc, fetch_yahoo_series


def parse_investing_table(html: str) -> pd.DataFrame:
    """兼容旧测试：解析 Investing 历史表 HTML。"""
    return parse_investing_rendered_table(html)


def fetch_investing_vol(slug: str, start: str) -> IngestResult:
    """Investing API + Playwright 链（港/日波动率）。"""
    return fetch_investing_vol_series(slug, start)


def rename_ohlc_prefix(df: pd.DataFrame, prefix: str) -> pd.DataFrame:
    out = df.copy()
    if "date" not in out.columns:
        out = out.reset_index()
    mapping = {
        "open": f"{prefix}_open",
        "high": f"{prefix}_high",
        "low": f"{prefix}_low",
        "close": f"{prefix}_close",
        "volume": f"{prefix}_volume",
    }
    out = out.rename(columns={k: v for k, v in mapping.items() if k in out.columns})
    keep = ["date", f"{prefix}_close"]
    for col in (f"{prefix}_open", f"{prefix}_high", f"{prefix}_low"):
        if col in out.columns:
            keep.append(col)
    if prefix == "underlying" and f"{prefix}_volume" in out.columns:
        keep.append(f"{prefix}_volume")
    return out[keep]


def fetch_vol_for_market(
    vol_symbol: str,
    fallbacks: list,
    start: str,
) -> IngestResult:
    """Yahoo 波动率失败时按 markets.json 的 fallbacks 逐个试 Investing。"""
    notes: list[str] = []
    try:
        ohlc = fetch_yahoo_ohlc(vol_symbol, start)
        if not ohlc.empty:
            df = rename_ohlc_prefix(ohlc, "vol")
            return IngestResult(
                df,
                {"vol_close": float(df["vol_close"].iloc[-1])},
                "yahoo",
                True,
            )
        s = fetch_yahoo_series(vol_symbol, start)
        if not s.empty:
            df = pd.DataFrame({"date": s.index, "vol_close": s.values})
            return IngestResult(
                df,
                {"vol_close": float(s.iloc[-1])},
                "yahoo",
                True,
            )
        notes.append(f"yahoo {vol_symbol}: empty")
    except Exception as exc:  # noqa: BLE001
        notes.append(f"yahoo {vol_symbol}: {exc}")

    for fb in fallbacks:
        if fb.provider == "investing" and fb.slug:
            result = fetch_investing_vol(fb.slug, start)
            if result.ok:
                return result
            notes.append(f"investing {fb.slug}: {result.error or 'failed'}")
    detail = "; ".join(notes) if notes else "no sources tried"
    return IngestResult(
        pd.DataFrame(),
        None,
        "none",
        False,
        f"all vol sources failed ({detail})",
    )


def merge_underlying_vol(
    underlying: pd.DataFrame,
    vol: pd.DataFrame,
    source: str,
    forward_fill_limit: int = 3,
) -> pd.DataFrame:
    """按标的交易日左连接波动率；vol 可有限向前填充。不因 vol 独有日期 invent 标的行。"""
    from storage.parquet_store import compose_source

    u = underlying.copy()
    v = vol.copy()
    u["date"] = pd.to_datetime(u["date"]).dt.normalize()
    v["date"] = pd.to_datetime(v["date"]).dt.normalize()
    u_keep = [
        c
        for c in u.columns
        if c == "date" or c.startswith("underlying_")
    ]
    v_keep = [c for c in v.columns if c == "date" or c.startswith("vol_")]
    merged = pd.merge(u[u_keep], v[v_keep], on="date", how="left")
    merged = merged.sort_values("date")
    merged["vol_close"] = merged["vol_close"].ffill(limit=forward_fill_limit)
    for col in ("vol_open", "vol_high", "vol_low"):
        if col in merged.columns:
            merged[col] = merged[col].ffill(limit=forward_fill_limit)
    merged = merged.dropna(subset=["underlying_close", "vol_close"])
    if "underlying_source" not in merged.columns:
        merged["underlying_source"] = pd.NA
    merged["underlying_source"] = merged["underlying_source"].fillna("yahoo")
    merged["vol_source"] = source
    merged["source"] = [
        compose_source(u_s, v_s, source)
        for u_s, v_s in zip(merged["underlying_source"], merged["vol_source"])
    ]
    return merged.reset_index(drop=True)
