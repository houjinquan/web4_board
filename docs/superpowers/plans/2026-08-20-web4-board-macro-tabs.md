# Web4 Board Macro Tabs Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在现有波动率看板之上增加四个宏观观察 tab（利率 / 通胀 / 就业 / 增长），默认仍落在波动率；宏观独立 ingest、cache、刷新锁与 API。

**Architecture:** `config/macro.json` 驱动 raw 序列 fallback（FRED → Treasury/BLS/BEA/Census/Yahoo）写入 `data/parquet/macro/raw/`；`metrics` 算同比/环比/差分后写 `data/cache/macro/`；FastAPI `/api/macro/*` 只读 cache；前端五个 tab + 轻量折线详情。宏观锁与行情锁分离。

**Tech Stack:** Python 3.11 (`conda web4_vi`), pandas, pyarrow, FastAPI, httpx, yfinance（仅 ^TNX）, pytest；前端 vanilla HTML/CSS/JS + ECharts

## Global Constraints

- 规格真源：`docs/superpowers/specs/2026-08-20-web4-board-macro-tabs-design.md`
- **仅**使用 conda 环境 `web4_vi`：`conda run -n web4_vi …`
- 不修改 7 对 `config/markets.json` 行为；不把宏观塞进 `/api/summary` 的 `markets`
- HTTP 请求路径不得打 FRED/BLS；仅 `jobs.macro_refresh` / 管理员宏观刷新拉外网
- 禁止 AKShare `macro_usa_*`、金十、用 INDPRO/Markit 冒充 ISM
- ISM：config 保留；无观测则 summary **不出现**该行
- 表头用「数据期」不是「公布日」；通胀同比/环比按 spec §3.2
- 测试默认不访问外网（mock httpx / monkeypatch）
- 提交信息用英文短句 feat/fix；用户未要求时执行期可暂缓 commit，但步骤仍写出

---

## File Structure

```text
config/
  macro.json                 # raw 序列 + indicators
  __init__.py                # + load_macro()
storage/
  macro_store.py             # parquet read/upsert
ingest/
  macro_fred.py
  macro_treasury.py
  macro_bls.py
  macro_bea.py
  macro_census.py
  macro_yahoo.py
  macro_orchestrator.py
metrics/
  macro_transform.py
  build_macro_cache.py
api/
  macro_routes.py
  macro_refresh_service.py   # 独立 status + lock 编排
  schemas.py                 # + Macro* models
  main.py                    # include macro router
jobs/
  macro_refresh.py
scripts/
  sync_to_aliyun.py          # exclude macro_refresh_status.json
web/
  index.html                 # #board-tabs
  app.js                     # tabs / macro table / detail
  styles.css
  i18n/{zh-CN,zh-TW,en,ja,ko}.json
tests/
  test_macro_config.py
  test_macro_store.py
  test_macro_transform.py
  test_build_macro_cache.py
  test_macro_fred.py
  test_macro_treasury.py
  test_macro_orchestrator.py
  test_macro_api.py
  test_i18n.py               # 自动覆盖新键
README.md
```

---

### Task 1: macro.json + load_macro()

**Files:**
- Create: `config/macro.json`
- Modify: `config/__init__.py`
- Test: `tests/test_macro_config.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class MacroSourceSpec: provider: str; symbol: str = ""`
  - `@dataclass(frozen=True) class MacroRawSeries: id: str; frequency: str; fallbacks: tuple[MacroSourceSpec, ...]`
  - `@dataclass(frozen=True) class MacroIndicator: id: str; tab: str; unit: str; frequency: str; transform: str; raw: str; hide_if_empty: bool = False; compute_fallback: tuple[str, str] | None = None`  
    (`compute_fallback` 为 `(left_raw_id, right_raw_id)`，用于利差：`left - right`；仅当主 raw 无数据时启用)
  - `@dataclass(frozen=True) class MacroConfig: raw_series: tuple[MacroRawSeries, ...]; indicators: tuple[MacroIndicator, ...]`
  - `load_macro(config_dir: Path | None = None) -> MacroConfig`
  - `get_macro_indicator(indicator_id: str, ...) -> MacroIndicator`（未知抛 `KeyError`）

- [ ] **Step 1: Write the failing test**

```python
# tests/test_macro_config.py
from config import load_macro, get_macro_indicator

def test_load_macro_has_rates_and_ism_hide():
    cfg = load_macro()
    ids = {i.id for i in cfg.indicators}
    assert "us_10y" in ids
    assert "cpi_yoy" in ids
    assert "nfp_change" in ids
    assert "retail_mom" in ids
    assert "ism_mfg" in ids
    ism = get_macro_indicator("ism_mfg")
    assert ism.hide_if_empty is True
    assert ism.transform == "level"
    dgs = next(r for r in cfg.raw_series if r.id == "dgs10")
    assert dgs.fallbacks[0].provider == "fred"
    assert dgs.fallbacks[0].symbol == "DGS10"
    tip = get_macro_indicator("us_10y2y")
    assert tip.compute_fallback == ("dgs10", "dgs2")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_macro_config.py -v`  
Expected: FAIL（`load_macro` 未定义或 `macro.json` 不存在）

- [ ] **Step 3: Write `config/macro.json` and loader**

`macro.json` 必须包含（完整写入文件，勿省略）:

**raw_series**（每项 `id` + `frequency` + `fallbacks`）:

| id | frequency | fallbacks（按序） |
|---|---|---|
| `dgs10` | daily | fred `DGS10` → treasury `DGS10` → yahoo `^TNX` |
| `dgs2` | daily | fred `DGS2` → treasury `DGS2` |
| `dgs3mo` | daily | fred `DGS3MO` → treasury `DGS3MO` |
| `dfii10` | daily | fred `DFII10` → treasury `DFII10` |
| `t10y2y` | daily | fred `T10Y2Y` |
| `t10y3m` | daily | fred `T10Y3M` |
| `cpiaucns` | monthly | fred `CPIAUCNS` → bls `CUUR0000SA0` |
| `cpiaucsl` | monthly | fred `CPIAUCSL` → bls `CUSR0000SA0` |
| `cpilfens` | monthly | fred `CPILFENS` → bls `CUUR0000SA0L1E` |
| `cpilfesl` | monthly | fred `CPILFESL` → bls `CUSR0000SA0L1E` |
| `pcepi` | monthly | fred `PCEPI` → bea `PCEPI` |
| `pcepilfe` | monthly | fred `PCEPILFE` → bea `PCEPILFE` |
| `ppifis` | monthly | fred `PPIFIS` → fred `PPIACO` → bls `WPUFD4` |
| `payems` | monthly | fred `PAYEMS` → bls `CES0000000001` |
| `unrate` | monthly | fred `UNRATE` → bls `LNS14000000` |
| `icsa` | weekly | fred `ICSA` |
| `rsafs` | monthly | fred `RSAFS` → census `RSAFS` |
| `ism_mfg` | monthly | `[]` |
| `ism_services` | monthly | `[]` |

**indicators**（字段：`id,tab,unit,frequency,transform,raw,hide_if_empty?,compute_fallback?`）:

- rates: `us_10y` level←dgs10；`us_10y2y` level←t10y2y + compute_fallback `[dgs10,dgs2]`；`us_10y3m` level←t10y3m + `[dgs10,dgs3mo]`；`us_tips_10y` level←dfii10
- inflation: `cpi_yoy` yoy←cpiaucns；`cpi_mom` mom←cpiaucsl；core 同理；`pce_*` ←pcepi/pcepilfe；`ppi_*` ←ppifis
- labor: `nfp_change` diff←payems；`unemployment` level←unrate；`claims` level←icsa
- growth: `retail_mom` mom←rsafs；`ism_mfg` / `ism_services` level + `hide_if_empty: true`

`unit`: 利率/通胀/零售用 `percent`；利差用 `pp`；非农/初请用 `thousands`；PMI 用 `index`。

在 `config/__init__.py` 增加 dataclass 与 `load_macro` / `get_macro_indicator`（解析 `compute_fallback` 为 `tuple[str,str] | None`）。

- [ ] **Step 4: Run test to verify it passes**

Run: `conda run -n web4_vi pytest tests/test_macro_config.py -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add config/macro.json config/__init__.py tests/test_macro_config.py
git commit -m "feat: add macro indicator config loader"
```

---

### Task 2: macro_store parquet

**Files:**
- Create: `storage/macro_store.py`
- Test: `tests/test_macro_store.py`

**Interfaces:**
- Consumes: `data_dir: Path`
- Produces:
  - `REQUIRED_COLUMNS = ("date", "value", "source")`
  - `read_macro_series(series_id: str, data_dir: Path) -> pd.DataFrame`
  - `upsert_macro_series(series_id: str, df: pd.DataFrame, data_dir: Path) -> None`
  - 路径：`data_dir / "parquet" / "macro" / "raw" / f"{series_id}.parquet"`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_macro_store.py
import pandas as pd
from storage.macro_store import read_macro_series, upsert_macro_series

def test_upsert_and_read_macro(tmp_path):
    df = pd.DataFrame({
        "date": pd.to_datetime(["2026-01-02", "2026-01-03"]),
        "value": [4.1, 4.2],
        "source": ["fred", "fred"],
    })
    upsert_macro_series("dgs10", df, tmp_path)
    out = read_macro_series("dgs10", tmp_path)
    assert len(out) == 2
    assert float(out.iloc[-1]["value"]) == 4.2
    # same date overwrite
    upsert_macro_series("dgs10", pd.DataFrame({
        "date": pd.to_datetime(["2026-01-03"]),
        "value": [4.25],
        "source": ["treasury"],
    }), tmp_path)
    out2 = read_macro_series("dgs10", tmp_path)
    assert len(out2) == 2
    assert float(out2.iloc[-1]["value"]) == 4.25
    assert out2.iloc[-1]["source"] == "treasury"

def test_read_missing_empty(tmp_path):
    out = read_macro_series("missing", tmp_path)
    assert out.empty
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_macro_store.py -v`  
Expected: FAIL

- [ ] **Step 3: Implement `storage/macro_store.py`**

镜像 `storage/parquet_store.py` 的 upsert 语义：规范化 `date` 到日、按 `date` 去重保留后到行、排序写 parquet。空 DataFrame 的 `upsert` no-op。

- [ ] **Step 4: Run test to verify it passes**

Run: `conda run -n web4_vi pytest tests/test_macro_store.py -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add storage/macro_store.py tests/test_macro_store.py
git commit -m "feat: add macro parquet store"
```

---

### Task 3: macro_transform

**Files:**
- Create: `metrics/macro_transform.py`
- Test: `tests/test_macro_transform.py`

**Interfaces:**
- Produces:
  - `apply_transform(df: pd.DataFrame, transform: str) -> pd.DataFrame`  
    输入需含 `date`,`value`；输出仅有效点的 `date`,`value`（已 dropna）。
  - `transform` ∈ `level` | `yoy` | `mom` | `diff`
  - `yoy`: 在**按 date 排序后的有效观测**上，`value_t / value_{t-12} - 1) * 100`（用 positional lag 12，不是日历精确 365 天）
  - `mom` / `diff`: lag 1；`mom` 为百分比，`diff` 为绝对差分
  - `spread_series(left: pd.DataFrame, right: pd.DataFrame) -> pd.DataFrame`：按 date inner join，`value = left - right`，`source` 可省略（调用方写入）

- [ ] **Step 1: Write the failing test**

```python
# tests/test_macro_transform.py
import pandas as pd
from metrics.macro_transform import apply_transform, spread_series

def _idx(n=14, start="2020-01-01", freq="MS"):
    return pd.DataFrame({
        "date": pd.date_range(start, periods=n, freq=freq),
        "value": [100 + i for i in range(n)],
        "source": ["t"] * n,
    })

def test_yoy_and_mom_and_diff():
    df = _idx(14)
    yoy = apply_transform(df, "yoy")
    assert len(yoy) == 2  # 14-12
    # value[12]=112, value[0]=100 -> 12%
    assert abs(float(yoy.iloc[0]["value"]) - 12.0) < 1e-9
    mom = apply_transform(df, "mom")
    assert abs(float(mom.iloc[0]["value"]) - 1.0) < 1e-9  # 101/100-1
    diff = apply_transform(df, "diff")
    assert float(diff.iloc[0]["value"]) == 1.0

def test_spread_inner_join():
    left = pd.DataFrame({"date": pd.to_datetime(["2026-01-02", "2026-01-03"]), "value": [4.0, 4.2]})
    right = pd.DataFrame({"date": pd.to_datetime(["2026-01-02", "2026-01-03"]), "value": [3.5, 3.6]})
    out = spread_series(left, right)
    assert list(out["value"]) == [0.5, 0.6]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_macro_transform.py -v`  
Expected: FAIL

- [ ] **Step 3: Implement transforms**

跳过 `value` 为 NaN 的行后再算 lag。`level` 原样返回有效行。

- [ ] **Step 4: Run test to verify it passes**

Run: `conda run -n web4_vi pytest tests/test_macro_transform.py -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add metrics/macro_transform.py tests/test_macro_transform.py
git commit -m "feat: add macro yoy/mom/diff transforms"
```

---

### Task 4: build_macro_cache

**Files:**
- Create: `metrics/build_macro_cache.py`
- Test: `tests/test_build_macro_cache.py`

**Interfaces:**
- Consumes: `load_macro()`, `read_macro_series`, `apply_transform`, `spread_series`, `load_settings().backfill_years`
- Produces:
  - `rebuild_macro_summary(data_dir: Path) -> dict`
  - `rebuild_macro_indicator(indicator_id: str, data_dir: Path) -> dict | None`（hide_if_empty 且无点 → `None`）
  - `write_macro_summary(data_dir, payload)` / `write_macro_indicator(data_dir, payload)` 用 `write_json_atomic`
  - `rebuild_all_macro_cache(data_dir) -> dict`：写 summary + 每个非 None 详情；删掉不再存在的旧 indicator json（可选：只覆盖写入）

详情 dict 字段：`id, unit, frequency, latest, previous, as_of, source, dates, values, tab, missing`  
`as_of` 为 ISO 日期字符串（`YYYY-MM-DD`）。`source` 取展示序列最后一点对应 raw 的最后 `source`（transform 后继承：在 transform 前把 source forward-fill 到 value 行，或详情里用 raw 最后 source）。

`hide_if_empty`：无有效展示点 → 不进 summary groups，不写详情文件。  
非 hide：无点 → summary 行 `missing: true`，latest/previous/as_of/source 为 null。

利差：先读 `t10y2y`；若空且 `compute_fallback` 有值，对 left/right raw 做 `spread_series` 再 `level`。

截断：只保留 `date >= today - backfill_years` 的点。

groups 顺序：`rates`, `inflation`, `labor`, `growth`；组内按 `macro.json` 中 indicators 顺序。

- [ ] **Step 1: Write the failing test**

```python
# tests/test_build_macro_cache.py
import pandas as pd
from metrics.build_macro_cache import rebuild_macro_summary, rebuild_all_macro_cache
from storage.macro_store import upsert_macro_series

def test_summary_hides_empty_ism_and_shows_missing_other(tmp_path):
    # 10y only
    upsert_macro_series("dgs10", pd.DataFrame({
        "date": pd.date_range("2026-01-01", periods=5, freq="B"),
        "value": [4.0, 4.1, 4.2, 4.15, 4.19],
        "source": ["fred"] * 5,
    }), tmp_path)
    # payems enough for diff
    upsert_macro_series("payems", pd.DataFrame({
        "date": pd.date_range("2025-01-01", periods=14, freq="MS"),
        "value": [150000 + i * 10 for i in range(14)],
        "source": ["fred"] * 14,
    }), tmp_path)
    summary = rebuild_macro_summary(tmp_path)
    by_tab = {g["id"]: g for g in summary["groups"]}
    rate_ids = [i["id"] for i in by_tab["rates"]["indicators"]]
    assert "us_10y" in rate_ids
    us10 = next(i for i in by_tab["rates"]["indicators"] if i["id"] == "us_10y")
    assert us10["missing"] is False
    assert us10["latest"] == 4.19
    growth_ids = [i["id"] for i in by_tab["growth"]["indicators"]]
    assert "ism_mfg" not in growth_ids
    # cpi configured but no parquet -> missing row present
    infl_ids = [i["id"] for i in by_tab["inflation"]["indicators"]]
    assert "cpi_yoy" in infl_ids
    cpi = next(i for i in by_tab["inflation"]["indicators"] if i["id"] == "cpi_yoy")
    assert cpi["missing"] is True
    rebuild_all_macro_cache(tmp_path)
    assert (tmp_path / "cache" / "macro" / "summary.json").exists()
    assert (tmp_path / "cache" / "macro" / "indicators" / "us_10y.json").exists()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_build_macro_cache.py -v`  
Expected: FAIL

- [ ] **Step 3: Implement build_macro_cache**

`generated_at_bj` 用 `Asia/Shanghai` 格式 `%Y-%m-%d %H:%M:%S`（与 `metrics/build_cache.py` 一致）。

- [ ] **Step 4: Run test to verify it passes**

Run: `conda run -n web4_vi pytest tests/test_build_macro_cache.py -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add metrics/build_macro_cache.py tests/test_build_macro_cache.py
git commit -m "feat: build macro summary and indicator cache"
```

---

### Task 5: FRED + Treasury ingest (mocked HTTP)

**Files:**
- Create: `ingest/macro_fred.py`, `ingest/macro_treasury.py`
- Test: `tests/test_macro_fred.py`, `tests/test_macro_treasury.py`

**Interfaces:**
- Produces:
  - `fred_api_key() -> str | None` 读 `WEB4_FRED_API_KEY`
  - `fetch_fred_series(symbol: str, observation_start: str, *, client: httpx.Client | None = None) -> pd.DataFrame`  
    列 `date,value,source`；`source="fred"`；跳过 value `"."`；无 key 时返回空 DataFrame（不发请求）
  - URL: `https://api.stlouisfed.org/fred/series/observations`
  - `fetch_treasury_par_yields(years: list[int], *, real: bool = False, client=...) -> pd.DataFrame`  
    宽表转长：返回可抽 `DGS10`/`DGS2`/`DGS3MO`/`DFII10` 的辅助函数  
  - `extract_treasury_tenor(df_wide_or_long, symbol: str) -> pd.DataFrame`  
    映射：`DGS10→"10 Yr"`, `DGS2→"2 Yr"`, `DGS3MO→"3 Mo"`, `DFII10→"10 Yr"`（real curve）
  - CSV URL 模板：  
    `https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{year}/all?type={type}&field_tdr_date_value={year}&page&_format=csv`  
    `type` = `daily_treasury_yield_curve` 或 `daily_treasury_real_yield_curve`

- [ ] **Step 1: Write failing FRED test**

```python
# tests/test_macro_fred.py
import httpx
from ingest.macro_fred import fetch_fred_series

def test_fred_parses_observations(monkeypatch):
    monkeypatch.setenv("WEB4_FRED_API_KEY", "abc")
    payload = {
        "observations": [
            {"date": "2026-01-02", "value": "4.17"},
            {"date": "2026-01-03", "value": "."},
            {"date": "2026-01-06", "value": "4.19"},
        ]
    }
    def handler(request: httpx.Request) -> httpx.Response:
        assert "api_key=abc" in str(request.url)
        assert "series_id=DGS10" in str(request.url)
        return httpx.Response(200, json=payload)
    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as client:
        df = fetch_fred_series("DGS10", "2020-01-01", client=client)
    assert list(df["value"]) == [4.17, 4.19]
    assert (df["source"] == "fred").all()

def test_fred_no_key_skips(monkeypatch):
    monkeypatch.delenv("WEB4_FRED_API_KEY", raising=False)
    df = fetch_fred_series("DGS10", "2020-01-01")
    assert df.empty
```

- [ ] **Step 2: Run FRED test — expect FAIL**

Run: `conda run -n web4_vi pytest tests/test_macro_fred.py -v`

- [ ] **Step 3: Implement `macro_fred.py`**

用 `httpx.get`，`timeout=30`。非 200 抛 `RuntimeError`。

- [ ] **Step 4: FRED tests PASS**

- [ ] **Step 5: Write Treasury test + implement**

```python
# tests/test_macro_treasury.py
import httpx
from ingest.macro_treasury import fetch_treasury_tenor

CSV = "Date,1 Mo,2 Mo,3 Mo,2 Yr,10 Yr\n01/02/2026,3.7,3.6,3.65,3.47,4.19\n"

def test_treasury_parses_10y(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=CSV)
    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as client:
        df = fetch_treasury_tenor("DGS10", years=[2026], real=False, client=client)
    assert float(df.iloc[0]["value"]) == 4.19
    assert df.iloc[0]["source"] == "treasury"
```

实现时按表头名取列；Date 解析 `%m/%d/%Y`。

- [ ] **Step 6: Treasury tests PASS + commit**

```bash
git add ingest/macro_fred.py ingest/macro_treasury.py tests/test_macro_fred.py tests/test_macro_treasury.py
git commit -m "feat: add FRED and Treasury macro ingest"
```

---

### Task 6: BLS / BEA / Census / Yahoo adapters

**Files:**
- Create: `ingest/macro_bls.py`, `ingest/macro_bea.py`, `ingest/macro_census.py`, `ingest/macro_yahoo.py`
- Test: `tests/test_macro_adapters.py`（合并小测试）

**Interfaces:**
- `fetch_bls_series(series_id: str, start_year: int, end_year: int, *, client=...) -> pd.DataFrame`  
  POST `https://api.bls.gov/publicAPI/v2/timeseries/data/` JSON body；可选 header/key `WEB4_BLS_API_KEY`  
  解析 `data[].year/period/value`；`period` `M01`→月，`M13` 跳过；日用该月 1 日
- `fetch_bea_pce(symbol: str, *, client=...) -> pd.DataFrame`  
  无 `WEB4_BEA_API_KEY` → 空表；有 key 时打 BEA NIPA（实现选稳定 endpoint：`TableName=T20804` 或文档推荐 PCE 价指；**若 BEA 表结构复杂，允许 v1 仅在有 key 的集成测试中 mock 固定 JSON，真实映射写成函数内常量**）。symbol `PCEPI`/`PCEPILFE` 映射到 line code 常量字典；解析失败返回空并 log。
- `fetch_census_retail(symbol: str, *, client=...) -> pd.DataFrame`  
  无可靠简单 REST 时：**允许 v1 stub 返回空 DataFrame**并在 docstring 写明「FRED 主路径已覆盖 RSAFS；Census 后续补」——但函数必须存在且被 orchestrator 调用。更好：用 Census 时间序列 API 若可在 30 分钟内跑通；跑不通就 stub + log，不要阻塞整条计划。
- `fetch_yahoo_tnx(start: str, *,) -> pd.DataFrame`：`yfinance` download `^TNX`，`Close`→value，`source=yahoo`

- [ ] **Step 1: BLS mock test**

```python
def test_bls_parses_monthly(monkeypatch):
    from ingest.macro_bls import fetch_bls_series
    body = {
        "status": "REQUEST_SUCCEEDED",
        "Results": {"series": [{"data": [
            {"year": "2026", "period": "M01", "value": "314.2"},
            {"year": "2026", "period": "M02", "value": "315.0"},
        ]}]},
    }
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=body)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        df = fetch_bls_series("CUSR0000SA0", 2026, 2026, client=client)
    assert len(df) == 2
    assert df.iloc[0]["date"].month == 1
```

- [ ] **Step 2–4: Implement adapters + yahoo（monkeypatch yf）+ tests PASS**

Yahoo 测试：monkeypatch 一个返回带 DatetimeIndex 与 Close 的 DataFrame 的假 download。

- [ ] **Step 5: Commit**

```bash
git add ingest/macro_bls.py ingest/macro_bea.py ingest/macro_census.py ingest/macro_yahoo.py tests/test_macro_adapters.py
git commit -m "feat: add BLS BEA Census Yahoo macro adapters"
```

---

### Task 7: macro_orchestrator + job

**Files:**
- Create: `ingest/macro_orchestrator.py`, `jobs/macro_refresh.py`, `api/macro_refresh_service.py`
- Modify: `scripts/sync_to_aliyun.py`（exclude `macro_refresh_status.json`）
- Test: `tests/test_macro_orchestrator.py`

**Interfaces:**
- `fetch_one_raw(series: MacroRawSeries, start: str, data_dir) -> pd.DataFrame`：按 fallbacks 顺序试 provider；成功非空即 upsert 并返回；全失败返回空
- `refresh_all_macro(data_dir: Path, *, ingest: bool | None = None) -> None`  
  `ingest` 默认 `api.auth.ingest_enabled()`；True 时拉数；始终 `rebuild_all_macro_cache`；成功后 `maybe_auto_sync(data_dir)`（尊重现有 AUTO_SYNC=0）
- `api/macro_refresh_service.py`：复制 `refresh_service` 的 status 读写模式，路径改为 `cache/macro_refresh_status.json`；`run_macro_refresh(data_dir)` / `run_macro_rebuild(data_dir)`；progress.total = raw_series 数量
- `jobs/macro_refresh.py`：`main()` 调 `refresh_all_macro`，logging basicConfig
- sync：在 `iter_sync_relpaths` 排除 `path.name == "macro_refresh_status.json"`

Provider 分发：

```python
if provider == "fred":
    df = fetch_fred_series(symbol, start, client=client)
elif provider == "treasury":
    df = fetch_treasury_tenor(symbol, years=..., real=symbol.startswith("DFII"), client=client)
elif provider == "bls":
    ...
elif provider == "bea":
    ...
elif provider == "census":
    ...
elif provider == "yahoo":
    df = fetch_yahoo_tnx(start)
else:
    df = empty
```

- [ ] **Step 1: Orchestrator test with fake fetchers**

```python
def test_orchestrator_fallback_and_cache(tmp_path, monkeypatch):
    from ingest import macro_orchestrator as orch
    calls = []
    def fake_fred(symbol, start, client=None):
        calls.append(("fred", symbol))
        return pd.DataFrame()  # fail
    def fake_treasury(symbol, years, real=False, client=None):
        calls.append(("treasury", symbol))
        return pd.DataFrame({
            "date": pd.to_datetime(["2026-01-02"]),
            "value": [4.2],
            "source": ["treasury"],
        })
    monkeypatch.setattr(orch, "fetch_fred_series", fake_fred)
    monkeypatch.setattr(orch, "fetch_treasury_tenor", fake_treasury)
    monkeypatch.setattr(orch, "fetch_bls_series", lambda *a, **k: pd.DataFrame())
    monkeypatch.setattr(orch, "fetch_bea_pce", lambda *a, **k: pd.DataFrame())
    monkeypatch.setattr(orch, "fetch_census_retail", lambda *a, **k: pd.DataFrame())
    monkeypatch.setattr(orch, "fetch_yahoo_tnx", lambda *a, **k: pd.DataFrame())
    monkeypatch.setenv("WEB4_FRED_API_KEY", "x")
    monkeypatch.setattr("api.auth.ingest_enabled", lambda: True)
    monkeypatch.setattr("scripts.sync_to_aliyun.maybe_auto_sync", lambda *a, **k: None)
    orch.refresh_all_macro(tmp_path, ingest=True)
    assert ("fred", "DGS10") in calls
    assert ("treasury", "DGS10") in calls
    assert (tmp_path / "cache" / "macro" / "summary.json").exists()
```

- [ ] **Step 2–4: Implement + PASS**

- [ ] **Step 5: Commit**

```bash
git add ingest/macro_orchestrator.py jobs/macro_refresh.py api/macro_refresh_service.py scripts/sync_to_aliyun.py tests/test_macro_orchestrator.py
git commit -m "feat: wire macro orchestrator refresh job and sync exclude"
```

---

### Task 8: Macro API routes

**Files:**
- Create: `api/macro_routes.py`
- Modify: `api/schemas.py`, `api/main.py`
- Test: `tests/test_macro_api.py`

**Interfaces:**
- Schemas: `MacroIndicatorRow`, `MacroGroup`, `MacroSummaryResponse`, `MacroIndicatorDetailResponse`（字段对齐 spec JSON）
- Router `prefix="/api/macro"`：
  - `GET /summary` → 读 `cache/macro/summary.json`，无文件 503
  - `GET /indicators/{indicator_id}` → 读详情 json，无则 404
  - `GET /refresh/status`
  - `POST /refresh` admin，锁 `data_dir / ".macro_refresh.lock"`，后台 `run_macro_refresh` 或 rebuild
- `main.py`: `app.include_router(macro_router)` **在** `StaticFiles` mount **之前**

- [ ] **Step 1: Write API tests**

```python
# tests/test_macro_api.py
from api.main import create_app
from fastapi.testclient import TestClient
from metrics.build_macro_cache import rebuild_all_macro_cache
from storage.macro_store import upsert_macro_series
# seed dgs10 like Task 4, rebuild_all_macro_cache
# GET /api/macro/summary 200
# GET /api/macro/indicators/us_10y 200 has dates
# GET /api/macro/indicators/nope 404
# POST /api/macro/refresh without auth 401/403
# POST with admin 202；monkeypatch run_macro_refresh
```

- [ ] **Step 2–4: Implement + PASS**

确认 `GET /api/summary` 回归仍绿：`conda run -n web4_vi pytest tests/test_api_routes.py tests/test_macro_api.py -v`

- [ ] **Step 5: Commit**

```bash
git add api/macro_routes.py api/schemas.py api/main.py tests/test_macro_api.py
git commit -m "feat: add macro read API and admin refresh"
```

---

### Task 9: i18n keys（五语种）

**Files:**
- Modify: `web/i18n/zh-CN.json`, `zh-TW.json`, `en.json`, `ja.json`, `ko.json`
- Test: existing `tests/test_i18n.py`（键对齐自动覆盖）

**Keys to add（zh-CN 文案如下，其它语言等价翻译）：**

```json
"tabs": {
  "risk": "情绪与风险偏好",
  "rates": "利率与流动性",
  "inflation": "通胀",
  "labor": "就业",
  "growth": "增长"
},
"macro": {
  "colName": "指标",
  "colLatest": "最新值",
  "colPrevious": "前值",
  "colAsOf": "数据期",
  "empty": "尚无宏观数据",
  "missing": "资料不可用",
  "back": "返回",
  "cacheGenerated": "宏观快取（北京時間）{time}",
  "loading": "載入中…",
  "indicators": {
    "us_10y": "10年期美債收益率",
    "us_10y2y": "10Y-2Y利差",
    "us_10y3m": "10Y-3M利差",
    "us_tips_10y": "10年期TIPS實際收益率",
    "cpi_yoy": "CPI同比",
    "cpi_mom": "CPI環比",
    "cpi_core_yoy": "核心CPI同比",
    "cpi_core_mom": "核心CPI環比",
    "pce_yoy": "PCE同比",
    "pce_mom": "PCE環比",
    "pce_core_yoy": "核心PCE同比",
    "pce_core_mom": "核心PCE環比",
    "ppi_yoy": "PPI同比",
    "ppi_mom": "PPI環比",
    "nfp_change": "非農就業變動",
    "unemployment": "失業率",
    "claims": "初請失業金人數",
    "retail_mom": "零售銷售月率",
    "ism_mfg": "ISM製造業PMI",
    "ism_services": "ISM服務業PMI"
  }
},
"refresh": {
  "macro": "刷新宏观"
}
```

注意：zh-CN 用简体；上面混了繁体示例时，**zh-CN 必须简体**（刷新宏观、数据期、非农…），zh-TW 用繁体。en/ja/ko 各自翻译。`refresh.macro` 并入现有 `refresh` 对象，不要覆盖其它键。

- [ ] **Step 1: Add keys to all five files**
- [ ] **Step 2: Run `conda run -n web4_vi pytest tests/test_i18n.py -v`** Expected: PASS
- [ ] **Step 3: Commit**

```bash
git add web/i18n/*.json
git commit -m "feat: add macro tab i18n keys"
```

---

### Task 10: Frontend tabs + macro table + detail

**Files:**
- Modify: `web/index.html`, `web/app.js`, `web/styles.css`

**Interfaces / 行为：**
- `index.html`：`<div class="regime-bar">` 后、`<main id="app">` 前插入 `<nav id="board-tabs" class="board-tabs" aria-label="Sections"></nav>`
- `parseHash()`：
  - `m/:id` → `{view:"market", id}`
  - `macro/i/:id` → `{view:"macro-detail", id}`
  - `macro/:tab` where tab in rates|inflation|labor|growth → `{view:"macro", tab}`
  - else → `{view:"home"}`（risk）
- `renderTabs(route)`：五个按钮，href `#/`、`#/macro/rates` 等；当前加 class `active`
- 管理员：`view` 为 macro/macro-detail 时显示 `#refresh-macro-btn`（在 `index.html` header-actions 增加按钮，默认 `hidden`）；点击 `startMacroRefresh()`，轮询 `/api/macro/refresh/status`，**独立**于行情 refresh 状态变量（`macroRefreshPollTimer`）
- `macroSummaryCache`；进宏观 tab 时 `GET /api/macro/summary`（503 → empty 文案）
- `renderMacroTable(tab)`：table；点行 `location.hash = #/macro/i/{id}`
- `renderMacroDetail()`：返回 `#/macro/{tab}`；数字；ECharts 单折线；range 按钮按日历截断（`cutoff = endDate - months/years`）
- Regime 条逻辑不变；宏观 tab 可在 cache-time 旁或表上方显示 `macro.cacheGenerated`
- CSS：`.board-tabs` 横排、可横滑；`.macro-table` 沿用现有 table 字体；选中 tab 用现有强调色

- [ ] **Step 1: HTML nav + refresh-macro button**
- [ ] **Step 2: JS routing + table + detail + macro refresh poll**
- [ ] **Step 3: CSS**
- [ ] **Step 4: Manual smoke**（有 cache 时）打开 `#/`、`#/macro/rates`、点进详情、管理员刷新宏观
- [ ] **Step 5: Commit**

```bash
git add web/index.html web/app.js web/styles.css
git commit -m "feat: add macro tabs table and detail views"
```

---

### Task 11: README + full pytest

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Document**
  - `WEB4_FRED_API_KEY`（推荐）及可选 BLS/BEA/Census
  - `conda run -n web4_vi python -m jobs.macro_refresh`
  - 五个 tab 与默认波动率
  - 宏观刷新与行情刷新分离
- [ ] **Step 2: Full test**

Run: `conda run -n web4_vi pytest -v`  
Expected: 全绿

- [ ] **Step 3: Commit**

```bash
git add README.md
git commit -m "docs: document macro tabs and FRED key"
```

---

## Spec coverage checklist（作者自检）

| Spec 项 | Task |
|---|---|
| 五 tab，默认 risk | 10 |
| 表：最新/前值/数据期 | 4, 9, 10 |
| 轻量折线详情 | 10 |
| 指标清单与口径 | 1, 3, 4 |
| FRED + 兜底链 | 5, 6, 7 |
| 禁止金十/冒充 PMI | 1（空 fallback）, 7 |
| ISM 隐藏 | 4 |
| 独立锁/status/job | 7, 8 |
| 刷新全部不刷宏观 | 8, 10 |
| API | 8 |
| sync 排除 status | 7 |
| i18n | 9 |
| 测试 mock 外网 | 5–8 |

## Placeholder scan

无 TBD；Census 允许 stub 已写明条件；BEA 允许 mock 映射已写明。

---

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-08-20-web4-board-macro-tabs.md`.

**Two execution options:**

1. **Subagent-Driven（推荐）** — 每任务派一个新子代理，任务间审查，迭代快  
2. **Inline Execution** — 本会话按 executing-plans 批量执行，设检查点  

选哪一种？
