# Web4 Board — 标的 OHLC 缺测修复与成交量入库

**日期:** 2026-09-10  
**状态:** 已确认（grill-me 2026-09-10）；实现计划见 `docs/superpowers/plans/2026-09-10-web4-board-ohlc-volume-repair.md`  

**仓库路径:** `web4_project/web4_board`  
**运行环境:** conda `web4_vi`

背景：部分市场对（如 `hk_hscei_vhscei` 国企指数）存在「仅有收盘、缺 open/high/low」的坏行；日常增量若用 close-only 覆盖同日，会把已有 OHLC 冲成空。成交量（标的）此前未入库。本 spec 覆盖审计、修复、字段级合并、volume 尽力入库，以及日常更新防回退。

## 1. 目标与非目标

### 1.1 目标

1. **审计** 7 对行情 parquet：统计标的缺 OHLC 的坏行数量、区间与样例日期。
2. **修复** parquet（全窗重拉 + 字段级合并）并 **rebuild** JSON cache；全量 vs 定点由人工根据审计结果选择（定点实现上等同全窗重拉 + 合并，不删库）。
3. Schema 增加可选 `underlying_volume`；各 ingest 同源尽力拉取；缺失为 `NA`，不阻断。
4. **日常更新**：禁止用更残缺字段覆盖更完整字段；overlap 内再出现标的坏行则该对自动升一次 backfill。
5. 验收：全历史标的 OHLC 覆盖率 ≥ 99%；**近 1Y = 100%**；volume 覆盖率只报告。

### 1.2 非目标

- 波动率指数（`vol_*`）缺 OHLC 不算缺陷，不强制补齐（QVIX 等源常为 close-only）。
- 宏观序列、融资比 overlay。
- 成交量 UI / 副图量柱。
- 本轮自动 sync 阿里云（修完本机后由操作者手动 sync）。
- 删 parquet 后重拉（`--wipe` 不在本轮范围）。

## 2. 已锁定决策（grilling）

| 主题 | 选择 |
|------|------|
| 重建范围 | parquet + cache 都更新；先审计再决定全量或定点 |
| 缺陷定义 | 仅 **标的** 缺 open/high/low 任一；vol close-only 正常 |
| 成交量 | 只存 `underlying_volume`；尽力而为；不进 UI |
| 冲突写入 | 字段级合并；禁止残缺覆盖完整；close 允许新值覆盖 |
| 定点实现 | 不删库；对该对 `mode=backfill` 全窗重拉再合并 |
| 审计输出 | 每对坏行数/占比/最早最晚坏日 + 最多 20 个样例日期 |
| 全量/定点谁定 | 人工看报告后决定（脚本不自动开全量） |
| overlap 自愈 | 完整度合并 + overlap 内标的坏行 → 自动 backfill；`needs_ohlc_backfill` 改为只看标的 &lt;80% |
| 入口 | `jobs.audit_ohlc` + `jobs.repair_ohlc [--market\|--all]` |
| sync | 本轮不自动 sync |
| 边界 | 只动 7 对行情链路 |

## 3. 缺陷与覆盖率定义

### 3.1 坏行

对某 `market_id` 的一行，若 `underlying_close` 非空，且 `underlying_open` / `underlying_high` / `underlying_low` **任一**为空（`NA`/缺失列），则记为坏行。

不检查 `vol_open/high/low`。

### 3.2 覆盖率

\[
\text{OHLC 覆盖率} =
\frac{\text{标的 close 非空且 O/H/L 均非空的行数}}{\text{标的 close 非空的行数}}
\]

- **全历史**：≥ 99%  
- **近 1Y**：日历上最近 365 天内有 close 的行，覆盖率 = **100%**  
- **volume 覆盖率**：close 非空行中 `underlying_volume` 非空且 &gt; 0 的比例；只打印，不作为失败条件（0 与空均视为无有效量）。

`ohlc_row_coverage(df, "underlying")` 继续用于审计与验收。  
`needs_ohlc_backfill` **改为只看标的**（覆盖率 &lt; 80% 才升级 backfill），不再因 vol close-only 强制全量——与「vol 缺 OHLC 不算缺陷」一致。自动升 backfill 的另一条件见 §6.2（overlap 内标的坏行）；两者为 **或**。

## 4. 审计 CLI

```text
python -m jobs.audit_ohlc
python -m jobs.audit_ohlc --market hk_hscei_vhscei
```

输出（stdout，人类可读；可选顺带写 `data/cache/ohlc_audit.json` 便于复查）：

| 字段 | 含义 |
|------|------|
| market_id | 市场对 id |
| rows / bad_rows / bad_pct | 总行、坏行、占比 |
| bad_first / bad_last | 最早/最晚坏日期 |
| bad_samples | 最多 20 个坏日期 |
| ohlc_coverage / ohlc_coverage_1y | 全历史 / 近 1Y |
| volume_coverage | 有效成交量覆盖率 |

退出码：能完成扫描为 0；读 parquet 失败为非 0。审计 **不** 因覆盖率不达标而失败（验收在 repair 后另判）。

## 5. 存储：volume 与字段级合并

### 5.1 Schema

在 `storage/parquet_store.py`：

- 保留 `REQUIRED_COLUMNS`：`date`, `underlying_close`, `vol_close`, `source`
- `OPTIONAL_OHLC` 不变（含 vol OHLC）
- 新增可选列 **`underlying_volume`**（数值；无则 `NA`）
- `_ensure_ohlc`（或并列 `_ensure_optional_columns`）保证读/写时该列存在

JSON cache / 前端本轮 **不** 必暴露 volume；`metrics/series.py` 可不改，除非后续产品要画量。

### 5.2 字段级合并（替换当前 `keep="last"` 整行覆盖）

对同一 `date`，`existing` 与 `incoming` 合并规则：

| 字段 | 规则 |
|------|------|
| `underlying_open/high/low` | 旧非空且新空 → 保留旧；新非空 → 用新；都空 → 空 |
| `vol_open/high/low` | 同上（顺带保护，即使不强制补 vol OHLC） |
| `underlying_volume` | 同上；「有效」优先于空/0 时：若旧有效（非空且 ≠0）且新无效 → 保留旧；若新有效 → 用新 |
| `underlying_close` / `vol_close` | **新非空则用新**（允许行情修正）；新空则保留旧 |
| `source` | 若 incoming 写入了该日任一字段的最终值（含 close 被新值替换，或 O/H/L/volume 被新非空补上），则该日 `source` = incoming 的 `source`；若该日完全未采纳 incoming 任何字段，则保留旧 `source` |

禁止：用「缺 O/H/L 的行」把已有完整 O/H/L 整行换成残缺行。字段级规则自然满足「禁止残缺覆盖完整」。

`upsert_bars` 是唯一写入口；refresh / repair / backfill 全部走它。

## 6. 修复与日常更新

### 6.1 修复 CLI

```text
python -m jobs.repair_ohlc --all
python -m jobs.repair_ohlc --market hk_hscei_vhscei
```

对每个目标 market：

1. `refresh_market(..., mode="backfill")`（或等价：全窗 `fetch` → `upsert_bars` 字段级合并）
2. `rebuild_market_cache` + 最后 `rebuild_summary`
3. **不** 调用 `maybe_auto_sync`

「定点」与「全量」在实现上相同（全窗重拉 + 合并）；差别仅在操作者根据审计选择修哪些 `--market` 或 `--all`。不提供删库。

### 6.2 日常 refresh

- Ingest 拉标的 OHLC 时 **同源** 取 volume（Yahoo / iFinD / AKShare ETF 等）；源无则列缺失/`NA`，不换源硬要量，也不因无量失败。
- 写入一律字段级合并。
- 增量成功后：若本次 overlap 窗口内（或 upsert 后近 `ingest_overlap_days` 内）仍存在标的坏行 → 对该 market **再跑一次** `mode=backfill`（同一 refresh 调用内升级，避免残缺沉淀）。
- `needs_ohlc_backfill`（标的 OHLC &lt; 80%）与「overlap 内标的坏行」为 **或** 关系，满足其一即升 backfill。

### 6.3 Ingest 注意

- 禁止在「已有非空标的 OHLC 历史」的路径上，用 close-only fallback **单独** 作为唯一写入源而不走合并——合并已托底，但仍应优先 OHLC 接口（如 `fetch_yahoo_ohlc` / pair），避免无意义的残缺拉取。
- iFinD：已请求的 volume 指示字段应写入 `underlying_volume`，不再丢弃。
- AKShare ETF：有成交量列则映射；QVIX 仍可不写 volume。
- Investing 波动率路径：不负责标的 volume。

## 7. 验收

Repair / backfill 后对 7 对（或所修子集）：

1. 再跑 `audit_ohlc`：全历史覆盖率 ≥ 99%；近 1Y = 100%。  
2. volume 覆盖率打印备查。  
3. 人工抽查：`hk_hscei_vhscei` 在审计曾列出的坏日（如 `2026-06-27`）——若源可补则 O/H/L 非空；若源仍不可得，审计应仍列出并在修复日志中标明，且不得把近 1Y 验收降级为「忽略」（近 1Y 必须 100%，源不可得则需换源或记为阻塞项）。  
4. Cache：对应 `data/cache/markets/{id}.json` 已重建；前端 K 线 tooltip 不再对已修复日显示 `—`（在源已补齐的前提下）。  
5. Sync：本机确认后由操作者手动执行既有 sync 流程。

## 8. 测试要点

- `upsert_bars`：旧行完整 OHLC + 新行 close-only → 旧 O/H/L 保留，close 可更新。  
- 旧行缺 high + 新行有 high → 补上 high。  
- 旧有有效 volume + 新为 NA/0 → 保留旧 volume。  
- `audit_ohlc` 对人造坏行计数与样例正确。  
- overlap 内人造坏行触发 backfill 升级（可用 mock fetch）。  
- 回归：既有 OHLC backfill / refresh 测试适配新合并语义。

## 9. 文档与运维

- README 简短补充：审计/修复命令、volume 字段、字段级合并、本机修复后需手动 sync。  
- 不改阿里云 ingest 开关语义：`INGEST=0` 仍只 rebuild cache，不能修 parquet。

## 10. 实现顺序（摘要）

1. `parquet_store`：volume 列 + 字段级合并 + 单测  
2. ingest 出口补 `underlying_volume`  
3. `jobs.audit_ohlc`  
4. refresh：overlap 坏行 → backfill  
5. `jobs.repair_ohlc`  
6. 本机跑审计 → repair → 再审计验收  
7. README；操作者手动 sync  

详细任务拆解留给 implementation plan。
