# 唐奇安与海龟 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在五个情绪板和美股期权页去掉背离指标，加上唐奇安 mid/long 与原版海龟 mid/long，并把仓位画进策略收益率图。

**Architecture:** 唐奇安和海龟各自一组配置，按现有四组读取，指数组覆盖标普期限和期权。计算进市场缓存和期权缓存。收益仍在请求时按区间重放。唐奇安沿用整仓 marker 重放。海龟用带成交价的 fills 重放，以便盘中成交和单位仓位。前端用同一套策略 id 挂指标、叠加、K 线和优化页。

**Tech Stack:** Python 3.11、pandas、FastAPI、现有 pytest、前端原生 JS 与 ECharts、五份 i18n JSON。

**Spec:** `docs/superpowers/specs/2026-10-21-donchian-turtle-design.md`

## Global Constraints

- 唐奇安 mid 默认 20，long 默认 50。收盘破上沿持多，破下沿持空，通道内保持原仓。退出是对侧反手。
- 海龟 mid 默认进场 20、退出 10，long 默认进场 55、退出 20。盘中触发，跳空按开盘价。最多 4 个单位，0.5N 加仓，2N 止损。风险 1%，Wilder ATR 20。跳过只用于 mid。
- 窗口整数范围 2–250。海龟退出窗口必须小于进场窗口。
- 手续费单边万分之 2，打在成交名义金额上。权益从 1 起算。仓位权重可以超过 100%。
- 不改宏观页，不改 `config/p_v_link/`，不删后端 divergence。
- 优化页默认指数情绪 + `P_V_LINK`。保留只写当前变体。保留指数组时重算标普期限和五只期权缓存。
- 中文名用「唐奇安mid」「唐奇安long」「海龟mid」「海龟long」。繁体海龟写作「海龜」。en/ja/ko 用 Donchian mid、Donchian long、Turtle mid、Turtle long。
- 测试命令：`conda run -n web4_vi python -m pytest <path> -v`，工作目录是 `web4_board`。

## Review Focus

- 同一根 K 线又止损又触发反向进场时，离开盘更近的先发生；平仓之后进场价仍在这根 K 线内就要开新仓。Task 4 的 `test_turtle_same_bar_stop_then_entry`。
- 开盘跳过预设价时按开盘价成交，不按预设价成交。Task 4 的 `test_turtle_gap_fills_at_open`。
- ATR 约为价格的 1% 时，一个单位的权重约为 100%，不是 1%。Task 4 的 `test_turtle_unit_weight_is_risk_over_atr_pct`。
- 海龟 mid 扣费后盈利才跳过下一笔，被跳过的笔不产生成交；long 不跳过。Task 4 的 `test_turtle_skip_only_mid_after_fee`。
- 保留唐奇安 mid 不改 long，也不改 `p_v_link`。退出窗口大于等于进场窗口时拒绝。Task 11 的 `test_keep_donchian_writes_only_selected_variant` 与 `test_turtle_rejects_exit_not_shorter_than_entry`。

---

### Task 1: 配置

**Files:**
- Create: `config/donchian/index.json`、`us_equity.json`、`asset.json`、`bond.json`
- Create: `config/turtle/index.json`、`us_equity.json`、`asset.json`、`bond.json`
- Modify: `config/__init__.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Consumes: 现有 `PV_LINK_GROUPS`、`group_for_board`
- Produces:
  - `DonchianSettings(mid: DonchianVariant, long: DonchianVariant)`，`DonchianVariant(n: int)`
  - `TurtleSettings(atr_n: int, risk_pct: float, add_n: float, stop_n: float, max_units: int, mid: TurtleVariant, long: TurtleVariant)`
  - `TurtleVariant(entry_n: int, exit_n: int, skip_winner: bool)`
  - `load_donchian(group: str, config_dir: Path | None = None) -> DonchianSettings`
  - `load_turtle(group: str, config_dir: Path | None = None) -> TurtleSettings`
  - 未知组抛 `KeyError`。`n`、`entry_n`、`exit_n` 不是 2–250 的整数，或 `exit_n >= entry_n`，抛 `ValueError`。

- [ ] **Step 1: Write the failing test**

在 `tests/test_config.py` 增加 `test_donchian_and_turtle_defaults`：四组唐奇安都是 mid 20、long 50；四组海龟都是规格里的初值；`group_for_board("term")` 的唐奇安和海龟与 index 相同。再加 `test_turtle_rejects_exit_not_shorter_than_entry`：临时目录里 `exit_n` 等于 `entry_n` 时 `load_turtle` 抛 `ValueError`。

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi python -m pytest tests/test_config.py::test_donchian_and_turtle_defaults tests/test_config.py::test_turtle_rejects_exit_not_shorter_than_entry -v`

Expected: FAIL，`load_donchian` 不存在。

- [ ] **Step 3: Implement the loaders and JSON files**

四份唐奇安、四份海龟按规格写入。`load_donchian` / `load_turtle` 读 `config/<family>/<group>.json`。

- [ ] **Step 4: Run test to verify it passes**

Run: 同 Step 2。Expected: PASS。

- [ ] **Step 5: Commit**

```bash
git add config/donchian config/turtle config/__init__.py tests/test_config.py
git commit -m "feat: add donchian and turtle config groups"
```

### Task 2: 唐奇安计算

**Files:**
- Create: `strategy/donchian.py`
- Test: `tests/test_donchian.py`

**Interfaces:**
- Consumes: `strategy.p_v_link.donchian_upper_lower`、`DonchianSettings`
- Produces: `compute_donchian(bars: pd.DataFrame, settings: DonchianSettings) -> dict`
  - 要求列 `date`、`underlying_close`。缺 `underlying_high` / `underlying_low` 时用 close。
  - 返回 `{"dates": list[str], "mid": variant, "long": variant}`。
  - variant 含 `markers`、`upper`、`lower`。
  - marker 为 `{"date", "side", "kind"}`，`side` 是 `buy` 或 `sell`，`kind` 是 `open` 或 `reverse`。
  - `upper` / `lower` 与日期等长，通道未形成时为 `None`。

- [ ] **Step 1: Write the failing test**

`test_donchian_holds_inside_and_reverses_on_close`：构造 high=low=close 的序列，让第 N 日之后 close 先破上沿再破下沿。断言第一笔是 `open`/`buy`，第二笔是 `reverse`/`sell`，两笔之间没有 marker。通道未形成前 `upper` 为 `None`。mid 用 `n=3` 的 settings，不读文件。

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi python -m pytest tests/test_donchian.py::test_donchian_holds_inside_and_reverses_on_close -v`

Expected: FAIL，模块不存在。

- [ ] **Step 3: Implement `compute_donchian`**

每个变体单独用自己的 `n` 跑因果通道。收盘比较。空仓开仓，反向持仓记 `reverse`。通道内不产生 marker。

- [ ] **Step 4: Run test to verify it passes**

Run: 同 Step 2。Expected: PASS。

- [ ] **Step 5: Commit**

```bash
git add strategy/donchian.py tests/test_donchian.py
git commit -m "feat: compute donchian breakout books"
```

### Task 3: 整仓收益带出仓位

**Files:**
- Modify: `metrics/window_return.py`
- Test: `tests/test_window_return.py`

**Interfaces:**
- Consumes: 现有 `simulate_marker_window`
- Produces: 返回值增加 `position: list[float]`，与 `dates` 等长。数值是当日成交完成后的权重：多 `1.0`、空 `-1.0`、空仓 `0.0`。`build_marker_windows` 把该列表放进每个区间块。现有 `curve`、`metrics`、`trades` 的数值不变。

- [ ] **Step 1: Write the failing test**

`test_marker_window_position_follows_close_fill`：两根价格上涨的 K 线，第一根没有 marker，第二根 `open`/`buy`。断言 `position == [0.0, 1.0]`，并且第一根收益仍是 0。

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi python -m pytest tests/test_window_return.py::test_marker_window_position_follows_close_fill -v`

Expected: FAIL，没有 `position`。

- [ ] **Step 3: Append `position` after each day's fill update**

在现有循环末尾记录当日 `held` 的符号权重。不要改扣费和盯市顺序。

- [ ] **Step 4: Run test to verify it passes**

Run: `conda run -n web4_vi python -m pytest tests/test_window_return.py -v`

Expected: PASS，含原有用例。

- [ ] **Step 5: Commit**

```bash
git add metrics/window_return.py tests/test_window_return.py
git commit -m "feat: expose end-of-day weight on marker returns"
```

### Task 4: 海龟计算与成交重放

**Files:**
- Create: `strategy/turtle.py`
- Modify: `metrics/window_return.py`
- Test: `tests/test_turtle.py`

**Interfaces:**
- Consumes: `TurtleSettings`、OHLC 列 `underlying_open/high/low/close`，缺 open 时用 close
- Produces:
  - `wilder_atr(high, low, close, n: int) -> pd.Series`，只用到昨日为止的数据，前 `n` 根为 NaN
  - `compute_turtle(bars: pd.DataFrame, settings: TurtleSettings) -> dict`
    - `{"dates", "mid", "long"}`
    - 变体含 `fills`、`stop`、`entry_upper`、`entry_lower`、`exit_upper`、`exit_lower`
    - fill 为 `{"date", "side", "kind", "shares", "price", "units_after"}`
    - `kind` 是 `open`、`add`、`close`、`stop`
    - `stop[i]` 是当日收盘后仍有效的整仓止损价，空仓为 `None`
  - `simulate_fill_window(dates, opens, highs, lows, closes, fills, *, fee_bps: float = 2.0) -> dict`
    - 与 `simulate_marker_window` 相同的 `curve`、`buy_hold_curve`、`metrics`、`trades`，外加 `position: list[float]`
    - `position[i] = shares_after * close / equity_after`
    - 日内顺序：昨收持仓走到成交价，扣名义金额万分之 2，新仓从成交价走到下一次成交或今收
  - `build_fill_windows(...)` 与 `build_marker_windows` 一样按 `range_windows` 切片

- [ ] **Step 1: Write the failing tests**

四个测试，设置都用 `atr_n=3`、`risk_pct=0.01`、`add_n=0.5`、`stop_n=2`、`max_units=4`，窗口用 `entry_n=3`、`exit_n=2`，避免依赖默认 20 日：

- `test_turtle_unit_weight_is_risk_over_atr_pct`：把 N 做成价格的 1%。第一笔开仓后 `position` 约为 `1.0`，容差 `0.05`。股数等于 `0.01 * equity / N`。
- `test_turtle_gap_fills_at_open`：开盘高于进场上沿。fill 的 `price` 等于开盘价。
- `test_turtle_same_bar_stop_then_entry`：持多时一根 K 线先碰到更靠近开盘的止损，低点又落到反向进场价。当日 fills 先 `stop` 再 `open` 空头。
- `test_turtle_skip_only_mid_after_fee`：mid 在一笔扣费后仍盈利时，下一笔突破的 `fills` 为空。同一行情的 long（`skip_winner=False`）有 `open`。

再加 `test_turtle_stop_ratchets_half_n`：加第二笔后，`stop` 比首笔止损高 `0.5N`，并且不超过 4 笔。

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi python -m pytest tests/test_turtle.py -v`

Expected: FAIL，模块不存在。

- [ ] **Step 3: Implement the engine and fill replay**

按规格处理通道、跳空、同根 K 线排序、单位、加仓、止损台阶、mid 跳过和虚拟账。虚拟账不写入 `fills`。`simulate_fill_window` 不使用整仓 ±1。

- [ ] **Step 4: Run test to verify it passes**

Run: 同 Step 2。Expected: PASS。

- [ ] **Step 5: Commit**

```bash
git add strategy/turtle.py metrics/window_return.py tests/test_turtle.py
git commit -m "feat: compute turtle units, stops, and fill returns"
```

### Task 5: 写入市场序列

**Files:**
- Modify: `metrics/series.py`
- Test: `tests/test_series.py`

**Interfaces:**
- Consumes: `compute_donchian`、`compute_turtle`、`load_donchian`、`load_turtle`、`group_for_board`
- Produces: `build_series_payload` 的字典增加 `donchian` 和 `turtle`。计算用该市场所属组的配置，在全量 bars 上计算后再按窗口日期裁切。裁切规则与 `slice_p_v_link` 的 marker 规则相同：只留窗口内的 fills/markers，通道和止损按日期对齐。空窗口给空列表。

- [ ] **Step 1: Write the failing test**

`test_series_payload_includes_donchian_and_turtle`：用临时配置和短 bars。断言 `donchian["mid"]["upper"]` 与返回日期等长，`turtle["long"]["fills"]` 是列表。

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi python -m pytest tests/test_series.py::test_series_payload_includes_donchian_and_turtle -v`

Expected: FAIL，键不存在。

- [ ] **Step 3: Attach both families inside `build_series_payload`**

调用方已经持有该市场的 `Settings`。从 `settings` 上读组，或给 `build_series_payload` 增加可选 `donchian` / `turtle` 参数；缺省时按 `group_for_board` 加载。现有调用不能因为新参数而报错。

- [ ] **Step 4: Run test to verify it passes**

Run: `conda run -n web4_vi python -m pytest tests/test_series.py -v`

Expected: PASS。

- [ ] **Step 5: Commit**

```bash
git add metrics/series.py tests/test_series.py
git commit -m "feat: store donchian and turtle on market series"
```

### Task 6: 市场接口

**Files:**
- Modify: `api/schemas.py`、`api/routes.py`
- Test: `tests/test_api_routes.py`

**Interfaces:**
- Consumes: 序列里的 `donchian`、`turtle`，以及 `build_marker_windows`、`build_fill_windows`
- Produces:
  - `SeriesResponse.strategy_chart: dict`，默认 `{}`
  - 请求的第一个策略 token 决定 `strategy_chart` 和 markers
  - token：`donchian_mid`、`donchian_long`、`turtle_mid`、`turtle_long`，加上现有三条 `p_v_link_*`
  - 只要 token 里有任意一条情绪板策略，`strategy_windows` 就包含全部七条。唐奇安用 marker 重放，海龟用 fill 重放。每块含 `position`
  - `GET /api/boards/{board}/strategy-returns` 接受这四个新 token
  - 唐奇安的 K 线 marker 仍放在 `p_v_link_markers` 字段里，前端继续读这个字段。海龟同样。`strategy_chart` 对唐奇安是 `{"upper", "lower"}`，对海龟是 `{"entry_upper", "entry_lower", "exit_upper", "exit_lower", "stop"}`

- [ ] **Step 1: Write the failing test**

扩展现有 series 测试夹具，使缓存里带最小的 `donchian.mid` 和 `turtle.mid`。`test_series_donchian_mid_windows_and_chart` 断言 `strategy_windows` 含七个键，`strategy_chart.upper` 有值，`strategy-returns?overlay=donchian_mid` 返回 200。`overlay=nope` 仍是 400。

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi python -m pytest tests/test_api_routes.py::test_series_donchian_mid_windows_and_chart -v`

Expected: FAIL，400 或缺少字段。

- [ ] **Step 3: Accept the four tokens in both routes**

`p_v_link` 三本账的现有行为保持不变。没有策略 token 时 `strategy_windows` 仍是 `{}`。

- [ ] **Step 4: Run test to verify it passes**

Run: `conda run -n web4_vi python -m pytest tests/test_api_routes.py -v`

Expected: PASS。

- [ ] **Step 5: Commit**

```bash
git add api/schemas.py api/routes.py tests/test_api_routes.py
git commit -m "feat: serve donchian and turtle market returns"
```

### Task 7: 期权序列

**Files:**
- Modify: `metrics/options_cache.py`、`api/options_routes.py`、`api/schemas.py`
- Test: `tests/test_options_api.py`

**Interfaces:**
- Consumes: `load_donchian("index")`、`load_turtle("index")`、`compute_donchian`、`compute_turtle`
- Produces: 期权缓存的每个 range 增加 `donchian` 和 `turtle`，价格列用正股 OHLC。`_options_strategy_windows` 在 v1/v2 之外加入四条通道策略。`strategy-returns` 的 `profile` 接受这四个 token。选中通道策略时 `OptionsSeriesResponse` 增加 `strategy_chart`，形状与市场接口相同。V1/V2 不改现有 `donchian_upper` / `donchian_lower`。

- [ ] **Step 1: Write the failing test**

`test_options_turtle_profile_uses_index_config`：`profile=turtle_mid` 的 strategy-returns 返回 200，并且 series 的 `strategy_windows` 含 `turtle_mid` 与 `donchian_long`。

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi python -m pytest tests/test_options_api.py::test_options_turtle_profile_uses_index_config -v`

Expected: FAIL。

- [ ] **Step 3: Compute both families from the index files while building the options cache**

缺 OHLC 时通道和 fills 为空列表，接口仍返回该行，指标为 `null`。

- [ ] **Step 4: Run test to verify it passes**

Run: `conda run -n web4_vi python -m pytest tests/test_options_api.py -v`

Expected: PASS。

- [ ] **Step 5: Commit**

```bash
git add metrics/options_cache.py api/options_routes.py api/schemas.py tests/test_options_api.py
git commit -m "feat: add donchian and turtle to options series"
```

### Task 8: 指标、叠加和文案

**Files:**
- Modify: `web/js/returnOverlay.js`、`web/js/state.js`、`web/js/risk.js`、`web/js/options.js`
- Modify: `web/i18n/zh-CN.json`、`zh-TW.json`、`en.json`、`ja.json`、`ko.json`
- Test: `tests/test_i18n.py`、`tests/test_return_overlay.py`

**Interfaces:**
- Consumes: 现有 `handoffReturnOverlay`
- Produces:
  - `CHANNEL_STRATEGY_IDS = ["donchian_mid", "donchian_long", "turtle_mid", "turtle_long"]`
  - `MARKET_STRATEGY_IDS` 在三条 `p_v_link` 后接 `CHANNEL_STRATEGY_IDS`
  - `OPTION_STRATEGY_IDS` 在 v1、v2 后接 `CHANNEL_STRATEGY_IDS`
  - `normalizeReturnOverlays` 允许这些 id
  - 情绪板指标下拉去掉 `divergence`，按 Global Constraints 的顺序加上四条
  - 期权策略下拉同样加上四条
  - `state.js` 读到 `overlay === "divergence"` 时写成 `p_v_link_ls`
  - 五份文案按 Global Constraints 命名

- [ ] **Step 1: Write the failing test**

`test_return_overlay.py` 断言唐奇安 mid 能留下，并且从 `p_v_link_ls` 切到 `turtle_mid` 时 LS 进入叠加。`test_i18n.py` 断言五份语言都有四个新键，并且 `risk.js` 的指标下拉不再包含 `overlayDiv`。

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi python -m pytest tests/test_return_overlay.py tests/test_i18n.py -v`

Expected: FAIL。

- [ ] **Step 3: Update ids, dropdowns, session restore, and i18n**

背离的散点和图下说明可以留在代码里，但下拉不再能选到。不要删 `metrics/divergence.py`。

- [ ] **Step 4: Run test to verify it passes**

Run: 同 Step 2。Expected: PASS。

- [ ] **Step 5: Commit**

```bash
git add web/js/returnOverlay.js web/js/state.js web/js/risk.js web/js/options.js web/i18n tests/test_i18n.py tests/test_return_overlay.py
git commit -m "feat: show donchian and turtle in strategy menus"
```

### Task 9: K 线通道和止损

**Files:**
- Modify: `web/js/risk.js`、`web/js/options.js`
- Test: `tests/test_i18n.py`

**Interfaces:**
- Consumes: `strategy_chart`，以及 Task 8 的策略 id
- Produces: 主策略是唐奇安时，K 线用 `strategy_chart.upper/lower` 画一条通道。主策略是海龟时画进场、退出两对通道和 `stop` 虚线。`P_V_LINK` 仍用 `p_v_link_daily` 的原通道。期权 V1/V2 仍用原来的 20 日通道。图例键：`detail.legendEntry`、`detail.legendExit`、`detail.legendStop`。中文是「进场通道」「退出通道」「止损」。

- [ ] **Step 1: Write the failing test**

`test_turtle_chart_draws_stop`：`risk.js` 含 `strategy_chart`、`entry_upper` 和 `legendStop`。`options.js` 在 `turtle_mid` 时读 `strategy_chart`，而不是只用写死的 `donchian_upper`。

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi python -m pytest tests/test_i18n.py::test_turtle_chart_draws_stop -v`

Expected: FAIL。

- [ ] **Step 3: Draw the bands and the dashed stop**

止损只连接非空的点。买卖点继续只用主策略 markers。

- [ ] **Step 4: Run test to verify it passes**

Run: 同 Step 2。Expected: PASS。

- [ ] **Step 5: Commit**

```bash
git add web/js/risk.js web/js/options.js web/i18n tests/test_i18n.py
git commit -m "feat: draw turtle channels and stop on the price chart"
```

### Task 10: 收益图仓位副图和成交表

**Files:**
- Modify: `web/js/strategyReturn.js`、`web/styles.css`、五份 i18n
- Test: `tests/test_i18n.py`、`tests/test_return_overlay.py`

**Interfaces:**
- Consumes: 区间块里的 `position`、`trades`
- Produces:
  - `#chart-return` 两个 grid。上面收益，下面仓位。仓位阶梯线的 name、颜色、虚实与对应收益线相同，`xAxisIndex`/`yAxisIndex` 指向下层。
  - 仓位纵轴格式是百分数，不锁死 ±100。
  - 图例一组。提示框里收益仍按收益率格式，仓位按权重百分数。
  - `.chart-return` 高度改为 `420px`。
  - 唐奇安和海龟的成交表列是日期、方向、动作、成交后仓位。海龟仓位用「多 {n}」「空 {n}」。动作文案：开仓、加仓、平仓、止损、反手。期权在选中四条通道策略时用这张表，选 V1/V2 时用原信号表。

- [ ] **Step 1: Write the failing test**

`test_return_chart_has_position_grid`：`strategyReturn.js` 含第二个 `grid`、`step` 和 `position`。i18n 五份都有 `returns.position` 和 `p_v_link.kind.add`。

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi python -m pytest tests/test_i18n.py::test_return_chart_has_position_grid -v`

Expected: FAIL。

- [ ] **Step 3: Add the lower grid and the channel trade table**

区间切换继续先切日期再画，两层用同一段日期。标记只放在上层主策略。

- [ ] **Step 4: Run test to verify it passes**

Run: `conda run -n web4_vi python -m pytest tests/test_i18n.py tests/test_return_overlay.py -v`

Expected: PASS。

- [ ] **Step 5: Commit**

```bash
git add web/js/strategyReturn.js web/styles.css web/i18n tests/test_i18n.py tests/test_return_overlay.py
git commit -m "feat: plot strategy position under the return curve"
```

### Task 11: 策略优化

**Files:**
- Modify: `api/tune_routes.py`、`backtest/tune.py`、`web/js/tune.js`、五份 i18n
- Test: `tests/test_tune_api.py`、`tests/test_tune_keep.py`、`tests/test_tune_ui.py`

**Interfaces:**
- Consumes: `load_donchian`、`load_turtle`、`compute_donchian`、`compute_turtle`、`build_marker_windows`、`build_fill_windows`
- Produces:
  - `GET /api/tune/catalog?group=&family=`。`family` 默认 `p_v_link`。
  - `family=donchian` 时 `parameters` 只有当前变体的 `n`，`strategies` 为 `["mid", "long"]`，默认 `mid`。
  - `family=turtle` 时 `parameters` 只有 `entry_n` 和 `exit_n`。
  - `POST /api/tune/preview` 与 `/keep` 的 body 增加 `family` 和 `variant`。缺省 `family=p_v_link`，`variant` 为空，旧请求仍可用。
  - 保留唐奇安或海龟时只更新该组文件里的当前变体。`family=p_v_link` 的保留路径不写这两个目录。
  - `family` 是唐奇安或海龟且 `group=index` 时，市场缓存写完后调用现有期权缓存重建，覆盖 `option_chip_tickers()` 的全部标的。其他组不调用。

- [ ] **Step 1: Write the failing test**

`test_keep_donchian_writes_only_selected_variant`：index 的 mid 从 20 改为 25，long 仍是 50，`p_v_link` 文件的 `donchian_n` 不变。`test_keep_index_turtle_rebuilds_options`：用假重建函数断言期权重建被调用一次，`group=bond` 时不被调用。`test_tune_ui_family_switch`：`tune.js` 含 `family` 单选和未保留修改的切换确认。

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi python -m pytest tests/test_tune_keep.py::test_keep_donchian_writes_only_selected_variant tests/test_tune_api.py::test_keep_index_turtle_rebuilds_options tests/test_tune_ui.py::test_tune_ui_family_switch -v`

Expected: FAIL。

- [ ] **Step 3: Add family and variant to catalog, preview, keep, and the tune page**

预览卡片标题继续用「市场短名 · 策略名」。海龟和唐奇安的策略名用 i18n。切换策略族或变体时复用现有未保留对话框。市场勾选和区间不触发对话框。

- [ ] **Step 4: Run test to verify it passes**

Run: `conda run -n web4_vi python -m pytest tests/test_tune_keep.py tests/test_tune_api.py tests/test_tune_ui.py -v`

Expected: PASS。

- [ ] **Step 5: Commit**

```bash
git add api/tune_routes.py backtest/tune.py web/js/tune.js web/i18n tests/test_tune_keep.py tests/test_tune_api.py tests/test_tune_ui.py
git commit -m "feat: tune donchian and turtle separately from p_v_link"
```
