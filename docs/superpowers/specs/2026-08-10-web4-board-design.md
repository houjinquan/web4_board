# Web4 Board — 全球恐慌指数看板设计

**日期:** 2026-08-10  
**状态:** 已通过 grilling 确认，待用户审阅本 spec  
**仓库路径:** `web4_project/web4_board`  
**运行环境:** conda `web4_vi`（禁止使用其它环境跑本项目）

## 1. 目标与非目标

### 1.1 目标（v1）

个人研究用、公网可访问的「全球恐慌 / 风险偏好 Regime」看板：每日分市场自动拉取指数与对应波动率指数，计算分位与背离提示，通过网页与只读 API 展示。视觉与信息架构对齐 [ETF Monitor 美股市场状态](https://www.etfmonitor.cn/market-sentiment)。

成功标准：

- 打开页面即可看到全局一句 Regime + 各市场卡片（价位、分位、5 日变化、背离状态、as-of）。
- 可切换时间窗查看标的相对涨跌 vs 波动率水平的双轴图。
- 亚盘/美盘收盘后分别刷新对应市场；单市场失败不拖垮整页。
- 只读 API 稳定，供后续小程序复用。

### 1.2 非目标（v1 明确不做）

- 微信小程序 UI（仅预留 API）
- 账号体系 / OAuth（仅 HTTP Basic）
- LanceDB 或向量检索
- 以 MSN 为唯一数据源
- HSI ↔ VHSI
- 复杂统计背离模型或交易信号
- 与 `web4_option` 策略管线打通
- 投资建议或实盘下单

## 2. 市场对（v1）

| id | 标的 | 波动率 | 时区 / 会话 | 备注 |
|---|---|---|---|---|
| `us_spx_vix` | S&P 500 (SPX) | VIX | America/New_York | VIX 由标普期权推导；文案可称「美股恐慌」 |
| `jp_n225_jniv` | 日经 225 | JNIV | Asia/Tokyo | |
| `hk_hscei_vhscei` | HSCEI | VHSCEI | Asia/Hong_Kong | |
| `cn_50etf_qvix` | 510050 | 50ETF QVIX | Asia/Shanghai | QVIX 与 ETF 期权对齐 |
| `cn_300etf_qvix` | 510300 | 300ETF QVIX | Asia/Shanghai | |

每条时间序列至少包含：`date`, `underlying_close`, `vol_close`（以及源元数据，见 §5）。

## 3. 架构

```text
web4_board/
  config/           市场表、阈值、源优先级、Basic 凭据路径
  ingest/           按市场的拉取适配器（主源 → 备源）
  jobs/             asia_refresh / us_refresh 入口
  metrics/          分位、5 日变化、背离、全局 Regime
  storage/          Parquet 读写；按需 Excel 导出
  api/              FastAPI 只读路由
  web/              静态或轻量前端（读 API）
  data/
    parquet/        权威日频序列
    cache/          派生 JSON（summary、各市场卡片、图序列）
    export/         按需 xlsx（默认不自动生成）
  tests/
  docs/superpowers/
```

**数据流**

1. Cron 触发 `jobs.asia_refresh` 或 `jobs.us_refresh`。
2. 对应市场的 `ingest` 适配器拉取历史/增量，写入 `data/parquet/`。
3. `metrics` 基于 Parquet 计算指标，写入 `data/cache/*.json`。
4. FastAPI / 前端只读 cache（及按需读 Parquet 做长序列）；不在请求路径上打外部行情源。

**进程模型（VPS）**

- 常驻：`uvicorn`（API + 静态前端）+ Nginx（TLS / Basic 可放在 Nginx 或应用层）。
- 定时：系统 cron 调用 `conda run -n web4_vi python -m jobs.asia_refresh` 与 `jobs.us_refresh`。

## 4. 数据源策略

原则：可编程、可复现优先；MSN 仅校对或最后兜底；禁止把不稳定 HTML 当作唯一权威。

### 4.1 推荐优先级（实现时可微调，但须落在配置里）

| 市场 | 标的优先源 | Vol 优先源 | 备选 |
|---|---|---|---|
| SPX / VIX | Yahoo `^GSPC` | Yahoo `^VIX` 或 Cboe 日频 | 备源失败后保留旧缓存 |
| N225 / JNIV | Yahoo `^N225` | 配置化有序列表：稳定表格/API → MSN 兜底 | 实现期用 spike 锁定第一可用源并写入 config，禁止硬编码单一 HTML |
| HSCEI / VHSCEI | Yahoo `^HSCE` | 同上（含 Investing 类可解析源） | 同上 |
| 510050 / 50QVIX | AKShare ETF 日线 | AKShare `index_option_50etf_qvix` | |
| 510300 / 300QVIX | AKShare ETF 日线 | AKShare `index_option_300etf_qvix` | |

每个适配器返回统一 schema，并带 `source`、`fetched_at`。拉取失败时：

1. 尝试配置中的下一源；
2. 全部失败则**不覆盖**该市场已有 Parquet/cache；
3. 该市场卡片标记 `stale: true`，展示上次成功 `as_of`；其它市场正常。

首次部署回填目标为约 **10 年**；源不足则拉全历史，并在 UI 用 `percentile_window_years` 标注实际样本跨度。

## 5. 存储

- **权威:** 每市场一个（或合并分区）Parquet，日频，按 `date` 幂等 upsert。
- **派生:** `data/cache/summary.json`、`data/cache/markets/{id}.json`（卡片指标 + 默认图窗序列）。
- **Excel:** 不作为权威；提供 CLI（如 `python -m storage.export_xlsx --market all|id`）按需写出到 `data/export/`。
- **不使用:** LanceDB、以 xlsx 为唯一写入源。

## 6. 指标与文案

### 6.1 单市场卡片

- `vol_last`：最新波动率收盘
- `vol_change_5d`：相对 5 个交易日前的点数变化
- `vol_percentile`：在近 **10 年**（或全样本）vol 收盘中的百分位；样本不足 10 年时降级并标注
- `underlying_return_window`：所选图窗内标的相对起点累计涨跌幅
- `as_of`：该市场数据日期
- `timezone`：市场时区名
- `stale` / `source`

图：左轴 vol 点位，右轴标的相对涨跌；默认窗 **3M**；可选 `1M | 3M | 1Y | 3Y | 5Y`。

### 6.2 背离（配置化 if-else，不宣称统计显著）

默认阈值（可经 `config` 覆盖）：

| 状态 | 条件 |
|---|---|
| `down_no_panic`（下跌未显著恐慌） | 近 5 日标的累计收益 **< -3%**，且（`vol_percentile < 60` **或** 5 日 \|Δvol\| **< 1.0**） |
| `flat_but_panic`（无跌却恐慌） | 近 5 日标的累计收益 **> -1%**，且（`vol_percentile > 80` **或** 5 日 Δvol **≥ +2.0**） |
| `none` | 其余 |

页面展示对应中文人话；阈值只存在配置中，不写死在模板字符串逻辑之外。

### 6.3 全局 Regime 一句

基于各市场（非 stale 优先）的 `vol_percentile`：

- 统计处于高分位（默认 ≥70）、中、低（默认 ≤30）的市场个数；
- 生成一句中文总述（例如多数偏低 →「全球波动率整体偏低…」；若 A 股分位明显高于美股则点出相对差异）。
- 规则与文案模板放在 `config` + `metrics/regime.py`，保证可测。

页头另显示：**缓存生成时间（Asia/Shanghai）**。

## 7. 调度

| Job | 触发（建议，可按 VPS 当地调整） | 市场 |
|---|---|---|
| `asia_refresh` | 北京时间每个交易日 **17:30** | jp / hk / cn 三对 |
| `us_refresh` | 北京时间次日 **06:30**（美股常规收盘后） | us_spx_vix |

非交易日：任务仍可跑；若源无新日则 no-op 写盘。页面以各卡 `as_of` 为准，不假设「今日一定有新点」。

## 8. API（只读）

基础路径前缀：`/api`。全部需通过 HTTP Basic（与网页相同）。

| Method | Path | 说明 |
|---|---|---|
| GET | `/api/health` | 进程存活；**需要**与其它 API 相同的 Basic 鉴权 |
| GET | `/api/summary` | 全局 Regime 文案、缓存生成时间、各市场卡片摘要列表 |
| GET | `/api/markets` | 市场元数据列表（id、显示名、时区） |
| GET | `/api/markets/{id}` | 单市场卡片指标 + 背离 |
| GET | `/api/markets/{id}/series?range=3M` | 双轴图序列；`range ∈ {1M,3M,1Y,3Y,5Y}` |

错误约定：未知 `id` → 404；cache 缺失 → 503 并提示尚未完成首次刷新。JSON 字段使用稳定 snake_case，小程序不得依赖未文档化字段。

## 9. 前端

- 单页看板：页头（标题、全局 Regime、缓存时间）+ 市场卡片网格 + 选中市场的双轴图与窗切换。
- 风格参考 ETF Monitor：清晰层级、状态句优先，避免仪表盘堆砌；移动端可滚动可读。
- 数据只通过上述 API；Basic 鉴权由浏览器或 Nginx 处理。
- 页脚固定：「个人研究，不构成投资建议。」

## 10. 安全与部署

- 轻量云主机；TLS（Nginx 或 Caddy）。
- HTTP Basic；凭据放环境变量或 VPS 本地未提交文件（如 `.secrets`），**不得**提交到 git。
- 依赖安装与运行仅使用 `conda activate web4_vi` / `conda run -n web4_vi`。

## 11. 测试

- 单元：分位、5 日变化、背离三态、Regime 文案分支（用合成序列）。
- 适配器：对固定 fixture HTML/JSON mock，不在 CI 打真实外网（可另设手工集成脚本）。
- API：TestClient 读临时 cache 目录。
- 回归：改阈值后背离标签变化有快照或表驱动断言。

## 12. 后续（非 v1）

- 微信小程序消费同一 API
- HSI ↔ VHSI、更细背离、推送通知
- 与 `web4_option` 特征对齐（若需要）

## 13. 决策追溯

来自 2026-08-10 grilling：Q1=A … Q24=B（用途 Regime、公网个人、新仓、五市场对、ETF Monitor+背离人话、可编程源、Parquet、分市场 cron、VPS、FastAPI+cache、Basic、只读 API、SPX↔VIX、ETF↔QVIX、备源后陈旧降级、分卡 as-of、默认背离阈值、10 年回填、全局 Regime 句、Δvol 点数阈值、Excel 按需）。
