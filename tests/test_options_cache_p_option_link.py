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
    assert "error:" in doc["source"]
    assert "1M" in doc["series_by_range"]
    s = doc["series_by_range"]["1M"]
    assert s["markers"] == {profile: [] for profile in OPTION_PROFILES}
    assert "p_option_link_v1" in s["daily"] and "p_option_link_v2" in s["daily"]


def test_build_ticker_cache_dual_run_success(monkeypatch):
    settings = load_settings()
    n = 60
    dates = pd.date_range("2026-01-02", periods=n, freq="B")
    close = pd.Series(range(100, 100 + n), dtype=float)
    mock_features = pd.DataFrame(
        {
            "Date": dates,
            "VolPCR": [1.0] * n,
            "OIPCR": [0.8] * n,
            "VolMed5_Pctile": [50.0] * n,
            "OIMed5_Pctile": [50.0] * n,
            "OI_Vol_Div5_Rel": [0.0] * n,
            "OIPCR_JumpPct": [0.0] * n,
            "Vol_OI_GapPct": [0.0] * n,
            "PCR_AbsDiff_Pctile": [50.0] * n,
            "VolPCR_Pctile": [80.0] * n,
            "PricePctileToDate": [10.0] * n,
            "Ret20": [-0.1] * n,
            "DownDays5": [4] * n,
            "DistFrom20HighPct": [-0.05] * n,
            "Range20Pctile": [50.0] * n,
            "BothOI_UpDays5": [0] * n,
            "CallOI_UpDays3": [0] * n,
            "CallOI_ChgMean3": [0.0] * n,
            "Call OI": [5000.0] * n,
            "Put OI": [4000.0] * n,
            "OI Put-Call Ratio": [0.8] * n,
            "Option Volume Put-Call Ratio": [1.0] * n,
            "CallOI_Chg": [0.0] * n,
            "CallVol_Chg": [0.0] * n,
            "Ret1": [0.0] * n,
            "Close Price": close,
        }
    )
    mock_yahoo = pd.DataFrame(
        {
            "date": dates,
            "open": close - 0.5,
            "high": close + 1.0,
            "low": close - 1.0,
            "close": close,
            "volume": 1_000_000.0,
        }
    ).set_index("date")

    monkeypatch.setattr("metrics.options_cache.load_option_features", lambda ticker, root: mock_features)
    monkeypatch.setattr("metrics.options_cache.fetch_yahoo_ohlc", lambda ticker, start=None: mock_yahoo)

    doc = build_ticker_cache("QQQ", settings=settings)
    assert doc["source"] == "option+yahoo"
    assert "1M" in doc["series_by_range"]
    s = doc["series_by_range"]["1M"]
    assert "p_option_link_v1" in s["markers"]
    assert "p_option_link_v2" in s["markers"]
    assert "p_option_link_v1" in s["daily"]
    assert "p_option_link_v2" in s["daily"]
    for k in SIGNAL_KEYS:
        assert k in s["daily"]["p_option_link_v1"]
        assert k in s["daily"]["p_option_link_v2"]
    for k in DAILY_FEATURE_KEYS:
        assert k in s["daily"]
