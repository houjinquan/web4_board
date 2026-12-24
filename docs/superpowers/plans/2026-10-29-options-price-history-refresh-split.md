# Options Price / History Refresh Split Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Split options refresh into independent **prices** (Yahoo + board cache) and **history** (OAS) jobs with separate stamps, locks, status, last panels, menu entries, and detail-page retry buttons.

**Architecture:** Two background job families mirror the existing vol refresh pattern: each has lock + `*_status.json` + `*_last.json` + stamp key. Frontend gains `options_prices` / `options_history` families that may run in parallel; combined/tab call prices only. Old monolithic `/api/options/refresh` is removed.

**Tech Stack:** FastAPI, existing `RefreshLock` / `write_json_atomic`, vanilla JS board UI, pytest.

**Spec:** `docs/superpowers/specs/2026-10-29-options-price-history-refresh-split-design.md`

## Global Constraints

- Chip universe remains `option_chip_tickers()` / `oas_daily_tickers.json`.
- Prices path must not call OAS; history path must not call Yahoo or `write_options_cache`.
- Full-watchlist success only stamps; single-ticker never stamps.
- i18n: update `en`, `zh-CN`, `zh-TW`, `ja`, `ko` together.
- Do not invent a combined last document.

## Review Focus

- Old stamp file with only `options: "YYYY-MM-DD"` must skip prices and still run history.
- Starting history while prices is running must not 409 on the prices lock (and vice versa).
- OAS exception on one ticker must land in history `failed` and yield `done_with_errors` if others ok.
- Combined refresh must not call history; options-tab「刷新本 tab」same.
- Abort during prices must leave a concurrent history job running.

---

### Task 1: Split options stamps + migration

**Files:**
- Modify: `api/refresh_stamps.py`
- Test: `tests/test_refresh_stamps.py` (create if missing) or extend nearest stamp tests

**Interfaces:**
- Consumes: existing `read_stamps` / `write_stamps` / `today_bj`
- Produces:
  - `_empty()` keys: `options_prices: None`, `options_history: None` (keep reading legacy `options` for migration only)
  - `options_prices_is_fresh(stamps, day=None) -> bool`
  - `options_history_is_fresh(stamps, day=None) -> bool`
  - `remember(..., options_prices: bool = False, options_history: bool = False)` — remove `options: bool` or make it write only `options_prices` for one release; prefer remove and fix call sites
  - `read_stamps`: if `options` set and `options_prices` missing/empty, copy `options` → `options_prices` in the returned dict (and persist on next `remember`/`write_stamps` when any stamp write happens — or migrate eagerly inside `read_stamps` via write when migration applied)

- [ ] **Step 1: Write failing tests**

```python
def test_read_stamps_migrates_legacy_options_to_prices_only(tmp_path):
    # write refresh_stamps.json with {"options": "2026-10-29"}
    # assert options_prices_is_fresh(...); not options_history_is_fresh(...)

def test_remember_options_prices_does_not_stamp_history(tmp_path):
    remember(tmp_path, options_prices=True)
    assert options_prices_is_fresh(read_stamps(tmp_path))
    assert not options_history_is_fresh(read_stamps(tmp_path))
```

- [ ] **Step 2: Run tests — expect FAIL**

Run: `pytest tests/test_refresh_stamps.py -v` (or the file you added)

- [ ] **Step 3: Implement stamp helpers + migration in `api/refresh_stamps.py`**

- [ ] **Step 4: Run tests — expect PASS**

- [ ] **Step 5: Commit**

```bash
git add api/refresh_stamps.py tests/test_refresh_stamps.py
git commit -m "feat(options): split options_prices and options_history stamps"
```

---

### Task 2: Prices / history refresh services + last payloads

**Files:**
- Modify: `api/options_refresh_service.py` (split or keep helpers; replace `run_options_rebuild`)
- Modify: callers that import `run_options_rebuild` / old status helpers
- Test: `tests/test_options_refresh_service.py`, `tests/test_oas_history_api.py`

**Interfaces:**
- Consumes: `refresh_option_prices`, `write_options_cache`, OAS `run_oas_daily_update`, Task 1 stamps
- Produces:
  - Status paths: `cache/options_prices_refresh_status.json`, `cache/options_history_refresh_status.json`
  - Lock paths used by routes (document): `data/.options_prices_refresh.lock`, `data/.options_history_refresh.lock`
  - Last paths: `cache/options_prices_refresh_last.json`, `cache/options_history_refresh_last.json`
  - `run_options_prices_rebuild(data_dir, *, ticker: str | None = None, force: bool = False) -> None`
  - `run_options_history_rebuild(data_dir, *, ticker: str | None = None, force: bool = False) -> None`
  - Per family: `idle_*`, `read_*`, `write_*`, `reconcile_*`, `request_*_cancel`, `raise_if_*_cancelled`
  - `read_options_prices_refresh_last` / `write_...` (and history twin); shape like vol last but without rates fields: `started_at_bj`, `finished_at_bj`, `scope`, `market_id`, `force`, `state`, `succeeded: list[str]`, `failed: list[{id,error}]`, `skipped: list[str]`
  - Final `state`: `done` | `done_with_errors` | `failed` | `cancelled` — any failure + any success → `done_with_errors`; all failed → `failed`
  - `page`: `"options_prices"` | `"options_history"`
  - Skip keys when fresh: `["options_prices"]` / `["options_history"]`
  - On full success: `remember(..., options_prices=True)` / `options_history=True`
  - History: OAS update returns success/failure; **no** best-effort swallow for job outcome (log still ok)
  - Delete or stop exporting monolithic `run_options_rebuild`

- [ ] **Step 1: Write / rewrite failing tests** for:
  - prices job never calls OAS (monkeypatch)
  - history job never calls Yahoo/`refresh_option_prices`
  - one ticker OAS fail → `done_with_errors`, succeeded lists others, last file written
  - full prices success stamps `options_prices` only
  - single-ticker prices success writes last, does not stamp
  - replace `test_options_refresh_oas_failure_does_not_fail_job` with history hard-fail / partial behavior

- [ ] **Step 2: Run targeted tests — expect FAIL**

Run: `pytest tests/test_options_refresh_service.py tests/test_oas_history_api.py -v`

- [ ] **Step 3: Implement split services + last writers**

- [ ] **Step 4: Run tests — expect PASS**

- [ ] **Step 5: Commit**

```bash
git add api/options_refresh_service.py tests/test_options_refresh_service.py tests/test_oas_history_api.py
git commit -m "feat(options): split prices and history refresh jobs"
```

---

### Task 3: HTTP routes — prices/history + last; remove monolith

**Files:**
- Modify: `api/options_routes.py`
- Modify: `api/schemas.py` if `OptionsRefreshLastResponse` needed (can reuse `RefreshLastResponse` without rates, or a slimmer model)
- Test: `tests/test_options_api.py`

**Interfaces:**
- Consumes: Task 2 service functions
- Produces routes:
  - `POST /api/options/refresh/prices` → 202
  - `GET /api/options/refresh/prices/status`
  - `POST /api/options/refresh/prices/cancel`
  - `GET /api/options/refresh/prices/last`
  - same quartet under `/api/options/refresh/history`
  - **Remove** `POST /api/options/refresh`, old shared status/cancel (or make them 410 — prefer remove + fix tests)
  - Body still `OptionsRefreshRequest` `{ ticker?, force? }`
  - 409 when **that family's** lock held
  - Unknown ticker → 400

- [ ] **Step 1: Failing API tests** for start/status/last/cancel on both families; assert old path gone (404) or not registered; parallel acquire both locks in one test process if feasible

- [ ] **Step 2: Run — expect FAIL**

Run: `pytest tests/test_options_api.py -v`

- [ ] **Step 3: Wire routes + dual locks**

- [ ] **Step 4: Run — expect PASS**

- [ ] **Step 5: Commit**

```bash
git add api/options_routes.py api/schemas.py tests/test_options_api.py
git commit -m "feat(options): expose split refresh HTTP APIs"
```

---

### Task 4: Frontend menu, families, combined/tab, detail buttons, last panels, i18n

**Files:**
- Modify: `web/index.html` — two menu items `data-action="options-prices"` / `options-history`; two extra `<details>` last panels (or one container with two)
- Modify: `web/js/app.js` — post/poll/cancel per family; `startOptionsPricesRefresh` / `startOptionsHistoryRefresh`; combined + tab → prices only; `refreshFamily` values `options_prices` | `options_history`; allow starting the other family while one runs; `renderRefreshLast` loads vol + both options lasts; retitle vol summary via i18n
- Modify: `web/js/core.js` — menu labels, `refresh.page.options_prices` / `options_history`, skipNames
- Modify: `web/js/options.js` — admin header buttons ↻ 价格 / ↻ 历史 calling the starters with current ticker
- Modify: `web/js/state.js` — poll timers / startedAt if needed per family
- Modify: `web/styles.css` — minimal layout for dual last panels / detail refresh buttons if needed
- Modify: `web/i18n/{en,zh-CN,zh-TW,ja,ko}.json`
- Test: `tests/test_i18n.py` for new keys; any existing frontend contract tests

**Copy (zh-CN canonical):**
- Menu: `刷新期权价格` / `刷新期权历史`
- Pages: `期权价格` / `期权历史`
- Vol last summary label: `最近一次波动率刷新（{state}）：...` (adjust `refresh.lastSummary` or add `refresh.volLastSummary`)
- Options last: `最近一次期权价格刷新（{state}）：...` / `最近一次期权历史刷新（{state}）：...`

- [ ] **Step 1: Add i18n key assertions that fail; stub HTML actions if tests cover markup**

- [ ] **Step 2: Implement UI wiring**

- [ ] **Step 3: Run** `pytest tests/test_i18n.py -v` and smoke-check menu handlers manually if no JS test harness

- [ ] **Step 4: Commit**

```bash
git add web/index.html web/js/*.js web/styles.css web/i18n/*.json tests/test_i18n.py
git commit -m "feat(options): split refresh UI and last panels"
```

---

### Task 5: Sweep leftovers + sync prune list

**Files:**
- Modify: `scripts/sync_to_aliyun.py` if it special-cases `options_refresh_status.json` / locks — add prices/history twins, drop monolith names
- Grep-fix: `run_options_rebuild`, `/api/options/refresh`, `options_is_fresh`, `remember(.*options=`, `optionsMenu`, `options_refresh_status`
- Update: `README.md` one-liner on options refresh split (only if README already documents the old button)

- [ ] **Step 1: Grep and fix remaining references; extend sync tests if present**

- [ ] **Step 2: Run** `pytest tests/test_options_refresh_service.py tests/test_options_api.py tests/test_oas_history_api.py tests/test_refresh_stamps.py tests/test_sync_to_aliyun.py tests/test_i18n.py -v`

- [ ] **Step 3: Commit**

```bash
git add -A
git commit -m "chore(options): finish price/history refresh split sweep"
```

---

## Self-review notes

- Spec coverage: split sources, menu, combined/tab, stamps, dual API, parallel, detail buttons, hard history fail, last panels, vol retitle, no combined last — Tasks 1–5.
- Review Focus items pinned in Task 1 (migration), Task 2 (partial OAS), Task 3 (dual locks), Task 4 (combined/tab + abort family).
