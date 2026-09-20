# Web4 Board — `short_slaughter` 价格状态门（2026-09-18）

**日期:** 2026-09-18  
**状态:** 已实现  
**仓库路径:** `web4_project/web4_board`  
**补丁对象:** `docs/superpowers/specs/2026-09-16-web4-board-short-slaughter-pulse-floor-design.md` 中 `short_slaughter` 入口谓词  
**真源落地后:** `metrics/strategy1.py`（冲突时以代码为准）

**Grill 结论:** 屠宰场入口加 `price_state ∈ {up, down}`（文档可写 `!=range`）；代码用 `ps in ("up", "down")`，显式排除 `None`。`range` 日够格脉冲正常下落（09-20 起因陈仓价格须静，价上脉冲日多为 `none`，不再常为 `coil_build`）。不改脉冲地板、suppress、动作表、互斥全序、`ls` 反手、settings。

改谓词后须 **rebuild market cache**。

**后续:** `coil_build` 价格须静见 `docs/superpowers/specs/2026-09-20-web4-board-coil-build-quiet-price-design.md`。

---

## 1. 谓词（在 09-16 脉冲地板上叠加状态门）

```
short_slaughter ⟺
  price_state ∈ {up, down}     # 文档可写 !=range；None 不进
  ∧ price_up_max ≥ 1
  ∧ vol_up_max ≥ 1
  ∧ ¬(price_up_max == 1 ∧ vol_up_max == 1)
  ∧ ¬(L1≤10 ∨ L3≤20)          # l_stop_suppress，仍只挡本叙事
```

### 1.1 行为后果

| 场景 | 结果 |
|------|------|
| `range` + 原可屠宰脉冲 | 屠宰场否 → 互斥下落（09-20 起多为 `none`；价静时仍可 `coil_build`） |
| `up` / `down` + 够格脉冲 | 仍可屠宰场（`down` 仍压过 `dull_knife`） |
| `price_state is None` | **不进** |

---

## 2. 不变

- 脉冲 3×3 地板与 `(1,1)` 排除（09-16）
- 互斥全序：`bottom → top → short_slaughter → up_stable → coil_build → dull_knife → none`
- 动作表、R1、`ls_reverse_*`、settings 键、脉冲倍数常量
- 不拆叙事、不加强度字段

---

## 3. 实现要点

- `_classify_narratives` 中 `slaughter` 增加 `ps in ("up", "down")`
- 勿写 `ps != "range"`（`None` 会误通过）
