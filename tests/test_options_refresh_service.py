"""Tests for refresh_option_prices (Task 4: 网页刷新写价格).

storage.option_store lives in the sibling web4_option checkout; we use
metrics.options_cache.web4_option_path to import it without polluting
the board's sys.modules (both checkouts share package names like
``storage``, ``ingest``, ``strategy``).
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pytest

from api.options_refresh_service import refresh_option_prices
from config import load_settings
from metrics.options_cache import default_option_root, web4_option_path

# The real web4_option checkout (sibling in this worktree) — used as the
# Python package root when calling storage.option_store helpers.
_OPTION_PKG = default_option_root()


# ---------------------------------------------------------------------------
# Thin wrappers that use web4_option_path so board/option package names
# don't collide in sys.modules.
# ---------------------------------------------------------------------------


def _upsert_option_columns(ticker: str, df: pd.DataFrame, data_root: Path) -> None:
    with web4_option_path(_OPTION_PKG):
        from storage.option_store import upsert_option_columns  # noqa: PLC0415
        upsert_option_columns(ticker, df, data_root)


def _upsert_price_columns(ticker: str, df: pd.DataFrame, data_root: Path) -> None:
    with web4_option_path(_OPTION_PKG):
        from storage.option_store import upsert_price_columns  # noqa: PLC0415
        upsert_price_columns(ticker, df, data_root)


def _read_stored_frame(ticker: str, data_root: Path) -> pd.DataFrame:
    with web4_option_path(_OPTION_PKG):
        from storage.option_store import read_stored_frame  # noqa: PLC0415
        return read_stored_frame(ticker, data_root)


# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------


def _make_option_row(date_str: str) -> pd.DataFrame:
    """One-row option DataFrame suitable for upsert_option_columns."""
    with web4_option_path(_OPTION_PKG):
        from ingest.optioncharts_csv import TARGET_COLS  # noqa: PLC0415

    row = {
        col: (pd.Timestamp(date_str) if col == "Date" else 1.0)
        for col in TARGET_COLS
    }
    return pd.DataFrame([row])


def _write_price(
    ticker: str, date_str: str, close: float, data_root: Path
) -> None:
    """Seed a close price into the stored frame."""
    prices = pd.DataFrame(
        {"open": [close], "high": [close], "low": [close], "close": [close], "volume": [10.0]},
        index=pd.to_datetime([date_str]),
    )
    prices.index.name = "date"
    prices_df = prices.reset_index().rename(columns={"date": "Date"})
    _upsert_price_columns(ticker, prices_df, data_root)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_refresh_writes_prices_and_seeds_missing_file(tmp_path, monkeypatch):
    """Short USAR history reseeds + QQQ empty-store seed both land in ok.

    USAR has only one stored date (<10Y floor), so Yahoo ``start`` is the
    ``backfill_years`` seed — same as an empty store — not ``min(Date)−7``.
    """
    option_root = tmp_path / "option"
    data_dir = tmp_path / "board"
    option_data_root = option_root / "data"
    settings = load_settings()

    # Pre-write USAR: 2026-01-02 option row, no prices
    _upsert_option_columns("USAR", _make_option_row("2026-01-02"), option_data_root)

    captured_start: dict[str, str] = {}

    def fake_yahoo(symbol: str, start: str, end=None) -> pd.DataFrame:
        captured_start[symbol] = start
        day = "2026-01-02" if symbol == "USAR" else "2026-01-05"
        df = pd.DataFrame(
            {"open": [1.0], "high": [2.0], "low": [0.5], "close": [1.5], "volume": [9.0]},
            index=pd.to_datetime([day]),
        )
        df.index.name = "date"
        return df

    monkeypatch.setattr("api.options_refresh_service.fetch_yahoo_ohlc", fake_yahoo)

    report = refresh_option_prices(
        data_dir, option_root, ["USAR", "QQQ"], settings
    )

    assert report["ok"] == ["USAR", "QQQ"]
    assert report["skipped"] == []
    assert report["failed"] == []

    # Prices must be persisted
    row = _read_stored_frame("USAR", option_data_root).iloc[0]
    assert float(row["close"]) == 1.5
    assert float(row["Close Price"]) == 1.5
    assert float(_read_stored_frame("QQQ", option_data_root)["close"].iloc[0]) == 1.5

    seed_start = (date.today() - timedelta(days=365 * settings.backfill_years)).isoformat()
    assert captured_start["USAR"] == seed_start
    assert captured_start["QQQ"] == seed_start


def test_long_history_uses_overlap_start(tmp_path, monkeypatch):
    """When stored bars already meet the 10Y floor, Yahoo starts at min(Date)−7."""
    from api.options_refresh_service import _min_price_bars_for_overlap

    option_root = tmp_path / "option"
    data_dir = tmp_path / "board"
    option_data_root = option_root / "data"
    settings = load_settings()
    n = _min_price_bars_for_overlap(settings)
    dates = pd.bdate_range("2016-01-04", periods=n)
    prices = pd.DataFrame(
        {
            "Date": dates,
            "open": 1.0,
            "high": 1.0,
            "low": 1.0,
            "close": 1.0,
            "volume": 10.0,
        }
    )
    _upsert_price_columns("AAPL", prices, option_data_root)

    captured: dict[str, str] = {}

    def fake_yahoo(symbol: str, start: str, end=None) -> pd.DataFrame:
        captured[symbol] = start
        df = pd.DataFrame(
            {"open": [2.0], "high": [2.0], "low": [2.0], "close": [2.0], "volume": [11.0]},
            index=pd.to_datetime([dates[-1]]),
        )
        df.index.name = "date"
        return df

    monkeypatch.setattr("api.options_refresh_service.fetch_yahoo_ohlc", fake_yahoo)
    report = refresh_option_prices(data_dir, option_root, ["AAPL"], settings)

    assert report["ok"] == ["AAPL"]
    expected = (pd.Timestamp(dates.min()) - pd.Timedelta(days=7)).strftime("%Y-%m-%d")
    assert captured["AAPL"] == expected


def test_yahoo_failure_leaves_parquet_unchanged(tmp_path, monkeypatch):
    """When Yahoo raises, the ticker lands in 'failed' and stored data is intact."""
    option_root = tmp_path / "option"
    data_dir = tmp_path / "board"
    option_data_root = option_root / "data"

    # Pre-write USAR with option data + price close=3
    _upsert_option_columns("USAR", _make_option_row("2026-01-02"), option_data_root)
    _write_price("USAR", "2026-01-02", 3.0, option_data_root)

    def bad_yahoo(*a, **k):
        raise RuntimeError("yahoo down")

    monkeypatch.setattr("api.options_refresh_service.fetch_yahoo_ohlc", bad_yahoo)

    report = refresh_option_prices(
        data_dir, option_root, ["USAR"], load_settings()
    )

    assert "USAR" in report["failed"]
    stored = _read_stored_frame("USAR", option_data_root)
    assert float(stored["close"].iloc[0]) == 3.0


def test_empty_yahoo_marks_ticker_failed(tmp_path, monkeypatch):
    """Empty Yahoo result (no exception) → failed, existing data unchanged."""
    option_root = tmp_path / "option"
    data_dir = tmp_path / "board"
    option_data_root = option_root / "data"

    _upsert_option_columns("USAR", _make_option_row("2026-01-02"), option_data_root)
    _write_price("USAR", "2026-01-02", 5.0, option_data_root)

    monkeypatch.setattr(
        "api.options_refresh_service.fetch_yahoo_ohlc",
        lambda *a, **k: pd.DataFrame(),
    )

    report = refresh_option_prices(
        data_dir, option_root, ["USAR"], load_settings()
    )

    assert "USAR" in report["failed"]
    assert float(_read_stored_frame("USAR", option_data_root)["close"].iloc[0]) == 5.0


def test_no_parquet_seeds_via_yahoo_backfill(tmp_path, monkeypatch):
    """Ticker with no parquet → Yahoo seed at backfill_years floor → ok."""
    option_root = tmp_path / "option"
    data_dir = tmp_path / "board"
    option_data_root = option_root / "data"
    settings = load_settings()

    captured: dict[str, str] = {}

    def fake_yahoo(symbol: str, start: str, end=None) -> pd.DataFrame:
        captured[symbol] = start
        df = pd.DataFrame(
            {"open": [10.0], "high": [11.0], "low": [9.0], "close": [10.5], "volume": [100.0]},
            index=pd.to_datetime(["2026-01-06"]),
        )
        df.index.name = "date"
        return df

    monkeypatch.setattr("api.options_refresh_service.fetch_yahoo_ohlc", fake_yahoo)

    report = refresh_option_prices(data_dir, option_root, ["GOOGL"], settings)

    assert report["ok"] == ["GOOGL"]
    assert report["skipped"] == []
    assert report["failed"] == []
    expected_start = (date.today() - timedelta(days=365 * settings.backfill_years)).isoformat()
    assert captured["GOOGL"] == expected_start
    stored = _read_stored_frame("GOOGL", option_data_root)
    assert float(stored["close"].iloc[0]) == 10.5


def test_empty_yahoo_on_seed_marks_failed_without_parquet(tmp_path, monkeypatch):
    """Seed path with empty Yahoo → failed; no close rows persisted."""
    option_root = tmp_path / "option"
    data_dir = tmp_path / "board"
    option_data_root = option_root / "data"

    monkeypatch.setattr(
        "api.options_refresh_service.fetch_yahoo_ohlc",
        lambda *a, **k: pd.DataFrame(),
    )

    report = refresh_option_prices(data_dir, option_root, ["GOOGL"], load_settings())

    assert report["failed"] == ["GOOGL"]
    assert report["ok"] == []
    assert report["skipped"] == []
    stored = _read_stored_frame("GOOGL", option_data_root)
    assert stored.empty or "close" not in stored.columns or stored["close"].dropna().empty


def test_run_options_prices_rebuild_wiring(tmp_path, monkeypatch):
    """run_options_prices_rebuild wiring contract:

    - write_options_cache called only for ok tickers (not skipped/price-failed)
    - a single write_options_cache failure doesn't stop other ok tickers
    - final state is 'failed' and error list contains price-failed + cache-failed tickers
    - skipped tickers are absent from the error list
    """
    from api.options_refresh_service import run_options_prices_rebuild

    # Tickers: USAR ok, MP price-failed, QQQ skipped, RKLB ok but cache write fails, SPY ok
    fake_price_report = {
        "ok": ["USAR", "RKLB", "SPY"],
        "failed": ["MP"],
        "skipped": ["QQQ"],
    }

    cache_written: list[str] = []

    def fake_refresh(data_dir, option_root, tickers, settings):
        return fake_price_report

    def fake_write_cache(data_dir, tickers, option_root=None, settings=None, **kw):
        assert len(tickers) == 1, "write_options_cache must be called one ticker at a time"
        sym = tickers[0]
        cache_written.append(sym)
        if sym == "RKLB":
            raise RuntimeError("cache write bombed")

    monkeypatch.setattr("api.options_refresh_service.refresh_option_prices", fake_refresh)
    monkeypatch.setattr("api.options_refresh_service.write_options_cache", fake_write_cache)
    monkeypatch.setattr(
        "api.options_refresh_service.option_price_universe_tickers",
        lambda: ["USAR", "MP", "QQQ", "RKLB", "SPY"],
    )

    run_options_prices_rebuild(tmp_path, force=True)

    # write_options_cache must only be called for ok tickers
    assert set(cache_written) == {"USAR", "RKLB", "SPY"}
    # QQQ (skipped) and MP (price-failed) must never be passed to write_options_cache
    assert "QQQ" not in cache_written
    assert "MP" not in cache_written

    # Final status reflects both price failure and cache-write failure
    from api.options_refresh_service import read_options_prices_refresh_status
    status = read_options_prices_refresh_status(tmp_path)
    assert status["state"] == "done_with_errors"
    error = status["error"]
    assert "MP" in error       # price-failed
    assert "RKLB" in error     # cache-write failed
    assert "QQQ" not in error  # skipped, not an error
    assert "USAR" not in error # succeeded end-to-end
    assert "SPY" not in error  # succeeded end-to-end


def test_refresh_status_error_is_string_after_ticker_failures(tmp_path, monkeypatch):
    """failed_tickers must be stored as a str so RefreshStatusResponse can parse it."""
    from api.options_refresh_service import (
        read_options_prices_refresh_status,
        run_options_prices_rebuild,
    )
    from api.schemas import RefreshStatusResponse

    monkeypatch.setattr(
        "api.options_refresh_service.refresh_option_prices",
        lambda *a, **k: {"ok": [], "failed": ["MP", "RKLB"], "skipped": []},
    )
    monkeypatch.setattr(
        "api.options_refresh_service.write_options_cache",
        lambda *a, **k: None,
    )
    monkeypatch.setattr(
        "api.options_refresh_service.option_price_universe_tickers",
        lambda: ["MP", "RKLB"],
    )

    run_options_prices_rebuild(tmp_path, force=True)
    payload = read_options_prices_refresh_status(tmp_path)
    model = RefreshStatusResponse(**payload)
    assert model.state == "failed"
    assert isinstance(model.error, str)
    assert "MP" in model.error
    assert "RKLB" in model.error


def test_prices_rebuild_uses_full_universe_and_has_no_oas_path(tmp_path, monkeypatch):
    from api import options_refresh_service as svc

    refreshed: list[str] = []
    cached: list[str] = []
    monkeypatch.setattr(
        svc,
        "option_price_universe_tickers",
        lambda: ["SPY", "AAPL", "QQQ"],
        raising=False,
    )
    monkeypatch.setattr(svc, "option_chip_tickers", lambda: ["QQQ"])

    def fake_refresh(data_dir, option_root, tickers, settings):
        refreshed.extend(tickers)
        return {"ok": list(tickers), "failed": [], "skipped": []}

    def fake_cache(data_dir, tickers, **kwargs):
        cached.extend(tickers)

    monkeypatch.setattr(svc, "refresh_option_prices", fake_refresh)
    monkeypatch.setattr(svc, "write_options_cache", fake_cache)

    svc.run_options_prices_rebuild(tmp_path, force=True)

    assert refreshed == ["SPY", "AAPL", "QQQ"]
    assert cached == ["SPY", "AAPL", "QQQ"]
    assert not hasattr(svc, "_best_effort_oas_daily_update")
    assert not hasattr(svc, "_run_oas_daily_update")


def test_full_prices_success_stamps_but_single_ticker_does_not(tmp_path, monkeypatch):
    from api import options_refresh_service as svc
    from api.refresh_stamps import options_prices_is_fresh, read_stamps

    monkeypatch.setattr(svc, "option_price_universe_tickers", lambda: ["SPY"])
    monkeypatch.setattr(svc, "option_chip_tickers", lambda: ["SPY"])
    monkeypatch.setattr(
        svc,
        "refresh_option_prices",
        lambda *a, **k: {"ok": ["SPY"], "failed": [], "skipped": []},
    )
    monkeypatch.setattr(svc, "write_options_cache", lambda *a, **k: None)

    svc.run_options_prices_rebuild(tmp_path, ticker="SPY", force=True)
    assert not options_prices_is_fresh(read_stamps(tmp_path))

    svc.run_options_prices_rebuild(tmp_path, force=True)
    assert options_prices_is_fresh(read_stamps(tmp_path))
    last = svc.read_options_prices_refresh_last(tmp_path)
    assert last["state"] == "done"
    assert last["succeeded"] == ["SPY"]


def test_rebuild_mode_skips_yahoo_and_only_writes_cache(tmp_path, monkeypatch):
    """RefreshMode=Rebuild: no Yahoo; write_options_cache only."""
    from api import options_refresh_service as svc
    from api.refresh_stamps import options_prices_is_fresh, read_stamps

    refreshed: list[str] = []
    cached: list[str] = []
    monkeypatch.setattr(svc, "option_price_universe_tickers", lambda: ["SPY", "QQQ"])
    monkeypatch.setattr(svc, "option_chip_tickers", lambda: ["QQQ"])

    def fake_refresh(data_dir, option_root, tickers, settings):
        refreshed.extend(tickers)
        return {"ok": list(tickers), "failed": [], "skipped": []}

    def fake_cache(data_dir, tickers, **kwargs):
        cached.extend(tickers)

    monkeypatch.setattr(svc, "refresh_option_prices", fake_refresh)
    monkeypatch.setattr(svc, "write_options_cache", fake_cache)

    svc.run_options_prices_rebuild(tmp_path, force=True, ingest=False)

    assert refreshed == []
    assert cached == ["SPY", "QQQ"]
    assert options_prices_is_fresh(read_stamps(tmp_path))
    last = svc.read_options_prices_refresh_last(tmp_path)
    assert last["state"] == "done"
    assert last["succeeded"] == ["SPY", "QQQ"]


def test_rebuild_mode_cache_failure_does_not_stamp(tmp_path, monkeypatch):
    from api import options_refresh_service as svc
    from api.refresh_stamps import options_prices_is_fresh, read_stamps

    monkeypatch.setattr(svc, "option_price_universe_tickers", lambda: ["SPY", "QQQ"])
    monkeypatch.setattr(svc, "option_chip_tickers", lambda: ["QQQ"])

    def fake_cache(data_dir, tickers, **kwargs):
        if tickers[0] == "QQQ":
            raise RuntimeError("cache bombed")

    monkeypatch.setattr(
        svc,
        "refresh_option_prices",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("Yahoo must not run")),
    )
    monkeypatch.setattr(svc, "write_options_cache", fake_cache)

    svc.run_options_prices_rebuild(tmp_path, force=True, ingest=False)

    status = svc.read_options_prices_refresh_status(tmp_path)
    assert status["state"] == "done_with_errors"
    assert "QQQ" in (status.get("error") or "")
    assert not options_prices_is_fresh(read_stamps(tmp_path))


def test_ingest_none_follows_ingest_enabled(tmp_path, monkeypatch):
    from api import options_refresh_service as svc

    refreshed: list[str] = []
    monkeypatch.setattr(svc, "option_price_universe_tickers", lambda: ["SPY"])
    monkeypatch.setattr(svc, "option_chip_tickers", lambda: ["SPY"])

    def fake_refresh(data_dir, option_root, tickers, settings):
        refreshed.extend(tickers)
        return {"ok": list(tickers), "failed": [], "skipped": []}

    monkeypatch.setattr(svc, "refresh_option_prices", fake_refresh)
    monkeypatch.setattr(svc, "write_options_cache", lambda *a, **k: None)
    monkeypatch.setenv("WEB4_BOARD_REFRESH_INGEST", "0")

    svc.run_options_prices_rebuild(tmp_path, force=True)
    assert refreshed == []
