"""Read OAS Daily parquet for the options History panel (independent of OptionCharts cache)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import math

import pandas as pd

from metrics.options_cache import default_option_root
from metrics.oas_strategy import align_oas_gates, load_oas_gates

# Keep in sync with web4_option.ingest.oas_daily.parse.OAS_DAILY_COLUMNS (minus date).
OAS_VALUE_COLUMNS: tuple[str, ...] = (
    "price",
    "max_pain",
    "atm_iv",
    "atm_iv_7d",
    "atm_iv_30d",
    "atm_iv_90d",
    "gex_assumed",
    "gex_long_oi",
    "dex_put_minus_call",
    "vega_exp_assumed",
    "vega_exp_long_oi",
    "vanna_assumed",
    "vanna_long_oi",
    "charm_flow_assumed",
    "charm_flow_long_oi",
    "vomma_assumed",
    "vomma_long_oi",
    "put_call",
    "expected_move",
    "hv_20d",
    "hv_60d",
    "iv_rank",
    "iv_percentile",
    "vwiv",
    "skew_25d",
    "skew_10d",
    "call_iv_25d",
    "put_iv_25d",
    "term_structure",
    "gamma_concentration",
    "dividend_yield",
    "risk_free_rate",
    "spread",
    "call_volume",
    "put_volume",
    "call_oi",
    "put_oi",
)


def oas_daily_parquet_path(option_root: Path | None, ticker: str) -> Path:
    root = (option_root or default_option_root()).resolve()
    return root / "data" / "oas_daily" / "parquet" / f"{str(ticker).strip().upper()}.parquet"


def _json_num(value: Any) -> float | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(num) or math.isinf(num):
        return None
    return num


def read_oas_daily_history(
    ticker: str,
    *,
    option_root: Path | None = None,
) -> dict[str, Any] | None:
    """Return history payload or None when the parquet file is absent."""
    symbol = str(ticker).strip().upper()
    path = oas_daily_parquet_path(option_root, symbol)
    if not path.is_file():
        return None
    frame = pd.read_parquet(path)
    if frame.empty or "date" not in frame.columns:
        return None
    frame = frame.copy()
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    frame = frame.dropna(subset=["date"]).sort_values("date")
    if frame.empty:
        return None
    dates = [ts.date().isoformat() for ts in frame["date"]]
    columns: dict[str, list[float | None]] = {}
    for col in OAS_VALUE_COLUMNS:
        if col in frame.columns:
            columns[col] = [_json_num(v) for v in frame[col].tolist()]
        else:
            columns[col] = [None] * len(dates)
    return {
        "ticker": symbol,
        "missing": False,
        "dates": dates,
        "columns": columns,
        "gates": align_oas_gates(load_oas_gates(symbol, option_root), dates),
        "as_of": dates[-1] if dates else None,
    }


def empty_oas_history(ticker: str) -> dict[str, Any]:
    return {
        "ticker": str(ticker).strip().upper(),
        "missing": True,
        "dates": [],
        "columns": {},
        "gates": {},
        "as_of": None,
    }


_SNAP_COLUMNS: tuple[str, ...] = ("date", "price", "atm_iv", "max_pain")


def empty_oas_snap(ticker: str) -> dict[str, Any]:
    return {
        "ticker": str(ticker).strip().upper(),
        "missing": True,
        "as_of": None,
        "price": None,
        "price_change_1d": None,
        "price_change_1d_pct": None,
        "atm_iv": None,
        "iv_change_1d_pp": None,
        "iv_change_1d_pct": None,
        "max_pain": None,
    }


def _day_change(latest: float | None, previous: float | None) -> tuple[float | None, float | None]:
    if latest is None or previous is None:
        return None, None
    chg = latest - previous
    pct = None if previous == 0 else ((latest / previous) - 1.0) * 100.0
    return chg, pct


def read_oas_daily_snap(
    ticker: str,
    *,
    option_root: Path | None = None,
) -> dict[str, Any]:
    """Card snapshot: last row (+ previous) for price / ATM IV / max pain only.

    Overview and home cards must not pull full OAS history or gate books.
    """
    symbol = str(ticker).strip().upper()
    path = oas_daily_parquet_path(option_root, symbol)
    if not path.is_file():
        return empty_oas_snap(symbol)
    try:
        frame = pd.read_parquet(path, columns=list(_SNAP_COLUMNS))
    except Exception:  # noqa: BLE001 — schema drift / corrupt file → empty card
        try:
            frame = pd.read_parquet(path)
        except Exception:  # noqa: BLE001
            return empty_oas_snap(symbol)
    if frame.empty or "date" not in frame.columns:
        return empty_oas_snap(symbol)
    frame = frame.copy()
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    frame = frame.dropna(subset=["date"]).sort_values("date")
    if frame.empty:
        return empty_oas_snap(symbol)
    tail = frame.tail(2)
    last = tail.iloc[-1]
    prev = tail.iloc[-2] if len(tail) > 1 else None
    price = _json_num(last.get("price"))
    prev_price = _json_num(prev.get("price")) if prev is not None else None
    atm_iv = _json_num(last.get("atm_iv"))
    prev_iv = _json_num(prev.get("atm_iv")) if prev is not None else None
    price_chg, price_pct = _day_change(price, prev_price)
    iv_pp = None
    iv_pct = None
    if atm_iv is not None and prev_iv is not None:
        iv_pp = (atm_iv - prev_iv) * 100.0
        iv_pct = None if prev_iv == 0 else ((atm_iv / prev_iv) - 1.0) * 100.0
    as_of = last["date"].date().isoformat()
    return {
        "ticker": symbol,
        "missing": False,
        "as_of": as_of,
        "price": price,
        "price_change_1d": price_chg,
        "price_change_1d_pct": price_pct,
        "atm_iv": atm_iv,
        "iv_change_1d_pp": iv_pp,
        "iv_change_1d_pct": iv_pct,
        "max_pain": _json_num(last.get("max_pain")),
    }


def read_oas_daily_snaps(
    tickers: list[str],
    *,
    option_root: Path | None = None,
) -> list[dict[str, Any]]:
    root = option_root or default_option_root()
    return [read_oas_daily_snap(ticker, option_root=root) for ticker in tickers]
