"""Yahoo Finance（yfinance）日线 OHLC。"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import yfinance as yf

from ingest.base import IngestResult

_OHLC_FIELDS = ("Open", "High", "Low", "Close", "Volume")
_OHLC_OUT = ("open", "high", "low", "close", "volume")


def _pick_col(raw: pd.DataFrame, field: str, symbol: str) -> pd.Series | None:
    if isinstance(raw.columns, pd.MultiIndex):
        if (field, symbol) in raw.columns:
            return raw[(field, symbol)]
        matches = [c for c in raw.columns if c[0] == field]
        if matches:
            return raw[matches[0]]
        return None
    if field in raw.columns:
        return raw[field]
    return None


def _normalize_yahoo_df(raw: pd.DataFrame, symbol: str) -> pd.Series:
    ohlc = _normalize_yahoo_ohlc(raw, symbol)
    if ohlc.empty or "close" not in ohlc.columns:
        return pd.Series(dtype=float)
    return ohlc["close"].dropna().astype(float)


def _normalize_yahoo_ohlc(raw: pd.DataFrame, symbol: str) -> pd.DataFrame:
    if raw.empty:
        return pd.DataFrame()
    data: dict[str, pd.Series] = {}
    for src, dest in zip(_OHLC_FIELDS, _OHLC_OUT):
        series = _pick_col(raw, src, symbol)
        if series is None and src == "Close":
            series = _pick_col(raw, "Adj Close", symbol)
        if series is not None:
            data[dest] = pd.to_numeric(series, errors="coerce")
    if "close" not in data:
        return pd.DataFrame()
    out = pd.DataFrame(data)
    out.index = pd.to_datetime(raw.index).normalize()
    out.index.name = "date"
    return out.dropna(subset=["close"])


def fetch_yahoo_series(
    symbol: str,
    start: str,
    end: str | None = None,
    *,
    auto_adjust: bool = True,
) -> pd.Series:
    """只取收盘价，按交易日对齐。默认复权（**Adjusted underlier**）。"""
    end_dt = end or (date.today() + timedelta(days=1)).isoformat()
    raw = yf.download(
        symbol, start=start, end=end_dt, progress=False, auto_adjust=auto_adjust
    )
    return _normalize_yahoo_df(raw, symbol)


def fetch_yahoo_ohlc(
    symbol: str,
    start: str,
    end: str | None = None,
    *,
    auto_adjust: bool = True,
) -> pd.DataFrame:
    """OHLC DataFrame，索引为归一化日期。默认复权；波动率路径应显式 ``auto_adjust=False``。"""
    end_dt = end or (date.today() + timedelta(days=1)).isoformat()
    raw = yf.download(
        symbol, start=start, end=end_dt, progress=False, auto_adjust=auto_adjust
    )
    return _normalize_yahoo_ohlc(raw, symbol)


def fetch_yahoo_pair(
    underlying_symbol: str,
    vol_symbol: str,
    start: str,
    end: str | None = None,
) -> IngestResult:
    """标的与波动率指数按日期内连接。标的复权，波动率不复权。"""
    try:
        u = fetch_yahoo_ohlc(underlying_symbol, start, end, auto_adjust=True)
        v = fetch_yahoo_ohlc(vol_symbol, start, end, auto_adjust=False)
        if u.empty or v.empty:
            return IngestResult(
                pd.DataFrame(), None, "yahoo", False, "empty series from yahoo"
            )
        u = u.rename(
            columns={
                "open": "underlying_open",
                "high": "underlying_high",
                "low": "underlying_low",
                "close": "underlying_close",
                "volume": "underlying_volume",
            }
        )
        v = v.drop(columns=["volume"], errors="ignore").rename(
            columns={
                "open": "vol_open",
                "high": "vol_high",
                "low": "vol_low",
                "close": "vol_close",
            }
        )
        df = u.join(v, how="inner").reset_index()
        df["underlying_source"] = "yahoo"
        df["vol_source"] = "yahoo"
        df["source"] = "yahoo|yahoo"
        latest = {
            "underlying_close": float(df["underlying_close"].iloc[-1]),
            "vol_close": float(df["vol_close"].iloc[-1]),
        }
        return IngestResult(df, latest, "yahoo", True)
    except Exception as exc:  # noqa: BLE001
        return IngestResult(pd.DataFrame(), None, "yahoo", False, str(exc))
