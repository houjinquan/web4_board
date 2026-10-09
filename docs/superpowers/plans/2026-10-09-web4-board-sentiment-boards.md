# Sentiment Boards Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Split the single volatility board into three sentiment tabs (index / US equity / asset class) and add nine live Yahoo market pairs, with per-board overview and board-scoped refresh.

**Architecture:** Add a required `board` field on each market in `markets.json` and `MarketConfig`. Summary and `/api/markets` expose `board`; the frontend filters markets and highlights the matching top tab. Refresh gains `scope=board`. Regime text is computed only from `board=index` cards, with CN/US extras pinned to the original four index ids. Tune catalog stays on a seven-id whitelist.

**Tech Stack:** Python FastAPI, existing Yahoo ingest, cache rebuild, vanilla ES modules + ECharts frontend, pytest.

**Spec:** `docs/superpowers/specs/2026-10-09-web4-board-sentiment-boards-design.md`

## Global Constraints

- Only the nine new pairs listed in the spec; no VXFXI / VXSLV / VXGDX / TSLA / NVDA.
- New pairs: `job_group=us`, `timezone=America/New_York`, Yahoo only, empty vol fallbacks.
- Tune catalog / preview selection: original seven market ids only.
- Chip label = `marketNames.{id}.underlying`; detail title = `markets.{id}`.
- Top-tab order: index → us_equity → asset → options → rates → inflation → labor → growth.
- Commits only when the user asks; skip commit steps unless explicitly requested in-session.

## Review Focus

- Visiting `#/m/us_aapl_vxapl` must activate the US-equity top tab and show only that board’s chips/overview.
- Index tab refresh must include daily rates; us_equity / asset tab refresh must not.
- Regime CN/US extras must ignore `us_ewz_vxewz` / `us_eem_vxeem` / equity / asset ids even though they start with `us_` or sit on the index board.
- Tune catalog must still return exactly seven markets after `load_markets()` grows.
- Missing cache for a new market must 404 cleanly on `/api/markets/{id}` the same way existing markets do.

---

### Task 1: Market config `board` + nine pairs

**Files:**
- Modify: `config/markets.json`
- Modify: `config/__init__.py` (`MarketConfig`, `load_markets`)
- Modify: `tests/test_config.py`
- Modify: `api/routes.py` (`/api/markets` payload)
- Modify: `api/schemas.py` (`MarketSummaryItem.board`)
- Modify: `metrics/build_cache.py` (card `board` field)

**Interfaces:**
- Consumes: existing `load_markets()` call sites
- Produces: `MarketConfig.board: str` (`"index" | "us_equity" | "asset"`); every card/list item includes `"board"`

- [ ] **Step 1: Write the failing test**

In `tests/test_config.py`, replace `test_load_seven_markets` with assertions that:

```python
def test_load_markets_boards_and_ids():
    markets = load_markets()
    ids = [m.id for m in markets]
    assert ids == [
        "us_spx_vix", "us_ndx_vxn", "jp_n225_jniv", "hk_hsi_vhsi",
        "hk_hscei_vhscei", "cn_50etf_qvix", "cn_300etf_qvix",
        "us_ewz_vxewz", "us_eem_vxeem",
        "us_aapl_vxapl", "us_amzn_vxazn", "us_googl_vxgog",
        "us_gs_vxgs", "us_ibm_vxibm",
        "us_gld_gvz", "us_uso_ovx",
    ]
    by_id = {m.id: m for m in markets}
    assert by_id["us_spx_vix"].board == "index"
    assert by_id["us_ewz_vxewz"].board == "index"
    assert by_id["us_aapl_vxapl"].board == "us_equity"
    assert by_id["us_gld_gvz"].board == "asset"
    assert by_id["us_aapl_vxapl"].underlying.symbol == "AAPL"
    assert by_id["us_aapl_vxapl"].vol.symbol == "^VXAPL"
    assert by_id["us_gld_gvz"].vol.symbol == "^GVZ"
    assert by_id["us_uso_ovx"].vol.symbol == "^OVX"
    assert all(by_id[i].job_group == "us" for i in (
        "us_ewz_vxewz", "us_eem_vxeem", "us_aapl_vxapl", "us_amzn_vxazn",
        "us_googl_vxgog", "us_gs_vxgs", "us_ibm_vxibm",
        "us_gld_gvz", "us_uso_ovx",
    ))
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_config.py::test_load_markets_boards_and_ids -v`  
Expected: FAIL (missing ids / no `board`)

- [ ] **Step 3: Implement config**

Append the nine pairs to `markets.json` per the spec. Add `board` to every existing and new entry. Extend `MarketConfig` with `board: str` and parse it in `load_markets`. Update docstring away from “7 对”. Thread `board` into `rebuild_market_cache` cards, `rebuild_summary` cards, `MarketSummaryItem`, and `GET /api/markets`.

- [ ] **Step 4: Run test to verify it passes**

Run: `conda run -n web4_vi pytest tests/test_config.py::test_load_markets_boards_and_ids tests/test_api_routes.py::test_summary_has_job_group_and_regime -v`  
Expected: PASS (extend the summary test to assert `board` on the first card if it fails on schema)

---

### Task 2: Regime scoped to index board + pinned CN/US ids

**Files:**
- Modify: `metrics/regime.py`
- Modify: `metrics/build_cache.py` (`rebuild_summary` filters cards passed to regime)
- Modify: `tests/test_regime.py`

**Interfaces:**
- Consumes: cards with `id` and optionally `board`
- Produces: `build_regime_payload(cards, settings)` unchanged signature; callers pass only index-board cards; CN/US extras use fixed id sets

- [ ] **Step 1: Write the failing test**

```python
def test_regime_ignores_non_core_us_for_cn_us_extra():
    settings = load_settings()
    cards = [
        {"id": "us_spx_vix", "vol_percentile": 20, "stale": False},
        {"id": "us_ndx_vxn", "vol_percentile": 22, "stale": False},
        {"id": "cn_50etf_qvix", "vol_percentile": 50, "stale": False},
        {"id": "cn_300etf_qvix", "vol_percentile": 52, "stale": False},
        {"id": "us_ewz_vxewz", "vol_percentile": 90, "stale": False},
        {"id": "us_aapl_vxapl", "vol_percentile": 95, "stale": False},
    ]
    payload = build_regime_payload(cards, settings)
    assert payload["extras"] == ["cn_higher_than_us"]
    assert payload["params"]["us_avg"] == pytest.approx(21.0)
```

Also assert `rebuild_summary` regime high/low counts use only `board=index` cards when mixed boards exist (add a focused test in `tests/test_build_cache.py` or extend regime tests with a thin wrapper test that documents the filter in `rebuild_summary`).

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_regime.py::test_regime_ignores_non_core_us_for_cn_us_extra -v`  
Expected: FAIL (`us_avg` polluted or wrong extras)

- [ ] **Step 3: Implement**

In `build_regime_payload`, compute:

- `cn` = ids in `{"cn_50etf_qvix", "cn_300etf_qvix"}`
- `us` = ids in `{"us_spx_vix", "us_ndx_vxn"}`

High/low counts still use all cards passed in. In `rebuild_summary`, pass only cards with `board == "index"` (from market config or card field) into `build_regime_payload`.

- [ ] **Step 4: Run tests**

Run: `conda run -n web4_vi pytest tests/test_regime.py -v`  
Expected: PASS

---

### Task 3: Board-scoped refresh API

**Files:**
- Modify: `api/schemas.py` (`RefreshRequest`)
- Modify: `api/refresh_service.py` (`run_refresh_board`, `run_rebuild_board`, totals)
- Modify: `api/routes.py` (`_run_refresh_job`, `refresh_start`)
- Modify: `tests/test_refresh_service.py` and/or `tests/test_api_routes.py`

**Interfaces:**
- Consumes: `RefreshRequest(scope: Literal["all","market","board"], market_id: str | None = None, board: Literal["index","us_equity","asset"] | None = None)`
- Produces: `run_refresh_board(board: str, data_dir, settings) -> None`; index board runs daily rates after markets; other boards skip rates

- [ ] **Step 1: Write the failing test**

```python
def test_refresh_board_index_includes_rates_total(monkeypatch, tmp_path):
    # assert refresh_board_total("index") == n_index_markets + n_daily_rates
    # assert refresh_board_total("us_equity") == n_us_equity_markets
    # assert refresh_board_total("asset") == n_asset_markets

def test_run_refresh_board_us_equity_skips_macro(monkeypatch, tmp_path):
    # monkeypatch refresh_market / refresh_all_macro; call run_refresh_board("us_equity", ...)
    # assert refresh_all_macro not called; assert only us_equity market ids refreshed
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi pytest tests/test_refresh_service.py -k board -v`  
Expected: FAIL (symbols missing)

- [ ] **Step 3: Implement**

Add `refresh_board_total(board: str) -> int` and `run_refresh_board` / `run_rebuild_board` mirroring `run_refresh_all` but filtering `m.board == board`. Only when `board == "index"`, append daily-rate macro refresh (same helpers as `run_refresh_all`). Wire `scope == "board"` in routes with validation that `board` is present and known. Keep `scope=all` iterating all markets + rates.

- [ ] **Step 4: Run tests**

Run: `conda run -n web4_vi pytest tests/test_refresh_service.py tests/test_api_routes.py -k "refresh or board" -v`  
Expected: PASS

---

### Task 4: Tune catalog whitelist of original seven

**Files:**
- Modify: `api/tune_routes.py`
- Modify: `tests/test_tune_api.py`
- Optional helper in `config/__init__.py`: `TUNE_MARKET_IDS` tuple or `load_tune_markets()`

**Interfaces:**
- Consumes: `load_markets()`
- Produces: catalog `markets` = original seven ids in config order; `_ordered_request` rejects ids outside that whitelist

- [ ] **Step 1: Write the failing test**

Keep `assert len(body["markets"]) == 7` and add:

```python
assert [m["id"] for m in body["markets"]] == [
    "us_spx_vix", "us_ndx_vxn", "jp_n225_jniv", "hk_hsi_vhsi",
    "hk_hscei_vhscei", "cn_50etf_qvix", "cn_300etf_qvix",
]
```

Add a preview rejection test for `us_aapl_vxapl` → 400 `unknown_market`.

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_tune_api.py::test_catalog_lists_atr_and_markets -v`  
Expected: FAIL (len > 7) once Task 1 is merged

- [ ] **Step 3: Implement whitelist**

```python
TUNE_MARKET_IDS = (
    "us_spx_vix", "us_ndx_vxn", "jp_n225_jniv", "hk_hsi_vhsi",
    "hk_hscei_vhscei", "cn_50etf_qvix", "cn_300etf_qvix",
)
```

Catalog and `_ordered_request` use this ordered whitelist intersected with `load_markets()`.

- [ ] **Step 4: Run tests**

Run: `conda run -n web4_vi pytest tests/test_tune_api.py -v`  
Expected: PASS

---

### Task 5: i18n for three tabs + nine markets

**Files:**
- Modify: `web/i18n/zh-CN.json`, `zh-TW.json`, `en.json`, `ja.json`, `ko.json`
- Modify: `tests/test_i18n.py` (`MARKET_IDS`, tab key assertions)

**Interfaces:**
- Produces keys: `tabs.index`, `tabs.us_equity`, `tabs.asset`; remove or stop using `tabs.risk`
- Produces `markets.*` / `marketNames.*` for all nine new ids

- [ ] **Step 1: Write the failing test**

Extend `MARKET_IDS` with the nine new ids. Assert base pack has `tabs.index`, `tabs.us_equity`, `tabs.asset` and lacks `tabs.risk`. Assert zh-CN:

```python
assert zh["tabs"]["index"] == "指数情绪"
assert zh["tabs"]["us_equity"] == "美国个股情绪"
assert zh["tabs"]["asset"] == "大类资产情绪"
assert zh["markets"]["us_aapl_vxapl"] == "苹果 / VXAPL"
assert zh["marketNames"]["us_aapl_vxapl"]["underlying"] == "苹果"
assert zh["markets"]["us_gld_gvz"] == "黄金 / GVZ"
assert zh["markets"]["us_ewz_vxewz"] == "巴西 / VXEWZ"
assert zh["markets"]["us_eem_vxeem"] == "新兴市场 / VXEEM"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_i18n.py::test_i18n_files_share_keys tests/test_i18n.py::test_i18n_chart_templates_use_pair_names -v`  
Expected: FAIL

- [ ] **Step 3: Fill all five locale files**

zh-CN names per spec; zh-TW traditional equivalents; en/ja/ko natural short names (Apple / VXAPL, Gold / GVZ, Brazil / VXEWZ, Emerging Markets / VXEEM, etc.).

- [ ] **Step 4: Run tests**

Run: `conda run -n web4_vi pytest tests/test_i18n.py -v`  
Expected: PASS (update any frontend-string tests that still mention `tabs.risk`)

---

### Task 6: Frontend three sentiment tabs + board filter

**Files:**
- Modify: `web/js/state.js` (`SENTIMENT_BOARDS`, default market per board)
- Modify: `web/js/core.js` (`parseHash` unchanged for `#/m/{id}`; `renderTabs`; helpers `marketBoard(id)`, `defaultMarketForBoard(board)`)
- Modify: `web/js/risk.js` (`renderRiskBoard` filter by board; chips use short name; tab refresh calls board scope)
- Modify: `web/js/app.js` (`postRefresh` / `startRefresh` accept board scope; `boardKey` includes board; top-tab navigation)
- Modify: `tests/test_i18n.py` frontend string checks for `SENTIMENT_BOARDS` / `tabs.index` if present

**Interfaces:**
- Consumes: summary cards with `board`; `hub.startRefresh("board", null, { board })` or `startRefresh("board", boardId)`
- Produces: three top links; overview/chips filtered; active tab from current market’s board

- [ ] **Step 1: Write the failing frontend contract test**

In `tests/test_i18n.py` (or extend existing frontend source scan):

```python
js = _frontend_js()
assert "tabs.index" in js or "SENTIMENT_BOARDS" in js
assert "tabs.risk" not in js
assert "us_equity" in js and "asset" in js
assert 'hub.startRefresh("all"' not in (JS_DIR / "risk.js").read_text(encoding="utf-8")
```

Assert chip path uses short names: `risk.js` contains `marketShortName` or `marketNames.` for chips.

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_i18n.py -k frontend -v`  
Expected: FAIL

- [ ] **Step 3: Implement UI wiring**

1. `SENTIMENT_BOARDS = ["index", "us_equity", "asset"]` and `DEFAULT_MARKET_BY_BOARD = {index: us_spx_vix, us_equity: us_aapl_vxapl, asset: us_gld_gvz}`.
2. `renderTabs`: emit three sentiment `<a>` before options; `active` when `route.view` is home/market and `marketBoard(route.id || DEFAULT) === board`.
3. `renderRiskBoard`: `markets = summary.markets.filter(m => m.board === currentBoard)`; if `focusId` not in that list, `location.replace` to board default.
4. Chips: `marketShortName(m.id)`; detail hero title stays `t(\`markets.${d.id}\`)`.
5. `riskTabRefreshBtn` / bind: `hub.startRefresh("board", null, { board: currentBoard })` — extend `postRefresh` body to `{ scope: "board", board }` when scope is board.
6. `boardKey(route)` → `sentiment:${board}` so switching boards resets board-local UI expectations.
7. Index board refresh includes rates on the server; frontend only sends scope/board.

- [ ] **Step 4: Run tests + smoke**

Run: `conda run -n web4_vi pytest tests/test_i18n.py tests/test_config.py tests/test_regime.py tests/test_tune_api.py tests/test_refresh_service.py -v`  
Manual smoke (when server up): open each of the three tabs, confirm chip counts 9 / 5 / 2, short chip labels, full detail titles, and that wrong-board deep links redirect to that board’s default when clicking the top tab.

---

### Task 7: README + docs touch-up

**Files:**
- Modify: `README.md` (7 对 → 三 board 计数；顶栏列表；刷新行为一句)

- [ ] **Step 1: Update README counts and tab list** to match the spec (16 pairs total: 9 index + 5 equity + 2 asset).
- [ ] **Step 2: Grep for stale “7 对” / “情绪与风险偏好” in runtime docs** under `README.md` and `config/__init__.py` comments; leave historical `docs/superpowers/specs|plans` archives alone.
- [ ] **Step 3: Run full related suite**

Run: `conda run -n web4_vi pytest tests/test_config.py tests/test_regime.py tests/test_tune_api.py tests/test_refresh_service.py tests/test_i18n.py tests/test_api_routes.py -v`  
Expected: PASS

---

## Execution notes

After config lands, a local ingest refresh (or per-market refresh) is required before new detail pages show data; empty cache 404 is expected until then. Prefer implementing Tasks 1→4 backend first, then 5→6 frontend, then 7 docs.
