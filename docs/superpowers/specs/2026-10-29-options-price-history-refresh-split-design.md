# Options price / history refresh split — design

**Date:** 2026-10-29  
**Status:** Confirmed (grill)

## Problem

「刷新期权」把 Yahoo 价格（快）与 OAS 历史（慢）捆在同一 job。一键刷新会被慢源拖死，失败文案与「最近一次刷新（波动率）」并排时语义混乱。期权详情页也没有单标的重试入口。

## Decision summary

| Topic | Choice |
|-------|--------|
| Split | **Prices** = Yahoo OHLC → main parquet → board options cache. **History** = OAS Daily → `oas_daily` parquet only. |
| Menu | Replace「刷新期权」with「刷新期权价格」+「刷新期权历史」 |
| Combined / tab | Prices only |
| Status / locks | Independent; parallel allowed |
| Stamps | `options_prices` + `options_history`; migrate old `options` → `options_prices` only |
| API | `POST /api/options/refresh/prices` + `/history` (+ status/cancel/last each); remove old `/api/options/refresh` |
| Failure | Hard fail per job; multi-ticker partial → `done_with_errors` |
| Single ticker | Detail page ↻ 价格 / ↻ 历史; writes last; does **not** stamp |
| Abort | Cancels only current `refreshFamily` |
| Last panels | Vol last (retitle 波动率) + options prices last + options history last; no combined last |

## Non-goals

- Per-ticker stamps
- Merging OAS into main parquet
- Changing Yahoo/OAS fetch implementations beyond orchestration / failure reporting
