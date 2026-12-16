# Macro Overview Cards, Labor/Growth Tab, and Equity Supply Charts Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make **Macro overview** cards equal width, merge employment and growth into one tab, drop the US macro summary block, regroup **Equity supply** charts, and let US macro history run past the current 20-year window.

**Architecture:** Keep overview → family-panel routing. UI `MACRO_TABS` drops `growth`; `#/macro/growth*` aliases onto the labor tab. Cache groups may stay `labor` and `growth`; overview paint merges them. US panels render charts only. Market and company supply charts become the confirmed combos, with YoY computed in the frontend. Macro ingest/display stop using `settings.backfill_years`; volatility OHLC keeps the 20-year floor.

**Tech Stack:** Vanilla JS + ECharts, FastAPI search/macro cache, pandas parquet, pytest, local board `http://127.0.0.1:8080`.

**Spec:** `docs/superpowers/specs/2026-12-16-macro-ui-overview-charts-design.md`

## Global Constraints

- Visible overview tabs: `rates`, `inflation`, `labor`, `supply`, `cn`. Combined tab labels: 就业和增长 / 就業和增長 / Labor & growth / 雇用と成長 / 고용과 성장.
- `#/macro/labor` is the combined overview group. `#/macro/labor/labor` and `#/macro/labor/growth` are the two panels. `#/macro/growth` aliases `#/macro/labor`. `#/macro/growth/growth` aliases `#/macro/labor/growth`.
- Do not auto-open a family from `#/macro/labor`. Unknown family on the labor tab returns to `#/macro/labor`.
- Macro overview cards use `repeat(auto-fill, minmax(200px, 1fr))` on `.macro-overview .hub-overview-cards` so leftover cards keep the filled-row width. Do not change `.home-cards` `auto-fit`, and do not restyle sentiment/options overview cards.
- US **Macro family panel** bodies start at the first chart. No 「数据摘要」, summary bars, summary table, labor summary panes, or 「折叠摘要」. China history tables stay. Header 「刷新本 tab」 stays.
- Search: localized tab names and `Labor & growth` → `#/macro/labor`. Case-insensitive `labor` / `growth` → the matching panel. `nfp_change` → employment panel. `gdp_yoy` → growth panel.
- Employment or growth panel 「刷新本 tab」 refreshes both labor and growth series. Rates panel refresh still skips daily yields.
- US macro / **Equity supply** ranges: `1M 3M 6M 1Y 3Y 5Y 10Y 20Y ALL`. Default `3Y`. `ALL` shows every stored point. China ranges unchanged.
- YoY = `(current / year-ago - 1) * 100`. Monthly lag 12, quarterly/company lag 4. Draw only when year-ago `> 0`. No clip/cap.
- Light colors: primary `#1d4ed8`, secondary `#b45309`, tertiary `#0f766e`, up `#15803d`, down `#b91c1c`. Dark theme uses existing dark tokens for the same roles.
- Macro empty-store seed and `--force-full` start at `1939-01-01`. Existing parquet + page refresh stays incremental and must not prepend. Volatility `backfill_years` stays 20.
- Issuance method column: `issuance_method` with values `sec_net`, `sec_legs`, `share_price`, `yahoo`. Missing column → tooltip shows `sec` / `yahoo` only.
- i18n: update `en`, `zh-CN`, `zh-TW`, `ja`, `ko` together. Do not use 「股票供应」 or 「自有现金流」.
- Do not commit unless the user asks.
- Tests: `conda run -n web4_vi pytest ...`

## File Structure

- `web/styles.css`: macro-only `auto-fill` card grid.
- `web/js/state.js`: visible tabs, family-tab map, range list.
- `web/js/core.js`: growth aliases, overview chips, combined mega hover, labor/growth family chips.
- `web/js/app.js`: alias replace, allowed families, combined panel refresh intent.
- `web/js/overview.js`: one labor group with two family cards.
- `web/js/macro.js`: `ALL` slicing, chart-first US panels, market/company combos, YoY helper, issuance tooltips.
- `api/routes.py`: combined-tab search vs family-id panels.
- `api/macro_refresh_service.py` + `ingest/macro_orchestrator.py`: labor/growth panel refresh covers both series.
- `storage/macro_store.py`, `metrics/build_macro_cache.py`, `metrics/build_company_cash_cache.py`: 1939 floor and untrimmed display.
- `ingest/company_cash.py`, `storage/company_cash_store.py`: `issuance_method`.
- `web/i18n/*.json`, `README.md`, `docs/data_ingest/CURRENT.md`.

## Review Focus

- Leftover macro overview cards, including the two labor/growth cards and the three China cards, keep the same width as a full rates row. Sentiment/options leftover cards stay on the current `auto-fit` grid.
- Search `Labor` opens `#/macro/labor/labor`; search `就业` and `Labor & growth` open `#/macro/labor`. A casefold collision must not send the family id to the overview.
- Opening `#/macro/growth/growth` paints the growth family panel and does not bounce to `#/macro`. `#/macro/labor/cpi` returns to `#/macro/labor`.
- A machine that already has ~20-year macro parquet still starts incremental refresh at last-date minus overlap after this change; page refresh must not backfill 1939. `ALL` on that store still slices as the full stored window, not as 3 months.
- Company **Net share issuance** YoY is blank on quarters whose year-ago value is `<= 0`, including AAPL-style buyback quarters, while the signed bars still plot.

---

### Task 1: Macro history floor and ALL range

**Files:**
- Modify: `storage/macro_store.py` (`macro_incremental_start`)
- Modify: `metrics/build_macro_cache.py` (`_trim`, `_display_frame`)
- Modify: `metrics/build_company_cash_cache.py` (`rebuild_company_family`)
- Modify: `web/js/state.js` (`MACRO_RANGES`, `RANGE_MONTHS`)
- Modify: `web/js/macro.js` (`sliceMacroByRange`, `calendarWindowPercent`)
- Test: `tests/test_macro_store.py`
- Test: `tests/test_equity_supply_cache.py`
- Test: `tests/test_macro_overview_ui.py`

**Interfaces:**
- Produces: `MACRO_HISTORY_START = "1939-01-01"` used by empty-store and `force_full` macro starts
- Produces: `MACRO_RANGES` includes `"ALL"`; `RANGE_MONTHS` does not need an `ALL` month count
- Produces: `sliceMacroByRange(..., "ALL")` returns the full input series
- Produces: `calendarWindowPercent(..., "ALL")` returns `{ start: 0, end: 100 }`
- Consumes: existing `macro_incremental_start(series_id, data_dir, *, frequency, force_full=False, settings=None)`

- [ ] **Step 1: Write the failing tests**

In `tests/test_macro_store.py` update the existing empty/force-full tests:

```python
def test_macro_incremental_start_empty_uses_backfill(tmp_path):
    start = macro_incremental_start("dgs10", tmp_path, frequency="daily")
    assert start == "1939-01-01"

def test_macro_incremental_start_force_full_ignores_existing(tmp_path):
    last = date.today() - timedelta(days=2)
    upsert_macro_series("dgs10", _one_row(last.isoformat()), tmp_path)
    start = macro_incremental_start("dgs10", tmp_path, frequency="daily", force_full=True)
    assert start == "1939-01-01"
```

Keep `test_macro_incremental_start_daily_uses_overlap` unchanged so existing parquet still refreshes incrementally, and assert that start is not `1939-01-01`.

In `tests/test_equity_supply_cache.py` add a cache-trim test: write `eq_net` from `1996-12-31` and assert rebuilt market family chart dates still start at `1996-12-31`.

In `tests/test_macro_overview_ui.py`:

```python
def test_macro_ranges_include_all():
    state = (JS_DIR / "state.js").read_text(encoding="utf-8")
    assert '"ALL"' in state.split("MACRO_RANGES", 1)[1].split("]", 1)[0]
    assert 'macroSelectedRange: "3Y"' in state
```

Add a source assert that `sliceMacroByRange` returns the input series when `rangeKey === "ALL"`, so `ALL` does not fall through to the current 3-month default.

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi pytest tests/test_macro_store.py::test_macro_incremental_start_empty_uses_backfill tests/test_macro_store.py::test_macro_incremental_start_force_full_ignores_existing tests/test_equity_supply_cache.py tests/test_macro_overview_ui.py::test_macro_ranges_include_all -v`

Expected: FAIL on the new start date / ALL assertions.

- [ ] **Step 3: Implement the floor, untrimmed macro/company cache, and ALL slicing**

`macro_incremental_start`: if `force_full` or no local last date, return `"1939-01-01"`. Keep the overlap path for existing files.

`build_macro_cache._display_frame` and `rebuild_company_family`: stop trimming by `settings.backfill_years`. Keep every stored point.

`MACRO_RANGES = ["1M", "3M", "6M", "1Y", "3Y", "5Y", "10Y", "20Y", "ALL"]`.

`sliceMacroByRange`: if `rangeKey === "ALL"`, return the full series. Do not let `ALL` hit `RANGE_MONTHS[rangeKey] || 3`. `calendarWindowPercent("ALL")` already returns full zoom when months is missing; keep that.

Do not add a new 1939 display clip. BEA/Census payloads that ignore `start` still show whatever parquet already holds after the display trim is lifted.

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi pytest tests/test_macro_store.py tests/test_equity_supply_cache.py tests/test_macro_overview_ui.py::test_macro_ranges_include_all tests/test_config.py::test_ingest_overlap_days_in_settings -v`

Expected: PASS. Volatility `backfill_years` remains 20.

---

### Task 2: Combined labor/growth hashes and chips

**Files:**
- Modify: `web/styles.css` (macro overview card grid)
- Modify: `web/js/state.js` (`MACRO_TABS`, `FAMILY_TAB.growth`)
- Modify: `web/js/core.js` (`parseHash`, overview chips, panel chips, mega)
- Modify: `web/js/app.js` (`allowedMacroFamily`, growth alias redirects, tab refresh intent)
- Modify: `web/js/overview.js` (one labor group with two cards)
- Modify: `web/js/macro.js` (`redirectMacroDetail`)
- Modify: `api/macro_refresh_service.py`, `ingest/macro_orchestrator.py` (labor/growth refresh scope)
- Modify: `web/i18n/zh-CN.json`, `zh-TW.json`, `en.json`, `ja.json`, `ko.json` (`tabs.labor`)
- Test: `tests/test_macro_overview_ui.py`
- Test: `tests/test_macro_stack_ui.py`
- Test: `tests/test_macro_refresh_supply.py` or a new labor/growth refresh test
- Test: `tests/test_i18n.py` if it asserts `tabs.labor`

**Interfaces:**
- Produces: `MACRO_TABS = ["rates", "inflation", "labor", "supply", "cn"]`
- Produces: `FAMILY_TAB.growth = "labor"`
- Produces: `parseHash("#/macro/growth")` → `{ view: "macro-overview", tab: "labor", laborAlias: true }`
- Produces: `parseHash("#/macro/growth/growth")` → `{ view: "macro", tab: "labor", family: "growth", laborAlias: true }`
- Produces: `allowedMacroFamily("labor", "labor"|"growth") === true`
- Produces: labor/growth panel chips `就业` → `#/macro/labor/labor`, `增长` → `#/macro/labor/growth`
- Produces: `run_macro_refresh(..., tab="labor")` and `tab="growth"` both refresh labor and growth series and stamp both tabs
- Consumes: existing `CN_FAMILIES` and family-chip renderer. Backend `MACRO_TABS` may keep `growth` so header unscoped refresh still walks both cache groups. Keep `MacroRefreshRequest.tab` accepting `growth`.

- [ ] **Step 1: Write the failing tests**

```python
def test_macro_tabs_drop_growth_chip():
    state = (JS_DIR / "state.js").read_text(encoding="utf-8")
    assert 'MACRO_TABS = ["rates", "inflation", "labor", "supply", "cn"]' in state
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
```

Also update `tests/test_macro_stack_ui.py` if it still expects six UI tabs. Add source asserts that `#/macro/labor/cpi` is rejected by `allowedMacroFamily`, and that `redirectMacroDetail("gdp_yoy")` lands on `#/macro/labor/growth`. Keep `tests/test_macro_overview_search.py::test_home_macro_cards_open_family_panels` unchanged.

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi pytest tests/test_macro_overview_ui.py tests/test_macro_stack_ui.py -v`

Expected: FAIL on the new tab list / alias / chip asserts.

- [ ] **Step 3: Implement aliases, chips, overview merge, and combined refresh intent**

`parseHash`: handle `growth` before the unknown-tab fallback.

`app.js`: if `laborAlias`, `location.replace` to the canonical labor hash. `allowedMacroFamily("labor", family)` accepts `labor` and `growth`.

`overview.js`: wrap the macro overview root with class `macro-overview`. Render one `#macro-overview-labor` section titled `t("tabs.labor")` with cards `#/macro/labor/labor` and `#/macro/labor/growth`. Card titles use `macro.families.labor` / `macro.families.growth`, not the combined tab label. Values stay `nfp_change` / `gdp_yoy`. Merge the cache groups `labor` and `growth` for this one section.

CSS: `.macro-overview .hub-overview-cards { grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); }`. Leave `.home-cards` as `auto-fit`.

`renderMacroPanelChips`: labor tab uses the two family chips, not the old six tab chips.

`intentForCurrentTab`: labor or growth panel posts `{ kind: "macro", tab: "labor" }`. `run_macro_refresh(tab="labor")` and `tab="growth"` both fetch labor and growth series. Header 「刷新宏观」 stays unscoped.

i18n `tabs.labor` becomes the combined labels from the spec. Keep `macro.families.labor` / `growth` as 就业 / 增长.

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi pytest tests/test_macro_overview_ui.py tests/test_macro_stack_ui.py tests/test_macro_refresh_supply.py tests/test_i18n.py::test_i18n_files_share_keys -v`

Expected: PASS.

---

### Task 3: Search and mega destinations

**Files:**
- Modify: `api/routes.py` (`_MACRO_TAB_ALIASES`, search href rewrite)
- Modify: `web/js/core.js` (`megaMacroFamilyIds`, `megaMacroLinksHtml`)
- Test: `tests/test_macro_overview_search.py`

**Interfaces:**
- Consumes: combined tab aliases and family ids from Task 2
- Produces: exact search `就业` / `增长` / `Labor & growth` → one hit `#/macro/labor`
- Produces: exact search `labor` / `Labor` → panel hit `#/macro/labor/labor`
- Produces: exact search `growth` / `Growth` → panel hit `#/macro/labor/growth`
- Produces: mega combined tab hover lists those two panel hrefs

- [ ] **Step 1: Write the failing tests**

Extend `tests/test_macro_overview_search.py`:

```python
def test_combined_tab_and_family_id_search_split(tmp_path):
    ...
    assert all(hit["href"] == "#/macro/labor" for hit in client.get("/api/search", params={"q": "就业"}).json()["macro"])
    assert all(hit["href"] == "#/macro/labor" for hit in client.get("/api/search", params={"q": "增长"}).json()["macro"])
    assert all(hit["href"] == "#/macro/labor" for hit in client.get("/api/search", params={"q": "Labor & growth"}).json()["macro"])
    assert any(hit["href"] == "#/macro/labor/labor" for hit in client.get("/api/search", params={"q": "Labor"}).json()["macro"])
    assert any(hit["href"] == "#/macro/labor/growth" for hit in client.get("/api/search", params={"q": "growth"}).json()["macro"])
```

Keep the existing `就业` → overview and `labor` → panel asserts, updating any `#/macro/growth/growth` expectation.

Add a source assert that mega labor hover lists `#/macro/labor/labor` and `#/macro/labor/growth`, and that mega no longer emits separate top-level 就业 / 增长 items. Search `nfp_change` still opens `#/macro/labor/labor`; `gdp_yoy` opens `#/macro/labor/growth`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi pytest tests/test_macro_overview_search.py -v`

Expected: FAIL on growth href / combined alias asserts.

- [ ] **Step 3: Implement search aliases and mega hover**

`_MACRO_TAB_ALIASES["labor"]` includes the combined names and the old labor/growth localized tab names. Remove `growth` as its own exact-tab key, or map it to the labor overview only for localized names.

Keep the family-id exception: casefold `labor` and `growth` skip the tab-overview collapse.

Rewrite growth family/series hrefs from cache tab `growth` to `#/macro/labor/growth`.

Mega: one combined tab entry. `megaMacroFamilyIds("labor")` returns `["labor", "growth"]` with hover links `#/macro/labor/labor` and `#/macro/labor/growth`. Do not emit separate 就业 and 增长 mega items.

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi pytest tests/test_macro_overview_search.py tests/test_search_api.py -v`

Expected: PASS.

---

### Task 4: Drop the US macro summary block

**Files:**
- Modify: `web/js/macro.js` (`renderMacroTable`, `renderMacroStackTab`, `renderMacroFamilyPanel`)
- Test: `tests/test_macro_overview_ui.py`
- Test: `tests/test_equity_supply_ui.py`

**Interfaces:**
- Consumes: `renderMacroFamilyPanel(route)`
- Produces: US panel HTML with `.family-chart-list` and no `macro.summaryTitle`, no `macro-chart-toggle`, no `.split-panel` summary
- Produces: China panels still render `[data-cn-table]`

- [ ] **Step 1: Write the failing tests**

```python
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
```

Keep `test_china_panel_renders_one_block` and options cash absence tests.

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi pytest tests/test_macro_overview_ui.py::test_us_macro_panel_has_no_summary_block tests/test_equity_supply_ui.py -v`

Expected: FAIL because summary markup is still present.

- [ ] **Step 3: Render charts first**

US family panels write a `.board-panel.macro-panel` whose body is the chart list plus footnotes. Labor/growth panels do the same and still call `familyChartsHtml`. Do not paint `paintMacroOverviewChart` / `paintMacroLaborOverview` on these panels. Leave unused helpers unrouted if deletion is noisier.

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi pytest tests/test_macro_overview_ui.py tests/test_equity_supply_ui.py -v`

Expected: PASS.

---

### Task 5: Equity supply market combo charts

**Files:**
- Modify: `web/js/macro.js` (`loadAndPaintMacroFamily`, new combo painters)
- Modify: `web/i18n/*.json` chart titles and YoY legend keys
- Test: `tests/test_equity_supply_ui.py`

**Interfaces:**
- Produces: `yoyFromSeries(dates, values, lag) -> { dates, values }` with `null` when year-ago `<= 0` or missing
- Produces: market family paints four blocks in order: issuance combo, buyback/M&A combo, IPO combo, SEO combo
- Consumes: family cache charts `eq_gross`, `eq_retire_gross`, `eq_net`, `eq_buyback`, `eq_ma`, `eq_ipo`, `eq_seo`

- [ ] **Step 1: Write the failing tests**

```python
def test_market_family_combo_chart_contract():
    macro = (JS_DIR / "macro.js").read_text(encoding="utf-8")
    assert "yoyFromSeries" in macro
    assert "股权发行与注销" in (JS_DIR.parent / "i18n" / "zh-CN.json").read_text(encoding="utf-8")
    paint = macro.split("export async function loadAndPaintMacroFamily", 1)[1]
    assert "eq_gross" in paint and "eq_retire_gross" in paint and "eq_net" in paint
    assert "eq_buyback" in paint and "eq_ma" in paint
```

Keep YoY in JS. Add a source assert that `yoyFromSeries` writes `null` when year-ago is missing or `<= 0`. Assert the light-theme colors `#1d4ed8`, `#b45309`, `#0f766e`, `#15803d`, `#b91c1c` are used by the combo painters.

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi pytest tests/test_equity_supply_ui.py::test_market_family_combo_chart_contract -v`

Expected: FAIL, helpers/titles missing.

- [ ] **Step 3: Paint the four market charts**

Implement `yoyFromSeries`. Market family no longer paints seven independent bars.

Issuance combo: `eq_gross` line primary, `eq_retire_gross` line secondary, `eq_net` signed bars, one billions axis.

Buyback/M&A: grouped bars primary/secondary plus YoY lines on the right percent axis, lag 4.

IPO/SEO: primary bars plus secondary YoY line, lag 12.

Keep the EFA footnote. Range pills include `ALL`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi pytest tests/test_equity_supply_ui.py tests/test_i18n.py::test_i18n_files_share_keys -v`

Expected: PASS.

---

### Task 6: Company cash combos and issuance method

**Files:**
- Modify: `ingest/company_cash.py` (`fetch_sec_company_cash`, `fill_issuance_from_share_change`, Yahoo path, `refresh_company_cash`)
- Modify: `storage/company_cash_store.py` (`COLUMNS`)
- Modify: `metrics/build_company_cash_cache.py` (pass method through chart payload)
- Modify: `web/js/macro.js` (`paintCompanyCashCharts`, tooltips)
- Test: `tests/test_company_cash.py`
- Test: `tests/test_equity_supply_cache.py`
- Test: `tests/test_equity_supply_ui.py`

**Interfaces:**
- Produces: parquet column `issuance_method`
- Produces: family chart payload `issuance_method: list[str | None]` aligned to `net_share_issuance` dates
- Produces: company cash chart = OCF line primary, CapEx line secondary, gap signed bars
- Produces: issuance chart = signed bars + tertiary YoY line, lag 4
- Consumes: `yoyFromSeries` from Task 5

- [ ] **Step 1: Write the failing tests**

```python
def test_sec_net_method_recorded():
    facts = {"us-gaap": {"NetCommonStockIssuance": {"units": {"USD": [{
        "start": "2026-01-01", "end": "2026-03-31", "val": 1_000_000_000,
        "form": "10-Q", "filed": "2026-04-20",
    }]}}}}
    frame = fetch_sec_company_cash("TEST", facts=facts)
    assert frame.iloc[0]["issuance_method"] == "sec_net"

def test_share_price_method_recorded_on_fallback():
    ...
    assert out.loc[1, "issuance_method"] == "share_price"
```

Cache test: rebuilt GOOGL family JSON includes `issuance_method` on the issuance chart when parquet has the column.

UI test: `paintCompanyCashCharts` uses `type: "line"` for `ocf` and `capex`, signed bars for `gap`, and YoY on issuance.

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi pytest tests/test_company_cash.py tests/test_equity_supply_cache.py tests/test_equity_supply_ui.py -v`

Expected: FAIL on missing method column / line series.

- [ ] **Step 3: Record methods and paint company combos**

Set `issuance_method` at the point each quarter’s issuance value is chosen. Yahoo path uses `yahoo`. Share fallback uses `share_price`. Persist the column. Cache copies it onto the issuance chart. Tooltip prefers method labels; if the column is absent, show `sec` / `yahoo`.

SPCX with no issuance series stays empty.

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi pytest tests/test_company_cash.py tests/test_equity_supply_cache.py tests/test_equity_supply_ui.py tests/test_macro_refresh_supply.py -v`

Expected: PASS.

---

### Task 7: Docs and browser check

**Files:**
- Modify: `README.md` macro nav, ranges, refresh, history sentences
- Modify: `docs/data_ingest/CURRENT.md` macro floor and `--force-full --all`
- Test: existing focused pytest set

**Interfaces:**
- Consumes: all prior task hashes, ranges, and refresh rules
- Produces: README/CURRENT text matching the spec

- [ ] **Step 1: Update docs**

README: five macro chips; combined labor/growth; chart-first US panels; `ALL`; market/company chart descriptions; empty-store vs incremental vs `--force-full --all`.

CURRENT.md: macro full-window floor is `1939-01-01`, not `backfill_years`. Existing files stay incremental. History lengthening on an already-seeded store is `python -m jobs.macro_refresh --force-full --all`.

- [ ] **Step 2: Run the focused suite**

Run: `conda run -n web4_vi pytest tests/test_macro_overview_ui.py tests/test_macro_overview_search.py tests/test_macro_stack_ui.py tests/test_equity_supply_ui.py tests/test_equity_supply_cache.py tests/test_equity_supply_search.py tests/test_company_cash.py tests/test_macro_store.py tests/test_macro_refresh_supply.py tests/test_i18n.py::test_i18n_files_share_keys -v`

Expected: PASS.

- [ ] **Step 3: Browser-check the confirmed surfaces**

Open `http://127.0.0.1:8080/#/macro` and confirm equal card widths, one 就业和增长 group, two cards. Open `#/macro/inflation/cpi` and confirm no summary. Open `#/macro/labor/growth` and `#/macro/growth/growth`. Open `#/macro/supply/market` and `#/macro/supply/GOOGL` and confirm the new charts, YoY, and `ALL`. Open `#/macro/cn/margin` and confirm the history table remains. Search `Labor` and `就业`. Confirm `#/options/GOOGL` still has no cash charts.

Do not run `--force-full --all` unless the user asks; `ALL` on the current machine may still show ~20 years.

---

## Self-review notes

- Spec hashes, aliases, card width, search split, combined refresh, summary removal, four market charts, two company charts, YoY gaps, `ALL`, empty-store seed, and China/options non-goals each map to a task.
- Builder leftovers from the spec are pinned here: `.macro-overview` `auto-fill` grid, `issuance_method`, frontend `yoyFromSeries`, `1939-01-01` floor, labor/growth panel refresh covering both series.
- No task asks the implementer to invent hash or search destinations.
