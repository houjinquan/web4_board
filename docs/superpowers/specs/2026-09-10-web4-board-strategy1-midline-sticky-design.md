# Web4 Board — 策略1 ATR 带退出粘性 + tooltip W（delta）

**日期:** 2026-09-10（粘性条款 2026-09-11 修订：中线方案作废，改为 2×ATR 缓冲 + 累计两日；W 阈值 2026-09-11 改为 `width_pct_max=70`）  
**状态:** 已确认（grill-me 2026-09-10 / 09-11）；实现计划见 `docs/superpowers/plans/2026-09-11-web4-board-strategy1-atr-sticky.md`  
**仓库路径:** `web4_project/web4_board`  
**前置:**  
- `docs/superpowers/specs/2026-09-07-web4-board-strategy1-design.md`  
- `docs/superpowers/specs/2026-09-09-web4-board-strategy1-standard-atr-design.md`  
- `docs/superpowers/specs/2026-09-10-web4-board-strategy1-align-ui-design.md`  
**运行环境:** conda `web4_vi`

不改写前置 spec 正文。冲突处以本 delta 为准：**覆盖**前置 §3.2 价格粘性状态机、详情 tooltip 的 W 行，以及 `width_pct_max`（默认 **70**，覆盖前置默认 40）。Donchian 盒子、ATR 两套**脉冲**、四格互斥、三本账、L/W 三年窗、热身、切片、无未来函数均沿用。部署后必须 **rebuild market cache**（历史格子与箭头会变）。

> 文件名仍含 `midline-sticky`（grill 早期命名）；正文已改为 ATR 带退出，不以中线为准。

## 1. 目标与非目标

### 1.1 目标

1. **粘性：** 破沿进 `up`/`down`；趋势内用「盒沿 ± 2×ATR」作退出带；自进入该段趋势起**累计**满 2 个越线日（不必连续）才改 `range`。回横盘后须再破沿才进趋势。
2. **两套账分叉：** 收盘 ATR 账用收盘价 vs 收盘 ATR；标准 ATR 账用 low/high vs 标准 ATR（见 §3）。因此 `strategy1` 与 `strategy1_tr` 的 `price_state` / 格子 / 仓位路径可以不同。
3. **tooltip：** 策略 overlay 下每天显示 W（盒宽分位），分档参考 L；顺序 P → C → L → W。

成功标准：破沿后未满 2 个越线日保持趋势；满 2 日改 `range`；回 `range` 后未破沿不恢复趋势；ATR 缺失日不计数；tooltip 每天有 W；rebuild 后切 range 同一日 cell 不变。

**现数据对照（人工抽查，非硬编码）：** 国企 2026-04-21 破上沿后，收盘 ATR 账约 **4/27** 起 `range`，**4/30 为横盘**；标准 ATR 账约 **4/28** 起 `range`，4/30 亦为横盘（以 rebuild 后为准）。

### 1.2 非目标

- 中线 \((U+L)/2\) 退出（已否决）。
- 无粘性，或回横盘后站回缓冲带内自动恢复趋势。
- 越线日必须连续；网页调参退出倍数。
- 改 Donchian N、ATR N、`l_*`、热身、四格顺序、三本账动作、脉冲公式。
- 宏观 / 融资 / ingest / parquet schema。

## 2. 已锁定决策（grilling）

| 主题 | 选择 |
|------|------|
| 退出带 | `up`：\(U - 2\times\mathrm{ATR}\)；`down`：\(L + 2\times\mathrm{ATR}\) |
| 倍数 | 写死 **2**，不新开 settings 键 |
| 确认 | 同段趋势内**累计任意 2 日**越线（不必连续）；满 2 的当日改 `range` |
| 计数范围 | 自进入本段 `up`（或 `down`）起至离开；进 `range` 或翻向后清零 |
| 同向再破沿 | 已在 `up`/`down` 时再次破同向沿：**不清零** 已有越线计数 |
| 收盘 ATR 账 | 越线用**收盘** vs 带；ATR = `close_atr`（标的） |
| 标准 ATR 账 | `up` 越线用**最低价**；`down` 越线用**最高价**；ATR = `true_atr`（标的） |
| ATR / 盒缺失 | 该日不判越线、不计数；趋势保持（除非破对侧沿翻向） |
| 回横盘后再入带内 | 不自动恢复 up/down；须再破沿 |
| 历史重算 | 接受；必须 rebuild |
| W 阈值 | `width_pct_max` **70**（覆盖前置 40）；比较 \(\le\)；格子 `price_coil` 与 tooltip 共用 |
| W 文案 | \(\le70\) 可收敛建 / \(>70\) 未收敛；缺失 `W: —`；**每天**显示 |
| tooltip 顺序 | P → C → L → **W** |

## 3. 粘性状态机（覆盖前置 §3.2）

盒子与破沿不变：收盘 \(>\) 上沿 → 向上破；\( < \) 下沿 → 向下破；等号在盒内。

对当日有效的标的 ATR（按 `atr_kind`）：

\[
\begin{align*}
\mathrm{band}^{\mathrm{up}}_t &= U_t - 2 \cdot \mathrm{ATR}_t \\
\mathrm{band}^{\mathrm{down}}_t &= L_t + 2 \cdot \mathrm{ATR}_t
\end{align*}
\]

越线判定：

| `atr_kind` | `up` 越线 | `down` 越线 |
|------------|-----------|-------------|
| `close` | \(C_t < \mathrm{band}^{\mathrm{up}}_t\) | \(C_t > \mathrm{band}^{\mathrm{down}}_t\) |
| `tr` | \(\mathrm{low}_t < \mathrm{band}^{\mathrm{up}}_t\) | \(\mathrm{high}_t > \mathrm{band}^{\mathrm{down}}_t\) |

缺 high/low 时仍按现有策略：用 close 填（与盒子/标准 ATR 一致）。

状态机维护 `prev`、`up_breach_count`、`down_breach_count`（仅内存/计算过程，不进 cache）。初始 `range`，两计数为 0。逐日：

```text
若 收盘 > 上沿 →
  up；若昨状态不是 up 则 up_breach_count = 0；down_breach_count = 0
否则若 收盘 < 下沿 →
  down；若昨状态不是 down 则 down_breach_count = 0；up_breach_count = 0
否则若 昨为 up →
  若 ATR 与盒子有效且 up 越线成立 → up_breach_count += 1
  若 up_breach_count ≥ 2 → range，两计数清零
  否则保持 up
否则若 昨为 down →
  对称（down 越线 → down_breach_count += 1；≥2 → range）
否则 → range，两计数清零
```

可由 down 当日翻到 up（先匹配破上沿）。盒子或收盘缺失 → 该日状态 `None`（格子 `none`）；计数是否保留：与「ATR 缺失不计数」一致——**不增加计数、不强制清零**，次日若恢复且昨逻辑上仍视为上一有效趋势则继续（实现上：缺失日 `append(None)` 且 **不更新 `prev`**，与现 `_sticky_states` 在缺失时 `continue` 前是否更新 prev 对齐——现实现缺失日不改 `prev`）。本 delta 明确：**状态为 None 的日子不改 `prev`、不加计数。**

`price_coil` 仍为：状态 = `range` **且** \(W_t \le\) `width_pct_max`。W 的计算不变。

**后果：** `compute_strategy1(..., atr_kind="close"|"tr")` 必须各自跑粘性（不能两套共用一份 `price_state`）。`price_coil` / cells / 三本账随之分叉。

## 4. Cache / API：`w_pct`

`daily` 增加 `w_pct`：`list[float | null]`，与 `l_pct` 同形（盒宽近 `strategy1.percentile_years` 分位）。`DAILY_KEYS` / `_slice_daily` 纳入。

`w_pct` 与 ATR 无关，两套 cache 块数值相同；`price_state` / `price_coil` / `cell` / 仓位则两套可不同。旧 cache 缺 `w_pct` → 前端当缺失。

## 5. 前端 tooltip

仅情绪详情、策略 overlay。在 P/C/L 之后追加 W。

| 键 | zh-CN |
|----|--------|
| `strategy1.pcl.wCoil` | `W: {n}（≤70 可收敛建）` |
| `strategy1.pcl.wWide` | `W: {n}（>70 未收敛）` |
| `strategy1.pcl.wMissing` | `W: —` |

- \(n\) 与 L 一样取整；分界 `width_pct_max`（70）。比较为 \(\le\)（W=70 算可收敛建）。
- 五语言同步。

## 6. 测试

`tests/test_strategy1.py` 为主；前端/i18n 契约补条。合成序列，不打外网。

必须覆盖：

1. **收盘账 up：** 破上沿后，两日（可不相邻）\(C < U-2\cdot\mathrm{ATR}^{c}\) → 第二日 `range`；其间未越线日保持 `up` 且计数不减。  
2. **标准账 up：** 越线看 **low** vs \(U-2\cdot\mathrm{ATR}^{tr}\)；与收盘账在同序列上可在不同日进 `range`。  
3. **down 对称**（收盘用 C；标准账用 high）。  
4. **同向再破沿不清零** 已有越线计数。  
5. **ATR 缺失日** 不计数、保持趋势。  
6. **回 range 不自动恢复：** `range` 后价回退出带内侧但仍未破沿 → 仍 `range`。  
7. **同日翻向：** 昨 `down`，今日破上沿 → `up`（计数按新段）。  
8. **`w_pct`：** 与 dates 等长；切片保留。  
9. **前端：** tooltip 顺序 L 后有 W；五语言三键。  
10. 无未来函数 / 热身 / 四格其余不被改坏。

## 7. 验收

- [ ] 粘性符合 §3；close 与 tr 两套 P 可分叉。  
- [ ] 人工抽查国企 4/21 后：收盘账约 4/27、`tr` 约 4/28 起横盘，4/30 为横盘（rebuild 后）。  
- [ ] tooltip 每天 P→C→L→W。  
- [ ] rebuild 后切 3M/10Y 同一日 cell/`w_pct` 不变。  
- [ ] `conda run -n web4_vi python -m pytest` 相关测试通过。

## 8. 实现触及面

| 区域 | 变更 |
|------|------|
| `metrics/strategy1.py` | `_sticky_states` 改为按 ATR 带 + 双计数；签名需传入 high/low/atr 或在 `compute_strategy1` 内分支；每 `atr_kind` 独立粘性；`daily.w_pct` |
| `config/settings.json` | `strategy1.width_pct_max` **40 → 70**（`price_coil` 随之变） |
| `web/js/risk.js` | `formatWLine` 分界 70；PCL 追加 W |
| `web/i18n/*.json` | W 三键 × 五语言（文案阈值 70） |
| `tests/` | §6 |

不改 overlay token、不改脉冲公式。退出倍数 2 仍写死在策略代码/常量。`width_pct_max` 走 settings。
