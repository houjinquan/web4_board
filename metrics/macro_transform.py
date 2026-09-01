"""宏观展示口径：level / yoy / mom / diff / level_thousands / level_trillions，以及利差相减。"""

from __future__ import annotations

import pandas as pd


def apply_transform(
    df: pd.DataFrame,
    transform: str,
    frequency: str = "monthly",
) -> pd.DataFrame:
    """对含 date/value 的序列施加展示变换；返回有效点（含可选 source）。"""
    if df is None or df.empty:
        return pd.DataFrame(columns=["date", "value"])
    out = df.copy()
    out["date"] = pd.to_datetime(out["date"]).dt.normalize()
    out["value"] = pd.to_numeric(out["value"], errors="coerce")
    out = out.dropna(subset=["value"]).sort_values("date").reset_index(drop=True)
    if out.empty:
        return pd.DataFrame(columns=["date", "value"])

    if transform == "level_thousands":
        cols = ["date", "value"] + (["source"] if "source" in out.columns else [])
        result = out[cols].copy()
        result["value"] = result["value"] / 1000.0
        return result.reset_index(drop=True)

    if transform == "level_trillions":
        # FRED 债务/联储持仓多为百万美元 → 万亿美元
        cols = ["date", "value"] + (["source"] if "source" in out.columns else [])
        result = out[cols].copy()
        result["value"] = result["value"] / 1_000_000.0
        return result.reset_index(drop=True)

    if transform == "level":
        cols = ["date", "value"] + (["source"] if "source" in out.columns else [])
        return out[cols].reset_index(drop=True)

    if transform == "yoy":
        lag = 4 if frequency == "quarterly" else 12
        if len(out) <= lag:
            return pd.DataFrame(columns=["date", "value"])
        prev = out["value"].shift(lag)
        vals = (out["value"] / prev - 1.0) * 100.0
        result = out.loc[vals.notna(), ["date"]].copy()
        result["value"] = vals[vals.notna()].to_numpy()
        if "source" in out.columns:
            result["source"] = out.loc[vals.notna(), "source"].to_numpy()
        return result.reset_index(drop=True)

    if transform == "mom":
        if len(out) <= 1:
            return pd.DataFrame(columns=["date", "value"])
        prev = out["value"].shift(1)
        vals = (out["value"] / prev - 1.0) * 100.0
        result = out.loc[vals.notna(), ["date"]].copy()
        result["value"] = vals[vals.notna()].to_numpy()
        if "source" in out.columns:
            result["source"] = out.loc[vals.notna(), "source"].to_numpy()
        return result.reset_index(drop=True)

    if transform == "diff":
        if len(out) <= 1:
            return pd.DataFrame(columns=["date", "value"])
        vals = out["value"].diff()
        result = out.loc[vals.notna(), ["date"]].copy()
        result["value"] = vals[vals.notna()].to_numpy()
        if "source" in out.columns:
            result["source"] = out.loc[vals.notna(), "source"].to_numpy()
        return result.reset_index(drop=True)

    raise ValueError(f"Unknown transform: {transform}")


def spread_series(left: pd.DataFrame, right: pd.DataFrame) -> pd.DataFrame:
    """按 date inner join，value = left - right。"""
    if left is None or right is None or left.empty or right.empty:
        return pd.DataFrame(columns=["date", "value"])
    l = left.copy()
    r = right.copy()
    l["date"] = pd.to_datetime(l["date"]).dt.normalize()
    r["date"] = pd.to_datetime(r["date"]).dt.normalize()
    l["value"] = pd.to_numeric(l["value"], errors="coerce")
    r["value"] = pd.to_numeric(r["value"], errors="coerce")
    l = l.dropna(subset=["value"])
    r = r.dropna(subset=["value"])
    merged = l.merge(r, on="date", suffixes=("_l", "_r"), how="inner")
    if merged.empty:
        return pd.DataFrame(columns=["date", "value"])
    return pd.DataFrame({
        "date": merged["date"],
        "value": merged["value_l"] - merged["value_r"],
    }).sort_values("date").reset_index(drop=True)
