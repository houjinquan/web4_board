# Web4 Board — 前端信息架构与宏观族视图优化

**日期:** 2026-08-21  
**状态:** 已确认（grill-me 收敛）；实现计划见 `docs/superpowers/plans/2026-08-21-web4-board-ui-optimize.md`  
**仓库路径:** `web4_project/web4_board`  
**前置:** `docs/superpowers/specs/2026-08-20-web4-board-macro-tabs-design.md`（宏观 v1）  
**运行环境:** conda `web4_vi`

在已上线的五 tab 宏观看板之上，收敛子 tab / 总览表 / 多图展示与分位窗口交互；波动率产品逻辑不变，仅调整展示与默认窗口。

## 1. 目标与非目标

### 1.1 目标

- 情绪页：去掉市场标题下的 regime 一句话；子 tab 改为两行；「全部市场」柱图与表支持 **5Y / 10Y** 分位切换（默认 5Y）。
- 利率：子 tab / 表按「族」对齐；利差族展示长腿 + 短腿 + 利差三图；10Y 与 TIPS 合并为一族两图；新增 10Y−1Y（本地相减破例）。
- 通胀：按 CPI / Core CPI / PCE / Core PCE / PPI 分族；每族展示水平（NSA/SA 能有则有）+ 同比 + 环比；chip/表主值用同比。
- 就业 / 增长：无子 tab；保留总览表（及柱图若有）；点行滚动/高亮对应图；单位或说明上图。
- 宏观多图共用一套 range，默认 **3Y**；波动率主图默认 **6M**。
- 取消宏观独立详情页；旧 `#/macro/i/...` 重定向到所属 tab 并选中族。

成功标准：

- 利率 4 族、通胀 5 族可切换；就业/增长一次展示全部可用图。
- 缺 NSA 的 PCE 族不留空图位。
- ISM 无观测仍不出现（隐藏，不占位）。
- 五语言 i18n 键对齐；宏观刷新语义不变。

### 1.2 非目标

- 不改 7 对波动率市场的 ingest / cache 主链路（仅 summary 增加 5Y 分位字段、前端默认窗口与 chip 布局）。
- 不为总览柱图提供 1M/3M/6M/1Y/3Y 分位（仅 5Y/10Y）。
- 不恢复宏观 Regime 总览句、预期列、经济日历。
- 不为 10Y−1Y 寻找「假」FRED 现成利差 id；明确用 `DGS10−DGS1`。
- 不把宏观拉数绑进 asia/us 行情 job。

## 2. 情绪与风险偏好

### 2.1 删除一句话总结

市场详情头（`detail-inline-head`）去掉 `<p class="regime">…</p>`（如「当前波动率处于历史中位附近。近5日VIX上行。」）。

保留：标题、当前波动率大数字、10Y 分位环、5 日变动 / 1M 回报 KPI、统计表与图表区。

### 2.2 子 tab（市场 chip）两行

所有市场 chip：

| 行 | 内容 |
|---|---|
| 1 | 市场名称 |
| 2 | `主值 · 近10年分位 xx.x%`（同一行拼接） |

- 主值 = `vol_last`。
- 分位 **固定 10Y**（`vol_percentile`），不随总览 5Y/10Y 切换变化。
- 宏观利率/通胀 chip 同布局：第 2 行为 `主值 · 变动`（或等价 meta）；主值规则见 §3–4。

### 2.3 「全部市场」分位窗口

- 柱图与总览表「分位」列支持 **5Y / 10Y** 两档切换；**首次默认 5Y**。
- 不记忆 localStorage。
- 1M…3Y 分位不进入总览；仅下方单市场主图 range 使用完整 `RANGES`。
- 后端：`/api/summary` 每个 market 增加 `vol_percentile_5y`（或等价字段）；现有 `vol_percentile` 仍为 10Y，保持兼容。
- 表头/柱图旁展示当前窗口文案（随切换更新）；chip 文案仍写「近10年分位」。

### 2.4 默认 range

| 区域 | 默认 |
|---|---|
| 波动率主图 `selectedRange` | `6M` |
| 宏观多图 `macroSelectedRange` | `3Y` |

`RANGES` 仍为 `1M, 3M, 6M, 1Y, 3Y, 5Y, 10Y`（不新增 2Y）。

## 3. 利率与流动性

### 3.1 Family 清单

| family_id | 表/chip 标题语义 | 主值 | 图 |
|---|---|---|---|
| `us_yields` | 10Y + TIPS | 10Y 水平 | `us_10y`、`us_tips_10y` |
| `us_10y3m` | 10Y−3M 利差 | 利差 | `dgs10` 水平、`dgs3mo` 水平、`us_10y3m` 利差 |
| `us_10y1y` | 10Y−1Y 利差 | 利差 | `dgs10`、`dgs1`、`us_10y1y` |
| `us_10y2y` | 10Y−2Y 利差 | 利差 | `dgs10`、`dgs2`、`us_10y2y` |

总览表一行一个 family，与子 tab 对齐；点击选中族并渲染该族全部图。

### 3.2 利差数据规则

- `us_10y2y` / `us_10y3m`：优先 FRED 现成 `T10Y2Y` / `T10Y3M`；现有本地相减兜底可保留（与 v1 一致）。
- `us_10y1y`：**破例**仅本地 `DGS10 − DGS1`（FRED 无日频现成 `T10Y1Y`）。需新增 raw `dgs1`（FRED `DGS1` + Treasury 兜底，与其它期限一致）。
- 腿水平序列必须 ingest，供三图展示（即使利差来自 FRED 现成序列）。

### 3.3 多图 UX

- 一族内多图纵向堆叠；**一组** range pills 控制该族全部图。
- 默认窗口 3Y。
- 不再提供「↗ 进详情」链接。

## 4. 通胀

### 4.1 Family 清单

| family_id | 主值 | 图（有则画） |
|---|---|---|
| `cpi` | `cpi_yoy` | NSA 水平、SA 水平、同比、环比 |
| `cpi_core` | `cpi_core_yoy` | 同上 |
| `pce` | `pce_yoy` | SA 水平、同比、环比（无合格 NSA → **不画 NSA，不留空位**） |
| `pce_core` | `pce_core_yoy` | 同 PCE |
| `ppi` | `ppi_yoy` | NSA/SA 若配置有则画；否则按实际可得序列；+ 同比 + 环比 |

同比/环比计算口径沿用 v1 spec（CPI 同比 NSA、环比 SA；PCE 同比/环比均基于 SA）。

「原始数据」= 指数水平序列，不是同比/环比后再加工。

### 4.2 Chip / 表

两行：名称（如 CPI）+ `同比主值 · 变动`。变动相对主值序列（同比）的 latest−previous。

## 5. 就业与增长

### 5.1 布局

- **无**子 tab 条。
- **保留**总览表（及现有总览柱图）；去掉「焦点单图」切换模型。
- 下方一次性渲染该 tab 全部可用序列图（每类一张）。
- 点表行：滚动到对应图并高亮（或等价视觉强调），不卸载其它图。
- 每图标题带单位或简短说明（非农：千人；失业率：%；初请：千人；零售：%；ISM：点）。

### 5.2 隐式 family

| family_id | 用途 |
|---|---|
| `labor` | 进就业 tab 一次拉取：NFP 变动、失业率、初请 |
| `growth` | 进增长 tab 一次拉取：零售等；ISM 无数据则不出现在 summary/图列表 |

## 6. API 与配置

### 6.1 Summary 形状（宏观）

`GET /api/macro/summary` 的 groups 改为以 **family** 为行：

```json
{
  "generated_at_bj": "...",
  "groups": [
    {
      "id": "rates",
      "families": [
        {
          "id": "us_10y2y",
          "primary_series_id": "us_10y2y",
          "unit": "pp",
          "latest": 0.12,
          "previous": 0.10,
          "as_of": "2026-08-19",
          "source": "fred",
          "missing": false,
          "charts": [
            {"series_id": "dgs10_level", "role": "leg_long", "unit": "percent"},
            {"series_id": "dgs2_level", "role": "leg_short", "unit": "percent"},
            {"series_id": "us_10y2y", "role": "spread", "unit": "pp"}
          ]
        }
      ]
    }
  ]
}
```

说明：

- `charts` 只描述结构与元数据，不含全历史。
- `labor` / `growth` 组可只有一个隐式 family，或 `families` 长度等于图数量（实现计划选定一种，前端按「无子 tab」渲染即可）。
- 旧扁平 `indicators[]` 可删除或保留兼容字段一期；以 family 为准。实现计划写清迁移与测试更新点。

### 6.2 Family 序列接口

```http
GET /api/macro/families/{family_id}?range=3Y
```

一次返回该族全部图的 `dates` / `values`（已按 range 截断或返回全历史由实现计划定；推荐与现宏观详情一致：**返回展示口径全历史，前端按 range 切片**，则 `range` 查询参数可忽略或仅作预留）。

未知 family → 404；部分 chart missing → 该 chart 标记 missing，其它仍返回。

可废弃或降级 `GET /api/macro/indicators/{id}` 的「详情页」用途；若仍用于单序列调试可保留，但前端主路径只走 families。

### 6.3 配置

`config/macro.json` 增加 `families` 定义（id、tab、primary、charts[] 指向 transform/raw）。新增 `dgs1` raw 与 `us_10y1y` transform（`diff_levels` 或显式 `dgs10 - dgs1`）。

腿水平若尚无独立 indicator id，可为 chart 增加 `level` 展示序列 id（如 `dgs10` level 输出），不必强行塞进旧 yoy/mom 指标表。

### 6.4 波动率 summary

每个 market：

- `vol_percentile`：10Y（不变）
- `vol_percentile_5y`：新增

Regime 全局文案仍基于 10Y 分位（不因总览切到 5Y 而改语义）。

## 7. 路由与前端

| 路由 | 行为 |
|---|---|
| `#/m/{market_id}` | 情绪板；无 regime 句；chip 两行；总览 5Y/10Y |
| `#/macro/rates` 等 | family 表 +（利率/通胀）子 tab + 多图；就业/增长无子 tab |
| `#/macro/i/{id}` | **取消详情页**；重定向到所属 tab，并 `macroFocusId = family_id`（旧 indicator id 映射到 family） |

解析旧 id 映射表示例：`cpi_yoy|cpi_mom|cpi_nsa|cpi_sa` → `cpi`；`us_10y|us_tips_10y` → `us_yields`；`nfp_change` → 就业 tab + 滚动到该图。

## 8. i18n

五文件同步：

- 族名（`macro.families.*`）
- 图标题 / 单位 / 角色（NSA、SA、同比、环比、腿、利差）
- 总览 5Y/10Y 切换文案
- chip 第二行拼接用的分隔与「分位」短标签（市场 chip 仍强调 10Y）
- 删除或停用仅服务于 regime 一句的展示键（若不再引用）

## 9. 测试

- transform：`DGS10−DGS1` 利差已知数列
- family API：rates 利差族 3 序列；cpi 最多 4；pce 无 NSA 时 3；labor/growth 隐式族
- summary：groups.families 形状；主值字段
- 重定向：`#/macro/i/cpi_yoy` → `#/macro/inflation` 且选中 `cpi`
- summary 含 `vol_percentile_5y`
- i18n 键对齐
- 前端默认 range：宏观 3Y、波动率 6M（可用轻量 DOM/常量单测或文档化手工验收项）

## 10. 与 v1 边界

- 不修改 `config/markets.json` 七对定义。
- 宏观刷新锁、管理员「刷新宏观」、阿里云只读 cache 行为不变。
- 本文是对 v1 信息架构的增量修订；冲突处以本文为准（详情页取消、summary 以 family 为准）。
