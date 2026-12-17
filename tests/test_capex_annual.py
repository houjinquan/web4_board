import pandas as pd
from metrics.capex_annual import (
    build_compare_panel,
    build_company_annual_panel,
    calendar_year_complete,
    guidance_remainder,
    sum_capex_in_period,
)

TICKERS = ("AMZN", "GOOGL", "META", "MSFT", "ORCL", "SPCX")
CALENDAR_2026_GUIDES = [
    {"ticker": "AMZN", "period_start": "2026-01-01", "period_end": "2026-12-31", "point": 220.0, "low": None, "high": None},
    {"ticker": "GOOGL", "period_start": "2026-01-01", "period_end": "2026-12-31", "point": None, "low": 195.0, "high": 205.0},
    {"ticker": "ORCL", "period_start": "2026-06-01", "period_end": "2027-05-31", "point": None, "low": 90.0, "high": 95.0, "period_label": "FY2027"},
    {"ticker": "SPCX", "period_start": "2026-10-01", "period_end": "2026-12-31", "point": None, "low": 35.0, "high": 40.0, "period_label": "2026 Q4"},
]
FORECAST = {
    "years": {
        "2027": {"AMZN": 318.4, "GOOGL": 352.0, "META": 225.3, "MSFT": 222.6, "ORCL": 97.5, "SPCX": 245.2},
        "2028": {"AMZN": 340.7, "GOOGL": 386.0, "META": 252.8, "MSFT": 256.1, "ORCL": 95.0, "SPCX": 396.9},
    }
}


def _frame(rows):
    return pd.DataFrame(rows, columns=["period_end", "capex"])


def _calendar_quarters(first_year, last_end, value=10.0):
    rows = []
    for year in range(first_year, int(last_end[:4]) + 1):
        for md in ("03-31", "06-30", "09-30", "12-31"):
            end = f"{year}-{md}"
            if end <= last_end:
                rows.append((end, value))
    return _frame(rows)


def test_sum_uses_period_end_inside_window():
    frame = _frame([("2026-03-31", 10.0), ("2026-06-30", 20.0), ("2025-12-31", 9.0)])
    assert sum_capex_in_period(frame, "2026-01-01", "2026-12-31") == 30.0


def test_remainder_floors_at_zero_and_skips_missing_actual():
    assert guidance_remainder(None, 220.0) is None
    assert guidance_remainder(230.0, 220.0) == 0.0
    assert guidance_remainder(100.0, 220.0) == 120.0


def test_compare_2026_remainder_only_for_calendar_guides():
    frames = {t: _frame([("2026-03-31", 10.0), ("2026-06-30", 10.0)]) for t in TICKERS}
    guidance = [
        {"ticker": "AMZN", "period_start": "2026-01-01", "period_end": "2026-12-31", "point": 220.0, "low": None, "high": None},
        {"ticker": "ORCL", "period_start": "2026-06-01", "period_end": "2027-05-31", "point": None, "low": 90.0, "high": 95.0},
        {"ticker": "SPCX", "period_start": "2026-10-01", "period_end": "2026-12-31", "point": None, "low": 35.0, "high": 40.0},
    ]
    forecast = {"years": {"2027": {"AMZN": 318.4, "GOOGL": 352.0, "META": 225.3, "MSFT": 222.6, "ORCL": 97.5, "SPCX": 245.2}}}
    panel = build_compare_panel(frames, guidance, forecast, current_year=2026)
    year = panel["years"].index("2026")
    assert panel["remainder"]["AMZN"][year] == 200.0
    assert panel["remainder"]["ORCL"][year] is None
    assert panel["remainder"]["SPCX"][year] is None
    assert "2027" in panel["years"]
    assert panel["forecast"]["AMZN"][panel["years"].index("2027")] == 318.4


def test_compare_treats_2027_as_current_when_year_is_2027():
    frames = {t: _frame([("2027-03-31", 11.0)]) for t in TICKERS}
    forecast = {"years": {"2027": {"AMZN": 318.4}, "2028": {"AMZN": 340.7}}}
    panel = build_compare_panel(frames, [], forecast, current_year=2027)
    assert panel["actual"]["AMZN"][panel["years"].index("2027")] == 11.0
    assert panel["forecast"]["AMZN"][panel["years"].index("2027")] is None
    assert panel["forecast"]["AMZN"][panel["years"].index("2028")] == 340.7


def test_orcl_company_panel_uses_fy_window():
    frame = _frame([("2026-08-31", 20.0), ("2026-11-30", 25.0), ("2026-02-28", 8.0)])
    guidance = [{"ticker": "ORCL", "period_start": "2026-06-01", "period_end": "2027-05-31", "low": 90.0, "high": 95.0, "point": None}]
    panel = build_company_annual_panel("ORCL", frame, guidance, current_year=2026)
    current = next(row for row in panel["periods"] if row["current"])
    assert current["actual"] == 45.0
    assert current["remainder"] == 47.5


# --- January 2027 clock, 2026 Q4 not yet filed -------------------------------


def _jan_2027_frames():
    frames = {t: _calendar_quarters(2024, "2026-09-30") for t in ("AMZN", "GOOGL", "META", "MSFT")}
    frames["ORCL"] = _frame(
        [(f"{y}-{md}", 5.0) for y in (2024, 2025, 2026) for md in ("02-28", "05-31", "08-31", "11-30")]
    )
    frames["SPCX"] = _frame([("2025-09-30", 6.0), ("2026-09-30", 19.0)])
    return frames


def test_jan_2027_keeps_2026_current_while_series_does_not_cover_it():
    frames = _jan_2027_frames()
    panel = build_compare_panel(frames, CALENDAR_2026_GUIDES, FORECAST, current_year=2027)
    years = panel["years"]
    assert panel["current_year"] == "2026"
    i26 = years.index("2026")
    i27 = years.index("2027")
    assert panel["actual"]["AMZN"][i26] == 30.0
    assert panel["remainder"]["AMZN"][i26] == 190.0
    assert panel["actual"]["AMZN"][i27] is None
    assert panel["remainder"]["AMZN"][i27] is None
    assert panel["forecast"]["AMZN"][i27] == 318.4
    assert panel["forecast"]["AMZN"][i26] is None


def test_jan_2027_company_whose_series_covers_2026_shows_full_year_without_remainder():
    frames = _jan_2027_frames()
    frames["GOOGL"] = _calendar_quarters(2024, "2026-12-31")
    panel = build_compare_panel(frames, CALENDAR_2026_GUIDES, FORECAST, current_year=2027)
    i26 = panel["years"].index("2026")
    assert panel["current_year"] == "2026"
    assert panel["actual"]["GOOGL"][i26] == 40.0
    assert panel["remainder"]["GOOGL"][i26] is None
    assert panel["actual"]["ORCL"][i26] == 20.0


def test_jan_2027_rolls_to_2027_once_every_series_covers_2026():
    frames = {t: _calendar_quarters(2024, "2026-12-31") for t in TICKERS}
    panel = build_compare_panel(frames, CALENDAR_2026_GUIDES, FORECAST, current_year=2027)
    assert panel["current_year"] == "2027"
    i27 = panel["years"].index("2027")
    assert panel["forecast"]["AMZN"][i27] is None
    assert panel["actual"]["AMZN"][panel["years"].index("2026")] == 40.0


def test_jan_2027_company_chart_keeps_2026_guide_current():
    frame = _calendar_quarters(2024, "2026-09-30")
    panel = build_company_annual_panel("AMZN", frame, CALENDAR_2026_GUIDES, current_year=2027)
    current = [p for p in panel["periods"] if p["current"]]
    assert len(current) == 1
    assert current[0]["period_year"] == 2026
    assert current[0]["actual"] == 30.0
    assert current[0]["remainder"] == 190.0
    assert all(p["period_year"] != 2027 for p in panel["periods"])


def test_company_without_dollar_guide_shows_actual_to_date_without_remainder():
    frame = _calendar_quarters(2024, "2026-06-30")
    panel = build_company_annual_panel("META", frame, [], current_year=2026)
    current = next(p for p in panel["periods"] if p["current"])
    assert current["period_year"] == 2026
    assert current["actual"] == 20.0
    assert current["remainder"] is None
    assert panel["guide"] is None


# --- Year completeness ---------------------------------------------------------


def test_sparse_spcx_history_does_not_mark_2026_complete():
    frame = _frame([("2025-09-30", 6.881), ("2026-09-30", 19.593)])
    assert calendar_year_complete(frame, 2026) is False
    assert calendar_year_complete(frame, 2025) is False


def test_orcl_fiscal_quarter_ends_complete_a_calendar_year():
    frame = _frame([(f"2025-{md}", 5.0) for md in ("02-28", "05-31", "08-31", "11-30")])
    assert calendar_year_complete(frame, 2025) is True
    missing_nov = _frame([(f"2025-{md}", 5.0) for md in ("02-28", "05-31", "08-31")])
    assert calendar_year_complete(missing_nov, 2025) is False


def test_missing_last_calendar_quarter_keeps_year_incomplete():
    frame = _calendar_quarters(2025, "2026-09-30")
    assert calendar_year_complete(frame, 2025) is True
    assert calendar_year_complete(frame, 2026) is False


def test_undisclosed_quarter_value_does_not_complete_a_year():
    frame = _frame([("2017-03-31", 1.0), ("2017-06-30", None), ("2017-09-30", 1.0), ("2017-12-31", 1.0)])
    assert calendar_year_complete(frame, 2017) is False


# --- ORCL fiscal history -------------------------------------------------------


def test_orcl_fiscal_history_neither_drops_nor_double_counts_quarters():
    rows = []
    value = 1.0
    for fy in (2025, 2026):
        for end in (f"{fy - 1}-08-31", f"{fy - 1}-11-30", f"{fy}-02-28", f"{fy}-05-31"):
            rows.append((end, value))
            value += 1.0
    rows += [("2026-08-31", 20.0), ("2026-11-30", 25.0)]
    frame = _frame(rows)
    guidance = [CALENDAR_2026_GUIDES[2]]
    panel = build_company_annual_panel("ORCL", frame, guidance, current_year=2026)

    assert panel["basis"] == "fiscal"
    assert [p["period_kind"] for p in panel["periods"]] == ["fiscal", "fiscal", "fiscal"]
    assert [p["period_year"] for p in panel["periods"]] == [2025, 2026, 2027]
    fy26 = panel["periods"][1]
    assert fy26["period_start"] == "2025-06-01"
    assert fy26["period_end"] == "2026-05-31"
    assert fy26["actual"] == 5.0 + 6.0 + 7.0 + 8.0
    current = panel["periods"][2]
    assert current["current"] is True
    assert current["actual"] == 45.0
    assert current["remainder"] == 47.5
    total = sum(p["actual"] for p in panel["periods"])
    assert total == float(frame["capex"].sum())


# --- SPCX quarterly guide ------------------------------------------------------


def test_spcx_company_chart_keeps_calendar_actual_bars_and_annotates_quarter_guide():
    frame = _calendar_quarters(2025, "2026-09-30", value=6.0)
    guidance = [CALENDAR_2026_GUIDES[3]]
    panel = build_company_annual_panel("SPCX", frame, guidance, current_year=2026)

    assert panel["basis"] == "calendar"
    assert [p["period_year"] for p in panel["periods"]] == [2025, 2026]
    assert all(p["period_kind"] == "calendar" for p in panel["periods"])
    assert all(p["period_start"] != "2026-10-01" for p in panel["periods"])
    past, current = panel["periods"]
    assert past["actual"] == 24.0 and past["current"] is False
    assert current["current"] is True
    assert current["actual"] == 18.0
    assert current["remainder"] is None
    guide = panel["guide"]
    assert guide["kind"] == "quarter"
    assert guide["period_year"] == 2026 and guide["period_quarter"] == 4
    assert guide["low"] == 35.0 and guide["high"] == 40.0


def test_sparse_spcx_company_chart_shows_current_actual_not_empty_quarter_slot():
    frame = _frame([("2025-09-30", 6.881), ("2026-09-30", 19.593)])
    panel = build_company_annual_panel("SPCX", frame, [CALENDAR_2026_GUIDES[3]], current_year=2026)
    assert len(panel["periods"]) == 1
    current = panel["periods"][0]
    assert current["period_kind"] == "calendar"
    assert current["period_year"] == 2026
    assert current["actual"] == 19.593
    assert current["remainder"] is None
    assert {"period_kind": "calendar", "period_year": 2025} in panel["missing"]


# --- Footnote data -------------------------------------------------------------


def test_company_guide_footnote_data_keeps_range_when_midpoint_exceeded():
    frame = _calendar_quarters(2026, "2026-09-30", value=70.0)
    guide = dict(CALENDAR_2026_GUIDES[1], basis="company-wide capex")
    panel = build_company_annual_panel("GOOGL", frame, [guide], current_year=2026)
    current = next(p for p in panel["periods"] if p["current"])
    assert current["remainder"] == 0.0
    note = panel["guide"]
    assert note["low"] == 195.0 and note["high"] == 205.0
    assert note["midpoint"] == 200.0
    assert note["basis"] == "company-wide capex"
    assert note["exceeded"] is True


def test_compare_names_quarterly_guide_fiscal_guide_and_missing_actuals():
    frames = _jan_2027_frames()
    frames["META"] = pd.DataFrame(columns=["period_end", "capex"])
    panel = build_compare_panel(frames, CALENDAR_2026_GUIDES, FORECAST, current_year=2026)
    notes = {n["ticker"]: n for n in panel["guide_notes"]}
    assert notes["SPCX"]["kind"] == "quarter"
    assert notes["SPCX"]["period_quarter"] == 4
    assert notes["ORCL"]["kind"] == "fiscal"
    assert notes["ORCL"]["period_year"] == 2027
    assert "AMZN" not in notes
    assert "2026" in panel["missing"]["META"]
    assert "2025" in panel["missing"]["SPCX"]
    assert "AMZN" not in panel["missing"]
