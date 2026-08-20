import pandas as pd

from ingest import macro_orchestrator as orch


def test_orchestrator_fallback_and_cache(tmp_path, monkeypatch):
    calls = []

    def fake_fred(symbol, start, client=None):
        calls.append(("fred", symbol))
        return pd.DataFrame()

    def fake_treasury(symbol, years, real=False, client=None):
        calls.append(("treasury", symbol))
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
    monkeypatch.setattr("api.auth.ingest_enabled", lambda: True)
    monkeypatch.setattr("ingest.macro_orchestrator.ingest_enabled", lambda: True)
    monkeypatch.setattr("scripts.sync_to_aliyun.maybe_auto_sync", lambda *a, **k: None)
    monkeypatch.setattr("ingest.macro_orchestrator.maybe_auto_sync", lambda *a, **k: None)
    orch.refresh_all_macro(tmp_path, ingest=True)
    assert ("fred", "DGS10") in calls
    assert ("treasury", "DGS10") in calls
    assert (tmp_path / "cache" / "macro" / "summary.json").exists()
