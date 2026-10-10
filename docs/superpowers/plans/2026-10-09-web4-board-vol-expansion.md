# Volatility Expansion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add the confirmed Cboe fear-index pairs on two new sentiment tabs (`term`, `bond`) and extend the index and asset boards, using Cboe history wherever Yahoo has no continuous OHLC.

**Architecture:** Extend `markets.json` in the spec's chip order and add `term` / `bond` to the existing board enum used by refresh, schemas, and the frontend tab list. Regime CN/US ids and the seven-id tune whitelist stay fixed. No new ingest code: Cboe symbols use `ingest/cboe.py`, Yahoo symbols use `ingest/yahoo.py`.

**Tech Stack:** Python FastAPI, existing Yahoo and Cboe ingest, vanilla ES modules, pytest.

**Spec:** `docs/superpowers/specs/2026-10-09-web4-board-vol-expansion-design.md`

## Global Constraints

- Market ids, order, boards, titles, chips, underlyings, and vol providers are the tables in spec §2. Do not add SPJGBV, CNIV, NVDA, or TSLA.
- New markets: `timezone=America/New_York`, `job_group=us`, `vol.fallbacks=[]`.
- `^VIX1D`, `^VIX9D`, `^VIX3M`, `^VIX6M`, `^VXD`, `^VVIX` stay on Yahoo. Every other new vol symbol is `provider=cboe` with the bare symbol (no caret).
- Tune catalog stays the original seven ids in spec §4.
- CN/US regime extras stay the four ids in spec §4. Global panic counts remain `board=index` only.
- `term` and `bond` refresh do not pull daily rates.
- Tab order: `index`, `term`, `us_equity`, `asset`, `bond`.
- Default market: `term` → `us_spx_vix1d`, `bond` → `us_tlt_vxtlt`. Asset and index defaults stay `us_gld_gvz` and `us_spx_vix`.
- Chip = `marketNames.{id}.underlying`; detail title = `markets.{id}`.
- Crude oil title stays `原油 / OVX`.
- Commits only when the user asks; skip commit steps.

## Review Focus

- A new index id such as `us_dji_vxd` or `us_spx_vixeq` must change global high/low counts and must not change `us_avg`.
- `refresh_board_total("term")` and `refresh_board_total("bond")` must equal the market count only, with no daily-rate steps.
- Tune market ids must still be exactly the original seven after `load_markets()` grows.
- `#/m/us_spx_vix1d` must select the term tab; `#/m/us_tlt_vxtlt` must select the bond tab.
- `^VIX1Y` / `VIXMO` / `RVX` / `VXGDX` must be `provider=cboe`; `^VIX1D` / `^VXD` / `^VVIX` must stay Yahoo.

---

### Task 1: Market list

**Files:**
- Modify: `config/markets.json`
- Test: `tests/test_config.py`

**Interfaces:**
- Consumes: existing `MarketConfig` (`id`, `board`, `underlying`, `vol`)
- Produces: `load_markets()` in spec §2 order, including `board` values `term` and `bond`

- [ ] **Step 1: Write the failing test**

Replace the expected id list in `test_load_markets_boards_and_ids` with the 37 ids in spec §2 order (16 index, 6 term, 5 us_equity, 6 asset, 4 bond). Assert providers and symbols for `us_dji_vxd` (Yahoo `^VXD`), `us_spx_vix1d` (Yahoo `^VIX1D`), `us_spx_vix1y` (Cboe `VIX1Y`), `us_rut_rvx` (Cboe `RVX`), `us_gdx_vxgdx` (Cboe `VXGDX`, underlying `GDX`), `us_tlt_vxtlt` (Cboe `VXTLT`), and `us_vix_vvix` (underlying `^VIX`, vol Yahoo `^VVIX`). Assert `us_spx_vix1d.board == "term"` and `us_tlt_vxtlt.board == "bond"`.

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_config.py::test_load_markets_boards_and_ids -v`  
Expected: FAIL (missing ids or old order)

- [ ] **Step 3: Rewrite `config/markets.json` to spec §2**

Keep existing entries' providers. Insert and reorder only as the spec tables say. `display_name` is the zh-CN title.

- [ ] **Step 4: Run test to verify it passes**

Run: `conda run -n web4_vi pytest tests/test_config.py::test_load_markets_boards_and_ids -v`  
Expected: PASS

### Task 2: Board enum, refresh totals, tune whitelist

**Files:**
- Modify: `api/refresh_service.py` (`BOARDS`)
- Modify: `api/schemas.py` (`RefreshRequest.board`)
- Test: `tests/test_refresh_service.py`
- Test: `tests/test_api_routes.py` (only if a board Literal or unknown-board assertion hardcodes the old set)
- Modify: `tests/test_config.py` or `tests/test_tune_params.py` — add the tune assertion next to the existing tune catalog test

**Interfaces:**
- Consumes: `load_markets()` from Task 1; `refresh_board_total(board: str) -> int`; `TUNE_MARKET_IDS` in `api/tune_routes.py`
- Produces: `BOARDS == ("index", "term", "us_equity", "asset", "bond")`. Schema accepts those five. Tune ids unchanged.

- [ ] **Step 1: Write the failing tests**

Add `test_refresh_board_term_and_bond_exclude_rates` in `tests/test_refresh_service.py`. Assert `refresh_board_total("term")` equals the count of `board=="term"` markets and `refresh_board_total("bond")` equals the bond count. Assert `refresh_board_total("index")` is still index count plus daily-rate series count.

Add a test that `TUNE_MARKET_IDS` equals the seven ids in spec §4 and does not contain `us_dji_vxd`, `us_spx_vix1d`, or `us_tlt_vxtlt`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi pytest tests/test_refresh_service.py::test_refresh_board_term_and_bond_exclude_rates -v`  
Expected: FAIL with unknown board or missing test, until `BOARDS` includes `term` and `bond`

- [ ] **Step 3: Add `term` and `bond` to `BOARDS` and the schema Literal**

Do not add them to the index-only daily-rate branch. Do not edit `TUNE_MARKET_IDS`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi pytest tests/test_refresh_service.py tests/test_api_routes.py -v`  
Expected: PASS

### Task 3: Regime extras stay on the original four

**Files:**
- Test: `tests/test_regime.py`
- Modify: `metrics/build_cache.py` only if index filtering is not already `board == "index"`

**Interfaces:**
- Consumes: `build_regime_payload(cards, settings)` and `_US_REGIME_IDS`
- Produces: no signature change

- [ ] **Step 1: Write the failing test**

Extend `test_regime_ignores_non_core_us_for_cn_us_extra` with cards `us_dji_vxd` and `us_spx_vixeq` at `vol_percentile` 95. Assert `us_avg` stays `21.0`, extras stay `["cn_higher_than_us"]`, and `high_n` includes those two new cards (old `high_n` was 2; with two more highs it becomes 4).

- [ ] **Step 2: Run test to verify the new assertion fails before the cards are counted**

Run: `conda run -n web4_vi pytest tests/test_regime.py::test_regime_ignores_non_core_us_for_cn_us_extra -v`  
Expected: FAIL on `high_n` if the assertion is updated before the implementation is confirmed; if the current function already counts every passed card, the test PASSes immediately and no production change is required. Do not add the new ids to `_US_REGIME_IDS`.

- [ ] **Step 3: Leave `_CN_REGIME_IDS` and `_US_REGIME_IDS` unchanged**

`rebuild_summary` already passes only `board=index` cards into `build_regime_payload`. No code change when Step 2 passes.

- [ ] **Step 4: Run the regime tests**

Run: `conda run -n web4_vi pytest tests/test_regime.py tests/test_build_cache.py::test_rebuild_summary_regime_counts_only_index_board -v`  
Expected: PASS

### Task 4: Tabs, copy, overview height, docs

**Files:**
- Modify: `web/js/state.js` (`SENTIMENT_BOARDS`, `DEFAULT_MARKET_BY_BOARD`, `MARKET_BOARD`)
- Modify: `web/i18n/zh-CN.json`, `zh-TW.json`, `en.json`, `ja.json`, `ko.json`
- Modify: `web/styles.css` (spec §5 heights)
- Modify: `tests/test_i18n.py` (`MARKET_IDS`, tab assertions, `SENTIMENT_BOARDS` source assertion)
- Modify: `docs/data_ingest/CURRENT.md` §1.1
- Modify: `README.md` tab and market-count sentences that still say three sentiment tabs or 16 pairs

**Interfaces:**
- Consumes: market ids from Task 1
- Produces: `SENTIMENT_BOARDS = ["index", "term", "us_equity", "asset", "bond"]`; `DEFAULT_MARKET_BY_BOARD.term = "us_spx_vix1d"`; `DEFAULT_MARKET_BY_BOARD.bond = "us_tlt_vxtlt"`

- [ ] **Step 1: Write the failing frontend assertions**

In `test_frontend_sentiment_board_tabs_contract`, expect `SENTIMENT_BOARDS = ["index", "term", "us_equity", "asset", "bond"]`, `term: "us_spx_vix1d"`, and `bond: "us_tlt_vxtlt"`. In `test_i18n_files_share_keys`, assert zh-CN `tabs.term == "标普期限"`, `tabs.bond == "债券情绪"`, `markets.us_gdx_vxgdx == "金矿股 / VXGDX"`, `marketNames.us_spx_vix1d.underlying == "1日"`, and `marketNames.us_spx_vixeq.underlying == "成分股"`. Extend `MARKET_IDS` with every new id. In `test_sentiment_chips_scroll_and_boards_have_their_own_height`, assert `--summary-split-height-term: 13rem`, `--summary-split-height-bond: 11rem`, `--summary-split-height-asset: 13rem`, and the `[data-board="term"]` / `[data-board="bond"]` rules.

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_i18n.py::test_i18n_files_share_keys tests/test_i18n.py::test_frontend_sentiment_board_tabs_contract tests/test_i18n.py::test_sentiment_chips_scroll_and_boards_have_their_own_height -q`  
Expected: FAIL

- [ ] **Step 3: Add tabs, copy, CSS, and doc rows**

`core.js` already maps `SENTIMENT_BOARDS` into the top bar and keeps macro reload on `board === "index"` only. Do not widen that condition. `MARKET_BOARD` must include every new id so a direct `#/m/{id}` resolves before summary loads. Update CURRENT.md §1.1 and the README market-count / tab sentences to the 37-pair, five-tab layout. Mention Cboe for the symbols in spec §2 that are not Yahoo.

- [ ] **Step 4: Run i18n and config tests**

Run: `conda run -n web4_vi pytest tests/test_i18n.py tests/test_config.py tests/test_regime.py tests/test_refresh_service.py -q`  
Expected: PASS
