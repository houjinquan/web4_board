# -*- coding: utf-8 -*-
"""P_V_LINK 试参：允许改的键、整数范围、当前已提交值。"""

from __future__ import annotations

from config import Settings

TUNE_KEYS: tuple[str, ...] = (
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

TUNE_RANGES: tuple[str, ...] = ("1M", "3M", "6M", "1Y", "YTD", "3Y", "5Y", "10Y", "OOS")
REPORT_ONLY_RANGES: tuple[str, ...] = ("OOS",)
OOS_CALENDAR_YEARS: int = 2

INDEX_DEFAULT_MARKETS: tuple[str, ...] = (
    "us_dji_vxd",
    "us_spx_vix",
    "us_spx_vixeq",
    "us_ndx_vxn",
    "us_rut_rvx",
    "us_efa_vxefa",
    "jp_n225_jniv",
    "hk_hsi_vhsi",
    "hk_hscei_vhscei",
    "us_fxi_vxfxi",
    "us_ewz_vxewz",
    "us_eem_vxeem",
    "us_smh_vxsmh",
    "us_gdx_vxgdx",
)

_BOUNDS: dict[str, tuple[int, int]] = {
    "atr_n": (2, 250),
    "donchian_n": (2, 250),
    "min_trend_days": (1, 60),
    "bottom_move_atr_mult": (1, 20),
}
_DEFAULT_BOUNDS = (0, 100)


def bounds_for(key: str) -> tuple[int, int]:
    if key not in TUNE_KEYS:
        raise ValueError(f"unknown tune parameter {key!r}")
    return _BOUNDS.get(key, _DEFAULT_BOUNDS)


def validate_tune_value(key: str, value: object) -> int:
    """只接受范围内的整数。bool 与小数都拒绝。"""
    lo, hi = bounds_for(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{key} must be an int, got {value!r}")
    if value < lo or value > hi:
        raise ValueError(f"{key} must be in [{lo}, {hi}], got {value}")
    return value


def tune_catalog(settings: Settings) -> list[dict]:
    rows: list[dict] = []
    for key in TUNE_KEYS:
        lo, hi = bounds_for(key)
        rows.append(
            {
                "key": key,
                "value": int(getattr(settings.p_v_link, key)),
                "min": lo,
                "max": hi,
            }
        )
    return rows
