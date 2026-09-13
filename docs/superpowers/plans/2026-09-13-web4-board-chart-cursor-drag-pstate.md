# Web4 Board 图表光标钉住 / 左键拖移 / P状态 tooltip Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 情绪页三图支持点击钉住十字光标并用左右键巡日；全部日期横轴图支持滚轮缩放后左键拖移；策略 tooltip 的 P 状态行改为「P状态: up|down|range」并附收敛文案。

**Architecture:** 在 `charts.js` 的 `detailInsideDataZoom` 打开 `moveOnMouseMove`，并复用到融资/宏观日期图。钉光标状态放在模块级（或 `appState`）单例，详情三图共享同一索引；短点钉/解、Esc 解、左右键 ±1 并 `dataZoom` 保可见，用 `showTip`/`updateAxisPointer` 同步三图。P 状态行只改 `formatPStateLine` + i18n；脉冲行仍用 `pLine`。

**Tech Stack:** 前端 ES modules + ECharts；五语 i18n JSON；pytest 静态契约（conda `web4_vi`）。无后端 / 无 rebuild。

## Global Constraints

- 规格真源：`docs/superpowers/specs/2026-09-13-web4-board-chart-cursor-drag-pstate-design.md`
- **仅**使用 conda `web4_vi`：`conda run -n web4_vi python -m pytest …`
- 纯前端：不改策略、cache、API；**不** rebuild
- 钉光标：**仅** `chart-main` / `chart-u` / `chart-v`；融资与宏观只拖移
- 首页 `risk-overview-chart`、宏观 overview 柱图：**不加**缩放/拖移
- 状态词固定小写英文 `up`/`down`/`range`；coil 缺失 → `range（收敛未知）`
- 用户未要求时可暂缓 git commit，但步骤仍写出

---

## File Structure

```text
web/i18n/{zh-CN,zh-TW,en,ja,ko}.json   P 状态标签 + 收敛括号键
web/js/charts.js                       moveOnMouseMove；钉光标 helpers
web/js/risk.js                         formatPStateLine；绑钉；融资 dataZoom
web/js/macro.js                        日期线图 / combo 加 inside dataZoom
web/js/state.js                        可选：cursorPin 字段（若不用模块闭包）
tests/test_i18n.py                     i18n + 源码契约
docs/superpowers/specs/2026-09-13-…    状态行指向本计划
```

不拆新文件也可；若 `charts.js` 钉光标逻辑超过 ~120 行，可抽 `web/js/cursor-pin.js` 并由 `charts.js`/`risk.js` 导出——优先放 `charts.js` 保持现有结构。

---

### Task 1: P 状态行 i18n + `formatPStateLine`

**Files:**
- Modify: `web/i18n/zh-CN.json`, `zh-TW.json`, `en.json`, `ja.json`, `ko.json`（`strategy1.pcl`）
- Modify: `web/js/risk.js`（`formatPStateLine`）
- Modify: `tests/test_i18n.py`

**Interfaces:**
- Consumes: 现有 `formatPStateLine(state, coil)`、`t("strategy1.pcl.*")`
- Produces: 新键  
  - `pStateLine`: `"{label}{body}"` 或直接整行模板  
  - 推荐键集合：  
    - `pStateLine`: `"P状态: {body}"`（en: `"P state: {body}"`）  
    - `pStateMissing`: `"P状态: —"`  
    - `rangeCoil`: `"range（收敛）"`  
    - `rangeWideEn`: `"range（未收敛）"` — 命名用 `rangeNotCoil`  
    - `rangeCoilUnknown`: `"range（收敛未知）"`  
  - 保留 `pLine` 给脉冲行；可保留旧 `coil`/`rangeWide`/`notCoil`/`stateUp` 供其它处，但 `formatPStateLine` **不再**引用 `notCoil`/`stateUp`/`stateDown`/`coil`/`rangeWide`  
- 英文括号：`range (coiling)` / `range (not coiled)` / `range (coil unknown)`

- [ ] **Step 1: Write failing tests**

在 `tests/test_i18n.py` 的 `test_i18n_files_share_keys` 附近断言新键存在（五语键集相等已覆盖）：

```python
assert "strategy1.pcl.pStateLine" in base
assert "strategy1.pcl.pStateMissing" in base
assert "strategy1.pcl.rangeCoil" in base
assert "strategy1.pcl.rangeNotCoil" in base
assert "strategy1.pcl.rangeCoilUnknown" in base
```

在 `test_strategy1_day_and_note_have_no_action_placeholder` 或新建 `test_p_state_line_copy`：

```python
def test_p_state_line_copy():
    packs = {
        lang: json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
        for lang in LANGS
    }
    zh = packs["zh-CN"]["strategy1"]["pcl"]
    assert zh["pStateLine"] == "P状态: {body}"
    assert zh["pStateMissing"] == "P状态: —"
    assert zh["rangeCoil"] == "range（收敛）"
    assert zh["rangeNotCoil"] == "range（未收敛）"
    assert zh["rangeCoilUnknown"] == "range（收敛未知）"
    en = packs["en"]["strategy1"]["pcl"]
    assert en["pStateLine"] == "P state: {body}"
    assert en["rangeCoil"] == "range (coiling)"
    assert en["rangeNotCoil"] == "range (not coiled)"
    assert en["rangeCoilUnknown"] == "range (coil unknown)"
    # 脉冲行仍保留 P:
    for lang, pack in packs.items():
        assert pack["strategy1"]["pcl"]["pLine"].startswith("P:")
```

改写 `test_p_state_and_pulse_are_separate_lines` 中对 `formatPStateLine` 的断言：

```python
    state_fn = re.search(
        r"export function formatPStateLine[\s\S]*?(?=\nexport function )",
        risk,
    )
    assert state_fn
    body = state_fn.group(0)
    assert "strategy1.pcl.pStateLine" in body
    assert "strategy1.pcl.rangeCoilUnknown" in body
    assert '"up"' in body and '"down"' in body and '"range"' in body
    assert "strategy1.pcl.notCoil" not in body
    assert "pricePulseUp" not in body
    # 脉冲行仍用 pLine
    assert "strategy1.pcl.pLine" in pulse_fn.group(0)
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
conda run -n web4_vi python -m pytest tests/test_i18n.py::test_i18n_files_share_keys tests/test_i18n.py::test_p_state_line_copy tests/test_i18n.py::test_p_state_and_pulse_are_separate_lines -v
```

Expected: FAIL（缺键 / 旧 `notCoil` 仍在）

- [ ] **Step 3: Add i18n keys (all 5 langs)**

`zh-CN` 示例：

```json
"pStateLine": "P状态: {body}",
"pStateMissing": "P状态: —",
"rangeCoil": "range（收敛）",
"rangeNotCoil": "range（未收敛）",
"rangeCoilUnknown": "range（收敛未知）"
```

`zh-TW`：`P狀態:` + 相同英文状态词与繁体括号（收敛/未收斂/收斂未知）。  
`en`：如上。  
`ja`：`P状態: {body}`；括号 `(収束)` / `(未収束)` / `(収束不明)`。  
`ko`：`P상태: {body}`；括号 `(수렴)` / `(미수렴)` / `(수렴 미지)`。

保留既有 `pLine` 不变。

- [ ] **Step 4: Rewrite `formatPStateLine`**

替换 `web/js/risk.js` 中函数为：

```javascript
export function formatPStateLine(state, coil) {
  if (state == null) return t("strategy1.pcl.pStateMissing");
  let body = t("strategy1.pcl.dash");
  if (state === "up") body = "up";
  else if (state === "down") body = "down";
  else if (state === "range") {
    if (coil === true) body = t("strategy1.pcl.rangeCoil");
    else if (coil === false) body = t("strategy1.pcl.rangeNotCoil");
    else body = t("strategy1.pcl.rangeCoilUnknown");
  }
  return t("strategy1.pcl.pStateLine", { body });
}
```

- [ ] **Step 5: Run tests to verify they pass**

```bash
conda run -n web4_vi python -m pytest tests/test_i18n.py::test_i18n_files_share_keys tests/test_i18n.py::test_p_state_line_copy tests/test_i18n.py::test_p_state_and_pulse_are_separate_lines -v
```

Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add web/i18n/*.json web/js/risk.js tests/test_i18n.py
git commit -m "feat(ui): P-state tooltip line with English up/down/range"
```

---

### Task 2: 左键拖移 — 情绪三图 + 融资 + 宏观日期图

**Files:**
- Modify: `web/js/charts.js`（`detailInsideDataZoom`）
- Modify: `web/js/risk.js`（`renderMarginChart`）
- Modify: `web/js/macro.js`（`paintLineChart`、`paintRatesComboChart`；其它 category 日期图若存在一并加）
- Modify: `tests/test_i18n.py`（扩展 `test_detail_zoom_link_contracts`）

**Interfaces:**
- Consumes: 现有 `detailInsideDataZoom(xAxisIndex)`
- Produces: 同函数返回的 inside zoom 含 `moveOnMouseMove: true`；融资/宏观 `setOption` 含 `dataZoom: detailInsideDataZoom(...)`

- [ ] **Step 1: Write failing contract tests**

扩展 `test_detail_zoom_link_contracts`：

```python
def test_detail_zoom_link_contracts():
    charts = (JS_DIR / "charts.js").read_text(encoding="utf-8")
    risk = (JS_DIR / "risk.js").read_text(encoding="utf-8")
    macro = (JS_DIR / "macro.js").read_text(encoding="utf-8")
    assert "export function detailInsideDataZoom" in charts
    assert "moveOnMouseMove: true" in charts
    assert "moveOnMouseWheel: false" in charts
    assert "zoomOnMouseWheel: true" in charts
    assert "bindDetailZoomLink" in risk
    assert "detailInsideDataZoom" in risk  # margin + candles already
    # 融资图必须挂 dataZoom
    margin_fn = re.search(
        r"export function renderMarginChart[\s\S]*?(?=\nexport function )",
        risk,
    )
    assert margin_fn
    assert "detailInsideDataZoom" in margin_fn.group(0)
    assert "detailInsideDataZoom" in macro
    assert "paintLineChart" in macro
```

- [ ] **Step 2: Run test to verify it fails**

```bash
conda run -n web4_vi python -m pytest tests/test_i18n.py::test_detail_zoom_link_contracts -v
```

Expected: FAIL on `moveOnMouseMove: true` and/or margin/macro

- [ ] **Step 3: Enable drag on shared helper**

`web/js/charts.js` 中：

```javascript
export function detailInsideDataZoom(xAxisIndex = 0) {
  return [{
    type: "inside",
    xAxisIndex,
    filterMode: "filter",
    zoomOnMouseWheel: true,
    moveOnMouseMove: true,
    moveOnMouseWheel: false,
    minValueSpan: 20,
  }];
}
```

- [ ] **Step 4: Wire margin chart**

在 `renderMarginChart` 的 `setOption` 中加入（与其它轴配置并列）：

```javascript
dataZoom: detailInsideDataZoom(0),
```

确保 `risk.js` 已从 `charts.js` import `detailInsideDataZoom`（现有 candles/main 已 import；确认列表含之）。

- [ ] **Step 5: Wire macro date charts**

在 `macro.js` 顶部 import：

```javascript
import { ..., detailInsideDataZoom } from "./charts.js";
```

`paintLineChart` 的 `setOption` 增加：

```javascript
dataZoom: detailInsideDataZoom(0),
```

`paintRatesComboChart` 的 `option` 增加：

```javascript
dataZoom: detailInsideDataZoom(0),
```

**不要**给 `paintMacroOverviewChart` / `paintMacroLaborOverview` / 首页 `paintRiskOverviewChart` 加 dataZoom。

若还有其它 `xAxis: { type: "category", data: ...dates... }` 的宏观图（搜索 `paint`/`setOption`），同样加 `detailInsideDataZoom(0)`。

- [ ] **Step 6: Run tests**

```bash
conda run -n web4_vi python -m pytest tests/test_i18n.py::test_detail_zoom_link_contracts -v
```

Expected: PASS

- [ ] **Step 7: Commit**

```bash
git add web/js/charts.js web/js/risk.js web/js/macro.js tests/test_i18n.py
git commit -m "feat(ui): enable left-drag pan on date-axis charts"
```

---

### Task 3: 情绪页三光标钉住 + 左右键

**Files:**
- Modify: `web/js/charts.js`（钉住 API）
- Modify: `web/js/risk.js`（`loadSeries` 末尾绑定；清钉）
- Modify: `web/js/state.js`（可选字段，见下）
- Modify: `tests/test_i18n.py`

**Interfaces:**
- Consumes: `appState.detailChartTrio`、`bindDetailZoomLink`、`s.dates`
- Produces:
  - `clearDetailCursorPin()`
  - `bindDetailCursorPin({ charts, dates })`  
    - 短点（位移 ≤ 5px）：未钉→钉；已钉→解锁（不钉新日）  
    - Esc 解锁  
    - ArrowLeft/Right：索引 ±1，夹紧；`ensurePinnedVisible` 后三图 `showTip`  
    - 拖移结束：若钉住日不可见 → 自动 `ensurePinnedVisible`  
    - `loadSeries`/换 overlay/range/路由离开：调用 `clearDetailCursorPin`  
    - 双击复位缩放：**不**清钉

建议状态放模块闭包（`charts.js`），避免污染 `appState`；若需调试可挂 `appState.cursorPinIndex`。

- [ ] **Step 1: Write failing contract tests**

```python
def test_detail_cursor_pin_contracts():
    charts = (JS_DIR / "charts.js").read_text(encoding="utf-8")
    risk = (JS_DIR / "risk.js").read_text(encoding="utf-8")
    assert "export function bindDetailCursorPin" in charts
    assert "export function clearDetailCursorPin" in charts
    assert "ArrowLeft" in charts
    assert "ArrowRight" in charts
    assert "Escape" in charts
    assert "showTip" in charts
    assert "bindDetailCursorPin" in risk
    assert "clearDetailCursorPin" in risk
    # 融资图不绑钉
    margin_fn = re.search(
        r"export function renderMarginChart[\s\S]*?(?=\nexport function )",
        risk,
    )
    assert margin_fn
    assert "bindDetailCursorPin" not in margin_fn.group(0)
```

- [ ] **Step 2: Run test to verify it fails**

```bash
conda run -n web4_vi python -m pytest tests/test_i18n.py::test_detail_cursor_pin_contracts -v
```

Expected: FAIL

- [ ] **Step 3: Implement pin helpers in `charts.js`**

在 `bindDetailZoomLink` 附近追加（完整可粘贴实现；细节可微调但行为必须符合 spec）：

```javascript
const PIN_CLICK_PX = 5;
let pinState = {
  charts: [],
  dates: [],
  index: null,
  keyHandler: null,
  bound: [],
};

function pinChartOption(chart) {
  return chart?.getOption?.() || {};
}

function zoomWindowIndices(chart, n) {
  const opt = pinChartOption(chart);
  const dz = (opt.dataZoom || [])[0] || {};
  const start = dz.start != null ? dz.start : 0;
  const end = dz.end != null ? dz.end : 100;
  const i0 = Math.floor((start / 100) * (n - 1));
  const i1 = Math.ceil((end / 100) * (n - 1));
  return { i0, i1, start, end };
}

export function ensurePinnedVisible(charts, index, n) {
  if (index == null || n <= 0) return;
  const chart = (charts || []).find(Boolean);
  if (!chart) return;
  const { i0, i1, start, end } = zoomWindowIndices(chart, n);
  if (index >= i0 && index <= i1) return;
  const spanPct = Math.max(end - start, (20 / Math.max(n - 1, 1)) * 100);
  let newStart = (index / Math.max(n - 1, 1)) * 100 - spanPct / 2;
  newStart = Math.max(0, Math.min(100 - spanPct, newStart));
  const newEnd = newStart + spanPct;
  charts.filter(Boolean).forEach((c) => {
    c.dispatchAction({ type: "dataZoom", start: newStart, end: newEnd });
  });
}

function showPinnedTip(charts, index) {
  (charts || []).filter(Boolean).forEach((c) => {
    c.dispatchAction({ type: "showTip", seriesIndex: 0, dataIndex: index });
    c.dispatchAction({
      type: "updateAxisPointer",
      currTrigger: "mousemove",
      x: undefined,
      y: undefined,
      dataIndex: index,
      seriesIndex: 0,
    });
  });
}

function hidePinnedTip(charts) {
  (charts || []).filter(Boolean).forEach((c) => {
    c.dispatchAction({ type: "hideTip" });
  });
}

export function clearDetailCursorPin() {
  if (pinState.keyHandler) {
    document.removeEventListener("keydown", pinState.keyHandler);
    pinState.keyHandler = null;
  }
  pinState.bound.forEach(({ chart, zrHandlers, chartHandlers }) => {
    const zr = chart?.getZr?.();
    if (zr && zrHandlers) {
      zr.off("mousedown", zrHandlers.down);
      zr.off("mouseup", zrHandlers.up);
      zr.off("globalout", zrHandlers.out);
    }
    if (chart && chartHandlers) {
      chart.off("click", chartHandlers.click);
      chart.off("datazoom", chartHandlers.datazoom);
    }
  });
  hidePinnedTip(pinState.charts);
  pinState = { charts: [], dates: [], index: null, keyHandler: null, bound: [] };
}

export function bindDetailCursorPin({ charts, dates }) {
  clearDetailCursorPin();
  const list = (charts || []).filter(Boolean);
  const ds = dates || [];
  if (!list.length || !ds.length) return;
  pinState.charts = list;
  pinState.dates = ds;

  const setPin = (index) => {
    pinState.index = index;
    ensurePinnedVisible(list, index, ds.length);
    showPinnedTip(list, index);
  };
  const clearPinOnly = () => {
    pinState.index = null;
    hidePinnedTip(list);
  };

  pinState.keyHandler = (ev) => {
    if (pinState.index == null) return;
    if (ev.key === "Escape") {
      clearPinOnly();
      return;
    }
    if (ev.key !== "ArrowLeft" && ev.key !== "ArrowRight") return;
    ev.preventDefault();
    const delta = ev.key === "ArrowLeft" ? -1 : 1;
    const next = Math.max(0, Math.min(ds.length - 1, pinState.index + delta));
    setPin(next);
  };
  document.addEventListener("keydown", pinState.keyHandler);

  list.forEach((chart) => {
    let down = null;
    const zr = chart.getZr();
    const zrHandlers = {
      down: (e) => {
        down = { x: e.offsetX, y: e.offsetY };
      },
      up: () => {},
      out: () => { down = null; },
    };
    zr.on("mousedown", zrHandlers.down);
    zr.on("globalout", zrHandlers.out);

    const chartHandlers = {
      click: (params) => {
        if (down) {
          const dx = Math.abs((params.event?.offsetX ?? 0) - down.x);
          const dy = Math.abs((params.event?.offsetY ?? 0) - down.y);
          if (dx > PIN_CLICK_PX || dy > PIN_CLICK_PX) {
            down = null;
            return;
          }
        }
        down = null;
        if (pinState.index != null) {
          clearPinOnly();
          return;
        }
        const idx = params.dataIndex;
        if (idx == null || idx < 0) return;
        setPin(idx);
      },
      datazoom: () => {
        if (pinState.index == null) return;
        // 拖移结束后若钉日不可见则拉回
        ensurePinnedVisible(list, pinState.index, ds.length);
        showPinnedTip(list, pinState.index);
      },
    };
    chart.on("click", chartHandlers.click);
    chart.on("datazoom", chartHandlers.datazoom);
    // 钉住时鼠标移动仍刷回钉住日，避免悬停带走光标
    chart.getZr().on("mousemove", () => {
      if (pinState.index == null) return;
      showPinnedTip(list, pinState.index);
    });

    pinState.bound.push({ chart, zrHandlers, chartHandlers });
  });
}
```

实现时注意：

1. `click` 的 `dataIndex` 在 axis 触发时可能在 `params.batch` 或需用 `convertFromPixel`；若 ECharts 版本下 `params.dataIndex` 不稳定，改用：

```javascript
const point = [params.event.offsetX, params.event.offsetY];
const xVal = chart.convertFromPixel({ xAxisIndex: 0 }, point)[0];
const idx = typeof xVal === "number" ? Math.round(xVal) : ds.indexOf(xVal);
```

2. `datazoom` 回调里立刻 `ensurePinnedVisible` 可能在用户主动拖离钉日时「抢拖」——spec **要求**拖移结束后钉日可见，故保留；若手感过激，可对 `datazoom` 做 `mouseup` 后再 ensure（优先 `zr.on("mouseup")` 里 ensure）。

3. `clearDetailCursorPin` 必须在 `disposeCharts` 路径也能被调用，避免泄漏。

- [ ] **Step 4: Wire `risk.js`**

Import：

```javascript
import {
  ...,
  bindDetailCursorPin,
  clearDetailCursorPin,
} from "./charts.js";
```

`loadSeries` 开头或末尾：

```javascript
clearDetailCursorPin();
// ... setOption 三图 ...
appState.detailChartTrio = [main, uChart, vChart].filter(Boolean);
bindDetailZoomLink(appState.detailChartTrio);
bindDetailCursorPin({ charts: appState.detailChartTrio, dates: s.dates });
```

在 `disposeCharts` 被调用前清钉：改 `charts.js` 的 `disposeCharts` 开头调用 `clearDetailCursorPin()`（同文件，直接调），这样路由离开 / `renderRiskBoard` 都会清。

**不要**在 `resetDetailZoom`（双击）里清钉。

- [ ] **Step 5: Run contracts**

```bash
conda run -n web4_vi python -m pytest tests/test_i18n.py::test_detail_cursor_pin_contracts tests/test_i18n.py::test_detail_zoom_link_contracts -v
```

Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add web/js/charts.js web/js/risk.js tests/test_i18n.py
git commit -m "feat(ui): pin crosshair on detail charts with arrow keys"
```

---

### Task 4: Spec 状态 + 手工验收核对

**Files:**
- Modify: `docs/superpowers/specs/2026-09-13-web4-board-chart-cursor-drag-pstate-design.md`

**Interfaces:** 无代码接口

- [ ] **Step 1: Update spec header status**

将状态行改为：

```markdown
**状态:** 已确认（grill-me 2026-09-13）；实现计划见 `docs/superpowers/plans/2026-09-13-web4-board-chart-cursor-drag-pstate.md`
```

- [ ] **Step 2: Run full i18n suite**

```bash
conda run -n web4_vi python -m pytest tests/test_i18n.py -v
```

Expected: PASS

- [ ] **Step 3: Manual checklist（实现者勾选）**

1. 情绪页点标的 K → 三图钉住；左右键换日；到边视窗跟移。  
2. 再点解锁；Esc 解锁。  
3. 滚轮缩小后左键拖移；三图窗口一致；拖出钉日后窗口拉回钉日。  
4. 融资图、宏观线图/combo：可滚轮+拖；无钉住/无左右键效果。  
5. 策略 overlay：`P状态: range（未收敛）` 等；脉冲行仍 `P: 价格脉冲：…`。  
6. 换 range / overlay：钉消失；双击复位缩放后钉仍在。

- [ ] **Step 4: Commit**

```bash
git add docs/superpowers/specs/2026-09-13-web4-board-chart-cursor-drag-pstate-design.md docs/superpowers/plans/2026-09-13-web4-board-chart-cursor-drag-pstate.md
git commit -m "docs: link chart cursor/drag plan from spec"
```

---

## Spec coverage (self-review)

| Spec 要求 | Task |
|-----------|------|
| 钉光标 + 左右键 + 边缘跟移 | T3 |
| 再点 / Esc 解锁；短点不换钉日 | T3 |
| 三图共享钉日 | T3 |
| 换 overlay/range/离开清钉；双击保留 | T3 |
| 拖移后钉日不可见必须拉回 | T3 `datazoom`/`mouseup` |
| 左键拖移情绪三图 | T2 `moveOnMouseMove` |
| 融资 + 宏观日期图拖移 | T2 |
| 首页柱图不加 | T2 明确排除 |
| P状态 + up/down/range + 收敛未知 | T1 |
| 脉冲行仍 P: | T1 |
| 不 rebuild | Global |

**Placeholder scan:** 无 TBD。`convertFromPixel` 回退写在 T3 步骤内。  
**Type consistency:** `bindDetailCursorPin` / `clearDetailCursorPin` / `detailInsideDataZoom` 命名贯穿 T2–T3。
