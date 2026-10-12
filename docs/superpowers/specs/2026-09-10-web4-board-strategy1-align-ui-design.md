# Web4 Board — 策略1 三本账对齐、L/W 三年窗、详情 UI（delta）

**日期:** 2026-09-10  
**状态:** 已确认（grill-me 2026-09-10）；实现计划见 `docs/superpowers/plans/2026-09-10-web4-board-strategy1-align-ui.md`  
**仓库路径:** `web4_project/web4_board`  
**前置:**  
- `docs/superpowers/specs/2026-09-07-web4-board-strategy1-design.md`  
- `docs/superpowers/specs/2026-09-09-web4-board-strategy1-standard-atr-design.md`  
**覆盖:** `2026-09-10-web4-board-ohlc-volume-repair-design.md` §1.2「成交量不进 UI」仅就被标的 K 副图量柱这一条覆盖；parquet / ingest 不变。  
**运行环境:** conda `web4_vi`

不改写前置 spec 正文。盒子、粘性、ATR 两套脉冲、四格互斥顺序、热身 252、切片、无未来函数、六个 overlay token 均沿用。冲突处以本 delta 为准。部署后必须 **rebuild market cache**。

## 1. 目标与非目标

### 1.1 目标

1. **格子：** 暗度陈仓必须 \(L<80\)；高潮区横盘+vol 脉冲不再叫建、不开空，只多也不在该日平多。
2. **仓位：** 只多 / 只空 / 多空 **独立** 跑同一条格子，不再从 LS 投影。空仓只认己方开仓格；空损开多、多损开空 **只发生在多空账**（已在反向仓时反手）。
3. **L 与 W：** 近 3 年分位，不足 3 年用已有长度，有效样本不足 252 根则缺失。全局 `percentile_years`（背离/regime）仍为 10。
4. **六套 overlay** 共用上述格子与仓位机，只换收盘 ATR / 标准 ATR 脉冲。
5. **详情 UI：** K 线 tooltip 去 O/H/L、加涨幅、叙事名去掉动作后缀；列悬停合并 K+开平损；箭头改色并钉在主图价格收益线上；标的 K 下方画成交量。

成功标准：切六个策略后三图格子与仓位符合 §3–§4；只多与只空可同时空仓；多空进场后不插空仓；切 range 不改写历史格子；标的 K 有量时出量柱、无量时不占副图。

### 1.2 非目标

- 回测、T+1 成交、绩效、网页调参。
- 「价格状态=up 则平空」。
- 脉冲粘到随后 N 日。
- 改 Donchian N、ATR N、`l_climax` / `l_hold_max` 数值、热身根数。
- 主图副图加成交量；波动率 K 加成交量；vol 指数成交量。
- 融资图 / 宏观 tab / 首页卡片。
- 改 ingest / parquet schema（`underlying_volume` 已存在）。

## 2. 已锁定决策（grilling）

| 主题 | 选择 |
|------|------|
| 空仓时钝刀/屠宰场 | 不开反向腿。只空只认暗度陈仓；只多只认经典大底 |
| 空损开多 / 多损开空 | 仅多空账：已在空遇屠宰场 → 多；已在多遇钝刀 → 空 |
| \(L\ge 80\) 禁止开空 | **改格子**：建必须 \(L<80\)。该日不再叫暗度陈仓，只多也不平多 |
| L / W 窗口 | 都改近 3 年；不足 3 年用已有；\<252 根有效样本则缺失 |
| 不做向上趋势出场 | 是 |
| 脉冲 | 仍单日；研究阶段按当日收盘可开 |
| K tooltip | 去 O/H/L；留日期、收盘、较昨收涨幅、PCL；叙事不跟（开/持/损/平） |
| 列悬停 | 有箭头日与无箭头日一样走 axis tooltip；一根标签含 K+开平损+PCL |
| 箭头色 | 买 `#e11d48` / 卖 `#0891b2`；深色略提亮 |
| 主图箭头 | 钉在标的累计收益% 线，不钉 vol |
| 成交量 | 只标的 K 下方；窗口内无有效量则不占副图 |

## 3. 格子

互斥顺序不变：`cover` → `stop` → `build` → `hold` → `none`。

| 格子 | 叙事 | 条件 |
|------|------|------|
| `cover` | 经典大底 | 价格 `down` 且 \(L \ge\) `l_climax`（90） |
| `stop` | 空头屠宰场 | `price_atr_up` 且 `vol_atr_up`（两套 ATR 口径沿用 09-09） |
| `build` | 暗度陈仓 | `price_coil` 且 `vol_atr_up` **且 L 有效且 \(L <\) `l_hold_max`（80）** |
| `hold` | 钝刀割肉 | 价格 `range` 或 `down`，且 \(L < 80\) |
| `none` | none | 其余 |

因此：\(L \ge 80\) 且横盘收敛 + vol 脉冲 → 不是建；若也不是损 → `none`。在场则继续拿。

缺数：L 缺失不能判 `cover` / `hold` / **`build`**。W 缺失不能判 `build`（coil 不成立）。ATR 缺失不能判需要脉冲的格。价格状态缺失 → `none`。

叙事名是市场状态，不是某本账的动作：暗度陈仓=开空+平多；钝刀割肉=空持+多损；空头屠宰场=空损+多持；经典大底=空平+多开。

## 4. 三本账（独立）

仓位 `flat` / `long` / `short`。不金字塔。空仓时出场忽略。在场时 `hold`/`none` 对空头、`stop`/`cover`/`none` 对多头继续拿。热身规则不变。

**禁止**用 LS 仓位投影只多/只空。三本账各自 `_run_book`。只多与只空可以同时 `flat`；多空进场后始终在场。

### 4.1 只空（OS / OS-A）

| 昨仓 | 今日格子 | 今仓 | 箭头 |
|------|----------|------|------|
| flat | `build` | short | 卖 · 开 |
| short | `cover` | flat | 买 · 平 |
| short | `stop` | flat | 买 · 损 |
| short | `build` / `hold` / `none` | short | 无 |
| flat | 其它 | flat | 无 |

### 4.2 只多（OL / OL-A）

| 昨仓 | 今日格子 | 今仓 | 箭头 |
|------|----------|------|------|
| flat | `cover` | long | 买 · 开 |
| long | `build` | flat | 卖 · 平 |
| long | `hold` | flat | 卖 · 损 |
| long | `stop` / `cover` / `none` | long | 无 |
| flat | 其它 | flat | 无 |

### 4.3 多空（LS / LS-A）

当日反手，不插空仓。只画一根新方向箭头，`kind=reverse`，灰带不断开。

| 昨仓 | 今日格子 | 今仓 | 箭头 |
|------|----------|------|------|
| flat | `build` | short | 卖 · 开 |
| flat | `cover` | long | 买 · 开 |
| short | `cover` | long | 买 · 反手（空平+多开） |
| long | `build` | short | 卖 · 反手（多平+空开） |
| short | `stop` | long | 买 · 反手（空损+多开） |
| long | `hold` | short | 卖 · 反手（多损+空开） |
| short | `build` / `hold` / `none` | short | 无 |
| long | `stop` / `cover` / `none` | long | 无 |
| flat | 其它 | flat | 无 |

Marker JSON 仍为 `{date, side: buy|sell, kind: open|close|reverse, cell}`。只多/只空出场一律 `kind=close`；前端用 `cell` 区分平 vs 损（见 §7.2）。不必新增 `kind=stop`。

## 5. L 与 W

`config/settings.json` 的 `strategy1`：

```json
"percentile_years": 3,
"min_percentile_samples": 252
```

`Strategy1Settings` 字段名不变。`_trailing_percentile` 仍是日历年窗口 \([t-Y, t]\)、含当日。历史短于 3 年则窗口内有多少用多少；`len(window) < 252` → 该日分位缺失。

全局根级 `"percentile_years": 10` 不动。

## 6. Cache 与 API

`compute_strategy1` 仍 `atr_kind=close|tr`；`build_series_payload` 仍写 `strategy1` 与 `strategy1_tr`。每本账独立 positions/markers/holds。

`GET /api/markets/{id}/series` 增加 `underlying_volume: list[float | None]`，与 `dates` 等长。缺列、非有限值、或 `≤0` 为 `null`（与 parquet「有效量」一致：0 当无）。旧 cache 缺键 → `[]`。

不把 volume 写入策略判定。

## 7. 前端

仅情绪详情。五个 overlay 以外的行为不变。

### 7.1 叙事文案

「当日：{叙事}」不再拼接（开/持/损/平）。`none` 仍写「当日：none」。图下状态行去掉 `{action}`。

| 键 | zh-CN |
|----|--------|
| `strategy1.pcl.day` | `当日：{cell}` |
| `strategy1.note` | `{name} · {position} · 当日：{cell}` |
| `detail.candleClose` | `收盘` |
| `detail.candleChange` | `涨幅` |

五语言同步。`strategy1.action.*` 可留着给开平损行用，不再拼进叙事。

PCL 的 L 行：

- \(L<80\)：`L: {n}（<80 可持/可建）`
- \(80\le L<90\)：`L: {n}（80–90 非持非平非建）`
- \(L\ge 90\)：`L: {n}（≥90 平）`（不变）

### 7.2 开平损显示

由 overlay + `kind` + `cell` 推导，不写在叙事名里。

| 账 | kind | cell | 文案 |
|----|------|------|------|
| 只空/只多 | open | 任意 | `{空头\|多头} · 开` |
| 只空 | close | cover | `空头 · 平` |
| 只空 | close | stop | `空头 · 损` |
| 只多 | close | build | `多头 · 平` |
| 只多 | close | hold | `多头 · 损` |
| 多空 | open | build / cover | `{空头\|多头} · 开` |
| 多空 | reverse | cover | `空头 · 平` 与 `多头 · 开` 两行 |
| 多空 | reverse | build | `多头 · 平` 与 `空头 · 开` 两行 |
| 多空 | reverse | stop | `空头 · 损` 与 `多头 · 开` 两行 |
| 多空 | reverse | hold | `多头 · 损` 与 `空头 · 开` 两行 |

### 7.3 Tooltip（K 线与主图策略日）

`markPoint.tooltip` 关闭（或 `silent` 到不抢 axis）。十字线走 `trigger: "axis"`。有无箭头同一套 formatter。

标的 K / 波动率 K 列内容顺序：

1. 日期  
2. 收盘（不显示 open / high / low）  
3. `detail.candleChange`：相对**本图 dates 上一根有效收盘**（不是窗外的真实昨收），`(C_t / C_{t-1} - 1) * 100`，两位小数，正数带 `+`；无昨收则 `—`  
4. 若该日有 marker：§7.2 开平损（一行或两行）  
5. 当日叙事（无动作后缀）+ P / C / L  

主图 axis tooltip：日期之后先显示标的收盘 `detail.candleClose` + 涨跌幅（相对 `underlying_ohlc.close` 上一有效收盘，与 K 线一致；无 close 则省略该行），再跟 vol / 收益 / 副图读数；策略 overlay 时在末尾追加叙事与 P / C / L。箭头 `coord` 的 y 为 `underlying_return_pct[i]`，挂在收益% 那条 series 上；灰带仍铺主图上格。

### 7.4 箭头颜色

CSS 变量 `--signal-long` / `--signal-short`：

| 主题 | 买（上） | 卖（下） |
|------|----------|----------|
| light | `#e11d48` | `#0891b2` |
| dark | `#fb7185` | `#22d3ee` |

K 线涨跌色 `--up` / `--down` 不动。

### 7.5 标的 K 成交量

仅 `#chart-u`。窗口内至少一根有效量（非 null 且 `>0`）才拆副图；否则保持现在的单格 K 线。

- 上格：K 线（或收盘折线）+ 策略灰带/箭头  
- 下格：量柱，约主图副图那种 18% 高度；x 轴与上格对齐  
- 柱色：有 OHLC 时 `close >= open` 用 `--up`，否则 `--down`；无 OHLC 时较昨收涨用 `--up`、跌用 `--down`、无昨收用 `--muted`  
- 缺量日不画柱  
- `#chart-v`、`#chart-main`、融资图不加成交量  

i18n：`detail.legendVolume`（zh-CN「成交量」；en/ja/ko/zh-TW 同步）。

## 8. 测试

`tests/test_strategy1.py` 为主；payload / API / i18n / 前端源码契约补条。合成序列，不打外网。测试内可 `replace` 把 `warmup_bars` 与 `min_percentile_samples` 降到个位数，但生产配置断言为 3 年 / 252。

必须覆盖：

1. **建要 L：** coil + vol 脉冲 + \(L \ge 80\) → 不是 `build`；双脉冲仍可以是 `stop`。  
2. **空仓不开反向：** flat + `hold` → 三本账仍 flat；flat + `stop` → 三本账仍 flat。  
3. **独立账：** 只空 `stop` → flat，只多当日不必开；只多 `hold` → flat，只空当日不必开。  
4. **多空反手：** short + `stop` → long 且 `kind=reverse`；long + `hold` → short 且 `kind=reverse`；hold 区间不断开。  
5. **L/W 窗：** `percentile_years==3` 且 `min_percentile_samples==252`（`test_config`）；样本不足 252 则 L/W 缺失，不能建/持/平。  
6. **无未来函数 / 热身 / 切片 / 缺 vol：** 沿用现有断言。  
7. **两套 ATR：** `atr_kind` 行为不被本 delta 改写。  
8. **volume payload：** `underlying_volume` 与 dates 等长；0 / NA → `null`；API 缺键 → `[]`。  
9. **前端源码：** K tooltip formatter 不含 `open`/`lowest`/`highest` 标签；含涨幅键；`signal-long` 为 `#e11d48`；主图 `strategyMarkExtras` 使用 `underlying_return_pct`；`chart-u` 量柱、`chart-v` 无量柱。

## 9. 验收

- [ ] 六个策略格子与仓位符合 §3–§4；高潮区不再打出暗度陈仓。  
- [ ] 只多与只空可同时空仓；多空反手一根箭头、灰带不断。  
- [ ] 叙事名无（开/持/损/平）；列悬停能看到 `空头 · 损` 等，不必点中箭头。  
- [ ] 主图箭头在收益% 线上；箭头为品红/青。  
- [ ] 有量的标的 K 下方有量柱；无量市场不出现空副图。  
- [ ] rebuild 后切 3M/10Y 同一日 cell 不变。  
- [ ] `conda run -n web4_vi python -m pytest` 相关测试通过。

## 10. 实现触及面

| 区域 | 变更 |
|------|------|
| `config/settings.json` | `strategy1.percentile_years=3`，`min_percentile_samples=252` |
| `metrics/strategy1.py` | 建加 L；三本账独立 transition；删除（或停用）`_project_side` |
| `metrics/series.py` | 写入 `underlying_volume` |
| `api/schemas.py` + `routes.py` | `underlying_volume` |
| `web/js/risk.js` + `charts.js` | tooltip、箭头锚点、量柱、markPoint 不抢 tooltip |
| `web/styles.css` | `--signal-long` / `--signal-short` |
| `web/i18n/*.json` | 叙事、开平损、涨幅、成交量、L 行 |
| `tests/` | §8 |

不改 overlay token、不改 `atr_kind` 分流。
