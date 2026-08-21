# Web4 Board UI Polish Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 按 `2026-08-21-web4-board-ui-polish-design.md` 压缩五 tab 摘要区、单行 chip、整块折叠摘要、修复 5Y/10Y、隐藏 10Y−1Y、就业双柱+初请千人、增长置顶 GDP 同比，并做轻量抛光。

**Architecture:** 数据层扩展 `apply_transform`（季频 `yoy` lag=4、`level_thousands`）；`macro.json` 增加 `gdpc1`/`gdp_yoy`、`claims` 改 transform、`us_10y1y.ui_hidden`；summary 透出 `ui_hidden`；前端改折叠整块 `.split-panel`、chip 单行、就业并排双 overview 图、路由换板重置折叠。

**Tech Stack:** Python 3.11 (`conda web4_vi`), pandas, FastAPI, pytest；前端 vanilla JS + ECharts + CSS

## Global Constraints

- 规格真源：`docs/superpowers/specs/2026-08-21-web4-board-ui-polish-design.md`（与 `ui-optimize` 冲突以 polish 为准）
- **仅**使用 conda 环境 `web4_vi`：`conda run -n web4_vi …`
- 不删 `us_10y1y` 配置与 compute；只用 `ui_hidden`
- GDP 只要 YoY，不要 QoQ SAAR；季频 `yoy` 必须 `lag=4`
- 初请在 cache 内 ÷1000，不兼容旧「人数」展示口径
- 不动全局字体/色板；不写折叠 localStorage
- 测试默认不访问外网；提交信息英文短句；**用户未明确要求前不要 `git commit`**（步骤仍写出，执行时跳过或请示）

---

## File Structure

```text
config/
  macro.json                 # gdpc1, gdp_yoy, claims→level_thousands, us_10y1y.ui_hidden, growth 顺序
  __init__.py                # MacroFamily.ui_hidden
metrics/
  macro_transform.py         # frequency→yoy lag；level_thousands
  build_macro_cache.py       # apply_transform(..., frequency=)；summary 带 ui_hidden
api/
  schemas.py                 # MacroFamilyRow.ui_hidden
web/
  app.js                     # chip/折叠/双图/分位修复/过滤 ui_hidden/换板重置
  styles.css                 # overview 60–70%、单行 chip、双图、抛光
  i18n/{zh-CN,zh-TW,en,ja,ko}.json
tests/
  test_macro_transform.py
  test_macro_config.py
  test_build_macro_cache.py
  test_i18n.py               # 键对齐自动覆盖新键
docs/superpowers/specs/
  2026-08-21-web4-board-ui-polish-design.md  # 状态改为有计划
```

**锁定实现选择（spec §7.2 / §8）：**

- 初请：`transform: "level_thousands"`（`value / 1000`），不用单独 `scale` 字段。
- GDP：`apply_transform(..., frequency="quarterly")` 时 `yoy` 用 `lag=4`；月频及其他保持 `lag=12`。

---

### Task 1: Transform — `level_thousands` + 季频 `yoy`

**Files:**
- Modify: `metrics/macro_transform.py`
- Modify: `metrics/build_macro_cache.py`（仅 `_display_frame` 传 `frequency`）
- Modify: `tests/test_macro_transform.py`

**Interfaces:**
- Consumes: `pd.DataFrame` with `date`/`value`/[`source`]
- Produces:
  - `apply_transform(df: pd.DataFrame, transform: str, frequency: str = "monthly") -> pd.DataFrame`
  - `yoy` + `frequency=="quarterly"` → `lag=4`；否则 `lag=12`
  - `level_thousands` → level 后 `value / 1000.0`

- [ ] **Step 1: Write failing tests**

在 `tests/test_macro_transform.py` 追加：

```python
def test_yoy_quarterly_lag_4():
    df = pd.DataFrame({
        "date": pd.date_range("2020-01-01", periods=6, freq="QS"),
        "value": [100.0, 102.0, 104.0, 106.0, 110.0, 112.0],
        "source": ["fred"] * 6,
    })
    out = apply_transform(df, "yoy", frequency="quarterly")
    assert len(out) == 2
    # 110/100-1 = 10%, 112/102-1 ≈ 9.8039%
    assert abs(float(out.iloc[0]["value"]) - 10.0) < 1e-9
    assert abs(float(out.iloc[1]["value"]) - (112.0 / 102.0 - 1.0) * 100.0) < 1e-9


def test_yoy_monthly_still_lag_12():
    df = _idx(14)
    yoy = apply_transform(df, "yoy", frequency="monthly")
    assert len(yoy) == 2
    assert abs(float(yoy.iloc[0]["value"]) - 12.0) < 1e-9


def test_level_thousands():
    df = pd.DataFrame({
        "date": pd.to_datetime(["2026-01-01", "2026-01-08"]),
        "value": [209000.0, 210000.0],
        "source": ["fred", "fred"],
    })
    out = apply_transform(df, "level_thousands")
    assert list(out["value"]) == [209.0, 210.0]
```

- [ ] **Step 2: Run — expect FAIL**

Run: `conda run -n web4_vi pytest tests/test_macro_transform.py::test_yoy_quarterly_lag_4 tests/test_macro_transform.py::test_level_thousands -v`  
Expected: FAIL（签名/未知 transform / lag 错误）

- [ ] **Step 3: Implement `apply_transform`**

替换 `metrics/macro_transform.py` 中函数签名与 `yoy` / 新增分支（保留 `mom`/`diff`/`level`/`spread_series` 行为）：

```python
def apply_transform(
    df: pd.DataFrame,
    transform: str,
    frequency: str = "monthly",
) -> pd.DataFrame:
    """对含 date/value 的序列施加展示变换；返回有效点（含可选 source）。"""
    if df is None or df.empty:
        return pd.DataFrame(columns=["date", "value"])
    out = df.copy()
    out["date"] = pd.to_datetime(out["date"]).dt.normalize()
    out["value"] = pd.to_numeric(out["value"], errors="coerce")
    out = out.dropna(subset=["value"]).sort_values("date").reset_index(drop=True)
    if out.empty:
        return pd.DataFrame(columns=["date", "value"])

    if transform == "level_thousands":
        cols = ["date", "value"] + (["source"] if "source" in out.columns else [])
        result = out[cols].copy()
        result["value"] = result["value"] / 1000.0
        return result.reset_index(drop=True)

    if transform == "level":
        cols = ["date", "value"] + (["source"] if "source" in out.columns else [])
        return out[cols].reset_index(drop=True)

    if transform == "yoy":
        lag = 4 if frequency == "quarterly" else 12
        if len(out) <= lag:
            return pd.DataFrame(columns=["date", "value"])
        prev = out["value"].shift(lag)
        vals = (out["value"] / prev - 1.0) * 100.0
        result = out.loc[vals.notna(), ["date"]].copy()
        result["value"] = vals[vals.notna()].to_numpy()
        if "source" in out.columns:
            result["source"] = out.loc[vals.notna(), "source"].to_numpy()
        return result.reset_index(drop=True)

    # ... existing mom / diff unchanged ...
```

更新 `metrics/build_macro_cache.py` `_display_frame`：

```python
transformed = apply_transform(raw, indicator.transform, frequency=indicator.frequency)
```

更新既有 `test_yoy_and_mom_and_diff`：仍调用 `apply_transform(df, "yoy")`（默认 monthly）应继续通过。

- [ ] **Step 4: Run — expect PASS**

Run: `conda run -n web4_vi pytest tests/test_macro_transform.py -v`  
Expected: PASS

- [ ] **Step 5: Commit**（若用户允许）

```bash
git add metrics/macro_transform.py metrics/build_macro_cache.py tests/test_macro_transform.py
git commit -m "feat: support quarterly yoy lag and level_thousands transform"
```

---

### Task 2: Config — claims、GDP、`ui_hidden`

**Files:**
- Modify: `config/macro.json`
- Modify: `config/__init__.py`
- Modify: `tests/test_macro_config.py`

**Interfaces:**
- Produces:
  - `MacroFamily.ui_hidden: bool = False`
  - raw `gdpc1`（quarterly, FRED `GDPC1`）
  - indicator `gdp_yoy`（`transform: yoy`, `frequency: quarterly`, `raw: gdpc1`）
  - `claims.transform == "level_thousands"`
  - family `us_10y1y.ui_hidden is True`
  - growth charts 顺序：`gdp_yoy`, `retail_mom`, `ism_mfg`, `ism_services`；`primary: gdp_yoy`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_macro_config.py 追加
from config import load_macro, get_macro_family, get_macro_indicator

def test_polish_claims_gdp_ui_hidden():
    cfg = load_macro()
    assert get_macro_indicator("claims").transform == "level_thousands"
    gdp = get_macro_indicator("gdp_yoy")
    assert gdp.raw == "gdpc1"
    assert gdp.frequency == "quarterly"
    assert gdp.transform == "yoy"
    assert gdp.tab == "growth"
    raw_ids = {r.id for r in cfg.raw_series}
    assert "gdpc1" in raw_ids
    gdpc1 = next(r for r in cfg.raw_series if r.id == "gdpc1")
    assert gdpc1.frequency == "quarterly"
    assert gdpc1.fallbacks[0].symbol == "GDPC1"
    growth = get_macro_family("growth")
    assert growth.primary == "gdp_yoy"
    assert [c.series_id for c in growth.charts] == [
        "gdp_yoy", "retail_mom", "ism_mfg", "ism_services",
    ]
    hidden = get_macro_family("us_10y1y")
    assert hidden.ui_hidden is True
    assert get_macro_family("us_yields").ui_hidden is False
```

- [ ] **Step 2: Run — expect FAIL**

Run: `conda run -n web4_vi pytest tests/test_macro_config.py::test_polish_claims_gdp_ui_hidden -v`  
Expected: FAIL

- [ ] **Step 3: Update `MacroFamily` + loader**

```python
@dataclass(frozen=True)
class MacroFamily:
    id: str
    tab: str
    primary: str
    show_subtabs: bool
    charts: tuple[MacroChartSpec, ...]
    ui_hidden: bool = False
```

在 `load_macro` 的 family 构造中：

```python
ui_hidden=bool(item.get("ui_hidden", False)),
```

- [ ] **Step 4: Edit `config/macro.json`**

1. `raw_series` 增加：

```json
{
  "id": "gdpc1",
  "frequency": "quarterly",
  "fallbacks": [{"provider": "fred", "symbol": "GDPC1"}]
}
```

2. `indicators`：将 `claims` 的 `"transform": "level"` 改为 `"level_thousands"`；新增：

```json
{
  "id": "gdp_yoy",
  "tab": "growth",
  "unit": "percent",
  "frequency": "quarterly",
  "transform": "yoy",
  "raw": "gdpc1"
}
```

3. family `us_10y1y` 增加 `"ui_hidden": true`（保留 charts / primary / compute 不动）。

4. family `growth`：

```json
{
  "id": "growth",
  "tab": "growth",
  "primary": "gdp_yoy",
  "show_subtabs": false,
  "charts": [
    {"series_id": "gdp_yoy", "role": "gdp"},
    {"series_id": "retail_mom", "role": "retail"},
    {"series_id": "ism_mfg", "role": "ism_mfg"},
    {"series_id": "ism_services", "role": "ism_services"}
  ]
}
```

- [ ] **Step 5: Run — expect PASS**

Run: `conda run -n web4_vi pytest tests/test_macro_config.py::test_polish_claims_gdp_ui_hidden -v`  
Expected: PASS

- [ ] **Step 6: Commit**（若用户允许）

```bash
git add config/macro.json config/__init__.py tests/test_macro_config.py
git commit -m "feat: add gdp_yoy, claims thousands, ui_hidden for 10y1y"
```

---

### Task 3: Cache + API — `ui_hidden` 透出；claims/GDP 进 summary

**Files:**
- Modify: `metrics/build_macro_cache.py`（`_family_summary_row` / `rebuild_macro_family` 返回值加 `ui_hidden`）
- Modify: `api/schemas.py`（`MacroFamilyRow.ui_hidden: bool = False`）
- Modify: `tests/test_build_macro_cache.py`

**Interfaces:**
- Produces: summary/family JSON 含 `"ui_hidden": bool`（来自 `MacroFamily.ui_hidden`）
- `claims` 展示值约为人数/1000；growth charts 含 `gdp_yoy` 且为首项

- [ ] **Step 1: Write failing tests**

```python
def test_summary_ui_hidden_and_claims_thousands_and_gdp(tmp_path):
    # rates seed for 10y1y family still built
    _seed_rates(tmp_path)
    upsert_macro_series(
        "icsa",
        pd.DataFrame({
            "date": pd.date_range("2026-01-01", periods=3, freq="W-THU"),
            "value": [209000.0, 210000.0, 208000.0],
            "source": ["fred"] * 3,
        }),
        tmp_path,
    )
    upsert_macro_series(
        "gdpc1",
        pd.DataFrame({
            "date": pd.date_range("2020-01-01", periods=8, freq="QS"),
            "value": [100 + i for i in range(8)],
            "source": ["fred"] * 8,
        }),
        tmp_path,
    )
    upsert_macro_series(
        "payems",
        pd.DataFrame({
            "date": pd.date_range("2025-01-01", periods=14, freq="MS"),
            "value": [150000 + i * 10 for i in range(14)],
            "source": ["fred"] * 14,
        }),
        tmp_path,
    )
    summary = rebuild_macro_summary(tmp_path)
    rates = next(g for g in summary["groups"] if g["id"] == "rates")
    row_10y1y = next(f for f in rates["families"] if f["id"] == "us_10y1y")
    assert row_10y1y["ui_hidden"] is True
    yields = next(f for f in rates["families"] if f["id"] == "us_yields")
    assert yields.get("ui_hidden", False) is False

    labor = next(g for g in summary["groups"] if g["id"] == "labor")
    labor_fam = labor["families"][0]
    # labor family charts meta; claims latest via rebuild_macro_indicator path
    from metrics.build_macro_cache import rebuild_macro_indicator
    claims = rebuild_macro_indicator("claims", tmp_path)
    assert claims is not None
    assert abs(claims["latest"] - 208.0) < 1e-9

    growth = next(g for g in summary["groups"] if g["id"] == "growth")
    gf = growth["families"][0]
    assert gf["primary_series_id"] == "gdp_yoy"
    assert gf["charts"][0]["series_id"] == "gdp_yoy"
    gdp = rebuild_macro_indicator("gdp_yoy", tmp_path)
    assert gdp is not None and gdp["missing"] is False
    assert len(gdp["values"]) >= 1
```

- [ ] **Step 2: Run — expect FAIL**

Run: `conda run -n web4_vi pytest tests/test_build_macro_cache.py::test_summary_ui_hidden_and_claims_thousands_and_gdp -v`  
Expected: FAIL（无 `ui_hidden` 字段等）

- [ ] **Step 3: Wire `ui_hidden` into cache payloads**

`rebuild_macro_family` 返回 dict 增加：

```python
"ui_hidden": family.ui_hidden,
```

`_family_summary_row` 返回 dict 增加：

```python
"ui_hidden": family.ui_hidden,
```

（`family` 已在 `rebuild_macro_family` 作用域；summary row 里用传入的 `family` 参数。）

`api/schemas.py`：

```python
class MacroFamilyRow(BaseModel):
    ...
    ui_hidden: bool = False
```

若 `MacroFamilyDetailResponse` 也解析整包 family JSON，同样加可选 `ui_hidden: bool = False`。

- [ ] **Step 4: Run — expect PASS**

Run: `conda run -n web4_vi pytest tests/test_build_macro_cache.py -v`  
Expected: PASS（含既有 `us_10y1y` 仍可 rebuild）

- [ ] **Step 5: Commit**（若用户允许）

```bash
git add metrics/build_macro_cache.py api/schemas.py tests/test_build_macro_cache.py
git commit -m "feat: expose ui_hidden in macro summary and scale claims"
```

---

### Task 4: i18n 五语言

**Files:**
- Modify: `web/i18n/zh-CN.json`, `zh-TW.json`, `en.json`, `ja.json`, `ko.json`

**Interfaces:**
- Produces keys（五文件同构）：
  - `ui.collapseSummary` / `ui.expandSummary`
  - `macro.series.gdp_yoy`
  - `macro.charts.gdp`
  - （可选保留旧 `collapseChart` / `expandChart`）

- [ ] **Step 1: Add keys**

| 键 | zh-CN | zh-TW | en | ja | ko |
|---|---|---|---|---|---|
| `ui.collapseSummary` | 折叠摘要 | 摺疊摘要 | Collapse summary | 概要を折りたたむ | 요약 접기 |
| `ui.expandSummary` | 展开摘要 | 展開摘要 | Expand summary | 概要を展開 | 요약 펼치기 |
| `macro.series.gdp_yoy` | 美国实际GDP同比 | 美國實質GDP同比 | US real GDP YoY | 米国実質GDP前年比 | 미국 실질 GDP 전년비 |
| `macro.charts.gdp` | 实际GDP同比 | 實質GDP同比 | Real GDP YoY | 実質GDP前年比 | 실질 GDP 전년비 |

`claims` 文案可保持「初请失业金人数」；单位已是千人。

- [ ] **Step 2: Run i18n key parity**

Run: `conda run -n web4_vi pytest tests/test_i18n.py::test_i18n_files_share_keys -v`  
Expected: PASS

- [ ] **Step 3: Commit**（若用户允许）

```bash
git add web/i18n/*.json
git commit -m "i18n: summary collapse labels and gdp_yoy"
```

---

### Task 5: 前端 — 单行 chip、整块折叠、换板重置、overview 压缩与抛光

**Files:**
- Modify: `web/app.js`
- Modify: `web/styles.css`

**Interfaces:**
- Produces:
  - `boardKey(route) -> string`；`routeTo` 换 key 时重置折叠
  - 折叠隐藏整个 `.split-panel`（`hidden` 或 class `summary-collapsed`）
  - 按钮文案 `t("ui.collapseSummary")` / `t("ui.expandSummary")`
  - chip 仅名称行

- [ ] **Step 1: Board key + reset in `routeTo`**

在 `web/app.js` 模块级（折叠变量旁）增加：

```javascript
let lastBoardKey = "";

function boardKey(route) {
  if (route.view === "market" || route.view === "home") return "sentiment";
  if (route.view === "macro") return `macro:${route.tab || ""}`;
  return "";
}
```

在 `routeTo` 内、`render()` 之前：

```javascript
  const key = boardKey(route);
  if (key && key !== lastBoardKey) {
    riskChartCollapsed = false;
    macroChartCollapsed = false;
    lastBoardKey = key;
  }
```

注意：折叠按钮触发的 `renderRiskBoard` / `renderMacroTable` **不要**改 `lastBoardKey` 或强制展开。

- [ ] **Step 2: Chip 单行**

`renderRiskBoard` 市场 chip 改为：

```javascript
    return `<a class="summary-chip market-chip${active}${m.stale ? " stale" : ""}" href="#/m/${m.id}">
      <div class="summary-chip-name">${t(`markets.${m.id}`)}</div>
    </a>`;
```

`renderMacroTable` 族 chip 改为只保留 `summary-chip-name`（删除 `summary-chip-val`）。

- [ ] **Step 3: 整块折叠 markup**

情绪与宏观两处（`renderRiskBoard`、`renderMacroTable`、`renderMacroStackTab`）统一模式：

```javascript
  const collapseLabel = riskChartCollapsed ? t("ui.expandSummary") : t("ui.collapseSummary");
  // ...
      <div class="split-panel" ${riskChartCollapsed ? "hidden" : ""}>
        <div class="split-chart">
          ...
        </div>
        <div class="split-table">
          ...
        </div>
      </div>
```

- 删除仅藏 `.split-chart` 与 `chart-collapsed` 宽表逻辑（或保留 class 但不再使用）。
- 折叠为 true 时 **跳过** `paintRiskOverviewChart` / `paintMacroOverviewChart`（与现逻辑一致，条件改为整块未折叠）。

宏观两处用 `macroChartCollapsed` + `ui.expandSummary` / `collapseSummary`。

- [ ] **Step 4: CSS 压缩与抛光**

在 `web/styles.css`：

```css
.chart-overview { height: 140px; padding: 0; }
.split-panel {
  display: grid;
  grid-template-columns: minmax(16rem, 0.95fr) minmax(18rem, 1.05fr);
  gap: 0.7rem;
  align-items: start;
}
.split-chart,
.split-table {
  padding: 0.55rem 0.7rem 0.65rem;
}
.macro-table.stats {
  font-size: 0.9em;
}
.macro-table.stats th,
.macro-table.stats td {
  padding-top: 0.35rem;
  padding-bottom: 0.35rem;
}
.macro-table .num,
.stats .num {
  font-variant-numeric: tabular-nums;
}
.macro-table tbody tr:hover,
.risk-row:hover {
  background: color-mix(in srgb, var(--surface) 82%, var(--accent) 18%);
}
.summary-chip {
  padding: 0.45rem 0.65rem;
}
.summary-chip-name {
  font-size: 0.9em; /* 相对原名行约 90–95%：按现有名行字号微调 */
}
.summary-strip {
  grid-template-columns: repeat(auto-fill, minmax(7.5rem, 1fr));
  gap: 0.45rem;
}
.overview-tools.summary-only {
  margin-bottom: 0.35rem;
}
```

若 `.summary-chip-val` 仍有样式，可保留 CSS 但 DOM 不再输出。

折叠后标题行：给 `.overview-tools` 在折叠时可加 class（可选）收紧下边距。

- [ ] **Step 5: 手动点检**

启动（项目既有方式，如 `conda run -n web4_vi …`），打开情绪/利率：

1. chip 仅名称、更矮  
2. 点「折叠摘要」→ 图+表都消失，表不拉宽  
3. 同页再点展开恢复  
4. 切到通胀再回利率 → 应为展开  

- [ ] **Step 6: Commit**（若用户允许）

```bash
git add web/app.js web/styles.css
git commit -m "fix: compact overview, name-only chips, collapse full summary"
```

---

### Task 6: 前端 — 修复 5Y/10Y 分位切换

**Files:**
- Modify: `web/app.js`（`renderRiskBoard` 事件绑定）
- 必要时：确认运行 cache 含 `vol_percentile_5y`（文档步骤，非代码）

**Interfaces:**
- 点击 `.overview-pct button` 更新 `overviewPctWindow` 并重绘柱+表

- [ ] **Step 1: 加固事件绑定**

将 pill 绑定改为委托 + `preventDefault`，避免重绘/冒泡问题：

```javascript
  const pctHost = app.querySelector(".overview-pct");
  if (pctHost) {
    pctHost.onclick = (e) => {
      const btn = e.target.closest("button[data-pct]");
      if (!btn) return;
      e.preventDefault();
      e.stopPropagation();
      const next = btn.dataset.pct;
      if (!next || next === overviewPctWindow) return;
      overviewPctWindow = next;
      renderRiskBoard(focusId);
    };
  }
```

确保 pills 的 `z-index` 高于图表（CSS）：

```css
.wide-chart-head { position: relative; z-index: 2; }
.range-pills.overview-pct { position: relative; z-index: 2; }
```

- [ ] **Step 2: 数据校验步骤（手工）**

浏览器打开 `/api/summary`，确认每个 market 有数值型 `vol_percentile_5y`。若全 `null`：

```bash
conda run -n web4_vi python -c "from pathlib import Path; from metrics.build_cache import rebuild_all_market_cache; ..."
```

（使用本仓库既有 rebuild 入口；以 README / 现有脚本为准。）缺字段时 5Y 全为 `—`，看起来像「没更新」。

- [ ] **Step 3: 手工验收**

展开摘要态下反复点 5年/10年：active 样式切换；表「分位」列与柱图数值一起变。

- [ ] **Step 4: Commit**（若用户允许）

```bash
git add web/app.js web/styles.css
git commit -m "fix: make overview 5Y/10Y percentile toggles reliable"
```

---

### Task 7: 前端 — `ui_hidden` 过滤 + 就业双 overview 图

**Files:**
- Modify: `web/app.js`
- Modify: `web/styles.css`

**Interfaces:**
- `macroFamilies(tab)` 排除 `ui_hidden`
- Labor overview：`#macro-overview-thousands` + `#macro-overview-pct` 并排
- `paintMacroLaborOverview(rows, onSelect)`

- [ ] **Step 1: Filter hidden families**

```javascript
function macroFamilies(tab) {
  const group = (macroSummaryCache?.groups || []).find((g) => g.id === tab);
  const rows = (group && group.families) || [];
  return rows.filter((f) => !f.ui_hidden);
}
```

利率页不应再出现 10Y−1Y chip/表行；若 `macroFocusId === "us_10y1y"`，选焦点时落到第一个可见族。

- [ ] **Step 2: Labor markup**

在 `renderMacroStackTab`，当 `tab === "labor"` 时 overview 左栏改为：

```html
<div class="split-chart labor-overview-charts">
  <div class="labor-ov-pane">
    <h3 class="split-title">${t("macro.units.thousands") || "千人"}</h3>
    <div id="macro-overview-thousands" class="chart chart-overview"></div>
  </div>
  <div class="labor-ov-pane">
    <h3 class="split-title">${t("macro.units.percent") || "%"}</h3>
    <div id="macro-overview-pct" class="chart chart-overview"></div>
  </div>
</div>
```

若无现成 units 键，用简短固定标题键并在 Task 4 已加；可新增 `macro.overviewThousands` / `macro.overviewPercent` 五语言（推荐，避免 `||` 回退）：

- zh-CN：`千人` / `失业率`
- en：`Thousands` / `Unemployment %`

（若 Task 4 未加，本任务补进五 JSON 并再跑 `test_i18n`。）

- [ ] **Step 3: Implement `paintMacroLaborOverview`**

```javascript
function paintMacroLaborOverview(rows, onSelect) {
  const thousandsIds = new Set(["nfp_change", "claims"]);
  const pctIds = new Set(["unemployment"]);
  const left = rows.filter((r) => thousandsIds.has(r.id) && !r.missing && r.latest != null);
  const right = rows.filter((r) => pctIds.has(r.id) && !r.missing && r.latest != null);
  const paint = (elId, subset) => {
    const el = document.getElementById(elId);
    if (!el || typeof echarts === "undefined") return;
    // same option shape as paintMacroOverviewChart, labels via seriesLabel(r)
    ...
  };
  paint("macro-overview-thousands", left);
  paint("macro-overview-pct", right);
}
```

`renderMacroStackTab` 在 `tab === "labor"` 且未折叠时调用 `paintMacroLaborOverview`；`growth` 仍用原 `paintMacroOverviewChart`。

Labor 表行仍来自 family charts 展开的 series 行（现有逻辑）；确认 `claims` latest 已是千人。

- [ ] **Step 4: CSS for dual panes**

```css
.labor-overview-charts {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0.55rem;
}
.labor-ov-pane .chart-overview { height: 140px; }
@media (max-width: 640px) {
  .labor-overview-charts { grid-template-columns: 1fr; }
}
```

- [ ] **Step 5: 手工验收**

- `#/macro/rates`：无 10Y−1Y  
- `#/macro/labor`：左柱 NFP 与初请同量级；右柱失业率；表初请约三位数千人  
- `#/macro/growth`：第一行/第一图为 GDP 同比（需先 rebuild + 有 `gdpc1` parquet）

- [ ] **Step 6: Commit**（若用户允许）

```bash
git add web/app.js web/styles.css web/i18n/*.json
git commit -m "feat: hide ui_hidden families and split labor overview charts"
```

---

### Task 8: 文档状态 + 本地 rebuild 说明

**Files:**
- Modify: `docs/superpowers/specs/2026-08-21-web4-board-ui-polish-design.md`（状态行）
- Modify: `README.md`（一行：polish — 摘要折叠、GDP、claims 千人、`ui_hidden`）

- [ ] **Step 1: Spec 状态**

将状态改为：`已确认；实现计划见 docs/superpowers/plans/2026-08-21-web4-board-ui-polish.md`

- [ ] **Step 2: README 一句**

说明：宏观摘要可整块折叠；增长含实际 GDP 同比；初请为千人；`ui_hidden` 可隐藏族。

- [ ] **Step 3: Rebuild 指引（执行验收时）**

```bash
conda run -n web4_vi python -c "from pathlib import Path; from config import load_settings; from ingest.macro_orchestrator import refresh_macro; from metrics.build_macro_cache import rebuild_all_macro_cache; d=load_settings().data_dir; refresh_macro(d); rebuild_all_macro_cache(Path(d))"
```

（若 `refresh_macro` 符号名不同，以仓库实际 orchestrator API 为准；至少对已有 parquet 跑 `rebuild_all_macro_cache`。）

- [ ] **Step 4: Commit**（若用户允许）

```bash
git add docs/superpowers/specs/2026-08-21-web4-board-ui-polish-design.md README.md
git commit -m "docs: link ui polish plan and note rebuild"
```

---

### Task 9: 回归验收

- [ ] **Step 1: 自动化**

```bash
conda run -n web4_vi pytest tests/test_macro_transform.py tests/test_macro_config.py tests/test_build_macro_cache.py tests/test_i18n.py -v
```

Expected: PASS

- [ ] **Step 2: 对照 spec §11 清单** 逐项手工勾选（五 tab 高度、折叠、chip、5Y/10Y、隐藏 10Y−1Y、就业双图、GDP、i18n）。

---

## Spec coverage (self-review)

| Spec 项 | Task |
|---|---|
| Overview 60–70% 高度 | T5 |
| Chip 单行 + 字号 | T5 |
| 整块折叠 + 文案 | T4 + T5 |
| 换板重置展开 | T5 |
| 5Y/10Y 修复 | T6 |
| `ui_hidden` 10Y−1Y | T2 + T3 + T7 |
| 就业双图 | T7 |
| 初请 ÷1000 | T1 + T2 + T3 |
| GDP YoY lag=4 置顶 | T1 + T2 + T3 + T4 |
| 轻量抛光 | T5 |
| 验收 | T9 |

无 TBD；`level_thousands` 与季频 `frequency` 参数已锁定。
