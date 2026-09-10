from datetime import date, timedelta

import pandas as pd

from config import get_market, load_settings
from ingest.base import IngestResult
from ingest.orchestrator import fetch_market_bars, refresh_margin_overlay, refresh_market
from storage.margin_store import upsert_margin_ratio
from storage.parquet_store import read_bars, underlying_bad_mask, upsert_bars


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


def test_intraday_ifund_uses_overlap_start_when_parquet_exists(tmp_path, monkeypatch):
    last = date.today() - timedelta(days=8)
    upsert_bars(
        "us_spx_vix",
        pd.DataFrame(
            {
                "date": pd.to_datetime([last.isoformat()]),
                "underlying_close": [100.0],
                "vol_close": [15.0],
                "source": ["ifund"],
            }
        ),
        tmp_path,
    )
    seen: dict[str, str] = {}

    def fake_ifund(start, end=None):
        seen["start"] = start
        return IngestResult(
            _bars("ifund"),
            {"underlying_close": 100.5, "vol_close": 15.2},
            "ifund",
            True,
        )

    monkeypatch.setattr("ingest.orchestrator.fetch_ifund_spx_vix_pair", fake_ifund)
    market = get_market("us_spx_vix")
    result = fetch_market_bars(market, load_settings(), mode="intraday", data_dir=tmp_path)
    assert result.ok
    expected = (last - timedelta(days=load_settings().ingest_overlap_days)).isoformat()
    assert seen["start"] == expected


def test_intraday_ifund_empty_parquet_uses_backfill_start(tmp_path, monkeypatch):
    seen: dict[str, str] = {}

    def fake_ifund(start, end=None):
        seen["start"] = start
        return IngestResult(
            _bars("ifund"),
            {"underlying_close": 100.5, "vol_close": 15.2},
            "ifund",
            True,
        )

    monkeypatch.setattr("ingest.orchestrator.fetch_ifund_spx_vix_pair", fake_ifund)
    market = get_market("us_spx_vix")
    result = fetch_market_bars(market, load_settings(), mode="intraday", data_dir=tmp_path)
    assert result.ok
    full = date.today() - timedelta(days=365 * load_settings().backfill_years)
    assert pd.Timestamp(seen["start"]).normalize() == pd.Timestamp(full.isoformat()).normalize()


def test_refresh_market_upserts_overlap_day(tmp_path, monkeypatch):
    last = date.today() - timedelta(days=1)
    upsert_bars(
        "us_spx_vix",
        pd.DataFrame(
            {
                "date": pd.to_datetime([last.isoformat()]),
                "underlying_close": [90.0],
                "vol_close": [10.0],
                "source": ["ifund"],
            }
        ),
        tmp_path,
    )
    incoming = pd.DataFrame(
        {
            "date": pd.to_datetime([last.isoformat()]),
            "underlying_open": [91.0],
            "underlying_high": [92.0],
            "underlying_low": [89.0],
            "underlying_close": [91.5],
            "vol_open": [11.0],
            "vol_high": [12.0],
            "vol_low": [10.0],
            "vol_close": [11.2],
            "source": ["ifund"],
        }
    )
    monkeypatch.setattr(
        "ingest.orchestrator.fetch_ifund_spx_vix_pair",
        lambda start, end=None: IngestResult(
            incoming,
            {"underlying_close": 91.5, "vol_close": 11.2},
            "ifund",
            True,
        ),
    )
    monkeypatch.setattr(
        "ingest.orchestrator.rebuild_market_cache",
        lambda *a, **k: {"market_id": "us_spx_vix"},
    )
    monkeypatch.setattr("ingest.orchestrator.write_market_cache", lambda *a, **k: None)
    market = get_market("us_spx_vix")
    assert refresh_market(market, tmp_path, load_settings(), mode="intraday")
    from storage.parquet_store import read_bars

    out = read_bars("us_spx_vix", tmp_path)
    assert len(out) == 1
    assert out.iloc[0]["underlying_close"] == 91.5


def test_refresh_market_backfills_when_ohlc_missing(tmp_path, monkeypatch):
    last = date.today() - timedelta(days=1)
    upsert_bars(
        "us_spx_vix",
        pd.DataFrame(
            {
                "date": pd.to_datetime([last.isoformat()]),
                "underlying_close": [90.0],
                "vol_close": [10.0],
                "source": ["yahoo"],
            }
        ),
        tmp_path,
    )
    seen: dict[str, str] = {}

    def fake_fetch(market, settings, mode="intraday", data_dir=None):
        seen["mode"] = mode
        return IngestResult(
            _bars("yahoo"),
            {"underlying_close": 100.5, "vol_close": 15.2},
            "yahoo",
            True,
        )

    monkeypatch.setattr("ingest.orchestrator.fetch_market_bars", fake_fetch)
    monkeypatch.setattr(
        "ingest.orchestrator.rebuild_market_cache",
        lambda *a, **k: {"market_id": "us_spx_vix"},
    )
    monkeypatch.setattr("ingest.orchestrator.write_market_cache", lambda *a, **k: None)
    market = get_market("us_spx_vix")
    assert refresh_market(market, tmp_path, load_settings(), mode="intraday")
    assert seen["mode"] == "backfill"


def test_refresh_market_stays_intraday_when_ohlc_complete(tmp_path, monkeypatch):
    last = date.today() - timedelta(days=1)
    upsert_bars(
        "us_spx_vix",
        _bars("yahoo").assign(date=pd.to_datetime([last.isoformat()])),
        tmp_path,
    )
    modes: list[str] = []

    def fake_fetch(market, settings, mode="intraday", data_dir=None):
        modes.append(mode)
        return IngestResult(
            _bars("yahoo").assign(date=pd.to_datetime([last.isoformat()])),
            {"underlying_close": 100.5, "vol_close": 15.2},
            "yahoo",
            True,
        )

    monkeypatch.setattr("ingest.orchestrator.fetch_market_bars", fake_fetch)
    monkeypatch.setattr(
        "ingest.orchestrator.rebuild_market_cache",
        lambda *a, **k: {"market_id": "us_spx_vix"},
    )
    monkeypatch.setattr("ingest.orchestrator.write_market_cache", lambda *a, **k: None)
    market = get_market("us_spx_vix")
    assert refresh_market(market, tmp_path, load_settings(), mode="intraday")
    assert modes == ["intraday"]


def test_refresh_overlap_bad_uses_heal_not_backfill(tmp_path, monkeypatch):
    last = date.today() - timedelta(days=1)
    upsert_bars(
        "us_spx_vix",
        pd.DataFrame(
            {
                "date": pd.to_datetime([last.isoformat()]),
                "underlying_close": [90.0],
                "vol_close": [10.0],
                "source": ["yahoo"],
            }
        ),
        tmp_path,
    )
    modes: list[str] = []

    def fake_fetch(market, settings, mode="intraday", data_dir=None):
        modes.append(mode)
        if mode == "intraday":
            bars = pd.DataFrame(
                {
                    "date": pd.to_datetime([last.isoformat()]),
                    "underlying_close": [91.0],
                    "vol_close": [11.0],
                    "source": ["yahoo"],
                }
            )
        else:
            bars = pd.DataFrame(
                {
                    "date": pd.to_datetime([last.isoformat()]),
                    "underlying_open": [90.0],
                    "underlying_high": [92.0],
                    "underlying_low": [89.0],
                    "underlying_close": [91.0],
                    "vol_close": [11.0],
                    "source": ["yahoo"],
                }
            )
        return IngestResult(
            bars,
            {"underlying_close": 91.0, "vol_close": 11.0},
            "yahoo",
            True,
        )

    monkeypatch.setattr("ingest.orchestrator.fetch_market_bars", fake_fetch)
    monkeypatch.setattr("ingest.orchestrator.needs_ohlc_backfill", lambda df: False)
    monkeypatch.setattr(
        "ingest.orchestrator.rebuild_market_cache",
        lambda *a, **k: {"market_id": "us_spx_vix"},
    )
    monkeypatch.setattr("ingest.orchestrator.write_market_cache", lambda *a, **k: None)
    market = get_market("us_spx_vix")
    assert refresh_market(market, tmp_path, load_settings(), mode="intraday")
    assert modes == ["intraday", "heal"]
    out = read_bars("us_spx_vix", tmp_path)
    assert out.iloc[0]["underlying_high"] == 92.0


def test_refresh_market_drops_underlying_bad_rows(tmp_path, monkeypatch):
    last = date.today() - timedelta(days=1)
    dirty = last + timedelta(days=1)
    upsert_bars(
        "us_spx_vix",
        pd.DataFrame(
            {
                "date": pd.to_datetime([last.isoformat(), dirty.isoformat()]),
                "underlying_open": [100.0, pd.NA],
                "underlying_high": [101.0, pd.NA],
                "underlying_low": [99.0, pd.NA],
                "underlying_close": [100.5, 100.5],
                "vol_close": [15.0, 15.0],
                "source": ["yahoo", "yahoo"],
            }
        ),
        tmp_path,
    )

    def fake_fetch(market, settings, mode="intraday", data_dir=None):
        return IngestResult(
            _bars("yahoo").assign(date=pd.to_datetime([last.isoformat()])),
            {"underlying_close": 100.5, "vol_close": 15.2},
            "yahoo",
            True,
        )

    monkeypatch.setattr("ingest.orchestrator.fetch_market_bars", fake_fetch)
    monkeypatch.setattr("ingest.orchestrator.needs_ohlc_backfill", lambda df: False)
    monkeypatch.setattr(
        "ingest.orchestrator.rebuild_market_cache",
        lambda *a, **k: {"market_id": "us_spx_vix"},
    )
    monkeypatch.setattr("ingest.orchestrator.write_market_cache", lambda *a, **k: None)
    market = get_market("us_spx_vix")
    assert refresh_market(market, tmp_path, load_settings(), mode="intraday")
    out = read_bars("us_spx_vix", tmp_path)
    assert int(underlying_bad_mask(out).sum()) == 0


def test_yahoo_fallback_skips_close_only_when_history_complete(tmp_path, monkeypatch):
    last = date.today() - timedelta(days=1)
    upsert_bars(
        "hk_hsi_vhsi",
        _bars("yahoo").assign(date=pd.to_datetime([last.isoformat()])),
        tmp_path,
    )
    market = get_market("hk_hsi_vhsi")

    monkeypatch.setattr(
        "ingest.orchestrator.fetch_yahoo_pair",
        lambda *a, **k: IngestResult(pd.DataFrame(), None, "yahoo", False, "pair fail"),
    )
    monkeypatch.setattr(
        "ingest.orchestrator.fetch_yahoo_ohlc", lambda *a, **k: pd.DataFrame()
    )
    series_called = {"n": 0}

    def boom_series(*a, **k):
        series_called["n"] += 1
        return pd.Series([1.0], index=pd.to_datetime([last.isoformat()]))

    monkeypatch.setattr("ingest.orchestrator.fetch_yahoo_series", boom_series)
    result = fetch_market_bars(
        market, load_settings(), mode="intraday", data_dir=tmp_path
    )
    assert not result.ok
    assert series_called["n"] == 0


def test_refresh_margin_overlay_uses_overlap_start(tmp_path, monkeypatch):
    last = date.today() - timedelta(days=6)
    upsert_margin_ratio(
        pd.DataFrame(
            {
                "date": pd.to_datetime([last.isoformat()]),
                "ratio_pct": [9.0],
                "source": ["ifund"],
            }
        ),
        tmp_path,
    )
    seen: dict[str, str] = {}

    def fake_margin(start, end=None):
        seen["start"] = start
        return pd.DataFrame(
            {
                "date": pd.to_datetime([date.today().isoformat()]),
                "ratio_pct": [10.0],
                "source": ["ifund"],
            }
        )

    monkeypatch.setattr("ingest.orchestrator.fetch_margin_ratio", fake_margin)
    assert refresh_margin_overlay(tmp_path, load_settings(), mode="intraday")
    expected = (last - timedelta(days=load_settings().ingest_overlap_days)).isoformat()
    assert seen["start"] == expected
