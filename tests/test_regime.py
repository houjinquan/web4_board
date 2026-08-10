from config import load_settings
from metrics.regime import build_regime_summary


def test_regime_low_vol_majority():
    cards = [
        {"id": "us_spx_vix", "vol_percentile": 25, "stale": False},
        {"id": "us_ndx_vxn", "vol_percentile": 28, "stale": False},
    ]
    text = build_regime_summary(cards, load_settings())
    assert "偏低" in text or "低" in text
