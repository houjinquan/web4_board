"""单市场：vol 分位高低区 + 近 5 日升降。"""

from __future__ import annotations

from config import Settings


def classify_market_regime(
    vol_percentile: float, vol_change_5d: float, settings: Settings
) -> dict:
    """vol_zone: low/mid/high；vol_5d: up/down/flat。"""
    if vol_percentile <= settings.regime.low_percentile:
        vol_zone = "low"
    elif vol_percentile >= settings.regime.high_percentile:
        vol_zone = "high"
    else:
        vol_zone = "mid"

    if vol_change_5d >= 0.5:
        vol_5d = "up"
    elif vol_change_5d <= -0.5:
        vol_5d = "down"
    else:
        vol_5d = "flat"

    return {"vol_zone": vol_zone, "vol_5d": vol_5d}
