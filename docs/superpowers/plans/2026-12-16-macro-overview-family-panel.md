# Macro Overview and Family Panels Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the **Macro stack** with a **Macro overview** of family cards and one **Macro family panel** per card, matching sentiment overview → detail navigation.

**Architecture:** `parseHash` splits `#/macro` / `#/macro/{tab}` from `#/macro/{tab}/{family}`. Overview paint lives in `overview.js` and reuses `macroCardHtml`. Panel paint reuses the current family summary/charts in `macro.js`, without stacking every tab. China becomes three family panels. Search, home, mega, and panel 「刷新本 tab」 follow the new hashes. Ingest and options pages stay unchanged.

**Tech Stack:** Vanilla JS hash routing, existing FastAPI macro/search routes, pytest source and API tests, local board at `http://127.0.0.1:8080`.

**Spec:** `docs/superpowers/specs/2026-12-16-macro-overview-family-panel-design.md`

## Global Constraints

- `#/macro` and `#/macro/{tab}` are the **Macro overview**. Do not auto-open `us_yields`, `cpi`, or `market` from a tab hash.
- Tab order: `rates`, `inflation`, `labor`, `growth`, `supply`, `cn`.
- Family panels: `#/macro/{tab}/{family}`. Labor `#/macro/labor/labor`. Growth `#/macro/growth/growth`. China `#/macro/cn/margin`, `#/macro/cn/ipo`, `#/macro/cn/holder`.
- `#/macro/cn` is the China overview group. `#/macro/cn/cn` redirects to `#/macro/cn`.
- Unknown tab → `#/macro`. Known tab with unknown or `ui_hidden` family → `#/macro/{tab}`.
- Desktop 「数据中心」 still opens `#/m/b/index`. No 「综合」 chip on macro overview or panels.
- Overview cards use the existing macro card layout: title, as-of, latest, change. Missing families stay clickable with —. Hide `us_10y1y`.
- Rates / inflation / supply / China panels: top bar is that tab’s visible family chips. Labor / growth panels: top bar is the six tab chips linking to `#/macro/{tab}`.
- No in-panel family-pill row. No extra back-to-overview control.
- US panels keep current charts, footnotes, default `3Y`, max `20Y`, shared `macroSelectedRange`. China panels keep per-block range/series/freq controls.
- Header 「刷新宏观」 still refreshes all non-daily US macro, supply cash, and China. Overview hides 「刷新本 tab」. Panel 「刷新本 tab」 refreshes that tab. Rates tab refresh skips daily yield series. China family refresh still refreshes the whole China cache.
- Search: tab display names → overview; family ids, China block names, and series → panel. `就业` / `增长` / `中国宏观` follow the tab-name rule. `GOOGL` still returns macro + options hits.
- i18n: update `en`, `zh-CN`, `zh-TW`, `ja`, `ko` together if any new strings are added. Do not use 「股票供应」. Do not use 「自有现金流」.
- Do not commit unless the user asks.
- Tests: `conda run -n web4_vi pytest ...`

## Review Focus

- `#/macro/rates` shows the rates overview group and no rates charts until a family card is clicked.
- Search `就业` opens `#/macro/labor`; search `labor` opens `#/macro/labor/labor`.
- `#/macro/cn/cn` replaces to `#/macro/cn` and does not paint a China chart panel.
- Rates panel 「刷新本 tab」 posts `tab: "rates"` and does not fetch daily `dgs10`.
- Missing `SPCX` still appears as an overview card linking to `#/macro/supply/SPCX`.

---

### Task 1: Macro overview and panel hashes

**Files:**
- Modify: `web/js/core.js` (`parseHash`, `renderTabs`, `isDataCenterRoute`, `renderPageMeta`)
- Modify: `web/js/state.js` (add `CN_FAMILIES`)
- Modify: `web/js/app.js` (`render`, `routeTo`, `boardKey`)
- Test: `tests/test_macro_overview_ui.py`

**Interfaces:**
- Produces: `CN_FAMILIES = ["margin", "ipo", "holder"]`
- Produces: `parseHash()` routes:
  - `#/macro` → `{ view: "macro-overview", tab: "rates", overviewRoot: true }`
  - `#/macro/{tab}` → `{ view: "macro-overview", tab }`
  - `#/macro/{tab}/{family}` → `{ view: "macro", tab, family }`
  - `#/macro/i/{id}` → `{ view: "macro-detail", id }`
  - unknown `#/macro/{tab}` → `{ view: "macro-overview", tab: "rates", overviewRoot: true, macroInvalid: true }`
- Produces: `app.js` replaces `macroInvalid` with `#/macro`, unknown/hidden family with `#/macro/{tab}`, and `#/macro/cn/cn` with `#/macro/cn`

- [ ] **Step 1: Write the failing test**

Create `tests/test_macro_overview_ui.py`:

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_macro_overview_ui.py -v`  
Expected: FAIL, `macro-overview` / `CN_FAMILIES` missing.

- [ ] **Step 3: Implement the hash split and redirects**

In `parseHash`, stop returning `macro-stack`. `#/macro` and valid `#/macro/{tab}` are overview. A third segment is a panel only when the family is allowed for that tab: US families from the current summary/config path already used by the UI, labor/growth only `labor`/`growth`, China only `CN_FAMILIES`. `#/macro/cn/cn` is a panel hash whose family is invalid, so `routeTo` replaces it with `#/macro/cn`.

Keep `redirectMacroDetail` landing on `#/macro/{tab}/{family}` so labor/growth series open `#/macro/labor/labor` and `#/macro/growth/growth`. `app.js` `render` must call overview vs panel functions from later tasks. Until those exist, keep a temporary branch that does not call `renderMacroStack` for overview hashes.

- [ ] **Step 4: Run test to verify it passes**

Run: `conda run -n web4_vi pytest tests/test_macro_overview_ui.py -v`  
Expected: PASS

---

### Task 2: Macro overview cards

**Files:**
- Modify: `web/js/overview.js` (replace unused hub painters with `renderMacroOverview`)
- Modify: `web/js/core.js` (`renderMacroStackChips` → overview tab chips)
- Modify: `web/js/app.js` (`render` calls `renderMacroOverview`)
- Modify: `web/js/home.js` only if overview needs the China point helper; otherwise keep the helper local to overview
- Test: `tests/test_macro_overview_ui.py`

**Interfaces:**
- Consumes: Task 1 `parseHash` overview routes; `macroCardHtml({ title, href, latest, previous, asOf })`; `CN_FAMILIES`
- Produces: `export function renderMacroOverview(route)` painting `#macro-overview-{tab}` sections and cards:
  - rates/inflation/supply families from `macroSummaryCache`, skipping `ui_hidden`
  - labor/growth one card each
  - China three cards from `cnMacroCache` using the same numbers as `cnMacroCardsHtml`
  - card href `#/macro/{tab}/{family}`

- [ ] **Step 1: Write the failing test**

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_macro_overview_ui.py::test_overview_renderer_and_card_hrefs tests/test_macro_overview_ui.py::test_overview_includes_missing_supply_and_three_china_cards -v`  
Expected: FAIL, `renderMacroOverview` missing.

- [ ] **Step 3: Implement `renderMacroOverview(route)`**

Paint all six groups on one page, scroll to `route.tab` (`rates` when `overviewRoot`). Do not paint charts. Missing cache: muted empty copy, no throw. China cache missing: still render three cards with —.

Top chips stay on the overview and change the hash to `#/macro/{tab}`. `#/macro` lights the rates chip.

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi pytest tests/test_macro_overview_ui.py -v`  
Expected: PASS

---

### Task 3: US macro family panels

**Files:**
- Modify: `web/js/macro.js` (stop stacking; paint one family panel)
- Modify: `web/js/core.js` (panel top chips)
- Modify: `web/js/app.js` (`view === "macro"` renders the panel)
- Test: `tests/test_macro_overview_ui.py`
- Test: `tests/test_equity_supply_ui.py`

**Interfaces:**
- Consumes: Task 1 panel route `{ view: "macro", tab, family }`
- Produces: `export async function renderMacroFamilyPanel(route)`
- Produces: rates/inflation/supply top chips `href="#/macro/{tab}/{family}"`
- Produces: labor/growth top chips `href="#/macro/{tab}"`
- Consumes later: Task 4 China branch may share chip rendering, not stack paint

- [ ] **Step 1: Write the failing test**

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_macro_overview_ui.py::test_family_panel_does_not_stack_tabs tests/test_macro_overview_ui.py::test_panel_top_chips_and_no_body_family_pills tests/test_equity_supply_ui.py -v`  
Expected: FAIL on missing `renderMacroFamilyPanel`. Existing equity-supply chart tests should still describe panel paint.

- [ ] **Step 3: Implement `renderMacroFamilyPanel(route)`**

Hash family is the source of truth. Paint only that family’s current summary and charts. Delete or stop calling `stackFamilyPills`. `rerenderMacroView` must repaint the panel from `parseHash()`, not the stack. Keep GOOGL two-chart paint and market bar charts.

If `renderMacroStack` remains in the file, it must be unrouted.

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi pytest tests/test_macro_overview_ui.py tests/test_equity_supply_ui.py tests/test_macro_stack_ui.py -v`  
Expected: overview/panel tests PASS. Rewrite `tests/test_macro_stack_ui.py` in this task so it no longer requires `macro-stack` routing; remaining assertions may move into `test_macro_overview_ui.py`. After rewrite, that file is either deleted or only keeps still-true tab-order checks.

---

### Task 4: China family panels

**Files:**
- Modify: `web/js/cnMacro.js` (`cnMacroHtml(block)`, `renderCnMacro(root, block)`)
- Modify: `web/js/macro.js` (China panel calls `renderCnMacro` with `route.family`)
- Modify: `web/js/core.js` (China panel chips for `margin` / `ipo` / `holder`)
- Test: `tests/test_macro_overview_ui.py`

**Interfaces:**
- Consumes: `CN_FAMILIES`
- Produces: `cnMacroHtml(block: "margin" | "ipo" | "holder") -> string` rendering only that block
- Produces: `renderCnMacro(root, block)` 

- [ ] **Step 1: Write the failing test**

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_macro_overview_ui.py::test_china_panel_renders_one_block tests/test_macro_overview_ui.py::test_china_overview_and_panel_hashes -v`  
Expected: FAIL, China still paints all three blocks.

- [ ] **Step 3: Paint one China block per panel**

Keep existing range, series, weekly/monthly, chart, and table behavior inside the selected block. Do not switch China to US `macroSelectedRange`. China panel top chips switch among the three blocks.

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi pytest tests/test_macro_overview_ui.py tests/test_cn_macro.py -v`  
Expected: PASS. If `test_cn_macro.py` asserts a single stacked China page, update those UI contracts to the three panel hashes.

---

### Task 5: Home, search, and mega landings

**Files:**
- Modify: `web/js/home.js` (home card hrefs)
- Modify: `api/routes.py` (`search` catalog)
- Modify: `web/js/core.js` (`dataCenterMegaHtml`, China/family hover)
- Modify: `web/i18n/*.json` only if a new alias key is required
- Test: `tests/test_equity_supply_search.py`
- Test: `tests/test_macro_overview_search.py`

**Interfaces:**
- Consumes: Task 1 hashes
- Produces search hrefs:
  - tab display names → `#/macro/{tab}`
  - `labor` → `#/macro/labor/labor`
  - `cpi` / CPI family → `#/macro/inflation/cpi`
  - `margin` / `融资融券` → `#/macro/cn/margin`
  - `GOOGL` → `#/macro/supply/GOOGL` and `#/options/GOOGL`
- Produces home hrefs from spec section 5
- Produces mega hover family links for rates, inflation, supply, China

- [ ] **Step 1: Write the failing tests**

`tests/test_macro_overview_search.py`:

```python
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


def test_mega_china_hover_lists_three_families():
    core = (JS_DIR / "core.js").read_text(encoding="utf-8")
    assert "#/macro/cn/margin" in core
    assert "#/macro/cn/ipo" in core
    assert "#/macro/cn/holder" in core
    assert "CN_FAMILIES" in core
```

Fill the search test with a real `TestClient` and seeded `cache/macro/summary.json` plus China is not required for the US assertions. China search can be catalog-only if the route adds static China hits.

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi pytest tests/test_macro_overview_search.py tests/test_equity_supply_search.py -v`  
Expected: FAIL on old home/search hrefs. `test_search_googl_returns_macro_and_options` should keep passing after the href change.

- [ ] **Step 3: Retarget home, search, and mega**

Non-supply family search hits must stop using `#/macro/{tab}`. Tab-name hits win when the query equals the tab label. Keep bilingual supply aliases already tested.

Mega: 「宏观」 → `#/macro`; tab names → `#/macro/{tab}`; hover families for rates, inflation, supply, China.

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi pytest tests/test_macro_overview_search.py tests/test_equity_supply_search.py -v`  
Expected: PASS

---

### Task 6: Panel refresh scope

**Files:**
- Modify: `web/js/core.js` (`showTab`)
- Modify: `web/js/app.js` (`intentForCurrentTab`)
- Modify: `web/js/refresh.js` only if `startMacro` drops `tab`
- Modify: `ingest/macro_orchestrator.py` (`iter_raw_series_for_tab`)
- Modify: `api/macro_refresh_service.py` if tab fetch uses the filtered list
- Test: `tests/test_macro_overview_ui.py`
- Test: `tests/test_macro_refresh_supply.py`

**Interfaces:**
- Produces: overview routes hide 「刷新本 tab」
- Produces: panel intent `{ kind: "macro", tab: route.tab, force: false }`
- Produces: `iter_raw_series_for_tab(tab: str, *, include_daily: bool = False) -> list[MacroRawSeries]` defaulting to non-daily, so `tab="rates"` excludes `dgs10`

- [ ] **Step 1: Write the failing tests**

```python
def test_overview_hides_tab_refresh_and_panel_posts_tab():
    core = (JS_DIR / "core.js").read_text(encoding="utf-8")
    app = (JS_DIR / "app.js").read_text(encoding="utf-8")
    show = core.split("const showTab", 1)[1].split("tabItem.hidden", 1)[0]
    assert "macro-overview" not in show
    assert 'route.view === "macro"' in show
    intent = app.split("function intentForCurrentTab", 1)[1].split("function ", 1)[0]
    assert 'kind: "macro"' in intent
    assert "tab:" in intent


def test_rates_tab_refresh_skips_daily_yields(tmp_path, monkeypatch):
    fetched = []
    monkeypatch.setattr("ingest.macro_orchestrator.ingest_enabled", lambda: True)
    monkeypatch.setattr("ingest.macro_orchestrator.maybe_auto_sync", lambda *a, **k: None)
    monkeypatch.setattr(
        "ingest.macro_orchestrator.fetch_one_raw",
        lambda series, start, data_dir, **k: fetched.append(series.id) or __import__("pandas").DataFrame(),
    )
    monkeypatch.setattr("api.macro_refresh_service.maybe_auto_sync", lambda *a, **k: None)
    from api.macro_refresh_service import run_macro_refresh
    run_macro_refresh(tmp_path, tab="rates", force=True)
    assert "dgs10" not in fetched
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi pytest tests/test_macro_overview_ui.py::test_overview_hides_tab_refresh_and_panel_posts_tab tests/test_macro_refresh_supply.py::test_rates_tab_refresh_skips_daily_yields -v`  
Expected: FAIL. Current stack shows tab refresh and full-macro intent; rates tab series include daily ids.

- [ ] **Step 3: Implement visibility, posted tab, and non-daily tab fetch**

Header 「刷新宏观」 stays `{ kind: "macro" }` with no tab. Supply panel still refreshes EFA + nine cash files. China panel posts `tab: "cn"`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi pytest tests/test_macro_overview_ui.py tests/test_macro_refresh_supply.py -v`  
Expected: PASS

---

### Task 7: Docs, leftover contracts, browser check

**Files:**
- Modify: `README.md` macro navigation and refresh sentences
- Modify: `docs/data_ingest/CURRENT.md` stack 「刷新本 tab」 sentence
- Modify: `GLOSSARY.md` only if a term drifted
- Modify: remaining tests that still expect `macro-stack` or stacked China
- Test: focused pytest set below

- [ ] **Step 1: Update README and CURRENT.md to the landed hashes and refresh rules**

README must say `#/macro` is the overview, panels use `#/macro/{tab}/{family}`, China panels are the three block hashes, and panel 「刷新本 tab」 is tab-scoped. CURRENT.md must stop saying stack 「刷新本 tab」 refreshes all US macro plus China.

- [ ] **Step 2: Run the focused pytest set**

Run: `conda run -n web4_vi pytest tests/test_macro_overview_ui.py tests/test_macro_overview_search.py tests/test_equity_supply_search.py tests/test_equity_supply_ui.py tests/test_macro_refresh_supply.py tests/test_macro_stack_ui.py tests/test_i18n.py -v`  
Expected: new overview tests PASS. `test_i18n.py` may still show the pre-existing 13 UI-contract failures; no new supply/overview string failures.

- [ ] **Step 3: Browser check**

Open `http://127.0.0.1:8080/#/macro`: overview cards, rates group first, no stacked charts. Click 「10Y与TIPS」: only that panel, family chips on top. Open `#/macro/supply/GOOGL`: two company charts. Open `#/macro/cn`: three China cards. Open `#/macro/cn/margin`: only margin. Search `GOOGL`: macro panel + options. Search `就业`: `#/macro/labor`. Home 利差 card → `#/macro/rates/us_10y2y`. `#/options/GOOGL` still has no cash charts.

---

## Self-review notes

- Spec IA, overview cards, panel chrome, China split, home/search/mega, refresh, docs, and success checks each map to Tasks 1–7.
- Review Focus items have tests in Tasks 2, 5, 1, 6, and 2.
- `iter_raw_series_for_tab` currently returns daily rates raws; Task 6 changes that for tab refresh so the spec’s “skip daily yields” is real.
- Commit steps omitted until the user asks.
