from __future__ import annotations

import numpy as np
import pandas as pd


def expanding_percentile(
    series: pd.Series, value: float, years: int = 10
) -> tuple[float, float]:
    """Return (percentile 0-100, actual_years of sample used)."""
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
