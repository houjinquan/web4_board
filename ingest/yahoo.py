from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import yfinance as yf

from ingest.base import IngestResult


def _normalize_yahoo_df(raw: pd.DataFrame, symbol: str) -> pd.Series:
    if raw.empty:
        return pd.Series(dtype=float)
    if isinstance(raw.columns, pd.MultiIndex):
        if ("Close", symbol) in raw.columns:
            s = raw[("Close", symbol)]
        elif ("Adj Close", symbol) in raw.columns:
            s = raw[("Adj Close", symbol)]
        else:
            close_cols = [c for c in raw.columns if c[0] in ("Close", "Adj Close")]
            s = raw[close_cols[0]] if close_cols else raw.iloc[:, 0]
    else:
        s = raw["Close"] if "Close" in raw.columns else raw.iloc[:, 0]
    s.index = pd.to_datetime(s.index).normalize()
    return s.dropna().astype(float)


def fetch_yahoo_series(symbol: str, start: str, end: str | None = None) -> pd.Series:
    end_dt = end or (date.today() + timedelta(days=1)).isoformat()
    raw = yf.download(symbol, start=start, end=end_dt, progress=False, auto_adjust=False)
    return _normalize_yahoo_df(raw, symbol)


def fetch_yahoo_pair(
    underlying_symbol: str,
    vol_symbol: str,
    start: str,
    end: str | None = None,
) -> IngestResult:
    try:
        u = fetch_yahoo_series(underlying_symbol, start, end)
        v = fetch_yahoo_series(vol_symbol, start, end)
        if u.empty or v.empty:
            return IngestResult(
                pd.DataFrame(), None, "yahoo", False, "empty series from yahoo"
            )
        df = pd.DataFrame({"underlying_close": u, "vol_close": v})
        df.index.name = "date"
        df = df.reset_index()
        df["source"] = "yahoo"
        latest = {
            "underlying_close": float(df["underlying_close"].iloc[-1]),
            "vol_close": float(df["vol_close"].iloc[-1]),
        }
        return IngestResult(df, latest, "yahoo", True)
    except Exception as exc:  # noqa: BLE001
        return IngestResult(pd.DataFrame(), None, "yahoo", False, str(exc))
