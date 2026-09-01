# Web4 Board — 宏观 20Y / 美债规模 / 摘要柱图标签（delta）

**日期:** 2026-09-01  
**状态:** 已确认（grill-me）  
**仓库:** `web4_project/web4_board`

## 1. 目标

1. 四个宏观 tab 时间窗增加 **20Y**；情绪页波动率不加。
2. 利率页在现有 3 个族之后增加 **债务规模**、**联储持仓** 两个子 tab。
3. 宏观摘要柱图数值标签移到柱外，避免被柱体遮挡。

## 2. 非目标

- 情绪页 20Y 按钮或分位窗。
- 利率摘要 7 行加入债务指标。
- 债务族 combo 双轴图。
- 拆分 `macro_backfill_years`（与波动率共用 `backfill_years`）。

## 3. 20Y

- `MACRO_RANGES` 追加 `"20Y"`；`RANGE_MONTHS["20Y"]=240`。
- `settings.backfill_years: 20`。
- i18n `range.20Y` 五语言。
- 本机需 `--force-full` 宏观全量后 20Y 才有满窗数据；不足时前端按现有切片显示已有历史。

## 4. 美债 / 联储族

| Family id | Chip 名（zh） | 顺序 | Charts |
|---|---|---|---|
| `us_debt` | 债务规模 | 第 4 | `us_debt_total` (GFDEBTN)、`us_debt_public` (FYGFDPUN)、`us_debt_gdp` (GFDEGDQ188S) |
| `us_fed_treasuries` | 联储持仓 | 第 5 | `us_fed_treasuries` (TREAST) |

- 全部 `tab: rates`，`show_subtabs: true`，`combo_chart: false`。
- Raw：`gfdebtn` / `fygfdpun` / `gfdegdq188s` 季频；`treast` 周频；主源 FRED。
- Indicators：债务总额与公众持有、TREAST 用 `transform: level_trillions`（百万美元 ÷ 1e6）、`unit: trillions`；债务/GDP 用 `level` + `percent`。
- 刷新：非日频 → `POST /api/macro/refresh`。
- 不进入 `rates_summary`。

## 5. 单位文案（D2）

| 语言 | `macro.units.trillions` |
|---|---|
| zh-CN | 万亿 |
| zh-TW | 兆 |
| en | T |
| ja | 兆ドル |
| ko | 조 |

数值仍用 `toFixed(2)`；单位键单独展示。

## 6. 摘要柱图

仅 `paintMacroOverviewChart`：`xAxis.max` 为数据最大值 + ~22% 留白，标签 `position: "right"` + `distance: 6`，避免叠在柱内。情绪页 `paintRiskOverviewChart` 不动。

## 7. 验收

- [ ] 宏观四 tab range pills 含 20Y；情绪页无 20Y。
- [ ] 利率 chips：… → 债务规模 → 联储持仓；摘要仍 7 行收益率。
- [ ] 债务三图 + 联储一图；万亿 / % 单位正确。
- [ ] 宏观摘要柱外数字可读；情绪页柱图不变。
