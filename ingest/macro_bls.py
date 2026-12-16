"""BLS Public Data API。"""

from __future__ import annotations

import logging
import os

import httpx
import pandas as pd

logger = logging.getLogger(__name__)

BLS_URL = "https://api.bls.gov/publicAPI/v2/timeseries/data/"
BLS_MAX_YEARS_WITH_KEY = 20
BLS_MAX_YEARS_WITHOUT_KEY = 10


def _bls_year_windows(start_year: int, end_year: int, span: int) -> list[tuple[int, int]]:
    if start_year > end_year:
        start_year, end_year = end_year, start_year
    windows: list[tuple[int, int]] = []
    year = start_year
    while year <= end_year:
        windows.append((year, min(year + span - 1, end_year)))
        year += span
    return windows


def _parse_bls_payload(payload: dict) -> pd.DataFrame:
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


def fetch_bls_series(
    series_id: str,
    start_year: int,
    end_year: int,
    *,
    client: httpx.Client | None = None,
) -> pd.DataFrame:
    """拉取 BLS 月度序列；按 API 年限上限分窗拼接。M13 年均值跳过。"""
    key = os.environ.get("WEB4_BLS_API_KEY", "").strip()
    span = BLS_MAX_YEARS_WITH_KEY if key else BLS_MAX_YEARS_WITHOUT_KEY
    owns = client is None
    http = client or httpx.Client(timeout=30.0)
    frames: list[pd.DataFrame] = []
    try:
        for window_start, window_end in _bls_year_windows(start_year, end_year, span):
            body: dict = {
                "seriesid": [series_id],
                "startyear": str(window_start),
                "endyear": str(window_end),
            }
            if key:
                body["registrationkey"] = key
            res = http.post(BLS_URL, json=body)
            if res.status_code != 200:
                raise RuntimeError(f"BLS HTTP {res.status_code}")
            part = _parse_bls_payload(res.json())
            if not part.empty:
                frames.append(part)
    finally:
        if owns:
            http.close()
    if not frames:
        return pd.DataFrame(columns=["date", "value", "source"])
    df = pd.concat(frames, ignore_index=True)
    df = df.drop_duplicates(subset=["date"], keep="last")
    return df.sort_values("date").reset_index(drop=True)
