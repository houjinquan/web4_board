import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from storage.file_lock import RefreshLock
from strategy.tune_params import INDEX_DEFAULT_MARKETS


def _admin_headers(client: TestClient, monkeypatch) -> dict[str, str]:
    monkeypatch.setenv("WEB4_BOARD_ADMIN_EMAIL", "boss@example.com")
    token = client.post(
        "/api/auth/register",
        json={"email": "boss@example.com", "password": "password1"},
    ).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def test_keep_index_turtle_rebuilds_options(tmp_path, monkeypatch):
    from backtest.tune import run_tune_keep
    from config import CONFIG_DIR

    for folder in ("p_v_link", "donchian", "turtle"):
        dest = tmp_path / folder
        dest.mkdir()
        for name in ("index", "us_equity", "asset", "bond"):
            (dest / f"{name}.json").write_bytes((CONFIG_DIR / folder / f"{name}.json").read_bytes())
    calls = []
    monkeypatch.setattr("backtest.tune.rebuild_market_cache", lambda *_a, **_k: {"id": _a[0]})
    monkeypatch.setattr("backtest.tune.rebuild_summary", lambda *_a, **_k: {"markets": []})
    monkeypatch.setattr("backtest.tune.write_market_cache", lambda *_a, **_k: None)
    monkeypatch.setattr("backtest.tune.write_summary_cache", lambda *_a, **_k: None)
    monkeypatch.setattr("backtest.tune.rebuild_options_cache", lambda data_dir: calls.append(str(data_dir)))
    run_tune_keep(
        tmp_path, "index", {"entry_n": 60, "exit_n": 20},
        config_dir=tmp_path, family="turtle", variant="long",
    )
    assert calls == [str(tmp_path)]
    calls.clear()
    run_tune_keep(
        tmp_path, "bond", {"entry_n": 60, "exit_n": 20},
        config_dir=tmp_path, family="turtle", variant="long",
    )
    assert calls == []


def test_catalog_lists_group_markets_and_defaults(tmp_path, monkeypatch):
    client = TestClient(create_app(data_dir=tmp_path))
    headers = _admin_headers(client, monkeypatch)
    response = client.get("/api/tune/catalog?group=index", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["group"] == "index"
    assert body["groups"] == ["index", "us_equity", "asset", "bond"]
    assert "atr_n" in [row["key"] for row in body["parameters"]]
    assert len(body["markets"]) == 23
    assert body["defaults"]["markets"] == list(INDEX_DEFAULT_MARKETS)
    assert body["defaults"]["strategies"] == ["short", "long", "ls", "ls_rev_all"]
    equity = client.get("/api/tune/catalog?group=us_equity", headers=headers)
    equity_body = equity.json()
    assert [market["id"] for market in equity_body["markets"]] == [
        "us_aapl_vxapl", "us_amzn_vxazn", "us_googl_vxgog", "us_gs_vxgs", "us_ibm_vxibm",
        "us_yinn_vhscei", "us_mstr_bitvx",
    ]
    assert equity_body["defaults"]["markets"] == [market["id"] for market in equity_body["markets"]]


def test_preview_rejects_out_of_range_without_parquet(tmp_path, monkeypatch):
    client = TestClient(create_app(data_dir=tmp_path))
    response = client.post(
        "/api/tune/preview",
        headers=_admin_headers(client, monkeypatch),
        json={
            "group": "index",
            "overrides": {"atr_n": 1},
            "markets": ["us_spx_vix"],
            "strategies": ["ls"],
        },
    )
    assert response.status_code == 400


def test_preview_rejects_market_outside_group(tmp_path, monkeypatch):
    client = TestClient(create_app(data_dir=tmp_path))
    response = client.post(
        "/api/tune/preview",
        headers=_admin_headers(client, monkeypatch),
        json={
            "group": "index",
            "overrides": {"atr_n": 30},
            "markets": ["us_aapl_vxapl"],
            "strategies": ["ls"],
        },
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "unknown_market"


def test_tune_status_idle(tmp_path, monkeypatch):
    client = TestClient(create_app(data_dir=tmp_path))
    response = client.get("/api/tune/status", headers=_admin_headers(client, monkeypatch))
    assert response.status_code == 200
    assert response.json()["state"] == "idle"


def test_ingest_off_refuses_preview_and_keep(tmp_path, monkeypatch):
    monkeypatch.setenv("WEB4_BOARD_REFRESH_INGEST", "0")
    client = TestClient(create_app(data_dir=tmp_path))
    headers = _admin_headers(client, monkeypatch)
    preview = client.post(
        "/api/tune/preview",
        headers=headers,
        json={
            "group": "index",
            "overrides": {"atr_n": 30},
            "markets": ["us_spx_vix"],
            "strategies": ["ls"],
        },
    )
    keep = client.post(
        "/api/tune/keep",
        headers=headers,
        json={"group": "us_equity", "overrides": {"atr_n": 30}},
    )
    assert preview.status_code == 403
    assert preview.json()["detail"] == "local_only"
    assert keep.status_code == 403
    assert keep.json()["detail"] == "local_only"


def test_non_admin_forbidden(tmp_path, monkeypatch):
    monkeypatch.setenv("WEB4_BOARD_ADMIN_EMAIL", "boss@example.com")
    client = TestClient(create_app(data_dir=tmp_path))
    token = client.post(
        "/api/auth/register",
        json={"email": "other@example.com", "password": "password1"},
    ).json()["token"]
    response = client.get("/api/tune/catalog", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403


def test_keep_maps_lock_to_409(tmp_path, monkeypatch):
    client = TestClient(create_app(data_dir=tmp_path))
    headers = _admin_headers(client, monkeypatch)
    lock = RefreshLock(tmp_path / ".refresh.lock")
    assert lock.acquire()
    try:
        response = client.post(
            "/api/tune/keep",
            headers=headers,
            json={"group": "us_equity", "overrides": {"atr_n": 30}},
        )
    finally:
        lock.release()
    assert response.status_code == 409


def test_keep_starts_job_when_lock_is_free(tmp_path, monkeypatch):
    client = TestClient(create_app(data_dir=tmp_path))
    headers = _admin_headers(client, monkeypatch)
    called = {}

    def fake(data_dir, group, overrides, config_dir=None, lock_held_by_caller=False, **_extra):
        called["group"] = group
        called["overrides"] = overrides
        called["held"] = lock_held_by_caller

    monkeypatch.setattr("api.tune_routes.run_tune_keep", fake)
    response = client.post(
        "/api/tune/keep",
        headers=headers,
        json={"group": "us_equity", "overrides": {"atr_n": 30}},
    )
    assert response.status_code == 202
    assert called["group"] == "us_equity"
    assert called["overrides"] == {"atr_n": 30}
    assert called["held"] is True
