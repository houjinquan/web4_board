# Web4 Board — `coil_build` 价格须静（2026-09-20）

**日期:** 2026-09-20  
**状态:** 已实现  
**仓库路径:** `web4_project/web4_board`  
**补丁对象:** `docs/superpowers/specs/2026-09-17-web4-board-coil-top-move-design.md` 中 `coil_build` 价格门  
**真源落地后:** `metrics/strategy1.py`（冲突时以代码为准）

**Grill 结论:** `coil_build` 价格门从「禁价下一级」扩成「价格须静」：`¬price_atr_up ∧ ¬price_atr_down`（一级；嵌套下二/三级亦挡）。任一侧缺 → 当假 → 不挡。`range` + 价上一级 + 其余够格 → `none`（不再陈仓）。不改 coil / L / vol / 动作表 / 互斥全序 / settings / daily 字段 / tooltip 结构。

改谓词后须 **rebuild market cache**。

**回测对比:** `data/backtest/coil_quiet_price_compare/`（`--start 2020-01-01`；baseline=改前 `summary.json`；详见 `REPORT.md`）。

---

## 1. 谓词

```
coil_build ⟺
  price_coil                         # range ∧ (W缺 ∨ W≤70)
  ∧ ¬price_atr_up                    # 当日无价格向上一级（缺→假→不挡）
  ∧ ¬price_atr_down                  # 当日无价格向下一级（缺→假→不挡）
  ∧ vol 上一级
  ∧ (L1≤80 ∨ L3≤70)
```

### 1.1 行为后果

| 场景 | 结果 |
|------|------|
| coil + 价静 + vol上 + l_coil | 仍 `coil_build` |
| coil + 价下一级 + … | `none`（与 09-17 同） |
| coil + 价上一级 + … | **`none`（新）** |
| 价上或价下缺 | 该侧不挡 |

---

## 2. 不变

- 互斥全序：`bottom → top → short_slaughter → up_stable → coil_build → dull_knife → none`
- 动作表（陈仓仍 `open` / `flat`）、R1、`ls_reverse_*`
- coil 定义、`l_coil`、vol 上一级、settings、脉冲倍数
- daily 字段集与 tooltip 文案结构
- 其它叙事谓词

---

## 3. 实现要点

- `_classify_narratives`：`coil_build = coil and (not pau) and (not pad) and vau and l_coil`
- 测试：价上 / 价下一级均挡；两侧皆假才进；屠宰场 `range` 下落因价上不再落陈仓 → `none`
