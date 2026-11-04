# -*- coding: utf-8 -*-
"""Window equity: first in-window fill is full size, close-to-close, 2 bps."""

from __future__ import annotations

import pytest

from metrics.window_return import (
    FEE_BPS,
    build_marker_windows,
    build_signal_windows,
    simulate_marker_window,
    simulate_signal_window,
)


def test_fill_window_keeps_shares_opened_before_it():
    from metrics.window_return import simulate_fill_window

    out = simulate_fill_window(
        ["2024-01-03", "2024-01-04"],
        [100.0, 100.0],
        [101.0, 111.0],
        [99.0, 99.0],
        [100.0, 110.0],
        [],
        start_shares=0.01,
        start_units=1,
    )
    assert out["position"][0] == pytest.approx(1.0)
    assert out["position"][1] != 0
    assert out["trades"] == []


def test_marker_window_position_follows_close_fill():
    dates = ["2020-01-01", "2020-01-02"]
    closes = [100.0, 110.0]
    markers = [{"date": "2020-01-02", "side": "buy", "kind": "open"}]
    out = simulate_marker_window(dates, closes, markers)
    assert out["position"] == [0.0, 1.0]
    assert out["curve"][0] == 0.0


def test_fee_bps_is_two():
    assert FEE_BPS == 2.0


def test_flat_window_is_zero_curve():
    dates = ["2020-01-01", "2020-01-02", "2020-01-03"]
    closes = [100.0, 110.0, 90.0]
    out = simulate_marker_window(dates, closes, [])
    assert out["curve"] == [0.0, 0.0, 0.0]
    assert out["trades"] == []
    assert out["metrics"]["total_return"] == pytest.approx(0.0)
    assert out["metrics"]["max_drawdown"] == pytest.approx(0.0)
    assert out["metrics"]["sharpe"] is None
    assert out["metrics"]["n_trades"] == 0
    assert out["metrics"]["win_rate"] is None
    assert out["metrics"]["buy_hold_total_return"] == pytest.approx(-0.10)
    assert out["metrics"]["buy_hold_max_drawdown"] == pytest.approx(0.9 / 1.1 - 1.0)
    assert out["buy_hold_curve"] == pytest.approx([0.0, 0.10, -0.10])


def test_close_before_first_entry_is_ignored():
    dates = ["2020-01-01", "2020-01-02"]
    closes = [100.0, 110.0]
    markers = [
        {"date": "2020-01-01", "side": "sell", "kind": "close", "narrative": "top", "long_op": "flat", "short_op": "open"},
        {"date": "2020-01-02", "side": "buy", "kind": "open", "narrative": "bottom", "long_op": "open", "short_op": "flat"},
    ]
    out = simulate_marker_window(dates, closes, markers)
    assert [row["date"] for row in out["trades"]] == ["2020-01-02"]
    assert out["trades"][0]["position"] == "long"
    assert out["curve"][0] == pytest.approx(0.0)
    assert out["curve"][1] == pytest.approx(-FEE_BPS / 10_000.0)


def test_long_earns_next_close_and_pays_entry_fee():
    dates = ["2020-01-01", "2020-01-02", "2020-01-03"]
    closes = [100.0, 110.0, 99.0]
    markers = [
        {"date": "2020-01-01", "side": "buy", "kind": "open", "narrative": "bottom", "long_op": "open", "short_op": "flat"},
    ]
    out = simulate_marker_window(dates, closes, markers)
    fee = FEE_BPS / 10_000.0
    eq0 = 1.0 * (1.0 - fee)
    eq1 = eq0 * (110.0 / 100.0)
    eq2 = eq1 * (99.0 / 110.0)
    assert out["curve"] == pytest.approx([eq0 - 1.0, eq1 - 1.0, eq2 - 1.0])
    assert out["trades"] == [
        {
            "date": "2020-01-01",
            "narrative": "bottom",
            "side": "buy",
            "action": "open",
            "position": "long",
        }
    ]
    assert out["metrics"]["total_return"] == pytest.approx(eq2 - 1.0)
    assert out["metrics"]["n_trades"] == 1
    assert out["metrics"]["win_rate"] is None
    assert out["metrics"]["buy_hold_total_return"] == pytest.approx(99.0 / 100.0 - 1.0)


def test_reverse_charges_two_fees_after_the_day_return():
    dates = ["2020-01-01", "2020-01-02", "2020-01-03"]
    closes = [100.0, 100.0, 90.0]
    markers = [
        {"date": "2020-01-01", "side": "buy", "kind": "open", "narrative": "bottom", "long_op": "open", "short_op": "flat"},
        {"date": "2020-01-02", "side": "sell", "kind": "reverse", "narrative": "top", "long_op": "flat", "short_op": "open"},
    ]
    out = simulate_marker_window(dates, closes, markers)
    fee = FEE_BPS / 10_000.0
    eq0 = 1.0 - fee
    eq1 = eq0 * (1.0 - 2.0 * fee)
    eq2 = eq1 * (1.0 + (-1.0) * (90.0 / 100.0 - 1.0))
    assert out["curve"] == pytest.approx([eq0 - 1.0, eq1 - 1.0, eq2 - 1.0])
    assert out["trades"][1]["action"] == "reverse"
    assert out["trades"][1]["position"] == "short"
    assert out["metrics"]["n_trades"] == 3
    assert out["metrics"]["win_rate"] == pytest.approx(0.0)


def test_stop_close_is_a_stop_row():
    dates = ["2020-01-01", "2020-01-02"]
    closes = [100.0, 100.0]
    markers = [
        {"date": "2020-01-01", "side": "buy", "kind": "open", "narrative": "bottom", "long_op": "open", "short_op": "flat"},
        {"date": "2020-01-02", "side": "sell", "kind": "close", "narrative": "dull_knife", "long_op": "stop", "short_op": "open"},
    ]
    out = simulate_marker_window(dates, closes, markers)
    assert out["trades"][1]["action"] == "stop"
    assert out["trades"][1]["position"] == "flat"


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
    from metrics.window_return import _win_rate

    assert _win_rate([]) is None
    assert _win_rate([0.0]) == pytest.approx(0.0)
    assert _win_rate([0.01, -0.02]) == pytest.approx(0.5)


def test_open_position_is_excluded_from_win_rate():
    dates = ["2020-01-01", "2020-01-02", "2020-01-03"]
    closes = [100.0, 110.0, 99.0]
    markers = [
        {"date": "2020-01-01", "side": "buy", "kind": "open", "narrative": "bottom", "long_op": "open", "short_op": "flat"},
    ]
    out = simulate_marker_window(dates, closes, markers)
    assert out["metrics"]["n_trades"] == 1
    assert out["metrics"]["win_rate"] is None
    assert out["metrics"]["buy_hold_total_return"] == pytest.approx(99.0 / 100.0 - 1.0)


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


def test_build_marker_windows_restarts_inside_the_selected_bounds():
    dates = ["2020-01-01", "2020-01-02", "2020-01-03"]
    closes = [100.0, 100.0, 110.0]
    markers = [
        {"date": "2020-01-01", "side": "buy", "kind": "open", "narrative": "bottom", "long_op": "open", "short_op": "flat"},
        {"date": "2020-01-02", "side": "sell", "kind": "close", "narrative": "top", "long_op": "flat", "short_op": "open"},
    ]
    windows = build_marker_windows(dates, closes, markers, {"1Y": [1, 2]}, "ALL")
    assert list(windows) == ["1Y"]
    assert windows["1Y"]["curve"] == [0.0, 0.0]
    assert windows["1Y"]["trades"] == []


def test_marker_window_adds_narrative_rows_without_position_change():
    from metrics.window_return import merge_narrative_display_rows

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


def test_build_marker_windows_merges_daily_narratives():
    dates = ["2020-01-01", "2020-01-02", "2020-01-03"]
    closes = [100.0, 100.0, 100.0]
    markers = [
        {"date": "2020-01-01", "side": "buy", "kind": "open", "narrative": "bottom"},
    ]
    narratives = ["bottom", "up_stable", "none"]
    windows = build_marker_windows(
        dates, closes, markers, None, "ALL", narratives=narratives
    )
    trades = windows["ALL"]["trades"]
    assert [row["date"] for row in trades] == ["2020-01-01", "2020-01-02"]
    assert trades[1]["narrative"] == "up_stable"
    assert trades[1]["side"] == ""
    assert windows["ALL"]["metrics"]["n_trades"] == 1


def test_oas_style_merge_skips_filled_signal_keeps_orphan():
    from metrics.window_return import merge_narrative_display_rows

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
