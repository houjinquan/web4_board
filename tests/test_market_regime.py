from config import load_settings
from metrics.market_regime import classify_market_regime


def test_classify_market_regime_zones():
    s = load_settings()
    assert classify_market_regime(10.0, -1.2, s) == {"vol_zone": "low", "vol_5d": "down"}
    assert classify_market_regime(80.0, 0.8, s) == {"vol_zone": "high", "vol_5d": "up"}
    assert classify_market_regime(50.0, 0.1, s) == {"vol_zone": "mid", "vol_5d": "flat"}
