# IBIT 详情页叠加 MSTR 价格与同信号双收益

确认于 2026-11-22（grill 收口）。计划见 `docs/superpowers/plans/2026-11-22-web4-board-ibit-mstr-pair.md`。

只改资产板市场 `us_ibit_bitvx`（Yahoo `IBIT` + Cboe `BITVX`）详情页。其他市场、总览 chips、调参、期权页不改。

## 数据

- Yahoo `MSTR`，`auto_adjust=True`，拆股调整后的日线 OHLC。
- 旁路 parquet：`data/parquet/mstr.parquet`（列与 `brk_b.parquet` 同：`date, open, high, low, close`）。
- **不进** `markets.json`，不开独立卡片/芯片。
- 刷新时机（失败只 `warning`，不挡 IBIT/BITVX）：
  - 批量刷新里只要出现 `board == "asset"` 的市场；
  - 单卡刷新 `us_ibit_bitvx`；
  - 全量/页头类刷新若覆盖到上述范围，同样顺带拉。
- 阿里云同步已扫整个 `parquet/`，无需新同步规则。

## 主图 `#chart-u`

- 有 MSTR 数据时**常驻**画一条 **MSTR 收盘折线**（不是第二套 K 线），与是否选策略 overlay 无关。
- 价格主 grid：左轴 IBIT，右轴 MSTR。成交量副图若存在，仍用自己的 grid/轴；MSTR 轴挂在价格 grid 右侧，不抢成交量轴。
- 策略通道、持仓灰带、IBIT 买卖点逻辑不变；灰带**只**留在 IBIT K 线上。
- 同一批 IBIT 策略买卖日期，在 MSTR 折线上打同样的买卖 `markPoint`（无第二套灰带）。
- 日期轴 = series 的 IBIT `dates`。某日无 MSTR 收盘 → 该点 `null`（折线断开）。
- 图例名固定 `MSTR`（五语相同）。无 MSTR 数据则不画折线、不打 MSTR 标记。

## 信号与成交时钟

- 信号源仍是现有 IBIT 链路；MSTR **不**自跑策略。
- 收益回放与现有 IBIT 策略收益一致：**收盘对收盘**，单边 **万分之 2**（`FEE_BPS = 2`）。
- Overlay 覆盖：`p_v_link_ls|ol|os`、`donchian_mid|long`、`turtle_mid|long`，跟详情页当前主 overlay。
  - P_V_LINK / 唐奇安：同一批 `markers`。
  - 海龟：只沿用 fills 的**日期与仓位变化**，先收成等价 markers，再在 MSTR 上收盘对收盘；**不**使用 IBIT 成交价。
- 若信号日落在无 MSTR 收盘的日子：成交**顺延**到之后第一个有 MSTR 收盘的日期（仍用该日收盘价 + 同费率）。

## 专用双收益图

- 插在现有「策略收益率」整块**正下方**。现有策略收益图、叠加菜单、成交表、对比表、仓位阶梯一律不动。
- 仅当选中主策略 overlay **且**有可用 MSTR 数据时显示；否则整块隐藏。
- 固定两条曲线，图例 **`IBIT`** / **`MSTR`**（不跟 i18n「比特币」走）。
- 两条线上各打同一批买卖 marker。
- **不要**仓位阶梯、**不要**买入持有、**不要**进「叠加」菜单、**不要**交易明细表。
- 跟页面 range 按钮；不与 `#chart-u` dataZoom 联动。
- 图上给双列 metrics：各自总收益 / 年化 / 夏普 / 最大回撤（算法与现有 `window_return` metrics 相同）。
- 当前 range 内，从「IBIT 与 MSTR **都**已有有效收盘」的首日起，两条曲线一起从 0 起算；此前为 `null`。

## API / cache 形状

仅 `us_ibit_bitvx` 的 series（含 cache）增加：

- `mstr_close: list[float | null]` — 与 `dates` 等长；
- `mstr_available: bool`；
- `mstr_strategy_windows: dict[overlay, packed]` — 与 `strategy_windows` 同 key 集合；每个 packed 含 `curve`、`metrics`（可无 `trades` / `position` / `buy_hold_curve`，前端不用它们）。

其他市场这些字段省略或为空，前端只在 `us_ibit_bitvx` 消费。

部署后须 **rebuild** `us_ibit_bitvx` market cache（并先有 `mstr.parquet`）。

## 降级

MSTR 拉取或文件缺失：详情 IBIT/BITVX 与现有策略收益照常；不画 MSTR 折线与专用双收益图。
