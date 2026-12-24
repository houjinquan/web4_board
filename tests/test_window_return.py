# -*- coding: utf-8 -*-
"""Window equity: signal windows (options close-to-close, 2 bps) and narrative row merge."""

from __future__ import annotations

import pytest

from metrics.window_return import (
    FEE_BPS,
    _win_rate,
    merge_narrative_display_rows,
    simulate_signal_window,
)


def test_fee_bps_is_two():
    assert FEE_BPS == 2.0


def test_signal_window_rows_only_when_position_changes():
    dates = ["2020-01-01", "2020-01-02", "2020-01-03", "2020-01-06"]
    closes = [100.0, 100.0, 110.0, 110.0]
    signals = ["FLAT", "LONG_BIAS", "LONG_BIAS", "WAIT_VOL"]
    out = simulate_signal_window(
        dates,
        closes,
        signals,
        ["", "panic:true", "panic:true", "compression:straddle_build"],
        [0.0, 88.0, 88.0, 40.0],
        ["", "buy", "buy", "flat"],
    )
    assert [row["date"] for row in out["trades"]] == ["2020-01-02", "2020-01-06"]
    assert out["trades"][0]["signal"] == "LONG_BIAS"
    assert out["trades"][0]["patterns"] == "panic:true"
    assert out["trades"][0]["score"] == pytest.approx(88.0)
    assert out["trades"][1]["signal"] == "WAIT_VOL"
    fee = FEE_BPS / 10_000.0
    eq1 = 1.0 - fee
    eq2 = eq1 * (110.0 / 100.0)
    eq3 = eq2 * (1.0 - fee)
    assert out["curve"] == pytest.approx([0.0, eq1 - 1.0, eq2 - 1.0, eq3 - 1.0])
    assert out["metrics"]["n_trades"] == 2
    assert out["metrics"]["win_rate"] is not None


def test_win_rate_treats_zero_as_a_loss():
    assert _win_rate([]) is None
    assert _win_rate([0.0]) == pytest.approx(0.0)
    assert _win_rate([0.01, -0.02]) == pytest.approx(0.5)


def test_wait_vol_before_entry_does_not_trade():
    dates = ["2020-01-01", "2020-01-02"]
    out = simulate_signal_window(
        dates,
        [100.0, 110.0],
        ["WAIT_VOL", "SHORT_BIAS"],
        ["", ""],
        [None, 60.0],
        ["", ""],
    )
    assert [row["date"] for row in out["trades"]] == ["2020-01-02"]
    assert out["trades"][0]["signal"] == "SHORT_BIAS"
    assert out["curve"][0] == pytest.approx(0.0)


def test_marker_window_adds_narrative_rows_without_position_change():
    trades = [
        {
            "date": "2020-01-01",
            "narrative": "bottom",
            "side": "buy",
            "action": "open",
            "position": "long",
        }
    ]
    dates = ["2020-01-01", "2020-01-02", "2020-01-03"]
    narratives = ["bottom", "coil_build", "none"]
    out = merge_narrative_display_rows(trades, dates, narratives, occupied_by="date")
    assert [row["date"] for row in out] == ["2020-01-01", "2020-01-02"]
    assert out[0]["side"] == "buy"
    assert out[1] == {
        "date": "2020-01-02",
        "narrative": "coil_build",
        "side": "",
        "action": "",
        "position": "",
    }


def test_oas_style_merge_skips_filled_signal_keeps_orphan():
    trades = [
        {
            "date": "2024-01-03",
            "narrative": "bottom",
            "side": "buy",
            "action": "open",
            "position": "long",
            "signal_date": "2024-01-02",
        }
    ]
    dates = ["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"]
    narratives = ["bottom", "none", "bottom", "none"]
    out = merge_narrative_display_rows(
        trades, dates, narratives, occupied_by="signal_date"
    )
    assert [row["date"] for row in out] == ["2024-01-03", "2024-01-04"]
    assert out[0]["action"] == "open"
    assert out[1]["narrative"] == "bottom"
    assert out[1]["side"] == ""
