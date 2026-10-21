# -*- coding: utf-8 -*-
import pandas as pd
import pytest

from config import TurtleSettings, TurtleVariant
from metrics.window_return import simulate_fill_window
from strategy.turtle import compute_turtle


def _settings(*, skip_mid: bool = False, skip_long: bool = False) -> TurtleSettings:
    return TurtleSettings(
        atr_n=3,
        risk_pct=0.01,
        add_n=0.5,
        stop_n=2,
        max_units=4,
        mid=TurtleVariant(entry_n=3, exit_n=2, skip_winner=skip_mid),
        long=TurtleVariant(entry_n=3, exit_n=2, skip_winner=skip_long),
    )


def _frame(rows: list[tuple]) -> pd.DataFrame:
    return pd.DataFrame({
        "date": pd.date_range("2024-01-01", periods=len(rows), freq="B"),
        "underlying_open": [row[0] for row in rows],
        "underlying_high": [row[1] for row in rows],
        "underlying_low": [row[2] for row in rows],
        "underlying_close": [row[3] for row in rows],
    })


def _inside(n: int = 12) -> list[tuple]:
    """前 3 根把通道放在 100.51/99.51，后面的高低严格落在通道内，真实波幅约为 1。"""
    rows = []
    for i in range(n):
        if i < 3:
            rows.append((100.0, 100.51, 99.51, 100.0))
        else:
            rows.append((100.0, 100.50, 99.52, 100.0))
    return rows


def _replay(bars: pd.DataFrame, fills: list[dict]) -> dict:
    return simulate_fill_window(
        bars["date"].dt.strftime("%Y-%m-%d"),
        bars["underlying_open"],
        bars["underlying_high"],
        bars["underlying_low"],
        bars["underlying_close"],
        fills,
    )


def test_turtle_unit_weight_is_risk_over_atr_pct():
    rows = _inside()
    rows[6] = (100.0, 100.50, 99.53, 100.0)
    bars = _frame(rows)
    variant = compute_turtle(bars, _settings())["mid"]
    opened = next(fill for fill in variant["fills"] if fill["kind"] == "open" and fill["side"] == "buy")
    assert opened["shares"] == pytest.approx(0.01, rel=0.05)
    replay = _replay(bars, variant["fills"])
    held = [value for value in replay["position"] if value > 0.2]
    assert held
    assert held[0] == pytest.approx(1.0, abs=0.05)


def test_turtle_gap_fills_at_open():
    rows = _inside()
    rows[6] = (105.0, 106.0, 104.0, 105.0)
    variant = compute_turtle(_frame(rows), _settings())["mid"]
    opened = next(fill for fill in variant["fills"] if fill["kind"] == "open" and fill["side"] == "buy")
    assert opened["price"] == pytest.approx(105.0)


def test_turtle_same_bar_stop_then_entry():
    rows = _inside()
    rows[6] = (100.0, 100.50, 99.53, 100.0)
    rows[7] = (100.4, 102.2, 99.60, 101.5)
    variant = compute_turtle(_frame(rows), _settings())["mid"]
    day = str(pd.date_range("2024-01-01", periods=len(rows), freq="B")[7].date())
    kinds = [fill["kind"] for fill in variant["fills"] if fill["date"] == day]
    assert "stop" in kinds
    assert kinds[kinds.index("stop") + 1] == "open"


def test_turtle_stop_ratchets_half_n():
    rows = _inside(16)
    rows[6] = (100.0, 100.50, 99.53, 100.0)
    rows[7] = (100.4, 101.1, 99.80, 100.8)
    variant = compute_turtle(_frame(rows), _settings())["mid"]
    adds = [fill for fill in variant["fills"] if fill["kind"] == "add"]
    assert adds
    assert adds[0]["units_after"] == 2
    assert max(abs(fill["units_after"]) for fill in variant["fills"]) <= 4
    dates = [d.strftime("%Y-%m-%d") for d in pd.date_range("2024-01-01", periods=len(rows), freq="B")]
    index = dates.index(adds[0]["date"])
    before = variant["stop"][index - 1]
    after = variant["stop"][index]
    assert before is not None and after is not None
    assert after == pytest.approx(before + 0.5, abs=0.15)


def test_turtle_skip_same_bar_after_winning_exit():
    rows = [(100.0, 100.2, 99.8, 100.0)] * 6
    rows += [
        (100.0, 101.0, 99.9, 100.8),
        (100.8, 102.0, 100.7, 101.8),
        (101.8, 104.0, 101.6, 103.5),
        (103.5, 104.2, 103.2, 103.8),
        (103.6, 105.5, 100.6, 104.5),
    ]
    day = "2024-01-15"
    skipped = [fill["kind"] for fill in compute_turtle(_frame(rows), _settings(skip_mid=True))["mid"]["fills"] if fill["date"] == day]
    taken = [fill["kind"] for fill in compute_turtle(_frame(rows), _settings())["mid"]["fills"] if fill["date"] == day]
    assert "close" in skipped
    assert skipped[skipped.index("close") + 1:] == []
    assert taken.index("close") < taken.index("open")


def test_turtle_skip_only_mid_after_fee():
    rows = _inside(16)
    rows[6] = (100.0, 100.50, 99.53, 100.0)
    rows[7] = (100.7, 100.90, 100.60, 100.70)
    rows[8] = (100.7, 100.85, 100.65, 100.75)
    rows[9] = (100.7, 100.80, 100.60, 100.70)
    for i in range(10, 15):
        step = i - 9
        high = 100.78 - 0.02 * step
        low = 100.62 + 0.005 * step
        mid = (high + low) / 2
        rows[i] = (mid, high, low, mid)
    rows[15] = (100.70, 102.0, 100.80, 101.2)
    bars = _frame(rows)
    result = compute_turtle(bars, _settings(skip_mid=True, skip_long=False))
    last_day = bars["date"].iloc[-1].strftime("%Y-%m-%d")
    mid_opens = {fill["date"] for fill in result["mid"]["fills"] if fill["kind"] == "open"}
    long_opens = {fill["date"] for fill in result["long"]["fills"] if fill["kind"] == "open"}
    assert last_day not in mid_opens
    assert last_day in long_opens
