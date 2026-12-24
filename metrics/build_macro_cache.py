"""由宏观 parquet 生成 summary、族 cache 与各指标 cache。"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from config import MacroFamily, MacroIndicator, load_macro
from metrics.build_capex_cache import (
    capex_family_ids,
    capex_family_summary_row,
    rebuild_capex_family,
    try_capex_summary_rows,
    try_write_all_capex_families,
    write_all_capex_families,
)
from metrics.build_company_cash_cache import (
    company_family_ids,
    company_family_summary_row,
    rebuild_company_family,
)
from metrics.macro_transform import apply_transform, spread_series
from metrics.build_cn_macro_cache import cn_summary_group, write_cn_cache
from storage.file_lock import write_json_atomic
from storage.macro_store import read_macro_series

TAB_ORDER = ("rates", "inflation", "labor", "growth", "supply", "capex")


def _now_bj() -> str:
    return datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M:%S")


def _display_frame(indicator: MacroIndicator, data_dir: Path) -> pd.DataFrame:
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
    transformed = apply_transform(raw, indicator.transform, frequency=indicator.frequency)
    if transformed.empty:
        return transformed
    if "source" not in transformed.columns:
        last_source = str(raw.iloc[-1]["source"]) if "source" in raw.columns else ""
        transformed = transformed.copy()
        transformed["source"] = last_source
    return transformed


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
    cfg = load_macro()
    indicator = next((i for i in cfg.indicators if i.id == indicator_id), None)
    if indicator is None:
        raise KeyError(f"Unknown macro indicator id: {indicator_id}")
    display = _display_frame(indicator, data_dir)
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


def _indicator_by_id(cfg, series_id: str) -> MacroIndicator | None:
    return next((i for i in cfg.indicators if i.id == series_id), None)


def rebuild_macro_family(family_id: str, data_dir: Path) -> dict | None:
    """构建一族详情（含各图全历史）；未知 id 抛 KeyError。"""
    if family_id in capex_family_ids():
        return rebuild_capex_family(family_id, data_dir)
    if family_id in company_family_ids():
        return rebuild_company_family(family_id, data_dir)
    cfg = load_macro()
    family = next((f for f in cfg.families if f.id == family_id), None)
    if family is None:
        raise KeyError(f"Unknown macro family id: {family_id}")

    charts: list[dict] = []
    for chart in family.charts:
        detail = rebuild_macro_indicator(chart.series_id, data_dir)
        if detail is None:
            continue
        charts.append(
            {
                "series_id": chart.series_id,
                "role": chart.role,
                "unit": detail["unit"],
                "missing": detail["missing"],
                "latest": detail["latest"],
                "previous": detail["previous"],
                "as_of": detail["as_of"],
                "source": detail["source"],
                "dates": detail["dates"],
                "values": detail["values"],
            }
        )

    primary = _indicator_by_id(cfg, family.primary)
    if primary is None:
        raise KeyError(f"Unknown primary indicator: {family.primary}")
    primary_detail = rebuild_macro_indicator(family.primary, data_dir)
    if primary_detail is None:
        # hide_if_empty primary（罕见）：整族不写 cache
        return None

    payload = {
        "id": family.id,
        "tab": family.tab,
        "primary_series_id": family.primary,
        "show_subtabs": family.show_subtabs,
        "ui_hidden": family.ui_hidden,
        "combo_chart": family.combo_chart,
        "unit": primary_detail["unit"],
        "latest": primary_detail["latest"],
        "previous": primary_detail["previous"],
        "as_of": primary_detail["as_of"],
        "source": primary_detail["source"],
        "missing": primary_detail["missing"],
        "charts": charts,
    }
    if family.id == "market":
        keys = ["macro.footnotes.efa"]
        if primary_detail.get("source") == "fred":
            keys.append("macro.footnotes.eq_net_fred")
        payload["footnote_keys"] = keys
    return payload


def family_summary_row_from_detail(
    detail: dict,
    *,
    ui_hidden: bool | None = None,
    summary_as_charts: bool = False,
    combo_chart: bool | None = None,
    include_yoy: bool = False,
) -> dict:
    row: dict = {
        "id": detail["id"],
        "primary_series_id": detail["primary_series_id"],
        "show_subtabs": detail["show_subtabs"],
        "ui_hidden": bool(detail.get("ui_hidden")) if ui_hidden is None else ui_hidden,
        "summary_as_charts": summary_as_charts,
        "combo_chart": bool(detail.get("combo_chart")) if combo_chart is None else combo_chart,
        "unit": detail["unit"],
        "latest": detail["latest"],
        "previous": detail["previous"],
        "as_of": detail["as_of"],
        "source": detail["source"],
        "missing": detail["missing"],
        "charts": [
            {
                "series_id": c["series_id"],
                "role": c["role"],
                "unit": c["unit"],
                "missing": c["missing"],
                "latest": c["latest"],
                "previous": c["previous"],
                "as_of": c["as_of"],
                "source": c["source"],
            }
            for c in detail["charts"]
        ],
    }
    if include_yoy:
        row["yoy_delta"] = detail.get("yoy_delta")
        row["yoy_pct"] = detail.get("yoy_pct")
    return row


def _family_summary_row(family: MacroFamily, data_dir: Path) -> dict | None:
    detail = rebuild_macro_family(family.id, data_dir)
    if detail is None:
        return None
    return family_summary_row_from_detail(
        detail,
        ui_hidden=family.ui_hidden,
        summary_as_charts=family.summary_as_charts,
        combo_chart=family.combo_chart,
    )


def _summary_metric_row(
    *,
    row_id: str,
    family_id: str,
    series_id: str,
    unit: str,
    latest: float | None,
    previous: float | None,
    as_of: str | None,
    source: str | None,
    missing: bool,
) -> dict:
    return {
        "id": row_id,
        "family_id": family_id,
        "series_id": series_id,
        "unit": unit,
        "latest": latest,
        "previous": previous,
        "as_of": as_of,
        "source": source,
        "missing": missing,
    }


def _rates_summary_rows(data_dir: Path) -> list[dict]:
    """利率摘要：严格按 config.rates_summary 顺序，值来自 indicator cache。"""
    from config import get_macro_indicator

    cfg = load_macro()
    rows: list[dict] = []
    for spec in cfg.rates_summary:
        detail = rebuild_macro_indicator(spec.series_id, data_dir)
        if detail is None:
            ind = get_macro_indicator(spec.series_id)
            rows.append(
                _summary_metric_row(
                    row_id=spec.series_id,
                    family_id=spec.family_id,
                    series_id=spec.series_id,
                    unit=ind.unit,
                    latest=None,
                    previous=None,
                    as_of=None,
                    source=None,
                    missing=True,
                )
            )
            continue
        rows.append(
            _summary_metric_row(
                row_id=spec.series_id,
                family_id=spec.family_id,
                series_id=spec.series_id,
                unit=detail["unit"],
                latest=detail.get("latest"),
                previous=detail.get("previous"),
                as_of=detail.get("as_of"),
                source=detail.get("source"),
                missing=bool(detail.get("missing")),
            )
        )
    return rows


def _previous_capex_rows(data_dir: Path, summary: dict | None = None) -> list[dict]:
    """Capex rows from the last written summary, kept when the manual tables are bad."""
    if summary is None:
        path = data_dir / "cache" / "macro" / "summary.json"
        try:
            summary = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
    group = next((g for g in summary.get("groups") or [] if g.get("id") == "capex"), None)
    return list(group.get("families") or []) if group else []


def rebuild_macro_summary(data_dir: Path) -> dict:
    """四组 family 表 summary；利率另附 summary_rows。"""
    cfg = load_macro()
    groups: list[dict] = []
    for tab in TAB_ORDER:
        rows: list[dict] = []
        for family in cfg.families:
            if family.tab != tab:
                continue
            row = _family_summary_row(family, data_dir)
            if row is None:
                continue
            rows.append(row)
        if tab == "supply":
            for ticker in company_family_ids():
                rows.append(company_family_summary_row(ticker, data_dir))
        if tab == "capex":
            rows.extend(try_capex_summary_rows(data_dir, _previous_capex_rows(data_dir)))
        group: dict = {"id": tab, "families": rows, "indicators": []}
        if tab == "rates":
            group["summary_rows"] = _rates_summary_rows(data_dir)
        groups.append(group)
    groups.append(cn_summary_group(data_dir))
    return {"generated_at_bj": _now_bj(), "groups": groups}


def write_macro_summary(data_dir: Path, payload: dict) -> None:
    path = data_dir / "cache" / "macro" / "summary.json"
    write_json_atomic(path, payload)


def write_macro_indicator(data_dir: Path, payload: dict) -> None:
    path = data_dir / "cache" / "macro" / "indicators" / f"{payload['id']}.json"
    write_json_atomic(path, payload)


def write_macro_family(data_dir: Path, payload: dict) -> None:
    cache_key = payload.get("cache_id") or payload["id"]
    path = data_dir / "cache" / "macro" / "families" / f"{cache_key}.json"
    write_json_atomic(path, payload)


def _build_and_write_company_families(data_dir: Path) -> list[dict]:
    rows: list[dict] = []
    for ticker in company_family_ids():
        detail = rebuild_company_family(ticker, data_dir)
        write_macro_family(data_dir, detail)
        rows.append(family_summary_row_from_detail(detail))
    return rows


def _build_and_write_capex_families(
    data_dir: Path, *, strict: bool, previous: list[dict]
) -> list[dict]:
    from metrics.build_capex_cache import build_and_write_capex_families
    from ingest.capex_tables import CapexTableError

    try:
        payloads = build_and_write_capex_families(data_dir)
    except CapexTableError:
        if strict:
            raise
        return previous
    return [family_summary_row_from_detail(p, include_yoy=True) for p in payloads]


def rebuild_all_macro_cache(data_dir: Path) -> dict:
    """写 summary + 各族 JSON + 各指标 JSON（每个 family 仅算一次）。"""
    cfg = load_macro()
    prev_capex = _previous_capex_rows(data_dir)
    groups: list[dict] = []
    for tab in TAB_ORDER:
        rows: list[dict] = []
        for family in cfg.families:
            if family.tab != tab:
                continue
            detail = rebuild_macro_family(family.id, data_dir)
            path = data_dir / "cache" / "macro" / "families" / f"{family.id}.json"
            if detail is None:
                if path.exists():
                    path.unlink()
                continue
            write_macro_family(data_dir, detail)
            rows.append(
                family_summary_row_from_detail(
                    detail,
                    ui_hidden=family.ui_hidden,
                    summary_as_charts=family.summary_as_charts,
                    combo_chart=family.combo_chart,
                )
            )
        if tab == "supply":
            rows.extend(_build_and_write_company_families(data_dir))
        if tab == "capex":
            rows.extend(_build_and_write_capex_families(data_dir, strict=False, previous=prev_capex))
        group: dict = {"id": tab, "families": rows, "indicators": []}
        if tab == "rates":
            group["summary_rows"] = _rates_summary_rows(data_dir)
        groups.append(group)
    for indicator in cfg.indicators:
        detail = rebuild_macro_indicator(indicator.id, data_dir)
        if detail is None:
            path = data_dir / "cache" / "macro" / "indicators" / f"{indicator.id}.json"
            if path.exists():
                path.unlink()
            continue
        write_macro_indicator(data_dir, detail)
    write_cn_cache(data_dir)
    groups.append(cn_summary_group(data_dir))
    summary = {"generated_at_bj": _now_bj(), "groups": groups}
    write_macro_summary(data_dir, summary)
    return summary


def _upsert_summary_group(
    groups: list[dict],
    group_id: str,
    families_rows: list[dict],
    *,
    summary_rows: list[dict] | None = None,
) -> None:
    for group in groups:
        if group.get("id") == group_id:
            group["families"] = families_rows
            if summary_rows is not None:
                group["summary_rows"] = summary_rows
            return
    new_group: dict = {"id": group_id, "families": families_rows, "indicators": []}
    if summary_rows is not None:
        new_group["summary_rows"] = summary_rows
    order = list(TAB_ORDER) + ["cn"]
    insert_at = len(groups)
    if group_id in order:
        wanted = order.index(group_id)
        for idx, group in enumerate(groups):
            gid = group.get("id")
            if gid in order and order.index(gid) > wanted:
                insert_at = idx
                break
    groups.insert(insert_at, new_group)


def rebuild_macro_tab_cache(tab: str, data_dir: Path) -> dict:
    """仅重建某 tab 的族/指标 cache，并局部更新 summary（单遍构建）。"""
    if tab == "cn":
        write_cn_cache(data_dir)
        summary_path = data_dir / "cache" / "macro" / "summary.json"
        return json.loads(summary_path.read_text(encoding="utf-8"))
    cfg = load_macro()
    summary_path = data_dir / "cache" / "macro" / "summary.json"
    if summary_path.exists():
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
    else:
        summary = rebuild_macro_summary(data_dir)

    families_rows: list[dict] = []
    for family in cfg.families:
        if family.tab != tab:
            continue
        detail = rebuild_macro_family(family.id, data_dir)
        fam_path = data_dir / "cache" / "macro" / "families" / f"{family.id}.json"
        if detail is None:
            if fam_path.exists():
                fam_path.unlink()
            continue
        write_macro_family(data_dir, detail)
        families_rows.append(
            family_summary_row_from_detail(
                detail,
                ui_hidden=family.ui_hidden,
                summary_as_charts=family.summary_as_charts,
                combo_chart=family.combo_chart,
            )
        )

    company_rows: list[dict] | None = None
    capex_rows: list[dict] | None = None
    if tab in {"supply", "capex"}:
        company_rows = _build_and_write_company_families(data_dir)
        capex_rows = _build_and_write_capex_families(
            data_dir,
            strict=(tab == "capex"),
            previous=_previous_capex_rows(data_dir, summary),
        )
        if tab == "supply":
            families_rows.extend(company_rows)

    for indicator in cfg.indicators:
        if indicator.tab != tab:
            continue
        detail = rebuild_macro_indicator(indicator.id, data_dir)
        ind_path = data_dir / "cache" / "macro" / "indicators" / f"{indicator.id}.json"
        if detail is None:
            if ind_path.exists():
                ind_path.unlink()
            continue
        write_macro_indicator(data_dir, detail)

    groups = summary.get("groups") or []
    if tab in {"supply", "capex"}:
        if tab == "supply":
            supply_rows = families_rows
        else:
            company_ids = set(company_family_ids())
            existing = next((g for g in groups if g.get("id") == "supply"), None)
            supply_rows = [
                row
                for row in (existing.get("families") or [] if existing else [])
                if row.get("id") not in company_ids
            ]
            supply_rows.extend(company_rows or [])
        _upsert_summary_group(groups, "supply", supply_rows)
        _upsert_summary_group(groups, "capex", capex_rows or [])
        summary["groups"] = groups
    else:
        rates_rows = _rates_summary_rows(data_dir) if tab == "rates" else None
        _upsert_summary_group(groups, tab, families_rows, summary_rows=rates_rows)
        summary["groups"] = groups
    summary["generated_at_bj"] = _now_bj()
    write_macro_summary(data_dir, summary)
    return summary
