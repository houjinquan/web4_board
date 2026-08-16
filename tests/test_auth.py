from __future__ import annotations

import pandas as pd
from fastapi.testclient import TestClient

from api.main import create_app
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
    write_market_cache(tmp_path, rebuild_market_cache("us_spx_vix", tmp_path))
    write_summary_cache(tmp_path, rebuild_summary(tmp_path))


def _client(tmp_path) -> TestClient:
    return TestClient(create_app(data_dir=tmp_path))


def test_register_returns_201_and_token(tmp_path):
    client = _client(tmp_path)
    r = client.post(
        "/api/auth/register",
        json={"email": "A@B.com", "password": "password1"},
    )
    assert r.status_code == 201
    body = r.json()
    assert body["token"]
    assert body["user"]["email"] == "a@b.com"
    assert body["user"]["role"] == "user"
    assert body["user"]["email_verified"] is False


def test_register_duplicate_email_409(tmp_path):
    client = _client(tmp_path)
    payload = {"email": "a@b.com", "password": "password1"}
    assert client.post("/api/auth/register", json=payload).status_code == 201
    r = client.post("/api/auth/register", json=payload)
    assert r.status_code == 409
    assert r.json()["detail"] == "邮箱已注册"


def test_register_short_password_422(tmp_path):
    client = _client(tmp_path)
    r = client.post(
        "/api/auth/register",
        json={"email": "a@b.com", "password": "short"},
    )
    assert r.status_code == 422


def test_login_success_and_wrong_password(tmp_path):
    client = _client(tmp_path)
    client.post("/api/auth/register", json={"email": "a@b.com", "password": "password1"})
    ok = client.post("/api/auth/login", json={"email": "a@b.com", "password": "password1"})
    assert ok.status_code == 200
    assert ok.json()["token"]
    bad = client.post("/api/auth/login", json={"email": "a@b.com", "password": "wrongpass"})
    assert bad.status_code == 401
    assert bad.json()["detail"] == "邮箱或密码错误"


def test_me_requires_bearer(tmp_path):
    client = _client(tmp_path)
    assert client.get("/api/auth/me").status_code == 401
    token = client.post(
        "/api/auth/register",
        json={"email": "a@b.com", "password": "password1"},
    ).json()["token"]
    r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["email"] == "a@b.com"


def test_admin_email_gets_admin_role(tmp_path, monkeypatch):
    monkeypatch.setenv("WEB4_BOARD_ADMIN_EMAIL", "boss@example.com")
    client = _client(tmp_path)
    r = client.post(
        "/api/auth/register",
        json={"email": "boss@example.com", "password": "password1"},
    )
    assert r.status_code == 201
    assert r.json()["user"]["role"] == "admin"


def test_forgot_unknown_email_still_200(tmp_path):
    client = _client(tmp_path)
    r = client.post("/api/auth/forgot", json={"email": "nobody@x.com"})
    assert r.status_code == 200
    assert r.json()["ok"] is True
    assert "reset_token" not in r.json()


def test_forgot_expose_token_then_reset_login(tmp_path, monkeypatch):
    monkeypatch.setenv("WEB4_BOARD_EXPOSE_RESET_TOKEN", "1")
    client = _client(tmp_path)
    client.post("/api/auth/register", json={"email": "a@b.com", "password": "password1"})
    forgot = client.post("/api/auth/forgot", json={"email": "a@b.com"})
    assert forgot.status_code == 200
    token = forgot.json()["reset_token"]
    reset = client.post(
        "/api/auth/reset",
        json={"email": "a@b.com", "token": token, "password": "newpass12"},
    )
    assert reset.status_code == 200
    assert reset.json()["ok"] is True
    old = client.post("/api/auth/login", json={"email": "a@b.com", "password": "password1"})
    assert old.status_code == 401
    new = client.post("/api/auth/login", json={"email": "a@b.com", "password": "newpass12"})
    assert new.status_code == 200


def test_reset_invalid_token_400(tmp_path):
    client = _client(tmp_path)
    client.post("/api/auth/register", json={"email": "a@b.com", "password": "password1"})
    r = client.post(
        "/api/auth/reset",
        json={"email": "a@b.com", "token": "nope", "password": "newpass12"},
    )
    assert r.status_code == 400


def test_refresh_anonymous_401_user_403_admin_202(tmp_path, monkeypatch):
    monkeypatch.setenv("WEB4_BOARD_ADMIN_EMAIL", "boss@example.com")
    _seed(tmp_path)
    monkeypatch.setattr(
        "api.refresh_service.refresh_market",
        lambda *args, **kwargs: True,
    )
    client = _client(tmp_path)
    anon = client.post("/api/refresh", json={"scope": "market", "market_id": "us_spx_vix"})
    assert anon.status_code == 401

    user_token = client.post(
        "/api/auth/register",
        json={"email": "user@example.com", "password": "password1"},
    ).json()["token"]
    user = client.post(
        "/api/refresh",
        json={"scope": "market", "market_id": "us_spx_vix"},
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert user.status_code == 403

    admin_token = client.post(
        "/api/auth/register",
        json={"email": "boss@example.com", "password": "password1"},
    ).json()["token"]
    admin = client.post(
        "/api/refresh",
        json={"scope": "market", "market_id": "us_spx_vix"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert admin.status_code == 202


def test_refresh_ingest_disabled_skips_yahoo(tmp_path, monkeypatch):
    monkeypatch.setenv("WEB4_BOARD_ADMIN_EMAIL", "boss@example.com")
    monkeypatch.setenv("WEB4_BOARD_REFRESH_INGEST", "0")
    _seed(tmp_path)
    calls: list[str] = []

    def fake_refresh(*args, **kwargs):
        calls.append("ingest")
        return True

    monkeypatch.setattr("api.refresh_service.refresh_market", fake_refresh)
    client = _client(tmp_path)
    token = client.post(
        "/api/auth/register",
        json={"email": "boss@example.com", "password": "password1"},
    ).json()["token"]
    r = client.post(
        "/api/refresh",
        json={"scope": "market", "market_id": "us_spx_vix"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 202
    client.get("/api/refresh/status")
    assert calls == []
