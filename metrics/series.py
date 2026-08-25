"""按交易日窗口切序列：波动率、累计收益、已实现波动、OHLC、背离点。"""

from __future__ import annotations

import pandas as pd

from config import Settings
from metrics.divergence import detect_divergence
from metrics.realized_vol import realized_vol_annualized


def _tolist(series: pd.Series) -> list[float | None]:
    return [None if pd.isna(v) else float(v) for v in series]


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


def slice_bars_by_range(
    bars: pd.DataFrame, range_code: str, settings: Settings
) -> pd.DataFrame:
    """按图表 range 切窗口。YTD = 自然年 1/1 → 最新交易日；其它按交易日数。"""
    if bars.empty:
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
    """折线可用 range：交易日窗口 + YTD。"""
    return [*settings.range_trading_days.keys(), "YTD"]


def build_series_payload(
    bars: pd.DataFrame, range_code: str, settings: Settings
) -> dict:
    """生成某一 range（如 3M）的前端图表数据。"""
    window = _slice_by_range(bars, range_code, settings)
    if window.empty:
        return {
            "dates": [],
            "vol": [],
            "underlying_return_pct": [],
            "realized_vol_pct": [],
            "divergence_markers": [],
            "underlying_ohlc": _empty_ohlc(),
            "vol_ohlc": _empty_ohlc(),
            "underlying_ohlc_available": False,
            "vol_ohlc_available": False,
        }

    window = window.copy()
    window["date"] = pd.to_datetime(window["date"])
    base = float(window["underlying_close"].iloc[0])
    ret_pct = (window["underlying_close"] / base - 1.0) * 100.0
    rv_lookback = int(settings.realized_vol_window)
    n = len(window)
    if len(bars) > n:
        warm = bars.iloc[-(n + rv_lookback) :].copy()
    else:
        warm = bars.copy()
    warm = warm.copy()
    warm["date"] = pd.to_datetime(warm["date"])
    rv_warm = realized_vol_annualized(
        warm.set_index("date")["underlying_close"],
        window=rv_lookback,
    )
    rv = rv_warm.iloc[-n:]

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

    return {
        "dates": [d.strftime("%Y-%m-%d") for d in window["date"]],
        "vol": _tolist(window["vol_close"]),
        "underlying_return_pct": _tolist(ret_pct),
        "realized_vol_pct": _tolist(pd.Series(rv).reset_index(drop=True)),
        "divergence_markers": markers,
        "underlying_ohlc": _ohlc_block(window, "underlying"),
        "vol_ohlc": _ohlc_block(window, "vol"),
        "underlying_ohlc_available": _ohlc_available(window, "underlying"),
        "vol_ohlc_available": _ohlc_available(window, "vol"),
    }
