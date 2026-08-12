# Web4 Board — UI 细节优化与前端刷新设计

**日期:** 2026-08-12  
**状态:** 已确认（brainstorm 2026-08-12）  
**仓库路径:** `web4_project/web4_board`  
**前置规格:** `docs/superpowers/specs/2026-08-10-web4-board-ui-redesign-design.md`（暖纸白 UI、详情页结构、多语言）  
**参考:** [美股市场状态｜ETF Monitor](https://www.etfmonitor.cn/market-sentiment)

## 1. 目标与非目标

### 1.1 目标

在现有 UI 重设计基础上，优化布局协调性与交互细节，并新增**前端触发的实时数据刷新**能力：

- **实时刷新**：首页「刷新全部」、各卡片 ↻、详情主对比图 ↻，均触发后端从外部数据源抓取并重建 cache（异步 + 轮询）。
- **页面留白**：内容区居中，`max-width: 1120px`，左右留白，参考 ETF Monitor。
- **语言切换**：右上角 `<select>` 下拉，语言集合不变（zh-CN / zh-TW / en / ja / ko）。
- **免责声明**：固定于视口右下角。
- **首页字体层级**：扩大「美国市场 / 亚太市场」分组标题；缩小卡片内市场对名称。
- **详情页顶栏**：A 区（当前 vol + 近 10 年分位仪表盘）与 B 区（5 日变化 / 近 1 月涨跌）左右布局。
- **分区间统计表**：居中、缩窄（max-width 720px）。
- **图表工具栏**：时间窗 / 指标 / 刷新嵌入图内，取消指标单独占行。
- **主副图合并**：「已实现波动率」作为「波动率与标的走势对比」的 ECharts 副图（共享 x 轴）。
- **指标下拉同步**：主对比图、标的日 K、恐慌指数日 K 三处均显示，状态同步；仅主对比图渲染背离标记。

### 1.2 非目标

- 不改调度 cron 频率、Basic 认证、市场对列表。
- 不引入前端框架（仍为静态 HTML + `app.js` + ECharts + i18n JSON）。
- 不做 WebSocket 推送；刷新进度通过轮询 `GET /api/refresh/status`。
- 不为日 K 图新增背离或其他 overlay 逻辑（下拉仅为布局统一 + 状态同步）。
- 不做法语、德语等新语言。
- 刷新 API 不做多用户并发队列（仍用现有 `RefreshLock` 互斥）。

## 2. 已确认决策

| 项 | 选择 |
|---|---|
| 刷新语义 | **B**：触发后端实时抓取外部数据并重建 cache |
| 刷新 UX | **B**：异步 + 轮询，不阻塞页面浏览 |
| 页面宽度 | **C**：桌面 max-width 1120px 居中；小屏 100% + padding |
| 指标下拉（日 K） | **A**：三处同步显示，仅主对比图生效 |
| 刷新 API 方案 | **方案 1**：BackgroundTasks + `refresh_status.json` + 现有 `RefreshLock` |

## 3. 实时刷新 API

### 3.1 端点

| Method | Path | 说明 |
|---|---|---|
| `POST` | `/api/refresh` | 发起刷新任务 |
| `GET` | `/api/refresh/status` | 查询当前/最近一次刷新状态 |

均需 Basic 认证；响应头 `Cache-Control: no-store`。

### 3.2 POST `/api/refresh`

**Request body:**

```json
{ "scope": "all" }
```

或

```json
{ "scope": "market", "market_id": "us_spx_vix" }
```

**行为：**

1. 尝试获取 `RefreshLock`（`settings.refresh_lock_path`）。
2. 若锁已被占用 → **409 Conflict**，body 含当前 `refresh_status.json` 快照。
3. 否则写 status 为 `running`，启动 `BackgroundTasks`，返回 **202 Accepted** + status 快照。
4. 后台任务：
   - `scope=all`：顺序对 7 个 market 执行 `refresh_market(..., mode="intraday")`，更新 `progress.done/total`；完成后 `rebuild_summary` + `write_summary_cache`。
   - `scope=market`：对指定 market 执行 `refresh_market`；完成后 `rebuild_summary`（Regime 依赖全市场分位）。
5. 全部成功 → status=`done`，写 `finished_at_bj`；释放锁。
6. 中途失败 → status=`failed`，写 `error` 与 `failed_market`；已完成 market 的 cache 保留；释放锁。

非法 `market_id` → **400**（启动任务前校验，不占用锁）。

### 3.3 GET `/api/refresh/status`

**Response（示例）：**

```json
{
  "state": "idle",
  "scope": null,
  "market_id": null,
  "progress": { "done": 0, "total": 0 },
  "started_at_bj": null,
  "finished_at_bj": null,
  "error": null,
  "failed_market": null
}
```

`state` ∈ `idle` | `running` | `done` | `failed`。

- `running` 时 `progress.total` 为 7（all）或 1（market）；每完成一个 market `done` +1。
- 文件路径：`data/cache/refresh_status.json`；用 `write_json_atomic` 写入。
- 页面加载时可先 GET status，若仍为 `running` 则恢复轮询与 banner。

### 3.4 与 cron job 互斥

`jobs/backfill_all.py`、`jobs/asia_refresh` / `us_refresh` 与 API 刷新共用 `RefreshLock`。API 返回 409 时前端提示「其他刷新任务进行中」。

### 3.5 后端模块

新增 `api/refresh.py`（或扩展现有 `routes.py`）：

- `run_refresh_all(data_dir, settings)` — 抽取自 job 逻辑，供 API 与测试复用。
- `run_refresh_market(market_id, data_dir, settings)` — 单 market + summary 重建。

Pydantic schemas：`RefreshRequest`、`RefreshStatusResponse`。

## 4. 前端刷新交互

### 4.1 刷新按钮位置

| 位置 | scope | 完成后 |
|---|---|---|
| 首页页头「刷新全部」 | `all` | 重拉 `/api/summary`，重渲染首页 |
| 每张卡片右上角 ↻ | `market` | 重拉 summary，更新该卡片 |
| 详情主对比图工具栏 ↻ | `market`（当前 id） | 重拉 `/api/markets/{id}` + series |

卡片 ↻ 使用 `@click.stop` + `preventDefault`，不触发 `#/m/{id}` 跳转。

### 4.2 异步 UX

1. 点击 → 按钮 disabled + spinner；若 scope=all 或 market 匹配当前视图，显示全局 banner「正在刷新…（3/7）」。
2. 每 **2 秒** 轮询 `GET /api/refresh/status`。
3. `state=done` → 停止轮询，重拉相关 API，toast「刷新完成」，恢复按钮。
4. `state=failed` → 显示 `error` 文案，停止轮询。
5. POST 返回 **409** → 提示 busy，并开始轮询已有任务进度。
6. 全局刷新进行中，所有 ↻ 按钮 disabled。

### 4.3 i18n 新增键（五语同步）

- `refresh.all` — 刷新全部
- `refresh.market` — 刷新
- `refresh.running` — 正在刷新…（{done}/{total}）
- `refresh.done` — 刷新完成
- `refresh.failed` — 刷新失败：{error}
- `refresh.busy` — 其他刷新任务进行中，请稍候

## 5. 布局与首页

### 5.1 页面容器

`index.html` 中 header、`#app`、footer 包在 `.page-shell` 内：

```css
.page-shell {
  max-width: 1120px;
  margin: 0 auto;
  padding: 1rem 1.5rem 3rem;
}
@media (min-width: 768px) {
  .page-shell { padding: 1.25rem 2rem 4rem; }
}
```

`body` 背景 `--bg` 仍全宽；仅内容居中留白。

### 5.2 页头

```
Web4 全球恐慌指数          [语言 ▼]  [↻ 刷新全部]
Regime 一句…
缓存生成（北京时间）…
```

- 语言：`<select id="lang-select">` 替代 `.lang-switch` 平铺按钮。
- 刷新全部：与语言同一行右对齐。

### 5.3 字体层级

| 选择器 | 调整 |
|---|---|
| `.group h2` | `1.25rem`，font-weight 700，color `--text` |
| `.card h3` | `0.92rem`，font-weight 600，color `--muted` |
| `.card .vol` | 保持 `1.5rem` |

### 5.4 免责声明

- 文案仍为 `detail.disclaimer`（个人研究，不构成投资建议。）
- 桌面：`position: fixed; bottom: 1rem; right: 1.5rem; font-size: 0.75rem; color: --muted`
- 小屏（`<640px`）：改为 `.page-shell` 内底部右对齐，避免遮挡卡片

## 6. 详情页

### 6.1 顶栏 A / B 左右布局

**A 区（左）：** 大数字 `vol_last`、环形仪表盘（近 10 年分位）、hint 文案。

**B 区（右）：** 两个 KPI 卡横向并排 — 5 日变化（点）、近 1 月涨跌。

```css
.detail-top {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 1.5rem;
}
@media (max-width: 640px) {
  .detail-top { grid-template-columns: 1fr; }
}
```

移除原 `.hero` + 独立 `.kpis` 上下堆叠结构。

### 6.2 分区间统计表

```css
.stats-wrap {
  max-width: 720px;
  margin: 1rem auto;
}
```

表在 wrap 内 `width: 100%`，居中于内容区。

### 6.3 主图 + 已实现波动率合并

- 单一 ECharts 实例 `#chart-main`（或 `#chart-combined`）。
- 两个 `grid`：主图约 65% 高度，副图约 35%；共享 `xAxis`（category, dates）。
- 主图：左轴 vol、右轴标的累计涨跌%；含背离 scatter（overlay=divergence 时）。
- 副图：20 日已实现波动率 %，area 填充，单 Y 轴。
- 删除独立 `h3`「已实现波动率」、`#chart-sub`、`#fn-sub`；脚注合并为一条 `#fn-main`。

`loadSeries()` 改为一次 `setOption` 写入双 grid，或保持一个 chart 实例内两个 grid 配置。

### 6.4 图表工具栏

每个 `.chart-wrap` 顶部 `.chart-toolbar`（图内右上角，与现有 `.range-pills` 风格统一）：

| 图表 | 时间窗 | 指标 ▼ | 刷新 ↻ |
|---|---|---|---|
| 波动率与标的走势对比（含副图） | ✓ | ✓ | ✓ |
| 标的日 K | — | ✓（同步） | — |
| 恐慌指数日 K | — | ✓（同步） | — |

- 删除独立 `.controls` 行。
- 三处 `<select class="overlay-select">` 绑定同一 `overlay` 状态；change 时同步 value 并 `loadSeries()`。
- 时间窗分段按钮仅在主对比图；切换后更新主副图 + 两张 K 线（逻辑不变）。
- 刷新 ↻ 仅在主对比图工具栏。

工具栏顺序（右对齐）：`[1月 3月 … 10年] [指标 ▼] [↻]`

### 6.5 保留不变

- 七档时间窗、背离切换 fix（`notMerge: true`）、K 线 OHLC 降级、五语 i18n、暖纸白主题 token。
- 详情页返回首页、Regime 一句、图例与脚注模板。

## 7. 前端文件变更摘要

| 文件 | 变更 |
|---|---|
| `web/index.html` | 增加 `.page-shell`；footer 结构调整 |
| `web/styles.css` | page-shell、lang-select、card refresh、detail-top、stats-wrap、chart-toolbar、disclaimer fixed |
| `web/app.js` | refresh API 调用与轮询；lang select；合并 chart；工具栏 HTML；卡片 ↻ |
| `web/i18n/*.json` | 新增 refresh.* 键 |
| `api/routes.py` 或 `api/refresh.py` | POST/GET refresh 端点 |
| `api/schemas.py` | RefreshRequest、RefreshStatusResponse |
| `tests/test_api_routes.py` | refresh 端点与 409/202 覆盖 |

## 8. 测试与验收

### 8.1 单元 / API

- POST refresh all → 202；status 经历 running → done；summary `generated_at_bj` 更新。
- POST refresh market → 单 market cache 更新；summary 重建。
- 锁占用时 POST → 409。
- 非法 market_id → 400。
- refresh 完成后 GET detail / series 返回新 `as_of`。

### 8.2 手动验收

- 首页左右留白，宽屏不贴边；窄屏 padding 正常。
- 语言下拉切换五语；Regime / 表头即时更新。
- 免责声明在桌面右下角固定；小屏不挡内容。
- 「美国市场」大于卡片市场对名称。
- 刷新全部：banner 进度 → 完成后卡片数值更新。
- 单卡 ↻：不跳转，该卡数据更新。
- 详情 A/B 左右布局；小屏堆叠。
- 统计表居中窄于内容区。
- 主图含副图（已实现 vol）；无独立副图区块。
- 三处指标下拉同步；背离开/关仅主图变化。
- 主图 ↻ 后 detail 与图表数据更新。
- 与 cron 并行时 409 + busy 提示。

## 9. 迁移

- 纯前端 CSS/JS + 新 API 端点；无 Parquet / cache schema 变更。
- 部署后无需 `backfill_all`；新 API 立即可用。
- 建议在 `README.md` 补充「前端刷新」说明（POST 触发、与 cron 互斥）。

## 10. 决策追溯

- 2026-08-12 brainstorm：刷新=B（实时抓取）；UX=B（异步轮询）；宽度=C（1120px 响应式）；指标=A（三处同步）；API=BackgroundTasks+status 文件。
- 布局参考 ETF Monitor 居中留白；免责声明右下角；主副图 ECharts 双 grid 合并。
