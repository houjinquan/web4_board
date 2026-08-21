from datetime import date, timedelta

import pandas as pd

from config import load_settings
from storage.macro_store import (
    last_macro_date,
    macro_incremental_start,
    macro_overlap_days,
    read_macro_series,
    upsert_macro_series,
)


def test_upsert_and_read_macro(tmp_path):
    df = pd.DataFrame({
        "date": pd.to_datetime(["2026-01-02", "2026-01-03"]),
        "value": [4.1, 4.2],
        "source": ["fred", "fred"],
    })
    upsert_macro_series("dgs10", df, tmp_path)
    out = read_macro_series("dgs10", tmp_path)
    assert len(out) == 2
    assert float(out.iloc[-1]["value"]) == 4.2
    upsert_macro_series("dgs10", pd.DataFrame({
        "date": pd.to_datetime(["2026-01-03"]),
        "value": [4.25],
        "source": ["treasury"],
    }), tmp_path)
    out2 = read_macro_series("dgs10", tmp_path)
    assert len(out2) == 2
    assert float(out2.iloc[-1]["value"]) == 4.25
    assert out2.iloc[-1]["source"] == "treasury"


def test_read_missing_empty(tmp_path):
    out = read_macro_series("missing", tmp_path)
    assert out.empty


def _one_row(day: str, value: float = 1.0) -> pd.DataFrame:
    return pd.DataFrame({
        "date": pd.to_datetime([day]),
        "value": [value],
        "source": ["fred"],
    })


def test_macro_overlap_days_by_frequency():
    s = load_settings()
    assert macro_overlap_days("daily", s) == s.ingest_overlap_days
    assert macro_overlap_days("weekly", s) == 28
    assert macro_overlap_days("monthly", s) == 93
    assert macro_overlap_days("quarterly", s) == 400
    assert macro_overlap_days("weird", s) == 93


def test_macro_incremental_start_empty_uses_backfill(tmp_path):
    start = macro_incremental_start("dgs10", tmp_path, frequency="daily")
    full = date.today() - timedelta(days=365 * load_settings().backfill_years)
    assert pd.Timestamp(start).normalize() == pd.Timestamp(full.isoformat()).normalize()


def test_macro_incremental_start_daily_uses_overlap(tmp_path):
    last = date.today() - timedelta(days=10)
    upsert_macro_series("dgs10", _one_row(last.isoformat()), tmp_path)
    start = macro_incremental_start("dgs10", tmp_path, frequency="daily")
    expected = (last - timedelta(days=load_settings().ingest_overlap_days)).isoformat()
    assert start == expected
    assert last_macro_date("dgs10", tmp_path) == pd.Timestamp(last).normalize()


def test_macro_incremental_start_monthly_uses_93(tmp_path):
    last = date.today() - timedelta(days=40)
    upsert_macro_series("cpiaucsl", _one_row(last.isoformat()), tmp_path)
    start = macro_incremental_start("cpiaucsl", tmp_path, frequency="monthly")
    assert start == (last - timedelta(days=93)).isoformat()


def test_macro_incremental_start_force_full_ignores_existing(tmp_path):
    last = date.today() - timedelta(days=2)
    upsert_macro_series("dgs10", _one_row(last.isoformat()), tmp_path)
    start = macro_incremental_start("dgs10", tmp_path, frequency="daily", force_full=True)
    full = date.today() - timedelta(days=365 * load_settings().backfill_years)
    assert pd.Timestamp(start).normalize() == pd.Timestamp(full.isoformat()).normalize()
