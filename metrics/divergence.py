"""标的 5 日涨跌与波动率是否背离。"""

from __future__ import annotations

from config import Settings


def detect_divergence(
    ret_5d: float,
    vol_pct: float,
    vol_change_5d: float,
    settings: Settings,
) -> tuple[str, str]:
    """返回 (code, message)。code 为 down_no_panic / flat_but_panic / none。"""
    d = settings.divergence
    if ret_5d < d.down_no_panic_ret_5d and (
        vol_pct < d.down_no_panic_vol_pct_max
        or abs(vol_change_5d) < d.down_no_panic_vol_change_abs_max
    ):
        return "down_no_panic", "标的下跌但恐慌指数未显著升温（下跌未显著恐慌）"
    if ret_5d > d.flat_but_panic_ret_5d and (
        vol_pct > d.flat_but_panic_vol_pct_min
        or vol_change_5d >= d.flat_but_panic_vol_change_min
    ):
        return "flat_but_panic", "标的变化有限但恐慌指数偏高（无跌却恐慌）"
    return "none", ""
