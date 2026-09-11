# Web4 Board 脉冲方向语义文案 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 策略 P/C 短句改为「脉冲：上/下/无」，补齐向下脉冲展示字段与方向化 tooltip 数字；格子与向上脉冲谓词不变。

**Architecture:** `compute_strategy1` 写入有符号 `price_diff`/`vol_diff` 与按 `atr_kind` 分叉的 `*_atr_down`；前端按 up→down→none→dash 选短句，收盘组用带符号 Δ 门槛、标准组用 `TR… · Δ…` 两段拼接。部署后 rebuild market cache。

**Tech Stack:** Python 3.11（conda `web4_vi`）、pytest、pandas；前端 `web/js` ES modules；五语 i18n JSON。

## Global Constraints

- 规格真源：`docs/superpowers/specs/2026-09-11-web4-board-pulse-direction-copy-design.md`
- **仅**使用 conda `web4_vi`：`conda run -n web4_vi python -m pytest …`
- **不改**四格 / 三本账 / Donchian / ATR N / `*_atr_up` 公式；向下脉冲**不**进格子
- 短句跟**当前 overlay** 的 up/down；两组 ATR 数字始终并列
- 贴边与 `Δ=0` 用严格不等式 →「无」
- 部署后必须 **rebuild market cache**
- 用户未要求时可暂缓 git commit，但步骤仍写出

---

## File Structure

```text
metrics/strategy1.py          DAILY_KEYS + signed diff + atr_down
tests/test_strategy1.py       down 镜像 / 互斥 / 几何字段 / slice
web/i18n/{zh-CN,zh-TW,en,ja,ko}.json
web/js/risk.js                三态短句 + 方向化数字模板
tests/test_i18n.py            新键 + risk.js 源码契约
docs/superpowers/specs/2026-09-11-web4-board-pulse-direction-copy-design.md
                              状态行补「实现计划见 …」
```

不改 parquet schema、不改宏观 tab、不改仓位机。

---

### Task 1: `daily` 增加有符号差分与向下脉冲

**Files:**
- Modify: `metrics/strategy1.py`
- Modify: `tests/test_strategy1.py`

**Interfaces:**
- Consumes: 现有 `p_diff` / `v_diff` / `close_atr` / `true_range` / `true_atr` 分支
- Produces: `DAILY_KEYS` 增加  
  `price_diff`, `vol_diff`, `price_atr_down`, `vol_atr_down`  
  （diff 为 `list[float | None]`；down 为 `list[bool | None]`；两套 blob 的 diff 数值相同，down 按 `atr_kind` 分叉）

- [x] **Step 1: Write failing tests**

在 `tests/test_strategy1.py` 扩展 `GEOM_KEYS` 与断言，并新增向下用例：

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
    "price_diff",
    "vol_diff",
)

DIR_KEYS = ("price_atr_up", "vol_atr_up", "price_atr_down", "vol_atr_down")


def test_compute_strategy1_exposes_daily_pcl():
    close = [100.0] * 16 + [110.0]
    vol = [20.0] * 16 + [28.0]
    full = compute_strategy1(_bars(close, vol), _s())
    daily = full["daily"]
    n = len(full["dates"])
    for key in ("price_state", "price_coil", "l_pct", "w_pct", *DIR_KEYS, *GEOM_KEYS):
        assert len(daily[key]) == n, key
    assert daily["price_atr_up"][-1] is True
    assert daily["vol_atr_up"][-1] is True
    assert daily["price_atr_down"][-1] is False
    assert daily["vol_atr_down"][-1] is False
    assert daily["price_diff"][-1] == pytest.approx(10.0)
    assert daily["vol_diff"][-1] == pytest.approx(8.0)
    assert daily["price_abs_diff"][-1] == pytest.approx(10.0)


def test_close_kind_down_pulse_mirror():
    # 平稳后大跌：|Δ| 大于 close_atr → down 真、up 假；格子不得因 down 变 stop
    close = [100.0] * 16 + [90.0]
    vol = [20.0] * 16 + [12.0]
    full = compute_strategy1(_bars(close, vol), _s(), atr_kind="close")
    assert full["daily"]["price_diff"][-1] == pytest.approx(-10.0)
    assert full["daily"]["vol_diff"][-1] == pytest.approx(-8.0)
    assert full["daily"]["price_atr_up"][-1] is False
    assert full["daily"]["vol_atr_up"][-1] is False
    assert full["daily"]["price_atr_down"][-1] is True
    assert full["daily"]["vol_atr_down"][-1] is True
    assert full["cells"][-1] != "stop"


def test_tr_kind_crash_sets_price_atr_down():
    close = [100.0] * 16 + [90.0]
    high = [100.0] * 16 + [140.0]
    low = [100.0] * 16 + [90.0]
    vol = [20.0] * 16 + [28.0]
    vol_high = [20.0] * 16 + [32.0]
    vol_low = [20.0] * 16 + [20.0]
    full = compute_strategy1(
        _bars(close, vol, high, low, vol_high, vol_low), _s(), atr_kind="tr"
    )
    assert full["daily"]["price_atr_up"][-1] is False
    assert full["daily"]["price_atr_down"][-1] is True
    assert full["cells"][-1] != "stop"


def test_close_and_tr_daily_geometry_match():
    # 既有用例：GEOM_KEYS（含 price_diff/vol_diff）两套相同；up 可不同
    ...
    for key in GEOM_KEYS:
        assert close_book["daily"][key] == tr_book["daily"][key], key
    # down 也可分叉；不要求相等
```

同步改 `test_slice_strategy1_daily_aligns_to_window`：对 `price_diff` / `vol_diff` / `price_atr_down` / `vol_atr_down` 断言切片等长对齐。

- [x] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi python -m pytest tests/test_strategy1.py::test_close_kind_down_pulse_mirror tests/test_strategy1.py::test_tr_kind_crash_sets_price_atr_down tests/test_strategy1.py::test_compute_strategy1_exposes_daily_pcl -v`

Expected: FAIL（缺 `price_atr_down` / `price_diff` 等键）

- [x] **Step 3: Minimal implementation in `metrics/strategy1.py`**

1. `DAILY_KEYS` 在 `vol_atr_up` 后插入 `"price_atr_down", "vol_atr_down"`，在几何区加入 `"price_diff", "vol_diff"`（或紧挨 abs_diff 前后，顺序稳定即可，但须进 `DAILY_KEYS`）。

2. 在现有 up 分支旁算 down：

```python
    if atr_kind == "tr":
        price_atr_up = ((p_tr_all > p_true_atr) & (p_diff > 0)).where(
            p_true_atr.notna() & p_tr_all.notna() & p_diff.notna()
        )
        vol_atr_up = ((v_tr_all > v_true_atr) & (v_diff > 0)).where(
            v_true_atr.notna() & v_tr_all.notna() & v_diff.notna()
        )
        price_atr_down = ((p_tr_all > p_true_atr) & (p_diff < 0)).where(
            p_true_atr.notna() & p_tr_all.notna() & p_diff.notna()
        )
        vol_atr_down = ((v_tr_all > v_true_atr) & (v_diff < 0)).where(
            v_true_atr.notna() & v_tr_all.notna() & v_diff.notna()
        )
    else:
        price_atr_up = (p_diff > p_close_atr).where(p_close_atr.notna() & p_diff.notna())
        vol_atr_up = (v_diff > v_close_atr).where(v_close_atr.notna() & v_diff.notna())
        price_atr_down = (p_diff < -p_close_atr).where(p_close_atr.notna() & p_diff.notna())
        vol_atr_down = (v_diff < -v_close_atr).where(v_close_atr.notna() & v_diff.notna())
```

3. `daily` 写入：

```python
            "price_atr_down": _nullable_bools(price_atr_down),
            "vol_atr_down": _nullable_bools(vol_atr_down),
            "price_diff": _nullable_floats(p_diff),
            "vol_diff": _nullable_floats(v_diff),
```

`_classify_cells` **不要**读 down。

- [x] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi python -m pytest tests/test_strategy1.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add metrics/strategy1.py tests/test_strategy1.py
git commit -m "$(cat <<'EOF'
feat(strategy1): expose signed diffs and downward ATR pulses in daily

EOF
)"
```

---

### Task 2: 五语言 i18n 脉冲三态与方向化模板

**Files:**
- Modify: `web/i18n/zh-CN.json`, `zh-TW.json`, `en.json`, `ja.json`, `ko.json`
- Modify: `tests/test_i18n.py`

**Interfaces:**
- Produces: `strategy1.pcl` 新键（五语言齐全）：  
  `pricePulseUp|Down|None`, `volPulseUp|Down|None`,  
  `pulseClose` / `pulseCloseVol` 改为有符号 `ΔC`/`ΔV`（仍含 `{left}{op}{right}`），  
  `pulseTr` / `pulseTrVol` 仍为 TR 段 `{left}{op}{right}`，  
  新增 `pulseDeltaPos` / `pulseDeltaNeg` / `pulseDeltaZero`（价）与  
  `pulseDeltaPosVol` / `pulseDeltaNegVol` / `pulseDeltaZeroVol`（vol），正文分别为 `ΔC>0` / `ΔC<0` / `ΔC=0` 与 `ΔV>0` / `ΔV<0` / `ΔV=0`  
- 删除或停止使用旧键 `pricePulse` / `noPricePulse` / `volPulse` / `noVolPulse`（本任务从 JSON 移除，避免残留）

- [x] **Step 1: Write failing i18n test**

替换 / 扩展 `test_detail_ui_polish_i18n_keys`：

```python
def test_pulse_direction_i18n_keys():
    packs = {
        lang: json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
        for lang in LANGS
    }
    need = (
        "pricePulseUp", "pricePulseDown", "pricePulseNone",
        "volPulseUp", "volPulseDown", "volPulseNone",
        "pulseClose", "pulseTr", "pulseCloseVol", "pulseTrVol",
        "pulseDeltaPos", "pulseDeltaNeg", "pulseDeltaZero",
        "pulseDeltaPosVol", "pulseDeltaNegVol", "pulseDeltaZeroVol",
    )
    for lang, pack in packs.items():
        pcl = pack["strategy1"]["pcl"]
        for k in need:
            assert k in pcl, (lang, k)
        assert "pricePulse" not in pcl, lang
        assert "noPricePulse" not in pcl, lang
        assert "volPulse" not in pcl, lang
        assert "noVolPulse" not in pcl, lang
        assert "|ΔC|" not in pcl["pulseClose"]
        assert "|ΔV|" not in pcl["pulseCloseVol"]
        assert "{left}" in pcl["pulseClose"] and "{op}" in pcl["pulseClose"]
        assert "ΔC" in pcl["pulseClose"] or "ΔC" in pcl["pulseDeltaPos"]
    zh = packs["zh-CN"]["strategy1"]["pcl"]
    assert zh["pricePulseUp"] == "价格脉冲：上"
    assert zh["pricePulseDown"] == "价格脉冲：下"
    assert zh["pricePulseNone"] == "价格脉冲：无"
    assert zh["volPulseUp"] == "波动率脉冲：上"
    assert zh["volPulseDown"] == "波动率脉冲：下"
    assert zh["volPulseNone"] == "波动率脉冲：无"
    assert zh["pulseClose"].startswith("ΔC=")
    assert zh["pulseCloseVol"].startswith("ΔV=")
    assert zh["pulseDeltaPos"] == "ΔC>0"
    assert zh["pulseDeltaNeg"] == "ΔC<0"
    assert zh["pulseDeltaZero"] == "ΔC=0"
    assert zh["pulseDeltaPosVol"] == "ΔV>0"
    assert zh["pulseDeltaNegVol"] == "ΔV<0"
    assert zh["pulseDeltaZeroVol"] == "ΔV=0"
```

（可删掉旧测试里对 `pricePulse` 的依赖；`test_detail_ui_polish_i18n_keys` 保留量/盒断言，脉冲部分改调本测或合并。）

- [x] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi python -m pytest tests/test_i18n.py::test_pulse_direction_i18n_keys -v`

Expected: FAIL

- [x] **Step 3: Update five JSON files**

`zh-CN.json` 的 `strategy1.pcl` 片段：

```json
"pricePulseUp": "价格脉冲：上",
"pricePulseDown": "价格脉冲：下",
"pricePulseNone": "价格脉冲：无",
"volPulseUp": "波动率脉冲：上",
"volPulseDown": "波动率脉冲：下",
"volPulseNone": "波动率脉冲：无",
"pulseClose": "ΔC={left}{op}收盘ATR {right}",
"pulseTr": "TR={left}{op}标准ATR {right}",
"pulseCloseVol": "ΔV={left}{op}收盘ATR {right}",
"pulseTrVol": "TR={left}{op}标准ATR {right}",
"pulseDeltaPos": "ΔC>0",
"pulseDeltaNeg": "ΔC<0",
"pulseDeltaZero": "ΔC=0",
"pulseDeltaPosVol": "ΔV>0",
"pulseDeltaNegVol": "ΔV<0",
"pulseDeltaZeroVol": "ΔV=0"
```

删除四条旧 `pricePulse` / `noPricePulse` / `volPulse` / `noVolPulse`。

其它语言等价翻译示例：

| 键 | en | zh-TW |
|----|----|-------|
| pricePulseUp | `Price pulse: up` | `價格脈衝：上` |
| pricePulseDown | `Price pulse: down` | `價格脈衝：下` |
| pricePulseNone | `Price pulse: none` | `價格脈衝：無` |
| volPulseUp | `Vol pulse: up` | `波動率脈衝：上` |
| volPulseDown | `Vol pulse: down` | `波動率脈衝：下` |
| volPulseNone | `Vol pulse: none` | `波動率脈衝：無` |
| pulseClose | `ΔC={left}{op}closeATR {right}` | 同 zh-CN 繁体 ATR 词 |
| pulseCloseVol | `ΔV={left}{op}closeATR {right}` | 同 |

`ja` / `ko`：`価格パルス：上` / `가격 펄스: 상` 等，保持「上/下/无」信息密度；`ΔC`/`ΔV`/`TR` 符号保留 ASCII。

向下收盘门槛展示时，`right` 仍传 **正的 ATR 值**；`op` 为 `<−` 或 `≥−`（见 Task 3），模板仍是 `{left}{op}收盘ATR {right}`，例如 `ΔC=-0.91<−收盘ATR 0.80`。

- [x] **Step 4: Run test to verify it passes**

Run: `conda run -n web4_vi python -m pytest tests/test_i18n.py::test_pulse_direction_i18n_keys tests/test_i18n.py::test_detail_ui_polish_i18n_keys -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add web/i18n/*.json tests/test_i18n.py
git commit -m "$(cat <<'EOF'
feat(i18n): pulse up/down/none copy and signed delta templates

EOF
)"
```

---

### Task 3: 前端三态短句与方向化数字行

**Files:**
- Modify: `web/js/risk.js`
- Modify: `tests/test_i18n.py`（源码契约）

**Interfaces:**
- Consumes: `daily.price_atr_up|down`, `vol_atr_up|down`, `price_diff`, `vol_diff`, 既有 ATR/TR 字段  
- Produces:  
  `pulseDirectionKey(up, down, upKey, downKey, noneKey) -> i18n key | null`  
  `closePulseOp(diff, atr) -> ">" | "<−" | "≤" | "≥−" | null`（按 spec §5.1）  
  `formatPulsePair` 改为：收盘行用 signed diff + `closePulseOp`；标准行 = TR 模板 + `" · "` + Δ 符号片段

- [x] **Step 1: Write failing source-contract tests**

在 `tests/test_i18n.py`：

```python
def test_risk_js_pulse_direction_helpers():
    risk = (ROOT / "web" / "js" / "risk.js").read_text(encoding="utf-8")
    assert "function pulseDirectionKey" in risk
    assert "function closePulseOp" in risk
    assert "pricePulseUp" in risk
    assert "volPulseDown" in risk
    assert "pulseDeltaNegVol" in risk
    assert "noPricePulse" not in risk
    assert "price_atr_down" in risk
    assert "vol_diff" in risk
```

- [x] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi python -m pytest tests/test_i18n.py::test_risk_js_pulse_direction_helpers -v`

Expected: FAIL

- [x] **Step 3: Implement helpers + rewire formatters in `risk.js`**

在 `pulseOp` 附近加入：

```javascript
export function pulseDirectionKey(up, down, upKey, downKey, noneKey) {
  if (up === true) return upKey;
  if (down === true) return downKey;
  if (up == null && down == null) return null;
  return noneKey;
}

/** Spec §5.1：上 > ；下 <− ；无且 Δ≥0 → ≤ ；无且 Δ<0 → ≥− */
export function closePulseOp(diff, atr) {
  if (diff == null || atr == null || Number.isNaN(Number(diff)) || Number.isNaN(Number(atr))) {
    return null;
  }
  const d = Number(diff);
  const a = Number(atr);
  if (d > a) return ">";
  if (d < -a) return "<−";
  if (d >= 0) return "≤";
  return "≥−";
}

export function deltaSignKey(diff, posKey, negKey, zeroKey) {
  if (diff == null || Number.isNaN(Number(diff))) return null;
  const d = Number(diff);
  if (d > 0) return posKey;
  if (d < 0) return negKey;
  return zeroKey;
}
```

改 `formatPLine` / `formatCLine`：

```javascript
export function formatPLine(state, coil, up, down) {
  // ... head / coil bits 不变 ...
  const key = pulseDirectionKey(
    up, down,
    "strategy1.pcl.pricePulseUp",
    "strategy1.pcl.pricePulseDown",
    "strategy1.pcl.pricePulseNone",
  );
  if (key == null) bits.push(t("strategy1.pcl.dash"));
  else bits.push(t(key));
  return t("strategy1.pcl.pLine", { body: bits.join(" · ") });
}

export function formatCLine(up, down) {
  const key = pulseDirectionKey(
    up, down,
    "strategy1.pcl.volPulseUp",
    "strategy1.pcl.volPulseDown",
    "strategy1.pcl.volPulseNone",
  );
  if (key == null) return t("strategy1.pcl.cMissing");
  return t("strategy1.pcl.cLine", { body: t(key) });
}
```

改 `formatPulsePair` 为显式双段（或拆成 `formatClosePulseLine` + `formatTrPulseLine`）：

```javascript
export function formatClosePulseLine(diff, atr, tplKey) {
  const op = closePulseOp(diff, atr);
  if (op == null) return t("strategy1.pcl.dash");
  // 向下比较时 right 仍为 +ATR；op 已含 "−"
  const right = op === "<−" || op === "≥−" ? Math.abs(Number(atr)) : atr;
  return t(tplKey, {
    left: fmtChartValue(diff),
    right: fmtChartValue(right),
    op,
  });
}

export function formatTrPulseLine(tr, atr, diff, trTplKey, posKey, negKey, zeroKey) {
  const op = pulseOp(tr, atr); // 既有：> 或 ≤
  const trPart = op == null
    ? t("strategy1.pcl.dash")
    : t(trTplKey, { left: fmtChartValue(tr), right: fmtChartValue(atr), op });
  const dKey = deltaSignKey(diff, posKey, negKey, zeroKey);
  if (dKey == null) return trPart;
  return `${trPart} · ${t(dKey)}`;
}
```

`strategyPclHtml` 调用改为：

```javascript
  let pLine = formatPLine(
    daily.price_state?.[i],
    daily.price_coil?.[i],
    daily.price_atr_up?.[i],
    daily.price_atr_down?.[i],
  );
  // ...
  const pTailClose = formatClosePulseLine(
    daily.price_diff?.[i], daily.price_close_atr?.[i], "strategy1.pcl.pulseClose",
  );
  const pTailTr = formatTrPulseLine(
    daily.price_tr?.[i], daily.price_true_atr?.[i], daily.price_diff?.[i],
    "strategy1.pcl.pulseTr",
    "strategy1.pcl.pulseDeltaPos",
    "strategy1.pcl.pulseDeltaNeg",
    "strategy1.pcl.pulseDeltaZero",
  );
  if (pTailClose || pTailTr) lines.push([pTailClose, pTailTr].filter(Boolean).join("<br/>"));

  let cLine = formatCLine(daily.vol_atr_up?.[i], daily.vol_atr_down?.[i]);
  // vol 同理：vol_diff / vol_* / pulseCloseVol / pulseTrVol / pulseDelta*Vol
```

若旧 `formatPulsePair` 无其它引用，删除或改为内部薄包装，避免 `test_i18n` 仍断言旧函数名时两套并存——**本任务以新函数名为准**，同步改 `assert "function formatPulsePair"` 为新函数名断言。

- [x] **Step 4: Run tests**

Run: `conda run -n web4_vi python -m pytest tests/test_i18n.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add web/js/risk.js tests/test_i18n.py
git commit -m "$(cat <<'EOF'
feat(ui): render pulse up/down/none and directional ATR tooltips

EOF
)"
```

---

### Task 4: Spec 回链、全量回归与 rebuild 提示

**Files:**
- Modify: `docs/superpowers/specs/2026-09-11-web4-board-pulse-direction-copy-design.md`（状态行）

- [x] **Step 1: Update spec header**

将状态行改为：

```markdown
**状态:** 已确认（grill-me 2026-09-11）；实现计划见 `docs/superpowers/plans/2026-09-11-web4-board-pulse-direction-copy.md`
```

- [x] **Step 2: Full related pytest**

Run:

```bash
conda run -n web4_vi python -m pytest tests/test_strategy1.py tests/test_i18n.py tests/test_series.py tests/test_api_routes.py -v
```

Expected: PASS

- [x] **Step 3: Manual checklist（实现者执行，写入 PR/笔记）**

1. Rebuild：`conda run -n web4_vi python -m metrics.build_cache`（或项目惯用 rebuild 入口）  
2. 详情页国企 `hk_hscei_vhscei`，悬停 `2024-01-23`：  
   - P：`价格脉冲：上` + `ΔC≈138.98>收盘ATR…` + `TR… · ΔC>0`  
   - C：`波动率脉冲：下` + `ΔV≈-0.91<−收盘ATR…` + `TR… · ΔV<0`  
   - 格子仍为持  
3. 切换 LS ↔ LS-A：短句可分叉，diff 数字不变  

- [ ] **Step 4: Commit docs**

```bash
git add docs/superpowers/specs/2026-09-11-web4-board-pulse-direction-copy-design.md docs/superpowers/plans/2026-09-11-web4-board-pulse-direction-copy.md
git commit -m "$(cat <<'EOF'
docs: link pulse-direction copy plan from spec

EOF
)"
```

---

## Spec coverage self-check

| Spec 要求 | Task |
|-----------|------|
| 向下严格镜像 close/tr | T1 |
| 格子不读 down | T1（不改 `_classify_cells`） |
| 短句 上/下/无 | T2+T3 |
| 收盘带符号方向门槛 | T3 `closePulseOp` |
| 标准 TR · Δ 符号 | T3 `formatTrPulseLine` |
| daily 新字段 + rebuild | T1+T4 |
| 五语言 | T2 |
| 验收 2024-01-23 | T4 手工 |
| 旧「有/无脉冲」移除 | T2+T3 |

## Placeholder scan

无 TBD；函数名与 i18n 键在任务间一致：`price_atr_down` / `pulseDirectionKey` / `closePulseOp` / `pricePulseUp` 等。
