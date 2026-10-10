import pytest

from config import load_settings
from metrics.regime import build_regime_payload, build_regime_summary


def test_regime_low_vol_majority():
    cards = [
        {"id": "us_spx_vix", "vol_percentile": 25, "stale": False},
        {"id": "us_ndx_vxn", "vol_percentile": 28, "stale": False},
    ]
    text = build_regime_summary(cards, load_settings())
    assert "偏低" in text or "低" in text


def test_regime_payload_codes_and_extras():
    settings = load_settings()
    low = [
        {"id": "us_spx_vix", "vol_percentile": 20, "stale": False},
        {"id": "us_ndx_vxn", "vol_percentile": 22, "stale": False},
        {"id": "cn_50etf_qvix", "vol_percentile": 50, "stale": False},
        {"id": "cn_300etf_qvix", "vol_percentile": 52, "stale": False},
    ]
    payload = build_regime_payload(low, settings)
    assert payload["code"] == "low_vol"
    assert "us_higher_than_cn" not in payload["extras"]
    assert "cn_higher_than_us" in payload["extras"]
    assert payload["params"]["cn_avg"] is not None

    empty = build_regime_payload([], settings)
    assert empty["code"] == "no_data"
    assert empty["extras"] == []


def test_regime_ignores_non_core_us_for_cn_us_extra():
    settings = load_settings()
    cards = [
        {"id": "us_spx_vix", "vol_percentile": 20, "stale": False},
        {"id": "us_ndx_vxn", "vol_percentile": 22, "stale": False},
        {"id": "cn_50etf_qvix", "vol_percentile": 50, "stale": False},
        {"id": "cn_300etf_qvix", "vol_percentile": 52, "stale": False},
        {"id": "us_ewz_vxewz", "vol_percentile": 90, "stale": False},
        {"id": "us_aapl_vxapl", "vol_percentile": 95, "stale": False},
        {"id": "us_dji_vxd", "vol_percentile": 95, "stale": False},
        {"id": "us_spx_vixeq", "vol_percentile": 95, "stale": False},
    ]
    payload = build_regime_payload(cards, settings)
    assert payload["extras"] == ["cn_higher_than_us"]
    assert payload["params"]["us_avg"] == pytest.approx(21.0)
    assert payload["params"]["low_n"] == 2
    assert payload["params"]["high_n"] == 4
