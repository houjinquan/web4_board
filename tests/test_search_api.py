"""GET /api/search contracts."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from api.main import create_app
from api.search import search_board


def test_search_board_helper_empty_query():
    assert search_board("", markets=[{"id": "us_spx_vix"}], macro=[], options=[]) == {
        "markets": [],
        "macro": [],
        "options": [],
    }


def test_search_board_helper_matches_market():
    out = search_board(
        "spx",
        markets=[{"id": "us_spx_vix", "display_name": "S&P 500 / VIX", "board": "index"}],
        macro=[],
        options=[{"id": "QQQ", "label": "QQQ"}],
    )
    assert out["markets"][0]["id"] == "us_spx_vix"
    assert out["markets"][0]["href"] == "#/m/us_spx_vix"
    assert out["options"] == []


def test_search_api_empty_and_spx(tmp_path):
    client = TestClient(create_app(data_dir=tmp_path))
    empty = client.get("/api/search?q=").json()
    assert empty == {"markets": [], "macro": [], "options": []}
    r = client.get("/api/search?q=spx")
    assert r.status_code == 200
    data = r.json()
    assert "markets" in data and "macro" in data and "options" in data
    assert any(x["id"] == "us_spx_vix" for x in data["markets"])


def test_search_api_reads_macro_groups(tmp_path):
    macro_dir = tmp_path / "cache" / "macro"
    macro_dir.mkdir(parents=True)
    (macro_dir / "summary.json").write_text(
        json.dumps(
            {
                "generated_at_bj": "2026-10-26 11:13:30",
                "groups": [
                    {
                        "id": "rates",
                        "families": [
                            {
                                "id": "us_yields",
                                "primary_series_id": "us_10y",
                            }
                        ],
                        "indicators": [],
                        "summary_rows": [
                            {
                                "id": "us_10y",
                                "family_id": "us_yields",
                                "series_id": "us_10y",
                                "title": "US 10Y",
                            }
                        ],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    client = TestClient(create_app(data_dir=tmp_path))
    data = client.get("/api/search?q=10y").json()
    assert any(x["id"] == "us_10y" for x in data["macro"])
    assert any(x["href"] == "#/macro/rates/us_yields" for x in data["macro"] if x["id"] == "us_10y")
    fam_hits = client.get("/api/search?q=yields").json()["macro"]
    fam = next(x for x in fam_hits if x["id"] == "us_yields")
    assert fam["href"] == "#/macro/rates/us_yields"
