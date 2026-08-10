from __future__ import annotations

import re
from datetime import date, timedelta

import httpx
import pandas as pd

from ingest.base import IngestResult
from ingest.yahoo import fetch_yahoo_series


def parse_investing_table(html: str) -> pd.DataFrame:
    """Parse Investing.com historical table rows embedded in HTML."""
    rows = re.findall(
        r"<td[^>]*>(\d{4}-\d{2}-\d{2})</td>\s*"
        r"<td[^>]*>([\d.,]+)</td>\s*"
        r"<td[^>]*>([\d.,]+)</td>\s*"
        r"<td[^>]*>([\d.,]+)</td>\s*"
        r"<td[^>]*>([\d.,]+)</td>",
        html,
        flags=re.IGNORECASE,
    )
    if not rows:
        return pd.DataFrame(columns=["date", "vol_close"])
    records = []
    for dt, _open, high, low, close in rows:
        val = close.replace(",", "")
        records.append({"date": pd.to_datetime(dt), "vol_close": float(val)})
    df = pd.DataFrame(records).drop_duplicates("date").sort_values("date")
    return df.reset_index(drop=True)


def fetch_investing_vol(slug: str, start: str) -> IngestResult:
    url = f"https://www.investing.com/indices/{slug}-historical-data"
    headers = {"User-Agent": "Mozilla/5.0"}
    try:
        resp = httpx.get(url, headers=headers, timeout=30.0, follow_redirects=True)
        resp.raise_for_status()
        df = parse_investing_table(resp.text)
        if df.empty:
            return IngestResult(
                pd.DataFrame(), None, f"investing:{slug}", False, "parse failed"
            )
        cutoff = pd.to_datetime(start)
        df = df[df["date"] >= cutoff]
        latest = {"vol_close": float(df["vol_close"].iloc[-1])}
        return IngestResult(df, latest, f"investing:{slug}", True)
    except Exception as exc:  # noqa: BLE001
        return IngestResult(
            pd.DataFrame(), None, f"investing:{slug}", False, str(exc)
        )


def fetch_vol_for_market(
    vol_symbol: str,
    fallbacks: list,
    start: str,
) -> IngestResult:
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
