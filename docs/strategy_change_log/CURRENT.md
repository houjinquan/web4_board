# Web4 Board — 策略1 最新快照（派生）

**最后同步:** 2026-09-14  
**状态:** 派生快照（个人翻阅）；**不是**真源  
**仓库路径:** `web4_project/web4_board`  

**真源优先级:**

1. `metrics/strategy1.py`（`_classify_cells`、脉冲分级、`price_state` / `vol_state`、`_sticky_states`）
2. `config/settings.json` → `strategy1`
3. `docs/superpowers/specs/2026-09-14-web4-board-strategy1-cells-current.md`
4. 本文件（冲突时以上面为准）

**维护:** 策略级或策略展示契约更新后，与同目录 `CHANGELOG.md` 同日刷新。变动摘要见 `CHANGELOG.md`。

互斥顺序：`cover` → `stop` → `build` → `hold` → `none`。格子 L 门槛**各自独立**配置（cover / build / hold / stop 抑制互不共用；后续新格亦单独 settings）。Donchian 20、2×ATR 粘性、热身 252、W 近 3 年且收敛 70、close/tr 两套账，未因本轮改动而变。改门槛或脉冲定义后须 **rebuild market cache**。

---



## 1. 四格条件


| 格子        | 叙事    | 条件                                                                     |
| --------- | ----- | ---------------------------------------------------------------------- |
| `cover` 平 | 经典大底  | `down` ∧ 价格向下脉冲（一级）∧ 波动率向上脉冲（一级）∧ `(L1≥90 ∨ L3≥80)`                    |
| `stop` 损  | 空头屠宰场 | 价格向上（一级）∧ 波动率向上（一级），且 **不是** `(L1≤10 ∨ L3≤20)`                         |
| `build` 建 | 暗度陈仓  | coil ∧ 波动率向上（一级）∧ `(L1≤80 ∨ L3≤70)`；coil = `range` 且（W 缺 **或** `W≤70`） |
| `hold` 持  | 钝刀割肉  | **仅** `down`，且 `(L1≤70 ∨ L3≤60)`                                       |
| `none`    | 无名日   | 其余。典型：L 双高但无「价下+vol上」；或 `range`+低 L → 在场继续拿                            |


格子**只消费一级**脉冲；二级 / 三级已计算并暴露，留作后续策略优化。

### 1.1 L 复合谓词


| 名称                | 谓词              | 用于                         |
| ----------------- | --------------- | -------------------------- |
| `l_cover`         | `L1≥90 ∨ L3≥80` | cover                      |
| `l_build`         | `L1≤80 ∨ L3≤70` | build                      |
| `l_hold`          | `L1≤70 ∨ L3≤60` | hold                       |
| `l_stop_suppress` | `L1≤10 ∨ L3≤20` | 禁止 stop，改走 build/hold/none |


L 缺数：至少一侧有效才参与 OR；一侧缺失时该侧比较为假。双侧都缺 → cover / build / hold 失败；`l_stop_suppress` 为假 → **不抑制** stop。

### 1.2 脉冲谁进格子


| 格子    | 脉冲（均为一级）             |
| ----- | -------------------- |
| cover | 价格**向下** + 波动率**向上** |
| stop  | 价格**向上** + 波动率**向上** |
| build | 只要波动率**向上**          |
| hold  | 不看脉冲                 |


波动率向下从不单独开格。脉冲 / ATR 缺失 → 对应布尔当假。

### 1.3 脉冲分级（价 / 波对称；close / tr 各用本账公式）

倍数常量 `PULSE_ATR_MULT = (1.0, 1.5, 2.0)`（不进 settings）。**嵌套**：更高等级成立时更低等级亦成立。


| 级   | k   | 收盘账 close                      | 标准账 tr               | daily 字段（示例向上）                  |
| --- | --- | ------------------------------ | -------------------- | ------------------------------- |
| 一   | 1   | `Δ > ATR` / `Δ < −ATR`         | `TR > ATR ∧ Δ≷0`     | `*_atr_up` / `*_atr_down`（不改名）  |
| 二   | 1.5 | `Δ > 1.5·ATR` / `Δ < −1.5·ATR` | `TR > 1.5·ATR ∧ Δ≷0` | `*_atr_up_l2` / `*_atr_down_l2` |
| 三   | 2   | `Δ > 2·ATR` / `Δ < −2·ATR`     | `TR > 2·ATR ∧ Δ≷0`   | `*_atr_up_l3` / `*_atr_down_l3` |


Tooltip：有脉冲时显示**最高**满足档，如 `价格脉冲：上 · 2 级` / `波动率脉冲：上 · 3 级`；无脉冲仍「无」。

### 1.4 价格 / 波动率 status

- `price_state` ∈ `{range, up, down}`：Donchian(N=20, 因果) + 进场破沿；出场为同段趋势内**累计**满 2 次越过 `2×ATR` 粘性带才回 `range`（中间未越线日**不**清零；不必连续日历日）。close / tr 两套账各一份。  
- `vol_state` ∈ `{range, up, down}`：**同一套** sticky Donchian 跑在波动率指数 OHLC 上（缺 high/low 则回落 close）。写入 daily 与 tooltip；**格子暂不消费**。  
- `price_coil`：`price_state == range` 且（W 缺或 `W≤70`）。无对称的 vol coil。

> **脚注（跟代码）：** `docs/superpowers/specs/2026-09-14-web4-board-strategy1-cells-current.md` 现写「连续两日」越过粘性带；`_sticky_states` 实际为累计计数。本快照以代码为准；本次**未**改 cells-current 原文。



### 1.5 L / W 原料

- **L1**：vol 收盘近 1 日历年分位；最少 **200** 有效样本（`min_percentile_samples_l1`）  
- **L3**：vol 收盘近 3 日历年分位；最少 **252**；`daily.l_pct` **=** `l3_pct` 别名  
- **W**：近 3 年盒宽分位；`width_pct_max=70`；缺失时只要 `range` 仍可 coil



### 1.6 叙事 | 空 | 多（动作表）


| 叙事    | 格子（空）     | 格子（多） |
| ----- | --------- | ----- |
| 经典大底  | 平 `cover` | 开     |
| 空头屠宰场 | 损 `stop`  | 持     |
| 暗度陈仓  | 建 `build` | 平     |
| 钝刀割肉  | 持 `hold`  | 损     |


---



## 2. Settings 键（现行）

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
"l3_stop_suppress_max": 20
```

已退役：`l_climax` / `l_hold_max`（单一年窗时代）。脉冲倍数为模块常量，非 settings。