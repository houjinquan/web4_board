import pandas as pd

from config import load_settings
from metrics.build_cache import rebuild_market_cache
from storage.parquet_store import upsert_bars


def test_market_cache_has_required_keys(tmp_path):
    df = pd.DataFrame(
        {
            "date": pd.date_range("2026-01-01", periods=30, freq="B"),
            "underlying_close": [100 + i for i in range(30)],
            "vol_close": [20 + i * 0.05 for i in range(30)],
            "source": ["test"] * 30,
        }
    )
    upsert_bars("us_spx_vix", df, tmp_path)
    card = rebuild_market_cache("us_spx_vix", tmp_path, load_settings())
    for k in [
        "vol_last",
        "vol_change_5d",
        "vol_percentile",
        "divergence",
        "as_of",
        "stale",
        "underlying_return_1m",
        "market_regime",
        "stats_by_window",
    ]:
        assert k in card
    assert card["divergence"]["code"] in {"down_no_panic", "flat_but_panic", "none"}
    assert set(card["stats_by_window"]) == {"10Y", "5Y", "3Y", "1Y", "6M", "3M", "1M"}
    assert set(card["series_by_range"]) >= {"1M", "3M", "6M", "1Y", "3Y", "5Y", "10Y"}
    assert card["market_regime"]["vol_zone"] in {"low", "mid", "high"}
