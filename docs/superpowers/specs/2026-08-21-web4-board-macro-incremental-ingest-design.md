# Web4 Board — 宏观 raw 增量拉取（delta）

**日期:** 2026-08-21  
**状态:** 已确认（grill-me 收敛）；实现计划见 `docs/superpowers/plans/2026-08-21-web4-board-macro-incremental-ingest.md`  
**仓库路径:** `web4_project/web4_board`  
**前置:** `docs/superpowers/specs/2026-08-20-web4-board-macro-tabs-design.md`（宏观 v1 Ingest）  
**运行环境:** conda `web4_vi`

本文件把宏观刷新从「每次全量 `backfill_years`」改为**默认增量拉 raw**。不改写前置 spec 正文；冲突处以本 delta 为准。展示口径、tab、API 只读形状、锁与 status 文件路径不变。

## 1. 目标与非目标

### 1.1 目标

1. 日常 `POST /api/macro/refresh` 与 `python -m jobs.macro_refresh` **默认按系列增量**拉外网，再 upsert parquet。
2. 起点按该系列本地 `last_date` + **频次感知 overlap**；空 parquet 仍全量 `backfill_years`。
3. 增量时空结果**不误触发**后续 fallback（与全量「空表试下一个源」区分）。
4. 本机 CLI 提供 `--force-full` 逃生口；HTTP **不**暴露 force full。
5. 每次成功 ingest 后仍 `rebuild_all_macro_cache`（增量省外网，不省本地重建）。

成功标准：

- 已有 macro parquet 时，FRED 请求的 `observation_start`（及等价日起点）落在 `last_date - overlap` 附近，而非 `today - backfill_years`。
- 空目录首次刷新仍能拉满 `backfill_years` 并写出 cache。
- 增量下 FRED 成功返回空表时，不打 Treasury/BLS/BEA；parquet 与上次一致。
- `python -m jobs.macro_refresh --force-full` 行为等价于今天的全量窗 + 空表继续 fallback。
- 锁 / `macro_refresh_status.json` / 管理员鉴权 / 阿里云只读路径不变。

### 1.2 非目标

- 不改指标清单、transform、前端、宏观 API 只读 schema。
- 不把宏观刷新绑进 `asia_refresh` / `us_refresh`。
- 不为 weekly/monthly/quarterly overlap 新增 `settings.json` 键（daily 继续读现有 `ingest_overlap_days`）。
- 不做「只重建变更 indicator」的增量 cache。
- 不给 `POST /api/macro/refresh` 增加 `force_full` body 字段。

### 1.3 相对前置 spec 的覆盖

| 前置约定 | 本 delta |
|---|---|
| 每次拉数 `observation_start = today - backfill_years` | **有数据则增量**；空表 / `--force-full` 才全量 |
| fallback：空表试下一个 provider | **仅空本地或 force_full**；增量成功空表则结束该 series |
| CLI 无全量开关 | **`--force-full`**；HTTP 永远增量 |
| cache 每次全量重建 | **保持** |

## 2. 增量起点

### 2.1 每系列独立

对 `config/macro.json` 的每条 `raw_series`：

1. 读 `data/parquet/macro/raw/{series_id}.parquet` 的最大 `date`（`last_date`）。
2. 若无文件或空表，或 `force_full=True` → `start = today - backfill_years`（与现 `_observation_start` 一致）。
3. 否则 `start = max(last_date - overlap(frequency), today - backfill_years)`。

频次取自已有字段 `raw_series.frequency`（`daily` / `weekly` / `monthly` / `quarterly`）。

### 2.2 Overlap

| frequency | overlap | 来源 |
|---|---|---|
| `daily` | `settings.ingest_overlap_days`（默认 5） | 现有 settings |
| `weekly` | 28 天 | 代码常量 |
| `monthly` | 93 天（约 3 个月） | 代码常量 |
| `quarterly` | 400 天（约 5 个季） | 代码常量 |

未知 frequency：按 `monthly` 处理（更宽 overlap，偏安全）。不新增配置键；以后要调再开 settings。

实现建议：在 `storage/macro_store.py`（或紧邻 macro ingest 的小函数）提供 `macro_incremental_start(series_id, data_dir, *, force_full, frequency, settings) -> str`，语义对齐行情侧 `storage.parquet_store.incremental_start`，但 overlap 按 frequency 分支。

## 3. Provider 传参

| provider | 增量如何约束 |
|---|---|
| `fred` | `observation_start = start`（API 与 CSV 过滤均已支持） |
| `yahoo` | 传入同一 `start` |
| `bls` | `start_year = year(start)`，`end_year = 今年` |
| `treasury` | `years = [start_year … 今年]` |
| `bea` / `census` | 仅当 fallback 链走到时调用；BEA 仍可整表返回，靠 upsert 按 date 合并 |

`years_back` / 全量年列表仅用于 `force_full` 或空表路径（保持现有 `_year_list(backfill_years)` 行为）。

## 4. Fallback 与空结果

### 4.1 增量（默认；HTTP 与无 flag 的 CLI）

对单个 `raw_series` 的 fallback 列表：

- provider **抛错** → 记 warning，试下一个。
- provider **成功返回空 DataFrame** → **结束该 series**，不打后续 fallback，不写 parquet（本地保持原样）。
- provider 成功非空 → `upsert_macro_series`，结束该 series。

### 4.2 全量（空本地，或 CLI `--force-full`）

保持现行语义：空表继续下一个 fallback；成功非空则 upsert 并返回。

### 4.3 整次刷新

单条 series 失败不中止整次任务（与前置一致）。结束后仍 `rebuild_all_macro_cache` + `maybe_auto_sync`（本机 ingest 开启时）。

## 5. 入口与 API

| 入口 | 行为 |
|---|---|
| `POST /api/macro/refresh` | 始终增量（无 body 字段）；锁 / 409 / status 不变 |
| `python -m jobs.macro_refresh` | 默认增量 |
| `python -m jobs.macro_refresh --force-full` | 全部 series 全量窗 + 全量 fallback 语义 |

不改 `GET /api/macro/refresh/status` 字段。进度回调仍可按 series 计数。

阿里云 `WEB4_BOARD_REFRESH_INGEST=0`：仍只重建 cache，不拉外网（与现网一致）。

## 6. 文档与测试

- README：宏观刷新默认增量；全量用 `--force-full`；HTTP「刷新宏观」始终增量。
- 测试重点（实现计划细化）：
  - 已有 parquet 时 `macro_incremental_start` 落在 `last - overlap`，且不低于全量地板。
  - 空表 / `force_full` → 全量起点。
  - 增量 + 主源成功空表 → 不调用后续 provider；parquet mtime/内容不变。
  - 增量 + 主源抛错 → 调用下一个 fallback。
  - BLS/Treasury 收到的年窗与日起点的年份一致。

## 7. grilling 纪要

| # | 结论 |
|---|---|
| Q1 | 频次感知 overlap（非单纯复用行情 5 日） |
| Q2 | 仅 CLI `--force-full`；HTTP 永远增量 |
| Q3 | daily=`ingest_overlap_days`；weekly=28；monthly=93；quarterly=400 |
| Q4 | 年源 `start_year = year(增量 start)` |
| Q5 | 仍每次 `rebuild_all_macro_cache` |
| Q6 | 增量成功空表不 fallback；抛错才换源 |
| Q7 | overlap 非常量 settings 键（daily 除外） |
| Q8 | CLI `--force-full` |
| Q9 | 本 delta spec 落盘 |

## 8. 实现触及面（预告）

| 区域 | 变更 |
|---|---|
| `storage/macro_store.py` | `last_macro_date` / `macro_incremental_start`（或等价） |
| `ingest/macro_orchestrator.py` | 每系列算 start；增量空表短路；`force_full` 参数下传 |
| `jobs/macro_refresh.py` | `argparse --force-full` |
| `api/macro_refresh_service.py` | 调用默认 `force_full=False`（若签名变化） |
| `tests/` | 起点、fallback 短路、年窗 |
| `README.md` | 增量说明 |

不改前端、不改 macro 只读路由契约。
