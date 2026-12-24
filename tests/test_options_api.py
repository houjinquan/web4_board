"""Options tab cache + API contracts."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from metrics.options_cache import (
    DAILY_FEATURE_KEYS,
    DEFAULT_OPTION_TICKER,
    _signal_side,
    list_stored_option_tickers,
    load_option_watchlist,
    option_chip_tickers,
    option_price_universe_tickers,
    write_options_cache,
)


def _seed_option_universe(
    option_root,
    *,
    chips: list[str],
    sp500: list[str] | None = None,
) -> None:
    cfg = option_root / "config"
    cfg.mkdir(parents=True, exist_ok=True)
    files = {
        "option_chips.json": chips,
        "universe_sp500.json": sp500 or [],
        "universe_ndx100.json": [],
        "universe_custom_stocks.json": chips,
        "universe_custom_etfs.json": [],
    }
    for filename, tickers in files.items():
        (cfg / filename).write_text(
            json.dumps({"tickers": tickers}),
            encoding="utf-8",
        )


def _seed_options_cache(tmp_path) -> None:
    out = tmp_path / "cache" / "options"
    out.mkdir(parents=True, exist_ok=True)
    dates = [f"2026-01-{i:02d}" for i in range(2, 12)]
    n = len(dates)
    daily = {key: [None] * n for key in DAILY_FEATURE_KEYS}
    daily["p_option_link_v1"] = {
        "signal": ["FLAT"] * n,
        "patterns": [""] * n,
        "score": [0.0] * n,
        "reason_cn": [""] * n,
    }
    daily["p_option_link_v1"]["signal"][3] = "LONG_BIAS"
    daily["p_option_link_v1"]["signal"][5] = "SHORT_BIAS"
    daily["p_option_link_v1"]["signal"][7] = "WAIT_VOL"
    daily["p_option_link_v1"]["patterns"][3] = "panic:true"
    daily["p_option_link_v1"]["patterns"][5] = "distribution:jump"
    daily["p_option_link_v1"]["patterns"][7] = "compression:straddle_build"
    daily["p_option_link_v1"]["score"][3] = 88.0
    daily["p_option_link_v1"]["score"][5] = 60.0
    daily["p_option_link_v1"]["score"][7] = 40.0

    daily["p_option_link_v2"] = {
        "signal": ["FLAT"] * n,
        "patterns": [""] * n,
        "score": [0.0] * n,
        "reason_cn": [""] * n,
    }
    daily["p_option_link_v2"]["signal"][3] = "LONG_BIAS"
    daily["p_option_link_v2"]["signal"][5] = "SHORT_BIAS"
    daily["p_option_link_v2"]["signal"][7] = "WAIT_VOL"
    daily["p_option_link_v2"]["patterns"][3] = "panic:true"
    daily["p_option_link_v2"]["patterns"][5] = "distribution:jump"
    daily["p_option_link_v2"]["patterns"][7] = "compression:straddle_build"
    daily["p_option_link_v2"]["score"][3] = 88.0
    daily["p_option_link_v2"]["score"][5] = 60.0
    daily["p_option_link_v2"]["score"][7] = 40.0

    daily["VolPCR"] = [1.0 + i * 0.01 for i in range(n)]
    daily["price_state"] = ["down"] * n
    daily["narrative"] = ["top"] * n

    markers = {
        "p_option_link_v1": [
            {"date": dates[3], "side": "long", "signal": "LONG_BIAS"},
            {"date": dates[5], "side": "short", "signal": "SHORT_BIAS"},
            {"date": dates[7], "side": "wait", "signal": "WAIT_VOL"},
        ],
        "p_option_link_v2": [
            {"date": dates[3], "side": "long", "signal": "LONG_BIAS"},
            {"date": dates[5], "side": "short", "signal": "SHORT_BIAS"},
            {"date": dates[7], "side": "wait", "signal": "WAIT_VOL"},
        ],
    }
    series = {
        "dates": dates,
        "ohlc": {
            "open": [100 + i for i in range(n)],
            "high": [101 + i for i in range(n)],
            "low": [99 + i for i in range(n)],
            "close": [100.5 + i for i in range(n)],
        },
        "ohlc_available": True,
        "volume": [1_000_000 + i * 1000 for i in range(n)],
        "call_oi": [10_000 + i for i in range(n)],
        "put_oi": [8_000 + i for i in range(n)],
        "oi_pcr": [0.6 + i * 0.01 for i in range(n)],
        "vol_pcr": [0.8 + i * 0.01 for i in range(n)],
        "donchian_upper": [102 + i for i in range(n)],
        "donchian_lower": [98 + i for i in range(n)],
        "markers": markers,
        "daily": daily,
        "option_missing": [False, True],
    }
    payload = {
        "ticker": "QQQ",
        "as_of": dates[-1],
        "source": "test",
        "missing": False,
        "series_by_range": {
            "1M": series,
            "3M": series,
            "6M": series,
            "1Y": series,
            "3Y": series,
            "5Y": series,
            "10Y": series,
            "YTD": series,
        },
    }
    (out / "QQQ.json").write_text(json.dumps(payload), encoding="utf-8")
    summary = {
        "generated_at_bj": "2026-09-22 12:00:00",
        "default": "QQQ",
        "tickers": load_option_watchlist(),
        "as_of": dates[-1],
        "missing": ["USAR"],
    }
    (out / "summary.json").write_text(json.dumps(summary), encoding="utf-8")


def test_signal_side_mapping():
    assert _signal_side("LONG_BIAS") == "long"
    assert _signal_side("SHORT_BIAS") == "short"
    assert _signal_side("WAIT_VOL") == "wait"
    assert _signal_side("FLAT") is None


def test_options_summary_and_series(tmp_path):
    _seed_options_cache(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    summary = client.get("/api/options")
    assert summary.status_code == 200
    assert summary.headers.get("cache-control") == "no-store"
    body = summary.json()
    assert body["default"] == DEFAULT_OPTION_TICKER
    assert "QQQ" in body["tickers"]
    assert "USAR" in body["missing"]

    series = client.get("/api/options/QQQ?range=6M")
    assert series.status_code == 200
    s = series.json()
    assert s["ticker"] == "QQQ"
    assert s["range"] == "6M"
    assert len(s["dates"]) == 10
    assert s["ohlc_available"] is True
    assert len(s["call_oi"]) == 10
    assert len(s["put_oi"]) == 10
    assert len(s["oi_pcr"]) == 10
    assert len(s["vol_pcr"]) == 10
    assert len(s["donchian_upper"]) == 10
    assert "p_option_link_v1" in s["markers"] and "p_option_link_v2" in s["markers"]
    sides1 = {m["side"] for m in s["markers"]["p_option_link_v1"]}
    assert sides1 == {"long", "short", "wait"}
    sides2 = {m["side"] for m in s["markers"]["p_option_link_v2"]}
    assert sides2 == {"long", "short", "wait"}
    assert "signal" not in s["daily"]
    assert "patterns" not in s["daily"]
    assert "score" not in s["daily"]
    assert "reason_cn" not in s["daily"]
    assert "p_option_link_v1" in s["daily"] and "p_option_link_v2" in s["daily"]
    assert s["daily"]["p_option_link_v1"]["signal"][3] == "LONG_BIAS"
    book = s["strategy_windows"]["p_option_link_v1"]["6M"]
    assert [row["signal"] for row in book["trades"]] == ["LONG_BIAS", "FLAT", "SHORT_BIAS", "FLAT"]
    assert len(book["curve"]) == len(s["dates"])
    assert s["daily"]["p_option_link_v2"]["signal"][3] == "LONG_BIAS"
    for key in DAILY_FEATURE_KEYS:
        assert key in s["daily"]
        assert len(s["daily"][key]) == 10
    assert s["option_missing"] == [False, True]


def test_options_series_old_cache_no_option_missing_returns_empty_list(tmp_path):
    """Old cache JSON without option_missing must return [] not 500."""
    out = tmp_path / "cache" / "options"
    out.mkdir(parents=True, exist_ok=True)
    dates = [f"2026-01-{i:02d}" for i in range(2, 6)]
    n = len(dates)
    series = {
        "dates": dates,
        "ohlc": {
            "open": [100.0] * n,
            "high": [101.0] * n,
            "low": [99.0] * n,
            "close": [100.5] * n,
        },
        "ohlc_available": True,
        "volume": [1_000_000] * n,
        "call_oi": [10_000] * n,
        "put_oi": [8_000] * n,
        "oi_pcr": [0.8] * n,
        "vol_pcr": [0.9] * n,
        "donchian_upper": [102.0] * n,
        "donchian_lower": [98.0] * n,
        # no option_missing key
    }
    payload = {
        "ticker": "AAPL",
        "as_of": dates[-1],
        "source": "old",
        "missing": False,
        "series_by_range": {code: series for code in ("1M", "3M", "6M", "1Y", "3Y", "5Y", "10Y", "YTD")},
    }
    (out / "AAPL.json").write_text(json.dumps(payload), encoding="utf-8")
    client = TestClient(create_app(data_dir=tmp_path))
    resp = client.get("/api/options/AAPL?range=6M")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["option_missing"] == []


def test_options_strategy_returns_lists_chips_and_missing_cache(tmp_path):
    from metrics.options_cache import option_chip_tickers

    _seed_options_cache(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    response = client.get(
        "/api/options/strategy-returns?profile=p_option_link_v1&range=6M"
    )
    assert response.status_code == 200
    body = response.json()
    assert body["board"] == "options"
    assert body["strategy"] == "p_option_link_v1"
    chips = option_chip_tickers()
    assert [row["id"] for row in body["rows"]] == chips
    by_id = {row["id"]: row["metrics"] for row in body["rows"]}
    assert "QQQ" in by_id
    series = client.get("/api/options/QQQ?range=6M").json()
    assert by_id["QQQ"] == series["strategy_windows"]["p_option_link_v1"]["6M"]["metrics"]
    (tmp_path / "cache" / "options" / "QQQ.json").unlink()
    again = client.get(
        "/api/options/strategy-returns?profile=p_option_link_v1&range=6M"
    ).json()
    missing = {row["id"]: row["metrics"] for row in again["rows"]}
    assert missing["QQQ"] is None
    assert [row["id"] for row in again["rows"]] == chips
    assert client.get(
        "/api/options/strategy-returns?profile=nope&range=6M"
    ).status_code == 400


def test_options_rejects_retired_channel_profiles(tmp_path):
    _seed_options_cache(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    assert client.get("/api/options/strategy-returns?profile=turtle_mid&range=6M").status_code == 400
    assert client.get("/api/options/strategy-returns?profile=donchian_long&range=6M").status_code == 400
    series = client.get("/api/options/QQQ?range=6M").json()
    assert "turtle_mid" not in series["strategy_windows"]
    assert "donchian_long" not in series["strategy_windows"]
    assert series["donchian_upper"]


def test_options_invalid_range(tmp_path):
    _seed_options_cache(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    assert client.get("/api/options/QQQ?range=99Y").status_code == 400


def test_options_series_legacy_flat_cache_returns_empty_profile_shells(tmp_path):
    """A1 hard cut: legacy list/flat daily does not coerce into profile keys."""
    out = tmp_path / "cache" / "options"
    out.mkdir(parents=True, exist_ok=True)
    dates = [f"2026-01-{i:02d}" for i in range(2, 6)]
    n = len(dates)
    markers = [
        {"date": dates[1], "side": "long", "signal": "LONG_BIAS"},
        {"date": dates[2], "side": "short", "signal": "SHORT_BIAS"},
    ]
    daily = {
        "signal": ["FLAT"] * n,
        "patterns": [""] * n,
        "score": [0.0] * n,
        "reason_cn": [""] * n,
        "VolPCR": [1.0] * n,
    }
    daily["signal"][1] = "LONG_BIAS"
    series = {
        "dates": dates,
        "ohlc": {
            "open": [100.0] * n,
            "high": [101.0] * n,
            "low": [99.0] * n,
            "close": [100.5] * n,
        },
        "ohlc_available": True,
        "volume": [1_000_000] * n,
        "call_oi": [10_000] * n,
        "put_oi": [8_000] * n,
        "oi_pcr": [0.8] * n,
        "vol_pcr": [0.9] * n,
        "donchian_upper": [102.0] * n,
        "donchian_lower": [98.0] * n,
        "markers": markers,
        "daily": daily,
    }
    payload = {
        "ticker": "SPY",
        "as_of": dates[-1],
        "source": "legacy",
        "missing": False,
        "series_by_range": {code: series for code in ("1M", "3M", "6M", "1Y", "3Y", "5Y", "10Y", "YTD")},
    }
    (out / "SPY.json").write_text(json.dumps(payload), encoding="utf-8")
    client = TestClient(create_app(data_dir=tmp_path))
    resp = client.get("/api/options/SPY?range=6M")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["markers"]["p_option_link_v1"] == []
    assert body["markers"]["p_option_link_v2"] == []
    assert body["daily"]["p_option_link_v1"]["signal"] == []
    assert body["daily"]["p_option_link_v2"]["signal"] == []
    assert len(body["dates"]) == n
    assert body["ohlc_available"] is True


def test_list_stored_option_tickers_reads_folders(tmp_path):
    data = tmp_path / "data"
    (data / "TSLA").mkdir(parents=True)
    (data / "spcx").mkdir()
    (data / "inbox").mkdir()
    (data / "parquet").mkdir()
    (data / "oas_daily").mkdir()
    assert list_stored_option_tickers(tmp_path) == ["SPCX", "TSLA"]
    assert "OAS_DAILY" not in list_stored_option_tickers(tmp_path)


def test_options_summary_without_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "api.options_routes.option_chip_tickers",
        lambda: ["QQQ", "SPCX", "TSLA"],
    )
    client = TestClient(create_app(data_dir=tmp_path))
    body = client.get("/api/options").json()
    assert body["default"] == "QQQ"
    assert body["tickers"] == ["QQQ", "SPCX", "TSLA"]
    assert set(body["missing"]) == {"QQQ", "SPCX", "TSLA"}


def test_options_refresh_requires_admin(tmp_path):
    _seed_options_cache(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    anon = client.post("/api/options/refresh/prices", json={})
    assert anon.status_code in (401, 403)
    assert client.post("/api/options/refresh", json={}).status_code in (404, 405)
    assert client.post("/api/options/refresh/history", json={}).status_code in (404, 405)


def test_options_refresh_status_idle(tmp_path):
    client = TestClient(create_app(data_dir=tmp_path))
    body = client.get("/api/options/refresh/prices/status").json()
    assert body["state"] == "idle"
    assert client.get("/api/options/refresh/history/status").status_code == 404


def test_options_refresh_starts(tmp_path, monkeypatch):
    _seed_options_cache(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    monkeypatch.setenv("WEB4_BOARD_ADMIN_EMAIL", "boss@example.com")
    token = client.post(
        "/api/auth/register",
        json={"email": "boss@example.com", "password": "password1"},
    ).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    def fake_rebuild(data_dir, *, ticker=None, force=False):
        from api.options_refresh_service import (
            idle_options_prices_refresh_status,
            write_options_prices_refresh_status,
        )

        write_options_prices_refresh_status(
            data_dir,
            {
                **idle_options_prices_refresh_status(),
                "state": "done",
                "scope": "options_prices",
                "progress": {"done": 5, "total": 5},
            },
        )

    monkeypatch.setattr("api.options_routes.run_options_prices_rebuild", fake_rebuild)
    r = client.post("/api/options/refresh/prices", json={}, headers=headers)
    assert r.status_code == 202
    assert r.json()["state"] == "running"

    assert client.get("/api/options/refresh/prices/last").status_code == 200
    assert client.post("/api/options/refresh/prices/cancel", headers=headers).status_code == 200


def test_options_prices_refresh_accepts_union_ticker_not_just_chip(tmp_path, monkeypatch):
    option_root = tmp_path / "option_repo"
    _seed_option_universe(option_root, chips=["QQQ"], sp500=["SPY", "AAPL"])
    monkeypatch.setenv("WEB4_OPTION_ROOT", str(option_root))
    monkeypatch.setenv("WEB4_BOARD_ADMIN_EMAIL", "boss@example.com")
    client = TestClient(create_app(data_dir=tmp_path / "board"))
    token = client.post(
        "/api/auth/register",
        json={"email": "boss@example.com", "password": "password1"},
    ).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    monkeypatch.setattr(
        "api.options_routes.run_options_prices_rebuild",
        lambda *a, **k: None,
        raising=False,
    )

    assert client.post(
        "/api/options/refresh/prices",
        json={"ticker": "AAPL"},
        headers=headers,
    ).status_code == 202
    assert client.post(
        "/api/options/refresh/prices",
        json={"ticker": "NOPE"},
        headers=headers,
    ).status_code == 400


def test_write_options_cache_partial_keeps_full_summary(tmp_path, monkeypatch):
    option_root = tmp_path / "option_repo"
    _seed_option_universe(option_root, chips=["SPY", "QQQ", "USAR"])
    monkeypatch.setenv("WEB4_OPTION_ROOT", str(option_root))
    # Seed SPY as present so partial QQQ rebuild does not drop it from summary list.
    out = tmp_path / "cache" / "options"
    out.mkdir(parents=True)
    (out / "SPY.json").write_text(
        json.dumps(
            {
                "ticker": "SPY",
                "as_of": "2026-09-20",
                "source": "seed",
                "missing": False,
                "series_by_range": {},
            }
        ),
        encoding="utf-8",
    )
    summary = write_options_cache(
        tmp_path,
        tickers=["QQQ"],
        option_root=option_root,
    )
    assert summary["tickers"] == ["SPY", "QQQ", "USAR"]
    assert "QQQ" in summary["rebuilt"]
    assert "SPY" not in summary["rebuilt"]
    assert (tmp_path / "cache" / "options" / "QQQ.json").exists()


def test_option_chip_tickers_follow_config_order(tmp_path, monkeypatch):
    option_root = tmp_path / "option_repo"
    _seed_option_universe(option_root, chips=["TSLA", "SPY", "GOOGL"])
    # Disk orphans must not appear; config order wins.
    data = option_root / "data"
    (data / "ZZZZ").mkdir(parents=True)
    monkeypatch.setenv("WEB4_OPTION_ROOT", str(option_root))
    assert option_chip_tickers(option_root) == ["TSLA", "SPY", "GOOGL"]


def test_option_chip_tickers_reject_orphan_chip(tmp_path):
    option_root = tmp_path / "option_repo"
    _seed_option_universe(
        option_root,
        chips=["SPY", "ORPHAN"],
        sp500=["SPY"],
    )
    # Keep ORPHAN out of every market universe.
    (option_root / "config" / "universe_custom_stocks.json").write_text(
        json.dumps({"tickers": ["SPY"]}),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="ORPHAN"):
        option_chip_tickers(option_root)


def test_option_price_universe_is_market_union_not_chips(tmp_path):
    option_root = tmp_path / "option_repo"
    _seed_option_universe(
        option_root,
        chips=["QQQ"],
        sp500=["SPY", "AAPL"],
    )

    assert option_chip_tickers(option_root) == ["QQQ"]
    assert option_price_universe_tickers(option_root) == ["SPY", "AAPL", "QQQ"]


def test_price_only_parquet_cache_is_not_missing(tmp_path, monkeypatch):
    """Yahoo-seeded price rows (no Option Volume) still produce a usable cache."""
    import pandas as pd

    from metrics.options_cache import (
        build_ticker_cache,
        default_option_root,
        web4_option_path,
    )

    pkg_root = default_option_root()
    option_root = tmp_path / "option_repo"
    _seed_option_universe(option_root, chips=["GOOGL", "QQQ"])
    data_root = option_root / "data"
    data_root.mkdir(parents=True)
    monkeypatch.setenv("WEB4_OPTION_ROOT", str(option_root))

    prices = pd.DataFrame(
        {
            "Date": pd.to_datetime(["2026-01-05", "2026-01-06", "2026-01-07"]),
            "open": [100.0, 101.0, 102.0],
            "high": [101.0, 102.0, 103.0],
            "low": [99.0, 100.0, 101.0],
            "close": [100.5, 101.5, 102.5],
            "volume": [1_000.0, 1_100.0, 1_200.0],
        }
    )
    # Import store from the real checkout; write parquet into the tmp data root.
    with web4_option_path(pkg_root):
        from storage.option_store import upsert_price_columns  # noqa: PLC0415

        upsert_price_columns("GOOGL", prices, data_root)

    payload = build_ticker_cache("GOOGL", option_root=option_root)
    assert payload["missing"] is False
    all_series = payload["series_by_range"]["ALL"]
    assert len(all_series["dates"]) == 3
    assert all_series["ohlc_available"] is True
    assert all(all_series["option_missing"])
    assert "donchian" not in all_series
    assert "turtle" not in all_series

    summary = write_options_cache(
        tmp_path,
        tickers=["GOOGL"],
        option_root=option_root,
        summary_tickers=["GOOGL", "QQQ"],
    )
    assert "GOOGL" not in (summary.get("missing") or [])

    client = TestClient(create_app(data_dir=tmp_path))
    body = client.get("/api/options").json()
    assert "GOOGL" not in body["missing"]
    series = client.get("/api/options/GOOGL?range=ALL").json()
    assert series["missing"] is False
    assert len(series["dates"]) == 3
