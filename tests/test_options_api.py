"""Options tab cache + API contracts."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from api.main import create_app
from metrics.options_cache import (
    DAILY_FEATURE_KEYS,
    DEFAULT_OPTION_TICKER,
    OPTION_TICKERS,
    _signal_side,
    write_options_cache,
)


def _seed_options_cache(tmp_path) -> None:
    out = tmp_path / "cache" / "options"
    out.mkdir(parents=True, exist_ok=True)
    dates = [f"2026-01-{i:02d}" for i in range(2, 12)]
    n = len(dates)
    daily = {key: [None] * n for key in DAILY_FEATURE_KEYS}
    daily["signal"] = ["FLAT"] * n
    daily["signal"][3] = "LONG_BIAS"
    daily["signal"][5] = "SHORT_BIAS"
    daily["signal"][7] = "WAIT_VOL"
    daily["patterns"] = [""] * n
    daily["patterns"][3] = "panic:true"
    daily["patterns"][5] = "distribution:jump"
    daily["patterns"][7] = "compression:straddle_build"
    daily["score"] = [0.0] * n
    daily["score"][3] = 88.0
    daily["score"][5] = 60.0
    daily["score"][7] = 40.0
    daily["reason_cn"] = [""] * n
    daily["VolPCR"] = [1.0 + i * 0.01 for i in range(n)]
    markers = [
        {"date": dates[3], "side": "long", "signal": "LONG_BIAS"},
        {"date": dates[5], "side": "short", "signal": "SHORT_BIAS"},
        {"date": dates[7], "side": "wait", "signal": "WAIT_VOL"},
    ]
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
        "tickers": list(OPTION_TICKERS),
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
    sides = {m["side"] for m in s["markers"]}
    assert sides == {"long", "short", "wait"}
    for key in DAILY_FEATURE_KEYS:
        assert key in s["daily"]
        assert len(s["daily"][key]) == 10


def test_options_invalid_range(tmp_path):
    _seed_options_cache(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    assert client.get("/api/options/QQQ?range=99Y").status_code == 400


def test_options_summary_without_cache(tmp_path):
    client = TestClient(create_app(data_dir=tmp_path))
    body = client.get("/api/options").json()
    assert body["default"] == "QQQ"
    assert set(body["tickers"]) == set(OPTION_TICKERS)
    assert set(body["missing"]) == set(OPTION_TICKERS)


def test_options_refresh_requires_admin(tmp_path):
    _seed_options_cache(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    anon = client.post("/api/options/refresh", json={})
    assert anon.status_code in (401, 403)


def test_options_refresh_status_idle(tmp_path):
    client = TestClient(create_app(data_dir=tmp_path))
    body = client.get("/api/options/refresh/status").json()
    assert body["state"] == "idle"


def test_options_refresh_starts(tmp_path, monkeypatch):
    _seed_options_cache(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    monkeypatch.setenv("WEB4_BOARD_ADMIN_EMAIL", "boss@example.com")
    token = client.post(
        "/api/auth/register",
        json={"email": "boss@example.com", "password": "password1"},
    ).json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    def fake_rebuild(data_dir, *, ticker=None):
        from api.options_refresh_service import idle_options_refresh_status, write_options_refresh_status

        write_options_refresh_status(
            data_dir,
            {
                **idle_options_refresh_status(),
                "state": "done",
                "scope": "options",
                "progress": {"done": 5, "total": 5},
            },
        )

    monkeypatch.setattr("api.options_routes.run_options_rebuild", fake_rebuild)
    r = client.post("/api/options/refresh", json={}, headers=headers)
    assert r.status_code == 202
    assert r.json()["state"] == "running"


def test_write_options_cache_partial_keeps_full_summary(tmp_path, monkeypatch):
    monkeypatch.setenv("WEB4_OPTION_ROOT", str(tmp_path / "no_option_repo"))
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
        option_root=tmp_path / "no_option_repo",
    )
    assert summary["tickers"] == list(OPTION_TICKERS)
    assert "QQQ" in summary["rebuilt"]
    assert "SPY" not in summary["rebuilt"]
    assert (tmp_path / "cache" / "options" / "QQQ.json").exists()
