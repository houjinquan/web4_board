# Web4 Board — 策略1 六叙事设计（2026-09-15）

**日期:** 2026-09-15  
**状态:** 已实现；实现计划：`docs/superpowers/plans/2026-09-15-web4-board-strategy1-narratives.md`  
**仓库路径:** `web4_project/web4_board`  
**取代:** `docs/superpowers/specs/2026-09-14-web4-board-strategy1-cells-current.md`（四格 / `cover|build` 字面时代）  
**真源落地后:** `metrics/strategy1.py` + `config/settings.json` → `strategy1`（冲突时以代码为准）

**Grill 结论摘要:** 分类真源是**叙事**（6 + none），不是旧「格子」。多空各四操作 `open|flat|stop|hold`（+ `none`）。日线 N2：`narrative` + `short_op` + `long_op`；`cell == short_op`（C1 硬切，弃用 `cover`/`build`）。仓位默认 R1；`ls` 上三叙事反手可配置（G3，默认关）。

改门槛、脉冲定义或 `vol_state` 消费后须 **rebuild market cache**。Donchian 20、2×ATR 粘性（累计满 2 次越线）、热身 252、W 近 3 年且收敛 70、close/tr 两套账、脉冲分级 1/1.5/2×ATR **不变**。

**后续补丁:** `short_slaughter` 入口见 `docs/superpowers/specs/2026-09-16-web4-board-short-slaughter-pulse-floor-design.md`（排除最高档 `(1,1)`）与 `docs/superpowers/specs/2026-09-18-web4-board-short-slaughter-price-state-gate-design.md`（`price_state∈{up,down}`）。`bottom` / `top` 趋势天数见 `docs/superpowers/specs/2026-09-16-web4-board-bottom-top-trend-days-design.md`。

---

## 1. 模型

| 概念 | 枚举 / 说明 |
|------|-------------|
| 叙事 `narrative` | `bottom` \| `top` \| `short_slaughter` \| `up_stable` \| `coil_build` \| `dull_knife` \| `none` |
| 空头操作 `short_op` | `open` \| `flat` \| `stop` \| `hold` \| `none`（相对空头账） |
| 多头操作 `long_op` | 同上（相对多头账） |
| 兼容别名 `cell` | **恒等于** `short_op`（硬切新字面） |

| narrative | 中文 | short_op | long_op |
|-----------|------|----------|---------|
| `bottom` | 经典大底 | `flat` | `open` |
| `top` | 经典大顶 | `open` | `flat` |
| `short_slaughter` | 空头屠宰场 | `stop` | `hold` |
| `up_stable` | 市场稳定向上 | `stop` | `hold` |
| `coil_build` | 暗度陈仓 | `open` | `flat` |
| `dull_knife` | 钝刀割肉 | `hold` | `stop` |
| `none` | 无名 | `none` | `none` |

**操作语义（对本账）：** `open` 开仓；`flat` 平仓；`stop` 止损平仓；`hold` 继续持有（不平不换）；`none` 无信号。

**互斥全序：**  
`bottom → top → short_slaughter → up_stable → coil_build → dull_knife → none`

---

## 2. 叙事谓词

一级脉冲字段仍为 `price_atr_up` / `price_atr_down` / `vol_atr_up`（及 l2/l3 分级字段）。脉冲 / ATR / `vol_state` 缺失 → 对应布尔为假（`vol_state` 缺失时依赖它的叙事失败）。

| narrative | 条件 |
|-----------|------|
| `bottom` | `price_state==down` ∧ `price_state_days≥min_trend_days` ∧ 价下一级 ∧ vol 上一级 ∧ `(L1≥90 ∨ L3≥80)`（天数见 2026-09-16 补丁） |
| `top` | `price_state==up` ∧ `price_state_days≥min_trend_days` ∧ `price_atr_up[t]∧price_atr_up[t−1]` ∧ `(price_atr_up_l2[t]∨price_atr_up_l2[t−1])`；**不看 vol**；缺 t−1 → 否（天数见 2026-09-16 补丁） |
| `short_slaughter` | ~~价上一级 ∧ vol 上一级~~ → **见 2026-09-16 / 2026-09-18 补丁**：`price_state∈{up,down}` ∧ `price_up_max≥1` ∧ `vol_up_max≥1` ∧ **非** `(1,1)` ∧ **非** suppress；`l_stop_suppress` **仅**挡本叙事 |
| `up_stable` | `price_state==up` ∧ `(L1≤l1_stable_max ∨ L3≤l3_stable_max)` ∧ `vol_state∈{range,down}`；suppress **不**挡；`vol_state` 缺 → 否 |
| `coil_build` | coil ∧ vol 上一级 ∧ `(L1≤80 ∨ L3≤70)`；coil = `range` ∧（W 缺 ∨ `W≤70`） |
| `dull_knife` | `price_state==down` ∧ `(L1≤70 ∨ L3≤60)` ∧ `vol_state∈{range,up}`；`vol_state` 缺 → 否 |
| `none` | 以上皆否 |

### 2.1 L 复合谓词

| 名称 | 谓词 | 用于 |
|------|------|------|
| `l_bottom`（原 l_cover） | `L1≥90 ∨ L3≥80` | `bottom` |
| `l_coil_build`（原 l_build） | `L1≤80 ∨ L3≤70` | `coil_build` |
| `l_dull_knife`（原 l_hold） | `L1≤70 ∨ L3≤60` | `dull_knife` |
| `l_up_stable` | `L1≤l1_stable_max ∨ L3≤l3_stable_max` | `up_stable`（默认 70/60） |
| `l_stop_suppress` | `L1≤10 ∨ L3≤20` | **仅**禁止 `short_slaughter` |

L 缺数规则同前：至少一侧有效才参与 OR；一侧缺失该侧为假；双侧都缺 → 依赖 L 的叙事失败；`l_stop_suppress` 双侧都缺为假 → **不抑制**屠宰场。

### 2.2 脉冲谁进叙事

| narrative | 脉冲 |
|-----------|------|
| `bottom` | 价格**向下**一级 + 波动率**向上**一级 |
| `top` | 价格**向上**一级连续两交易日，且至少一日达**二级**；不要 vol |
| `short_slaughter` | ~~价格向上一级 + 波动率向上一级~~ → **见 2026-09-16 / 2026-09-18**：`price_state∈{up,down}` 且两边最高档均 ≥1 且非 `(1,1)` |
| `up_stable` | 不看脉冲（看 `price_state` + `vol_state` + L） |
| `coil_build` | 只要波动率向上一级 |
| `dull_knife` | 不看脉冲（看 `price_state` + `vol_state` + L） |

格子时代「只消费一级」对 bottom / slaughter / coil 仍成立；`top` **例外**显式要求至少一日二级。

### 2.3 价格 / 波动率 status

- `price_state` / `vol_state` ∈ `{range, up, down}`：同一套 sticky Donchian（进场破沿；同段累计满 2 次越过 `2×ATR` 粘性带回 `range`）。  
- **本轮起** `vol_state` **被** `up_stable` / `dull_knife` **消费**。  
- `price_coil`：不变。

### 2.4 脉冲分级 / L·W 原料

与 2026-09-14 相同（`PULSE_ATR_MULT`、L1/L3/W 窗口与最少样本）。见旧 cells-current §1.3–1.5；本文件不重复公式表。

---

## 3. 仓位转移

### 3.1 单边账 `short` / `long`

- `open`：空仓 → 开本侧仓  
- `flat` / `stop`：持本侧仓 → 平仓（标签不同，效果同为平）  
- `hold` / `none`：不动  

不再使用 `cover`/`build` 字面。

### 3.2 多空账 `ls`（默认 R1）

按**当日叙事映射表一次解释**（不分别跑短/长再合成）：

| 叙事 | 持空 | 持多 | 空仓 |
|------|------|------|------|
| `bottom` | 平空→开多 | 保持多 | 开多 |
| `top` / `coil_build` | 保持空 | 平多→开空 | 开空 |
| `short_slaughter` / `up_stable` | **只平空** | **持有不动** | 不动 |
| `dull_knife` | **持有不动** | **只平多** | 不动 |
| `none` | 不动 | 不动 | 不动 |

相对 09-14 代码：默认下屠宰场/钝刀在 `ls` **不再反手**。

### 3.3 `ls` 反手开关（G3，仅 `book=ls`，默认 `false`）

```json
"ls_reverse_short_slaughter": false,
"ls_reverse_up_stable": false,
"ls_reverse_dull_knife": false
```

| 键为 true 且当日叙事为 | 增量行为 |
|------------------------|----------|
| `short_slaughter` | 持空 → **反手多**（不只平空） |
| `up_stable` | 同上（**不**与屠宰场绑定） |
| `dull_knife` | 持多 → **反手空**（不只平多） |

持仓与叙事不匹配时仍按 R1。单边 `short`/`long` **永不**因这些键反手。

---

## 4. Daily / 成交契约

每日（每账本 daily）至少：

- `narrative`：上表枚举  
- `short_op` / `long_op`：由叙事表派生  
- `cell`：`== short_op`（兼容旧前端字段名，值已硬切）

每笔 trade 至少带 **`narrative`**；建议同带 `short_op` / `long_op`。

---

## 5. Settings 键

```json
"percentile_years": 3,
"percentile_years_l1": 1,
"min_percentile_samples": 252,
"min_percentile_samples_l1": 200,
"width_pct_max": 70,
"l1_climax": 90,
"l3_climax": 80,
"l1_build_max": 80,
"l3_build_max": 70,
"l1_hold_max": 70,
"l3_hold_max": 60,
"l1_stop_suppress_max": 10,
"l3_stop_suppress_max": 20,
"l1_stable_max": 70,
"l3_stable_max": 60,
"ls_reverse_short_slaughter": false,
"ls_reverse_up_stable": false,
"ls_reverse_dull_knife": false
```

已退役作 op 字面：`cover` / `build`。脉冲倍数仍为模块常量。

---

## 6. UI / i18n

- 展示以**叙事**为主文案（六叙事 + 无名）。  
- 操作展示用 `open/flat/stop/hold` 的多空语义，**禁止**再把多头动作标成空头旧格子名。  
- 五语 i18n 需补叙事键与 op 键；旧 `strategy1.cell.cover|build` 可删或改指向新 op（硬切）。

---

## 7. 实现计划

见 `docs/superpowers/plans/2026-09-15-web4-board-strategy1-narratives.md`。
