# Web4 Board 策略1 ATR 带退出粘性 + tooltip W Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把策略1价格粘性改为「盒沿 ± 2×ATR、同段累计 2 个越线日退出」；收盘 ATR 账与标准 ATR 账分叉；详情 tooltip 每天追加 W 行（P→C→L→W）。

**Architecture:** 扩展 `_sticky_states`，按 `atr_kind` 传入标的 ATR 与 high/low，维护 `up_breach_count` / `down_breach_count`。`compute_strategy1` 每套 `atr_kind` 独立跑粘性与格子。`daily` 增加 `w_pct`；前端 `formatWLine` 接在 L 后、盒行前。

**Tech Stack:** Python 3.11（conda `web4_vi`）、pytest、pandas；前端 `web/js/risk.js` ES modules；五语 i18n JSON。

## Global Constraints

- 规格真源：`docs/superpowers/specs/2026-09-10-web4-board-strategy1-midline-sticky-design.md`（正文已是 ATR 带退出，不以中线为准）
- 前置沿用：`2026-09-07` / `2026-09-09` / `2026-09-10-align-ui`（四格、三本账、脉冲、热身不改）
- **仅**使用 conda `web4_vi`：`conda run -n web4_vi python -m pytest …`
- 退出倍数写死 **2**（模块常量 `STICKY_ATR_MULT = 2`），不改 `settings.json`
- 无未来函数：ATR 仍为窗口止于 t−1
- 状态 `None` 日：不改 `prev`、不加计数
- 已在 `up`/`down` 时再次破同向沿：**不清零** 越线计数；从非该趋势进入时清零对侧并重置本侧计数
- 部署后必须 rebuild market cache；用户未要求时可暂缓 git commit，但步骤仍写出

---

## File Structure

```text
metrics/strategy1.py     STICKY_ATR_MULT；重写 _sticky_states；daily.w_pct；按 atr_kind 独立粘性
web/js/risk.js           formatWLine；strategyPclHtml 在 L 后追加 W
web/i18n/{zh-CN,zh-TW,en,ja,ko}.json   wCoil / wWide / wMissing
tests/test_strategy1.py  粘性单测 + w_pct + close/tr 分叉
tests/test_i18n.py       W 键与源码契约
docs/superpowers/specs/2026-09-10-web4-board-strategy1-midline-sticky-design.md
                         状态行补「实现计划见 …」
```

不改 `config/settings.json`、宏观、ingest、overlay token。

---

### Task 1: ATR 带粘性状态机（`_sticky_states`）

**Files:**
- Modify: `metrics/strategy1.py`
- Modify: `tests/test_strategy1.py`

**Interfaces:**
- Produces:
  - `STICKY_ATR_MULT: int = 2`
  - `_sticky_states(close, upper, lower, atr, *, atr_kind: str, high: pd.Series | None = None, low: pd.Series | None = None) -> list[str | None]`
  - `atr_kind=="close"`：越线用收盘；`atr_kind=="tr"`：`up` 用 `low`，`down` 用 `high`（缺则填 close，由调用方保证）
  - 其它签名行为见 spec §3

- [ ] **Step 1: Write failing tests**

在 `tests/test_strategy1.py` 增加 import：`_sticky_states`（若不想导出公有，可测 `compute_strategy1`；本计划允许从模块 import `_sticky_states`，与现有 `_transition` 一致）。

追加：

```python
from metrics.strategy1 import STICKY_ATR_MULT, _sticky_states


def test_sticky_atr_mult_is_two():
    assert STICKY_ATR_MULT == 2


def test_sticky_close_two_nonconsecutive_breaches_exit_up():
    # upper=100, atr=10 → band_up = 80; breaches at C=79 and C=70 (non-adjacent)
    close = pd.Series([50.0, 101.0, 90.0, 79.0, 90.0, 70.0, 85.0, 85.0])
    upper = pd.Series([100.0] * 8)
    lower = pd.Series([0.0] * 8)
    atr = pd.Series([10.0] * 8)
    states = _sticky_states(close, upper, lower, atr, atr_kind="close")
    assert states[1] == "up"   # breakout
    assert states[2] == "up"
    assert states[3] == "up"   # first breach, count=1
    assert states[4] == "up"   # no breach
    assert states[5] == "range"  # second breach
    assert states[6] == "range"  # no re-stick without breakout


def test_sticky_close_same_side_rebreak_keeps_breach_count():
    # up at i=1; breach i=2; re-break upper i=3 (C>U) must NOT reset count;
    # breach i=4 → range
    close = pd.Series([50.0, 101.0, 79.0, 102.0, 70.0, 90.0])
    upper = pd.Series([100.0] * 6)
    lower = pd.Series([0.0] * 6)
    atr = pd.Series([10.0] * 6)
    states = _sticky_states(close, upper, lower, atr, atr_kind="close")
    assert states[1] == "up"
    assert states[2] == "up"  # breach 1
    assert states[3] == "up"  # re-break upper, count stays 1
    assert states[4] == "range"  # breach 2


def test_sticky_tr_uses_low_for_up_exit():
    # close stays above band so close-kind would not breach; low dips twice
    close = pd.Series([50.0, 101.0, 95.0, 95.0, 95.0, 95.0])
    high = pd.Series([50.0, 101.0, 96.0, 96.0, 96.0, 96.0])
    low = pd.Series([50.0, 100.0, 79.0, 90.0, 70.0, 90.0])
    upper = pd.Series([100.0] * 6)
    lower = pd.Series([0.0] * 6)
    atr = pd.Series([10.0] * 6)  # band_up=80
    close_states = _sticky_states(close, upper, lower, atr, atr_kind="close")
    tr_states = _sticky_states(
        close, upper, lower, atr, atr_kind="tr", high=high, low=low
    )
    assert close_states[2] == "up"
    assert close_states[4] == "up"  # C=95 never < 80
    assert tr_states[2] == "up"  # first low breach
    assert tr_states[4] == "range"  # second low breach


def test_sticky_missing_atr_does_not_count():
    close = pd.Series([50.0, 101.0, 70.0, 70.0, 70.0])
    upper = pd.Series([100.0] * 5)
    lower = pd.Series([0.0] * 5)
    atr = pd.Series([10.0, 10.0, float("nan"), 10.0, 10.0])
    states = _sticky_states(close, upper, lower, atr, atr_kind="close")
    assert states[1] == "up"
    assert states[2] == "up"  # would breach but ATR nan → no count
    assert states[3] == "up"  # breach 1
    assert states[4] == "range"  # breach 2


def test_sticky_down_close_two_breaches():
    # band_down = 0+20=20; breach C > 20 while in down
    close = pd.Series([50.0, -1.0, 10.0, 25.0, 10.0, 30.0, 15.0])
    upper = pd.Series([100.0] * 7)
    lower = pd.Series([0.0] * 7)
    atr = pd.Series([10.0] * 7)
    states = _sticky_states(close, upper, lower, atr, atr_kind="close")
    assert states[1] == "down"
    assert states[2] == "down"
    assert states[3] == "down"  # breach 1
    assert states[4] == "down"
    assert states[5] == "range"  # breach 2


def test_sticky_flip_down_to_up_same_day():
    close = pd.Series([50.0, -1.0, 101.0])
    upper = pd.Series([100.0] * 3)
    lower = pd.Series([0.0] * 3)
    atr = pd.Series([10.0] * 3)
    states = _sticky_states(close, upper, lower, atr, atr_kind="close")
    assert states[1] == "down"
    assert states[2] == "up"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi python -m pytest tests/test_strategy1.py::test_sticky_atr_mult_is_two tests/test_strategy1.py::test_sticky_close_two_nonconsecutive_breaches_exit_up tests/test_strategy1.py::test_sticky_close_same_side_rebreak_keeps_breach_count tests/test_strategy1.py::test_sticky_tr_uses_low_for_up_exit tests/test_strategy1.py::test_sticky_missing_atr_does_not_count tests/test_strategy1.py::test_sticky_down_close_two_breaches tests/test_strategy1.py::test_sticky_flip_down_to_up_same_day -v`

Expected: FAIL（`STICKY_ATR_MULT` / 新签名未实现，或旧粘性仍锁到对侧沿导致断言失败）

- [ ] **Step 3: Implement `_sticky_states`**

在 `metrics/strategy1.py` 顶部常量区（`DAILY_KEYS` 附近）加：

```python
STICKY_ATR_MULT = 2
```

替换 `_sticky_states` 为：

```python
def _sticky_states(
    close: pd.Series,
    upper: pd.Series,
    lower: pd.Series,
    atr: pd.Series,
    *,
    atr_kind: str,
    high: pd.Series | None = None,
    low: pd.Series | None = None,
) -> list[str | None]:
    if atr_kind not in {"close", "tr"}:
        raise ValueError(f"atr_kind must be 'close' or 'tr', got {atr_kind!r}")
    hi = high if high is not None else close
    lo_bar = low if low is not None else close
    prev = "range"
    up_n = 0
    down_n = 0
    states: list[str | None] = []
    for i in range(len(close)):
        c = close.iloc[i]
        u = upper.iloc[i]
        lo = lower.iloc[i]
        if pd.isna(c) or pd.isna(u) or pd.isna(lo) or float(u) < float(lo):
            states.append(None)
            continue
        cf, uf, lf = float(c), float(u), float(lo)
        a = atr.iloc[i]
        a_ok = not pd.isna(a)
        if cf > uf:
            if prev != "up":
                up_n = 0
            down_n = 0
            cur = "up"
        elif cf < lf:
            if prev != "down":
                down_n = 0
            up_n = 0
            cur = "down"
        elif prev == "up":
            if a_ok:
                band = uf - STICKY_ATR_MULT * float(a)
                px = cf if atr_kind == "close" else float(lo_bar.iloc[i])
                if px < band:
                    up_n += 1
            if up_n >= 2:
                cur = "range"
                up_n = 0
                down_n = 0
            else:
                cur = "up"
        elif prev == "down":
            if a_ok:
                band = lf + STICKY_ATR_MULT * float(a)
                px = cf if atr_kind == "close" else float(hi.iloc[i])
                if px > band:
                    down_n += 1
            if down_n >= 2:
                cur = "range"
                up_n = 0
                down_n = 0
            else:
                cur = "down"
        else:
            cur = "range"
            up_n = 0
            down_n = 0
        states.append(cur)
        prev = cur
    return states
```

注意：`tr` 分支读取 `lo_bar.iloc[i]` / `hi.iloc[i]` 前若该格为 NA，视为该日不越线（与 ATR 缺失同类：不计数）。实现时可加：

```python
px_raw = lo_bar.iloc[i] if atr_kind == "tr" else c
# ...
if atr_kind == "tr" and (pd.isna(lo_bar.iloc[i]) if prev == "up" else pd.isna(hi.iloc[i])):
    # skip increment
```

最小实现：调用方已 `fillna(close)`，单测传入完整 series 即可。

- [ ] **Step 4: Run sticky unit tests**

Run: 同 Step 2 命令  

Expected: PASS（若 `compute_strategy1` 仍调用旧签名，整文件收集可能 ERROR——下一步立刻接线）

- [ ] **Step 5: Commit**

```bash
git add metrics/strategy1.py tests/test_strategy1.py
git commit -m "$(cat <<'EOF'
feat(strategy1): ATR-band sticky exit with two-breach confirm

EOF
)"
```

---

### Task 2: 接入 `compute_strategy1` + `w_pct`

**Files:**
- Modify: `metrics/strategy1.py`（`DAILY_KEYS`、`compute_strategy1`）
- Modify: `tests/test_strategy1.py`

**Interfaces:**
- Consumes: Task 1 `_sticky_states` / `STICKY_ATR_MULT`
- Produces: `daily["w_pct"]`；`price_state` 随 `atr_kind` 分叉；`compute_strategy1` 调用  
  `_sticky_states(close, upper, lower, p_atr, atr_kind=atr_kind, high=high, low=low)`  
  其中 `p_atr` 为该套标的 ATR（`p_close_atr` 或 `p_true_atr`）

- [ ] **Step 1: Write failing tests**

```python
def test_daily_includes_w_pct():
    close = [100.0] * 16 + [110.0]
    vol = [20.0] * 16 + [28.0]
    full = compute_strategy1(_bars(close, vol), _s())
    assert "w_pct" in full["daily"]
    assert len(full["daily"]["w_pct"]) == len(full["dates"])


def test_slice_preserves_w_pct():
    close = [100.0 + i for i in range(30)]
    vol = [20.0] * 30
    full = compute_strategy1(_bars(close, vol), _s())
    sliced = slice_strategy1(full, full["dates"][-10:])
    assert sliced["daily"]["w_pct"] == full["daily"]["w_pct"][-10:]


def test_compute_passes_atr_kind_into_sticky():
    """Smoke: both kinds run; w_pct shared; states are allowed labels."""
    close = [100.0 + (i % 5) for i in range(40)]
    high = [c + 2 for c in close]
    low = [c - 2 for c in close]
    vol = [20.0] * 40
    bars = _bars(close, vol, high, low)
    a = compute_strategy1(bars, _s(), "close")
    b = compute_strategy1(bars, _s(), "tr")
    assert a["daily"]["w_pct"] == b["daily"]["w_pct"]
    assert set(a["daily"]["price_state"]) <= {None, "up", "down", "range"}
    assert "w_pct" in a["daily"]
```

（close/tr 粘性分叉已由 Task 1 的 `test_sticky_tr_uses_low_for_up_exit` 钉死；此处只验接线。）

并把 `test_compute_strategy1_exposes_daily_pcl` 的 key 列表加上 `"w_pct"`：

```python
for key in ("price_state", "price_coil", "price_atr_up", "vol_atr_up", "l_pct", "w_pct", *GEOM_KEYS):
```

可选：把 `"w_pct"` 也加入 `test_close_and_tr_daily_geometry_match` 的共享断言（与 `l_pct` 同类——但 `l_pct` 目前不在 GEOM_KEYS；单独 assert `w_pct` 相等即可）：

```python
assert close_book["daily"]["w_pct"] == tr_book["daily"]["w_pct"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi python -m pytest tests/test_strategy1.py::test_daily_includes_w_pct tests/test_strategy1.py::test_slice_preserves_w_pct tests/test_strategy1.py::test_compute_passes_atr_kind_into_sticky tests/test_strategy1.py::test_compute_strategy1_exposes_daily_pcl -v`

Expected: FAIL（缺 `w_pct` 或 `_sticky_states` 调用签名错误）

- [ ] **Step 3: Wire `compute_strategy1`**

1. `DAILY_KEYS` 在 `"l_pct"` 后加入 `"w_pct"`。
2. 将

```python
price_state = _sticky_states(close, upper, lower)
```

改为（在已算好 `p_close_atr` / `p_true_atr` 之后）：

```python
p_sticky_atr = p_true_atr if atr_kind == "tr" else p_close_atr
price_state = _sticky_states(
    close,
    upper,
    lower,
    p_sticky_atr,
    atr_kind=atr_kind,
    high=high,
    low=low,
)
```

3. `daily` 字典增加：

```python
"w_pct": _nullable_floats(width_pct),
```

（`width_pct` 变量已是盒宽分位 series。）

- [ ] **Step 4: Run strategy1 tests**

Run: `conda run -n web4_vi python -m pytest tests/test_strategy1.py -v`

Expected: PASS（若有旧假设「破沿后长期 sticky」的行为依赖失败，按新规则修断言，不得改回旧粘性）

- [ ] **Step 5: Commit**

```bash
git add metrics/strategy1.py tests/test_strategy1.py
git commit -m "$(cat <<'EOF'
feat(strategy1): wire ATR sticky per atr_kind and expose w_pct

EOF
)"
```

---

### Task 3: i18n W 文案（五语言）

**Files:**
- Modify: `web/i18n/zh-CN.json`, `zh-TW.json`, `en.json`, `ja.json`, `ko.json`
- Modify: `tests/test_i18n.py`

**Interfaces:**
- Produces keys under `strategy1.pcl`: `wCoil`, `wWide`, `wMissing`

- [ ] **Step 1: Write failing i18n asserts**

在 `tests/test_i18n.py` 现有 strategy1 pcl 断言旁追加（例如 `test_strategy1_action_strings_have_no_suffix` 或新建）：

```python
def test_strategy1_w_pct_i18n_keys():
    packs = {lang: _load(lang) for lang in LANGS}  # 沿用文件内已有加载方式
    assert packs["zh-CN"]["strategy1"]["pcl"]["wCoil"] == "W: {n}（≤40 可收敛建）"
    assert packs["zh-CN"]["strategy1"]["pcl"]["wWide"] == "W: {n}（>40 未收敛）"
    assert packs["zh-CN"]["strategy1"]["pcl"]["wMissing"] == "W: —"
    for lang, pack in packs.items():
        pcl = pack["strategy1"]["pcl"]
        assert "wCoil" in pcl and "{n}" in pcl["wCoil"], lang
        assert "wWide" in pcl and "{n}" in pcl["wWide"], lang
        assert pcl["wMissing"].startswith("W:"), lang
```

若文件用 `load_all()` / 不同 helper，跟现有 `test_detail_ui_polish_i18n_keys` 同样的 `packs` 写法。

英文建议：

```json
"wCoil": "W: {n} (≤40 coil/build)",
"wWide": "W: {n} (>40 not coiled)",
"wMissing": "W: —"
```

zh-TW：`可收斂建` / `未收斂`；ja/ko 语义对齐（含 `{n}` 与 ≤40 / >40）。

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi python -m pytest tests/test_i18n.py::test_strategy1_w_pct_i18n_keys -v`

Expected: FAIL（缺键）

- [ ] **Step 3: Add keys**

在五份 JSON 的 `strategy1.pcl` 中、`lMissing` 之后插入 `wCoil` / `wWide` / `wMissing`（zh-CN 用 spec 原文）。

- [ ] **Step 4: Run i18n test**

Run: `conda run -n web4_vi python -m pytest tests/test_i18n.py::test_strategy1_w_pct_i18n_keys -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add web/i18n/*.json tests/test_i18n.py
git commit -m "$(cat <<'EOF'
feat(i18n): add strategy1 W percentile tooltip strings

EOF
)"
```

---

### Task 4: 前端 `formatWLine` + tooltip 顺序

**Files:**
- Modify: `web/js/risk.js`
- Modify: `tests/test_i18n.py`（源码契约）

**Interfaces:**
- Consumes: `daily.w_pct`；i18n `wCoil`/`wWide`/`wMissing`；阈值 40 与 L 一样写死在 formatter（与现 `formatLLine` 写死 80/90 一致；对应 `width_pct_max`）
- Produces: `formatWLine(w)`；`strategyPclHtml` 在 `formatLLine` 之后、`donchian` 盒行之前 `lines.push(formatWLine(...))`

- [ ] **Step 1: Write failing contract tests**

```python
def test_strategy1_w_line_frontend_contracts():
    risk = (JS_DIR / "risk.js").read_text(encoding="utf-8")
    assert "function formatWLine" in risk
    assert "strategy1.pcl.wCoil" in risk
    assert "strategy1.pcl.wWide" in risk
    assert "strategy1.pcl.wMissing" in risk
    assert "formatLLine(daily.l_pct" in risk
    assert "formatWLine(daily.w_pct" in risk
    # Order: L then W
    i_l = risk.index("formatLLine(daily.l_pct")
    i_w = risk.index("formatWLine(daily.w_pct")
    assert i_l < i_w
```

- [ ] **Step 2: Run to verify fail**

Run: `conda run -n web4_vi python -m pytest tests/test_i18n.py::test_strategy1_w_line_frontend_contracts -v`

Expected: FAIL

- [ ] **Step 3: Implement**

在 `formatLLine` 后增加：

```javascript
export function formatWLine(w) {
  if (w == null || Number.isNaN(Number(w))) return t("strategy1.pcl.wMissing");
  const n = Number(w).toFixed(0);
  if (Number(w) <= 40) return t("strategy1.pcl.wCoil", { n });
  return t("strategy1.pcl.wWide", { n });
}
```

在 `strategyPclHtml` 中：

```javascript
  lines.push(formatLLine(daily.l_pct?.[i]));
  lines.push(formatWLine(daily.w_pct?.[i]));
  if (daily.donchian_upper || daily.donchian_lower) {
```

- [ ] **Step 4: Run contracts + i18n**

Run: `conda run -n web4_vi python -m pytest tests/test_i18n.py::test_strategy1_w_pct_i18n_keys tests/test_i18n.py::test_strategy1_w_line_frontend_contracts -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add web/js/risk.js tests/test_i18n.py
git commit -m "$(cat <<'EOF'
feat(ui): show strategy1 W percentile after L in tooltips

EOF
)"
```

---

### Task 5: 全量回归 + spec 指针 + rebuild 备忘

**Files:**
- Modify: `docs/superpowers/specs/2026-09-10-web4-board-strategy1-midline-sticky-design.md`（状态行）
- Run only: pytest；可选 `python -m jobs.markets_cache_rebuild`

- [ ] **Step 1: Update spec status**

将 spec 头部：

```markdown
**状态:** 已确认（grill-me 2026-09-10 / 09-11）；实现计划待写
```

改为：

```markdown
**状态:** 已确认（grill-me 2026-09-10 / 09-11）；实现计划见 `docs/superpowers/plans/2026-09-11-web4-board-strategy1-atr-sticky.md`
```

- [ ] **Step 2: Full related pytest**

Run: `conda run -n web4_vi python -m pytest tests/test_strategy1.py tests/test_series.py tests/test_api_routes.py tests/test_i18n.py -v`

Expected: PASS

- [ ] **Step 3: Rebuild cache（本地验收）**

Run: `conda run -n web4_vi python -m jobs.markets_cache_rebuild`

Expected: 打印 `cache rebuilt`。人工抽查国企 `hk_hscei_vhscei`：策略1-LS 下 2026-04-30 P 为横盘相关；约 4/27 起 range（收盘账）。

- [ ] **Step 4: Commit docs**

```bash
git add docs/superpowers/specs/2026-09-10-web4-board-strategy1-midline-sticky-design.md docs/superpowers/plans/2026-09-11-web4-board-strategy1-atr-sticky.md
git commit -m "$(cat <<'EOF'
docs: link ATR sticky spec to implementation plan

EOF
)"
```

---

## Spec coverage (self-review)

| Spec 项 | Task |
|---------|------|
| ATR 带 + 累计 2 日 / 非连续 | Task 1 |
| close vs tr 越线价 | Task 1–2 |
| 同向再破沿不清零 | Task 1 |
| ATR 缺失不计数 | Task 1 |
| 回 range 不自动恢复 | Task 1 |
| 同日翻向 | Task 1 |
| 每 atr_kind 独立粘性 | Task 2 |
| `w_pct` daily + slice | Task 2 |
| W i18n 两档 | Task 3 |
| tooltip P→C→L→W | Task 4（盒行仍在 W 后，属 polish 已有） |
| rebuild | Task 5 |
| 倍数 2 无 settings | Task 1 常量 |

无 TBD 占位。`_sticky_states` 签名在 Task 1/2 一致。
