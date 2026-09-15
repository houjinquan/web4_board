# Web4 Board 策略1 六叙事 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将策略1从四格/`cover|build` 硬切为六叙事 + 双边 `open|flat|stop|hold`，含 `top`/`up_stable`、钝刀消费 `vol_state`、以及仅 `ls` 的三反手开关（默认关）。

**Architecture:** `_classify_narratives` 按互斥全序产出 `narrative`；由常量表派生 `short_op`/`long_op`（`cell==short_op`）。`_transition` 改为吃 `(narrative, short_op, long_op, book, reverse_flags)`，默认 R1；三 settings 键仅在 `ls` 打开对应叙事反手。daily/markers 写入 `narrative`；前端与 i18n 以叙事为主文案。

**Tech Stack:** Python 3.11（conda `web4_vi`）、pytest、pandas；前端 `web/js` ES modules；五语 i18n JSON。

## Global Constraints

- 规格真源：`docs/superpowers/specs/2026-09-15-web4-board-strategy1-narratives-design.md`
- **仅**使用 conda `web4_vi`：`conda run -n web4_vi python -m pytest …`
- **不改** Donchian N、ATR N、粘性公式、热身 252、脉冲分级倍数、close/tr 双账结构
- 互斥：`bottom → top → short_slaughter → up_stable → coil_build → dull_knife → none`
- C1 硬切：无 `cover`/`build` op 字面；无旧 cell 兼容映射
- `l_stop_suppress` **仅**挡 `short_slaughter`；`up_stable` 不绑屠宰场
- `ls_reverse_*` 默认 `false`，**仅** `book=ls`
- 部署后必须 **rebuild market cache**
- 用户未要求时可暂缓 git commit，但步骤仍写出

---

## File Structure

```text
config/settings.json                 +l1/l3_stable_max + 三 ls_reverse_*
config/__init__.py                   Strategy1Settings 新字段
metrics/strategy1.py                 叙事分类、op 表、转移、daily/markers
tests/test_config.py                 新键断言
tests/test_strategy1.py              分类/转移/payload 全量改写
web/js/risk.js                       叙事展示、marker 文案、cell→op
web/i18n/{zh-CN,zh-TW,en,ja,ko}.json narrative + op 键
tests/test_i18n.py                   新键契约（若有）
README.md                            策略1 节对齐六叙事
docs/strategy_change_log/*           已写（本 plan 不重复改除非实现漂移）
```

---

### Task 1: Settings — stable L + ls reverse 开关

**Files:**
- Modify: `config/settings.json`
- Modify: `config/__init__.py`
- Modify: `tests/test_config.py`

**Interfaces:**
- Produces: `Strategy1Settings` 新增  
  `l1_stable_max: float`（70）、`l3_stable_max: float`（60）、  
  `ls_reverse_short_slaughter: bool`、`ls_reverse_up_stable: bool`、`ls_reverse_dull_knife: bool`（皆默认 false）

- [ ] **Step 1: 扩展 `test_strategy1_settings` 断言新键**

```python
assert st.l1_stable_max == 70
assert st.l3_stable_max == 60
assert st.ls_reverse_short_slaughter is False
assert st.ls_reverse_up_stable is False
assert st.ls_reverse_dull_knife is False
```

- [ ] **Step 2: Run — expect FAIL**

Run: `conda run -n web4_vi python -m pytest tests/test_config.py::test_strategy1_settings -v`

- [ ] **Step 3: 写入 settings.json + Strategy1Settings + load 映射**

`strategy1` 块追加上述五键；`config/__init__.py` dataclass 与 `load_settings` 读取 bool/float。

- [ ] **Step 4: Run — expect PASS**

- [ ] **Step 5: Commit**（若用户要求）

```bash
git add config/settings.json config/__init__.py tests/test_config.py
git commit -m "feat(strategy1): add stable L thresholds and ls reverse flags"
```

---

### Task 2: 叙事分类 + op 派生（单元可测）

**Files:**
- Modify: `metrics/strategy1.py`
- Modify: `tests/test_strategy1.py`

**Interfaces:**
- Produces:
  - `NARRATIVES = ("bottom","top","short_slaughter","up_stable","coil_build","dull_knife","none")`
  - `OPS = ("open","flat","stop","hold","none")`
  - `NARRATIVE_OPS: dict[str, tuple[str,str]]` 映射 short_op/long_op（见 spec §1 表）
  - `_classify_narratives(..., vol_state, price_atr_up_l2, st) -> list[str]`
  - 删除或停用旧 `_classify_cells`（勿留双路径）
  - 辅助：`_ops_for(narrative) -> (short_op, long_op)`

- [ ] **Step 1: 写失败测试（核心谓词）**

在 `tests/test_strategy1.py` 用直接调用 `_classify_narratives`（构造最短 list/Series）覆盖：

```python
def test_classify_bottom():
    # down + pad + vau + l_bottom → bottom
    ...
    assert narr == ["bottom"]

def test_classify_top_needs_two_day_l1_and_one_l2():
    # price_state up; atr_up[t-1], atr_up[t]; l2 on t or t-1 → top
    ...

def test_classify_top_fails_without_prior_day():
    # 仅一日序列 → none（或缺 t-1 当日否）
    ...

def test_classify_up_stable():
    # up + L≤70/60 + vol_state range/down → up_stable
    ...

def test_classify_up_stable_fails_missing_vol_state():
    ...

def test_classify_dull_knife_needs_vol_range_or_up():
    # down + l_hold + vol_state down → none；vol_state up → dull_knife
    ...

def test_classify_slaughter_suppress_does_not_block_up_stable():
    # 若同日可构造：suppress 真时 slaughter 否；低 L + up + vol range 仍可 up_stable
    ...

def test_mutex_bottom_beats_top():
    ...

def test_ops_table():
    assert _ops_for("bottom") == ("flat", "open")
    assert _ops_for("top") == ("open", "flat")
    assert _ops_for("short_slaughter") == ("stop", "hold")
    assert _ops_for("up_stable") == ("stop", "hold")
    assert _ops_for("coil_build") == ("open", "flat")
    assert _ops_for("dull_knife") == ("hold", "stop")
    assert _ops_for("none") == ("none", "none")
```

（具体 Series 构造可复用现有 `_s()` / 手写单元素 list；`top` 至少 2 根。）

- [ ] **Step 2: Run 相关测试 — expect FAIL**

Run: `conda run -n web4_vi python -m pytest tests/test_strategy1.py -k "classify_ or ops_table" -v`

- [ ] **Step 3: 实现分类与常量表**

`_classify_narratives` 伪逻辑（逐日）：

```python
bottom = ps=="down" and pad and vau and l_bottom
top = (
    ps=="up"
    and i>=1
    and pau and pau_prev
    and (pau_l2 or pau_l2_prev)
)
slaughter = pau and vau and not l_stop_suppress
up_stable = (
    ps=="up"
    and l_up_stable
    and vs in ("range", "down")  # vs None → False
)
coil_build = coil and vau and l_coil
dull_knife = ps=="down" and l_dull and vs in ("range", "up")

if bottom: n="bottom"
elif top: n="top"
elif slaughter: n="short_slaughter"
elif up_stable: n="up_stable"
elif coil_build: n="coil_build"
elif dull_knife: n="dull_knife"
else: n="none"
```

签名须接收：`price_state, vol_state, width_pct, l1, l3, price_atr_up, price_atr_up_l2, vol_atr_up, price_atr_down, st`。

- [ ] **Step 4: Run — expect PASS**

- [ ] **Step 5: Commit**（若要求）

---

### Task 3: `_transition` + `_run_book`（R1 + G3）

**Files:**
- Modify: `metrics/strategy1.py`
- Modify: `tests/test_strategy1.py`

**Interfaces:**
- `_transition(old, narrative, book, *, reverse_slaughter, reverse_up_stable, reverse_dull) -> (new_pos, marker|None)`
- marker 至少含：`side`, `kind`, `narrative`, `short_op`, `long_op`；可保留 `cell`=`short_op`
- `_run_book(narratives, dates, valid, warmup, book, st)` 读 settings 三开关

**R1 规则（默认）：**

| book | 条件 | 结果 |
|------|------|------|
| short | flat + short_op==open | → short, open sell |
| short | short + short_op in {flat,stop} | → flat, close buy |
| long | flat + long_op==open | → long, open buy |
| long | long + long_op in {flat,stop} | → flat, close sell |
| ls | 按叙事一次解释（见 spec §3.2） | reverse/open/close 相应 |

G3：仅 ls；`reverse_*=True` 且叙事匹配时，持空+slaughter/up_stable → 反手多；持多+dull_knife → 反手空。

- [ ] **Step 1: 写转移测试**

```python
def test_short_open_on_coil_build():
    # narrative coil_build → short opens
    ...

def test_long_open_on_bottom():
    ...

def test_ls_slaughter_default_flat_only_no_reverse():
    # 持空 + short_slaughter + flags false → flat，非 long
    ...

def test_ls_slaughter_reverse_when_flag():
    # ls_reverse_short_slaughter true → reverse to long
    ...

def test_ls_up_stable_reverse_independent():
    # reverse_up_stable true, reverse_slaughter false
    ...

def test_ls_dull_knife_default_flat_long_only():
    ...

def test_marker_carries_narrative():
    assert "narrative" in markers[0]
```

同步改写所有旧测试中的 `cover`/`build`/`cells[-1]=="stop"` 等断言为 narrative/op 新语义；旧「ls hold 反手」用例改为默认**不**反手，并另测 flag=true。

- [ ] **Step 2: Run — expect FAIL**

- [ ] **Step 3: 实现 `_transition` / `_run_book`**

建议内部先 `_ops_for(narrative)`，再分支 book。ls 用 narrative 显式 if/elif，避免再靠旧 cell 字符串。

- [ ] **Step 4: Run `tests/test_strategy1.py` 转移相关 — PASS**

- [ ] **Step 5: Commit**（若要求）

---

### Task 4: `compute_strategy1` payload 接线

**Files:**
- Modify: `metrics/strategy1.py`

**Interfaces:**
- `DAILY_KEYS` 增加 `narrative`, `short_op`, `long_op`（保留 `cell`）
- `out["narratives"]` 列表；`out["cells"]` = short_op 列表（兼容旧键名）
- `daily["narrative"]`, `daily["short_op"]`, `daily["long_op"]`, `daily["cell"]`(=short_op)
- 调用分类时传入 `vol_state` 与 `price_atr_up_l2`

- [ ] **Step 1: 测试 payload 字段**

```python
def test_daily_has_narrative_and_ops():
    full = compute_strategy1(...)
    assert "narrative" in full["daily"]
    assert "short_op" in full["daily"]
    assert "long_op" in full["daily"]
    assert full["daily"]["cell"] == full["daily"]["short_op"]
    i = -1
    n = full["daily"]["narrative"][i]
    so, lo = _ops_for(n)
    assert full["daily"]["short_op"][i] == so
    assert full["daily"]["long_op"][i] == lo
```

- [ ] **Step 2–4: FAIL → 接线 → PASS**

- [ ] **Step 5: 全量** `conda run -n web4_vi python -m pytest tests/test_strategy1.py tests/test_config.py -v`

---

### Task 5: 前端 + i18n

**Files:**
- Modify: `web/js/risk.js`
- Modify: `web/i18n/zh-CN.json`, `zh-TW.json`, `en.json`, `ja.json`, `ko.json`
- Modify: `tests/test_i18n.py`（若断言旧 cell 键）

**Interfaces:**
- i18n：
  - `strategy1.narrative.{bottom,top,short_slaughter,up_stable,coil_build,dull_knife,none}`
  - `strategy1.op.{open,flat,stop,hold,none}`（开/平/损/持）
  - 删除或停止使用 `strategy1.cell.cover|build` 作为叙事名；PCL「当日」改显示 narrative
- `cellAction` → 认 `open|flat|stop|hold`
- `markerActionLines`：按 `m.narrative` 或 `m.kind`+ops 生成文案；reverse 用叙事表语义（大底/大顶/陈仓/可选反手屠宰场与钝刀）

- [ ] **Step 1: 改 zh-CN 叙事/op 键，其余四语同步语义**

- [ ] **Step 2: 改 `risk.js` 所有 `strategy1.cell.${cell}` 为 narrative；marker 分支去 cover/build**

- [ ] **Step 3: Run** `conda run -n web4_vi python -m pytest tests/test_i18n.py -v`（及现有前端契约测）

- [ ] **Step 4: Commit**（若要求）

---

### Task 6: README + 规格状态行

**Files:**
- Modify: `README.md`「策略1」节
- Modify: `docs/superpowers/specs/2026-09-15-web4-board-strategy1-narratives-design.md` 状态行 → 实现中/已实现

- [ ] **Step 1: README 改为六叙事表 + 新 op + 链到 09-15 spec；注明 rebuild**

- [ ] **Step 2: 规格文首状态更新为「已实现」或「实现见 plan」**

- [ ] **Step 3: 全量回归**

```bash
conda run -n web4_vi python -m pytest tests/test_strategy1.py tests/test_config.py tests/test_i18n.py -v
```

Expected: PASS

- [ ] **Step 4: 提醒执行 rebuild market cache（本 plan 不自动跑长耗时 rebuild，除非用户要求）**

---

## Self-Review

1. **Spec coverage:** 六叙事谓词、op 表、互斥、N2 daily、C1 硬切、S1 suppress、stable settings、dull/up_stable 吃 vol_state、R1、G3 三键、trade.narrative、UI 叙事文案 — 均有对应 Task。  
2. **Placeholders:** 无 TBD；测试名与关键分支已写清。  
3. **Types:** `narrative: str`，ops 五字面，marker 带 `narrative`；`cells` 兼容键改为 short_op 列表。

---

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-09-15-web4-board-strategy1-narratives.md`. Two execution options:

**1. Subagent-Driven (recommended)** — 每任务新 subagent，任务间复查  
**2. Inline Execution** — 本会话按 executing-plans 连续推进  

Which approach?
