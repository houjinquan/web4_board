# Web4 Board — `bottom` / `top` 趋势天数门槛（2026-09-16）

**日期:** 2026-09-16  
**状态:** 已实现  
**仓库路径:** `web4_project/web4_board`  
**补丁对象:** `docs/superpowers/specs/2026-09-15-web4-board-strategy1-narratives-design.md` 中 `bottom` / `top` 入口谓词  
**真源落地后:** `metrics/strategy1.py` + `config/settings.json` → `strategy1`（冲突时以代码为准）

**Grill 结论:** 经典大底 / 大顶须先站稳趋势——`price_state` 连续同向交易日数 ≥ `min_trend_days`（默认 3，共享键）。不拆叙事、不改动作表 / 互斥全序 / 脉冲公式 / 其它叙事门槛。接受副作用：趋势未满 N 日的早期 `top` 可落 `short_slaughter`；早期 `bottom` 多落 `dull_knife` / `none`。

改门槛与 daily 字段后须 **rebuild market cache**。

---

## 1. 谓词

```
bottom ⟺
  price_state == down
  ∧ price_state_days >= min_trend_days
  ∧ 价下一级
  ∧ vol 上一级
  ∧ (L1≥90 ∨ L3≥80)

top ⟺
  price_state == up
  ∧ price_state_days >= min_trend_days
  ∧ price_atr_up[t] ∧ price_atr_up[t−1]
  ∧ (price_atr_up_l2[t] ∨ price_atr_up_l2[t−1])
  # 不看 vol；缺 t−1 → 否（显式保留，与天数条件 AND）
```

### 1.1 `price_state_days`

以当日为终点、连续交易日 `price_state` 相同的长度（含当日）。

- 破沿进场当日 = 1  
- 遇 `range` / 对侧 / `None` → 断开  
- `price_coil` 在 `range` 内翻转 **不**重置（只看 `price_state`）  
- `price_state is None` → 字段为 `null`（不是 0）

### 1.2 Settings

| 键 | 默认 | 约束 |
|----|------|------|
| `min_trend_days` | `3` | `int >= 1`；加载失败则抛错 |

`bottom` 与 `top` **共用**该键。

---

## 2. 展示契约

- `daily.price_state_days`：与 `price_state` 等长；非 `None` 状态为正整数 run-length  
- Tooltip P 状态行折入天数（`up` / `down` / `range` 均附）：  
  - 中文等：`P：statu {body} · N日`  
  - 英文：`P：statu {body} · Nd`  
  - 韩文：`· N일`  
- `vol_state` 不引进天数门槛，也不进本行

---

## 3. 不变

- 互斥全序：`bottom → top → short_slaughter → up_stable → coil_build → dull_knife → none`
- 动作表、R1、`ls_reverse_*`、脉冲倍数、Donchian / 粘性、L·W 门槛：不变
- `top` 仍要双日价上一级 + 至少一日二级；仍不看 vol
- `short_slaughter` 09-16 脉冲地板补丁不变
