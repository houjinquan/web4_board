import pandas as pd

from config import get_market, load_settings
from ingest.base import IngestResult
from ingest.orchestrator import fetch_market_bars


def _bars(source: str) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-08-03"]),
            "underlying_open": [100.0],
            "underlying_high": [101.0],
            "underlying_low": [99.0],
            "underlying_close": [100.5],
            "vol_open": [15.0],
            "vol_high": [16.0],
            "vol_low": [14.0],
            "vol_close": [15.2],
            "source": [source],
        }
    )


def test_us_spx_vix_prefers_ifund(monkeypatch):
    monkeypatch.setattr(
        "ingest.orchestrator.fetch_ifund_spx_vix_pair",
        lambda start, end=None: IngestResult(
            _bars("ifund"),
            {"underlying_close": 100.5, "vol_close": 15.2},
            "ifund",
            True,
        ),
    )

    def boom(*a, **k):
        raise AssertionError("yahoo should not run when ifund succeeds")

    monkeypatch.setattr("ingest.orchestrator.fetch_yahoo_pair", boom)
    market = get_market("us_spx_vix")
    result = fetch_market_bars(market, load_settings(), mode="intraday")
    assert result.ok
    assert result.source == "ifund"


def test_us_spx_vix_falls_back_to_yahoo(monkeypatch):
    monkeypatch.setattr(
        "ingest.orchestrator.fetch_ifund_spx_vix_pair",
        lambda start, end=None: IngestResult(
            pd.DataFrame(), None, "ifund", False, "empty series from ifund"
        ),
    )
    monkeypatch.setattr(
        "ingest.orchestrator.fetch_yahoo_pair",
        lambda *a, **k: IngestResult(
            _bars("yahoo"),
            {"underlying_close": 100.5, "vol_close": 15.2},
            "yahoo",
            True,
        ),
    )
    market = get_market("us_spx_vix")
    result = fetch_market_bars(market, load_settings(), mode="intraday")
    assert result.ok
    assert result.source == "yahoo"
