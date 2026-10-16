# 策略收益表与曲线叠加 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把策略收益区改成左成交表、右子标的对比表，并让收益曲线可以多选叠加同页其他策略和买入持有。

**Architecture:** series 在请求任一 `P_V_LINK` 时一次算好 LS、OL、OS 三个窗口，标记仍只属于第一个 token。对比表走两个只返回 `metrics` 的新接口，行集合由前端的子 Tab 列表决定。勾选、换主策略交接、排序和涨跌色放在无 DOM 的 `web/js/returnOverlay.js`，由 `strategyReturn.js` 画出来，`risk.js` 和 `options.js` 负责取数和会话。

**Tech Stack:** Python 3.11、FastAPI、现有 `metrics.window_return`、vanilla ES modules、五份 `web/i18n/*.json`、pytest、Node 用来执行纯函数。

**Spec:** `docs/superpowers/specs/2026-10-16-web4-board-return-panel-design.md`

## Global Constraints

- 成交表最高 `320px`。两表在 `800px` 以下改为一列。涨跌色只用已有的 `.pos` 和 `.neg`。
- 对比表列顺序固定为：指数名称、策略、总收益、年化收益、夏普、最大回撤、买入持有总收益、买入持有年化、买入持有最大回撤、交易次数、胜率。表头不可排序，没有列筛选。
- 上色的对比列只有总收益、年化收益、最大回撤和三个买入持有收益。夏普、交易次数、胜率不上色。
- 成交表上色：`buy`/`open`/`long` 为 `pos`，`sell`/`close`/`stop`/`short` 为 `neg`，`reverse` 和 `flat` 无色。期权成交表不上色。
- 叠加 id：`buy_hold`、`p_v_link_ls`、`p_v_link_ol`、`p_v_link_os`、`p_option_link_v1`、`p_option_link_v2`。情绪页家族是前三个 `p_v_link_*`。期权页家族是两个 `p_option_link_*`。
- 会话字段名是 `returnOverlays`。缺省为 `["buy_hold"]`。保存下来的空数组保持为空。未知 id 丢掉。
- 实线图例用主策略标签。买入持有图例继续用 `returns.buyHoldCurve`（简体「买入持有收益率」）。标记只来自主策略。
- 对比接口不返回 `curve` 和 `trades`。`metrics` 与同一窗口的 series `metrics` 相等。
- 简体新文案：`指数名称`、`策略`、`年化收益`、`叠加`。`年化收益` 是表头，不替换指标条上的 `年化`。
- 不提交 git，除非用户另外要求。

## Review Focus

- 把指标从 OL 改成 LS 时，OL 必须留在叠加里，LS 必须离开叠加。背离和空指标不得被写进叠加。Task 3 用 `handoffReturnOverlay` 钉住。
- 用户取消买入持有后再刷新，不得自动勾回。Task 3 用 `normalizeReturnOverlays([])` 钉住。
- 缓存缺失的子标的仍要占一行，且 `metrics` 为 `null`。Task 2 用只种了 `us_spx_vix` 的 index 板钉住。
- 请求 `overlays=p_v_link_os` 时，三个窗口都在，但标记和 `p_v_link_status.overlay` 仍只属于 OS。Task 1 钉住。
- 先发出的 1Y 对比响应，在用户已经改到 3M 之后不得回写表格。Task 3 用 `beginCompareRequest` 钉住，Task 5 必须使用它。

---

### Task 1: 一次返回三条 P_V_LINK 窗口

**Files:**
- Modify: `api/routes.py`（`market_series` 里组装 `strategy_windows` 的循环）
- Test: `tests/test_api_routes.py`

**Interfaces:**
- Consumes: 现有 `book_map` 和 `build_marker_windows`
- Produces: 只要 `overlays` 里有任一 `p_v_link_ls|ol|os`，`strategy_windows` 就同时包含这三个 key。`p_v_link_markers`、`p_v_link_holds`、`p_v_link_status`、`p_v_link_daily` 仍只来自第一个 `p_v_link` token。没有 `p_v_link` token 时 `strategy_windows` 仍是 `{}`。

- [ ] **Step 1: Write the failing test**

在 `test_series_p_v_link_overlay_filter` 的 `short` 断言后加：

```python
assert set(short["strategy_windows"]) == {
    "p_v_link_ls",
    "p_v_link_ol",
    "p_v_link_os",
}
both = client.get(
    "/api/markets/us_spx_vix/series?range=3M&overlays=p_v_link_ol,p_v_link_ls"
).json()
assert both["p_v_link_status"]["overlay"] == "p_v_link_ol"
assert set(both["strategy_windows"]) == {
    "p_v_link_ls",
    "p_v_link_ol",
    "p_v_link_os",
}
div = client.get(
    "/api/markets/us_spx_vix/series?range=3M&overlays=divergence"
).json()
assert div["strategy_windows"] == {}
assert div["p_v_link_markers"] == []
```

原来的 `div = client.get(...divergence...)` 合并进这一段，避免同名变量盖住断言。

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_api_routes.py::test_series_p_v_link_overlay_filter -v`

Expected: FAIL，因为 `strategy_windows` 目前只有被请求的那一个 key。

- [ ] **Step 3: Implement the window loop in `api/routes.py`**

标记循环保持 `break`，继续只取第一个 token。在它之后，对 `book_map` 的三个 key 各调用一次 `build_marker_windows`，但仅当 `overlay_key` 非空。三个窗口都写入 `strategy_windows`。不要把另外两本账的 markers 写进 `p_v_link_markers`。

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_api_routes.py::test_series_p_v_link_overlay_filter -v`

Expected: PASS

- [ ] **Step 5: Do not commit**

---

### Task 2: 板块与期权的对比指标接口

**Files:**
- Modify: `metrics/window_return.py`
- Modify: `api/schemas.py`
- Modify: `api/routes.py`
- Modify: `api/options_routes.py`（新路由必须写在 `/options/{ticker}` 之前）
- Test: `tests/test_api_routes.py`
- Test: `tests/test_options_api.py`

**Interfaces:**
- Consumes: `build_marker_windows`、`_options_strategy_windows`、`load_markets()`、`option_chip_tickers()`
- Produces:
  - `COMPARE_METRIC_KEYS: tuple[str, ...]`，顺序为 `total_return`、`annualized_return`、`sharpe`、`max_drawdown`、`buy_hold_total_return`、`buy_hold_annualized_return`、`buy_hold_max_drawdown`、`n_trades`、`win_rate`
  - `window_metrics(packed: dict, range_code: str) -> dict[str, float | None] | None`
  - `GET /api/boards/{board}/strategy-returns?overlay=&range=`
  - `GET /api/options/strategy-returns?profile=&range=`
  - 响应模型 `StrategyReturnTableResponse`：`board: str`、`strategy: str`、`range: str`、`rows: list[{id: str, metrics: dict | None}]`。期权响应用 `board="options"`。

- [ ] **Step 1: Write the failing tests**

`tests/test_api_routes.py`：

```python
def test_board_strategy_returns_keeps_missing_markets(tmp_path):
    from config import load_markets

    _seed(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    response = client.get(
        "/api/boards/index/strategy-returns?overlay=p_v_link_ol&range=3M"
    )
    assert response.status_code == 200
    body = response.json()
    ids = [item.id for item in load_markets() if item.board == "index"]
    assert [row["id"] for row in body["rows"]] == ids
    by_id = {row["id"]: row["metrics"] for row in body["rows"]}
    assert by_id["us_ndx_vxn"] is None
    series = client.get(
        "/api/markets/us_spx_vix/series?range=3M&overlays=p_v_link_ol"
    ).json()
    assert by_id["us_spx_vix"] == series["strategy_windows"]["p_v_link_ol"]["3M"]["metrics"]
    assert "curve" not in body["rows"][0]
    assert client.get(
        "/api/boards/nope/strategy-returns?overlay=p_v_link_ol&range=3M"
    ).status_code == 400
    assert client.get(
        "/api/boards/index/strategy-returns?overlay=divergence&range=3M"
    ).status_code == 400
```

`tests/test_options_api.py` 在已有期权 series 夹具上追加：状态码 200；`rows` 的 id 顺序等于 `option_chip_tickers()`；有缓存的 ticker，其 `metrics` 等于 `GET /api/options/{ticker}?range=6M` 里 `strategy_windows.p_option_link_v1["6M"].metrics`；把该 ticker 的缓存文件删掉后，同一 id 的 `metrics` 为 `null` 且行还在。`profile=nope` 返回 400。

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_api_routes.py::test_board_strategy_returns_keeps_missing_markets tests/test_options_api.py -k strategy_returns -v`

Expected: FAIL，路由不存在，状态码 404。

- [ ] **Step 3: Implement `window_metrics` and the two routes**

`window_metrics` 只从 `packed[range_code].metrics` 拷贝 `COMPARE_METRIC_KEYS`。缺窗口或没有 `metrics` 时返回 `None`。

板块路由：`board` 必须是五个情绪板之一，`overlay` 必须是三个 `p_v_link_*` 之一，`range` 必须通过 `chart_range_codes`。按 `load_markets()` 里该 board 的顺序逐个读 `cache/markets/{id}.json`。优先用 `series_by_range["ALL"]`，没有则用 `series_by_range[range]`。用该 overlay 对应的 `short|long|ls` markers 调用 `build_marker_windows`，再取 `window_metrics`。文件不存在、没有序列、或账本缺失时，该行 `metrics` 为 `null`。

期权路由注册在 `/options/{ticker}` 之前。`profile` 只接受 `p_option_link_v1` 和 `p_option_link_v2`。按 `option_chip_tickers()` 的顺序读 `cache/options/{ticker}.json`，复用 `_options_strategy_windows`，再取 `window_metrics`。缺文件时 `metrics` 为 `null`。

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_api_routes.py::test_board_strategy_returns_keeps_missing_markets tests/test_options_api.py -k strategy_returns -v`

Expected: PASS

- [ ] **Step 5: Do not commit**

---

### Task 3: 叠加规则与会话

**Files:**
- Create: `web/js/returnOverlay.js`
- Modify: `web/js/state.js`（`saveSessionUi` / `restoreSessionUi`）
- Test: `tests/test_return_overlay.py`

**Interfaces:**
- Consumes: 无
- Produces: 下面这些导出。Task 4 和 Task 5 只能用这些名字。

```javascript
export const BUY_HOLD_ID = "buy_hold";
export const MARKET_STRATEGY_IDS = ["p_v_link_ls", "p_v_link_ol", "p_v_link_os"];
export const OPTION_STRATEGY_IDS = ["p_option_link_v1", "p_option_link_v2"];

export function normalizeReturnOverlays(raw: unknown): string[]
export function handoffReturnOverlay(checked: string[], previousPrimary: string, nextPrimary: string): string[]
export function overlayMenuIds(familyIds: string[], primaryId: string): string[]
export function activeOverlayIds(checked: string[], familyIds: string[], primaryId: string): string[]
export function sortCompareRows(rows: {totalReturn: number | null, order: number}[]): typeof rows
export function tradeCellTone(key: string, raw: string): "" | "pos" | "neg"
export function beginCompareRequest(): number
export function isCompareCurrent(token: number): boolean
```

`normalizeReturnOverlays`：非数组返回 `["buy_hold"]`；数组则按原顺序保留合法 id，空数组返回 `[]`。`handoffReturnOverlay` 先规范化，再去掉 `nextPrimary`；只有 `previousPrimary` 属于六个策略 id 且不是 `buy_hold` 时才追加，已存在则不移动。`overlayMenuIds` 是家族里除主策略外的 id，最后加 `buy_hold`。`activeOverlayIds` 是勾选与菜单的交集，按菜单顺序。`sortCompareRows`：`totalReturn` 不是有限数的排最后，其余从高到低，相同则 `order` 小的在前。`tradeCellTone` 按 Global Constraints。`beginCompareRequest` 每次加一，只有最后一次 token 使 `isCompareCurrent` 为真。

- [ ] **Step 1: Write the failing test**

`tests/test_return_overlay.py` 用 `subprocess.run(["node", "--input-type=module", "-e", script], cwd=项目根, check=False)` 导入 `./web/js/returnOverlay.js`。脚本抛错则测试失败。断言：

```javascript
handoffReturnOverlay(["buy_hold"], "p_v_link_ol", "p_v_link_ls")
  // ["buy_hold", "p_v_link_ol"]
handoffReturnOverlay(["buy_hold", "p_v_link_ls"], "divergence", "p_v_link_ol")
  // ["buy_hold"]
normalizeReturnOverlays(undefined) // ["buy_hold"]
normalizeReturnOverlays([]) // []
normalizeReturnOverlays(["nope", "p_v_link_ol", "buy_hold"])
  // ["p_v_link_ol", "buy_hold"]
overlayMenuIds(MARKET_STRATEGY_IDS, "p_v_link_ol")
  // ["p_v_link_ls", "p_v_link_os", "buy_hold"]
activeOverlayIds(
  ["buy_hold", "p_v_link_ls", "p_option_link_v1"],
  MARKET_STRATEGY_IDS,
  "p_v_link_ol",
) // ["p_v_link_ls", "buy_hold"]
sortCompareRows([
  {totalReturn: null, order: 0},
  {totalReturn: 0.1, order: 1},
  {totalReturn: 0.2, order: 2},
  {totalReturn: 0.1, order: 3},
]).map((row) => row.order) // [2, 1, 3, 0]
tradeCellTone("action", "stop") // "neg"
tradeCellTone("action", "reverse") // ""
tradeCellTone("position", "flat") // ""
```

再调用两次 `beginCompareRequest`，第一次的 token 不再 current。

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_return_overlay.py -v`

Expected: FAIL，模块不存在。

- [ ] **Step 3: Implement `web/js/returnOverlay.js` and session restore**

按 Interfaces 写纯函数，不导入 DOM 或其他本地模块。`state.js` 的 `saveSessionUi` 写入 `returnOverlays: appState.returnOverlays`。`restoreSessionUi` 用 `normalizeReturnOverlays`：字段缺失时走缺省，字段是数组时把该数组交进去。`appState` 初值是 `["buy_hold"]`。`state.js` 只能增加这一处导入。

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_return_overlay.py tests/test_i18n.py::test_option_tooltip_copy -v`

Expected: PASS。第二个测试锁着 `optionStrategyProfile` 的会话读写，用来确认没有把原字段改掉。

- [ ] **Step 5: Do not commit**

---

### Task 4: 收益区画两表和叠加菜单

**Files:**
- Modify: `web/js/strategyReturn.js`
- Modify: `web/styles.css`
- Modify: `web/i18n/zh-CN.json`
- Modify: `web/i18n/zh-TW.json`
- Modify: `web/i18n/en.json`
- Modify: `web/i18n/ja.json`
- Modify: `web/i18n/ko.json`
- Test: `tests/test_i18n.py`

**Interfaces:**
- Consumes: Task 3 的 `overlayMenuIds`、`activeOverlayIds`、`sortCompareRows`、`tradeCellTone`、`BUY_HOLD_ID`
- Produces: `paintStrategyReturn` 增加这些字段，原有字段保留：

```javascript
paintStrategyReturn({
  title, pack, dates, columns, formatCell, markers = [],
  primaryId, primaryLabel,
  familyIds,
  overlayLabels, // { [id]: string }，含 buy_hold
  packsById,     // { [strategyId]: pack | null }
  compareRows,   // { id, name, href, metrics, active }[]
  onOverlaysChange, // (next: string[]) => void
})
```

`strategyReturnSectionHtml` 在 `${trailing}` 后放 `<div class="return-overlay" id="return-overlay"></div>`。表格区改为：

```html
<div class="return-tables">
  <div class="return-trades-scroll"><table class="macro-table return-trades" id="strategy-return-table"></table></div>
  <div class="return-compare-scroll"><table class="macro-table return-compare" id="strategy-return-compare"></table></div>
</div>
```

- [ ] **Step 1: Write the failing test**

在 `tests/test_i18n.py` 增加 `test_return_panel_copy_and_layout`。五份语言包都有 `returns.colInstrument`、`returns.colStrategy`、`returns.colAnnualized`、`returns.overlay`。简体分别是 `指数名称`、`策略`、`年化收益`、`叠加`。繁体 `指數名稱`、`策略`、`年化收益`、`疊加`。英文 `Instrument`、`Strategy`、`Ann. return`、`Overlay`。日文 `銘柄`、`戦略`、`年率収益`、`重ね表示`。韩文 `종목`、`전략`、`연환산 수익`、`겹쳐 보기`。

同时读 `strategyReturn.js` 和 `styles.css`，断言存在 `return-tables`、`return-trades-scroll`、`return-compare`、`return-overlay`、`max-height: 320px`、`max-width: 800px`、`pop.style.position = "fixed"`、`primaryLabel`、`sortCompareRows`、`tradeCellTone`。区块标题继续用 `returns.title`。主曲线的 `name:` 用 `primaryLabel`，文件里不再出现 `name: t("returns.title")`。对比表列的 i18n key 按这个顺序出现：`returns.colInstrument`、`returns.colStrategy`、`returns.total`、`returns.colAnnualized`、`returns.sharpe`、`returns.maxDrawdown`、`returns.buyHoldTotal`、`returns.buyHoldAnnualized`、`returns.buyHoldMaxDrawdown`、`returns.trades`、`returns.winRate`。`markPoint` 只出现一次。

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_i18n.py::test_return_panel_copy_and_layout tests/test_i18n.py::test_i18n_files_share_keys -v`

Expected: FAIL，新 key 不存在。

- [ ] **Step 3: Implement the panel**

五份 i18n 按 Step 1 的文案加 key。CSS：`.return-tables` 在宽屏是 `max-content minmax(0, 1fr)`，`800px` 以下是一列。`.return-trades { width: max-content; }`。`.return-trades-scroll { max-height: 320px; overflow: auto; }`。`.return-compare-scroll { overflow-x: auto; }`。`.return-trades td.pos` 不必另写，沿用全局 `.pos` / `.neg`。

`paintCurve` 改为接收主序列名，以及额外序列 `{name, data, dashed, color}`。主线用 `linePrimary` 实线。家族叠加线按 `lineTertiary`、`signalLong`、`signalShort` 的顺序取色，虚线。买入持有继续用 `lineSecondary` 虚线，而且只在 `activeOverlayIds` 含 `buy_hold` 时绘制。标记仍只打在主线上。

成交表单元格包一层 span 或给 `td` 加 `tradeCellTone` 的类。期权不传 tone 时不加类。打开筛选时把弹层设为 `position: fixed`，坐标来自按钮的 `getBoundingClientRect`。`.return-trades-scroll` 滚动时关掉弹层。

对比表调用 `sortCompareRows` 前，把 `metrics.total_return` 映成 `totalReturn`，把芯片下标映成 `order`。`metrics` 为空时数字是「—」。名称是指向 `href` 的链接。`active` 行加 `active`。策略列每行都是 `primaryLabel`。数字格式复用现有的 `fmtReturnPct`、`fmtSharpe`、`fmtTradeCount`。

叠加菜单是一组 checkbox，选项来自 `overlayMenuIds`，标签来自 `overlayLabels`。变更时调用 `onOverlaysChange`，不在这个文件里写 `sessionStorage`。

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_i18n.py::test_return_panel_copy_and_layout tests/test_i18n.py::test_i18n_files_share_keys tests/test_i18n.py::test_return_metric_copy_and_strip_order -v`

Expected: PASS。最后一条确认指标条的九个 key 顺序没被表头改掉。

- [ ] **Step 5: Do not commit**

---

### Task 5: 接到情绪页和期权页

**Files:**
- Modify: `web/js/risk.js`（`bindOverlaySelects`、`paintMarketStrategyReturn`）
- Modify: `web/js/options.js`（`bindOptionStrategySelect`、`paintOptionStrategyReturn`）
- Test: `tests/test_i18n.py`

**Interfaces:**
- Consumes: Task 2 的两个 URL，Task 3 的 `handoffReturnOverlay`、`beginCompareRequest`、`isCompareCurrent`、`MARKET_STRATEGY_IDS`、`OPTION_STRATEGY_IDS`、`BUY_HOLD_ID`，Task 4 的 `paintStrategyReturn` 新字段
- Produces: 两个页面都会在主策略真正变化时交接叠加并 `saveSessionUi`。对比行来自当前芯片。情绪页请求 `/api/boards/${board}/strategy-returns?overlay=${overlay}&range=${range}`。期权页请求 `/api/options/strategy-returns?profile=${profile}&range=${range}`。

- [ ] **Step 1: Write the failing test**

在 `test_return_panel_copy_and_layout` 或新测试里断言 `risk.js` 含 `handoffReturnOverlay`、`beginCompareRequest`、`isCompareCurrent`、`/api/boards/`、`strategy-returns`。`options.js` 含同样的三个函数名和 `/api/options/strategy-returns`。`macro.js` 不含 `strategyReturnSectionHtml`。`paintMarketStrategyReturn` 仍在 `isStrategyOverlay` 为假时调用 `paintStrategyReturn({ pack: null })`。

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_i18n.py::test_return_panel_copy_and_layout -v`

Expected: FAIL，两个页面还没引用这些函数。

- [ ] **Step 3: Wire both pages**

`bindOverlaySelects`：在写入新 `appState.overlay` 之前记下旧值。新旧都是策略 id 且不同时，`appState.returnOverlays = handoffReturnOverlay(...)`。然后照旧同步所有 `.overlay-select`、`saveSessionUi`、`loadSeries`。不要因为只改了叠加勾选就重新请求 series。

`paintMarketStrategyReturn`：`packsById` 来自 `s.strategy_windows[id][selectedRange]`。`familyIds` 为 `MARKET_STRATEGY_IDS`。`overlayLabels` 用 `detail.overlayPVLinkLs|Ol|Os` 和 `returns.buyHoldCurve`。`compareRows` 先用当前板芯片生成，`metrics` 先空着，名字用 `marketShortName`，`href` 为 `#/m/${id}`。发出对比请求前调用 `beginCompareRequest`。响应回来时，token 不是 `isCompareCurrent` 就丢弃。用返回的 `metrics` 填进行里再画一次。请求失败时保留「—」行。

期权页同样处理。`familyIds` 为 `OPTION_STRATEGY_IDS`。标签用 `options.pOptionLinkV1`、`options.pOptionLinkV2` 和 `returns.buyHoldCurve`。`href` 为 `#/options/${ticker}`。`bindOptionStrategySelect` 用同一套交接。

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_i18n.py::test_return_panel_copy_and_layout tests/test_return_overlay.py tests/test_api_routes.py::test_series_p_v_link_overlay_filter tests/test_api_routes.py::test_board_strategy_returns_keeps_missing_markets -v`

Expected: PASS

- [ ] **Step 5: Check the panel in the browser**

用现有的看板页面打开一个指数子 Tab，确认：成交表在左且上色，对比表在右且当前行高亮，点另一个名称会切换子 Tab，叠加菜单默认只有买入持有，再勾一个策略后图上出现虚线且图例是策略名，把指标从 OL 改到 LS 后 OL 变成虚线。视口窄于 800px 时两表上下叠放。若本地没有可打开的服务，停下来说明没验证到哪一步。

- [ ] **Step 6: Do not commit**
