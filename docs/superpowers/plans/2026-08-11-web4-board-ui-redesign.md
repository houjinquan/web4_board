# Web4 Board UI Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把 web4_board 做成暖纸白双页看板：首页按美/亚太入口，详情页对齐 ETF Monitor（仪表盘 + 多区间统计 + 七档分段图窗 + 两张真日 K），并支持五语切换。

**Architecture:** 刷新任务把 OHLC、`stats_by_window`、`regime`/`market_regime` code 写入 JSON cache；FastAPI 只读透出并设 `Cache-Control: no-store`。前端仍是 `web/` 静态页 + hash 路由 + ECharts；文案全部来自 `web/i18n/*.json`，数值 API 不按语言分叉。

**Tech Stack:** Python 3.11（conda `web4_vi`）、pandas、pyarrow、FastAPI、pytest、vanilla HTML/CSS/JS、ECharts 5。

## Global Constraints

- 规格真源：`docs/superpowers/specs/2026-08-10-web4-board-ui-redesign-design.md`（rev.2）
- 数据管线/调度规格：`docs/superpowers/specs/2026-08-10-web4-board-design.md`（调度与 Basic 不变）
- **仅**使用 conda 环境 `web4_vi`：`conda run -n web4_vi …`
- 不改 7 个市场 id、不改 asia/us 刷新频率、不引入前端框架
- HTTP 路径不得打外部行情；测试默认不访问外网
- `underlying_return` / `underlying_return_1m` 一律百分点 float（`12.4` = +12.4%）
- 图窗 `range ∈ {1M,3M,6M,1Y,3Y,5Y,10Y}`；统计窗 `10Y,5Y,3Y,1Y,6M,3M,1M`
- 语言：`zh-CN` `zh-TW` `en` `ja` `ko`；localStorage 键 `web4_board_lang`
- Parquet 必填列仍是 `date, underlying_close, vol_close, source`；OHLC 列为可选
- 提交信息用 `git commit -m "…"`（Windows PowerShell，不要用 bash heredoc）

---

## File Structure

```
web4_board/
  config/
    settings.json              # + stats_windows, 6M/10Y trading days
    __init__.py                # Settings.stats_windows
  storage/
    parquet_store.py           # 可选 OHLC 列合并
  ingest/
    yahoo.py                   # 拉 OHLC
    akshare_cn.py              # ETF 开高低收（有则写）
  metrics/
    regime.py                  # build_regime_payload + 保留中文 text
    market_regime.py           # vol_zone + vol_5d
    window_stats.py            # stats_by_window
    series.py                  # 新 range + OHLC 块
    build_cache.py             # 写入新字段
  api/
    schemas.py / routes.py / main.py
  web/
    index.html / styles.css / app.js
    i18n/{zh-CN,zh-TW,en,ja,ko}.json
  tests/
    test_config.py
    test_regime.py
    test_market_regime.py      # 新建
    test_window_stats.py       # 新建
    test_parquet_store.py
    test_yahoo_ingest.py
    test_akshare_ingest.py
    test_series.py
    test_build_cache.py
    test_api_routes.py
    test_i18n.py               # 新建
```

---

### Task 1: Settings — 统计窗与 6M/10Y 图窗

**Files:**
- Modify: `config/settings.json`
- Modify: `config/__init__.py`
- Modify: `tests/test_config.py`

**Interfaces:**
- Consumes: 现有 `load_settings() -> Settings`
- Produces: `Settings.stats_windows: dict[str, dict[str, int]]`；`range_trading_days` 含 `6M: 126`、`10Y: 2520`

- [ ] **Step 1: Write the failing test**

在 `tests/test_config.py` 追加：

```python
def test_stats_windows_and_extended_ranges():
    s = load_settings()
    assert s.range_trading_days["6M"] == 126
    assert s.range_trading_days["10Y"] == 2520
    assert list(s.stats_windows) == ["10Y", "5Y", "3Y", "1Y", "6M", "3M", "1M"]
    assert s.stats_windows["10Y"] == {"years": 10}
    assert s.stats_windows["6M"] == {"months": 6}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_config.py::test_stats_windows_and_extended_ranges -v`

Expected: FAIL（`Settings` 无 `stats_windows` 或 range 缺键）

- [ ] **Step 3: Update settings.json**

在 `range_trading_days` 增加 `"6M": 126, "10Y": 2520`（保留原有 1M/3M/1Y/3Y/5Y）。文件末尾增加：

```json
  "stats_windows": {
    "10Y": {"years": 10},
    "5Y": {"years": 5},
    "3Y": {"years": 3},
    "1Y": {"years": 1},
    "6M": {"months": 6},
    "3M": {"months": 3},
    "1M": {"months": 1}
  }
```

JSON 注意逗号合法。

- [ ] **Step 4: Load `stats_windows` on Settings**

`Settings` 增加字段 `stats_windows: dict[str, dict[str, int]]`。`load_settings()` 增加 `stats_windows=raw["stats_windows"]`。

- [ ] **Step 5: Run tests**

Run: `conda run -n web4_vi pytest tests/test_config.py -v`

Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add config/settings.json config/__init__.py tests/test_config.py
git commit -m "feat: add stats windows and 6M/10Y chart ranges"
```

---

### Task 2: Regime payload（code + extras + 简中 text）

**Files:**
- Modify: `metrics/regime.py`
- Modify: `tests/test_regime.py`

**Interfaces:**
- Consumes: 现有分位规则（low≤30、high≥70；CN/US 均差 ≥15）
- Produces:
  - `build_regime_payload(cards: list[dict], settings: Settings) -> dict`  
    形如 `{"code": "low_vol"|"high_panic"|"divergent"|"no_data", "extras": list[str], "params": dict, "text": str}`
  - `extras` 仅可能含 `"cn_higher_than_us"` 或 `"us_higher_than_cn"`
  - `build_regime_summary(...)` 改为 `return build_regime_payload(... )["text"]`（旧测试继续过）

- [ ] **Step 1: Write the failing tests**

替换/扩展 `tests/test_regime.py`：

```python
from config import load_settings
from metrics.regime import build_regime_payload, build_regime_summary


def test_regime_low_vol_majority():
    cards = [
        {"id": "us_spx_vix", "vol_percentile": 25, "stale": False},
        {"id": "us_ndx_vxn", "vol_percentile": 28, "stale": False},
    ]
    text = build_regime_summary(cards, load_settings())
    assert "偏低" in text or "低" in text


def test_regime_payload_codes_and_extras():
    settings = load_settings()
    low = [
        {"id": "us_spx_vix", "vol_percentile": 20, "stale": False},
        {"id": "us_ndx_vxn", "vol_percentile": 22, "stale": False},
        {"id": "cn_50etf_qvix", "vol_percentile": 50, "stale": False},
        {"id": "cn_300etf_qvix", "vol_percentile": 52, "stale": False},
    ]
    payload = build_regime_payload(low, settings)
    assert payload["code"] == "low_vol"
    assert "us_higher_than_cn" not in payload["extras"]
    assert "cn_higher_than_us" in payload["extras"]
    assert payload["params"]["cn_avg"] is not None

    empty = build_regime_payload([], settings)
    assert empty["code"] == "no_data"
    assert empty["extras"] == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_regime.py::test_regime_payload_codes_and_extras -v`

Expected: FAIL（`build_regime_payload` 未定义）

- [ ] **Step 3: Implement `build_regime_payload`**

把现有 `build_regime_summary` 逻辑抽到 payload：先算 `low_n`/`high_n`/`cn_avg`/`us_avg`，再定 `code`，再定 `extras`，最后用现有中文句生成 `text`。`build_regime_summary` 只返回 `text`。

`params` 固定键：`low_n`, `high_n`, `cn_avg`, `us_avg`（无样本时 avg 为 `None`）。

- [ ] **Step 4: Run tests**

Run: `conda run -n web4_vi pytest tests/test_regime.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add metrics/regime.py tests/test_regime.py
git commit -m "feat: expose regime codes for frontend i18n"
```

---

### Task 3: `market_regime` 与 `stats_by_window`

**Files:**
- Create: `metrics/market_regime.py`
- Create: `metrics/window_stats.py`
- Create: `tests/test_market_regime.py`
- Create: `tests/test_window_stats.py`

**Interfaces:**
- Consumes: `Settings.regime`、`Settings.stats_windows`、`expanding_percentile` 不用于窗内分位（窗内直接 rank）
- Produces:
  - `classify_market_regime(vol_percentile: float, vol_change_5d: float, settings: Settings) -> dict`  
    `{"vol_zone": "low"|"mid"|"high", "vol_5d": "up"|"down"|"flat"}`  
    zone：`<= low_percentile` → low；`>= high_percentile` → high；否则 mid。  
    5d：`>= 0.5` → up；`<= -0.5` → down；否则 flat。
  - `build_stats_by_window(bars: pd.DataFrame, vol_last: float, settings: Settings) -> dict[str, dict]`  
    每窗：`vol_percentile, vol_mean, vol_min, vol_max, underlying_return, actual_span, truncated`

- [ ] **Step 1: Write failing tests**

`tests/test_market_regime.py`：

```python
from config import load_settings
from metrics.market_regime import classify_market_regime


def test_classify_market_regime_zones():
    s = load_settings()
    assert classify_market_regime(10.0, -1.2, s) == {"vol_zone": "low", "vol_5d": "down"}
    assert classify_market_regime(80.0, 0.8, s) == {"vol_zone": "high", "vol_5d": "up"}
    assert classify_market_regime(50.0, 0.1, s) == {"vol_zone": "mid", "vol_5d": "flat"}
```

`tests/test_window_stats.py`：

```python
import pandas as pd
from config import load_settings
from metrics.window_stats import build_stats_by_window


def _bars(n, start="2020-01-01"):
    return pd.DataFrame(
        {
            "date": pd.date_range(start, periods=n, freq="B"),
            "underlying_close": [100.0 + i for i in range(n)],
            "vol_close": [10.0 + (i % 5) for i in range(n)],
            "source": ["t"] * n,
        }
    )


def test_stats_windows_keys_and_return_unit():
    bars = _bars(80)
    out = build_stats_by_window(bars, float(bars["vol_close"].iloc[-1]), load_settings())
    assert list(out) == ["10Y", "5Y", "3Y", "1Y", "6M", "3M", "1M"]
    one_m = out["1M"]
    assert one_m["truncated"] is False
    first = float(bars["underlying_close"].iloc[-22])
    last = float(bars["underlying_close"].iloc[-1])
    assert abs(one_m["underlying_return"] - (last / first - 1.0) * 100.0) < 1e-6


def test_short_sample_marked_truncated():
    bars = _bars(15, start="2026-07-01")
    out = build_stats_by_window(bars, float(bars["vol_close"].iloc[-1]), load_settings())
    assert out["10Y"]["truncated"] is True
    assert out["10Y"]["actual_span"] < 1.0
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi pytest tests/test_market_regime.py tests/test_window_stats.py -v`

Expected: FAIL（模块不存在）

- [ ] **Step 3: Implement the two modules**

`metrics/market_regime.py`：按 Interfaces 阈值实现。

`metrics/window_stats.py` 要点：

```python
def build_stats_by_window(bars, vol_last, settings):
    df = bars.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date")
    last_date = df["date"].iloc[-1]
    out = {}
    for key, spec in settings.stats_windows.items():
        kwargs = {k: v for k, v in spec.items() if k in ("years", "months", "days")}
        cutoff = last_date - pd.DateOffset(**kwargs)
        window = df[df["date"] >= cutoff]
        if window.empty:
            window = df
        truncated = bool(window["date"].iloc[0] > cutoff)
        vol = window["vol_close"].astype(float)
        u0 = float(window["underlying_close"].iloc[0])
        u1 = float(window["underlying_close"].iloc[-1])
        span = (window["date"].iloc[-1] - window["date"].iloc[0]).days / 365.25
        out[key] = {
            "vol_percentile": float((vol <= vol_last).sum() / len(vol) * 100.0),
            "vol_mean": float(vol.mean()),
            "vol_min": float(vol.min()),
            "vol_max": float(vol.max()),
            "underlying_return": float((u1 / u0 - 1.0) * 100.0) if u0 else 0.0,
            "actual_span": float(span),
            "truncated": truncated,
        }
    return out
```

`1M` 日历约 1 个月；测试用 80 根工作日，`iloc[-22]` 只用于近似断言——若日历 1M 窗口根数不是 22，改为用 `window` 自身首尾价断言，不要写死 22：

```python
# 更稳的 1M 断言：用函数结果自洽，并单独构造「刚好 1 个月」的序列
assert one_m["underlying_return"] == pytest.approx(
    (float(bars["underlying_close"].iloc[-1]) / float(
        bars.loc[bars["date"] >= bars["date"].iloc[-1] - pd.DateOffset(months=1), "underlying_close"].iloc[0]
    ) - 1.0) * 100.0
)
```

把 `test_stats_windows_keys_and_return_unit` 改成上面这版（Step 1 写测试时就用这版，避免 flaky）。

- [ ] **Step 4: Run tests**

Run: `conda run -n web4_vi pytest tests/test_market_regime.py tests/test_window_stats.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add metrics/market_regime.py metrics/window_stats.py tests/test_market_regime.py tests/test_window_stats.py
git commit -m "feat: add market regime codes and window stats"
```

---

### Task 4: Parquet 可选 OHLC 列

**Files:**
- Modify: `storage/parquet_store.py`
- Modify: `tests/test_parquet_store.py`

**Interfaces:**
- Consumes: 现有 `REQUIRED_COLUMNS = ("date", "underlying_close", "vol_close", "source")`
- Produces: `OPTIONAL_OHLC = ("underlying_open","underlying_high","underlying_low","vol_open","vol_high","vol_low")`；`upsert_bars` 合并时补齐缺失列为 NA，保留已有 OHLC

- [ ] **Step 1: Write the failing test**

追加到 `tests/test_parquet_store.py`：

```python
def test_upsert_keeps_optional_ohlc(tmp_path):
    first = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-08-08"]),
            "underlying_close": [100.0],
            "vol_close": [20.0],
            "source": ["yahoo"],
        }
    )
    upsert_bars("us_spx_vix", first, tmp_path)
    second = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-08-09"]),
            "underlying_close": [101.0],
            "underlying_open": [100.5],
            "underlying_high": [102.0],
            "underlying_low": [99.5],
            "vol_close": [21.0],
            "vol_open": [20.5],
            "vol_high": [21.5],
            "vol_low": [20.0],
            "source": ["yahoo"],
        }
    )
    upsert_bars("us_spx_vix", second, tmp_path)
    out = read_bars("us_spx_vix", tmp_path)
    assert len(out) == 2
    row = out.loc[out["date"] == pd.Timestamp("2026-08-09")].iloc[0]
    assert row["underlying_open"] == 100.5
    assert pd.isna(out.loc[out["date"] == pd.Timestamp("2026-08-08"), "underlying_open"].iloc[0])
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_parquet_store.py::test_upsert_keeps_optional_ohlc -v`

Expected: FAIL（缺列 KeyError 或未保留）

- [ ] **Step 3: Implement column alignment**

```python
OPTIONAL_OHLC = (
    "underlying_open",
    "underlying_high",
    "underlying_low",
    "vol_open",
    "vol_high",
    "vol_low",
)

def _ensure_ohlc(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for col in OPTIONAL_OHLC:
        if col not in out.columns:
            out[col] = pd.NA
    return out
```

`upsert_bars` 在校验 `REQUIRED_COLUMNS` 之后对 `incoming` 与 `existing` 都调用 `_ensure_ohlc`，再 concat / drop_duplicates。

- [ ] **Step 4: Run tests**

Run: `conda run -n web4_vi pytest tests/test_parquet_store.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add storage/parquet_store.py tests/test_parquet_store.py
git commit -m "feat: persist optional OHLC columns in parquet"
```

---

### Task 5: Ingest 写入 OHLC（Yahoo / AKShare）

**Files:**
- Modify: `ingest/yahoo.py`
- Modify: `ingest/akshare_cn.py`
- Modify: `tests/test_yahoo_ingest.py`
- Modify: `tests/test_akshare_ingest.py`

**Interfaces:**
- Consumes: `yf.download` 的 Open/High/Low/Close；AKShare ETF 的 开盘/最高/最低/收盘
- Produces: `IngestResult.bars` 在源提供时含 `underlying_*` / `vol_*` OHLC；仅有收盘时不造假 K

- [ ] **Step 1: Write failing tests**

扩展 `tests/test_yahoo_ingest.py`：

```python
def test_fetch_yahoo_pair_includes_ohlc(monkeypatch):
    def fake_download(tickers, start, end, progress=False, auto_adjust=False):
        idx = pd.date_range("2026-08-01", periods=2, freq="B")
        return pd.DataFrame(
            {
                ("Open", tickers): [100.0, 101.0],
                ("High", tickers): [101.0, 103.0],
                ("Low", tickers): [99.0, 100.5],
                ("Close", tickers): [100.5, 102.0],
            },
            index=idx,
        )

    monkeypatch.setattr("ingest.yahoo.yf.download", fake_download)
    result = fetch_yahoo_pair("^GSPC", "^VIX", start="2026-08-01")
    assert result.ok
    assert result.bars.iloc[-1]["underlying_high"] == 103.0
    assert result.bars.iloc[-1]["vol_low"] == 100.5
```

扩展 `tests/test_akshare_ingest.py` 的 `fake_etf` 增加 `开盘/最高/最低`，断言 `underlying_open` 存在；`fake_qvix` 仍只有 `close`，断言结果**没有**完整 `vol_open` 或值为 NA。

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi pytest tests/test_yahoo_ingest.py::test_fetch_yahoo_pair_includes_ohlc tests/test_akshare_ingest.py -v`

Expected: FAIL（无 OHLC 列）

- [ ] **Step 3: Yahoo OHLC helper**

在 `ingest/yahoo.py` 增加 `_normalize_yahoo_ohlc(raw, symbol) -> pd.DataFrame`，列名为 `open/high/low/close`（缺的列不 invent）。`fetch_yahoo_series` 仍返回 close `Series`（给 fallback 用）。`fetch_yahoo_pair` 用两次 OHLC frame，按 date 对齐后重命名为 `underlying_*` / `vol_*`。

MultiIndex 取列：优先 `(Open, symbol)` 等；若 `tickers` 参数就是 symbol 字符串（测试如此），用该 symbol。真实 `yf.download(symbol)` 单标的时 columns 可能是单层 `Open/High/Low/Close`，两种都要处理。

保留原 `test_fetch_yahoo_pair_merged`：fake 只有 Close 时仍 `ok`，只是没有 OHLC 列或列为 NA。

- [ ] **Step 4: AKShare ETF OHLC**

`_fetch_etf_*` 归一化后若存在 `开盘/最高/最低` 或 `open/high/low`，写入 `underlying_open/high/low`。QVIX 通常只有 close：只写 `vol_close`。

- [ ] **Step 5: Run ingest tests**

Run: `conda run -n web4_vi pytest tests/test_yahoo_ingest.py tests/test_akshare_ingest.py tests/test_vol_indices.py -v`

Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add ingest/yahoo.py ingest/akshare_cn.py tests/test_yahoo_ingest.py tests/test_akshare_ingest.py
git commit -m "feat: ingest daily OHLC when the source provides it"
```

---

### Task 6: Series payload 带 OHLC 与新 range

**Files:**
- Modify: `metrics/series.py`
- Modify: `tests/test_series.py`

**Interfaces:**
- Consumes: `bars` 可选 OHLC 列；`settings.range_trading_days`（现含 6M/10Y）
- Produces: `build_series_payload` 额外键：
  - `underlying_ohlc`: `{open, high, low, close}` 与 `dates` 等长
  - `vol_ohlc`: 同上
  - `underlying_ohlc_available`: 该窗内 open/high/low/close 皆无 NA 的比例 ≥ 80% 且四列都存在则为 True
  - `vol_ohlc_available`: 同上

可用判定写成：

```python
def _ohlc_available(df, prefix: str) -> bool:
    cols = [f"{prefix}_open", f"{prefix}_high", f"{prefix}_low", f"{prefix}_close"]
    if any(c not in df.columns for c in cols):
        return False
    block = df[cols]
    return float(block.notna().all(axis=1).mean()) >= 0.8
```

`close` 数组始终来自 `underlying_close` / `vol_close`。缺 open 时对应数组填 `None`。

- [ ] **Step 1: Write failing tests**

```python
def test_series_ohlc_available_flag():
    bars = pd.DataFrame(
        {
            "date": pd.date_range("2026-05-01", periods=10, freq="B"),
            "underlying_open": [100] * 10,
            "underlying_high": [102] * 10,
            "underlying_low": [99] * 10,
            "underlying_close": [101] * 10,
            "vol_close": [20] * 10,
            "source": ["t"] * 10,
        }
    )
    payload = build_series_payload(bars, "1M", load_settings())
    assert payload["underlying_ohlc_available"] is True
    assert payload["vol_ohlc_available"] is False
    assert payload["underlying_ohlc"]["close"][0] == 101.0
    assert payload["vol_ohlc"]["open"][0] is None


def test_series_accepts_6m_and_10y():
    bars = pd.DataFrame(
        {
            "date": pd.date_range("2016-01-01", periods=2600, freq="B"),
            "underlying_close": range(2600),
            "vol_close": [15.0] * 2600,
            "source": ["t"] * 2600,
        }
    )
    s = load_settings()
    p6 = build_series_payload(bars, "6M", s)
    p10 = build_series_payload(bars, "10Y", s)
    assert len(p6["dates"]) == s.range_trading_days["6M"]
    assert len(p10["dates"]) == s.range_trading_days["10Y"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi pytest tests/test_series.py -v`

Expected: FAIL（缺新键）

- [ ] **Step 3: Extend `build_series_payload`**

在现有 return dict 上增加 OHLC 块。空 window 时返回空数组 + `available=False`。

- [ ] **Step 4: Run tests**

Run: `conda run -n web4_vi pytest tests/test_series.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add metrics/series.py tests/test_series.py
git commit -m "feat: include OHLC blocks and 6M/10Y in series payload"
```

---

### Task 7: Cache + API 契约

**Files:**
- Modify: `metrics/build_cache.py`
- Modify: `api/schemas.py`
- Modify: `api/routes.py`
- Modify: `api/main.py`
- Modify: `tests/test_build_cache.py`
- Modify: `tests/test_api_routes.py`

**Interfaces:**
- Consumes: Task 2–6 的函数
- Produces:
  - `rebuild_market_cache` 增加 `underlying_return_1m`, `market_regime`, `stats_by_window`；`series_by_range` 含 6M/10Y
  - `rebuild_summary` 的每个 market 含 `job_group`；顶层含 `regime` 对象；保留 `regime_text`
  - `GET /api/markets/{id}` 透出新字段
  - `GET /api/markets/{id}/series` 增加 `source`, `as_of`, OHLC 块；接受 `6M`/`10Y`
  - 所有 `/api/*` 响应头 `Cache-Control: no-store`

`underlying_return_1m` = `stats_by_window["1M"]["underlying_return"]`。

`job_group`：`next(m.job_group for m in load_markets() if m.id == card["id"])`，cache 缺失时用 `get_market`。

旧 cache 缺字段时 schema 用默认值，API 不得 500。

- [ ] **Step 1: Write failing tests**

扩展 `tests/test_build_cache.py`：

```python
    for k in [
        "vol_last",
        "vol_change_5d",
        "vol_percentile",
        "divergence",
        "as_of",
        "stale",
        "underlying_return_1m",
        "market_regime",
        "stats_by_window",
    ]:
        assert k in card
    assert set(card["stats_by_window"]) == {"10Y", "5Y", "3Y", "1Y", "6M", "3M", "1M"}
    assert set(card["series_by_range"]) >= {"1M", "3M", "6M", "1Y", "3Y", "5Y", "10Y"}
    assert card["market_regime"]["vol_zone"] in {"low", "mid", "high"}
```

扩展 `tests/test_api_routes.py`：

```python
def test_summary_has_job_group_and_regime(tmp_path, monkeypatch):
    monkeypatch.setenv("WEB4_BOARD_USER", "u")
    monkeypatch.setenv("WEB4_BOARD_PASSWORD", "p")
    _seed(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.get("/api/summary", auth=("u", "p"))
    body = r.json()
    assert r.headers.get("cache-control") == "no-store"
    assert "regime" in body
    assert body["regime"]["code"] in {"no_data", "high_panic", "low_vol", "divergent"}
    assert body["markets"][0]["job_group"] in {"us", "asia"}


def test_series_6m_and_ohlc_fields(tmp_path, monkeypatch):
    monkeypatch.setenv("WEB4_BOARD_USER", "u")
    monkeypatch.setenv("WEB4_BOARD_PASSWORD", "p")
    _seed(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.get("/api/markets/us_spx_vix/series?range=6M", auth=("u", "p"))
    assert r.status_code == 200
    body = r.json()
    assert "source" in body
    assert "as_of" in body
    assert "underlying_ohlc" in body
    assert "vol_ohlc_available" in body


def test_detail_has_stats(tmp_path, monkeypatch):
    monkeypatch.setenv("WEB4_BOARD_USER", "u")
    monkeypatch.setenv("WEB4_BOARD_PASSWORD", "p")
    _seed(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.get("/api/markets/us_spx_vix", auth=("u", "p"))
    body = r.json()
    assert "1M" in body["stats_by_window"]
    assert "vol_zone" in body["market_regime"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi pytest tests/test_build_cache.py tests/test_api_routes.py -v`

Expected: FAIL

- [ ] **Step 3: Wire `rebuild_market_cache` / `rebuild_summary`**

在 `rebuild_market_cache` 成功路径调用 `classify_market_regime`、`build_stats_by_window`，写入字段。空 bars 时给空 `stats_by_window={}`、`market_regime={"vol_zone":"mid","vol_5d":"flat"}`、`underlying_return_1m=None`。

`rebuild_summary`：

```python
from metrics.regime import build_regime_payload
payload = build_regime_payload(cards, settings)
# each card: job_group from load_markets()
return {
    "generated_at_bj": now_bj,
    "regime_text": payload["text"],
    "regime": {
        "code": payload["code"],
        "extras": payload["extras"],
        "params": payload["params"],
    },
    "markets": cards,
}
```

- [ ] **Step 4: Update schemas and routes**

`api/schemas.py` 增加 `RegimeModel`、`MarketRegimeModel`、`WindowStatsModel`、`OhlcBlock`。`SummaryResponse.regime`；`MarketSummaryItem.job_group: str | None = None`；`MarketDetailResponse` 增加可选新字段（默认空）；`SeriesResponse` 增加 `source: str = ""`, `as_of: str | None = None`, OHLC 默认空块。

`routes.py` 的 detail/series 把新字段从 cache 填进 response。series 的 `source`/`as_of` 来自市场 cache 顶层。

`api/main.py`：

```python
@app.middleware("http")
async def no_store_api(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response
```

注意 `create_app` 里注册 middleware，测试用的 `create_app(data_dir=...)` 也要带上。

- [ ] **Step 5: Run tests**

Run: `conda run -n web4_vi pytest tests/test_build_cache.py tests/test_api_routes.py tests/test_regime.py -v`

Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add metrics/build_cache.py api/schemas.py api/routes.py api/main.py tests/test_build_cache.py tests/test_api_routes.py
git commit -m "feat: expose stats, regime codes, and OHLC via API"
```

---

### Task 8: 五语文案包

**Files:**
- Create: `web/i18n/zh-CN.json`
- Create: `web/i18n/zh-TW.json`
- Create: `web/i18n/en.json`
- Create: `web/i18n/ja.json`
- Create: `web/i18n/ko.json`
- Create: `tests/test_i18n.py`

**Interfaces:**
- Consumes: spec §5.2 键集合
- Produces: 五份**同键** JSON；缺键测试失败

- [ ] **Step 1: Write the failing test**

```python
import json
from pathlib import Path

I18N = Path(__file__).resolve().parents[1] / "web" / "i18n"
LANGS = ["zh-CN", "zh-TW", "en", "ja", "ko"]


def _flatten(obj, prefix=""):
    items = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            items.extend(_flatten(v, f"{prefix}.{k}" if prefix else k))
    else:
        items.append(prefix)
    return items


def test_i18n_files_share_keys():
    packs = {
        lang: json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
        for lang in LANGS
    }
    base = set(_flatten(packs["zh-CN"]))
    assert "markets.us_spx_vix" in base
    assert "regime.low_vol" in base
    for lang in LANGS[1:]:
        assert set(_flatten(packs[lang])) == base, lang
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_i18n.py -v`

Expected: FAIL（目录或文件不存在）

- [ ] **Step 3: Write all five JSON files**

键结构必须完全一致（下面以 zh-CN 为准，其余语言翻译同一棵树）：

```json
{
  "meta": { "title": "Web4 全球恐慌指数" },
  "nav": { "back": "返回首页" },
  "home": {
    "cacheGenerated": "缓存生成（北京时间）{time}",
    "groupUs": "美国市场",
    "groupAsia": "亚太市场",
    "percentile": "近10年分位",
    "asOf": "更新日期"
  },
  "detail": {
    "currentVol": "当前波动率",
    "percentile10y": "近10年分位",
    "percentileHint": "分位越高，当前波动率越少见。",
    "change5d": "5日变化（点）",
    "change5dHint": "点数上升代表波动预期升温。",
    "return1m": "近1月涨跌",
    "return1mHint": "以近一个月标的涨跌幅观察走势。",
    "statsTitle": "分区间统计",
    "colWindow": "区间",
    "colPct": "Vol 分位",
    "colMean": "均值",
    "colMin": "最低",
    "colMax": "最高",
    "colRet": "标的涨跌",
    "overlayLabel": "指标",
    "overlayNone": "无",
    "overlayDiv": "背离",
    "chartMain": "波动率与标的走势对比",
    "chartMainHint": "左轴恐慌指数点位；右轴标的相对区间起点涨跌幅。",
    "chartRv": "已实现波动率",
    "chartUnderlyingK": "标的日K",
    "chartVolK": "恐慌指数日K",
    "legendVol": "恐慌指数",
    "legendRet": "标的累计涨跌%",
    "legendRv": "20日已实现波动率%",
    "footnote": "数据来源：{source} · 更新日期：{as_of}",
    "ohlcFallback": "该序列仅有收盘，已降级为折线",
    "disclaimer": "个人研究，不构成投资建议。",
    "errorMissing": "市场数据不可用，请返回首页。",
    "loading": "加载中…"
  },
  "range": {
    "1M": "1月", "3M": "3月", "6M": "6月", "1Y": "1年",
    "3Y": "3年", "5Y": "5年", "10Y": "10年"
  },
  "statsWindow": {
    "10Y": "10年", "5Y": "5年", "3Y": "3年", "1Y": "1年",
    "6M": "6月", "3M": "3月", "1M": "1月"
  },
  "markets": {
    "us_spx_vix": "标普500 / VIX",
    "us_ndx_vxn": "纳斯达克100 / VXN",
    "jp_n225_jniv": "日经225 / JNIV",
    "hk_hsi_vhsi": "恒生指数 / VHSI",
    "hk_hscei_vhscei": "国企指数 / VHSCEI",
    "cn_50etf_qvix": "50ETF / 50ETF QVIX",
    "cn_300etf_qvix": "300ETF / 300ETF QVIX"
  },
  "regime": {
    "no_data": "暂无有效市场数据，请等待刷新任务完成。",
    "high_panic": "全球波动率整体偏高，短期恐慌情绪升温。",
    "low_vol": "全球波动率整体偏低，风险偏好相对平稳。",
    "divergent": "全球波动率分化，各市场恐慌程度不一致。",
    "cn_higher_than_us": "A股 QVIX 分位明显高于美股 VIX/VXN。",
    "us_higher_than_cn": "美股波动率分位高于 A 股 QVIX。"
  },
  "marketRegime": {
    "vol_zone.low": "当前波动率处于低位区间。",
    "vol_zone.mid": "当前波动率处于历史中位附近。",
    "vol_zone.high": "当前波动率处于高位区间。",
    "vol_5d.up": "近5日恐慌指数上行。",
    "vol_5d.down": "近5日恐慌指数回落。",
    "vol_5d.flat": "近5日恐慌指数变化有限。"
  },
  "divergence": {
    "none": "",
    "down_no_panic": "标的下跌但恐慌指数未显著升温（下跌未显著恐慌）",
    "flat_but_panic": "标的变化有限但恐慌指数偏高（无跌却恐慌）"
  }
}
```

`zh-TW` / `en` / `ja` / `ko` 必须逐键翻译（市场名可保留指数代码，形容词本地化）。不要漏键。

- [ ] **Step 4: Run test**

Run: `conda run -n web4_vi pytest tests/test_i18n.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add web/i18n tests/test_i18n.py
git commit -m "feat: add five-language UI copy packs"
```

---

### Task 9: 前端首页 / 详情 / 图表 / i18n

**Files:**
- Modify: `web/index.html`
- Modify: `web/styles.css`
- Modify: `web/app.js`

**Interfaces:**
- Consumes: `/api/summary`、`/api/markets/{id}`、`/api/markets/{id}/series`、`/i18n/{lang}.json`
- Produces: hash 路由 `#/` 与 `#/m/{id}`；暖纸白；分段时间窗；下拉背离 + `notMerge:true`；两张 K 线；语言切换不重拉数值

- [ ] **Step 1: Replace `index.html`**

```html
<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Web4 Board</title>
  <link rel="stylesheet" href="/styles.css" />
  <script src="https://cdn.jsdelivr.net/npm/echarts@5/dist/echarts.min.js"></script>
</head>
<body>
  <header class="header">
    <div class="header-row">
      <h1 id="site-title">Web4 Board</h1>
      <div id="lang-switch" class="lang-switch"></div>
    </div>
    <p id="regime-text" class="regime"></p>
    <p id="cache-time" class="muted"></p>
  </header>
  <main id="app"></main>
  <footer class="footer" id="disclaimer"></footer>
  <script src="/app.js"></script>
</body>
</html>
```

- [ ] **Step 2: Warm-paper CSS**

`styles.css` 使用 spec 色板：

```css
:root {
  --bg: #F6F4EF;
  --surface: #FFFFFF;
  --text: #2A241C;
  --muted: #8A7F72;
  --accent: #C46B3A;
  --border: #E5E0D6;
  --grid: #EFEAE2;
  --up: #2F6B3A;
  --down: #A33B2B;
}
body { margin: 0; font-family: "Segoe UI", "PingFang SC", sans-serif; background: var(--bg); color: var(--text); padding: 1rem 1.25rem 2rem; }
.header-row { display: flex; justify-content: space-between; align-items: center; gap: 1rem; }
.lang-switch { display: flex; gap: 0.35rem; flex-wrap: wrap; }
.lang-switch button { border: 1px solid var(--border); background: var(--surface); color: var(--text); border-radius: 999px; padding: 0.2rem 0.55rem; cursor: pointer; font-size: 0.8rem; }
.lang-switch button.active { background: var(--accent); color: #fff; border-color: var(--accent); }
.group { margin: 1.25rem 0; }
.group h2 { font-size: 1rem; color: var(--muted); font-weight: 600; }
.cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 0.75rem; }
.card { background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 0.85rem; cursor: pointer; text-decoration: none; color: inherit; display: block; }
.card .vol { font-size: 1.5rem; font-weight: 700; }
.hero { display: flex; gap: 1.5rem; align-items: center; flex-wrap: wrap; }
.hero .big { font-size: 3rem; font-weight: 700; line-height: 1; }
.gauge { width: 96px; height: 96px; border-radius: 50%; display: grid; place-items: center; background: conic-gradient(var(--accent) calc(var(--p) * 1%), var(--border) 0); }
.gauge span { width: 70px; height: 70px; border-radius: 50%; background: var(--surface); display: grid; place-items: center; font-weight: 700; font-size: 0.9rem; }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 0.75rem; margin: 1rem 0; }
.kpi { background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 0.75rem; }
.pos { color: var(--up); } .neg { color: var(--down); }
.stats { width: 100%; border-collapse: collapse; background: var(--surface); }
.stats th, .stats td { border-bottom: 1px solid var(--border); padding: 0.45rem 0.5rem; text-align: right; font-size: 0.9rem; }
.stats th:first-child, .stats td:first-child { text-align: left; }
.chart-wrap { position: relative; background: var(--surface); border: 1px solid var(--border); border-radius: 10px; margin: 0.75rem 0; }
.chart { width: 100%; height: 320px; }
.chart.sub, .chart.kline { height: 240px; }
.range-pills { position: absolute; top: 8px; right: 8px; display: flex; gap: 0.25rem; z-index: 2; }
.range-pills button { border: 0; background: transparent; color: var(--muted); font-size: 0.75rem; padding: 0.15rem 0.4rem; cursor: pointer; border-radius: 4px; }
.range-pills button.active { background: var(--text); color: #fff; }
.footnote { color: var(--muted); font-size: 0.78rem; margin: 0.25rem 0 0.75rem; }
.back { color: var(--accent); cursor: pointer; background: none; border: 0; padding: 0; }
.controls { margin: 0.5rem 0; }
```

- [ ] **Step 3: Rewrite `app.js`**

必须实现：

1. `LANGS = [{id:'zh-CN',label:'简体'}, …]`
2. `detectLang()`：读 `localStorage.web4_board_lang`，否则 `navigator.language` 按 spec 表匹配，默认 `en`
3. `t(key, params)`：点分路径；`{time}` 等替换
4. `setLang(id)`：写 storage，`render()`，**不**重新 `fetch` 已缓存的 summary/detail（模块级变量保存）
5. `api(path)`：`fetch(path, { credentials:'include', cache:'no-store' })`
6. `parseHash()`：`#/m/us_spx_vix` → `{view:'market', id}`，否则 home
7. `renderHome(summary)`：按 `job_group==='us'` / 其它分两组卡片（名称用 `t('markets.'+id)`）
8. `renderMarketDetail(detail)`：大数字、gauge `--p`、KPI、统计表（窗顺序 10Y→1M）、overlay select、四图容器
9. `bindRangePills`：`['1M','3M','6M','1Y','3Y','5Y','10Y']`，默认 `3M`，点击 `loadSeries`
10. `loadSeries`：`setOption(opt, { notMerge: true })`；网格 `splitLine.lineStyle.color = '#EFEAE2'`；vol 线 `#C46B3A`，收益线 `#A89F92`
11. `renderCandles`：`available` 用 candlestick（涨 `--up` 跌 `--down`），否则 line；脚注附加 `ohlcFallback`
12. overlay 下拉只改 `overlays` 查询并重绘 + 显示 `t('divergence.'+code)`
13. `hashchange` / 首次 `init`：先 `loadI18n` 再拉 summary；进详情再拉 detail

ECharts 主图 `grid.top` 留出右上 pills（约 36px）。销毁/复用：用 `echarts.getInstanceByDom` 或模块级 chart 引用，切换到首页时 `dispose`。

- [ ] **Step 4: Manual smoke（实现者本机）**

```bash
conda run -n web4_vi python -c "from metrics.build_cache import rebuild_market_cache, rebuild_summary, write_market_cache, write_summary_cache; from config import PROJECT_ROOT, load_markets; from pathlib import Path; d=PROJECT_ROOT/'data';
[write_market_cache(d, rebuild_market_cache(m.id, d)) for m in load_markets()]; write_summary_cache(d, rebuild_summary(d)); print('ok')"
```

若本地已有 parquet，上面会重写 cache（不打外网）。然后用现有 README 命令起 uvicorn，检查：首页分组、详情四图、七档窗、背离开关、五语切换。

- [ ] **Step 5: Commit**

```bash
git add web/index.html web/styles.css web/app.js
git commit -m "feat: rebuild board UI with home, detail, and i18n"
```

---

### Task 10: README 与 spec 状态

**Files:**
- Modify: `README.md`
- Modify: `docs/superpowers/specs/2026-08-10-web4-board-ui-redesign-design.md`（状态改为「已确认；实现计划见 plans/2026-08-11-web4-board-ui-redesign.md」）

**Interfaces:**
- Consumes: 本计划验收项
- Produces: 文档说明首页/详情、五语、部署后需重建 cache

- [ ] **Step 1: Update README**

在浏览器访问段落后补充：

- 首页 `#/`，详情 `#/m/{id}`
- 语言切换（简/繁/EN/日/韩）
- 改完后端字段后需重建 cache（可用 Task 9 的 python 片段，或 `python -m jobs.backfill_all` 以补 OHLC）
- 页脚免责声明随语言变化

- [ ] **Step 2: Flip spec status line**

- [ ] **Step 3: Run full test suite**

Run: `conda run -n web4_vi pytest tests/ -v`

Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add README.md docs/superpowers/specs/2026-08-10-web4-board-ui-redesign-design.md
git commit -m "docs: note UI routes, i18n, and cache rebuild"
```

---

## Self-review (author)

**Spec coverage**

| Spec | Task |
|---|---|
| 暖纸白 / 首页分组 / 精简卡 | 9 |
| 仪表盘 + KPI + 统计表 | 3, 7, 9 |
| 七档分段窗共用四图 | 1, 6, 9 |
| 下拉背离 + notMerge + no-store | 7, 9 |
| 五语 + localStorage + code 拼句 | 2, 8, 9 |
| 真日 K + 降级折线 | 4, 5, 6, 9 |
| job_group on summary | 7 |
| 旧 cache 不崩 | 7 schemas defaults |
| 部署重建 cache | 10 |

**Types:** `build_regime_payload` / `classify_market_regime` / `build_stats_by_window` / `build_series_payload` 在后续任务中的名字与 Task 2–6 一致。
