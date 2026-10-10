# Web4 Board 波动率补全 Design

**Date:** 2026-10-09

## 1. Goal

在现有三个情绪 tab 上补进仍在日更的 Cboe 恐慌指数，并新增「标普期限」「债券情绪」两个 tab。Yahoo 没有连续日线的波动率走已有的 Cboe 日线；有连续开高低收的继续走 Yahoo。

## 2. Markets

`config/markets.json` 的数组顺序就是各板芯片顺序。新市场 `timezone=America/New_York`，`job_group=us`，`vol.fallbacks=[]`。`display_name` 用下表标题。

### 2.1 指数情绪 `board=index`

| 顺序 | id | 芯片 | 标题 | 标的 | 波动率 |
| --- | --- | --- | --- | --- | --- |
| 1 | `us_dji_vxd` | 道琼斯 | 道琼斯 / VXD | Yahoo `^DJI` | Yahoo `^VXD` |
| 2 | `us_spx_vix` | 标普500 | 标普500 / VIX | （现有） | （现有） |
| 3 | `us_spx_vixeq` | 成分股 | 标普500成分股 / VIXEQ | Yahoo `^GSPC` | Cboe `VIXEQ` |
| 4 | `us_ndx_vxn` | 纳斯达克100 | 纳斯达克100 / VXN | （现有） | （现有） |
| 5 | `us_rut_rvx` | 罗素2000 | 罗素2000 / RVX | Yahoo `^RUT` | Cboe `RVX` |
| 6 | `us_efa_vxefa` | 发达市场 | 发达市场（除美加）/ VXEFA | Yahoo `EFA` | Cboe `VXEFA` |
| 7 | `jp_n225_jniv` | （现有） | （现有） | （现有） | （现有） |
| 8 | `hk_hsi_vhsi` | （现有） | （现有） | （现有） | （现有） |
| 9 | `hk_hscei_vhscei` | （现有） | （现有） | （现有） | （现有） |
| 10 | `us_fxi_vxfxi` | 中国大盘 | 中国大盘 / VXFXI | Yahoo `FXI` | Cboe `VXFXI` |
| 11 | `cn_50etf_qvix` | （现有） | （现有） | （现有） | （现有） |
| 12 | `cn_300etf_qvix` | （现有） | （现有） | （现有） | （现有） |
| 13 | `us_ewz_vxewz` | （现有） | （现有） | （现有） | （现有） |
| 14 | `us_eem_vxeem` | （现有） | （现有） | （现有） | （现有） |
| 15 | `us_smh_vxsmh` | 半导体 | 半导体 / VXSMH | Yahoo `SMH` | Cboe `VXSMH` |
| 16 | `us_vix_vvix` | VIX | VIX / VVIX | Yahoo `^VIX` | Yahoo `^VVIX` |

### 2.2 标普期限 `board=term`

打开该 tab 时落到 `us_spx_vix1d`。标的都是 Yahoo `^GSPC`。

| 顺序 | id | 芯片 | 标题 | 波动率 |
| --- | --- | --- | --- | --- |
| 1 | `us_spx_vix1d` | 1日 | 标普500 / VIX1D | Yahoo `^VIX1D` |
| 2 | `us_spx_vix9d` | 9日 | 标普500 / VIX9D | Yahoo `^VIX9D` |
| 3 | `us_spx_vix3m` | 3个月 | 标普500 / VIX3M | Yahoo `^VIX3M` |
| 4 | `us_spx_vix6m` | 6个月 | 标普500 / VIX6M | Yahoo `^VIX6M` |
| 5 | `us_spx_vix1y` | 1年 | 标普500 / VIX1Y | Cboe `VIX1Y` |
| 6 | `us_spx_vixmo` | 月度 | 标普500 / VIXMO | Cboe `VIXMO` |

Yahoo 的 `^VIX1D` 从 2023-04-24 起有连续开高低收，短于 Cboe（2022-05-13 起）。仍用 Yahoo。`^VIX1Y` 与 `^VIXMO` 在 yfinance 上只有单日快照，走 Cboe。

### 2.3 美国个股 `board=us_equity`

五只现有市场保持原序，不新增。

### 2.4 大类资产 `board=asset`

| 顺序 | id | 芯片 | 标题 | 标的 | 波动率 |
| --- | --- | --- | --- | --- | --- |
| 1 | `us_gdx_vxgdx` | 金矿股 | 金矿股 / VXGDX | Yahoo `GDX` | Cboe `VXGDX` |
| 2 | `us_gld_gvz` | 黄金 | 黄金 / GVZ | （现有） | （现有） |
| 3 | `us_slv_vxslv` | 白银 | 白银 / VXSLV | Yahoo `SLV` | Cboe `VXSLV` |
| 4 | `us_uso_ovx` | 原油 | 原油 / OVX | （现有，标题不改成石油） | （现有） |
| 5 | `us_ung_vxung` | 天然气 | 天然气 / VXUNG | Yahoo `UNG` | Cboe `VXUNG` |
| 6 | `us_ibit_bitvx` | 比特币 | 比特币 / BITVX | Yahoo `IBIT` | Cboe `BITVX` |

VXGDX 的标的是金矿股 ETF GDX，不是金价 GLD。

### 2.5 债券情绪 `board=bond`

打开该 tab 时落到 `us_tlt_vxtlt`。波动率都走 Cboe。

| 顺序 | id | 芯片 | 标题 | 标的 | 波动率 |
| --- | --- | --- | --- | --- | --- |
| 1 | `us_tlt_vxtlt` | 长期国债 | 20年以上美国国债 / VXTLT | Yahoo `TLT` | Cboe `VXTLT` |
| 2 | `us_ief_vxief` | 中期国债 | 7–10年美国国债 / VXIEF | Yahoo `IEF` | Cboe `VXIEF` |
| 3 | `us_hyg_vxhyg` | 高收益债 | 高收益债 / VXHYG | Yahoo `HYG` | Cboe `VXHYG` |
| 4 | `us_lqd_vxlqd` | 投资级债 | 投资级债 / VXLQD | Yahoo `LQD` | Cboe `VXLQD` |

## 3. Tabs

顶栏情绪 tab 顺序：`index` → `term` → `us_equity` → `asset` → `bond`，然后才是期权和宏观。

| board | zh-CN | zh-TW | en | ja | ko |
| --- | --- | --- | --- | --- | --- |
| `term` | 标普期限 | 標普期限 | S&P tenors | S&P期限 | S&P 만기 |
| `bond` | 债券情绪 | 債券情緒 | Bond sentiment | 債券センチメント | 채권 심리 |

芯片文案是 `marketNames.{id}.underlying`，详情标题是 `markets.{id}`。五份语言包都要有每个新 id 的 `markets` 与 `marketNames.underlying` / `marketNames.vol`。zh-CN 用 §2 的芯片和标题拆开的波动率代码。zh-TW 用对应繁体。en / ja / ko 的标题与芯片用同一套英文简称（道琼斯 Dow、成分股 Constituents、罗素2000 Russell 2000、发达市场 EAFE、中国大盘 China large-cap、半导体 Semiconductors、1日 1-day、9日 9-day、3个月 3-month、6个月 6-month、1年 1-year、月度 Monthly、金矿股 Gold miners、白银 Silver、天然气 Natural gas、比特币 Bitcoin、长期国债 20Y+ Treasury、中期国债 7–10Y Treasury、高收益债 High yield、投资级债 Investment grade）。`marketNames.vol` 各语言都用代码本身。

## 4. Regime、刷新、调参

- 全球恐慌计数仍只数 `board=index` 的卡片。新的指数对因此计入。
- A 股对美股那句仍只认 `cn_50etf_qvix`、`cn_300etf_qvix`、`us_spx_vix`、`us_ndx_vxn`。
- `term` 与 `bond` 的刷新不加日度利率，规则与 `us_equity` / `asset` 相同。指数板刷新仍加日度利率。
- 页头「刷新波动率与利率」仍刷全部市场加日度利率。
- 调参目录仍只有原来七个 id：`us_spx_vix`、`us_ndx_vxn`、`jp_n225_jniv`、`hk_hsi_vhsi`、`hk_hscei_vhscei`、`cn_50etf_qvix`、`cn_300etf_qvix`。新市场详情页沿用现有 overlay，不进调参列表。

## 5. 总览高度

总览表允许内部滚动。为新板补上高度，并把变多的资产板抬高：

- `--summary-split-height-term: 13rem`
- `--summary-split-height-bond: 11rem`
- `--summary-split-height-asset: 13rem`（原 8.5rem）
- 指数板保持 `19rem`

## 6. Out of scope

日本国债 / SPJGBV、CNIV01–CNIV05、英伟达与特斯拉个股恐慌指数、把 `^VIX1D` 改成 Cboe、把「原油 / OVX」改名为石油、把新市场放进调参目录。
