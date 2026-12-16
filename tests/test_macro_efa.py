from ingest.macro_efa import (
    fetch_efa_series,
    fred_saar_millions_to_quarterly_billions,
    parse_efa_quarterly_csv,
)
from ingest.macro_orchestrator import fetch_one_provider


def test_efa_quarterly_csv_maps_stripped_headers_and_dates():
    csv = (
        '"Date","Issuance, Net","Issuance, Gross","Retirement, Gross",'
        '"    Retirements, Repurchases","    Retirements, Mergers and Acquisitions"\n'
        '"2026:Q2"," 151.95"," 501.85"," 349.90"," 216.40"," 133.50"\n'
    )
    frame = parse_efa_quarterly_csv(csv)
    row = frame.loc[frame["date"] == "2026-06-30"].iloc[0]
    assert row["eq_net"] == 151.95
    assert row["eq_buyback"] == 216.40


def test_fred_saar_millions_to_quarterly_billions():
    assert fred_saar_millions_to_quarterly_billions(-657928) == -164.482


def test_fred_provider_converts_net_issuance_saar(monkeypatch):
    import pandas as pd

    def fake_fred(symbol, start, client=None):
        return pd.DataFrame(
            {
                "date": ["2026-06-30"],
                "value": [-657928.0],
                "source": ["fred"],
            }
        )

    monkeypatch.setattr("ingest.macro_orchestrator.fetch_fred_series", fake_fred)
    frame = fetch_one_provider("fred", "BOGZ1FA103164155Q", "2020-01-01", 10)
    assert float(frame.iloc[0]["value"]) == -164.482
