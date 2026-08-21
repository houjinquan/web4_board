# Web4 Board — 前端摘要区压缩与展示抛光（delta）

**日期:** 2026-08-21  
**状态:** 已确认（grill-me 收敛）；实现计划见 `docs/superpowers/plans/2026-08-21-web4-board-ui-polish.md`  
**仓库路径:** `web4_project/web4_board`  
**前置:** `docs/superpowers/specs/2026-08-21-web4-board-ui-optimize-design.md`（宏观族视图 v1）  
**运行环境:** conda `web4_vi`

本文件是上一轮 UI 优化之上的 **修正包**：压缩 overview 占比、简化子 tab、修正折叠/分位/就业量级，并补齐增长 tab 的美国实际 GDP 同比。不改写前置 spec 正文；冲突处以本 delta 为准。

## 1. 目标与非目标

### 1.1 目标

1. 五 tab 左图右表 overview **整体高度压到约当前的 60–70%**（柱图高度 + 表行高/字号 + split 区内边距）。
2. 子 tab（chip）**只显示名称**；去掉第二行数值/分位/变动；名称字号约现名行的 90–95%，chip 变矮。适用于情绪市场 chip 与利率/通胀族 chip。
3. 「折叠」改为折叠 **整块摘要（图+表）**；文案改为「折叠摘要 / 展开摘要」；折叠后只留标题行 + 按钮。
4. 折叠状态：换主 tab / 改 hash 再进板时 **重置为展开**；停在当前页内保持到再点或离开。不写 localStorage。
5. 修复情绪页「分位概览」5Y/10Y：**点击无响应 / 柱与表不更新**。控件仍留在图标题旁（整块折叠时随 overview 一起消失）。
6. 利率族 `us_10y1y`（10Y−1Y）：配置 `ui_hidden: true`，前端不渲染 chip / 总览行 / 详情图；计算与配置保留。
7. 就业摘要柱图改为 **并排两图**：左「千人」（NFP、初请），右「%」（失业率）。初请在 **transform/cache 统一 ÷1000**，表与柱同口径。
8. 增长 tab **置顶**加入美国实际 GDP 同比（`GDPC1` 本地算 YoY）；config → ingest/cache → API → 表+时序图 → 五语言 i18n 全链路。
9. 轻量抛光：`tabular-nums`、表行 hover 更明确、折叠态标题行间距微调；不动全局字体/色板。

成功标准：

- 五 tab overview 明显更矮；折叠后表不再拉满成「宽表独占一行」。
- chip 单行名称，无第二行 meta。
- 5Y ↔ 10Y 切换后柱图与表「分位」列同步变化（在 `vol_percentile_5y` 有值时）。
- 利率页看不到 10Y−1Y；配置与计算代码仍在。
- 就业左图两根千人柱可比；右图失业率独立可读。
- 增长 tab 第一行/第一张图为实际 GDP 同比。
- 五语言 i18n 键对齐。

### 1.2 非目标

- 不全局换字体、色板、纹理或大改版。
- 不恢复 chip 第二行；不把 5Y/10Y 挪到标题行。
- 不删除 `us_10y1y` 的 config / compute 路径。
- 不为折叠状态做 localStorage。
- 不改波动率 7 对市场的 ingest 主链路（仅修前端分位切换与既有 `vol_percentile_5y` 消费）。
- 不新增 GDP 环比折年（QoQ SAAR）序列（本包只要 YoY）。

### 1.3 相对前置 spec 的覆盖

| 前置约定 | 本 delta |
|---|---|
| chip 两行：名称 + `主值 · 分位/变动` | **改为单行名称** |
| 折叠图表 = 只藏 `.split-chart`，表拉满 | **改为整块 overview 折叠**；文案改「摘要」 |
| 初请 `unit: thousands` 但 ICSA 存人数 | **cache 内 ÷1000** |
| 增长族无 GDP | **置顶 `gdp_yoy`** |
| 10Y−1Y 始终展示（可 missing） | **`ui_hidden` 前端隐藏** |

## 2. Overview 高度（五 tab）

- `.chart-overview` 高度：约 `220px` → **`140px` 左右**（目标区间 130–154，取整用 140）。
- `.macro-table` / overview 表：略减行高与单元格字号（约 90–95%）。
- `.split-panel` 内边距与 gap 略收，使「图+表」整块视觉占比约 60–70%。
- overview 标题行（`.overview-tools`）高度 **先不动**（保证折叠按钮热区）。
- 左右列宽比例可维持现有 grid；本包不以改列宽为主。

## 3. 子 tab / chip

- 情绪：只渲染 `.summary-chip-name`（市场名）；删除 `.summary-chip-val` 内容或整节点。
- 利率 / 通胀：只渲染族名；删除第二行 `latest · 变动`。
- 名称字号约现名行 90–95%；chip 最小高度按单行重算（styles 中 `market-chip` / `summary-chip`）。
- 「全部市场」不是 chip；不受本条影响。

## 4. 折叠摘要

### 4.1 行为

- 折叠时：**隐藏整个 `.split-panel`（图+表）**，不只藏 `.split-chart`。
- 展开时：恢复图+表；情绪页恢复后按当前 `overviewPctWindow` 重绘柱图。
- 就业 / 增长无子 tab：折叠后接受暂时没有总览表跳转；下方时序图仍全部可用。

### 4.2 文案（五语言）

| 键 | 语义（zh-CN 示例） |
|---|---|
| `ui.collapseSummary` | 折叠摘要 |
| `ui.expandSummary` | 展开摘要 |

可保留旧 `collapseChart` / `expandChart` 键以免其它引用断裂，但 UI 按钮改用新键。

### 4.3 状态生命周期

| 事件 | 折叠状态 |
|---|---|
| 首次进入某板 | 展开 |
| 同页内点击折叠/展开 | 切换并保持 |
| 换主 tab 或 hash 导致重新进板 | **重置为展开** |
| 同页内仅因折叠按钮触发的 `render*` | **不得**重置 |

实现提示：在路由/hash 处理入口清零 `riskChartCollapsed` / `macroChartCollapsed`；折叠 toggle 的 re-render 路径不要清零。

## 5. 情绪页 5Y / 10Y 分位

- 控件位置：**仍在左图标题旁**（`.wide-chart-head` 内 `.overview-pct`）。整块折叠时随 overview 消失（已确认）。
- 行为不变：只影响总览柱图与表「分位」列；chip 已无分位行；详情环仍用 10Y。
- 默认仍为 `5Y`；不写 localStorage。
- **缺陷修复（必做）：**
  1. 确认点击 handler 在每次 `renderRiskBoard` 后正确绑定，且不被其它层挡住。
  2. 确认运行中 `/api/summary` 各市场含 `vol_percentile_5y`；缺则重建 cache，避免 5Y 全为 `—` 被误认为「没更新」。
  3. 切换后柱图数据与表列必须同时读 `pctForOverview(m)`。

## 6. 隐藏 10Y−1Y

在 `config/macro.json` 的 family `us_10y1y`（及如需一致时可在 indicator 上）增加：

```json
"ui_hidden": true
```

前端约定：

- 渲染 chip / 总览表行 / 族详情图前过滤 `ui_hidden === true`。
- **不**从 config 删除 family / indicator / `compute_fallback`。
- 与 `hide_if_empty` 区别：`ui_hidden` 是产品级强制隐藏；即使以后有数据也不展示，直到关掉该旗标。

## 7. 就业摘要柱图与初请口径

### 7.1 双图布局

Overview 左侧（或原柱图区域）改为并排：

| 面板 | 序列 | 轴 |
|---|---|---|
| 左 | `nfp_change`、`claims` | 千人 |
| 右 | `unemployment` | % |

表仍三行指标，一点行仍滚动/高亮下方对应时序图（展开态）。

### 7.2 初请 ÷1000（数据层）

- 现状：`claims` = ICSA **人数** level，`unit: "thousands"` 名实不符。
- 目标：在 `macro_transform` / cache 构建时将 ICSA **除以 1000** 再写入展示序列；表、overview 左柱、下方 claims 时序图共用同一 cache。
- 推荐实现（择一，计划阶段定）：
  - `transform` 增加 `level_thousands`（`value / 1000`），`claims` 改用之；或
  - indicator 增加 `scale: 0.001`，在 `apply_transform` 之后乘算。
- 重建 macro cache 后旧人数口径失效；无需兼容旧前端。

## 8. 增长：实际 GDP 同比

### 8.1 定义

| 字段 | 值 |
|---|---|
| raw | FRED `GDPC1`（Real Gross Domestic Product，季频） |
| indicator id | `gdp_yoy` |
| tab | `growth` |
| unit | `percent` |
| frequency | `quarterly` |
| transform | 同比 %：相对 **去年同季** |

**重要：** 现有 `yoy` 实现固定 `lag = 12`（月频）。季频必须用 **`lag = 4`**（或按 `frequency` 选择 lag）。实现时扩展 transform（例如 `yoy` 读 frequency，或新增 `yoy_q`），禁止对 `GDPC1` 误用 lag=12。

### 8.2 展示顺序

增长 family `charts` / 总览表顺序：

1. `gdp_yoy`（置顶）
2. `retail_mom`
3. `ism_mfg` / `ism_services`（仍 `hide_if_empty`）

`primary` 改为 `gdp_yoy`。

### 8.3 i18n

五语言补充例如：

- `macro.series.gdp_yoy` / 表行名：美国实际 GDP 同比（及 en/ja/ko/zh-TW 对应）
- `macro.charts.gdp`（或等价 role）图标题

## 9. 轻量视觉抛光

允许改动：

- overview / 表数字：`font-variant-numeric: tabular-nums`
- 表行 `:hover` 背景略加强（保持现有色相）
- 折叠后仅标题行时的垂直间距微调
- chip 单行后的 padding / gap

禁止：换 Inter 以外的全局字体栈大迁移、紫蓝 AI 渐变、大面积新装饰纹理、重做导航结构。

## 10. 主要改动面（实现指引）

| 区域 | 文件（预期） |
|---|---|
| 布局/折叠/chip/双图/分位 | `web/app.js`, `web/styles.css` |
| i18n | `web/i18n/{zh-CN,zh-TW,en,ja,ko}.json` |
| 隐藏族 / GDP / claims | `config/macro.json` |
| 变换 | `metrics/macro_transform.py`（季频 yoy、thousands scale） |
| cache | `metrics/build_macro_cache.py` 及既有 rebuild 入口 |
| 测试 | transform / macro cache / 前端行为相关 pytest；必要时补 `vol_percentile_5y` 与 `ui_hidden` 过滤 |

## 11. 验收清单

- [ ] 五 tab overview 高度目测约为改前 60–70%；宽屏表不再因「只藏图」而拉满整行。
- [ ] 折叠摘要后只见标题行+按钮；文案为摘要而非图表；换 tab 再回来为展开。
- [ ] 情绪/利率/通胀 chip 仅名称。
- [ ] 5Y/10Y 切换柱+表同步；有 `vol_percentile_5y` 时数值可见变化。
- [ ] 利率无 10Y−1Y；`macro.json` 仍含该族且 `ui_hidden: true`。
- [ ] 就业左柱 NFP 与初请同量级可读；右柱失业率；表初请为千人量级。
- [ ] 增长第一项为实际 GDP 同比，图+表有数（rebuild 后）。
- [ ] 五语言键齐全；conda `web4_vi` 下相关测试通过。
