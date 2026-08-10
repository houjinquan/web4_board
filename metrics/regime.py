from __future__ import annotations

from config import Settings


def build_regime_summary(cards: list[dict], settings: Settings) -> str:
    active = [c for c in cards if not c.get("stale", False)]
    if not active:
        return "暂无有效市场数据，请等待刷新任务完成。"

    low = settings.regime.low_percentile
    high = settings.regime.high_percentile
    low_n = sum(1 for c in active if c.get("vol_percentile", 50) <= low)
    high_n = sum(1 for c in active if c.get("vol_percentile", 50) >= high)

    cn = [c for c in active if str(c.get("id", "")).startswith("cn_")]
    us = [c for c in active if str(c.get("id", "")).startswith("us_")]
    cn_avg = (
        sum(c["vol_percentile"] for c in cn) / len(cn) if cn else None
    )
    us_avg = (
        sum(c["vol_percentile"] for c in us) / len(us) if us else None
    )

    if high_n >= max(2, len(active) // 2):
        base = "全球波动率整体偏高，短期恐慌情绪升温。"
    elif low_n >= max(2, len(active) // 2):
        base = "全球波动率整体偏低，风险偏好相对平稳。"
    else:
        base = "全球波动率分化，各市场恐慌程度不一致。"

    if cn_avg is not None and us_avg is not None:
        if cn_avg - us_avg >= 15:
            base += " A股 QVIX 分位明显高于美股 VIX/VXN。"
        elif us_avg - cn_avg >= 15:
            base += " 美股波动率分位高于 A 股 QVIX。"
    return base
