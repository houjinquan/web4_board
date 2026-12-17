# Web4 Board

全球恐慌 / 风险偏好 Regime 看板：37 对「标的 ↔ 波动率指数」，分五块情绪板（指数 16 / 标普期限 6 / 美国个股 5 / 大类资产 6 / 债券 4），外加期权 tab 与宏观观察（利率 / 通胀 / 就业和增长 / 股权供应 / 资本开支 / 中国宏观）。`#/macro` 是宏观综合页，默认滚到利率分组。默认落地页仍是**指数情绪** tab（`us_spx_vix`）。

看板匿名可读。右上角可注册 / 登录（邮箱 + JWT）；仅管理员能触发刷新。

## 项目架构

本机负责拉行情、算指标、写 cache；阿里云只读 cache 对外提供 API 与静态页。刷新成功后，本机把数据和有改动的源码同步到服务器。

```
外网数据源（iFinD / Yahoo / AKShare / Investing）
        │
        ▼
   ingest/  按市场对拉取标的 OHLC + 波动率指数
        │
        ▼
   data/parquet/  日线落盘（按市场一份；A 股另存融资买入/成交额）
        │
        ▼
   metrics/  分位、已实现波动、背离、Regime、分窗口统计
   strategy/  P_V_LINK 策略入口（与 web4_option/strategy 对齐）
        │
        ▼
   data/cache/  summary.json + markets/{id}.json（前端直接消费）
        │
        ├── FastAPI（api/）只读 cache，匿名 GET；管理员 POST /api/refresh
        └── web/  静态页（hash 路由 + ECharts）
                    │
                    ▼  本机 ingest 成功后
              scripts/sync_to_aliyun  →  阿里云 /opt/projects/web4_board
```

| 角色 | 职责 |
|---|---|
| 本机 Windows | `WEB4_BOARD_REFRESH_INGEST=1`（默认）。登录 iFinD，打 Yahoo / AKShare / Investing；网页或手跑 CLI 刷新；成功后自动 scp |
| 阿里云 VPS | `WEB4_BOARD_REFRESH_INGEST=0`。不装 iFinD、不打 Yahoo。API 只读 parquet 重建 cache，或直接读已同步的 cache |
| 浏览器 | 匿名看首页 / 详情；注册登录后管理员可点「刷新」 |

刷新有两种路径（由 `ingest_enabled()` / **RefreshMode** 决定；波动率、宏观、期权价格共用）。波动率的宇宙与 skip 由 **VolRefreshPlan**（`build_vol_refresh_plan`）统一决定，HTTP 预览与后台执行共用同一套规则：

- **ingest 开**：`refresh_market` 拉外网 → upsert parquet → `rebuild_market_cache` → 写 cache → `maybe_auto_sync`；期权则 Yahoo upsert → `write_options_cache`
- **ingest 关**：只按已有 parquet 重建 board cache（波动率日度宇宙 + 日度利率；期权 `write_options_cache`），不打 Yahoo / 外网、不 scp；日度宇宙仍不含 50ETF / 300ETF

并发刷新用文件锁 `data/.refresh.lock`；进行中再请求返回 409。进度写在 `data/cache/refresh_status.json`；最近一次结果在 `data/cache/refresh_last.json`（`GET /api/refresh/last`）。宽刷新按北京自然日跳过已盖章的**单市场**（及 `rates`）；板戳仅摘要。「刷新本 tab」`force=false`；「刷新本标的」为强制单市场（或期权单 ticker）；「刷新亚盘」为强制 `scope=asia`（`job_group=asia` 且非 50/300ETF）。单市场失败不中断，终态 `done_with_errors`，成功盖章、失败撕章。

## 顶栏 tab

顶栏情绪与期权 tab：**指数情绪**（默认）/ **标普期限** / **美国个股情绪** / **大类资产情绪** / **债券情绪** / 期权。宏观综合页顶栏芯片为利率与流动性 / 通胀 / **就业和增长** / **股权供应** / **资本开支** / 中国宏观（共六枚），点击后滚到对应分组。点分组里的 family 卡片进入该 **Macro family panel**。五个情绪 tab 共用同一套详情页布局（总览分位可切 **5Y/10Y**（默认 5Y）、子 tab 芯片、详情三图、range / overlay）；总览与芯片**只含本 board 的市场**。路由仍 `#/m/{id}`，顶栏 active 由该市场 `board` 决定。标普期限打开落到 `us_spx_vix1d`，债券情绪打开落到 `us_tlt_vxtlt`。全球 Regime 高低计数**仅**指数板；A 股 vs 美股分位对比**仅** 50ETF、300ETF、SPX/VIX、NDX/VXN。

刷新（`POST /api/refresh`）：页头「刷新波动率与利率」→ 除 50ETF、300ETF 外的波动率 **以及日度利率**（`scope=all`）；页头「刷新亚盘」→ 日经/恒生/国企等亚盘组强制刷新（`scope=asia`，不含利率与融资比）；**指数情绪** tab 内刷新 → 该板除这两只外的市场 + 日度利率（`scope=board`, `board=index`）；**标普期限** / **美国个股** / **大类资产** / **债券情绪** tab 内刷新 → 仅该 board 市场，不含日度利率。这两只的卡片和历史保留。「刷新本标的」为 `scope=market`（强制），刷新 50ETF 或 300ETF 时仍会拉融资比。页头与指数板刷新不拉融资比；`backfill_all` 仍拉。日内亚盘/美盘自动调度已废弃。

设计见 `docs/superpowers/specs/2026-10-09-web4-board-sentiment-boards-design.md`。

## 宏观观察 tab

`#/macro` 与 `#/macro/{tab}` 是 **Macro overview**：利率、通胀、就业和增长（一组两张 family 卡：**就业**、**增长**）、股权供应、**资本开支**、中国宏观分组卡片；family 卡与指数情绪板同宽（`auto-fill` 网格，末卡不拉伸）。打开 `#/macro` 滚到利率；`#/macro/growth` 与 `#/macro/labor` 同为就业和增长分组；`#/macro/capex` 滚到资本开支分组，不自动打开 family 面板。点卡片进入 `#/macro/{tab}/{family}`。中国宏观综合页三张卡，面板是 `#/macro/cn/margin`、`#/macro/cn/ipo`、`#/macro/cn/holder`。利率、通胀、股权供应、资本开支、中国面板顶栏是该 tab 的 family 芯片；就业与增长面板顶栏是 **就业**、**增长** 两枚芯片，链到 `#/macro/labor/labor` 与 `#/macro/labor/growth`。股权供应 family 是 **全市场**，其后是跟踪个股 `USAR MP RKLB SPCX TSLA GOOGL AAPL IBM AMZN META MSFT ORCL`（不含 ETF 与 GS）。资本开支 family 是 **六家**（`six`），其后是 `AMZN GOOGL META MSFT ORCL SPCX`。美国宏观、股权供应与资本开支 **Macro family panel** 从第一张图起展示（无「数据摘要」、最新值条与摘要表）；中国面板仍保留折线与历史表。美国宏观与股权供应时间窗药丸：`1M` `3M` `6M` `1Y` `3Y` `5Y` `10Y` `20Y` `ALL`，默认 `3Y`；资本开支面板同一套药丸但默认 `10Y`，单独存储，不写回股权供应。`ALL` 为本地已存全序列（波动率主图仍最长 10Y，默认 6M）。全市场股权供应四张组合图：**股权发行与注销**（总发行/总注销线 + 净发行柱）、**股份回购与并购注销**（回购/并购柱 + 同比线）、**IPO募资**、**增发募资**（后两者柱 + 同比线），单位十亿美元；`eq_net` 在 EFA 空时用 FRED `BOGZ1FA103164155Q`，先把年化百万美元换成季度十亿。股权供应个股两张图：经营现金流 / 资本开支 / 现金流缺口组合，以及股份净发行柱 + 同比线（年同比仅在基期 &gt; 0 时绘制），不含指引或 2030 预测。资本开支 `six` 为六家年度对比柱（已发生 / 指引余量 / 预测）；公司面板为现金组合图加年度已发生/指引余量，不含股份净发行。`GET /api/macro/families/{id}` 一次返回族内序列（资本开支公司族用 `capex_{TICKER}`）。旧 `#/macro/i/...` 重定向到所属 family；就业序列进 `#/macro/labor/labor`，增长序列进 `#/macro/labor/growth`。利率另含 **债务规模**（GFDEBTN / FYGFDPUN / 债务·GDP）与 **联储持仓**（TREAST，万亿 USD）；增长含美国实际 GDP 同比；初请失业金以千人入库；族可设 `ui_hidden`（如 10Y−1Y）仅前端隐藏。首页宏观摘要净发行卡片链到 `#/macro/supply/market`。搜索 combined tab 名与 就业/增长 等本地化词 → `#/macro/labor`；family id `labor` / `growth`（大小写不敏感）→ 对应面板。搜索 `GOOGL` 同时返回 `#/macro/supply/GOOGL`、`#/macro/capex/GOOGL` 与 `#/options/GOOGL`；`META` / `MSFT` / `ORCL` 有股权供应与资本开支，无期权命中。期权详情页不展示公司现金图。

数据主源 FRED，兜底财政部 CSV / BLS / BEA / Yahoo（仅 10Y）。股权供应全市场主源 Fed EFA CSV；个股主源 SEC companyfacts，失败时 Yahoo 基本面与股数变化兜底。宏观刷新与行情刷新隔离：锁 `data/.macro_refresh.lock`，进度 `data/cache/macro_refresh_status.json`，API `POST /api/macro/refresh`。「刷新宏观」刷月度/季度（及周度初请）等非日度序列，并拉股权供应（EFA + 十二只现金 `USAR MP RKLB SPCX TSLA GOOGL AAPL IBM AMZN META MSFT ORCL`）、资本开支与中国宏观。宏观综合页不显示「刷新本 tab」。family 面板的「刷新本 tab」只刷该 tab：利率/通胀不含日度收益率；就业或增长面板会同时刷 labor 与 growth 序列；股权供应刷 EFA 与十二只现金；资本开支刷六只现金（`AMZN GOOGL META MSFT ORCL SPCX`）并重载手工表 `config/capex_guidance.json` 与 `config/capex_forecast.json`（同日戳也会重载表）；任一中国面板刷整份中国 cache。日度利率刷新不拉公司现金。宏观 raw **默认增量拉取**（按系列 `last_date` + 日/周/月/季不同 overlap）；HTTP「刷新宏观」与已有 parquet 上的面板刷新始终增量，**不会**把本地最早日期前推到 1939。本地**尚无**该序列 parquet 时，首次「刷新宏观」/「刷新本 tab」或本机 `python -m jobs.macro_refresh --force-full` 与空库种子一致，从宏观全窗地板 `1939-01-01`（按各源可用起点）拉取。若要在已种子化的本机**拉长**本地历史（含日度利率，供 `ALL` 展示更长窗口），运行 `python -m jobs.macro_refresh --force-full --all`；未跑完前 `ALL` 仍只覆盖当前本地约 20 年窗。波动率 OHLC 的 `backfill_years`（20 年）不变。新增 10Y−1Y 利差需本机刷日度利率（页头「刷新波动率与利率」、指数情绪 tab 刷新，或 `python -m jobs.macro_refresh --daily`）。

### 设置 `WEB4_FRED_API_KEY`（本机）

1. 免费申请密钥：打开 [FRED API Keys](https://fred.stlouisfed.org/docs/api/api_key.html)，登录 St. Louis Fed 账号后创建 API Key（32 位）。
2. **只在 Windows 本机设置**（阿里云不拉 FRED）。任选一种：

**A. 当前终端临时（关掉窗口即失效）**

```powershell
cd c:\Users\13127\PycharmProjects\web4_project\web4_board
set WEB4_FRED_API_KEY=你的32位FRED密钥
conda run -n web4_vi python -m jobs.macro_refresh
```

**B. 用户环境变量（推荐，任务计划 / 新开终端都生效）**

- 系统设置 → 搜索「环境变量」→「用户变量」→ 新建  
  - 变量名：`WEB4_FRED_API_KEY`  
  - 变量值：你的 FRED 密钥  
- 或 PowerShell（当前用户，永久）：

```powershell
[System.Environment]::SetEnvironmentVariable("WEB4_FRED_API_KEY", "你的32位FRED密钥", "User")
```

设完后**重新打开**终端，再跑：

```powershell
cd c:\Users\13127\PycharmProjects\web4_project\web4_board
conda run -n web4_vi python -m jobs.macro_refresh
```

未设置该变量时，利率仍可走财政部 CSV / Yahoo 兜底；通胀、就业、PCE 等多数序列会缺数。可选补充：`WEB4_BLS_API_KEY`、`WEB4_BEA_API_KEY`、`WEB4_CENSUS_API_KEY`。

设计见 `docs/superpowers/specs/2026-08-20-web4-board-macro-tabs-design.md`、`docs/superpowers/specs/2026-08-21-web4-board-ui-optimize-design.md`、`docs/superpowers/specs/2026-08-21-web4-board-ui-polish-design.md`、`docs/superpowers/specs/2026-08-21-web4-board-macro-incremental-ingest-design.md` 与 `docs/superpowers/specs/2026-12-16-macro-ui-overview-charts-design.md`。

## 目录说明

数据来源、全量与增量规则的给人看的快照：[`docs/data_ingest/CURRENT.md`](docs/data_ingest/CURRENT.md)。它是派生说明，和代码冲突时以配置与刷新函数为准。

```
web4_board/
├── api/                 FastAPI 应用：只读 cache、鉴权、后台刷新
│   ├── main.py          创建 app、挂静态 web/、API 禁缓存
│   ├── routes.py        /api/health|summary|markets|refresh
│   ├── refresh_service.py  刷新/重建 cache、写进度、触发同步
│   ├── auth.py          JWT、bcrypt、管理员校验、ingest 开关
│   ├── auth_routes.py   注册 / 登录 / 忘记密码
│   ├── user_store.py    SQLite 用户与重置令牌（data/auth.sqlite）
│   └── schemas.py       请求/响应 Pydantic 模型
├── config/              市场对与阈值（改完需 markets_cache_rebuild）
│   ├── markets.json     37 对标的 ↔ 波动率指数、board 及数据源
│   ├── settings.json    分位窗口、背离阈值、亚/美盘时段
│   └── __init__.py      加载为 dataclass
├── ingest/              外网拉取（仅本机）
│   ├── orchestrator.py  按市场选数据源、upsert parquet、重建 cache
│   ├── ifund.py         同花顺 iFinD：沪深融资比（行情 SPX/VIX 已改 Yahoo）
│   ├── yahoo.py         yfinance OHLC
│   ├── akshare_cn.py    A 股 ETF + QVIX（东财→新浪→Yahoo）
│   ├── vol_indices.py   亚洲波动率：Yahoo 失败则 Investing
│   ├── investing_hk.py  Investing historical API，Playwright 兜底
│   ├── margin_ratio.py  融资买入/成交额：iFinD 优先，失败 AKShare
│   └── base.py          IngestResult 统一返回结构
├── metrics/             由 parquet 算出看板 JSON（不打外网）
│   ├── build_cache.py   市场详情 + 首页 summary
│   ├── series.py        各时间范围序列、OHLC、背离标记
│   ├── percentile.py    滚动分位
│   ├── realized_vol.py  年化已实现波动
│   ├── divergence.py    下跌未恐慌 / 无跌却恐慌
│   ├── regime.py        全球 Regime 文案
│   ├── market_regime.py 单市场 vol 高低区 + 5 日方向
│   └── window_stats.py  分窗口统计表
├── strategy/            P_V_LINK 策略入口（与 web4_option/strategy 对齐）
│   └── p_v_link.py      六叙事 + short/long/ls 仓位
├── backtest/            P_V_LINK 回测（次日开盘；JSON + Excel）
│   ├── engine.py        仓位 → 权益 / 夏普 / MDD
│   ├── runner.py        市场 × 4 策略（标准 ATR）
│   ├── export_excel.py  summary + pivot sheets
│   └── __main__.py      `python -m backtest`
├── storage/             落盘与导出
│   ├── parquet_store.py 市场日线 parquet
│   ├── margin_store.py  A 股融资比 parquet
│   ├── file_lock.py     刷新互斥锁、原子写 JSON
│   └── export_xlsx.py   导出 Excel
├── jobs/                本机 CLI 与正式数据任务入口
│   ├── backfill_all.py  首次/补历史；也提供分组刷新
│   ├── asia_refresh.py  亚盘窗口内手跑增量
│   ├── us_refresh.py    美盘窗口内手跑增量
│   ├── schedule.py      是否落在亚/美盘时段
│   ├── markets_cache_rebuild.py 不打外网，按 parquet 重建市场 cache + summary
│   └── options_cache_rebuild.py 期权 tab cache（Yahoo OHLC → geometry）
├── scripts/             运维脚本（同步、改密、探源）
│   ├── sync_to_aliyun.py  scp cache/parquet；源码哈希变了才重启 API
│   └── set_password.py  应急改密（不发信）
├── web/                 静态前端（FastAPI StaticFiles 挂载）
│   ├── index.html       壳：页头、hash 路由容器、登录弹层
│   ├── js/              ES modules（无构建）
│   │   ├── app.js       入口：hash 路由、刷新轮询、启动
│   │   ├── state.js     共享状态与常量
│   │   ├── core.js      i18n、API、鉴权、主题、页头
│   │   ├── charts.js    ECharts 主题/图例/实例
│   │   ├── risk.js      波动率看板、K 线、策略 overlay
│   │   ├── overview.js  情绪/期权/宏观综合页
│   │   └── macro.js     宏观 family 面板与股权供应图
│   ├── styles.css
│   └── i18n/            zh-CN / zh-TW / en / ja / ko
├── data/                运行时数据（不同步 auth.sqlite）
│   ├── parquet/         日线与融资比
│   ├── cache/           看板 JSON + refresh_status.json + refresh_stamps.json + refresh_last.json
│   └── auth.sqlite      用户库（仅本机/服务器各自一份）
├── tests/               pytest
├── deploy/              Nginx 示例
└── docs/                设计稿与实现计划
```

关键函数入口：

| 场景 | 入口 |
|---|---|
| 拉一个市场并写 cache | `ingest.orchestrator.refresh_market` |
| 由 parquet 生成详情 JSON | `metrics.build_cache.rebuild_market_cache` |
| 首页 Regime + 卡片 | `metrics.build_cache.rebuild_summary` |
| 管理员点刷新 | `POST /api/refresh` → `api.refresh_service.run_refresh_*` / `run_rebuild_*` |
| 本机同步到阿里云 | `scripts.sync_to_aliyun.maybe_auto_sync` |
| 重建市场 cache（不打外网） | `python -m jobs.markets_cache_rebuild` |
| 重建期权 tab cache | `python -m jobs.options_cache_rebuild` — 对 Yahoo OHLC 跑 `compute_p_v_link`，写入 `geometry` 供兄弟项目 `web4_option` `P_OPTION_LINK_V2` 价格门 |

## Setup

```bash
pip install -r requirements.txt
```

本机启动前设置：

```bash
cd c:\Users\13127\PycharmProjects\web4_project\web4_board
conda activate web4_vi

set WEB4_BOARD_JWT_SECRET=xK9_mQ2vL8zP4aW7bY1cR3dT5eF6gH0jK1lM2nO3pQ4
set WEB4_BOARD_ADMIN_EMAIL=13127891253@163.com
set WEB4_IFUND_USER=wkjfwz025                      
set WEB4_IFUND_PASSWORD=7TT5Ge5c
set WEB4_FRED_API_KEY=24612c7c2f20144b13f7865c3d0840eb

uvicorn api.main:app --host 127.0.0.1 --port 8080 --workers 1
```

`WEB4_IFUND_USER` / `WEB4_IFUND_PASSWORD` / `WEB4_FRED_API_KEY` 只在 **Windows 本机** 配置（任务计划 / 用户环境变量均可）。阿里云不要登录 iFinD，也不要安装 `iFinDPy`，也不要配置 FRED key（宏观由本机拉完后同步 cache）。

`WEB4_BOARD_REFRESH_INGEST` 默认开启（本机打 iFinD / Yahoo / AKShare）。阿里云必须设为 `0`。
本机 ingest 成功后会自动把 **数据（cache/parquet）和源码** scp 到阿里云；源码哈希没变则不重启 `web4-board-api`。若只想同步、不要自动 scp，设 `WEB4_BOARD_AUTO_SYNC=0`。

## 首次回填

需要外网访问 Yahoo / AKShare 等数据源（在本机跑，不要在阿里云打 Yahoo）：

```bash
conda run -n web4_vi python -m jobs.backfill_all
```

## 标的 OHLC 审计与修复

先统计缺 open/high/low 的坏行（只看标的，不含波动率指数）：

```bash
conda run -n web4_vi python -m jobs.audit_ohlc
conda run -n web4_vi python -m jobs.audit_ohlc --market hk_hscei_vhscei
```

报告写入 `data/cache/ohlc_audit.json`。按报告选择修复范围（全窗重拉 + 字段级合并，不删 parquet）：

```bash
conda run -n web4_vi python -m jobs.repair_ohlc --market hk_hscei_vhscei
conda run -n web4_vi python -m jobs.repair_ohlc --all
conda run -n web4_vi python -m jobs.repair_ohlc --all --sync   # 可选：修完后 scp 阿里云
```

修复后再次 `audit_ohlc` 验收：全历史覆盖率 ≥99%，近 1Y =100%。默认 **不会** 自动 sync；加 `--sync` 或确认后手动：

```bash
conda run -n web4_vi python -m scripts.sync_to_aliyun
```

日常增量：字段级合并；overlap 内标的坏行会触发短窗 **heal**（默认近 90 天重拉，不是立刻 20Y）；标的 OHLC 覆盖率 &lt;80% 仍升全量 backfill。每次 refresh 结束会删除标的缺 OHLC 的脏行，并在日志打出审计 WARNING（不中断刷新）。健康历史上禁止用 Yahoo close-only fallback 覆盖。

## 刷新（本机）

日内亚盘/美盘按间隔自动刷新**已废弃**；请关掉本机 Task Scheduler（或旧 systemd timer）里对 `jobs.asia_refresh` / `jobs.us_refresh` 的周期触发。窗口内手跑 CLI 仍可用：

```bash
conda run -n web4_vi python -m jobs.asia_refresh   # 亚盘窗口内手跑增量
conda run -n web4_vi python -m jobs.us_refresh     # 美盘窗口内手跑增量
conda run -n web4_vi python -m jobs.macro_refresh  # 非日度宏观增量（通胀/就业/增长等）
conda run -n web4_vi python -m jobs.macro_refresh --daily  # 仅日度利率
conda run -n web4_vi python -m jobs.macro_refresh --force-full --all  # 全部宏观全量（含日度）；已种子化本机拉长历史用此命令
```

日常增量也可用网页管理员刷新（「刷新本标的」/「刷新本 tab」/「刷新波动率与利率」等）。成功后会自动同步到服务器（数据 + 有改动的源码）。也可手动：

```bash
conda run -n web4_vi python -m scripts.sync_to_aliyun
```

应急改密（不发信）：

```bash
conda run -n web4_vi python -m scripts.set_password --email 13127891253@163.com --password '12345678'
```

## 本地 API

浏览器访问 `http://127.0.0.1:8080`（无需登录即可看看板）。用 `WEB4_BOARD_ADMIN_EMAIL` 注册后，右上角可见刷新按钮。

本地调试忘记密码可设 `WEB4_BOARD_EXPOSE_RESET_TOKEN=1`，弹层会带回重置令牌。

- 首页：`#/` 或 `#/m/{id}`（默认 `#/m/us_spx_vix`；指数板仍可按美国 / 亚太分组浏览）
- 详情：`#/m/{id}`（仪表盘、分区间统计、主副图、两张日 K）
- 语言：页头切换简体 / 繁體 / EN / 日本語 / 한국어（记在浏览器 localStorage）
- 后端字段变更后重建 cache（不打外网，需已有 parquet）：

```bash
conda run -n web4_vi python -m jobs.markets_cache_rebuild
```

补历史 OHLC 需再跑 `python -m jobs.backfill_all`。页脚免责声明随语言变化。

## 测试

```bash
conda run -n web4_vi pytest tests/ -v
```

## Excel 导出

```bash
conda run -n web4_vi python -m storage.export_xlsx --market all
```

## VPS 部署（2C2G）

- 代码目录：`/opt/projects/web4_board`
- Python：`/opt/projects/web4_board/.venv`
- API：`systemctl` 服务 `web4-board-api`（uvicorn **1 worker**，`127.0.0.1:8080`）
- `/etc/web4-board.env`：`WEB4_BOARD_JWT_SECRET`、`WEB4_BOARD_ADMIN_EMAIL`、`WEB4_BOARD_REFRESH_INGEST=0`
- 不再部署亚盘/美盘日内 timer（仓库已移除 `web4-board-asia.timer` / `web4-board-us.timer`）；若主机上仍有旧 unit，请 `systemctl disable --now` 停掉
- SSH 主机别名：`aliyun`（本机 `~/.ssh/config`）
- 参考 `deploy/` 下 Nginx 示例（无 HTTP Basic）

### 日常发布：本机刷新后自动同步

本机手跑 `asia_refresh` / `us_refresh`、回填、以及网页「刷新」在 ingest 开启时，成功后会调用 `python -m scripts.sync_to_aliyun` 等价逻辑：推送 `data/cache` 与 `data/parquet`，若源码有变更再 scp `api config ingest jobs metrics storage scripts web requirements.txt README.md` 并 `systemctl restart web4-board-api`。不同步 `auth.sqlite`。

仍可手动：

```powershell
cd c:\Users\13127\PycharmProjects\web4_project\web4_board
conda run -n web4_vi python -m scripts.sync_to_aliyun
```

默认 SSH 主机 `aliyun`、远程根目录 `/opt/projects/web4_board`。需要覆盖时：

```powershell
conda run -n web4_vi python -m scripts.sync_to_aliyun --host aliyun --remote-root /opt/projects/web4_board
```

## P_V_LINK（六叙事 × 价格×波动率）

旧称「策略1」= 现名 **P_V_LINK**（纯重命名）。分类真源是**叙事**（6 + `none`），不是旧四格。同一条日线驱动只空 / 只多 / 多空（`book=ls` 按叙事表一次解释）。多空各四操作 `open` | `flat` | `stop` | `hold`（+ `none`）；日线字段 `narrative` + `short_op` + `long_op`；兼容字段 `cell == short_op`（硬切，不再使用 `cover` / `build`）。

| 叙事 `narrative` | 中文 | short_op | long_op |
|------------------|------|----------|---------|
| `bottom` | 经典大底 | `flat` | `open` |
| `top` | 经典大顶 | `open` | `flat` |
| `short_slaughter` | 空头屠宰场 | `stop` | `hold` |
| `up_stable` | 市场稳定向上 | `stop` | `open` |
| `coil_build` | 暗度陈仓 | `open` | `flat` |
| `dull_knife` | 钝刀割肉 | `open` | `stop` |
| `none` | 无名 | `none` | `none` |

互斥全序：`bottom → top → short_slaughter → up_stable → coil_build → dull_knife → none`。

道琼斯、纳斯达克 100、罗素 2000、发达市场、日经 225 的叙事和三本账跟随标普 500 的信号，下一根当地开盘成交；这五只的价格、波动率和通道仍用本地行情。

指数情绪顶栏 14 只另有 **B_V_LINK**：多头在仓满仓该指数，多头空仓满仓伯克希尔 B 类。美股时段的指数与伯克希尔在同一根下一开盘对调；日经、恒指、国企先平旧腿，再在新腿的下一根开盘买进，中间为现金。详情图和指数板收益看得到这条策略。伯克希尔只有一条拆股调整后的日更价格，写在 `data/parquet/brk_b.parquet`，不进市场列表，也不单独开页。页头日更、指数板刷新、以及任一指数卡片刷新都会拉它。50ETF、300ETF、VIX 没有这条账。

`us_ibit_bitvx` 详情另叠 **MSTR**：主图右轴收盘折线，买卖点跟 IBIT 策略信号；其下有 IBIT/MSTR 同信号双收益图。价格在 `data/parquet/mstr.parquet`（Yahoo `MSTR`，拆股调整），不进市场列表。资产板刷新与该卡 ↻ 会拉它；失败不挡 IBIT。须先有 parquet 再 rebuild 该市场 cache。

**门槛（摘要）：**  
- `bottom`：`price_state==down` +（`price_state_days≥min_trend_days`（默认 5）或 `price_move_5d_atr < -bottom_move_atr_mult`（默认 4））+ 价下一级脉冲 + vol 上一级 + `(L1≥90 ∨ L3≥80)`  
- `top`：`up` + `price_state_days≥min_trend_days`（默认 5）+ `(close[t]−close[t−5])/ATR[t−2]>5` + 三日窗内至少两日价上一级（当日必有），且至少一日价上**二级**；不看 vol
- `short_slaughter`：`price_state∈{up,down}` + 价/vol 向上最高档均 ≥1 且非恰好 `(1,1)`（至少一边 ≥2），且非 `(L1≤10 ∨ L3≤20)`（suppress 仅挡本叙事；`range`/`None` 不进）  
- `up_stable`：`up` + `(L1≤70 ∨ L3≤60)`（可配）+ `vol_state∈{range,down}`  
- `coil_build`：横盘 coil + **非**价上一级 + **非**价下一级 + vol 上一级 + `(L1≤80 ∨ L3≤70)`  
- `dull_knife`：`down` + `(L1≤70 ∨ L3≤60)` + `vol_state∈{range,up}`  

L 门槛在 `config/settings.json` → `p_v_link` 各自独立。`bottom` / `coil_build` 脉冲只认**一级**；`short_slaughter` 用最高档并排除 `(1,1)`；`top` 要三日窗内至少两日一级（当日必有）+ 至少一日二级 + 5 日涨幅>5·ATR。二/三级（1.5× / 2× ATR，嵌套）仍写入 daily 与 tooltip。

**脉冲：** 唯一标准 ATR 账：上 `TR>k·ATR ∧ Δ>0`，下 `TR>k·ATR ∧ Δ<0`（`k∈{1,1.5,2}`）。Overlay 正名为 `p_v_link_ls` / `p_v_link_ol` / `p_v_link_os`（映射内部账本 `ls` / `long` / `short`）。
**状态：** `price_state` / `vol_state` 均为 sticky Donchian（N=20，2×ATR 粘性）；`vol_state` 被 `up_stable` / `dull_knife` 消费。  
**仓位：** 单边 `open` 空仓开、有仓不动；`ls` 下 `up_stable`/`dull_knife` flat 亦可开，且 `ls_reverse_up_stable` / `ls_reverse_dull_knife` 默认开（屠宰反手默认关）。  
L1/L3 为 vol 近 1y/3y 分位（L1 最少 200 样本，L3/W 最少 252）；W 近 3y，收敛阈值 70。

收盘 ATR 账退役并正名归并后，**必须 rebuild market cache**；否则 series API 会因缺少 `p_v_link_ledger: "tr"` 返回 409。改门槛、脉冲定义或 `vol_state` 消费后也须重建（不打外网）：

```bash
conda run -n web4_vi python -m jobs.markets_cache_rebuild
```

改名真源：`docs/superpowers/specs/2026-09-24-strategy-rename-design.md`。叙事基线（历史文件名保留）：`docs/superpowers/specs/2026-09-15-web4-board-strategy1-narratives-design.md`；bottom/top 天数补丁：`docs/superpowers/specs/2026-09-16-web4-board-bottom-top-trend-days-design.md`；coil/top 涨幅补丁：`docs/superpowers/specs/2026-09-17-web4-board-coil-top-move-design.md`；稳定/钝刀空仓可开：`docs/superpowers/specs/2026-09-17-web4-board-hold-open-design.md`；标准 ATR 单账归并：`docs/superpowers/specs/2026-09-18-web4-board-retire-close-atr-design.md`。派生快照：`docs/strategy_change_log/CURRENT.md`。

### 策略修改后要执行的命令

在项目根目录 `web4_board`、已 `conda activate web4_vi`（或统一用 `conda run -n web4_vi`）时：

```powershell
cd c:\Users\13127\PycharmProjects\web4_project\web4_board

# 1) 策略逻辑 / settings 门槛 / 脉冲 / vol_state 消费有变 → 重建看板 cache（不打外网）
conda run -n web4_vi python -m jobs.markets_cache_rebuild

# 2) 可选：跑策略单测
conda run -n web4_vi pytest tests/test_p_v_link.py tests/test_backtest_engine.py tests/test_backtest_runner.py -q

# 3) 重跑回测对比（读 parquet，不依赖 cache；写出 JSON + Excel）
conda run -n web4_vi python -m backtest
# 单市场 / 从指定日起硬截断 bars（含当日）：
# conda run -n web4_vi python -m backtest --market us_spx_vix
# conda run -n web4_vi python -m backtest --start 2020-01-01

# 4) 若本机要同步到阿里云看板（改了 metrics/web/config 等源码或 cache）
conda run -n web4_vi python -m scripts.sync_to_aliyun
```

| 改了什么 | 必跑 | 建议 |
|----------|------|------|
| `strategy/p_v_link.py` 或 `config/settings.json` → `p_v_link`（门槛/脉冲/`vol_state`/叙事） | `markets_cache_rebuild` | `pytest` + `python -m backtest` |
| 仅 `ls_reverse_*` 或回测成交假设（`backtest/`） | `python -m backtest` | 不必 rebuild（反手只影响仓位解释/回测，看板默认 settings 若也改了则仍要 rebuild） |
| 前端展示文案 / i18n | 无 | 同步源码即可 |
| 要上线阿里云 | `sync_to_aliyun` | 先完成本机 rebuild（若需要） |

回测产物：`data/backtest/summary.json`、`data/backtest/comparison.xlsx`（表头中英双语；收益/夏普/回撤等为 `0.00%` 格式）。`data/` 在 `.gitignore` 中，请用资源管理器打开该路径。

### 策略优化 tab

管理员在本机打开 `#/tune`（顶栏「策略优化」）。匿名用户看不到这个 tab。阿里云 `WEB4_BOARD_REFRESH_INGEST=0` 时，`GET /api/tune/catalog`、`POST /api/tune/preview`、`POST /api/tune/keep` 都返回 403。

可选市场 catalog **仍仅原 7 对指数**（不含巴西 / 新兴市场 / 个股 / 大类资产）；新市场有详情页策略 overlay，不进调参列表。

确认只对勾选的市场 × 账本做草稿对比：已提交的 `p_v_link` 对一个新整数值，费用 5bp、次日开盘，八个窗口（1M / 3M / 6M / 1Y / YTD / 3Y / 5Y / 10Y，默认 1Y）的权益曲线和总收益、年化、夏普、最大回撤一次算完。确认不写 `config/settings.json`，也不重建 cache。

保留只提交最近一次确认的那一个键，写入本机 `settings.json` 并对 `load_markets()` 返回的全部市场重建看板 cache，不同步阿里云。重建失败会把该文件字节改回。`data/.refresh.lock` 被占用时保留返回 409，不改配置。不保留只清掉页面上的对比。

允许的键：`atr_n`、`donchian_n`（2–250），`min_trend_days`（1–60），`bottom_move_atr_mult`（1–20），`width_pct_max` 与十条叙事 L 门槛（0–100）。

### P_V_LINK 回测对比说明

对 `load_markets()` 全部市场（缺 parquet 的会跳过）、唯一标准 ATR 账、策略 `short` / `long` / `ls`（沿用 settings 的 `ls_reverse_*` 默认）/ `ls_rev_all`（三反手全开）跑合成仓位回测：信号日定仓 → **次日开盘**成交（缺 open 回退 close），`fee_bps=5`，反手扣 2×fee；输出总收益/年化/夏普(rf=0,√252)/权益 MDD 与 buy&hold 对照。命令见上一节。

详情页 `strategy_windows` 的 `p_v_link_*` 与上述回测 / `#/tune` **同一真源**（次日开盘、5bp）。区间按钮是全历史权益上的 **Return window** 切片（带着窗前仓）。`#/tune` 额外有 **OOS**（最近 2 日历年）只作报告、不要用来 keep 参数。Donchian / Turtle / MSTR / 期权信号窗仍用各自原来的模拟器。

成本压力：`conda run -n web4_vi python -m backtest --stress` → `data/backtest/stress_summary.json`（5bp / 10bp / 15bp / 延迟+1）。看板曲线不改。

标的 Yahoo OHLC 默认 **复权**；波动率指数不复权。口径切换后须 **backfill** 重拉（`replace_bars` 整段覆盖），再 `markets_cache_rebuild`。

## 市场对

### 指数情绪（`board=index`，16）

| id | 标的 | Vol | 主数据源 |
|---|---|---|---|
| us_dji_vxd | DJI | VXD | Yahoo |
| us_spx_vix | SPX | VIX | Yahoo `^VIX`（Cboe 兜底） |
| us_spx_vixeq | SPX | VIXEQ | Yahoo 标的 + Cboe |
| us_ndx_vxn | NDX | VXN | Yahoo |
| us_rut_rvx | RUT | RVX | Yahoo 标的 + Cboe |
| us_efa_vxefa | EFA | VXEFA | Yahoo 标的 + Cboe |
| jp_n225_jniv | 日经225 | JNIV | Yahoo `^N225` + Yahoo `^NKVI.OS`（Investing 兜底） |
| hk_hsi_vhsi | HSI | VHSI | Yahoo `^HSI` + Yahoo `^HSIL`（Investing 兜底；旧 `^VHSI` 已 404） |
| hk_hscei_vhscei | HSCEI | VHSCEI | Yahoo `^HSCE` + Investing `hscei-volatility` |
| us_fxi_vxfxi | FXI | VXFXI | Yahoo 标的 + Cboe |
| cn_50etf_qvix | 510050 | 50ETF QVIX | AKShare（ETF：东财→新浪→Yahoo）；详情页附加沪深融资买入/成交额（iFinD 优先，失败 AKShare） |
| cn_300etf_qvix | 510300 | 300ETF QVIX | 同上 |
| us_ewz_vxewz | EWZ | VXEWZ | Yahoo 标的 + Cboe |
| us_eem_vxeem | EEM | VXEEM | Yahoo 标的 + Cboe |
| us_smh_vxsmh | SMH | VXSMH | Yahoo 标的 + Cboe |
| us_vix_vvix | VIX | VVIX | Yahoo |

### 标普期限（`board=term`，6）

| id | 标的 | Vol | 主数据源 |
|---|---|---|---|
| us_spx_vix1d | SPX | VIX1D | Yahoo |
| us_spx_vix9d | SPX | VIX9D | Yahoo |
| us_spx_vix3m | SPX | VIX3M | Yahoo |
| us_spx_vix6m | SPX | VIX6M | Yahoo |
| us_spx_vix1y | SPX | VIX1Y | Yahoo 标的 + Cboe |
| us_spx_vixmo | SPX | VIXMO | Yahoo 标的 + Cboe |

### 美国个股情绪（`board=us_equity`，5）

| id | 标的 | Vol | 主数据源 |
|---|---|---|---|
| us_aapl_vxapl | AAPL | VXAPL | Yahoo 标的 + Cboe |
| us_amzn_vxazn | AMZN | VXAZN | Yahoo 标的 + Cboe |
| us_googl_vxgog | GOOGL | VXGOG | Yahoo 标的 + Cboe |
| us_gs_vxgs | GS | VXGS | Yahoo 标的 + Cboe |
| us_ibm_vxibm | IBM | VXIBM | Yahoo 标的 + Cboe |

### 大类资产情绪（`board=asset`，6）

| id | 标的 | Vol | 主数据源 |
|---|---|---|---|
| us_gdx_vxgdx | GDX | VXGDX | Yahoo 标的 + Cboe |
| us_gld_gvz | GLD | GVZ | Yahoo |
| us_slv_vxslv | SLV | VXSLV | Yahoo 标的 + Cboe |
| us_uso_ovx | USO | OVX | Yahoo |
| us_ung_vxung | UNG | VXUNG | Yahoo 标的 + Cboe |
| us_ibit_bitvx | IBIT | BITVX | Yahoo 标的 + Cboe；详情可叠 MSTR（`mstr.parquet`） |

### 债券情绪（`board=bond`，4）

| id | 标的 | Vol | 主数据源 |
|---|---|---|---|
| us_tlt_vxtlt | TLT | VXTLT | Yahoo 标的 + Cboe |
| us_ief_vxief | IEF | VXIEF | Yahoo 标的 + Cboe |
| us_hyg_vxhyg | HYG | VXHYG | Yahoo 标的 + Cboe |
| us_lqd_vxlqd | LQD | VXLQD | Yahoo 标的 + Cboe |

亚洲：JNIV 仍 Yahoo `^NKVI.OS`（Investing 兜底）；VHSI 用 Yahoo `^HSIL`（Investing 兜底）；VHSCEI 用 Investing 主源。美股 Yahoo 波动率（VIX/VXD/VXN/VVIX/期限结构/GVZ/OVX）空了再走 Cboe。融资 overlay 的 iFinD 仍只在本机登录。

`requirements.txt` 有新增依赖时，自动 scp 之后仍需在服务器：

```powershell
ssh aliyun "cd /opt/projects/web4_board && .venv/bin/pip install -r requirements.txt && systemctl restart web4-board-api"
```

确认：`ssh aliyun "systemctl is-active web4-board-api; curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/api/health"` 应为 `active` 和 `200`。

页脚：个人研究，不构成投资建议。

## 前端刷新

管理员登录后，页头「刷新波动率与利率」、各情绪 tab 内「刷新本 tab」、详情页「刷新本标的」会调用 `POST /api/refresh`（见上文 **顶栏 tab** 一节的分 scope 行为）。「刷新宏观」调用 `POST /api/macro/refresh`（仅非日度）。本机默认打外网 ingest；服务器 `WEB4_BOARD_REFRESH_INGEST=0` 时只按 parquet 重建 cache。进度通过 `GET /api/refresh/status` / `GET /api/macro/refresh/status` 轮询。并发时返回 409。

```json
{ "scope": "all" }
{ "scope": "asia" }
{ "scope": "board", "board": "index" }
{ "scope": "board", "board": "term" }
{ "scope": "board", "board": "bond" }
{ "scope": "board", "board": "us_equity" }
{ "scope": "market", "market_id": "us_spx_vix" }
```
