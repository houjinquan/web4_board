# -*- coding: utf-8 -*-
"""Strategy1 position backtest: next-open execution, close mark-to-market."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Sequence

import numpy as np
import pandas as pd

POS_MAP = {"flat": 0, "long": 1, "short": -1}


@dataclass
class SimulateResult:
    dates: list[str]
    equity: list[float]
    buy_hold_equity: list[float]
    positions_held: list[int]
    metrics_start_index: int
    open_fallback_count: int
    n_trades: int
    win_rate: float | None
    held_end: int
    trade_returns: list[float] = field(default_factory=list)
    fills: list[dict[str, Any]] = field(default_factory=list)


def _as_float(val) -> float | None:
    if val is None or (isinstance(val, float) and math_isnan(val)):
        return None
    try:
        x = float(val)
    except (TypeError, ValueError):
        return None
    if math_isnan(x):
        return None
    return x


def math_isnan(x: float) -> bool:
    return x != x


def _metrics_start_index(warmup: Sequence[bool]) -> int:
    for i, w in enumerate(warmup):
        if not w:
            return i
    return len(warmup)


def simulate_positions(
    dates: Sequence[str],
    opens: Sequence[float],
    closes: Sequence[float],
    positions: Sequence[str],
    warmup: Sequence[bool],
    *,
    fee_bps: float = 5.0,
    fill_delay_bars: int = 0,
) -> SimulateResult:
    """t 定仓 → t+1 open 成交；反手 turnover=2；缺 open → close。

    ``fill_delay_bars`` 在既有次日开盘之上再推迟 N 根（0=现行；1=信号后第二根开盘）。
    """
    n = len(dates)
    if not (len(opens) == len(closes) == len(positions) == len(warmup) == n):
        raise ValueError("dates/opens/closes/positions/warmup length mismatch")
    delay = max(0, int(fill_delay_bars))
    signal_lag = 1 + delay

    fee = float(fee_bps) / 10_000.0
    equity = 1.0
    equities: list[float] = []
    held = 0
    open_fallback = 0
    n_trades = 0
    trade_returns: list[float] = []
    fills: list[dict[str, Any]] = []
    entry_equity: float | None = None
    held_path: list[int] = []

    close_f = [_as_float(c) for c in closes]
    open_f = [_as_float(o) for o in opens]

    for i in range(n):
        c = close_f[i]
        if c is None or c <= 0:
            equities.append(equity)
            held_path.append(held)
            continue

        o = open_f[i]
        if o is None or o <= 0:
            o = c
            open_fallback += 1

        # Overnight: previous close → today's open (still in old held)
        if i > 0:
            prev_c = close_f[i - 1]
            if prev_c is not None and prev_c > 0 and held != 0:
                equity *= 1.0 + held * (o / prev_c - 1.0)

        # Rebalance at open to lagged signal target
        target = (
            POS_MAP.get(positions[i - signal_lag], 0) if i >= signal_lag else 0
        )
        if target != held:
            turnover = abs(target - held)
            equity *= 1.0 - turnover * fee
            n_trades += int(turnover)
            closed_return = None
            if held != 0 and entry_equity is not None:
                closed_return = equity / entry_equity - 1.0
                trade_returns.append(closed_return)
                entry_equity = None
            if target != 0:
                entry_equity = equity
            held = target
            fills.append(
                {
                    "date": str(pd.Timestamp(dates[i]).date()),
                    "turnover": int(turnover),
                    "closed_return": closed_return,
                }
            )

        # Intraday open → close
        if held != 0 and o > 0:
            equity *= 1.0 + held * (c / o - 1.0)

        equities.append(equity)
        held_path.append(held)

    # buy&hold from metrics start (close-to-close, 0 fee)
    start = _metrics_start_index(warmup)
    bh: list[float] = []
    base = close_f[start] if start < n else None
    for i in range(n):
        if i < start or base is None or base <= 0 or close_f[i] is None:
            bh.append(1.0 if i < start else (bh[-1] if bh else 1.0))
        else:
            bh.append(float(close_f[i]) / float(base))

    wins = [r for r in trade_returns if r > 0]
    win_rate = (len(wins) / len(trade_returns)) if trade_returns else None

    return SimulateResult(
        dates=list(dates),
        equity=equities,
        buy_hold_equity=bh,
        positions_held=held_path,
        metrics_start_index=start,
        open_fallback_count=open_fallback,
        n_trades=n_trades,
        win_rate=win_rate,
        held_end=held,
        trade_returns=trade_returns,
        fills=fills,
    )


def _annualized_return(equity: pd.Series, dates: pd.Series) -> float | None:
    if len(equity) < 2 or float(equity.iloc[0]) <= 0:
        return None
    start = pd.Timestamp(dates.iloc[0])
    end = pd.Timestamp(dates.iloc[-1])
    years = max((end - start).days / 365.25, 1 / 365.25)
    total = float(equity.iloc[-1] / equity.iloc[0])
    if total <= 0:
        return None
    return total ** (1.0 / years) - 1.0


def _max_drawdown(equity: pd.Series) -> float:
    if equity.empty:
        return 0.0
    peak = equity.cummax()
    dd = equity / peak - 1.0
    return float(dd.min())


def _sharpe_rf0(equity: pd.Series) -> float | None:
    if len(equity) < 3:
        return None
    rets = equity.pct_change().dropna()
    if rets.empty or float(rets.std(ddof=1)) == 0.0:
        return None
    return float(rets.mean() / rets.std(ddof=1) * np.sqrt(252.0))


def summarize_equity(
    equity: pd.Series,
    dates: pd.Series,
    *,
    buy_hold_equity: pd.Series | None = None,
    n_trades: int = 0,
    win_rate: float | None = None,
    open_fallback_count: int = 0,
    open_position: int = 0,
) -> dict[str, Any]:
    if len(equity) == 0:
        return {
            "start": None,
            "end": None,
            "n_days": 0,
            "total_return": 0.0,
            "annualized_return": None,
            "sharpe": None,
            "max_drawdown": 0.0,
            "buy_hold_total_return": None,
            "buy_hold_annualized_return": None,
            "buy_hold_max_drawdown": None,
            "n_trades": n_trades,
            "win_rate": win_rate,
            "open_fallback_count": open_fallback_count,
            "open_position": open_position,
        }

    # Rebase to 1.0 at start for returns
    base = float(equity.iloc[0])
    eq = equity / base if base > 0 else equity
    total = float(eq.iloc[-1] / eq.iloc[0] - 1.0) if float(eq.iloc[0]) else 0.0
    out: dict[str, Any] = {
        "start": str(pd.Timestamp(dates.iloc[0]).date()),
        "end": str(pd.Timestamp(dates.iloc[-1]).date()),
        "n_days": int(len(eq)),
        "total_return": total,
        "annualized_return": _annualized_return(eq, dates),
        "sharpe": _sharpe_rf0(eq),
        "max_drawdown": _max_drawdown(eq),
        "n_trades": n_trades,
        "win_rate": win_rate,
        "open_fallback_count": open_fallback_count,
        "open_position": open_position,
    }
    if buy_hold_equity is not None and len(buy_hold_equity) == len(equity):
        bh0 = float(buy_hold_equity.iloc[0])
        bh = buy_hold_equity / bh0 if bh0 > 0 else buy_hold_equity
        out["buy_hold_total_return"] = float(bh.iloc[-1] / bh.iloc[0] - 1.0)
        out["buy_hold_annualized_return"] = _annualized_return(bh, dates)
        out["buy_hold_max_drawdown"] = _max_drawdown(bh)
    else:
        out["buy_hold_total_return"] = None
        out["buy_hold_annualized_return"] = None
        out["buy_hold_max_drawdown"] = None
    return out


def result_to_summary(sim: SimulateResult) -> dict[str, Any]:
    start = sim.metrics_start_index
    if start >= len(sim.equity):
        return summarize_equity(
            pd.Series(dtype=float),
            pd.Series(dtype=object),
            n_trades=sim.n_trades,
            win_rate=sim.win_rate,
            open_fallback_count=sim.open_fallback_count,
            open_position=sim.held_end,
        )
    eq = pd.Series(sim.equity[start:], dtype=float)
    # rebase so metrics start at 1.0
    if float(eq.iloc[0]) > 0:
        eq = eq / float(eq.iloc[0])
    bh = pd.Series(sim.buy_hold_equity[start:], dtype=float)
    if float(bh.iloc[0]) > 0:
        bh = bh / float(bh.iloc[0])
    dates = pd.Series(sim.dates[start:])
    return summarize_equity(
        eq,
        dates,
        buy_hold_equity=bh,
        n_trades=sim.n_trades,
        win_rate=sim.win_rate,
        open_fallback_count=sim.open_fallback_count,
        open_position=sim.held_end,
    )
