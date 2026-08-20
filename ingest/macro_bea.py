"""BEA PCE 价指兜底（需 WEB4_BEA_API_KEY）。"""

from __future__ import annotations

import logging
import os

import httpx
import pandas as pd

logger = logging.getLogger(__name__)

BEA_URL = "https://apps.bea.gov/api/data/"

# NIPA Table T20804 line codes（Price Indexes for Personal Consumption Expenditures）
BEA_LINE = {
    "PCEPI": "1",
    "PCEPILFE": "25",
}


def fetch_bea_pce(
    symbol: str,
    *,
    client: httpx.Client | None = None,
) -> pd.DataFrame:
    """无 key 返回空表。有 key 时请求 BEA；解析失败返回空。"""
    key = os.environ.get("WEB4_BEA_API_KEY", "").strip()
    if not key:
        return pd.DataFrame(columns=["date", "value", "source"])
    line = BEA_LINE.get(symbol.upper())
    if not line:
        return pd.DataFrame(columns=["date", "value", "source"])

    params = {
        "UserID": key,
        "method": "GetData",
        "datasetname": "NIPA",
        "TableName": "T20804",
        "Frequency": "M",
        "Year": "X",
        "ResultFormat": "JSON",
    }
    owns = client is None
    http = client or httpx.Client(timeout=30.0)
    try:
        res = http.get(BEA_URL, params=params)
        if res.status_code != 200:
            raise RuntimeError(f"BEA HTTP {res.status_code}")
        payload = res.json()
        results = payload.get("BEAAPI", {}).get("Results", {})
        data = results.get("Data") or []
        rows = []
        for item in data:
            if str(item.get("LineNumber")) != line:
                continue
            time_period = str(item.get("TimePeriod", ""))
            # e.g. 2026M01
            if "M" not in time_period:
                continue
            year_s, _, month_s = time_period.partition("M")
            try:
                year = int(year_s)
                month = int(month_s)
                value = float(str(item.get("DataValue", "")).replace(",", ""))
            except (TypeError, ValueError):
                continue
            rows.append({
                "date": f"{year:04d}-{month:02d}-01",
                "value": value,
                "source": "bea",
            })
        if not rows:
            logger.warning("BEA returned no rows for %s", symbol)
            return pd.DataFrame(columns=["date", "value", "source"])
        df = pd.DataFrame(rows)
        df["date"] = pd.to_datetime(df["date"]).dt.normalize()
        return df.sort_values("date").reset_index(drop=True)
    except Exception as exc:
        logger.warning("BEA fetch failed for %s: %s", symbol, exc)
        return pd.DataFrame(columns=["date", "value", "source"])
    finally:
        if owns:
            http.close()
