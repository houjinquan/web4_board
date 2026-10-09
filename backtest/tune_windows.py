# -*- coding: utf-8 -*-
"""把一次全历史回测的权益切成详情页同一套窗口。"""

from __future__ import annotations

from typing import Any

import pandas as pd

from backtest.engine import SimulateResult, summarize_equity
from config import Settings
from metrics.series import range_window_bounds
from strategy.tune_params import TUNE_RANGES

_METRIC_KEYS = (
    "total_return",
    "annualized_return",
    "sharpe",
    "max_drawdown",
    "buy_hold_total_return",
    "buy_hold_annualized_return",
    "buy_hold_max_drawdown",
    "win_rate",
)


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
            "buy_hold_total_return": None,
            "buy_hold_annualized_return": None,
            "buy_hold_max_drawdown": None,
            "n_trades": 0,
            "win_rate": None,
        },
    }


def _win_rate(closed: list[float]) -> float | None:
    if not closed:
        return None
    return sum(1 for value in closed if value > 0) / len(closed)


def _metrics(
    equity: list[float],
    dates: list[str],
    buy_hold: list[float] | None,
    n_trades: int,
    win_rate: float | None,
) -> dict[str, float | int | None]:
    bh = None
    if buy_hold is not None and len(buy_hold) == len(equity):
        bh = pd.Series(buy_hold, dtype=float)
    summary = summarize_equity(
        pd.Series(equity, dtype=float),
        pd.Series(dates),
        buy_hold_equity=bh,
        n_trades=n_trades,
        win_rate=win_rate,
    )
    out: dict[str, float | int | None] = {key: _finite(summary.get(key)) for key in _METRIC_KEYS}
    out["n_trades"] = int(n_trades)
    return out


def windows_from_simulation(sim: SimulateResult, settings: Settings) -> dict[str, dict[str, Any]]:
    """warmup 之后的权益，按 TUNE_RANGES 各自再归一。曲线是 equity - 1。"""
    start = sim.metrics_start_index
    equity = [float(v) for v in sim.equity[start:]]
    buy_hold = [float(v) for v in sim.buy_hold_equity[start:]]
    dates = [str(pd.Timestamp(d).date()) for d in sim.dates[start:]]
    if not equity or not dates or len(equity) != len(dates):
        return {code: _empty_window() for code in TUNE_RANGES}
    if len(buy_hold) != len(equity):
        buy_hold = []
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
        sl_bh = buy_hold[i0 : i1 + 1] if buy_hold else None
        origin = sl_eq[0]
        rebased = [v / origin for v in sl_eq] if origin > 0 else list(sl_eq)
        date_set = set(sl_dates)
        closed = [
            float(fill["closed_return"])
            for fill in sim.fills
            if fill.get("date") in date_set and fill.get("closed_return") is not None
        ]
        n_trades = sum(
            int(fill.get("turnover") or 0)
            for fill in sim.fills
            if fill.get("date") in date_set
        )
        out[code] = {
            "dates": sl_dates,
            "curve": [v - 1.0 for v in rebased],
            "metrics": _metrics(rebased, sl_dates, sl_bh, n_trades, _win_rate(closed)),
        }
    return out
