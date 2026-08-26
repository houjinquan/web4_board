# Web4 Board Rates Summary / Typography / YoY Labels / Overlay Align Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 按 `2026-08-25-web4-board-rates-summary-typography-design.md` 把利率摘要改成固定 7 行短标签、压表体/chip 字号、通胀页专用「（同比）」文案、情绪图 overlay 下拉右对齐。

**Architecture:** 在 `macro.json` 增加有序 `rates_summary`（series_id + family_id）；`build_macro_cache._rates_summary_rows` 按该列表用 `rebuild_macro_indicator` 填值，不再靠 `summary_as_charts` 展开。前端利率 `summaryRowLabel` 读 `macro.summaryShort.*`；通胀 tab 改用 `chartLatestYoy` / `colLatestYoy` / `colPreviousYoy`；CSS 调 `.stats td`、`.summary-chip-val`、toolbar overlay `margin-left: auto`。

**Tech Stack:** Python 3.11 (`conda web4_vi`), pytest, FastAPI；前端 vanilla JS + ECharts；五语 i18n JSON

## Global Constraints

- 规格真源：`docs/superpowers/specs/2026-08-25-web4-board-rates-summary-typography-design.md`
- **仅**使用 conda 环境 `web4_vi`：`conda run -n web4_vi …`
- **不**新建通胀 family / CPIAUCSL 子 tab
- **不**改利率下方 3 个 family chips（`us_yields` / `us_10y3m` / `us_10y2y`）
- `us_yields.summary_as_charts` 可保留字段，但**不得**再驱动 `summary_rows` 顺序或集合
- 利差短标签用 Unicode 减号 `−`（U+2212）
- 测试默认不访问外网；用户未要求时可暂缓 commit，但步骤仍写出

---

## File Structure

```text
config/
  macro.json                 # + rates_summary: [{series_id, family_id}, ...]
  __init__.py                # + RatesSummarySpec / MacroConfig.rates_summary
metrics/
  build_macro_cache.py       # _rates_summary_rows 按 rates_summary + indicator 重建
web/
  app.js                     # summaryRowLabel 短标签；通胀专用表头/图题键
  styles.css                 # td 0.74rem；chip-val 0.84rem；overlay margin-left:auto
  i18n/{zh-CN,zh-TW,en,ja,ko}.json
tests/
  test_macro_config.py       # rates_summary 顺序与 family 映射
  test_build_macro_cache.py  # summary_rows 长度 7 + 顺序
  test_macro_api.py          # 首行 us_3m
docs/superpowers/specs/
  2026-08-25-...-design.md   # 已存在，本计划不改
```

**约定：**

- `rates_summary` 顺序即 UI 顺序，真源在 config。
- 每行 `id` == `series_id`（与现有 summary_as_charts 展开行一致）。
- `family_id` 显式写出，**不**对 `us_10y` 依赖 `resolve_macro_family_id` 的「第一匹配」（虽碰巧也是 `us_yields`）。

---

### Task 1: `rates_summary` config + loader

**Files:**
- Modify: `config/macro.json`
- Modify: `config/__init__.py`
- Modify: `tests/test_macro_config.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class RatesSummarySpec: series_id: str; family_id: str`
  - `MacroConfig.rates_summary: tuple[RatesSummarySpec, ...]`
  - `load_macro()` 解析根级 `"rates_summary"`（缺省 `()`）

- [ ] **Step 1: Write failing test**

在 `tests/test_macro_config.py` 追加：

```python
def test_rates_summary_order_and_family_map():
    cfg = load_macro()
    assert [(r.series_id, r.family_id) for r in cfg.rates_summary] == [
        ("us_3m", "us_10y3m"),
        ("us_2y", "us_10y2y"),
        ("us_10y", "us_yields"),
        ("us_10y3m", "us_10y3m"),
        ("us_10y2y", "us_10y2y"),
        ("us_tips_10y", "us_yields"),
        ("us_breakeven_10y", "us_yields"),
    ]
    for spec in cfg.rates_summary:
        fam = get_macro_family(spec.family_id)
        assert fam.tab == "rates"
        assert any(c.series_id == spec.series_id for c in fam.charts) or fam.primary == spec.series_id
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_macro_config.py::test_rates_summary_order_and_family_map -v`

Expected: FAIL（`rates_summary` 缺失或空）

- [ ] **Step 3: Add dataclass + parse**

在 `config/__init__.py`：

```python
@dataclass(frozen=True)
class RatesSummarySpec:
    series_id: str
    family_id: str
```

`MacroConfig` 增加字段 `rates_summary: tuple[RatesSummarySpec, ...]`。

在 `load_macro` 末尾、`return MacroConfig(...)` 前：

```python
rates_summary = tuple(
    RatesSummarySpec(series_id=item["series_id"], family_id=item["family_id"])
    for item in raw.get("rates_summary", [])
)
```

并传入 `MacroConfig(..., rates_summary=rates_summary)`。

- [ ] **Step 4: Add JSON list**

在 `config/macro.json` 根级（与 `families` 同级）加入：

```json
"rates_summary": [
  {"series_id": "us_3m", "family_id": "us_10y3m"},
  {"series_id": "us_2y", "family_id": "us_10y2y"},
  {"series_id": "us_10y", "family_id": "us_yields"},
  {"series_id": "us_10y3m", "family_id": "us_10y3m"},
  {"series_id": "us_10y2y", "family_id": "us_10y2y"},
  {"series_id": "us_tips_10y", "family_id": "us_yields"},
  {"series_id": "us_breakeven_10y", "family_id": "us_yields"}
]
```

- [ ] **Step 5: Run test to verify it passes**

Run: `conda run -n web4_vi pytest tests/test_macro_config.py::test_rates_summary_order_and_family_map -v`

Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add config/macro.json config/__init__.py tests/test_macro_config.py
git commit -m "$(cat <<'EOF'
feat(macro): add explicit rates_summary config order

EOF
)"
```

---

### Task 2: Build `summary_rows` from `rates_summary`

**Files:**
- Modify: `metrics/build_macro_cache.py`
- Modify: `tests/test_build_macro_cache.py`
- Modify: `tests/test_macro_api.py`

**Interfaces:**
- Consumes: `load_macro().rates_summary`, `rebuild_macro_indicator(series_id, data_dir)`, `_summary_metric_row`
- Produces: `rates` group `summary_rows` 长度 7，顺序同 config；每行含 `family_id`

- [ ] **Step 1: Update failing cache tests**

替换 / 收紧 `tests/test_build_macro_cache.py` 中与 `summary_rows` 相关的断言。

1) `test_summary_hides_empty_ism_and_shows_missing_other` 内：

```python
rows = by_tab["rates"]["summary_rows"]
assert [r["series_id"] for r in rows] == [
    "us_3m",
    "us_2y",
    "us_10y",
    "us_10y3m",
    "us_10y2y",
    "us_tips_10y",
    "us_breakeven_10y",
]
# 仅 dgs10+dfii10 时：10Y / TIPS / breakeven 有值；短端/利差 missing
by_sid = {r["series_id"]: r for r in rows}
assert by_sid["us_10y"]["missing"] is False
assert abs(by_sid["us_10y"]["latest"] - 4.19) < 1e-9
assert by_sid["us_tips_10y"]["missing"] is False
assert abs(by_sid["us_tips_10y"]["latest"] - 1.5) < 1e-9
assert by_sid["us_breakeven_10y"]["missing"] is False
assert abs(by_sid["us_breakeven_10y"]["latest"] - (4.19 - 1.5)) < 1e-9
assert by_sid["us_3m"]["family_id"] == "us_10y3m"
assert by_sid["us_10y"]["family_id"] == "us_yields"
```

2) `test_summary_uses_families` 内：

```python
assert len(rates["summary_rows"]) == 7
assert [r["series_id"] for r in rates["summary_rows"]] == [
    "us_3m",
    "us_2y",
    "us_10y",
    "us_10y3m",
    "us_10y2y",
    "us_tips_10y",
    "us_breakeven_10y",
]
```

可选：在 `_seed_rates` 增补 `dgs2` / `dgs3mo`，使短端与利差非 missing（`compute_fallback` 可算出 10Y−2Y / 10Y−3M）。若增补，另加断言 `us_3m` / `us_2y` / spreads `missing is False`。

3) `tests/test_macro_api.py` 中 `test_macro_family_endpoint`：

```python
assert len(rates["summary_rows"]) == 7
assert rates["summary_rows"][0]["series_id"] == "us_3m"
assert rates["summary_rows"][0]["family_id"] == "us_10y3m"
assert rates["summary_rows"][-1]["series_id"] == "us_breakeven_10y"
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
conda run -n web4_vi pytest tests/test_build_macro_cache.py::test_summary_uses_families tests/test_build_macro_cache.py::test_summary_hides_empty_ism_and_shows_missing_other tests/test_macro_api.py::test_macro_family_endpoint -v
```

Expected: FAIL（仍为旧 5 行 / 首行 breakeven）

- [ ] **Step 3: Rewrite `_rates_summary_rows`**

在 `metrics/build_macro_cache.py`：

```python
def _rates_summary_rows(data_dir: Path) -> list[dict]:
    """利率摘要：严格按 config.rates_summary 顺序，值来自 indicator cache。"""
    from config import get_macro_indicator, load_macro

    cfg = load_macro()
    rows: list[dict] = []
    for spec in cfg.rates_summary:
        detail = rebuild_macro_indicator(spec.series_id, data_dir)
        if detail is None:
            ind = get_macro_indicator(spec.series_id)
            rows.append(
                _summary_metric_row(
                    row_id=spec.series_id,
                    family_id=spec.family_id,
                    series_id=spec.series_id,
                    unit=ind.unit,
                    latest=None,
                    previous=None,
                    as_of=None,
                    source=None,
                    missing=True,
                )
            )
            continue
        rows.append(
            _summary_metric_row(
                row_id=spec.series_id,
                family_id=spec.family_id,
                series_id=spec.series_id,
                unit=detail["unit"],
                latest=detail.get("latest"),
                previous=detail.get("previous"),
                as_of=detail.get("as_of"),
                source=detail.get("source"),
                missing=bool(detail.get("missing")),
            )
        )
    return rows
```

在 `rebuild_macro_summary` 中改为：

```python
if tab == "rates":
    group["summary_rows"] = _rates_summary_rows(data_dir)
```

删除对 `family_rows` / `summary_as_charts` 展开的旧实现（函数签名不再接收 `family_rows`）。

- [ ] **Step 4: Run tests to verify they pass**

Run:

```bash
conda run -n web4_vi pytest tests/test_build_macro_cache.py tests/test_macro_api.py tests/test_macro_config.py -v
```

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add metrics/build_macro_cache.py tests/test_build_macro_cache.py tests/test_macro_api.py
git commit -m "$(cat <<'EOF'
feat(macro): build rates summary_rows from rates_summary

EOF
)"
```

---

### Task 3: i18n — summaryShort + inflation YoY keys

**Files:**
- Modify: `web/i18n/zh-CN.json`
- Modify: `web/i18n/zh-TW.json`
- Modify: `web/i18n/en.json`
- Modify: `web/i18n/ja.json`
- Modify: `web/i18n/ko.json`

**Interfaces:**
- Produces keys（五语齐全，供 `test_i18n_files_share_keys`）:
  - `macro.summaryShort.us_3m` … `us_breakeven_10y`（7 个）
  - `macro.chartLatestYoy` / `macro.colLatestYoy` / `macro.colPreviousYoy`
- **不**修改既有 `macro.chartLatest` / `colLatest` / `colPrevious`

- [ ] **Step 1: Add keys to all five locale files**

在每个文件的 `"macro"` 对象内、与 `chartLatest` 同级加入 YoY 键；并加入 `summaryShort` 对象。

**zh-CN:**

```json
"chartLatestYoy": "最新值对比（同比）",
"colLatestYoy": "最新值（同比）",
"colPreviousYoy": "前值（同比）",
"summaryShort": {
  "us_3m": "3M",
  "us_2y": "2Y",
  "us_10y": "10Y",
  "us_10y3m": "10Y−3M",
  "us_10y2y": "10Y−2Y",
  "us_tips_10y": "10Y TIPS",
  "us_breakeven_10y": "盈亏平衡通胀"
}
```

**zh-TW:**

```json
"chartLatestYoy": "最新值對比（同比）",
"colLatestYoy": "最新值（同比）",
"colPreviousYoy": "前值（同比）",
"summaryShort": {
  "us_3m": "3M",
  "us_2y": "2Y",
  "us_10y": "10Y",
  "us_10y3m": "10Y−3M",
  "us_10y2y": "10Y−2Y",
  "us_tips_10y": "10Y TIPS",
  "us_breakeven_10y": "盈虧平衡通脹"
}
```

**en:**

```json
"chartLatestYoy": "Latest values (YoY)",
"colLatestYoy": "Latest (YoY)",
"colPreviousYoy": "Previous (YoY)",
"summaryShort": {
  "us_3m": "3M",
  "us_2y": "2Y",
  "us_10y": "10Y",
  "us_10y3m": "10Y−3M",
  "us_10y2y": "10Y−2Y",
  "us_tips_10y": "10Y TIPS",
  "us_breakeven_10y": "Breakeven infl."
}
```

**ja:**

```json
"chartLatestYoy": "最新値比較（前年比）",
"colLatestYoy": "最新値（前年比）",
"colPreviousYoy": "前回値（前年比）",
"summaryShort": {
  "us_3m": "3M",
  "us_2y": "2Y",
  "us_10y": "10Y",
  "us_10y3m": "10Y−3M",
  "us_10y2y": "10Y−2Y",
  "us_tips_10y": "10Y TIPS",
  "us_breakeven_10y": "BEI"
}
```

**ko:**

```json
"chartLatestYoy": "최신값 비교（전년비）",
"colLatestYoy": "최신값（전년비）",
"colPreviousYoy": "이전값（전년비）",
"summaryShort": {
  "us_3m": "3M",
  "us_2y": "2Y",
  "us_10y": "10Y",
  "us_10y3m": "10Y−3M",
  "us_10y2y": "10Y−2Y",
  "us_tips_10y": "10Y TIPS",
  "us_breakeven_10y": "손익분기 인플"
}
```

- [ ] **Step 2: Run i18n key parity test**

Run: `conda run -n web4_vi pytest tests/test_i18n.py::test_i18n_files_share_keys -v`

Expected: PASS

- [ ] **Step 3: Commit**

```bash
git add web/i18n/*.json
git commit -m "$(cat <<'EOF'
feat(i18n): rates summaryShort and inflation YoY labels

EOF
)"
```

---

### Task 4: Frontend — short labels + inflation-only YoY headers

**Files:**
- Modify: `web/app.js`

**Interfaces:**
- Consumes: `macro.summaryShort.*`；`macro.chartLatestYoy` / `colLatestYoy` / `colPreviousYoy`
- Produces: 利率表/柱图短标签；仅 `tab === "inflation"` 使用 YoY 文案键

- [ ] **Step 1: Update `summaryRowLabel`**

```javascript
function summaryRowLabel(row) {
  const sid = row.series_id || row.id;
  if (sid) {
    const shortKey = `macro.summaryShort.${sid}`;
    const short = t(shortKey);
    if (short !== shortKey) return short;
    return indicatorLabel(sid);
  }
  return familyLabel(row.id);
}
```

- [ ] **Step 2: Inflation-only header/title keys in `renderMacroTable`**

在 `renderMacroTable` 构建 `overviewBlock` 处（约 2095–2110 行），按 tab 选键：

```javascript
  const latestTitle = tab === "inflation" ? t("macro.chartLatestYoy") : t("macro.chartLatest");
  const colLatest = tab === "inflation" ? t("macro.colLatestYoy") : t("macro.colLatest");
  const colPrevious = tab === "inflation" ? t("macro.colPreviousYoy") : t("macro.colPrevious");
```

模板中：

```html
<h3 class="split-title">${latestTitle}</h3>
...
<th>${t("macro.colName")}</th>
<th>${colLatest}</th>
<th>${colPrevious}</th>
```

**不要**改 `renderMacroStackTab`（就业/增长）里的 `chartLatest` / `colLatest` / `colPrevious`。

确认 chips 仍：

```javascript
const chips = families.map((row) => { ... familyLabel(row.id) ...});
```

不改为 `summary_rows`。

- [ ] **Step 3: Manual smoke（实现者本地）**

1. 重建宏观 cache（有 parquet 即可，无需新拉 FRED）：

```bash
conda run -n web4_vi python -c "from pathlib import Path; from metrics.build_macro_cache import rebuild_all_macro_cache; rebuild_all_macro_cache(Path('data'))"
```

2. 打开 `#/macro/rates`：柱图+表 7 行短标签；下方仍 3 chip；点「3M」行应切到 `us_10y3m` 并高亮 3M 图。
3. 打开 `#/macro/inflation`：图题/最新值/前值带「（同比）」；`#/macro/rates` 表头无「同比」。

- [ ] **Step 4: Commit**

```bash
git add web/app.js
git commit -m "$(cat <<'EOF'
feat(web): rates short summary labels and inflation YoY headers

EOF
)"
```

---

### Task 5: CSS — typography + overlay right-align

**Files:**
- Modify: `web/styles.css`

**Interfaces:**
- Produces: `.stats td` → `0.74rem`；`.summary-chip-val` → `0.84rem`；`.chart-toolbar .toolbar-overlay`（及内嵌 select 所在 label）`margin-left: auto`

- [ ] **Step 1: Typography**

将：

```css
.stats th, .stats td {
  ...
  font-size: 0.88rem;
```

改为表体单独更小（th 保持 0.75rem 规则不变）。推荐拆成：

```css
.stats th, .stats td {
  border-bottom: 1px solid var(--border);
  padding: 0.5rem 0.45rem;
  text-align: right;
  font-variant-numeric: tabular-nums;
  font-family: "IBM Plex Mono", ui-monospace, monospace;
}
.stats td {
  font-size: 0.74rem;
}
.stats th {
  color: var(--muted);
  font-weight: 500;
  font-size: 0.75rem;
}
```

（若原文件已有单独 `.stats th { ... font-size: 0.75rem }`，删除重复的 `font-size: 0.88rem` 于 `th, td` 合并规则，避免覆盖冲突。）

将：

```css
.summary-chip-val {
  ...
  font-size: 0.92rem;
```

改为 `font-size: 0.84rem;`。

- [ ] **Step 2: Overlay align**

在 `.chart-toolbar` 规则附近增加：

```css
.chart-toolbar .toolbar-overlay {
  margin-left: auto;
}
```

若 `.toolbar-overlay` 已有与 `select` 共享的规则块，把 `margin-left: auto` 只加在 `.toolbar-overlay`（label）上，避免打乱 range pills 布局。主图结构为 `[pills][overlay][refresh]` 时：pills 仍靠左（已有 `.range-pills { margin-right: auto }` 可保留或与 overlay 的 margin-left 二选一验证）；K 线仅 overlay 时应贴右。

验收时打开 `#/m/us_spx_vix`，第二/三图「指标」下拉应与主图下拉同侧（右）。

- [ ] **Step 3: Commit**

```bash
git add web/styles.css
git commit -m "$(cat <<'EOF'
style: tighten stats typography and right-align chart overlay

EOF
)"
```

---

### Task 6: Full regression + README one-liner（可选）

**Files:**
- Modify (optional): `README.md` — 宏观利率摘要一句：固定 7 行短标签，见 spec
- Test: 全量相关 pytest

- [ ] **Step 1: Run full related suite**

```bash
conda run -n web4_vi pytest tests/test_macro_config.py tests/test_build_macro_cache.py tests/test_macro_api.py tests/test_i18n.py -v
```

Expected: PASS

- [ ] **Step 2: Spec 验收清单人工勾选**

对照 `docs/superpowers/specs/2026-08-25-web4-board-rates-summary-typography-design.md` §8：

- 利率 7 行短标签 + 跳转
- 3 family chips 不变
- 表体 ≤ chip 名
- 通胀同比文案隔离
- overlay 右对齐
- 无 CPIAUCSL 新子 tab

- [ ] **Step 3: Commit README if touched**

```bash
git add README.md
git commit -m "$(cat <<'EOF'
docs: note rates summary seven-row layout

EOF
)"
```

---

## Spec coverage (self-review)

| Spec § | Task |
|---|---|
| §3 利率 7 行顺序/family | Task 1–2 |
| §3.3 短标签 | Task 3–4 |
| §4 字体 | Task 5 |
| §5 通胀同比文案 | Task 3–4 |
| §6 overlay 右对齐 | Task 5 |
| §2 / §8 非目标 CPIAUCSL、3 chips | Task 4 明确不改 chips；无通胀 family 任务 |
| §7 测试与 cache 重建 | Task 2、4 Step 3、6 |

无 TBD/占位符；`rates_summary` / `summaryShort` / YoY 键名前后任务一致。
