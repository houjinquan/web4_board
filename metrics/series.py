"""按交易日窗口切序列：波动率、累计收益、标准 ATR、OHLC、背离点。"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from config import DonchianSettings, Settings, TurtleSettings, load_donchian, load_turtle
from metrics.divergence import detect_divergence
from metrics.realized_vol import realized_vol_annualized
from metrics.window_return import shares_before
from ingest.brk import read_brk
from ingest.mstr import read_mstr
from metrics.mstr_pair import align_closes_to_dates
from strategy.b_v_link import (
    B_V_LINK_IDS,
    compute_b_v_link,
    empty_b_v_link,
    load_leader_dates,
    slice_b_v_link,
)

IBIT_MSTR_MARKET_ID = "us_ibit_bitvx"
from strategy.donchian import compute_donchian
from strategy.p_v_link import slice_p_v_link, true_atr
from strategy.spx_follow import compute_market_p_v_link
from strategy.turtle import compute_turtle


def _tolist(series: pd.Series) -> list[float | None]:
    return [None if pd.isna(v) else float(v) for v in series]


def _volume_list(df: pd.DataFrame) -> list[float | None]:
    n = len(df)
    if n == 0 or "underlying_volume" not in df.columns:
        return [None] * n
    out: list[float | None] = []
    for v in df["underlying_volume"]:
        if v is None or pd.isna(v):
            out.append(None)
            continue
        fv = float(v)
        out.append(None if (not np.isfinite(fv) or fv <= 0) else fv)
    return out


def _ohlc_available(df: pd.DataFrame, prefix: str) -> bool:
    cols = [f"{prefix}_open", f"{prefix}_high", f"{prefix}_low", f"{prefix}_close"]
    if any(c not in df.columns for c in cols):
        return False
    return float(df[cols].notna().all(axis=1).mean()) >= 0.8


def _ohlc_block(df: pd.DataFrame, prefix: str) -> dict:
    n = len(df)
    empty = [None] * n

    def col(name: str) -> list[float | None]:
        key = f"{prefix}_{name}"
        if key not in df.columns:
            return empty
        return _tolist(df[key])

    return {
        "open": col("open"),
        "high": col("high"),
        "low": col("low"),
        "close": col("close"),
    }


def _empty_ohlc() -> dict:
    return {"open": [], "high": [], "low": [], "close": []}


def _empty_p_v_link() -> dict:
    return slice_p_v_link({}, [])


def _empty_donchian() -> dict:
    def variant() -> dict:
        return {"markers": [], "upper": [], "lower": []}

    return {"dates": [], "mid": variant(), "long": variant()}


def _empty_turtle() -> dict:
    def variant() -> dict:
        return {
            "fills": [],
            "stop": [],
            "entry_upper": [],
            "entry_lower": [],
            "exit_upper": [],
            "exit_lower": [],
            "carried_shares": 0.0,
            "carried_units": 0,
        }

    return {"dates": [], "mid": variant(), "long": variant()}


def _align_by_dates(values: list, full_dates: list[str], dates: list[str]) -> list:
    lookup = {day: index for index, day in enumerate(full_dates)}
    aligned = []
    for day in dates:
        index = lookup.get(day)
        aligned.append(None if index is None or index >= len(values) else values[index])
    return aligned


def _slice_donchian(full: dict, dates: list[str]) -> dict:
    if not dates or not full.get("dates"):
        return _empty_donchian()
    date_set = set(dates)

    def one(name: str) -> dict:
        book = full[name]
        return {
            "markers": [marker for marker in book["markers"] if marker["date"] in date_set],
            "upper": _align_by_dates(book["upper"], full["dates"], dates),
            "lower": _align_by_dates(book["lower"], full["dates"], dates),
        }

    return {"dates": list(dates), "mid": one("mid"), "long": one("long")}


def _slice_turtle(full: dict, dates: list[str]) -> dict:
    if not dates or not full.get("dates"):
        return _empty_turtle()
    date_set = set(dates)

    def one(name: str) -> dict:
        book = full[name]
        carried_shares, carried_units = shares_before(book["fills"], dates[0])
        return {
            "fills": [fill for fill in book["fills"] if fill["date"] in date_set],
            "stop": _align_by_dates(book["stop"], full["dates"], dates),
            "entry_upper": _align_by_dates(book["entry_upper"], full["dates"], dates),
            "entry_lower": _align_by_dates(book["entry_lower"], full["dates"], dates),
            "exit_upper": _align_by_dates(book["exit_upper"], full["dates"], dates),
            "exit_lower": _align_by_dates(book["exit_lower"], full["dates"], dates),
            "carried_shares": carried_shares,
            "carried_units": carried_units,
        }

    return {"dates": list(dates), "mid": one("mid"), "long": one("long")}


ALL_RANGE = "ALL"


def slice_bars_by_range(
    bars: pd.DataFrame, range_code: str, settings: Settings
) -> pd.DataFrame:
    """按图表 range 切窗口。ALL = 全部已有数据；YTD = 自然年 1/1 → 最新交易日；其它按交易日数。"""
    if bars.empty:
        return bars.copy()
    if range_code == ALL_RANGE:
        return bars.copy()
    df = bars
    if range_code == "YTD":
        work = df.copy()
        work["date"] = pd.to_datetime(work["date"])
        last = work["date"].iloc[-1]
        cutoff = pd.Timestamp(year=int(last.year), month=1, day=1)
        window = work[work["date"] >= cutoff]
        return window.copy() if not window.empty else work.copy()
    days = settings.range_trading_days.get(range_code, 66)
    if len(df) <= days:
        return df.copy()
    return df.iloc[-days:].copy()


def _slice_by_range(bars: pd.DataFrame, range_code: str, settings: Settings) -> pd.DataFrame:
    return slice_bars_by_range(bars, range_code, settings)


def chart_range_codes(settings: Settings) -> list[str]:
    """折线可用 range：交易日窗口、YTD，以及全部历史 ALL。"""
    return [*settings.range_trading_days.keys(), "YTD", ALL_RANGE]


def range_window_bounds(dates: list[str], settings: Settings) -> dict[str, list[int]]:
    """每个区间按钮在完整序列上的闭区间下标，右端为最新一根。"""
    n = len(dates)
    if n == 0:
        return {}
    last = n - 1
    bounds: dict[str, list[int]] = {}
    for code, days in settings.range_trading_days.items():
        start = 0 if n <= int(days) else n - int(days)
        bounds[code] = [start, last]
    last_ts = pd.Timestamp(dates[-1])
    cutoff = pd.Timestamp(year=int(last_ts.year), month=1, day=1)
    ytd_start = 0
    for i, raw in enumerate(dates):
        if pd.Timestamp(raw) >= cutoff:
            ytd_start = i
            break
    bounds["YTD"] = [ytd_start, last]
    bounds[ALL_RANGE] = [0, last]
    return bounds


def build_series_payload(
    bars: pd.DataFrame,
    range_code: str,
    settings: Settings,
    *,
    group: str | None = None,
    market_id: str | None = None,
    data_dir: Path | None = None,
    donchian: DonchianSettings | None = None,
    turtle: TurtleSettings | None = None,
) -> dict:
    """生成某一 range（如 3M）的前端图表数据。"""
    window = _slice_by_range(bars, range_code, settings)
    if window.empty:
        empty = {
            "dates": [],
            "vol": [],
            "underlying_volume": [],
            "underlying_return_pct": [],
            "realized_vol_pct": [],
            "atr": [],
            "divergence_markers": [],
            "underlying_ohlc": _empty_ohlc(),
            "vol_ohlc": _empty_ohlc(),
            "underlying_ohlc_available": False,
            "vol_ohlc_available": False,
            "p_v_link": _empty_p_v_link(),
            "b_v_link": empty_b_v_link(),
            "donchian": _empty_donchian(),
            "turtle": _empty_turtle(),
            "range_windows": {},
        }
        if market_id == IBIT_MSTR_MARKET_ID:
            empty["mstr_close"] = []
            empty["mstr_available"] = False
        return empty

    window = window.copy()
    window["date"] = pd.to_datetime(window["date"])
    base = float(window["underlying_close"].iloc[0])
    ret_pct = (window["underlying_close"] / base - 1.0) * 100.0
    atr_n = int(settings.p_v_link.atr_n)
    rv_n = int(settings.realized_vol_window)
    n = len(window)
    warm_n = n + max(atr_n, rv_n) + 1
    if len(bars) > n:
        warm = bars.iloc[-warm_n:].copy()
    else:
        warm = bars.copy()

    def _hlc(prefix: str) -> tuple[pd.Series, pd.Series, pd.Series]:
        c = warm[f"{prefix}_close"].astype(float)
        h = warm[f"{prefix}_high"].astype(float) if f"{prefix}_high" in warm.columns else c
        lo = warm[f"{prefix}_low"].astype(float) if f"{prefix}_low" in warm.columns else c
        return h.fillna(c), lo.fillna(c), c

    u_high, u_low, u_close = _hlc("underlying")
    atr_list = _tolist(pd.Series(true_atr(u_high, u_low, u_close, atr_n).iloc[-n:]).reset_index(drop=True))
    rv_list = _tolist(pd.Series(realized_vol_annualized(u_close, rv_n).iloc[-n:]).reset_index(drop=True))

    markers: list[dict] = []
    if len(window) >= 6:
        for i in range(5, len(window)):
            sub = window.iloc[: i + 1]
            ret_5d = float(
                sub["underlying_close"].iloc[-1] / sub["underlying_close"].iloc[-6] - 1.0
            )
            vol_series = sub.set_index("date")["vol_close"]
            vol_last = float(vol_series.iloc[-1])
            from metrics.percentile import expanding_percentile

            vol_pct, _ = expanding_percentile(
                vol_series, vol_last, years=settings.percentile_years
            )
            vol_chg = float(vol_series.iloc[-1] - vol_series.iloc[-6])
            code, msg = detect_divergence(ret_5d, vol_pct, vol_chg, settings)
            if code != "none":
                markers.append(
                    {
                        "date": sub["date"].iloc[-1].strftime("%Y-%m-%d"),
                        "code": code,
                        "message": msg,
                    }
                )

    dates = [d.strftime("%Y-%m-%d") for d in window["date"]]
    pv_full = compute_market_p_v_link(bars, settings, market_id or "", data_dir)
    if market_id in B_V_LINK_IDS and data_dir is not None:
        bv_full = compute_b_v_link(
            market_id,
            bars,
            pv_full,
            read_brk(data_dir),
            leader_dates=load_leader_dates(data_dir),
        )
    else:
        bv_full = empty_b_v_link()
    payload = {
        "dates": dates,
        "vol": _tolist(window["vol_close"]),
        "underlying_volume": _volume_list(window),
        "underlying_return_pct": _tolist(ret_pct),
        "realized_vol_pct": rv_list,
        "atr": atr_list,
        "divergence_markers": markers,
        "underlying_ohlc": _ohlc_block(window, "underlying"),
        "vol_ohlc": _ohlc_block(window, "vol"),
        "underlying_ohlc_available": _ohlc_available(window, "underlying"),
        "vol_ohlc_available": _ohlc_available(window, "vol"),
        "p_v_link": slice_p_v_link(pv_full, dates),
        "b_v_link": slice_b_v_link(bv_full, dates),
        "donchian": _slice_donchian(
            compute_donchian(bars, donchian or load_donchian(group or "index")), dates
        ),
        "turtle": _slice_turtle(
            compute_turtle(bars, turtle or load_turtle(group or "index")), dates
        ),
        "range_windows": range_window_bounds(dates, settings) if range_code == ALL_RANGE else {},
    }
    if market_id == IBIT_MSTR_MARKET_ID and data_dir is not None:
        mstr = read_mstr(data_dir)
        if mstr.empty:
            payload["mstr_close"] = [None] * len(dates)
            payload["mstr_available"] = False
        else:
            frame_dates = [pd.Timestamp(d).strftime("%Y-%m-%d") for d in mstr["date"]]
            closes = mstr["close"].tolist()
            aligned = align_closes_to_dates(dates, frame_dates, closes)
            payload["mstr_close"] = aligned
            payload["mstr_available"] = any(v is not None for v in aligned)
    elif market_id == IBIT_MSTR_MARKET_ID:
        payload["mstr_close"] = [None] * len(dates)
        payload["mstr_available"] = False
    return payload
