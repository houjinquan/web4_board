from datetime import date, timedelta

import pandas as pd

from config import get_market, load_settings
from ingest.orchestrator import fetch_market_bars



def _indexed(close: float, *, volume: bool) -> pd.DataFrame:
    idx = pd.to_datetime(["2026-10-08"])
    idx.name = "date"
    data = {
        "open": [close - 1],
        "high": [close + 1],
        "low": [close - 2],
        "close": [close],
    }
    if volume:
        data["volume"] = [1000.0]
    return pd.DataFrame(data, index=idx)


def test_equity_intraday_and_backfill_both_use_cboe_start(tmp_path, monkeypatch):
    last = date.today() - timedelta(days=10)
    from storage.parquet_store import upsert_bars

    upsert_bars(
        "us_aapl_vxapl",
        pd.DataFrame(
            {
                "date": pd.to_datetime([last.isoformat()]),
                "underlying_open": [300.0],
                "underlying_high": [301.0],
                "underlying_low": [299.0],
                "underlying_close": [300.5],
                "underlying_volume": [1.0],
                "vol_open": [20.0],
                "vol_high": [21.0],
                "vol_low": [19.0],
                "vol_close": [20.5],
                "source": ["yahoo|yahoo"],
            }
        ),
        tmp_path,
    )
    seen: list[tuple[str, str, str]] = []

    def fake_yahoo(symbol, start, end=None):
        seen.append(("yahoo", symbol, start))
        return _indexed(340.0, volume=True)

    def fake_cboe(symbol, start, client=None):
        seen.append(("cboe", symbol, start))
        return _indexed(27.9, volume=False)

    def boom(*args, **kwargs):
        raise AssertionError("yahoo pair must not run for cboe vol")

    monkeypatch.setattr("ingest.orchestrator.fetch_yahoo_ohlc", fake_yahoo)
    monkeypatch.setattr("ingest.vol_indices.fetch_cboe_ohlc", fake_cboe)
    monkeypatch.setattr("ingest.orchestrator.fetch_yahoo_pair", boom)
    market = get_market("us_aapl_vxapl")
    settings = load_settings()

    incremental = fetch_market_bars(
        market, settings, mode="intraday", data_dir=tmp_path
    )
    assert incremental.ok
    assert "cboe" in str(incremental.source)
    assert incremental.bars.iloc[-1]["vol_close"] == 27.9
    assert str(incremental.bars.iloc[-1]["vol_source"]).startswith("cboe")
    overlap = (last - timedelta(days=settings.ingest_overlap_days)).isoformat()
    assert seen == [("yahoo", "AAPL", overlap), ("cboe", "VXAPL", overlap)]

    seen.clear()
    full = fetch_market_bars(market, settings, mode="backfill", data_dir=tmp_path)
    assert full.ok
    full_start = (date.today() - timedelta(days=365 * settings.backfill_years)).isoformat()
    assert seen == [("yahoo", "AAPL", full_start), ("cboe", "VXAPL", full_start)]


def test_equity_cboe_empty_fails(monkeypatch):
    monkeypatch.setattr(
        "ingest.orchestrator.fetch_yahoo_ohlc",
        lambda symbol, start, end=None: _indexed(340.0, volume=True),
    )
    monkeypatch.setattr(
        "ingest.vol_indices.fetch_cboe_ohlc",
        lambda symbol, start, client=None: pd.DataFrame(),
    )
    monkeypatch.setattr(
        "ingest.vol_indices.fetch_yahoo_ohlc",
        lambda *a, **k: pd.DataFrame(),
    )
    monkeypatch.setattr(
        "ingest.vol_indices.fetch_yahoo_series",
        lambda *a, **k: pd.Series(dtype=float),
    )
    result = fetch_market_bars(get_market("us_ibm_vxibm"), load_settings(), mode="backfill")
    assert not result.ok
    assert "cboe" in (result.error or "") or "vol" in (result.error or "")
