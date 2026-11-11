import pytest

from strategy.tune_params import TUNE_KEYS, TUNE_RANGES, tune_catalog, validate_tune_value
from config import load_settings


def test_tune_groups_cover_index_term_equity_and_bond():
    from backtest.tune import markets_for_group

    index_ids = [market.id for market in markets_for_group("index")]
    assert "us_dji_vxd" in index_ids
    assert "us_spx_vix1d" in index_ids
    assert "us_tlt_vxtlt" not in index_ids
    assert [market.id for market in markets_for_group("bond")] == [
        "us_tlt_vxtlt", "us_ief_vxief", "us_hyg_vxhyg", "us_lqd_vxlqd",
    ]


def test_catalog_covers_tune_keys():
    assert TUNE_KEYS == (
        "atr_n",
        "donchian_n",
        "min_trend_days",
        "bottom_move_atr_mult",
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
    assert validate_tune_value("bottom_move_atr_mult", 1) == 1
    assert validate_tune_value("bottom_move_atr_mult", 20) == 20
    with pytest.raises(ValueError):
        validate_tune_value("bottom_move_atr_mult", 0)
    with pytest.raises(ValueError):
        validate_tune_value("bottom_move_atr_mult", 21)


def test_catalog_reports_committed_atr():
    rows = tune_catalog(load_settings())
    atr = next(row for row in rows if row["key"] == "atr_n")
    assert atr["value"] == 20
    assert atr["min"] == 2
    assert atr["max"] == 250
