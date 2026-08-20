"""FRED series observations。"""

from __future__ import annotations

import logging
import os

import httpx
import pandas as pd

logger = logging.getLogger(__name__)

FRED_OBS_URL = "https://api.stlouisfed.org/fred/series/observations"
USER_ENV = "WEB4_FRED_API_KEY"


def fred_api_key() -> str | None:
    key = os.environ.get(USER_ENV, "").strip()
    return key or None


def fetch_fred_series(
    symbol: str,
    observation_start: str,
    *,
    client: httpx.Client | None = None,
) -> pd.DataFrame:
    """拉取 FRED 观测；无 API key 返回空表；value '.' 跳过。"""
    key = fred_api_key()
    if not key:
        return pd.DataFrame(columns=["date", "value", "source"])
    params = {
        "series_id": symbol,
        "api_key": key,
        "file_type": "json",
        "observation_start": observation_start,
    }
    owns = client is None
    http = client or httpx.Client(timeout=30.0)
    try:
        res = http.get(FRED_OBS_URL, params=params)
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
            rows.append({"date": obs["date"], "value": value, "source": "fred"})
        if not rows:
            return pd.DataFrame(columns=["date", "value", "source"])
        df = pd.DataFrame(rows)
        df["date"] = pd.to_datetime(df["date"]).dt.normalize()
        return df.sort_values("date").reset_index(drop=True)
    finally:
        if owns:
            http.close()
