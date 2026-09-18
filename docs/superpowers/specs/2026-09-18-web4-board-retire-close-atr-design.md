# Web4 Board — 收盘 ATR 账退役、标准 ATR 正名归并

**日期:** 2026-09-18  
**状态:** 已落地（须 rebuild market cache；烟测见 `data/backtest/retire_close_atr_*`）  
**仓库:** `web4_project/web4_board`  
**前置:** `docs/superpowers/specs/2026-09-09-web4-board-strategy1-standard-atr-design.md`（历史保留，不改写）  
**运行环境:** conda `web4_vi`

不改写前置与其它历史 spec 正文。叙事、Donchian、粘性、L·W、破沿武装、`ls_reverse_*`、脉冲倍数均沿用现行真源。冲突处以本 delta 为准。部署后必须 **rebuild market cache**。

## 1. 目标与非目标

### 1.1 目标

1. **全面弃用收盘 ATR 账**：计算、缓存、API、前端、回测、单测中的 close 平行账与收盘 ATR 副图一并删除。
2. **只保留标准 ATR（TR）**：脉冲 / sticky / top 五日涨幅等一律用 TR 账公式（与现行 `atr_kind="tr"` 一致）。
3. **正名归并**：`strategy1_ls|long|short` = 现标准账；删除 `*_a` token（无别名、无语义翻牌兼容期）。
4. **防静默错账**：未 rebuild 的旧 cache 不得把昔日 close blob 当成新正名 LS/OL/OS 返回。

成功标准见 §6。

### 1.2 非目标

- 不改六叙事谓词、互斥序、动作表、破沿武装、反手 settings 默认。
- 不改 Donchian N、2×ATR 粘性、热身、脉冲倍数 `PULSE_ATR_MULT`、`TOP_MOVE_*`。
- 不改写历史 spec 正文（含 2026-09-09 双账设计）。
- 不引入 Wilder RMA；不改 ATR 窗口是否含当日（仍止于 t−1）。
- 不做 close→tr 的 API 别名或迁移期双写。

## 2. 已锁定决策（grilling）

| 主题 | 选择 |
|------|------|
| 收盘账 | 全面弃用（策略 / 缓存 / 前后端） |
| Overlay | 正名 `strategy1_ls\|long\|short` = 现 TR；`*_a` 删除、无别名 |
| 计算面 | 连根拔：无 `atr_kind`；删 `close_atr` 与收盘脉冲；响应无 `atr_close` / `price_close_atr` / `vol_close_atr` |
| 回测 | 只跑 tr（矩阵维度去掉 `atr_kind`） |
| 展示 | 五语言去 `-A`；副图只留标准 ATR（+ 既有 rv 等） |
| 缓存 / 会话 | schema 标记强制 rebuild；`*_a` 与 `atr_close` 会话丢弃 → overlay `strategy1_ls`、subplot `atr` |
| 叙事等 | 一字不改 |
| 文档 | 历史 spec 不改；落地时 `CURRENT.md` + `CHANGELOG.md` 记「收盘账退役、正名归并」 |
| 验收 | 契约单测 + 只-tr 回测烟测对齐删账前标准账 |

## 3. 计算与数据契约

### 3.1 `compute_strategy1`

- 签名去掉 `atr_kind`；内部永远走现行 TR 路径（`true_atr` + `_tr_pulse_pair` + sticky 的 tr 破沿）。
- 删除：`close_atr`、`_close_pulse_pair`、一切 `atr_kind == "close"` 分支。
- `daily` 不再输出 `price_close_atr` / `vol_close_atr`；保留现行 `price_atr` / `vol_atr`（标准 ATR）及脉冲分级字段。
- 模块/配置文案中「收盘 ATR」表述改为标准 ATR（不影响 settings 键名）。

### 3.2 Series / cache blob

现行每个 range 同时有：

| 键 | 现行含义 |
|----|----------|
| `strategy1` | 收盘账三本 |
| `strategy1_tr` | 标准账三本 |
| `atr` | 标准 ATR |
| `atr_close` | 收盘 ATR |

目标：

| 键 | 目标含义 |
|----|----------|
| `strategy1` | **唯一**策略1 blob = 现 `strategy1_tr` 内容 |
| `strategy1_tr` | **删除**（不再写入） |
| `atr` | 标准 ATR（不变） |
| `atr_close` | **删除** |

`build_series_payload` / `rebuild_market_cache` 只算一次 `compute_strategy1`，写入 `strategy1`。

### 3.3 防静默错账（schema 标记）

旧 cache 的 `strategy1` 仍是收盘账。正名归并后若直接读旧文件，会把 close 当成新 LS——禁止。

约定：

- 每个 market cache 根对象增加（或刷新）字段：`strategy1_ledger: "tr"`（字符串字面锁定）。
- `GET .../series`（及任何消费 `strategy1` blob 的读路径）：若缺该字段或值 ≠ `"tr"` → **4xx**（建议 409），`detail` 明确要求 rebuild；不得降级返回旧 `strategy1` close 数据。
- 新 `write_market_cache` / rebuild 路径必须写入该字段。
- 不要求自动后台 rebuild；文档与 README 写明合入后须 rebuild。

（实现可选用整数 `cache_schema_version` 等价方案，但读路径语义必须与上相同。）

### 3.4 API overlay 映射

| token | 行为 |
|-------|------|
| `strategy1_ls` / `long` / `short` | 读 `series.strategy1` 对应 book |
| `strategy1_*_a` | **无效**（与未知 token 一样忽略；不映射） |

`SeriesResponse` 去掉 `atr_close` 字段。

## 4. 前端

- Overlay 下拉：仅 LS / OL / OS 三项（顺序：无 → 背离 → LS → OL → OS）；删除全部 `*_a` option 与 i18n 键依赖（`overlayStrategy1*A` 可删）。
- 展示名：五语言保持 `策略1-LS` / `OL` / `OS`（无 `-A`）。
- 副图：删除 `atr_close` option；`SUBPLOT_IDS` 不含之；默认仍 `atr`。
- Tooltip / 图例：删除收盘 ATR 脉冲文案路径（`pulseClose*` / `legendCloseAtr` 等）；只留标准 ATR（TR）文案。
- `restoreSessionUi`：
  - overlay ∈ `{strategy1_ls_a, strategy1_long_a, strategy1_short_a}` → **`strategy1_ls`**
  - `selectedSubplot === "atr_close"` → **`atr`**
  - 其它合法正名（含旧会话里的 `strategy1_ls`）保留；rebuild 后其语义即为标准账（正名归并，不额外弹窗）。

## 5. 回测与导出

- `ATR_KINDS` 删除；runner / excel 列不再出现 `close|…` / 「收盘账」。
- 矩阵：市场 × `short|long|ls|ls_rev_all`（策略维不变），**无** atr 维。
- CLI 帮助文案去掉 close/tr 双账描述。

## 6. 验收（成功标准）

### 6.1 契约

- 相关单测改绿：无 `atr_kind`/`close_atr`/`atr_close`/`*_a`/`strategy1_tr` 断言残留（测试改为只覆盖 TR 正名）。
- API：`overlays=strategy1_ls_a` 不得选出 A 账；`atr_close` 不在 JSON schema/响应。
- 前端：下拉三项；副图无收盘 ATR；会话恢复符合 §4。
- 未带 `strategy1_ledger: "tr"` 的旧 cache → series 读失败（§3.3），不得静默出 close 信号。

### 6.2 回测烟测

- Rebuild 后跑只-tr 矩阵。
- 与**删账前**标准账（原 `atr_kind=tr` / `*_a`）关键指标对齐（总收益 / 年化 / 夏普 / MDD 等；允许浮点容差由实现计划写明）。
- 文档可记产物目录（本地 gitignore 即可）。

### 6.3 文档落地（合入时）

- `docs/strategy_change_log/CURRENT.md`：去掉「close/tr 两套账」表述；脉冲表只留标准账；注明正名三 overlay。
- `CHANGELOG.md` 当日条：「收盘账退役、正名归并」+ 指向本 spec。
- `README.md` 中双账 / `-A` / `atr_close` 描述同步删改。

## 7. 不变

- 叙事互斥与动作表、破沿武装、`ls_reverse_*` 默认
- 成交假设（次日开盘、fee_bps）
- 副图默认标准 ATR、与 overlay 不强制互切
- parquet / ingest schema

## 8. 实现触点（指引，非计划拆步）

- `metrics/strategy1.py`、`metrics/series.py`、`metrics/build_cache.py`
- `api/routes.py`、`api/schemas.py`
- `backtest/config.py`、`runner.py`、`export_excel.py`、`__main__.py`
- `web/js/risk.js`、`state.js`、i18n 五包
- `tests/test_strategy1.py`、`test_series.py`、`test_api_routes.py`、`test_i18n.py`、`test_backtest_runner.py` 等
- `README.md`、`docs/strategy_change_log/*`

## 9. 风险

| 风险 | 缓解 |
|------|------|
| 旧 cache 正名下仍出 close 信号 | §3.3 `strategy1_ledger` 硬拒绝 |
| 书签 / 会话仍带 `*_a` | 前端回落 `strategy1_ls`；API 忽略无效 token |
| 回测列布局变更导致对照脚本碎 | 烟测以「对齐旧 tr 列」为准，不保留 close 列兼容 |
