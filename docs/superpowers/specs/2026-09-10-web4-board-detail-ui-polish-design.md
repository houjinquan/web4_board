# Web4 Board — 详情 UI 抛光：P/C 双 ATR 数字、联动缩放、量均线、Donchian 通道

**日期:** 2026-09-10  
**状态:** 已确认（grill-me 2026-09-10）；实现计划见 `docs/superpowers/plans/2026-09-10-web4-board-detail-ui-polish.md`  
**仓库路径:** `web4_project/web4_board`  
**前置:**  
- `docs/superpowers/specs/2026-09-10-web4-board-strategy1-align-ui-design.md`  
- `docs/superpowers/specs/2026-09-10-web4-board-ohlc-volume-repair-design.md`（成交量已入库且标的 K 副图已有量柱）  
**运行环境:** conda `web4_vi`

不改写前置 spec 正文。策略格子、仓位机、ATR 两套脉冲定义、六 overlay、热身与切片规则均沿用。冲突处以本 delta 为准。部署后必须 **rebuild market cache**（daily 扩字段）。

## 1. 目标与非目标

### 1.1 目标

1. **P/C tooltip：** 悬停任意交易日，在现有 P/C 文案后追加收盘 ATR 与标准 ATR **两组**对比数字（逗号分隔）；有/无脉冲短句仍跟当前 overlay。
2. **联动局部放大：** 详情主图 + 标的 K + 波动率 K 支持滚轮按光标缩放 X 轴，三图按**日期窗口联动**；可双击或再点当前 range 复位；最窄约 20 根。
3. **成交量副图：** 仅第二张（标的 K）在已有量柱上叠加 SMA10 / SMA20；Y 轴与量/均线 tooltip 用紧凑单位；无效量断线。
4. **Donchian 通道：** 策略1 overlay 开启时，在标的 K 主区画 20 日因果上下沿 + 带状填充；tooltip 给出上/下沿；填充色与持仓灰带可区分。

成功标准：切六个策略 overlay 时 P/C 数字与当前布尔脉冲一致且两组 ATR 均可见；三图滚轮缩放窗口一致且可复位；有量的标的对能量柱+双均线且轴标签不再遮挡；通道与灰带同时出现时可辨识。

### 1.2 非目标

- 改 Donchian N、ATR N、格子/仓位逻辑、脉冲定义。
- 主图 ATR 副图加成交量；波动率 K 加成交量或 Donchian。
- 通道按 `price_state` 上色；画中轨。
- 融资图 / 宏观 tab / 首页。
- 回测、绩效、网页调参。

## 2. 已锁定决策（grilling）

| 主题 | 选择 |
|------|------|
| P/C 数字出现时机 | 悬停**任意**交易日都显示（Q1=C） |
| 对比符号 | 该组**幅度**比较用 `>` / `≤`；与有/无脉冲短句可不完全同日（见 §3.2） |
| 命名与罗列 | 收盘 ATR 与标准 ATR **都列**，逗号分隔（Q2） |
| 有/无脉冲文案 | 仍只反映**当前 overlay** 的完整脉冲谓词（Q3=A） |
| 滚轮缩放范围 | 主图 + 标的 K + 波动率 K，日期窗口联动（Q4=C） |
| 复位 / 下限 | 双击任一图 **或** 再点当前 range；最窄约 20 根（Q5=C） |
| 量均线 | SMA10/20；无效量 null，该点不参与均线且不画（Q6=A） |
| 量 Y 轴 | 紧凑单位（如 `3.36M`）；柱高仍用真实量（Q6=2） |
| 量 tooltip | 量柱与 MA 均为紧凑写法；图例含均线（Q7=B） |
| Donchian | 上/下沿线 + 填充通道；仅策略 overlay；仅标的 K（Q8=B） |
| 与持仓灰带 | 填充非灰（淡蓝/青低透明）；灰带更高 z |
| 中轨 / 盒数值 | 不画中轨；tooltip 加 `盒: 上 … / 下 …`（Q9=B） |

## 3. P/C 双 ATR 数字

### 3.1 文案形态

在现有 `formatPLine` / `formatCLine` 结果后追加（i18n 模板化），示例（zh-CN）：

```text
P: 下跌 · 非横盘 · 有价格脉冲，|ΔC|=80.00>收盘ATR 67.00，TR=85.00>标准ATR 70.00
C: 有波动率脉冲，|ΔV|=0.58>收盘ATR 0.43，TR=0.60>标准ATR 0.50
```

无脉冲日同样追加数字，符号改为 `≤`。缺任一操作数时该组写 `—`（或整组省略为 `—`），不抛错。

数值格式与现有图表一致：默认 `toFixed(2)`（与 `fmtChartValue` 同量级）。

### 3.2 比较语义

| 组 | 左 | 右 | 符号 |
|----|----|----|------|
| 收盘 | `\|ΔC\|` / `\|ΔV\|`（`diff().abs()`） | 收盘 ATR（窗口止于 t-1，与 `close_atr` 一致） | 左>右 → `>`，否则 `≤` |
| 标准 | 标的/vol 的 TR | 标准 ATR（`true_atr`，窗口止于 t-1） | 同上 |

「有/无价格脉冲」「有/无波动率脉冲」**仍只**由当前 overlay 的 `price_atr_up` / `vol_atr_up` 决定（收盘账：幅度比较；标准账：TR>ATR **且** Δ>0）。因此标准账下可能出现「无脉冲」但 `TR>标准ATR`（因当日下跌）；以布尔短句为准，数字只披露幅度关系。

### 3.3 Payload

扩展 `strategy1` / `strategy1_tr` 的 `daily`（`DAILY_KEYS` 与 slice 对齐）。下列字段在两套 blob 中**数值相同**（几何与双套 ATR 操作数）；布尔脉冲字段仍按 `atr_kind` 分叉：

| 字段 | 含义 |
|------|------|
| `price_abs_diff` | \|ΔC\| |
| `price_close_atr` | 收盘 ATR（价） |
| `price_tr` | 标的 TR |
| `price_true_atr` | 标准 ATR（价） |
| `vol_abs_diff` | \|ΔV\| |
| `vol_close_atr` | 收盘 ATR（vol） |
| `vol_tr` | vol TR |
| `vol_true_atr` | 标准 ATR（vol） |
| `donchian_upper` | 因果 20 日上沿 |
| `donchian_lower` | 因果 20 日下沿 |

实现注意：`compute_strategy1(..., atr_kind=)` 无论 close/tr，都算齐上述操作数写入 daily，避免前端为拼两套数字再请求第二个 overlay。API 仍只返回当前 overlay 对应 blob 的 `strategy1_daily`。

`SeriesResponse` / 前端 `extra.daily` 消费新字段；无策略 overlay 时行为不变（不渲染 P/C）。

## 4. 三图日期联动缩放

### 4.1 行为

- 对 `#chart-main`、`#chart-u`、`#chart-v` 启用 ECharts `dataZoom`（`type: "inside"`）：`zoomOnMouseWheel: true`；X 为类目轴日期。
- 主图若有双 grid（收益区 + ATR 副图），同一图内 xAxis 已 link；缩放作用于该图全部类目轴。
- 标的 K 有成交量副图时，主区与量区 x 同步（沿用现有 `axisPointer.link`）；缩放同一 `dataZoom`。
- 三图之间：任一图 `datazoom` 事件 → 将其 `start`/`end`（或 startValue/endValue）写到另外两图，保持**同一日期窗口**。
- **最小跨度：** 约 20 个类目点（`minValueSpan: 20` 或等价）；不足 20 根的短 range 则不可再缩。
- **复位：**  
  1. 双击图表空白/`zr` 双击 → 三图 `start=0,end=100`；  
  2. 点击**当前已选中**的 range 按钮、切换 range、切换市场、切换 overlay 导致 `setOption(..., { notMerge: true })` 重绘 → 缩放状态清零。

### 4.2 非目标细节

- 不要求外置滑块（`slider`）；不要 Y 轴滚轮缩放。
- 不把缩放状态写入 URL。

## 5. 成交量 SMA 与紧凑 Y 轴

仅 `renderCandles` 在 `hasEffectiveVolume` 为真时：

1. 在量柱 series 之外增加两条 `line`：`SMA(10)`、`SMA(20)`，`xAxisIndex/yAxisIndex` 与量柱相同。
2. **SMA 规则：** 对第 i 日，取往前连续 n 个交易日（n=10 或 20）。若不足 n 根、或这 n 日任一量无效（`null` / `≤0`），则 `SMA[i]=null`（断线，不跨缺口相连）；否则对这 n 日量做算术平均。
3. **Y 轴 `axisLabel.formatter`：** 紧凑单位，优先英文后缀全语言统一：`<1000` 原样（可去多余小数）；`K` / `M` / `B`（例 `3.36M`）。最多约 3 位有效数字观感，避免科学计数法长串。
4. **Tooltip：** 量柱与两条均线用同一紧凑格式；图例增加「量 MA10」「量 MA20」（i18n 五语）。
5. 波动率 K **不**加量、不加均线。

## 6. Donchian 通道（标的 K）

### 6.1 数据与可见性

- 上/下沿 = 现有 `donchian_upper_lower`（`high/low` 的 shift(1).rolling(n)，`n=settings.strategy1.donchian_n`，默认 20）。
- 仅当 `isStrategyOverlay(overlay)` 且标的图正在渲染、且 `extra.daily` 含上下沿时绘制。
- 无策略 overlay：不画通道、tooltip 无「盒」行。

### 6.2 视觉

- 上沿、下沿各一条细线；其间半透明填充。
- **填充 / 线色：** 淡蓝或青，低透明（建议线 `rgba(37,99,235,0.55)`，填 `rgba(37,99,235,0.08)`；深色主题可略提亮）。**禁止**再用灰系，以免与持仓 `markArea` `rgba(128,128,128,0.16)` 混淆。
- **层级：** 通道在 K 线之下或与 K 相当、**持仓灰带与箭头 markPoint 在通道之上**（灰带 z 高于通道）。
- **不画**中轨。
- 图例：**一条**「Donchian 盒」（或 i18n 等价短名）；上/下沿共用图例项（点击可同时显隐通道线+填充）。

### 6.3 Tooltip

在 PCL 块中（或 K 价之后）增加一行：

```text
盒: 上 {upper} / 下 {lower}
```

缺测为 `—`。数值 `toFixed(2)`。

## 7. i18n

五语包同步新增/调整键（至少）：

- P/C 追加片段模板（收盘组、标准组、分隔与符号）。
- `detail.legendVolumeMa10` / `legendVolumeMa20`。
- `detail.legendDonchian`（或 `strategy1.legendDonchian`）：「Donchian 盒」。
- `strategy1.pcl.box`（盒上下沿）。
- 如需：`strategy1.pcl.closeAtr` / `trueAtr` / `absDiff` / `tr` 短标签。

## 8. 测试要点

- `DAILY_KEYS` / slice / API：新字段长度与 `dates` 对齐；close 与 tr 两套 blob 的几何字段一致、布尔脉冲可不同。
- 前端单测或静态断言：`formatPLine`/`formatCLine`（或组装函数）在双套数值下的字符串形态；无策略 overlay 无通道 series。
- 量 SMA：含 null/0 缺口时断线；无有效量时仍不占副图。
- 紧凑格式：`3359376 → 3.36M` 类用例。
- 缩放：有量副图时双 grid 与三图联动不脱节（可用注释 + 手工验收清单；纯 UI 事件可不强求 CI）。

## 9. 验收清单

1. 策略 overlay 下悬停无脉冲日：P/C 仍有两组 `≤` 数字。  
2. 切换收盘账 ↔ 标准账：有/无脉冲可变，两组数字不变。  
3. 长 range（如 5Y/10Y）滚轮放大后三图日期对齐；双击与再点 range 均复位。  
4. 标的有量：MA10/MA20 可见；Y 轴无百万级遮挡。  
5. 策略 overlay：Donchian 通道可见；持仓灰带仍可辨；tooltip 有盒上下沿。  
6. 关闭策略 overlay：无通道、无 P/C；量均线仍在（有量时）。  
7. rebuild cache 后旧前端不崩（缺字段时前端降级为无数字/无通道）。

## 10. 部署

改 daily schema 后执行 market cache rebuild（`python -m jobs.markets_cache_rebuild`）。无需改 parquet OHLC/volume schema。
