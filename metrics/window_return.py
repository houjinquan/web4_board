# -*- coding: utf-8 -*-
"""区间收益率：窗口内第一笔开仓或反向才全仓进场，收盘对收盘，单边万分之 2。"""

from __future__ import annotations

from typing import Any, Sequence

import pandas as pd

from backtest.engine import (
    POS_MAP,
    _annualized_return,
    _max_drawdown,
    _sharpe_rf0,
    simulate_positions,
)

FEE_BPS = 2.0
NEXT_OPEN_FEE_BPS = 5.0


def _fee_rate(fee_bps: float) -> float:
    return float(fee_bps) / 10_000.0


def _as_float(val: Any) -> float | None:
    if val is None:
        return None
    try:
        number = float(val)
    except (TypeError, ValueError):
        return None
    if number != number or number <= 0:
        return None
    return number


def _align(values: Sequence[Any] | None, n: int) -> list[Any]:
    out = list(values or [])
    if len(out) < n:
        out.extend([None] * (n - len(out)))
    return out[:n]


def _narrative_has_substance(narrative: Any) -> bool:
    if narrative is None:
        return False
    text = str(narrative).strip()
    return text not in {"", "none"}


def merge_narrative_display_rows(
    trades: Sequence[dict[str, Any]],
    dates: Sequence[str],
    narratives: Sequence[Any],
    *,
    occupied_by: str = "date",
) -> list[dict[str, Any]]:
    """Union fill rows with substantive-narrative days for the left trades table.

    Does not change equity simulation. ``occupied_by`` is ``date`` (same-day
    books like P_V_LINK) or ``signal_date`` (next-open books like OAS).
    """
    occupied: set[str] = set()
    for row in trades:
        if occupied_by == "signal_date":
            key = row.get("signal_date") or ""
        else:
            key = row.get("date") or ""
        if key:
            occupied.add(str(key))

    out: list[dict[str, Any]] = [dict(row) for row in trades]
    day_list = [str(d) for d in dates]
    narr_list = _align(narratives, len(day_list))
    for day, raw in zip(day_list, narr_list):
        if not _narrative_has_substance(raw):
            continue
        if day in occupied:
            continue
        out.append(
            {
                "date": day,
                "narrative": str(raw),
                "side": "",
                "action": "",
                "position": "",
            }
        )
    out.sort(key=lambda row: str(row.get("date") or ""))
    return out


def _metrics(equity_points: list[float], dates: list[str]) -> dict[str, float | None]:
    """权益从窗口起点的 1 起算，首日手续费计入总收益和回撤。"""
    if not equity_points:
        return {
            "total_return": 0.0,
            "annualized_return": None,
            "sharpe": None,
            "max_drawdown": 0.0,
        }
    equity = pd.Series([1.0, *equity_points], dtype=float)
    dated = pd.Series([dates[0], *dates]) if dates else pd.Series(dtype=object)
    return {
        "total_return": float(equity.iloc[-1] - 1.0),
        "annualized_return": _annualized_return(equity, dated),
        "sharpe": _sharpe_rf0(equity),
        "max_drawdown": _max_drawdown(equity),
    }


def _win_rate(closed: list[float]) -> float | None:
    if not closed:
        return None
    return sum(1 for value in closed if value > 0) / len(closed)


def _buy_hold_curve(closes: list[float | None]) -> list[float | None]:
    """与策略 curve 同长：首笔正收盘起算累计收益率（价比 − 1），此前为 None。"""
    n = len(closes)
    out: list[float | None] = [None] * n
    start = next((i for i, close in enumerate(closes) if close is not None and close > 0), None)
    if start is None:
        return out
    base = float(closes[start])
    last = 0.0
    for i in range(start, n):
        close = closes[i]
        if close is None or close <= 0:
            out[i] = last
        else:
            last = float(close) / base - 1.0
            out[i] = last
    return out


def _buy_hold_metrics(closes: list[float | None], dates: list[str]) -> dict[str, float | None]:
    """窗口内第一笔正收盘为 1，之后缺失收盘沿用上一档。手续费为 0。"""
    empty: dict[str, float | None] = {
        "buy_hold_total_return": None,
        "buy_hold_annualized_return": None,
        "buy_hold_max_drawdown": None,
    }
    start = next((i for i, close in enumerate(closes) if close is not None and close > 0), None)
    if start is None:
        return empty
    base = float(closes[start])
    levels: list[float] = []
    last = 1.0
    for close in closes[start:]:
        if close is None or close <= 0:
            levels.append(last)
        else:
            last = float(close) / base
            levels.append(last)
    series = pd.Series(levels, dtype=float)
    dated = pd.Series(dates[start:])
    origin = float(series.iloc[0])
    total = float(series.iloc[-1] / origin - 1.0) if origin else None
    return {
        "buy_hold_total_return": total,
        "buy_hold_annualized_return": _annualized_return(series, dated),
        "buy_hold_max_drawdown": _max_drawdown(series),
    }


def _apply_fill(
    equity: float,
    held: int,
    target: int,
    entry_equity: float | None,
    fee: float,
) -> tuple[float, int, float | None, int, float | None]:
    """先扣换手费，再记已平仓收益。反手的换手是 2，只产生一笔平仓收益。"""
    turnover = abs(target - held)
    equity *= 1.0 - turnover * fee
    closed: float | None = None
    if held != 0 and entry_equity is not None:
        closed = equity / entry_equity - 1.0
        entry_equity = None
    if target != 0:
        entry_equity = equity
    return equity, target, entry_equity, turnover, closed


COMPARE_METRIC_KEYS = (
    "total_return",
    "annualized_return",
    "sharpe",
    "max_drawdown",
    "buy_hold_total_return",
    "buy_hold_annualized_return",
    "buy_hold_max_drawdown",
    "n_trades",
    "win_rate",
)


def window_metrics(packed: dict, range_code: str) -> dict[str, float | None] | None:
    """只留下对比表要的指标。缺窗口时返回 None。"""
    block = (packed or {}).get(range_code) or {}
    metrics = block.get("metrics") if isinstance(block, dict) else None
    if not isinstance(metrics, dict):
        return None
    return {key: metrics.get(key) for key in COMPARE_METRIC_KEYS}


def _with_trade_stats(
    metrics: dict[str, float | None],
    closes: list[float | None],
    dates: list[str],
    n_trades: int,
    closed: list[float],
) -> dict[str, Any]:
    out: dict[str, Any] = dict(metrics)
    out["n_trades"] = n_trades
    out["win_rate"] = _win_rate(closed)
    out.update(_buy_hold_metrics(closes, dates))
    return out


def _action(marker: dict[str, Any]) -> str:
    kind = str(marker.get("kind") or "")
    if kind in {"open", "reverse"}:
        return kind
    if kind == "close":
        if marker.get("side") == "sell" and marker.get("long_op") == "stop":
            return "stop"
        if marker.get("side") == "buy" and marker.get("short_op") == "stop":
            return "stop"
        return "close"
    return kind or "close"


def _signed_side(side: Any) -> int:
    return 1 if side == "buy" else -1


def simulate_marker_window(
    dates: Sequence[str],
    closes: Sequence[Any],
    markers: Sequence[dict[str, Any]],
    *,
    fee_bps: float = FEE_BPS,
) -> dict[str, Any]:
    """按 marker 重放一本账。窗口开始前的仓位忽略，平仓在进场前不建仓。

    信号日先结算旧仓的收盘涨跌，再按换手扣费。开仓或平仓换手为 1，反手为 2。
    新仓从该日收盘吃到下一日收盘。
    """
    day_list = [str(d) for d in dates]
    close_list = [_as_float(v) for v in _align(closes, len(day_list))]
    by_date: dict[str, dict[str, Any]] = {}
    for marker in markers:
        raw_date = marker.get("date")
        if raw_date is None:
            continue
        by_date[str(raw_date)] = marker

    fee = _fee_rate(fee_bps)
    equity = 1.0
    held = 0
    entered = False
    entry_equity: float | None = None
    n_trades = 0
    closed_returns: list[float] = []
    curve: list[float] = []
    position_weights: list[float] = []
    trades: list[dict[str, str]] = []

    for i, day in enumerate(day_list):
        close = close_list[i]
        prev = close_list[i - 1] if i else None
        if i > 0 and held != 0 and prev is not None and close is not None:
            equity *= 1.0 + held * (close / prev - 1.0)

        marker = by_date.get(day)
        target = held
        if marker is not None:
            kind = str(marker.get("kind") or "")
            if not entered:
                if kind in {"open", "reverse"}:
                    entered = True
                    target = _signed_side(marker.get("side"))
            elif kind == "close":
                target = 0
            elif kind in {"open", "reverse"}:
                target = _signed_side(marker.get("side"))

        if target != held:
            equity, held, entry_equity, turnover, closed = _apply_fill(
                equity, held, target, entry_equity, fee
            )
            n_trades += turnover
            if closed is not None:
                closed_returns.append(closed)
            position = "long" if target == 1 else "short" if target == -1 else "flat"
            trades.append(
                {
                    "date": day,
                    "narrative": str((marker or {}).get("narrative") or ""),
                    "side": str((marker or {}).get("side") or ""),
                    "action": _action(marker or {}),
                    "position": position,
                }
            )
        curve.append(equity - 1.0)
        position_weights.append(float(held))

    return {
        "curve": curve,
        "position": position_weights,
        "buy_hold_curve": _buy_hold_curve(close_list),
        "metrics": _with_trade_stats(
            _metrics([1.0 + v for v in curve], day_list),
            close_list,
            day_list,
            n_trades,
            closed_returns,
        ),
        "trades": trades,
    }


def _signal_target(signal: Any) -> int:
    if signal == "LONG_BIAS":
        return 1
    if signal == "SHORT_BIAS":
        return -1
    return 0


def _optional_score(val: Any) -> float | None:
    if val is None:
        return None
    try:
        number = float(val)
    except (TypeError, ValueError):
        return None
    if number != number:
        return None
    return number


def simulate_signal_window(
    dates: Sequence[str],
    closes: Sequence[Any],
    signals: Sequence[Any],
    patterns: Sequence[Any],
    scores: Sequence[Any],
    reasons: Sequence[Any],
    *,
    fee_bps: float = FEE_BPS,
) -> dict[str, Any]:
    """期权日信号。LONG_BIAS=+1，SHORT_BIAS=-1，FLAT 与 WAIT_VOL=0。

    窗口内第一笔多空信号才进场。只有仓位变化才写入 trades。
    """
    day_list = [str(d) for d in dates]
    n = len(day_list)
    close_list = [_as_float(v) for v in _align(closes, n)]
    signal_list = _align(signals, n)
    pattern_list = _align(patterns, n)
    score_list = _align(scores, n)
    reason_list = _align(reasons, n)

    fee = _fee_rate(fee_bps)
    equity = 1.0
    held = 0
    entered = False
    entry_equity: float | None = None
    n_trades = 0
    closed_returns: list[float] = []
    curve: list[float] = []
    position_weights: list[float] = []
    trades: list[dict[str, Any]] = []

    for i, day in enumerate(day_list):
        close = close_list[i]
        prev = close_list[i - 1] if i else None
        if i > 0 and held != 0 and prev is not None and close is not None:
            equity *= 1.0 + held * (close / prev - 1.0)

        raw = _signal_target(signal_list[i])
        target = held
        if not entered:
            if raw != 0:
                entered = True
                target = raw
        else:
            target = raw

        if target != held:
            equity, held, entry_equity, turnover, closed = _apply_fill(
                equity, held, target, entry_equity, fee
            )
            n_trades += turnover
            if closed is not None:
                closed_returns.append(closed)
            trades.append(
                {
                    "date": day,
                    "signal": "" if signal_list[i] is None else str(signal_list[i]),
                    "patterns": "" if pattern_list[i] is None else str(pattern_list[i]),
                    "score": _optional_score(score_list[i]),
                    "reason": "" if reason_list[i] is None else str(reason_list[i]),
                }
            )
        curve.append(equity - 1.0)
        position_weights.append(float(held))

    return {
        "curve": curve,
        "position": position_weights,
        "buy_hold_curve": _buy_hold_curve(close_list),
        "metrics": _with_trade_stats(
            _metrics([1.0 + v for v in curve], day_list),
            close_list,
            day_list,
            n_trades,
            closed_returns,
        ),
        "trades": trades,
    }


def _window_bounds(
    n: int,
    range_windows: dict[str, Sequence[int]] | None,
    range_code: str,
) -> dict[str, tuple[int, int]]:
    source = dict(range_windows or {})
    if not source and n > 0:
        source = {range_code: [0, n - 1]}
    out: dict[str, tuple[int, int]] = {}
    for key, bounds in source.items():
        if not isinstance(bounds, (list, tuple)) or len(bounds) < 2 or n <= 0:
            continue
        start = max(0, int(bounds[0]))
        end = min(n - 1, int(bounds[1]))
        if end < start:
            continue
        out[str(key)] = (start, end)
    return out


def shares_before(fills: Sequence[dict[str, Any]], day: str) -> tuple[float, int]:
    """窗口左端之前仍持有的股数和带符号单位数。"""
    shares = 0.0
    units = 0
    for fill in sorted(fills, key=lambda item: str(item.get("date"))):
        if str(fill.get("date")) >= day:
            break
        kind = str(fill.get("kind") or "")
        side = str(fill.get("side") or "")
        delta = float(fill.get("shares") or 0.0)
        units = int(fill.get("units_after") or 0)
        if kind in {"open", "add"}:
            shares += delta if side == "buy" else -delta
        else:
            shares = 0.0
    return shares, units


def simulate_fill_window(
    dates: Sequence[str],
    opens: Sequence[Any],
    highs: Sequence[Any],
    lows: Sequence[Any],
    closes: Sequence[Any],
    fills: Sequence[dict[str, Any]],
    *,
    fee_bps: float = FEE_BPS,
    start_shares: float = 0.0,
    start_units: int = 0,
) -> dict[str, Any]:
    """按成交价重放海龟。旧仓走到成交价，扣名义金额手续费，新仓再走到今收。"""
    del highs, lows
    dates = list(dates)
    opens = list(opens)
    closes = list(closes)
    day_list = [str(d) for d in dates]
    n = len(day_list)
    open_list = [_as_float(v) for v in _align(opens, n)]
    close_list = [_as_float(v) for v in _align(closes, n)]
    grouped: dict[str, list[dict[str, Any]]] = {}
    for fill in fills:
        grouped.setdefault(str(fill.get("date")), []).append(fill)
    fee = _fee_rate(fee_bps)
    equity = 1.0
    shares = float(start_shares)
    units = int(start_units)
    entry_equity: float | None = equity if shares else None
    n_trades = 0
    closed_returns: list[float] = []
    curve: list[float] = []
    position: list[float] = []
    trades: list[dict[str, Any]] = []
    prev_close: float | None = None

    for i, day in enumerate(day_list):
        close = close_list[i]
        open_ = open_list[i]
        cursor = prev_close if prev_close is not None else open_
        if close is None or cursor is None or equity <= 0:
            curve.append(0.0 if not curve else curve[-1])
            position.append(0.0)
            if close is not None:
                prev_close = close
            continue
        for fill in grouped.get(day, []):
            price = float(fill["price"])
            equity += shares * (price - cursor)
            kind = str(fill.get("kind") or "")
            side = str(fill.get("side") or "")
            sign = 1.0 if side == "buy" else -1.0
            delta = float(fill.get("shares") or 0.0)
            new_units = int(fill.get("units_after") or 0)
            new_shares = shares + sign * delta if kind in {"open", "add"} else 0.0
            if kind == "open":
                entry_equity = equity
            equity -= abs(new_shares - shares) * price * fee
            turnover = abs(new_units - units)
            n_trades += turnover
            if new_units == 0 and entry_equity not in (None, 0):
                closed_returns.append(equity / entry_equity - 1.0)
                entry_equity = None
            shares = new_shares
            units = new_units
            cursor = price
            position_name = "long" if units > 0 else "short" if units < 0 else "flat"
            trades.append({
                "date": day,
                "narrative": "",
                "side": side,
                "action": kind,
                "position": position_name,
                "units": abs(units),
            })
        equity += shares * (close - cursor)
        curve.append(equity - 1.0)
        position.append(shares * close / equity if equity else 0.0)
        prev_close = close

    return {
        "curve": curve,
        "position": position,
        "buy_hold_curve": _buy_hold_curve(close_list),
        "metrics": _with_trade_stats(
            _metrics([1.0 + v for v in curve], day_list),
            close_list,
            day_list,
            n_trades,
            closed_returns,
        ),
        "trades": trades,
    }


def build_fill_windows(
    dates: Sequence[str],
    opens: Sequence[Any],
    highs: Sequence[Any],
    lows: Sequence[Any],
    closes: Sequence[Any],
    fills: Sequence[dict[str, Any]],
    range_windows: dict[str, Sequence[int]] | None,
    range_code: str,
    *,
    fee_bps: float = FEE_BPS,
    carried_shares: float = 0.0,
    carried_units: int = 0,
) -> dict[str, dict[str, Any]]:
    """每个区间按钮各重放一条海龟曲线。窗口开始前已持有的仓位继续计权重。"""
    day_list = [str(d) for d in dates]
    n = len(day_list)
    open_list = _align(opens, n)
    high_list = _align(highs, n)
    low_list = _align(lows, n)
    close_list = _align(closes, n)
    packed: dict[str, dict[str, Any]] = {}
    for key, (start, end) in _window_bounds(n, range_windows, range_code).items():
        sl = slice(start, end + 1)
        window_dates = day_list[sl]
        date_set = set(window_dates)
        window_fills = [fill for fill in fills if str(fill.get("date")) in date_set]
        if start == 0:
            seed_shares, seed_units = float(carried_shares), int(carried_units)
        else:
            seed_shares, seed_units = shares_before(fills, window_dates[0])
        packed[key] = simulate_fill_window(
            window_dates,
            open_list[sl],
            high_list[sl],
            low_list[sl],
            close_list[sl],
            window_fills,
            fee_bps=fee_bps,
            start_shares=seed_shares,
            start_units=seed_units,
        )
    return packed


def build_marker_windows(
    dates: Sequence[str],
    closes: Sequence[Any],
    markers: Sequence[dict[str, Any]],
    range_windows: dict[str, Sequence[int]] | None,
    range_code: str,
    *,
    fee_bps: float = FEE_BPS,
    narratives: Sequence[Any] | None = None,
) -> dict[str, dict[str, Any]]:
    """每个区间按钮各算一条曲线。没有 range_windows 时，整段序列当作 range_code。"""
    day_list = [str(d) for d in dates]
    close_list = _align(closes, len(day_list))
    narr_list = _align(narratives, len(day_list)) if narratives is not None else None
    packed: dict[str, dict[str, Any]] = {}
    for key, (start, end) in _window_bounds(len(day_list), range_windows, range_code).items():
        sl = slice(start, end + 1)
        window_dates = day_list[sl]
        date_set = set(window_dates)
        window_markers = [m for m in markers if str(m.get("date")) in date_set]
        packed[key] = simulate_marker_window(
            window_dates,
            close_list[sl],
            window_markers,
            fee_bps=fee_bps,
        )
        if narr_list is not None:
            packed[key]["trades"] = merge_narrative_display_rows(
                packed[key].get("trades") or [],
                window_dates,
                narr_list[sl],
                occupied_by="date",
            )
    return packed


def _side_action(prev: int, new: int) -> tuple[str, str]:
    return {
        (0, 1): ("buy", "open"),
        (0, -1): ("sell", "open"),
        (1, 0): ("sell", "close"),
        (-1, 0): ("buy", "close"),
        (1, -1): ("sell", "reverse"),
        (-1, 1): ("buy", "reverse"),
    }.get((prev, new), ("", ""))


def _position_name(held: int) -> str:
    if held > 0:
        return "long"
    if held < 0:
        return "short"
    return "flat"


def _trades_from_next_open_sim(
    sim,
    day_list: list[str],
    positions: list[str],
    narratives: list[Any] | None,
) -> list[dict[str, Any]]:
    """Fills are on the **Execution day**; narrative comes from the prior **Signal day**."""
    index_of = {day: i for i, day in enumerate(day_list)}
    trades: list[dict[str, Any]] = []
    for fill in sim.fills:
        day = str(fill.get("date") or "")
        i = index_of.get(day)
        if i is None or i <= 0:
            continue
        prev = int(sim.positions_held[i - 1]) if i - 1 < len(sim.positions_held) else 0
        new = POS_MAP.get(positions[i - 1], 0) if i - 1 < len(positions) else 0
        side, action = _side_action(prev, new)
        signal_day = day_list[i - 1]
        narrative = ""
        if narratives is not None and i - 1 < len(narratives) and narratives[i - 1] is not None:
            narrative = str(narratives[i - 1])
        row: dict[str, Any] = {
            "date": day,
            "signal_date": signal_day,
            "narrative": narrative,
            "side": side,
            "action": action,
            "position": _position_name(new),
        }
        if fill.get("closed_return") is not None:
            row["closed_return"] = fill["closed_return"]
        trades.append(row)
    return trades


def build_position_windows(
    dates: Sequence[str],
    opens: Sequence[Any],
    closes: Sequence[Any],
    positions: Sequence[Any],
    warmup: Sequence[Any],
    range_windows: dict[str, Sequence[int]] | None,
    range_code: str,
    *,
    fee_bps: float = NEXT_OPEN_FEE_BPS,
    narratives: Sequence[Any] | None = None,
) -> dict[str, dict[str, Any]]:
    """P_V_LINK board returns: one next-open sim, then **Return window** slices with carry."""
    day_list = [str(d) for d in dates]
    n = len(day_list)
    open_list = _align(opens, n)
    close_list = _align(closes, n)
    pos_list = [
        p if p in {"flat", "long", "short"} else "flat" for p in _align(positions, n)
    ]
    warm_list = [bool(w) if w is not None else False for w in _align(warmup, n)]
    narr_list = _align(narratives, n) if narratives is not None else None
    sim = simulate_positions(
        day_list,
        open_list,
        close_list,
        pos_list,
        warm_list,
        fee_bps=fee_bps,
    )
    all_trades = _trades_from_next_open_sim(sim, day_list, pos_list, narr_list)
    packed: dict[str, dict[str, Any]] = {}
    for key, (start, end) in _window_bounds(n, range_windows, range_code).items():
        window_dates = day_list[start : end + 1]
        equity = [float(v) for v in sim.equity[start : end + 1]]
        origin = equity[0] if equity and equity[0] > 0 else 1.0
        levels = [v / origin for v in equity] if origin else list(equity)
        curve = [v - 1.0 for v in levels]
        held = [float(v) for v in sim.positions_held[start : end + 1]]
        date_set = set(window_dates)
        window_trades = [dict(row) for row in all_trades if str(row.get("date")) in date_set]
        closed = [
            float(row["closed_return"])
            for row in window_trades
            if row.get("closed_return") is not None
        ]
        n_trades = sum(
            int(fill.get("turnover") or 0)
            for fill in sim.fills
            if str(fill.get("date")) in date_set
        )
        display = [
            {
                "date": str(row.get("date") or ""),
                "signal_date": str(row.get("signal_date") or ""),
                "narrative": str(row.get("narrative") or ""),
                "side": str(row.get("side") or ""),
                "action": str(row.get("action") or ""),
                "position": str(row.get("position") or ""),
            }
            for row in window_trades
        ]
        if narr_list is not None:
            display = merge_narrative_display_rows(
                display,
                window_dates,
                narr_list[start : end + 1],
                occupied_by="signal_date",
            )
        window_closes = close_list[start : end + 1]
        packed[key] = {
            "curve": curve,
            "position": held,
            "buy_hold_curve": _buy_hold_curve(window_closes),
            "metrics": _with_trade_stats(
                _metrics(levels, window_dates),
                window_closes,
                window_dates,
                n_trades,
                closed,
            ),
            "trades": display,
        }
    return packed


def _sleeve_buy_hold_curve(
    index_closes: Sequence[Any],
    brk_closes: Sequence[Any],
    sleeve: Sequence[Any],
) -> list[float | None]:
    """Buy-hold using each day's sleeve asset (index / brk); cash days carry the level."""
    n = len(sleeve)
    index_list = _align(index_closes, n)
    brk_list = _align(brk_closes, n)
    out: list[float | None] = [None] * n
    level = 1.0
    started = False
    prev_px: float | None = None
    prev_sleeve: str | None = None
    for i in range(n):
        name = str(sleeve[i] or "cash")
        if name == "index":
            px = _as_float(index_list[i])
        elif name == "brk":
            px = _as_float(brk_list[i])
        else:
            px = None
        if px is not None and prev_px is not None and prev_sleeve == name and prev_px > 0:
            level *= px / prev_px
            started = True
        if px is not None:
            prev_px = px
            prev_sleeve = name
        else:
            prev_px = None
            prev_sleeve = name if name == "cash" else prev_sleeve
        out[i] = (level - 1.0) if started else None
    return out


def build_stored_equity_windows(
    dates: Sequence[str],
    equity: Sequence[Any],
    sleeve: Sequence[Any],
    closes: Sequence[Any],
    trades: Sequence[dict[str, Any]],
    range_windows: dict[str, Sequence[int]] | None,
    range_code: str,
    *,
    alt_closes: Sequence[Any] | None = None,
) -> dict[str, dict[str, Any]]:
    """Replay a precomputed two-leg equity curve. Fees are already in the curve."""
    day_list = [str(d) for d in dates]
    n = len(day_list)
    equity_list = _align(equity, n)
    sleeve_list = _align(sleeve, n)
    close_list = _align(closes, n)
    brk_list = _align(alt_closes, n) if alt_closes is not None else [None] * n
    packed: dict[str, dict[str, Any]] = {}
    for key, (start, end) in _window_bounds(n, range_windows, range_code).items():
        window_dates = day_list[start : end + 1]
        window_equity = equity_list[start : end + 1]
        base = next(
            (float(value) for value in window_equity if _as_float(value) is not None),
            None,
        )
        levels: list[float] = []
        last = 1.0
        for value in window_equity:
            number = _as_float(value)
            if base is None or number is None:
                levels.append(last)
            else:
                last = number / base
                levels.append(last)
        curve = [level - 1.0 for level in levels]
        lo = window_dates[0] if window_dates else ""
        hi = window_dates[-1] if window_dates else ""
        window_trades = [
            row
            for row in trades
            if lo < str(row.get("date")) <= hi
        ]
        closed = [
            float(row["closed_return"])
            for row in window_trades
            if row.get("closed_return") is not None
        ]
        display = [
            {
                "date": str(row.get("date") or ""),
                "narrative": str(row.get("narrative") or ""),
                "side": str(row.get("side") or ""),
                "action": str(row.get("action") or ""),
                "position": str(row.get("position") or ""),
            }
            for row in window_trades
        ]
        position = [
            1.0
            if sleeve_list[i] in {"index", "main"}
            else (-1.0 if sleeve_list[i] == "inverse" else 0.0)
            for i in range(start, end + 1)
        ]
        window_sleeve = sleeve_list[start : end + 1]
        window_index = close_list[start : end + 1]
        window_brk = brk_list[start : end + 1]
        if any(str(s) == "brk" for s in window_sleeve) and any(
            _as_float(v) is not None for v in window_brk
        ):
            buy_hold_curve = _sleeve_buy_hold_curve(window_index, window_brk, window_sleeve)
            bh_closes = [
                _as_float(window_index[i])
                if str(window_sleeve[i]) == "index"
                else _as_float(window_brk[i])
                if str(window_sleeve[i]) == "brk"
                else None
                for i in range(len(window_dates))
            ]
        else:
            buy_hold_curve = _buy_hold_curve(window_index)
            bh_closes = window_index
        packed[key] = {
            "curve": curve,
            "position": position,
            "buy_hold_curve": buy_hold_curve,
            "metrics": _with_trade_stats(
                _metrics(levels, window_dates),
                bh_closes,
                window_dates,
                len(window_trades),
                closed,
            ),
            "trades": display,
        }
    return packed


def build_signal_windows(
    dates: Sequence[str],
    closes: Sequence[Any],
    signals: Sequence[Any],
    patterns: Sequence[Any],
    scores: Sequence[Any],
    reasons: Sequence[Any],
    range_windows: dict[str, Sequence[int]] | None,
    range_code: str,
    *,
    fee_bps: float = FEE_BPS,
) -> dict[str, dict[str, Any]]:
    """每个区间按钮各算一条期权信号曲线。"""
    day_list = [str(d) for d in dates]
    n = len(day_list)
    close_list = _align(closes, n)
    signal_list = _align(signals, n)
    pattern_list = _align(patterns, n)
    score_list = _align(scores, n)
    reason_list = _align(reasons, n)
    packed: dict[str, dict[str, Any]] = {}
    for key, (start, end) in _window_bounds(n, range_windows, range_code).items():
        sl = slice(start, end + 1)
        packed[key] = simulate_signal_window(
            day_list[sl],
            close_list[sl],
            signal_list[sl],
            pattern_list[sl],
            score_list[sl],
            reason_list[sl],
            fee_bps=fee_bps,
        )
    return packed
