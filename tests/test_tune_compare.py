from dataclasses import replace

import pandas as pd

from backtest.tune import compare_tune
from config import load_settings
from strategy.tune_params import TUNE_RANGES


def _tiny_settings():
    base = load_settings()
    st = replace(
        base.p_v_link,
        warmup_bars=2,
        donchian_n=3,
        atr_n=3,
        min_percentile_samples=3,
        min_percentile_samples_l1=3,
        percentile_years=10,
    )
    return replace(base, p_v_link=st)


def _bars(n: int = 40) -> pd.DataFrame:
    dates = pd.date_range("2020-01-01", periods=n, freq="B")
    close = [100.0 + (i % 7) - 3 for i in range(n)]
    vol = [20.0 + (i % 5) for i in range(n)]
    return pd.DataFrame(
        {
            "date": dates,
            "underlying_open": close,
            "underlying_high": [c + 1 for c in close],
            "underlying_low": [c - 1 for c in close],
            "underlying_close": close,
            "vol_close": vol,
            "vol_high": [v + 0.5 for v in vol],
            "vol_low": [v - 0.5 for v in vol],
            "source": ["t"] * n,
        }
    )


def test_compare_pairs_books_and_skips_empty_market():
    settings = _tiny_settings()
    out = compare_tune(
        {"us_spx_vix": _bars(), "us_ndx_vxn": _bars().iloc[0:0]},
        settings=settings,
        overrides={"atr_n": 30},
        market_ids=["us_spx_vix", "us_ndx_vxn"],
        strategies=["long", "ls"],
    )
    assert out["committed"] == {"atr_n": 3}
    assert "draft" not in out
    assert [(c["market_id"], c["strategy"]) for c in out["cards"]] == [
        ("us_spx_vix", "long"),
        ("us_spx_vix", "ls"),
        ("us_ndx_vxn", "long"),
        ("us_ndx_vxn", "ls"),
    ]
    good = out["cards"][0]
    assert good["error"] is None
    assert set(good["windows"]) == set(TUNE_RANGES)
    assert "total_return" in good["windows"]["1Y"]["before"]["metrics"]
    assert "total_return" in good["windows"]["1Y"]["after"]["metrics"]
    assert out["cards"][2]["error"] == "empty_bars"
    assert out["cards"][2]["windows"] is None
    assert out["cards"][3]["error"] == "empty_bars"


def test_compare_applies_two_overrides_together():
    settings = _tiny_settings()
    out = compare_tune(
        {"us_spx_vix": _bars()},
        settings=settings,
        overrides={"atr_n": 30, "donchian_n": 40},
        market_ids=["us_spx_vix"],
        strategies=["ls"],
    )
    assert out["committed"] == {"atr_n": 3, "donchian_n": 3}
    assert out["overrides"] == {"atr_n": 30, "donchian_n": 40}
    assert out["cards"][0]["error"] is None
