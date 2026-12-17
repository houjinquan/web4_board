from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS_DIR = ROOT / "web" / "js"


def test_parse_macro_root_and_tab_are_overview():
    core = (JS_DIR / "core.js").read_text(encoding="utf-8")
    parse = core.split("export function parseHash", 1)[1].split("export function ", 1)[0]
    assert 'view: "macro-overview"' in parse
    assert "overviewRoot: true" in parse
    assert 'view: "macro-stack"' not in parse


def test_parse_macro_family_is_panel_not_stack():
    core = (JS_DIR / "core.js").read_text(encoding="utf-8")
    parse = core.split("export function parseHash", 1)[1].split("export function ", 1)[0]
    assert 'view: "macro"' in parse
    assert "family: parts[2]" in parse or "family:" in parse


def test_cn_families_and_invalid_hash_redirects():
    state = (JS_DIR / "state.js").read_text(encoding="utf-8")
    app = (JS_DIR / "app.js").read_text(encoding="utf-8")
    assert 'CN_FAMILIES = ["margin", "ipo", "holder"]' in state
    assert 'location.replace("#/macro")' in app
    assert "`#/macro/${route.tab}`" in app or '"#/macro/" + route.tab' in app
    assert 'location.replace("#/macro/cn")' in app


def test_overview_renderer_and_card_hrefs():
    overview = (JS_DIR / "overview.js").read_text(encoding="utf-8")
    app = (JS_DIR / "app.js").read_text(encoding="utf-8")
    core = (JS_DIR / "core.js").read_text(encoding="utf-8")
    assert "export function renderMacroOverview" in overview
    assert "renderMacroOverview" in app
    assert "macro-overview-" in overview
    assert "#/macro/${tab}/${" in overview or "`#/macro/${tab}/${" in overview
    assert "ui_hidden" in overview
    chips = core.split("function renderMacroOverviewChips", 1)[1].split("function ", 1)[0]
    assert 't("tabs.overview")' not in chips
    assert "#/macro/${tab}" in chips


def test_overview_includes_missing_supply_and_three_china_cards():
    overview = (JS_DIR / "overview.js").read_text(encoding="utf-8")
    assert "SPCX" in overview or "families" in overview
    assert "margin" in overview and "ipo" in overview and "holder" in overview
    assert "buy_count" in overview


def test_family_panel_does_not_stack_tabs():
    macro = (JS_DIR / "macro.js").read_text(encoding="utf-8")
    app = (JS_DIR / "app.js").read_text(encoding="utf-8")
    assert "export async function renderMacroFamilyPanel" in macro
    assert "renderMacroFamilyPanel" in app
    assert "renderMacroStack(" not in app
    panel = macro.split("export async function renderMacroFamilyPanel", 1)[1]
    assert "macro-stack-section" not in panel.split("export ", 1)[0]


def test_panel_top_chips_and_no_body_family_pills():
    core = (JS_DIR / "core.js").read_text(encoding="utf-8")
    macro = (JS_DIR / "macro.js").read_text(encoding="utf-8")
    render_tabs = core.split("export function renderTabs", 1)[1]
    assert "macro-family-pills" not in macro.split("export async function renderMacroFamilyPanel", 1)[1].split("export ", 1)[0]
    assert 'view === "macro"' in render_tabs or 'route.view === "macro"' in core


def test_us_macro_panel_has_no_summary_block():
    macro = (JS_DIR / "macro.js").read_text(encoding="utf-8")
    panel = macro.split("export async function renderMacroFamilyPanel", 1)[1]
    assert "macro.summaryTitle" not in panel.split("export ", 1)[0]
    table = macro.split("export function renderMacroTable", 1)[1].split("export ", 1)[0]
    stack = macro.split("export async function renderMacroStackTab", 1)[1].split("export ", 1)[0]
    assert "macro.summaryTitle" not in table
    assert "macro.summaryTitle" not in stack
    assert "macro-chart-toggle" not in table
    assert "split-panel" not in table


def test_equity_supply_panel_keeps_company_charts():
    macro = (JS_DIR / "macro.js").read_text(encoding="utf-8")
    assert "paintCompanyCashCharts" in macro
    options = (JS_DIR / "options.js").read_text(encoding="utf-8")
    assert "paintCompanyCashCharts" not in options


def test_china_panel_renders_one_block():
    cn = (JS_DIR / "cnMacro.js").read_text(encoding="utf-8")
    html = cn.split("export function cnMacroHtml", 1)[1].split("function ", 1)[0]
    assert "block" in html
    render = cn.split("export async function renderCnMacro", 1)[1].split("export ", 1)[0]
    assert "block" in render


def test_china_overview_and_panel_hashes():
    overview = (JS_DIR / "overview.js").read_text(encoding="utf-8")
    core = (JS_DIR / "core.js").read_text(encoding="utf-8")
    assert "#/macro/cn/margin" in overview
    assert "#/macro/cn/ipo" in overview
    assert "#/macro/cn/holder" in overview
    assert "CN_FAMILIES" in core


def test_overview_hides_tab_refresh_and_panel_posts_tab():
    core = (JS_DIR / "core.js").read_text(encoding="utf-8")
    app = (JS_DIR / "app.js").read_text(encoding="utf-8")
    show = core.split("const showTab", 1)[1].split("tabItem.hidden", 1)[0]
    assert "macro-overview" not in show
    assert 'route.view === "macro"' in show
    intent = app.split("function intentForCurrentTab", 1)[1].split("function ", 1)[0]
    assert 'kind: "macro"' in intent
    assert "tab:" in intent


def test_macro_ranges_include_all():
    state = (JS_DIR / "state.js").read_text(encoding="utf-8")
    assert '"ALL"' in state.split("MACRO_RANGES", 1)[1].split("]", 1)[0]
    assert 'macroSelectedRange: "3Y"' in state


def test_slice_macro_by_range_all_returns_full_series():
    macro = (JS_DIR / "macro.js").read_text(encoding="utf-8")
    fn = macro.split("export function sliceMacroByRange", 1)[1].split("export function ", 1)[0]
    assert 'rangeKey === "ALL"' in fn or 'rangeKey == "ALL"' in fn
    compact = fn.replace(" ", "").replace("\n", "")
    assert "return{dates,values}" in compact


def test_macro_tabs_drop_growth_chip():
    state = (JS_DIR / "state.js").read_text(encoding="utf-8")
    assert 'MACRO_TABS = ["rates", "inflation", "labor", "supply", "capex", "cn"]' in state
    assert 'growth: "labor"' in state


def test_growth_hashes_alias_to_labor_tab():
    core = (JS_DIR / "core.js").read_text(encoding="utf-8")
    parse = core.split("export function parseHash", 1)[1].split("export function ", 1)[0]
    assert 'parts[1] === "growth"' in parse
    assert 'family: "growth"' in parse or "family:" in parse


def test_labor_panel_chips_are_two_families():
    core = (JS_DIR / "core.js").read_text(encoding="utf-8")
    panel = core.split("function renderMacroPanelChips", 1)[1].split("function ", 1)[0]
    assert "#/macro/labor/labor" in panel
    assert "#/macro/labor/growth" in panel
    assert 'route.tab === "labor" || route.tab === "growth"' not in panel


def test_macro_overview_cards_use_auto_fill():
    css = (ROOT / "web" / "styles.css").read_text(encoding="utf-8")
    assert ".macro-overview .hub-overview-cards" in css
    block = css.split(".macro-overview .hub-overview-cards", 1)[1].split("}", 1)[0]
    assert "auto-fill" in block
    assert "minmax(200px, 1fr)" in block
    assert ".home-cards" in css


def test_labor_tab_rejects_unknown_family():
    app = (JS_DIR / "app.js").read_text(encoding="utf-8")
    allowed = app.split("function allowedMacroFamily", 1)[1].split("function ", 1)[0]
    assert 'family === "labor"' in allowed
    assert 'family === "growth"' in allowed
    assert 'family === "cpi"' not in allowed


def test_redirect_gdp_yoy_to_labor_growth_panel():
    state = (JS_DIR / "state.js").read_text(encoding="utf-8")
    assert 'gdp_yoy: "growth"' in state
    assert 'growth: "labor"' in state
    macro = (JS_DIR / "macro.js").read_text(encoding="utf-8")
    redirect = macro.split("export function redirectMacroDetail", 1)[1].split("export function ", 1)[0]
    assert "#/macro/${resolved.tab}/${resolved.familyId}" in redirect


def test_china_cache_fetch_skips_us_family_panels():
    app = (JS_DIR / "app.js").read_text(encoding="utf-8")
    route = app.split("async function routeTo()", 1)[1]
    before = route.split('api("/api/macro/cn")', 1)[0]
    gate = before[-500:]
    assert "!appState.cnMacroCache" in gate
    assert 'route.view === "macro-overview"' in gate
    assert 'route.tab === "cn"' in gate




