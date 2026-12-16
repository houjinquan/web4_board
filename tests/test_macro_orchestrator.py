import pandas as pd

from config import load_macro
from ingest import macro_orchestrator as orch
from storage.macro_store import read_macro_series, upsert_macro_series


def test_orchestrator_fallback_and_cache(tmp_path, monkeypatch):
    """空本地：FRED 空表仍可 fallback 到 treasury（全量语义）。"""
    calls = []

    def fake_fred(symbol, start, client=None):
        calls.append(("fred", symbol, start))
        return pd.DataFrame()

    def fake_treasury(symbol, years, real=False, client=None):
        calls.append(("treasury", symbol, tuple(years)))
        return pd.DataFrame({
            "date": pd.to_datetime(["2026-01-02"]),
            "value": [4.2],
            "source": ["treasury"],
        })

    monkeypatch.setattr(orch, "fetch_fred_series", fake_fred)
    monkeypatch.setattr(orch, "fetch_treasury_tenor", fake_treasury)
    monkeypatch.setattr(orch, "fetch_bls_series", lambda *a, **k: pd.DataFrame())
    monkeypatch.setattr(orch, "fetch_bea_pce", lambda *a, **k: pd.DataFrame())
    monkeypatch.setattr(orch, "fetch_census_retail", lambda *a, **k: pd.DataFrame())
    monkeypatch.setattr(orch, "fetch_yahoo_tnx", lambda *a, **k: pd.DataFrame())
    monkeypatch.setenv("WEB4_FRED_API_KEY", "x")
    monkeypatch.setattr("ingest.macro_orchestrator.ingest_enabled", lambda: True)
    monkeypatch.setattr("ingest.macro_orchestrator.maybe_auto_sync", lambda *a, **k: None)
    monkeypatch.setattr("ingest.macro_orchestrator.refresh_company_cash", lambda *a, **k: pd.DataFrame())
    orch.refresh_all_macro(tmp_path, ingest=True, force_full=False)
    assert any(c[0] == "fred" and c[1] == "DGS10" for c in calls)
    assert any(c[0] == "treasury" and c[1] == "DGS10" for c in calls)
    assert (tmp_path / "cache" / "macro" / "summary.json").exists()


def test_refresh_filters_by_frequency(tmp_path, monkeypatch):
    fetched = []

    def fake_fetch(series, start, data_dir, **kwargs):
        fetched.append(series.id)
        return pd.DataFrame()

    monkeypatch.setattr("ingest.macro_orchestrator.ingest_enabled", lambda: True)
    monkeypatch.setattr("ingest.macro_orchestrator.maybe_auto_sync", lambda *a, **k: None)
    monkeypatch.setattr(orch, "fetch_one_raw", fake_fetch)
    monkeypatch.setattr(orch, "rebuild_all_macro_cache", lambda *a, **k: None)
    monkeypatch.setattr(orch, "refresh_company_cash", lambda *a, **k: pd.DataFrame())

    orch.refresh_all_macro(
        tmp_path,
        ingest=True,
        frequencies=orch.MACRO_DAILY_FREQUENCIES,
        auto_sync=False,
    )
    assert fetched
    assert all(
        s.frequency == "daily"
        for s in load_macro().raw_series
        if s.id in fetched
    )
    daily_ids = {s.id for s in orch.iter_raw_series(frequencies=orch.MACRO_DAILY_FREQUENCIES)}
    assert set(fetched) == daily_ids

    fetched.clear()
    orch.refresh_all_macro(
        tmp_path,
        ingest=True,
        frequencies=orch.MACRO_NON_DAILY_FREQUENCIES,
        auto_sync=False,
    )
    assert fetched
    assert "dgs10" not in fetched
    assert all(
        s.frequency != "daily"
        for s in load_macro().raw_series
        if s.id in fetched
    )


def test_iter_raw_series_splits_daily():
    daily = orch.iter_raw_series(frequencies=orch.MACRO_DAILY_FREQUENCIES)
    non_daily = orch.iter_raw_series(frequencies=orch.MACRO_NON_DAILY_FREQUENCIES)
    assert daily and all(s.frequency == "daily" for s in daily)
    assert non_daily and all(s.frequency != "daily" for s in non_daily)
    assert {s.id for s in daily}.isdisjoint({s.id for s in non_daily})
    assert len(daily) + len(non_daily) == len(load_macro().raw_series)


def test_iter_raw_series_for_tab_rates():
    rates = orch.iter_raw_series_for_tab("rates")
    ids = {s.id for s in rates}
    assert "dgs10" not in ids and "dgs3mo" not in ids and "dgs2" not in ids
    assert "cpiaucsl" not in ids
    daily_ids = {s.id for s in orch.iter_raw_series_for_tab("rates", include_daily=True)}
    assert "dgs10" in daily_ids and "dgs3mo" in daily_ids and "dgs2" in daily_ids


def test_refresh_macro_tab_only_rates_raw(tmp_path, monkeypatch):
    fetched = []

    def fake_fetch(series, start, data_dir, **kwargs):
        fetched.append(series.id)
        return pd.DataFrame()

    monkeypatch.setattr("ingest.macro_orchestrator.ingest_enabled", lambda: True)
    monkeypatch.setattr("ingest.macro_orchestrator.maybe_auto_sync", lambda *a, **k: None)
    monkeypatch.setattr(orch, "fetch_one_raw", fake_fetch)
    monkeypatch.setattr(orch, "rebuild_macro_tab_cache", lambda tab, data_dir: None)
    monkeypatch.setattr(orch, "refresh_company_cash", lambda *a, **k: pd.DataFrame())

    orch.refresh_macro_tab(tmp_path, "rates", ingest=True, auto_sync=False)
    rates_ids = {s.id for s in orch.iter_raw_series_for_tab("rates")}
    assert set(fetched) == rates_ids

def test_incremental_empty_fred_does_not_fallback(tmp_path, monkeypatch):
    upsert_macro_series(
        "dgs10",
        pd.DataFrame({
            "date": pd.to_datetime(["2026-01-02"]),
            "value": [4.0],
            "source": ["fred"],
        }),
        tmp_path,
    )
    calls = []

    def fake_fred(symbol, start, client=None):
        calls.append(("fred", symbol, start))
        return pd.DataFrame()

    def fake_treasury(symbol, years, real=False, client=None):
        calls.append(("treasury", symbol, tuple(years)))
        return pd.DataFrame({
            "date": pd.to_datetime(["2026-01-03"]),
            "value": [9.9],
            "source": ["treasury"],
        })

    monkeypatch.setattr(orch, "fetch_fred_series", fake_fred)
    monkeypatch.setattr(orch, "fetch_treasury_tenor", fake_treasury)
    monkeypatch.setattr(orch, "fetch_bls_series", lambda *a, **k: pd.DataFrame())
    monkeypatch.setattr(orch, "fetch_bea_pce", lambda *a, **k: pd.DataFrame())
    monkeypatch.setattr(orch, "fetch_census_retail", lambda *a, **k: pd.DataFrame())
    monkeypatch.setattr(orch, "fetch_yahoo_tnx", lambda *a, **k: pd.DataFrame())
    monkeypatch.setattr("ingest.macro_orchestrator.ingest_enabled", lambda: True)
    monkeypatch.setattr("ingest.macro_orchestrator.maybe_auto_sync", lambda *a, **k: None)

    series = next(s for s in load_macro().raw_series if s.id == "dgs10")
    orch.fetch_one_raw(
        series,
        "2025-12-01",
        tmp_path,
        years_back=10,
        allow_empty_fallback=False,
    )
    assert any(c[0] == "fred" for c in calls)
    assert not any(c[0] == "treasury" for c in calls)
    out = read_macro_series("dgs10", tmp_path)
    assert float(out.iloc[-1]["value"]) == 4.0


def test_incremental_fred_error_falls_back(tmp_path, monkeypatch):
    upsert_macro_series(
        "dgs10",
        pd.DataFrame({
            "date": pd.to_datetime(["2026-01-02"]),
            "value": [4.0],
            "source": ["fred"],
        }),
        tmp_path,
    )
    calls = []

    def fake_fred(symbol, start, client=None):
        calls.append("fred")
        raise RuntimeError("boom")

    def fake_treasury(symbol, years, real=False, client=None):
        calls.append("treasury")
        return pd.DataFrame({
            "date": pd.to_datetime(["2026-01-03"]),
            "value": [4.5],
            "source": ["treasury"],
        })

    monkeypatch.setattr(orch, "fetch_fred_series", fake_fred)
    monkeypatch.setattr(orch, "fetch_treasury_tenor", fake_treasury)
    series = next(s for s in load_macro().raw_series if s.id == "dgs10")
    orch.fetch_one_raw(
        series,
        "2025-12-01",
        tmp_path,
        allow_empty_fallback=False,
    )
    assert calls == ["fred", "treasury"]
    out = read_macro_series("dgs10", tmp_path)
    assert float(out.iloc[-1]["value"]) == 4.5


def test_bls_years_follow_start(monkeypatch):
    seen = {}

    def fake_bls(series_id, start_year, end_year, client=None):
        seen["args"] = (series_id, start_year, end_year)
        return pd.DataFrame()

    monkeypatch.setattr(orch, "fetch_bls_series", fake_bls)
    orch.fetch_one_provider("bls", "CUSR0000SA0", "2024-11-15", years_back=10)
    assert seen["args"][1] == 2024
    assert seen["args"][2] >= 2024


def test_treasury_years_follow_start(monkeypatch):
    seen = {}

    def fake_treasury(symbol, years, real=False, client=None):
        seen["years"] = list(years)
        return pd.DataFrame()

    monkeypatch.setattr(orch, "fetch_treasury_tenor", fake_treasury)
    orch.fetch_one_provider("treasury", "DGS10", "2025-06-01", years_back=10)
    assert seen["years"][0] == 2025
    assert seen["years"][-1] >= 2025


def test_treasury_years_clamp_pre_1990(monkeypatch):
    seen = {}

    def fake_treasury(symbol, years, real=False, client=None):
        seen["years"] = list(years)
        return pd.DataFrame()

    monkeypatch.setattr(orch, "fetch_treasury_tenor", fake_treasury)
    orch.fetch_one_provider("treasury", "DGS10", "1939-01-01", years_back=10)
    assert seen["years"]
    assert seen["years"][0] == 1990
    assert all(year >= 1990 for year in seen["years"])
    assert 1989 not in seen["years"]
