"""Window packing catalog + pack-one locality."""

from __future__ import annotations

import re
from pathlib import Path

from metrics.oas_strategy import OAS_PROFILES
from metrics.strategy_windows import (
    B_V_LINK,
    CHANNEL_OVERLAYS,
    MARKET_STRATEGY_OVERLAYS,
    OPTION_STRATEGY_OVERLAYS,
    pack_market_one,
    pack_market_windows,
    pack_options_one,
)

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "web" / "js" / "returnOverlay.js").read_text(encoding="utf-8")


def _js_string_array(name: str) -> list[str]:
    match = re.search(
        rf"export const {name} = \[([^\]]*)\]",
        JS,
        flags=re.S,
    )
    assert match, name
    return re.findall(r'"([^"]+)"', match.group(1))


def test_frontend_strategy_overlay_catalogs_match_backend():
    channel = _js_string_array("CHANNEL_STRATEGY_IDS")
    market = _js_string_array("MARKET_STRATEGY_IDS")
    option = _js_string_array("OPTION_STRATEGY_IDS")
    assert tuple(channel) == CHANNEL_OVERLAYS
    # JS spreads CHANNEL_STRATEGY_IDS into market/option arrays.
    assert set(market) | set(channel) | {B_V_LINK} == set(MARKET_STRATEGY_OVERLAYS)
    assert set(option) | set(channel) == set(OPTION_STRATEGY_OVERLAYS)
    assert set(OAS_PROFILES).issubset(set(option) | set(channel))


def test_pack_market_one_matches_pack_all_entry():
    series = {
        "dates": ["2024-01-01", "2024-01-02"],
        "underlying_ohlc": {
            "open": [100.0, 101.0],
            "high": [102.0, 103.0],
            "low": [99.0, 100.0],
            "close": [101.0, 102.0],
        },
        "range_windows": {"3M": [0, 1]},
        "p_v_link": {
            "long": {
                "markers": [
                    {"date": "2024-01-01", "side": "buy", "kind": "open"},
                    {"date": "2024-01-02", "side": "sell", "kind": "close"},
                ],
                "positions": ["long", "flat"],
            },
            "short": {"markers": [], "positions": ["flat", "flat"]},
            "ls": {"markers": [], "positions": ["flat", "flat"]},
            "warmup": [False, False],
            "daily": {"narrative": ["none", "none"]},
        },
        "donchian": {"mid": {"markers": []}, "long": {"markers": []}},
        "turtle": {
            "mid": {"fills": [], "carried_shares": 0, "carried_units": 0},
            "long": {"fills": [], "carried_shares": 0, "carried_units": 0},
        },
    }
    all_windows = pack_market_windows(series, "3M")
    one = pack_market_one(series, "p_v_link_ol", "3M")
    assert one is not None
    assert one["3M"]["curve"] == all_windows["p_v_link_ol"]["3M"]["curve"]


def test_pack_options_one_does_not_build_oas():
    series = {
        "dates": ["2024-01-01"],
        "ohlc": {"open": [10.0], "high": [11.0], "low": [9.0], "close": [10.5]},
        "range_windows": {},
        "daily": {
            "p_option_link_v1": {
                "signal": ["flat"],
                "patterns": [""],
                "score": [0],
                "reason_cn": [""],
            },
        },
        "donchian": {"mid": {"markers": []}, "long": {"markers": []}},
        "turtle": {
            "mid": {"fills": [], "carried_shares": 0, "carried_units": 0},
            "long": {"fills": [], "carried_shares": 0, "carried_units": 0},
        },
    }
    assert pack_options_one(series, "p_option_oas_ol", "6M") is None
    packed = pack_options_one(series, "p_option_link_v1", "6M")
    assert packed is not None
    assert "6M" in packed
