# -*- coding: utf-8 -*-
"""把一次全历史回测的权益切成详情页同一套窗口。"""

from __future__ import annotations

from typing import Any

import pandas as pd

from backtest.engine import SimulateResult, summarize_equity
from config import Settings
from metrics.series import range_window_bounds
from strategy.tune_params import TUNE_RANGES

_METRIC_KEYS = ("total_return", "annualized_return", "sharpe", "max_drawdown")


def _finite(value: Any) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in {float("inf"), float("-inf")}:
        return None
    return number


def _empty_window() -> dict[str, Any]:
    return {
        "dates": [],
        "curve": [],
        "metrics": {
            "total_return": 0.0,
            "annualized_return": None,
            "sharpe": None,
            "max_drawdown": 0.0,
        },
    }


def _metrics(equity: list[float], dates: list[str]) -> dict[str, float | None]:
    summary = summarize_equity(pd.Series(equity, dtype=float), pd.Series(dates))
    return {key: _finite(summary.get(key)) for key in _METRIC_KEYS}


def windows_from_simulation(sim: SimulateResult, settings: Settings) -> dict[str, dict[str, Any]]:
    """warmup 之后的权益，按 TUNE_RANGES 各自再归一。曲线是 equity - 1。"""
    start = sim.metrics_start_index
    equity = [float(v) for v in sim.equity[start:]]
    dates = [str(pd.Timestamp(d).date()) for d in sim.dates[start:]]
    if not equity or not dates or len(equity) != len(dates):
        return {code: _empty_window() for code in TUNE_RANGES}
    base = equity[0]
    if base > 0:
        equity = [v / base for v in equity]
    bounds = range_window_bounds(dates, settings)
    out: dict[str, dict[str, Any]] = {}
    for code in TUNE_RANGES:
        pair = bounds.get(code)
        if not pair:
            out[code] = _empty_window()
            continue
        i0 = max(0, int(pair[0]))
        i1 = min(len(equity) - 1, int(pair[1]))
        if i1 < i0:
            out[code] = _empty_window()
            continue
        sl_eq = equity[i0 : i1 + 1]
        sl_dates = dates[i0 : i1 + 1]
        origin = sl_eq[0]
        rebased = [v / origin for v in sl_eq] if origin > 0 else list(sl_eq)
        out[code] = {
            "dates": sl_dates,
            "curve": [v - 1.0 for v in rebased],
            "metrics": _metrics(rebased, sl_dates),
        }
    return out
