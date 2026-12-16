from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS_DIR = ROOT / "web" / "js"


def test_company_family_renderer_mentions_two_charts():
    macro = (JS_DIR / "macro.js").read_text(encoding="utf-8")
    assert "net_share_issuance" in macro
    assert "cash-flow-gap" in macro or "gap" in macro


def test_market_family_paints_bar_charts():
    macro = (JS_DIR / "macro.js").read_text(encoding="utf-8")
    assert "paintBarChart" in macro or 'type: "bar"' in macro
    assert "eq_net" in macro


def test_company_family_grouped_cash_and_issuance_bars():
    macro = (JS_DIR / "macro.js").read_text(encoding="utf-8")
    assert "paintCompanyCashCharts" in macro or "companyFamilyChartsHtml" in macro
    assert "ocf" in macro
    assert "capex" in macro
    assert "net_share_issuance" in macro


def test_signed_supply_bars_use_up_down_colors():
    macro = (JS_DIR / "macro.js").read_text(encoding="utf-8")
    assert "theme.up" in macro or "theme.down" in macro


def test_options_js_still_has_no_company_cash_charts():
    text = (JS_DIR / "options.js").read_text(encoding="utf-8")
    assert "net_share_issuance" not in text
    assert "paintCompanyCashCharts" not in text


def test_supply_overview_rows_use_family_ids():
    macro = (JS_DIR / "macro.js").read_text(encoding="utf-8")
    assert "summaryRows ? (r.series_id || r.id) : (r.family_id || r.id)" in macro
    assert "return oid === row.id" in macro
