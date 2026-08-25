import pandas as pd
import pytest

from config import load_settings
from metrics.window_stats import build_stats_by_window


def _bars(n, start="2020-01-01"):
    return pd.DataFrame(
        {
            "date": pd.date_range(start, periods=n, freq="B"),
            "underlying_close": [100.0 + i for i in range(n)],
            "vol_close": [10.0 + (i % 5) for i in range(n)],
            "source": ["t"] * n,
        }
    )


def test_stats_windows_keys_and_return_unit():
    bars = _bars(80)
    out = build_stats_by_window(bars, float(bars["vol_close"].iloc[-1]), load_settings())
    assert list(out) == ["10Y", "5Y", "3Y", "1Y", "6M", "3M", "1M", "YTD"]
    one_m = out["1M"]
    last_date = bars["date"].iloc[-1]
    first_close = float(
        bars.loc[bars["date"] >= last_date - pd.DateOffset(months=1), "underlying_close"].iloc[0]
    )
    last_close = float(bars["underlying_close"].iloc[-1])
    assert one_m["underlying_return"] == pytest.approx((last_close / first_close - 1.0) * 100.0)
    assert one_m["truncated"] is False


def test_short_sample_marked_truncated():
    bars = _bars(15, start="2026-07-01")
    out = build_stats_by_window(bars, float(bars["vol_close"].iloc[-1]), load_settings())
    assert out["10Y"]["truncated"] is True
    assert out["10Y"]["actual_span"] < 1.0


def test_ytd_window_starts_jan_1():
    bars = _bars(200, start="2026-01-02")
    out = build_stats_by_window(bars, float(bars["vol_close"].iloc[-1]), load_settings())
    last = bars["date"].iloc[-1]
    ytd = bars[bars["date"] >= pd.Timestamp(year=last.year, month=1, day=1)]
    assert out["YTD"]["truncated"] is False
    assert out["YTD"]["vol_mean"] == pytest.approx(float(ytd["vol_close"].mean()))
