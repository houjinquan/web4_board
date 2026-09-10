# Web4 Board — 策略1 中线退出粘性 + tooltip W（delta）

**日期:** 2026-09-10  
**状态:** 已确认（grill-me 2026-09-10）；实现计划待写  
**仓库路径:** `web4_project/web4_board`  
**前置:**  
- `docs/superpowers/specs/2026-09-07-web4-board-strategy1-design.md`  
- `docs/superpowers/specs/2026-09-09-web4-board-strategy1-standard-atr-design.md`  
- `docs/superpowers/specs/2026-09-10-web4-board-strategy1-align-ui-design.md`  
**运行环境:** conda `web4_vi`

不改写前置 spec 正文。冲突处以本 delta 为准：**仅覆盖**前置 §3.2 价格粘性状态机，以及详情 tooltip 增加 W 行。Donchian 盒子、ATR 两套脉冲、四格互斥、三本账、L/W 三年窗、热身、切片、无未来函数均沿用。部署后必须 **rebuild market cache**（历史格子与箭头会变）。

## 1. 目标与非目标

### 1.1 目标

1. **粘性：** 破上沿进 `up` 后，收盘跌破当日盒中线才改标 `range`；破下沿进 `down` 后，收盘涨过中线才改标 `range`。回横盘后须再次破沿才进趋势，不因站回中线自动恢复涨/跌。
2. **tooltip：** 策略 overlay 下每天显示 W（盒宽分位），分档参考 L；顺序为 P → C → L → W。
3. **六套 overlay** 共用同一套新粘性（close ATR / 标准 ATR 只换脉冲，不换状态机）。

成功标准：国企指数 **2026-04-30**（现数据）P 为横盘相关文案而非「上涨·非横盘」；破沿后贴在中线同侧仍保持趋势；回 `range` 后未破沿不恢复趋势；tooltip 每天有 W 行；rebuild 后切 range 同一日 cell 不变。

### 1.2 非目标

- 改 Donchian N、ATR N、`width_pct_max` / `l_*` 数值、热身、四格顺序、三本账动作。
- 无粘性（盒内一律 range）或中线可双向恢复趋势。
- 回测、绩效、网页调参。
- 宏观 / 融资 / ingest / parquet schema。

## 2. 已锁定决策（grilling）

| 主题 | 选择 |
|------|------|
| 「中段」定义 | 中线 \(M_t=(U_t+L_t)/2\)，与算 \(w_t\) 同一因果盒 |
| 退出趋势 | `up` 且 \(C_t < M_t\)（未破下沿）→ `range`；`down` 且 \(C_t > M_t\)（未破上沿）→ `range` |
| 贴中线 \(C=M\) | 保持原趋势（与等号不算破沿一致） |
| 回横盘后再站回中线同侧 | **不**自动恢复 up/down；须再破沿 |
| 历史箭头重算 | 接受；必须 rebuild |
| W 文案 | 两档：\(\le40\) 可收敛建 / \(>40\) 未收敛；缺失 `W: —` |
| W 显示 | **每天**显示（与 L 一样） |
| tooltip 顺序 | P → C → L → **W** |

## 3. 粘性状态机（覆盖前置 §3.2）

盒子与破沿定义不变：收盘 \(>\) 上沿为向上破；\( < \) 下沿为向下破；等号在盒内。

中线（无未来函数）：

\[
M_t = \frac{U_t + L_t}{2}
\]

\(U_t,\ L_t\) 为当日因果 Donchian（窗口 \([t-n,t-1]\)）。

初始状态 `range`。逐日：

```text
若 收盘 > 上沿 → up
否则若 收盘 < 下沿 → down
否则若 昨为 up 且 收盘 ≥ 中线 → 保持 up
否则若 昨为 down 且 收盘 ≤ 中线 → 保持 down
否则 → range
```

可由 down 当日翻到 up（先匹配破上沿）。盒子或收盘缺失 → 该日状态 `None`（格子 `none`，与前置一致）。

`price_coil` 仍为：状态 = `range` **且** \(W_t \le\) `width_pct_max`。本 delta 不改 \(W\) 的计算，只改何时进入 `range`。

## 4. Cache / API：`w_pct`

`compute_strategy1` 的 `daily` 增加：

- `w_pct`: `list[float | null]`，与 `l_pct` 同形，为当日盒宽近 `strategy1.percentile_years` 的分位（已有 `_trailing_percentile(width, …)`）。

`DAILY_KEYS` / `_slice_daily` 纳入 `w_pct`。`strategy1` 与 `strategy1_tr` 的 `w_pct` 相同（与 ATR 无关）。旧 cache 缺键 → API/前端按缺失处理，不得报错。

不新增独立 REST 字段名；仍经现有 `strategy1_daily` 下发。

## 5. 前端 tooltip

仅情绪详情、策略 overlay。在现有 P/C/L 之后追加 W。

| 键 | zh-CN |
|----|--------|
| `strategy1.pcl.wCoil` | `W: {n}（≤40 可收敛建）` |
| `strategy1.pcl.wWide` | `W: {n}（>40 未收敛）` |
| `strategy1.pcl.wMissing` | `W: —` |

- \(n\) 与 L 一样对分位取整（`toFixed(0)`）。
- 分界为 `width_pct_max`（40）：\(W\le 40\) 用 `wCoil`，\(W>40\) 用 `wWide`。
- 五语言同步（en/ja/ko/zh-TW 语义对齐）。

## 6. 测试

`tests/test_strategy1.py` 为主；前端/i18n 契约补条。合成序列，不打外网。

必须覆盖：

1. **破上沿后贴上半区：** \(U\) 破后 \(M \le C \le U\) → 保持 `up`。  
2. **跌破中线：** 昨 `up`，\(L < C < M\) → `range`。  
3. **回 range 不自动恢复：** `range` 后 \(C > M\) 但仍 \(C \le U\) → 仍 `range`。  
4. **破下沿对称** 与贴中线保持趋势。  
5. **同日翻向：** 昨 `down`，今日 \(C > U\) → `up`。  
6. **`w_pct`：** daily 与 dates 等长；写入分位；切片保留。  
7. **前端源码：** tooltip 组装顺序含 W，且在 L 之后；i18n 五语言有 `wCoil`/`wWide`/`wMissing`。  
8. **无未来函数 / 热身 / 四格其余：** 不被本 delta 改坏。

## 7. 验收

- [ ] 粘性符合 §3；4/30 类「回盒过中线」日标横盘而非锁涨/跌。  
- [ ] 六套策略共用新状态；脉冲差异仍只来自 ATR 口径。  
- [ ] tooltip 每天 P→C→L→W；W 两档文案正确。  
- [ ] rebuild 后切 3M/10Y 同一日 cell/`w_pct` 不变。  
- [ ] `conda run -n web4_vi python -m pytest` 相关测试通过。

## 8. 实现触及面

| 区域 | 变更 |
|------|------|
| `metrics/strategy1.py` | `_sticky_states` 中线退出；`daily.w_pct` |
| `web/js/risk.js` | `formatWLine`；PCL 追加 W |
| `web/i18n/*.json` | W 三键 × 五语言 |
| `tests/` | §6 |

不改 overlay token、不改 `atr_kind` 分流、不改 settings 数值键。
