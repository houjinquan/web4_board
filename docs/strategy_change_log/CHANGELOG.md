# P_V_LINK 变动日志（派生）

**角色:** 个人翻阅用派生摘要，**不是**真源。  
**真源优先级:** `strategy/p_v_link.py` + `config/settings.json` → `docs/superpowers/specs/` → 本文件。  
**收录:** 策略规则（格子 / 仓位 / 脉冲 / 粘性 / L·W / settings 语义）与策略展示契约（overlay 账本、daily 脉冲字段等）。纯 UI 不记。  
**维护:** 策略级更新落地后，在**文件末尾**追加当日条目，并同步刷新同目录 `CURRENT.md`。  
**对照:** 历史条目中的「策略1」= 现名 P_V_LINK。

---

## 2026-09-07

- 策略1立项（rev.3 定稿于 09-08）：价格×波动率四格；互斥 `cover → stop → build → hold → none`。
- 收盘 ATR 向上脉冲；L 近 10 年分位（平 ≥90、持 <80）；W≤40 才 coil；简单 Donchian 粘性。
- 三本账 overlay：只空 / 只多 / 多空；热身 252；须 rebuild cache。
- 真源：`docs/superpowers/specs/2026-09-07-web4-board-strategy1-design.md`；计划：`docs/superpowers/plans/2026-09-08-web4-board-strategy1.md`

## 2026-09-09

- 平行新增标准 ATR（TR）三本账；收盘账保留；共六 overlay（LS/OL/OS + `-A`）。
- A 账脉冲：`TR > ATR ∧ Δ>0`（价、vol 各自）；缺 H/L 用 close。
- 展示契约：副图默认标准 ATR；`atr` / `atr_close` 字段语义拆分。
- 真源：`docs/superpowers/specs/2026-09-09-web4-board-strategy1-standard-atr-design.md`

## 2026-09-10

- 建仓（暗度陈仓）必须 `L < 80`；高潮区横盘+vol 脉冲不再叫建。
- L / W 分位窗口改为近 **3** 年（≥252 样本）；全局背离用的 10 年不变。
- 三本账**独立**跑同一格子；空仓不开反向腿；空损开多 / 多损开空仅多空账。
- 真源：`docs/superpowers/specs/2026-09-10-web4-board-strategy1-align-ui-design.md`

## 2026-09-10 / 2026-09-11（粘性 + W）

- 价格粘性：破沿进 `up`/`down`；退出带 = 盒沿 ± **2×ATR**；同段趋势内**累计**满 2 次越线才回 `range`（不必连续；未越线日不清零）。close / tr 账分叉。
- `width_pct_max`：**40 → 70**。
- 文件名仍含 `midline-sticky`；正文已否定中线方案。
- 真源：`docs/superpowers/specs/2026-09-10-web4-board-strategy1-midline-sticky-design.md`；计划：`docs/superpowers/plans/2026-09-11-web4-board-strategy1-atr-sticky.md`

## 2026-09-11

- L1（近 1y，最少 200）/ L3（近 3y，最少 252）双分位；`l_pct` 暂 = `l3_pct`。
- cover：`down` ∧ 价下脉冲 ∧ vol 上脉冲 ∧ `(L1≥90 ∨ L3≥80)`。
- stop：双向上脉冲，且非 `(L1≤10 ∨ L3≤20)` 抑制；W 缺失仍可 coil（range 即可）。
- build / hold 用独立 L OR 门槛；叙事表「叙事 | 空 | 多」文案对齐（cell 码不变）。
- 展示契约：脉冲上/下/无进 daily 与 tooltip（向下镜像定义）；当时格子仍主要认向上，cover 例外消费价下。
- 真源：`docs/superpowers/specs/2026-09-11-web4-board-strategy1-l1l3-cells-design.md`；脉冲文案：`docs/superpowers/specs/2026-09-11-web4-board-pulse-direction-copy-design.md`

## 2026-09-13

- hold 收紧：**仅** `price_state == down`（不再含 `range`）；L 门槛当时与 build 同档（后续 09-14 再改）。
- 旧对照笔记已归档，跳转至 09-14 current。
- 真源：`docs/superpowers/specs/2026-09-11-web4-board-strategy1-l1l3-cells-design.md`（文内 09-13 补丁）；归档跳转：`docs/superpowers/specs/2026-09-13-web4-board-strategy1-cells-latest-vs-2026-09-11.md`

## 2026-09-14

- 现行四格：hold `(L1≤70 ∨ L3≤60)`；格子 L 门槛各自独立 settings。
- 脉冲分级 1 / 1.5 / 2×ATR（嵌套）；格子**只认一级**；二/三级进 daily 与 tooltip。
- `vol_state`：波动率指数同套 sticky Donchian，写入暂不进格。
- 粘性语义以代码为准：累计满 2 次越线回 range（`cells-current` 写「连续两日」与 `_sticky_states` 不符；本日志跟代码，**未**改真源文案）。
- 真源：`docs/superpowers/specs/2026-09-14-web4-board-strategy1-cells-current.md`；个人日志约定：`docs/superpowers/specs/2026-09-14-web4-board-strategy-change-log-design.md`

## 2026-09-15

- **六叙事**取代四格真源：`bottom` / `top` / `short_slaughter` / `up_stable` / `coil_build` / `dull_knife` / `none`。
- 多空操作硬切为 `open|flat|stop|hold|none`；弃用 `cover`/`build`；日线 `narrative` + `short_op` + `long_op`，`cell==short_op`。
- 新增 `top`（`up` + 双日价上一级且至少一日二级，不看 vol）、`up_stable`（`up` + L≤70/60 + `vol_state∈{range,down}`）。
- `dull_knife` 收紧：原 hold 条件再 ∧ `vol_state∈{range,up}`；`vol_state` 缺则相关叙事失败。
- 互斥：`bottom → top → short_slaughter → up_stable → coil_build → dull_knife → none`；`l_stop_suppress` **仅**挡屠宰场。
- 仓位默认 R1（屠宰场/钝刀在 `ls` 不再默认反手）；G3 三键仅 `ls`、默认关：`ls_reverse_short_slaughter` / `ls_reverse_up_stable` / `ls_reverse_dull_knife`（稳定不绑屠宰场）。
- Settings 新增 `l1_stable_max`/`l3_stable_max`（70/60）与上述三反手键；成交带 `narrative`。
- 真源：`docs/superpowers/specs/2026-09-15-web4-board-strategy1-narratives-design.md`；计划：`docs/superpowers/plans/2026-09-15-web4-board-strategy1-narratives.md`

## 2026-09-16

- `short_slaughter` 入口抬高：按价/vol 当日向上脉冲**最高档**切 3×3；排除恰好 `(1,1)`；其余 8 格仍同一叙事 → `stop`/`hold`。
- 等价谓词：两边最高档均 ≥1，且至少一边 ≥2，且非 `l_stop_suppress`；仍不要求 `price_state`。
- 不拆叙事、不加强度字段、不改动作表 / 互斥 / `ls` 反手 / settings。
- 真源：`docs/superpowers/specs/2026-09-16-web4-board-short-slaughter-pulse-floor-design.md`；计划：`docs/superpowers/plans/2026-09-16-web4-board-short-slaughter-pulse-floor.md`

- `bottom` / `top` 增加趋势天数：`price_state_days ≥ min_trend_days`（默认 3，共享 settings 键，`int ≥ 1`）。
- `price_state_days`：当前 `price_state` 连续交易日长度；`None`→`null`；daily + tooltip P 行展示（中文 `N日` / 英文 `Nd`）。
- 早期未满 N 日的 top 可落屠宰场；早期 bottom 多落钝刀 / 无名——按设计接受。
- 真源：`docs/superpowers/specs/2026-09-16-web4-board-bottom-top-trend-days-design.md`

## 2026-09-17

- `coil_build`：增加当日 **禁止** 价格向下一级脉冲（`not price_atr_down`；缺→不挡）。
- `top`：增加 `(close[t]−close[t−5])/ATR[t] > 5`（ATR 跟 `atr_kind`；窗口不足或 ATR 无效→否）；常量 `TOP_MOVE_DAYS` / `TOP_MOVE_ATR_MULT`。
- `min_trend_days` 默认 **3→5**（bottom/top 共用）。
- daily：`price_move_5d_atr`、`price_move_5d_ok`；PCL tooltip 在 P 状态后显示 `5日涨幅=x.x·ATR`（全 locale）。
- 真源：`docs/superpowers/specs/2026-09-17-web4-board-coil-top-move-design.md`

- `up_stable` 多 / `dull_knife` 空：动作 `hold→open`（空仓开、有仓不动）；`short_slaughter` 不变。
- `ls`：flat 时稳定开多、钝刀开空；`ls_reverse_up_stable` / `ls_reverse_dull_knife` **默认 true**（屠宰反手仍默认 false）。
- 回测 `short`/`long`/`ls` 沿用 settings 反手默认；`ls_rev_all` 仍三反手全开。须 rebuild cache。
- 真源：`docs/superpowers/specs/2026-09-17-web4-board-hold-open-design.md`

## 2026-09-18

- `up_stable` / `dull_knife`：**叙事不变**；开/损动作加破沿门闩——稳定要当日 `close > donchian_upper`，钝刀要当日 `close < donchian_lower`（因果盒；缺→否；仅当日，非段内曾破）。未武装 → `hold`/`hold`，`ls` 反手同闩。
- `top`：脉冲由「连续两日 L1 + 至少一日 L2」改为三日窗 `[t−2,t]` 内 ≥2 日 L1（**`t` 必有**，嵌套计）∧ ≥1 日 L2；仍要趋势天数与 5 日 ATR 涨幅。
- 回测（相对合入前基线）：标准 ATR 多空/只多普遍改善且换手下降；纳指 close 账偏弱。对比产物：`data/backtest/break_gate_compare/`（本地 gitignore）。
- 须 **rebuild market cache**。
- 真源：`docs/superpowers/specs/2026-09-18-web4-board-break-gate-top3d-design.md`

## 2026-09-18（收盘账退役）

- 收盘 ATR 账退役、正名归并：`strategy1_ls|long|short` = 原标准账；删除 `*_a` 与 `atr_close`。
- `compute_strategy1` 无 `atr_kind`；cache 要求 `strategy1_ledger: "tr"`（否则 series 409）。
- 真源：`docs/superpowers/specs/2026-09-18-web4-board-retire-close-atr-design.md`

## 2026-09-18（屠宰场价格状态门）

- `short_slaughter`：在 09-16 脉冲地板上增加 `price_state ∈ {up, down}`（`range`/`None` 不进；`range` 够格脉冲正常下落——09-20 起因陈仓须静多为 `none`）。
- 不改 `(1,1)` 排除、suppress、动作表、互斥、`ls` 反手、settings。须 **rebuild market cache**。
- 真源：`docs/superpowers/specs/2026-09-18-web4-board-short-slaughter-price-state-gate-design.md`

## 2026-09-20（陈仓价格须静）

- `coil_build`：价格门从「禁价下一级」扩成「价格须静」：`¬price_atr_up ∧ ¬price_atr_down`（缺→不挡）；`range` + 价上一级不再陈仓 → `none`。
- 不改 coil / L / vol / 动作表 / 互斥 / settings / daily / tooltip。须 **rebuild market cache**。
- 回测对比（`--start 2020-01-01`）：`data/backtest/coil_quiet_price_compare/`（baseline=改前 summary；candidate=须静）。
- 真源：`docs/superpowers/specs/2026-09-20-web4-board-coil-build-quiet-price-design.md`

## 2026-09-24

- **纯重命名：** 策略1 → `P_V_LINK`（overlay `P_V_LINK_LS/OL/OS`；模块 `p_v_link`）；语义不变。见 `docs/superpowers/specs/2026-09-24-strategy-rename-design.md`。
- **布局对齐（纯搬迁）：** `metrics/p_v_link.py` → `strategy/p_v_link.py`；语义不变。见 `docs/superpowers/specs/2026-09-24-strategy-package-align-design.md`。

## 2026-09-28（top 五日涨幅分母）

- `top` 五日涨幅从 `(close[t]−close[t−5])/ATR[t] > 5` 改为 `(close[t]−close[t−5])/ATR[t−2] > 5`。分子、阈值、其余 `top` 条件不变。
- 分母是现有标准 ATR 序列再往前两根。ATR 为空或 ≤0（只有全平窗口才会等于 0）→ 比值与 `price_move_5d_ok` 皆 null，门不成立。
- 常量 `TOP_MOVE_ATR_LAG=2`。daily `price_move_5d_atr` 与悬停「5日涨幅」用同一比值。
- 须 **rebuild market cache** 后看板才吃到新门。回测从 `2020-01-01` 截到 `data/backtest/comparison.xlsx` 各市场结束日，候选表在 `data/backtest/top_atr_lag2/`。

## 2026-11-04（bottom 趋势天数 ∨ 五日跌幅）

- `bottom` 趋势门从仅 `price_state_days≥min_trend_days` 改为 **OR**：`trend_ok ∨ (price_move_5d_atr < -TOP_MOVE_ATR_MULT)`；其余仍要 `down`、价下一级、vol 上一级、`(L1≥90 ∨ L3≥80)`。
- 比值与 `top` 共用 `TOP_MOVE_DAYS` / `TOP_MOVE_ATR_LAG` / `TOP_MOVE_ATR_MULT` 与 daily `price_move_5d_atr`；严格 `< -5`（对称于 top 的 `>5`）；缺比值 → 跌幅支路为假，只靠天数。5 日窗可跨入当前 `down` 段之前。不进 settings / tune。
- 互斥不变：新增大底日可抢原 `none` 等（`bottom` 仍先于屠宰场）。
- 须 **rebuild market cache**。指数默认 14 市 OL/LS/OS 对比见会话产物（本地临时，未入库）。

## 2026-11-10（bottom 五日跌幅倍数）

- `bottom` 跌幅支路从 `price_move_5d_atr < -5` 改为 `price_move_5d_atr < -bottom_move_atr_mult`。默认 **4**，严格小于。天数、价下一级、vol 上一级、`(L1≥90 ∨ L3≥80)` 不变。
- 新整数键写入 `config/p_v_link/` 的 index、us_equity、asset、bond 四份，默认都是 4。调参范围 1–20。`top` 仍用模块常量 `TOP_MOVE_ATR_MULT=5`；`price_move_5d_ok` 与 tooltip 仍是 `>5`。
- 指数情绪全历史与最近 2520 个交易日的对照见当次会话，未写入 `data/backtest`。须 **rebuild market cache**。期权几何 cache 不重建：v2 只消费 `narrative==top`，这次不改变 top 日。

## 2026-11-17（五只指数跟随标普信号）

- 道琼斯、纳斯达克 100、罗素 2000、发达市场、日经 225 的叙事和三本账改用标普 500 / VIX 的信号。本地价格、波动率、分位、唐奇安不动。新兴市场和其他市场仍用自己的行情。
- 成交时钟与回测一致：下一根当地开盘持有严格早于该开盘的最近标普收盘信号。标普周一收盘的买卖，日经周二开盘成交。
- 只重建这五只市场 cache 和 summary。期权 cache 与阿里云不动。

## 2026-11-17（B_V_LINK）

- 指数情绪顶栏 14 只增加多头加强账 `b_v_link`：多头在仓满仓该指数，空仓满仓 `BRK-B`。信号沿用各指数现有多头书；五只跟随标普的指数买回的是自己的价格。
- 美股时段下一根开盘同时对调，单边 5bp。日经、恒指、国企先平旧腿再开新腿，中间为现金。点标在指数信号日，窗口收益用两条腿权益。
- `BRK-B` 拆股调整后写入 `data/parquet/brk_b.parquet`。页头日更、指数板刷新和单只指数刷新都会拉它。前端不展示这只股票。50ETF、300ETF、VIX 没有这条账。须重建这 14 只 cache。期权 cache 与阿里云不动。

## 2026-12-11（P_V_LINK 收益真源 + 复权）

- 看板 `p_v_link_*` `strategy_windows` 改与 CLI/`#/tune` 同真源：次日开盘、5bp；窗口为全历史权益切片（带窗前仓）。Donchian / Turtle / MSTR / 期权信号窗不动。
- `slice_p_v_link` 输出每日本账 `positions` 与顶层 `warmup` 列表，series 从 ALL 打包以保证切片可携带。
- B_V_LINK：P_V_LINK 热身期内保持现金；BRK 成交 `position=brk`；窗内 buy&hold 可按 sleeve 用 `brk_close`。
- Yahoo 标的默认 `auto_adjust=True`，波动率路径显式 `False`；全量 backfill 用 `replace_bars` 覆盖，禁止与旧未复权历史混拼。
- 须 **backfill 重拉** 后再 **rebuild market cache**。见 `docs/adr/0001-pv-link-next-open-adjusted-underlier.md`。

## 2026-12-13（OOS 窗 + 成本压力）

- `#/tune` 增加 **OOS** 区间：样本末日往回 2 个日历年；软约束标注「仅供报告、勿据此保留」。不硬挡 keep。见 ADR `0002`。
- CLI `python -m backtest --stress` 写出 `stress_summary.json`：基准 5bp、fee 2×/3×、以及 `fill_delay_bars=1`（次日开盘上再晚一根）。`--fill-delay-bars` 可单跑。B_V_LINK 同步进压力。看板默认曲线仍为基准 5bp。

## 2026-12-24（Inverse-leg pair + 下线独立唐奇安/海龟策略）

- 美国个股情绪（`board=us_equity`）新增 `us_upro_vix`（`UPRO / VIX`）与 `us_tqqq_vix`（`TQQQ / VIX`），波动率与 **P_V_LINK** 信号均跟随 `us_spx_vix`。
- 为 `YINN/YANG`、`UPRO/SPXU`、`TQQQ/SQQQ` 新增隐藏反向 ETF 侧车价格序列（`yang.parquet`、`spxu.parquet`、`sqqq.parquet`，不单独展示），并原地修改这三只市场的 `p_v_link_ls` 与 `p_v_link_os` 空头腿为做多反向 ETF（同根次日美东开盘成交、单边 5 bp，空仓/热身/缺价持现金；Buy & Hold 仍为主标的）。看板、`backtest` CLI（含 `--stress`）和 `#/tune` 统一真源。见 ADR `0009`。
- 彻底删除平台独立的唐奇安（`donchian_mid/long`）与海龟（`turtle_mid/long`）策略代码、配置、调参、API、前端 UI 及缓存（保留 `P_V_LINK` 与 `P_OPTION_LINK` 内部 `donchian_upper`/`donchian_lower` 价格状态特征）。


