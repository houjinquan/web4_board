# Web4 Board — 利率摘要 7 行 / 字体层级 / 通胀同比文案 / overlay 右对齐（delta）

**日期:** 2026-08-25  
**状态:** 已确认（grill-me）  
**仓库路径:** `web4_project/web4_board`  
**前置:** `docs/superpowers/specs/2026-08-24-web4-board-mobile-typography-design.md`

## 1. 目标

1. **利率 · 数据摘要**：上方「最新值对比」柱图 + 右侧表改为固定 **7 行**（短标签）；下方 3 个 family 子 tab **不变**。
2. **字体层级**：总览/宏观表体不得压过摘要 chip 名；统一压一层，形成 总标题 > 主 tab > chip 值 ≥ 表体 ≈ chip 名 > 控件。
3. **通胀文案**：仅通胀 tab，图题与表头标明「（同比）」，不污染利率等 tab。
4. **情绪详情图**：指标/overlay 下拉在无 range pills 时仍贴右，与主图下拉同侧对齐。

## 2. 非目标

- **不**新建通胀 family / 子 tab（CPIAUCSL 已是 CPI 族 `cpi_sa`，raw=`cpiaucsl`）。
- **不**改利率下方 chips（仍为 `us_yields` / `us_10y3m` / `us_10y2y`）。
- **不**把利率摘要改成「一点一行单序列详情」。
- **不**换全局字体族 / 色板；不做无关重构。

## 3. 利率摘要 7 行

### 3.1 顺序与跳转

| # | `series_id` | 短标签（zh-CN） | `family_id`（点表行） |
|---|---|---|---|
| 1 | `us_3m` | 3M | `us_10y3m` |
| 2 | `us_2y` | 2Y | `us_10y2y` |
| 3 | `us_10y` | 10Y | `us_yields` |
| 4 | `us_10y3m` | 10Y−3M | `us_10y3m` |
| 5 | `us_10y2y` | 10Y−2Y | `us_10y2y` |
| 6 | `us_tips_10y` | 10Y TIPS | `us_yields` |
| 7 | `us_breakeven_10y` | 盈亏平衡通胀 | `us_yields` |

- 柱图与表共用这 7 行；数值仍取各序列 `latest` / `previous` / `as_of`。
- 点表行：沿用现有 `selectSeries(family_id, series_id)`，滚到族内对应图。
- 下方 chips：仍按 family 渲染，**不**改为 7 chip。

### 3.2 后端

- 废弃「`summary_as_charts` 展开 + 其余族 primary」凑利率 `summary_rows` 的逻辑作为唯一来源。
- 改为**显式有序** `series_id` 列表生成 `_rates_summary_rows`（列表可写在 `macro.json` 或 `build_macro_cache` 常量；推荐 config，便于单测断言顺序）。
- `us_yields.summary_as_charts` 可保留给其它用途，但**不得**再驱动摘要行集合/顺序。
- 每行仍带 `id` / `family_id` / `series_id` / `unit` / `latest` / `previous` / `as_of` / `source` / `missing`。

### 3.3 前端短标签

- 新增 i18n（五语）如 `macro.summaryShort.<series_id>`。
- `summaryRowLabel`：利率 `summary_rows` 优先短标签；其它 tab 不变。
- 长名 `macro.indicators.*` 保留给图例/详情。

**短标签参考（en）：** `3M` / `2Y` / `10Y` / `10Y−3M` / `10Y−2Y` / `10Y TIPS` / `Breakeven infl.`  
（ja/ko/zh-TW 语义对齐；利差用 Unicode 减号 `−` 与现有文案一致。）

## 4. 字体层级

相对现值：

| 元素 | 现约 | 目标 |
|---|---|---|
| `.stats td` / 表体 | 0.88rem | **0.74rem**（≤ chip 名） |
| `.stats th` | 0.75rem | 保持 |
| `.summary-chip-name` | 0.76 / 手机 0.72 | 保持 |
| `.summary-chip-val` | 0.92rem | **0.84rem**（摘要锚点，略大于表体） |
| `.panel-title` / `.board-tab` / `.header h1` | 上版已调 | 保持 |

作用面：情绪总览表与各宏观摘要表（`.macro-table.stats` / `.stats`），桌面与手机同一套 rem。

验收：同屏下表体字号 **≤** chip 名；chip 值略大于表体，且明显小于详情主数字。

## 5. 通胀「（同比）」文案

仅 `tab === "inflation"`：

| 用途 | 新键（示例） | zh-CN |
|---|---|---|
| 柱图标题 | `macro.chartLatestYoy` | 最新值对比（同比） |
| 表头最新值 | `macro.colLatestYoy` | 最新值（同比） |
| 表头前值 | `macro.colPreviousYoy` | 前值（同比） |

- 共用键 `chartLatest` / `colLatest` / `colPrevious` **不改**，避免利率/就业/增长表头被污染。
- 五语同步；en 示例：`Latest values (YoY)` / `Latest (YoY)` / `Previous (YoY)`。

## 6. Overlay 下拉右对齐

- `.chart-toolbar` 内 overlay 控件（`select.overlay-select` / `.toolbar-overlay`）设 `margin-left: auto`。
- 主图有 range pills 时下拉仍在右侧；仅 overlay 的 K 线图 toolbar 下拉不再贴左。
- 不新增第二/三图的 range pills。

## 7. 测试与缓存

- 更新 `test_build_macro_cache`：`summary_rows` 长度 7、顺序与上表一致。
- 更新 `test_macro_api`：首行不再假定为 `us_breakeven_10y`（改为 `us_3m` 或只断言集合/顺序）。
- 改 cache 生成逻辑后需重建宏观 summary（本机 `macro_refresh` / 读 parquet 重建即可）；**不**要求新拉 FRED（序列均已存在）。

## 8. 验收清单

- [ ] 利率摘要柱图+表为 7 行短标签，顺序正确；点行跳到正确 family 并滚到对应序列图。
- [ ] 利率下方仍为 3 个 family chip。
- [ ] 情绪/宏观表体字号肉眼小于或等于 chip 名；手机同屏不再「表大于 chip」。
- [ ] 通胀页图题/表头带「（同比）」；利率等页表头无「同比」。
- [ ] `#/m/us_spx_vix` 指标 K 线与 VIX K 线的 overlay 下拉贴右，与主图下拉对齐。
- [ ] 通胀子 tab 集合与 CPIAUCSL 相关 UI **无新增**。
