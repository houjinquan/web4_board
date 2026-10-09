# Strategy Tune Tab Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Add an admin-only local tab that previews one `p_v_link` parameter change as before/after equity curves across selected markets and books, then optionally writes that one key and rebuilds the market cache.

**Architecture:** A pure parameter catalog validates the fourteen integer keys. A compare function runs the existing next-open backtest twice (committed settings vs one overridden key), slices each equity path with the detail-page range bounds, and returns per-window curves plus metrics. FastAPI exposes preview and keep only when the caller is admin and `WEB4_BOARD_REFRESH_INGEST` is not `0`. The static page is a new hash route `#/tune`.

**Tech Stack:** Python 3.11, FastAPI, pandas, existing `backtest.engine` / `strategy.p_v_link`, vanilla ES modules, ECharts.

## Global Constraints

- One key per confirm. Keys: `atr_n`, `donchian_n`, `min_trend_days`, `width_pct_max`, `l1_climax`, `l3_climax`, `l1_build_max`, `l3_build_max`, `l1_hold_max`, `l3_hold_max`, `l1_stop_suppress_max`, `l3_stop_suppress_max`, `l1_stable_max`, `l3_stable_max`.
- Integers only. `atr_n` and `donchian_n` are 2–250. `min_trend_days` is 1–60. The other eleven keys are 0–100.
- Books, in order: `short`, `long`, `ls`, `ls_rev_all`. Markets follow `config/markets.json` order. Unselected pairs are omitted.
- Confirm does not write `config/settings.json` and does not rebuild cache. Before is the file on disk. After is the draft.
- Execution matches `python -m backtest`: fee 5bp, signal-day position, next-open fill. Curves are fractional return (`equity - 1`), same as the existing return chart.
- Windows, one shared control, default `1Y`: `1M`, `3M`, `6M`, `1Y`, `YTD`, `3Y`, `5Y`, `10Y`. Confirm returns every window. Switching windows does not call the API again. Metrics are recomputed on the sliced equity path (positions carried into the window stay in the path). The window is not written on keep.
- Keep writes only the last confirmed key and value, then rebuilds all seven market caches on this machine. Rebuild failure restores the previous JSON text. A held `data/.refresh.lock` refuses keep with 409 and does not write. No Aliyun sync.
- Preview and keep return 403 when ingest is off, and 401/403 when the caller is not an admin.
- A market with empty parquet is one failed card. Other cards still return.
- Do not commit unless the user asks.

---

### Task 1: Parameter catalog

**Files:**
- Create: `strategy/tune_params.py`
- Test: `tests/test_tune_params.py`

**Interfaces:**
- Consumes: nothing
- Produces: `TUNE_KEYS: tuple[str, ...]`, `TUNE_RANGES: tuple[str, ...]`, `validate_tune_value(key: str, value: object) -> int` raises `ValueError`, `tune_catalog(settings) -> list[dict]` with `key`, `value`, `min`, `max`

- [x] **Step 1: Write the failing test**

```python
import pytest

from strategy.tune_params import TUNE_KEYS, TUNE_RANGES, validate_tune_value


def test_catalog_covers_the_fourteen_keys():
    assert TUNE_KEYS == (
        "atr_n",
        "donchian_n",
        "min_trend_days",
        "width_pct_max",
        "l1_climax",
        "l3_climax",
        "l1_build_max",
        "l3_build_max",
        "l1_hold_max",
        "l3_hold_max",
        "l1_stop_suppress_max",
        "l3_stop_suppress_max",
        "l1_stable_max",
        "l3_stable_max",
    )
    assert TUNE_RANGES == ("1M", "3M", "6M", "1Y", "YTD", "3Y", "5Y", "10Y")


def test_atr_bounds():
    assert validate_tune_value("atr_n", 20) == 20
    with pytest.raises(ValueError):
        validate_tune_value("atr_n", 1)
    with pytest.raises(ValueError):
        validate_tune_value("atr_n", 20.5)
    with pytest.raises(ValueError):
        validate_tune_value("nope", 20)


def test_threshold_bounds():
    assert validate_tune_value("l1_climax", 0) == 0
    assert validate_tune_value("l1_climax", 100) == 100
    with pytest.raises(ValueError):
        validate_tune_value("l1_climax", 101)
    assert validate_tune_value("min_trend_days", 1) == 1
    with pytest.raises(ValueError):
        validate_tune_value("min_trend_days", 61)
```

- [x] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_tune_params.py -q`

Expected: FAIL with import error.

- [x] **Step 3: Write minimal implementation**

`strategy/tune_params.py` defines the two tuples and `validate_tune_value`. Reject `bool` (it is an `int` subclass) and any value whose `int()` round-trip is not exact. Bounds: `atr_n`/`donchian_n` 2–250, `min_trend_days` 1–60, every other key in `TUNE_KEYS` 0–100.

`tune_catalog(settings)` reads `getattr(settings.p_v_link, key)` and returns `{key, value: int(current), min, max}` using the same bounds.

- [x] **Step 4: Run test to verify it passes**

Run: `conda run -n web4_vi pytest tests/test_tune_params.py -q`

Expected: PASS

---

### Task 2: Slice one backtest equity into range windows

**Files:**
- Create: `backtest/tune_windows.py`
- Test: `tests/test_tune_windows.py`

**Interfaces:**
- Consumes: `backtest.engine.SimulateResult`, `backtest.engine.summarize_equity`, `metrics.series.range_window_bounds`, `strategy.tune_params.TUNE_RANGES`
- Produces: `windows_from_simulation(sim, settings) -> dict[str, dict]` keyed by `TUNE_RANGES`. Each value is `{"dates": list[str], "curve": list[float], "metrics": {"total_return", "annualized_return", "sharpe", "max_drawdown"}}`. `curve[i] == equity_rebased[i] - 1`.

- [x] **Step 1: Write the failing test**

Build a `SimulateResult` whose equity is `[1, 1, 2, 2]` on dates `2024-01-02`, `2024-06-03`, `2024-12-02`, `2024-12-31`, `metrics_start_index=1`. Use `load_settings()`. Assert the `1M` window (last `range_trading_days["1M"]` bars of the post-start series, or the whole tail if shorter) rebases so its first curve point is `0.0`, and `metrics["total_return"]` matches the last curve point.

- [x] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_tune_windows.py -q`

Expected: FAIL with import error.

- [x] **Step 3: Write minimal implementation**

Take `sim.equity[start:]` and `sim.dates[start:]`. Rebase by dividing by the first positive equity. Call `range_window_bounds` on those dates. For each code in `TUNE_RANGES`, slice inclusive, rebase again by the window's first equity, set `curve` to `equity - 1`, and call `summarize_equity` for the four metrics. Drop buy-and-hold fields from the payload.

- [x] **Step 4: Run test to verify it passes**

Run: `conda run -n web4_vi pytest tests/test_tune_windows.py -q`

Expected: PASS

---

### Task 3: Before/after compare

**Files:**
- Create: `backtest/tune.py`
- Test: `tests/test_tune_compare.py`

**Interfaces:**
- Consumes: `validate_tune_value`, `windows_from_simulation`, `backtest.runner.run_market` is not used directly. Use `compute_p_v_link`, `simulate_positions`, `_ohlc_lists`, `_settings_pair`, `_book_for_strategy` from `backtest.runner`.
- Produces:
  - `compare_tune(bars_by_market: dict[str, DataFrame], *, settings, parameter: str, value: int, market_ids: list[str], strategies: list[str]) -> dict`
  - Return shape: `{"parameter", "committed", "draft", "cards": [{"market_id", "strategy", "error", "windows"}]}`
  - `error` is `null` or `"empty_bars"`. `windows` is `null` when `error` is set.
  - Card order is the order of `market_ids`, then the order of `strategies`.

- [x] **Step 1: Write the failing test**

Use `tests/test_backtest_runner.py`'s bar builder pattern (OHLC columns the strategy already accepts). Call `compare_tune` with `atr_n` changed to a different in-range integer, one market, strategies `["long", "ls"]`. Assert two cards in that order, both `error is None`, both contain all eight `TUNE_RANGES`, and `1Y.metrics` has `total_return`. A second call with an empty frame yields `error == "empty_bars"` and does not drop a sibling market.

- [x] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_tune_compare.py -q`

Expected: FAIL with import error.

- [x] **Step 3: Write minimal implementation**

Validate the key and value. Reject unknown strategy names with `ValueError`. For each market, if bars are missing or empty, emit one error card per requested strategy. Otherwise compute `p_v_link` at most twice per settings object (default vs `ls_rev_all`), simulate each requested book once, and attach `windows_from_simulation`. Do this for committed settings and for `dataclasses.replace` of `p_v_link` with the new value. Pair them into `windows[range] = {"before": ..., "after": ...}`.

- [x] **Step 4: Run test to verify it passes**

Run: `conda run -n web4_vi pytest tests/test_tune_compare.py -q`

Expected: PASS

---

### Task 4: Keep one key, rebuild, roll back

**Files:**
- Modify: `backtest/tune.py`
- Test: `tests/test_tune_keep.py`

**Interfaces:**
- Consumes: `validate_tune_value`, `metrics.build_cache.rebuild_market_cache`, `write_market_cache`, `rebuild_summary`, `write_summary_cache`, `storage.file_lock.RefreshLock`, `config.load_markets`
- Produces: `keep_tune_value(config_path: Path, data_dir: Path, parameter: str, value: int) -> int` returns the written value. Raises `FileExistsError` subclass or a dedicated `TuneLockError` when `data_dir / ".refresh.lock"` exists. On rebuild exception, restores the original file bytes and re-raises.

- [x] **Step 1: Write the failing test**

Copy `config/settings.json` into `tmp_path`. Call `keep_tune_value` with `atr_n=30` while monkeypatching `rebuild_market_cache` to raise. Assert the file bytes are unchanged. Then let rebuild return a tiny dict and `rebuild_summary` return `{"markets": []}`. Assert only `p_v_link.atr_n` changed to `30` and the rest of the JSON is intact. Hold a `RefreshLock` on `tmp_path / ".refresh.lock"` and assert keep raises before the file changes.

- [x] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_tune_keep.py -q`

Expected: FAIL with missing `keep_tune_value`.

- [x] **Step 3: Write minimal implementation**

Read the original bytes. `json.loads`, set `raw["p_v_link"][parameter]` to the validated int, atomic-write via a `.tmp` replace. Then rebuild every market from `load_markets()` into `data_dir`. On any exception, write the original bytes back and re-raise. Check the lock before the first write.

- [x] **Step 4: Run test to verify it passes**

Run: `conda run -n web4_vi pytest tests/test_tune_keep.py -q`

Expected: PASS

---

### Task 5: HTTP API

**Files:**
- Create: `api/tune_routes.py`
- Modify: `api/main.py` (include the router)
- Test: `tests/test_tune_api.py`

**Interfaces:**
- Consumes: `compare_tune`, `keep_tune_value`, `tune_catalog`, `verify_admin`, `ingest_enabled`, `load_settings`, `load_markets`, `read_bars`
- Produces:
  - `GET /api/tune/catalog` → `{"parameters": [...], "markets": [...], "strategies": ["short","long","ls","ls_rev_all"], "ranges": [...]}`
  - `POST /api/tune/preview` body `{parameter, value, markets, strategies}` → compare payload
  - `POST /api/tune/keep` body `{parameter, value}` → `{"parameter", "value"}`
  - Ingest off: 403 `detail="local_only"`. No token: 401. Non-admin: 403. Bad key or range: 400. Lock held on keep: 409.

- [x] **Step 1: Write the failing test**

Follow `tests/test_api_routes.py::_admin_headers`. With ingest left at default (`!= "0"`), catalog returns `atr_n` and seven market ids. Preview with an out-of-range value returns 400 and does not require parquet. Set `WEB4_BOARD_REFRESH_INGEST=0` and assert preview and keep return 403. Register a non-admin and assert 403.

- [x] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_tune_api.py -q`

Expected: FAIL with 404.

- [x] **Step 3: Write minimal implementation**

Router prefix `/api/tune`. Shared dependency: admin, then ingest check. Preview loads bars with `storage.parquet_store.read_bars` for each requested market id that exists in `load_markets()`; unknown ids are 400. Keep calls `keep_tune_value(CONFIG_DIR / "settings.json", data_dir, ...)`. Map `TuneLockError` to 409 and `ValueError` to 400.

- [x] **Step 4: Run test to verify it passes**

Run: `conda run -n web4_vi pytest tests/test_tune_api.py tests/test_tune_params.py tests/test_tune_windows.py tests/test_tune_compare.py tests/test_tune_keep.py -q`

Expected: PASS

---

### Task 6: Tune tab

**Files:**
- Create: `web/js/tune.js`
- Modify: `web/js/core.js` (`parseHash`, `renderTabs`), `web/js/app.js` (`render`, `routeTo`), `web/js/state.js` (tune selection state), `web/styles.css`, `web/i18n/zh-CN.json`, `web/i18n/zh-TW.json`, `web/i18n/en.json`, `web/i18n/ja.json`, `web/i18n/ko.json`
- Modify: `README.md` with the tab, the two endpoints, and the local-only keep rule

**Interfaces:**
- Consumes: `GET /api/tune/catalog`, `POST /api/tune/preview`, `POST /api/tune/keep`, `isAdmin`, `rangePillsHtml` pattern, `chartTheme` / `ensureChart`
- Produces: hash `#/tune` visible only when `isAdmin()` is true. The panel lists markets and books all checked, a parameter select, a number input showing the committed value, Confirm / Keep / Discard. Confirm stores the request body it sent. Keep stays disabled until that body is the current form state. Discard clears charts and restores the input. After a successful keep, charts clear, the input shows the new committed value, and Keep is disabled. Range pills default to `1Y` and only re-render the stored payload.

- [x] **Step 1: Render the route for admins**

`parseHash`: `parts[0] === "tune"` returns `{view: "tune"}`. `renderTabs` appends `{id: "tune", href: "#/tune", active: route.view === "tune"}` only when `isAdmin()`. `app.js` `render` calls `renderTune()` for that view. `routeTo` does not fetch market detail for it.

- [x] **Step 2: Panel behavior**

On first paint, `POST` is not sent. `GET /api/tune/catalog` fills the controls. Confirm `POST /api/tune/preview` with the checked ids. Paint one card per returned card, in response order. Each card title is the market name plus the book. Two lines: committed uses the existing primary line, draft uses a second color. Metrics row is four groups of 前 / 后 / 差. Color return, annualized, and Sharpe deltas by sign. Color the drawdown delta by `-(after - before)` so a shallower drawdown (less negative, or a positive delta of a negative number that moves toward zero) is the positive class. Failed cards show the error and no chart.

- [x] **Step 3: i18n**

Add `tabs.tune` and a `tune` object (title, confirm, keep, discard, before, after, delta, localOnly, lockBusy, rebuilt, failed) to all five locale files. zh-CN copy is the source. Other locales get a short equivalent, not an empty string.

- [x] **Step 4: README**

Under the P_V_LINK section, add the tab: admin, local ingest only, preview does not write settings, keep writes one key and rebuilds cache, no auto sync.

- [x] **Step 5: Verify**

Run: `conda run -n web4_vi pytest tests/test_tune_api.py tests/test_tune_params.py tests/test_tune_windows.py tests/test_tune_compare.py tests/test_tune_keep.py tests/test_api_routes.py -q`

Expected: PASS. Then load `#/tune` as admin on `127.0.0.1:8080` and confirm a one-market preview paints two curves. If the dev server is not running, say so and do not claim the browser check passed.
