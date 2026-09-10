import pandas as pd
import pytest

from config import load_settings
from metrics.realized_vol import realized_vol_annualized
from metrics.series import build_series_payload


def test_underlying_return_starts_at_zero():
    bars = pd.DataFrame(
        {
            "date": pd.date_range("2026-05-01", periods=10, freq="B"),
            "underlying_close": [100, 102, 101, 103, 104, 105, 104, 106, 107, 108],
            "vol_close": [20] * 10,
            "source": ["test"] * 10,
        }
    )
    payload = build_series_payload(bars, "1M", load_settings())
    assert payload["underlying_return_pct"][0] == 0.0
    assert len(payload["realized_vol_pct"]) == len(payload["dates"])
    assert len(payload["atr"]) == len(payload["dates"])


def test_series_ohlc_available_flag():
    bars = pd.DataFrame(
        {
            "date": pd.date_range("2026-05-01", periods=10, freq="B"),
            "underlying_open": [100] * 10,
            "underlying_high": [102] * 10,
            "underlying_low": [99] * 10,
            "underlying_close": [101] * 10,
            "vol_close": [20] * 10,
            "source": ["t"] * 10,
        }
    )
    payload = build_series_payload(bars, "1M", load_settings())
    assert payload["underlying_ohlc_available"] is True
    assert payload["vol_ohlc_available"] is False
    assert payload["underlying_ohlc"]["close"][0] == 101.0
    assert payload["vol_ohlc"]["open"][0] is None


def test_series_ytd_is_calendar_year():
    bars = pd.DataFrame(
        {
            "date": pd.date_range("2025-06-01", periods=200, freq="B"),
            "underlying_close": range(200),
            "vol_close": [15.0] * 200,
            "source": ["t"] * 200,
        }
    )
    s = load_settings()
    payload = build_series_payload(bars, "YTD", s)
    assert payload["dates"]
    assert payload["dates"][0] >= "2026-01-01"
    assert all(d.startswith("2026") for d in payload["dates"])


def test_series_accepts_6m_and_10y():
    bars = pd.DataFrame(
        {
            "date": pd.date_range("2016-01-01", periods=2600, freq="B"),
            "underlying_close": range(2600),
            "vol_close": [15.0] * 2600,
            "source": ["t"] * 2600,
        }
    )
    s = load_settings()
    p6 = build_series_payload(bars, "6M", s)
    p10 = build_series_payload(bars, "10Y", s)
    assert len(p6["dates"]) == s.range_trading_days["6M"]
    assert len(p10["dates"]) == s.range_trading_days["10Y"]


def test_atr_uses_history_before_window():
    n = 200
    bars = pd.DataFrame(
        {
            "date": pd.date_range("2025-01-01", periods=n, freq="B"),
            "underlying_close": [100.0 + i for i in range(n)],
            "vol_close": [15.0] * n,
            "source": ["t"] * n,
        }
    )
    s = load_settings()
    p6 = build_series_payload(bars, "6M", s)
    assert len(p6["dates"]) == s.range_trading_days["6M"]
    assert p6["atr"][0] is not None
    assert all(v is not None for v in p6["atr"])
    assert "atr_close" in p6
    assert all(v is not None for v in p6["atr_close"])
    assert p6["realized_vol_pct"][0] is not None
    assert p6["atr"] != p6["realized_vol_pct"]


def test_payload_has_atr_close_and_strategy1_tr():
    bars = pd.DataFrame(
        {
            "date": pd.date_range("2026-05-01", periods=10, freq="B"),
            "underlying_close": [100, 102, 101, 103, 104, 105, 104, 106, 107, 108],
            "vol_close": [20] * 10,
            "source": ["test"] * 10,
        }
    )
    payload = build_series_payload(bars, "1M", load_settings())
    assert "atr_close" in payload
    assert len(payload["atr_close"]) == len(payload["dates"])
    assert "strategy1_tr" in payload
    assert set(payload["strategy1_tr"]) >= {"ls", "long", "short", "daily"}
    assert payload["atr"] == payload["atr_close"]


def test_atr_differs_from_atr_close_when_wicks_exist():
    n = 200
    close = [100.0 + i * 0.1 for i in range(n)]
    bars = pd.DataFrame(
        {
            "date": pd.date_range("2025-01-01", periods=n, freq="B"),
            "underlying_open": close,
            "underlying_high": [c + 5.0 for c in close],
            "underlying_low": [c - 5.0 for c in close],
            "underlying_close": close,
            "vol_close": [15.0] * n,
            "source": ["t"] * n,
        }
    )
    payload = build_series_payload(bars, "6M", load_settings())
    assert payload["atr"] != payload["atr_close"]
    assert payload["atr"][0] is not None
    assert payload["atr_close"][0] is not None


def test_realized_vol_uses_history_before_window():
    n = 200
    bars = pd.DataFrame(
        {
            "date": pd.date_range("2025-01-01", periods=n, freq="B"),
            "underlying_close": [100.0 + (i % 7) * 0.4 for i in range(n)],
            "vol_close": [15.0] * n,
            "source": ["t"] * n,
        }
    )
    s = load_settings()
    p6 = build_series_payload(bars, "6M", s)
    assert len(p6["realized_vol_pct"]) == len(p6["dates"])
    assert all(v is not None for v in p6["realized_vol_pct"])
    expected = realized_vol_annualized(bars["underlying_close"].astype(float), s.realized_vol_window)
    assert p6["realized_vol_pct"][-1] == pytest.approx(float(expected.iloc[-1]))


def test_series_payload_includes_strategy1():
    bars = pd.DataFrame({
        "date": pd.date_range("2016-01-01", periods=400, freq="B"),
        "underlying_close": [100.0 + i * 0.01 for i in range(400)],
        "vol_close": [20.0] * 400,
        "source": ["t"] * 400,
    })
    payload = build_series_payload(bars, "3M", load_settings())
    s1 = payload["strategy1"]
    assert set(s1) == {"short", "long", "ls", "daily"}
    assert len(s1["daily"]["cell"]) == len(payload["dates"])
    for book in (s1["short"], s1["long"], s1["ls"]):
        assert "markers" in book and "holds" in book
        assert book["position"] in {"flat", "long", "short"}
        assert book["cell"] in {"cover", "stop", "hold", "build", "none"}


def test_payload_underlying_volume_nulls_zero_and_missing():
    n = 10
    bars = pd.DataFrame(
        {
            "date": pd.date_range("2026-05-01", periods=n, freq="B"),
            "underlying_close": [100.0 + i for i in range(n)],
            "vol_close": [20.0] * n,
            "underlying_volume": [100.0, 0.0, pd.NA, 50.0, -1.0, 1.0, 2.0, 3.0, 4.0, 5.0],
            "source": ["t"] * n,
        }
    )
    payload = build_series_payload(bars, "1M", load_settings())
    vol = payload["underlying_volume"]
    assert len(vol) == len(payload["dates"])
    assert vol[0] == pytest.approx(100.0)
    assert vol[1] is None
    assert vol[2] is None
    assert vol[3] == pytest.approx(50.0)
    assert vol[4] is None

    bare = bars.drop(columns=["underlying_volume"])
    empty = build_series_payload(bare, "1M", load_settings())
    assert empty["underlying_volume"] == [None] * len(empty["dates"])
