# Web4 Board — 稳定/钝刀破沿武装 + top 三日脉冲窗

**日期:** 2026-09-18  
**状态:** 提案 / 待回测（实验分支 `strategy1-break-gate-top3d`；未合入主工作线前不刷 `CURRENT.md` / `CHANGELOG.md`）  
**仓库:** `web4_project/web4_board`

## 背景

- `up_stable` / `dull_knife` 在 sticky 趋势内可持续多日，但多数交易日收盘已回到 Donchian 盒内；仍按动作表开/损会过密。
- `top` 原要求「连续两交易日价上一级」，过严；改为三日窗内计数，并保留「当日必须有 L1」。

## 决策摘要（grill 定稿）

### A. `up_stable` / `dull_knife`：叙事不变，动作加破沿门闩

| 项 | 约定 |
|----|------|
| 叙事谓词 | **不变**（L、`vol_state`、互斥位次不变） |
| 破上沿 | 当日 `close > donchian_upper`（因果 N 日盒，与 sticky 进 `up` 一致） |
| 破下沿 | 当日 `close < donchian_lower` |
| 双账 | 各自用本账 `close` × 本账 Donchian；缺盒/缺价 → 门闩为否 |
| 武装 | **仅当日**破沿；粘性段内「曾经破过」不算 |
| 未武装 | `narrative` 仍为该叙事；`short_op`/`long_op`/`cell` = **`hold`/`hold`**；单边与 `ls`（含反手）均不动 |
| 武装时 | 恢复动作表：`up_stable`→`stop`/`open`；`dull_knife`→`open`/`stop` |

### B. `top`：三日脉冲窗

仍要：`price_state==up` ∧ `price_state_days≥min_trend_days` ∧ `(close[t]−close[t−5])/ATR[t]>5`；不看 vol；缺窗/ATR → 否。

脉冲：

- 窗 = 连续交易日 **`[t−2, t−1, t]`**（`i < 2` → 否）
- 三日中 **≥2** 日价上一级（嵌套：L2/L3 日计入 L1）
- **`t` 当日必须**价上一级（同嵌套）
- 三日中 **≥1** 日价上二级（L2 或更高；可与 L1 不同日）
- 双账各自 `price_atr_up` / `*_l2`（及 l3 嵌套）

## 不变

- 互斥全序、其它叙事谓词、`NARRATIVE_OPS` 表面字面（未武装时由门闩改写为 hold/hold）
- `ls_reverse_*` settings 默认
- 成交假设（次日开盘、fee_bps）

## 落地与验证

1. `metrics/strategy1.py` + 单测  
2. 回测对比（默认 fee 5bps、全市场 × short/long/ls/ls_rev_all × close/tr）：  
   - 基线：`data/backtest/break_gate_compare/baseline/`  
   - 候选：`data/backtest/break_gate_compare/candidate/`  
3. 合入后：刷新 `docs/strategy_change_log/CURRENT.md` + `CHANGELOG.md`；**须 rebuild market cache**

## 非目标（本实验）

- 不改 Donchian / sticky / 脉冲倍数常量  
- 不把破沿写进叙事互斥谓词  
- 合入前不改派生 change log
