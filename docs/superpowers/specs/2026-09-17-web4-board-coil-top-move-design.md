# Web4 Board — `coil_build` 禁价下脉冲 + `top` 5 日 ATR 涨幅（2026-09-17）

**日期:** 2026-09-17  
**状态:** 已实现  
**仓库路径:** `web4_project/web4_board`  
**补丁对象:** `docs/superpowers/specs/2026-09-15-web4-board-strategy1-narratives-design.md` 中 `coil_build` / `top`；叠加 2026-09-16 趋势天数补丁  
**真源落地后:** `metrics/strategy1.py` + `config/settings.json` → `strategy1`（冲突时以代码为准）

**后续补丁:** `coil_build` 价格门已由 2026-09-20 扩成「价格须静」（`¬价上 ∧ ¬价下`）；见 `docs/superpowers/specs/2026-09-20-web4-board-coil-build-quiet-price-design.md`。下文 §1 中 coil 谓词以 09-20 为准。

**Grill 结论:**

1. `coil_build` 增加「当日价格不能向下脉冲」：`not price_atr_down`（一级；嵌套下亦排除二/三级向下）。缺脉冲当假 → 不挡 coil_build。  
2. `top` 增加「最近 5 日总涨幅 > 5·ATR」：`(close[t]−close[t−5])/ATR[t] > 5`；ATR 跟 `atr_kind`；窗口不足或 ATR 无效 → top 否。  
3. `min_trend_days` 全局默认 **3→5**（bottom/top 共用）。  
4. 模块常量 `TOP_MOVE_DAYS=5`、`TOP_MOVE_ATR_MULT=5.0`（不进 settings）。  
5. daily 暴露 `price_move_5d_atr`（float|null）与 `price_move_5d_ok`（true/false|null）；算不出时两者皆 null。  
6. PCL tooltip 每日显示 `5日涨幅=x.x·ATR`（一位小数；缺→「—」），插在 P 状态后、价格脉冲前；不标过线。

改门槛 / daily 字段后须 **rebuild market cache**。

---

## 1. 谓词

```
coil_build ⟺
  price_coil                    # range ∧ (W缺 ∨ W≤70)
  ∧ not price_atr_down          # 当日无价格向下一级（缺→假→不挡）
  ∧ vol 上一级
  ∧ (L1≤80 ∨ L3≤70)

top ⟺
  price_state == up
  ∧ price_state_days >= min_trend_days
  ∧ (close[t] - close[t-5]) / ATR[t] > TOP_MOVE_ATR_MULT
  ∧ price_atr_up[t] ∧ price_atr_up[t−1]
  ∧ (price_atr_up_l2[t] ∨ price_atr_up_l2[t−1])
  # 不看 vol；缺 t−1 / 窗口不足 / ATR≤0|NaN → 否
```

### 1.1 ATR 账本

| `atr_kind` | 分母 `ATR[t]` |
|------------|---------------|
| `close` | `close_atr[t]` |
| `tr` | `true_atr[t]` |

分子恒为 close 差。

### 1.2 Settings

| 键 | 默认 | 约束 |
|----|------|------|
| `min_trend_days` | `5` | `int >= 1`；bottom/top 共用 |

`TOP_MOVE_*` 为模块常量，非 settings。

---

## 2. 展示契约

- `daily.price_move_5d_atr` / `daily.price_move_5d_ok`：与 dates 等长  
- Tooltip（全 locale）：`move5dLine` / `move5dMissing`；不展示 ok 布尔  
- 行序：叙事 → P 状态(+天数) → **5 日涨幅** → V 状态 → 价格脉冲 → …

---

## 3. 不变

- 互斥全序、动作表、R1、`ls_reverse_*`、脉冲倍数、Donchian / 粘性、L·W 数值门槛（除本补丁谓词外）  
- `short_slaughter` 09-16 脉冲地板补丁不变  
- `bottom` 谓词除共享 `min_trend_days` 默认抬高外不变  
