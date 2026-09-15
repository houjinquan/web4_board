# Web4 Board — 个人策略变动日志（派生摘要）

**日期:** 2026-09-14  
**状态:** 已确认（grill-me）  
**仓库路径:** `web4_project/web4_board`  
**前置:** `docs/superpowers/specs/2026-09-14-web4-board-strategy1-cells-current.md`  
**运行环境:** 文档 only（不改代码）

在 `docs/strategy_change_log/` 维护一份给人自己看的策略变动日志与最新策略快照。**不**改变真源架构：代码 + superpowers specs 仍优先；本目录为派生。

## 1. 目标与非目标

### 1.1 目标

1. `CHANGELOG.md`：按日期记录策略级（及策略展示契约）变动，旧→新，末尾追加。  
2. `CURRENT.md`：最新策略全文快照，大体照抄现行 cells-current，方便单独翻阅。  
3. 策略升级后人工/agent 同步更新上述两文件。

### 1.2 非目标

- 不改 README、不改 cells-current 原文、不改 `strategy1.py` / settings。  
- 不把本目录升格为真源。  
- 不做自动化 hooks。  
- 不记录纯 UI（光标、箭头色、量柱、无关 tooltip polish）。

## 2. 已锁定决策（grilling）

| 主题 | 选择 |
|------|------|
| 角色 | **A**：派生摘要，不动现有架构 |
| 文件 | **A**：`CHANGELOG.md` + `CURRENT.md` |
| 条目粒度 | **A**：一日短摘要 + 链真源 spec |
| 收录范围 | **B**：策略规则 + 策略展示契约（overlay 账本、daily 脉冲字段等） |
| CURRENT 完整度 | **A**：照抄 cells-current |
| 日期顺序 | **A**：旧→新，末尾追加 |
| 粘性文案冲突 | **A**：以 `metrics/strategy1.py` `_sticky_states` 为准（累计满 2 次越线，中间未越线不清零） |
| 落地方式 | 最小两文件；不链 README；本次不修 cells-current「连续两日」措辞 |

## 3. 目录与真源优先级

```text
docs/strategy_change_log/
  CHANGELOG.md
  CURRENT.md
```

文首声明优先级：

1. `metrics/strategy1.py` + `config/settings.json` → `strategy1`  
2. `docs/superpowers/specs/`（尤其 cells-current）  
3. 本目录（派生；冲突时应回写或脚注）

## 4. CHANGELOG 格式与首版回填

### 4.1 格式

```markdown
## YYYY-MM-DD
- 要点 1
- 要点 2
- 真源：`docs/superpowers/specs/….md`（可多条）
```

同日多 delta 合并一条。3–8 行短摘要即可。

### 4.2 首版日期（策略级 / 展示契约）

| 日期 | 摘要方向 |
|------|----------|
| 2026-09-07（含 09-08 rev） | 策略1立项：四格、收盘 ATR 向上脉冲、L≈10y、W≤40、简单粘性、三本账 |
| 2026-09-09 | 标准 ATR（TR）平行账；六 overlay；脉冲 TR>ATR∧Δ>0 |
| 2026-09-10 | 建仓 L<80；L/W 近 3y；三本账独立、空仓不开反向 |
| 2026-09-10 / 09-11 | 2×ATR 粘性、累计 2 次越线回 range；W→70 |
| 2026-09-11 | L1/L3；cover 价下+vol上；stop 抑制；W 缺可 coil；脉冲上下进 daily |
| 2026-09-13 | hold 仅 `down` |
| 2026-09-14 | hold 70/60；脉冲三级；`vol_state`；粘性跟代码记累计（脚注 cells-current「连续」漂移） |

不收录：chart cursor/drag、detail UI polish（非契约）、成交量柱等。

## 5. CURRENT.md

- 正文结构对齐 cells-current（四格、L 谓词、脉冲、status、settings、叙事表）。  
- 文首：派生快照、最后同步日、真源链接、维护说明。  
- **故意差：** `price_state` / `vol_state` 粘性退出写「同段累计满 2 次越过 2×ATR 带（不必连续；未越线日不清零）」；脚注说明 cells-current 写「连续两日」与代码不符，本次不改真源。  
- 其余与 cells-current / settings.json 对齐。

## 6. 日后同步清单

1. 确认属策略级或策略展示契约。  
2. CHANGELOG 末尾追加当日条 + 链 spec。  
3. 刷新 CURRENT（冲突处跟代码并脚注）。  
4. 可选另开任务修 cells-current / 代码漂移——本流程不强制。

## 7. 自检

- [x] 无 TBD；grilling 表完整  
- [x] 明确派生、不抢真源、不改 README/代码  
- [x] 粘性以代码为准已写明  
- [x] 回填日期与收录边界清晰  
