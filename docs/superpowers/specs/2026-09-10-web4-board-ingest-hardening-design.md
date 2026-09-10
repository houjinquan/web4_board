# Web4 Board — 行情 Ingest 硬化（delta）

**日期:** 2026-09-10  
**状态:** 已确认（评审建议 → 计划）  
**实现计划:** `docs/superpowers/plans/2026-09-10-web4-board-ingest-hardening.md`  
**前置:** `docs/superpowers/specs/2026-09-10-web4-board-ohlc-volume-repair-design.md`

## 目标

硬化全量/增量策略，降低误触 20Y 全量与脏行残留风险。

## 决策

1. 每次 `refresh_market` 成功后 `drop_underlying_bad_rows`。  
2. overlap 坏行 → `heal`（默认 `ohlc_heal_lookback_days=90`）；覆盖率 &lt;80% → 仍 20Y `backfill`。  
3. 健康历史上禁止 Yahoo close-only fallback 写入。  
4. 增加 `underlying_source` / `vol_source`；`source` 为展示合成串。  
5. 刷新后审计：WARNING，默认不 fail。  
6. `repair_ohlc --sync` 可选；默认不 sync。  
7. vol ffill 标记本轮不做。

## 非目标

- 宏观 ingest 硬化  
- 成交量 UI  
- 改策略 / 前端脚注布局（可继续用合成 `source`）
