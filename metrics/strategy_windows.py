"""Window packing for Strategy overlays: catalog + pack-all / pack-one."""

from __future__ import annotations

from typing import Any

from metrics.oas_strategy import OAS_PROFILES
from metrics.window_return import (
    NEXT_OPEN_FEE_BPS,
    build_position_windows,
    build_signal_windows,
    build_stored_equity_windows,
    window_metrics,
)

PV_BOOKS = {
    "p_v_link_os": "short",
    "p_v_link_ol": "long",
    "p_v_link_ls": "ls",
}
B_V_LINK = "b_v_link"
MARKET_STRATEGY_OVERLAYS = (*PV_BOOKS, B_V_LINK)

OPTION_SIGNAL_OVERLAYS = ("p_option_link_v1", "p_option_link_v2")
OPTION_STRATEGY_OVERLAYS = (*OPTION_SIGNAL_OVERLAYS, *OAS_PROFILES)


def _market_ohlc(series: dict) -> tuple[list, list, list, list]:
    ohlc = series.get("underlying_ohlc") or {}
    return (
        ohlc.get("open") or [],
        ohlc.get("high") or [],
        ohlc.get("low") or [],
        ohlc.get("close") or [],
    )


def _options_ohlc(series: dict) -> tuple[list, list, list, list, list]:
    ohlc = series.get("ohlc") or {}
    closes = ohlc.get("close") or []
    return (
        ohlc.get("open") or closes,
        ohlc.get("high") or closes,
        ohlc.get("low") or closes,
        closes,
        series.get("dates") or [],
    )


def _pack_market_overlay(series: dict, overlay: str, range_code: str) -> dict | None:
    dates = series.get("dates") or []
    bounds = series.get("range_windows") or {}
    opens, _highs, _lows, closes = _market_ohlc(series)

    if overlay in PV_BOOKS:
        blob = series.get("p_v_link") or {}
        book = blob.get(PV_BOOKS[overlay]) or {}
        if not book:
            return None
        if book.get("equity"):
            return build_stored_equity_windows(
                dates,
                book.get("equity") or [],
                book.get("sleeve") or [],
                closes,
                book.get("trades") or [],
                bounds,
                range_code,
            )
        positions = book.get("positions") or []
        if not positions:
            return None
        narratives = (blob.get("daily") or {}).get("narrative") or []
        warmup = blob.get("warmup") or [False] * len(dates)
        return build_position_windows(
            dates,
            opens,
            closes,
            positions,
            warmup,
            bounds,
            range_code,
            fee_bps=NEXT_OPEN_FEE_BPS,
            narratives=narratives,
        )

    if overlay == B_V_LINK:
        book = series.get("b_v_link") or {}
        if not book.get("equity"):
            return None
        return build_stored_equity_windows(
            dates,
            book.get("equity") or [],
            book.get("sleeve") or [],
            closes,
            book.get("trades") or [],
            bounds,
            range_code,
            alt_closes=book.get("brk_close") or [],
        )

    return None


def pack_market_windows(series: dict, range_code: str) -> dict[str, Any]:
    """Pack-all: every market Strategy overlay that has a book."""
    windows: dict[str, Any] = {}
    dates = series.get("dates") or []
    bounds = series.get("range_windows") or {}
    opens, _highs, _lows, closes = _market_ohlc(series)

    blob = series.get("p_v_link") or {}
    narratives = (blob.get("daily") or {}).get("narrative") or []
    warmup = blob.get("warmup") or [False] * len(dates)
    for overlay, book_key in PV_BOOKS.items():
        book = blob.get(book_key) or {}
        if book.get("equity"):
            windows[overlay] = build_stored_equity_windows(
                dates,
                book.get("equity") or [],
                book.get("sleeve") or [],
                closes,
                book.get("trades") or [],
                bounds,
                range_code,
            )
            continue
        positions = book.get("positions") or []
        if not positions:
            windows[overlay] = {}
            continue
        windows[overlay] = build_position_windows(
            dates,
            opens,
            closes,
            positions,
            warmup,
            bounds,
            range_code,
            fee_bps=NEXT_OPEN_FEE_BPS,
            narratives=narratives,
        )

    bv = series.get("b_v_link") or {}
    if bv.get("equity"):
        windows[B_V_LINK] = build_stored_equity_windows(
            dates,
            bv.get("equity") or [],
            bv.get("sleeve") or [],
            closes,
            bv.get("trades") or [],
            bounds,
            range_code,
            alt_closes=bv.get("brk_close") or [],
        )
    return windows


def pack_market_one(series: dict, overlay: str, range_code: str) -> dict | None:
    """Pack-one for a single market Strategy overlay."""
    if overlay not in MARKET_STRATEGY_OVERLAYS:
        return None
    return _pack_market_overlay(series, overlay, range_code)


def market_window_metrics(payload: dict, overlay: str, range_code: str) -> dict | None:
    """Prefer ALL series, else the range slice; missing book/series → None."""
    series_by_range = payload.get("series_by_range") or {}
    series = series_by_range.get("ALL") or series_by_range.get(range_code)
    if not isinstance(series, dict):
        return None
    packed = pack_market_one(series, overlay, range_code)
    if packed is None:
        return None
    return window_metrics(packed, range_code)


def _normalize_options_daily(raw: Any) -> dict[str, Any]:
    signal_keys = ("signal", "patterns", "score", "reason_cn")
    if not isinstance(raw, dict):
        return {}
    daily = dict(raw)
    for key in OPTION_SIGNAL_OVERLAYS:
        if key not in daily or not isinstance(daily[key], dict):
            daily[key] = {k: [] for k in signal_keys}
    return daily


def pack_options_windows(
    series: dict,
    range_code: str,
) -> dict[str, Any]:
    """Pack-all for options signal overlays (not OAS)."""
    _opens, _highs, _lows, closes, dates = _options_ohlc(series)
    bounds = series.get("range_windows") or {}
    daily = _normalize_options_daily(series.get("daily"))
    out: dict[str, Any] = {}

    for key in OPTION_SIGNAL_OVERLAYS:
        block = daily.get(key) or {}
        out[key] = build_signal_windows(
            dates,
            closes,
            block.get("signal") or [],
            block.get("patterns") or [],
            block.get("score") or [],
            block.get("reason_cn") or [],
            bounds,
            range_code,
        )
    return out


def pack_options_one(
    series: dict,
    overlay: str,
    range_code: str,
) -> dict | None:
    """Pack-one for a non-OAS options Strategy overlay."""
    if overlay in OAS_PROFILES:
        return None
    if overlay not in OPTION_SIGNAL_OVERLAYS:
        return None

    _opens, _highs, _lows, closes, dates = _options_ohlc(series)
    bounds = series.get("range_windows") or {}

    daily = _normalize_options_daily(series.get("daily"))
    block = daily.get(overlay) or {}
    return build_signal_windows(
        dates,
        closes,
        block.get("signal") or [],
        block.get("patterns") or [],
        block.get("score") or [],
        block.get("reason_cn") or [],
        bounds,
        range_code,
    )


def options_window_metrics(
    series: dict,
    overlay: str,
    range_code: str,
) -> dict | None:
    packed = pack_options_one(
        series, overlay, range_code,
    )
    if packed is None:
        return None
    return window_metrics(packed, range_code)
