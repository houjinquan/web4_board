"""Build Capex tab family cache from company cash parquet and manual tables."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from ingest.capex_tables import CapexTableError, load_capex_forecast, load_capex_guidance
from ingest.company_cash import CAPEX_TAB_TICKERS, capex_cache_id
from metrics.capex_annual import (
    build_company_annual_panel,
    build_compare_panel,
    calendar_year_complete,
    quarter_yoy,
    sum_capex_in_period,
)
from metrics.build_company_cash_cache import (
    _footnote_keys,
    _opt_float,
    _series_stats,
    COMPANY_UNIT,
)
from storage.company_cash_store import read_company_cash

logger = logging.getLogger(__name__)

CAPEX_CHARTS: tuple[tuple[str, str], ...] = (
    ("ocf", "ocf"),
    ("capex", "capex"),
    ("gap", "gap"),
)
CAPEX_PRIMARY = "capex"


def capex_family_ids() -> tuple[str, ...]:
    return ("six",) + CAPEX_TAB_TICKERS


def _default_current_year() -> int:
    return datetime.now(ZoneInfo("Asia/Shanghai")).year


def _read_frames(data_dir: Path) -> dict[str, pd.DataFrame]:
    return {ticker: read_company_cash(ticker, data_dir) for ticker in CAPEX_TAB_TICKERS}


def _six_year_total(frames: dict[str, pd.DataFrame], year: int) -> float | None:
    if not all(
        calendar_year_complete(frames.get(ticker), year) for ticker in CAPEX_TAB_TICKERS
    ):
        return None
    total = 0.0
    for ticker in CAPEX_TAB_TICKERS:
        part = sum_capex_in_period(
            frames[ticker], f"{year}-01-01", f"{year}-12-31"
        )
        if part is None:
            return None
        total += part
    return total


def _six_latest_previous(
    frames: dict[str, pd.DataFrame], current_year: int
) -> tuple[int | None, float | None, float | None]:
    """Latest completed calendar-year six-company sum and prior year."""
    years: set[int] = set()
    for frame in frames.values():
        if frame is None or frame.empty:
            continue
        years.update(int(y) for y in pd.to_datetime(frame["period_end"]).dt.year.unique())
    completed = sorted(
        y for y in years if y < current_year and _six_year_total(frames, y) is not None
    )
    if not completed:
        return None, None, None
    latest_year = completed[-1]
    latest = _six_year_total(frames, latest_year)
    previous = _six_year_total(frames, completed[-2]) if len(completed) >= 2 else None
    return latest_year, latest, previous


def _compare_panel_with_forecast_meta(
    forecast_table: dict,
    *,
    frames: dict[str, pd.DataFrame],
    guidance: list[dict],
    current_year: int,
) -> dict:
    panel = build_compare_panel(
        frames, guidance, forecast_table, current_year=current_year
    )
    panel["source"] = forecast_table.get("source")
    panel["source_url"] = forecast_table.get("source_url")
    panel["source_date"] = forecast_table.get("source_date")
    return panel


def _company_charts(frame: pd.DataFrame) -> tuple[list[dict], str | None]:
    dates = [str(d) for d in frame["period_end"]] if not frame.empty else []
    source = None
    if not frame.empty and "source" in frame.columns:
        raw_source = frame.iloc[-1]["source"]
        if raw_source is not None and not pd.isna(raw_source):
            source = str(raw_source)

    charts: list[dict] = []
    for series_id, role in CAPEX_CHARTS:
        values = (
            [_opt_float(v) for v in frame[series_id]]
            if not frame.empty and series_id in frame.columns
            else []
        )
        stats = _series_stats(dates, values, source)
        charts.append(
            {
                "series_id": series_id,
                "role": role,
                "unit": COMPANY_UNIT,
                "missing": stats["missing"],
                "latest": stats["latest"],
                "previous": stats["previous"],
                "as_of": stats["as_of"],
                "source": stats["source"],
                "dates": dates,
                "values": values,
            }
        )
    return charts, source


def rebuild_capex_family(
    family_id: str,
    data_dir: Path,
    *,
    current_year: int | None = None,
) -> dict:
    """Build a capex tab family payload (``six`` or a capex ticker)."""
    year = current_year if current_year is not None else _default_current_year()
    if family_id not in capex_family_ids():
        raise KeyError(f"Unknown capex family id: {family_id}")

    guidance = load_capex_guidance()
    forecast = load_capex_forecast()
    frames = _read_frames(data_dir)

    if family_id == "six":
        panel = _compare_panel_with_forecast_meta(
            forecast,
            frames=frames,
            guidance=guidance,
            current_year=year,
        )
        latest_year, latest, previous = _six_latest_previous(frames, year)
        as_of = f"{latest_year}-12-31" if latest_year is not None else None
        yoy_delta = None
        yoy_pct = None
        if latest is not None and previous is not None:
            yoy_delta = round(latest - previous, 6)
            if previous > 0:
                yoy_pct = round((latest / previous - 1.0) * 100.0, 6)
        return {
            "id": "six",
            "cache_id": capex_cache_id("six"),
            "tab": "capex",
            "primary_series_id": CAPEX_PRIMARY,
            "show_subtabs": True,
            "ui_hidden": False,
            "combo_chart": False,
            "unit": COMPANY_UNIT,
            "latest": latest,
            "previous": previous,
            "as_of": as_of,
            "source": forecast.get("source"),
            "missing": latest is None,
            "yoy_delta": yoy_delta,
            "yoy_pct": yoy_pct,
            "charts": [],
            "footnote_keys": [],
            "capex_panel": panel,
        }

    frame = frames.get(family_id, pd.DataFrame())
    charts, source = _company_charts(frame)
    primary = next(c for c in charts if c["series_id"] == CAPEX_PRIMARY)
    forecast_by_year = {
        int(y): (cells or {}).get(family_id)
        for y, cells in (forecast.get("years") or {}).items()
    }
    panel = build_company_annual_panel(
        family_id, frame, guidance, current_year=year, forecast_by_year=forecast_by_year
    )
    panel["forecast_source_date"] = forecast.get("source_date")
    yoy_delta, yoy_pct = quarter_yoy(frame)
    return {
        "id": family_id,
        "cache_id": capex_cache_id(family_id),
        "tab": "capex",
        "primary_series_id": CAPEX_PRIMARY,
        "show_subtabs": True,
        "ui_hidden": False,
        "combo_chart": False,
        "unit": COMPANY_UNIT,
        "latest": primary["latest"],
        "previous": primary["previous"],
        "as_of": primary["as_of"],
        "source": source,
        "missing": primary["missing"],
        "charts": charts,
        "yoy_delta": yoy_delta,
        "yoy_pct": yoy_pct,
        "footnote_keys": _footnote_keys(source),
        "capex_panel": panel,
    }


def capex_family_summary_row(
    family_id: str, data_dir: Path, *, current_year: int | None = None
) -> dict:
    detail = rebuild_capex_family(family_id, data_dir, current_year=current_year)
    return {
        "id": detail["id"],
        "primary_series_id": detail["primary_series_id"],
        "show_subtabs": detail["show_subtabs"],
        "ui_hidden": detail["ui_hidden"],
        "summary_as_charts": False,
        "combo_chart": detail["combo_chart"],
        "unit": detail["unit"],
        "latest": detail["latest"],
        "previous": detail["previous"],
        "as_of": detail["as_of"],
        "source": detail["source"],
        "missing": detail["missing"],
        "yoy_delta": detail.get("yoy_delta"),
        "yoy_pct": detail.get("yoy_pct"),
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


def write_all_capex_families(data_dir: Path, *, current_year: int | None = None) -> None:
    from metrics.build_macro_cache import write_macro_family

    payloads = [
        rebuild_capex_family(family_id, data_dir, current_year=current_year)
        for family_id in capex_family_ids()
    ]
    for payload in payloads:
        write_macro_family(data_dir, payload)


def try_write_all_capex_families(data_dir: Path) -> str | None:
    """Write capex family files; on a bad manual table keep old files and return the error."""
    try:
        write_all_capex_families(data_dir)
    except CapexTableError as exc:
        logger.warning("capex family cache skipped: %s", exc)
        return str(exc)
    return None


def capex_summary_rows(data_dir: Path) -> list[dict]:
    return [capex_family_summary_row(family_id, data_dir) for family_id in capex_family_ids()]


def try_capex_summary_rows(data_dir: Path, previous: list[dict]) -> list[dict]:
    """Capex summary rows; on a bad manual table keep the previous rows."""
    try:
        return capex_summary_rows(data_dir)
    except CapexTableError as exc:
        logger.warning("capex summary rows kept from previous build: %s", exc)
        return previous