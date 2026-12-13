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
    assert p6["realized_vol_pct"][0] is not None
    assert p6["atr"] != p6["realized_vol_pct"]


def test_payload_p_v_link_is_tr_only():
    bars = pd.DataFrame(
        {
            "date": pd.date_range("2026-05-01", periods=10, freq="B"),
            "underlying_close": [100, 102, 101, 103, 104, 105, 104, 106, 107, 108],
            "vol_close": [20] * 10,
            "source": ["test"] * 10,
        }
    )
    payload = build_series_payload(bars, "1M", load_settings())
    assert "p_v_link" in payload
    assert "p_v_link_tr" not in payload
    assert "atr_close" not in payload
    assert "atr" in payload
    assert set(payload["p_v_link"]) >= {"ls", "long", "short", "daily"}
    assert "price_true_atr" in payload["p_v_link"]["daily"]
    assert "price_close_atr" not in payload["p_v_link"]["daily"]


def test_empty_payload_omits_retired_close_atr_keys():
    payload = build_series_payload(pd.DataFrame(), "1M", load_settings())
    assert "p_v_link" in payload
    assert "p_v_link_tr" not in payload
    assert "atr_close" not in payload
    assert "atr" in payload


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


def test_series_payload_includes_p_v_link():
    bars = pd.DataFrame({
        "date": pd.date_range("2016-01-01", periods=400, freq="B"),
        "underlying_close": [100.0 + i * 0.01 for i in range(400)],
        "vol_close": [20.0] * 400,
        "source": ["t"] * 400,
    })
    payload = build_series_payload(bars, "3M", load_settings())
    pv = payload["p_v_link"]
    assert set(pv) == {"short", "long", "ls", "daily", "warmup"}
    assert len(pv["daily"]["cell"]) == len(payload["dates"])
    assert len(pv["warmup"]) == len(payload["dates"])
    for book in (pv["short"], pv["long"], pv["ls"]):
        assert "markers" in book and "holds" in book
        assert "positions" in book
        assert len(book["positions"]) == len(payload["dates"])
        assert book["position"] in {"flat", "long", "short"}
        assert book["cell"] in {"open", "flat", "stop", "hold", "none"}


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


def test_all_range_keeps_full_history_and_window_bounds():
    n = 400
    bars = pd.DataFrame(
        {
            "date": pd.date_range("2024-01-02", periods=n, freq="B"),
            "underlying_close": [100.0 + i for i in range(n)],
            "vol_close": [20.0] * n,
            "source": ["t"] * n,
        }
    )
    settings = load_settings()
    payload = build_series_payload(bars, "ALL", settings)
    assert len(payload["dates"]) == n
    windows = payload["range_windows"]
    assert windows["ALL"] == [0, n - 1]
    assert windows["1Y"][1] == n - 1
    assert windows["1Y"][0] == n - settings.range_trading_days["1Y"]
    assert windows["YTD"][1] == n - 1
    sliced = build_series_payload(bars, "1Y", settings)
    assert len(sliced["dates"]) == settings.range_trading_days["1Y"]
    assert sliced["range_windows"] == {}


def test_series_payload_includes_donchian_and_turtle():
    from config import DonchianSettings, DonchianVariant, TurtleSettings, TurtleVariant

    bars = pd.DataFrame({
        "date": pd.date_range("2024-01-02", periods=30, freq="B"),
        "underlying_open": [100.0] * 30,
        "underlying_high": [101.0] * 30,
        "underlying_low": [99.0] * 30,
        "underlying_close": [100.0] * 30,
        "vol_close": [15.0] * 30,
        "source": ["t"] * 30,
    })
    donchian = DonchianSettings(mid=DonchianVariant(n=3), long=DonchianVariant(n=5))
    turtle = TurtleSettings(
        atr_n=3, risk_pct=0.01, add_n=0.5, stop_n=2, max_units=4,
        mid=TurtleVariant(3, 2, True), long=TurtleVariant(5, 3, False),
    )
    payload = build_series_payload(bars, "1M", load_settings(), donchian=donchian, turtle=turtle)
    assert len(payload["donchian"]["mid"]["upper"]) == len(payload["dates"])
    assert len(payload["donchian"]["mid"]["lower"]) == len(payload["dates"])
    assert isinstance(payload["turtle"]["long"]["fills"], list)
    assert len(payload["turtle"]["long"]["stop"]) == len(payload["dates"])
    empty = build_series_payload(pd.DataFrame(), "1M", load_settings())
    assert empty["donchian"]["mid"]["upper"] == []
    assert empty["turtle"]["long"]["fills"] == []


def test_sliced_turtle_carries_open_position_into_the_window():
    from metrics.series import _slice_turtle
    from metrics.strategy_windows import pack_market_windows

    blank = [None, None, None]
    book = {
        "fills": [
            {"date": "2024-01-01", "side": "buy", "kind": "open", "shares": 1.0, "units_after": 1},
            {"date": "2024-01-01", "side": "buy", "kind": "add", "shares": 1.0, "units_after": 2},
            {"date": "2024-01-02", "side": "sell", "kind": "close", "shares": 2.0, "units_after": 0},
            {"date": "2024-01-02", "side": "buy", "kind": "open", "shares": 1.5, "units_after": 1},
        ],
        "stop": [98.0, 99.0, 99.0],
        "entry_upper": blank,
        "entry_lower": blank,
        "exit_upper": blank,
        "exit_lower": blank,
    }
    empty = {key: [] if key == "fills" else blank for key in book}
    sliced = _slice_turtle(
        {"dates": ["2024-01-01", "2024-01-02", "2024-01-03"], "mid": book, "long": empty},
        ["2024-01-03"],
    )
    assert sliced["mid"]["fills"] == []
    assert sliced["mid"]["stop"] == [99.0]
    assert sliced["mid"]["carried_shares"] == pytest.approx(1.5)
    assert sliced["mid"]["carried_units"] == 1
    windows = pack_market_windows(
        {
            "dates": ["2024-01-03"],
            "underlying_ohlc": {"open": [100.0], "high": [101.0], "low": [99.0], "close": [100.0]},
            "range_windows": {},
            "p_v_link": {},
            "donchian": {"mid": {"markers": []}, "long": {"markers": []}},
            "turtle": sliced,
        },
        "6M",
    )
    assert windows["turtle_mid"]["6M"]["position"][0] == pytest.approx(150.0)
    assert windows["turtle_mid"]["6M"]["trades"] == []
