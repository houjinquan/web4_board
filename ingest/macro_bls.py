"""BLS Public Data API。"""

from __future__ import annotations

import logging
import os

import httpx
import pandas as pd

logger = logging.getLogger(__name__)

BLS_URL = "https://api.bls.gov/publicAPI/v2/timeseries/data/"


def fetch_bls_series(
    series_id: str,
    start_year: int,
    end_year: int,
    *,
    client: httpx.Client | None = None,
) -> pd.DataFrame:
    """拉取 BLS 月度序列；M13 年均值跳过。"""
    body: dict = {
        "seriesid": [series_id],
        "startyear": str(start_year),
        "endyear": str(end_year),
    }
    key = os.environ.get("WEB4_BLS_API_KEY", "").strip()
    if key:
        body["registrationkey"] = key

    owns = client is None
    http = client or httpx.Client(timeout=30.0)
    try:
        res = http.post(BLS_URL, json=body)
        if res.status_code != 200:
            raise RuntimeError(f"BLS HTTP {res.status_code}")
        payload = res.json()
        if payload.get("status") != "REQUEST_SUCCEEDED":
            logger.warning("BLS status: %s", payload.get("status"))
            return pd.DataFrame(columns=["date", "value", "source"])
        series_list = payload.get("Results", {}).get("series", [])
        if not series_list:
            return pd.DataFrame(columns=["date", "value", "source"])
        rows = []
        for item in series_list[0].get("data", []):
            period = item.get("period", "")
            if not period.startswith("M") or period == "M13":
                continue
            month = int(period[1:])
            year = int(item["year"])
            try:
                value = float(item["value"])
            except (TypeError, ValueError, KeyError):
                continue
            rows.append({
                "date": f"{year:04d}-{month:02d}-01",
                "value": value,
                "source": "bls",
            })
        if not rows:
            return pd.DataFrame(columns=["date", "value", "source"])
        df = pd.DataFrame(rows)
        df["date"] = pd.to_datetime(df["date"]).dt.normalize()
        return df.sort_values("date").reset_index(drop=True)
    finally:
        if owns:
            http.close()
