# Yahoo Price Seed for Options Chips Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Chip-list tickers with no main option parquet get Yahoo-seeded OHLC parquet + board cache so the options main price chart renders (GOOGL etc.), without merging OAS into the main store.

**Architecture:** Extend `refresh_option_prices` so an empty/absent stored frame triggers a full-depth Yahoo backfill and `upsert_price_columns` (seed). Existing dated frames keep the min(Date)−7d overlap path. `run_options_rebuild` already writes cache on `ok` and runs best-effort OAS. Frontend adds a price-only footnote when OHLC exists but option features do not.

**Tech Stack:** FastAPI board API, pandas/parquet via `web4_option.storage.option_store`, yfinance (`fetch_yahoo_ohlc`), board options cache JSON, vanilla JS + i18n JSON.

**Spec:** `docs/superpowers/specs/2026-10-28-yahoo-price-seed-options-design.md`

## Global Constraints

- Do **not** merge `data/oas_daily/` into `data/parquet/` or reverse-write OAS columns into main parquet.
- Do **not** relocate or delete `data/{TICKER}/` workspaces this round.
- Do **not** re-enable OptionCharts ingest; do not refresh option volume/OI columns on this path.
- Single chip source remains `web4_option/config/oas_daily_tickers.json`.
- Seed depth = `settings.backfill_years` (currently `20` in `config/settings.json`).
- Existing tests that assert “no parquet → skipped” must be **rewritten** to the seed behavior; do not leave contradictory assertions.

## Review Focus

- Yahoo returns empty on seed → ticker stays `failed`, no half-written expectation beyond `upsert` not called / parquet still absent.
- Seed start date uses calendar years from settings, not trading-day count.
- Partial rebuild still keeps full chip list in summary (`summary_tickers`).
- Price-only cache must not put ticker in `summary.missing` (file exists and `"missing": false`).
- Frontend price-only footnote must not replace OAS History load on series 404.

## File map

| File | Role |
|------|------|
| `api/options_refresh_service.py` | Seed branch in `refresh_option_prices`; docstring update |
| `tests/test_options_refresh_service.py` | Replace skip-on-missing tests with seed tests; keep overlap test |
| `web/js/options.js` | Price-only footnote when series present but option features absent |
| `web/i18n/{zh-CN,zh-TW,en,ja,ko}.json` | `options.priceOnly` (or equivalent) copy |
| `tests/test_i18n.py` | Assert new key + footnote branch present |
| `tests/test_options_api.py` | Optional: price-only cache → not in summary.missing (if not already covered) |

---

### Task 1: Yahoo seed when main parquet is empty

**Files:**
- Modify: `api/options_refresh_service.py` (`refresh_option_prices`)
- Test: `tests/test_options_refresh_service.py`

**Interfaces:**
- Consumes: `fetch_yahoo_ohlc(symbol, start=...)`, `upsert_price_columns`, `settings.backfill_years`, `read_stored_frame` (empty DF when file absent)
- Produces: `refresh_option_prices(...) -> {"ok","failed","skipped"}` where absent/empty store with successful Yahoo upsert lands in `ok`, not `skipped`

- [x] **Step 1: Write the failing tests**

In `tests/test_options_refresh_service.py`:

1. Replace `test_no_parquet_is_skipped_without_calling_yahoo` with `test_no_parquet_seeds_via_yahoo_backfill`:
   - No parquet for `GOOGL`
   - Fake Yahoo returns ≥1 OHLC row
   - Assert Yahoo was called
   - Assert `start` equals `(date.today() - relativedelta(years=settings.backfill_years)).isoformat()` **or** the project’s existing equivalent (calendar years from `backfill_years`; if board already has a helper for backfill start, use that)
   - Assert `report["ok"] == ["GOOGL"]` and `skipped` does not contain `GOOGL`
   - Assert `read_stored_frame` has non-null `close`

2. Update `test_refresh_writes_prices_and_skips_missing_file`:
   - Keep USAR overlap assert (`min Date − 7d`)
   - Change QQQ expectation from `skipped` to **seeded `ok`** (or drop QQQ from that test and leave seeding to the dedicated test)

3. Keep a test that Yahoo empty on seed → `failed`, parquet still absent/empty closes.

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi python -m pytest tests/test_options_refresh_service.py::test_no_parquet_seeds_via_yahoo_backfill -q --tb=short`  
Expected: FAIL (still skipped / Yahoo not called)

- [ ] **Step 3: Implement seed branch in `refresh_option_prices`**

In `api/options_refresh_service.py`, when frame is empty or has no dates:

- Compute `start` from `settings.backfill_years` (same calendar-year convention as other board Yahoo backfills if one exists; otherwise `pd.Timestamp.today().normalize() - pd.DateOffset(years=int(settings.backfill_years))`).
- Call `fetch_yahoo_ohlc` / normalize / `upsert_price_columns` as on the existing path.
- Append to `ok` on success; `failed` on empty Yahoo or upsert error.
- Do **not** append to `skipped` for the empty-store case.
- Update the function docstring: empty store → seed, not skip.

Leave the dated-frame path (`min(Date) - 7d`) unchanged.

- [ ] **Step 4: Run refresh tests**

Run: `conda run -n web4_vi python -m pytest tests/test_options_refresh_service.py -q --tb=short`  
Expected: PASS

- [ ] **Step 5: Commit** (only if user asked to commit)

```bash
git add api/options_refresh_service.py tests/test_options_refresh_service.py
git commit -m "feat(options): seed Yahoo OHLC when main parquet is empty"
```

---

### Task 2: Confirm price-only cache + summary missing semantics

**Files:**
- Modify only if needed: `metrics/options_cache.py`, `api/options_routes.py`
- Test: `tests/test_options_api.py` (or extend refresh rebuild test)

**Interfaces:**
- Consumes: Task 1 `ok` → existing `write_options_cache` in `run_options_rebuild`
- Produces: cache JSON with `missing: false` when closes exist; summary `missing` excludes that ticker

- [ ] **Step 1: Write failing test for price-only parquet → cache not missing**

Plant only Yahoo-style price columns (via `upsert_price_columns` / minimal frame with `Date`+`close`) for a chip ticker with **no** `Option Volume Total`, call `write_options_cache` / `build_ticker_cache`, assert:

- `payload["missing"] is False`
- `series_by_range["ALL"]["dates"]` non-empty
- `GET /api/options` (TestClient) does not list that ticker in `missing`
- Optional: `donchian` / `turtle` keys present (channels computable from OHLC)

If current code already passes, keep the test as a regression lock (no production change).

- [ ] **Step 2: Run test**

Run: `conda run -n web4_vi python -m pytest tests/test_options_api.py -k price_only -q --tb=short`  
Expected: PASS (or FAIL only if a real gap exists — then fix `build_ticker_cache` / summary missing detection minimally)

- [ ] **Step 3: Fix only if required**

Likely no change: `build_ticker_cache` already sets `missing=False` when priced rows exist; `_summary_from_disk` uses cache head `missing` flag. If process_bars crashes without option columns, guard so price-only universe stays empty and channels still attach.

- [ ] **Step 4: Commit** (if user asked)

```bash
git add tests/test_options_api.py metrics/options_cache.py
git commit -m "test(options): lock price-only cache as non-missing"
```

---

### Task 3: Frontend price-only footnote

**Files:**
- Modify: `web/js/options.js`
- Modify: `web/i18n/zh-CN.json`, `zh-TW.json`, `en.json`, `ja.json`, `ko.json`
- Test: `tests/test_i18n.py`

**Interfaces:**
- Consumes: series payload with `ohlc_available` / dates / `option_missing`
- Produces: footnote text from `t("options.priceOnly")` when price is shown but option features are absent

- [ ] **Step 1: Add i18n key + failing structural test**

Add `options.priceOnly` in all five locale files, e.g. zh-CN: `仅有 Yahoo 价格；期权特征未就绪（OptionCharts 已停用）`.

In `tests/test_i18n.py`, assert:

- key exists in all locales
- `options.js` references `options.priceOnly`
- when painting a successful series that is price-only, footnote uses that key (string presence / branch near `footnote("fn-opt-price"`)

- [ ] **Step 2: Run test to fail**

Run: `conda run -n web4_vi python -m pytest tests/test_i18n.py -k priceOnly -q --tb=short`  
Expected: FAIL

- [ ] **Step 3: Implement footnote branch in `loadOptionsSeries`**

After a successful series load:

- If `ohlc_available` (or non-empty closes) **and** option features absent (e.g. every `option_missing` is true, or no non-null option volume proxy in daily), set `fn-opt-price` to `t("options.priceOnly")` (still may append source/as_of if existing helper allows).
- Do not mark chip missing.
- Keep `loadAndPaintOasHistory` on the 404 path (already landed).

- [ ] **Step 4: Run i18n + related tests**

Run: `conda run -n web4_vi python -m pytest tests/test_i18n.py tests/test_options_refresh_service.py -q --tb=line`  
Expected: PASS

- [ ] **Step 5: Commit** (if user asked)

```bash
git add web/js/options.js web/i18n/*.json tests/test_i18n.py
git commit -m "feat(options): footnote when only Yahoo price is available"
```

---

### Task 4: End-to-end verification on local board

**Files:** none required (manual / one-off script OK; do not commit ad-hoc probes)

- [ ] **Step 1: Refresh one missing chip**

With API on `127.0.0.1:8080` (admin auth as you already use for refresh), force options refresh for `GOOGL` **or** run the Python rebuild entry used in this repo for a single ticker.

- [ ] **Step 2: Assert disk + API**

- `web4_option/data/parquet/GOOGL.parquet` exists with `close`
- `web4_board/data/cache/options/GOOGL.json` has `"missing": false`
- `GET /api/options/GOOGL?range=ALL` → 200, non-empty `dates`
- `GET /api/options/GOOGL/oas-history` → still non-empty (unchanged lane)

- [ ] **Step 3: UI check**

Open `#/options/GOOGL`: main price chart draws; footnote shows price-only copy; Options History still draws; P_OPTION_LINK table empty/flat; Donchian/Turtle selectable with channels.

- [ ] **Step 4: Repeat smoke for one legacy ticker (e.g. QQQ)**

Confirm overlap refresh path and existing option features still work (no regression to skipped/seed).

---

## Self-review checklist

- Spec goals 1–4 each map to Tasks 1–3 (+ Task 4 verify).
- Non-goals explicitly avoided (no OAS merge, no folder move).
- Contradictory old tests updated in Task 1.
- Review Focus items covered by Task 1 empty-Yahoo failure, Task 2 summary missing, Task 3 footnote + prior OAS 404 test.
