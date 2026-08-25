# Web4 Board — 手机子 tab / 字体层级 / 6M 默认 / 移除分窗统计（delta）

**日期:** 2026-08-24  
**状态:** 已确认  
**仓库路径:** `web4_project/web4_board`  
**前置:** `docs/superpowers/specs/2026-08-21-web4-board-ui-polish-design.md`

## 1. 目标

1. **手机端子 tab 不再挡内容**：≤768px 取消子 tab sticky；市场 chip 始终单行横向滑动（避免窄屏 grid 折成 7 行竖排）。
2. **字体层级修正**：总标题 > 主 tab > 详情主数字 > 子 tab chip > 右上控件。
3. **默认 6M 自动出图**：切换市场重置为 6M；range pills 只绑图表工具条；渲染后 resize 图表。
4. **移除分区间统计表**：前端不再渲染 `stats-wrap`；后端 `stats_by_window` 保留。

## 2. 非目标

- 不换全局字体族 / 色板
- 不改 ingest / API
- 宏观 tab 除共用子 tab 样式外不做结构性改版

## 3. 手机子 tab

| 断点 | 行为 |
|---|---|
| ≤768px | `.sticky-subtabs` 改为 `position: static`，去掉 backdrop |
| ≤768px | `.subtab-equal-row` 用 `grid-auto-columns: max-content` + 内容宽 chip，单行横向滚动（**禁止** `1fr` 等分挤屏导致竖排一字） |
| >768px | `.market-subtabs` 等宽铺满（`1fr` + `min-width: 100%`） |

桌面端可保留 sticky，但 chip 高度压缩为单行。

## 3b. 折线图图例分界（主图 + margin）

- 共用 `fitLegendRowWithHint`：按图宽估算换行，动态设 `grid.top`，图例始终在绘图区上方。
- 若将超过约 2 行：先把图例字号从 12 收到 ≥9，再按实际高度留白。
- `resize` / 详情图表 `resizeDetailCharts` 后重算；换语言走整页重绘即可。

## 4. 字体层级（相对现值）

| 元素 | 调整 |
|---|---|
| `.header h1` | 1.15rem → 1.35rem，font-weight 700 |
| `.board-tab` | 0.9rem → 0.92rem，font-weight 600 |
| `.summary-chip-name` | 0.84rem → 0.76rem，font-weight 500 |
| 右上控件 | 统一 0.8rem |
| `.detail-top .big` | 保持 3.15rem 为数据锚点 |

## 5. 默认 6M

- `routeTo` 切换 `#/m/{id}` 时 `selectedRange = "6M"`。
- `bindRangePills` 仅绑定 `.chart-toolbar .range-pills button[data-range]`。
- `loadSeries` 完成后双帧 `resize` 主图与 K 线图。

## 6. 分窗统计

- 删除 `marketDetailChartsHtml` 内 `stats-wrap` 块。
- 删除 `renderStatsTable` 与 `STAT_WINDOWS` 常量。
- 详情顺序：标题 → KPI 区 → 图表。

## 7. 验收

- 手机下滑时子 tab 不固定，图表/KPI 不被遮挡。
- 子 tab 单行横滑，不再竖排 7 块；≤768 为内容宽，桌面仍等宽。
- 手机主折线 / margin 图例不压线，与绘图区有清晰上沿分界；旋转或换语言后仍成立。
- 点任意市场 chip，6M 主图无需手选 range 即显示。
- 详情页无「分区间统计」大表。
