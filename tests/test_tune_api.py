import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from backtest.tune import TuneLockError


def _admin_headers(client: TestClient, monkeypatch) -> dict[str, str]:
    monkeypatch.setenv("WEB4_BOARD_ADMIN_EMAIL", "boss@example.com")
    token = client.post(
        "/api/auth/register",
        json={"email": "boss@example.com", "password": "password1"},
    ).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def test_catalog_lists_atr_and_markets(tmp_path, monkeypatch):
    client = TestClient(create_app(data_dir=tmp_path))
    response = client.get("/api/tune/catalog", headers=_admin_headers(client, monkeypatch))
    assert response.status_code == 200
    body = response.json()
    assert "atr_n" in [row["key"] for row in body["parameters"]]
    assert len(body["markets"]) == 7
    assert [m["id"] for m in body["markets"]] == [
        "us_spx_vix", "us_ndx_vxn", "jp_n225_jniv", "hk_hsi_vhsi",
        "hk_hscei_vhscei", "cn_50etf_qvix", "cn_300etf_qvix",
    ]
    assert body["strategies"] == ["short", "long", "ls", "ls_rev_all"]


def test_preview_rejects_out_of_range_without_parquet(tmp_path, monkeypatch):
    client = TestClient(create_app(data_dir=tmp_path))
    response = client.post(
        "/api/tune/preview",
        headers=_admin_headers(client, monkeypatch),
        json={
            "parameter": "atr_n",
            "value": 1,
            "markets": ["us_spx_vix"],
            "strategies": ["ls"],
        },
    )
    assert response.status_code == 400


def test_preview_rejects_market_outside_tune_whitelist(tmp_path, monkeypatch):
    client = TestClient(create_app(data_dir=tmp_path))
    response = client.post(
        "/api/tune/preview",
        headers=_admin_headers(client, monkeypatch),
        json={
            "parameter": "atr_n",
            "value": 30,
            "markets": ["us_aapl_vxapl"],
            "strategies": ["ls"],
        },
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "unknown_market"


def test_ingest_off_refuses_preview_and_keep(tmp_path, monkeypatch):
    monkeypatch.setenv("WEB4_BOARD_REFRESH_INGEST", "0")
    client = TestClient(create_app(data_dir=tmp_path))
    headers = _admin_headers(client, monkeypatch)
    preview = client.post(
        "/api/tune/preview",
        headers=headers,
        json={"parameter": "atr_n", "value": 30, "markets": ["us_spx_vix"], "strategies": ["ls"]},
    )
    keep = client.post(
        "/api/tune/keep",
        headers=headers,
        json={"parameter": "atr_n", "value": 30},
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

    def locked(*_args, **_kwargs):
        raise TuneLockError("held")

    monkeypatch.setattr("api.tune_routes.keep_tune_value", locked)
    response = client.post(
        "/api/tune/keep",
        headers=headers,
        json={"parameter": "atr_n", "value": 30},
    )
    assert response.status_code == 409
