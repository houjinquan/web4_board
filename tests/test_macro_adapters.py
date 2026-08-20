import httpx
import pandas as pd

from ingest.macro_bls import fetch_bls_series
from ingest.macro_yahoo import fetch_yahoo_tnx


def test_bls_parses_monthly():
    body = {
        "status": "REQUEST_SUCCEEDED",
        "Results": {"series": [{"data": [
            {"year": "2026", "period": "M01", "value": "314.2"},
            {"year": "2026", "period": "M02", "value": "315.0"},
        ]}]},
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=body)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        df = fetch_bls_series("CUSR0000SA0", 2026, 2026, client=client)
    assert len(df) == 2
    assert df.iloc[0]["date"].month == 1


def test_yahoo_tnx_monkeypatch(monkeypatch):
    idx = pd.to_datetime(["2026-01-02", "2026-01-03"])
    fake = pd.DataFrame({"Close": [4.1, 4.2]}, index=idx)

    def fake_download(*args, **kwargs):
        return fake

    monkeypatch.setattr("ingest.macro_yahoo.yf.download", fake_download)
    df = fetch_yahoo_tnx("2020-01-01")
    assert list(df["value"]) == [4.1, 4.2]
    assert (df["source"] == "yahoo").all()
