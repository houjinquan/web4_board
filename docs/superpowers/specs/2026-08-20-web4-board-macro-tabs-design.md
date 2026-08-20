# Web4 Board — 宏观观察 Tab 设计

**日期:** 2026-08-20  
**状态:** 已确认（grill-me 收敛）；实现计划见 `docs/superpowers/plans/2026-08-20-web4-board-macro-tabs.md`  
**仓库路径:** `web4_project/web4_board`  
**运行环境:** conda `web4_vi`

本文在现有「全球恐慌 / 风险偏好」看板之上，增加四个宏观观察 tab。波动率产品逻辑不变。

## 1. 目标与非目标

### 1.1 目标

打开看板默认仍落在波动率（日常交易入口）。宏观四个 tab 用表罗列关键美债/通胀/就业/增长数据，点行看历史折线，用来感受世界经济在发生什么。

成功标准：

- 五个 tab 可切换；默认 tab 是现有波动率首页（美国 / 亚太卡片）。
- 宏观表列：名称、最新值、前值、数据期；缺数显示「—」，不编造。数据期是序列观测日，不是 BLS/BEA 新闻稿时刻。
- 点行进入轻量详情：最新值、前值、数据期 + 一张按展示口径计算后的折线。
- 宏观刷新与亚盘/美盘行情刷新隔离；「刷新全部」仍只刷 7 对波动率。
- 本机 ingest，阿里云只读 cache/parquet（与现架构一致）。

### 1.2 非目标（v1 明确不做）

- 总览句、五个状态灯、宏观 Regime 文案
- 共识预期 / 经济日历
- Sahm 规则、黄金、把宏观塞进现有分位环 / 背离 / 多窗口统计壳
- 金十、AKShare `macro_usa_*`、Trading Economics 作为宏观源
- 用工业产值、Markit PMI 或其他近似序列冒充 ISM PMI
- 把宏观拉数绑进 `jobs.asia_refresh` / `jobs.us_refresh`
- 预期列、发布日自动弹窗

## 2. 信息架构

五个顶栏 tab（hash 路由）：

| tab id | 路由 | 内容 |
|---|---|---|
| `risk` | `#/` | 现有波动率首页。`#/m/{market_id}` 详情不变 |
| `rates` | `#/macro/rates` | 利率与流动性表 |
| `inflation` | `#/macro/inflation` | 通胀表 |
| `labor` | `#/macro/labor` | 就业表 |
| `growth` | `#/macro/growth` | 增长表 |

宏观详情：`#/macro/i/{indicator_id}`。

默认：无 hash 或 `#/` → `risk`。不记忆上次 tab。

顶栏 Regime 文案只描述波动率全球状态，切到宏观 tab 仍显示（不改语义）。宏观 tab 额外显示宏观 cache 生成时间（若有）。

管理员：

- 右上角「刷新全部」：现有 `POST /api/refresh` `{scope:"all"}`，只刷 7 对市场。
- 仅在宏观 tab / 宏观详情显示「刷新宏观」：`POST /api/macro/refresh`。
- 波动率卡片上的单市场刷新不变。

## 3. v1 指标清单与展示口径

表里的「最新值 / 前值」一律是**展示序列**的相邻两个有效观测，不是 FRED 原始指数（除非该指标本身就是水平值）。

### 3.1 利率与流动性（日频，单位 % 或百分点）

| indicator_id | 表名 | 展示 | 主序列 |
|---|---|---|---|
| `us_10y` | 10 年期美债收益率 | 水平 % | FRED `DGS10` |
| `us_10y2y` | 10Y−2Y 利差 | 百分点 | FRED `T10Y2Y` |
| `us_10y3m` | 10Y−3M 利差 | 百分点 | FRED `T10Y3M` |
| `us_tips_10y` | 10 年期 TIPS 实际收益率 | 水平 % | FRED `DFII10` |

利差主源用 FRED 现成序列；兜底时用同日 `DGS10−DGS2`、`DGS10−DGS3MO` 本地相减。

### 3.2 通胀（月频；每项两行）

| indicator_id | 表名 | 展示 | 计算 |
|---|---|---|---|
| `cpi_yoy` | CPI 同比 | % | NSA：`CPIAUCNS` 的 12 个月同比 |
| `cpi_mom` | CPI 环比 | % | SA：`CPIAUCSL` 的 1 个月环比 |
| `cpi_core_yoy` | Core CPI 同比 | % | NSA：`CPILFENS` |
| `cpi_core_mom` | Core CPI 环比 | % | SA：`CPILFESL` |
| `pce_yoy` | PCE 同比 | % | SA：`PCEPI` 同比（PCE 市场惯例用 SA） |
| `pce_mom` | PCE 环比 | % | SA：`PCEPI` 环比 |
| `pce_core_yoy` | Core PCE 同比 | % | SA：`PCEPILFE` |
| `pce_core_mom` | Core PCE 环比 | % | SA：`PCEPILFE` |
| `ppi_yoy` | PPI 同比 | % | 主序列 `PPIFIS`（Final Demand）同比 |
| `ppi_mom` | PPI 环比 | % | 同一 SA 序列环比 |

同比 = `(x_t / x_{t-12} - 1) * 100`。环比 = `(x_t / x_{t-1} - 1) * 100`。跳过缺失观测，按有效观测对齐 lag，不向前填月。

PPI 若 `PPIFIS` 不可用，允许改用 `PPIACO`，source 字段写实际序列 id。

### 3.3 就业

| indicator_id | 表名 | 展示 | 计算 |
|---|---|---|---|
| `nfp_change` | 非农就业人口变动 | 千人 | SA `PAYEMS` 的月差分 |
| `unemployment` | 失业率 | % | `UNRATE` 水平 |
| `claims` | 初请失业金人数 | 千人 | 周频 `ICSA` 水平 |

### 3.4 增长

| indicator_id | 表名 | 展示 | 计算 |
|---|---|---|---|
| `retail_mom` | 零售销售月率 | % | SA `RSAFS` 月环比 |
| `ism_mfg` | ISM 制造业 PMI | 点 | 仅当存在已核过的官方源 |
| `ism_services` | ISM 服务业 PMI | 点 | 同上 |

ISM：v1 **不实现刮取**。config 里保留条目；没有任何观测则**不出现在表中**（隐藏，不留永久空行）。禁止用 `INDPRO`、Markit/S&P Global PMI、金十旧数顶上。

### 3.5 波动率 tab

现有 7 对市场卡片与详情，零行为变化（路由、API、cache、刷新）。

## 4. 数据源与兜底

原则：官方源链路；失败则下一家；全部失败则该指标缺数。禁止静默换口径。

环境变量：

- `WEB4_FRED_API_KEY`：FRED。未配置则跳过 FRED，直接走兜底。
- 可选：`WEB4_BLS_API_KEY`（提高 BLS 限额，无 key 仍可调公开接口）。
- 可选：`WEB4_BEA_API_KEY`（PCE 兜底必需；无 key 则 PCE 只靠 FRED）。
- 可选：`WEB4_CENSUS_API_KEY`（零售兜底）。

### 4.1 每类链路

**利率 / TIPS / 利差**

1. FRED（上表序列）
2. [Treasury Daily Treasury Rates CSV](https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rate-archives)（无 key）。当年：`daily-treasury-rates.csv/{year}/all?type=daily_treasury_yield_curve&field_tdr_date_value={year}&page&_format=csv`；实际利率用 `daily_treasury_real_yield_curve`。列名按表头解析（`10 Yr`、`2 Yr`、`3 Mo`），不按列号。
3. 仅 `us_10y`：Yahoo `^TNX`（百分比；2Y/3M/TIPS 不用 Yahoo）

**CPI / Core CPI / PPI / 非农 / 失业率**

1. FRED
2. [BLS Public Data API](https://www.bls.gov/developers/)（CPI-U NSA/SA、CES 非农、LNS 失业率、PPI）

**PCE / Core PCE**

1. FRED
2. [BEA API](https://apps.bea.gov/api/)（需 key）

**零售**

1. FRED `RSAFS`
2. Census MARTS API（需 key 时走 key）

**初请**

1. FRED `ICSA`
2. 无第二官方 API 则缺数（不刮 DOL 网页，除非后续单独立项）

**ISM**

v1 无 ingest。以后若接入，必须是 ISM 官方或可核验转载，并在 config 里显式声明 provider。

### 4.2 禁止

- AKShare `macro_usa_*` / 金十
- 未核代码的 iFinD 猜测 ticker
- 用工业产值或其它 PMI 冒充 ISM
- 把预期值写进表

## 5. 存储与 cache

与市场对隔离，不复用 `parquet/{market_id}.parquet` 的 OHLC schema。

```text
data/parquet/macro/raw/{series_id}.parquet   # date, value, source
data/cache/macro/summary.json
data/cache/macro/indicators/{indicator_id}.json
data/cache/macro_refresh_status.json
data/.macro_refresh.lock
```

`series_id` 为稳定内部 id（如 `fred_dgs10`、`treasury_dgs10` 合并进同一逻辑序列名 `dgs10`）。同一经济量无论来自 FRED 还是 Treasury，upsert 到**同一** raw parquet（`dgs10.parquet`），`source` 列记录实际提供者。后到的同日覆盖。

展示指标在 `metrics/build_macro_cache.py` 由 raw 计算，不把同比/环比另存一份权威 parquet（计算廉价、口径集中）。

`summary.json` 形状：

```json
{
  "generated_at_bj": "2026-08-20 16:00:00",
  "groups": [
    {
      "id": "rates",
      "indicators": [
        {
          "id": "us_10y",
          "unit": "percent",
          "frequency": "daily",
          "latest": 4.19,
          "previous": 4.17,
          "as_of": "2026-08-19",
          "source": "fred",
          "missing": false
        }
      ]
    }
  ]
}
```

无观测的 ISM 不进入 `indicators`。其它配置了的指标若拉取失败：`missing: true`，`latest/previous/as_of` 为 null，表中仍占一行并显示「—」（与 ISM「从未有源则隐藏」不同：已配置且应有官方源的指标要暴露失败）。

详情 JSON：

```json
{
  "id": "cpi_yoy",
  "unit": "percent",
  "frequency": "monthly",
  "latest": 2.7,
  "previous": 2.8,
  "as_of": "2026-07-01",
  "source": "fred",
  "dates": ["2016-08-01", "..."],
  "values": [1.1, "..."]
}
```

`dates`/`values` 为展示口径全历史（最多 `backfill_years`，默认 10 年）。前端按 range 切片，不按股票交易日。

月度 `as_of` 用 FRED/BLS 观测期（通常为月初日）。i18n 表头为「数据期」，不要写成「公布日」。

## 6. Ingest 与刷新

新模块，不改 `ingest/orchestrator.refresh_market` 的市场对语义。

| 文件 | 职责 |
|---|---|
| `config/macro.json` | 指标、tab、raw 序列、transform、fallback 列表 |
| `config/__init__.py` | `load_macro()` dataclass |
| `ingest/macro_fred.py` | FRED observations |
| `ingest/macro_treasury.py` | Treasury CSV |
| `ingest/macro_bls.py` | BLS timeseries |
| `ingest/macro_bea.py` | BEA PCE |
| `ingest/macro_census.py` | Census 零售 |
| `ingest/macro_yahoo.py` | 仅 `^TNX` |
| `ingest/macro_orchestrator.py` | 按 raw 序列走 fallback，upsert parquet，重建 cache |
| `storage/macro_store.py` | macro parquet 读写 |
| `metrics/macro_transform.py` | 同比 / 环比 / 差分 |
| `metrics/build_macro_cache.py` | summary + 各 indicator JSON |
| `jobs/macro_refresh.py` | CLI：`python -m jobs.macro_refresh` |
| `api/macro_routes.py` | 只读 + 管理员刷新 |

刷新：

- 锁：`data/.macro_refresh.lock`，**不**与 `data/.refresh.lock` 共用。宏观与行情可并行。
- 进度：`data/cache/macro_refresh_status.json`（字段对齐现有 refresh_status：idle/running/done/failed）。
- 本机 `WEB4_BOARD_REFRESH_INGEST=1`：拉外网 → parquet → cache → `maybe_auto_sync`（已同步 `cache/` 与 `parquet/` 树，含 macro 子目录；排除 `macro_refresh_status.json` 与现有 `refresh_status.json` 一样不同步）。
- 阿里云 ingest 关：只按 parquet 重建 cache。
- 管理员 `POST /api/macro/refresh`：202 + 后台任务；抢不到锁 409。
- `GET /api/macro/refresh/status` 供前端轮询。
- 不纳入 asia/us 定时任务。需要定时时由本机任务计划单独调 `jobs.macro_refresh`（实现计划里写示例，v1 不强制改 Windows 计划）。

单条 raw 序列失败不中止整次刷新；失败记入该序列，最终 summary 反映 missing。整次 HTTP/解析崩溃才标 `failed`。

## 7. API

只读，匿名。刷新要管理员 JWT（与现网一致）。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/macro/summary` | 四组指标表数据；cache 未建返回 503 |
| GET | `/api/macro/indicators/{id}` | 详情含 `dates`/`values`；未知 id 或 missing 无历史返回 404 |
| GET | `/api/macro/refresh/status` | 宏观刷新进度 |
| POST | `/api/macro/refresh` | 管理员；无 body 或 `{}` |

现有 `/api/summary`、`/api/markets*`、`/api/refresh*` 行为不变。`RefreshRequest.scope` **不**增加 `macro`。

Pydantic 模型放 `api/schemas.py`：`MacroSummaryResponse`、`MacroIndicatorDetailResponse`。

## 8. 前端

仍是 `web/index.html` + `app.js` + `styles.css`，不迁 React。沿用现有字体/色板/tab 以外的组件语言。

- `index.html` 在 Regime 条与 `#app` 之间增加空节点 `<nav id="board-tabs">`；`renderHeader()` 写入五个 tab 按钮（i18n）。当前路由对应项为选中态。移动端横滑，不折成汉堡。
- `parseHash` 扩展：`m` → 市场详情；`macro` + group → 宏观表；`macro` + `i` + id → 宏观详情。
- `risk` tab：现 `renderHome()`。
- 宏观表：HTML table，一行一个 indicator；`missing` 时数值为「—」，行仍可点（详情页显示缺数文案）。ISM 未出现在 summary 则没有行。
- 宏观详情：返回链接到所属 tab；大数字最新值；前值、数据期；ECharts 单轴折线。Range 按钮复用 `1M`…`10Y`，按**日历**截断 `dates`（月频 1M 可能只有 1 个点，允许，不因此报错）。
- 不把宏观详情画成波动率那套分位环、KPI 卡、双轴、背离。
- i18n：`zh-CN` / `zh-TW` / `en` / `ja` / `ko` 同步加 `tabs.*`、`macro.*`、指标名、单位、`refresh.macro`。测试沿用 `tests/test_i18n.py` 键对齐。

## 9. 错误与空态

- 宏观 cache 不存在：宏观 tab 显示「尚无宏观数据」，不把整个首页打成 503（波动率 summary 仍可用）。
- 单指标 missing：表内「—」；详情「资料不可用」。
- FRED 无 key 且兜底成功：正常展示，`source` 为 treasury/bls/…。
- FRED 无 key 且无兜底（如仅 FRED 的序列）：missing。
- 宏观刷新失败：toast + banner，文案走 `refresh.failed`，不覆盖波动率刷新 banner 状态机（两套 status 分开读）。

## 10. 测试

conda `web4_vi` + pytest。HTTP 全部 mock，测试不打真 FRED。

覆盖：

- transform：同比/环比/非农差分的已知数列
- fallback：FRED 失败后 Treasury/BLS 被调用；金十路径不存在
- ISM：无 parquet → summary 不含该 id
- API：summary 形状；未知 indicator 404；非管理员 POST 刷新 401/403
- 刷新锁：宏观锁与行情锁互不阻塞（单测文件锁路径分开）
- i18n 五文件键集合相等

## 11. 配置示例（`config/macro.json` 语义）

每个 indicator：`id`、`tab`、`transform`（`level` | `yoy` | `mom` | `diff`）、`unit`、`frequency`、`raw`（指向 raw 序列 id）。每个 raw 序列：`id`、`fallbacks: [{provider, symbol}]`。

改 `macro.json` 后需跑宏观刷新或 `rebuild` 才能进 cache。

## 12. 与现系统边界

- 不修改 7 对 `config/markets.json`。
- 不把宏观行塞进 `summary.json` 的 `markets` 数组。
- `scripts/sync_to_aliyun.py` 已递归同步 `cache/` 与 `parquet/`；只需排除 `macro_refresh_status.json`，并确保成功宏观刷新后调用 `maybe_auto_sync`。
- README 增补：FRED key、宏观 job、tab 说明。
