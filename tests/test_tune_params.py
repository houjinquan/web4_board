import pytest

from strategy.tune_params import TUNE_KEYS, TUNE_RANGES, tune_catalog, validate_tune_value
from config import load_settings


def test_tune_market_ids_stay_the_original_seven():
    from api.tune_routes import TUNE_MARKET_IDS

    assert TUNE_MARKET_IDS == (
        "us_spx_vix", "us_ndx_vxn", "jp_n225_jniv", "hk_hsi_vhsi",
        "hk_hscei_vhscei", "cn_50etf_qvix", "cn_300etf_qvix",
    )
    assert "us_dji_vxd" not in TUNE_MARKET_IDS
    assert "us_spx_vix1d" not in TUNE_MARKET_IDS
    assert "us_tlt_vxtlt" not in TUNE_MARKET_IDS


def test_catalog_covers_the_fourteen_keys():
    assert TUNE_KEYS == (
        "atr_n",
        "donchian_n",
        "min_trend_days",
        "width_pct_max",
        "l1_climax",
        "l3_climax",
        "l1_build_max",
        "l3_build_max",
        "l1_hold_max",
        "l3_hold_max",
        "l1_stop_suppress_max",
        "l3_stop_suppress_max",
        "l1_stable_max",
        "l3_stable_max",
    )
    assert TUNE_RANGES == ("1M", "3M", "6M", "1Y", "YTD", "3Y", "5Y", "10Y")


def test_atr_bounds():
    assert validate_tune_value("atr_n", 20) == 20
    with pytest.raises(ValueError):
        validate_tune_value("atr_n", 1)
    with pytest.raises(ValueError):
        validate_tune_value("atr_n", 20.5)
    with pytest.raises(ValueError):
        validate_tune_value("nope", 20)


def test_threshold_bounds():
    assert validate_tune_value("l1_climax", 0) == 0
    assert validate_tune_value("l1_climax", 100) == 100
    with pytest.raises(ValueError):
        validate_tune_value("l1_climax", 101)
    assert validate_tune_value("min_trend_days", 1) == 1
    with pytest.raises(ValueError):
        validate_tune_value("min_trend_days", 61)


def test_catalog_reports_committed_atr():
    rows = tune_catalog(load_settings())
    atr = next(row for row in rows if row["key"] == "atr_n")
    assert atr["value"] == 20
    assert atr["min"] == 2
    assert atr["max"] == 250
