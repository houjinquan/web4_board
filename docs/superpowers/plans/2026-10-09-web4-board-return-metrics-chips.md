# Return Metrics, Tune Benchmark, and Sentiment Chips Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Show windowed buy-and-hold, trade count, and win rate on the shared strategy-return strip and the tune cards, and make the nine index markets visible as compact chips.

**Architecture:** The return strip keeps `simulate_marker_window` / `simulate_signal_window` and adds the five metrics on that equity path. Tune keeps `windows_from_simulation`, but each window filters new per-fill records and the sliced `buy_hold_equity` instead of the full-sample `n_trades` / `win_rate`. The tune page renders buy-and-hold once from `before.metrics`. Sentiment subtabs reuse the options chip strip. Macro keeps the 16rem summary box and equal-width chips.

**Tech Stack:** Python 3.11, pandas, existing `backtest.engine` / `metrics.window_return`, vanilla ES modules, the five `web/i18n/*.json` packs.

**Spec:** `docs/superpowers/specs/2026-10-09-web4-board-return-metrics-chips.md`

## Global Constraints

- New metric keys, in order after the existing four: `buy_hold_total_return`, `buy_hold_annualized_return`, `buy_hold_max_drawdown`, `n_trades`, `win_rate`.
- Windows stay `1M`, `3M`, `6M`, `1Y`, `YTD`, `3Y`, `5Y`, `10Y`. Switching a window recomputes all nine numbers. Do not add an ALL window to tune.
- Buy-and-hold is close-to-close, fee 0, using `_annualized_return` and `_max_drawdown`. No positive close in the window → all three values are `None`.
- `n_trades` sums turnover inside the window. Open or close is 1. Reverse is 2.
- `win_rate` is `count(closed_return > 0) / count(closed_return is not None)`. A zero return is a loss. A position still open at the window end is not in the denominator. No closed round-trip → `None` (the UI shows 「—」). A real zero rate shows `0.00%`.
- Closed return is measured after that fill's turnover fee, matching `simulate_positions`.
- The return strip uses the marker/signal simulators. Tune uses the next-open engine. Do not unify the two fee models (2 bp vs 5 bp).
- Tune buy-and-hold is one benchmark from `before.metrics`. No 前 / 后 / 前后差 on those three keys. `n_trades` and `win_rate` keep 前 / 后 / 前后差.
- Delta color: higher-after is green for returns and win rate. Max drawdown keeps the current algebraic `deltaClass` (a smaller drawdown is a positive delta and is green). Trade-count delta has no color.
- Copy: zh-CN `tune.delta` = `前后差`; zh-TW and ja = `前後差`; ko = `전후 차`; en stays `Delta`. This replaces every tune delta label.
- zh-CN labels: `买入持有总收益`, `买入持有年化`, `买入持有最大回撤`, `交易次数`, `胜率`.
- `--summary-split-height: 16rem` stays the macro box. Sentiment heights: index `19rem`, us_equity `13rem`, asset `8.5rem`. Chart and table on a board share that height.
- Sentiment market chips use `subtabScrollHtml`. Macro chips stay `subtabEqualHtml`.
- Do not commit unless the user asks.

## Review Focus

- A round-trip still open at the window end must not enter the win-rate denominator. Task 1 tests this with an open that never closes.
- A reverse must add 2 to `n_trades`, not 1. Task 1 asserts the existing reverse fixture totals 3 (open 1 + reverse 2).
- A closed return of exactly 0 is not a win. Task 1 tests `_win_rate([0.0]) == 0.0`.
- Tune must not paint 前后差 on buy-and-hold. Task 4 asserts `benchmarkHtml` does not call `tune.delta`.
- Raising the index box must not change the macro 16rem box, and the index table must not stay on the 7-row height. Task 5 asserts the three board variables and that `macro.js` does not set `data-board`.

---

### Task 1: Window-return metrics

**Files:**
- Modify: `metrics/window_return.py` (`_metrics`, `simulate_marker_window`, `simulate_signal_window`)
- Test: `tests/test_window_return.py`

**Interfaces:**
- Consumes: `backtest.engine._annualized_return`, `_max_drawdown`
- Produces: both simulators' `metrics` dicts gain the five keys. Curve and `trades` stay as they are. Helper `_win_rate(closed: list[float]) -> float | None`. Helper `_buy_hold_metrics(closes: list[float | None], dates: list[str]) -> dict[str, float | None]` with the three `buy_hold_*` keys.

- [ ] **Step 1: Write the failing tests**

Extend `test_flat_window_is_zero_curve`, `test_long_earns_next_close_and_pays_entry_fee`, and `test_reverse_charges_two_fees_after_the_day_return` with the assertions below, and add the two new tests.

```python
def test_win_rate_treats_zero_as_a_loss():
    from metrics.window_return import _win_rate

    assert _win_rate([]) is None
    assert _win_rate([0.0]) == pytest.approx(0.0)
    assert _win_rate([0.01, -0.02]) == pytest.approx(0.5)


def test_open_position_is_excluded_from_win_rate():
    dates = ["2020-01-01", "2020-01-02", "2020-01-03"]
    closes = [100.0, 110.0, 99.0]
    markers = [
        {"date": "2020-01-01", "side": "buy", "kind": "open", "narrative": "bottom", "long_op": "open", "short_op": "flat"},
    ]
    out = simulate_marker_window(dates, closes, markers)
    assert out["metrics"]["n_trades"] == 1
    assert out["metrics"]["win_rate"] is None
    assert out["metrics"]["buy_hold_total_return"] == pytest.approx(99.0 / 100.0 - 1.0)
```

On the flat fixture (`closes` 100, 110, 90, no markers): `n_trades == 0`, `win_rate is None`, `buy_hold_total_return == pytest.approx(-0.10)`, `buy_hold_max_drawdown == pytest.approx(0.9 / 1.1 - 1.0)`.

On the reverse fixture: `n_trades == 3`, `win_rate == pytest.approx(0.0)`.

On `test_signal_window_rows_only_when_position_changes`: `n_trades == 2` and `win_rate` is not `None` (the long is closed on the last day).

- [ ] **Step 2: Run the tests and confirm they fail**

Run: `pytest tests/test_window_return.py -v`

Expected: FAIL because `n_trades` / `win_rate` / `buy_hold_total_return` are absent, or `_win_rate` is missing.

- [ ] **Step 3: Implement the helpers and thread them through both simulators**

`_win_rate` returns `None` for an empty list, otherwise the share of values strictly greater than 0.

`_buy_hold_metrics` walks closes. Skip leading missing or non-positive closes. Rebase to the first positive close. A later missing close repeats the previous level. Dates passed to `_annualized_return` are the original window dates trimmed to that same suffix. If no positive close exists, the three values are `None`.

Inside both simulators, when `target != held`: apply the turnover fee first, add `turnover` to `n_trades`, and if `held != 0` and an entry equity exists, append `equity / entry_equity - 1` then clear the entry. If `target != 0`, set the entry to the post-fee equity. Do this with one shared helper so the marker and signal loops cannot drift. Put `n_trades`, `win_rate`, and the three buy-hold keys onto the existing metrics dict. Do not change curve points or trade rows.

- [ ] **Step 4: Re-run the tests**

Run: `pytest tests/test_window_return.py -v`

Expected: PASS

---

### Task 2: Tune windows slice fills and buy-and-hold

**Files:**
- Modify: `backtest/engine.py` (`SimulateResult`, `simulate_positions`)
- Modify: `backtest/tune_windows.py` (`_METRIC_KEYS`, `_empty_window`, `_metrics`, `windows_from_simulation`)
- Test: `tests/test_backtest_engine.py`
- Test: `tests/test_tune_windows.py`

**Interfaces:**
- Consumes: Task 1's key names. `summarize_equity(..., buy_hold_equity=, n_trades=, win_rate=)`.
- Produces: `SimulateResult.fills: list[dict]`. Each dict is `{"date": "YYYY-MM-DD", "turnover": int, "closed_return": float | None}`. `windows_from_simulation` metrics include the five keys, computed from fills whose `date` is in that window and from the sliced `buy_hold_equity`. Full-sample `n_trades` / `win_rate` on `SimulateResult` stay unchanged.

- [ ] **Step 1: Write the failing tests**

```python
def test_reverse_fill_counts_turnover_two():
    dates = ["2020-01-02", "2020-01-03", "2020-01-06"]
    opens = [100.0, 100.0, 100.0]
    closes = [100.0, 100.0, 90.0]
    positions = ["long", "short", "short"]
    warmup = [False, False, False]
    result = simulate_positions(dates, opens, closes, positions, warmup, fee_bps=0.0)
    assert result.fills[0]["turnover"] == 1
    assert result.fills[0]["closed_return"] is None
    assert result.fills[1]["turnover"] == 2
    assert result.fills[1]["closed_return"] is not None
    assert result.n_trades == 3
```

```python
def test_one_month_ignores_fills_outside_the_window():
    dates = [str(d.date()) for d in pd.bdate_range("2024-01-02", periods=23)]
    fills = [
        {"date": dates[0], "turnover": 1, "closed_return": 0.2},
        {"date": dates[-1], "turnover": 2, "closed_return": None},
    ]
    sim = SimulateResult(
        dates=dates,
        equity=[1.0] * 23,
        buy_hold_equity=[1.0] * 22 + [1.5],
        positions_held=[0] * 23,
        metrics_start_index=0,
        open_fallback_count=0,
        n_trades=99,
        win_rate=0.99,
        held_end=0,
        fills=fills,
    )
    one_m = windows_from_simulation(sim, load_settings())["1M"]
    assert one_m["metrics"]["n_trades"] == 2
    assert one_m["metrics"]["win_rate"] is None
    assert one_m["metrics"]["buy_hold_total_return"] == pytest.approx(0.5)
    assert "buy_hold_max_drawdown" in one_m["metrics"]
```

`1M` is the last 22 trading days (`settings.range_trading_days`), so index 0 is outside and the last day is inside. The full-sample `n_trades=99` must not leak into the window.

Also extend `test_window_rebases_and_matches_total_return`: with no fills, `1M` `n_trades == 0`, `win_rate is None`, and `buy_hold_total_return == pytest.approx(0.0)`.

- [ ] **Step 2: Run the tests and confirm they fail**

Run: `pytest tests/test_backtest_engine.py::test_reverse_fill_counts_turnover_two tests/test_tune_windows.py -v`

Expected: FAIL because `SimulateResult` has no `fills` or the window metrics lack the new keys.

- [ ] **Step 3: Record fills and slice them**

In `simulate_positions`, append one fill on every rebalance, using `str(pd.Timestamp(dates[i]).date())`. `closed_return` is set only when a position is closed on that fill, after the fee. `fills` defaults to an empty list so existing `SimulateResult(...)` calls keep working.

`_METRIC_KEYS` becomes the existing four plus the five new keys. `_empty_window` uses `None` for the three buy-hold fields and `win_rate`, and `0` for `n_trades`.

`_metrics(equity, dates, buy_hold, n_trades, win_rate)` passes `buy_hold` through `summarize_equity` only when its length matches `equity`. `n_trades` stays an `int`. Do not run `n_trades` through `_finite`.

For each window, sum `turnover` and collect `closed_return` for fills whose date is in `sl_dates`. Win rate uses the same `> 0` rule as Task 1. Slice `buy_hold_equity` with the same post-warmup index range as equity, then the same `[i0:i1+1]` window. Do not divide buy-and-hold by the strategy equity origin.

- [ ] **Step 4: Re-run the tests**

Run: `pytest tests/test_backtest_engine.py tests/test_tune_windows.py tests/test_tune_compare.py -v`

Expected: PASS. `test_tune_compare.py` still finds `total_return` and now also receives the new keys on both sides.

---

### Task 3: Return strip and locale strings

**Files:**
- Modify: `web/js/strategyReturn.js` (`paintStrategyReturn`)
- Modify: `web/i18n/zh-CN.json`, `web/i18n/zh-TW.json`, `web/i18n/en.json`, `web/i18n/ja.json`, `web/i18n/ko.json` (`returns.*`, `tune.delta`)
- Test: `tests/test_i18n.py`

**Interfaces:**
- Consumes: Task 1 metric keys on `pack.metrics`
- Produces: locale keys `returns.buyHoldTotal`, `returns.buyHoldAnnualized`, `returns.buyHoldMaxDrawdown`, `returns.trades`, `returns.winRate`. `tune.delta` values listed in Global Constraints. The strip renders nine metrics in the spec order. Options and vol both pick this up through `paintStrategyReturn`; do not edit `options.js` metric lists.

- [ ] **Step 1: Write the failing copy and source test**

```python
def test_return_metric_copy_and_strip_order():
    packs = {
        lang: json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
        for lang in LANGS
    }
    zh = packs["zh-CN"]["returns"]
    assert zh["buyHoldTotal"] == "买入持有总收益"
    assert zh["buyHoldAnnualized"] == "买入持有年化"
    assert zh["buyHoldMaxDrawdown"] == "买入持有最大回撤"
    assert zh["trades"] == "交易次数"
    assert zh["winRate"] == "胜率"
    assert packs["zh-CN"]["tune"]["delta"] == "前后差"
    assert packs["zh-TW"]["tune"]["delta"] == "前後差"
    assert packs["ja"]["tune"]["delta"] == "前後差"
    assert packs["ko"]["tune"]["delta"] == "전후 차"
    assert packs["en"]["tune"]["delta"] == "Delta"
    strip = (JS_DIR / "strategyReturn.js").read_text(encoding="utf-8")
    order = [
        "returns.total",
        "returns.annualized",
        "returns.sharpe",
        "returns.maxDrawdown",
        "returns.buyHoldTotal",
        "returns.buyHoldAnnualized",
        "returns.buyHoldMaxDrawdown",
        "returns.trades",
        "returns.winRate",
    ]
    positions = [strip.index(key) for key in order]
    assert positions == sorted(positions)
```

`test_i18n_files_share_keys` compares flattened keys across all five packs, so it fails until every pack has the new `returns` keys.

- [ ] **Step 2: Run the test and confirm it fails**

Run: `pytest tests/test_i18n.py::test_return_metric_copy_and_strip_order tests/test_i18n.py::test_i18n_files_share_keys -v`

Expected: FAIL on missing keys and on `tune.delta` still equal to `差`.

- [ ] **Step 3: Add the strings and the five strip cells**

zh-TW labels: `買入持有總收益`, `買入持有年化`, `買入持有最大回撤`, `交易次數`, `勝率`.

en: `Buy & hold total`, `Buy & hold ann.`, `Buy & hold max DD`, `Trades`, `Win rate`.

ja: `買い持ち総収益`, `買い持ち年率`, `買い持ち最大下落`, `取引回数`, `勝率`.

ko: `매수보유 총수익`, `매수보유 연환산`, `매수보유 최대낙폭`, `거래 횟수`, `승률`.

In `paintStrategyReturn`, after the current four cells: buy-hold total and annualized use `fmtReturnPct` and `signedCls`. Buy-hold max drawdown uses `fmtReturnPct` and `signedCls`. Trade count uses an integer format with no sign class; `null` shows 「—」. Win rate uses `fmtReturnPct` with no sign class, so `null` is 「—」 and `0` is `0.00%`.

- [ ] **Step 4: Re-run the i18n tests**

Run: `pytest tests/test_i18n.py -v`

Expected: PASS

---

### Task 4: Tune card layout

**Files:**
- Modify: `web/js/tune.js` (`METRICS`, `fmtMetric`, `metricHtml`, `cardsHtml`)
- Test: `tests/test_i18n.py`

**Interfaces:**
- Consumes: Task 2 window metrics. Task 3 locale keys. `deltaClass(before, after)` stays algebraic.
- Produces: `benchmarkHtml(key, labelKey, format, metrics) -> string` with one value and no `tune.delta`. `metricHtml(key, labelKey, format, pack, colorDelta)` uses `format` of `pct`, `sharpe`, or `count`.

- [ ] **Step 1: Write the failing source test**

```python
def test_tune_buy_hold_is_a_single_benchmark():
    tune = (JS_DIR / "tune.js").read_text(encoding="utf-8")
    assert "function benchmarkHtml" in tune
    body = tune.split("function benchmarkHtml", 1)[1].split("function ", 1)[0]
    assert "tune.delta" not in body
    assert "before" in body
    compared = tune.split("const COMPARED", 1)[1].split("];", 1)[0]
    assert '["n_trades", "returns.trades", "count", false]' in compared
    assert '["win_rate", "returns.winRate", "pct", true]' in compared
    assert '["max_drawdown", "returns.maxDrawdown", "pct", true]' in compared
    assert "buy_hold_total_return" not in compared
```

- [ ] **Step 2: Run the test and confirm it fails**

Run: `pytest tests/test_i18n.py::test_tune_buy_hold_is_a_single_benchmark -v`

Expected: FAIL because `benchmarkHtml` and `COMPARED` do not exist.

- [ ] **Step 3: Split compared metrics from the benchmark**

Replace `METRICS` with:

```javascript
const COMPARED = [
  ["total_return", "returns.total", "pct", true],
  ["annualized_return", "returns.annualized", "pct", true],
  ["sharpe", "returns.sharpe", "sharpe", true],
  ["max_drawdown", "returns.maxDrawdown", "pct", true],
  ["n_trades", "returns.trades", "count", false],
  ["win_rate", "returns.winRate", "pct", true],
];
const BENCHMARK = [
  ["buy_hold_total_return", "returns.buyHoldTotal", "pct"],
  ["buy_hold_annualized_return", "returns.buyHoldAnnualized", "pct"],
  ["buy_hold_max_drawdown", "returns.buyHoldMaxDrawdown", "pct"],
];
```

`fmtMetric("count", value)` prints a signed integer for deltas and an unsigned integer for levels. It must not multiply by 100.

`metricHtml` colors the delta only when `colorDelta` is true; otherwise the delta span has no `pos` / `neg` class. Max drawdown stays `colorDelta: true` so the existing `deltaClass` still paints a smaller drawdown green.

`benchmarkHtml` reads `pack.before.metrics` only. Buy-hold values use `signedCls`. `cardsHtml` renders `COMPARED` then `BENCHMARK` inside the existing `.tune-metrics` grid.

- [ ] **Step 4: Re-run the test**

Run: `pytest tests/test_i18n.py::test_tune_buy_hold_is_a_single_benchmark tests/test_i18n.py -v`

Expected: PASS

---

### Task 5: Nine-row summary and compact sentiment chips

**Files:**
- Modify: `web/styles.css` (root variables, `.split-panel[data-board]` heights)
- Modify: `web/js/risk.js` (`renderRiskBoard` chip call and split panel)
- Test: `tests/test_i18n.py`

**Interfaces:**
- Consumes: `subtabScrollHtml` from `web/js/core.js`. Existing `.options-ticker-strip` rules.
- Produces: `data-board="index|us_equity|asset"` on the sentiment `.split-panel` only. CSS variables `--summary-split-height-index: 19rem`, `--summary-split-height-us-equity: 13rem`, `--summary-split-height-asset: 8.5rem`.

- [ ] **Step 1: Write the failing source test**

```python
def test_sentiment_chips_scroll_and_boards_have_their_own_height():
    risk = (JS_DIR / "risk.js").read_text(encoding="utf-8")
    macro = (JS_DIR / "macro.js").read_text(encoding="utf-8")
    css = (WEB / "styles.css").read_text(encoding="utf-8")
    assert "subtabScrollHtml(marketChips" in risk
    assert "subtabEqualHtml(marketChips" not in risk
    assert "subtabEqualHtml(chips)" in macro
    assert "data-board" not in macro
    assert 'class="split-panel" data-board="${currentBoard}"' in risk
    assert "--summary-split-height: 16rem" in css
    assert "--summary-split-height-index: 19rem" in css
    assert "--summary-split-height-us-equity: 13rem" in css
    assert "--summary-split-height-asset: 8.5rem" in css
    assert '[data-board="index"]' in css
    assert '[data-board="us_equity"]' in css
    assert '[data-board="asset"]' in css
```

- [ ] **Step 2: Run the test and confirm it fails**

Run: `pytest tests/test_i18n.py::test_sentiment_chips_scroll_and_boards_have_their_own_height -v`

Expected: FAIL because the sentiment chips still use `subtabEqualHtml`.

- [ ] **Step 3: Switch the chip helper and the board heights**

Import `subtabScrollHtml` in `risk.js` and use it for `marketChips`. Leave `macro.js` on `subtabEqualHtml`.

Add the three variables next to `--summary-split-height`. Do not change `16rem`. For each board, set both `.split-chart` and `.split-table` `height` and `max-height` to that board's variable when `.split-panel[data-board="..."]`. Put `data-board="${currentBoard}"` on the sentiment split panel only.

If the live index table still clips 新兴市场, change only `--summary-split-height-index`. Do not touch the macro variable.

- [ ] **Step 4: Re-run the test and the related frontend contract**

Run: `pytest tests/test_i18n.py::test_sentiment_chips_scroll_and_boards_have_their_own_height tests/test_i18n.py::test_tooltip_viewer_and_option_ticker_strip tests/test_window_return.py tests/test_tune_windows.py -v`

Expected: PASS

- [ ] **Step 5: Check the three boards in the browser**

With the app on `http://127.0.0.1:8080`:

- Index tab: 巴西 and 新兴市场 are on screen in the summary table without scrolling that table, and their chips are in the subtab row. Chips are content-width, like the options tickers.
- US equity tab: five short chips, summary box shorter than the index box.
- Asset tab: 黄金 and 原油 are short chips, not half a row each. Summary box is the shortest of the three.
- Options tab: ticker chips unchanged.
- Macro rates tab: chips still share the row equally, and the summary box is still the 16rem box.
- Open one market's strategy-return strip and `#/tune`: nine figures on the strip; tune buy-and-hold has no 前后差; trade count and win rate do; the delta label reads 前后差.

---

## Self-review

Spec coverage: strip metrics are Task 1 and Task 3. Tune window math is Task 2. Tune presentation and the delta label are Task 3 (copy) and Task 4 (layout). Nine-row boards and compact chips are Task 5. Options inherit the strip through `paintStrategyReturn`. Macro height and macro chips are explicitly left alone in Task 5.

Review Focus items are pinned by the tests named in that section.

Task 5 does not depend on Tasks 1–4. Tasks 3 and 4 share locale keys. Task 4's `before.metrics` keys come from Task 2.
