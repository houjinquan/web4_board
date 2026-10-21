"""唐奇安 mid / long：收盘突破因果通道，整仓多空。"""

from __future__ import annotations

from typing import Any

import pandas as pd

from config import DonchianSettings
from strategy.p_v_link import donchian_upper_lower


def _nullable(series: pd.Series) -> list[float | None]:
    return [None if pd.isna(v) else float(v) for v in series]


def _variant_book(high: pd.Series, low: pd.Series, close: pd.Series, dates: list[str], n: int) -> dict[str, Any]:
    upper, lower = donchian_upper_lower(high, low, n)
    markers: list[dict[str, str]] = []
    position = "flat"
    for i in range(len(close)):
        up = upper.iloc[i]
        lo = lower.iloc[i]
        price = close.iloc[i]
        if pd.isna(up) or pd.isna(lo) or pd.isna(price):
            continue
        if float(price) > float(up):
            if position == "long":
                continue
            markers.append({
                "date": dates[i],
                "side": "buy",
                "kind": "open" if position == "flat" else "reverse",
            })
            position = "long"
        elif float(price) < float(lo):
            if position == "short":
                continue
            markers.append({
                "date": dates[i],
                "side": "sell",
                "kind": "open" if position == "flat" else "reverse",
            })
            position = "short"
    return {"markers": markers, "upper": _nullable(upper), "lower": _nullable(lower)}


def compute_donchian(bars: pd.DataFrame, settings: DonchianSettings) -> dict[str, Any]:
    """对整段 bars 做因果唐奇安。缺 high/low 时用 close。"""
    df = bars.copy()
    df["date"] = pd.to_datetime(df["date"]).dt.normalize()
    df = df.sort_values("date").reset_index(drop=True)
    close = df["underlying_close"].astype(float)
    high = df["underlying_high"].astype(float) if "underlying_high" in df.columns else close
    low = df["underlying_low"].astype(float) if "underlying_low" in df.columns else close
    high = high.fillna(close)
    low = low.fillna(close)
    dates = [d.strftime("%Y-%m-%d") for d in df["date"]]
    return {
        "dates": dates,
        "mid": _variant_book(high, low, close, dates, settings.mid.n),
        "long": _variant_book(high, low, close, dates, settings.long.n),
    }
