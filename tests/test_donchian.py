# -*- coding: utf-8 -*-
import pandas as pd

from config import DonchianSettings, DonchianVariant
from strategy.donchian import compute_donchian


def test_donchian_holds_inside_and_reverses_on_close():
    settings = DonchianSettings(mid=DonchianVariant(n=3), long=DonchianVariant(n=3))
    prices = [10, 10, 10, 10, 15, 14, 8]
    bars = pd.DataFrame({
        "date": pd.date_range("2024-01-01", periods=len(prices), freq="B"),
        "underlying_close": prices,
    })
    book = compute_donchian(bars, settings)["mid"]
    assert book["upper"][0] is None
    assert [marker["kind"] for marker in book["markers"]] == ["open", "reverse"]
    assert [marker["side"] for marker in book["markers"]] == ["buy", "sell"]
    assert book["markers"][0]["date"] == "2024-01-05"
    assert book["markers"][1]["date"] == "2024-01-09"
