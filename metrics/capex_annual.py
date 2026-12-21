"""Annual capex aggregation and compare / company annual panels."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pandas as pd

from ingest.capex_tables import guidance_midpoint
from ingest.company_cash import CAPEX_TAB_TICKERS


def _disclosed(frame) -> pd.DataFrame:
    """Rows with a disclosed capex value; ``period_end`` as timestamps."""
    if frame is None or frame.empty or "capex" not in frame.columns:
        return pd.DataFrame(
            {
                "period_end": pd.Series(dtype="datetime64[ns]"),
                "capex": pd.Series(dtype=float),
            }
        )
    rows = frame.loc[frame["capex"].notna(), ["period_end", "capex"]].copy()
    rows["period_end"] = pd.to_datetime(rows["period_end"])
    return rows


def _in_window(rows: pd.DataFrame, start: str, end: str) -> pd.DataFrame:
    ends = rows["period_end"]
    return rows.loc[(ends >= pd.Timestamp(start)) & (ends <= pd.Timestamp(end))]


def sum_capex_in_period(frame, start: str, end: str) -> float | None:
    """Sum disclosed capex whose period_end falls in [start, end] inclusive."""
    subset = _in_window(_disclosed(frame), start, end)
    if subset.empty:
        return None
    return round(float(subset["capex"].sum()), 6)


def guidance_remainder(actual: float | None, midpoint: float) -> float | None:
    if actual is None:
        return None
    return max(0.0, float(midpoint) - float(actual))


def _quarter_month_residue(rows: pd.DataFrame) -> int | None:
    """Month-of-quarter-end cadence (``month % 3``) the company reports on."""
    if rows.empty:
        return None
    counts = (rows["period_end"].dt.month % 3).value_counts()
    top = counts.max()
    return int(min(residue for residue, count in counts.items() if count == top))


def _expected_quarter_months(start: str, end: str, residue: int) -> set[tuple[int, int]]:
    s = pd.Timestamp(start)
    e = pd.Timestamp(end)
    year, month = s.year, s.month
    out: set[tuple[int, int]] = set()
    while (year, month) <= (e.year, e.month):
        if month % 3 == residue:
            out.add((year, month))
        month += 1
        if month > 12:
            month = 1
            year += 1
    return out


def period_complete(frame, start: str, end: str) -> bool:
    """True when every quarter the company reports inside the window is disclosed."""
    rows = _disclosed(frame)
    residue = _quarter_month_residue(rows)
    if residue is None:
        return False
    expected = _expected_quarter_months(start, end, residue)
    if not expected:
        return False
    inside = _in_window(rows, start, end)
    have = {(int(d.year), int(d.month)) for d in inside["period_end"]}
    return expected <= have


def calendar_year_complete(frame, year: int) -> bool:
    """True when the series covers that company's full calendar year."""
    return period_complete(frame, f"{year}-01-01", f"{year}-12-31")


def company_current_year(frame, wall_year: int) -> int:
    """Calendar year that is current for one company.

    The prior calendar year stays current while the company's series has
    reached into it but does not cover it yet.
    """
    rows = _disclosed(frame)
    if rows.empty:
        return wall_year
    latest_year = int(rows["period_end"].max().year)
    prior = wall_year - 1
    if latest_year == prior and not calendar_year_complete(frame, prior):
        return prior
    return wall_year


def compare_current_year(frames: dict[str, pd.DataFrame], wall_year: int) -> int:
    """Compare chart's current year: held back while any company's series lags."""
    years = [company_current_year(frames.get(t), wall_year) for t in CAPEX_TAB_TICKERS]
    return min(years) if years else wall_year


def _disclosed_years(frame) -> set[int]:
    rows = _disclosed(frame)
    return {int(y) for y in rows["period_end"].dt.year.unique()}


def _as_date(value: Any) -> date:
    return date.fromisoformat(str(value)[:10])


def guidance_kind(row: dict) -> str:
    """``calendar``, ``fiscal`` (12-month non-calendar), ``quarter``, or ``other``."""
    start = _as_date(row["period_start"])
    end = _as_date(row["period_end"])
    if start.year == end.year and (start.month, start.day) == (1, 1) and (end.month, end.day) == (12, 31):
        return "calendar"
    days = (end - start).days
    if days <= 100:
        return "quarter"
    if 330 <= days <= 400:
        return "fiscal"
    return "other"


def _revision_key(row: dict) -> str:
    return str(row.get("as_of") or row.get("source_date") or "")


def guidance_summary(row: dict, actual: float | None = None) -> dict[str, Any]:
    """Footnote data for a guidance row: range, midpoint, basis, and period."""
    kind = guidance_kind(row)
    start = _as_date(row["period_start"])
    end = _as_date(row["period_end"])
    midpoint = guidance_midpoint(row)
    period_year = end.year if kind == "fiscal" else start.year
    return {
        "ticker": row.get("ticker"),
        "kind": kind,
        "period_start": str(row["period_start"]),
        "period_end": str(row["period_end"]),
        "period_label": row.get("period_label"),
        "period_year": period_year,
        "period_quarter": (start.month - 1) // 3 + 1 if kind == "quarter" else None,
        "low": None if row.get("low") is None else float(row["low"]),
        "high": None if row.get("high") is None else float(row["high"]),
        "point": None if row.get("point") is None else float(row["point"]),
        "midpoint": midpoint,
        "basis": row.get("basis"),
        "source": row.get("source"),
        "source_date": row.get("source_date"),
        "actual": actual,
        "exceeded": actual is not None and float(actual) > midpoint,
    }


def _guidance_for_ticker(guidance: list[dict], ticker: str) -> list[dict]:
    return [row for row in guidance if row.get("ticker") == ticker]


def _calendar_guide(rows: list[dict], year: int) -> dict | None:
    matches = [
        row
        for row in rows
        if guidance_kind(row) == "calendar" and _as_date(row["period_start"]).year == year
    ]
    return max(matches, key=_revision_key) if matches else None


def _non_calendar_guide(rows: list[dict], year: int) -> dict | None:
    matches = [
        row
        for row in rows
        if guidance_kind(row) != "calendar"
        and _as_date(row["period_start"]).year <= year <= _as_date(row["period_end"]).year
    ]
    if not matches:
        return None
    return max(matches, key=lambda r: (str(r["period_end"]), _revision_key(r)))


def build_compare_panel(
    frames: dict[str, pd.DataFrame],
    guidance: list[dict],
    forecast: dict,
    *,
    current_year: int,
) -> dict[str, Any]:
    """Stacked six-company compare panel keyed by calendar year.

    ``current_year`` is the wall-clock year; the chart's current year is held
    back while any company's series has not covered the prior calendar year.
    """
    chart_year = compare_current_year(frames, current_year)
    forecast_years = forecast.get("years") or {}
    years_set: set[int] = {chart_year}
    for frame in frames.values():
        for y in _disclosed_years(frame):
            if y < chart_year and calendar_year_complete(frame, y):
                years_set.add(y)
    for key in forecast_years:
        y = int(key)
        if y > chart_year:
            years_set.add(y)
    years = [str(y) for y in sorted(years_set)]

    actual: dict[str, list[float | None]] = {}
    remainder: dict[str, list[float | None]] = {}
    forecast_out: dict[str, list[float | None]] = {}
    missing: dict[str, list[str]] = {}
    guide_notes: list[dict[str, Any]] = []

    for ticker in CAPEX_TAB_TICKERS:
        frame = frames.get(ticker)
        rows = _guidance_for_ticker(guidance, ticker)
        calendar_guide = _calendar_guide(rows, chart_year)
        if calendar_guide is None:
            other = _non_calendar_guide(rows, chart_year)
            if other is not None:
                guide_notes.append(guidance_summary(other))
        actual_row: list[float | None] = []
        remainder_row: list[float | None] = []
        forecast_row: list[float | None] = []
        missing_years: list[str] = []

        for year_s in years:
            year = int(year_s)
            if year > chart_year:
                actual_row.append(None)
                remainder_row.append(None)
                ticker_forecast = (forecast_years.get(year_s) or {}).get(ticker)
                forecast_row.append(float(ticker_forecast) if ticker_forecast is not None else None)
                continue

            forecast_row.append(None)
            complete = calendar_year_complete(frame, year)
            value = (
                sum_capex_in_period(frame, f"{year}-01-01", f"{year}-12-31")
                if complete or year == chart_year
                else None
            )
            rest = None
            if year == chart_year and not complete and calendar_guide is not None:
                rest = guidance_remainder(value, guidance_midpoint(calendar_guide))
            actual_row.append(value)
            remainder_row.append(rest)
            if value is None:
                missing_years.append(year_s)

        actual[ticker] = actual_row
        remainder[ticker] = remainder_row
        forecast_out[ticker] = forecast_row
        if missing_years:
            missing[ticker] = missing_years

    return {
        "kind": "compare",
        "tickers": list(CAPEX_TAB_TICKERS),
        "years": years,
        "current_year": str(chart_year),
        "actual": actual,
        "remainder": remainder,
        "forecast": forecast_out,
        "missing": missing,
        "guide_notes": guide_notes,
    }


class _Basis:
    """Annual period grid: calendar years or fiscal years starting on a month/day."""

    def __init__(self, kind: str, start_month: int = 1, start_day: int = 1) -> None:
        self.kind = kind
        self.start_month = start_month
        self.start_day = start_day

    def year_of(self, when) -> int:
        if self.kind == "calendar":
            return int(when.year)
        if (int(when.month), int(when.day)) >= (self.start_month, self.start_day):
            return int(when.year) + 1
        return int(when.year)

    def window(self, year: int) -> tuple[str, str]:
        if self.kind == "calendar":
            return f"{year}-01-01", f"{year}-12-31"
        start = date(year - 1, self.start_month, self.start_day)
        end = date(year, self.start_month, self.start_day) - timedelta(days=1)
        return start.isoformat(), end.isoformat()


def _company_basis(rows: list[dict]) -> _Basis:
    if rows:
        latest = max(rows, key=lambda r: (str(r["period_end"]), _revision_key(r)))
        if guidance_kind(latest) == "fiscal":
            start = _as_date(latest["period_start"])
            if (start.month, start.day) != (1, 1):
                return _Basis("fiscal", start.month, start.day)
    return _Basis("calendar")


def _company_current_guide(rows: list[dict], frame, wall_year: int) -> dict | None:
    """Earliest guidance period not yet covered by the series, near the wall clock."""
    candidates = []
    for row in rows:
        start = _as_date(row["period_start"])
        end = _as_date(row["period_end"])
        if end.year < wall_year - 1 or start.year > wall_year:
            continue
        if period_complete(frame, str(row["period_start"]), str(row["period_end"])):
            continue
        candidates.append(row)
    if not candidates:
        return None
    earliest_end = min(str(r["period_end"]) for r in candidates)
    same_period = [r for r in candidates if str(r["period_end"]) == earliest_end]
    return max(same_period, key=_revision_key)


def _default_current_year(frame, basis: _Basis, wall_year: int) -> int | None:
    if basis.kind == "calendar":
        return company_current_year(frame, wall_year)
    rows = _disclosed(frame)
    if rows.empty:
        return None
    latest = basis.year_of(rows["period_end"].max())
    start, end = basis.window(latest)
    return latest if not period_complete(frame, start, end) else latest + 1


def _period_row(
    basis: _Basis,
    year: int,
    start: str,
    end: str,
    *,
    current: bool,
    actual,
    remainder,
    guidance,
    base=None,
    forecast=None,
) -> dict[str, Any]:
    label = f"FY{year}" if basis.kind == "fiscal" else str(year)
    return {
        "period_start": start,
        "period_end": end,
        "period_kind": basis.kind,
        "period_year": year,
        "period_label": label,
        "current": current,
        "actual": actual,
        "remainder": remainder,
        "guidance": guidance,
        # ``base`` is the stacked total (actual + guidance remainder, or the
        # forecast) that year-over-year growth is measured on.
        "base": base,
        "forecast": forecast,
        "yoy_pct": None,
    }


def _stack_total(actual, remainder) -> float | None:
    if actual is None:
        return None
    return float(actual) + float(remainder or 0.0)


def _attach_yoy(periods: list[dict[str, Any]]) -> None:
    """Fill ``yoy_pct`` against the prior year on the same basis only.

    A break in the basis (for example a fiscal guide followed by calendar
    forecasts) or a missing prior year leaves the growth point empty.
    """
    bases = {(p["period_kind"], p["period_year"]): p["base"] for p in periods}
    for p in periods:
        base = p["base"]
        prev = bases.get((p["period_kind"], p["period_year"] - 1))
        if base is None or prev is None or float(prev) <= 0:
            continue
        p["yoy_pct"] = round((float(base) / float(prev) - 1.0) * 100.0, 6)


def quarter_yoy(frame) -> tuple[float | None, float | None]:
    """Latest disclosed quarter against the same quarter a year earlier.

    Returns ``(delta, pct)`` in the company's billions unit, or ``(None, None)``
    when the year-earlier quarter is not disclosed.
    """
    rows = _disclosed(frame).sort_values("period_end")
    if rows.empty:
        return None, None
    latest_end = rows["period_end"].iloc[-1]
    latest = float(rows["capex"].iloc[-1])
    target = latest_end - pd.DateOffset(years=1)
    near = rows.loc[(rows["period_end"] - target).abs() <= pd.Timedelta(days=10)]
    if near.empty:
        return None, None
    base = float(near["capex"].iloc[-1])
    if base <= 0:
        return None, None
    return round(latest - base, 6), round((latest / base - 1.0) * 100.0, 6)


def build_company_annual_panel(
    ticker: str,
    frame,
    guidance: list[dict],
    *,
    current_year: int,
    forecast_by_year: dict[int, float | None] | None = None,
) -> dict[str, Any]:
    """Single-company annual capex bars plus the current guidance period.

    History follows the company's guidance basis (fiscal years for a fiscal
    guide, calendar years otherwise) so no quarter is dropped or counted twice.
    ``forecast_by_year`` adds calendar-year forecast bars after the current
    period; years that overlap the current guidance period are skipped.
    """
    rows = _guidance_for_ticker(guidance, ticker)
    basis = _company_basis(rows)
    guide = _company_current_guide(rows, frame, current_year)
    kind = guidance_kind(guide) if guide is not None else None

    if guide is not None and kind in {"calendar", "fiscal"}:
        cur_start, cur_end = str(guide["period_start"]), str(guide["period_end"])
        cur_year = basis.year_of(pd.Timestamp(cur_end) - pd.Timedelta(days=1))
    elif guide is not None:
        cur_year = basis.year_of(pd.Timestamp(str(guide["period_end"])))
        cur_start, cur_end = basis.window(cur_year)
    else:
        cur_year = _default_current_year(frame, basis, current_year)
        cur_start, cur_end = basis.window(cur_year) if cur_year is not None else (None, None)

    periods: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []
    disclosed = _disclosed(frame)
    history_years = sorted({basis.year_of(d) for d in disclosed["period_end"]})
    for year in history_years:
        start, end = basis.window(year)
        if cur_start is not None and end >= cur_start:
            continue
        if period_complete(frame, start, end):
            value = sum_capex_in_period(frame, start, end)
            periods.append(
                _period_row(
                    basis,
                    year,
                    start,
                    end,
                    current=False,
                    actual=value,
                    remainder=None,
                    guidance=None,
                    base=value,
                )
            )
        else:
            missing.append({"period_kind": basis.kind, "period_year": year})

    guide_note = None
    if cur_start is not None:
        actual = sum_capex_in_period(frame, cur_start, cur_end)
        remainder = None
        if guide is not None and kind in {"calendar", "fiscal"}:
            remainder = guidance_remainder(actual, guidance_midpoint(guide))
        if guide is not None:
            guide_actual = (
                sum_capex_in_period(frame, str(guide["period_start"]), str(guide["period_end"]))
                if kind == "quarter"
                else actual
            )
            guide_note = guidance_summary(guide, guide_actual)
        if actual is not None or guide is not None:
            if guide is not None and kind in {"calendar", "fiscal"}:
                base = _stack_total(actual, remainder)
            elif guide is not None:
                # A single-quarter guide does not give a full-year stack.
                base = None
            else:
                base = actual if period_complete(frame, cur_start, cur_end) else None
            periods.append(
                _period_row(
                    basis,
                    cur_year,
                    cur_start,
                    cur_end,
                    current=True,
                    actual=actual,
                    remainder=remainder,
                    guidance=guide,
                    base=base,
                )
            )

    if forecast_by_year:
        for year in sorted(forecast_by_year):
            value = forecast_by_year[year]
            if value is None:
                continue
            start, end = f"{year}-01-01", f"{year}-12-31"
            if cur_end is not None and start <= cur_end:
                continue
            periods.append(
                _period_row(
                    _Basis("calendar"),
                    year,
                    start,
                    end,
                    current=False,
                    actual=None,
                    remainder=None,
                    guidance=None,
                    base=float(value),
                    forecast=float(value),
                )
            )

    _attach_yoy(periods)
    return {
        "kind": "company_annual",
        "ticker": ticker,
        "basis": basis.kind,
        "periods": periods,
        "guide": guide_note,
        "missing": missing,
    }
