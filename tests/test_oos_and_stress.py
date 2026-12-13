# -*- coding: utf-8 -*-
"""OOS window bounds and cost-stress execution delay."""

from __future__ import annotations

import pytest

from backtest.config import STRESS_SCENARIOS, BacktestConfig
from backtest.engine import simulate_positions
from config import load_settings
from metrics.series import range_window_bounds
from strategy.tune_params import OOS_CALENDAR_YEARS, REPORT_ONLY_RANGES, TUNE_RANGES


def test_tune_ranges_include_oos_report_only():
    assert "OOS" in TUNE_RANGES
    assert REPORT_ONLY_RANGES == ("OOS",)
    assert OOS_CALENDAR_YEARS == 2


def test_oos_bounds_are_last_two_calendar_years():
    import pandas as pd

    dates = [str(d.date()) for d in pd.bdate_range("2020-01-02", "2025-06-16")]
    bounds = range_window_bounds(dates, load_settings())
    start, end = bounds["OOS"]
    assert end == len(dates) - 1
    cutoff = pd.Timestamp(dates[-1]) - pd.DateOffset(years=2)
    assert pd.Timestamp(dates[start]) >= cutoff
    if start > 0:
        assert pd.Timestamp(dates[start - 1]) < cutoff


def test_fill_delay_one_skips_first_next_open():
    dates = ["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"]
    opens = [100.0, 100.0, 100.0, 100.0]
    closes = [100.0, 100.0, 110.0, 110.0]
    positions = ["long", "long", "long", "long"]
    warmup = [False] * 4
    base = simulate_positions(dates, opens, closes, positions, warmup, fee_bps=0.0)
    delayed = simulate_positions(
        dates, opens, closes, positions, warmup, fee_bps=0.0, fill_delay_bars=1
    )
    # baseline enters at day1 open; delay_1 enters at day2 open
    assert base.positions_held[1] == 1
    assert delayed.positions_held[1] == 0
    assert delayed.positions_held[2] == 1
    assert delayed.equity[2] > delayed.equity[1]


def test_stress_scenarios_cover_fee_and_delay():
    names = {s["name"] for s in STRESS_SCENARIOS}
    assert names == {"baseline", "fee_2x", "fee_3x", "delay_1"}
    by_name = {s["name"]: s for s in STRESS_SCENARIOS}
    assert by_name["fee_2x"]["fee_bps"] == 10.0
    assert by_name["fee_3x"]["fee_bps"] == 15.0
    assert by_name["delay_1"]["fill_delay_bars"] == 1
    cfg = BacktestConfig(fee_bps=5.0, fill_delay_bars=1)
    assert cfg.fill_delay_bars == 1
