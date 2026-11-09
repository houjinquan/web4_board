"""由中国宏观 parquet 写 cn.json，并给出宏观总览卡片用的 group。"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from metrics.cn_macro import aggregate_holder, aggregate_ipo, margin_snapshot
from storage.cn_macro_store import read_holder, read_ipo, read_margin
from storage.file_lock import write_json_atomic

import pandas as pd


def _now_bj() -> str:
    return datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M:%S")


def _margin_block(frame: pd.DataFrame) -> dict:
    snap = margin_snapshot(frame)
    if frame is None or frame.empty:
        return {"dates": [], "columns": {}, **snap}
    dates = [pd.Timestamp(d).strftime("%Y-%m-%d") for d in frame["date"]]
    columns: dict[str, list[float | None]] = {}
    for key in frame.columns:
        if key == "date":
            continue
        columns[key] = [None if pd.isna(v) else float(v) for v in frame[key]]
    return {"dates": dates, "columns": columns, **snap}


def build_cn_payload(data_dir: Path) -> dict:
    margin = read_margin(data_dir)
    ipo = read_ipo(data_dir)
    holder = read_holder(data_dir)
    holder_for_agg = holder
    if not holder.empty:
        holder_for_agg = holder.copy()
        holder_for_agg["notice_date"] = pd.to_datetime(holder_for_agg["notice_date"])
    return {
        "generated_at_bj": _now_bj(),
        "margin": _margin_block(margin),
        "ipo": {
            "weekly": aggregate_ipo(ipo, "weekly"),
            "monthly": aggregate_ipo(ipo, "monthly"),
        },
        "holder": {
            "weekly": aggregate_holder(holder_for_agg, "weekly"),
            "monthly": aggregate_holder(holder_for_agg, "monthly"),
        },
    }


def cn_cache_path(data_dir: Path) -> Path:
    return data_dir / "cache" / "macro" / "cn.json"


def write_cn_cache(data_dir: Path) -> dict:
    payload = build_cn_payload(data_dir)
    write_json_atomic(cn_cache_path(data_dir), payload)
    _patch_summary_group(data_dir, payload)
    return payload


def cn_summary_group(data_dir: Path) -> dict:
    """宏观总览卡片：最新融资余额。"""
    snap = margin_snapshot(read_margin(data_dir))
    missing = snap["latest"] is None
    family = {
        "id": "cn_margin",
        "title": "中国宏观",
        "primary_series_id": "cn_margin_balance",
        "show_subtabs": False,
        "ui_hidden": False,
        "summary_as_charts": False,
        "combo_chart": False,
        "unit": "yi",
        "latest": snap["latest"],
        "previous": snap["previous"],
        "as_of": snap["as_of"],
        "source": "eastmoney",
        "missing": missing,
        "charts": [],
    }
    return {"id": "cn", "families": [family], "indicators": [], "summary_rows": []}


def _patch_summary_group(data_dir: Path, payload: dict) -> None:
    path = data_dir / "cache" / "macro" / "summary.json"
    if path.exists():
        summary = json.loads(path.read_text(encoding="utf-8"))
    else:
        summary = {"generated_at_bj": payload["generated_at_bj"], "groups": []}
    group = cn_summary_group(data_dir)
    groups = [g for g in (summary.get("groups") or []) if g.get("id") != "cn"]
    groups.append(group)
    summary["groups"] = groups
    summary["generated_at_bj"] = payload["generated_at_bj"]
    write_json_atomic(path, summary)
