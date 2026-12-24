import json
from pathlib import Path

from fastapi.testclient import TestClient

from api.main import create_app

ROOT = Path(__file__).resolve().parents[1]
JS_DIR = ROOT / "web" / "js"


def _summary() -> dict:
    return {
        "generated_at_bj": "2026-12-16 12:00:00",
        "groups": [
            {
                "id": "labor",
                "families": [{
                    "id": "labor",
                    "title": "就业",
                    "primary_series_id": "nfp_change",
                    "latest": 165,
                    "previous": 60,
                    "as_of": "2026-10-01",
                }],
                "indicators": [],
            },
            {
                "id": "growth",
                "families": [{
                    "id": "growth",
                    "title": "增长",
                    "primary_series_id": "gdp_yoy",
                    "latest": 2.8,
                    "previous": 2.5,
                    "as_of": "2026-10-01",
                }],
                "indicators": [],
            },
            {
                "id": "inflation",
                "families": [{
                    "id": "cpi",
                    "title": "CPI",
                    "primary_series_id": "cpi_yoy",
                    "latest": 3.91,
                    "previous": 4.00,
                    "as_of": "2026-10-01",
                }],
                "indicators": [],
            },
        ],
    }


def test_home_macro_cards_open_family_panels():
    home = (JS_DIR / "home.js").read_text(encoding="utf-8")
    assert "#/macro/rates/us_10y2y" in home
    assert "#/macro/inflation/cpi" in home
    assert "#/macro/labor/labor" in home
    assert "#/macro/supply/market" in home
    assert "#/macro/cn/margin" in home
    assert "#/macro/cn/ipo" in home
    assert "#/macro/cn/holder" in home
    assert 'href: "#/macro"' in home or 'href="#/macro"' in home


def test_search_tab_name_and_family_id_split(tmp_path):
    macro_dir = tmp_path / "cache" / "macro"
    macro_dir.mkdir(parents=True)
    (macro_dir / "summary.json").write_text(json.dumps(_summary()), encoding="utf-8")
    client = TestClient(create_app(data_dir=tmp_path))

    labor_tab = client.get("/api/search", params={"q": "就业"}).json()["macro"]
    assert labor_tab
    assert all(hit["href"] == "#/macro/labor" for hit in labor_tab)

    labor_id = client.get("/api/search", params={"q": "labor"}).json()["macro"]
    assert any(hit["href"] == "#/macro/labor/labor" for hit in labor_id)

    china_tab = client.get("/api/search", params={"q": "中国宏观"}).json()["macro"]
    assert any(hit["href"] == "#/macro/cn" for hit in china_tab)

    margin = client.get("/api/search", params={"q": "融资融券"}).json()["macro"]
    assert any(hit["href"] == "#/macro/cn/margin" for hit in margin)

    cpi = client.get("/api/search", params={"q": "cpi"}).json()["macro"]
    assert any(hit["href"] == "#/macro/inflation/cpi" for hit in cpi)


def test_combined_tab_and_family_id_search_split(tmp_path):
    macro_dir = tmp_path / "cache" / "macro"
    macro_dir.mkdir(parents=True)
    (macro_dir / "summary.json").write_text(json.dumps(_summary()), encoding="utf-8")
    client = TestClient(create_app(data_dir=tmp_path))

    assert all(
        hit["href"] == "#/macro/labor"
        for hit in client.get("/api/search", params={"q": "就业"}).json()["macro"]
    )
    assert all(
        hit["href"] == "#/macro/labor"
        for hit in client.get("/api/search", params={"q": "增长"}).json()["macro"]
    )
    assert all(
        hit["href"] == "#/macro/labor"
        for hit in client.get("/api/search", params={"q": "Labor & growth"}).json()["macro"]
    )
    assert any(
        hit["href"] == "#/macro/labor/labor"
        for hit in client.get("/api/search", params={"q": "Labor"}).json()["macro"]
    )
    assert any(
        hit["href"] == "#/macro/labor/growth"
        for hit in client.get("/api/search", params={"q": "growth"}).json()["macro"]
    )
    assert any(
        hit["href"] == "#/macro/labor/growth"
        for hit in client.get("/api/search", params={"q": "Growth"}).json()["macro"]
    )
    assert any(
        hit["href"] == "#/macro/labor/labor"
        for hit in client.get("/api/search", params={"q": "nfp_change"}).json()["macro"]
    )
    assert any(
        hit["href"] == "#/macro/labor/growth"
        for hit in client.get("/api/search", params={"q": "gdp_yoy"}).json()["macro"]
    )


def test_mega_china_hover_lists_three_families():
    nav = (JS_DIR / "nav.js").read_text(encoding="utf-8")
    assert "#/macro/cn/margin" in nav
    assert "#/macro/cn/ipo" in nav
    assert "#/macro/cn/holder" in nav
    assert "CN_FAMILIES" in nav


def test_mega_labor_combined_tab_hover_lists_both_panels():
    nav = (JS_DIR / "nav.js").read_text(encoding="utf-8")
    state = (JS_DIR / "state.js").read_text(encoding="utf-8")
    mega_fn = nav.split("function megaMacroLinksHtml()")[1].split("function dataCenterMegaHtml")[0]
    assert 'labor: ["labor", "growth"]' in state
    assert "MACRO_TAB_FAMILIES" in nav
    assert "#/macro/labor/labor" in nav
    assert "#/macro/labor/growth" in nav
    assert 'data-mega-macro="${tab}"' in mega_fn
    assert "tabs.growth" not in mega_fn
    assert 'MACRO_TABS = ["rates", "inflation", "labor", "supply", "capex", "cn"]' in state
