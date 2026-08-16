"""标的收盘价的滚动年化已实现波动（百分比）。"""

from __future__ import annotations

import numpy as np
import pandas as pd


def realized_vol_annualized(closes: pd.Series, window: int = 20) -> pd.Series:
    """对数收益滚动标准差 × √252 × 100。"""
    log_ret = np.log(closes.astype(float) / closes.astype(float).shift(1))
    rolling_std = log_ret.rolling(window=window, min_periods=window).std()
    return rolling_std * np.sqrt(252) * 100.0
