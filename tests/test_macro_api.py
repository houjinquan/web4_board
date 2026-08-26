import pandas as pd
from fastapi.testclient import TestClient

from api.main import create_app
from metrics.build_macro_cache import rebuild_all_macro_cache
from storage.macro_store import upsert_macro_series


def _seed_macro(tmp_path):
    dates = pd.date_range("2026-01-01", periods=5, freq="B")
    upsert_macro_series(
        "dgs10",
        pd.DataFrame(
            {
                "date": dates,
                "value": [4.0, 4.1, 4.2, 4.15, 4.19],
                "source": ["fred"] * 5,
            }
        ),
        tmp_path,
    )
    upsert_macro_series(
        "dfii10",
        pd.DataFrame(
            {
                "date": dates,
                "value": [1.5] * 5,
                "source": ["fred"] * 5,
            }
        ),
        tmp_path,
    )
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
    rates = next(g for g in body["groups"] if g["id"] == "rates")
    assert rates["families"]
    d = client.get("/api/macro/indicators/us_10y")
    assert d.status_code == 200
    assert "dates" in d.json()
    assert d.json()["latest"] == 4.19


def test_macro_family_endpoint(tmp_path):
    _seed_macro(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.get("/api/macro/summary")
    assert r.status_code == 200
    rates = next(g for g in r.json()["groups"] if g["id"] == "rates")
    assert rates["families"]
    fam = client.get("/api/macro/families/us_yields")
    assert fam.status_code == 200
    body = fam.json()
    assert body["id"] == "us_yields"
    assert body["combo_chart"] is True
    assert [c["series_id"] for c in body["charts"]] == [
        "us_breakeven_10y",
        "us_10y",
        "us_tips_10y",
    ]
    assert "dates" in body["charts"][0]
    assert abs(body["charts"][0]["latest"] - (4.19 - 1.5)) < 1e-9
    rates = next(g for g in client.get("/api/macro/summary").json()["groups"] if g["id"] == "rates")
    assert len(rates["summary_rows"]) == 7
    assert rates["summary_rows"][0]["series_id"] == "us_3m"
    assert rates["summary_rows"][0]["family_id"] == "us_10y3m"
    assert rates["summary_rows"][-1]["series_id"] == "us_breakeven_10y"
    assert client.get("/api/macro/families/nope").status_code == 404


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
