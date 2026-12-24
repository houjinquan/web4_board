"""标普期限 Term ratio：VIX / 期限 VIX，只在两边都有收盘的共同交易日上计算。"""

from __future__ import annotations

import numpy as np
import pandas as pd

TERM_BASE_ID = "us_spx_vix"
TERM_BOARD = "term"


def join_term_base(term_bars: pd.DataFrame, base_bars: pd.DataFrame) -> pd.DataFrame:
    """期限序列按共同交易日裁剪，并附加基准 VIX 收盘 `base_vol_close`。"""
    if term_bars.empty or base_bars.empty:
        empty = term_bars.iloc[0:0].copy()
        empty["base_vol_close"] = pd.Series(dtype=float)
        return empty
    base = base_bars[["date", "vol_close"]].copy()
    base["date"] = pd.to_datetime(base["date"])
    base = base.dropna(subset=["vol_close"]).drop_duplicates("date", keep="last")
    base = base.rename(columns={"vol_close": "base_vol_close"})
    out = term_bars.copy()
    out["date"] = pd.to_datetime(out["date"])
    out = out.dropna(subset=["vol_close"])
    out = out[out["vol_close"].astype(float) > 0]
    out = out.merge(base, on="date", how="inner")
    return out.sort_values("date").reset_index(drop=True)


def add_term_ratio(df: pd.DataFrame) -> pd.DataFrame:
    """比值 = VIX / 期限；比值变化率 = 相对上一交易日的百分比变化。"""
    out = df.copy()
    ratio = out["base_vol_close"].astype(float) / out["vol_close"].astype(float)
    ratio = ratio.where(np.isfinite(ratio))
    prev = ratio.shift(1)
    change = (ratio / prev - 1.0) * 100.0
    out["term_ratio"] = ratio
    out["term_ratio_change_pct"] = change.where(np.isfinite(change))
    return out
