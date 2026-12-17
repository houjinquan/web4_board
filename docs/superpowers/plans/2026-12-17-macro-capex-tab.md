# Macro Capital-Expenditure Tab Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a peer **资本开支** macro tab for six companies’ actual capex, company guidance, and S&P forecasts, and add META / MSFT / ORCL to **股权供应** with historical cash charts only.

**Architecture:** Keep overview → family-panel routing. Equity supply company families stay ticker ids and the two historical charts. Capex families use distinct cache ids (`six`, `capex_AMZN`, …) so GOOGL/AMZN/SPCX do not overwrite supply family JSON. Annual actuals, remainders, and forecast stacks are built in Python from company-cash parquet plus two manual JSON tables. Capex UI range is stored separately and defaults to `10Y`.

**Tech Stack:** Vanilla JS + ECharts, FastAPI macro cache/search/refresh, pandas parquet, pytest, local board `http://127.0.0.1:8080`.

**Spec:** `docs/superpowers/specs/2026-12-17-macro-capex-tab-design.md`

## Global Constraints

- Visible overview tabs: `rates`, `inflation`, `labor`, `supply`, `capex`, `cn`. Labels: 资本开支 / Capex.
- `#/macro/capex` stays on the overview. `#/macro/capex/six` is the compare panel. `#/macro/capex/{TICKER}` is a company panel for `AMZN GOOGL META MSFT ORCL SPCX`. Do not auto-open a family from `#/macro/capex`.
- Options chips stay `SPY QQQ USAR MP RKLB SPCX TSLA GOOGL AAPL IBM GS AMZN`. META / MSFT / ORCL do not become options chips or options search hits.
- Equity supply company families, in order: `USAR MP RKLB SPCX TSLA GOOGL AAPL IBM AMZN META MSFT ORCL`. Charts stay OCF/CapEx/gap plus net share issuance. No guidance or 2030 charts.
- Capex panel chips, in order: `six AMZN GOOGL META MSFT ORCL SPCX`. Company panels copy the cash combo and add the annual actual/guidance chart. No net share issuance.
- Units are billions USD. Actual capex stays a positive outflow. Range midpoint for ranges; about-figures use the stated point. Remainder is `max(0, midpoint - actual)`. If actual exceeds midpoint, remainder is 0.
- Compare chart years after the current calendar year use S&P forecast only. Current-year remainder only when that company has a calendar-year dollar guide. ORCL fiscal-year guidance and SPCX quarterly guidance do not create a compare-chart remainder. Missing YTD omits both actual and remainder.
- Capex range pills: `1M 3M 6M 1Y 3Y 5Y 10Y 20Y ALL`. Default `10Y`, stored as `capexSelectedRange`. Do not write `10Y` into `macroSelectedRange`.
- i18n: update `en`, `zh-CN`, `zh-TW`, `ja`, `ko` together. Do not label S&P bars as 指引. Do not use 「股票供应」 or 「自有现金流」.
- Tests: `conda run -n web4_vi pytest ...`
- Do not commit unless the user asks.

## File Structure

- `ingest/company_cash.py`: twelve supply tickers and six capex tickers.
- `config/capex_guidance.json`, `config/capex_forecast.json`: sourced manual tables.
- `ingest/capex_tables.py`: load and validate those tables.
- `metrics/capex_annual.py`: period sums, remainder, year completeness, compare/company annual payloads.
- `metrics/build_capex_cache.py`: `six` and company capex family cache.
- `metrics/build_macro_cache.py`: tab order, summary groups, dual cache rebuild after cash writes.
- `ingest/macro_orchestrator.py`, `api/macro_refresh_service.py`, `api/macro_routes.py`: capex tab refresh, twelve vs six cash walks, same-day table reload.
- `api/schemas.py`, `api/routes.py`: optional `capex_panel`, search hrefs and aliases.
- `scripts/sync_to_aliyun.py`: twelve parquet files and capex family JSON.
- `web/js/state.js`, `core.js`, `overview.js`, `app.js`, `macro.js`: tab, chips, range, fetch, charts.
- `web/i18n/*.json`, `README.md`, `docs/data_ingest/CURRENT.md`.

## Review Focus

- `GET /api/macro/families/GOOGL` still returns the Equity supply family; Capex GOOGL is `capex_GOOGL`. A shared filename would make one tab paint the other tab’s charts.
- In calendar 2027, the compare chart treats 2027 as current actual / remainder and starts S&P forecast at 2028. Hard-coding 2027–2030 as forecast after 2026 ends would hide 2027 actuals.
- Capex 「刷新本 tab」 on a same-day stamp still reloads guidance/forecast tables. Skipping the whole job would hide an operator table edit until tomorrow.
- META search returns `#/macro/supply/META` and `#/macro/capex/META`, never `#/options/META`.
- Opening a capex panel with default `10Y` leaves Equity supply `macroSelectedRange` at its previous value, including `3Y`.

---

### Task 1: Ticker universes

**Files:**
- Modify: `ingest/company_cash.py`
- Modify: `tests/test_macro_refresh_supply.py`
- Test: `tests/test_company_cash.py`

**Interfaces:**
- Produces: `COMPANY_FAMILY_TICKERS = ("USAR", "MP", "RKLB", "SPCX", "TSLA", "GOOGL", "AAPL", "IBM", "AMZN", "META", "MSFT", "ORCL")`
- Produces: `CAPEX_TAB_TICKERS = ("AMZN", "GOOGL", "META", "MSFT", "ORCL", "SPCX")`
- Produces: `capex_cache_id(family_id: str) -> str` returning `"six"` for `"six"` and `f"capex_{family_id}"` for a capex ticker

- [ ] **Step 1: Write the failing test**

```python
from ingest.company_cash import CAPEX_TAB_TICKERS, COMPANY_FAMILY_TICKERS, capex_cache_id

def test_supply_and_capex_universes():
    assert COMPANY_FAMILY_TICKERS[-3:] == ("META", "MSFT", "ORCL")
    assert len(COMPANY_FAMILY_TICKERS) == 12
    assert CAPEX_TAB_TICKERS == ("AMZN", "GOOGL", "META", "MSFT", "ORCL", "SPCX")
    assert capex_cache_id("six") == "six"
    assert capex_cache_id("AMZN") == "capex_AMZN"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_company_cash.py::test_supply_and_capex_universes -v`  
Expected: FAIL with import or assertion error

- [ ] **Step 3: Add the tuples and `capex_cache_id` in `ingest/company_cash.py`**

- [ ] **Step 4: Update `tests/test_macro_refresh_supply.py` cash-order assertions from 9 to 12 once Task 4 lands; for now only land the universe test**

- [ ] **Step 5: Run test to verify it passes**

Run: `conda run -n web4_vi pytest tests/test_company_cash.py::test_supply_and_capex_universes -v`  
Expected: PASS

---

### Task 2: Manual tables and annual math

**Files:**
- Create: `config/capex_guidance.json`
- Create: `config/capex_forecast.json`
- Create: `ingest/capex_tables.py`
- Create: `metrics/capex_annual.py`
- Test: `tests/test_capex_annual.py`

**Interfaces:**
- Consumes: `CAPEX_TAB_TICKERS`
- Produces: `load_capex_guidance(config_dir: Path | None = None) -> list[dict]`
- Produces: `load_capex_forecast(config_dir: Path | None = None) -> dict`
- Produces: `guidance_midpoint(row: dict) -> float`
- Produces: `sum_capex_in_period(frame, start: str, end: str) -> float | None`
- Produces: `guidance_remainder(actual: float | None, midpoint: float) -> float | None`
- Produces: `calendar_year_complete(frame, year: int) -> bool`
- Produces: `build_compare_panel(frames: dict[str, DataFrame], guidance: list[dict], forecast: dict, *, current_year: int) -> dict`
- Produces: `build_company_annual_panel(ticker: str, frame, guidance: list[dict], *, current_year: int) -> dict`
- Guidance row fields: `ticker`, `period_start`, `period_end`, `period_label`, `low`, `high`, `point`, `unit`, `basis`, `source`, `source_date`, `as_of`
- Forecast file fields: `source`, `source_url`, `source_date`, `unit`, `years` mapping year → ticker → billions

Seed `config/capex_guidance.json` with the spec §7.2 rows. Periods:

- AMZN / GOOGL / META / MSFT: `2026-01-01` to `2026-12-31`, calendar-year
- ORCL: `2026-06-01` to `2027-05-31`, fiscal-year
- SPCX: `2026-10-01` to `2026-12-31`, quarterly

Seed points/ranges: AMZN point `220`; GOOGL `195`/`205`; META `135`/`145`; MSFT point `170`; ORCL `90`/`95`; SPCX `35`/`40`.

Seed `config/capex_forecast.json` with spec §7.3, `source_url` `https://www.spglobal.com/en/research-insights/articles/ai-and-the-new-economics-of-innovation`, `source_date` `2026-12-03`. Include 2027–2030 only.

`sum_capex_in_period` sums disclosed `capex` whose `period_end` is inside `[start, end]`. Empty → `None`. Do not month-weight.

`guidance_remainder(None, midpoint)` returns `None`. Otherwise `max(0.0, midpoint - actual)`.

`calendar_year_complete`: true when the ticker has a disclosed `period_end` in that year on or after the latest month-day that ticker used as a year-end `period_end` in earlier stored years. If no earlier year exists, true only when a `period_end` in that year falls in December.

`build_compare_panel` years: every completed calendar year present in any of the six frames, plus the current year, plus forecast years `> current_year` from the forecast table. Stack order `AMZN GOOGL META MSFT ORCL SPCX`. Current-year remainder only for calendar-year guides. ORCL and SPCX current-year remainder stay `None`. No S&P values on completed or current years.

- [ ] **Step 1: Write the failing tests**

```python
import pandas as pd
from metrics.capex_annual import (
    build_compare_panel,
    build_company_annual_panel,
    guidance_remainder,
    sum_capex_in_period,
)

def _frame(rows):
    return pd.DataFrame(rows, columns=["period_end", "capex"])

def test_sum_uses_period_end_inside_window():
    frame = _frame([("2026-03-31", 10.0), ("2026-06-30", 20.0), ("2025-12-31", 9.0)])
    assert sum_capex_in_period(frame, "2026-01-01", "2026-12-31") == 30.0

def test_remainder_floors_at_zero_and_skips_missing_actual():
    assert guidance_remainder(None, 220.0) is None
    assert guidance_remainder(230.0, 220.0) == 0.0
    assert guidance_remainder(100.0, 220.0) == 120.0

def test_compare_2026_remainder_only_for_calendar_guides():
    frames = {t: _frame([("2026-03-31", 10.0), ("2026-06-30", 10.0)]) for t in ("AMZN", "GOOGL", "META", "MSFT", "ORCL", "SPCX")}
    guidance = [
        {"ticker": "AMZN", "period_start": "2026-01-01", "period_end": "2026-12-31", "point": 220.0, "low": None, "high": None},
        {"ticker": "ORCL", "period_start": "2026-06-01", "period_end": "2027-05-31", "point": None, "low": 90.0, "high": 95.0},
        {"ticker": "SPCX", "period_start": "2026-10-01", "period_end": "2026-12-31", "point": None, "low": 35.0, "high": 40.0},
    ]
    forecast = {"years": {"2027": {"AMZN": 318.4, "GOOGL": 352.0, "META": 225.3, "MSFT": 222.6, "ORCL": 97.5, "SPCX": 245.2}}}
    panel = build_compare_panel(frames, guidance, forecast, current_year=2026)
    year = panel["years"].index("2026")
    assert panel["remainder"]["AMZN"][year] == 200.0
    assert panel["remainder"]["ORCL"][year] is None
    assert panel["remainder"]["SPCX"][year] is None
    assert "2027" in panel["years"]
    assert panel["forecast"]["AMZN"][panel["years"].index("2027")] == 318.4

def test_compare_treats_2027_as_current_when_year_is_2027():
    frames = {t: _frame([("2027-03-31", 11.0)]) for t in ("AMZN", "GOOGL", "META", "MSFT", "ORCL", "SPCX")}
    forecast = {"years": {"2027": {"AMZN": 318.4}, "2028": {"AMZN": 340.7}}}
    panel = build_compare_panel(frames, [], forecast, current_year=2027)
    assert panel["actual"]["AMZN"][panel["years"].index("2027")] == 11.0
    assert panel["forecast"]["AMZN"][panel["years"].index("2027")] is None
    assert panel["forecast"]["AMZN"][panel["years"].index("2028")] == 340.7

def test_orcl_company_panel_uses_fy_window():
    frame = _frame([("2026-08-31", 20.0), ("2026-11-30", 25.0), ("2026-02-28", 8.0)])
    guidance = [{"ticker": "ORCL", "period_start": "2026-06-01", "period_end": "2027-05-31", "low": 90.0, "high": 95.0, "point": None}]
    panel = build_company_annual_panel("ORCL", frame, guidance, current_year=2026)
    current = next(row for row in panel["periods"] if row["current"])
    assert current["actual"] == 45.0
    assert current["remainder"] == 47.5
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi pytest tests/test_capex_annual.py -v`  
Expected: FAIL with module not found

- [ ] **Step 3: Write the JSON seeds, `ingest/capex_tables.py`, and `metrics/capex_annual.py`**

`guidance_midpoint`: if `low` and `high` are both set, return `(low + high) / 2`; else return `point`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi pytest tests/test_capex_annual.py -v`  
Expected: PASS

---

### Task 3: Capex and supply family cache

**Files:**
- Create: `metrics/build_capex_cache.py`
- Modify: `metrics/build_macro_cache.py`
- Modify: `metrics/build_company_cash_cache.py` only if supply chart set would otherwise change
- Modify: `api/schemas.py`
- Test: `tests/test_capex_cache.py`
- Test: `tests/test_equity_supply_cache.py`

**Interfaces:**
- Consumes: Task 1 universes, Task 2 builders
- Produces: `rebuild_capex_family(family_id: str, data_dir: Path, *, current_year: int | None = None) -> dict`
- Produces: capex family payload `id` = route family id (`six` or ticker), `cache_id` = `capex_cache_id(id)`, `tab` = `"capex"`
- Produces: company capex `charts` = `ocf`, `capex`, `gap` only; `primary_series_id` = `"capex"`; `latest`/`previous`/`as_of` from latest two disclosed quarterly capex values
- Produces: `six` summary `latest`/`previous` = latest completed calendar-year six-company actual sum and the prior completed year
- Produces: `capex_panel` on every capex family
- Modify: `TAB_ORDER = ("rates", "inflation", "labor", "growth", "supply", "capex")`
- Modify: `rebuild_macro_family` resolves capex ids through `rebuild_capex_family`
- Modify: `write_macro_family` writes `cache/macro/families/{payload["cache_id"] or payload["id"]}.json`
- Modify: after supply or capex tab rebuild, rebuild both supply company families and capex families
- Modify: `MacroFamilyDetailResponse` add `cache_id: str = ""` and `capex_panel: dict | None = None`

Supply `rebuild_company_family` keeps `tab: "supply"` and the four existing charts, including `net_share_issuance`.

- [ ] **Step 1: Write the failing tests**

```python
from metrics.build_capex_cache import rebuild_capex_family
from metrics.build_company_cash_cache import rebuild_company_family
from metrics.build_macro_cache import rebuild_all_macro_cache
from storage.company_cash_store import write_company_cash
import pandas as pd

def _cash(ticker, tmp_path):
    write_company_cash(
        ticker,
        pd.DataFrame({
            "period_end": ["2025-12-31", "2026-03-31", "2026-06-30"],
            "ocf": [40.0, 41.0, 42.0],
            "capex": [30.0, 35.0, 44.0],
            "gap": [10.0, 6.0, -2.0],
            "net_share_issuance": [1.0, 2.0, 3.0],
            "source": ["sec", "sec", "sec"],
        }),
        tmp_path,
    )

def test_supply_googl_and_capex_googl_do_not_share_cache_id(tmp_path):
    _cash("GOOGL", tmp_path)
    supply = rebuild_company_family("GOOGL", tmp_path)
    capex = rebuild_capex_family("GOOGL", tmp_path, current_year=2026)
    assert supply["id"] == "GOOGL"
    assert supply["tab"] == "supply"
    assert {c["series_id"] for c in supply["charts"]} == {"ocf", "capex", "gap", "net_share_issuance"}
    assert capex["id"] == "GOOGL"
    assert capex["cache_id"] == "capex_GOOGL"
    assert capex["tab"] == "capex"
    assert {c["series_id"] for c in capex["charts"]} == {"ocf", "capex", "gap"}
    assert "net_share_issuance" not in {c["series_id"] for c in capex["charts"]}
    assert capex["capex_panel"]["kind"] == "company_annual"

def test_summary_inserts_capex_between_supply_and_cn(tmp_path):
    payload = rebuild_all_macro_cache(tmp_path)
    ids = [g["id"] for g in payload["groups"] if g["id"] != "cn"]
    assert ids == ["rates", "inflation", "labor", "growth", "supply", "capex"]
    capex = next(g for g in payload["groups"] if g["id"] == "capex")
    assert [f["id"] for f in capex["families"]] == ["six", "AMZN", "GOOGL", "META", "MSFT", "ORCL", "SPCX"]
    supply = next(g for g in payload["groups"] if g["id"] == "supply")
    assert [f["id"] for f in supply["families"] if f["id"] != "market"][-3:] == ["META", "MSFT", "ORCL"]
```

Also change `tests/test_equity_supply_cache.py::test_supply_summary_group_order_after_growth` expected ids to include `"capex"` after `"supply"`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi pytest tests/test_capex_cache.py tests/test_equity_supply_cache.py::test_supply_summary_group_order_after_growth -v`  
Expected: FAIL

- [ ] **Step 3: Implement cache builders and summary/tab rebuild hooks**

`rebuild_macro_tab_cache("supply")` and `rebuild_macro_tab_cache("capex")` both rewrite supply company JSON and capex family JSON.

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi pytest tests/test_capex_cache.py tests/test_equity_supply_cache.py -v`  
Expected: PASS

---

### Task 4: Refresh, rebuild, and sync

**Files:**
- Modify: `ingest/macro_orchestrator.py`
- Modify: `api/macro_refresh_service.py`
- Modify: `api/macro_routes.py`
- Modify: `scripts/sync_to_aliyun.py`
- Test: `tests/test_macro_refresh_supply.py`
- Test: `tests/test_capex_refresh.py`

**Interfaces:**
- Consumes: `COMPANY_FAMILY_TICKERS`, `CAPEX_TAB_TICKERS`
- Produces: `should_refresh_company_cash` true for `tab in {"supply", "capex"}`; header non-daily refresh still refreshes all twelve
- Produces: `refresh_company_cash_universe(..., tickers: tuple[str, ...] | None = None)` defaulting to all twelve; capex tab passes `CAPEX_TAB_TICKERS`
- Produces: `MACRO_TABS` includes `"capex"` after `"supply"`
- Produces: `POST /api/macro/refresh` accepts `tab: "capex"`
- Capex tab refresh with `force=False` and a same-day stamp still rebuilds capex cache and reloads tables; it may skip SEC/Yahoo if the stamp is fresh
- Daily rates refresh still skips company cash
- Rebuild mode still does not call SEC/Yahoo; it does reload local tables into capex cache
- `macro_tab_cache_relpaths("supply")` lists twelve parquet files and both supply ticker JSON and `capex_*.json` / `six.json`
- `macro_tab_cache_relpaths("capex")` lists six parquet files and capex family JSON plus the matching supply family JSON for those six tickers

- [ ] **Step 1: Write the failing tests**

```python
def test_supply_refresh_walks_twelve_cash_tickers(...):
    ...
    assert cash == list(COMPANY_FAMILY_TICKERS)
    assert len(cash) == 12

def test_capex_refresh_walks_six_cash_tickers(...):
    ...
    assert cash == list(CAPEX_TAB_TICKERS)

def test_header_macro_refresh_walks_twelve_then_china(...):
    assert order[cash_start:cash_start + 12] == [f"cash:{t}" for t in COMPANY_FAMILY_TICKERS]

def test_capex_same_day_refresh_rebuilds_tables(tmp_path, monkeypatch):
    from api.refresh_stamps import remember
    rebuilt = []
    remember(tmp_path, macro_tabs=["capex"])
    monkeypatch.setattr("api.macro_refresh_service.rebuild_macro_tab_cache", lambda tab, data_dir: rebuilt.append(tab))
    monkeypatch.setattr("ingest.macro_orchestrator.ingest_enabled", lambda: True)
    run_macro_refresh(tmp_path, tab="capex", force=False)
    assert "capex" in rebuilt
```

Keep `test_options_prices_job_does_not_import_company_cash`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi pytest tests/test_macro_refresh_supply.py tests/test_capex_refresh.py -v`  
Expected: FAIL on twelve-ticker order and capex same-day rebuild

- [ ] **Step 3: Implement refresh/rebuild/sync changes**

Capex `known_tabs` in `api/macro_routes.py` includes `"capex"`. Progress total for capex tab is `len(CAPEX_TAB_TICKERS)`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi pytest tests/test_macro_refresh_supply.py tests/test_capex_refresh.py -v`  
Expected: PASS

---

### Task 5: Search and family API

**Files:**
- Modify: `api/routes.py`
- Modify: `api/macro_routes.py`
- Modify: `config/__init__.py` (`resolve_macro_family_id` still maps supply tickers; capex hrefs are tab-qualified, not bare ids)
- Test: `tests/test_equity_supply_search.py`
- Test: `tests/test_capex_search.py`

**Interfaces:**
- Search `GOOGL` / `AMZN` / `SPCX` / `META` / `MSFT` / `ORCL` returns both `#/macro/supply/{TICKER}` and `#/macro/capex/{TICKER}` when those families exist in summary
- `META` / `MSFT` / `ORCL` options hits stay absent
- Aliases `资本开支` / `Capex` / `Capital expenditure` → `#/macro/capex`
- `GET /api/macro/families/GOOGL` reads `GOOGL.json`
- `GET /api/macro/families/capex_GOOGL` reads `capex_GOOGL.json`
- Frontend capex company fetch uses `capex_cache_id`

- [ ] **Step 1: Write the failing tests**

```python
def test_search_meta_returns_supply_and_capex_not_options(tmp_path):
    # summary groups supply META and capex META
    hrefs = ...
    assert "#/macro/supply/META" in hrefs
    assert "#/macro/capex/META" in hrefs
    assert "#/options/META" not in hrefs

def test_search_capex_aliases(tmp_path):
    for query in ("资本开支", "Capex", "Capital expenditure"):
        hits = client.get("/api/search", params={"q": query}).json()["macro"]
        assert any(hit["href"] == "#/macro/capex" for hit in hits)

def test_family_api_keeps_supply_googl_separate_from_capex(tmp_path):
    # write both JSON files
    supply = client.get("/api/macro/families/GOOGL").json()
    capex = client.get("/api/macro/families/capex_GOOGL").json()
    assert supply["tab"] == "supply"
    assert capex["tab"] == "capex"
```

Keep `test_search_googl_returns_macro_and_options` and add the capex href assertion there.

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi pytest tests/test_equity_supply_search.py tests/test_capex_search.py -v`  
Expected: FAIL

- [ ] **Step 3: Implement search aliases and leave family file lookup keyed by cache id**

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi pytest tests/test_equity_supply_search.py tests/test_capex_search.py -v`  
Expected: PASS

---

### Task 6: Capex UI, range, and charts

**Files:**
- Modify: `web/js/state.js`
- Modify: `web/js/core.js`
- Modify: `web/js/overview.js`
- Modify: `web/js/app.js`
- Modify: `web/js/macro.js`
- Modify: `tests/test_macro_overview_ui.py`
- Modify: `tests/test_macro_stack_ui.py`
- Modify: `tests/test_macro_overview_search.py`
- Test: `tests/test_capex_ui.py`
- Test: `tests/test_equity_supply_ui.py`

**Interfaces:**
- `MACRO_TABS = ["rates", "inflation", "labor", "supply", "capex", "cn"]`
- `FAMILY_TAB.META/MSFT/ORCL = "supply"`; capex route uses tab from hash, not `FAMILY_TAB`
- `appState.capexSelectedRange = "10Y"`
- `saveSessionUi` / `restoreSessionUi` persist `capexSelectedRange`
- Capex panel range buttons read/write `capexSelectedRange`; other US macro panels keep `macroSelectedRange`
- `OVERVIEW_FAMILIES.supply` appends `META`, `MSFT`, `ORCL`
- `OVERVIEW_FAMILIES.capex = ["six", "AMZN", "GOOGL", "META", "MSFT", "ORCL", "SPCX"]`
- Mega fallback lists match those orders
- `familyCardTitle("capex", "six")` uses `macro.families.six`; capex company cards stay tickers
- Capex company fetch: `api("/api/macro/families/" + capexCacheId(familyId))` with `capexCacheId("six") === "six"` and `capexCacheId(ticker) === "capex_" + ticker`
- `paintCapexCompareChart` stacked bars: actual, remainder, forecast; legend distinguishes 实际 / 指引剩余 / 预测
- `paintCapexCompanyAnnualChart` annual actual + remainder; SPCX footnote/annotation for quarterly guide
- Supply company paint path unchanged and still draws issuance
- Colors: actual `#1d4ed8`, remainder `#b45309`, forecast `#0f766e`

- [ ] **Step 1: Write the failing UI contract tests**

```python
def test_macro_tabs_insert_capex_before_cn():
    state = (JS_DIR / "state.js").read_text(encoding="utf-8")
    assert 'MACRO_TABS = ["rates", "inflation", "labor", "supply", "capex", "cn"]' in state
    assert 'capexSelectedRange: "10Y"' in state

def test_capex_panel_uses_own_range_and_cache_ids():
    macro = (JS_DIR / "macro.js").read_text(encoding="utf-8")
    assert "capexSelectedRange" in macro
    assert "macroSelectedRange" in macro
    assert "capex_" in macro
    assert "paintCapexCompareChart" in macro
    assert "paintCapexCompanyAnnualChart" in macro
    capex_paint = macro.split("paintCapexCompareChart", 1)[1]
    assert "capexSelectedRange" in capex_paint
    supply_paint = macro.split("export function paintCompanyCashCharts", 1)[1].split("\nexport ", 1)[0]
    assert "macroSelectedRange" in supply_paint
    assert "capexSelectedRange" not in supply_paint

def test_supply_company_ids_include_meta_msft_orcl():
    overview = (JS_DIR / "overview.js").read_text(encoding="utf-8")
    assert '"META"' in overview and '"MSFT"' in overview and '"ORCL"' in overview
```

Update the three existing `MACRO_TABS = [...]` string assertions.

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi pytest tests/test_capex_ui.py tests/test_macro_overview_ui.py::test_macro_overview_chips_match_tabs tests/test_equity_supply_ui.py -v`  
If the overview test name differs, run `tests/test_macro_overview_ui.py tests/test_macro_stack_ui.py tests/test_macro_overview_search.py tests/test_capex_ui.py`.  
Expected: FAIL

- [ ] **Step 3: Implement routing, chips, range isolation, fetch ids, and the two capex painters**

`parseHash` already treats any `MACRO_TABS` entry as a macro tab once `capex` is added. `allowedMacroFamily` already reads the summary group for that tab.

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi pytest tests/test_capex_ui.py tests/test_equity_supply_ui.py tests/test_macro_overview_ui.py tests/test_macro_stack_ui.py tests/test_macro_overview_search.py -v`  
Expected: PASS

---

### Task 7: Copy, docs, and regression

**Files:**
- Modify: `web/i18n/zh-CN.json`, `zh-TW.json`, `en.json`, `ja.json`, `ko.json`
- Modify: `README.md`
- Modify: `docs/data_ingest/CURRENT.md`
- Test: `tests/test_i18n.py`
- Test: `tests/test_equity_supply_search.py`

**Interfaces:**
- `tabs.capex`: zh-CN `资本开支`, en `Capex`, zh-TW `資本開支`, ja `設備投資`, ko `자본지출`
- `macro.families.six`: zh-CN `六家`, en `Six`
- Chart copy keys: actual / guidance remainder / forecast, plus footnotes for ORCL fiscal-year compare omission, SPCX quarterly guide, S&P source `2026-12-03`, midpoint exceeded
- README and CURRENT.md: twelve supply cash tickers, new capex tab, refresh scopes, manual tables

- [ ] **Step 1: Write the failing i18n assertions**

```python
def test_i18n_capex_tab_and_six_family():
    zh = json.loads((I18N / "zh-CN.json").read_text(encoding="utf-8"))
    en = json.loads((I18N / "en.json").read_text(encoding="utf-8"))
    assert zh["tabs"]["capex"] == "资本开支"
    assert en["tabs"]["capex"] == "Capex"
    assert zh["macro"]["families"]["six"] == "六家"
    assert en["macro"]["families"]["six"] == "Six"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_i18n.py::test_i18n_files_share_keys tests/test_capex_search.py tests/test_equity_supply_search.py -v`  
Expected: FAIL until keys exist in all five packs

- [ ] **Step 3: Add i18n keys and update README / CURRENT.md**

- [ ] **Step 4: Run the feature regression set**

Run: `conda run -n web4_vi pytest tests/test_company_cash.py tests/test_capex_annual.py tests/test_capex_cache.py tests/test_capex_refresh.py tests/test_capex_search.py tests/test_capex_ui.py tests/test_equity_supply_cache.py tests/test_equity_supply_ui.py tests/test_equity_supply_search.py tests/test_macro_refresh_supply.py tests/test_macro_overview_ui.py tests/test_macro_stack_ui.py tests/test_macro_overview_search.py tests/test_i18n.py::test_i18n_files_share_keys -v`  
Expected: PASS

- [ ] **Step 5: Browser check on the local board**

Open `http://127.0.0.1:8080/#/macro`, confirm 资本开支 sits between 股权供应 and 中国宏观. Open `#/macro/capex` and confirm it stays on the overview. Open `#/macro/capex/six` and `#/macro/capex/AMZN`. Open `#/macro/supply/META` and confirm two historical charts and no 2030 chart. Search META and confirm no options hit. Switch capex range to `10Y` if needed, then open Equity supply and confirm its range pill is unchanged.

If the local server is not running, start it with the repo’s usual board command before this check.
