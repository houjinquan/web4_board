# Strategy Package Align (`strategy/`) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把 board 的 `P_V_LINK` 模块从 `metrics/p_v_link.py` 硬切迁到 `strategy/p_v_link.py`，与 option 的 `strategy/` 阅读约定对齐；并补 option README 精简目录树与活文档路径。

**Architecture:** 纯包路径搬迁，零策略语义变更。Board 新建空 `strategy` 包并 `git mv` 模块；全仓硬切 `metrics.p_v_link` → `strategy.p_v_link`（不留 shim）。`options_cache.web4_option_path` 仍会暂时卸掉 board 的 `strategy.*` 以加载 option；几何必须在 context 外用顶层绑定的 board 符号计算。Option 代码布局不动，只加 README 地图。

**Tech Stack:** Python 3.11+、pytest；board 用 `conda run -n web4_vi`；两仓独立 git。

## Global Constraints

- 规格真源：`web4_board/docs/superpowers/specs/2026-09-24-strategy-package-align-design.md`
- **纯搬迁**：不得改叙事谓词、几何门、PCR、成交、settings 键、cache/API/UI schema
- **硬切**：`metrics/` 下不留 `p_v_link` re-export / stub / `ImportError` 提示文件
- **path 注入**：禁止在 `web4_option_path` context **内** `import strategy.p_v_link`；`attach_p_v_link_geometry` 必须在 `with` 之外调用
- 文档：活文档全改路径；历史仅 rename design + plan **文首一行**；不改正文里的旧路径
- 测试：保留 `tests/test_p_v_link.py` 文件名，只改 import
- `web4_board` 与 `web4_option` 为**两个独立 git 仓库**；commit 在对应仓库执行；**用户未明确要求 commit 时可跳过 commit 步骤**，但仍写出便于日后提交
- Board 测试：在 `web4_board` 根 `conda run -n web4_vi python -m pytest …`
- Option 测试：在 `web4_option` 根 `python -m pytest …`（或项目惯用解释器）

---

## File Structure

```text
web4_board/
  strategy/__init__.py                         # NEW（最小 docstring）
  strategy/p_v_link.py                         # MOVE from metrics/p_v_link.py（内容不变）
  metrics/p_v_link.py                          # DELETE via git mv（不留 shim）
  metrics/series.py                            # MOD: import → strategy.p_v_link
  metrics/options_cache.py                     # MOD: board 绑定 import + web4_option_path docstring
  backtest/runner.py                           # MOD: import
  tests/test_p_v_link.py                       # MOD: import only
  README.md                                    # MOD: 目录树 + 入口表路径；架构示意可加 strategy/
  docs/strategy_change_log/CURRENT.md          # MOD: 真源第 1 条路径
  docs/strategy_change_log/CHANGELOG.md        # MOD: 真源行 + 末尾追加 2026-09-24 布局条
  docs/superpowers/specs/2026-09-24-strategy-rename-design.md   # MOD: 文首一行注记
  docs/superpowers/plans/2026-09-24-strategy-rename.md          # MOD: 文首一行注记
  docs/superpowers/specs/2026-09-24-strategy-package-align-design.md  # MOD: 状态→已落地/实现中

web4_option/
  README.md                                    # MOD: 精简目录树
  docs/strategy_change_log/CHANGELOG.md        # MOD: 追加一句 board 几何路径迁至 strategy/（对称留痕）
```

**不改：** `settings.json`、API、web/js、i18n、option `strategy/`/`patterns/` 代码、cache JSON schema。

---

### Task 1: Board — 迁模块 + 硬切 import + path 加固

**Files:**
- Create: `web4_board/strategy/__init__.py`
- Move: `web4_board/metrics/p_v_link.py` → `web4_board/strategy/p_v_link.py`
- Modify: `web4_board/tests/test_p_v_link.py`（import）
- Modify: `web4_board/metrics/series.py:11`
- Modify: `web4_board/backtest/runner.py:16`
- Modify: `web4_board/metrics/options_cache.py:21` 与 `web4_option_path` docstring（约 116–117 行）

**Interfaces:**
- Consumes: 现有 `compute_p_v_link` / `slice_p_v_link` / `true_atr` / `donchian_upper_lower` 等（签名不变）
- Produces: 包路径 `strategy.p_v_link`；`options_cache` 顶层绑定名仍可供 `attach_p_v_link_geometry` 使用

- [ ] **Step 1: 先改测试 import（预期失败）**

在 `web4_board/tests/test_p_v_link.py` 把：

```python
from metrics.p_v_link import (
```

改为：

```python
from strategy.p_v_link import (
```

（其余导入符号列表不变。）

- [ ] **Step 2: 跑测试确认失败**

Run（在 `web4_board` 根）:

```bash
conda run -n web4_vi python -m pytest tests/test_p_v_link.py -q --tb=line
```

Expected: FAIL，`ModuleNotFoundError: No module named 'strategy'`（或 `strategy.p_v_link`）。

- [ ] **Step 3: 创建包并移动模块**

```bash
cd web4_board
mkdir strategy
```

写 `strategy/__init__.py`：

```python
"""Board strategy entrypoints (P_V_LINK)."""
```

然后：

```bash
git mv metrics/p_v_link.py strategy/p_v_link.py
```

若工作区未跟踪可用 `Move-Item` / `mv` 等价，但最终不得在 `metrics/` 留下 `p_v_link.py`。

- [ ] **Step 4: 更新生产 import**

`metrics/series.py`：

```python
from strategy.p_v_link import compute_p_v_link, slice_p_v_link, true_atr
```

`backtest/runner.py`：

```python
from strategy.p_v_link import compute_p_v_link
```

`metrics/options_cache.py` — **替换**原第 21 行 `from metrics.p_v_link import …` 为顶层绑定（Q8=B）：

```python
import strategy.p_v_link as board_p_v_link

compute_p_v_link = board_p_v_link.compute_p_v_link
donchian_upper_lower = board_p_v_link.donchian_upper_lower
true_atr = board_p_v_link.true_atr
```

将 `web4_option_path` 的 docstring 改为（或等价中文）：

```python
@contextmanager
def web4_option_path(option_root: Path) -> Iterator[None]:
    """Prefer web4_option packages over board same-named top-level packages.

    While active, ``strategy`` resolves to *option*'s package (see
    ``_OPTION_PKG_PREFIXES``). Board P_V_LINK must be imported and bound
    *before* entering this context (e.g. ``board_p_v_link`` above);
    never ``import strategy.p_v_link`` inside the ``with`` block.
    ``attach_p_v_link_geometry`` must run outside this context.
    """
```

确认 `build_ticker_cache` 仍是：先 `attach_p_v_link_geometry(...)`，再 `with web4_option_path(...):` 内 `from strategy.p_option_link_v1/v2 import ...`。**不要**调整该顺序。

- [ ] **Step 5: 跑相关测试（应通过）**

```bash
conda run -n web4_vi python -m pytest tests/test_p_v_link.py tests/test_backtest_runner.py tests/test_options_cache_p_option_link.py tests/test_series.py -q
```

Expected: PASS（全部绿）。

- [ ] **Step 6: 残留扫描（代码侧）**

```bash
rg "metrics\.p_v_link|metrics/p_v_link" --glob "*.py" .
```

Expected: 无匹配。

- [ ] **Step 7: Commit（board；用户未要求则可跳过）**

```bash
git add strategy/ metrics/series.py metrics/options_cache.py backtest/runner.py tests/test_p_v_link.py
git status   # 确认 metrics/p_v_link.py 已不存在（renamed）
git commit -m "$(cat <<'EOF'
refactor: move P_V_LINK module to strategy package

Align board strategy home with web4_option under strategy/; hard-cut
imports and document web4_option_path collision with board strategy.
EOF
)"
```

（Windows PowerShell 无 HEREDOC 时可用等价多行 `git commit -m`。）

---

### Task 2: Board — 活文档 + rename 文首注记

**Files:**
- Modify: `web4_board/README.md`（目录树约 112–121；入口表约 375；可选架构示意约 21 行附近）
- Modify: `web4_board/docs/strategy_change_log/CURRENT.md:11`
- Modify: `web4_board/docs/strategy_change_log/CHANGELOG.md:4` 与文件末尾
- Modify: `web4_board/docs/superpowers/specs/2026-09-24-strategy-rename-design.md`（文首）
- Modify: `web4_board/docs/superpowers/plans/2026-09-24-strategy-rename.md`（文首）
- Modify: `web4_board/docs/superpowers/specs/2026-09-24-strategy-package-align-design.md`（状态行）

**Interfaces:**
- Consumes: Task 1 落地路径 `strategy/p_v_link.py`
- Produces: 读者从 README/CURRENT 能找到策略入口

- [ ] **Step 1: 更新 README 目录树**

在 `## 目录说明` 中：

1. 从 `metrics/` 子树**删除** `│   └── p_v_link.py …` 行。
2. 在 `metrics/` 块之后（或 `backtest/` 之前）插入：

```text
├── strategy/            P_V_LINK 策略入口（与 web4_option/strategy 对齐）
│   └── p_v_link.py      六叙事 + short/long/ls 仓位
```

3. 将入口表中：

```text
| `metrics/p_v_link.py` 或 `config/settings.json` → `p_v_link` …
```

改为：

```text
| `strategy/p_v_link.py` 或 `config/settings.json` → `p_v_link` …
```

4. （推荐）项目架构 ASCII 流程中，在 `metrics/` 行旁或下方加一行示意 `strategy/`（P_V_LINK），避免仍暗示策略在 metrics。

- [ ] **Step 2: 更新 CURRENT / CHANGELOG**

`CURRENT.md` 真源第 1 条：

```markdown
1. `strategy/p_v_link.py`（叙事分类、脉冲分级、`price_state` / `vol_state`、`_sticky_states`、转移表、破沿武装 ops）
```

`CHANGELOG.md` 顶部真源行：

```markdown
**真源优先级:** `strategy/p_v_link.py` + `config/settings.json` → `docs/superpowers/specs/` → 本文件。
```

在已有 `## 2026-09-24` 节**末尾追加**一条（不要新开冲突日期节若已有；可同节续写）：

```markdown
- **布局对齐（纯搬迁）：** `metrics/p_v_link.py` → `strategy/p_v_link.py`；语义不变。见 `docs/superpowers/specs/2026-09-24-strategy-package-align-design.md`。
```

若希望独立小节，用 `## 2026-09-24（strategy 包对齐）` 亦可。

- [ ] **Step 3: rename 历史两份文首注记**

在 `docs/superpowers/specs/2026-09-24-strategy-rename-design.md` 标题后、首个 `**日期：**` 之前或紧接状态行下插入：

```markdown
> **路径注记（2026-09-24）：** 文中 `metrics/p_v_link.py` 已迁至 `strategy/p_v_link.py`。见 `docs/superpowers/specs/2026-09-24-strategy-package-align-design.md`。正文旧路径不改。
```

在 `docs/superpowers/plans/2026-09-24-strategy-rename.md` 标题后、`> **For agentic workers:**` 之前或紧后插入同样一行（路径相对 plan 文件相同）。

- [ ] **Step 4: 更新 package-align design 状态**

将 `2026-09-24-strategy-package-align-design.md` 状态改为：

```markdown
**状态：** 已落地（grilling 已确认；实现计划：`docs/superpowers/plans/2026-09-24-strategy-package-align.md`）
```

（若实现尚未 commit，可先写「实现中」，全部验收后再改「已落地」。）

- [ ] **Step 5: 文档残留扫描**

```bash
rg "metrics\.p_v_link|metrics/p_v_link" --glob "!docs/superpowers/**" --glob "!.superpowers/**" .
```

Expected: 无匹配（`docs/superpowers/**` 内 rename 正文可仍含旧路径；文首须有注记）。

- [ ] **Step 6: Commit（board；可跳过）**

```bash
git add README.md docs/strategy_change_log/CURRENT.md docs/strategy_change_log/CHANGELOG.md \
  docs/superpowers/specs/2026-09-24-strategy-rename-design.md \
  docs/superpowers/plans/2026-09-24-strategy-rename.md \
  docs/superpowers/specs/2026-09-24-strategy-package-align-design.md \
  docs/superpowers/plans/2026-09-24-strategy-package-align.md
git commit -m "$(cat <<'EOF'
docs: point P_V_LINK source path to strategy/

Update CURRENT/CHANGELOG/README and banner the rename docs after the
package move.
EOF
)"
```

---

### Task 3: Option — README 精简目录树 + CHANGELOG 对称一句

**Files:**
- Modify: `web4_option/README.md`（在「数据来源」或 Setup **之前**插入新节）
- Modify: `web4_option/docs/strategy_change_log/CHANGELOG.md`（末尾 `## 2026-09-24` 追加）

**Interfaces:**
- Consumes: board 已迁至 `strategy/p_v_link.py`（几何仍由 `compute_p_v_link` 提供）
- Produces: option README 上「策略在哪」与 board 同构指向 `strategy/`

- [ ] **Step 1: 插入精简目录树**

在 `web4_option/README.md` 开篇要点之后、「## 数据来源」之前插入新节 `## 目录说明（阅读地图）`，内容包含：

```text
web4_option/
├── strategy/                 策略入口与合成（P_OPTION_LINK_V1/V2、signals、出场）
├── patterns/                 形态检测器（panic / distribution / compression / …）
├── features/                 特征工程（bars → 派生列）
├── ingest/                   数据更新 CLI（`python -m ingest update`）
├── config/                   全局形态 / 出场 Profile / 回测 JSON
└── docs/strategy_change_log/ 现行快照 CURRENT + 变动日志 CHANGELOG
```

并加一句：期权页 UI 与 `data/cache/options/` 在兄弟仓 `web4_board`（`jobs.options_cache_rebuild` 写几何供 V2）。布局对齐真源链到 board 的 `2026-09-24-strategy-package-align-design.md`。

实现时注意 markdown fence 嵌套：目录树用单独 ` ```text ` 块，前后说明用普通段落，避免 fence 破版。

- [ ] **Step 2: CHANGELOG 追加**

在 `## 2026-09-24` 末尾追加：

```markdown
- **布局对齐（文档）：** 兄弟仓 board 几何模块 `metrics/p_v_link.py` → `strategy/p_v_link.py`；本仓 `strategy/` 不变。见 [`strategy-package-align design`](../../web4_board/docs/superpowers/specs/2026-09-24-strategy-package-align-design.md)。
```

- [ ] **Step 3: 冒烟测试（可选，无代码逻辑变更）**

```bash
cd web4_option
python -m pytest tests/test_signals.py -q
```

Expected: PASS。

- [ ] **Step 4: Commit（option；可跳过）**

```bash
git add README.md docs/strategy_change_log/CHANGELOG.md
git commit -m "$(cat <<'EOF'
docs: add concise package map aligned with board strategy/

Note board P_V_LINK path move to strategy/ for cross-repo readers.
EOF
)"
```

---

### Task 4: 总验收

**Files:** 无新文件；核对 Task 1–3 产物。

- [ ] **Step 1: Board 全套验收命令**

```bash
cd web4_board
conda run -n web4_vi python -m pytest tests/test_p_v_link.py tests/test_backtest_runner.py tests/test_options_cache_p_option_link.py tests/test_series.py -q
rg "metrics\.p_v_link|metrics/p_v_link" --glob "*.py" .
rg "metrics\.p_v_link|metrics/p_v_link" --glob "!docs/superpowers/**" --glob "!.superpowers/**" .
Test-Path metrics/p_v_link.py   # 预期 False
Test-Path strategy/p_v_link.py  # 预期 True
```

Expected: pytest 全绿；两处 `rg` 无代码/活文档命中；`metrics/p_v_link.py` 不存在。

- [ ] **Step 2: 人工核对**

- Board README：`strategy/p_v_link.py` 在目录树；metrics 下无该文件行。
- Option README：含精简目录树且含 `strategy/` / `patterns/`。
- rename design + plan：文首有路径注记。
- `options_cache.py`：存在 `board_p_v_link` 绑定；`web4_option_path` docstring 含禁止 context 内 import board 策略。

- [ ] **Step 3: 将 package-align design 标为已落地**（若尚未改）

---

## Spec coverage（self-review）

| Spec 要求 | Task |
|-----------|------|
| `git mv` → `strategy/p_v_link.py` + `__init__.py` | T1 |
| 硬切 import（series/options_cache/runner/tests） | T1 |
| `options_cache` 绑定 + docstring | T1 |
| README / CURRENT / CHANGELOG（board） | T2 |
| rename design+plan 文首注记 | T2 |
| Option README 精简树 | T3 |
| Option CHANGELOG 对称一句 | T3 |
| 验收命令 | T1 Step5–6、T4 |
| 非目标（不拆 monolith、不动 jobs/features、不消 path-swap） | 全计划未包含 |

**Placeholder scan:** 无 TBD/TODO；具体 diff 与命令已写出。

**Type consistency:** 仍导出 `compute_p_v_link` 等原名；仅包前缀变更。
