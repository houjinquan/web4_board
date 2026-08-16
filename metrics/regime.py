"""全球恐慌 / 风险偏好 Regime：按有效市场的波动率分位计数。"""

from __future__ import annotations

from config import Settings


def build_regime_payload(cards: list[dict], settings: Settings) -> dict:
    """high_panic / low_vol / divergent，并比较 A 股 vs 美股平均分位。"""
    active = [c for c in cards if not c.get("stale", False)]
    extras: list[str] = []
    if not active:
        return {
            "code": "no_data",
            "extras": extras,
            "params": {"low_n": 0, "high_n": 0, "cn_avg": None, "us_avg": None},
            "text": "暂无有效市场数据，请等待刷新任务完成。",
        }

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
        code = "high_panic"
        text = "全球波动率整体偏高，短期恐慌情绪升温。"
    elif low_n >= max(2, len(active) // 2):
        code = "low_vol"
        text = "全球波动率整体偏低，风险偏好相对平稳。"
    else:
        code = "divergent"
        text = "全球波动率分化，各市场恐慌程度不一致。"

    if cn_avg is not None and us_avg is not None:
        if cn_avg - us_avg >= 15:
            extras.append("cn_higher_than_us")
            text += " A股 QVIX 分位明显高于美股 VIX/VXN。"
        elif us_avg - cn_avg >= 15:
            extras.append("us_higher_than_cn")
            text += " 美股波动率分位高于 A 股 QVIX。"

    return {
        "code": code,
        "extras": extras,
        "params": {
            "low_n": low_n,
            "high_n": high_n,
            "cn_avg": cn_avg,
            "us_avg": us_avg,
        },
        "text": text,
    }


def build_regime_summary(cards: list[dict], settings: Settings) -> str:
    return build_regime_payload(cards, settings)["text"]
