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
