import pandas as pd

from config import load_settings
from metrics.build_cache import rebuild_market_cache
from storage.margin_store import upsert_margin_ratio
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
        "vol_percentile_5y",
        "divergence",
        "as_of",
        "stale",
        "underlying_return_1m",
        "market_regime",
        "stats_by_window",
    ]:
        assert k in card
    assert card["vol_percentile_5y"] is not None
    assert card["divergence"]["code"] in {"down_no_panic", "flat_but_panic", "none"}
    assert set(card["stats_by_window"]) == {"10Y", "5Y", "3Y", "1Y", "6M", "3M", "1M", "YTD"}
    assert set(card["series_by_range"]) >= {"1M", "3M", "6M", "1Y", "3Y", "5Y", "10Y", "YTD", "ALL"}
    assert card["market_regime"]["vol_zone"] in {"low", "mid", "high"}


def test_cn_market_cache_includes_margin_overlay(tmp_path):
    df = pd.DataFrame(
        {
            "date": pd.date_range("2026-01-01", periods=30, freq="B"),
            "underlying_close": [3.0 + i * 0.01 for i in range(30)],
            "vol_close": [18 + i * 0.05 for i in range(30)],
            "source": ["akshare"] * 30,
        }
    )
    upsert_bars("cn_50etf_qvix", df, tmp_path)
    upsert_margin_ratio(
        pd.DataFrame(
            {
                "date": pd.date_range("2026-01-01", periods=30, freq="B"),
                "ratio_pct": [8.0 + i * 0.1 for i in range(30)],
                "source": ["ifund"] * 30,
            }
        ),
        tmp_path,
    )
    card = rebuild_market_cache("cn_50etf_qvix", tmp_path, load_settings())
    series = card["series_by_range"]["3M"]
    assert series["margin_values"]
    assert series["margin_excited_line"] == 10.0
    assert series["margin_source"] == "ifund"
