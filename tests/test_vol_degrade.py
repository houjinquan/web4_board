"""波动率失败时：不回填昨日 vol；可写入已齐全日并返回 ok=False。"""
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


def test_yahoo_vol_fail_does_not_invent_today_with_old_vol(tmp_path, monkeypatch):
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
        "ingest.orchestrator.fetch_vol_chain",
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
    assert not result.ok
    assert "vol" in (result.error or "").lower() or "empty" in (result.error or "").lower()
    # 不得出现「今日标的 + 昨日 vol」
    if result.bars is not None and not result.bars.empty:
        last_date = pd.Timestamp(result.bars["date"].iloc[-1]).normalize()
        assert last_date <= pd.Timestamp(last).normalize()


def test_cboe_vol_empty_does_not_invent_today_with_old_vol(tmp_path, monkeypatch):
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
    result = fetch_market_bars(
        get_market("us_ibm_vxibm"),
        load_settings(),
        mode="intraday",
        data_dir=tmp_path,
    )
    assert not result.ok
    if result.bars is not None and not result.bars.empty:
        last_date = pd.Timestamp(result.bars["date"].iloc[-1]).normalize()
        assert last_date <= pd.Timestamp(last).normalize()
        assert float(result.bars.iloc[-1]["vol_close"]) == 20.5


def test_cboe_vol_empty_without_history_still_fails(monkeypatch):
    monkeypatch.setattr(
        "ingest.orchestrator.fetch_yahoo_ohlc",
        lambda symbol, start, end=None: _u_ohlc("2026-10-08", 340.0),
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
    result = fetch_market_bars(
        get_market("us_ibm_vxibm"), load_settings(), mode="backfill"
    )
    assert not result.ok


def test_vol_missing_latest_day_returns_incomplete(tmp_path, monkeypatch):
    """Cboe 有历史但缺标的最新日、且无可用 fallback → bars 止于齐全日，ok=False。"""
    days = pd.to_datetime(["2026-11-04", "2026-11-05"])
    monkeypatch.setattr(
        "ingest.orchestrator.fetch_yahoo_ohlc",
        lambda symbol, start, end=None: pd.DataFrame(
            {
                "open": [100.0, 99.0],
                "high": [101.0, 100.0],
                "low": [99.0, 90.0],
                "close": [100.5, 91.0],
                "volume": [1e6, 1e6],
            },
            index=pd.DatetimeIndex(days, name="date"),
        ),
    )

    def fake_cboe(symbol, start, client=None):
        idx = pd.to_datetime(["2026-11-04"])
        idx.name = "date"
        return pd.DataFrame(
            {"open": [20.0], "high": [21.0], "low": [19.0], "close": [20.5]},
            index=idx,
        )

    monkeypatch.setattr("ingest.vol_indices.fetch_cboe_ohlc", fake_cboe)
    # RVX：探测确认 Yahoo 无可用符号，无 fallback
    result = fetch_market_bars(
        get_market("us_rut_rvx"),
        load_settings(),
        mode="backfill",
        data_dir=tmp_path,
    )
    assert not result.ok
    assert "missing latest" in (result.error or "")
    assert not result.bars.empty
    assert pd.Timestamp(result.bars["date"].iloc[-1]).strftime("%Y-%m-%d") == "2026-11-04"
