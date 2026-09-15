# Task 2 Report — Narrative Classification + Op Derivation

- Status: Implemented and verified.
- Branch: `feat/strategy1-narratives`
- Baseline HEAD: `69564b96e010644805a7ff7885c312323da32bb3`
- Production changes: added `NARRATIVES`, `OPS`, `NARRATIVE_OPS`, `_ops_for`, and `_classify_narratives` in `metrics/strategy1.py`.
- Classification follows the frozen mutex order and missing-data rules, including two-day top detection and `vol_state` requirements.
- Compatibility: `_classify_cells` remains only as a deprecated thin bridge through `_classify_narratives`; transition/book/payload wiring remains unchanged for Tasks 3–4.
- Tests: replaced classification-focused legacy tests with the exact Task 2 narrative tests in `tests/test_strategy1.py`.
- RED evidence: focused pytest initially failed during collection because `_classify_narratives` was absent.
- GREEN evidence: focused command passed 8 tests with 49 deselected.
- Mutex evidence: `test_mutex_bottom_beats_top` passed separately because the brief's `-k` expression does not select its name.
- Regression evidence: complete `tests/test_strategy1.py` passed, 57 tests total.
- Lint evidence: no IDE diagnostics in the two modified Python files.
- Scope: no `_transition`, `_run_book`, or full `compute_strategy1` payload migration was performed.
- Existing unrelated docs/web working-tree changes were left untouched.
# Task 2 Report: `_classify_cells` + L1/L3 daily + coil

## Status: COMPLETE ✅

## Commit
`b1218d3` — feat(strategy1): L1/L3 cell gates and cover down-pulse

## Tests
52 passed, 0 failed in `tests/test_strategy1.py` (1.92s)
- 7 new classify unit tests: all pass
- 1 new `test_l_pct_aliases_l3`: passes
- All 44 pre-existing tests: pass (5 e2e tests updated to match new cover semantics)

## What was implemented

### `metrics/strategy1.py`
- **DAILY_KEYS**: added `l1_pct`, `l3_pct` (before `l_pct`).
- **Helpers added**: `_l_side_ok`, `_cmp`, `_or_l` — Q2=C OR-missing logic.
- **`_classify_cells` rewritten**: new signature adds `l1_pct`, `l3_pct`, `price_atr_down`; implements L1/L3 dual-gate predicates; cover requires `pad ∧ vau ∧ l_cover`; stop gated by `l_stop_suppress`; coil allows W-missing when ps=range; mutual order cover→stop→build→hold→none.
- **`compute_strategy1`**: computes `l1_pct` (using `percentile_years_l1`) and `l3_pct` (using `percentile_years`); wires new `_classify_cells`; updated `price_coil` (W-missing + range → True); daily output includes `l1_pct`, `l3_pct`, `l_pct = l3_pct`.

### `tests/test_strategy1.py`
- Added `_classify_cells` import.
- Added `_series()` helper + 7 classify unit tests (exact brief signatures).
- Updated 5 e2e tests to match new cover requirements (pad+vau needed): `test_cover_beats_hold`, `test_long_book_cover_is_open`, `test_short_book_open_cover`, `test_cover_opens_long_and_closes_short_independently`, `test_ls_reverse_same_bar`, `test_long_hold_closes_without_opening_short`.
- Updated `test_compute_strategy1_exposes_daily_pcl` to assert `l1_pct`/`l3_pct` lengths and `l_pct == l3_pct`.
- Added `test_l_pct_aliases_l3`.

## Concerns
None. All spec constraints satisfied:
- Mutual order: cover→stop→build→hold→none ✓
- Cover consumes `price_atr_down ∧ vol_atr_up` ✓
- `width_pct_max=70`; W missing + range → coil True ✓
- `l_pct` alias = `l3_pct` ✓
- Q2=C OR-missing rule (both missing → False) ✓
- Q9=A both-L-missing does not suppress stop ✓
- Three-book transition tables, warmup, Donchian/ATR formulas unchanged ✓

## Important review fixes — 2026-09-15

- Deleted `_classify_cells` and the `cover`/`build` compatibility mapping.
- `compute_strategy1` now calls `_classify_narratives` with computed `vol_state` and `price_atr_up_l2`, then derives both operation streams through `_ops_for`.
- `cells` and `daily.cell` now contain only short operations; daily output also includes `narrative`, `short_op`, and `long_op`.
- Short/long books consume their own operation streams. LS uses default R1 close-first behavior and no longer reverses on the same bar.
- Markers now include the originating narrative.
- Tests updated to remove legacy cell/reversal expectations and cover the real-input wiring.
- RED: updated Strategy 1 tests failed in 7 places against the legacy adapter/transition path.
- GREEN: `conda run -n web4_vi python -m pytest tests/test_strategy1.py tests/test_config.py -v` — 64 passed in 2.25s.
- Lint: no diagnostics in `metrics/strategy1.py` or `tests/test_strategy1.py`; scoped `git diff --check` passed.

## Remaining Important findings — 2026-09-15

- Reworked `_transition` to consume narratives directly and implement the complete LS R1 table.
- `bottom` now reverses short→long; `top`/`coil_build` reverse long→short.
- `short_slaughter`/`up_stable` and `dull_knife` remain close-only by default, with their three independent LS reversal settings read by `_run_book`.
- Markers now carry `narrative`, `short_op`, and `long_op` alongside the compatibility `cell`.
- Updated Strategy 1 API/series tests to accept only `open|flat|stop|hold|none`; no quoted `cover`/`build` literals remain under `tests/`.
- RED: focused transition run reproduced 9 failures against the op-only transition implementation.
- GREEN: focused transition run passed 17 tests; complete `tests/test_strategy1.py` passed 75 tests.
- Requested regression command: `conda run -n web4_vi python -m pytest tests/test_strategy1.py tests/test_config.py tests/test_api_routes.py tests/test_series.py -v` — 102 passed, 0 failed, 1 third-party deprecation warning in 28.70s.
- Lint: no IDE diagnostics in the four modified Python files; scoped `git diff --check` passed.
- Scope: unrelated dirty docs and `web/js`/CSS files were left untouched.
