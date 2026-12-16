import json

import httpx
import pandas as pd

from ingest.macro_bls import fetch_bls_series
from ingest.macro_yahoo import fetch_yahoo_tnx


def _expected_bls_windows(start_year: int, end_year: int, span: int) -> list[tuple[int, int]]:
    windows = []
    year = start_year
    while year <= end_year:
        windows.append((year, min(year + span - 1, end_year)))
        year += span
    return windows


def _fake_bls_client(windows: list[tuple[int, int]]):
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        start_year = int(body["startyear"])
        end_year = int(body["endyear"])
        windows.append((start_year, end_year))
        return httpx.Response(
            200,
            json={
                "status": "REQUEST_SUCCEEDED",
                "Results": {
                    "series": [{
                        "data": [
                            {"year": str(start_year), "period": "M01", "value": "1.0"},
                            {"year": str(end_year), "period": "M12", "value": "2.0"},
                        ]
                    }]
                },
            },
        )

    return httpx.Client(transport=httpx.MockTransport(handler))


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


def test_bls_chunks_contiguous_windows_with_key(monkeypatch):
    monkeypatch.setenv("WEB4_BLS_API_KEY", "test-key")
    windows: list[tuple[int, int]] = []
    with _fake_bls_client(windows) as client:
        df = fetch_bls_series("CUSR0000SA0", 1939, 2026, client=client)
    expected = _expected_bls_windows(1939, 2026, 20)
    assert windows == expected
    assert all(end - start + 1 <= 20 for start, end in windows)
    assert windows[0][0] == 1939
    assert windows[-1][1] == 2026
    years = set(pd.to_datetime(df["date"]).dt.year)
    assert 1939 in years
    assert 2026 in years


def test_bls_chunks_contiguous_windows_without_key(monkeypatch):
    monkeypatch.delenv("WEB4_BLS_API_KEY", raising=False)
    windows: list[tuple[int, int]] = []
    with _fake_bls_client(windows) as client:
        df = fetch_bls_series("PAYEMS", 1939, 2026, client=client)
    expected = _expected_bls_windows(1939, 2026, 10)
    assert windows == expected
    assert all(end - start + 1 <= 10 for start, end in windows)
    years = set(pd.to_datetime(df["date"]).dt.year)
    assert 1939 in years
    assert 2026 in years
