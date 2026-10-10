"""Cboe 指数日线：CDN 全历史 CSV，按 start 截成全量或增量窗口。"""

from __future__ import annotations

import logging
from io import StringIO

import httpx
import pandas as pd

logger = logging.getLogger(__name__)

CBOE_HISTORY_URL = (
    "https://cdn.cboe.com/api/global/us_indices/daily_prices/{symbol}_History.csv"
)


def cboe_symbol(symbol: str) -> str:
    """Yahoo 的 ^VXAPL 与 Cboe 文件名 VXAPL 都收成大写代码。"""
    sym = symbol.strip().lstrip("^").upper()
    if not sym.isalnum():
        raise ValueError(f"invalid Cboe symbol: {symbol}")
    return sym


def parse_cboe_history(text: str, start: str) -> pd.DataFrame:
    """解析 Cboe 日线。有开高低收则全留；只有 DATE 加一列收盘价时只留 close。"""
    raw = pd.read_csv(StringIO(text))
    if raw.empty:
        return pd.DataFrame()
    cols = {str(c).strip().upper(): c for c in raw.columns}
    if "DATE" not in cols:
        return pd.DataFrame()
    ohlc = ("OPEN", "HIGH", "LOW", "CLOSE")
    if all(name in cols for name in ohlc):
        out = pd.DataFrame(
            {
                "open": pd.to_numeric(raw[cols["OPEN"]], errors="coerce"),
                "high": pd.to_numeric(raw[cols["HIGH"]], errors="coerce"),
                "low": pd.to_numeric(raw[cols["LOW"]], errors="coerce"),
                "close": pd.to_numeric(raw[cols["CLOSE"]], errors="coerce"),
            }
        )
    else:
        close_name = "CLOSE" if "CLOSE" in cols else None
        if close_name is None:
            others = [name for name in cols if name != "DATE"]
            if len(others) != 1:
                return pd.DataFrame()
            close_name = others[0]
        out = pd.DataFrame(
            {"close": pd.to_numeric(raw[cols[close_name]], errors="coerce")}
        )
    out.index = pd.to_datetime(raw[cols["DATE"]], format="%m/%d/%Y", errors="coerce")
    out.index.name = "date"
    out = out[out.index.notna()].dropna(subset=["close"])
    if out.empty:
        return pd.DataFrame()
    floor = pd.Timestamp(start).normalize()
    out = out[out.index.normalize() >= floor]
    return out.sort_index()


def fetch_cboe_ohlc(
    symbol: str,
    start: str,
    *,
    client: httpx.Client | None = None,
) -> pd.DataFrame:
    """下载一只指数的官方日线，并按 start 过滤。失败返回空表。"""
    owns = client is None
    http = client or httpx.Client(timeout=60.0, follow_redirects=True)
    try:
        sym = cboe_symbol(symbol)
        res = http.get(CBOE_HISTORY_URL.format(symbol=sym))
        if res.status_code != 200:
            logger.warning("Cboe HTTP %s for %s", res.status_code, sym)
            return pd.DataFrame()
        return parse_cboe_history(res.text, start)
    except Exception as exc:
        logger.warning("Cboe fetch failed for %s: %s", symbol, exc)
        return pd.DataFrame()
    finally:
        if owns:
            http.close()
