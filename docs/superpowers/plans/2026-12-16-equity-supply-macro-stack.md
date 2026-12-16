# Equity Supply and Macro Stack Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add **Equity supply** as a peer macro tab with market and company families, and turn `#/macro` into a **Macro stack** that defaults to rates and includes China pills.

**Architecture:** EFA CSV ingest writes market-flow parquet through the existing macro store. SEC companyfacts (Yahoo fallback) write per-ticker discrete-quarter cash parquet. Macro cache grows a `supply` tab. The frontend replaces the macro hub with one stacked page; equity-supply families switch like rates. Options detail pages stay unchanged.

**Tech Stack:** Python 3, existing httpx/pandas/parquet macro ingest, FastAPI macro routes, vanilla JS + ECharts, pytest.

**Spec:** `docs/superpowers/specs/2026-12-16-equity-supply-macro-stack-design.md`

## Global Constraints

- Tab id `supply`; zh-CN tab name `股权供应`; en `Equity supply`. Do not use 「股票供应」 as the tab name. Do not use 「自有现金流」.
- Families: `market` then `USAR`, `MP`, `RKLB`, `SPCX`, `TSLA`, `GOOGL`, `AAPL`, `IBM`, `AMZN`. No SPY, QQQ, GS.
- Market units: billions USD, EFA quarterly/monthly flows, not SAAR.
- FRED `BOGZ1FA103164155Q` fallback is `eq_net` only; convert SAAR millions → quarterly billions with `value / 4 / 1000`.
- Company charts: billions USD; discrete fiscal quarters; x = fiscal period end; CapEx plotted positive; gap = OCF − CapEx.
- Company family two charts: grouped OCF/CapEx/gap bars; net-share-issuance bars.
- Range: shared `macroSelectedRange`, default `3Y`.
- Refresh: macro lane only. Options price refresh must not fetch company cash. Rebuild mode must not call EFA/SEC/Yahoo.
- i18n: update `en`, `zh-CN`, `zh-TW`, `ja`, `ko` together.
- Glossary terms: **Equity supply**, **Equity supply market family**, **Equity supply company family**, **Macro stack**, **Operating cash flow**, **Capital expenditure**, **Cash-flow gap**, **Net share issuance**.
- Do not commit unless the user asks.

## Review Focus

- EFA CSV header whitespace (`"    Retirements, Repurchases"`) still maps to `eq_buyback`.
- FRED SAAR fallback for `eq_net` is converted before it can mix with EFA quarterly billions.
- 10-Q YTD cash flow is never plotted as a discrete Q2/Q3/Q4 bar.
- AMZN CapEx still appears after the tag switch to `PaymentsToAcquireProductiveAssets`.
- Search `GOOGL` returns both a macro hit (`#/macro/supply/GOOGL`) and an options hit (`#/options/GOOGL`).

---

### Task 1: EFA ingest and FRED net-issuance fallback

**Files:**
- Create: `ingest/macro_efa.py`
- Create: `tests/test_macro_efa.py`
- Modify: `ingest/macro_orchestrator.py` (`fetch_one_provider`)
- Test: `tests/test_macro_efa.py`

**Interfaces:**
- Produces: `fetch_efa_series(symbol: str, start: str, *, client=None) -> pd.DataFrame` with columns `date`, `value`, `source`. Symbols: `eq_net`, `eq_gross`, `eq_retire_gross`, `eq_buyback`, `eq_ma`, `eq_ipo`, `eq_seo`.
- Produces: `fred_saar_millions_to_quarterly_billions(value: float) -> float` = `value / 4 / 1000`.
- Provider name: `efa`.

- [ ] **Step 1: Write the failing test**

```python
def test_efa_quarterly_csv_maps_stripped_headers_and_dates():
    csv = (
        '"Date","Issuance, Net","Issuance, Gross","Retirement, Gross",'
        '"    Retirements, Repurchases","    Retirements, Mergers and Acquisitions"\n'
        '"2026:Q2"," 151.95"," 501.85"," 349.90"," 216.40"," 133.50"\n'
    )
    frame = parse_efa_quarterly_csv(csv)
    row = frame.loc[frame["date"] == "2026-06-30"].iloc[0]
    assert row["eq_net"] == 151.95
    assert row["eq_buyback"] == 216.40

def test_fred_saar_millions_to_quarterly_billions():
    assert fred_saar_millions_to_quarterly_billions(-657928) == -164.482
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_macro_efa.py -v`  
Expected: FAIL, import or function missing.

- [ ] **Step 3: Implement parsers and `fetch_efa_series`**

Quarter labels `YYYY:Qn` map to quarter-end dates. Monthly EFA dates stay month-end. Strip column names before matching. `fetch_one_provider("efa", symbol, start)` returns that column as `date/value/source=efa`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi pytest tests/test_macro_efa.py -v`  
Expected: PASS

---

### Task 2: Discrete-quarter cash reconstruction and SEC company facts

**Files:**
- Create: `ingest/company_cash.py`
- Create: `tests/test_company_cash.py`
- Test: `tests/test_company_cash.py`

**Interfaces:**
- Produces: `COMPANY_FAMILY_TICKERS = ("USAR","MP","RKLB","SPCX","TSLA","GOOGL","AAPL","IBM","AMZN")`
- Produces: `discrete_quarters_from_ytd(points: list[YtdPoint]) -> list[QuarterPoint]`
- Produces: `fetch_sec_company_cash(ticker: str) -> CompanyCashFrame` with columns `period_end`, `ocf`, `capex`, `gap`, `net_share_issuance`, `source="sec"`
- CapEx preference: `PaymentsToAcquirePropertyPlantAndEquipment`, then `PaymentsToAcquireProductiveAssets`. Values stored as positive spend. `gap = ocf - capex`. Billions = USD / 1e9.

- [ ] **Step 1: Write the failing test**

```python
def test_discrete_quarters_from_ytd_apple_style():
    points = [
        YtdPoint(end="2024-12-28", days=90, value=29.935),
        YtdPoint(end="2025-03-29", days=181, value=53.887),
        YtdPoint(end="2025-06-28", days=272, value=81.754),
        YtdPoint(end="2025-09-27", days=363, value=111.482),
    ]
    out = discrete_quarters_from_ytd(points)
    assert [round(p.value, 3) for p in out] == [29.935, 23.952, 27.867, 29.728]

def test_ytd_q3_is_not_emitted_as_discrete():
    points = [YtdPoint(end="2025-06-28", days=272, value=81.754)]
    assert discrete_quarters_from_ytd(points) == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_company_cash.py -v`  
Expected: FAIL

- [ ] **Step 3: Implement YTD reconstruction and SEC fetch**

Keep 10-K/10-Q facts, latest `filed` per `(start,end)`. Duration buckets: ~90 / ~181 / ~272 / ~363 days, allowing 52/53-week years. User-Agent required. CIK from `https://www.sec.gov/files/company_tickers.json`.

Net share issuance: use `Net Common Stock Issuance` when present; else issuance minus repurchase payments. If still missing, leave NaN for Task 3 fallback.

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi pytest tests/test_company_cash.py -v`  
Expected: PASS

---

### Task 3: Yahoo fallback and share-count issuance fallback

**Files:**
- Modify: `ingest/company_cash.py`
- Modify: `tests/test_company_cash.py`
- Create: `storage/company_cash_store.py` (parquet under `data/parquet/company_cash/{TICKER}.parquet`)

**Interfaces:**
- Produces: `refresh_company_cash(ticker: str, data_dir: Path) -> CompanyCashFrame`
- Order: SEC discrete frame; if SEC empty, Yahoo quarterly cashflow discrete values already (Yahoo reports discrete quarters). Yahoo `source="yahoo"`.
- If `net_share_issuance` is NaN and shares outstanding exist: `delta_shares * period_end_close / 1e9`.

- [ ] **Step 1: Write the failing test**

```python
def test_share_count_fallback_fills_missing_dollar_issuance():
    frame = pd.DataFrame({
        "period_end": ["2026-03-31", "2026-06-30"],
        "shares": [10_000_000_000, 10_200_000_000],
        "close": [100.0, 110.0],
        "net_share_issuance": [None, None],
    })
    out = fill_issuance_from_share_change(frame)
    assert out.loc[1, "net_share_issuance"] == 0.2 * 110.0  # 0.2bn shares * $110 / wait: 200e6 * 110 / 1e9 = 22.0
```

Use exact arithmetic in the test: `delta_shares=200_000_000`, `close=110` → `22.0` billions.

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_company_cash.py::test_share_count_fallback_fills_missing_dollar_issuance -v`  
Expected: FAIL

- [ ] **Step 3: Implement fallback helpers and parquet upsert**

Do not call Yahoo when SEC returned a non-empty OCF series. Persist `source` per row or per file.

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi pytest tests/test_company_cash.py -v`  
Expected: PASS

---

### Task 4: Macro catalog, cache, and summary group

**Files:**
- Modify: `config/macro.json`
- Modify: `metrics/build_macro_cache.py` (`TAB_ORDER`)
- Modify: `tests/test_macro_config.py` (or create if missing)
- Create: `metrics/build_company_cash_cache.py`
- Modify: `api/macro_routes.py` if family payload needs company charts
- Test: `tests/test_macro_config.py`, `tests/test_equity_supply_cache.py`

**Interfaces:**
- `TAB_ORDER = ("rates", "inflation", "labor", "growth", "supply")`
- Market family id `market`, `tab="supply"`, `show_subtabs=true`, charts = the seven EFA indicators.
- Company families: id = ticker, `tab="supply"`, charts point at company-cash cache, not `macro.json` FRED raws.
- `GET /api/macro/families/{id}` returns company charts for ticker families: `ocf`, `capex`, `gap`, `net_share_issuance`, plus `source` and footnote keys.
- Summary group `supply` primary latest = `eq_net`.

- [ ] **Step 1: Write the failing test**

```python
def test_macro_config_has_supply_market_family():
    cfg = load_macro()
    fam = next(f for f in cfg.families if f.id == "market")
    assert fam.tab == "supply"
    assert fam.show_subtabs is True

def test_supply_summary_group_order_after_growth(tmp_path):
    rebuild_macro_summary(...)
    ids = [g["id"] for g in payload["groups"] if g["id"] != "cn"]
    assert ids[-1] == "supply" or ids == ["rates", "inflation", "labor", "growth", "supply"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi pytest tests/test_macro_config.py tests/test_equity_supply_cache.py -v`  
Expected: FAIL

- [ ] **Step 3: Add raw_series/indicators/families and cache writers**

EFA raw ids match series ids. Frequency quarterly except `eq_ipo`/`eq_seo` monthly. Company families may be synthesized in cache rather than listed as FRED indicators; they must still appear in summary `families` for pills and search.

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi pytest tests/test_macro_config.py tests/test_equity_supply_cache.py -v`  
Expected: PASS

---

### Task 5: Macro refresh includes supply and company cash

**Files:**
- Modify: `api/macro_refresh_service.py` (`MACRO_TABS` add `supply`)
- Modify: `api/macro_routes.py` (`macro_tabs` tuple)
- Modify: `ingest/macro_orchestrator.py` (`refresh_macro_tab` / `refresh_all_macro` call company cash refresh when tab is `supply` or all)
- Modify: `api/refresh_mode.py` usage so Rebuild skips EFA/SEC/Yahoo
- Test: `tests/test_macro_refresh_supply.py`

**Interfaces:**
- Header macro refresh (`tab is None`) refreshes non-daily US series including supply, then nine tickers, then China.
- `POST /api/macro/refresh` `{tab:"supply"}` refreshes EFA + nine tickers only.
- Options prices job must not import `refresh_company_cash`.

- [ ] **Step 1: Write the failing test**

```python
def test_macro_tabs_include_supply():
    from api.macro_refresh_service import MACRO_TABS
    assert "supply" in MACRO_TABS

def test_rebuild_mode_does_not_fetch_efa(monkeypatch):
    called = {"efa": False}
    monkeypatch.setattr("ingest.macro_efa.fetch_efa_series", lambda *a, **k: called.__setitem__("efa", True))
    # run rebuild path
    assert called["efa"] is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_macro_refresh_supply.py -v`  
Expected: FAIL

- [ ] **Step 3: Wire refresh and cache rebuild for supply**

Respect existing cancel/status. Stamp `macro:supply`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi pytest tests/test_macro_refresh_supply.py -v`  
Expected: PASS

---

### Task 6: Macro stack routing and section shell

**Files:**
- Modify: `web/js/state.js` (`MACRO_TABS` insert `supply` before `cn`)
- Modify: `web/js/core.js` (`parseHash`, `renderTabs`, drop hub 「综合」 on macro stack)
- Modify: `web/js/app.js` (render stack for `macro-hub`, `macro-overview`, `macro`, `macro-cn`)
- Modify: `web/js/overview.js` (replace `renderMacroHub` card grid with stack entry, or move stack into `macro.js`)
- Modify: `web/js/macro.js`
- Modify: `web/js/cnMacro.js` so China can render as a stack section
- Test: `tests/test_i18n.py` / new `tests/test_macro_stack_ui.py` string asserts

**Interfaces:**
- `#/macro` → stack, scroll `#macro-section-rates`
- `#/macro/supply` → stack, scroll `#macro-section-supply`, family `market`
- `#/macro/supply/GOOGL` → same, family `GOOGL`
- `#/macro/cn` → stack, scroll China section
- Chips: rates, inflation, labor, growth, supply, cn. No overview chip.
- Family pills remain for rates, inflation, supply.

- [ ] **Step 1: Write the failing test**

```python
def test_parse_macro_root_is_stack_not_hub_cards():
    core = (JS_DIR / "core.js").read_text(encoding="utf-8")
    assert "macro-hub" not in core or "renderMacroStack" in (JS_DIR / "macro.js").read_text(encoding="utf-8")

def test_macro_tabs_js_order():
    state = (JS_DIR / "state.js").read_text(encoding="utf-8")
    assert 'MACRO_TABS = ["rates", "inflation", "labor", "growth", "supply", "cn"]' in state
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_macro_stack_ui.py -v`  
Expected: FAIL

- [ ] **Step 3: Implement stack renderer**

Reuse existing `renderMacroTable` / `renderMacroStackTab` / `renderCnMacro` bodies inside section wrappers. Default hash with no family on rates uses first non-missing family (`us_yields`). Supply default family `market`. Scroll after paint, same idea as `renderBoardOverview`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi pytest tests/test_macro_stack_ui.py tests/test_i18n.py -v`  
Expected: PASS after i18n keys from Task 8 if those tests require keys; otherwise land i18n keys needed for this task here.

---

### Task 7: Equity supply charts

**Files:**
- Modify: `web/js/macro.js`
- Modify: `web/css` only if bar charts need existing chart classes
- Test: `tests/test_equity_supply_ui.py`

**Interfaces:**
- Market family paints one bar chart per EFA series using `macroSelectedRange`.
- Company family paints grouped bars (`ocf`, `capex`, `gap`) then net-issuance bars.
- Signed series use existing up/down bar colors.
- Footnotes from Task 4 payload `source`.

- [ ] **Step 1: Write the failing test**

```python
def test_company_family_renderer_mentions_two_charts():
    macro = (JS_DIR / "macro.js").read_text(encoding="utf-8")
    assert "net_share_issuance" in macro
    assert "cash-flow-gap" in macro or "gap" in macro
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_equity_supply_ui.py -v`  
Expected: FAIL

- [ ] **Step 3: Implement painters**

Do not add cash charts to `web/js/options.js`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi pytest tests/test_equity_supply_ui.py -v`  
Expected: PASS

---

### Task 8: Search, home card, mega, i18n, options regression

**Files:**
- Modify: `api/routes.py` search family hrefs for supply families → `#/macro/supply/{family}`
- Modify: `api/search.py` if needed so ticker query matches company family id
- Modify: `web/js/home.js` add net-issuance card
- Modify: `web/js/core.js` mega already maps `MACRO_TABS`
- Modify: `web/i18n/en.json`, `zh-CN.json`, `zh-TW.json`, `ja.json`, `ko.json`
- Modify: `tests/test_i18n.py`
- Create: `tests/test_equity_supply_search.py`
- Assert: `web/js/options.js` still has no `net_share_issuance` / company cash section

**Interfaces:**
- Home card href `#/macro/supply/market`, latest/previous/as_of from `eq_net`.
- i18n keys: `tabs.supply`, `macro.families.market`, indicator names, footnotes.

- [ ] **Step 1: Write the failing tests**

```python
def test_search_googl_returns_macro_and_options(client):
    body = client.get("/api/search", params={"q": "GOOGL"}).json()
    hrefs = [hit["href"] for hit in body.get("macro", []) + body.get("options", [])]
    assert "#/macro/supply/GOOGL" in hrefs
    assert "#/options/GOOGL" in hrefs

def test_options_js_has_no_company_cash_panel():
    text = (JS_DIR / "options.js").read_text(encoding="utf-8")
    assert "net_share_issuance" not in text
```

Adapt to the actual search response shape (`search_board`).

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi pytest tests/test_equity_supply_search.py tests/test_i18n.py -v`  
Expected: FAIL

- [ ] **Step 3: Implement search hrefs, home card, i18n**

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi pytest tests/test_equity_supply_search.py tests/test_i18n.py tests/test_macro_stack_ui.py -v`  
Expected: PASS

---

### Task 9: Docs snapshot and README

**Files:**
- Modify: `README.md` macro tab list and routes
- Modify: `docs/data_ingest/CURRENT.md` add EFA + company cash sources
- Modify: `GLOSSARY.md` only if a term drifted during implementation

- [ ] **Step 1: Update README and CURRENT.md to match landed behavior**

- [ ] **Step 2: Run the focused pytest set**

Run: `conda run -n web4_vi pytest tests/test_macro_efa.py tests/test_company_cash.py tests/test_equity_supply_cache.py tests/test_macro_refresh_supply.py tests/test_macro_stack_ui.py tests/test_equity_supply_ui.py tests/test_equity_supply_search.py tests/test_i18n.py -v`  
Expected: PASS

- [ ] **Step 3: Browser check**

Open `http://127.0.0.1:8080/#/macro`: stack, rates first, chips include 股权供应, China pills visible after scroll. Open `#/macro/supply/GOOGL`: two charts or empty/footnote if cache empty. Open `#/options/GOOGL`: no cash charts. Search GOOGL: both groups.

---

## Self-review notes

- Spec routing, families, sources, refresh, search, home, mega, i18n, and non-goals each map to Tasks 1–9.
- Review Focus items have tests in Tasks 1, 2, and 8.
- Commit steps omitted from execution until the user asks.
