# Tune Groups Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Split `p_v_link` into four group files and let the strategy-tune page edit every integer key for one group at a time, with a locked rebuild that reports progress.

**Architecture:** `load_settings().p_v_link` stays the index file so callers that are not market-specific keep working. Market cache rebuild and the all-market backtest bind `term` to `index` and every other board to its own file. Preview compares one group's saved file with a dict of overrides. Keep computes every market in that group in memory, then writes the group file, market caches, and summary together, while a separate tune status file drives the existing refresh banner.

**Tech Stack:** Python 3.11, FastAPI, pandas, existing `strategy.p_v_link` / `backtest.tune`, vanilla ES modules, the five `web/i18n/*.json` packs.

**Spec:** `docs/superpowers/specs/2026-10-15-web4-board-tune-groups-design.md`

## Global Constraints

- Groups, in order: `index`, `us_equity`, `asset`, `bond`. `term` uses `index`. Files: `config/p_v_link/{group}.json`, each a flat `p_v_link` object. Remove `p_v_link` from `config/settings.json`.
- Editable keys stay `TUNE_KEYS` (14). Bounds stay `atr_n` and `donchian_n` 2–250, `min_trend_days` 1–60, the other eleven 0–100. Integers only.
- Index default checked ids, in `markets.json` order: `us_dji_vxd`, `us_spx_vix`, `us_spx_vixeq`, `us_ndx_vxn`, `us_rut_rvx`, `us_efa_vxefa`, `jp_n225_jniv`, `hk_hsi_vhsi`, `hk_hscei_vhscei`, `us_fxi_vxfxi`, `us_ewz_vxewz`, `us_eem_vxeem`, `us_smh_vxsmh`, `us_gdx_vxgdx`. Other groups default to every market in the group. Books default to `short`, `long`, `ls`, `ls_rev_all`.
- Preview does not write files. Keep writes only the active group file and rebuilds only that group's markets (index includes the six term markets). Failure restores the group file and any cache bytes already replaced.
- Keep holds `data/.refresh.lock`, returns 409 when the lock is already held, and reports progress in `data/cache/tune_status.json`. Banner copy: `正在保留 {page}…（{done}/{total}）· {item}`.
- Short names: zh-CN `标普成分股`, zh-TW `標普成分股`, en `S&P constituents`, ja `S&P構成銘柄`, ko `S&P 구성종목`. Full `markets.us_spx_vixeq` strings stay.
- Dialog copy: `当前修改尚未保留，切换后会丢失。` Range error: `须在 {min}–{max}`.
- Do not commit unless the user asks.

## Review Focus

- A keep that crashes after the group file is replaced and before cache restore runs can leave the new file with old caches; the restore path in Task 4 covers exceptions, not a killed process.
- Options signals keep using `load_settings().p_v_link` (the index file). Changing an equity parameter does not change the options board.
- Preview during a running keep still reads the file on disk, so it shows the pre-keep parameters until the commit step.
- The tune page's confirm/keep enablement is enforced in the browser. A hand-built `POST /api/tune/keep` can write any in-range overrides.
- Reopening `#/tune` resets the in-memory session. A reload of the document does the same because the session is not stored.

---

### Task 1: Group files and loader

**Files:**
- Create: `config/p_v_link/index.json`
- Create: `config/p_v_link/us_equity.json`
- Create: `config/p_v_link/asset.json`
- Create: `config/p_v_link/bond.json`
- Modify: `config/settings.json`
- Modify: `config/__init__.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Consumes: current `settings.json` `p_v_link` object and `PVLinkSettings`
- Produces: `PV_LINK_GROUPS: tuple[str, ...] = ("index", "us_equity", "asset", "bond")`; `group_for_board(board: str) -> str` (`term` → `index`); `load_p_v_link(group: str, config_dir: Path | None = None) -> PVLinkSettings`; `settings_for_market(settings: Settings, market_id: str, config_dir: Path | None = None) -> Settings`; `load_settings().p_v_link` reads the index file

- [ ] **Step 1: Write the failing test**

Add to `tests/test_config.py`:

```python
def test_p_v_link_groups_share_index_for_term(tmp_path):
    from config import PV_LINK_GROUPS, group_for_board, load_p_v_link, settings_for_market, load_settings
    assert PV_LINK_GROUPS == ("index", "us_equity", "asset", "bond")
    assert group_for_board("term") == "index"
    assert group_for_board("us_equity") == "us_equity"
    equity = load_p_v_link("us_equity")
    assert equity.atr_n == load_settings().p_v_link.atr_n
    bound = settings_for_market(load_settings(), "us_spx_vix1d")
    assert bound.p_v_link == load_p_v_link("index")
    assert "p_v_link" not in json.loads((CONFIG_DIR / "settings.json").read_text(encoding="utf-8"))


def test_load_p_v_link_rejects_unknown_group_and_missing_key(tmp_path):
    from config import load_p_v_link
    dest = tmp_path / "p_v_link"
    dest.mkdir()
    (dest / "index.json").write_text("{}", encoding="utf-8")
    with pytest.raises(KeyError):
        load_p_v_link("nope", tmp_path)
    with pytest.raises(KeyError):
        load_p_v_link("index", tmp_path)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_config.py::test_p_v_link_groups_share_index_for_term tests/test_config.py::test_load_p_v_link_rejects_unknown_group_and_missing_key -v`

Expected: FAIL, `PV_LINK_GROUPS` or `group_for_board` is missing.

- [ ] **Step 3: Implement the loader**

Copy the current `p_v_link` object into all four JSON files, then delete that key from `settings.json`. `load_settings` sets `p_v_link=load_p_v_link("index", config_dir)`. `load_p_v_link` reads `config_dir / "p_v_link" / f"{group}.json"` and builds `PVLinkSettings` with the same conversions `_min_trend_days` already uses. `settings_for_market` returns `dataclasses.replace(settings, p_v_link=load_p_v_link(group_for_board(get_market(market_id, config_dir).board), config_dir))`.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_config.py -v`

Expected: PASS, including the existing `test_p_v_link_settings` value assertions.

### Task 2: Market cache uses the group file

**Files:**
- Modify: `metrics/build_cache.py`
- Modify: `backtest/runner.py` (`run_all_markets` only)
- Test: `tests/test_build_cache.py`

**Interfaces:**
- Consumes: `settings_for_market`
- Produces: `rebuild_market_cache(..., bind_group: bool = True)`. `bind_group=True` replaces `p_v_link` via `settings_for_market` before any series math. `bind_group=False` keeps the passed `settings.p_v_link`. `run_all_markets` calls `settings_for_market` once per market and passes that settings into `run_market`.

- [ ] **Step 1: Write the failing test**

```python
def test_rebuild_binds_group_unless_draft(tmp_path, monkeypatch):
    from dataclasses import replace
    from config import load_settings
    from metrics.build_cache import rebuild_market_cache
    from storage.parquet_store import upsert_bars

    df = pd.DataFrame({
        "date": pd.date_range("2026-01-01", periods=30, freq="B"),
        "underlying_close": [100 + i for i in range(30)],
        "vol_close": [20 + i * 0.05 for i in range(30)],
        "source": ["test"] * 30,
    })
    upsert_bars("us_aapl_vxapl", df, tmp_path)
    seen = []

    def capture(bars, range_code, settings):
        seen.append(settings.p_v_link.atr_n)
        return {"dates": [], "underlying_return_pct": []}

    monkeypatch.setattr("metrics.build_cache.build_series_payload", capture)
    monkeypatch.setattr(
        "metrics.build_cache.settings_for_market",
        lambda settings, market_id, config_dir=None: replace(settings, p_v_link=replace(settings.p_v_link, atr_n=7)),
    )
    rebuild_market_cache("us_aapl_vxapl", tmp_path, load_settings())
    assert seen[0] == 7
    seen.clear()
    draft = replace(load_settings(), p_v_link=replace(load_settings().p_v_link, atr_n=9))
    rebuild_market_cache("us_aapl_vxapl", tmp_path, draft, bind_group=False)
    assert seen[0] == 9
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_build_cache.py::test_rebuild_binds_group_unless_draft -v`

Expected: FAIL, `rebuild_market_cache` does not accept `bind_group` or does not call `settings_for_market`.

- [ ] **Step 3: Bind in `rebuild_market_cache` and `run_all_markets`**

At the start of `rebuild_market_cache`, when `bind_group` is true, assign `settings = settings_for_market(settings, market_id)`. In `run_all_markets`, pass `settings_for_market(settings, m.id)` into `run_market`. Leave `run_market` itself unchanged so explicit test settings still apply.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_build_cache.py tests/test_backtest_runner.py -v`

Expected: PASS.

### Task 3: Multi-key preview

**Files:**
- Modify: `backtest/tune.py` (`compare_tune`, `_draft_settings`)
- Modify: `tests/test_tune_compare.py`
- Test: `tests/test_tune_compare.py`

**Interfaces:**
- Consumes: `validate_tune_value`
- Produces: `settings_with_overrides(settings: Settings, overrides: dict[str, int]) -> Settings`; `compare_tune(..., overrides: dict[str, int], ...)` returns `overrides`, `committed` as `{key: previous int}`, and the same `cards` shape. The single `parameter` / `value` arguments are removed.

- [ ] **Step 1: Write the failing test and update the existing call**

Change `test_compare_pairs_books_and_skips_empty_market` to pass `overrides={"atr_n": 30}` and assert `out["committed"] == {"atr_n": 3}` and `out["draft"]` is absent. Add:

```python
def test_compare_applies_two_overrides_together():
    settings = _tiny_settings()
    out = compare_tune(
        {"us_spx_vix": _bars()},
        settings=settings,
        overrides={"atr_n": 30, "donchian_n": 40},
        market_ids=["us_spx_vix"],
        strategies=["ls"],
    )
    assert out["committed"] == {"atr_n": 3, "donchian_n": 3}
    assert out["overrides"] == {"atr_n": 30, "donchian_n": 40}
    assert out["cards"][0]["error"] is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_tune_compare.py -v`

Expected: FAIL, unexpected keyword `overrides`.

- [ ] **Step 3: Implement `settings_with_overrides` and switch `compare_tune`**

Validate every override, then `replace` those fields on `settings.p_v_link`. Before/after simulations use the saved settings and the replaced settings. Empty `overrides` raises `ValueError`.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_tune_compare.py -v`

Expected: PASS.

### Task 4: Keep job, progress, and rollback

**Files:**
- Modify: `backtest/tune.py`
- Modify: `tests/test_tune_keep.py`
- Test: `tests/test_tune_keep.py`

**Interfaces:**
- Consumes: `settings_with_overrides`, `rebuild_market_cache(..., bind_group=False)`, `markets_for_group` (defined in this task)
- Produces: `markets_for_group(group: str, config_dir: Path | None = None) -> list[MarketConfig]` in `markets.json` order, index group = boards `index` and `term`; `read_tune_status(data_dir: Path) -> dict`; `run_tune_keep(data_dir: Path, group: str, overrides: dict[str, int], config_dir: Path | None = None) -> None`. Status keys: `state` (`idle`/`running`/`done`/`failed`), `group`, `progress` `{done, total}`, `item_id`, `error`. `done` is markets finished; `item_id` is the market being rebuilt. Total is `len(markets_for_group(group))`.

`run_tune_keep` computes every payload with the in-memory draft before writing. It writes the group file, then each market cache, then the summary. Any exception restores the original group-file bytes, the original market-cache bytes (delete a cache that did not exist), and the original summary bytes, then sets `state` to `failed`. A held refresh lock raises `TuneLockError` before any write. The caller of `run_tune_keep` owns lock acquire and release; this function only checks and writes status.

Remove `keep_tune_value`. Update `test_keep_rolls_back_when_rebuild_fails` and `test_keep_writes_only_one_key` to call `run_tune_keep` on a copied `us_equity.json` and assert `index.json` is untouched.

- [ ] **Step 1: Write the failing test**

```python
def test_keep_equity_does_not_touch_index_and_counts_group(tmp_path, monkeypatch):
    from backtest.tune import markets_for_group, read_tune_status, run_tune_keep
    assert [m.id for m in markets_for_group("us_equity")] == [
        "us_aapl_vxapl", "us_amzn_vxazn", "us_googl_vxgog", "us_gs_vxgs", "us_ibm_vxibm",
    ]
    assert len(markets_for_group("index")) == 23
    group_dir = tmp_path / "p_v_link"
    group_dir.mkdir()
    for name in ("index", "us_equity", "asset", "bond"):
        (group_dir / f"{name}.json").write_bytes((CONFIG_DIR / "p_v_link" / f"{name}.json").read_bytes())
    index_before = (group_dir / "index.json").read_bytes()
    seen = []

    def fake_rebuild(market_id, data_dir, settings, bind_group=True):
        seen.append((market_id, settings.p_v_link.atr_n, bind_group))
        return {"id": market_id}

    monkeypatch.setattr("backtest.tune.rebuild_market_cache", fake_rebuild)
    monkeypatch.setattr("backtest.tune.rebuild_summary", lambda *_a, **_k: {"markets": []})
    monkeypatch.setattr("backtest.tune.write_market_cache", lambda *_a, **_k: None)
    monkeypatch.setattr("backtest.tune.write_summary_cache", lambda *_a, **_k: None)
    run_tune_keep(tmp_path, "us_equity", {"atr_n": 30}, config_dir=tmp_path)
    assert [row[0] for row in seen] == [m.id for m in markets_for_group("us_equity")]
    assert seen[0][1] == 30 and seen[0][2] is False
    written = json.loads((group_dir / "us_equity.json").read_text(encoding="utf-8"))
    assert written["atr_n"] == 30
    assert (group_dir / "index.json").read_bytes() == index_before
    assert read_tune_status(tmp_path)["state"] == "done"
    assert read_tune_status(tmp_path)["progress"] == {"done": 5, "total": 5}
```

Add a second test: `fake_rebuild` raises `RuntimeError` on the second market; `us_equity.json` bytes match the copy; `state == "failed"`.

Add a third test: `write_market_cache` writes the payload, then raises on the second call; both the group file and the first cache file are restored to their prior bytes.

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_tune_keep.py -v`

Expected: FAIL, `run_tune_keep` is missing.

- [ ] **Step 3: Implement `markets_for_group`, status IO, and `run_tune_keep`**

Status file: `data_dir / "cache" / "tune_status.json"`. Missing file reads as idle. Update `item_id` and `done` before each rebuild and after it finishes. Commit uses the restore algorithm above. Do not write the group file until every in-memory rebuild has returned.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_tune_keep.py -v`

Expected: PASS.

### Task 5: Tune API

**Files:**
- Modify: `api/tune_routes.py`
- Modify: `strategy/tune_params.py` (`INDEX_DEFAULT_MARKETS`)
- Modify: `tests/test_tune_api.py`
- Test: `tests/test_tune_api.py`

**Interfaces:**
- Consumes: `run_tune_keep`, `read_tune_status`, `markets_for_group`, `compare_tune`, `settings_with_overrides`, `load_p_v_link`
- Produces: `INDEX_DEFAULT_MARKETS` as the 14 ids in Global Constraints. `GET /api/tune/catalog?group=index` returns `group`, `groups`, `parameters`, `markets` (`id`, `board`), `strategies`, `ranges`, `defaults`. `POST /api/tune/preview` body `{group, overrides, markets, strategies}`. `POST /api/tune/keep` body `{group, overrides}` returns 202 and the running status; the background task acquires the refresh lock, calls `run_tune_keep`, and releases the lock. `GET /api/tune/status` returns the tune status. A running status whose lock is not held is rewritten to idle.

- [ ] **Step 1: Write the failing test**

Replace the catalog assertion of seven markets. Assert `group=index` lists 23 markets and `defaults.markets` equals `INDEX_DEFAULT_MARKETS`. Assert `group=us_equity` defaults to all five equity ids. Preview with `markets: ["us_aapl_vxapl"]` and `group: "index"` returns 400 `unknown_market`. Preview with `overrides: {"atr_n": 1}` returns 400. Keep with the lock held returns 409. `GET /api/tune/status` on a fresh data dir returns `state: idle`.

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_tune_api.py -v`

Expected: FAIL, catalog shape or status route missing.

- [ ] **Step 3: Implement the routes**

Delete `TUNE_MARKET_IDS`. Catalog parameters come from `tune_catalog` of a settings object whose `p_v_link` is `load_p_v_link(group)`. Preview loads that group's settings, checks every requested market is in `markets_for_group(group)`, and calls `compare_tune`. Keep validates overrides, returns 409 if `RefreshLock(data_dir / ".refresh.lock").acquire(timeout=0)` fails, otherwise schedules `run_tune_keep` and releases the lock in a `finally`.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_tune_api.py tests/test_tune_keep.py tests/test_tune_compare.py -v`

Expected: PASS.

### Task 6: Copy

**Files:**
- Modify: `web/i18n/zh-CN.json`
- Modify: `web/i18n/zh-TW.json`
- Modify: `web/i18n/en.json`
- Modify: `web/i18n/ja.json`
- Modify: `web/i18n/ko.json`
- Modify: `tests/test_i18n.py`
- Test: `tests/test_i18n.py`

**Interfaces:**
- Consumes: nothing
- Produces: `marketNames.us_spx_vixeq.underlying` short names from Global Constraints. New `tune` keys in every pack: `switchLose`, `cancel`, `rangeError` (`须在 {min}–{max}` and the translated equivalent), `keeping` (`正在保留 {page}…（{done}/{total}）· {item}` and the translated equivalent). `markets.us_spx_vixeq` full strings stay.

- [ ] **Step 1: Write the failing test**

Change the zh-CN assertion from `成分股` to `标普成分股`. Assert the four other packs' underlying strings, and assert `tune.switchLose`, `tune.cancel`, `tune.rangeError`, and `tune.keeping` exist in zh-CN with the spec's exact zh-CN copy. Assert `markets.us_spx_vixeq` is still `标普500成分股 / VIXEQ`.

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_i18n.py::test_i18n_files_share_keys -v`

Expected: FAIL on `成分股` or a missing tune key. Add the new assertions inside `test_i18n_files_share_keys`.

- [ ] **Step 3: Update the five packs**

zh-TW `switchLose` is `目前修改尚未保留，切換後會丟失。` en `Switching discards unkept changes.` ja `未保存の変更は切り替えると失われます。` ko `저장하지 않은 변경은 전환하면 사라집니다.` `cancel`: 取消 / 取消 / Cancel / キャンセル / 취소. `rangeError` uses `{min}` and `{max}` in each language. `keeping` follows each pack's existing `refresh.running` punctuation.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_i18n.py -v`

Expected: PASS.

### Task 7: Tune page

**Files:**
- Modify: `web/js/tune.js`
- Modify: `web/js/state.js`
- Modify: `web/js/app.js`
- Modify: `web/styles.css`
- Test: `tests/test_tune_ui.py`

**Interfaces:**
- Consumes: catalog `defaults`, `POST /api/tune/preview`, `POST /api/tune/keep`, `GET /api/tune/status`, `reloadAfterRefresh`, `setRefreshUiBusy`, `marketShortName`
- Produces: page behavior in the spec's 策略优化页 and 保留进度 sections. Session fields on `appState`: `tuneSession`, `tuneGroup`, `tuneSelection` (per group markets and books), `tuneRange`. `leaveTunePage()` sets `tuneSession` false and does not cancel a keep. Entering `#/tune` with `tuneSession` false selects `index`, applies each group's defaults lazily, and sets `tuneRange` to `1Y`.

- [ ] **Step 1: Write the failing test**

`tests/test_tune_ui.py` reads `web/js/tune.js`, `web/js/app.js`, and `web/styles.css` and asserts all of:

- groups render as `data-group="index"`, `data-group="us_equity"`, `data-group="asset"`, `data-group="bond"` in that source order
- `#tune-confirm`, `#tune-keep`, `#tune-discard` sit in an element with class `tune-head`
- `#tune-switch-dialog` uses `t("tune.switchLose")`, confirms with `t("tune.confirm")`, cancels with `t("tune.cancel")`, listens for `Escape`, and treats a click on the dialog root as cancel
- fourteen inputs are rendered from `catalog.parameters`, each showing `min` and `max`
- invalid copy uses `t("tune.rangeError"`
- confirm posts `{group, overrides, markets, strategies}` and sets status text to `t("tune.busy")`
- keep posts `{group, overrides}` and polls `/api/tune/status`
- banner text uses `t("tune.keeping"` and `marketShortName`
- `bind_group` is not a frontend concern; the keep poll calls `reloadAfterRefresh` when state becomes `done`
- `leaveTunePage` is called from `app.js` when the route view is not `tune`
- `.tune-head` uses `justify-content: space-between`
- subtabs and the three buttons are disabled while `tuneKeeping` is true

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_tune_ui.py -v`

Expected: FAIL, missing dialog or group attributes.

- [ ] **Step 3: Implement the page**

Replace the single-parameter select with one numeric input per catalog row. Dirty means a parameter value differs from the saved catalog value, the field is blank, or a preview is on screen. Checkbox and range changes update `tuneSelection` / `tuneRange` and clear the matched-preview flag so 保留 disables, but they do not open the dialog by themselves. Poll every 2 seconds from `app.js` boot as well as after keep starts. On `done`, toast `t("tune.rebuilt")`, clear the preview, write the kept values into the catalog, and call `reloadAfterRefresh("board", null, group === "index" ? "index" : group)`. On `failed`, show `t("tune.failed")` in the banner. Map the banner `{page}` through `t("tabs." + group)`.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_tune_ui.py tests/test_i18n.py tests/test_tune_api.py tests/test_config.py -v`

Expected: PASS.
