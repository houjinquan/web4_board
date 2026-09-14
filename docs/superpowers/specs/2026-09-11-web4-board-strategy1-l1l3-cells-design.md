# Web4 Board — 策略1 L1/L3 双分位与四格门槛优化

**日期:** 2026-09-11（hold / 脉冲分级 / vol_state 以 2026-09-14 现行为准）  
**状态:** 历史设计；**现行说明**见 `docs/superpowers/specs/2026-09-14-web4-board-strategy1-cells-current.md`（旧对照笔记已跳转至该文）  
**仓库路径:** `web4_project/web4_board`  
**前置:**  
- `docs/superpowers/specs/2026-09-07-web4-board-strategy1-design.md`  
- `docs/superpowers/specs/2026-09-09-web4-board-strategy1-standard-atr-design.md`  
- `docs/superpowers/specs/2026-09-10-web4-board-strategy1-align-ui-design.md`（L/W 三年、建看 L、`width` 后续改为 70）  
- `docs/superpowers/specs/2026-09-10-web4-board-strategy1-midline-sticky-design.md`（`width_pct_max=70`）  
- `docs/superpowers/specs/2026-09-11-web4-board-pulse-direction-copy-design.md`（上/下/无脉冲与 `*_atr_down`）  
**覆盖:**  
- align-ui §3 四格条件与「W 缺失不能建」  
- pulse-direction §1.1/§3.2「向下脉冲不进入格子」——**仅 cover 改为消费** `price_atr_down`；`stop`/`build`/`hold` 仍不因向下脉冲成立  
- 单一年窗 `l_pct` 作为唯一 L 判定输入  
冲突处以本 delta 为准。  
**运行环境:** conda `web4_vi`

不改写前置 spec 正文。Donchian、粘性状态机、热身 252、三本账转移表、六 overlay、互斥顺序、无未来函数均沿用。部署后必须 **rebuild market cache**。

## 1. 目标与非目标

### 1.1 目标

1. **空平（cover）更「真」：** 在 `price_state=down` 上叠加**价格向下脉冲**与**波动率向上脉冲**；L 改为 `L1≥90 ∨ L3≥80`（比单侧 `L3≥90` 易过，但脉冲抬高质量）。  
2. **空损（stop）少误触：** 低波动分位时抑制 stop：`(L1≤10 ∨ L3≤20)` 成立则不进 stop。  
3. **建放宽、持收紧（双窗）：** build 用 L1∨L3；W 缺失时仍可 coil。hold（2026-09-13）仅 `down` 且与 build 同档 L OR。  
4. **多空同步：** 仍共一条格子序列；只多/只空/多空动作表不变。  
5. **叙事对齐：** 文档与策略说明用「叙事 | 格子（空）| 格子（多）」；payload cell 码不变。  
6. **脉冲写进策略总结：** 向上/向下定义与 `7278a06` / pulse-direction 一致，并写明 cover 消费价下+vol上。

成功标准：close/tr 两账格子符合 §3；`daily` 含 `l1_pct`/`l3_pct`；旧 `l_pct` 等于 `l3_pct`；rebuild 后六 overlay 可验。

### 1.2 非目标

- 改三本账状态机、热身、Donchian N、ATR N、脉冲公式本身。  
- 拆 `w1`/`w3`；W 仍近 3 年。  
- 新增 `cell_long` / `cell_short` 字段。  
- 回测、绩效、网页调参。  
- 融资图 / 宏观 / 首页。

## 2. 已锁定决策（grilling）

| 主题 | 选择 |
|------|------|
| cover 脉冲口径 | **Q1=A**：跟当前 overlay 的 `price_atr_down` / `vol_atr_up`（close↔close，tr↔tr） |
| L OR 缺数 | **Q2=C**：≥1 侧有效即可参与 OR；双侧都缺 → 凡靠 L 的条件失败 |
| W 缺失建仓 | **Q3=A**：W 缺时 `range` 即可 coil；W 有效时仍 `W≤70`（确认 settings 已是 70） |
| stop 抑制 | **Q4=A**：`(L1≤10 ∨ L3≤20)` → 禁止 stop，改走 build/hold/none |
| hold 门槛 | **Q5=A（09-11）**：曾 `range\|down` 且 `L1≤90 ∨ L3≤80`（故意松）。**已被 2026-09-13 覆盖**：仅 `down` 且 `L1≤80 ∨ L3≤70`（见对照笔记） |
| 叙事三列 | **Q6=A**：只改文案/文档；cell 码不变；UI 仍按 overlay 显示一侧动作 |
| payload / W 窗 | **Q7=A**：`l1_pct`+`l3_pct`，`l_pct` 暂= l3 别名；`w_pct` 仍 3y |
| 双高无脉冲 | **Q8=A**：不 cover、不 hold → `none`；在场继续拿 |
| 无 L 时 stop | **Q9=A**：双侧 L 都缺不挡 stop |

## 3. 特征

### 3.1 L1 / L3

对 `vol_close`：

- `l1_pct`：近 **1 日历年**分位，窗口 \([t-1y,t]\)，含当日。  
- `l3_pct`：近 **3 日历年**分位（= 现 `strategy1.percentile_years`）。  
- `min_percentile_samples` 仍 252：L3 / W 窗内有效样本不足 → 该侧缺失。  
- `min_percentile_samples_l1` **200**：L1 一年窗门槛（港/A/日一年交易日到不了 252）。  
- 历史短于窗长：有多少用多少，仍受各侧样本门槛约束。

`daily.l_pct`：**暂保留**，逐日等于 `l3_pct`（兼容旧前端/测试）；新逻辑与 UI 以 `l1_pct`/`l3_pct` 为准。

### 3.2 W

不变：近 3 年盒宽分位 `w_pct`；`width_pct_max=70`。

### 3.3 脉冲（策略消费）

定义沿用 pulse-direction / `7278a06`：

| 谓词 | close 账 | tr 账 |
|------|----------|-------|
| `*_atr_up` | \(\Delta >\) 收盘 ATR | \(\mathrm{TR}>\mathrm{ATR}\land\Delta>0\) |
| `*_atr_down` | \(\Delta < -\) 收盘 ATR | \(\mathrm{TR}>\mathrm{ATR}\land\Delta<0\) |

- **cover** 新增消费：`price_atr_down` ∧ `vol_atr_up`。  
- **stop / build** 仍只看向上脉冲（stop 双侧 up；build 仅 vol up）。  
- 波动率向下脉冲仍不单独开格。  
- ATR/Δ 缺失 → 对应布尔缺失，需要该脉冲的格不成立（与现「缺失当假」一致）。

### 3.4 L 复合谓词

记 `l_ok = (L1 有效) ∨ (L3 有效)`。

一侧缺失时，该侧比较为假；OR 只看有效侧。

| 名称 | 谓词 | 用于 |
|------|------|------|
| `l_cover` | `l_ok ∧ (L1≥90 ∨ L3≥80)` | cover |
| `l_build` | `l_ok ∧ (L1≤80 ∨ L3≤70)` | build |
| `l_hold` | `l_ok ∧ (L1≤80 ∨ L3≤70)` | hold（2026-09-13：与 build 同阈值，键仍独立） |
| `l_stop_suppress` | `l_ok ∧ (L1≤10 ∨ L3≤20)` | 禁止 stop |

双侧都缺：`l_ok` 假 → 上表前三个失败；`l_stop_suppress` 假 → **不抑制** stop。

### 3.5 coil（建仓用 P）

```text
price_coil :=
  price_state == range
  ∧ ( W 缺失  ∨  W ≤ width_pct_max(70) )
```

W 缺失不再禁止 build（只要 range + 其余条件）。

## 4. 四格判定

互斥顺序不变：`cover` → `stop` → `build` → `hold` → `none`。

| 格子 | 叙事 | 条件 |
|------|------|------|
| `cover` | 经典大底 | `down` ∧ `price_atr_down` ∧ `vol_atr_up` ∧ `l_cover` |
| `stop` | 空头屠宰场 | `price_atr_up` ∧ `vol_atr_up` ∧ **¬** `l_stop_suppress` |
| `build` | 暗度陈仓 | `price_coil` ∧ `vol_atr_up` ∧ `l_build` |
| `hold` | 钝刀割肉 | **仅** `down`，且 `l_hold`（2026-09-13：不再含 `range`） |
| `none` | none | 其余（含：双高 L 但无价下+vol上；以及 `range`+低 L → 不平不持，在场继续拿） |

价格状态缺失 → `none`。  
`l_ok` 假 → 不能 cover / build / hold；stop 仍可（若双 up）。

多头空头**同一**格子序列；仓位机沿用 align-ui §4（只多/只空/多空）。

## 5. 叙事 | 空 | 多

| 叙事 | 格子（空） | 格子（多） |
|------|------------|------------|
| 经典大底 | 平 `cover` | 开 |
| 空头屠宰场 | 损 `stop` | 持 |
| 暗度陈仓 | 建 `build` | 平 |
| 钝刀割肉 | 持 `hold` | 损 |

- Payload / 状态机仍用 `cover|stop|build|hold|none`。  
- README、策略说明、必要时 i18n 帮助文案展示上表。  
- 详情状态行仍按**当前 overlay** 显示该侧动作（不强制三列并排）。

## 6. Settings

`config/settings.json` → `strategy1` 建议键（名可微调，语义固定）：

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
"l1_hold_max": 80,
"l3_hold_max": 70,
"l1_stop_suppress_max": 10,
"l3_stop_suppress_max": 20
```

退役单独依赖：`l_climax` / `l_hold_max`（若暂留须映射到新语义或删除并改 `Strategy1Settings`）。  
根级全局 `percentile_years: 10`（背离）不动。

## 7. Cache / API / UI

- `DAILY_KEYS` 增加 `l1_pct`、`l3_pct`；保留 `l_pct`(=l3)、`w_pct`、既有脉冲与几何字段。  
- `compute_strategy1` close/tr 两套 blob 的 L1/L3/`w_pct` **相同**；`*_atr_*` 按 `atr_kind` 分叉。  
- PCL：L 行展示 L1 与 L3（或两行）；文案阈值与 §4 一致（更新旧「`<80` 可持/可建」）。  
- 切片、`overlays=` 行为不变。  
- 部署：**全市场 rebuild**。

## 8. 策略总结须写明的脉冲定义

（供 README / 说明；与实现一致）

- **价格向上脉冲 / 波动率向上脉冲：** 见 §3.3 `*_atr_up`。  
- **价格向下脉冲 / 波动率向下脉冲：** 见 §3.3 `*_atr_down`。  
- **谁进格子：** cover 要价**下** + vol**上**；stop 要价**上** + vol**上**；build 要 vol**上**；hold 不看脉冲。

## 9. 测试与验收

### 9.1 自动化

- L1/L3：构造短/长历史；断言窗长、252 缺失、`l_pct == l3_pct`。  
- cover：`down`+价下+vol上+`L1≥90`（L3 低）→ cover；缺价下或缺 vol上 → 非 cover。  
- stop：双 up 且 L 低分位抑制 → 非 stop；双侧 L 缺 + 双 up → stop。  
- build：W 缺失 + `range` + vol上 + `l_build` → build；W=80（>70）→ 非 coil。  
- hold：仅 `down` 且 `(L1≤80 ∨ L3≤70)`；`range`+低 L → 非 hold → `none`；双高且非 cover → 非 hold → `none`。  
- close/tr：同一日 L 相同、脉冲谓词可分叉；格子随账变化仅因脉冲。  
- 三本账：同一格子序列下动作表与改前一致（测转移，不测阈值）。  
- i18n：L1/L3 与三列叙事相关键（若新增）五语言齐全。

### 9.2 手工

1. rebuild 后任选市场切六 overlay，状态行/PCL 见 L1、L3。  
2. 找一日本应「高潮下跌但无双脉冲」→ `none` 或非 cover。  
3. 低 vol 分位双 up 日 → 不进屠宰场。  
4. W 早期缺失段若 `range`+vol上+L 可建 → 可出现暗度陈仓。

## 10. 实现触点（指引，非计划）

- `config/settings.json` + `config/__init__.py`（`Strategy1Settings`）  
- `metrics/strategy1.py`（双分位、coil、`_classify_cells`）  
- `web/js/risk.js` + `web/i18n/*.json`（PCL / 说明）  
- `README.md`（策略总结：四格表 + 脉冲定义 + 叙事三列）  
- `tests/test_strategy1.py` / `test_i18n.py` / `test_config.py`  
- 部署 rebuild

## 11. 自检清单

- [x] 无 TBD 占位；grilling Q1–Q9 已写入 §2  
- [x] 明确覆盖 align-ui 四格与 pulse-direction「向下不进格」（cover 例外）  
- [x] `width_pct_max=70` 与代码一致  
- [x] 缺数、抑制、双高无脉冲 → `none` 写清  
- [x] cell 码不变；多空同步；须 rebuild  
