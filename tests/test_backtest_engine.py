# -*- coding: utf-8 -*-
from __future__ import annotations

import math

import pandas as pd
import pytest

from backtest.engine import (
    POS_MAP,
    simulate_positions,
    summarize_equity,
)


def _dates(n: int) -> list[str]:
    return [f"2020-01-{i:02d}" for i in range(1, n + 1)]


def test_reverse_fill_counts_turnover_two():
    dates = ["2020-01-02", "2020-01-03", "2020-01-06"]
    opens = [100.0, 100.0, 100.0]
    closes = [100.0, 100.0, 90.0]
    positions = ["long", "short", "short"]
    warmup = [False, False, False]
    result = simulate_positions(dates, opens, closes, positions, warmup, fee_bps=0.0)
    assert result.fills[0]["turnover"] == 1
    assert result.fills[0]["closed_return"] is None
    assert result.fills[1]["turnover"] == 2
    assert result.fills[1]["closed_return"] is not None
    assert result.n_trades == 3


def test_pos_map():
    assert POS_MAP == {"flat": 0, "long": 1, "short": -1}


def test_signal_lags_to_next_open_long():
    """Day0 signal long → trade at day1 open; earn open→close on day1."""
    dates = _dates(3)
    # day0 close 100; day1 open 100 close 110 → +10% after 5bps entry
    opens = [100.0, 100.0, 110.0]
    closes = [100.0, 110.0, 110.0]
    positions = ["long", "long", "flat"]
    warmup = [False, False, False]

    result = simulate_positions(
        dates, opens, closes, positions, warmup, fee_bps=5.0
    )
    # day0: flat, equity 1
    assert result.equity[0] == pytest.approx(1.0)
    # day1 open: enter long, fee 5bps, then 100→110
    expected_d1 = (1.0 * (1 - 5 / 10_000)) * (110.0 / 100.0)
    assert result.equity[1] == pytest.approx(expected_d1)
    assert result.open_fallback_count == 0
    assert result.n_trades >= 1


def test_reverse_charges_two_fees():
    dates = _dates(3)
    opens = [100.0, 100.0, 100.0]
    closes = [100.0, 100.0, 100.0]
    # signal long on d0 → enter d1; signal short on d1 → reverse at d2 open
    positions = ["long", "short", "short"]
    warmup = [False, False, False]

    result = simulate_positions(
        dates, opens, closes, positions, warmup, fee_bps=10.0
    )
    # d1: enter long 1×fee, no price move
    e1 = 1.0 * (1 - 10 / 10_000)
    # d2: reverse long→short 2×fee, no price move
    e2 = e1 * (1 - 2 * 10 / 10_000)
    assert result.equity[1] == pytest.approx(e1)
    assert result.equity[2] == pytest.approx(e2)


def test_missing_open_falls_back_to_close():
    dates = _dates(2)
    opens = [100.0, float("nan")]
    closes = [100.0, 105.0]
    positions = ["long", "long"]
    warmup = [False, False]

    result = simulate_positions(
        dates, opens, closes, positions, warmup, fee_bps=0.0
    )
    assert result.open_fallback_count == 1
    # enter at close fallback 105, then open→close ret = 0
    assert result.equity[1] == pytest.approx(1.0)


def test_metrics_trim_from_first_non_warmup():
    dates = _dates(4)
    opens = [100.0, 100.0, 100.0, 100.0]
    closes = [100.0, 100.0, 100.0, 110.0]
    # strategy1 flats warmup days; long signal only after
    positions = ["flat", "flat", "long", "long"]
    warmup = [True, True, False, False]

    result = simulate_positions(
        dates, opens, closes, positions, warmup, fee_bps=0.0
    )
    # execute long at day3 open from signal day2
    assert result.equity[2] == pytest.approx(1.0)
    assert result.equity[3] == pytest.approx(1.1)
    assert result.metrics_start_index == 2
    trimmed = result.equity[result.metrics_start_index :]
    assert trimmed[0] == pytest.approx(1.0)


def test_summarize_equity_sharpe_and_mdd():
    dates = pd.Series(_dates(5))
    equity = pd.Series([1.0, 1.1, 1.05, 1.2, 1.15])
    summary = summarize_equity(
        equity,
        dates,
        buy_hold_equity=pd.Series([1.0, 1.02, 1.03, 1.04, 1.05]),
        n_trades=3,
        win_rate=0.5,
        open_fallback_count=1,
        open_position=1,
    )
    assert summary["total_return"] == pytest.approx(0.15)
    assert summary["max_drawdown"] == pytest.approx(1.05 / 1.1 - 1.0)
    assert summary["sharpe"] is not None
    assert summary["buy_hold_total_return"] == pytest.approx(0.05)
    assert summary["n_trades"] == 3
    assert summary["open_fallback_count"] == 1
    assert math.isfinite(summary["annualized_return"])
