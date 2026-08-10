# Web4 Board — UI 首页与详情页对齐 ETF Monitor 设计

**日期:** 2026-08-10  
**状态:** 已确认（待实现计划）  
**仓库路径:** `web4_project/web4_board`  
**前置规格:** `docs/superpowers/specs/2026-08-10-web4-board-design.md`（数据管线、市场对、调度不变）  
**参考:** [美股市场状态｜ETF Monitor](https://www.etfmonitor.cn/market-sentiment)

## 1. 目标与非目标

### 1.1 目标

在现有只读 API + 预计算 cache 架构上，重做前端信息架构与视觉，并补齐详情页多区间统计与仪表盘：

- **白底暖纸气质**：米白页面底 + 陶土强调色（视觉 companion 选项 B）。
- **首页**：7 个市场按 **美国市场 / 亚太市场** 分组入口；卡片精简（名称、当前 vol、近 10 年分位、as-of）。
- **详情页**：对齐 ETF Monitor——大数字当前 vol、近 10 年分位仪表盘、关键指标卡、多区间统计表、主/副图。
- **时间窗**：主图右上角**分段按钮**（非下拉）：`1月 / 3月 / 1年 / 3年 / 5年`。
- **指标层**：保留「无 / 背离」**下拉**；修复切换不及时（ECharts 残留与可选缓存头）。
- **图表**：网格线极淡，不抢数据线；每图脚注数据来源与更新日期。

### 1.2 非目标

- 不改动 ingest / 调度频率 / Basic 认证模型。
- 不引入前端框架（仍为静态 HTML + `app.js` + ECharts）。
- 不把图表时间窗扩到 6M/10Y（统计表另有完整窗口）。
- 不做微信小程序 UI、不做账号体系升级。
- 不宣称统计显著或给出交易建议。

## 2. 已确认决策

| 项 | 选择 |
|---|---|
| 详情顶栏 | A：当前 vol + 近 10 年分位仪表盘 + 关键卡 + 多区间统计表 |
| 主图时间窗 | A：`1M / 3M / 1Y / 3Y / 5Y` 分段按钮 |
| 指标切换 UI | B：保留下拉，修切换延迟/残留 |
| 首页卡片密度 | A：名称 + vol + 近 10 年分位 + as-of |
| 视觉气质 | B：暖纸白（米白底 + 陶土强调） |
| 实现路径 | 扩展 cache/API + 轻量 hash SPA |

## 3. 信息架构与路由

单页 `web/index.html`，`location.hash` 切换视图：

```text
#/                    首页
  - 全局 Regime 一句 + 缓存生成时间（北京）
  - 美国市场：us_spx_vix, us_ndx_vxn
  - 亚太市场：jp_n225_jniv, hk_hsi_vhsi, hk_hscei_vhscei,
              cn_50etf_qvix, cn_300etf_qvix
  - 点击卡片 → #/m/{id}

#/m/{market_id}       市场详情
  - 返回首页
  - 标题（display_name）+ 单市场一句状态
  - 大数字 vol_last + 近 10 年分位仪表盘
  - 指标卡：vol_change_5d、underlying_return_1m
  - 统计表：stats_by_window（10Y…1M）
  - 主图 + 右上分段时间窗；副图已实现波动率
  - 指标下拉：无 | 背离
  - 主/副图脚注：source + as-of
```

非法 `market_id` 或 cache 缺失：详情区展示友好错误并提供返回首页。

分组依据：`markets.json` 的 `job_group`（`us` → 美国市场；`asia` → 亚太市场）。**`/api/summary` 的每个 market 必须带回 `job_group`**，首页只依赖 summary，不再二次请求元数据。

## 4. 视觉与图表

### 4.1 主题（暖纸白）

CSS 变量（实现时可微调，但须保持暖纸方向）：

| Token | 建议值 | 用途 |
|---|---|---|
| `--bg` | `#F6F4EF` | 页面背景 |
| `--surface` | `#FFFFFF` | 卡片 / 图容器 |
| `--text` | `#2A241C` | 主文字 |
| `--muted` | `#8A7F72` | 次要文字 |
| `--accent` | `#C46B3A` | 强调、选中分段、仪表盘进度 |
| `--border` | `#E5E0D6` | 边框 |
| `--grid` | `#EFEAE2` | 图内网格（极淡） |
| `--up` / `--down` | 绿 / 红（克制） | 涨跌着色 |

首页入口可用浅边框白底卡片；详情页指标卡同色系，避免厚重阴影与深色仪表盘风。

### 4.2 图表行为

- ECharts：`backgroundColor: 'transparent'`；`splitLine` 使用 `--grid`，线宽 1、低对比。
- 主图：左轴 vol，右轴标的累计涨跌%；vol 线用强调色，标的线用中性灰棕。
- 时间窗控件：位于主图容器**右上角**分段按钮（`1月 3月 1年 3年 5年`），默认 `3M`（与现 `default_range` 一致）。
- 副图：20 日已实现波动率；网格同样压淡。
- 脚注（每个 chart 下方）：`数据来源：{source} · 更新日期：{as_of}`；页脚保留「个人研究，不构成投资建议。」

### 4.3 指标下拉与切换修复

- UI：`<select>`「无 / 背离」，默认「无」。
- 修复：
  1. `setOption(option, { notMerge: true })`（或先 `clear()` 再设），避免背离 scatter 残留。
  2. 切换时重新请求 `/series?overlays=`（空则不加 overlays）。
  3. API JSON 响应建议 `Cache-Control: no-store`（或短 `max-age=0, must-revalidate`），避免浏览器/中间层返回旧系列。
- 选中「背离」时展示 `divergence.message`；「无」时隐藏文案与标记。

## 5. 后端：多区间统计与 cache

### 5.1 新增 / 扩展字段（`markets/{id}.json`）

| 字段 | 说明 |
|---|---|
| `vol_last` | 已有 |
| `vol_percentile` | 已有：近 10 年（或 `percentile_years`）分位，供仪表盘 |
| `percentile_window_years` | 已有 |
| `vol_change_5d` | 已有 |
| `underlying_return_1m` | **新增**：近约 22 交易日（或 settings 中 1M 天数）标的涨跌幅 |
| `market_regime_text` | **新增**：单市场一句状态（模板：结合分位区间 + 5 日变化方向） |
| `source` / `as_of` | 已有；须保证 API/前端脚注可用 |
| `stats_by_window` | **新增**：见下表 |
| `series_by_range` | 不变：`1M/3M/1Y/3Y/5Y` |

### 5.2 `stats_by_window` 窗口与字段

窗口键（顺序固定）：`10Y`, `5Y`, `3Y`, `1Y`, `6M`, `3M`, `1M`。

回溯规则：相对最新 bar 日期的**日历**回溯（`DateOffset(years=…)` / `months=…`）；样本不足时用全样本，并写 `actual_span`（年，浮点）与可选 `truncated: true`。

每个窗口对象：

```json
{
  "vol_percentile": 32.9,
  "vol_mean": 18.2,
  "vol_min": 9.1,
  "vol_max": 82.7,
  "underlying_return": 12.4,
  "actual_span": 9.8,
  "truncated": false
}
```

- `vol_percentile`：当前 `vol_last` 相对该窗内 `vol_close` 样本的分位（0–100）。
- `underlying_return`：**百分点 float**（`12.4` = +12.4%），与系列字段 `underlying_return_pct` 同单位；前端只负责加 `%` 与正负号。
- `underlying_return_1m`：同单位（百分点）。
- 配置：`settings.json` 增加 `stats_windows` 映射（如 `10Y: {years:10}`, `6M: {months:6}`），避免魔法字符串散落。

### 5.3 仪表盘

前端用 `vol_percentile`（10Y）画环形/半环仪表；不强制后端出图。文案旁可复用 `market_regime_text`。

### 5.4 Summary

`summary.json` 的 `markets[]` 增加 `job_group`（及首页所需精简字段）。全局 `regime_text` / `generated_at_bj` 不变。

### 5.5 API 契约变更

| Method | Path | 变更 |
|---|---|---|
| GET | `/api/summary` | markets 项含 `job_group` |
| GET | `/api/markets/{id}` | 含 `stats_by_window`、`underlying_return_1m`、`market_regime_text` |
| GET | `/api/markets/{id}/series` | 响应增加 `source`、`as_of`；range 集合不变 |

Pydantic schemas 同步更新；测试覆盖新字段存在性与非法 range。

## 6. 前端组件结构（逻辑分区）

仍单文件 JS 可接受；建议函数分区：

- `renderHome(summary)`
- `renderMarketDetail(detail)`
- `renderStatsTable(stats_by_window)`
- `renderGauge(percentile)`
- `bindRangePills()` / `loadSeries(notMerge=true)`
- `router()` 监听 `hashchange`

移动端：单列堆叠；分段按钮可横向滚动；仪表盘与大数字并排或上下自适应。

## 7. 测试与验收

- 单元：`stats_by_window` 各窗分位/收益在 fixture 上可复现；短样本 `truncated`。
- API：detail 含完整窗口键；series 含 `source`/`as_of`。
- 手动验收：
  - 首页两组入口可进详情、可返回。
  - 分段时间窗切换主/副图。
  - 背离开→关后 scatter 与文案立即消失。
  - 白底暖纸可读；网格不压过数据线。
  - 图下有来源与日期。

## 8. 迁移

- 部署后需跑一次 refresh/backfill 以写入新 cache 字段；旧 cache 缺字段时 API 可返回空表/空文案，前端显示「—」而非崩溃。
- 无需 DB 迁移。

## 9. 决策追溯

- 2026-08-10 brainstorm：路径=扩展 cache + hash SPA；顶栏=A；图窗=A；指标 UI=B；首页卡=A；视觉=B（暖纸白）。
