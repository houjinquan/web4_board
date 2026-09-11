# Web4 Board — 策略1 脉冲方向语义文案（上/下/无）

**日期:** 2026-09-11  
**状态:** 已确认（grill-me 2026-09-11）；实现计划见 `docs/superpowers/plans/2026-09-11-web4-board-pulse-direction-copy.md`  
**仓库路径:** `web4_project/web4_board`  
**前置:**  
- `docs/superpowers/specs/2026-09-07-web4-board-strategy1-design.md`（收盘 ATR 向上脉冲）  
- `docs/superpowers/specs/2026-09-09-web4-board-strategy1-standard-atr-design.md`（标准 ATR 向上脉冲）  
- `docs/superpowers/specs/2026-09-10-web4-board-detail-ui-polish-design.md`（P/C 双 ATR 数字 tooltip）  
**覆盖:** 前置 detail-ui-polish §3.1–§3.2 中「有/无脉冲」二态文案与「数字只比 `|Δ|` 幅度」的展示约定；**不**改脉冲进入格子的谓词。冲突处以本 delta 为准。  
**运行环境:** conda `web4_vi`

不改写前置 spec 正文。Donchian、粘性、四格、三本账、热身、六 overlay、向上脉冲公式均沿用。本 delta **只**澄清展示语义：策略消费的脉冲本就是**向上脉冲**；补齐向下脉冲的展示定义与 tooltip。部署后必须 **rebuild market cache**（`daily` 扩字段）。

## 1. 目标与非目标

### 1.1 目标

1. **语义：** UI 明确区分价格/波动率的**向上脉冲**、**向下脉冲**、**无脉冲**；与当前策略实际使用的「只认上涨侧」一致，消除「幅度够却显示无脉冲」的误解。  
2. **向下脉冲：** 严格镜像向上（见 §3）；**不**进入 `cover` / `stop` / `hold` / `build` 判定。  
3. **短句：** P/C 改为「`价格脉冲：上|下|无`」「`波动率脉冲：上|下|无`」（五语言对称）。  
4. **Tooltip 数字：** 收盘组带符号 `Δ` 并按方向门槛写比较符；标准组保留 `TR` vs ATR，并显式附带 `Δ>0` / `Δ<0`（或未满足写法）。  
5. **Payload：** `strategy1` / `strategy1_tr` 的 `daily` 增加有符号差分与 `*_atr_down`；`*_atr_up` 与格子逻辑不变。

成功标准：切六个 overlay 时短句与当前账的上/下谓词一致；国企指数 `2024-01-23` 价格为上、波动率为下且格子仍为持；缺数日不抛错。

### 1.2 非目标

- 改四格互斥、三本账、热身、Donchian N、ATR N、L/W。  
- 让向下脉冲参与 `stop` / `build` 或任何仓位转移。  
- 把 `price_atr_up` 改成三态枚举（破坏旧契约）。  
- 融资图 / 宏观 / 首页。  
- 回测、绩效、网页调参。

## 2. 已锁定决策（grilling）

| 主题 | 选择 |
|------|------|
| 向下定义 | **严格镜像**（Q=A）：收盘账 `Δ < −ATR`；标准账 `TR > ATR` 且 `Δ < 0` |
| 策略逻辑 | **不动**（Q=A）；向下只进文案与 tooltip |
| 短句句式 | **统一**（Q=C）：`价格脉冲：上/下/无`；`波动率脉冲：上/下/无` |
| 收盘数字行 | **带符号 + 方向门槛**（Q=C）：上 `Δ>ATR`，下 `Δ<−ATR`，否则 `≤` |
| 标准数字行 | **TR 幅度 + Δ 方向**（Q=B）：上 `TR>ATR · Δ>0`，下 `TR>ATR · Δ<0`，未满足对应改写 |
| 数据来源 | **后端扩 `daily`**（Q=A）+ rebuild；前端只渲染 |
| 贴边 / `Δ=0` | **严格不等式**（Q=A）→「无」 |

## 3. 脉冲谓词（展示层）

对标的收盘序列与 vol 收盘序列各自计算。设 \(\Delta_t = C_t - C_{t-1}\)。ATR / TR 定义与前置相同（窗口止于 \(t-1\)，无未来函数）。

### 3.1 向上（沿用，策略仍只读这些）

| 账 `atr_kind` | `price_atr_up` / `vol_atr_up` |
|---------------|------------------------------|
| `close` | \(\Delta >\) 该序列收盘 ATR |
| `tr` | \(\mathrm{TR} >\) 该序列标准 ATR **且** \(\Delta > 0\) |

### 3.2 向下（新增，仅展示）

| 账 `atr_kind` | `price_atr_down` / `vol_atr_down` |
|---------------|-----------------------------------|
| `close` | \(\Delta < -\)（该序列收盘 ATR） |
| `tr` | \(\mathrm{TR} >\) 该序列标准 ATR **且** \(\Delta < 0\) |

比较均为严格不等式。ATR / TR / \(\Delta\) 任一缺失 → 该侧 up/down 均为缺失（前端短句 `—`）。

### 3.3 互斥与「无」

同一侧、同一账下：

- 上、下不得同时为真（由 \(\Delta\) 符号保证）。  
- 两者皆假（含 \(\Delta=0\)、幅度不足、TR 不足）→ 短句 **无**。  
- 策略格子仍只看 `*_atr_up`（缺失当假，与前置相同）。

## 4. 短句与 i18n

### 4.1 形态（zh-CN）

P 行尾由二态改为三态，例如：

```text
P: 下跌 · 非横盘 · 价格脉冲：上
C: 波动率脉冲：下
```

| 键（建议） | zh-CN |
|------------|-------|
| `pricePulseUp` | `价格脉冲：上` |
| `pricePulseDown` | `价格脉冲：下` |
| `pricePulseNone` | `价格脉冲：无` |
| `volPulseUp` | `波动率脉冲：上` |
| `volPulseDown` | `波动率脉冲：下` |
| `volPulseNone` | `波动率脉冲：无` |

可废弃或不再引用旧键 `pricePulse` / `noPricePulse` / `volPulse` / `noVolPulse`（实现时五语言一并替换，避免残留「有/无脉冲」歧义）。

`en` / `zh-TW` / `ja` / `ko` 用同等信息密度的「上/下/无」或 `up` / `down` / `none` 句式，不新增语言。

### 4.2 选择规则

对当前 overlay 对应账的 daily：

1. `*_atr_up === true` → 上  
2. 否则 `*_atr_down === true` → 下  
3. 否则若 up/down 均非 null → 无  
4. 若 up 与 down 皆 null → `—`（与现 `pulse == null` 一致）

## 5. Tooltip 数字行

两组仍始终并列；短句只跟**当前 overlay** 的完整上/下谓词。数值格式仍 `fmtChartValue`（默认两位小数）。

### 5.1 收盘组（覆盖前置 `|Δ|` 写法）

左操作数为**有符号** `price_diff` / `vol_diff`，模板示意：

| 情况 | 示例（价） |
|------|------------|
| 向上成立 | `ΔC={left}>收盘ATR {right}` |
| 向下成立 | `ΔC={left}<−收盘ATR {right}` |
| 否则（无） | 若 \(\Delta \ge 0\)：`ΔC={left}≤收盘ATR {right}`；若 \(\Delta < 0\)：`ΔC={left}≥−收盘ATR {right}` |

缺任一操作数 → 该组 `—`。

vol 侧把 `ΔC` 换成 `ΔV`（更新 `pulseClose` / `pulseCloseVol`：有符号 `Δ`，不再写 `|Δ|`）。

### 5.2 标准组

标准组固定两段，用中间点 ` · ` 连接：

1. **TR 段：** `TR={tr}>标准ATR {atr}` 或 `TR={tr}≤标准ATR {atr}`（左>右用 `>`，否则 `≤`）。  
2. **Δ 段：** 若 \(\Delta > 0\) 写 `ΔC>0`；若 \(\Delta < 0\) 写 `ΔC<0`；若 \(\Delta = 0\) 写 `ΔC=0`。

短句「上/下/无」仍只由 §3 完整谓词决定，不由这两段各自推断。vol 侧用 `ΔV`。i18n 用可组合片段（TR 模板 + Δ 符号模板），五语言禁止前端硬编码中文连接词以外的语义词。

### 5.3 与短句的关系

允许数字行披露幅度/符号细节，但**以短句三态为准**解释是否算脉冲。收盘账下「无」日仍可看到 `TR>标准ATR`（标准组永远展示，不随 overlay 隐藏）。

## 6. Payload

扩展 `DAILY_KEYS` 与 `slice_strategy1` 对齐。下列在 `strategy1` 与 `strategy1_tr` 两套 blob 中：

| 字段 | 含义 | 两套是否相同 |
|------|------|----------------|
| `price_diff` | \(\Delta C\)（有符号） | 数值相同 |
| `vol_diff` | \(\Delta V\)（有符号） | 数值相同 |
| `price_atr_down` | §3.2 价格向下 | 按 `atr_kind` 分叉 |
| `vol_atr_down` | §3.2 波动率向下 | 按 `atr_kind` 分叉 |

保留：`price_abs_diff` / `vol_abs_diff` / `price_atr_up` / `vol_atr_up` 及现有 ATR/TR/盒字段。`*_atr_up` 公式不变。

前端 `formatPLine` / `formatCLine` / `formatPulsePair`（或后继）消费新字段；不再仅用布尔 `pulse ? 有 : 无`。

## 7. 测试与验收

### 7.1 自动化

- `compute_strategy1`：构造上涨过阈、下跌过阈（镜像）、贴边、`Δ=0`、缺 ATR；断言 up/down 互斥与预期。  
- `atr_kind=tr`：大阴线 TR 大且 \(\Delta<0\) → `price_atr_up` 假、`price_atr_down` 真；崩盘不得因此改变「损」格（仍要双侧 **up**）。  
- API / series：`daily` 含新键且与 `dates` 等长；close 与 tr 的 diff 相同、down 可不同。  
- i18n：五语言含新键；旧「有/无脉冲」键不再被 `risk.js` 引用。  
- 前端单测（若有）：短句选择顺序 up → down → none → dash。

### 7.2 手工

1. 国企 `hk_hscei_vhscei`、`2024-01-23`：  
   - P：`价格脉冲：上`；`ΔC≈+138.98>收盘ATR≈72.50`；`TR≈204.61>标准ATR≈126.19 · ΔC>0`  
   - C：`波动率脉冲：下`；`ΔV≈−0.91<−收盘ATR≈0.80`；`TR≈3.11>标准ATR≈1.39 · ΔV<0`  
   - 当日格子仍为持（钝刀割肉），与改前一致。  
2. 切换收盘账 ↔ 标准账：短句可随谓词分叉变化；`price_diff` / `vol_diff` 不变。  
3. 无脉冲日：短句「无」，数字行为未达标比较。  
4. rebuild 后六 overlay 均可悬停看到新文案。

## 8. 实现触点（指引，非计划）

- `metrics/strategy1.py`：算 `p_diff`/`v_diff`、down 布尔，写入 `daily`。  
- `web/js/risk.js`：三态短句 + 方向化数字模板。  
- `web/i18n/{zh-CN,zh-TW,en,ja,ko}.json`：新 pcl 键。  
- `tests/test_strategy1.py` / `test_i18n.py` / 相关 API 测试。  
- 部署：`rebuild` market cache（全市场）。

## 9. 自检清单

- [x] 无「TBD / 稍后决定」占位  
- [x] 向下不进入格子，与「策略主题不变」一致  
- [x] 覆盖前置 polish 的二态文案与 `|Δ|` 数字约定  
- [x] close / tr 两套谓词与 payload 分叉写清  
- [x] 验收锚点含已知困惑日 2024-01-23  
