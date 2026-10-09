# Web4 Board 情绪板三分栏 Design

**Date:** 2026-10-09

## 1. Goal

把原「情绪与风险偏好」拆成三个顶栏情绪 tab，并纳入仍在日更的 Cboe 波动率指数对。停更或无官方个股波动率指数的标的本次不做。

## 2. Boards

顶栏顺序：

1. **指数情绪**（原「情绪与风险偏好」改名）
2. **美国个股情绪**
3. **大类资产情绪**
4. 期权 → 利率 → 通胀 → 就业 → 增长（不变）

默认落地仍是指数情绪 / `us_spx_vix`。

| board | 市场对（顺序） | Yahoo underlying | Yahoo vol |
|---|---|---|---|
| `index` | 现有 7 对保持原序 | （现有） | （现有） |
| `index` | 巴西 / VXEWZ | `EWZ` | `^VXEWZ` |
| `index` | 新兴市场 / VXEEM | `EEM` | `^VXEEM` |
| `us_equity` | 苹果 / VXAPL | `AAPL` | `^VXAPL` |
| `us_equity` | 亚马逊 / VXAZN | `AMZN` | `^VXAZN` |
| `us_equity` | 谷歌 / VXGOG | `GOOGL` | `^VXGOG` |
| `us_equity` | 高盛 / VXGS | `GS` | `^VXGS` |
| `us_equity` | IBM / VXIBM | `IBM` | `^VXIBM` |
| `asset` | 黄金 / GVZ | `GLD` | `^GVZ` |
| `asset` | 原油 / OVX | `USO` | `^OVX` |

市场 id：

- `us_ewz_vxewz`, `us_eem_vxeem`
- `us_aapl_vxapl`, `us_amzn_vxazn`, `us_googl_vxgog`, `us_gs_vxgs`, `us_ibm_vxibm`
- `us_gld_gvz`, `us_uso_ovx`

全部新对：`timezone=America/New_York`，`job_group=us`，`provider=yahoo`，`vol.fallbacks=[]`。

本次不做：`VXFXI`、`VXSLV`、`VXGDX`、`TSLA`、`NVDA`。

## 3. UI

每个情绪 tab 对齐现有情绪页：5Y/10Y 分位总览柱+表、子 tab、详情三图、同一套 range / overlay。总览只含本 board 的市场。

- 子 tab 芯片文案：`marketNames.{id}.underlying`（简称）
- 详情标题：`markets.{id}`（全称「标的 / 波动率」）
- 切换到某 board 时，若当前 `#/m/{id}` 不属于该 board，跳到该 board 的默认市场：
  - `index` → `us_spx_vix`
  - `us_equity` → `us_aapl_vxapl`
  - `asset` → `us_gld_gvz`

路由仍用 `#/m/{id}`；顶栏 active 由该市场所属 `board` 决定。

## 4. Regime

`rebuild_summary` 的全球恐慌文案**只**用 `board=index` 的卡片计数高低恐慌。

A 股 vs 美股分位对比**只**用：

- CN：`cn_50etf_qvix`, `cn_300etf_qvix`
- US：`us_spx_vix`, `us_ndx_vxn`

巴西、新兴市场、个股、大类资产不进入这句对比。个股 / 大类资产 tab 不展示全球 regime 文案（现前端本就不渲染 `regime_text`，保持即可）。

## 5. Refresh

| 入口 | 行为 |
|---|---|
| 右上角「刷新波动率与利率」 | 全部市场（三 board）+ 日度利率（现有 `scope=all`） |
| 指数情绪 tab 刷新 | 仅 `board=index` 市场 + 日度利率 |
| 美国个股 / 大类资产 tab 刷新 | 仅该 board 市场，不含日度利率 |
| 单市场行内 / 图内刷新 | 现有 `scope=market` |
| 定时 `us` job_group | 自然包含全部新 `job_group=us` 市场 |
| 定时 `asia` | 不变 |

API：`POST /api/refresh` 增加 `scope=board` + `board` 字段（`index` \| `us_equity` \| `asset`）。`index` 板刷新在市场之后跑日度利率；另两板只刷市场。

## 6. Tune

`/api/tune/catalog` 与 preview 可选市场**仅**原 7 对（固定白名单）。新市场有详情页策略 overlay，不进调参列表。`keep_tune_value` 重建 cache 时仍可遍历 `load_markets()` 全部市场。

## 7. Config shape

`markets.json` 每项增加必填 `"board": "index" | "us_equity" | "asset"`。`MarketConfig` 增加同名字段。`/api/markets` 与 summary 卡片带上 `board`，前端按 board 过滤。

## 8. i18n（zh-CN 基准）

- `tabs.risk` → `tabs.index`「指数情绪」；新增 `tabs.us_equity`「美国个股情绪」、`tabs.asset`「大类资产情绪」
- 新市场的 `markets.*` / `marketNames.*` 按 §2 中文名；其它语言同步译名
- 芯片用简称键，全称键保留给标题

## 9. Out of scope

停更指数、TSLA/NVDA 替代 IV、调参纳入新市场、改宏观 tab、改期权 tab。
