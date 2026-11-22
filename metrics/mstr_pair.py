# -*- coding: utf-8 -*-
"""Align MSTR closes to an IBIT date axis and replay IBIT markers on MSTR."""

from __future__ import annotations

from typing import Any, Sequence

from metrics.window_return import FEE_BPS, _metrics, simulate_marker_window


def align_closes_to_dates(
    dates: Sequence[str],
    frame_dates: Sequence[str],
    closes: Sequence[Any],
) -> list[float | None]:
    by_day: dict[str, float | None] = {}
    for day, close in zip(frame_dates, closes):
        key = str(day)[:10]
        try:
            number = float(close)
        except (TypeError, ValueError):
            by_day[key] = None
            continue
        if number != number or number <= 0:
            by_day[key] = None
        else:
            by_day[key] = number
    return [by_day.get(str(day)[:10]) for day in dates]


def defer_markers_to_closes(
    markers: Sequence[dict[str, Any]],
    closes: Sequence[float | None],
    dates: Sequence[str],
) -> list[dict[str, Any]]:
    """Map each marker to the next date with a positive MSTR close; last wins per day."""
    day_list = [str(d)[:10] for d in dates]
    n = len(day_list)
    close_list = list(closes) + [None] * max(0, n - len(closes))
    close_list = close_list[:n]
    index_by_day = {day: i for i, day in enumerate(day_list)}

    def _next_priced(start: int) -> str | None:
        for j in range(start, n):
            value = close_list[j]
            if value is not None and value > 0:
                return day_list[j]
        return None

    deferred: dict[str, dict[str, Any]] = {}
    for marker in markers:
        raw = marker.get("date")
        if raw is None:
            continue
        day = str(raw)[:10]
        i = index_by_day.get(day)
        if i is None:
            # Marker before/after axis: start from first date.
            i = 0 if day < day_list[0] else n
        target = _next_priced(i if i < n else n)
        if target is None:
            continue
        row = dict(marker)
        row["date"] = target
        deferred[target] = row
    return [deferred[day] for day in day_list if day in deferred]


def markers_from_turtle_fills(fills: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Collapse turtle fills to position-change markers; ignore absolute fill prices."""
    markers: list[dict[str, Any]] = []
    prev_units = 0
    for fill in fills:
        day = fill.get("date")
        if day is None:
            continue
        units = int(fill.get("units_after") or 0)
        if units == prev_units:
            continue
        if prev_units == 0 and units != 0:
            kind = "open"
            side = "buy" if units > 0 else "sell"
        elif units == 0:
            kind = "close"
            side = "sell" if prev_units > 0 else "buy"
        elif (prev_units > 0) != (units > 0):
            kind = "reverse"
            side = "buy" if units > 0 else "sell"
        else:
            # Same-sign unit change (add/trim): no discrete marker for close-to-close book.
            prev_units = units
            continue
        markers.append({"date": str(day)[:10], "side": side, "kind": kind, "narrative": ""})
        prev_units = units
    return markers


def joint_rebase_curves(
    ibit_curve: Sequence[float | None],
    mstr_curve: Sequence[float | None],
    ibit_closes: Sequence[float | None],
    mstr_closes: Sequence[float | None],
) -> tuple[list[float | None], list[float | None]]:
    n = max(len(ibit_curve), len(mstr_curve), len(ibit_closes), len(mstr_closes))
    ibit_c = list(ibit_curve) + [None] * max(0, n - len(ibit_curve))
    mstr_c = list(mstr_curve) + [None] * max(0, n - len(mstr_curve))
    ibit_px = list(ibit_closes) + [None] * max(0, n - len(ibit_closes))
    mstr_px = list(mstr_closes) + [None] * max(0, n - len(mstr_closes))
    ibit_c, mstr_c, ibit_px, mstr_px = ibit_c[:n], mstr_c[:n], ibit_px[:n], mstr_px[:n]

    start = None
    for i in range(n):
        ip, mp = ibit_px[i], mstr_px[i]
        if ip is not None and ip > 0 and mp is not None and mp > 0:
            if ibit_c[i] is None or mstr_c[i] is None:
                continue
            start = i
            break
    ibit_out: list[float | None] = [None] * n
    mstr_out: list[float | None] = [None] * n
    if start is None:
        return ibit_out, mstr_out
    ibit_base = 1.0 + float(ibit_c[start])
    mstr_base = 1.0 + float(mstr_c[start])
    if ibit_base == 0 or mstr_base == 0:
        return ibit_out, mstr_out
    for i in range(start, n):
        if ibit_c[i] is None or mstr_c[i] is None:
            continue
        ibit_out[i] = (1.0 + float(ibit_c[i])) / ibit_base - 1.0
        mstr_out[i] = (1.0 + float(mstr_c[i])) / mstr_base - 1.0
    return ibit_out, mstr_out


def simulate_mstr_marker_window(
    dates: Sequence[str],
    mstr_closes: Sequence[Any],
    markers: Sequence[dict[str, Any]],
    *,
    fee_bps: float = FEE_BPS,
) -> dict[str, Any]:
    closes = [None if v is None else float(v) for v in mstr_closes]
    deferred = defer_markers_to_closes(markers, closes, dates)
    return simulate_marker_window(dates, closes, deferred, fee_bps=fee_bps)


def metrics_from_rebased_curve(
    curve: Sequence[float | None],
    dates: Sequence[str],
) -> dict[str, float | None]:
    """Metrics from the visible joint-rebased return curve (skips leading/mid None)."""
    levels: list[float] = []
    day_list: list[str] = []
    for day, value in zip(dates, curve):
        if value is None:
            continue
        levels.append(1.0 + float(value))
        day_list.append(str(day)[:10])
    if not levels:
        return {
            "total_return": None,
            "annualized_return": None,
            "sharpe": None,
            "max_drawdown": None,
        }
    return _metrics(levels, day_list)


def display_markers_for_mstr(
    markers: Sequence[dict[str, Any]],
    *,
    overlay: str,
) -> list[dict[str, Any]]:
    """Markers for MSTR line/pair chart: turtle drops add/trim; others pass through."""
    if str(overlay).startswith("turtle_"):
        return markers_from_turtle_fills(markers)
    return [dict(m) for m in markers]
