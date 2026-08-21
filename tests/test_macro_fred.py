import httpx
from ingest.macro_fred import fetch_fred_series


def test_fred_parses_observations(monkeypatch):
    monkeypatch.setenv("WEB4_FRED_API_KEY", "abc")
    payload = {
        "observations": [
            {"date": "2026-01-02", "value": "4.17"},
            {"date": "2026-01-03", "value": "."},
            {"date": "2026-01-06", "value": "4.19"},
        ]
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert "api_key=abc" in str(request.url)
        assert "series_id=DGS10" in str(request.url)
        return httpx.Response(200, json=payload)

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as client:
        df = fetch_fred_series("DGS10", "2020-01-01", client=client)
    assert list(df["value"]) == [4.17, 4.19]
    assert (df["source"] == "fred").all()


def test_fred_no_key_falls_back_to_csv(monkeypatch):
    monkeypatch.delenv("WEB4_FRED_API_KEY", raising=False)

    def handler(request: httpx.Request) -> httpx.Response:
        assert "fredgraph.csv" in str(request.url)
        assert "id=DGS10" in str(request.url)
        body = "observation_date,DGS10\n2019-12-01,1.5\n2020-01-02,4.17\n2020-01-03,4.19\n"
        return httpx.Response(200, text=body)

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as client:
        df = fetch_fred_series("DGS10", "2020-01-01", client=client)
    assert list(df["value"]) == [4.17, 4.19]
    assert (df["source"] == "fred").all()
