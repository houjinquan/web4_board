# Web4 Board — P_V_LINK 最新快照（派生）

**最后同步:** 2026-12-13  
**状态:** 派生快照（个人翻阅）；**不是**真源  
**仓库路径:** `web4_project/web4_board`  

**对照:** 历史稿中的「策略1」= 现名 **P_V_LINK**（纯重命名，语义不变）。改名真源：`docs/superpowers/specs/2026-09-24-strategy-rename-design.md`。

**真源优先级:**

1. `strategy/p_v_link.py`（叙事分类、脉冲分级、`price_state` / `vol_state`、`_sticky_states`、转移表、破沿武装 ops；**bottom 趋势天数∨五日跌幅**，倍数为 settings `bottom_move_atr_mult`，见 11-10）
2. `config/settings.json` → `p_v_link`
3. `docs/superpowers/specs/2026-09-20-web4-board-coil-build-quiet-price-design.md`（coil 价格须静：¬价上∧¬价下）
4. `docs/superpowers/specs/2026-09-18-web4-board-break-gate-top3d-design.md`（稳定/钝刀破沿武装；top 三日脉冲窗）
5. `docs/superpowers/specs/2026-09-17-web4-board-coil-top-move-design.md`（coil 禁价下；top 5 日 ATR 涨幅；`min_trend_days` 默认 5；**coil 价格门见 09-20**；**涨幅分母改为 ATR[t−2]，见 09-28**；**bottom 跌幅倍数见 settings，11-10**）
6. `docs/superpowers/specs/2026-09-17-web4-board-hold-open-design.md`（`up_stable`/`dull_knife` 空仓可开；稳定/钝刀反手默认开）
7. `docs/superpowers/specs/2026-09-16-web4-board-bottom-top-trend-days-design.md`（bottom/top 趋势天数；**bottom 现为 OR 跌幅，见 11-04**）
8. `docs/superpowers/specs/2026-09-18-web4-board-short-slaughter-price-state-gate-design.md`（屠宰场 `price_state∈{up,down}` 门）
9. `docs/superpowers/specs/2026-09-16-web4-board-short-slaughter-pulse-floor-design.md`（屠宰场脉冲地板）
10. `docs/superpowers/specs/2026-09-15-web4-board-strategy1-narratives-design.md`（六叙事基线；冲突时以上面为准）
11. 本文件（冲突时以上面为准）

**维护:** 策略级或策略展示契约更新后，与同目录 `CHANGELOG.md` 同日刷新。变动摘要见 `CHANGELOG.md`。

**模型:** 真源是**叙事**（6 + `none`），不是旧「四格」。多空各四操作 `open|flat|stop|hold`（+ `none`）。日线：`narrative` + `short_op` + `long_op`；`cell == short_op`（硬切，无 `cover`/`build`）。互斥：`bottom → top → short_slaughter → up_stable → coil_build → dull_knife → none`。Donchian 20、2×ATR 粘性（累计满 2）、热身 252、W 近 3 年且收敛 70、标准 ATR 单账、脉冲分级不变。正名 overlay 仅 `p_v_link_ls|ol|os`（映射内部账本 `ls|long|short`）。改门槛 / 脉冲 / `vol_state` / 破沿武装后须 **rebuild market cache**。

---



## 1. 六叙事条件


| narrative         | 中文     | 条件                                                                                                                                                                      |
| ----------------- | ------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `bottom`          | 经典大底   | `price_state==down` ∧ (`price_state_days≥min_trend_days` ∨ `price_move_5d_atr < -bottom_move_atr_mult`) ∧ 价下一级 ∧ vol 上一级 ∧ `(L1≥90 ∨ L3≥80)`；比值与 top 共用窗/ATR[t−2]；倍数默认 4，进 settings / tune（1–20）；缺比值→仅天数支路 |
| `top`             | 经典大顶   | `price_state==up` ∧ `price_state_days≥min_trend_days` ∧ `(close[t]−close[t−5])/ATR[t−2]>5` ∧ 三日窗 `[t−2,t]` 内 ≥2 日价上一级（嵌套）∧ `t` **必有 L1** ∧ 三日中 ≥1 日价上二级；不看 vol；缺窗/ATR→否 |
| `short_slaughter` | 空头屠宰场  | `price_state∈{up,down}` ∧ `price_up_max≥1` ∧ `vol_up_max≥1` ∧ **非** `(1,1)` ∧ **非** `(L1≤10 ∨ L3≤20)`；`None`/`range` 不进；suppress **仅**本叙事                               |
| `up_stable`       | 市场稳定向上 | 叙事：`up` ∧ `(L1≤l1_stable_max ∨ L3≤l3_stable_max)`（默认 70/60）∧ `vol_state∈{range,down}`；suppress 不挡；vol 缺→否。**动作**另要当日破上沿（见 §1.6）                                         |
| `coil_build`      | 暗度陈仓   | coil ∧ **非**价上一级 ∧ **非**价下一级 ∧ vol 上一级 ∧ `(L1≤80 ∨ L3≤70)`；coil=`range`∧(W缺∨W≤70)；价上/价下缺→不挡                                                                             |
| `dull_knife`      | 钝刀割肉   | `down` ∧ `(L1≤70 ∨ L3≤60)` ∧ `vol_state∈{range,up}`；vol 缺→否。**动作**另要当日破下沿（见 §1.6）                                                                                       |
| `none`            | 无名     | 其余                                                                                                                                                                      |


`bottom` / `coil_build` 仍只消费**一级**脉冲；`short_slaughter` 用价/vol **最高档**并排除 `(1,1)`（见 §1.2）；`top` 用三日窗计数（嵌套 L2/L3 计入 L1）+ 至少一日**二级** + 5 日 ATR 涨幅。二/三级字段仍计算并暴露。`min_trend_days` 默认 5（`bottom`/`top` 共用）。`TOP_MOVE_DAYS=5`、`TOP_MOVE_ATR_LAG=2`、`TOP_MOVE_ATR_MULT=5` 为模块常量，只服务 `top` 与 `price_move_5d_ok`。`bottom` 跌幅支路为 `price_move_5d_atr < -bottom_move_atr_mult`（默认 4，四组 settings 相同，调参 1–20；5 日窗可跨入当前 `down` 段之前）。

### 1.1 L 复合谓词


| 名称                | 谓词                                    | 用于                        |
| ----------------- | ------------------------------------- | ------------------------- |
| `l_bottom`        | `L1≥90 ∨ L3≥80`                       | `bottom`                  |
| `l_coil_build`    | `L1≤80 ∨ L3≤70`                       | `coil_build`              |
| `l_dull_knife`    | `L1≤70 ∨ L3≤60`                       | `dull_knife`              |
| `l_up_stable`     | `L1≤l1_stable_max ∨ L3≤l3_stable_max` | `up_stable`               |
| `l_stop_suppress` | `L1≤10 ∨ L3≤20`                       | **仅**禁止 `short_slaughter` |


L 缺数：至少一侧有效才参与 OR；一侧缺失该侧为假。双侧都缺 → 依赖 L 的叙事失败；`l_stop_suppress` 为假 → **不抑制**屠宰场。

### 1.2 脉冲谁进叙事


| narrative         | 脉冲                                                               |
| ----------------- | ---------------------------------------------------------------- |
| `bottom`          | 价格**向下**一级 + 波动率**向上**一级；趋势门为天数 **或** 5 日跌幅`< -bottom_move_atr_mult·ATR[t−2]`（默认 4，见上表） |
| `top`             | 三日窗内 ≥2 日价上一级（`t` 必有）+ ≥1 日二级（嵌套）；不要 vol；另要 5 日涨幅>5·ATR[t−2]     |
| `short_slaughter` | `price_state∈{up,down}`；价/vol 向上最高档均 ≥1，且**非**两边最高档都为 1（至少一边 ≥2） |
| `up_stable`       | 不看脉冲（破上沿只武装动作，不进叙事）                                              |
| `coil_build`      | 波动率向上一级，且**禁止**价格向上一级与向下一级（价格须静）                                 |
| `dull_knife`      | 不看脉冲（破下沿只武装动作，不进叙事）                                              |


`*_up_max` ∈ {0,1,2,3}：`l3→3`，否则 `l2→2`，否则 `l1→1`，否则 `0`（嵌套布尔）。

波动率向下从不单独开叙事。脉冲 / ATR 缺失 → 对应布尔当假。

### 1.3 脉冲分级（价 / 波对称；标准 ATR）

倍数常量 `PULSE_ATR_MULT = (1.0, 1.5, 2.0)`（不进 settings）。**嵌套**：更高等级成立时更低等级亦成立。


| 级   | k   | 标准 ATR 脉冲            | daily 字段（示例向上）                  |
| --- | --- | -------------------- | ------------------------------- |
| 一   | 1   | `TR > ATR ∧ Δ≷0`     | `*_atr_up` / `*_atr_down`       |
| 二   | 1.5 | `TR > 1.5·ATR ∧ Δ≷0` | `*_atr_up_l2` / `*_atr_down_l2` |
| 三   | 2   | `TR > 2·ATR ∧ Δ≷0`   | `*_atr_up_l3` / `*_atr_down_l3` |


Tooltip：有脉冲时显示**最高**满足档；无脉冲仍「无」。

### 1.4 价格 / 波动率 status

- `price_state` ∈ `{range, up, down}`：Donchian(N=20, 因果) + 进场破沿；出场为同段趋势内**累计**满 2 次越过 `2×ATR` 粘性带才回 `range`（中间未越线日**不**清零）。
- `price_state_days`：当前 `price_state` 连续交易日长度（含当日）；`None`→`null`；供 `bottom`/`top` 与 tooltip。  
- `price_move_5d_atr` / `price_move_5d_ok`：`(close[t]−close[t−5])/ATR[t−2]` 与是否 `>5`；使用标准 ATR；算不出或分母 ≤0→双 null；供 `top`（`ok`）、`bottom`（比值 `< -bottom_move_atr_mult`，默认 4）与 tooltip（悬停显示同一比值；`ok` 仍是 top 的 `>5`）。
- `vol_state` ∈ `{range, up, down}`：同套 sticky Donchian 跑在波动率指数 OHLC 上（缺 H/L 回落 close）。**本轮起被** `up_stable` **/** `dull_knife` **消费**。  
- `price_coil`：`price_state == range` 且（W 缺或 `W≤70`）。



### 1.5 L / W 原料

- **L1**：vol 收盘近 1 日历年分位；最少 **200**  
- **L3**：vol 收盘近 3 日历年分位；最少 **252**；`daily.l_pct` **=** `l3_pct` 别名  
- **W**：近 3 年盒宽分位；`width_pct_max=70`；缺失时只要 `range` 仍可 coil



### 1.6 叙事 | 空 | 多（动作表）


| 叙事                      | short_op | long_op  |
| ----------------------- | -------- | -------- |
| 经典大底 `bottom`           | 平 `flat` | 开 `open` |
| 经典大顶 `top`              | 开 `open` | 平 `flat` |
| 空头屠宰场 `short_slaughter` | 损 `stop` | 持 `hold` |
| 市场稳定向上 `up_stable`      | 损 `stop` | 开 `open` |
| 暗度陈仓 `coil_build`       | 开 `open` | 平 `flat` |
| 钝刀割肉 `dull_knife`       | 开 `open` | 损 `stop` |
| 无名 `none`               | `none`   | `none`   |


**破沿武装（仅稳定 / 钝刀）：** 叙事谓词不变；有效 op 另要当日破沿。破上沿 = `close > donchian_upper`，破下沿 = `close < donchian_lower`（因果盒，与 sticky 进场一致；缺→否）。**仅当日**破沿才武装（粘性段内曾经破过不算）。未武装：`short_op`/`long_op`/`cell` = `hold`/`hold`；单边与 `ls`（含反手）均不动。武装时恢复上表。

### 1.7 仓位（R1 + 可选 ls 反手）

- 单边 `short`/`long`：`open` 开；`flat`/`stop` 平；`hold`/`none` 不动。  
- `ls` 默认按叙事表一次解释：大底↔反手多；大顶/陈仓↔反手空；屠宰场只平空+持多（空仓不开）；**稳定向上空仓开多 / 有空默认反手多**；**钝刀空仓开空 / 有多默认反手空**——均须当日破沿武装，否则不动。  
- 仅 `ls`：`ls_reverse_short_slaughter` 默认关；`ls_reverse_up_stable` / `ls_reverse_dull_knife` **默认开**（G3，稳定**不**绑屠宰场）。为 true 时该叙事下空 `stop`→反手多，或钝刀多 `stop`→反手空；为 false 时只平到 flat。  
- 成交须带 `narrative`（建议同带 `short_op`/`long_op`）。

### 1.8 标普信号跟随

道琼斯 `us_dji_vxd`、纳斯达克 100 `us_ndx_vxn`、罗素 2000 `us_rut_rvx`、发达市场 `us_efa_vxefa`、日经 225 `jp_n225_jniv` 的 `narrative`、空/多操作和三本账仓位改跟标普 500 `us_spx_vix`。这五只自己的价格、波动率、分位和唐奇安仍留在本地图上。其余市场，包括新兴市场和标普自己，继续用本地行情算信号。

时钟：第 `i` 根存的信号，在下一根当地开盘成交。该信号是严格早于下一根开盘的最近一根标普收盘。因此标普周一收盘的买卖，日经周二开盘成交；周一的日经开盘仍用更早的标普收盘。发达市场和三只美股指数与标普同时段，要等到下一根美股开盘。当地休市、标普仍交易时，信号记在休市前的最后一根当地 K 线上，成交仍是其后第一根当地开盘。

看板 `p_v_link_*` 收益窗与 CLI/`#/tune` 共用次日开盘、5bp；窗口是全历史权益切片（带窗前仓）。`#/tune` 另有 **OOS** 窗（末日往回 2 日历年）仅供报告。成本压力走 `python -m backtest --stress`（2×/3× 费率与 +1 成交延迟）；看板默认曲线仍是基准。P_V_LINK 热身期内 B_V_LINK 保持现金，不提前轮入 BRK。

### 1.9 B_V_LINK

指数情绪顶栏 14 只的只多加强版。多头书在仓时满仓该指数，多头书空仓时满仓 `BRK-B`。买卖沿用只多账的仓位变化：空仓变持仓是买入（大底，以及破上沿后的上涨平稳），持仓变空仓是卖出（顶部、蓄势线圈，以及破下沿后的钝刀止损）。道指、纳指、罗素、发达市场、日经用已经跟过来的标普信号，买回的是它们自己的价格。50ETF、300ETF、VIX 不加。

成交：先卖掉手里的那一腿，再买新的一腿。单边 5bp，同一根开盘对调合计 10bp。标的在美股时段的指数与伯克希尔同一根下一开盘完成。日经、恒指、国企错开：标普周一收盘的卖出，周二当地开盘卖出指数，周二美股开盘买入伯克希尔；买入则周二美股开盘先卖出伯克希尔，下一根当地开盘才买回指数。中间是现金。

点位标在该指数的信号日上。窗口收益用两条腿的下一开盘权益。`BRK-B` 单独存拆股调整后的开高低收，页头日更、指数板刷新、任一指数卡片刷新都会拉它。它不进 `markets.json`，前端没有伯克希尔卡片。

---



## 2. Settings 键（现行目标）

```json
"percentile_years": 3,
"percentile_years_l1": 1,
"min_percentile_samples": 252,
"min_percentile_samples_l1": 200,
"width_pct_max": 70,
"min_trend_days": 5,
"bottom_move_atr_mult": 4,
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
"ls_reverse_up_stable": true,
"ls_reverse_dull_knife": true
```

已退役作 op 字面：`cover` / `build`。脉冲倍数与 `TOP_MOVE_*` 为模块常量，非 settings。`bottom_move_atr_mult` 进四组 `config/p_v_link/*.json` 与调参。