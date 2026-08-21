# Web4 Board — 前端 chrome 抛光（chip / 图标题 / 浮窗 / 增长总览）

**日期:** 2026-08-21  
**状态:** 已确认  
**仓库路径:** `web4_project/web4_board`  
**前置:** `2026-08-21-web4-board-ui-polish-design.md`  
**运行环境:** conda `web4_vi`

本文件是摘要区压缩之后的 **展示抛光 delta**：统一子 tab 高度与居中、去掉多余提示、把轴说明收进图内、修复摘要浮窗裁切与增长柱图标签不全。不改全局字体/色板，不改 ingest / cache 主链路。

## 1. 目标

1. 情绪市场 chip 与利率/通胀族 chip：**等高、文案水平垂直居中**；允许换行完整显示名称，避免有的一行有的两行显得参差。
2. 利率（及同类有子 tab 的宏观页）：去掉「点击表格行查看走势」类冗余提示。
3. 宏观折线图：图名称与单位**居中**展示（如「10Y与TIPS」「长端 · 10年期美债收益率 (%)」）。
4. 情绪主图等：轴说明（左轴 vol / 右轴涨跌幅等）**放进图内**，不再单独露在标题下；其它有同类 hint 的图对齐。
5. 数据摘要柱图：鼠标浮窗不得溢出卡片外；数值格式化可读。
6. 增长页最新值对比：每条序列的 Y 轴标签与柱均可见，不得只显示一条标签。

## 2. 非目标

- 不换 Inter 以外的全局字体栈、不引入紫蓝 AI 渐变或大面积纹理。
- 不改 chip 业务语义（仍只显示名称）。
- 不改宏观 / 波动率数据 API 与 cache。
- 不为浮窗做自定义 DOM portal（优先 ECharts `confine`）。

## 3. 设计要点

### 3.1 Chip 网格

- `.summary-strip` 加宽 `minmax`（约 11–12rem），保证多数市场名单行可读。
- `.summary-chip`：flex 居中、统一 `min-height`；名称 `text-align: center`，允许最多两行换行且两端对齐观感一致。
- 利率族短名（10Y与TIPS 等）同样居中。

### 3.2 去掉 selectRow 提示

- `renderMacroTable` 中删除 `<p class="muted select-hint">…</p>`。
- i18n 键可保留，避免其它引用断裂。

### 3.3 图标题与单位居中

- `.family-chart-block .split-title` 与宏观 focus 标题：居中。
- `paintLineChart` 增加可选 `unit`，写入 Y 轴 `name`；HTML 标题仍含单位文案以便扫读。

### 3.4 提示收进图内

- 去掉 `detail.chartMainHint`、`detail.chartMarginHint` 的独立 `<p>`。
- 主图：用 ECharts `title.subtext`（或轴 name）展示原 hint。
- 融资图：同样用图内 subtext / 图例表达亢奋线含义。

### 3.5 摘要浮窗

- 所有 overview 柱图 tooltip：`confine: true`，`valueFormatter` / formatter 用固定小数。
- `.split-chart` 保持 overflow 策略时，浮窗不得被顶栏裁切（必要时略增 grid.top）。

### 3.6 增长总览高度

- `paintMacroOverviewChart`：按类别数计算最小高度（或与 `sizeSplitChartToTable` 取 max），保证每条标签可见。
- 负值柱 `borderRadius` 按方向调整。

## 4. 改动面

| 区域 | 文件 |
|---|---|
| chip / 标题居中 / overflow | `web/styles.css` |
| hint 内嵌、浮窗、增长高度、折线单位 | `web/app.js` |
| 文案键可不动或仅补图内用键 | `web/i18n/*.json`（优先复用现有 hint 键） |

## 5. 验收

- [ ] 七个市场 chip 等高居中，换行美观。
- [ ] 利率三族 chip 文案居中；无「点击表格行…」。
- [ ] 利率/增长等折线图标题与单位居中。
- [ ] 情绪主图无图外轴说明段；说明在图内。
- [ ] 摘要浮窗不溢出卡片；数值非超长浮点。
- [ ] 增长最新值对比每条序列均有标签与柱。
