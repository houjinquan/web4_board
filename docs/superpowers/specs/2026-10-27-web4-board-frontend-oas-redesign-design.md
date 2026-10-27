# web4_board 前端改版 + OAS Options History

**日期:** 2026-10-27  
**状态:** 已确认（grill 共识）  
**相关仓库:** `web4_board`（主）、`web4_option`（OAS Daily 多标的）

## 1. 目标

对齐 `coffee_project` 的白底顶栏与信息架构：首页、数据中心、研究中心；全局搜索；美股期权页接入 OAS Daily（可叠加 History 图 + 日度表）；折线主线宽降为现宽约 60%。

## 2. 顶栏与 IA

- **视觉:** 浅色靠拢 coffee（白底、蓝强调、Inter/PingFang 方向）；**保留**深色主题开关与右侧登录 / 语言 / 主题 / 刷新。
- **Brand:** 固定英文 lockup `Data Board`；`meta.title` 仍为「全球数据看板 / Global Data Board」（i18n）。
- **布局（左→右）:** Brand → 搜索 → **首页 | 数据中心 | 研究中心** → 右侧 chrome。
- **`#/`:** 首页（不再 `replace` 到 `us_spx_vix`）。
- **数据中心:** 点击进入默认 `#/m/us_spx_vix`；第二行子 tab **顺序不变**：  
  情绪 `index, term, us_equity, asset, bond` + `options`；宏观 `rates, inflation, labor, growth`。
- **研究中心:** 所有人可见；非管理员进入 `#/tune` 时页内「权限不足 / Insufficient permission」（可附登录链，不强制）；管理员仍为策略优化。本轮研究中心仅此子页。

## 3. 首页

- 一句话（i18n）：  
  - ZH:「全球主要股指与波动率对照看板，把情绪、宏观与美股期权研究放在同一处。」  
  - EN:「A global board for index–vol pairs, macro context, and US options research.」
- 可选一行 `regime_text`（来自现有 `GET /api/summary`）。
- 四卡（无 sparkline、无早报）：`us_spx_vix`, `us_ndx_vxn`, `jp_n225_jniv`, `hk_hscei_vhscei`。  
  字段：名称、`as_of`、`vol_last`、`vol_change_5d`、`vol_percentile`；点击 `#/m/{id}`。

## 4. 搜索

- 尺寸/交互对齐 coffee（胶囊、Ctrl/Cmd+K、Escape、窄屏图标展开）。
- `GET /api/search?q=` → `{ markets, macro, options }`（含 id/label/href 一类）；**不含**策略优化。

## 5. 美股期权页

- **删除** OI 图、VolPCR 图。
- **保留** 现有价图/K 线（策略叠加）与策略收益块。
- **新增** OAS Options History：按钮条切换叠加序列；默认 `price` + `max_pain`；仅 `OAS_DAILY_COLUMNS` 已入库列；左轴价格、右轴 %/比率、greeks/量级序列独立数量轴；与价图 **独立 dataZoom**；区间 pills 自管。
- **新增** 日度表：全部入库列、日期倒序、横滚；行数跟 parquet。
- 无 OAS 文件：价图照常；History 图+表空态。
- 期权 chips 仍由磁盘 / `OPTION_TICKERS` 驱动，**不**改由 OAS JSON 驱动。
- 无 OAS「Assumed dealer book」单独开关。

## 6. web4_option OAS

- 配置：`config/oas_daily_tickers.json` →  
  `{"tickers":["QQQ","SPY","USAR","MP","RKLB","SPCX","TSLA"]}`
- CLI：`--ticker all` 读该文件循环；单 ticker 行为不变。
- 板端读 `data/oas_daily/parquet/{TICKER}.parquet`；管理员刷新期权时 **尽力** 顺带 upsert 对应 ticker 的 OAS（失败不阻断原刷新）。

## 7. 折线粗细

- 仅 `chartTheme().lineWidthPrimary`：浅色 `2.5 → 1.5`，深色 `2 → 1.2`（×0.6）。次级宽度不动。

## 8. 非目标

- 不把 OAS 并入 OptionCharts 主 parquet / `p_option_link`。
- 不新增研究中心其它子页。
- 不强制提交 git（除非用户另行要求）。
