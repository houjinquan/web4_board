"""由公司现金 parquet 生成 Equity supply company family cache。"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from config import load_settings
from ingest.company_cash import COMPANY_FAMILY_TICKERS
from storage.company_cash_store import read_company_cash

COMPANY_CHARTS: tuple[tuple[str, str], ...] = (
    ("ocf", "ocf"),
    ("capex", "capex"),
    ("gap", "gap"),
    ("net_share_issuance", "net_share_issuance"),
)
COMPANY_UNIT = "billions"
COMPANY_PRIMARY = "net_share_issuance"


def _opt_float(value) -> float | None:
    if value is None or pd.isna(value):
        return None
    return float(value)


def _trim_years(frame: pd.DataFrame, years: int) -> pd.DataFrame:
    if frame.empty:
        return frame
    cutoff = pd.Timestamp(date.today() - timedelta(days=365 * years)).normalize()
    ends = pd.to_datetime(frame["period_end"])
    return frame.loc[ends >= cutoff].reset_index(drop=True)


def _series_stats(dates: list[str], values: list[float | None], source: str | None) -> dict:
    usable = [(d, v) for d, v in zip(dates, values) if v is not None]
    if not usable:
        return {
            "latest": None,
            "previous": None,
            "as_of": None,
            "source": source,
            "missing": True,
        }
    latest = usable[-1][1]
    previous = usable[-2][1] if len(usable) >= 2 else None
    return {
        "latest": latest,
        "previous": previous,
        "as_of": usable[-1][0],
        "source": source,
        "missing": False,
    }


def _footnote_keys(source: str | None) -> list[str]:
    if source == "yahoo":
        return ["macro.footnotes.company_yahoo"]
    if source == "sec":
        return ["macro.footnotes.company_sec"]
    return ["macro.footnotes.company_empty"]


def rebuild_company_family(ticker: str, data_dir: Path) -> dict:
    """构建一只跟踪股票的 company family 详情。"""
    settings = load_settings()
    frame = _trim_years(read_company_cash(ticker, data_dir), settings.backfill_years)
    dates = [str(d) for d in frame["period_end"]] if not frame.empty else []
    source = None
    if not frame.empty and "source" in frame.columns:
        raw_source = frame.iloc[-1]["source"]
        if raw_source is not None and not pd.isna(raw_source):
            source = str(raw_source)

    charts: list[dict] = []
    for series_id, role in COMPANY_CHARTS:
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

    primary = next(c for c in charts if c["series_id"] == COMPANY_PRIMARY)
    return {
        "id": ticker,
        "tab": "supply",
        "primary_series_id": COMPANY_PRIMARY,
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
        "footnote_keys": _footnote_keys(source),
    }


def company_family_summary_row(ticker: str, data_dir: Path) -> dict:
    detail = rebuild_company_family(ticker, data_dir)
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


def company_family_ids() -> tuple[str, ...]:
    return COMPANY_FAMILY_TICKERS
