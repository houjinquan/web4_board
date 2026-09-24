# 策略包目录对齐：`strategy/`（纯搬迁）

**日期：** 2026-09-24  
**状态：** 已落地（grilling 已确认；实现计划：`docs/superpowers/plans/2026-09-24-strategy-package-align.md`）  
**范围：**

- `web4_board` — `metrics/p_v_link.py` → `strategy/p_v_link.py`；import / 活文档 / 测试；`options_cache` path 注入小加固
- `web4_option` — `README.md` 补精简目录树；不改策略代码布局（已是 `strategy/`）
- 两边现行 `docs/strategy_change_log/` 路径与 CHANGELOG 留痕；board 侧 rename 历史 docs 文首注记

**真源优先级（落地后）：** 本 spec + 实现代码；冲突时以代码与本文件为准。策略**语义不变**；本轮只改包路径与阅读地图。

**关联：**

- 命名真源：`docs/superpowers/specs/2026-09-24-strategy-rename-design.md`（模块曾落在 `metrics/`；本轮再迁至 `strategy/`）
- Board 快照：`docs/strategy_change_log/CURRENT.md`
- Option 快照：`web4_option/docs/strategy_change_log/CURRENT.md`

---

## 问题

1. Board 策略入口在 `metrics/`，与分位/RV/cache 构建混放；Option 策略在 `strategy/`（检测器在 `patterns/`）。跨仓阅读时「策略在哪」答案不一致。
2. 扫描还发现其它布局错位（`jobs` vs `ingest` CLI、`features` vs `metrics`、同名包 path-swap 等）；本轮**不**一并改造，只记 backlog。

## 目标

1. 两边策略入口的阅读约定统一为顶层 **`strategy/`**。
2. Board：`git mv`（或等价）`metrics/p_v_link.py` → `strategy/p_v_link.py`；全仓硬切 import。
3. Option：`README` 增加精简目录树，标清 `strategy/` / `patterns/` / `features/` / `ingest/` / `config/` / `docs/strategy_change_log/`。
4. 活文档与测试路径同步；rename 历史两份 docs 文首加一行路径注记。
5. **零语义变更**（叙事、几何、PCR、回测、cache schema 均不变）。

## 非目标

- 拆分 `p_v_link` 单体为 `patterns/`（仿 option 三层）
- 搬迁 `options_cache.py` / `build_cache.py` / 指标模块出 `metrics/`
- 统一 `jobs/` vs `ingest` / `report` CLI，或消除 `web4_option_path` 同名包注入
- 重命名 `features` ↔ `metrics`、改 data 布局、加 option `api/`/`web/`
- 全文改写更早的 strategy1 specs/plans 正文（仅 rename 两份文首注记）
- 抽取跨仓共享库包

---

## 已锁定决策（grilling）

| # | 主题 | 选择 |
|---|------|------|
| Q1 | 共享策略包名 | **A** 两边都用 `strategy/` |
| Q2 | Board `metrics/` 搬迁范围 | **A** 只搬 `p_v_link.py`（+ 测试/文档引用） |
| Q3 | 本轮工作范围 | **B** 策略包对齐 + option README 精简树 + 测试/文档路径同步 |
| Q4 | 旧 `metrics.p_v_link` | **A** 硬切；不留 re-export / stub |
| Q5 | 文档范围 | **B** 活文档 + 旧 specs/plans **文首一行** |
| Q6 | Option README 树 | **A** 精简阅读地图（非全量树） |
| Q7 | 测试文件 | **A** 保留 `tests/test_p_v_link.py`，只改 import |
| Q8 | 同名 `strategy` + path 注入 | **B** 保持机制 + 纪律 + 小加固（顶层绑定 / 注释约束） |
| Q9 | 文首注记覆盖面 | **A** 仅 `2026-09-24-strategy-rename-design.md` + `2026-09-24-strategy-rename.md` |
| Q10 | strategy_change_log | **A** CURRENT 真源路径更新 + CHANGELOG 追加「纯搬迁」一条 |
| Q11 | 交付 | **A** 本 spec → 你确认 → 再实现 |

---

## 落地形状

### Board

| 项 | 动作 |
|----|------|
| 模块 | `metrics/p_v_link.py` → `strategy/p_v_link.py` |
| 包 | 新增 `strategy/__init__.py`（可空或最小 docstring；不强制 re-export） |
| Import | `metrics.p_v_link` → `strategy.p_v_link`（至少：`metrics/series.py`、`metrics/options_cache.py`、`backtest/runner.py`、`tests/test_p_v_link.py`） |
| 硬切 | `metrics/` 下**不留** `p_v_link` shim |
| `options_cache` | 顶层 `import strategy.p_v_link as …`（或等价明确绑定）；`attach_p_v_link_geometry` 仍在 `web4_option_path` **之外**调用；更新 `web4_option_path` docstring：board/option 共用 `strategy` 名，**禁止**在 context 内再 import board 策略 |
| README | 目录树：`p_v_link` 从 `metrics/` 挪到 `strategy/`；入口表路径同步 |
| CURRENT | 真源第 1 条改为 `strategy/p_v_link.py` |
| CHANGELOG | 追加：布局迁至 `strategy/`，语义不变 |
| 历史注记 | rename design + plan 文首各加一行：`metrics/p_v_link.py` 已迁至 `strategy/p_v_link.py`（见本 spec） |

### Option

| 项 | 动作 |
|----|------|
| 代码 | **不改** `strategy/` / `patterns/` |
| README | 在适节（建议「项目架构」或 Setup 前）增加精简目录树，职责一行：`strategy/`、`patterns/`、`features/`、`ingest/`、`config/`、`docs/strategy_change_log/`（可附一句：UI/options cache 在兄弟仓 `web4_board`） |
| CURRENT / CHANGELOG | 若未写死 `metrics/p_v_link` 路径则可不动；若 CHANGELOG 需与 board 对称，可追加一句「board 几何模块路径迁至 `strategy/p_v_link`」（可选，实现时按是否出现旧路径决定） |

### 设置 / cache / UI

- `settings.json` → `p_v_link`、overlay 键、API/cache schema、JS/i18n：**不改**（仅 Python 包路径变）。

---

## 验收

```text
# board
conda run -n web4_vi pytest tests/test_p_v_link.py tests/test_backtest_runner.py tests/test_options_cache_p_option_link.py tests/test_series.py -q
# 确认无残留
rg "metrics\.p_v_link|metrics/p_v_link" --glob "!docs/superpowers/**" --glob "!.superpowers/**"
# 历史两份应有文首注记；正文可仍含旧路径

# option
# README 含精简目录树；pytest 冒烟（无代码改动则可选）
pytest tests/test_signals.py -q
```

人工：打开两边 README，「策略在哪」均指向 `strategy/`。

---

## 明确延期（backlog，本轮不修）

| 严重度 | 项 |
|--------|-----|
| high | Board `p_v_link` 单体 vs option `patterns`+`strategy` 分层 |
| high | `metrics/`（指标）vs `features/`（特征）包名 |
| high | `jobs/` CLI vs option `ingest`/`report`（option 无 `jobs/`） |
| high | 同名顶层包 + `web4_option_path` sys.path 交换（本轮仅加固注释/绑定） |
| high | 跨仓耦合不对称（进程内 import vs 子进程 rebuild） |
| medium | option `scripts/` 与 `ingest` 重叠、`report/` 入口、README 全量树、测试命名、data 形态、历史 strategy1 文件名等 |
| low | pytest.ini、`.env`、storage 名词、backtest config 文件位置 |

---

## 实现顺序（确认本 spec 后）

1. Board：`strategy/` 包 + `git mv` + import 硬切 + `options_cache` 加固  
2. Board：README / CURRENT / CHANGELOG + rename 两份文首注记  
3. Option：README 精简目录树（+ 按需 CHANGELOG 一句）  
4. 跑验收命令  

两仓独立 git 仓库：分别提交；**不**在本 grilling 会话自动 commit，除非你明确要求。
