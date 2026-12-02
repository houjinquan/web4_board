import json

import pandas as pd
from fastapi.testclient import TestClient

from api.main import create_app
from api.refresh_service import idle_refresh_status, write_refresh_status
from metrics.build_cache import rebuild_market_cache, rebuild_summary, write_market_cache, write_summary_cache
from storage.parquet_store import upsert_bars


def _seed(tmp_path):
    df = pd.DataFrame(
        {
            "date": pd.date_range("2026-01-01", periods=30, freq="B"),
            "underlying_close": [100 + i * 0.5 for i in range(30)],
            "vol_close": [20 + i * 0.1 for i in range(30)],
            "source": ["test"] * 30,
        }
    )
    upsert_bars("us_spx_vix", df, tmp_path)
    cache = rebuild_market_cache("us_spx_vix", tmp_path)
    write_market_cache(tmp_path, cache)
    write_summary_cache(tmp_path, rebuild_summary(tmp_path))


def _admin_headers(client: TestClient, monkeypatch) -> dict[str, str]:
    monkeypatch.setenv("WEB4_BOARD_ADMIN_EMAIL", "boss@example.com")
    token = client.post(
        "/api/auth/register",
        json={"email": "boss@example.com", "password": "password1"},
    ).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def test_summary_public_without_auth(tmp_path):
    _seed(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.get("/api/summary")
    assert r.status_code == 200


def test_series_all_comes_from_cache(tmp_path, monkeypatch):
    _seed(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))

    def fail_if_called(*_args, **_kwargs):
        raise AssertionError("series request must not rebuild ALL")

    monkeypatch.setattr("metrics.series.build_series_payload", fail_if_called)
    r = client.get("/api/markets/us_spx_vix/series?range=ALL")
    assert r.status_code == 200
    body = r.json()
    assert body["range"] == "ALL"
    assert body["dates"]
    assert body["range_windows"]["ALL"][0] == 0

    path = tmp_path / "cache" / "markets" / "us_spx_vix.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["series_by_range"].pop("ALL")
    path.write_text(json.dumps(payload), encoding="utf-8")
    missing = client.get("/api/markets/us_spx_vix/series?range=ALL")
    assert missing.status_code == 404


def test_series_has_realized_vol(tmp_path):
    _seed(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.get("/api/markets/us_spx_vix/series?range=3M")
    body = r.json()
    assert "realized_vol_pct" in body
    assert "underlying_volume" in body
    assert isinstance(body["underlying_volume"], list)
    assert "atr" in body
    assert "divergence_markers" in body


def test_series_volume_missing_key_is_empty_list(tmp_path):
    _seed(tmp_path)
    path = tmp_path / "cache" / "markets" / "us_spx_vix.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    for block in payload["series_by_range"].values():
        block.pop("underlying_volume", None)
    path.write_text(json.dumps(payload), encoding="utf-8")
    client = TestClient(create_app(data_dir=tmp_path))
    body = client.get("/api/markets/us_spx_vix/series?range=3M").json()
    assert body["underlying_volume"] == []


def test_summary_has_job_group_and_regime(tmp_path):
    _seed(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.get("/api/summary")
    body = r.json()
    assert r.headers.get("cache-control") == "no-store"
    assert "regime" in body
    assert body["regime"]["code"] in {"no_data", "high_panic", "low_vol", "divergent"}
    assert body["markets"][0]["job_group"] in {"us", "asia"}


def test_series_6m_and_ohlc_fields(tmp_path):
    _seed(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.get("/api/markets/us_spx_vix/series?range=6M")
    assert r.status_code == 200
    body = r.json()
    assert "source" in body
    assert "as_of" in body
    assert "underlying_ohlc" in body
    assert "vol_ohlc_available" in body


def test_series_p_v_link_overlay_filter(tmp_path):
    _seed(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    none = client.get("/api/markets/us_spx_vix/series?range=3M").json()
    assert none["p_v_link_markers"] == []
    assert none["strategy_windows"] == {}
    assert none["p_v_link_holds"] == []
    assert none["divergence_markers"] == []
    short = client.get(
        "/api/markets/us_spx_vix/series?range=3M&overlays=p_v_link_os"
    ).json()
    assert "p_v_link_markers" in short
    assert "p_v_link_holds" in short
    assert short["p_v_link_status"]["overlay"] == "p_v_link_os"
    window = short["strategy_windows"]["p_v_link_os"]["3M"]
    assert len(window["curve"]) == len(short["dates"])
    assert "total_return" in window["metrics"]
    assert short["p_v_link_status"]["position"] in {"flat", "long", "short"}
    assert short["p_v_link_status"]["cell"] in {"open", "flat", "stop", "hold", "none"}
    assert isinstance(short["p_v_link_status"]["warmup"], bool)
    assert set(short["strategy_windows"]) == {
        "p_v_link_ls",
        "p_v_link_ol",
        "p_v_link_os",
        "b_v_link",
        "donchian_mid",
        "donchian_long",
        "turtle_mid",
        "turtle_long",
    }
    both = client.get(
        "/api/markets/us_spx_vix/series?range=3M&overlays=p_v_link_ol,p_v_link_ls"
    ).json()
    assert both["p_v_link_status"]["overlay"] == "p_v_link_ol"
    assert set(both["strategy_windows"]) == set(short["strategy_windows"])
    div = client.get(
        "/api/markets/us_spx_vix/series?range=3M&overlays=divergence"
    ).json()
    assert div["strategy_windows"] == {}
    assert div["p_v_link_markers"] == []
    assert short["p_v_link_daily"]["cell"]
    assert len(short["p_v_link_daily"]["cell"]) == len(short["dates"])
    assert "price_state" in short["p_v_link_daily"]
    assert "price_state_days" in short["p_v_link_daily"]
    assert "price_move_5d_atr" in short["p_v_link_daily"]
    assert "price_move_5d_ok" in short["p_v_link_daily"]
    assert "l_pct" in short["p_v_link_daily"]
    none_daily = none.get("p_v_link_daily") or {}
    assert none_daily.get("cell") in (None, [])


def test_series_donchian_mid_windows_and_chart(tmp_path):
    _seed(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    body = client.get(
        "/api/markets/us_spx_vix/series?range=3M&overlays=donchian_mid"
    ).json()
    assert set(body["strategy_windows"]) == {
        "p_v_link_ls",
        "p_v_link_ol",
        "p_v_link_os",
        "b_v_link",
        "donchian_mid",
        "donchian_long",
        "turtle_mid",
        "turtle_long",
    }
    assert body["strategy_chart"]["upper"]
    assert "position" in body["strategy_windows"]["donchian_mid"]["3M"]
    assert "position" in body["strategy_windows"]["turtle_mid"]["3M"]
    returns = client.get("/api/boards/index/strategy-returns?overlay=donchian_mid&range=3M")
    assert returns.status_code == 200
    rejected = client.get("/api/boards/index/strategy-returns?overlay=nope&range=3M")
    assert rejected.status_code == 400


def test_board_strategy_returns_keeps_missing_markets(tmp_path):
    from config import load_markets

    _seed(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    response = client.get(
        "/api/boards/index/strategy-returns?overlay=p_v_link_ol&range=3M"
    )
    assert response.status_code == 200
    body = response.json()
    ids = [item.id for item in load_markets() if item.board == "index"]
    assert [row["id"] for row in body["rows"]] == ids
    by_id = {row["id"]: row["metrics"] for row in body["rows"]}
    assert by_id["us_ndx_vxn"] is None
    series = client.get(
        "/api/markets/us_spx_vix/series?range=3M&overlays=p_v_link_ol"
    ).json()
    assert by_id["us_spx_vix"] == series["strategy_windows"]["p_v_link_ol"]["3M"]["metrics"]
    assert "curve" not in body["rows"][0]
    assert client.get(
        "/api/boards/nope/strategy-returns?overlay=p_v_link_ol&range=3M"
    ).status_code == 400
    assert client.get(
        "/api/boards/index/strategy-returns?overlay=divergence&range=3M"
    ).status_code == 400


def test_detail_has_stats(tmp_path):
    _seed(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.get("/api/markets/us_spx_vix")
    body = r.json()
    assert "1M" in body["stats_by_window"]
    assert "vol_zone" in body["market_regime"]


def test_refresh_market_returns_202(tmp_path, monkeypatch):
    _seed(tmp_path)

    def fake_refresh(market, data_dir, settings=None, mode="intraday"):
        return True

    monkeypatch.setattr("api.refresh_service.refresh_market", fake_refresh)
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.post(
        "/api/refresh",
        json={"scope": "market", "market_id": "us_spx_vix"},
        headers=_admin_headers(client, monkeypatch),
    )
    assert r.status_code == 202
    assert r.json()["state"] == "running"


def test_refresh_invalid_market_400(tmp_path, monkeypatch):
    _seed(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.post(
        "/api/refresh",
        json={"scope": "market", "market_id": "nope"},
        headers=_admin_headers(client, monkeypatch),
    )
    assert r.status_code == 400


def test_refresh_lagging_empty_returns_400(tmp_path, monkeypatch):
    _seed(tmp_path)
    monkeypatch.setattr("api.routes.lagging_market_ids", lambda *a, **k: [])
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.post(
        "/api/refresh",
        json={"scope": "lagging"},
        headers=_admin_headers(client, monkeypatch),
    )
    assert r.status_code == 400
    assert r.json()["detail"] == "no_lagging"


def test_refresh_lagging_returns_202(tmp_path, monkeypatch):
    _seed(tmp_path)
    _stub_board_refresh(monkeypatch)
    monkeypatch.setattr(
        "api.routes.lagging_market_ids",
        lambda markets, data_dir, bj_today=None: ["us_spx_vix"],
    )
    monkeypatch.setattr(
        "api.refresh_service.lagging_market_ids",
        lambda markets, data_dir, bj_today=None: ["us_spx_vix"],
    )
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.post(
        "/api/refresh",
        json={"scope": "lagging"},
        headers=_admin_headers(client, monkeypatch),
    )
    assert r.status_code == 202
    body = r.json()
    assert body["state"] == "running"
    assert body["scope"] == "lagging"
    assert body["item_id"] == "us_spx_vix"
    assert "market:us_spx_vix" not in body["skipped"]


def _stub_board_refresh(monkeypatch):
    monkeypatch.setattr(
        "api.refresh_service.refresh_market",
        lambda *a, **k: True,
    )
    monkeypatch.setattr("api.refresh_service.refresh_margin_overlay", lambda *a, **k: None)
    monkeypatch.setattr("api.refresh_service.refresh_all_macro", lambda *a, **k: None)
    monkeypatch.setattr("api.refresh_service.maybe_auto_sync", lambda *a, **k: None)
    monkeypatch.setattr(
        "api.refresh_service.rebuild_summary",
        lambda *a, **k: {"as_of": "2026-01-01", "markets": []},
    )
    monkeypatch.setattr("api.refresh_service.write_summary_cache", lambda *a, **k: None)
    monkeypatch.setattr("api.refresh_service.audit_all", lambda *a, **k: [])
    monkeypatch.setattr("api.refresh_service.warn_if_unhealthy", lambda *a, **k: [])


def test_refresh_board_requires_board(tmp_path, monkeypatch):
    _seed(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.post(
        "/api/refresh",
        json={"scope": "board"},
        headers=_admin_headers(client, monkeypatch),
    )
    assert r.status_code == 400
    assert r.json()["detail"] == "board required"


def test_refresh_board_rejects_unknown(tmp_path, monkeypatch):
    _seed(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.post(
        "/api/refresh",
        json={"scope": "board", "board": "nope"},
        headers=_admin_headers(client, monkeypatch),
    )
    assert r.status_code == 422
    locs = [tuple(err["loc"]) for err in r.json()["detail"]]
    assert ("body", "board") in locs
    assert ("body", "scope") not in locs


def test_refresh_board_us_equity_total_excludes_rates(tmp_path, monkeypatch):
    from api.refresh_service import read_refresh_status
    from config import load_markets

    _seed(tmp_path)
    macro_calls: list[dict] = []
    _stub_board_refresh(monkeypatch)
    monkeypatch.setattr(
        "api.refresh_service.refresh_all_macro",
        lambda *a, **k: macro_calls.append(k),
    )
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.post(
        "/api/refresh",
        json={"scope": "board", "board": "us_equity"},
        headers=_admin_headers(client, monkeypatch),
    )
    assert r.status_code == 202
    body = r.json()
    n_us = sum(1 for m in load_markets() if m.board == "us_equity")
    first = next(m.id for m in load_markets() if m.board == "us_equity")
    assert body["state"] == "running"
    assert body["scope"] == "board"
    assert body["board"] == "us_equity"
    assert body["market_id"] is None
    assert body["progress"]["total"] == n_us
    assert body["item_id"] == first
    assert macro_calls == []
    status = read_refresh_status(tmp_path)
    assert status["state"] == "done"
    assert status["scope"] == "board"
    assert status["board"] == "us_equity"
    assert status["progress"]["total"] == n_us


def test_refresh_board_index_total_includes_rates(tmp_path, monkeypatch):
    from api.refresh_service import read_refresh_status
    from config import load_markets
    from ingest.macro_orchestrator import MACRO_DAILY_FREQUENCIES, iter_raw_series

    _seed(tmp_path)
    macro_calls: list[dict] = []
    _stub_board_refresh(monkeypatch)
    monkeypatch.setattr(
        "api.refresh_service.refresh_all_macro",
        lambda *a, **k: macro_calls.append(k),
    )
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.post(
        "/api/refresh",
        json={"scope": "board", "board": "index"},
        headers=_admin_headers(client, monkeypatch),
    )
    assert r.status_code == 202
    body = r.json()
    from ingest.ifund import CN_MARKET_IDS

    n_index = sum(1 for m in load_markets() if m.board == "index" and m.id not in CN_MARKET_IDS)
    n_rates = len(iter_raw_series(frequencies=MACRO_DAILY_FREQUENCIES))
    assert body["scope"] == "board"
    assert body["board"] == "index"
    assert body["progress"]["total"] == n_index + n_rates
    assert macro_calls and macro_calls[0].get("frequencies") == MACRO_DAILY_FREQUENCIES
    status = read_refresh_status(tmp_path)
    assert status["state"] == "done"
    assert status["progress"]["total"] == n_index + n_rates


def test_refresh_asia_force_excludes_cn_and_rates(tmp_path, monkeypatch):
    from api.refresh_service import markets_for_asia_refresh, read_refresh_last, read_refresh_status
    from api.refresh_stamps import remember
    from config import load_markets
    from ingest.ifund import CN_MARKET_IDS

    _seed(tmp_path)
    called: list[str] = []
    macro_calls: list[dict] = []
    margin_calls: list[str] = []
    _stub_board_refresh(monkeypatch)
    monkeypatch.setattr(
        "api.refresh_service.refresh_market",
        lambda market, *a, **k: called.append(market.id) or True,
    )
    monkeypatch.setattr(
        "api.refresh_service.refresh_all_macro",
        lambda *a, **k: macro_calls.append(k),
    )
    monkeypatch.setattr(
        "api.refresh_service.refresh_margin_overlay",
        lambda *a, **k: margin_calls.append("margin"),
    )
    monkeypatch.setattr("api.refresh_service.refresh_brk_price", lambda *a, **k: None)
    asia_ids = [m.id for m in markets_for_asia_refresh(load_markets())]
    assert asia_ids
    assert not any(mid in CN_MARKET_IDS for mid in asia_ids)
    remember(tmp_path, markets=asia_ids)

    client = TestClient(create_app(data_dir=tmp_path))
    r = client.post(
        "/api/refresh",
        json={"scope": "asia", "force": False},
        headers=_admin_headers(client, monkeypatch),
    )
    assert r.status_code == 202
    body = r.json()
    assert body["scope"] == "asia"
    assert body["page"] == "asia"
    assert body["progress"]["total"] == len(asia_ids)
    assert body["skipped"] == []
    status = read_refresh_status(tmp_path)
    assert status["state"] == "done"
    assert set(called) == set(asia_ids)
    assert macro_calls == []
    assert margin_calls == []
    last = read_refresh_last(tmp_path)
    assert set(last["succeeded"]) == set(asia_ids)


def test_refresh_status_idle(tmp_path):
    _seed(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.get("/api/refresh/status")
    assert r.status_code == 200
    assert r.json()["state"] == "idle"


def test_refresh_last_empty_then_populated(tmp_path, monkeypatch):
    from api.refresh_service import read_refresh_last, run_refresh_board

    _seed(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    empty = client.get("/api/refresh/last")
    assert empty.status_code == 200
    assert empty.json()["state"] is None
    _stub_board_refresh(monkeypatch)

    def fake_refresh(market, *a, **k):
        return market.id != "us_spx_vix1d"

    monkeypatch.setattr("api.refresh_service.refresh_market", fake_refresh)
    run_refresh_board("term", tmp_path, force=True)
    last = read_refresh_last(tmp_path)
    assert last["state"] == "done_with_errors"
    r = client.get("/api/refresh/last")
    assert r.status_code == 200
    body = r.json()
    assert body["state"] == "done_with_errors"
    assert any(f["id"] == "us_spx_vix1d" for f in body["failed"])
    assert "us_spx_vix9d" in body["succeeded"]


def test_refresh_status_heals_stale_running(tmp_path):
    _seed(tmp_path)
    write_refresh_status(
        tmp_path,
        {
            **idle_refresh_status(),
            "state": "running",
            "started_at_bj": "2026-01-01 00:00:00",
        },
    )
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.get("/api/refresh/status")
    assert r.status_code == 200
    assert r.json()["state"] == "idle"


def test_series_p_v_link_canonical_overlay_and_no_atr_close(tmp_path):
    prefix_n = 252
    underlying_close = (
        [95.0] * prefix_n + [100.0 + i * 5.0 for i in range(16)] + [176.0]
    )
    vol_close = [15.0] * prefix_n + [20.0 + i for i in range(16)] + [36.0]
    df = pd.DataFrame(
        {
            "date": pd.date_range("2025-08-27", periods=len(underlying_close), freq="B"),
            "underlying_close": underlying_close,
            "underlying_high": underlying_close[:-1] + [200.0],
            "underlying_low": underlying_close,
            "vol_close": vol_close,
            "vol_high": vol_close[:-1] + [50.0],
            "vol_low": vol_close,
            "source": ["test"] * len(underlying_close),
        }
    )
    upsert_bars("us_spx_vix", df, tmp_path)
    cache = rebuild_market_cache("us_spx_vix", tmp_path)
    write_market_cache(tmp_path, cache)
    client = TestClient(create_app(data_dir=tmp_path))
    body = client.get("/api/markets/us_spx_vix/series?range=3M").json()
    assert cache.get("p_v_link_ledger") == "tr"
    assert "atr_close" not in body
    assert body["p_v_link_markers"] == []
    ls = client.get(
        "/api/markets/us_spx_vix/series?range=3M&overlays=p_v_link_ls"
    ).json()
    assert ls["p_v_link_status"]["overlay"] == "p_v_link_ls"
    assert ls["p_v_link_status"]["position"] in {"flat", "long", "short"}
    a = client.get(
        "/api/markets/us_spx_vix/series?range=3M&overlays=p_v_link_ls_a"
    ).json()
    assert a.get("p_v_link_status", {}) == {}
    assert a["p_v_link_markers"] == []


def test_series_rejects_cache_without_tr_ledger(tmp_path):
    _seed(tmp_path)
    path = tmp_path / "cache" / "markets" / "us_spx_vix.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload.pop("p_v_link_ledger", None)
    path.write_text(json.dumps(payload), encoding="utf-8")
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.get("/api/markets/us_spx_vix/series?range=3M&overlays=p_v_link_ls")
    assert r.status_code == 409
    detail = str(r.json()["detail"]).lower()
    assert "rebuild" in detail or "p_v_link_ledger" in detail

