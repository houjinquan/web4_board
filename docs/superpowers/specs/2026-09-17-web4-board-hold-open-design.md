# Web4 Board — 稳定向上 / 钝刀：空仓可开（+ ls 反手默认）

**日期:** 2026-09-17  
**状态:** 已落地  
**仓库:** `web4_project/web4_board`

## 背景

原先 `hold` 在单边账本语义为「空仓也不开」。因此：

- `up_stable` 的只多、`dull_knife` 的只空，在 flat 时永远不开仓；
- `ls` 在 flat 时同样不会因这两条叙事建仓。

回测确认后合入：把这两处 `hold` 改为 `open`（有仓仍不动），并为 `ls` 补 flat 开仓；默认打开稳定/钝刀反手（屠宰场仍只平）。

## 动作表变更

| 叙事 | short_op | long_op |
|------|----------|---------|
| `short_slaughter` | `stop`（不变） | `hold`（不变，空仓不开多） |
| `up_stable` | `stop` | **`open`**（原 `hold`） |
| `dull_knife` | **`open`**（原 `hold`） | `stop` |

## `ls` 仓位

| 状态 | 叙事 | 行为 |
|------|------|------|
| flat | `up_stable` | 开多 |
| flat | `dull_knife` | 开空 |
| 已空 | `up_stable` | 默认反手多（`ls_reverse_up_stable=true`） |
| 已多 | `dull_knife` | 默认反手空（`ls_reverse_dull_knife=true`） |
| flat / 已空 | `short_slaughter` | 仍不动 / 只平空（`ls_reverse_short_slaughter=false`） |

单边账本只看本侧 op：`open` = 空仓开、有仓不动；对侧 `stop`/`flat` 仍只平。

## Settings 默认

```json
"ls_reverse_short_slaughter": false,
"ls_reverse_up_stable": true,
"ls_reverse_dull_knife": true
```

回测：`short`/`long`/`ls` 沿用 settings；`ls_rev_all` 仍三反手全开。

## 不变

- 叙事分类谓词、互斥全序、脉冲 / Donchian / L·W 门槛
- `short_slaughter` 动作与「只平不反手」默认
- 成交假设（次日开盘、fee_bps）

## 回测摘要（标准 ATR `tr`，合入前）

- 只多 / `ls`：美日明显改善，A 股变差；换手与 MDD 多数恶化
- 只空：整体变差，恒生国企例外变好；恒生指数（`hk_hsi_vhsi`）意外变差
- 对比产物：`data/backtest/hold_open_compare/`（本地，gitignore）

## 落地后

- 改的是仓位解释与 settings 默认，**须 rebuild market cache**（看板 positions/markers）
- 同步刷新 `docs/strategy_change_log/CURRENT.md` 与 `CHANGELOG.md`
