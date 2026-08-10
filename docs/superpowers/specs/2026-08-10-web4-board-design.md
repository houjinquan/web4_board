# Web4 Board — 全球恐慌指数看板设计

**日期:** 2026-08-10（rev.2）  
**状态:** 已确认（rev.2）；实现计划见 `docs/superpowers/plans/2026-08-10-web4-board.md`  
**仓库路径:** `web4_project/web4_board`  
**运行环境:** conda `web4_vi`（禁止使用其它环境跑本项目）

## 1. 目标与非目标

### 1.1 目标（v1）

个人研究用、公网可访问的「全球恐慌 / 风险偏好 Regime」看板：自动拉取指数与对应波动率指数，计算分位与可选背离提示，通过网页与只读 API 展示。视觉与信息架构对齐 [ETF Monitor 美股市场状态](https://www.etfmonitor.cn/market-sentiment)。

成功标准：

- 打开页面即可看到全局一句 Regime + 各市场卡片（价位、分位、5 日变化、as-of）。
- 主图：标的相对涨跌 vs 恐慌指数（双轴）；副图：标的**已实现波动率**（实现波动率曲线）。
- 指标层（含背离）通过下拉开关控制展示/隐藏；**背离默认隐藏**。
- 交易时段内分市场增量刷新；单市场失败不拖垮整页。
- 只读 API 稳定，供后续小程序复用。

### 1.2 非目标（v1 明确不做）

- 微信小程序 UI（仅预留 API）
- 账号体系 / OAuth（仅 HTTP Basic）
- LanceDB 或向量检索
- 以 MSN 为唯一数据源
- 复杂统计背离模型或交易信号
- 与 `web4_option` 策略管线打通
- 投资建议或实盘下单

## 2. 市场对（v1）

共 **7 对**：

| id | 标的 | 波动率 | 时区 / 会话 | 备注 |
|---|---|---|---|---|
| `us_spx_vix` | S&P 500 (SPX) | VIX | America/New_York | VIX 由标普期权推导 |
| `us_ndx_vxn` | Nasdaq-100 (NDX) | VXN | America/New_York | VXN 为纳指 100 隐含波动率 |
| `jp_n225_jniv` | 日经 225 | JNIV | Asia/Tokyo | |
| `hk_hsi_vhsi` | 恒生指数 (HSI) | VHSI | Asia/Hong_Kong | |
| `hk_hscei_vhscei` | HSCEI | VHSCEI | Asia/Hong_Kong | 与 HSI 对并列展示 |
| `cn_50etf_qvix` | 510050 | 50ETF QVIX | Asia/Shanghai | QVIX 与 ETF 期权对齐 |
| `cn_300etf_qvix` | 510300 | 300ETF QVIX | Asia/Shanghai | |

每条时间序列至少包含：`date`, `underlying_close`, `vol_close`（以及源元数据，见 §5）。  
日内刷新时另维护 `latest` 快照字段（见 §7），用于交易时段卡片「现价」更新。

## 3. 架构

```text
web4_board/
  config/           市场表、阈值、源优先级、调度窗口、Basic 凭据路径
  ingest/           按市场的拉取适配器（主源 → 备源）
  jobs/             asia_refresh / us_refresh 入口
  metrics/          分位、5 日变化、已实现波动率、背离、全局 Regime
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

1. Cron 在**各市场交易时段**内触发 `jobs.asia_refresh`（每 5 分钟）或 `jobs.us_refresh`（每 30 分钟）。
2. `ingest` 拉取增量/最新报价，写入 `data/parquet/`（日频 bar）并更新 `latest` 快照。
3. `metrics` 计算指标，写入 `data/cache/*.json`。
4. FastAPI / 前端只读 cache；**不在 HTTP 请求路径上打外部行情源**。

**进程模型（VPS）**

- 常驻：`uvicorn`（**1 worker**）+ Nginx（TLS、Basic、静态缓存）。
- 定时：systemd timer 或 cron 调用 `conda run -n web4_vi python -m jobs.asia_refresh` / `jobs.us_refresh`。
- 刷新任务与 API **互斥写盘**（文件锁 / 原子 rename），避免读到半写 cache。

## 4. 数据源策略

原则：可编程、可复现优先；MSN 仅校对或最后兜底。

### 4.1 推荐优先级（实现时可微调，须落在 config）

| 市场 | 标的优先源 | Vol 优先源 | 备选 |
|---|---|---|---|
| SPX / VIX | Yahoo `^GSPC` | Yahoo `^VIX` 或 Cboe 日频 | 备源失败后保留旧缓存 |
| NDX / VXN | Yahoo `^NDX` | Yahoo `^VXN` | 同上 |
| N225 / JNIV | Yahoo `^N225` | 配置化有序列表 → MSN 兜底 | spike 锁定首源 |
| HSI / VHSI | Yahoo `^HSI` | 配置化有序列表 → MSN 兜底 | 同上 |
| HSCEI / VHSCEI | Yahoo `^HSCE` | 配置化有序列表 → MSN 兜底 | 同上 |
| 510050 / 50QVIX | AKShare ETF 日线 | AKShare `index_option_50etf_qvix` | |
| 510300 / 300QVIX | AKShare ETF 日线 | AKShare `index_option_300etf_qvix` | |

**日内 vs 日频：** 权威存储仍为**日频 Parquet**（收盘 bar）。交易时段任务额外拉「最新价/最新 vol」写入 cache 的 `latest` 字段；若源仅提供日频，则 `latest` 与最近一根 bar 相同，卡片不假装有 tick 级更新。

拉取失败时：

1. 尝试配置中的下一源；
2. 全部失败则**不覆盖**该市场已有 Parquet/cache；
3. 该市场卡片 `stale: true`，展示上次成功 `as_of`；其它市场正常。

首次部署回填目标约 **10 年**；源不足则拉全历史，UI 用 `percentile_window_years` 标注实际样本跨度。

## 5. 存储

- **权威:** 每市场 Parquet，日频，按 `date` 幂等 upsert。
- **派生:** `data/cache/summary.json`、`data/cache/markets/{id}.json`（卡片 + 主/副图序列 + 可选指标层）。
- **Excel:** 按需 CLI 导出到 `data/export/`。
- **不使用:** LanceDB、以 xlsx 为唯一写入源。

## 6. 指标与文案

### 6.1 单市场卡片（常驻）

- `vol_last`：最新波动率（交易时段优先 `latest`，否则最近日频收盘）
- `vol_change_5d`：相对 5 个交易日前的点数变化
- `vol_percentile`：近 **10 年**（或全样本）vol 收盘百分位
- `underlying_return_window`：所选图窗内标的相对起点累计涨跌幅
- `as_of` / `timezone` / `stale` / `source`

### 6.2 图表

**主图（默认展示）**

- 左轴：恐慌指数点位（VIX / VXN / JNIV / VHSI / VHSCEI / QVIX）
- 右轴：标的相对所选区间起点的累计涨跌幅（%）
- 默认窗 **3M**；可选 `1M | 3M | 1Y | 3Y | 5Y`

**副图（默认展示，主图下方）**

- 标的**已实现波动率**（Realized Volatility），与主图共用同一时间轴。
- 默认算法：**20 交易日滚动**对数收益标准差，**年化**（× √252），可配置 `realized_vol_window`（如 10 / 20 / 60）。
- 副图 Y 轴单位：**%**（年化波动率）；图例标注窗口（如「20 日已实现波动率」）。
- 目的：对照「市场实际波动」与「期权隐含恐慌（主图左轴）」的差异。

**指标层（下拉开关，与主/副图联动）**

前端提供「指标」下拉（或多选），每项可独立 **显示 / 隐藏**：

| 指标 id | 默认 | 说明 |
|---|---|---|
| `divergence` | **隐藏** | §6.3 背离状态与标注 |
| `vol_percentile_band` | 隐藏 | 可选：在副图或主图标注 vol 历史分位区间（v1 可只做卡片数字，此层 v1.1） |

切换仅影响前端渲染与 API 查询参数 `overlays=divergence`；**不改变**底层 cache 是否计算背离（始终预计算，便于开关即显）。

### 6.3 背离（配置化 if-else，不宣称统计显著）

默认阈值（`config` 可覆盖）：

| 状态 | 条件 |
|---|---|
| `down_no_panic`（下跌未显著恐慌） | 近 5 日标的累计收益 **< -3%**，且（`vol_percentile < 60` **或** 5 日 \|Δvol\| **< 1.0**） |
| `flat_but_panic`（无跌却恐慌） | 近 5 日标的累计收益 **> -1%**，且（`vol_percentile > 80` **或** 5 日 Δvol **≥ +2.0**） |
| `none` | 其余 |

**展示规则：**

- 卡片上**不默认**显示背离文案；用户从指标下拉打开 `divergence` 后，在图表上显示区间背景/标记点 + 卡片内一句人话。
- 阈值只存在配置中；文案模板与规则在 `metrics/divergence.py`，保证可测。

### 6.4 全局 Regime 一句

基于各市场（非 stale 优先）的 `vol_percentile`：

- 统计高分位（≥70）、中、低（≤30）市场个数；
- 生成一句中文总述（可点出 A 股 QVIX 与美股 VIX/VXN 的相对差异）；
- 规则在 `config` + `metrics/regime.py`。

页头显示：**缓存生成时间（Asia/Shanghai）**。

## 7. 调度

### 7.1 频率与窗口

| Job | 频率 | 运行窗口（北京时间，交易日） | 市场 |
|---|---|---|---|
| `asia_refresh` | **每 5 分钟** | 约 **08:00–17:00**（覆盖 A 股 / 港股 / 日经常规时段） | jp / hk（HSI+HSCEI）/ cn |
| `us_refresh` | **每 30 分钟** | 约 **21:30–次日 05:00**（覆盖美股常规与盘后初段） | us_spx_vix / us_ndx_vxn |

窗口外不跑定时任务（或 cron 入口 no-op），避免无效外网请求。

### 7.2 首次与收盘

- **首次部署：** 单独跑一次 `jobs.backfill_all`，拉满约 10 年历史日频，再进入日内调度。
- **日频落盘：** 各市场本地**收盘后**第一次成功刷新，将当日 bar 写入 Parquet；日内任务主要更新 `latest` 与 cache 指标。
- 非交易日：任务可触发但源无新 bar 则 no-op；页面以各卡 `as_of` 为准。

### 7.3 资源约束（配合 2C2G VPS）

- 同一时刻**最多一个 refresh job** 进程（锁文件）；`asia` 与 `us` 窗口不重叠，天然错峰。
- 单次 refresh 串行拉 7 对市场，避免并行 7 个 HTTP 客户端占满内存。

## 8. API（只读）

基础路径：`/api`；全部 HTTP Basic。

| Method | Path | 说明 |
|---|---|---|
| GET | `/api/health` | 进程存活；需 Basic |
| GET | `/api/summary` | 全局 Regime、缓存时间、各市场卡片摘要 |
| GET | `/api/markets` | 市场元数据（id、显示名、时区） |
| GET | `/api/markets/{id}` | 单市场卡片指标；含 `divergence` 字段（供 overlay 使用） |
| GET | `/api/markets/{id}/series?range=3M&overlays=` | 主图 + 副图（`realized_vol`）序列；`overlays` 可选 `divergence` |

`range ∈ {1M,3M,1Y,3Y,5Y}`。JSON 字段 snake_case。

## 9. 前端

- 单页：页头 + 市场卡片网格 + 选中市场的**主图 + 副图** + 时间窗切换 + **指标下拉**（背离默认关）。
- 风格参考 ETF Monitor；移动端可滚动。
- 数据只经 API；页脚：「个人研究，不构成投资建议。」

## 10. 安全与部署

- 轻量云主机 **2 核 2GB**（见 §11 容量评估）。
- TLS（Nginx 或 Caddy）；Basic 凭据放环境变量或 `.secrets`，**不得**提交 git。
- 仅 `conda activate web4_vi` / `conda run -n web4_vi`。

## 11. VPS 容量评估（2 核 2GB）

### 11.1 结论

**够用。** 对本项目（个人研究 + 少量熟人、预计算 cache、只读 API）属于舒适配置；无需为 v1 升配。

### 11.2 内存粗算

| 组件 | 常驻 / 峰值 |
|---|---|
| OS + 基础服务 | ~400–600 MB |
| Nginx | ~20–50 MB |
| uvicorn 1 worker + FastAPI | ~120–200 MB |
| Python 刷新任务（单次） | 峰值 ~200–400 MB（拉取+pandas，**短时可释放**） |
| Parquet + JSON cache（7 市场 × 10 年日频） | < 50 MB 磁盘；读入内存可忽略 |

刷新与 API **不同时占满峰值**（单 job 锁 + 1 worker），总占用通常 **1.0–1.4 GB**，2GB 有余量。  
**禁止** uvicorn `--workers 4` 或多进程并行 refresh，否则 2GB 会吃紧。

### 11.3 CPU 与调度负载

- `asia_refresh`：约 9h × 12 次/h ≈ **108 次/日**（5 分钟一次）
- `us_refresh`：约 7.5h × 2 次/h ≈ **15 次/日**（30 分钟一次）

单次任务若串行拉 7 对市场、每源 1–2 个 HTTP 请求，耗时多在 **5–30 秒**；对 2 核 CPU 压力很低，绝大部分时间空闲。

### 11.4 访问量预估（只读 API + Nginx 缓存 JSON）

在 **1 worker、响应为预生成 JSON（数十 KB 级）** 前提下：

| 场景 | 并发 / QPS | 说明 |
|---|---|---|
| 仅你本人 | 可忽略 | 完全无压力 |
| 5–20 人偶尔刷新 | 1–5 QPS | 轻松 |
| 50 并发读 cache | 可行 | 建议 Nginx `proxy_cache` 或 `expires 60s` 缓存 `/api/*` |
| 200+ QPS 持续 | 不推荐在本机硬扛 | 需 CDN / 更大实例；**超出 v1 目标** |

对你描述的「个人公网看板 + 后续小程序」，**2C2G 可支撑数十并发、日访问数千次**量级；瓶颈更可能在外网数据源限流，而非 VPS 算力。

### 11.5 若未来要扩

- 访问变大：Nginx 缓存 + Cloudflare 前置（仍 Basic 或改 Access）。
- 数据变大：保持日频 Parquet，勿存 tick。
- 内存紧张：refresh 与 API 分容器/分时跑，或升到 4GB。

## 12. 测试

- 单元：分位、5 日变化、**已实现波动率**、背离三态、Regime 文案。
- 适配器：fixture mock，CI 不打真实外网。
- API：`overlays=divergence`、副图 `realized_vol` 字段契约。
- 调度：窗口外 no-op、文件锁不并发写。

## 13. 后续（非 v1）

- 微信小程序
- `vol_percentile_band`  overlay
- 推送通知、与 `web4_option` 对齐

## 14. 决策追溯

- **2026-08-10 grilling：** Q1=A … Q24=B（初版共识）
- **2026-08-10 rev.2 用户优化：**
  - 新增 `us_ndx_vxn`、`hk_hsi_vhsi`（v1 共 7 对）
  - 主图 + 副图（标的已实现波动率）
  - 背离改为指标下拉 overlay，**默认隐藏**
  - `asia_refresh` 交易时段 **每 5 分钟**；`us_refresh` **每 30 分钟**
  - 2C2G VPS 评估见 §11
