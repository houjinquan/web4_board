# -*- coding: utf-8 -*-
"""P_V_LINK board windows share next-open + 5bp with simulate_positions."""

from __future__ import annotations

import pytest

from backtest.engine import simulate_positions
from metrics.window_return import NEXT_OPEN_FEE_BPS, build_position_windows


def test_next_open_fee_bps_is_five():
    assert NEXT_OPEN_FEE_BPS == 5.0


def test_build_position_windows_matches_engine_slice():
    dates = ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04"]
    opens = [100.0, 100.0, 110.0, 110.0]
    closes = [100.0, 105.0, 110.0, 100.0]
    positions = ["flat", "long", "long", "flat"]
    warmup = [False, False, False, False]
    sim = simulate_positions(dates, opens, closes, positions, warmup, fee_bps=5.0)
    packed = build_position_windows(
        dates,
        opens,
        closes,
        positions,
        warmup,
        {"ALL": [0, 3]},
        "ALL",
        fee_bps=5.0,
        narratives=["none", "bottom", "none", "top"],
    )
    block = packed["ALL"]
    assert block["curve"][-1] == pytest.approx(sim.equity[-1] / sim.equity[0] - 1.0)
    assert block["metrics"]["n_trades"] >= 1
    # Fill on execution day after signal day 2024-01-02 → open 2024-01-03
    trade_days = [row["date"] for row in block["trades"] if row.get("side")]
    assert "2024-01-03" in trade_days


def test_position_window_carries_pre_window_exposure():
    dates = ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04"]
    opens = [100.0, 100.0, 100.0, 100.0]
    closes = [100.0, 100.0, 100.0, 110.0]
    positions = ["long", "long", "long", "long"]
    warmup = [False] * 4
    packed = build_position_windows(
        dates,
        opens,
        closes,
        positions,
        warmup,
        {"1Y": [2, 3]},
        "ALL",
        fee_bps=5.0,
    )
    # Window starts already long from prior signal; last day captures 100→110.
    assert packed["1Y"]["curve"][0] == pytest.approx(0.0)
    assert packed["1Y"]["curve"][1] == pytest.approx(0.1)
    assert packed["1Y"]["position"][0] == pytest.approx(1.0)
