"""由宏观 parquet 生成 summary 与各指标 cache。"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from config import MacroIndicator, load_macro, load_settings
from metrics.macro_transform import apply_transform, spread_series
from storage.file_lock import write_json_atomic
from storage.macro_store import read_macro_series

TAB_ORDER = ("rates", "inflation", "labor", "growth")


def _now_bj() -> str:
    return datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M:%S")


def _trim(df: pd.DataFrame, years: int) -> pd.DataFrame:
    if df.empty:
        return df
    cutoff = pd.Timestamp(date.today() - timedelta(days=365 * years)).normalize()
    out = df[df["date"] >= cutoff].copy()
    return out.reset_index(drop=True)


def _display_frame(indicator: MacroIndicator, data_dir: Path, years: int) -> pd.DataFrame:
    raw = read_macro_series(indicator.raw, data_dir)
    if raw.empty and indicator.compute_fallback:
        left_id, right_id = indicator.compute_fallback
        left = read_macro_series(left_id, data_dir)
        right = read_macro_series(right_id, data_dir)
        raw = spread_series(left, right)
        if not raw.empty:
            raw = raw.copy()
            raw["source"] = "computed"
    if raw.empty:
        return pd.DataFrame(columns=["date", "value", "source"])
    transformed = apply_transform(raw, indicator.transform)
    if transformed.empty:
        return transformed
    if "source" not in transformed.columns:
        last_source = str(raw.iloc[-1]["source"]) if "source" in raw.columns else ""
        transformed = transformed.copy()
        transformed["source"] = last_source
    return _trim(transformed, years)


def _row_payload(indicator: MacroIndicator, display: pd.DataFrame) -> dict:
    if display.empty:
        return {
            "id": indicator.id,
            "unit": indicator.unit,
            "frequency": indicator.frequency,
            "latest": None,
            "previous": None,
            "as_of": None,
            "source": None,
            "missing": True,
            "tab": indicator.tab,
        }
    latest = float(display.iloc[-1]["value"])
    previous = float(display.iloc[-2]["value"]) if len(display) >= 2 else None
    as_of = pd.Timestamp(display.iloc[-1]["date"]).strftime("%Y-%m-%d")
    source = str(display.iloc[-1]["source"]) if "source" in display.columns else ""
    return {
        "id": indicator.id,
        "unit": indicator.unit,
        "frequency": indicator.frequency,
        "latest": latest,
        "previous": previous,
        "as_of": as_of,
        "source": source,
        "missing": False,
        "tab": indicator.tab,
    }


def rebuild_macro_indicator(indicator_id: str, data_dir: Path) -> dict | None:
    """构建单指标详情；hide_if_empty 且无点返回 None。"""
    settings = load_settings()
    cfg = load_macro()
    indicator = next((i for i in cfg.indicators if i.id == indicator_id), None)
    if indicator is None:
        raise KeyError(f"Unknown macro indicator id: {indicator_id}")
    display = _display_frame(indicator, data_dir, settings.backfill_years)
    if display.empty and indicator.hide_if_empty:
        return None
    row = _row_payload(indicator, display)
    dates = [pd.Timestamp(d).strftime("%Y-%m-%d") for d in display["date"]] if not display.empty else []
    values = [float(v) for v in display["value"]] if not display.empty else []
    return {
        **row,
        "dates": dates,
        "values": values,
    }


def rebuild_macro_summary(data_dir: Path) -> dict:
    """四组指标表 summary。"""
    settings = load_settings()
    cfg = load_macro()
    groups: list[dict] = []
    for tab in TAB_ORDER:
        rows: list[dict] = []
        for indicator in cfg.indicators:
            if indicator.tab != tab:
                continue
            display = _display_frame(indicator, data_dir, settings.backfill_years)
            if display.empty and indicator.hide_if_empty:
                continue
            row = _row_payload(indicator, display)
            rows.append({k: row[k] for k in (
                "id", "unit", "frequency", "latest", "previous", "as_of", "source", "missing"
            )})
        groups.append({"id": tab, "indicators": rows})
    return {"generated_at_bj": _now_bj(), "groups": groups}


def write_macro_summary(data_dir: Path, payload: dict) -> None:
    path = data_dir / "cache" / "macro" / "summary.json"
    write_json_atomic(path, payload)


def write_macro_indicator(data_dir: Path, payload: dict) -> None:
    path = data_dir / "cache" / "macro" / "indicators" / f"{payload['id']}.json"
    write_json_atomic(path, payload)


def rebuild_all_macro_cache(data_dir: Path) -> dict:
    """写 summary + 各详情 JSON。"""
    summary = rebuild_macro_summary(data_dir)
    write_macro_summary(data_dir, summary)
    cfg = load_macro()
    for indicator in cfg.indicators:
        detail = rebuild_macro_indicator(indicator.id, data_dir)
        if detail is None:
            path = data_dir / "cache" / "macro" / "indicators" / f"{indicator.id}.json"
            if path.exists():
                path.unlink()
            continue
        write_macro_indicator(data_dir, detail)
    return summary
