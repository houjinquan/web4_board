"""标普期限 Term ratio：VIX / 期限 VIX，只在两边都有收盘的共同交易日上计算。"""

from __future__ import annotations

import numpy as np
import pandas as pd

TERM_BASE_ID = "us_spx_vix"
TERM_BOARD = "term"
TERM_L1_YEARS = 1
TERM_L1_MIN_SAMPLES = 200
TERM_L3_YEARS = 3
TERM_L3_MIN_SAMPLES = 252
TERM_PERCENTILE_COLUMNS = (
    "vol_l1_pct",
    "vol_l3_pct",
    "base_vol_l1_pct",
    "base_vol_l3_pct",
    "term_ratio_l1_pct",
    "term_ratio_l3_pct",
    "term_ratio_change_l1_pct",
    "term_ratio_change_l3_pct",
)


def trailing_percentile(
    dates: pd.Series | pd.DatetimeIndex,
    values: pd.Series,
    years: int,
    min_samples: int,
) -> pd.Series:
    """严格因果滚动分位（与 P_V_LINK 同口径）：近 years 自然年，最少 min_samples。"""
    ts_dates = pd.DatetimeIndex(pd.to_datetime(dates))
    ds = ts_dates.to_numpy()
    cutoffs = (ts_dates - pd.DateOffset(years=years)).to_numpy()
    starts = np.searchsorted(ds, cutoffs, side="left")
    vals = pd.to_numeric(values, errors="coerce").to_numpy(dtype=float, copy=False)
    finite = np.isfinite(vals)
    n = len(vals)
    out = np.full(n, np.nan, dtype=float)
    for i in range(n):
        if not finite[i]:
            continue
        lo = int(starts[i])
        window = vals[lo : i + 1][finite[lo : i + 1]]
        if len(window) < min_samples:
            continue
        out[i] = float((window <= vals[i]).sum() / len(window) * 100.0)
    return pd.Series(out, index=values.index, dtype=float)


def join_term_base(term_bars: pd.DataFrame, base_bars: pd.DataFrame) -> pd.DataFrame:
    """期限序列按共同交易日裁剪，并附加基准 VIX 收盘及其全历史 L1/L3 分位。"""
    if term_bars.empty or base_bars.empty:
        empty = term_bars.iloc[0:0].copy()
        for col in ("base_vol_close", "base_vol_l1_pct", "base_vol_l3_pct"):
            empty[col] = pd.Series(dtype=float)
        return empty
    base = base_bars[["date", "vol_close"]].copy()
    base["date"] = pd.to_datetime(base["date"])
    base = (
        base.dropna(subset=["vol_close"])
        .drop_duplicates("date", keep="last")
        .sort_values("date")
        .reset_index(drop=True)
    )
    base = base.rename(columns={"vol_close": "base_vol_close"})
    base["base_vol_l1_pct"] = trailing_percentile(
        base["date"], base["base_vol_close"], TERM_L1_YEARS, TERM_L1_MIN_SAMPLES
    )
    base["base_vol_l3_pct"] = trailing_percentile(
        base["date"], base["base_vol_close"], TERM_L3_YEARS, TERM_L3_MIN_SAMPLES
    )
    out = term_bars.copy()
    out["date"] = pd.to_datetime(out["date"])
    out = out.dropna(subset=["vol_close"])
    out = out[out["vol_close"].astype(float) > 0]
    out = out.merge(base, on="date", how="inner")
    return out.sort_values("date").reset_index(drop=True)


def add_term_ratio(df: pd.DataFrame) -> pd.DataFrame:
    """比值 = VIX / 期限；比值变化率 = 相对上一交易日的百分比变化；并附 4 组 L1/L3 分位。"""
    out = df.copy()
    out["date"] = pd.to_datetime(out["date"])
    ratio = out["base_vol_close"].astype(float) / out["vol_close"].astype(float)
    ratio = ratio.where(np.isfinite(ratio))
    prev = ratio.shift(1)
    change = (ratio / prev - 1.0) * 100.0
    change = change.where(np.isfinite(change))
    out["term_ratio"] = ratio
    out["term_ratio_change_pct"] = change

    dates = out["date"]
    out["vol_l1_pct"] = trailing_percentile(
        dates, out["vol_close"], TERM_L1_YEARS, TERM_L1_MIN_SAMPLES
    )
    out["vol_l3_pct"] = trailing_percentile(
        dates, out["vol_close"], TERM_L3_YEARS, TERM_L3_MIN_SAMPLES
    )
    if "base_vol_l1_pct" not in out.columns:
        out["base_vol_l1_pct"] = trailing_percentile(
            dates, out["base_vol_close"], TERM_L1_YEARS, TERM_L1_MIN_SAMPLES
        )
    if "base_vol_l3_pct" not in out.columns:
        out["base_vol_l3_pct"] = trailing_percentile(
            dates, out["base_vol_close"], TERM_L3_YEARS, TERM_L3_MIN_SAMPLES
        )
    out["term_ratio_l1_pct"] = trailing_percentile(
        dates, out["term_ratio"], TERM_L1_YEARS, TERM_L1_MIN_SAMPLES
    )
    out["term_ratio_l3_pct"] = trailing_percentile(
        dates, out["term_ratio"], TERM_L3_YEARS, TERM_L3_MIN_SAMPLES
    )
    out["term_ratio_change_l1_pct"] = trailing_percentile(
        dates, out["term_ratio_change_pct"], TERM_L1_YEARS, TERM_L1_MIN_SAMPLES
    )
    out["term_ratio_change_l3_pct"] = trailing_percentile(
        dates, out["term_ratio_change_pct"], TERM_L3_YEARS, TERM_L3_MIN_SAMPLES
    )
    return out
