import pandas as pd
from fastapi.testclient import TestClient

from api.main import create_app
from metrics.build_macro_cache import rebuild_all_macro_cache
from storage.macro_store import upsert_macro_series


def _seed_macro(tmp_path):
    upsert_macro_series("dgs10", pd.DataFrame({
        "date": pd.date_range("2026-01-01", periods=5, freq="B"),
        "value": [4.0, 4.1, 4.2, 4.15, 4.19],
        "source": ["fred"] * 5,
    }), tmp_path)
    rebuild_all_macro_cache(tmp_path)


def _admin_headers(client: TestClient, monkeypatch) -> dict[str, str]:
    monkeypatch.setenv("WEB4_BOARD_ADMIN_EMAIL", "boss@example.com")
    token = client.post(
        "/api/auth/register",
        json={"email": "boss@example.com", "password": "password1"},
    ).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def test_macro_summary_and_detail(tmp_path):
    _seed_macro(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.get("/api/macro/summary")
    assert r.status_code == 200
    body = r.json()
    assert "groups" in body
    d = client.get("/api/macro/indicators/us_10y")
    assert d.status_code == 200
    assert "dates" in d.json()
    assert d.json()["latest"] == 4.19


def test_macro_unknown_404(tmp_path):
    _seed_macro(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    assert client.get("/api/macro/indicators/nope").status_code == 404


def test_macro_refresh_requires_auth(tmp_path):
    _seed_macro(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.post("/api/macro/refresh")
    assert r.status_code in {401, 403}


def test_macro_refresh_admin_202(tmp_path, monkeypatch):
    _seed_macro(tmp_path)

    def fake_run(data_dir):
        return None

    monkeypatch.setattr("api.macro_routes.run_macro_refresh", fake_run)
    monkeypatch.setattr("api.macro_routes.run_macro_rebuild", fake_run)
    monkeypatch.setattr("api.macro_routes.ingest_enabled", lambda: True)
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.post("/api/macro/refresh", headers=_admin_headers(client, monkeypatch))
    assert r.status_code == 202
    assert r.json()["state"] == "running"
