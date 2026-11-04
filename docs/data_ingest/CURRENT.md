# Web4 Board — 数据来源与刷新快照（派生）

**最后同步:** 2026-10-30  
**状态:** 派生快照（个人翻阅）；**不是**真源  
**仓库路径:** `web4_project/web4_board`

**真源优先级:**

1. `config/markets.json`（行情市场对、provider、代码、波动率兜底）
2. `config/macro.json`（宏观序列、频率、fallback 链）
3. `config/settings.json`（`backfill_years`、`ingest_overlap_days`、`ohlc_heal_lookback_days`、`vol_forward_fill_limit`）
4. `storage/parquet_store.py`（行情全量 / 增量 / heal 起点；正成交量正式日线不被 0 量快照改回）
5. `storage/macro_store.py`（宏观起点与频次 overlap）
6. `ingest/orchestrator.py`、`ingest/yahoo.py`、`ingest/cboe.py`、`ingest/macro_orchestrator.py`、`api/options_refresh_service.py`、`jobs/options_cache_rebuild.py`
7. 本文件（冲突时以上面为准）

**维护:** 行情市场对有增删改，宏观的数据源、频率 overlap 或全量开关变了，期权的价格源或信号重建规则变了，以及上面的窗口数字变了，当天改这一份。`macro.json` 里只是多了一条已有数据源的序列，不改。命令参数以 README 为准。

服务器设了 `WEB4_BOARD_REFRESH_INGEST=0` 时，页面上的刷新只按本地 parquet 重建 cache，不拉外网。

---

## 1. 行情

每个市场的标的和波动率按下面的表拉取，写入 `data/parquet/{market_id}.parquet`。页面上的「刷新波动率与利率」、情绪 tab 刷新、单市场 ↻，以及本机 `asia_refresh` / `us_refresh`，都是增量。全量入口是 `python -m jobs.backfill_all`。

### 1.1 市场对

| id | 板 | 标的 | 波动率 | 波动率兜底 |
| --- | --- | --- | --- | --- |
| `us_dji_vxd` | index | Yahoo `^DJI` | Yahoo `^VXD` | Cboe `VXD` |
| `us_spx_vix` | index | Yahoo `^GSPC` | Yahoo `^VIX` | Cboe `VIX` |
| `us_spx_vixeq` | index | Yahoo `^GSPC` | Cboe `VIXEQ` | 无 |
| `us_ndx_vxn` | index | Yahoo `^NDX` | Yahoo `^VXN` | Cboe `VXN` |
| `us_rut_rvx` | index | Yahoo `^RUT` | Cboe `RVX` | 无 |
| `us_efa_vxefa` | index | Yahoo `EFA` | Cboe `VXEFA` | 无 |
| `jp_n225_jniv` | index | Yahoo `^N225` | Yahoo `^NKVI.OS`（`^JNIV` 已 404） | Investing `nikkei-volatility`，再 `nikkei-volatility-index` |
| `hk_hsi_vhsi` | index | Yahoo `^HSI` | Yahoo `^HSIL`（旧 `^VHSI` 已 404） | Investing `hsi-volatility` |
| `hk_hscei_vhscei` | index | Yahoo `^HSCE` | Investing `hscei-volatility`（Yahoo `^VHSCEI` 已无；Cboe 无此指数） | 无 |
| `us_fxi_vxfxi` | index | Yahoo `FXI` | Cboe `VXFXI` | 无 |
| `cn_50etf_qvix` | index | AKShare `510050` | AKShare `index_option_50etf_qvix` | 无 |
| `cn_300etf_qvix` | index | AKShare `510300` | AKShare `index_option_300etf_qvix` | 无 |
| `us_ewz_vxewz` | index | Yahoo `EWZ` | Cboe `VXEWZ` | 无 |
| `us_eem_vxeem` | index | Yahoo `EEM` | Cboe `VXEEM` | 无 |
| `us_smh_vxsmh` | index | Yahoo `SMH` | Cboe `VXSMH` | 无 |
| `us_vix_vvix` | index | Yahoo `^VIX` | Yahoo `^VVIX` | Cboe `VVIX` |
| `us_spx_vix1d` | term | Yahoo `^GSPC` | Yahoo `^VIX1D` | Cboe `VIX1D` |
| `us_spx_vix9d` | term | Yahoo `^GSPC` | Yahoo `^VIX9D` | Cboe `VIX9D` |
| `us_spx_vix3m` | term | Yahoo `^GSPC` | Yahoo `^VIX3M` | Cboe `VIX3M` |
| `us_spx_vix6m` | term | Yahoo `^GSPC` | Yahoo `^VIX6M` | Cboe `VIX6M` |
| `us_spx_vix1y` | term | Yahoo `^GSPC` | Cboe `VIX1Y` | 无 |
| `us_spx_vixmo` | term | Yahoo `^GSPC` | Cboe `VIXMO` | 无 |
| `us_aapl_vxapl` | us_equity | Yahoo `AAPL` | Cboe `VXAPL` | 无 |
| `us_amzn_vxazn` | us_equity | Yahoo `AMZN` | Cboe `VXAZN` | 无 |
| `us_googl_vxgog` | us_equity | Yahoo `GOOGL` | Cboe `VXGOG` | 无 |
| `us_gs_vxgs` | us_equity | Yahoo `GS` | Cboe `VXGS` | 无 |
| `us_ibm_vxibm` | us_equity | Yahoo `IBM` | Cboe `VXIBM` | 无 |
| `us_gdx_vxgdx` | asset | Yahoo `GDX` | Cboe `VXGDX` | 无 |
| `us_gld_gvz` | asset | Yahoo `GLD` | Yahoo `^GVZ` | Cboe `GVZ` |
| `us_slv_vxslv` | asset | Yahoo `SLV` | Cboe `VXSLV` | 无 |
| `us_uso_ovx` | asset | Yahoo `USO` | Yahoo `^OVX` | Cboe `OVX` |
| `us_ung_vxung` | asset | Yahoo `UNG` | Cboe `VXUNG` | 无 |
| `us_ibit_bitvx` | asset | Yahoo `IBIT` | Cboe `BITVX` | 无 |
| `us_tlt_vxtlt` | bond | Yahoo `TLT` | Cboe `VXTLT` | 无 |
| `us_ief_vxief` | bond | Yahoo `IEF` | Cboe `VXIEF` | 无 |
| `us_hyg_vxhyg` | bond | Yahoo `HYG` | Cboe `VXHYG` | 无 |
| `us_lqd_vxlqd` | bond | Yahoo `LQD` | Cboe `VXLQD` | 无 |

行情 `us_spx_vix` 不再走 iFinD，直接 Yahoo `^VIX`（Cboe 兜底）。iFinD 仍可用于融资买入/成交额 overlay（本机已登录时）。亚洲：恒生波动率 Yahoo 主源为 `^HSIL`（旧 `^VHSI` 404）；国企波动率 Investing 主源（Yahoo/Cboe 均无可用代码）。Yahoo 波动率空了才按 fallbacks 走 Cboe 或 Investing（Investing：历史 API，失败再 Playwright）。Yahoo 只要返回非空，就不会再试兜底。个股、巴西、新兴市场，以及 VIXEQ、RVX、VXEFA、VXFXI、VXSMH、VIX1Y、VIXMO、VXGDX、VXSLV、VXUNG、BITVX、VXTLT、VXIEF、VXHYG、VXLQD 把 Cboe 写成主源：Yahoo 上这些波动率没有连续日线。`^VIX`、`^VIX1D`、`^VIX9D`、`^VIX3M`、`^VIX6M`、`^VXD`、`^VVIX`、`^GVZ`、`^OVX` 仍 Yahoo 主源并配 Cboe 兜底。Cboe 文件是 `https://cdn.cboe.com/api/global/us_indices/daily_prices/{SYMBOL}_History.csv`。多数含开高低收；VIXEQ、VIXMO、VXTLT、VXIEF、VXHYG、VXLQD 只有日期和一列收盘价。全量和增量都先下整份，再按起点截取。股价仍走 Yahoo。

标的与波动率按交易日对齐。Cboe、Investing 这条合并允许波动率向前填充，上限 `vol_forward_fill_limit`（默认 3 个交易日）。

Yahoo 标的盘中可写入成交量为 0 的当日快照并显示；收盘后同一天正成交量到了就原位覆盖。已正式（正成交量）的标的日线不会被后到的 0 量快照改开高低收。波动率指数成交量恒为 0，有数就覆盖。Yahoo 标的 + 任意波动率时：波动率源全挂仍写入标的，并沿用本地旧波动率；整次刷新算成功。刷新日志用 `zh-CN` 的 `marketNames.*.underlying` 简称（如「国企指数更新失败」）。

### 1.2 全量、增量、短窗

数字都在 `settings.json`：`backfill_years` 20，`ingest_overlap_days` 5，`ohlc_heal_lookback_days` 90。起点不会早于「今天减去 20 年」。

| 模式 | 何时 | 起点 |
| --- | --- | --- |
| 全量 `backfill` | 本地还没有这个市场，或显式全量；标的 OHLC 覆盖率低于 80% 时，一次增量也会先升成全量 | 今天 − 20 年 |
| 增量 `intraday` | 页面刷新、定时亚盘/美盘 | 本地最后一根 − 5 天 |
| 短窗 `heal` | 增量写入后，近 5 天里仍有标的缺开高低 | 本地最后一根 − 90 天 |

写入是按日字段级合并。已有完整标的历史时，拒绝用只有收盘的 Yahoo 结果盖掉 OHLC。刷新结束会删掉标的缺 OHLC 的行。波动率缺开高低不会单独把这次刷新升成全量。

### 1.3 沪深融资买入 / 成交额

挂在 A 股详情上，不是第四条刷新链。主源 iFinD，空了再 AKShare：沪深融资买入额之和，除以上证、深证成交额之和。起点与行情相同（增量最后一天 − 5 天，全量 20 年）。

会拉它的入口：页头刷新全部市场、`backfill_all`、亚盘定时任务、指数板刷新、以及单独刷新 `cn_50etf_qvix` / `cn_300etf_qvix`。个股板和大类资产板的刷新不拉。

---

## 2. 宏观

序列清单在 `config/macro.json`。每条有频率和一条 fallback 链，拉到第一条非空结果就写入 `data/parquet/macro/raw/{id}.parquet`。页头「刷新宏观」只刷非日度，某个宏观 tab 里的刷新只拉该 tab 用到的序列，两者都是增量。全量是本机 `python -m jobs.macro_refresh --force-full`（加 `--all` 才包含日度）。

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

### 2.2 全量与增量

全量地板同样是今天 − `backfill_years`（20 年）。本地没有该序列，或加了 `--force-full`，就从地板拉，主源空了会继续试下一条兜底。

已有数据时按频率从最后观测日往前重叠：

| 频率 | 重叠 |
| --- | --- |
| daily | `ingest_overlap_days`（5 天） |
| weekly | 28 天 |
| monthly | 93 天 |
| quarterly | 400 天 |
| 未识别 | 按 monthly，93 天 |

这种增量里，主源返回空表就停，不去碰兜底，避免用另一家的数盖住已有历史。主源抛错仍会试下一条。

日度利率不在页头「刷新宏观」里。它由页头「刷新波动率与利率」、指数情绪 tab 刷新、利率 tab 自己的刷新，或 `python -m jobs.macro_refresh --daily` 拉取。个股板和大类资产板的刷新不拉利率。

---

## 3. 期权

期权标的配置在 `web4_option/config/` 的五个 JSON：四个市场池 `universe_sp500.json`、`universe_ndx100.json`、`universe_custom_stocks.json`、`universe_custom_etfs.json`，以及只控制页面标签顺序的 `option_chips.json`。chips 必须属于四池去重并集。`python -m ingest.oas_daily refresh-universe` 从 Wikipedia 更新 S&P 500 / Nasdaq-100；任一来源失败时保留对应旧文件，自定义池不改。

**OAS Daily（CLI 独立车道）。** 看板只读 `data/oas_daily/parquet/{TICKER}.parquet`，Web 刷新绝不请求 OAS。批量增量用 `python -m ingest.oas_daily update --mode incr --market all --yes`；首次铺数据用 `--mode seed`，默认标的间隔 1.5 秒。429/challenge 后按 `data/oas_daily/resume_failed.txt` 续跑：`python -m ingest.oas_daily update --resume --yes`。

**价格。** 页面「刷新期权价格」遍历四个市场池的去重并集（不是 chips），用 Yahoo 拉 OHLC，写主 parquet 后重建 board cache。没有 parquet，或已有交易日数少于 `range_trading_days['10Y']`（2520）时，按 `backfill_years` 种子日起拉，避免早期只有期权行的标的（如 SPY/QQQ）永远困在短窗；历史已够长时从最早日期前 7 天重叠增量。Yahoo 空或失败时原 parquet 不动。

**信号重建。** `python -m jobs.options_cache_rebuild` 不拉 Yahoo，只重算信号再写 cache。默认 `--mode full`，重写信号宇宙里的全部日期。`--mode incremental --new-date` 只写给出的日期；信号列缺失或整列为空时，这次增量会改成全量。
