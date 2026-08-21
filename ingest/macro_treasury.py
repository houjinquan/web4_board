"""美国财政部日频收益率曲线 CSV。"""

from __future__ import annotations

import logging
from io import StringIO

import httpx
import pandas as pd

logger = logging.getLogger(__name__)

TENOR_MAP = {
    "DGS10": "10 Yr",
    "DGS1": "1 Yr",
    "DGS2": "2 Yr",
    "DGS3MO": "3 Mo",
    "DFII10": "10 Yr",
}


def _csv_url(year: int, *, real: bool) -> str:
    curve = "daily_treasury_real_yield_curve" if real else "daily_treasury_yield_curve"
    return (
        "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
        f"daily-treasury-rates.csv/{year}/all?type={curve}"
        f"&field_tdr_date_value={year}&page&_format=csv"
    )


def fetch_treasury_tenor(
    symbol: str,
    years: list[int],
    *,
    real: bool | None = None,
    client: httpx.Client | None = None,
) -> pd.DataFrame:
    """按 symbol 抽取单一期限；DFII* 默认用 real curve。"""
    if real is None:
        real = symbol.upper().startswith("DFII")
    col = TENOR_MAP.get(symbol.upper())
    if not col:
        return pd.DataFrame(columns=["date", "value", "source"])

    owns = client is None
    http = client or httpx.Client(timeout=30.0)
    frames: list[pd.DataFrame] = []
    try:
        for year in years:
            url = _csv_url(year, real=real)
            res = http.get(url)
            if res.status_code != 200:
                logger.warning("Treasury CSV %s -> %s", year, res.status_code)
                continue
            text = res.text.strip()
            if not text or "Date" not in text.splitlines()[0]:
                continue
            wide = pd.read_csv(StringIO(text))
            if "Date" not in wide.columns or col not in wide.columns:
                continue
            part = wide[["Date", col]].copy()
            part.columns = ["date", "value"]
            part["date"] = pd.to_datetime(part["date"], format="%m/%d/%Y", errors="coerce")
            part["value"] = pd.to_numeric(part["value"], errors="coerce")
            part = part.dropna(subset=["date", "value"])
            part["source"] = "treasury"
            frames.append(part)
    finally:
        if owns:
            http.close()

    if not frames:
        return pd.DataFrame(columns=["date", "value", "source"])
    df = pd.concat(frames, ignore_index=True)
    df["date"] = pd.to_datetime(df["date"]).dt.normalize()
    df = df.drop_duplicates(subset=["date"], keep="last")
    return df.sort_values("date").reset_index(drop=True)
