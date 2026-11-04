# -*- coding: utf-8 -*-
"""Align P_OPTION_OAS gates to a price calendar and build OL/LS books."""
from __future__ import annotations

import importlib.util
import math
from pathlib import Path
from typing import Any, Sequence

import pandas as pd

from metrics.options_cache import default_option_root
from metrics.window_return import (
    _buy_hold_curve,
    _metrics,
    _window_bounds,
    _with_trade_stats,
    merge_narrative_display_rows,
)

OAS_PROFILES = ("p_option_oas_ol", "p_option_oas_ls")
_GATE_CACHE: dict[tuple[str, int, int], pd.DataFrame] = {}
_IMPL: Any = None
_IMPL_PATH = Path(__file__).resolve().parents[2] / "web4_option" / "strategy" / "p_option_oas.py"


def _oas_impl() -> Any:
    """Load the option strategy file without shadowing the board ``strategy`` package."""
    global _IMPL
    if _IMPL is not None:
        return _IMPL
    import sys

    spec = importlib.util.spec_from_file_location("web4_p_option_oas", _IMPL_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(f"missing {_IMPL_PATH}")
    module = importlib.util.module_from_spec(spec)
    # dataclasses need the module registered before exec_module.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    _IMPL = module
    return module

_NUM_KEYS = (
    "price",
    "max_pain",
    "gap_iv",
    "gap_iv_l1",
    "gap_iv_l3",
    "put_call",
    "put_call_l1",
    "put_call_l3",
    "slope_22",
    "slope_22_l1",
    "slope_22_l3",
    "skew_25d",
)
_BOOL_KEYS = (
    "gap_bottom",
    "gap_top",
    "pcr_bottom",
    "pcr_top",
    "slope_bottom",
    "slope_top",
)
def _json_num(value: Any) -> float | None:
    try:
        if value is None or pd.isna(value):
            return None
    except (TypeError, ValueError):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def _empty_gates(n: int) -> dict[str, list[Any]]:
    gates: dict[str, list[Any]] = {key: [None] * n for key in _NUM_KEYS}
    for key in _BOOL_KEYS:
        gates[key] = [None] * n
    gates["narrative"] = ["none"] * n
    gates["skew_diag"] = ["abstain"] * n
    gates["target_ol"] = [0] * n
    gates["target_ls"] = [0] * n
    return gates


def load_oas_gates(ticker: str, option_root: Path | None = None) -> pd.DataFrame | None:
    """Full-history gates for *ticker*, cached by parquet mtime."""
    root = (option_root or default_option_root()).resolve()
    path = root / "data" / "oas_daily" / "parquet" / f"{str(ticker).strip().upper()}.parquet"
    if not path.is_file():
        return None
    stat = path.stat()
    key = (str(path), stat.st_mtime_ns, stat.st_size)
    cached = _GATE_CACHE.get(key)
    if cached is not None:
        return cached
    frame = pd.read_parquet(path)
    built = _oas_impl().build_p_option_oas(frame)
    _GATE_CACHE.clear()
    _GATE_CACHE[key] = built
    return built


def _lookup_rows(built: pd.DataFrame, dates: Sequence[str]) -> list[pd.Series | None]:
    if built is None or built.empty:
        return [None] * len(dates)
    indexed = built.drop_duplicates("date", keep="last").set_index("date")
    rows: list[pd.Series | None] = []
    for day in dates:
        try:
            row = indexed.loc[str(day)]
        except KeyError:
            rows.append(None)
            continue
        rows.append(row if isinstance(row, pd.Series) else None)
    return rows


def _targets(narratives: list[str], mode: str) -> list[int]:
    target = 0
    out: list[int] = []
    for narrative in narratives:
        if narrative == "bottom":
            target = 1
        elif narrative == "top":
            target = 0 if mode == "ol" else -1
        out.append(target)
    return out


def align_oas_gates(built: pd.DataFrame | None, dates: Sequence[str]) -> dict[str, list[Any]]:
    n = len(dates)
    gates = _empty_gates(n)
    if built is None or n == 0:
        return gates
    rows = _lookup_rows(built, dates)
    narratives: list[str] = []
    for i, row in enumerate(rows):
        if row is None:
            narratives.append("none")
            continue
        narratives.append(
            str(row["narrative"])
            if row["narrative"] in {"bottom", "top", "none", "conflict"}
            else "none"
        )
        for key in _NUM_KEYS:
            gates[key][i] = _json_num(row[key])
        for key in _BOOL_KEYS:
            flag = row[key]
            gates[key][i] = None if pd.isna(flag) else bool(flag)
        gates["narrative"][i] = narratives[-1]
        gates["skew_diag"][i] = str(row["skew_diag"] or "abstain")
    gates["narrative"] = narratives
    gates["target_ol"] = _targets(narratives, "ol")
    gates["target_ls"] = _targets(narratives, "ls")
    return gates


def _pack_book(
    dates: list[str],
    opens: list[Any],
    closes: list[Any],
    narratives: list[str],
    mode: str,
    fee_bps: float,
    simulate,
) -> dict[str, Any]:
    book = simulate(dates, opens, closes, narratives, mode, fee_bps=fee_bps)
    equity = [1.0 + float(value) for value in book["curve"]]
    book["buy_hold_curve"] = _buy_hold_curve(closes)
    book["metrics"] = _with_trade_stats(
        _metrics(equity, dates),
        closes,
        dates,
        sum(2 if row.get("action") == "reverse" else 1 for row in book["trades"]),
        list(book.get("closed_returns") or []),
    )
    book.pop("closed_returns", None)
    book["trades"] = merge_narrative_display_rows(
        book.get("trades") or [],
        dates,
        narratives,
        occupied_by="signal_date",
    )
    return book


def build_oas_overlay(
    ticker: str,
    series: dict[str, Any],
    *,
    option_root: Path | None = None,
    range_code: str = "ALL",
) -> dict[str, Any]:
    """Gates, position-change markers, and per-range books for one ticker."""
    dates = [str(d) for d in (series.get("dates") or [])]
    ohlc = series.get("ohlc") or {}
    opens = list(ohlc.get("open") or [])
    closes = list(ohlc.get("close") or [])
    built = load_oas_gates(ticker, option_root)
    gates = align_oas_gates(built, dates)
    narratives = list(gates["narrative"])
    empty_markers = {profile: [] for profile in OAS_PROFILES}
    empty_windows = {profile: {} for profile in OAS_PROFILES}
    if not dates:
        return {"gates": gates, "markers": empty_markers, "windows": empty_windows}

    impl = _oas_impl()
    fee = impl.fee_bps_for(ticker)
    simulate = impl.simulate_oas_book
    markers = {
        "p_option_oas_ol": simulate(dates, opens, closes, narratives, "ol", fee_bps=fee)["markers"],
        "p_option_oas_ls": simulate(dates, opens, closes, narratives, "ls", fee_bps=fee)["markers"],
    }
    windows: dict[str, dict[str, Any]] = {}
    bounds = _window_bounds(len(dates), series.get("range_windows") or {}, range_code)
    for mode, profile in (("ol", "p_option_oas_ol"), ("ls", "p_option_oas_ls")):
        packed: dict[str, Any] = {}
        for key, (start, end) in bounds.items():
            sl = slice(start, end + 1)
            packed[key] = _pack_book(
                dates[sl],
                opens[sl],
                closes[sl],
                narratives[sl],
                mode,
                fee,
                simulate,
            )
        windows[profile] = packed
    return {"gates": gates, "markers": markers, "windows": windows}
