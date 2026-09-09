# Web4 Board — 策略1（价格×波动率四格）买卖点与持仓灰带

**日期:** 2026-09-07（rev.3 2026-09-08）  
**状态:** 已确认（grill-me；rev.3：C/损为单日**收盘** ATR 脉冲，持为 range|down 且 \(L<80\)，开优先于持）  
**仓库路径:** `web4_project/web4_board`  
**前置:** `docs/superpowers/specs/2026-08-10-web4-board-design.md`（7 对指数 ↔ 波动率、详情 overlay、背离）  
**运行环境:** conda `web4_vi`

叙事原型来自 HSCEI / VHSCEI 的四格（暗度陈仓 / 钝刀割肉 / 空头屠宰场 / 经典大底）。**价格 P** 仍用因果 Donchian 粘性盒子（横盘要收敛）。**C** 不再用波动率盒子，改为「单日上涨超过 1×该序列 ATR(20)」——开仓只需一天 vol 脉冲。**损** 要求价格与波动率同日各自暴涨 1×ATR。**L** 仍是 vol 收盘近 10 年水平分位：平 \(L\ge 90\)，持 \(L<80\)。近 10 年 VHSCEI 样本中，30 ≈ 80.6 分位、35 ≈ 92 分位。

不拟合矩形/三角形边。价格「收敛」用盒宽分位表达。

## 1. 目标与非目标

### 1.1 目标

情绪详情页「指标」下拉新增三个互斥策略 overlay。选中后，在**主图、标的 K、波动率 K** 上看到：

- 买点：红色向上箭头；卖点：绿色向下箭头。
- 持仓阶段：FRED 衰退条那种浅灰竖带（仅观察，不参与判定）。
- 图下一行当前状态（复用现有背离说明行）。

三条书并行、规则相同、只换动作：

| overlay 值 | 下拉文案（zh-CN） | 仓位 |
|---|---|---|
| `strategy1_ls` | 策略1-多空 | 可多、可空；反手当日不插空仓 |
| `strategy1_long` | 策略1-多 | 只多 |
| `strategy1_short` | 策略1-空 | 只空 |

成功标准：切 overlay / range 后三图标记一致；切 3M↔10Y **不会改写**同一日的格子或仓位（只是切片）；无未来函数。

### 1.2 非目标

- 回测、成交、滑点、绩效、资金曲线（下期）。
- 首页卡片、全球 Regime、融资图画策略标记。
- 与背离叠图；网页上调节阈值。
- 为多头另做一套价格/波动率规则。
- 改 ingest / parquet schema。
- 修正现有背离按**图窗**重算分位的行为（策略1 不得沿用该做法）。
- 几何形态识别（矩形/三角形/楔形趋势线拟合）。
- 用 5 日收益分位、5 日 vol 变化分位，或波动率 Donchian 粘性盒子作为 C（rev.2 的 vol 盒子已废弃）。

## 2. 架构

沿用「parquet → metrics 写 cache → API 只读 → 前端 ECharts」；策略在 cache 重建时算完。

```text
config/settings.json          策略1 阈值（Donchian N、ATR N、盒宽分位、L、warmup）
metrics/strategy1.py          价格盒子 + ATR 脉冲 + L → 四格 → 三本账
metrics/series.py             全历史算完后按 range 切片，写入 series payload
api/schemas.py + routes.py    overlays= 过滤策略字段
web/app.js + i18n + styles    下拉、箭头、灰带、状态行
tests/test_strategy1.py       因果、盒子、ATR、互斥、三本账、warmup、切片
```

`rebuild_market_cache` 仍调 `build_series_payload`；策略计算入口在 `strategy1.py`，`series.py` 只负责接入与切片。前端不重算盒子或仓位。

## 3. 因果特征（无未来函数）

对每个市场对，在日期 \(t\) **只用 ≤ t 的样本**。不得用图窗当样本；不得用 \(t+1\) 及之后。实现可向量化，定义必须与逐日循环一致。7 对共用同一套参数。

### 3.1 价格盒子（仅 P，C 不用盒子）

回看根数 \(N=\) `donchian_n`（默认 20）。在 \(t\) 的上沿、下沿只用 **\([t-N, t-1]\)**（不含今天）。

价格上沿 = \(\max(\text{high})\)，下沿 = \(\min(\text{low})\)；该 bar 缺 high/low 则用 close。窗内有效 bar 不足 \(N\) → 盒子缺失。上沿 < 下沿视为缺失。中轴 \(m=(\text{上沿}+\text{下沿})/2\)；\(m\le 0\) 则盒宽缺失。盒宽比 \(w=(\text{上沿}-\text{下沿})/m\)。

当日相对盒子（只用今天 **收盘**）：

- 向上破盒：收盘 \(>\) 上沿
- 向下破盒：收盘 \(<\) 下沿
- 否则在盒内（含等于上沿或下沿）

等号不算突破。

### 3.2 价格粘性状态

取值 `range` / `up` / `down`。初始 `range`。

```text
若 向上破盒 → up
否则若 向下破盒 → down
否则若 昨为 up 且 收盘 > 当日下沿 → 保持 up
否则若 昨为 down 且 收盘 < 当日上沿 → 保持 down
否则 → range
```

可由 down 当日翻到 up。C **不再**做波动率 Donchian 粘性。

### 3.3 价格「横盘 / 收敛」（开仓用的 P）

\(w_t\) 在近 `percentile_years`（默认 10 **日历年**）的分位 \(W_t\)（同现有 `expanding_percentile`：窗口 \([t-Y,t]\)，含当日，\(n\ge\) `min_percentile_samples`）。

- **价格横盘 `price_coil`：** 状态 = `range` **且** \(W_t \le\) `width_pct_max`（默认 40）
- 状态 `range` 但盒宽不收敛：不是横盘，不能当「开」

### 3.4 单日收盘 ATR 脉冲（开的 C、损的 P 与 C）

**锁定用收盘 ATR，不用 OHLC 真幅。** `atr_n` 默认 20。

对一条收盘序列 \(C\)：日振幅 \(= |C_t - C_{t-1}|\)。\(\mathrm{ATR}_t =\) 最近 `atr_n` 根 **不含当日** 的日振幅简单平均（即 \(|\Delta C|\) 窗口止于 \(t-1\)）。样本不足则缺失。

单日涨幅 \(= C_t - C_{t-1}\)（必须为正；下跌不算脉冲）。

- `price_atr_up`：标的收盘涨幅 \(>\) 标的收盘 \(\mathrm{ATR}_t\)
- `vol_atr_up`：vol 收盘涨幅 \(>\) vol 收盘 \(\mathrm{ATR}_t\)

损的 C 与开的 C 同一口径。不把 vol 点数去比价格 ATR。「一天大涨即可」，不粘性。high/low **不**进入 ATR。

### 3.5 L

\(L_t\)：`vol_close` 近 `percentile_years` 日历年分位 0–100，含当日。平用 `l_climax`（默认 90），持用 `l_hold_max`（默认 80）。\(n <\) `min_percentile_samples` 则缺失。

### 3.6 缺失

价格盒子或价格状态缺失 → 当日 `none`（已在场则继续拿）。  
\(L_t\) 缺失：不能判 `cover` / `hold`。  
\(W_t\) 缺失：不能判 `build`。  
价格或波动率 ATR 缺失：不能判需要该 ATR 的格（`build` 要 vol ATR，`stop` 要两套 ATR）。  
缺 close 的 bar 非有效 bar。

### 3.7 有效 bar 与热身

有效 bar：`underlying_close` 与 `vol_close` 均非空。从第一根有效 bar 起计，**未满 `warmup_bars`（默认 252）强制空仓**，不画箭头、不画灰带。

热身只限制仓位状态机：第 253 根起才允许开仓或反手。格子与盒子仍可算。状态行见 §8.3。

## 4. 四格判定

格子：`cover`（平）/ `stop`（损）/ `hold`（持）/ `build`（建=空单的开）/ `none`。  
叙事名：平=经典大底，损=空头屠宰场，持=钝刀割肉，建=暗度陈仓。

**先匹配再互斥，顺序固定**（命中即停）：

1. `cover`（平）：价格状态 `down` 且 \(L \ge\) `l_climax`（90）。C 不看。
2. 否则 `stop`（损）：`price_atr_up` 且 `vol_atr_up`。
3. 否则 `build`（开）：`price_coil` 且 `vol_atr_up`。L 不看。
4. 否则 `hold`（持）：价格状态 `range` 或 `down`，且 \(L <\) `l_hold_max`（80）。C 不看。
5. 否则 `none`

开必须排在持前面：持的 P 含 `range`，且多数时候 \(L<80\)，若持优先则横盘+一天 vol 脉冲永远进不了开仓。开仓日打出 `build`；其后仍横盘/下跌且 \(L<80\) 则走 `hold`，空单继续拿。

\(80 \le L < 90\) 且价格 `down`：不是平、不是持；若也不是损/开 → `none`。  
宽幅 `range`（不收敛）+ `vol_atr_up`：不是开；若 \(L<80\) 则是持。

**多头不改四格。** 只换动作（见 §5）。

## 5. 仓位状态机

仓位：`flat` / `long` / `short`。粘性：在场时 `hold` 与 `none` 都继续拿（持只是观察标签）。不金字塔：同方向已在场则忽略再开。空仓时的出场信号忽略。

三本账**独立**跑同一条格子序列。

### 5.1 只空（`strategy1_short`）

| 昨仓 | 今日格子 | 今仓 | 箭头 |
|---|---|---|---|
| flat | `build` | short | 卖（开） |
| short | `cover` 或 `stop` | flat | 买（平） |
| short | `build` / `hold` / `none` | short | 无 |
| flat | 其它 | flat | 无 |

经典大底（`cover`）只平空，不开多。

### 5.2 只多（`strategy1_long`）

动作取反：空头的平→多头开；空头的开→多头平；空头的持→多头损；空头的损→多头持。

| 昨仓 | 今日格子 | 今仓 | 箭头 |
|---|---|---|---|
| flat | `cover` | long | 买（开） |
| long | `build` 或 `hold` | flat | 卖（平） |
| long | `stop` / `cover` / `none` | long | 无 |
| flat | 其它 | flat | 无 |

暗度陈仓只平多，不开空。`stop`（空头屠宰场）对多头是持。

### 5.3 多空（`strategy1_ls`）

当日反手，不插一根空仓。

| 昨仓 | 今日格子 | 今仓 | 箭头 |
|---|---|---|---|
| flat | `build` | short | 卖（开） |
| flat | `cover` | long | 买（开） |
| short | `cover` | long | 买（**反手**） |
| long | `build` | short | 卖（**反手**） |
| short | `stop` | flat | 买（平） |
| long | `hold` | flat | 卖（平） |
| short | `build` / `hold` / `none` | short | 无 |
| long | `stop` / `cover` / `none` | long | 无 |
| flat | 其它 | flat | 无 |

反手只画**一根**新方向箭头，`kind=reverse`；灰带不断开。

### 5.4 事件与灰带

每本账输出：

- `markers[]`：`{date, side: buy|sell, kind: open|close|reverse, cell}`。`hold` / `none` 不打点。
- `holds[]`：连续 `position != flat` 的闭区间 `{start, end}`（日期 `YYYY-MM-DD`）。反手不断开。灰带由 holds 派生，**不是**判定输入。

切片到图窗：marker 日期落在窗内才保留；hold 与窗口求交，起点早于窗则夹到首日，终点晚于窗或仍持仓则夹到末日。

## 6. Config

`config/settings.json` 新增 `strategy1`（与 `divergence` 并列）：

```json
"strategy1": {
  "donchian_n": 20,
  "atr_n": 20,
  "percentile_years": 10,
  "min_percentile_samples": 10,
  "warmup_bars": 252,
  "width_pct_max": 40,
  "l_climax": 90,
  "l_hold_max": 80
}
```

`config/__init__.py` 增加冻结 dataclass `Strategy1Settings`，挂到 `Settings.strategy1`。缺字段视为配置错误（测试用完整 json）。网页不提供调参。

## 7. Cache 与 API

### 7.1 计算时机

`build_series_payload(bars, range, settings)`：对**完整** `bars` 跑一遍 `strategy1`（三本账），再按 range 切 `dates` / markers / holds。与已实现波动的 warmup 切片同一原则。每本账另带该窗最后一日的 `{position, cell}`（窗末日 = 该 range 的 as-of）。

旧 cache 无策略字段时 API 当空 markers / 空 holds / `flat`+`none`，不 500。部署后需 rebuild。

### 7.2 Payload（每个 range）

```json
"strategy1": {
  "short":  { "markers": [], "holds": [], "position": "flat", "cell": "none" },
  "long":   { "markers": [], "holds": [], "position": "flat", "cell": "none" },
  "ls":     { "markers": [], "holds": [], "position": "flat", "cell": "none" }
}
```

`divergence_markers` 不变。前端不需要盒子坐标也能画箭头/灰带；本期 API **不**下发 Donchian 通道线。

### 7.3 `GET /api/markets/{id}/series`

现有 `overlays` 查询参数扩展合法 token：`divergence` | `strategy1_ls` | `strategy1_long` | `strategy1_short`。UI 一次只选一个。

- 含 `divergence`：返回背离点（现状）。
- 含某个 `strategy1_*`：返回该本账的 `strategy1_markers`、`strategy1_holds`、`strategy1_status`（`overlay` / `position` / `cell`）。
- 都不含：策略字段空列表 / 空状态，背离点清空（现状）。

`SeriesResponse` 增加上述字段（默认空）。详情 `GET /api/markets/{id}` 不强制加策略摘要；状态行用 series 窗末日即可。

## 8. 前端

仅情绪市场详情。宏观 tab 不动。默认 overlay 仍是「无」。

### 8.1 下拉

现有 `.overlay-select` 五个互斥项：无 / 背离 / 策略1-多空 / 策略1-多 / 策略1-空。三套 toolbar 仍同步同一个 `overlay`。五语言 i18n。

### 8.2 三图标记

主图 `#chart-main`、标的 K `#chart-u`、波动率 K `#chart-v` 使用**同一** markers/holds。箭头表示该日策略方向，不是买卖该 pane 的序列。`#chart-margin` 不画。

- **灰带：** ECharts `markArea`（或等价），铺满绘图区高度，半透明浅灰，z 在网格之上、主序列之下。一律一色，不分多/空。
- **箭头：** 买 = 红向上，卖 = 绿向下（用主题涨跌色：买=`th.up`，卖=`th.down`）。K 线买点靠 low、卖点靠 high；主图锚在 vol 序列（与现背离散点同一 y 轴）。反手只有一根新方向箭头。
- Tooltip：`开` / `平` / `反手` + 格子叙事名。

`renderCandles` 需能叠加 markArea / markPoint；不要为此重写 K 线主逻辑。本期不画 Donchian 通道。

### 8.3 状态行

复用 `#divergence-note`（不必改 id）：

- overlay 为空：隐藏。
- `divergence`：现有背离文案。
- 策略1：`{策略名} · {空仓|多头持仓|空头持仓} · 当日：{叙事名}（{建|持|损|平}）`。`none` 写「当日：none」。仅当**窗末日仍未满 warmup** 时改为 `… · 空仓 · 样本不足`（历史前段无箭头即可，不必整图写样本不足）。

五语言至少增加：`detail.overlayStrategy1Ls` / `Long` / `Short`；`strategy1.position.*`；`strategy1.cell.{build,hold,stop,cover,none}`；`strategy1.action.{open,close,reverse,hold}`；`strategy1.note` / `strategy1.warmup`。

## 9. 测试

`tests/test_strategy1.py` 为主；API 过滤补一条。合成序列，不打外网。OHLC 用 high/low；另测仅有 close 时盒子退化为收盘 max/min。

必须覆盖：

1. **无未来函数：** 算完前缀后再追加一根极端 bar，前缀的盒子、ATR、状态、`cell`、仓位、markers 不变。
2. **盒子与 ATR 不含当日边界：** \(t\) 的价格上沿来自 \(t-1\) 及更早；收盘 ATR 的 \(|\Delta C|\) 窗口止于 \(t-1\)。\(L_t\)、\(W_t\) 样本不得含 \(t+1\)。
3. **价格粘性：** 向上破盒后次日收盘落在新盒内仍为 `up`，直到收盘跌破下沿。
4. **收盘 ATR 脉冲：** 仅收盘差 \(>\) 收盘 ATR 且为正；波动率比波动率 ATR，价格比价格 ATR。high/low 不进入 ATR。vol 脉冲不粘到第二天。
5. **互斥：** `down` 且 \(L\ge 90\) → `cover` 不是 `hold`；`price_coil` 且 `vol_atr_up` 且 \(L<80\) → `build` 不是 `hold`；`range` 不收敛 + `vol_atr_up` 且 \(L<80\) → `hold` 不是 `build`；`price_atr_up` 且 `vol_atr_up` → `stop`。
6. **热身：** 前 252 根有效 bar 无事件、仓位恒 `flat`；第 253 根起才允许开仓。
7. **只空 / 只多 / 多空** 各一条：开平箭头方向、只空遇 `cover` 不开多、只多遇 `build` 不开空、多空 `cover` 从空反手到多且 hold 不断开、`kind=reverse`。
8. **仓位粘性：** 在场时 `none` 不产生出场。
9. **切片：** 全历史有仓、3M 窗只含窗内 marker，hold 与窗求交；换 range 不改变窗内某日的 `cell`。
10. **缺数：** 某日 vol 空 → `none`，在场则继续拿。

## 10. 验收

- [ ] 详情指标下拉五选一；选策略1 后主图 + 两张 K 同时出现箭头与浅灰持仓带；融资图无策略层。
- [ ] 买点红上、卖点绿下；多空反手同一根 K 只有一根新方向箭头，灰带不断。
- [ ] 切 3M/10Y 同一日格子与仓位不变，仅显示范围变。
- [ ] 图下状态行与所选 overlay 一致；背离 overlay 行为与现在相同。
- [ ] 7 对市场都能出标记；热身段无箭头/灰带。仅当该市场最新日仍未满 252 根时，状态行显示样本不足。
- [ ] rebuild cache 后 API `overlays=strategy1_short` 等返回对应 markers/holds；未选 overlay 不泄漏策略点。
- [ ] `conda run -n web4_vi python -m pytest` 相关测试通过。

## 11. 下期明确不做（仅占位）

回测模块：T+1 开盘/收盘成交、绩效、与本 overlay 对账。本期箭头画在条件成立的收盘日，不把成交日画成 T+1。通道线叠加、几何形态识别，想到再开 delta。
