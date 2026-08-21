# Web4 Board UI Optimize Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 按 `2026-08-21-web4-board-ui-optimize-design.md` 重构宏观为 family 多图视图，并优化情绪页 chip / 分位窗口 / 默认 range。

**Architecture:** `macro.json` 增加 `families`；cache 的 summary 以 family 为行；新增 `GET /api/macro/families/{id}` 一次返回多序列；前端利率/通胀用子 tab+多图，就业/增长无子 tab 一次画全图；波动率 summary 增加 `vol_percentile_5y`，总览柱/表可切 5Y/10Y。

**Tech Stack:** Python 3.11 (`conda web4_vi`), pandas, FastAPI, pytest；前端 vanilla JS + ECharts

## Global Constraints

- 规格真源：`docs/superpowers/specs/2026-08-21-web4-board-ui-optimize-design.md`（与 v1 冲突以本文为准）
- **仅**使用 conda 环境 `web4_vi`：`conda run -n web4_vi …`
- 不改 `config/markets.json` 七对定义；全球 Regime 文案仍基于 **10Y** 分位
- `us_10y1y` 仅本地 `DGS10−DGS1`；`us_10y2y`/`us_10y3m` 仍优先 FRED 现成利差
- PCE 族无 NSA 图、不留空位；ISM `hide_if_empty` 仍隐藏
- 取消宏观详情页；旧 `#/macro/i/...` 重定向
- 测试默认不访问外网；提交信息英文短句；用户未要求时可暂缓 commit，但步骤仍写出

---

## File Structure

```text
config/
  macro.json              # + dgs1, level 指标, us_10y1y, families[]
  __init__.py             # + MacroFamily / MacroChartSpec / load families
metrics/
  build_macro_cache.py    # summary.families + families/{id}.json
  build_cache.py          # + vol_percentile_5y
  percentile.py           # 已有 years 参数，复用
api/
  schemas.py              # MacroFamily* models
  macro_routes.py         # GET /families/{id}
web/
  app.js                  # chip 两行、5Y/10Y、family UI、默认 range、重定向
  styles.css              # 两行 chip、多图堆叠、高亮
  i18n/*.json
tests/
  test_macro_config.py
  test_macro_transform.py # + 10y1y spread
  test_build_macro_cache.py
  test_macro_api.py
  test_build_cache.py     # + vol_percentile_5y
  test_i18n.py            # 自动覆盖
README.md                 # 一句说明 family / 分位切换
```

**约定：**

- `series_id` 一律指向现有/新增 **indicator id**（不是 raw id）。
- 利率腿：复用 `us_10y`；新增 `us_1y` / `us_2y` / `us_3m`（level）。
- 通胀水平：新增 `cpi_nsa` / `cpi_sa` / `cpi_core_nsa` / `cpi_core_sa` / `pce_sa` / `pce_core_sa` / `ppi_level`（level）；同比环比沿用 `*_yoy` / `*_mom`。
- `labor` / `growth`：各一个 family，`show_subtabs: false`。
- Family cache：`data/cache/macro/families/{family_id}.json`；indicator JSON 仍写（供映射/调试），前端主路径只读 families。

---

### Task 1: macro.json families + loader

**Files:**
- Modify: `config/macro.json`
- Modify: `config/__init__.py`
- Modify: `tests/test_macro_config.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class MacroChartSpec: series_id: str; role: str`
  - `@dataclass(frozen=True) class MacroFamily: id: str; tab: str; primary: str; show_subtabs: bool; charts: tuple[MacroChartSpec, ...]`
  - `MacroConfig` 增加 `families: tuple[MacroFamily, ...]`
  - `get_macro_family(family_id: str, ...) -> MacroFamily`
  - `resolve_macro_family_id(series_or_family_id: str, ...) -> str | None`（旧 indicator → family；已是 family 则原样返回）

- [ ] **Step 1: Write failing tests**

```python
# tests/test_macro_config.py 追加
from config import load_macro, get_macro_family, resolve_macro_family_id, get_macro_indicator

def test_families_rates_and_inflation():
    cfg = load_macro()
    ids = {f.id for f in cfg.families}
    assert ids >= {"us_yields", "us_10y3m", "us_10y1y", "us_10y2y", "cpi", "pce", "labor", "growth"}
    y = get_macro_family("us_yields")
    assert y.primary == "us_10y"
    assert y.show_subtabs is True
    assert [c.series_id for c in y.charts] == ["us_10y", "us_tips_10y"]
    s = get_macro_family("us_10y1y")
    assert [c.series_id for c in s.charts] == ["us_10y", "us_1y", "us_10y1y"]
    assert get_macro_indicator("us_10y1y").compute_fallback == ("dgs10", "dgs1")
    assert get_macro_indicator("us_1y").raw == "dgs1"
    labor = get_macro_family("labor")
    assert labor.show_subtabs is False
    assert resolve_macro_family_id("cpi_yoy") == "cpi"
    assert resolve_macro_family_id("us_10y") == "us_yields"
    assert resolve_macro_family_id("nfp_change") == "labor"
    dgs1 = next(r for r in cfg.raw_series if r.id == "dgs1")
    assert dgs1.fallbacks[0].symbol == "DGS1"
```

- [ ] **Step 2: Run — expect FAIL**

Run: `conda run -n web4_vi pytest tests/test_macro_config.py::test_families_rates_and_inflation -v`  
Expected: FAIL（无 `families` / `get_macro_family`）

- [ ] **Step 3: Extend `macro.json`**

在 `raw_series` 增加：

```json
{
  "id": "dgs1",
  "frequency": "daily",
  "fallbacks": [
    {"provider": "fred", "symbol": "DGS1"},
    {"provider": "treasury", "symbol": "DGS1"}
  ]
}
```

在 `indicators` 增加（节选，完整写入文件）：

```json
{"id": "us_1y", "tab": "rates", "unit": "percent", "frequency": "daily", "transform": "level", "raw": "dgs1"},
{"id": "us_2y", "tab": "rates", "unit": "percent", "frequency": "daily", "transform": "level", "raw": "dgs2"},
{"id": "us_3m", "tab": "rates", "unit": "percent", "frequency": "daily", "transform": "level", "raw": "dgs3mo"},
{"id": "us_10y1y", "tab": "rates", "unit": "pp", "frequency": "daily", "transform": "level", "raw": "dgs10", "compute_fallback": ["dgs10", "dgs1"]},
{"id": "cpi_nsa", "tab": "inflation", "unit": "index", "frequency": "monthly", "transform": "level", "raw": "cpiaucns"},
{"id": "cpi_sa", "tab": "inflation", "unit": "index", "frequency": "monthly", "transform": "level", "raw": "cpiaucsl"},
{"id": "cpi_core_nsa", "tab": "inflation", "unit": "index", "frequency": "monthly", "transform": "level", "raw": "cpilfens"},
{"id": "cpi_core_sa", "tab": "inflation", "unit": "index", "frequency": "monthly", "transform": "level", "raw": "cpilfesl"},
{"id": "pce_sa", "tab": "inflation", "unit": "index", "frequency": "monthly", "transform": "level", "raw": "pcepi"},
{"id": "pce_core_sa", "tab": "inflation", "unit": "index", "frequency": "monthly", "transform": "level", "raw": "pcepilfe"},
{"id": "ppi_level", "tab": "inflation", "unit": "index", "frequency": "monthly", "transform": "level", "raw": "ppifis"}
```

注意：`us_10y1y` **不要**挂假 FRED 利差 raw；用任意占位 raw + **必填** `compute_fallback: ["dgs10","dgs1"]`。实现上 `_display_frame` 已在 raw 空或需兜底时走 `spread_series`——为让主路径稳定，改为：**有 `compute_fallback` 且 id 为 `us_10y1y` 时始终用相减**（见 Task 2），或给 `us_10y1y` 设 `raw` 为不存在的 id 迫使走 fallback。推荐：`raw: "t10y1y"` **不**加入 `raw_series`，则 read 为空 → 走 `compute_fallback`。

追加顶层 `families` 数组（完整）：

```json
"families": [
  {"id": "us_yields", "tab": "rates", "primary": "us_10y", "show_subtabs": true,
   "charts": [{"series_id": "us_10y", "role": "leg_long"}, {"series_id": "us_tips_10y", "role": "tips"}]},
  {"id": "us_10y3m", "tab": "rates", "primary": "us_10y3m", "show_subtabs": true,
   "charts": [{"series_id": "us_10y", "role": "leg_long"}, {"series_id": "us_3m", "role": "leg_short"}, {"series_id": "us_10y3m", "role": "spread"}]},
  {"id": "us_10y1y", "tab": "rates", "primary": "us_10y1y", "show_subtabs": true,
   "charts": [{"series_id": "us_10y", "role": "leg_long"}, {"series_id": "us_1y", "role": "leg_short"}, {"series_id": "us_10y1y", "role": "spread"}]},
  {"id": "us_10y2y", "tab": "rates", "primary": "us_10y2y", "show_subtabs": true,
   "charts": [{"series_id": "us_10y", "role": "leg_long"}, {"series_id": "us_2y", "role": "leg_short"}, {"series_id": "us_10y2y", "role": "spread"}]},
  {"id": "cpi", "tab": "inflation", "primary": "cpi_yoy", "show_subtabs": true,
   "charts": [{"series_id": "cpi_nsa", "role": "nsa"}, {"series_id": "cpi_sa", "role": "sa"}, {"series_id": "cpi_yoy", "role": "yoy"}, {"series_id": "cpi_mom", "role": "mom"}]},
  {"id": "cpi_core", "tab": "inflation", "primary": "cpi_core_yoy", "show_subtabs": true,
   "charts": [{"series_id": "cpi_core_nsa", "role": "nsa"}, {"series_id": "cpi_core_sa", "role": "sa"}, {"series_id": "cpi_core_yoy", "role": "yoy"}, {"series_id": "cpi_core_mom", "role": "mom"}]},
  {"id": "pce", "tab": "inflation", "primary": "pce_yoy", "show_subtabs": true,
   "charts": [{"series_id": "pce_sa", "role": "sa"}, {"series_id": "pce_yoy", "role": "yoy"}, {"series_id": "pce_mom", "role": "mom"}]},
  {"id": "pce_core", "tab": "inflation", "primary": "pce_core_yoy", "show_subtabs": true,
   "charts": [{"series_id": "pce_core_sa", "role": "sa"}, {"series_id": "pce_core_yoy", "role": "yoy"}, {"series_id": "pce_core_mom", "role": "mom"}]},
  {"id": "ppi", "tab": "inflation", "primary": "ppi_yoy", "show_subtabs": true,
   "charts": [{"series_id": "ppi_level", "role": "level"}, {"series_id": "ppi_yoy", "role": "yoy"}, {"series_id": "ppi_mom", "role": "mom"}]},
  {"id": "labor", "tab": "labor", "primary": "nfp_change", "show_subtabs": false,
   "charts": [{"series_id": "nfp_change", "role": "nfp"}, {"series_id": "unemployment", "role": "unemployment"}, {"series_id": "claims", "role": "claims"}]},
  {"id": "growth", "tab": "growth", "primary": "retail_mom", "show_subtabs": false,
   "charts": [{"series_id": "retail_mom", "role": "retail"}, {"series_id": "ism_mfg", "role": "ism_mfg"}, {"series_id": "ism_services", "role": "ism_services"}]}
]
```

- [ ] **Step 4: Update `config/__init__.py`**

```python
@dataclass(frozen=True)
class MacroChartSpec:
    series_id: str
    role: str


@dataclass(frozen=True)
class MacroFamily:
    id: str
    tab: str
    primary: str
    show_subtabs: bool
    charts: tuple[MacroChartSpec, ...]


@dataclass(frozen=True)
class MacroConfig:
    raw_series: tuple[MacroRawSeries, ...]
    indicators: tuple[MacroIndicator, ...]
    families: tuple[MacroFamily, ...]
```

在 `load_macro` 解析 `families`；实现 `get_macro_family`；`resolve_macro_family_id`：若 id 已是 family 返回之；否则找 `charts.series_id` 或 `primary` 匹配的 family。

- [ ] **Step 5: Run tests PASS**

Run: `conda run -n web4_vi pytest tests/test_macro_config.py -v`  
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add config/macro.json config/__init__.py tests/test_macro_config.py
git commit -m "feat(macro): add families config and dgs1/10y1y indicators"
```

---

### Task 2: us_10y1y transform + family cache builder

**Files:**
- Modify: `metrics/build_macro_cache.py`
- Modify: `tests/test_macro_transform.py` 或 `tests/test_build_macro_cache.py`

**Interfaces:**
- Produces:
  - `rebuild_macro_family(family_id: str, data_dir: Path) -> dict | None`
  - `rebuild_macro_summary` → `groups[].families[]`（不再以 indicators 为行；可同时保留空 `indicators: []` 或删除，测试以 families 为准）
  - `write_macro_family` → `data/cache/macro/families/{id}.json`
  - Family JSON 形状：

```python
{
  "id": "cpi",
  "tab": "inflation",
  "primary_series_id": "cpi_yoy",
  "unit": "percent",
  "latest": 2.7,
  "previous": 2.8,
  "as_of": "2026-07-01",
  "source": "fred",
  "missing": False,
  "charts": [
    {
      "series_id": "cpi_nsa",
      "role": "nsa",
      "unit": "index",
      "missing": False,
      "latest": 314.0,
      "dates": ["..."],
      "values": [1.0, 2.0],
    }
  ],
}
```

Summary 行从 primary 指标取 `latest/previous/as_of/unit/missing`；`charts` 在 summary 里只放元数据（无 dates/values）：

```python
{"series_id": "...", "role": "...", "unit": "...", "missing": False}
```

- [ ] **Step 1: Failing test — 10y1y spread**

```python
# tests/test_build_macro_cache.py
import pandas as pd
from metrics.build_macro_cache import rebuild_macro_family, rebuild_macro_summary, rebuild_all_macro_cache
from storage.macro_store import upsert_macro_series

def _seed_rates(tmp_path):
    dates = pd.date_range("2024-01-01", periods=5, freq="B")
    upsert_macro_series("dgs10", pd.DataFrame({"date": dates, "value": [4.0, 4.1, 4.2, 4.3, 4.4], "source": ["fred"]*5}), tmp_path)
    upsert_macro_series("dgs1", pd.DataFrame({"date": dates, "value": [3.0, 3.0, 3.1, 3.1, 3.2], "source": ["fred"]*5}), tmp_path)
    upsert_macro_series("dfii10", pd.DataFrame({"date": dates, "value": [1.5]*5, "source": ["fred"]*5}), tmp_path)

def test_family_us_10y1y_spread(tmp_path):
    _seed_rates(tmp_path)
    fam = rebuild_macro_family("us_10y1y", tmp_path)
    assert fam is not None
    spread = next(c for c in fam["charts"] if c["series_id"] == "us_10y1y")
    assert spread["missing"] is False
    assert abs(spread["latest"] - (4.4 - 3.2)) < 1e-9

def test_summary_uses_families(tmp_path):
    _seed_rates(tmp_path)
    summary = rebuild_macro_summary(tmp_path)
    rates = next(g for g in summary["groups"] if g["id"] == "rates")
    assert "families" in rates
    ids = {f["id"] for f in rates["families"]}
    assert "us_yields" in ids and "us_10y1y" in ids
    yields = next(f for f in rates["families"] if f["id"] == "us_yields")
    assert yields["primary_series_id"] == "us_10y"
    assert abs(yields["latest"] - 4.4) < 1e-9
```

- [ ] **Step 2: Run — expect FAIL**

Run: `conda run -n web4_vi pytest tests/test_build_macro_cache.py::test_family_us_10y1y_spread tests/test_build_macro_cache.py::test_summary_uses_families -v`

- [ ] **Step 3: Implement family rebuild**

在 `build_macro_cache.py`：

1. `us_10y1y`：确保 `_display_frame` 在 raw 空时用 `compute_fallback`（已有）。配置用假 raw `t10y1y` 且无 parquet → 走相减。
2. `rebuild_macro_family`：按 family.charts 逐个 `rebuild_macro_indicator`；`hide_if_empty` 且 None → **跳过该 chart**（不占位）；全部跳过且 primary missing → family `missing: true` 仍可进 summary（ISM 整族：若 growth 仅剩 retail 则 charts 变短）。
3. `rebuild_macro_summary`：按 `TAB_ORDER`，对该 tab 的 families 组行；primary 来自对应 indicator payload；charts 元数据来自非空 chart 列表。
4. `rebuild_all_macro_cache`：写 summary + 每个 family JSON +（保留）各 indicator JSON。

Growth：ISM 无数据时 chart 省略；若配置了 family.charts 含 ism，summary 的 charts 列表也不含 missing hide 项。

- [ ] **Step 4: Tests PASS**

Run: `conda run -n web4_vi pytest tests/test_build_macro_cache.py -v`

- [ ] **Step 5: Commit**

```bash
git add metrics/build_macro_cache.py tests/test_build_macro_cache.py
git commit -m "feat(macro): build family summary and family cache JSON"
```

---

### Task 3: API schemas + `/api/macro/families/{id}`

**Files:**
- Modify: `api/schemas.py`
- Modify: `api/macro_routes.py`
- Modify: `tests/test_macro_api.py`

**Interfaces:**
- Produces:
  - `MacroChartMeta`, `MacroFamilyRow`, `MacroGroup`（`families` 替换/并行 `indicators`）
  - `MacroFamilyDetailResponse`（含 charts 全序列）
  - `GET /api/macro/families/{family_id}` → 读 `cache/macro/families/{id}.json`；404 if missing
  - 保留 `GET /api/macro/indicators/{id}`（调试）

- [ ] **Step 1: Failing API test**

```python
def test_macro_family_endpoint(tmp_path):
    _seed_macro(tmp_path)  # 扩展 seed：写入 dgs1/dgs2/… 足够重建 us_yields
    # 确保 rebuild_all_macro_cache 后存在 families
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.get("/api/macro/summary")
    assert r.status_code == 200
    rates = next(g for g in r.json()["groups"] if g["id"] == "rates")
    assert rates["families"]
    fam = client.get("/api/macro/families/us_yields")
    assert fam.status_code == 200
    body = fam.json()
    assert body["id"] == "us_yields"
    assert len(body["charts"]) >= 1
    assert "dates" in body["charts"][0]
    assert client.get("/api/macro/families/nope").status_code == 404
```

更新 `_seed_macro` 使 `rebuild_all_macro_cache` 能产出非空 families（至少 dgs10 + dfii10）。

- [ ] **Step 2: Implement schemas + route**

```python
# schemas 核心字段
class MacroChartMeta(BaseModel):
    series_id: str
    role: str
    unit: str = ""
    missing: bool = False

class MacroFamilyRow(BaseModel):
    id: str
    primary_series_id: str
    unit: str
    latest: float | None = None
    previous: float | None = None
    as_of: str | None = None
    source: str | None = None
    missing: bool = False
    charts: list[MacroChartMeta] = Field(default_factory=list)

class MacroGroup(BaseModel):
    id: str
    families: list[MacroFamilyRow] = Field(default_factory=list)
    indicators: list[MacroIndicatorRow] = Field(default_factory=list)  # 可选兼容，默认 []

class MacroFamilyChartDetail(BaseModel):
    series_id: str
    role: str
    unit: str = ""
    missing: bool = False
    latest: float | None = None
    previous: float | None = None
    as_of: str | None = None
    source: str | None = None
    dates: list[str] = Field(default_factory=list)
    values: list[float | None] = Field(default_factory=list)

class MacroFamilyDetailResponse(BaseModel):
    id: str
    tab: str = ""
    primary_series_id: str
    unit: str
    latest: float | None = None
    previous: float | None = None
    as_of: str | None = None
    source: str | None = None
    missing: bool = False
    charts: list[MacroFamilyChartDetail] = Field(default_factory=list)
```

```python
@router.get("/families/{family_id}", response_model=MacroFamilyDetailResponse)
def macro_family(family_id: str, request: Request) -> MacroFamilyDetailResponse:
    path = _data_dir(request) / "cache" / "macro" / "families" / f"{family_id}.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Unknown family or cache missing")
    return MacroFamilyDetailResponse(**_read_json(path))
```

- [ ] **Step 3: Tests PASS**

Run: `conda run -n web4_vi pytest tests/test_macro_api.py -v`

- [ ] **Step 4: Commit**

```bash
git add api/schemas.py api/macro_routes.py tests/test_macro_api.py
git commit -m "feat(api): expose macro family summary and detail endpoints"
```

---

### Task 4: `vol_percentile_5y` in market summary

**Files:**
- Modify: `metrics/build_cache.py`
- Modify: `api/schemas.py`（MarketCard / Summary market 行）
- Modify: `tests/test_build_cache.py`
- Modify: `api/routes.py` 若手动映射字段

**Interfaces:**
- Produces: market cache + summary 每市场增加 `vol_percentile_5y: float | None`
- `expanding_percentile(..., years=5)` 已支持

- [ ] **Step 1: Failing test**

在 `tests/test_build_cache.py` 断言 rebuild 后的 card / summary 含 `vol_percentile_5y`（可用现有 fixture 市场 parquet）。

- [ ] **Step 2: Implement**

在 `rebuild_market_cache` 中于计算 10Y 分位后：

```python
vol_pct_5y, _ = expanding_percentile(vol_series, vol_last, years=5)
# ...
"vol_percentile_5y": vol_pct_5y,
```

`rebuild_summary` 卡片投影一并带上该字段。Pydantic summary/market 模型加可选字段。

- [ ] **Step 3: Tests PASS + Commit**

```bash
git add metrics/build_cache.py api/schemas.py api/routes.py tests/test_build_cache.py
git commit -m "feat: add vol_percentile_5y to market cache and summary"
```

---

### Task 5: 情绪页前端（chip 两行、去 regime 句、5Y/10Y、默认 6M）

**Files:**
- Modify: `web/app.js`
- Modify: `web/styles.css`
- Modify: `web/i18n/zh-CN.json`（及其它四语）

**Interfaces:**
- `selectedRange` 初始 `"6M"`
- `let overviewPctWindow = "5Y"`（仅 `"5Y"|"10Y"`）
- `pctForOverview(m)` → `overviewPctWindow === "5Y" ? m.vol_percentile_5y : m.vol_percentile`
- Chip 第 2 行：`` `${fmtNum(m.vol_last)} · ${t("home.percentile")} ${pct10y}` ``（分位固定 10Y）
- 去掉 `marketDetailChartsHtml` 中 `<p class="regime">`
- 总览柱图与表用 `pctForOverview`；旁加 5Y/10Y pills

- [ ] **Step 1: 改默认与 chip HTML**

```javascript
let selectedRange = "6M";
let overviewPctWindow = "5Y";

// market chip
`<a class="summary-chip market-chip...">
  <div class="summary-chip-name">${t(`markets.${m.id}`)}</div>
  <div class="summary-chip-val">${fmtNum(m.vol_last)} · ${t("home.percentile")} ${pct10y}</div>
</a>`
```

删除 `summary-chip-meta` 第三行；CSS 让 `.summary-chip-val` 字号兼容两段信息。

- [ ] **Step 2: 总览 5Y/10Y pills**

在 `split-chart` 标题旁渲染：

```html
<div class="range-pills overview-pct">
  <button data-pct="5Y" class="...">5Y</button>
  <button data-pct="10Y" class="...">10Y</button>
</div>
```

点击设置 `overviewPctWindow` 并 `renderRiskBoard`。`paintRiskOverviewChart` 与表列读 `pctForOverview`。表头文案用 `t("home.percentileWindow", {w: overviewPctWindow})` 或两键切换。

- [ ] **Step 3: i18n**

`home.percentile` 保持「近10年分位」（chip 用）。新增 `home.pct5y` / `home.pct10y` 短标签。五文件键对齐。

- [ ] **Step 4: 手工验收**（无前端单测时）

打开 `#/m/us_spx_vix`：无 regime 句；chip 两行；切换 5Y/10Y 柱与表变、chip 不变；主图默认 6M。

- [ ] **Step 5: Commit**

```bash
git add web/app.js web/styles.css web/i18n/*.json
git commit -m "feat(web): risk chip layout, drop regime line, 5Y/10Y overview"
```

---

### Task 6: 宏观前端 — rates/inflation family 多图

**Files:**
- Modify: `web/app.js`（`renderMacroTable` 及关联）
- Modify: `web/styles.css`
- Modify: `web/i18n/*.json`

**Interfaces:**
- `macroSelectedRange = "3Y"`
- `macroFocusId` = family id
- Summary 读 `group.families`
- Chip：名称 `t("macro.families."+id)`；第 2 行 `主值 · 变动`
- 选中后 `GET /api/macro/families/${id}`，对 `charts[]` 各画一张图；一组 range pills
- 去掉详情链接与 `renderMacroDetail` 主路径

- [ ] **Step 1: 状态与默认**

```javascript
let macroSelectedRange = "3Y";
```

- [ ] **Step 2: 重写 `renderMacroTable(tab)`**

- rows = `group.families`
- 若 `families[0].show_subtabs === false` 且 tab 为 labor/growth → **跳到 Task 7 的渲染分支**（本任务先实现 `show_subtabs === true`）
- 表列：名称、最新、前值、变动、数据期（主值字段）
- 下方：`loadAndPaintMacroFamily(macroFocusId)` 渲染多图容器：

```html
<div class="wide-charts family-charts">
  <div class="wide-chart-head">...</div>
  <div class="range-pills macro-range">...</div>
  <div id="family-chart-list"></div>
</div>
```

每个 chart：

```html
<section class="family-chart-block" data-series="...">
  <h3>${t("macro.charts."+role)} · ${unitLabel}</h3>
  <div class="chart chart-focus-wide" id="fam-chart-0"></div>
</section>
```

- [ ] **Step 3: `loadAndPaintMacroFamily`**

缓存 `macroFamilyCache[id]`；切片用现有 `sliceMacroByRange`；每个 chart 独立 echarts 实例推进 `charts[]`。

- [ ] **Step 4: i18n 族名与 chart 角色**

`macro.families.us_yields`、`macro.families.cpi`、…  
`macro.charts.nsa` / `sa` / `yoy` / `mom` / `leg_long` / …

- [ ] **Step 5: Commit**

```bash
git add web/app.js web/styles.css web/i18n/*.json
git commit -m "feat(web): macro rates/inflation family multi-chart view"
```

---

### Task 7: 宏观前端 — labor/growth 无子 tab

**Files:**
- Modify: `web/app.js`
- Modify: `web/styles.css`

**Interfaces:**
- `show_subtabs === false`：不渲染 subtab-strip；进 tab 即 `GET /api/macro/families/labor|growth`
- 总览表行 id = **chart.series_id**（或 family 内图表 id）；点击 `scrollIntoView` + class `highlight`
- 表仍显示各序列最新值：summary 对 labor/growth 可暴露「伪 rows」——**实现选择**：summary 里 labor/growth 的 `families` 仅一项，前端用 family 详情的 charts 填表；或 build 时把 labor 拆成多个 family 行但 `show_subtabs false` 且一次拉 `labor`。

**选定（本计划锁定）：** summary 中 labor/growth **每个 chart 一行 family 元数据不够** → 改为 summary 的 labor/growth group 仍一个 family，但前端表用 `GET family` 返回的 charts 的 latest 填表（进页先拉 family）。总览柱图用各 chart latest。

- [ ] **Step 1: 分支渲染**

```javascript
if (tab === "labor" || tab === "growth") {
  renderMacroStackTab(tab);
  return;
}
```

`renderMacroStackTab`：无 chips；表 + 柱可选；下方全部图；点行滚动。

- [ ] **Step 2: 单位文案**

标题使用 `t("macro.indicators."+series_id)` + `t("macro.units."+unit)`。

- [ ] **Step 3: Commit**

```bash
git add web/app.js web/styles.css web/i18n/*.json
git commit -m "feat(web): labor/growth stacked charts without subtabs"
```

---

### Task 8: 路由重定向 + 清理详情页

**Files:**
- Modify: `web/app.js`（`parseHash` / `routeTo` / `renderMacroDetail`）

- [ ] **Step 1: 映射**

```javascript
function familyIdFromLegacy(id) {
  // 优先用服务端无、前端静态表与 config 一致
  const map = {
    us_10y: "us_yields", us_tips_10y: "us_yields",
    us_10y2y: "us_10y2y", us_10y3m: "us_10y3m", us_10y1y: "us_10y1y",
    cpi_yoy: "cpi", cpi_mom: "cpi", cpi_nsa: "cpi", cpi_sa: "cpi",
    // ... core/pce/ppi/labor/growth series
  };
  return map[id] || id;
}
```

当 `route.view === "macro-detail"`：`location.replace(\`#/macro/${tab}\`)` 并设 `macroFocusId`；labor/growth 设 `macroScrollSeries = id`。

从 `config` 不好拿 tab 时：硬编码 map 含 tab，或先 `api/macro/summary` 查找。

- [ ] **Step 2: 删除或掏空 `renderMacroDetail` UI**

- [ ] **Step 3: Commit**

```bash
git add web/app.js
git commit -m "fix(web): redirect legacy macro detail hashes to family tabs"
```

---

### Task 9: i18n 全量对齐 + README

**Files:**
- Modify: `web/i18n/{zh-CN,zh-TW,en,ja,ko}.json`
- Modify: `README.md`
- Run: `tests/test_i18n.py`

- [ ] **Step 1: 补齐所有新键**（families、charts、units、pct 切换、指标名 `us_1y` 等）

- [ ] **Step 2: pytest i18n**

Run: `conda run -n web4_vi pytest tests/test_i18n.py -v`  
Expected: PASS

- [ ] **Step 3: README 增补**

- 宏观 family 视图与 `/api/macro/families/{id}`
- 情绪页 5Y/10Y 总览分位；默认 range 宏观 3Y / 波动率 6M
- 需宏观 refresh 以写入 `dgs1` 与 family cache

- [ ] **Step 4: 全量回归**

Run: `conda run -n web4_vi pytest -q`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add web/i18n/*.json README.md
git commit -m "docs: i18n and README for family macro UI"
```

---

## Self-Review (plan vs spec)

| Spec 项 | Task |
|---|---|
| 删 regime 一句 | T5 |
| Chip 两行；市场分位固定 10Y | T5 |
| 总览 5Y/10Y 默认 5Y | T5 |
| 宏观默认 3Y / 波动率 6M | T5–T6 |
| 利率 4 族 + 三图 / yields 两图 | T1–T3, T6 |
| 10Y−1Y 本地相减 + dgs1 | T1–T2 |
| 通胀族 + PCE 无 NSA | T1–T2, T6 |
| 就业/增长无子 tab + 单位 | T7 |
| summary families + family API | T2–T3 |
| 取消详情 + 重定向 | T8 |
| vol_percentile_5y | T4 |
| i18n / 测试 | T9 |

无 TBD 占位；`us_10y1y` 用假 raw + compute_fallback 路径已写明。
