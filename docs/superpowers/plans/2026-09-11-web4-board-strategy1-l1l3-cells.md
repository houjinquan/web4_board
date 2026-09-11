# Web4 Board 策略1 L1/L3 四格门槛 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 用 L1/L3 双分位重写四格门槛（cover 加价下+vol上、stop 低 L 抑制、build/hold 放宽、W 可缺），payload/UI/README 对齐，并 rebuild cache。

**Architecture:** `Strategy1Settings` 换新阈值键；`compute_strategy1` 算 `l1_pct`/`l3_pct`（`l_pct`=`l3` 别名），`_classify_cells` 消费 `price_atr_down` 与 OR 谓词；coil 在 W 缺失且 `range` 时仍为真；前端 PCL 双行 L；README 写叙事三列与脉冲定义。close/tr 两账共用 L/W，仅脉冲分叉。

**Tech Stack:** Python 3.11（conda `web4_vi`）、pytest、pandas；前端 `web/js` ES modules；五语 i18n JSON。

## Global Constraints

- 规格真源：`docs/superpowers/specs/2026-09-11-web4-board-strategy1-l1l3-cells-design.md`
- **仅**使用 conda `web4_vi`：`conda run -n web4_vi python -m pytest …`
- **不改**三本账转移表、热身 252、Donchian N、ATR N、向上/向下脉冲**公式**；互斥顺序仍 `cover→stop→build→hold→none`
- 覆盖：align-ui「W 缺不能建」；pulse-direction「向下不进格」——**仅 cover** 消费 `price_atr_down`
- `width_pct_max` 保持 **70**；W 仍近 3 年；不拆 w1/w3
- `l_pct` 暂保留且恒等于 `l3_pct`
- 部署后必须 **rebuild market cache**
- 用户未要求时可暂缓 git commit，但步骤仍写出

---

## File Structure

```text
config/settings.json              strategy1 新阈值键；删除 l_climax/l_hold_max
config/__init__.py                Strategy1Settings 字段
metrics/strategy1.py              L1/L3、coil、_classify_cells、DAILY_KEYS
tests/test_config.py              新键断言
tests/test_strategy1.py           四格 / payload / 旧用例改写
web/js/risk.js                    formatL1L3 / PCL
web/i18n/{zh-CN,zh-TW,en,ja,ko}.json
tests/test_i18n.py                新键 + risk 契约
README.md                         策略1 总结：三列表 + 脉冲
docs/superpowers/specs/2026-09-11-web4-board-strategy1-l1l3-cells-design.md
                                  状态行 → 实现计划见 …
```

不改 parquet schema、不改仓位机、不新增 `cell_long`/`cell_short`。

---

### Task 1: Settings — L1/L3 阈值键

**Files:**
- Modify: `config/settings.json`
- Modify: `config/__init__.py`
- Modify: `tests/test_config.py`

**Interfaces:**
- Consumes: 现有 `load_settings()` / `Strategy1Settings`
- Produces: `Strategy1Settings` 字段  
  `percentile_years: int`（=3，W 与 L3）  
  `percentile_years_l1: int`（=1）  
  `min_percentile_samples: int`  
  `warmup_bars`, `donchian_n`, `atr_n`, `width_pct_max`  
  `l1_climax`, `l3_climax`, `l1_build_max`, `l3_build_max`,  
  `l1_hold_max`, `l3_hold_max`, `l1_stop_suppress_max`, `l3_stop_suppress_max`  
  **删除** `l_climax` / `l_hold_max`

- [ ] **Step 1: Write the failing test**

替换 `tests/test_config.py` 中 `test_strategy1_settings`：

```python
def test_strategy1_settings():
    s = load_settings()
    st = s.strategy1
    assert st.donchian_n == 20
    assert st.atr_n == 20
    assert st.percentile_years == 3
    assert st.percentile_years_l1 == 1
    assert st.min_percentile_samples == 252
    assert st.warmup_bars == 252
    assert st.width_pct_max == 70
    assert st.l1_climax == 90
    assert st.l3_climax == 80
    assert st.l1_build_max == 80
    assert st.l3_build_max == 70
    assert st.l1_hold_max == 90
    assert st.l3_hold_max == 80
    assert st.l1_stop_suppress_max == 10
    assert st.l3_stop_suppress_max == 20
    assert not hasattr(st, "l_climax")
    assert not hasattr(st, "l_hold_max")
    assert s.percentile_years == 10
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi python -m pytest tests/test_config.py::test_strategy1_settings -v`  
Expected: FAIL（缺 `percentile_years_l1` 或仍有 `l_climax`）

- [ ] **Step 3: Update settings.json + Strategy1Settings**

`config/settings.json` 的 `strategy1` 块改为：

```json
"strategy1": {
  "donchian_n": 20,
  "atr_n": 20,
  "percentile_years": 3,
  "percentile_years_l1": 1,
  "min_percentile_samples": 252,
  "warmup_bars": 252,
  "width_pct_max": 70,
  "l1_climax": 90,
  "l3_climax": 80,
  "l1_build_max": 80,
  "l3_build_max": 70,
  "l1_hold_max": 90,
  "l3_hold_max": 80,
  "l1_stop_suppress_max": 10,
  "l3_stop_suppress_max": 20
}
```

`config/__init__.py`：

```python
@dataclass(frozen=True)
class Strategy1Settings:
    donchian_n: int
    atr_n: int
    percentile_years: int
    percentile_years_l1: int
    min_percentile_samples: int
    warmup_bars: int
    width_pct_max: float
    l1_climax: float
    l3_climax: float
    l1_build_max: float
    l3_build_max: float
    l1_hold_max: float
    l3_hold_max: float
    l1_stop_suppress_max: float
    l3_stop_suppress_max: float
```

`load_settings` 内构造同步换新字段（删 `l_climax`/`l_hold_max`）。

- [ ] **Step 4: Run test to verify it passes**

Run: `conda run -n web4_vi python -m pytest tests/test_config.py::test_strategy1_settings -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add config/settings.json config/__init__.py tests/test_config.py
git commit -m "$(cat <<'EOF'
feat(config): strategy1 L1/L3 threshold settings

EOF
)"
```

---

### Task 2: `_classify_cells` + L1/L3 daily + coil

**Files:**
- Modify: `metrics/strategy1.py`
- Modify: `tests/test_strategy1.py`

**Interfaces:**
- Consumes: Task 1 的 `Strategy1Settings`；已有 `price_atr_down` / `vol_atr_up` 系列
- Produces:  
  - `DAILY_KEYS` 含 `l1_pct`, `l3_pct`（`l_pct` 仍在且 = l3）  
  - `_classify_cells(..., l1_pct, l3_pct, price_atr_up, vol_atr_up, price_atr_down, st)`  
  - `price_coil`：`ps=="range" and (W缺失 or W≤width_pct_max)`；`ps is None` → `None`

- [ ] **Step 1: Write failing unit tests for classify helpers**

在 `tests/test_strategy1.py` 更新 `_s()`：`replace` 时不要再依赖 `l_climax`/`l_hold_max`；可显式传入新阈值（`load_settings` 已有默认即可）。

新增（直接测 `_classify_cells`，需从 `metrics.strategy1` import）：

```python
from metrics.strategy1 import _classify_cells


def _series(vals):
    return pd.Series(vals, dtype=float)


def test_classify_cover_needs_down_pulses_and_l_or():
    st = _s().strategy1
    # down + pad + vau + L1>=90 (L3 low) → cover
    cells = _classify_cells(
        ["down"],
        _series([50.0]),
        _series([95.0]),  # L1
        _series([50.0]),  # L3
        _series([False]),  # pau
        _series([True]),   # vau
        _series([True]),   # pad
        st,
    )
    assert cells == ["cover"]


def test_classify_cover_missing_price_down_is_not_cover():
    st = _s().strategy1
    cells = _classify_cells(
        ["down"],
        _series([50.0]),
        _series([95.0]),
        _series([85.0]),
        _series([False]),
        _series([True]),
        _series([False]),
        st,
    )
    assert cells[0] != "cover"


def test_classify_stop_suppressed_when_l_low():
    st = _s().strategy1
    cells = _classify_cells(
        ["up"],
        _series([50.0]),
        _series([5.0]),
        _series([15.0]),
        _series([True]),
        _series([True]),
        _series([False]),
        st,
    )
    assert cells == ["none"]  # or hold/build depending; dual-up + suppress → not stop


def test_classify_stop_when_both_l_missing():
    st = _s().strategy1
    cells = _classify_cells(
        ["up"],
        _series([50.0]),
        _series([float("nan")]),
        _series([float("nan")]),
        _series([True]),
        _series([True]),
        _series([False]),
        st,
    )
    assert cells == ["stop"]


def test_classify_build_allows_missing_w():
    st = _s().strategy1
    cells = _classify_cells(
        ["range"],
        _series([float("nan")]),
        _series([40.0]),
        _series([40.0]),
        _series([False]),
        _series([True]),
        _series([False]),
        st,
    )
    assert cells == ["build"]


def test_classify_hold_loose_or():
    st = _s().strategy1
    cells = _classify_cells(
        ["down"],
        _series([50.0]),
        _series([85.0]),
        _series([85.0]),
        _series([False]),
        _series([False]),
        _series([False]),
        st,
    )
    assert cells == ["hold"]


def test_classify_dual_high_no_pulse_is_none():
    st = _s().strategy1
    cells = _classify_cells(
        ["down"],
        _series([50.0]),
        _series([95.0]),
        _series([85.0]),
        _series([False]),
        _series([False]),
        _series([False]),
        st,
    )
    assert cells == ["none"]
```

（`test_classify_stop_suppressed_when_l_low`：若 `range`/`down` 且 `l_hold` 成立可能变 hold——用 `price_state="up"` 确保 suppress 后只能 `none`。）

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi python -m pytest tests/test_strategy1.py -k classify_ -v`  
Expected: FAIL（签名/导入/旧逻辑）

- [ ] **Step 3: Implement helpers + `_classify_cells` + `compute_strategy1` wiring**

在 `metrics/strategy1.py`：

1. `DAILY_KEYS` 在 `"l_pct"` 旁加入 `"l1_pct"`, `"l3_pct"`（顺序建议：`l1_pct`, `l3_pct`, `l_pct`）。

2. 辅助函数：

```python
def _l_side_ok(val) -> bool:
    return not pd.isna(val)


def _or_l(l1, l3, pred1: bool, pred3: bool) -> bool:
    """Q2=C: 至少一侧有效；有效侧上 OR；双侧缺 → False。"""
    ok1, ok3 = _l_side_ok(l1), _l_side_ok(l3)
    if not ok1 and not ok3:
        return False
    return (ok1 and pred1) or (ok3 and pred3)
```

3. 重写 `_classify_cells`：

```python
def _classify_cells(
    price_state: list[str | None],
    width_pct: pd.Series,
    l1_pct: pd.Series,
    l3_pct: pd.Series,
    price_atr_up: pd.Series,
    vol_atr_up: pd.Series,
    price_atr_down: pd.Series,
    st,
) -> list[str]:
    cells: list[str] = []
    for i, ps in enumerate(price_state):
        if ps is None:
            cells.append("none")
            continue
        l1 = l1_pct.iloc[i]
        l3 = l3_pct.iloc[i]
        w = width_pct.iloc[i]
        pau = bool(price_atr_up.iloc[i]) if not pd.isna(price_atr_up.iloc[i]) else False
        vau = bool(vol_atr_up.iloc[i]) if not pd.isna(vol_atr_up.iloc[i]) else False
        pad = bool(price_atr_down.iloc[i]) if not pd.isna(price_atr_down.iloc[i]) else False
        w_ok = not pd.isna(w)
        l_cover = _or_l(
            l1, l3,
            _l_side_ok(l1) and float(l1) >= st.l1_climax,
            _l_side_ok(l3) and float(l3) >= st.l3_climax,
        )
        l_build = _or_l(
            l1, l3,
            _l_side_ok(l1) and float(l1) <= st.l1_build_max,
            _l_side_ok(l3) and float(l3) <= st.l3_build_max,
        )
        l_hold = _or_l(
            l1, l3,
            _l_side_ok(l1) and float(l1) <= st.l1_hold_max,
            _l_side_ok(l3) and float(l3) <= st.l3_hold_max,
        )
        l_stop_suppress = _or_l(
            l1, l3,
            _l_side_ok(l1) and float(l1) <= st.l1_stop_suppress_max,
            _l_side_ok(l3) and float(l3) <= st.l3_stop_suppress_max,
        )
        coil = ps == "range" and (not w_ok or float(w) <= st.width_pct_max)
        cover = ps == "down" and pad and vau and l_cover
        stop = pau and vau and not l_stop_suppress
        build = coil and vau and l_build
        hold = ps in {"range", "down"} and l_hold
        if cover:
            cells.append("cover")
        elif stop:
            cells.append("stop")
        elif build:
            cells.append("build")
        elif hold:
            cells.append("hold")
        else:
            cells.append("none")
    return cells
```

注意：`_or_l` 内 `pred1`/`pred3` 已含 `_l_side_ok`；调用时不要对 NaN 做 `float(l1)`——上面写法在 `_l_side_ok` 为假时仍会 short-circuit……**Python 的 `and` 会短路**：`_l_side_ok(l1) and float(l1) >= …` 安全。但传入 `_or_l` 的是**已经求值的 bool**，因此必须写成：

```python
pred1 = (not pd.isna(l1)) and float(l1) >= st.l1_climax
```

在 `not pd.isna(l1)` 为假时 **不要** 调用 `float(l1)`——用：

```python
def _cmp(val, op) -> bool:
    if pd.isna(val):
        return False
    return op(float(val))

l_cover = _or_l(l1, l3, _cmp(l1, lambda x: x >= st.l1_climax), _cmp(l3, lambda x: x >= st.l3_climax))
```

4. `compute_strategy1`：

```python
l3_pct = _trailing_percentile(vol_s, st.percentile_years, st.min_percentile_samples)
l1_pct = _trailing_percentile(vol_s, st.percentile_years_l1, st.min_percentile_samples)
...
cells = _classify_cells(
    price_state, width_pct, l1_pct, l3_pct,
    price_atr_up, vol_atr_up, price_atr_down, st,
)
...
price_coil: list[bool | None] = []
for i, ps in enumerate(price_state):
    w = width_pct.iloc[i]
    if ps is None:
        price_coil.append(None)
    else:
        w_ok = not pd.isna(w)
        price_coil.append(ps == "range" and (not w_ok or float(w) <= st.width_pct_max))
...
"l1_pct": _nullable_floats(l1_pct),
"l3_pct": _nullable_floats(l3_pct),
"l_pct": _nullable_floats(l3_pct),
```

- [ ] **Step 4: Run classify unit tests**

Run: `conda run -n web4_vi python -m pytest tests/test_strategy1.py -k classify_ -v`  
Expected: PASS

- [ ] **Step 5: Fix broken end-to-end cell tests**

旧 `test_cover_beats_hold` / `test_long_book_cover_is_open` 等末日报价持平 → 无 `price_atr_down`，会挂。改写为「末日大跌 + vol 大涨 + L 高潮」，例如：

```python
def test_cover_beats_hold():
    # 粘成 down 后，末日再向下脉冲 + vol 向上脉冲
    close = [100.0] * 12 + [90.0, 90.0, 70.0]
    vol = [10.0] * 14 + [40.0]
    full = compute_strategy1(_bars(close, vol), _s())
    assert full["daily"]["price_state"][-1] == "down"
    assert full["daily"]["price_atr_down"][-1] is True
    assert full["daily"]["vol_atr_up"][-1] is True
    assert full["cells"][-1] == "cover"
```

同步改所有依赖旧 cover/build/stop 语义的用例（`test_short_book_open_cover`、`test_long_book_*`、`test_high_l_*`、`test_compute_strategy1_exposes_daily_pcl` 等）：  
- PCL 暴露断言加入 `l1_pct`/`l3_pct`，且 `l_pct == l3_pct`  
- `test_stop_on_dual_close_atr`：确保 L 不在抑制区（默认中位 vol 序列通常 OK；若变 none 则抬高历史 vol 分位）  
- `test_high_l_coil_vol_pulse_is_not_build`：双高 L 使 `l_build` 假 → 仍非 build；可能变 none（与现一致）

新增 payload 测试：

```python
def test_l_pct_aliases_l3():
    full = compute_strategy1(_bars([100.0] * 20, [20.0] * 20), _s())
    assert full["daily"]["l_pct"] == full["daily"]["l3_pct"]
    assert "l1_pct" in full["daily"]
```

- [ ] **Step 6: Run full strategy1 suite**

Run: `conda run -n web4_vi python -m pytest tests/test_strategy1.py -v`  
Expected: PASS

- [ ] **Step 7: Commit**

```bash
git add metrics/strategy1.py tests/test_strategy1.py
git commit -m "$(cat <<'EOF'
feat(strategy1): L1/L3 cell gates and cover down-pulse

EOF
)"
```

---

### Task 3: PCL / i18n — 双 L 行与阈值文案

**Files:**
- Modify: `web/js/risk.js`
- Modify: `web/i18n/zh-CN.json`, `zh-TW.json`, `en.json`, `ja.json`, `ko.json`
- Modify: `tests/test_i18n.py`

**Interfaces:**
- Consumes: `daily.l1_pct`, `daily.l3_pct`
- Produces: `formatL1Line` / `formatL3Line`（或 `formatLPairLines`）；`strategyPclHtml` 推两行；旧单 `formatLLine(daily.l_pct)` 不再作为唯一 L 展示

- [ ] **Step 1: Write failing i18n / risk contract tests**

更新 `tests/test_i18n.py`：

```python
def test_strategy1_l1_l3_pcl_keys():
    packs = {lang: json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
             for lang in ("zh-CN", "zh-TW", "en", "ja", "ko")}
    for lang, pack in packs.items():
        pcl = pack["strategy1"]["pcl"]
        for key in ("l1Line", "l3Line", "l1Missing", "l3Missing"):
            assert key in pcl, (lang, key)
    assert packs["zh-CN"]["strategy1"]["pcl"]["l1Line"] == "L1: {n}"
    assert packs["zh-CN"]["strategy1"]["pcl"]["l3Line"] == "L3: {n}"


def test_risk_js_uses_l1_l3():
    risk = (ROOT / "web/js/risk.js").read_text(encoding="utf-8")
    assert "formatL1Line" in risk
    assert "formatL3Line" in risk
    assert "daily.l1_pct" in risk
    assert "daily.l3_pct" in risk
```

删除或改写断言 `lHold == "L: {n}（<80 可持/可建）"` 与 `formatLLine(daily.l_pct` 的旧契约（若 `formatLLine` 删除则断言不存在）。

可选：在 `strategy1` 根增加说明键（非 PCL 必选）：

```json
"legend": {
  "tableHint": "叙事｜空｜多",
  "cover": "经典大底｜平｜开",
  "stop": "空头屠宰场｜损｜持",
  "build": "暗度陈仓｜建｜平",
  "hold": "钝刀割肉｜持｜损"
}
```

若加 legend，五语言齐全并在 `test_i18n` 断言键存在；UI 可不强制渲染（README 为主）。

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi python -m pytest tests/test_i18n.py::test_strategy1_l1_l3_pcl_keys tests/test_i18n.py::test_risk_js_uses_l1_l3 -v`  
Expected: FAIL

- [ ] **Step 3: i18n + risk.js**

五语 `pcl` 增加：

| key | zh-CN |
|-----|-------|
| `l1Line` | `L1: {n}` |
| `l3Line` | `L3: {n}` |
| `l1Missing` | `L1: —` |
| `l3Missing` | `L3: —` |

可废弃不再引用的 `lHold`/`lMid`/`lCover`/`lMissing`（若仍被引用则改为新文案或删除引用）。

`risk.js`：

```javascript
export function formatL1Line(l) {
  if (l == null || Number.isNaN(Number(l))) return t("strategy1.pcl.l1Missing");
  return t("strategy1.pcl.l1Line", { n: Number(l).toFixed(0) });
}
export function formatL3Line(l) {
  if (l == null || Number.isNaN(Number(l))) return t("strategy1.pcl.l3Missing");
  return t("strategy1.pcl.l3Line", { n: Number(l).toFixed(0) });
}
```

`strategyPclHtml` 中：

```javascript
lines.push(formatL1Line(daily.l1_pct?.[i]));
lines.push(formatL3Line(daily.l3_pct?.[i]));
```

替换原 `formatLLine(daily.l_pct…)`。

- [ ] **Step 4: Run i18n tests**

Run: `conda run -n web4_vi python -m pytest tests/test_i18n.py -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add web/js/risk.js web/i18n/*.json tests/test_i18n.py
git commit -m "$(cat <<'EOF'
feat(ui): show L1/L3 lines in strategy1 PCL

EOF
)"
```

---

### Task 4: README 策略总结 + spec 状态

**Files:**
- Modify: `README.md`
- Modify: `docs/superpowers/specs/2026-09-11-web4-board-strategy1-l1l3-cells-design.md`

**Interfaces:**
- Produces: README 一节「策略1」含叙事三列、四格条件摘要、脉冲上/下定义（close/tr）、cover 消费价下+vol上；spec 状态改为「实现计划见 `docs/superpowers/plans/2026-09-11-web4-board-strategy1-l1l3-cells.md`」

- [ ] **Step 1: Insert README section**

在「市场对」或「目录说明」附近新增（中文即可）：

```markdown
## 策略1（价格×波动率四格）

同一条格子序列驱动只空 / 只多 / 多空（动作不同）：

| 叙事 | 格子（空） | 格子（多） |
|------|------------|------------|
| 经典大底 | 平 `cover` | 开 |
| 空头屠宰场 | 损 `stop` | 持 |
| 暗度陈仓 | 建 `build` | 平 |
| 钝刀割肉 | 持 `hold` | 损 |

**门槛（摘要）：**  
- cover：`down` + 价格向下脉冲 + 波动率向上脉冲 + `(L1≥90 ∨ L3≥80)`  
- stop：价格向上 + 波动率向上，且非 `(L1≤10 ∨ L3≤20)`  
- build：横盘 coil（W 缺也可）+ 波动率向上 + `(L1≤80 ∨ L3≤70)`  
- hold：`range|down` + `(L1≤90 ∨ L3≤80)`

**脉冲：** 收盘账：上 `Δ>ATR`，下 `Δ<−ATR`。标准账：上 `TR>ATR ∧ Δ>0`，下 `TR>ATR ∧ Δ<0`。  
L1/L3 为 vol 近 1y/3y 分位；W 近 3y，收敛阈值 70。改门槛后需 `rebuild` market cache。
```

- [ ] **Step 2: Update spec header status**

将设计稿状态行改为：

`**状态:** 已确认（grill-me 2026-09-11）；实现计划见 \`docs/superpowers/plans/2026-09-11-web4-board-strategy1-l1l3-cells.md\``

- [ ] **Step 3: Commit**

```bash
git add README.md docs/superpowers/specs/2026-09-11-web4-board-strategy1-l1l3-cells-design.md
git commit -m "$(cat <<'EOF'
docs: strategy1 L1/L3 narrative table and plan link

EOF
)"
```

---

### Task 5: 回归 + rebuild 指引

**Files:**
- （无新代码；执行验证）

- [ ] **Step 1: Full related pytest**

Run:

```bash
conda run -n web4_vi python -m pytest tests/test_config.py tests/test_strategy1.py tests/test_i18n.py tests/test_api_routes.py -v
```

Expected: PASS（API 若断言 `l_pct` 仍在则应继续通过；若需 `l1_pct` 出现在 short 切片，补一条断言到 `test_api_routes` 仅当现有测试已碰 `strategy1_daily`）。

- [ ] **Step 2: Rebuild note（执行或留给部署）**

本机/VPS 在发版后：

```bash
conda run -n web4_vi python -m jobs.rebuild_market_cache
```

（以仓库实际入口为准：若是 `python -m metrics.build_cache` 或 admin refresh，用 README/现有脚本；**必须全市场重写**含 `strategy1` / `strategy1_tr` 的 series cache。）

- [ ] **Step 3: Commit any test fixes from Step 1**（若有）

---

## Spec coverage self-check

| Spec 要求 | Task |
|-----------|------|
| L1/L3 分位 + `l_pct` 别名 | 2 |
| cover 价下+vol上+L OR | 2 |
| stop 抑制 / 无 L 仍 stop | 2 |
| build W 可缺 + L OR | 2 |
| hold 宽松 OR / 双高无脉冲 none | 2 |
| settings 新键 | 1 |
| PCL L1/L3 | 3 |
| 叙事三列文案 | 3（可选 legend）+ 4 README |
| 脉冲写进总结 | 4 |
| close/tr 共用 L、脉冲分叉 | 2（既有 atr_kind） |
| rebuild | 5 |
| 不改仓位机 | 全局约束 |

## Placeholder scan

无 TBD；阈值与函数名在任务间一致：`l1_pct`/`l3_pct`/`_or_l`/`price_atr_down`/`percentile_years_l1`。

## Type consistency

- `_classify_cells` 参数顺序全任务统一：`l1, l3, pau, vau, pad`  
- Settings 无 `l_climax`/`l_hold_max`；测试 `_s()` 不得再 replace 它们  
- UI 读 `l1_pct`/`l3_pct`，不依赖单一 `l_pct` 展示  
