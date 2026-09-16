# Web4 Board — `short_slaughter` 脉冲地板 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 抬高 `short_slaughter` 入口：排除价/vol 向上脉冲最高档恰好都为 1 的日子；其余 8 格仍同一叙事与动作。

**Architecture:** `_classify_narratives` 用嵌套 l1/l2/l3 布尔推出 `price_up_max` / `vol_up_max`，屠宰场谓词改为「两边 ≥1 且非 (1,1) 且非 suppress」。测试先锁 (1,1) 失败与 (2,1)/(1,2) 成功。

**Tech Stack:** Python 3.11（conda `web4_vi`）、pytest、pandas。

## Global Constraints

- 规格真源：`docs/superpowers/specs/2026-09-16-web4-board-short-slaughter-pulse-floor-design.md`
- **仅**使用 conda `web4_vi`：`conda run -n web4_vi python -m pytest …`
- 不拆叙事、不加强度字段、不改动作表 / 互斥 / settings
- 改脉冲消费后须 rebuild market cache（本任务不自动 rebuild）

---

### Task 1: Docs 对齐

**Files:**
- Create: `docs/superpowers/specs/2026-09-16-web4-board-short-slaughter-pulse-floor-design.md`
- Modify: `docs/strategy_change_log/CURRENT.md`, `CHANGELOG.md`
- Modify: `docs/superpowers/specs/2026-09-15-web4-board-strategy1-narratives-design.md`（屠宰场谓词行指向 09-16）
- Modify: `README.md`（策略1 谓词一行）

- [x] **Step 1:** 写入/刷新上述文档与本 plan
- [x] **Step 2:** 确认 CURRENT 真源列表含 09-16 spec

---

### Task 2: 失败测试 → 实现 → 通过

**Files:**
- Modify: `tests/test_strategy1.py`（`_classify` 助手传 l2/l3；新增屠宰场地板测）
- Modify: `metrics/strategy1.py`（`_pulse_up_max` + `_classify_narratives` 签名与调用点）

- [x] **Step 1:** 写测：`(1,1)` → 非 `short_slaughter`；`(2,1)` / `(1,2)` / `(2,2)` → `short_slaughter`；suppress 仍挡
- [x] **Step 2:** `conda run -n web4_vi python -m pytest tests/test_strategy1.py -k slaughter -v` 确认新测失败
- [x] **Step 3:** 实现最高档与谓词；扩展 classify 入参
- [x] **Step 4:** 全量 `conda run -n web4_vi python -m pytest tests/test_strategy1.py -v` 通过
