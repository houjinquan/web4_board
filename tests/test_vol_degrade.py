"""波动率失败时仍写入标的，并沿用本地旧波动率。"""
from datetime import date, timedelta

import pandas as pd

from config import get_market, load_settings
from ingest.base import IngestResult
from ingest.orchestrator import fetch_market_bars
from storage.parquet_store import upsert_bars


def _u_ohlc(day: str, close: float, volume: float = 1_000_000.0) -> pd.DataFrame:
    idx = pd.to_datetime([day])
    idx.name = "date"
    return pd.DataFrame(
        {
            "open": [close - 1],
            "high": [close + 1],
            "low": [close - 2],
            "close": [close],
            "volume": [volume],
        },
        index=idx,
    )


def test_yahoo_vol_fail_uses_existing_vol(tmp_path, monkeypatch):
    last = date.today() - timedelta(days=1)
    upsert_bars(
        "jp_n225_jniv",
        pd.DataFrame(
            {
                "date": pd.to_datetime([last.isoformat()]),
                "underlying_open": [64000.0],
                "underlying_high": [64100.0],
                "underlying_low": [63900.0],
                "underlying_close": [64050.0],
                "underlying_volume": [100.0],
                "vol_close": [32.18],
                "underlying_source": ["yahoo"],
                "vol_source": ["yahoo"],
                "source": ["yahoo|yahoo"],
            }
        ),
        tmp_path,
    )
    today = date.today().isoformat()

    monkeypatch.setattr(
        "ingest.orchestrator.fetch_yahoo_pair",
        lambda *a, **k: IngestResult(
            pd.DataFrame(), None, "yahoo", False, "empty series from yahoo"
        ),
    )
    monkeypatch.setattr(
        "ingest.orchestrator.fetch_yahoo_ohlc",
        lambda symbol, start, end=None: _u_ohlc(today, 62907.84),
    )
    monkeypatch.setattr(
        "ingest.orchestrator.fetch_vol_for_market",
        lambda *a, **k: IngestResult(
            pd.DataFrame(), None, "none", False, "all vol sources failed (yahoo empty)"
        ),
    )

    result = fetch_market_bars(
        get_market("jp_n225_jniv"),
        load_settings(),
        mode="intraday",
        data_dir=tmp_path,
    )
    assert result.ok
    assert float(result.bars.iloc[-1]["underlying_close"]) == 62907.84
    assert float(result.bars.iloc[-1]["vol_close"]) == 32.18
    assert "yahoo" in str(result.source)


def test_cboe_vol_empty_uses_existing_vol(tmp_path, monkeypatch):
    last = date.today() - timedelta(days=1)
    upsert_bars(
        "us_ibm_vxibm",
        pd.DataFrame(
            {
                "date": pd.to_datetime([last.isoformat()]),
                "underlying_open": [300.0],
                "underlying_high": [301.0],
                "underlying_low": [299.0],
                "underlying_close": [300.5],
                "underlying_volume": [1.0],
                "vol_close": [20.5],
                "underlying_source": ["yahoo"],
                "vol_source": ["cboe"],
                "source": ["yahoo|cboe"],
            }
        ),
        tmp_path,
    )
    today = date.today().isoformat()
    monkeypatch.setattr(
        "ingest.orchestrator.fetch_yahoo_ohlc",
        lambda symbol, start, end=None: _u_ohlc(today, 340.0),
    )
    monkeypatch.setattr(
        "ingest.orchestrator.fetch_cboe_ohlc",
        lambda symbol, start, client=None: pd.DataFrame(),
    )
    result = fetch_market_bars(
        get_market("us_ibm_vxibm"),
        load_settings(),
        mode="intraday",
        data_dir=tmp_path,
    )
    assert result.ok
    assert float(result.bars.iloc[-1]["underlying_close"]) == 340.0
    assert float(result.bars.iloc[-1]["vol_close"]) == 20.5


def test_cboe_vol_empty_without_history_still_fails(monkeypatch):
    monkeypatch.setattr(
        "ingest.orchestrator.fetch_yahoo_ohlc",
        lambda symbol, start, end=None: _u_ohlc("2026-10-08", 340.0),
    )
    monkeypatch.setattr(
        "ingest.orchestrator.fetch_cboe_ohlc",
        lambda symbol, start, client=None: pd.DataFrame(),
    )
    result = fetch_market_bars(
        get_market("us_ibm_vxibm"), load_settings(), mode="backfill"
    )
    assert not result.ok
