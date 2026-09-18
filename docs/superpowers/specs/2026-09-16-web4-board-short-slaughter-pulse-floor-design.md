# Web4 Board — `short_slaughter` 脉冲地板（2026-09-16）

**日期:** 2026-09-16  
**状态:** 已实现；实现计划：`docs/superpowers/plans/2026-09-16-web4-board-short-slaughter-pulse-floor.md`  
**仓库路径:** `web4_project/web4_board`  
**补丁对象:** `docs/superpowers/specs/2026-09-15-web4-board-strategy1-narratives-design.md` 中 `short_slaughter` 入口谓词  
**真源落地后:** `metrics/strategy1.py`（冲突时以代码为准）

**Grill 结论:** 抬高屠宰场入口——按价/vol **当日向上脉冲最高档**切 3×3；排除最高档恰好 `(1,1)`；其余 8 格仍为同一叙事、同一动作。不拆叙事、不加强度字段、不改动作表 / 互斥全序 / `ls` 反手 / 其它叙事。

改脉冲消费后须 **rebuild market cache**。

---

## 1. 谓词（取代 09-15「价上一级 ∧ vol 上一级」）

```
short_slaughter ⟺
  price_up_max ≥ 1
  ∧ vol_up_max ≥ 1
  ∧ ¬(price_up_max == 1 ∧ vol_up_max == 1)
  ∧ ¬(L1≤10 ∨ L3≤20)          # l_stop_suppress，仍只挡本叙事
# 仍不要求 price_state（已被 2026-09-18 价格状态门取代）
```

等价：`两边都有向上脉冲` ∧ `至少一边最高档 ≥ 2` ∧ `非 suppress`。

**后续补丁:** `price_state ∈ {up, down}` 见 `docs/superpowers/specs/2026-09-18-web4-board-short-slaughter-price-state-gate-design.md`。

### 1.1 `*_up_max`

由嵌套布尔推出，∈ `{0,1,2,3}`：

- 3 ⟺ `*_atr_up_l3`
- 2 ⟺ `*_atr_up_l2 ∧ ¬l3`
- 1 ⟺ `*_atr_up ∧ ¬l2`
- 0 ⟺ 无向上一级脉冲

价、vol 各自独立计算。

### 1.2 3×3

| 价\vol | 1 | 2 | 3 |
|--------|---|---|---|
| **1** | ✗ 不进屠宰场 | ✓ | ✓ |
| **2** | ✓ | ✓ | ✓ |
| **3** | ✓ | ✓ | ✓ |

八格 ✓ → 同一 `short_slaughter` → `short_op=stop` / `long_op=hold`。

---

## 2. 不变

- 互斥全序：`bottom → top → short_slaughter → up_stable → coil_build → dull_knife → none`
- `(1,1)` 或 suppress 失败 → 继续试更低优先级叙事
- 动作表、R1、`ls_reverse_*`、settings 键、脉冲倍数常量：不变
- `bottom` / `coil_build` 仍只消费一级；`top` 仍要双日一级 + 至少一日二级

---

## 3. 实现要点

- `_classify_narratives` 需消费 `price_atr_up_l3` 与 `vol_atr_up_l2` / `vol_atr_up_l3`（此前屠宰场只用一级）
- daily 已暴露 l2/l3 字段；本轮**不**新增 `slaughter_*` 强度字段
