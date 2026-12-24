"""波动率历史分位（默认近 10 年样本）。"""

from __future__ import annotations

import numpy as np
import pandas as pd


def expanding_percentile(
    series: pd.Series, value: float, years: int = 10
) -> tuple[float, float]:
    """返回 (0–100 分位, 实际用到的样本年数)。样本不足 10 点则用全历史。"""
    s = series.dropna().astype(float)
    if s.empty:
        return 0.0, 0.0
    if len(s) >= 2:
        last_date = s.index[-1]
        if isinstance(last_date, pd.Timestamp):
            cutoff = last_date - pd.DateOffset(years=years)
            window = s[s.index >= cutoff]
            if len(window) >= 10:
                s = window
    actual_years = 0.0
    if len(s) >= 2 and isinstance(s.index[0], pd.Timestamp):
        actual_years = (s.index[-1] - s.index[0]).days / 365.25
    rank = (s <= value).sum() / len(s) * 100.0
    return float(rank), float(actual_years)


def trailing_percentile(
    dates: pd.Series | pd.DatetimeIndex,
    values: pd.Series,
    years: int,
    min_samples: int,
) -> pd.Series:
    """严格因果滚动分位：近 years 自然年，最少 min_samples（O(N log N) 窗口定位）。"""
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
