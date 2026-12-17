import json
from pathlib import Path

from fastapi.testclient import TestClient

from api.main import create_app

ROOT = Path(__file__).resolve().parents[1]
JS_DIR = ROOT / "web" / "js"
I18N = ROOT / "web" / "i18n"


def _supply_summary() -> dict:
    return {
        "generated_at_bj": "2026-12-16 12:00:00",
        "groups": [
            {
                "id": "supply",
                "families": [
                    {
                        "id": "market",
                        "primary_series_id": "eq_net",
                        "latest": 151.95,
                        "previous": 45.35,
                        "as_of": "2026-06-30",
                    },
                    {
                        "id": "GOOGL",
                        "primary_series_id": "net_share_issuance",
                        "latest": 30.499,
                        "previous": 0.0,
                        "as_of": "2026-06-30",
                    },
                ],
                "indicators": [],
            },
            {
                "id": "capex",
                "families": [
                    {
                        "id": "GOOGL",
                        "primary_series_id": "capex",
                        "latest": 44.0,
                        "previous": 35.0,
                        "as_of": "2026-06-30",
                    },
                ],
                "indicators": [],
            },
        ],
    }


def test_search_googl_returns_macro_and_options(tmp_path):
    macro_dir = tmp_path / "cache" / "macro"
    macro_dir.mkdir(parents=True)
    (macro_dir / "summary.json").write_text(json.dumps(_supply_summary()), encoding="utf-8")
    client = TestClient(create_app(data_dir=tmp_path))
    body = client.get("/api/search", params={"q": "GOOGL"}).json()
    hrefs = [hit["href"] for hit in body.get("macro", []) + body.get("options", [])]
    assert "#/macro/supply/GOOGL" in hrefs
    assert "#/macro/capex/GOOGL" in hrefs
    assert "#/options/GOOGL" in hrefs


def test_search_equity_supply_aliases(tmp_path):
    macro_dir = tmp_path / "cache" / "macro"
    macro_dir.mkdir(parents=True)
    (macro_dir / "summary.json").write_text(json.dumps(_supply_summary()), encoding="utf-8")
    client = TestClient(create_app(data_dir=tmp_path))
    for query, href in (
        ("股权供应", "#/macro/supply"),
        ("Equity supply", "#/macro/supply"),
        ("全市场", "#/macro/supply/market"),
        ("Market", "#/macro/supply/market"),
    ):
        hits = client.get("/api/search", params={"q": query}).json()["macro"]
        assert any(hit["href"] == href or hit["href"].startswith(href) for hit in hits), query


def test_home_js_has_net_issuance_card():
    home = (JS_DIR / "home.js").read_text(encoding="utf-8")
    assert "#/macro/supply/market" in home
    assert "eq_net" in home


def test_i18n_supply_tab_and_market_family():
    zh = json.loads((I18N / "zh-CN.json").read_text(encoding="utf-8"))
    en = json.loads((I18N / "en.json").read_text(encoding="utf-8"))
    assert zh["tabs"]["supply"] == "股权供应"
    assert en["tabs"]["supply"] == "Equity supply"
    assert zh["macro"]["families"]["market"] == "全市场"
    assert en["macro"]["families"]["market"] == "Market"


def test_options_js_has_no_company_cash_panel():
    text = (JS_DIR / "options.js").read_text(encoding="utf-8")
    assert "net_share_issuance" not in text
    assert "paintCompanyCashCharts" not in text
