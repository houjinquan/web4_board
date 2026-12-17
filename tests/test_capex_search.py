import json

from fastapi.testclient import TestClient

from api.main import create_app


def _family_payload(*, family_id: str, tab: str, cache_id: str, primary: str) -> dict:
    return {
        "id": family_id,
        "cache_id": cache_id,
        "tab": tab,
        "primary_series_id": primary,
        "unit": "billions",
        "combo_chart": False,
        "charts": [],
    }


def test_search_meta_returns_supply_and_capex_not_options(tmp_path):
    macro_dir = tmp_path / "cache" / "macro"
    macro_dir.mkdir(parents=True)
    (macro_dir / "summary.json").write_text(
        json.dumps(
            {
                "generated_at_bj": "2026-12-16 12:00:00",
                "groups": [
                    {
                        "id": "supply",
                        "families": [
                            {
                                "id": "META",
                                "primary_series_id": "net_share_issuance",
                                "latest": 1.0,
                                "previous": 0.0,
                                "as_of": "2026-06-30",
                            }
                        ],
                        "indicators": [],
                    },
                    {
                        "id": "capex",
                        "families": [
                            {
                                "id": "META",
                                "primary_series_id": "capex",
                                "latest": 2.0,
                                "previous": 1.0,
                                "as_of": "2026-06-30",
                            }
                        ],
                        "indicators": [],
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    client = TestClient(create_app(data_dir=tmp_path))
    body = client.get("/api/search", params={"q": "META"}).json()
    hrefs = [hit["href"] for hit in body.get("macro", []) + body.get("options", [])]
    assert "#/macro/supply/META" in hrefs
    assert "#/macro/capex/META" in hrefs
    assert "#/options/META" not in hrefs


def test_search_capex_aliases(tmp_path):
    macro_dir = tmp_path / "cache" / "macro"
    macro_dir.mkdir(parents=True)
    (macro_dir / "summary.json").write_text(
        json.dumps({"generated_at_bj": "2026-12-16 12:00:00", "groups": []}),
        encoding="utf-8",
    )
    client = TestClient(create_app(data_dir=tmp_path))
    for query in (
        "资本开支",
        "Capex",
        "Capital expenditure",
        "資本開支",
        "設備投資",
        "자본지출",
    ):
        hits = client.get("/api/search", params={"q": query}).json()["macro"]
        assert any(hit["href"] == "#/macro/capex" for hit in hits), query


def test_family_api_keeps_supply_googl_separate_from_capex(tmp_path):
    families_dir = tmp_path / "cache" / "macro" / "families"
    families_dir.mkdir(parents=True)
    (families_dir / "GOOGL.json").write_text(
        json.dumps(
            _family_payload(
                family_id="GOOGL",
                tab="supply",
                cache_id="GOOGL",
                primary="net_share_issuance",
            )
        ),
        encoding="utf-8",
    )
    (families_dir / "capex_GOOGL.json").write_text(
        json.dumps(
            _family_payload(
                family_id="GOOGL",
                tab="capex",
                cache_id="capex_GOOGL",
                primary="capex",
            )
        ),
        encoding="utf-8",
    )
    client = TestClient(create_app(data_dir=tmp_path))
    supply = client.get("/api/macro/families/GOOGL").json()
    capex = client.get("/api/macro/families/capex_GOOGL").json()
    assert supply["tab"] == "supply"
    assert capex["tab"] == "capex"
