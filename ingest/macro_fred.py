"""FRED series observations。"""

from __future__ import annotations

import logging
import os
from io import StringIO

import httpx
import pandas as pd

logger = logging.getLogger(__name__)

FRED_OBS_URL = "https://api.stlouisfed.org/fred/series/observations"
FRED_CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"
USER_ENV = "WEB4_FRED_API_KEY"


def fred_api_key() -> str | None:
    key = os.environ.get(USER_ENV, "").strip()
    return key or None


def _normalize_obs(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(columns=["date", "value", "source"])
    out = df.copy()
    out["date"] = pd.to_datetime(out["date"]).dt.normalize()
    out["value"] = pd.to_numeric(out["value"], errors="coerce")
    out = out.dropna(subset=["value"]).sort_values("date").reset_index(drop=True)
    if out.empty:
        return pd.DataFrame(columns=["date", "value", "source"])
    out["source"] = "fred"
    return out[["date", "value", "source"]]


def _fetch_fred_api(
    symbol: str,
    observation_start: str,
    *,
    client: httpx.Client,
) -> pd.DataFrame:
    key = fred_api_key()
    if not key:
        return pd.DataFrame(columns=["date", "value", "source"])
    params = {
        "series_id": symbol,
        "api_key": key,
        "file_type": "json",
        "observation_start": observation_start,
    }
    res = client.get(FRED_OBS_URL, params=params)
    if res.status_code != 200:
        raise RuntimeError(f"FRED HTTP {res.status_code}: {res.text[:200]}")
    payload = res.json()
    rows = []
    for obs in payload.get("observations", []):
        raw = obs.get("value")
        if raw is None or raw == ".":
            continue
        try:
            value = float(raw)
        except (TypeError, ValueError):
            continue
        rows.append({"date": obs["date"], "value": value})
    if not rows:
        return pd.DataFrame(columns=["date", "value", "source"])
    return _normalize_obs(pd.DataFrame(rows))


def _fetch_fred_csv(
    symbol: str,
    observation_start: str,
    *,
    client: httpx.Client,
) -> pd.DataFrame:
    """无 API key 或 API 空结果时，用公开 CSV 兜底。"""
    res = client.get(FRED_CSV_URL, params={"id": symbol}, follow_redirects=True)
    if res.status_code != 200:
        logger.warning("FRED CSV HTTP %s for %s", res.status_code, symbol)
        return pd.DataFrame(columns=["date", "value", "source"])
    raw = pd.read_csv(StringIO(res.text))
    if raw.empty or len(raw.columns) < 2:
        return pd.DataFrame(columns=["date", "value", "source"])
    date_col = raw.columns[0]
    value_col = raw.columns[1]
    df = pd.DataFrame({"date": raw[date_col], "value": raw[value_col]})
    df = _normalize_obs(df)
    if df.empty:
        return df
    start = pd.Timestamp(observation_start).normalize()
    return df[df["date"] >= start].reset_index(drop=True)


def fetch_fred_series(
    symbol: str,
    observation_start: str,
    *,
    client: httpx.Client | None = None,
) -> pd.DataFrame:
    """拉取 FRED 观测；优先 API key，失败或无 key 时 CSV 兜底；value '.' 跳过。"""
    owns = client is None
    http = client or httpx.Client(timeout=30.0)
    try:
        if fred_api_key():
            try:
                df = _fetch_fred_api(symbol, observation_start, client=http)
                if not df.empty:
                    return df
            except Exception as exc:
                logger.warning("FRED API failed for %s: %s; trying CSV", symbol, exc)
        return _fetch_fred_csv(symbol, observation_start, client=http)
    finally:
        if owns:
            http.close()
