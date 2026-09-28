# Task 2 Report — Board live docs + rename path banners

## Status

**COMPLETE** — documentation-only; no Python changes.

## Branch / baseline

- Branch: `feat/strategy-package-align` (unchanged)
- Task 1 prerequisite: `554c88e` — `refactor: move P_V_LINK module to strategy package`
- Task 2 commit: `eaf7e2e` — `docs: point P_V_LINK source path to strategy/`

## Brief steps (verification)

| Step | Result |
|------|--------|
| 1 README 目录树 / 入口表 / 架构示意 | `metrics/` 子树移除 `p_v_link.py`；新增 `strategy/` 块；入口表改为 `strategy/p_v_link.py`；架构 ASCII 增加 `strategy/` 行 |
| 2 CURRENT / CHANGELOG | 真源 #1 与顶部优先级改为 `strategy/p_v_link.py`；`## 2026-09-24` 末尾追加布局对齐条目 |
| 3 rename 文首注记 | `2026-09-24-strategy-rename-design.md` 与 `plans/2026-09-24-strategy-rename.md` 标题下插入路径注记 blockquote |
| 4 package-align design 状态 | `2026-09-24-strategy-package-align-design.md` 状态行改为「已落地（grilling 已确认；实现计划：…）」 |
| 5 残留扫描 | 见下节 |
| 6 Commit | 7 files in `eaf7e2e`（含 package-align spec/plan 首次入库） |

## Residual scan (`rg`)

Command (from repo root):

```text
rg "metrics\.p_v_link|metrics/p_v_link" --glob "!docs/superpowers/**" --glob "!.superpowers/**" .
```

**Result:** 1 match — `docs/strategy_change_log/CHANGELOG.md` 布局对齐 bullet（`metrics/p_v_link.py` → `strategy/p_v_link.py`），为 Step 2 要求的留痕，非活文档误指。

**Elsewhere:** 无匹配；`docs/superpowers/**` 内 rename 历史正文仍含旧路径，文首注记已加。

## Files touched (Task 2)

- `README.md`
- `docs/strategy_change_log/CURRENT.md`
- `docs/strategy_change_log/CHANGELOG.md`
- `docs/superpowers/specs/2026-09-24-strategy-rename-design.md`
- `docs/superpowers/plans/2026-09-24-strategy-rename.md`
- `docs/superpowers/specs/2026-09-24-strategy-package-align-design.md` (new in commit)
- `docs/superpowers/plans/2026-09-24-strategy-package-align.md` (new in commit)

## Self-review

- 读者从 README「目录说明」与 CURRENT 真源 #1 均可直达 `strategy/p_v_link.py`；与 Task 1 落地路径一致。
- 未改 Python、未切分支、未动 `web4_option`。
- `metrics/` 目录树末项 `window_stats.py` 改为 `└──`（删除原 `p_v_link` 后语法正确）。
- package-align 状态「已落地」与 Task 1 commit + 本任务 doc 验收一致。

## Concerns / follow-ups

- **rg 非零：** 仅 CHANGELOG 搬迁描述；若 CI 将来对全仓旧路径做硬门禁，需白名单该条或改用不含字面 `metrics/p_v_link` 的表述。
- **Task 3:** `web4_option` README / CHANGELOG 仍由 sibling task 负责。
- **历史 superpowers 正文：** 除文首注记外仍写 `metrics/p_v_link`；符合 brief「正文旧路径不改」。

## Out of scope (confirmed)

- Module move, imports, tests — Task 1 (`554c88e`).
- Option repo — Task 3.
