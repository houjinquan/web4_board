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


def test_china_cache_fetch_skips_us_family_panels():
    app = (JS_DIR / "app.js").read_text(encoding="utf-8")
    route = app.split("async function routeTo()", 1)[1]
    before = route.split('api("/api/macro/cn")', 1)[0]
    gate = before[-500:]
    assert "!appState.cnMacroCache" in gate
    assert 'route.view === "macro-overview"' in gate
    assert 'route.tab === "cn"' in gate




