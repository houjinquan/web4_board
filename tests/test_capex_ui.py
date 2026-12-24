import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS_DIR = ROOT / "web" / "js"
I18N = ROOT / "web" / "i18n"
LANGS = ["zh-CN", "zh-TW", "en", "ja", "ko"]


def test_macro_tabs_insert_capex_before_cn():
    state = (JS_DIR / "state.js").read_text(encoding="utf-8")
    assert 'MACRO_TABS = ["rates", "inflation", "labor", "supply", "capex", "cn"]' in state
    assert 'capexSelectedRange: "10Y"' in state


def test_capex_panel_uses_own_range_and_cache_ids():
    macro = (JS_DIR / "macro.js").read_text(encoding="utf-8")
    capex = (JS_DIR / "macroCapex.js").read_text(encoding="utf-8")
    supply = (JS_DIR / "macroSupply.js").read_text(encoding="utf-8")
    assert "capexSelectedRange" in macro
    assert "macroSelectedRange" in macro
    assert "capex_" in capex
    assert "paintCapexCompareChart" in macro
    assert "paintCapexCompanyAnnualChart" in macro
    assert "capexSelectedRange" in capex
    supply_paint = supply.split("export function paintCompanyCashCharts", 1)[1].split("\nexport ", 1)[0]
    assert "macroSelectedRange" in supply_paint
    assert "capexSelectedRange" not in supply_paint


def test_supply_company_ids_include_meta_msft_orcl():
    state = (JS_DIR / "state.js").read_text(encoding="utf-8")
    assert '"META"' in state and '"MSFT"' in state and '"ORCL"' in state


def test_capex_overview_and_mega_family_order():
    state = (JS_DIR / "state.js").read_text(encoding="utf-8")
    overview = (JS_DIR / "overview.js").read_text(encoding="utf-8")
    nav = (JS_DIR / "nav.js").read_text(encoding="utf-8")
    assert 'CAPEX_TICKERS = ["AMZN", "GOOGL", "META", "MSFT", "ORCL", "SPCX"]' in state
    assert 'CAPEX_FAMILIES = ["six", ...CAPEX_TICKERS]' in state
    assert "MACRO_TAB_FAMILIES" in overview
    assert "MACRO_TAB_FAMILIES" in nav


def test_capex_six_card_uses_family_label():
    overview = (JS_DIR / "overview.js").read_text(encoding="utf-8")
    title = overview.split("function familyCardTitle", 1)[1].split("function ", 1)[0]
    assert '"capex"' in title
    assert '"six"' in title
    assert "familyLabel" in title


def test_capex_routing_uses_hash_tab_not_family_tab():
    state = (JS_DIR / "state.js").read_text(encoding="utf-8")
    app = (JS_DIR / "app.js").read_text(encoding="utf-8")
    assert 'META: "supply"' in state
    assert 'MSFT: "supply"' in state
    assert 'ORCL: "supply"' in state
    allowed = app.split("function allowedMacroFamily", 1)[1].split("function ", 1)[0]
    assert 'tab === "capex"' in allowed
    assert "FAMILY_TAB[family] === tab" in allowed
    route = app.split("async function routeTo()", 1)[1]
    assert "FAMILY_TAB[appState.macroFocusId]" in route or "FAMILY_TAB[route.family]" not in allowed


def test_capex_fetch_keys_cache_by_cache_id():
    macro = (JS_DIR / "macro.js").read_text(encoding="utf-8")
    capex = (JS_DIR / "macroCapex.js").read_text(encoding="utf-8")
    load = macro.split("export async function loadAndPaintMacroFamily", 1)[1].split(
        "\nfunction ", 1
    )[0]
    assert "capexCacheId(" in load
    assert "capex_" in capex
    assert "capex_panel" in load
    assert "paintCapexCompareChart" in load
    assert "paintCapexCompanyAnnualChart" in load


def test_capex_painters_use_segment_colors_and_legend_keys():
    capex = (JS_DIR / "macroCapex.js").read_text(encoding="utf-8")
    compare = capex.split("function paintCapexCompareChart", 1)[1].split(
        "\nexport ", 1
    )[0]
    annual = capex.split("function paintCapexCompanyAnnualChart", 1)[1].split(
        "\nexport ", 1
    )[0]
    for chunk in (compare, annual):
        assert "#1d4ed8" in chunk
        assert "#b45309" in chunk
    assert "#0f766e" in compare
    assert "macro.charts.capexActual" in compare
    assert "macro.charts.capexRemainder" in compare
    assert "macro.charts.capexForecast" in compare
    assert "macro.footnotes.orclFyCompare" in compare
    assert "macro.footnotes.spcxQuarterGuide" in annual
    assert "net_share_issuance" not in annual


def test_capex_session_persists_own_range():
    state = (JS_DIR / "state.js").read_text(encoding="utf-8")
    save = state.split("export function saveSessionUi", 1)[1].split("export function ", 1)[0]
    restore = state.split("export function restoreSessionUi", 1)[1].split("export const hub", 1)[0]
    assert "capexSelectedRange: appState.capexSelectedRange" in save
    assert "saved.capexSelectedRange" in restore
    assert "macroSelectedRange: appState.macroSelectedRange" in save


def test_capex_company_ids_use_company_paint_path():
    state = (JS_DIR / "state.js").read_text(encoding="utf-8")
    supply = (JS_DIR / "macroSupply.js").read_text(encoding="utf-8")
    capex = (JS_DIR / "macroCapex.js").read_text(encoding="utf-8")
    assert '"META"' in state and '"MSFT"' in state and '"ORCL"' in state
    assert "COMPANY_FAMILY_IDS" in supply
    company_html = supply.split("export function companyFamilyChartsHtml", 1)[1].split(
        "\nfunction ", 1
    )[0]
    assert "net_share_issuance" in company_html
    assert "fam-chart-capex-annual" in capex
    assert "net_share_issuance" in supply.split("export function paintCompanyCashCharts", 1)[1].split(
        "\nexport ", 1
    )[0]


def _fn_source(src: str, name: str) -> str:
    start = src.index(f"export function {name}")
    rest = src[start:]
    end = rest.index("\n}\n") + 3
    return rest[:end].replace("export ", "", 1)


def test_capex_annual_zoom_honors_range_and_keeps_current_and_forecast_visible():
    capex = (JS_DIR / "macroCapex.js").read_text(encoding="utf-8")
    fn = _fn_source(capex, "capexAnnualZoomWindow")
    script = 'const RANGE_MONTHS = { "1M": 1, "3M": 3, "6M": 6, "1Y": 12, "3Y": 36, "5Y": 60, "10Y": 120, "20Y": 240 };\n'
    script += fn + r"""
function assertEqual(actual, expected, label) {
  const got = JSON.stringify(actual);
  const want = JSON.stringify(expected);
  if (got !== want) throw new Error(label + " got " + got + " expected " + want);
}
const years = [];
for (let y = 2005; y <= 2030; y += 1) years.push(String(y));
const last = years.length - 1;
const i2026 = years.indexOf("2026");
const ten = capexAnnualZoomWindow(years, "10Y", 2026);
const three = capexAnnualZoomWindow(years, "3Y", 2026);
const one = capexAnnualZoomWindow(years, "1Y", 2026);
const all = capexAnnualZoomWindow(years, "ALL", 2026);
assertEqual(ten, { startValue: years.indexOf("2017"), endValue: last }, "10Y");
assertEqual(three, { startValue: years.indexOf("2024"), endValue: last }, "3Y");
assertEqual(one, { startValue: i2026, endValue: last }, "1Y keeps current year");
assertEqual(all, { startValue: 0, endValue: last }, "ALL");
if (ten.startValue === three.startValue) throw new Error("10Y and 3Y paint the same window");
const gappy = ["2009", "2010", "2016", "2018", "2025", "2026"];
assertEqual(capexAnnualZoomWindow(gappy, "10Y", 2026), { startValue: 3, endValue: 5 }, "year-based, not count-based");
assertEqual(capexAnnualZoomWindow(["2024", "2025"], "1Y", 2026), { startValue: 1, endValue: 1 }, "anchor past end");
"""
    result = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr + result.stdout


def test_capex_bar_zoom_has_no_21_year_minimum_and_skips_macro_range():
    capex = (JS_DIR / "macroCapex.js").read_text(encoding="utf-8")
    kit = (JS_DIR / "macroChartKit.js").read_text(encoding="utf-8")
    init = capex.split("function initCapexBarChart", 1)[1].split("\nexport ", 1)[0]
    assert "minValueSpan: 0" in init
    assert "calendarWindowPercent" not in init
    assert "capexAnnualZoomWindow" in init
    assert "macroSelectedRange" not in init
    assert "registerMacroZoomer(" in init
    zoom = kit.split("export function zoomMacroChart", 1)[1].split("\nexport ", 1)[0]
    assert "customZoomers" in zoom


def test_capex_compare_segments_are_distinguishable_per_company():
    capex = (JS_DIR / "macroCapex.js").read_text(encoding="utf-8")
    compare = capex.split("function paintCapexCompareChart", 1)[1].split("\nexport ", 1)[0]
    assert "capexShade(" in compare
    assert "borderWidth" in compare
    assert "macro.footnotes.capexStackOrder" in compare
    assert "p.data.ticker" in compare


def test_capex_footnotes_name_guides_and_gaps():
    capex = (JS_DIR / "macroCapex.js").read_text(encoding="utf-8")
    compare = capex.split("function paintCapexCompareChart", 1)[1].split("\nexport ", 1)[0]
    annual = capex.split("function paintCapexCompanyAnnualChart", 1)[1].split("\nexport ", 1)[0]
    assert "panel.guide_notes" in compare
    assert "panel.missing" in compare
    assert "macro.footnotes.capexMissingActuals" in compare
    assert "macro.footnotes.capexGuideRange" in annual
    assert "macro.footnotes.capexGuidePoint" in annual
    assert "macro.footnotes.capexMidpointExceeded" in annual
    assert "macro.footnotes.capexMissingActuals" in annual
    assert "macro.footnotes.capexNoGuide" in annual


def test_capex_annual_axis_labels_are_localized():
    capex = (JS_DIR / "macroCapex.js").read_text(encoding="utf-8")
    annual = capex.split("function paintCapexCompanyAnnualChart", 1)[1].split("\nexport ", 1)[0]
    assert "capexPeriodLabel(" in annual
    assert "p.period_label ||" not in annual
    label_fn = capex.split("function capexPeriodLabel", 1)[1].split("\nfunction ", 1)[0]
    for key in ("capexCalendarYear", "capexFiscalYear", "capexQuarter"):
        assert f"macro.charts.{key}" in label_fn
    packs = {lang: json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8")) for lang in LANGS}
    for lang, pack in packs.items():
        charts = pack["macro"]["charts"]
        assert "{year}" in charts["capexCalendarYear"], lang
        assert "{year}" in charts["capexFiscalYear"], lang
        assert "{q}" in charts["capexQuarter"], lang
        assert "calendar" not in charts["capexCalendarYear"].lower(), lang
        notes = pack["macro"]["footnotes"]
        for key in ("orclFyCompare", "spcxQuarterGuide"):
            assert "{period}" in notes[key] and "{range}" in notes[key], (lang, key)
        assert "{list}" in notes["capexMissingActuals"], lang
        for key in ("{period}", "{low}", "{high}", "{mid}", "{basis}"):
            assert key in notes["capexGuideRange"], (lang, key)
