# Retire Close ATR Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 删除收盘 ATR 平行账与副图，只保留标准 ATR（TR）；正名 `strategy1_ls|long|short`；旧 cache 无 `strategy1_ledger:"tr"` 时拒绝读策略信号。

**Architecture:** `compute_strategy1(bars, settings)` 永远走现行 TR 路径；cache 只写一个 `strategy1` blob + 根字段 `strategy1_ledger: "tr"`；API 三 token 映射该 blob，忽略 `*_a`；前端三 overlay + 副图 `atr|rv`；回测去掉 `atr_kind` 维。

**Tech Stack:** Python 3.11（conda `web4_vi`）、pytest、pandas、FastAPI；前端 `web/js` ES modules + ECharts；五语 i18n JSON。

## Global Constraints

- 规格真源：`docs/superpowers/specs/2026-09-18-web4-board-retire-close-atr-design.md`
- **仅**使用 conda `web4_vi`：`conda run -n web4_vi python -m pytest …`
- 叙事 / Donchian / 粘性倍数 / L·W / 破沿 / `ls_reverse_*` **一字不改**（只删 close 账路径）
- 历史 spec **不改写**；落地时只改 `CURRENT.md` + `CHANGELOG.md` + `README.md`
- 无 `atr_kind` 别名；无 `*_a` 兼容映射
- 用户未要求时可暂缓 git commit，但步骤仍写出

---

## File Structure

```text
metrics/strategy1.py       删 close_atr / _close_pulse_* / atr_kind；永远 TR
metrics/series.py          只写 strategy1；删 atr_close / strategy1_tr
metrics/build_cache.py     根对象写 strategy1_ledger: "tr"
api/schemas.py             SeriesResponse 去 atr_close
api/routes.py              book_map 仅三 token；校验 ledger；去 atr_close
backtest/config.py         删 ATR_KINDS
backtest/runner.py         无 atr_kind 维；row 保留 atr_kind="tr" 常量
backtest/export_excel.py   列不再按 close|tr 双维展开
backtest/__main__.py       CLI 文案
web/js/risk.js             下拉 / subplot / PCL / overlay 名
web/js/state.js            SUBPLOT_IDS；restoreSessionUi 回落
web/i18n/*.json            删 *A / CloseAtr / pulseClose*
tests/test_strategy1.py    删/改 close 专测
tests/test_series.py       单 blob / 无 atr_close
tests/test_api_routes.py   ledger 409；正名 ls；*_a 无效
tests/test_i18n.py         无 *_a / atr_close
tests/test_backtest_runner.py  4 行/市场
README.md + strategy_change_log/*
```

不改 `config/settings.json` 键。不改宏观 tab。不改 parquet。

---

### Task 0: 捕获删账前标准账回测基线

**Files:**
- Create (gitignore 本地): `data/backtest/retire_close_atr_baseline/summary.json`

**Interfaces:**
- Produces: 基线 JSON；另存仅 `atr_kind == "tr"` 的 `summary_tr_only.json`
- 后续 Task 6 烟测消费此文件

- [ ] **Step 1: 在改代码前跑全市场回测并保存**

```powershell
cd c:\Users\13127\PycharmProjects\web4_project\web4_board
conda run -n web4_vi python -m backtest --out-dir data/backtest/retire_close_atr_baseline
```

Expected: 写出 `summary.json` / `comparison.xlsx`；`rows` 含 `atr_kind` 为 `close` 与 `tr`。

- [ ] **Step 2: 抽出仅 tr 的对照副本**

```powershell
conda run -n web4_vi python -c "
import json
from pathlib import Path
p = Path('data/backtest/retire_close_atr_baseline/summary.json')
d = json.loads(p.read_text(encoding='utf-8'))
d['rows'] = [r for r in d['rows'] if r.get('atr_kind') == 'tr']
Path('data/backtest/retire_close_atr_baseline/summary_tr_only.json').write_text(
    json.dumps(d, indent=2, ensure_ascii=False) + '\n', encoding='utf-8'
)
print(len(d['rows']))
"
```

Expected: 行数 = 市场数 × 4（short/long/ls/ls_rev_all）。

- [ ] **Step 3: Commit**

若 `data/backtest/` 在 gitignore 下，本 Task 无 commit。记下路径供 Task 6 使用。

---

### Task 1: `compute_strategy1` / sticky 连根拔 close

**Files:**
- Modify: `metrics/strategy1.py`
- Modify: `tests/test_strategy1.py`
- Modify: `config/__init__.py`（仅 `Strategy1Settings` docstring）

**Interfaces:**
- Consumes: 现行 TR 脉冲 / sticky 行为（与 `atr_kind="tr"` 位级一致）
- Produces:
  - `compute_strategy1(bars: pd.DataFrame, settings: Settings) -> dict[str, Any]`（无第三参）
  - `_sticky_states(close, upper, lower, atr, *, high=None, low=None) -> list[str|None]`（无 `atr_kind`；永远用 TR 退出价：up 看 low，down 看 high）
  - 删除：`close_atr`、`_close_pulse_pair`
  - `DAILY_KEYS` / `daily` 去掉 `price_close_atr`、`vol_close_atr`
  - 保留：`true_range`、`true_atr`、`_tr_pulse_pair`、`price_tr`/`price_true_atr`/`vol_tr`/`vol_true_atr`

- [ ] **Step 1: 改/删失败向单测（先改测试，再改实现）**

在 `tests/test_strategy1.py`：

1. 删除依赖 close 账的测试：`test_close_atr_excludes_today`、`test_close_kind_down_pulse_mirror`、`test_close_and_tr_daily_geometry_match`、`test_compute_rejects_bad_atr_kind`、`test_close_and_tr_books_diverge_on_wick`、`test_pulse_tiers_nested_close_book`（或改成只断言 TR 字段）、全部仅测 `atr_kind="close"` sticky 的用例（与 TR sticky 重复则删；保留 TR sticky）。
2. 所有 `compute_strategy1(..., atr_kind=...)` 改为两参调用。
3. `_sticky_states(..., atr_kind=...)` 改为无 `atr_kind`。
4. `EXPECTED_DAILY_KEYS`（或等价列表）去掉 `price_close_atr`、`vol_close_atr`。
5. `test_stop_on_dual_close_atr` 改名为 `test_stop_on_dual_tr_pulse`（逻辑仍为双侧脉冲 stop，构造改为 TR）。
6. 追加：

```python
def test_compute_strategy1_has_no_atr_kind_param():
    import inspect
    sig = inspect.signature(compute_strategy1)
    assert "atr_kind" not in sig.parameters


def test_daily_omits_close_atr_fields():
    full = compute_strategy1(_bars([100.0] * 30, [20.0] * 30), _s())
    daily = full["daily"]
    assert "price_close_atr" not in daily
    assert "vol_close_atr" not in daily
    assert "price_true_atr" in daily
    assert "price_tr" in daily
```

（`_bars` / `_s` 对齐文件内已有 helper 签名。）

- [ ] **Step 2: Run 相关测试确认失败**

Run:

```powershell
conda run -n web4_vi python -m pytest tests/test_strategy1.py::test_compute_strategy1_has_no_atr_kind_param tests/test_strategy1.py::test_daily_omits_close_atr_fields -v
```

Expected: FAIL（签名仍有 `atr_kind` 或 daily 仍含 close 字段）。

- [ ] **Step 3: 实现 `metrics/strategy1.py`**

```python
# 模块 docstring 改为标准 ATR / TR 脉冲，不再提收盘 ATR 账

DAILY_KEYS = (
    # ... 删 "price_close_atr", "vol_close_atr"
)

# 删除 close_atr、_close_pulse_pair

def _sticky_states(
    close: pd.Series,
    upper: pd.Series,
    lower: pd.Series,
    atr: pd.Series,
    *,
    high: pd.Series | None = None,
    low: pd.Series | None = None,
) -> list[str | None]:
    hi = high if high is not None else close
    lo_bar = low if low is not None else close
    # 退出 up：用 low 破 band；退出 down：用 high 破 band（现行 atr_kind=="tr" 分支）
    ...


def compute_strategy1(bars: pd.DataFrame, settings: Settings) -> dict[str, Any]:
    # 只算 p_true_atr / v_true_atr / _tr_pulse_pair
    # sticky 只传 high/low，无 atr_kind
    # daily 不写 price_close_atr / vol_close_atr
    ...
```

`config/__init__.py`：`Strategy1Settings` docstring 改为「Donchian 盒子、标准 ATR、L 分位与热身」。

- [ ] **Step 4: Run strategy1 全文件测试**

```powershell
conda run -n web4_vi python -m pytest tests/test_strategy1.py -v
```

Expected: PASS。

- [ ] **Step 5: Commit**

```bash
git add metrics/strategy1.py tests/test_strategy1.py config/__init__.py
git commit -m "$(cat <<'EOF'
refactor(strategy1): drop close ATR ledger; always use TR

EOF
)"
```

---

### Task 2: Series payload 单 blob

**Files:**
- Modify: `metrics/series.py`
- Modify: `tests/test_series.py`

**Interfaces:**
- Consumes: `compute_strategy1(bars, settings)`（Task 1）
- Produces: range payload 含 `strategy1`（TR）、`atr`（标准 ATR）；**无** `strategy1_tr`、`atr_close`

- [ ] **Step 1: 改失败向测试**

`tests/test_series.py`：

- 删除/改写 `test_payload_has_atr_close_and_strategy1_tr`、`test_atr_differs_from_atr_close_when_wicks_exist` 等。
- 新测（helper 名对齐文件内既有写法）：

```python
def test_payload_strategy1_is_tr_only():
    payload = ...  # build_series_payload(...) 用现有 bars fixture
    assert "strategy1" in payload
    assert "strategy1_tr" not in payload
    assert "atr_close" not in payload
    assert "atr" in payload
    assert set(payload["strategy1"]) >= {"ls", "long", "short", "daily"}
    assert "price_true_atr" in payload["strategy1"]["daily"]
    assert "price_close_atr" not in payload["strategy1"]["daily"]
```

空 payload 分支同样去掉 `atr_close` / `strategy1_tr` 键。

- [ ] **Step 2: Run 确认失败**

```powershell
conda run -n web4_vi python -m pytest tests/test_series.py::test_payload_strategy1_is_tr_only -v
```

Expected: FAIL

- [ ] **Step 3: 改 `metrics/series.py`**

- 去掉对 `close_atr` 的 import/调用；保留 `true_atr`。
- 空返回与正常返回：删 `atr_close`、`strategy1_tr`。
- 正常路径：

```python
atr_list = _tolist(pd.Series(true_atr(u_high, u_low, u_close, atr_n).iloc[-n:]).reset_index(drop=True))
...
"atr": atr_list,
"strategy1": slice_strategy1(compute_strategy1(bars, settings), dates),
```

- [ ] **Step 4: Run series 测试**

```powershell
conda run -n web4_vi python -m pytest tests/test_series.py -v
```

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add metrics/series.py tests/test_series.py
git commit -m "$(cat <<'EOF'
refactor(series): single strategy1 blob; drop atr_close

EOF
)"
```

---

### Task 3: Cache ledger + API 契约

**Files:**
- Modify: `metrics/build_cache.py`
- Modify: `api/routes.py`
- Modify: `api/schemas.py`
- Modify: `tests/test_api_routes.py`

**Interfaces:**
- Consumes: Task 2 payload 形状
- Produces:
  - market cache 根：`strategy1_ledger: "tr"`
  - `GET /api/markets/{id}/series`：缺 ledger 或 ≠ `"tr"` → HTTP 409；`book_map` 仅三正名；响应无 `atr_close`

- [ ] **Step 1: 写/改 API 测试**

替换 `test_series_strategy1_tr_overlay_and_atr_close`：

```python
def test_series_strategy1_canonical_overlay_and_no_atr_close(tmp_path):
    # 同现有 upsert + rebuild 夹具（保留足够 warmup bars）
    ...
    cache = rebuild_market_cache("us_spx_vix", tmp_path)
    assert cache.get("strategy1_ledger") == "tr"
    write_market_cache(tmp_path, cache)
    client = TestClient(create_app(data_dir=tmp_path))
    body = client.get("/api/markets/us_spx_vix/series?range=3M").json()
    assert "atr_close" not in body
    ls = client.get(
        "/api/markets/us_spx_vix/series?range=3M&overlays=strategy1_ls"
    ).json()
    assert ls["strategy1_status"]["overlay"] == "strategy1_ls"
    assert ls["strategy1_status"]["position"] in {"flat", "long", "short"}
    a = client.get(
        "/api/markets/us_spx_vix/series?range=3M&overlays=strategy1_ls_a"
    ).json()
    assert a.get("strategy1_status", {}) == {}
    assert a["strategy1_markers"] == []


def test_series_rejects_cache_without_tr_ledger(tmp_path):
    ...
    cache = rebuild_market_cache("us_spx_vix", tmp_path)
    write_market_cache(tmp_path, cache)
    path = tmp_path / "cache" / "markets" / "us_spx_vix.json"
    import json
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload.pop("strategy1_ledger", None)
    path.write_text(json.dumps(payload), encoding="utf-8")
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.get("/api/markets/us_spx_vix/series?range=3M&overlays=strategy1_ls")
    assert r.status_code == 409
    detail = str(r.json()["detail"]).lower()
    assert "rebuild" in detail or "strategy1_ledger" in detail
```

- [ ] **Step 2: Run 确认失败**

```powershell
conda run -n web4_vi python -m pytest tests/test_api_routes.py::test_series_strategy1_canonical_overlay_and_no_atr_close tests/test_api_routes.py::test_series_rejects_cache_without_tr_ledger -v
```

Expected: FAIL

- [ ] **Step 3: 实现**

`metrics/build_cache.py` — `rebuild_market_cache` 返回 dict（含空 bars 早退）增加：

```python
"strategy1_ledger": "tr",
```

`api/schemas.py`：删除 `SeriesResponse.atr_close`。

`api/routes.py`：

```python
book_map = {
    "strategy1_short": ("strategy1", "short"),
    "strategy1_long": ("strategy1", "long"),
    "strategy1_ls": ("strategy1", "ls"),
}

if payload.get("strategy1_ledger") != "tr":
    raise HTTPException(
        status_code=409,
        detail="market cache missing strategy1_ledger=tr; rebuild market cache",
    )
```

`SeriesResponse(...)` 去掉 `atr_close=...`。

- [ ] **Step 4: Run API 相关测试**

```powershell
conda run -n web4_vi python -m pytest tests/test_api_routes.py -v
```

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add metrics/build_cache.py api/routes.py api/schemas.py tests/test_api_routes.py
git commit -m "$(cat <<'EOF'
feat(api): require strategy1_ledger=tr; drop close overlays

EOF
)"
```

---

### Task 4: 回测矩阵去 atr 维

**Files:**
- Modify: `backtest/config.py`
- Modify: `backtest/runner.py`
- Modify: `backtest/export_excel.py`
- Modify: `backtest/__main__.py`
- Modify: `tests/test_backtest_runner.py`

**Interfaces:**
- Consumes: `compute_strategy1(bars, settings)`（无 atr_kind）
- Produces: 每市场 4 行；row 保留 `"atr_kind": "tr"` 常量；Excel 列名锁定为 `tr|{strategy}`

- [ ] **Step 1: 改测试**

```python
def test_run_market_emits_4_rows():
    rows = run_market(_bars(), market_id="us_spx_vix", settings=_tiny_settings())
    assert len(rows) == 4
    keys = {(r.get("atr_kind"), r["strategy"]) for r in rows}
    assert keys == {("tr", s) for s in STRATEGIES}


def test_ls_rev_all_uses_ls_book():
    row = run_one(
        _bars(),
        market_id="x",
        strategy="ls_rev_all",
        settings=_tiny_settings(),
    )
    assert row["book"] == "ls"
```

Excel 测：断言列名无 `close|`；可含 `tr|ls` 等。

- [ ] **Step 2: Run 确认失败**

```powershell
conda run -n web4_vi python -m pytest tests/test_backtest_runner.py -v
```

Expected: FAIL（仍为 8 行）

- [ ] **Step 3: 实现**

`backtest/config.py`：删除 `ATR_KINDS`。

`backtest/runner.py`：

- `run_one` / `_row_from_full`：去掉入参 `atr_kind`，写出 `"atr_kind": "tr"`。
- `run_market`：只循环 `strategies`；`compute_strategy1(bars, settings)` 各算一次 default / all_on。
- meta：`"atr_kinds": ["tr"]`。

`export_excel.py`：`col_order = [f"tr|{s}" for s in STRATEGIES]`；删除对 `ATR_KINDS` 与「收盘账」文案依赖。

`__main__.py`：description 改为 `short/long/ls/ls_rev_all × markets`。

- [ ] **Step 4: Run backtest 测试**

```powershell
conda run -n web4_vi python -m pytest tests/test_backtest_runner.py -v
```

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backtest/ tests/test_backtest_runner.py
git commit -m "$(cat <<'EOF'
refactor(backtest): drop close ATR dimension

EOF
)"
```

---

### Task 5: 前端 + i18n

**Files:**
- Modify: `web/js/risk.js`
- Modify: `web/js/state.js`
- Modify: `web/i18n/zh-CN.json`、`zh-TW.json`、`en.json`、`ja.json`、`ko.json`
- Modify: `tests/test_i18n.py`

**Interfaces:**
- Consumes: API 三正名、无 `atr_close`
- Produces: 下拉 LS/OL/OS；subplot `atr|rv`；会话 `*_a`→`strategy1_ls`，`atr_close`→`atr`；PCL 只留 TR 尾注

- [ ] **Step 1: 改 i18n 测试**

`tests/test_i18n.py`：

- 删除对 `overlayStrategy1LsA` / `LongA` / `ShortA` / `legendCloseAtr` / `value="strategy1_ls_a"` / `value="atr_close"` 的断言。
- 断言仅含 `strategy1_ls|long|short`，无 `_a` / `atr_close`。
- 基线键：`detail.overlayStrategy1Ls` 仍在；`*A` 不在。

- [ ] **Step 2: Run 确认失败**

```powershell
conda run -n web4_vi python -m pytest tests/test_i18n.py -v
```

Expected: 部分 FAIL

- [ ] **Step 3: 实现前端**

`web/js/state.js`：

```javascript
export const SUBPLOT_IDS = new Set(["atr", "rv"]);
export const STRATEGY1_OVERLAYS = new Set([
  "strategy1_ls",
  "strategy1_long",
  "strategy1_short",
]);
export const RETIRED_STRATEGY1_OVERLAYS = new Set([
  "strategy1_ls_a",
  "strategy1_long_a",
  "strategy1_short_a",
]);

// restoreSessionUi:
if (RETIRED_STRATEGY1_OVERLAYS.has(saved.overlay)) {
  appState.overlay = "strategy1_ls";
} else if (typeof saved.overlay === "string") {
  appState.overlay = saved.overlay;
}
if (saved.selectedSubplot === "atr_close") {
  appState.selectedSubplot = "atr";
} else if (SUBPLOT_IDS.has(saved.selectedSubplot)) {
  appState.selectedSubplot = saved.selectedSubplot;
}
```

`web/js/risk.js`：

- Overlay：删全部 `*_a` option。
- Subplot：删 `atr_close`；`allowed = new Set(["atr", "rv"])`。
- `isStrategyOverlay` / `overlayDisplayName`：只认三正名。
- `strategyPclHtml`：删 close 尾注（`formatClosePulseLine` / `pulseClose*`）；只留 TR。无引用则删 `formatClosePulseLine`。
- 副图渲染：删 `atr_close` 分支。

i18n 五包：删除 `overlayStrategy1LsA|LongA|ShortA`、`legendCloseAtr`、`strategy1.pcl.pulseClose`、`pulseCloseVol`。保留 `pulseTr*` / `legendRv`。

- [ ] **Step 4: Run i18n 测试**

```powershell
conda run -n web4_vi python -m pytest tests/test_i18n.py -v
```

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add web/js/risk.js web/js/state.js web/i18n/*.json tests/test_i18n.py
git commit -m "$(cat <<'EOF'
refactor(web): drop close ATR overlays and subplot

EOF
)"
```

---

### Task 6: 文档 + rebuild 说明 + 回测烟测

**Files:**
- Modify: `docs/strategy_change_log/CURRENT.md`
- Modify: `docs/strategy_change_log/CHANGELOG.md`
- Modify: `README.md`
- Modify: `docs/superpowers/specs/2026-09-18-web4-board-retire-close-atr-design.md`（状态 → 已落地）
- Local: `data/backtest/retire_close_atr_candidate/`（gitignore）

**Interfaces:**
- Consumes: Task 0 `summary_tr_only.json`；新回测输出
- Produces: 文档与对齐证明

- [ ] **Step 1: 刷新 CURRENT + CHANGELOG + README**

`CURRENT.md`：去掉「close/tr 两套账」；§1.3 只留标准账；sticky/破沿「双账」改为单账；overlay 正名三本。

`CHANGELOG.md` 文末追加：

```markdown
## 2026-09-18（收盘账退役）

- 收盘 ATR 账退役、正名归并：`strategy1_ls|long|short` = 原标准账；删除 `*_a` 与 `atr_close`。
- `compute_strategy1` 无 `atr_kind`；cache 要求 `strategy1_ledger: "tr"`（否则 series 409）。
- 真源：`docs/superpowers/specs/2026-09-18-web4-board-retire-close-atr-design.md`
```

`README.md`：搜改 `收盘`、`-A`、`atr_close`、`atr_kind`、`close/tr`；写明 **须 rebuild market cache**。

- [ ] **Step 2: 全量相关单测**

```powershell
conda run -n web4_vi python -m pytest tests/test_strategy1.py tests/test_series.py tests/test_api_routes.py tests/test_backtest_runner.py tests/test_i18n.py -v
```

Expected: PASS

- [ ] **Step 3: 候选回测并与基线对齐**

```powershell
conda run -n web4_vi python -m backtest --out-dir data/backtest/retire_close_atr_candidate
```

```powershell
conda run -n web4_vi python -c "
import json
from pathlib import Path

def key(r):
    return (r['market_id'], r['strategy'])

base = {key(r): r for r in json.loads(Path('data/backtest/retire_close_atr_baseline/summary_tr_only.json').read_text(encoding='utf-8'))['rows']}
cand_rows = json.loads(Path('data/backtest/retire_close_atr_candidate/summary.json').read_text(encoding='utf-8'))['rows']
cand = {key(r): r for r in cand_rows}
assert set(base) == set(cand), (set(base) ^ set(cand))
metrics = ['total_return', 'annualized_return', 'sharpe', 'max_drawdown']
bad = []
for k, br in base.items():
    cr = cand[k]
    for m in metrics:
        if m not in br or m not in cr:
            continue
        if abs(float(br[m]) - float(cr[m])) > 1e-12:
            bad.append((k, m, br[m], cr[m]))
print('mismatches', len(bad))
for row in bad[:20]:
    print(row)
assert not bad
"
```

Expected: `mismatches 0`。若 summary 键名不同，打开 JSON 调整 `metrics`。

- [ ] **Step 4: 更新 spec 状态行**

`2026-09-18-web4-board-retire-close-atr-design.md` 状态改为：`已落地（须 rebuild market cache；烟测见 data/backtest/retire_close_atr_*）`。

- [ ] **Step 5: Commit**

```bash
git add docs/strategy_change_log/CURRENT.md docs/strategy_change_log/CHANGELOG.md README.md docs/superpowers/specs/2026-09-18-web4-board-retire-close-atr-design.md
git commit -m "$(cat <<'EOF'
docs: note close ATR retirement and canonical overlays

EOF
)"
```

---

## Spec coverage（自检）

| Spec 要求 | Task |
|-----------|------|
| 删 close 计算 / `atr_kind` / `close_atr` | 1 |
| daily 无 close ATR 字段 | 1–2 |
| 单 `strategy1` blob；删 `strategy1_tr` / `atr_close` | 2 |
| `strategy1_ledger: "tr"` + 409 | 3 |
| 正名三 token；`*_a` 无效 | 3、5 |
| 回测无 close 维 | 4 |
| 前端下拉 / 副图 / 会话回落 / PCL | 5 |
| CURRENT + CHANGELOG + README | 6 |
| 回测烟测对齐旧 tr | 0 + 6 |
| 叙事等不改 | 全局约束 |
| 历史 spec 不改写 | 全局约束 |

## 执行交接

Plan complete and saved to `docs/superpowers/plans/2026-09-18-web4-board-retire-close-atr.md`.

**两种执行方式：**

1. **Subagent-Driven（推荐）** — 每任务新开子代理，任务间复审  
2. **Inline Execution** — 本会话按 executing-plans 批量推进并设检查点  

选哪一种？
