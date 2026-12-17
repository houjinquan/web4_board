"""Load manual capex guidance and S&P forecast tables from config JSON."""

from __future__ import annotations

import json
import math
from datetime import date
from pathlib import Path
from typing import Any

from config import CONFIG_DIR
from ingest.company_cash import CAPEX_TAB_TICKERS

GUIDANCE_FILE = "capex_guidance.json"
FORECAST_FILE = "capex_forecast.json"
TABLE_UNIT = "billions"
_GUIDANCE_TEXT_FIELDS = (
    "ticker",
    "period_start",
    "period_end",
    "period_label",
    "unit",
    "basis",
    "source",
    "source_date",
    "as_of",
)
_FORECAST_TEXT_FIELDS = ("source", "source_url", "source_date", "unit")


class CapexTableError(ValueError):
    """A manual capex guidance or forecast table is malformed."""


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise CapexTableError(f"{path.name}: file not found") from exc
    except json.JSONDecodeError as exc:
        raise CapexTableError(
            f"{path.name}: invalid JSON at line {exc.lineno} column {exc.colno}"
        ) from exc


def _is_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _iso_date(value: str, where: str, field: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise CapexTableError(f"{where}: {field} {value!r} is not an ISO date") from exc


def _guidance_row_name(idx: int, row: Any) -> str:
    if isinstance(row, dict):
        label = " ".join(
            str(row.get(key)) for key in ("ticker", "period_label") if row.get(key)
        )
        if label:
            return f"{GUIDANCE_FILE} row {idx + 1} ({label})"
    return f"{GUIDANCE_FILE} row {idx + 1}"


def validate_guidance_rows(raw: Any) -> list[dict]:
    """Return guidance rows or raise ``CapexTableError`` naming the bad row."""
    if not isinstance(raw, list):
        raise CapexTableError(f"{GUIDANCE_FILE} must be a JSON array")
    rows: list[dict] = []
    for idx, row in enumerate(raw):
        where = _guidance_row_name(idx, row)
        if not isinstance(row, dict):
            raise CapexTableError(f"{where}: row must be a JSON object")
        for field in _GUIDANCE_TEXT_FIELDS:
            value = row.get(field)
            if not isinstance(value, str) or not value.strip():
                raise CapexTableError(f"{where}: {field} is required text")
        if row["ticker"] not in CAPEX_TAB_TICKERS:
            raise CapexTableError(f"{where}: ticker {row['ticker']!r} is not a capex tab company")
        if row["unit"] != TABLE_UNIT:
            raise CapexTableError(f"{where}: unit must be {TABLE_UNIT!r}")
        start = _iso_date(row["period_start"], where, "period_start")
        end = _iso_date(row["period_end"], where, "period_end")
        if start >= end:
            raise CapexTableError(f"{where}: period_start must be before period_end")
        for field in ("source_date", "as_of"):
            _iso_date(row[field][:10], where, field)
        for field in ("low", "high", "point"):
            value = row.get(field)
            if value is not None and (not _is_number(value) or float(value) < 0):
                raise CapexTableError(
                    f"{where}: {field} must be a non-negative number or null, got {value!r}"
                )
        low, high, point = row.get("low"), row.get("high"), row.get("point")
        if (low is None) != (high is None):
            raise CapexTableError(f"{where}: low and high must both be set or both be null")
        if low is None and point is None:
            raise CapexTableError(f"{where}: needs a point or a low/high range")
        if low is not None and float(low) > float(high):
            raise CapexTableError(f"{where}: low {low} is above high {high}")
        rows.append(dict(row))
    return rows


def validate_forecast_table(raw: Any) -> dict:
    """Return the forecast table or raise ``CapexTableError`` naming the bad cell."""
    if not isinstance(raw, dict):
        raise CapexTableError(f"{FORECAST_FILE} must be a JSON object")
    for field in _FORECAST_TEXT_FIELDS:
        value = raw.get(field)
        if not isinstance(value, str) or not value.strip():
            raise CapexTableError(f"{FORECAST_FILE}: {field} is required text")
    if raw["unit"] != TABLE_UNIT:
        raise CapexTableError(f"{FORECAST_FILE}: unit must be {TABLE_UNIT!r}")
    years = raw.get("years")
    if not isinstance(years, dict):
        raise CapexTableError(f"{FORECAST_FILE}: years must be a JSON object")
    for year, cells in years.items():
        where = f"{FORECAST_FILE} year {year}"
        if not (isinstance(year, str) and len(year) == 4 and year.isdigit()):
            raise CapexTableError(f"{where}: year must be a four-digit calendar year")
        if not isinstance(cells, dict):
            raise CapexTableError(f"{where}: must map tickers to values")
        for ticker, value in cells.items():
            if ticker not in CAPEX_TAB_TICKERS:
                raise CapexTableError(f"{where} {ticker}: not a capex tab company")
            if value is not None and (not _is_number(value) or float(value) < 0):
                raise CapexTableError(
                    f"{where} {ticker}: value must be a non-negative number or null, got {value!r}"
                )
    return dict(raw)


def load_capex_guidance(config_dir: Path | None = None) -> list[dict]:
    """Read and validate capex guidance rows from ``capex_guidance.json``."""
    return validate_guidance_rows(_read_json((config_dir or CONFIG_DIR) / GUIDANCE_FILE))


def load_capex_forecast(config_dir: Path | None = None) -> dict:
    """Read and validate the capex forecast table from ``capex_forecast.json``."""
    return validate_forecast_table(_read_json((config_dir or CONFIG_DIR) / FORECAST_FILE))


def guidance_midpoint(row: dict) -> float:
    """Range midpoint when low and high exist; otherwise the stated point."""
    low = row.get("low")
    high = row.get("high")
    if low is not None and high is not None:
        return (float(low) + float(high)) / 2.0
    point = row.get("point")
    if point is None:
        raise ValueError(f"guidance row missing point and range: {row!r}")
    return float(point)
