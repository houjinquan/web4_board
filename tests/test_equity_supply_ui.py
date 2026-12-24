import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS_DIR = ROOT / "web" / "js"
I18N = ROOT / "web" / "i18n"
LANGS = ["zh-CN", "zh-TW", "en", "ja", "ko"]


def test_supply_company_ids_include_meta_msft_orcl():
    state = (JS_DIR / "state.js").read_text(encoding="utf-8")
    assert '"META"' in state and '"MSFT"' in state and '"ORCL"' in state


def test_company_family_renderer_mentions_two_charts():
    supply = (JS_DIR / "macroSupply.js").read_text(encoding="utf-8")
    assert "net_share_issuance" in supply
    assert "cash-flow-gap" in supply or "gap" in supply


def test_market_family_paints_bar_charts():
    supply = (JS_DIR / "macroSupply.js").read_text(encoding="utf-8")
    assert "paintBarChart" in supply or 'type: "bar"' in supply
    assert "eq_net" in supply


def test_market_family_combo_chart_contract():
    macro = (JS_DIR / "macro.js").read_text(encoding="utf-8")
    supply = (JS_DIR / "macroSupply.js").read_text(encoding="utf-8")
    kit = (JS_DIR / "macroChartKit.js").read_text(encoding="utf-8")
    zh_cn = (JS_DIR.parent / "i18n" / "zh-CN.json").read_text(encoding="utf-8")
    assert "yoyFromSeries" in kit
    assert "股权发行与注销" in zh_cn
    assert "股份回购与并购注销" in zh_cn
    assert "eq_gross" in supply and "eq_retire_gross" in supply and "eq_net" in supply
    assert "eq_buyback" in supply and "eq_ma" in supply
    assert "eq_ipo" in supply and "eq_seo" in supply
    yoy = kit.split("function yoyFromSeries", 1)[1].split("\nexport ", 1)[0]
    assert "<= 0" in yoy
    assert "null" in yoy
    for color in ("#1d4ed8", "#b45309", "#0f766e", "#15803d", "#b91c1c"):
        assert color in kit
    assert "yoyFromSeries(" in supply
    assert ", 4)" in supply
    assert ", 12)" in supply
    html = supply.split("export function marketFamilyChartsHtml", 1)[1].split("export function ", 1)[0]
    assert html.find("issuance") < html.find("buyback") < html.find("ipo") < html.find("seo")
    assert "footnoteHtml" in supply
    assert 'familyId === "market"' in macro or "paintMarketFamilyCharts" in macro


def test_company_family_grouped_cash_and_issuance_bars():
    supply = (JS_DIR / "macroSupply.js").read_text(encoding="utf-8")
    kit = (JS_DIR / "macroChartKit.js").read_text(encoding="utf-8")
    assert "paintCompanyCashCharts" in supply and "companyFamilyChartsHtml" in supply
    assert "ocf" in kit and "capex" in kit
    assert "net_share_issuance" in supply


def test_company_cash_combo_chart_contract():
    supply = (JS_DIR / "macroSupply.js").read_text(encoding="utf-8")
    kit = (JS_DIR / "macroChartKit.js").read_text(encoding="utf-8")
    zh_cn = (JS_DIR.parent / "i18n" / "zh-CN.json").read_text(encoding="utf-8")
    cash_combo = kit.split("export function paintCompanyCashFlowCombo", 1)[1]
    paint = supply.split("export function paintCompanyCashCharts", 1)[1].split("\nexport ", 1)[0]
    assert 'type: "line"' in cash_combo
    assert "ocf" in cash_combo and "capex" in cash_combo and "gap" in cash_combo
    assert "signedBarData" in cash_combo or "theme.up" in cash_combo
    assert "paintCompanyCashFlowCombo(" in paint
    assert "yoyFromSeries(" in paint
    assert ", 4)" in paint
    assert "issuance_method" in paint
    assert "macro.issuanceMethod" in supply
    assert '"sec"' in supply and '"yahoo"' in supply
    assert "lineTertiary" in paint or "#0f766e" in paint
    assert "股票供应" not in zh_cn
    assert "自有现金流" not in zh_cn
    for color in ("#1d4ed8", "#b45309", "#0f766e", "#15803d", "#b91c1c"):
        assert color in kit


def test_signed_supply_bars_use_up_down_colors():
    kit = (JS_DIR / "macroChartKit.js").read_text(encoding="utf-8")
    assert "theme.up" in kit or "theme.down" in kit


def test_options_js_still_has_no_company_cash_charts():
    text = (JS_DIR / "options.js").read_text(encoding="utf-8")
    assert "net_share_issuance" not in text
    assert "paintCompanyCashCharts" not in text


def test_dead_overview_summary_lookup_removed():
    macro = (JS_DIR / "macro.js").read_text(encoding="utf-8")
    assert "macroOverviewSummaryRowLookup" not in macro


def test_bar_combo_left_axis_includes_zero_without_raw_extent():
    kit = (JS_DIR / "macroChartKit.js").read_text(encoding="utf-8")
    paint = kit.split("export function paintMarketComboChart", 1)[1].split(
        "export function paintCompanyCashFlowCombo", 1
    )[0]
    left = paint.split("const leftAxis = {", 1)[1].split("};", 1)[0]
    assert "scale: false" in left
    assert "scale: true" not in left
    assert "ext.min" not in paint
    assert "ext.max" not in paint
    assert "includeZeroLeft" not in paint
    assert "Math.min(0" not in paint
    right = paint.split("yAxis.push({", 1)[1].split("});", 1)[0]
    assert "scale: true" in right


def test_yoy_from_series_requires_year_ago_date_gap():
    kit = (JS_DIR / "macroChartKit.js").read_text(encoding="utf-8")
    start = kit.index("export function yoyFromSeries")
    end = kit.index("export function calendarWindowPercent")
    fn = kit[start:end].replace("export ", "", 1)
    script = fn + r"""
function assertEqual(actual, expected, label) {
  const got = JSON.stringify(actual);
  const want = JSON.stringify(expected);
  if (got !== want) throw new Error(label + " got " + got + " expected " + want);
}
const orphan = yoyFromSeries(
  ["2007-09-29", "2008-09-27", "2008-12-27", "2009-03-28", "2009-06-27"],
  [10, 11, 12, 13, 20],
  4,
);
assertEqual(orphan.values[4], null, "orphan annual year-ago");
const quarterly = yoyFromSeries(
  ["2022-03-31", "2022-06-30", "2022-09-30", "2022-12-31", "2023-03-31"],
  [10, 11, 12, 13, 20],
  4,
);
assertEqual(quarterly.values[4], 100, "aligned quarterly");
const months = [];
const monthVals = [];
for (let i = 0; i < 13; i += 1) {
  const month = (i % 12) + 1;
  const year = 2022 + Math.floor(i / 12);
  months.push(`${year}-${String(month).padStart(2, "0")}-01`);
  monthVals.push(i === 12 ? 20 : 10);
}
const monthly = yoyFromSeries(months, monthVals, 12);
assertEqual(monthly.values[12], 100, "aligned monthly");
const negativeAgo = yoyFromSeries(
  ["2022-03-31", "2022-06-30", "2022-09-30", "2022-12-31", "2023-03-31"],
  [-5, 1, 1, 1, 10],
  4,
);
assertEqual(negativeAgo.values[4], null, "year-ago <= 0");
const huge = yoyFromSeries(
  ["2022-03-31", "2022-06-30", "2022-09-30", "2022-12-31", "2023-03-31"],
  [1, 1, 1, 1, 50],
  4,
);
assertEqual(huge.values[4], 4900, "do not clip YoY");
"""
    result = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr + result.stdout


def test_combo_i18n_yoy_template_issuance_method_and_korean_titles():
    packs = {
        lang: json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
        for lang in LANGS
    }
    assert packs["zh-CN"]["macro"]["charts"]["yoyOf"] == "{name}同比"
    assert packs["zh-TW"]["macro"]["charts"]["yoyOf"] == "{name}同比"
    assert packs["en"]["macro"]["charts"]["yoyOf"] == "{name} YoY"
    assert packs["ja"]["macro"]["charts"]["yoyOf"] == "{name}前年比"
    assert packs["ko"]["macro"]["charts"]["yoyOf"] == "{name}전년비"
    kit = (JS_DIR / "macroChartKit.js").read_text(encoding="utf-8")
    name_fn = kit.split("export function yoySeriesName", 1)[1].split("export function ", 1)[0]
    assert "macro.charts.yoyOf" in name_fn
    assert re.search(r"\$\{indicatorLabel\([^)]+\)\} \$\{t\(", name_fn) is None
    for lang, pack in packs.items():
        for key, value in pack["macro"]["issuanceMethod"].items():
            assert "`" not in value, (lang, key, value)
    ko_charts = packs["ko"]["macro"]["charts"]
    assert "소각" in ko_charts["issuanceCombo"]
    assert "소각" in ko_charts["buybackMaCombo"]
    assert "말소" not in ko_charts["issuanceCombo"]
    assert "말소" not in ko_charts["buybackMaCombo"]
    assert ko_charts["eq_retire_gross"] == "주식 총소각"
    assert ko_charts["eq_ma"] == "인수합병 소각"
