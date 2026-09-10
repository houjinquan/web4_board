# Web4 Board — 策略1 标准 ATR 账与副图（delta）

**日期:** 2026-09-09  
**状态:** 已确认（grill-me 2026-09-09）；实现计划见 `docs/superpowers/plans/2026-09-09-web4-board-strategy1-standard-atr.md`  
**仓库路径:** `web4_project/web4_board`  
**前置:** `docs/superpowers/specs/2026-09-07-web4-board-strategy1-design.md`  
**运行环境:** conda `web4_vi`

不改写前置 spec 正文。盒子、粘性、L、四格顺序、三本账动作、热身、切片、无未来函数均沿用前置。冲突处以本 delta 为准。部署后必须 **rebuild market cache**。

## 1. 目标与非目标

### 1.1 目标

1. 保留收盘 ATR 的三本账，展示名改为代码：`策略1-LS` / `策略1-OL` / `策略1-OS`。
2. 新增平行三本账：`策略1-LS-A` / `策略1-OL-A` / `策略1-OS-A`。规则相同，只把收盘 ATR 换成标准 ATR，脉冲改成「当日 TR 够大 **且** 收盘上涨」。
3. 主图副图下拉增加标准 ATR，并改为默认；现有 `atr` 字段改义为标准 ATR，收盘 ATR 挪到 `atr_close`。

成功标准：切 overlay 后三图箭头/灰带与所选账一致；`LS` 与 `LS-A` 可在同一市场对照且格子可以不同；切 range 不改写历史格子；副图默认画出标的标准 ATR；`overlays=strategy1_ls_a` 只返回 A 账。

### 1.2 非目标

- 回测、成交日、绩效。
- 改 Donchian / L / 四格优先级 / 热身根数。
- 网页调参；副图与 overlay 自动互切。
- Wilder RMA；含当日 TR 的 ATR。
- 改 ingest / parquet schema。
- 用 `H−昨收` 代替 TR 做分子。

## 2. 已锁定决策（grilling）

| 主题 | 选择 |
|------|------|
| 标准 ATR | TR + SMA(`atr_n`=20)；窗口止于 t−1 |
| A 账脉冲 | `TR > ATR` **且** 该序列收盘 > 昨收（价、vol 各自） |
| 收盘 ATR 账 | 不变：`Δ收盘 > 收盘ATR`（Δ 为正已蕴含） |
| 缺 H/L | 用 close 填；该日 TR = `\|ΔC\|` |
| 副图默认 | 标准 ATR；与 overlay 不互切 |
| 字段 | `atr` = 标准 ATR；`atr_close` = 收盘 ATR |
| 展示名 | 五语言同一套 `策略1-LS` … `策略1-OS-A` |
| API token | 旧 `strategy1_ls\|long\|short` 不动；新 `strategy1_ls_a` / `strategy1_long_a` / `strategy1_short_a` |
| 下拉顺序 | 无 → 背离 → LS、LS-A、OL、OL-A、OS、OS-A |

## 3. 标准 ATR

对一条 OHLC 序列（标的或 vol），先把缺的 high/low 填成 close（与现有盒子一致）。

真幅（无未来函数）：

\[
\mathrm{TR}_t =
\begin{cases}
H_t - L_t & \text{若 } C_{t-1} \text{ 缺失} \\
\max(H_t-L_t,\ |H_t-C_{t-1}|,\ |L_t-C_{t-1}|) & \text{否则}
\end{cases}
\]

\(\mathrm{ATR}_t\) = 最近 `atr_n` 根 **不含当日** 的 TR 简单平均（窗口止于 \(t-1\)）。样本不足则缺失。`atr_n` 与收盘 ATR 共用 `settings.strategy1.atr_n`，不新增配置键。

实现应对齐：`true_atr(high, low, close, n)` 与现有 `close_atr` 一样「先 shift(1) 再 rolling mean」。

副图 `atr` 是 **标的** 这条标准 ATR，定义与策略 A 的价格 ATR 相同（不含当日）。不画 vol 的 ATR。

## 4. 脉冲（仅 A 账）

设 \(\Delta C_t = C_t - C_{t-1}\)。

- `price_atr_up`：标的 \(\mathrm{TR}_t > \) 标的 \(\mathrm{ATR}_t\) **且** \(\Delta C_t > 0\)
- `vol_atr_up`：vol \(\mathrm{TR}_t > \) vol \(\mathrm{ATR}_t\) **且** vol \(\Delta C_t > 0\)

比较均为严格大于。ATR 或 TR 缺失 → 该侧脉冲缺失，不能判需要它的格（`build` 要 vol 脉冲，`stop` 要两侧），与前置 §3.6 相同。

空单的损仍是两侧脉冲同时为真。崩盘大阴线：价格 \(\Delta C < 0\)，价格脉冲为假，即使 TR、VIX 都很大也 **不得** 打出 `stop`。

收盘 ATR 三本账的脉冲公式不改。

## 5. 两套账

`compute_strategy1(bars, settings, atr_kind)`：`atr_kind` 为 `close` 或 `tr`。盒子、\(W\)、\(L\)、粘性、四格、`_run_book` / `_project_side` 只跑一次路径，差别仅 ATR 与脉冲。

`build_series_payload` 对全历史各算一遍，再按 range 切：

```json
"strategy1":    { "ls": {}, "long": {}, "short": {}, "daily": {} },
"strategy1_tr": { "ls": {}, "long": {}, "short": {}, "daily": {} }
```

每本账字段与前置相同（markers / holds / position / cell / warmup）。`daily` 的 `price_atr_up` / `vol_atr_up` 对应该套 ATR。P 的状态与 coil 两套相同（与 ATR 无关）；L 相同。仓位路径可以从第一个脉冲分歧日起分叉。

## 6. API

`GET /api/markets/{id}/series`：

| overlay token | cache 块 | 书 |
|---|---|---|
| `strategy1_ls` / `long` / `short` | `strategy1` | ls / long / short |
| `strategy1_ls_a` / `long_a` / `short_a` | `strategy1_tr` | ls / long / short |

响应仍只暴露一套 `strategy1_markers` / `holds` / `status` / `daily`。`status.overlay` 为请求 token（含 `_a`）。未选策略 overlay 时策略字段为空，与现在相同。

`SeriesResponse`：

- `atr`：**标准 ATR**（标的）。旧 cache 无 rebuild 时该字段仍是收盘 ATR，不写猜测兼容。
- `atr_close`：收盘 ATR。缺失则 `[]`。
- `atr` / `atr_close` 缺键时返回 `[]`，不得用 `realized_vol_pct` 冒充。

未知 overlay token **忽略**（现状，不 400）。三个 `_a` 必须写入 `book_map`，否则会被静默丢掉。

## 7. 前端

仅情绪详情。宏观不动。

### 7.1 指标下拉

三套 toolbar 仍同步同一个 `overlay`。选项顺序：

无 / 背离 / 策略1-LS / 策略1-LS-A / 策略1-OL / 策略1-OL-A / 策略1-OS / 策略1-OS-A

五语言 i18n 键仍用 `detail.overlayStrategy1Ls` 等，**文案改为代码名**；新增 `overlayStrategy1LsA` / `LongA` / `ShortA`。状态行策略名走同一套键。`isStrategyOverlay` 识别六个 `strategy1_*` token。

### 7.2 副图下拉（仅主图 `subplot-select`）

| value | 文案（zh-CN） | 序列 |
|---|---|---|
| `atr`（默认） | 20日标准 ATR | `s.atr` |
| `atr_close` | 20日收盘 ATR | `s.atr_close` |
| `rv` | 20日已实现波动率% | `s.realized_vol_pct` |

`selectedSubplot` 默认 `"atr"`。`onchange` 必须三分，禁止再写 `rv ? rv : atr`（否则 `atr_close` 会被吞成标准 ATR）。切 overlay 不改副图。会话级，不上 localStorage。

`detail.legendRv` 改为「20日标准 ATR」；新增 `detail.legendCloseAtr`。en/ja/ko/zh-TW 同步（副图文案翻译，不使用 overlay 那种跨语言代码）。

## 8. 测试

在 `tests/test_strategy1.py` 增加标准 ATR / A 账；`test_series.py` / `test_api_routes.py` / `test_i18n.py` 补契约。合成 OHLC，不打外网。

必须覆盖：

1. **TR 与 ATR 不含当日：** \(t\) 的 ATR 是此前 TR 的均值；追加一根极端 bar 后前缀 ATR / 脉冲 / cell / 仓位不变。
2. **缺 H/L：** 填 close 后 TR 等于 `|ΔC|`。
3. **无昨收：** 首根 TR = `H−L`。
4. **A 脉冲要上涨：** 大阴线（TR 很大、收盘跌）+ vol 大涨 → 不得 `price_atr_up`，不得 `stop`。
5. **空头屠宰场：** 价、vol 同日 TR>ATR 且收盘均涨 → `stop`；只多/只空/多空动作与前置相同。
6. **两套分叉：** 同一 bars 上 close 账与 tr 账可以 cell 不同；`slice` 后某日 cell 不随 range 改变。
7. **payload：** `atr` ≠ `atr_close`（有 OHLC 且存在振幅差异时）；缺 OHLC 时两者可相等。
8. **API：** `overlays=strategy1_ls_a` 返回 A 账且 `status.overlay` 为该 token；`strategy1_ls` 仍为收盘账；未选 overlay 不泄漏 markers。
9. **下拉：** 源码含六个 strategy option 与 `atr` / `atr_close` / `rv`；默认 subplot 为 `atr`。

## 9. 验收

- [ ] 指标六条策略 + 背离 + 无；文案为 `策略1-LS` 等代码名（五语言一致）。
- [ ] 选 LS 与 LS-A 可对照；崩盘日 A 账不因大振幅误平空。
- [ ] 副图默认 20 日标准 ATR；可切回收盘 ATR 与已实现波动率；切策略不改副图。
- [ ] rebuild 后 `GET ...&overlays=strategy1_long_a` 有对应 markers/holds/daily。
- [ ] `conda run -n web4_vi python -m pytest` 相关测试通过。

## 10. 实现触及面

| 区域 | 变更 |
|---|---|
| `metrics/strategy1.py` | `true_atr`；`compute_strategy1(..., atr_kind)` |
| `metrics/series.py` | 双算两套账；`atr` 改标准 ATR；写 `atr_close` |
| `api/schemas.py` + `routes.py` | `atr_close`；`book_map` 六个 token |
| `web/js/risk.js` + `web/js/state.js` | 下拉、subplot 三分（`atr` / `atr_close` / `rv`）、`isStrategyOverlay` |
| `web/i18n/*.json` | overlay 代码名 + 副图文案 |
| `tests/` | §8 |
| 空 payload / 旧 cache | `atr_close` 缺则为 `[]` |

不改 `config/settings.json` 键。网页不提供调参。
