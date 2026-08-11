from __future__ import annotations

import pandas as pd

from config import Settings


def build_stats_by_window(
    bars: pd.DataFrame, vol_last: float, settings: Settings
) -> dict[str, dict]:
    df = bars.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date")
    last_date = df["date"].iloc[-1]
    out: dict[str, dict] = {}
    for key, spec in settings.stats_windows.items():
        kwargs = {k: v for k, v in spec.items() if k in ("years", "months", "days")}
        cutoff = last_date - pd.DateOffset(**kwargs)
        window = df[df["date"] >= cutoff]
        if window.empty:
            window = df
        truncated = bool(window["date"].iloc[0] > cutoff)
        vol = window["vol_close"].astype(float)
        u0 = float(window["underlying_close"].iloc[0])
        u1 = float(window["underlying_close"].iloc[-1])
        span = (window["date"].iloc[-1] - window["date"].iloc[0]).days / 365.25
        out[key] = {
            "vol_percentile": float((vol <= vol_last).sum() / len(vol) * 100.0),
            "vol_mean": float(vol.mean()),
            "vol_min": float(vol.min()),
            "vol_max": float(vol.max()),
            "underlying_return": float((u1 / u0 - 1.0) * 100.0) if u0 else 0.0,
            "actual_span": float(span),
            "truncated": truncated,
        }
    return out
