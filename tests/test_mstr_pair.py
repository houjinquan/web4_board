# -*- coding: utf-8 -*-
from __future__ import annotations

from metrics.mstr_pair import (
    align_closes_to_dates,
    defer_markers_to_closes,
    joint_rebase_curves,
    markers_from_turtle_fills,
    simulate_mstr_marker_window,
)


def test_align_closes_to_dates_inserts_none_for_gaps():
    dates = ["2024-01-02", "2024-01-03", "2024-01-04"]
    frame_dates = ["2024-01-02", "2024-01-04"]
    closes = [10.0, 12.0]
    assert align_closes_to_dates(dates, frame_dates, closes) == [10.0, None, 12.0]


def test_defer_markers_to_closes_moves_to_next_priced_day():
    dates = ["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"]
    closes = [10.0, None, None, 11.0]
    markers = [{"date": "2024-01-03", "side": "buy", "kind": "open", "narrative": "bottom"}]
    out = defer_markers_to_closes(markers, closes, dates)
    assert len(out) == 1
    assert out[0]["date"] == "2024-01-05"
    assert out[0]["side"] == "buy"
    assert out[0]["kind"] == "open"


def test_defer_markers_two_gaps_collapse_to_one_fill():
    dates = ["2024-01-02", "2024-01-03", "2024-01-04"]
    closes = [None, None, 10.0]
    markers = [
        {"date": "2024-01-02", "side": "buy", "kind": "open"},
        {"date": "2024-01-03", "side": "sell", "kind": "close"},
    ]
    out = defer_markers_to_closes(markers, closes, dates)
    assert len(out) == 1
    assert out[0]["date"] == "2024-01-04"
    assert out[0]["kind"] == "close"
    packed = simulate_mstr_marker_window(dates, closes, markers)
    assert packed["trades"] == []


def test_markers_from_turtle_fills_ignores_add_and_price():
    fills = [
        {
            "date": "2024-01-02",
            "kind": "open",
            "side": "buy",
            "shares": 1.0,
            "units_after": 1,
            "price": 999.0,
        },
        {
            "date": "2024-01-03",
            "kind": "add",
            "side": "buy",
            "shares": 1.0,
            "units_after": 2,
            "price": 1000.0,
        },
        {
            "date": "2024-01-04",
            "kind": "close",
            "side": "sell",
            "shares": 2.0,
            "units_after": 0,
            "price": 1001.0,
        },
    ]
    markers = markers_from_turtle_fills(fills)
    assert [m["date"] for m in markers] == ["2024-01-02", "2024-01-04"]
    assert markers[0]["kind"] == "open"
    assert markers[0]["side"] == "buy"
    assert markers[1]["kind"] == "close"
    assert "price" not in markers[0]


def test_joint_rebase_curves_waits_for_both_legs():
    from metrics.mstr_pair import metrics_from_rebased_curve

    ibit_curve = [0.0, 0.1, 0.2, 0.3]
    mstr_curve = [0.0, 0.05, 0.15, 0.25]
    ibit_closes = [100.0, 101.0, 102.0, 103.0]
    mstr_closes = [None, None, 50.0, 55.0]
    dates = ["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"]
    ibit_out, mstr_out = joint_rebase_curves(ibit_curve, mstr_curve, ibit_closes, mstr_closes)
    assert ibit_out[:2] == [None, None]
    assert mstr_out[:2] == [None, None]
    assert ibit_out[2] == 0.0
    assert mstr_out[2] == 0.0
    assert abs(ibit_out[3] - ((1.0 + 0.3) / (1.0 + 0.2) - 1.0)) < 1e-9
    assert abs(mstr_out[3] - ((1.0 + 0.25) / (1.0 + 0.15) - 1.0)) < 1e-9
    ibit_m = metrics_from_rebased_curve(ibit_out, dates)
    assert abs(ibit_m["total_return"] - ibit_out[3]) < 1e-9


def test_turtle_add_excluded_from_display_markers():
    from metrics.mstr_pair import display_markers_for_mstr

    fills = [
        {"date": "2024-01-02", "kind": "open", "side": "buy", "units_after": 1},
        {"date": "2024-01-03", "kind": "add", "side": "buy", "units_after": 2},
        {"date": "2024-01-04", "kind": "close", "side": "sell", "units_after": 0},
    ]
    out = display_markers_for_mstr(fills, overlay="turtle_mid")
    assert [m["date"] for m in out] == ["2024-01-02", "2024-01-04"]
    assert all(m.get("kind") != "add" for m in out)
