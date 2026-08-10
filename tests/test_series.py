import pandas as pd

from config import load_settings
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
