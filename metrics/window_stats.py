"""详情页分窗口统计表：分位、均/高/低、区间收益。"""

from __future__ import annotations

import pandas as pd

from config import Settings


def build_stats_by_window(
    bars: pd.DataFrame, vol_last: float, settings: Settings
) -> dict[str, dict]:
    """按 settings.stats_windows（10Y…1M）切样本；历史不够则 truncated=True。"""
    df = bars.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date")
    last_date = df["date"].iloc[-1]
    has_ratio = "term_ratio" in df.columns
    ratio_all = df["term_ratio"].astype(float).dropna() if has_ratio else pd.Series(dtype=float)
    ratio_last = float(ratio_all.iloc[-1]) if not ratio_all.empty else None
    out: dict[str, dict] = {}
    for key, spec in settings.stats_windows.items():
        if spec.get("ytd"):
            cutoff = pd.Timestamp(year=int(last_date.year), month=1, day=1)
            # 年内首个交易日晚于 1/1 很常见；晚于 1 月上旬才算样本不足。
            truncated = bool(df["date"].iloc[0] > cutoff + pd.Timedelta(days=7))
        else:
            kwargs = {k: v for k, v in spec.items() if k in ("years", "months", "days")}
            cutoff = last_date - pd.DateOffset(**kwargs)
            truncated = bool(df["date"].iloc[0] > cutoff)
        window = df[df["date"] >= cutoff]
        if window.empty:
            window = df
        vol = window["vol_close"].astype(float)
        u0 = float(window["underlying_close"].iloc[0])
        u1 = float(window["underlying_close"].iloc[-1])
        span = (window["date"].iloc[-1] - window["date"].iloc[0]).days / 365.25
        entry = {
            "vol_percentile": float((vol <= vol_last).sum() / len(vol) * 100.0),
            "vol_mean": float(vol.mean()),
            "vol_min": float(vol.min()),
            "vol_max": float(vol.max()),
            "underlying_return": float((u1 / u0 - 1.0) * 100.0) if u0 else 0.0,
            "actual_span": float(span),
            "truncated": truncated,
        }
        if has_ratio and ratio_last is not None:
            ratio_w = window["term_ratio"].astype(float).dropna()
            entry["term_ratio_percentile"] = (
                float((ratio_w <= ratio_last).sum() / len(ratio_w) * 100.0)
                if not ratio_w.empty
                else None
            )
        out[key] = entry
    return out
