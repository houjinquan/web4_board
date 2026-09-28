from __future__ import annotations

import pandas as pd

from config import load_settings
from metrics.options_cache import (
    DAILY_FEATURE_KEYS,
    OPTION_PROFILES,
    SIGNAL_KEYS,
    _slice_payload,
    attach_p_v_link_geometry,
    build_ticker_cache,
    build_vol_proxy_bars,
)


def _ohlc(n=40):
    dates = pd.date_range("2025-01-02", periods=n, freq="B")
    close = pd.Series(range(100, 100 + n), dtype=float)
    return pd.DataFrame(
        {
            "Date": dates,
            "open": close - 0.5,
            "high": close + 1.0,
            "low": close - 1.0,
            "close": close,
            "volume": 1_000_000.0,
        }
    )


def test_vol_proxy_bars_columns():
    bars = build_vol_proxy_bars(_ohlc(), atr_n=20)
    for col in (
        "date",
        "underlying_open",
        "underlying_high",
        "underlying_low",
        "underlying_close",
        "vol_close",
        "vol_high",
        "vol_low",
    ):
        assert col in bars.columns
    assert bars["vol_close"].notna().sum() > 0


def test_attach_geometry_adds_price_state():
    settings = load_settings()
    out = attach_p_v_link_geometry(_ohlc(300), settings)
    assert "price_state" in out.columns
    assert "narrative" in out.columns
    assert "price_atr_down" in out.columns
    assert len(out) == 300


def test_slice_payload_dual_strategy_and_markers():
    settings = load_settings()
    n = 30
    dates = pd.date_range("2026-01-02", periods=n, freq="B")
    close = pd.Series(range(100, 100 + n), dtype=float)
    df = pd.DataFrame(
        {
            "Date": dates,
            "open": close - 0.5,
            "high": close + 1.0,
            "low": close - 1.0,
            "close": close,
            "volume": 1_000_000.0,
            "Call OI": 5000.0,
            "Put OI": 4000.0,
            "OI Put-Call Ratio": 0.8,
            "Option Volume Put-Call Ratio": 0.9,
            "Option Volume Total": 10_000.0,
            "donchian_upper": close + 2.0,
            "donchian_lower": close - 2.0,
            "signal_p_option_link_v1": ["FLAT"] * n,
            "patterns_p_option_link_v1": [""] * n,
            "score_p_option_link_v1": [0.0] * n,
            "reason_cn_p_option_link_v1": [""] * n,
            "signal_p_option_link_v2": ["FLAT"] * n,
            "patterns_p_option_link_v2": [""] * n,
            "score_p_option_link_v2": [0.0] * n,
            "reason_cn_p_option_link_v2": [""] * n,
            "VolPCR": [0.9] * n,
            "price_state": ["down"] * n,
            "price_state_days": [5] * n,
            "price_atr_down": [True] * n,
            "price_atr_up": [False] * n,
            "narrative": ["top"] * n,
            "price_move_5d_atr": [1.5] * n,
            "price_move_5d_ok": [True] * n,
        }
    )
    df.loc[20, "signal_p_option_link_v1"] = "LONG_BIAS"
    df.loc[20, "patterns_p_option_link_v1"] = "panic:true"
    df.loc[20, "score_p_option_link_v1"] = 90.0

    df.loc[25, "signal_p_option_link_v2"] = "SHORT_BIAS"
    df.loc[25, "patterns_p_option_link_v2"] = "distribution:div"
    df.loc[25, "score_p_option_link_v2"] = 75.0

    payload = _slice_payload(df, "1M", settings)
    assert payload["ohlc_available"] is True
    assert "option_missing" in payload
    assert len(payload["option_missing"]) == len(payload["dates"])
    assert "p_option_link_v1" in payload["markers"]
    assert "p_option_link_v2" in payload["markers"]
    assert len(payload["markers"]["p_option_link_v1"]) == 1
    assert payload["markers"]["p_option_link_v1"][0]["side"] == "long"
    assert len(payload["markers"]["p_option_link_v2"]) == 1
    assert payload["markers"]["p_option_link_v2"][0]["side"] == "short"

    daily = payload["daily"]
    assert "signal" not in daily
    assert "p_option_link_v1" in daily and "p_option_link_v2" in daily
    for k in SIGNAL_KEYS:
        assert k in daily["p_option_link_v1"]
        assert k in daily["p_option_link_v2"]
    for k in DAILY_FEATURE_KEYS:
        assert k in daily


def test_slice_payload_empty_structure():
    settings = load_settings()
    empty_df = pd.DataFrame()
    payload = _slice_payload(empty_df, "1M", settings)
    assert payload["dates"] == []
    assert payload["ohlc_available"] is False
    assert payload["option_missing"] == []
    assert payload["markers"] == {profile: [] for profile in OPTION_PROFILES}
    assert "p_option_link_v1" in payload["daily"]
    assert "p_option_link_v2" in payload["daily"]
    for k in SIGNAL_KEYS:
        assert payload["daily"]["p_option_link_v1"][k] == []
        assert payload["daily"]["p_option_link_v2"][k] == []
    for k in DAILY_FEATURE_KEYS:
        assert payload["daily"][k] == []


def test_build_ticker_cache_missing_ticker_returns_safe_payload():
    settings = load_settings()
    doc = build_ticker_cache("NONEXISTENT", settings=settings)
    assert doc["ticker"] == "NONEXISTENT"
    assert doc["missing"] is True
    assert doc["source"] == "parquet"
    assert "1M" in doc["series_by_range"]
    s = doc["series_by_range"]["1M"]
    assert s["option_missing"] == []
    assert s["markers"] == {profile: [] for profile in OPTION_PROFILES}
    assert "p_option_link_v1" in s["daily"] and "p_option_link_v2" in s["daily"]


def test_build_ticker_cache_dual_run_success(tmp_path):
    """build_ticker_cache reads signals from stored parquet; source is 'parquet'."""
    settings = load_settings()
    n = 60
    dates = pd.date_range("2026-01-02", periods=n, freq="B")
    close = pd.Series(range(100, 100 + n), dtype=float)

    # Write a full parquet with OHLCV + option columns + pre-stored signal columns.
    parquet_data = pd.DataFrame(
        {
            "Date": dates,
            "open": close - 0.5,
            "high": close + 1.0,
            "low": close - 1.0,
            "close": close,
            "volume": 1_000_000.0,
            # TARGET_COLS (option data)
            "Close Price": close,
            "Option Volume Total": [5_000.0] * n,
            "Option Volume Put-Call Ratio": [1.0] * n,
            "Call Volume": [3_000.0] * n,
            "Put Volume": [2_000.0] * n,
            "OI Total": [9_000.0] * n,
            "OI Put-Call Ratio": [0.8] * n,
            "Call OI": [5_000.0] * n,
            "Put OI": [4_000.0] * n,
            # Pre-stored signal columns
            "signal_p_option_link_v1": ["FLAT"] * n,
            "patterns_p_option_link_v1": [""] * n,
            "score_p_option_link_v1": [0.0] * n,
            "reason_cn_p_option_link_v1": [""] * n,
            "signal_p_option_link_v2": ["FLAT"] * n,
            "patterns_p_option_link_v2": [""] * n,
            "score_p_option_link_v2": [0.0] * n,
            "reason_cn_p_option_link_v2": [""] * n,
        }
    )
    parquet_dir = tmp_path / "data" / "parquet"
    parquet_dir.mkdir(parents=True)
    parquet_data.to_parquet(parquet_dir / "QQQ.parquet", index=False)

    doc = build_ticker_cache("QQQ", option_root=tmp_path, settings=settings)
    assert doc["source"] == "parquet"
    assert "1M" in doc["series_by_range"]
    s = doc["series_by_range"]["1M"]
    assert "option_missing" in s
    assert s["ohlc_available"] is True
    assert "p_option_link_v1" in s["markers"]
    assert "p_option_link_v2" in s["markers"]
    assert "p_option_link_v1" in s["daily"]
    assert "p_option_link_v2" in s["daily"]
    for k in SIGNAL_KEYS:
        assert k in s["daily"]["p_option_link_v1"]
        assert k in s["daily"]["p_option_link_v2"]
    for k in DAILY_FEATURE_KEYS:
        assert k in s["daily"]


def test_price_only_day_is_option_missing(tmp_path, monkeypatch):
    """Price-only rows (no Option Volume Total) are flagged option_missing=True.

    build_daily_signals must NOT be called; signals are read from stored parquet.
    Day 1 has stored signal_p_option_link_v1 = "LONG_BIAS".
    Day 2 is price-only: Option Volume Total is null → option_missing=True,
    call_oi=None, signal→"FLAT".
    """
    import builtins
    import sys as _sys

    settings = load_settings()

    # Real counter: intercept builtins.__import__ so that whenever
    # strategy.p_option_link_v1 or v2 is (re-)imported inside web4_option_path,
    # its build_daily_signals is wrapped to increment this counter.
    # If build_ticker_cache ever calls the function, the assertion below will fail.
    build_daily_signals_calls = {"n": 0}
    _STRATEGY_TARGETS = frozenset({
        "strategy.p_option_link_v1",
        "strategy.p_option_link_v2",
    })

    def _make_bds_wrapper(orig, counter):
        def _wrapped(*a, **kw):
            counter["n"] += 1
            return orig(*a, **kw)
        _wrapped._bds_tracked = True
        return _wrapped

    _orig_import = builtins.__import__

    def _tracking_import(name, globals=None, locals=None, fromlist=(), level=0):
        result = _orig_import(name, globals, locals, fromlist, level)
        # After each import: if a strategy module appeared in sys.modules, wrap it.
        for tgt in _STRATEGY_TARGETS:
            m = _sys.modules.get(tgt)
            if m is not None and hasattr(m, "build_daily_signals"):
                bds = m.build_daily_signals
                if not getattr(bds, "_bds_tracked", False):
                    m.build_daily_signals = _make_bds_wrapper(bds, build_daily_signals_calls)
        return result

    monkeypatch.setattr(builtins, "__import__", _tracking_import)

    # Both days have close and fall within the last 10 years (inside 10Y window).
    dates = [pd.Timestamp("2025-09-01"), pd.Timestamp("2025-09-02")]

    parquet_data = pd.DataFrame(
        {
            "Date": dates,
            "open": [99.0, 100.0],
            "high": [101.0, 102.0],
            "low": [98.0, 99.0],
            "close": [100.0, 101.0],
            "volume": [1_000_000.0, 1_000_000.0],
            # TARGET_COLS
            "Close Price": [100.0, 101.0],
            "Option Volume Total": [10_000.0, float("nan")],   # day 2 is price-only
            "Option Volume Put-Call Ratio": [0.9, float("nan")],
            "Call Volume": [6_000.0, float("nan")],
            "Put Volume": [4_000.0, float("nan")],
            "OI Total": [9_000.0, float("nan")],
            "OI Put-Call Ratio": [0.8, float("nan")],
            "Call OI": [5_000.0, float("nan")],
            "Put OI": [4_000.0, float("nan")],
            # Pre-stored signal columns – day 2 has no stored signal
            "signal_p_option_link_v1": ["LONG_BIAS", float("nan")],
            "patterns_p_option_link_v1": ["panic:true", float("nan")],
            "score_p_option_link_v1": [90.0, float("nan")],
            "reason_cn_p_option_link_v1": ["testing", float("nan")],
            "signal_p_option_link_v2": [float("nan"), float("nan")],
            "patterns_p_option_link_v2": [float("nan"), float("nan")],
            "score_p_option_link_v2": [float("nan"), float("nan")],
            "reason_cn_p_option_link_v2": [float("nan"), float("nan")],
        }
    )
    parquet_dir = tmp_path / "data" / "parquet"
    parquet_dir.mkdir(parents=True)
    parquet_data.to_parquet(parquet_dir / "USAR.parquet", index=False)

    doc = build_ticker_cache("USAR", option_root=tmp_path, settings=settings)
    series = doc["series_by_range"]["10Y"]

    assert doc["source"] == "parquet"
    assert series["option_missing"] == [False, True]
    assert series["ohlc"]["close"][1] is not None    # price-only day still has close
    assert series["call_oi"][1] is None              # no option data on day 2

    v1 = series["daily"]["p_option_link_v1"]["signal"]
    assert v1[0] == "LONG_BIAS"   # read from stored parquet
    assert v1[1] == "FLAT"        # null stored signal → "FLAT"

    # build_daily_signals was never called; counter stays 0.
    assert build_daily_signals_calls["n"] == 0
