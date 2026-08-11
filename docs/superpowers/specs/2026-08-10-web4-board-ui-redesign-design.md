# Web4 Board — UI 首页与详情页对齐 ETF Monitor 设计

**日期:** 2026-08-10（rev.2：2026-08-11）  
**状态:** 已确认；实现计划见 `docs/superpowers/plans/2026-08-11-web4-board-ui-redesign.md`  
**仓库路径:** `web4_project/web4_board`  
**前置规格:** `docs/superpowers/specs/2026-08-10-web4-board-design.md`（调度、Basic、市场对不变；ingest 仅扩展 OHLC）  
**参考:** [美股市场状态｜ETF Monitor](https://www.etfmonitor.cn/market-sentiment)

## 1. 目标与非目标

### 1.1 目标

在现有只读 API + 预计算 cache 架构上，重做前端信息架构与视觉，并补齐详情页多区间统计、仪表盘、K 线与多语言：

- **暖纸白气质**：米白页面底 + 陶土强调色（视觉 companion 选项 B）。
- **首页**：7 个市场按 **美国市场 / 亚太市场** 分组入口；卡片精简（名称、当前 vol、近 10 年分位、as-of）。
- **详情页**：对齐 ETF Monitor——大数字当前 vol、近 10 年分位仪表盘、关键指标卡、多区间统计表、主/副图；其下再列两张日 K。
- **时间窗**：图区右上角**分段按钮**（非下拉）：`1月 / 3月 / 6月 / 1年 / 3年 / 5年 / 10年`；主图、副图、两张 K 线共用。
- **指标层**：保留「无 / 背离」**下拉**；修复切换不及时（ECharts 残留与缓存头）。
- **图表**：网格线极淡；每图脚注数据来源与更新日期。
- **语言**：简体 / 繁體 / English / 日本語 / 한국어；前端文案包 + 后端稳定 code。

### 1.2 非目标

- 不改调度频率、Basic 认证、市场对列表。
- 不引入前端框架（仍为静态 HTML + `app.js` + ECharts + `web/i18n/*.json`）。
- 不做微信小程序 UI、不做账号体系升级。
- K 线不做成交量副轴；不做分钟/周/月 K。
- 不宣称统计显著或给出交易建议。
- 首发不做法语、德语等更多语言（文案包可后续加文件）。

## 2. 已确认决策

| 项 | 选择 |
|---|---|
| 详情顶栏 | A：当前 vol + 近 10 年分位仪表盘 + 关键卡 + 多区间统计表 |
| 主图时间窗 | **rev.2：`1M / 3M / 6M / 1Y / 3Y / 5Y / 10Y` 分段按钮** |
| 指标切换 UI | B：保留下拉，修切换延迟/残留 |
| 首页卡片密度 | A：名称 + vol + 近 10 年分位 + as-of |
| 视觉气质 | B：暖纸白（米白底 + 陶土强调） |
| 实现路径 | 扩展 cache/API + 轻量 hash SPA |
| K 线 | **A：真日 K（OHLC）；缺侧降级收盘折线** |
| 语言集合 | **C：zh-CN / zh-TW / en / ja / ko** |
| 文案策略 | **A：前端 i18n JSON + 后端 code / 插值数字** |

## 3. 信息架构与路由

单页 `web/index.html`，`location.hash` 切换视图：

```text
#/                    首页
  - 页头：标题 + 语言切换 + 全局 Regime 一句 + 缓存生成时间（北京）
  - 美国市场：us_spx_vix, us_ndx_vxn
  - 亚太市场：jp_n225_jniv, hk_hsi_vhsi, hk_hscei_vhscei,
              cn_50etf_qvix, cn_300etf_qvix
  - 点击卡片 → #/m/{id}

#/m/{market_id}       市场详情
  - 返回首页 + 语言切换（全局同一控件）
  - 标题（按语言的市场名）+ 单市场一句状态（由 code 拼）
  - 大数字 vol_last + 近 10 年分位仪表盘
  - 指标卡：vol_change_5d、underlying_return_1m
  - 统计表：stats_by_window（10Y…1M）
  - 主图（双轴对比）+ 共用分段时间窗
  - 副图（已实现波动率）
  - 指标下拉：无 | 背离
  - K 线 1：标的 / 指数日 K
  - K 线 2：恐慌指数日 K
  - 每图脚注：source + as-of（缺 OHLC 时加降级说明）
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
| `--up` / `--down` | 绿 / 红（克制） | 涨跌与 K 线阴阳 |

首页入口可用浅边框白底卡片；详情页指标卡同色系，避免厚重阴影与深色仪表盘风。

### 4.2 图表行为

- ECharts：`backgroundColor: 'transparent'`；`splitLine` 使用 `--grid`，线宽 1、低对比。
- 主图：左轴 vol，右轴标的累计涨跌%；vol 线用强调色，标的线用中性灰棕。
- 时间窗控件：位于图区**右上角**分段按钮  
  `1月 3月 6月 1年 3年 5年 10年`，默认 `3M`（与现 `default_range` 一致）。  
  **主图、副图、两张 K 线共用同一 `range`。**
- 副图：20 日已实现波动率；网格同样压淡。
- K 线见 §6。
- 脚注（每个 chart 下方）：`数据来源：{source} · 更新日期：{as_of}`；页脚保留免责声明（走 i18n）。

### 4.3 指标下拉与切换修复

- UI：`<select>`「无 / 背离」，默认「无」。
- 修复：
  1. `setOption(option, { notMerge: true })`（或先 `clear()` 再设），避免背离 scatter 残留。
  2. 切换时重新请求 `/series?overlays=`（空则不加 overlays）。
  3. API JSON 响应建议 `Cache-Control: no-store`（或短 `max-age=0, must-revalidate`）。
- 选中「背离」时按 `divergence.code` 用当前语言展示模板；「无」时隐藏文案与标记。`divergence.message` 仅作简中 fallback，前端优先 code。

## 5. 多语言

### 5.1 语言与探测

| id | 切换标签 | 浏览器匹配 |
|---|---|---|
| `zh-CN` | 简体 | `zh-CN`、`zh`（无地区时） |
| `zh-TW` | 繁體 | `zh-TW`、`zh-HK`、`zh-Hant` |
| `en` | EN | 默认（其它语言） |
| `ja` | 日本語 | `ja` |
| `ko` | 한국어 | `ko` |

- 控件在页头右上角；选择写入 `localStorage` 键 `web4_board_lang`。
- 无存储时按 `navigator.language` 按上表匹配。
- 切换后**不重新请求**数值 API，只重渲染文案、图例、表头、Regime / 背离句子。

### 5.2 文案包

路径：`web/i18n/zh-CN.json`、`zh-TW.json`、`en.json`、`ja.json`、`ko.json`。  
键集合必须一致（测试或启动时做键差检查，缺键回退 `en`）。

至少覆盖：站点标题、分区名、返回、时间窗标签、统计表头、指标下拉、图例、脚注模板、免责声明、空态/错误、市场显示名（按 `id`）、Regime / 背离 / 单市场状态模板。

`markets.json` 的 `display_name` 保留简中，仅作 API fallback。

### 5.3 后端只出 code + 数字

**全局 Regime**（`/api/summary`）：

```json
{
  "regime": {
    "code": "low_vol",
    "extras": ["us_higher_than_cn"],
    "params": {"low_n": 5, "high_n": 0, "cn_avg": 28.1, "us_avg": 45.0}
  },
  "regime_text": "……"
}
```

- `code` ∈ `no_data` | `high_panic` | `low_vol` | `divergent`（规则与现 `metrics/regime.py` 相同，只是拆出 code）。
- `extras`：`cn_higher_than_us` / `us_higher_than_cn`（分位差 ≥15 时）；可为空。
- `regime_text`：**保留简中完整句**，供旧客户端；页面以 code + i18n 为准。

**单市场状态**（`/api/markets/{id}`）：

```json
{
  "market_regime": {
    "vol_zone": "low",
    "vol_5d": "down"
  }
}
```

- `vol_zone`：`low`（分位 ≤30）/ `high`（≥70）/ `mid`。
- `vol_5d`：`up`（Δvol ≥ +0.5）/ `down`（≤ -0.5）/ `flat`。
- 前端用 `market_regime.vol_zone` + `vol_5d` 两段模板拼一句。不再依赖后端中文 `market_regime_text`（若写入 cache 仅作 fallback）。

**背离**：继续用已有 `divergence.code`（`none` | `down_no_panic` | `flat_but_panic`）。

## 6. K 线与 OHLC 存储

### 6.1 展示

详情页在副图下方两张独立图，与对比图共用 `range`：

1. 标的 / 指数日 K（如 SPX、NDX、N225、HSI、HSCEI、510050、510300）。
2. 恐慌指数日 K（如 VIX、VXN、JNIV、VHSI、VHSCEI、QVIX）。

有完整 OHLC 用 ECharts `candlestick`；该侧缺失则画收盘折线，脚注增加「该序列仅有收盘，已降级为折线」。不做成交量。

### 6.2 存储

现 Parquet 仅有 `underlying_close` / `vol_close`。rev.2 扩展为可选 OHLC 列：

`underlying_open`, `underlying_high`, `underlying_low`,  
`vol_open`, `vol_high`, `vol_low`

- `REQUIRED_COLUMNS` 仍为 `date, underlying_close, vol_close, source`（旧文件可读）。
- upsert 时若新数据带 OHLC 则写入；旧行缺列保持空。
- Yahoo / AKShare 优先拉 OHLC；Investing 等仅 close 的源不填 vol OHLC。

### 6.3 系列 payload

`series_by_range[range]` 增加：

```json
{
  "underlying_ohlc": {"open": [], "high": [], "low": [], "close": []},
  "vol_ohlc": {"open": [], "high": [], "low": [], "close": []},
  "underlying_ohlc_available": true,
  "vol_ohlc_available": false
}
```

数组与 `dates` 等长；不可用时对应数组可为 null 占位，`*_available=false`。

## 7. 后端：多区间统计与 cache

### 7.1 新增 / 扩展字段（`markets/{id}.json`）

| 字段 | 说明 |
|---|---|
| `vol_last` | 已有 |
| `vol_percentile` | 已有：近 10 年分位，供仪表盘 |
| `percentile_window_years` | 已有 |
| `vol_change_5d` | 已有 |
| `underlying_return_1m` | **新增**：近 1M 交易日标的涨跌幅（百分点） |
| `market_regime` | **新增**：`vol_zone` + `vol_5d` |
| `source` / `as_of` | 已有；图脚注必用 |
| `stats_by_window` | **新增**：见下 |
| `series_by_range` | **扩展 keys**：`1M, 3M, 6M, 1Y, 3Y, 5Y, 10Y`；含 OHLC 块 |

### 7.2 `stats_by_window`

窗口键（顺序固定）：`10Y`, `5Y`, `3Y`, `1Y`, `6M`, `3M`, `1M`。

回溯：相对最新 bar 的**日历**回溯；样本不足用全样本，写 `actual_span`（年）与 `truncated: true`。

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

- `underlying_return` / `underlying_return_1m`：**百分点 float**（`12.4` = +12.4%）。
- `settings.json` 增加：
  - `stats_windows`（如 `10Y: {years:10}`, `6M: {months:6}`）
  - `range_trading_days` 补 `6M: 126`、`10Y: 2520`

### 7.3 仪表盘

前端用 `vol_percentile`（10Y）画环形/半环；文案用 `market_regime` + i18n。

### 7.4 Summary

`markets[]` 增加 `job_group`。增加 `regime` 对象（§5.3）；保留 `regime_text`（简中）。

### 7.5 API 契约变更

| Method | Path | 变更 |
|---|---|---|
| GET | `/api/summary` | `job_group`；`regime` 对象 |
| GET | `/api/markets/{id}` | `stats_by_window`、`underlying_return_1m`、`market_regime` |
| GET | `/api/markets/{id}/series` | `source`、`as_of`；`range` 含 `6M`/`10Y`；OHLC 块与 `*_available` |

Pydantic schemas 同步；测试覆盖新 range、OHLC 降级、非法 range。

## 8. 前端组件结构

建议函数分区：

- `loadI18n()` / `t(key, params)` / `setLang()`
- `renderHome(summary)`
- `renderMarketDetail(detail)`
- `renderStatsTable(stats_by_window)`
- `renderGauge(percentile)`
- `bindRangePills()` / `loadSeries(notMerge=true)`
- `renderCandles(el, ohlc, available)`
- `router()` 监听 `hashchange`

移动端：单列堆叠；分段按钮可横向滚动。

## 9. 测试与验收

- 单元：`stats_by_window`；短样本 `truncated`；regime / market_regime **code** 稳定；OHLC 缺列时 `*_available=false`。
- i18n：五份 JSON 键集合一致。
- API：detail 含完整窗口键；series 接受 `6M`/`10Y`；含 `source`/`as_of`。
- 手动：
  - 首页分组进出详情。
  - 七档时间窗同步切换四张图。
  - 背离开→关后标记立即消失。
  - 五语切换后 Regime / 表头 / 市场名立即变，数字不变。
  - 有 OHLC 的市场见蜡烛；无 OHLC 侧见折线+脚注。
  - 暖纸白可读；网格不压数据线；图下有来源与日期。

## 10. 迁移

- 部署后跑一次 `backfill_all`（或至少全市场 refresh）以补 OHLC 与新 range cache。
- 旧 Parquet / 旧 cache 缺字段时 API 返回空表、`*_available=false`；前端显示「—」或折线，不崩溃。
- 无需独立 DB 迁移。

## 11. 决策追溯

- 2026-08-10 brainstorm：路径=扩展 cache + hash SPA；顶栏=A；图窗当时为 5 档；指标 UI=B；首页卡=A；视觉=B。
- 2026-08-11 用户审稿：图窗扩到 6M/10Y；五语（C）+ 前端文案包（A）；真日 K 两张（A），缺 OHLC 降级折线。
