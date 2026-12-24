# Options Universe + OAS CLI + Web Prices-Only Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Expand the options ticker universe to S&P 500 ∪ Nasdaq-100 ∪ custom stocks/ETFs, pull OAS Daily only via a market-aware CLI (seed/incr), and make Web options refresh prices-only over that same union.

**Architecture:** `web4_option` owns five config JSON files and a shared universe resolver (dedupe + chips ⊆ union validation + Wikipedia `--refresh-universe`). OAS ingest CLI gains `--mode` / `--market` / `--yes` / sleep / resume. `web4_board` switches chips to `option_chips.json`, stamps `options_prices`, and runs a prices-only background job over `resolve_markets("all")` with no OAS calls and no Web history-refresh surface.

**Tech Stack:** Python 3, urllib/Wikipedia HTML parse (std + existing project HTTP style), FastAPI board refresh locks, pytest, vanilla JS board UI.

**Spec:** `docs/superpowers/specs/2026-10-30-options-universe-oas-cli-prices-only-design.md`  
**Related (partially superseded):** `docs/superpowers/specs/2026-10-29-options-price-history-refresh-split-design.md` and its plan — **do not** ship Web `/refresh/history` or history menu/buttons in this plan.

## Global Constraints

- Paths: universe/chips live under `web4_option/config/`; board imports via existing option-root resolution.
- JSON shape for all five files: `{"tickers": ["AAPL", ...]}` (order preserved; uppercase normalize on load). Optional metadata keys (`updated_at`, `source`) allowed on index universes only.
- `--market` tokens: `sp500` | `ndx100` | `custom_stocks` | `custom_etfs` | `all`; comma-separated multi-select allowed; unknown token → CLI error.
- Chips must be ⊆ deduped union; invalid config fails load/refresh start with a clear error.
- Web prices path must never call OAS; OAS path never goes through board HTTP.
- i18n: update `en`, `zh-CN`, `zh-TW`, `ja`, `ko` together when UI copy changes.
- Update `web4_board/docs/data_ingest/CURRENT.md` §3 when behavior lands (Wikipedia + CLI + prices-only Web).

## Review Focus

- Chip ticker absent from all four universes → load/`option_chip_tickers` raises (or refresh start 400), never silently drop.
- `AAPL` in both SP500 and NDX → prices job and OAS `all` each request it once.
- Seed without `--yes` prints deduped count and exits 0 without HTTP.
- Continuous OAS 429/challenge stops the run, writes a resume ticker list, and leaves already-ok parquet intact.
- Combined / tab / menu「刷新期权价格」never invokes OAS even if history code paths still exist in the tree.

---

### Task 1: Universe config files + resolver + chips validation

**Files:**
- Create: `web4_option/config/universe_sp500.json`, `universe_ndx100.json`, `universe_custom_stocks.json`, `universe_custom_etfs.json`, `option_chips.json`
- Create: `web4_option/config/universe.py` (or `ingest/oas_daily/universe.py` if you prefer package-local — **prefer** `config/universe.py` so board can import without ingest side effects)
- Modify: `web4_option/config/tickers.py` / `web4_board/metrics/options_cache.py` call sites in later tasks
- Remove after migration wired: `web4_option/config/oas_daily_tickers.json` (Task 4/5 may keep a one-release shim; delete by end of Task 5)
- Test: `web4_option/tests/test_universe.py` (create; follow existing pytest layout under `web4_option/tests` or `web4_board/tests` if option tests live there — prefer next to other oas tests)

**Interfaces:**
- Consumes: Path root default = `web4_option` repo root
- Produces:
  - `MARKET_FILES: dict[str, str]` mapping `sp500` → `universe_sp500.json`, etc.
  - `load_market_tickers(market: str, *, root: Path | None = None) -> list[str]`
  - `resolve_markets(markets: str | list[str], *, root: Path | None = None) -> list[str]` — parse comma/`all`, dedupe **first-seen order** across markets in order `sp500, ndx100, custom_stocks, custom_etfs`
  - `load_option_chips(*, root: Path | None = None) -> list[str]`
  - `assert_chips_subset(*, root: Path | None = None) -> None` — raises `ValueError` listing offenders

**Seed file contents (exact):**
- `option_chips.json`: same 12 tickers/order as current `oas_daily_tickers.json`
- `universe_custom_etfs.json`: `SPY`, `QQQ`
- `universe_custom_stocks.json`: `USAR`, `MP`, `RKLB`, `SPCX`, `TSLA`, `GOOGL`, `AAPL`, `IBM`, `GS`, `AMZN`
- `universe_sp500.json` / `universe_ndx100.json`: `{"tickers": []}` placeholders until Task 2 fills them (or Task 2 commits first Wikipedia snapshot in the same PR)

- [ ] **Step 1: Write failing tests**

```python
def test_resolve_markets_all_dedupes_overlap(tmp_path):
    # plant sp500=[AAPL,MSFT], ndx100=[AAPL,NVDA], customs empty
    assert resolve_markets("all", root=tmp_path) == ["AAPL", "MSFT", "NVDA"]

def test_assert_chips_subset_rejects_orphan(tmp_path):
    # chips=[ZZZZ], universes without ZZZZ → ValueError
```

- [ ] **Step 2: Run — expect FAIL**

Run: `pytest web4_option/tests/test_universe.py -v` (adjust path to where you placed the file)

- [ ] **Step 3: Implement JSON files + `config/universe.py`**

- [ ] **Step 4: Run — expect PASS**

- [ ] **Step 5: Commit**

```bash
git add web4_option/config/universe.py web4_option/config/universe_*.json web4_option/config/option_chips.json web4_option/tests/test_universe.py
git commit -m "feat(option): add multi-market universe config and resolver"
```

---

### Task 2: Wikipedia `--refresh-universe`

**Files:**
- Create: `web4_option/ingest/oas_daily/refresh_universe.py` (fetch + parse + atomic write)
- Modify: `web4_option/ingest/oas_daily/__main__.py` — subcommand or flag on `update` is fine; **prefer** top-level `python -m ingest.oas_daily refresh-universe`
- Modify: `web4_option/README.md` — one short section pointing at CLI
- Test: `web4_option/tests/test_refresh_universe.py` (+ HTML fixtures under `tests/fixtures/`)

**Interfaces:**
- Consumes: Task 1 `MARKET_FILES` / write helpers
- Produces:
  - `fetch_wikipedia_html(url: str, *, timeout: float = 45.0) -> str`
  - `parse_sp500_tickers(html: str) -> list[str]`
  - `parse_ndx100_tickers(html: str) -> list[str]`
  - `refresh_index_universes(*, root: Path | None = None) -> dict` with keys `sp500` / `ndx100` → `{status, count, path, error?}`
  - Sources: S&P `https://en.wikipedia.org/wiki/List_of_S%26P_500_companies`; NDX `https://en.wikipedia.org/wiki/Nasdaq-100`
  - On network/parse failure for one index: **leave that JSON unchanged**, record error, non-zero exit if either failed
  - Success write: replace `tickers` list; may set `source` + `updated_at` (ISO date)

- [ ] **Step 1: Failing tests** with fixture HTML snippets (Symbol column / ticker column) asserting sorted-or-table order tickers and “failure leaves file unchanged”

- [ ] **Step 2: Run — expect FAIL**

- [ ] **Step 3: Implement parser + CLI `refresh-universe`**

- [ ] **Step 4: Optionally run live once to populate committed SP500/NDX JSON** (if offline-only CI, commit fixtures-derived lists from a captured run)

- [ ] **Step 5: Run tests — expect PASS; commit**

```bash
git commit -m "feat(option): refresh SP500/NDX universes from Wikipedia"
```

---

### Task 3: OAS CLI seed/incr — market, count, sleep, `--yes`, resume

**Files:**
- Modify: `web4_option/ingest/oas_daily/__main__.py`
- Modify: `web4_option/ingest/oas_daily/pipeline.py` (batch helper OK)
- Create/Modify: resume writer e.g. `data/oas_daily/resume_failed.txt` or `cache/oas_daily_resume.json` under option root — pick one path and document in README
- Test: `web4_option/tests/test_oas_daily_cli.py` (monkeypatch `fetch_history_json` / `run_oas_daily_update`)

**Interfaces:**
- Consumes: `resolve_markets`, `run_oas_daily_update`
- Produces CLI on `update`:
  - `--mode {seed,incr}` (default `incr`)
  - `--market` default `all` for incr; for seed still default `all` unless omitted policy differs — **both default `all`**
  - `--sleep` default `1.5`
  - `--daily-limit` optional int; `0`/absent = no cap
  - `--yes` required to perform network fetches after printing `deduped_count=N`
  - Keep `--ticker SYMBOL` for single-symbol escape hatch (ignores `--market`; still respects `--yes` when network)
  - Deprecate bare `--ticker all` in help text; map `all` → `resolve_markets("all")` for one release
  - Before loop: print market list + `deduped_count`
  - Without `--yes`: exit 0 after print (no HTTP)
  - Sleep between tickers (not before first)
  - On 429 or challenge/non-JSON treated as rate-limit: stop; write remaining tickers to resume file; exit non-zero
  - `--resume` reads that file as ticker list (optional; if deferred, document manual `--market` rerun — **prefer implement `--resume`**)

- [ ] **Step 1: Failing tests** for: no `--yes` → zero fetch calls; dedupe count; sleep called between tickers; simulated 429 → resume file contains remaining

- [ ] **Step 2: Implement CLI batch loop**

- [ ] **Step 3: Run tests — expect PASS; commit**

```bash
git commit -m "feat(option): OAS CLI market modes with confirm and resume"
```

---

### Task 4: Board chips → `option_chips.json`; prices universe = union

**Files:**
- Modify: `web4_board/metrics/options_cache.py` — `load_option_watchlist` / `option_chip_tickers` read `option_chips.json`; add `option_price_universe_tickers()` → `resolve_markets("all")`
- Modify: `web4_option/config/tickers.py` / `ingest/oas_daily/pipeline.load_oas_daily_tickers` — delegate to chips or delete; keep thin shim returning chips for one release if needed
- Modify: tests that plant `oas_daily_tickers.json` → plant new files (`tests/test_options_api.py`, etc.)
- Test: extend `tests/test_options_api.py` chip-order test; add universe-vs-chips test

**Interfaces:**
- Consumes: Task 1 `load_option_chips`, `resolve_markets`, `assert_chips_subset`
- Produces:
  - `option_chip_tickers(...)` → chips only (tabs/search)
  - `option_price_universe_tickers(...)` → deduped union for prices rebuild
  - Call `assert_chips_subset` inside chip load (fail fast)

- [ ] **Step 1: Failing tests** for chips file name + orphan chip error + price universe includes SP500 plant beyond chips

- [ ] **Step 2: Wire loaders; update fixtures**

- [ ] **Step 3: Run** `pytest tests/test_options_api.py tests/test_options_refresh_service.py -v` (expect some refresh tests still on old OAS wiring until Task 5)

- [ ] **Step 4: Commit**

```bash
git commit -m "feat(board): chips from option_chips; prices universe is full union"
```

---

### Task 5: Web prices-only refresh (stamp + service + routes + UI); strip OAS

**Files:**
- Modify: `web4_board/api/refresh_stamps.py` — `options_prices` stamp; migrate legacy `options` → `options_prices`; **do not** add Web `options_history` stamp/job
- Modify: `web4_board/api/options_refresh_service.py` — replace `run_options_rebuild` with `run_options_prices_rebuild` over `option_price_universe_tickers()`; **remove** `_best_effort_oas_daily_update` from this path
- Modify: `web4_board/api/options_routes.py` — `POST/GET .../refresh/prices` (+ status/cancel/last); remove monolithic `/api/options/refresh` (or 410)
- Modify: `web/js/app.js`, `web/js/core.js`, `web/js/options.js`, `web/index.html`, i18n — menu「刷新期权价格」only; **no** history refresh menu/button; combined/tab → prices only; detail page ↻ 价格 only
- Modify: `web4_board/docs/data_ingest/CURRENT.md` §3 — five JSON files, Wikipedia refresh, CLI seed/incr, Web prices-only over union, OAS not via Web
- Modify: `web4_option/README.md` OAS section to match
- Delete: `oas_daily_tickers.json` if shim removed
- Test: `tests/test_refresh_stamps.py`, `tests/test_options_refresh_service.py`, `tests/test_options_api.py`, `tests/test_i18n.py`

**Interfaces:**
- Consumes: Task 4 universe helpers; existing `refresh_option_prices`, `write_options_cache`, RefreshLock pattern
- Produces:
  - Status/lock/last: `options_prices_refresh_*` (mirror vol naming from 2026-10-29 plan Task 2 **prices half only**)
  - `run_options_prices_rebuild(data_dir, *, ticker: str | None = None, force: bool = False) -> None`
  - Full success → `remember(..., options_prices=True)`; single-ticker never stamps
  - Unknown ticker (not in union) → 400
  - No `/api/options/refresh/history*` routes in v1

- [ ] **Step 1: Failing tests** — prices job never calls OAS; full run iterates union not chips; legacy `options` stamp migrates to prices; old refresh route gone

- [ ] **Step 2: Implement stamps + service + routes + UI + CURRENT.md**

- [ ] **Step 3: Run**

```bash
pytest tests/test_refresh_stamps.py tests/test_options_refresh_service.py tests/test_options_api.py tests/test_oas_history_api.py tests/test_i18n.py -v
```

Also run option-side: `pytest web4_option/tests/test_universe.py web4_option/tests/test_refresh_universe.py web4_option/tests/test_oas_daily_cli.py -v`

- [ ] **Step 4: Grep-fix** `oas_daily_tickers`, `run_options_rebuild`, `/api/options/refresh` (non-prices), `_best_effort_oas`

- [ ] **Step 5: Commit**

```bash
git commit -m "feat(board): prices-only options refresh over full universe"
```

---

## Self-review notes

- Spec coverage: 4+1 JSON, Wikipedia refresh + CURRENT.md, CLI modes/confirm/sleep/resume, dedupe, chips ⊆ union, Web prices-only union, no Web history refresh, no cron — Tasks 1–5.
- 2026-10-29 history Web family intentionally omitted (spec Non-goals).
- Review Focus pinned in Tasks 1 (orphan chips), 1/4 (dedupe), 3 (`--yes`, resume), 5 (no OAS on Web).
