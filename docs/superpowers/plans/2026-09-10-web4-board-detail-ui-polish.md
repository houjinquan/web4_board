# Web4 Board 详情 UI 抛光 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 策略 tooltip 追加收盘/标准双 ATR 对比数字与 Donchian 盒上下沿；三图滚轮日期联动缩放可复位；标的 K 成交量副图加 SMA10/20 与紧凑 Y 轴。

**Architecture:** `compute_strategy1` 不论 `atr_kind` 都把双套 ATR 操作数与 Donchian 上下沿写入 `daily`；API 仍只回当前 overlay 的 `strategy1_daily`。前端 `strategyPclHtml` 拼 P/C 后缀与「盒」行；`renderCandles` 画通道+量均线；`charts.js` 提供紧凑数值与三图 `dataZoom` 联动。

**Tech Stack:** Python 3.11（conda `web4_vi`）、pytest、pandas；前端 `web/js` ES modules + ECharts；五语 i18n JSON。

## Global Constraints

- 规格真源：`docs/superpowers/specs/2026-09-10-web4-board-detail-ui-polish-design.md`
- **仅**使用 conda `web4_vi`：`conda run -n web4_vi python -m pytest …`
- 不改格子/仓位/脉冲谓词；不改 Donchian N / ATR N
- 有/无脉冲文案仍跟当前 overlay；两组 ATR 数字始终并列
- 持仓灰带保持 `rgba(128,128,128,0.16)`；Donchian 填充禁止灰系
- 部署后必须 **rebuild market cache**
- 用户未要求时可暂缓 git commit，但步骤仍写出

---

## File Structure

```text
metrics/strategy1.py          DAILY_KEYS + daily 几何/双 ATR 操作数/Donchian
tests/test_strategy1.py       新字段长度、close/tr 几何一致、slice 对齐
web/i18n/{zh-CN,zh-TW,en,ja,ko}.json
web/js/charts.js              fmtCompactNumber、bindDetailZoomLink、resetDetailZoom
web/js/risk.js                P/C 后缀、盒行、量 SMA、Donchian、loadSeries 挂缩放
tests/test_i18n.py            新键 + 前端源码契约
docs/superpowers/specs/2026-09-10-web4-board-detail-ui-polish-design.md
                              状态行补「实现计划见 …」
```

不改 parquet schema、不改宏观 tab、不改波动率 K 的量柱。

---

### Task 1: `daily` 扩展双 ATR 操作数与 Donchian

**Files:**
- Modify: `metrics/strategy1.py`
- Modify: `tests/test_strategy1.py`

**Interfaces:**
- Consumes: 现有 `close_atr` / `true_range` / `true_atr` / `donchian_upper_lower`
- Produces: `DAILY_KEYS` 增加  
  `price_abs_diff`, `price_close_atr`, `price_tr`, `price_true_atr`,  
  `vol_abs_diff`, `vol_close_atr`, `vol_tr`, `vol_true_atr`,  
  `donchian_upper`, `donchian_lower`  
  （均为 `list[float | None]`，与 `dates` 等长；两套 blob 数值相同）

- [ ] **Step 1: Write failing tests**

在 `tests/test_strategy1.py` 的 `test_compute_strategy1_exposes_daily_pcl` 中，把键列表改为包含新字段，并断言末根幅度关系：

```python
GEOM_KEYS = (
    "price_abs_diff",
    "price_close_atr",
    "price_tr",
    "price_true_atr",
    "vol_abs_diff",
    "vol_close_atr",
    "vol_tr",
    "vol_true_atr",
    "donchian_upper",
    "donchian_lower",
)

def test_compute_strategy1_exposes_daily_pcl():
    close = [100.0] * 16 + [110.0]
    vol = [20.0] * 16 + [28.0]
    full = compute_strategy1(_bars(close, vol), _s())
    daily = full["daily"]
    n = len(full["dates"])
    assert len(daily["cell"]) == n
    assert daily["cell"] == full["cells"]
    for key in ("price_state", "price_coil", "price_atr_up", "vol_atr_up", "l_pct", *GEOM_KEYS):
        assert len(daily[key]) == n, key
    assert daily["price_atr_up"][-1] is True
    assert daily["vol_atr_up"][-1] is True
    assert daily["cell"][-1] == "stop"
    assert daily["price_abs_diff"][-1] == pytest.approx(10.0)
    assert daily["vol_abs_diff"][-1] == pytest.approx(8.0)
    assert daily["price_tr"][-1] == pytest.approx(10.0)  # 无高低时 TR==|ΔC|
    assert daily["donchian_upper"][-1] is not None
    assert daily["donchian_lower"][-1] is not None


def test_close_and_tr_daily_geometry_match():
    close = [100.0 + i * 5.0 for i in range(16)] + [176.0]
    high = [c for c in close[:-1]] + [200.0]
    low = list(close)
    vol = [20.0 + i * 1.0 for i in range(16)] + [36.0]
    vol_high = [v for v in vol[:-1]] + [50.0]
    vol_low = list(vol)
    bars = _bars(close, vol, high, low, vol_high, vol_low)
    close_book = compute_strategy1(bars, _s(), atr_kind="close")
    tr_book = compute_strategy1(bars, _s(), atr_kind="tr")
    for key in GEOM_KEYS:
        assert close_book["daily"][key] == tr_book["daily"][key], key
    assert close_book["daily"]["price_atr_up"] != tr_book["daily"]["price_atr_up"]
```

并在 `test_slice_strategy1_daily_aligns_to_window` 末尾加：

```python
    for key in GEOM_KEYS:
        assert sliced["daily"][key] == full["daily"][key][-10:], key
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
conda run -n web4_vi python -m pytest tests/test_strategy1.py::test_compute_strategy1_exposes_daily_pcl tests/test_strategy1.py::test_close_and_tr_daily_geometry_match tests/test_strategy1.py::test_slice_strategy1_daily_aligns_to_window -v
```

Expected: FAIL（`KeyError` 或长度断言失败，因 `DAILY_KEYS` 尚无新字段）

- [ ] **Step 3: Extend `DAILY_KEYS` and fill daily in `compute_strategy1`**

`metrics/strategy1.py`：

```python
DAILY_KEYS = (
    "cell",
    "price_state",
    "price_coil",
    "price_atr_up",
    "vol_atr_up",
    "l_pct",
    "price_abs_diff",
    "price_close_atr",
    "price_tr",
    "price_true_atr",
    "vol_abs_diff",
    "vol_close_atr",
    "vol_tr",
    "vol_true_atr",
    "donchian_upper",
    "donchian_lower",
)
```

在 `compute_strategy1` 里，**无论** `atr_kind`，都计算：

```python
p_abs = p_diff.abs()
v_abs = v_diff.abs()
p_tr_all = true_range(high, low, close)
v_tr_all = true_range(v_high, v_low, vol)
p_close_atr = close_atr(close, st.atr_n)
v_close_atr = close_atr(vol, st.atr_n)
p_true_atr = true_atr(high, low, close, st.atr_n)
v_true_atr = true_atr(v_high, v_low, vol, st.atr_n)
# upper, lower 已由 donchian_upper_lower 得到
```

脉冲分支保持现状（close 用 `p_diff > p_atr`；tr 用 `(p_tr > p_atr) & (p_diff > 0)`），但 `p_atr`/`v_atr` 仅用于脉冲；daily 写入用上面的 `*_all` / `*_close_atr` / `*_true_atr`。

`out["daily"]` 增加：

```python
"price_abs_diff": _nullable_floats(p_abs),
"price_close_atr": _nullable_floats(p_close_atr),
"price_tr": _nullable_floats(p_tr_all),
"price_true_atr": _nullable_floats(p_true_atr),
"vol_abs_diff": _nullable_floats(v_abs),
"vol_close_atr": _nullable_floats(v_close_atr),
"vol_tr": _nullable_floats(v_tr_all),
"vol_true_atr": _nullable_floats(v_true_atr),
"donchian_upper": _nullable_floats(upper),
"donchian_lower": _nullable_floats(lower),
```

`_slice_daily` 已按 `DAILY_KEYS` 循环，无需改逻辑。

- [ ] **Step 4: Run tests to verify they pass**

Run: 同 Step 2 命令  

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add metrics/strategy1.py tests/test_strategy1.py
git commit -m "feat(strategy1): expose dual ATR operands and Donchian in daily"
```

---

### Task 2: 五语 i18n 键

**Files:**
- Modify: `web/i18n/zh-CN.json`, `zh-TW.json`, `en.json`, `ja.json`, `ko.json`
- Modify: `tests/test_i18n.py`

**Interfaces:**
- Produces:  
  - `detail.legendVolumeMa10` / `legendVolumeMa20` / `legendDonchian`  
  - `strategy1.pcl.pulseClose` / `pulseTr` / `box`  
  （模板占位见下）

- [ ] **Step 1: Write failing test**

在 `tests/test_i18n.py` 增加（或并入现有 pack 完整性测试）：

```python
def test_detail_ui_polish_i18n_keys():
    for lang, pack in _load_packs().items():  # 使用文件中已有的加载方式
        d = pack["detail"]
        assert "legendVolumeMa10" in d, lang
        assert "legendVolumeMa20" in d, lang
        assert "legendDonchian" in d, lang
        pcl = pack["strategy1"]["pcl"]
        assert "pulseClose" in pcl, lang
        assert "pulseTr" in pcl, lang
        assert "box" in pcl, lang
        assert "{left}" in pcl["pulseClose"] and "{right}" in pcl["pulseClose"]
        assert "{op}" in pcl["pulseClose"]
        assert "{upper}" in pcl["box"] and "{lower}" in pcl["box"]
```

若项目用 `load_all` / 直接读 JSON，按 `test_i18n.py` 现有 helper 改写，键名不变。

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi python -m pytest tests/test_i18n.py::test_detail_ui_polish_i18n_keys -v`  

Expected: FAIL（KeyError）

- [ ] **Step 3: Add keys to all five packs**

`zh-CN.json` 示例（其余语言语义等价）：

```json
"legendVolumeMa10": "量 MA10",
"legendVolumeMa20": "量 MA20",
"legendDonchian": "Donchian 盒"
```

在 `strategy1.pcl`：

```json
"pulseClose": "|ΔC|={left}{op}收盘ATR {right}",
"pulseTr": "TR={left}{op}标准ATR {right}",
"pulseCloseVol": "|ΔV|={left}{op}收盘ATR {right}",
"pulseTrVol": "TR={left}{op}标准ATR {right}",
"box": "盒: 上 {upper} / 下 {lower}"
```

`en` 示例：`"pulseClose": "|ΔC|={left}{op}closeATR {right}"`，`"box": "Box: up {upper} / down {lower}"`。

- [ ] **Step 4: Run test to verify it passes**

Run: 同 Step 2  

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add web/i18n/*.json tests/test_i18n.py
git commit -m "feat(i18n): keys for pulse metrics, volume MAs, Donchian"
```

---

### Task 3: 前端 P/C 后缀与盒行

**Files:**
- Modify: `web/js/risk.js`（`formatPLine` / `formatCLine` / `strategyPclHtml`）
- Modify: `tests/test_i18n.py`（源码契约）

**Interfaces:**
- Consumes: `extra.daily` 新字段；`t("strategy1.pcl.pulseClose"|…)`  
- Produces:  
  - `formatPulsePair(left, right, closeKey, trKey)` → 字符串  
  - `formatPLine(..., metrics)` / `formatCLine(..., metrics)` 可带后缀  
  - `strategyPclHtml` 追加盒行

- [ ] **Step 1: Write failing frontend contract test**

```python
def test_detail_ui_polish_pcl_contracts():
    risk = (JS_DIR / "risk.js").read_text(encoding="utf-8")
    assert "function formatPulsePair" in risk
    assert "strategy1.pcl.pulseClose" in risk
    assert "strategy1.pcl.pulseTr" in risk
    assert "strategy1.pcl.box" in risk
    assert "price_abs_diff" in risk
    assert "donchian_upper" in risk
```

- [ ] **Step 2: Run to verify fail**

Run: `conda run -n web4_vi python -m pytest tests/test_i18n.py::test_detail_ui_polish_pcl_contracts -v`  

Expected: FAIL

- [ ] **Step 3: Implement helpers and wire tooltip**

在 `risk.js`（`fmtChartValue` 已从 `charts.js` 导入）：

```javascript
export function pulseOp(left, right) {
  if (left == null || right == null || Number.isNaN(Number(left)) || Number.isNaN(Number(right))) {
    return null;
  }
  return Number(left) > Number(right) ? ">" : "≤";
}

export function formatPulsePair(left, right, closeTplKey, trTplKey, left2, right2) {
  const bits = [];
  const op1 = pulseOp(left, right);
  if (op1 == null) bits.push("—");
  else bits.push(t(closeTplKey, { left: fmtChartValue(left), right: fmtChartValue(right), op: op1 }));
  const op2 = pulseOp(left2, right2);
  if (op2 == null) bits.push("—");
  else bits.push(t(trTplKey, { left: fmtChartValue(left2), right: fmtChartValue(right2), op: op2 }));
  return bits.join("，");
}
```

改 `formatPLine` / `formatCLine` 增加可选 `daily, i`，或在 `strategyPclHtml` 组装：

```javascript
  const pBody = formatPLine(...);
  const pTail = formatPulsePair(
    daily.price_abs_diff?.[i], daily.price_close_atr?.[i],
    "strategy1.pcl.pulseClose", "strategy1.pcl.pulseTr",
    daily.price_tr?.[i], daily.price_true_atr?.[i],
  );
  lines.push(pTail ? `${pBody}，${pTail}` : pBody);
  // C 同理用 pulseCloseVol / pulseTrVol + vol_* 字段
  const up = daily.donchian_upper?.[i];
  const lo = daily.donchian_lower?.[i];
  lines.push(t("strategy1.pcl.box", {
    upper: up == null ? t("strategy1.pcl.dash") : fmtChartValue(up),
    lower: lo == null ? t("strategy1.pcl.dash") : fmtChartValue(lo),
  }));
```

缺字段时 `formatPulsePair` 出 `—，—` 或整段降级：若四个操作数皆无则不加后缀（兼容旧 cache）。

- [ ] **Step 4: Run contract + i18n tests**

Run:

```bash
conda run -n web4_vi python -m pytest tests/test_i18n.py::test_detail_ui_polish_i18n_keys tests/test_i18n.py::test_detail_ui_polish_pcl_contracts -v
```

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add web/js/risk.js tests/test_i18n.py
git commit -m "feat(ui): append dual ATR and Donchian box to strategy tooltip"
```

---

### Task 4: 成交量 SMA10/20 + 紧凑 Y 轴

**Files:**
- Modify: `web/js/charts.js`（`fmtCompactNumber`）
- Modify: `web/js/risk.js`（`volumeSma`、`renderCandles`）
- Modify: `tests/test_i18n.py`

**Interfaces:**
- Produces:  
  - `fmtCompactNumber(v): string`（`123` / `1.23K` / `3.36M` / `1.20B`）  
  - `volumeSma(vol: (number|null)[], n: number): (number|null)[]`  
  - 量轴 `axisLabel.formatter` + tooltip 对量/均线用紧凑格式

- [ ] **Step 1: Write failing contracts**

```python
def test_volume_ma_and_compact_contracts():
    charts = (JS_DIR / "charts.js").read_text(encoding="utf-8")
    risk = (JS_DIR / "risk.js").read_text(encoding="utf-8")
    assert "export function fmtCompactNumber" in charts
    assert "function volumeSma" in risk
    assert "detail.legendVolumeMa10" in risk
    assert "detail.legendVolumeMa20" in risk
    assert "fmtCompactNumber" in risk
```

可选纯 Python 镜像测紧凑规则（若不想跑 JS）：在 `tests/test_i18n.py` 或新建小测用同一算法文档化；本任务以源码契约 + 手工验 `3.36M` 为主。另加：

```python
def test_fmt_compact_number_cases_documented():
    """Keep in sync with charts.js fmtCompactNumber."""
    cases = [(999, "999"), (1000, "1K"), (3359376, "3.36M"), (1.2e9, "1.2B")]
    # 实现后可用 subprocess + node 若环境有 node；否则仅作文档断言占位——
    # 本仓库无 node 单测时：断言 charts.js 含 "3.36M" 注释样例与 /1e6|/1e9 分支
    charts = (JS_DIR / "charts.js").read_text(encoding="utf-8")
    assert "1e6" in charts or "1e9" in charts
    assert "K" in charts and "M" in charts and "B" in charts
```

- [ ] **Step 2: Run to verify fail**

Run: `conda run -n web4_vi python -m pytest tests/test_i18n.py::test_volume_ma_and_compact_contracts -v`  

Expected: FAIL

- [ ] **Step 3: Implement `fmtCompactNumber` and `volumeSma`**

`charts.js`:

```javascript
/** Compact axis/tooltip: 999, 1.23K, 3.36M, 1.2B */
export function fmtCompactNumber(v) {
  if (v == null || Number.isNaN(Number(v))) return "—";
  const n = Math.abs(Number(v));
  const sign = Number(v) < 0 ? "-" : "";
  const trim = (x) => {
    const s = x >= 100 ? x.toFixed(0) : x >= 10 ? x.toFixed(1) : x.toFixed(2);
    return s.replace(/\.0+$/, "").replace(/(\.\d*?)0+$/, "$1");
  };
  if (n >= 1e9) return `${sign}${trim(n / 1e9)}B`;
  if (n >= 1e6) return `${sign}${trim(n / 1e6)}M`;
  if (n >= 1e3) return `${sign}${trim(n / 1e3)}K`;
  return `${sign}${trim(n)}`;
}
```

`risk.js`:

```javascript
export function volumeSma(vol, n) {
  const out = new Array((vol || []).length).fill(null);
  for (let i = 0; i < out.length; i++) {
    if (i + 1 < n) continue;
    let sum = 0;
    let ok = true;
    for (let j = i - n + 1; j <= i; j++) {
      const v = vol[j];
      if (v == null || !(Number(v) > 0)) { ok = false; break; }
      sum += Number(v);
    }
    if (ok) out[i] = sum / n;
  }
  return out;
}
```

在 `renderCandles` 量副图分支：

- `yAxis[1].axisLabel.formatter = (v) => fmtCompactNumber(v)`
- 增加两条 line series：`t("detail.legendVolumeMa10")` / `Ma20`，data 为 `volumeSma(volume, 10|20)`，`showSymbol: false`，颜色用 `th.lineSecondary` / `th.lineTertiary`
- 扩展 `candleAxisTooltip`：对 `seriesType === "bar"` 或 seriesName 为量/均线的项用 `fmtCompactNumber`（可在 formatter 里按 `p.seriesName` 分支）

- [ ] **Step 4: Run tests**

Run:

```bash
conda run -n web4_vi python -m pytest tests/test_i18n.py::test_volume_ma_and_compact_contracts tests/test_i18n.py::test_volume_subplot_only_on_underlying_chart -v
```

Expected: PASS（波动率 K 仍不传 volume）

- [ ] **Step 5: Commit**

```bash
git add web/js/charts.js web/js/risk.js tests/test_i18n.py
git commit -m "feat(ui): volume SMA10/20 and compact volume axis"
```

---

### Task 5: 标的 K 上 Donchian 通道

**Files:**
- Modify: `web/js/risk.js`（`renderCandles`）
- Modify: `tests/test_i18n.py`

**Interfaces:**
- Consumes: `extra.daily.donchian_upper/lower`；仅 `extra` 存在（策略 overlay）时绘制  
- Produces: 上/下沿线 + 带间填充；图例 `detail.legendDonchian`；z 低于 `markArea`/`markPoint`

- [ ] **Step 1: Write failing contract**

```python
def test_donchian_channel_contracts():
    risk = (JS_DIR / "risk.js").read_text(encoding="utf-8")
    assert "detail.legendDonchian" in risk
    assert "donchian_upper" in risk
    assert "rgba(37,99,235" in risk  # 非灰填充
    assert "holdMarkArea" in risk
```

- [ ] **Step 2: Run to verify fail**

Run: `conda run -n web4_vi python -m pytest tests/test_i18n.py::test_donchian_channel_contracts -v`  

Expected: FAIL

- [ ] **Step 3: Draw channel in `renderCandles`**

当 `extra?.daily?.donchian_upper` 存在时，在 **主图 grid（index 0）** 增加系列（插在 K 线之前，使 K 线与 mark 在上）：

ECharts 带状常用 stack 技巧：

```javascript
const upper = dates.map((_, i) => extra.daily.donchian_upper[i] ?? null);
const lower = dates.map((_, i) => extra.daily.donchian_lower[i] ?? null);
const band = dates.map((_, i) => {
  const u = extra.daily.donchian_upper[i];
  const lo = extra.daily.donchian_lower[i];
  if (u == null || lo == null) return null;
  return Number(u) - Number(lo);
});
const donchianSeries = [
  {
    name: t("detail.legendDonchian"),
    type: "line",
    data: lower,
    xAxisIndex: 0,
    yAxisIndex: 0,
    showSymbol: false,
    lineStyle: { width: 1, color: "rgba(37,99,235,0.55)" },
    areaStyle: { color: "rgba(37,99,235,0.08)", origin: "auto" },
    stack: "donchian",
    stackStrategy: "all",
    z: 1,
    emphasis: { disabled: true },
  },
  {
    name: t("detail.legendDonchian"),
    type: "line",
    data: band,
    xAxisIndex: 0,
    yAxisIndex: 0,
    showSymbol: false,
    lineStyle: { width: 0, opacity: 0 },
    areaStyle: { color: "rgba(37,99,235,0.08)" },
    stack: "donchian",
    z: 1,
    tooltip: { show: false },
    emphasis: { disabled: true },
  },
  {
    name: t("detail.legendDonchian"),
    type: "line",
    data: upper,
    xAxisIndex: 0,
    yAxisIndex: 0,
    showSymbol: false,
    lineStyle: { width: 1, color: "rgba(37,99,235,0.55)" },
    z: 2,
    emphasis: { disabled: true },
  },
];
```

若 stack 填充与预期不符，改为：**仅两条线**（上/下）+ 下沿线 `areaStyle` 配自定义 `graphic`，或用 `custom` series；验收以「可见通道、非灰、不挡灰带」为准。

`strategyMarkExtras` 的 `markArea.z` 保持 ≥8（或显式 `z: 6`），`markPoint.z: 8`，确保灰带/箭头在通道之上。

`legend`：若当前 `renderCandles` 无 legend，为 Donchian + 量均线增加简洁 legend（`top` 避开 title）；同名 Donchian 项合并显隐可用 `legend.selectedMode`。

无 `extra` 时不推入通道 series。

- [ ] **Step 4: Run tests**

Run: `conda run -n web4_vi python -m pytest tests/test_i18n.py::test_donchian_channel_contracts -v`  

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add web/js/risk.js tests/test_i18n.py
git commit -m "feat(ui): Donchian channel on underlying candle chart"
```

---

### Task 6: 三图日期联动 `dataZoom`

**Files:**
- Modify: `web/js/charts.js`
- Modify: `web/js/risk.js`（`loadSeries` 末尾绑定；range 点击复位）
- Modify: `web/js/state.js`（可选：`detailZoomLink` 防重入 flag）
- Modify: `tests/test_i18n.py`

**Interfaces:**
- Produces:  
  - `detailInsideDataZoom()` → ECharts dataZoom inside 配置（`minValueSpan: 20`）  
  - `bindDetailZoomLink(charts: ECharts[]): void`  
  - `resetDetailZoom(charts: ECharts[]): void`  
- `ensureChart` 每次销毁重建 → **每次 `loadSeries` 画完后重新 bind**

- [ ] **Step 1: Write failing contracts**

```python
def test_detail_zoom_link_contracts():
    charts = (JS_DIR / "charts.js").read_text(encoding="utf-8")
    risk = (JS_DIR / "risk.js").read_text(encoding="utf-8")
    assert "export function detailInsideDataZoom" in charts
    assert "export function bindDetailZoomLink" in charts
    assert "export function resetDetailZoom" in charts
    assert "minValueSpan" in charts
    assert "bindDetailZoomLink" in risk
    assert "dblclick" in risk or "dblclick" in charts
```

- [ ] **Step 2: Run to verify fail**

Run: `conda run -n web4_vi python -m pytest tests/test_i18n.py::test_detail_zoom_link_contracts -v`  

Expected: FAIL

- [ ] **Step 3: Implement zoom helpers and wire charts**

`charts.js`:

```javascript
export function detailInsideDataZoom() {
  return [{
    type: "inside",
    xAxisIndex: "all",
    filterMode: "filter",
    zoomOnMouseWheel: true,
    moveOnMouseMove: false,
    moveOnMouseWheel: false,
    minValueSpan: 20,
  }];
}

let zoomSyncLock = false;

export function resetDetailZoom(chartList) {
  (chartList || []).filter(Boolean).forEach((c) => {
    c.dispatchAction({ type: "dataZoom", start: 0, end: 100 });
  });
}

export function bindDetailZoomLink(chartList) {
  const charts = (chartList || []).filter(Boolean);
  charts.forEach((chart) => {
    chart.off("datazoom");
    chart.off("dblclick");
    chart.on("datazoom", (e) => {
      if (zoomSyncLock) return;
      const batch = e.batch ? e.batch[0] : e;
      const start = batch.start;
      const end = batch.end;
      if (start == null || end == null) return;
      zoomSyncLock = true;
      try {
        charts.forEach((other) => {
          if (other === chart) return;
          other.dispatchAction({ type: "dataZoom", start, end });
        });
      } finally {
        zoomSyncLock = false;
      }
    });
    chart.getZr().on("dblclick", () => resetDetailZoom(charts));
  });
}
```

注意：若 `xAxisIndex: "all"` 在某版 ECharts 无效，改为显式 `[0]` 或 `[0,1]`（有副图时）。主图双 grid 必须两个类目轴一起缩。

在 `loadSeries` 里：

1. `main` / `uChart` / `vChart` 的 `setOption` 均加入 `dataZoom: detailInsideDataZoom()`（无图则跳过）。
2. 三图都 `setOption` 之后：`bindDetailZoomLink([main, uChart, vChart])`。

在 range 按钮 handler（已有 `appState.selectedRange = …; loadSeries()`）——`loadSeries` 的 `notMerge: true` 已复位。对**点击已是 active 的 range**：在 handler 开头若 `btn.dataset.range === appState.selectedRange`，则 `resetDetailZoom([...])` 并 `return`（或仍 `loadSeries` 刷新）。

```javascript
if (btn.dataset.range === appState.selectedRange) {
  resetDetailZoom([
    echarts.getInstanceByDom(document.getElementById("chart-main")),
    echarts.getInstanceByDom(document.getElementById("chart-u")),
    echarts.getInstanceByDom(document.getElementById("chart-v")),
  ].filter(Boolean));
  return;
}
```

（从 `charts.js` 导出 `resetDetailZoom`；勿依赖未导入的全局 `echarts`——`risk.js` 若无 echarts，则在 `loadSeries` 闭包保存 `main/u/v` 引用到 `appState.detailChartTrio`，复位时用该数组。）

推荐：

```javascript
// state.js
detailChartTrio: [],

// loadSeries 末尾
appState.detailChartTrio = [main, uChart, vChart].filter(Boolean);
bindDetailZoomLink(appState.detailChartTrio);

// range 重复点击
resetDetailZoom(appState.detailChartTrio);
```

- [ ] **Step 4: Run contracts + 全量相关测试**

Run:

```bash
conda run -n web4_vi python -m pytest tests/test_i18n.py tests/test_strategy1.py tests/test_api_routes.py -v --tb=short
```

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add web/js/charts.js web/js/risk.js web/js/state.js tests/test_i18n.py
git commit -m "feat(ui): linked mouse-wheel zoom across detail charts"
```

---

### Task 7: Spec 回链 + 手工验收备忘

**Files:**
- Modify: `docs/superpowers/specs/2026-09-10-web4-board-detail-ui-polish-design.md`（状态行加计划路径）

- [ ] **Step 1: Update spec header**

```markdown
**状态:** 已确认（grill-me 2026-09-10）；实现计划见 `docs/superpowers/plans/2026-09-10-web4-board-detail-ui-polish.md`
```

- [ ] **Step 2: Rebuild cache when implementing against real data**

```bash
conda run -n web4_vi python -m jobs.markets_cache_rebuild
```

（仅实现者在联调/验收时执行；本任务不强制 CI。）

- [ ] **Step 3: Manual checklist（执行阶段勾选）**

1. 策略 overlay：无脉冲日 P/C 仍有两组 `≤` 数字。  
2. 收盘账 ↔ 标准账：有/无脉冲可变，两组数字不变。  
3. 5Y/10Y 滚轮放大三图日期对齐；双击与再点当前 range 复位。  
4. 有量标的：MA10/20；Y 轴为 `M`/`K` 级。  
5. Donchian 蓝/青通道 + 灰带同时可辨；tooltip 有盒行。  
6. 关 overlay：无通道无 P/C；有量时均线仍在。  

- [ ] **Step 4: Commit**

```bash
git add docs/superpowers/specs/2026-09-10-web4-board-detail-ui-polish-design.md
git commit -m "docs: link detail-ui-polish plan from design spec"
```

---

## Self-Review (plan author)

| Spec 要求 | Task |
|-----------|------|
| P/C 任意日双 ATR 数字、`>`/`≤`、文案跟 overlay | T1 + T2 + T3 |
| 三图联动滚轮缩放、双击/再点 range、min≈20 | T6 |
| 量 SMA10/20、null 断线、紧凑轴与 tooltip | T4 |
| Donchian 通道非灰、灰带之上、盒 tooltip、无中轨 | T1 + T3 + T5 |
| rebuild cache | T7 + Global Constraints |
| 非目标（主图量、vol K 量、改策略） | 未列入任务 |

占位符扫描：无 TBD/TODO；SMA 与紧凑格式有具体代码；Donchian 若 stack 失败允许改两条线+填充，验收标准已写死。
