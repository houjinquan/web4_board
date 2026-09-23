from __future__ import annotations

import pandas as pd

from config import load_settings
from metrics.options_cache import attach_strategy1_geometry, build_vol_proxy_bars


def _ohlc(n=40):
    dates = pd.date_range("2025-01-02", periods=n, freq="B")
    close = pd.Series(range(100, 100 + n), dtype=float)
    return pd.DataFrame(
        {
            "Date": dates,
            "open": close - 0.5,
            "high": close + 1.0,
            "low": close - 1.0,
            "close": close,
            "volume": 1_000_000.0,
        }
    )


def test_vol_proxy_bars_columns():
    bars = build_vol_proxy_bars(_ohlc(), atr_n=20)
    for col in (
        "date",
        "underlying_open",
        "underlying_high",
        "underlying_low",
        "underlying_close",
        "vol_close",
        "vol_high",
        "vol_low",
    ):
        assert col in bars.columns
    assert bars["vol_close"].notna().sum() > 0


def test_attach_geometry_adds_price_state():
    settings = load_settings()
    out = attach_strategy1_geometry(_ohlc(300), settings)
    assert "price_state" in out.columns
    assert "narrative" in out.columns
    assert "price_atr_down" in out.columns
    assert len(out) == 300
