# Web4 Board — 数据来源与刷新快照（派生）

**最后同步:** 2026-12-24  
**状态:** 派生快照（个人翻阅）；**不是**真源  
**仓库路径:** `web4_project/web4_board`

**真源优先级:**

1. `config/markets.json`（行情市场对、provider、代码、波动率兜底）
2. `config/macro.json`（宏观序列、频率、fallback 链）
3. `config/settings.json`（`backfill_years`、`ingest_overlap_days`、`ohlc_heal_lookback_days`、`vol_forward_fill_limit`）
4. `storage/parquet_store.py`（行情全量 / 增量 / heal 起点；正成交量正式日线不被 0 量快照改回；vol 整组按日采用；未确认 vol 克隆日可删）
5. `storage/macro_store.py`（宏观起点与频次 overlap）
6. `ingest/orchestrator.py`、`ingest/vol_indices.py`、`ingest/yahoo.py`、`ingest/cboe.py`、`ingest/macro_orchestrator.py`、`ingest/macro_efa.py`、`ingest/company_cash.py`、`api/options_refresh_service.py`、`jobs/options_cache_rebuild.py`
7. 本文件（冲突时以上面为准）

**维护:** 行情市场对有增删改，宏观的数据源、频率 overlap 或全量开关变了，期权的价格源或信号重建规则变了，以及上面的窗口数字变了，当天改这一份。`macro.json` 里只是多了一条已有数据源的序列，不改。命令参数以 README 为准。

服务器设了 `WEB4_BOARD_REFRESH_INGEST=0` 时，页面上的刷新（波动率/宏观/**期权价格**）只按本地 parquet 重建 cache，不拉外网；期权 `POST /api/options/refresh/prices` 在此模式下跳过 Yahoo，只跑 `write_options_cache`。

---

## 1. 行情

每个市场的标的和波动率按下面的表拉取，写入 `data/parquet/{market_id}.parquet`。页面上的「刷新波动率与利率」、情绪 tab 刷新、「刷新本标的」，以及本机手跑 `asia_refresh` / `us_refresh`，都是增量。全量入口是 `python -m jobs.backfill_all`。日内按间隔自动跑亚盘/美盘**已废弃**（勿再挂 Task Scheduler / systemd timer）。

`cn_50etf_qvix` 与 `cn_300etf_qvix` 仍留在指数板，parquet 和缓存不删。页头刷新、指数情绪 tab 刷新、亚盘分组手跑、以及阿里云按日度宇宙的 Rebuild，都不碰这两只。单市场强制刷新和 `backfill_all` 仍拉。

### 1.1 市场对

| id | 板 | 标的 | 波动率 | 波动率兜底 |
| --- | --- | --- | --- | --- |
| `us_dji_vxd` | index | Yahoo `^DJI` | Cboe `VXD` | Yahoo `^VXD` |
| `us_spx_vix` | index | Yahoo `^GSPC` | Cboe `VIX` | Yahoo `^VIX` |
| `us_spx_vixeq` | index | Yahoo `^GSPC` | Cboe `VIXEQ` | Yahoo `^VIXEQ` |
| `us_ndx_vxn` | index | Yahoo `^NDX` | Cboe `VXN` | Yahoo `^VXN` |
| `us_rut_rvx` | index | Yahoo `^RUT` | Cboe `RVX` | 无（Yahoo `^RVX` 空） |
| `us_efa_vxefa` | index | Yahoo `EFA` | Cboe `VXEFA` | Yahoo `^VXEFA` |
| `jp_n225_jniv` | index | Yahoo `^N225` | Yahoo `^NKVI.OS`（`^JNIV` 已 404） | Investing `nikkei-volatility`，再 `nikkei-volatility-index` |
| `hk_hsi_vhsi` | index | Yahoo `^HSI` | Yahoo `^HSIL`（旧 `^VHSI` 已 404） | Investing `hsi-volatility` |
| `hk_hscei_vhscei` | index | Yahoo `^HSCE` | Investing `hscei-volatility`（Yahoo `^VHSCEI` 已无；Cboe 无此指数） | 无 |
| `us_fxi_vxfxi` | index | Yahoo `FXI` | Cboe `VXFXI` | Yahoo `^VXFXI` |
| `cn_50etf_qvix` | index | AKShare `510050` | AKShare `index_option_50etf_qvix` | 无 |
| `cn_300etf_qvix` | index | AKShare `510300` | AKShare `index_option_300etf_qvix` | 无 |
| `us_ewz_vxewz` | index | Yahoo `EWZ` | Cboe `VXEWZ` | Yahoo `^VXEWZ` |
| `us_eem_vxeem` | index | Yahoo `EEM` | Cboe `VXEEM` | Yahoo `^VXEEM` |
| `us_smh_vxsmh` | index | Yahoo `SMH` | Cboe `VXSMH` | Yahoo `^VXSMH` |
| `us_gdx_vxgdx` | index | Yahoo `GDX` | Cboe `VXGDX` | Yahoo `^VXGDX` |
| `us_vix_vvix` | index | Yahoo `^VIX` | Cboe `VVIX` | Yahoo `^VVIX` |
| `us_spx_vix1d` | term | Yahoo `^GSPC` | Cboe `VIX1D` | Yahoo `^VIX1D` |
| `us_spx_vix9d` | term | Yahoo `^GSPC` | Cboe `VIX9D` | Yahoo `^VIX9D` |
| `us_spx_vix3m` | term | Yahoo `^GSPC` | Cboe `VIX3M` | Yahoo `^VIX3M` |
| `us_spx_vix6m` | term | Yahoo `^GSPC` | Cboe `VIX6M` | Yahoo `^VIX6M` |
| `us_spx_vix1y` | term | Yahoo `^GSPC` | Cboe `VIX1Y` | Yahoo `^VIX1Y` |
| `us_spx_vixmo` | term | Yahoo `^GSPC` | Cboe `VIXMO` | Yahoo `^VIXMO` |
| `us_aapl_vxapl` | us_equity | Yahoo `AAPL` | Cboe `VXAPL` | Yahoo `^VXAPL` |
| `us_amzn_vxazn` | us_equity | Yahoo `AMZN` | Cboe `VXAZN` | Yahoo `^VXAZN` |
| `us_googl_vxgog` | us_equity | Yahoo `GOOGL` | Cboe `VXGOG` | Yahoo `^VXGOG` |
| `us_gs_vxgs` | us_equity | Yahoo `GS` | Cboe `VXGS` | Yahoo `^VXGS` |
| `us_ibm_vxibm` | us_equity | Yahoo `IBM` | Cboe `VXIBM` | Yahoo `^VXIBM` |
| `us_gld_gvz` | asset | Yahoo `GLD` | Cboe `GVZ` | Yahoo `^GVZ` |
| `us_slv_vxslv` | asset | Yahoo `SLV` | Cboe `VXSLV` | Yahoo `^VXSLV` |
| `us_uso_ovx` | asset | Yahoo `USO` | Cboe `OVX` | Yahoo `^OVX` |
| `us_ung_vxung` | asset | Yahoo `UNG` | Cboe `VXUNG` | Yahoo `^VXUNG` |
| `us_ibit_bitvx` | asset | Yahoo `IBIT` | Cboe `BITVX` | Yahoo `^BITVX` |
| `us_tlt_vxtlt` | bond | Yahoo `TLT` | Cboe `VXTLT` | Yahoo `^VXTLT` |
| `us_ief_vxief` | bond | Yahoo `IEF` | Cboe `VXIEF` | Yahoo `^VXIEF` |
| `us_hyg_vxhyg` | bond | Yahoo `HYG` | Cboe `VXHYG` | Yahoo `^VXHYG` |
| `us_lqd_vxlqd` | bond | Yahoo `LQD` | Cboe `VXLQD` | Yahoo `^VXLQD` |

**2026-11-06 起（相对旧稿）：** 凡 Cboe 有连续日线的美股/期限/个股/债券波动率，**主源一律 Cboe**，Yahoo 仅作探测通过后的兜底（`^` + 代码；`RVX` 探测为空故无兜底）。动机：Yahoo 偶发「收盘已更新、开高低仍是昨值」（如 `^VXN` 2026-11-05），会把 TR 压死、脉冲漏触发；Cboe 官方 CSV 更可靠。亚洲港/日与 A 股 QVIX 链路不变。

Cboe 文件是 `https://cdn.cboe.com/api/global/us_indices/daily_prices/{SYMBOL}_History.csv`。多数含开高低收；VIXEQ、VIXMO、VXTLT、VXIEF、VXHYG、VXLQD 等可能只有日期和收盘。全量和增量都先下整份，再按起点截取。股价仍走 Yahoo。

### 1.1.1 波动率卫生与缺末日（2026-11-06）

| 规则 | 行为 |
| --- | --- |
| OHLC 卫生门 | 任一完整 OHLC 行若 `close ∉ [low, high]`（绝对容差 `1e-4`）或 `high < low` → **整源失败**，`fetch_vol_chain` 试下一源（防 Yahoo 脏 OHLC 挡住 Cboe） |
| 缺日补齐 | 主源成功但缺标的交易日时，`fill_vol_date_gaps` 按 fallback **整日**补 OHLC（不按字段混源） |
| 禁止 trailing-ffill | `merge_underlying_vol` 可对 vol 序列**内部**缺口 `ffill`（上限 `vol_forward_fill_limit`），但 **不得**把 vol 填到超过 vol 序列末日（禁止「标的已有今日、vol 用昨日冒充」） |
| 缺最新日 = 失败 | 标的最新日晚于 P+V 齐全合并结果 → `IngestResult.ok=False`（`vol missing latest underlying day`）；**仍可 upsert 已齐全日**；cache `stale=true`；卡片 `as_of` = 最后齐全日（昨天），不把整次刷新标成成功 |
| 禁止 invent | 波动率全挂时 **不再**把「最后已知 vol」挂到新标的日；只用本地已有 vol 日合并 |
| 克隆日清理 | `drop_unconfirmed_vol_clones`：本地某日 vol 与前一日完全相同，且本次 incoming **未确认**该日 → 删除（真平稳日若被源确认则保留） |
| parquet 合并 | 波动率按日整组采用 `vol_open/high/low/close`；有 `vol_close` 则整组取 incoming，禁止新 close 拼旧 O/H/L |

标的与波动率按交易日对齐。Yahoo 标的盘中可写入成交量为 0 的当日快照并显示；收盘后同一天正成交量到了就原位覆盖。已正式（正成交量）的标的日线不会被后到的 0 量快照改开高低收。刷新日志用 `zh-CN` 的 `marketNames.*.underlying` 简称。

### 1.1.2 旁路价格（不进 markets.json）

| 文件 | 符号 | 用途 | 刷新 |
| --- | --- | --- | --- |
| `data/parquet/brk_b.parquet` | Yahoo `BRK-B` | 指数板 `B_V_LINK` 空仓腿（全量/首次从 `1996-05-09` 拉起，不拼 `BRK-A`） | 页头/指数板/单只指数刷新 |
| `data/parquet/mstr.parquet` | Yahoo `MSTR` | 仅 `us_ibit_bitvx` 详情叠加价格与同信号收益 | 资产板刷新、单卡 `us_ibit_bitvx`、覆盖到资产的页头刷新 |

二者都不进市场列表，没有独立卡片。

### 1.2 全量、增量、短窗

数字都在 `settings.json`：`backfill_years` 20，`ingest_overlap_days` 5，`ohlc_heal_lookback_days` 90。默认全量地板为「今天减去 20 年」；市场在 `config/markets.json` 中显式配置了更早的 `history_start` 时以该值为全量地板（目前 `us_spx_vix` 与 `us_spx_vixmo` 为 `1990-01-02`，取 Cboe 新口径回算全历史；1990–1991 VIX OHLC 与收盘重合，仅作热身/分位种子）。

| 模式 | 何时 | 起点 |
| --- | --- | --- |
| 全量 `backfill` | 本地还没有这个市场，或显式全量；标的 OHLC 覆盖率低于 80% 时，一次增量也会先升成全量 | `min(今天 − 20 年, history_start)` |
| 增量 `intraday` | 页面刷新、手跑亚盘/美盘 CLI | 本地最后一根 − 5 天 |
| 短窗 `heal` | 增量写入后，近 5 天里仍有标的缺开高低 | 本地最后一根 − 90 天 |

写入是按日字段级合并。已有完整标的历史时，拒绝用只有收盘的 Yahoo 结果盖掉 OHLC。刷新结束会删掉标的缺 OHLC 的行，并清掉未确认的波动率克隆日。波动率缺开高低不会单独把这次刷新升成全量。

### 1.3 沪深融资买入 / 成交额

挂在 A 股详情上，不是第四条刷新链。主源 iFinD，空了再 AKShare：沪深融资买入额之和，除以上证、深证成交额之和。起点与行情相同（增量最后一天 − 5 天，全量 20 年）。

会拉它的入口：`backfill_all`，以及单独刷新 `cn_50etf_qvix` / `cn_300etf_qvix`。页头刷新、指数板刷新、亚盘分组手跑不拉。已有曲线留在这两只的详情图上。个股板和大类资产板的刷新不拉。中国宏观页的融资余额是另一条任务，不在这里。

---

## 2. 宏观

序列清单在 `config/macro.json`。每条有频率和一条 fallback 链，拉到第一条非空结果就写入 `data/parquet/macro/raw/{id}.parquet`。页头「刷新宏观」刷非日度美国宏观（含股权供应：EFA + 十二只跟踪个股现金 `USAR MP RKLB SPCX TSLA GOOGL AAPL IBM AMZN META MSFT ORCL`），并拉资本开支与中国宏观。宏观综合页没有「刷新本 tab」。family 面板「刷新本 tab」只刷该 tab：美国 tab 不含日度收益率；股权供应刷 EFA 与十二只现金；资本开支刷六只现金（`AMZN GOOGL META MSFT ORCL SPCX`）并重载手工表 `config/capex_guidance.json` 与 `config/capex_forecast.json`（同日戳也会重载表）；中国面板只刷中国。日度利率刷新不拉公司现金。已有 parquet 时，页头「刷新宏观」与 family「刷新本 tab」都是按最后日期的增量重叠，**不会**把本地最早日期前推到 1939（重叠表与例外见 **§2.2**）。空库首次 HTTP/面板刷新或本机 `python -m jobs.macro_refresh --force-full` 从宏观全窗地板 `1939-01-01`（按各源可用起点）种子拉取；已种子化本机若要拉长本地历史（含日度利率、供 UI `ALL`）运行 `python -m jobs.macro_refresh --force-full --all`。**§2.2** 是全量地板、增量规则与拉长历史的权威说明。`WEB4_BOARD_REFRESH_INGEST=0` 时只按本地 parquet 重建 cache，不打 EFA / SEC / Yahoo。

### 2.1 数据源

| 一类序列 | 频率 | 主源 | 兜底 |
| --- | --- | --- | --- |
| 名义利率、10 年实际利率 | daily | FRED | 美国财政部 CSV；只有 10 年名义利率再兜 Yahoo `^TNX` |
| 利差等其余日度 | daily | FRED | 无 |
| CPI、核心 CPI、PPI、非农就业、失业率 | monthly | FRED | BLS |
| PCE、核心 PCE | monthly | FRED | BEA |
| 零售销售 | monthly | FRED | Census |
| 初请失业金、美联储持有国债等 | weekly | FRED | 无 |
| GDP、债务等 | quarterly | FRED | 无 |
| 股权供应全市场 `eq_*` | quarterly / monthly | Fed EFA CSV | 仅 `eq_net` 再用 FRED `BOGZ1FA103164155Q`，入库前 `value / 4 / 1000` 换成季度十亿美元 |
| 跟踪个股经营现金流、资本开支、股份净发行 | 离散财季 | SEC companyfacts | Yahoo 基本面；美元发行缺失时用股数变化 × 期末价 |

个股 parquet 在 `data/parquet/company_cash/{TICKER}.parquet`。10-Q 里的年内累计现金流会还原成离散季，不把 Q2/Q3/Q4 的 YTD 直接画成该季柱。资本开支按正数入库。资本开支 tab 的公司指引与 S&P 预测来自手工表 `config/capex_guidance.json` 与 `config/capex_forecast.json`，不走 SEC；资本开支 tab 刷新即使跳过同日现金拉取也会重载这两份表。`WEB4_BOARD_REFRESH_INGEST=0` 的 Rebuild 只读本地 parquet 与这两份表，不打 SEC / Yahoo / 远程预测。

### 2.2 全量与增量

宏观全量地板为 `1939-01-01`（`storage/macro_store.py` 的 `MACRO_HISTORY_START`），按各数据源可用起点取实际下界，**不再**使用行情共用的今天 − `backfill_years`。本地没有该序列 parquet，或加了 `--force-full`，就从该地板拉；主源空了会继续试下一条兜底。空库首次页头「刷新宏观」或 family「刷新本 tab」与 `--force-full` 种子窗口一致。

已有 parquet 时（页头「刷新宏观」、family「刷新本 tab」、不带 `--force-full` 的 CLI）按频率从最后观测日往前重叠，**不会**把本地最早日期前推到 1939：

| 频率 | 重叠 |
| --- | --- |
| daily | `ingest_overlap_days`（5 天） |
| weekly | 28 天 |
| monthly | 93 天 |
| quarterly | 400 天 |
| 未识别 | 按 monthly，93 天 |

在一台**已经**有约 20 年 macro parquet 的机器上若要拉长本地历史（含日度利率，供 UI `ALL`），运行 `python -m jobs.macro_refresh --force-full --all`。`--all` 必选，否则日度利率不会重拉；跑完前 `ALL` 仍只反映当前本地存储窗口。波动率 OHLC 仍用 `settings.json` 的 `backfill_years`（20 年）。

上述增量里，主源返回空表就停，不去碰兜底，避免用另一家的数盖住已有历史。主源抛错仍会试下一条。

日度利率不在页头「刷新宏观」里，也不在利率 family 面板「刷新本 tab」里。它由页头「刷新波动率与利率」、指数情绪 tab 刷新，或 `python -m jobs.macro_refresh --daily` 拉取。个股板和大类资产板的刷新不拉利率。

### 2.3 中国宏观

中国宏观综合页三张卡，面板是融资融券、IPO、股东增减持。三块都来自东方财富数据中心，落在 `data/parquet/cn_macro/`。页头「刷新宏观」和任一中国 family 面板「刷新本 tab」会拉整份中国 cache；日度利率刷新不拉。

| 块 | 报表 | 写入 |
| --- | --- | --- |
| 融资融券 | `RPTA_WEB_MARGIN_DAILYTRADE` | 每次全量替换 `margin.parquet` |
| IPO 审核 | `RPT_IPO_INFOALLNEW` | 每次全量替换 `ipo.parquet`。按受理日、每家公司一次；合计是沪主板、深主板、创业板、科创板、北交所之和 |
| 股东增减持 | `RPT_SHARE_HOLDER_INCREASE` | 首次全量，之后从最后公告日往前 28 天补 `holder.parquet`。同一条公告再出现时更新数量，最新价保持第一次抓到的值 |

页面 cache 是 `data/cache/macro/cn.json`。周为周一到周日、刻度在周一。月按自然月归桶，存储刻度在每月 1 日，页面显示为 `2026-6`。中间没有受理或公告的周、月记 0。三张图各自选择时间范围。三张表固定展示该板块全部列，标签只控制折线。

---

## 3. 期权

期权标的配置在 `web4_option/config/` 的五个 JSON：四个市场池 `universe_sp500.json`、`universe_ndx100.json`、`universe_custom_stocks.json`、`universe_custom_etfs.json`，以及只控制页面标签顺序的 `option_chips.json`。chips 必须属于四池去重并集。`python -m ingest.oas_daily refresh-universe` 从 Wikipedia 更新 S&P 500 / Nasdaq-100；任一来源失败时保留对应旧文件，自定义池不改。

**OAS Daily（CLI 独立车道）。** 看板只读 `data/oas_daily/parquet/{TICKER}.parquet`，Web 刷新绝不请求 OAS。批量增量用 `python -m ingest.oas_daily update --mode incr --market all --yes`；首次铺数据用 `--mode seed`，默认标的间隔 1.5 秒。429/challenge 后按 `data/oas_daily/resume_failed.txt` 续跑：`python -m ingest.oas_daily update --resume --yes`。

**价格。** 页面「刷新期权价格」遍历四个市场池的去重并集（不是 chips），用 Yahoo 拉 OHLC，写主 parquet 后重建 board cache。没有 parquet，或已有交易日数少于 `range_trading_days['10Y']`（2520）时，按 `backfill_years` 种子日起拉，避免早期只有期权行的标的（如 SPY/QQQ）永远困在短窗；历史已够长时从最早日期前 7 天重叠增量。Yahoo 空或失败时原 parquet 不动。

**信号重建。** `python -m jobs.options_cache_rebuild` 不拉 Yahoo，只重算信号再写 cache。默认 `--mode full`，重写信号宇宙里的全部日期。`--mode incremental --new-date` 只写给出的日期；信号列缺失或整列为空时，这次增量会改成全量。
