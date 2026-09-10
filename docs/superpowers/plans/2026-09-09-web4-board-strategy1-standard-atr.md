# Web4 Board 策略1 标准 ATR Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在保留收盘 ATR 三本账的同时，新增标准 ATR 三本账（LS-A / OL-A / OS-A），并把主图副图默认改为标的标准 ATR。

**Architecture:** `compute_strategy1(..., atr_kind="close"|"tr")` 共用盒子/L/四格/仓位机，只换 ATR 与脉冲。`build_series_payload` 双算后写入 `strategy1` 与 `strategy1_tr`；`atr` 改义为标准 ATR，收盘 ATR 放到 `atr_close`。API 用 overlay token 选块；前端六条策略 + 副图三分。

**Tech Stack:** Python 3.11（conda `web4_vi`）、pytest、pandas、FastAPI；前端 `web/js` ES modules + ECharts；五语 i18n JSON。

## Global Constraints

- 规格真源：`docs/superpowers/specs/2026-09-09-web4-board-strategy1-standard-atr-design.md`（delta）；盒子/四格/热身沿用 `2026-09-07-web4-board-strategy1-design.md`
- **仅**使用 conda `web4_vi`：`conda run -n web4_vi python -m pytest …`
- 无未来函数：标准 ATR 窗口止于 t−1（`tr.shift(1).rolling`），与 `close_atr` 相同
- A 账脉冲：`TR > ATR` **且** `close > 昨收`（价、vol 各自，严格大于）
- 收盘 ATR 账脉冲不改：`Δclose > close_atr`
- 缺 H/L 填 close；无昨收时 TR = H−L
- 不改 `settings.json` 键；不做回测；副图与 overlay 不互切
- 用户未要求时可暂缓 git commit，但步骤仍写出

---

## File Structure

```text
metrics/strategy1.py          + true_range / true_atr；compute_strategy1(atr_kind)
metrics/series.py             atr=标准 ATR；+ atr_close；+ strategy1_tr
api/schemas.py                SeriesResponse.atr_close
api/routes.py                 book_map 六个 token；atr 不再用 RV 冒充
web/js/risk.js                下拉顺序、subplot 三分、isStrategyOverlay、overlayDisplayName
web/js/state.js                selectedSubplot 默认仍 "atr"（现为标准 ATR）
web/i18n/{zh-CN,zh-TW,en,ja,ko}.json
tests/test_strategy1.py        TR / 脉冲 / 崩盘不是 stop / 两套分叉
tests/test_series.py           atr vs atr_close；strategy1_tr
tests/test_api_routes.py      overlays=strategy1_ls_a
tests/test_i18n.py            新键与下拉 token
```

不改 `config/settings.json`。不改宏观 tab。

---

### Task 1: `true_range` / `true_atr`

**Files:**
- Modify: `metrics/strategy1.py`
- Modify: `tests/test_strategy1.py`

**Interfaces:**
- Produces:
  - `true_range(high: pd.Series, low: pd.Series, close: pd.Series) -> pd.Series`
  - `true_atr(high: pd.Series, low: pd.Series, close: pd.Series, n: int) -> pd.Series`
  - 调用方须先把缺的 H/L 填成 close；`true_range` 本身不 fillna
  - `true_atr` = `true_range(...).shift(1).rolling(n, min_periods=n).mean()`（不含当日 TR）

- [ ] **Step 1: Write failing tests**

在 `tests/test_strategy1.py` 的 import 增加 `true_atr, true_range`，并追加：

```python
def test_true_range_first_bar_is_hl():
    high = pd.Series([12.0, 13.0])
    low = pd.Series([8.0, 9.0])
    close = pd.Series([11.0, 10.0])
    tr = true_range(high, low, close)
    assert tr.iloc[0] == pytest.approx(4.0)
    assert tr.iloc[1] == pytest.approx(4.0)


def test_true_atr_excludes_today():
    close = pd.Series([10.0, 11.0, 12.0, 16.0])
    atr = true_atr(close, close, close, 2)
    assert atr.iloc[3] == pytest.approx(1.0)


def test_true_atr_uses_high_low():
    close = pd.Series([10.0, 10.0, 10.0, 10.0])
    high = pd.Series([10.0, 12.0, 12.0, 20.0])
    low = pd.Series([10.0, 8.0, 8.0, 10.0])
    atr = true_atr(high, low, close, 2)
    assert atr.iloc[3] == pytest.approx(4.0)
```

说明：`test_true_atr_uses_high_low` 中 TR = `[0, 4, 4, 10]`，`shift(1).rolling(2).mean()` 在最后一点 = mean(4, 4) = 4，不得把当日 TR=10 算进 ATR。

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi python -m pytest tests/test_strategy1.py::test_true_range_first_bar_is_hl tests/test_strategy1.py::test_true_atr_excludes_today tests/test_strategy1.py::test_true_atr_uses_high_low -v`

Expected: FAIL（`true_range` / `true_atr` 未定义）

- [ ] **Step 3: Implement**

在 `metrics/strategy1.py` 的 `close_atr` 之后加入：

```python
def true_range(high: pd.Series, low: pd.Series, close: pd.Series) -> pd.Series:
    """TR_t = H-L（无昨收）或 max(H-L, |H-昨收|, |L-昨收|)。"""
    prev = close.shift(1)
    hl = (high - low).abs()
    tr = pd.concat([hl, (high - prev).abs(), (low - prev).abs()], axis=1).max(axis=1)
    return tr.where(prev.notna(), hl)


def true_atr(high: pd.Series, low: pd.Series, close: pd.Series, n: int) -> pd.Series:
    """标准 ATR：TR 的 n 日均值，窗口止于 t-1。"""
    return true_range(high, low, close).shift(1).rolling(n, min_periods=n).mean()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi python -m pytest tests/test_strategy1.py::test_true_range_first_bar_is_hl tests/test_strategy1.py::test_true_atr_excludes_today tests/test_strategy1.py::test_true_atr_uses_high_low tests/test_strategy1.py::test_close_atr_excludes_today -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add metrics/strategy1.py tests/test_strategy1.py
git commit -m "feat(strategy1): causal true-range ATR (exclude today)"
```

---

### Task 2: `compute_strategy1(..., atr_kind)`

**Files:**
- Modify: `metrics/strategy1.py`（`compute_strategy1`）
- Modify: `tests/test_strategy1.py`（扩展 `_bars`；新增 A 账测试）

**Interfaces:**
- Consumes: `true_range`、`true_atr`、`close_atr`
- Produces: `compute_strategy1(bars, settings, atr_kind: str = "close") -> dict`
  - `atr_kind="close"`：行为与现在完全相同（现有测试不得改期望）
  - `atr_kind="tr"`：标的/vol 用各自 OHLC（缺列或 NaN 则 H/L=close）计算 `true_atr`；脉冲为 `(TR > ATR) & (close.diff() > 0)`，ATR/TR/ΔC 任一缺失则该侧脉冲为 NA
  - 非法 `atr_kind` 则 `raise ValueError`

- [ ] **Step 1: Extend `_bars` and write failing tests**

把 `tests/test_strategy1.py` 的 `_bars` 换成：

```python
def _bars(close, vol, high=None, low=None, vol_high=None, vol_low=None):
    n = len(close)
    df = pd.DataFrame(
        {
            "date": pd.date_range("2020-01-01", periods=n, freq="B"),
            "underlying_close": close,
            "vol_close": vol,
            "source": ["t"] * n,
        }
    )
    if high is not None:
        df["underlying_high"] = high
        df["underlying_low"] = low
    if vol_high is not None:
        df["vol_high"] = vol_high
        df["vol_low"] = vol_low
    return df
```

追加测试（现有 `test_stop_on_dual_close_atr` 等不要改调用，默认仍是 close）：

```python
def test_compute_rejects_bad_atr_kind():
    with pytest.raises(ValueError):
        compute_strategy1(_bars([100.0] * 8, [20.0] * 8), _s(), atr_kind="wilder")


def test_missing_hl_tr_equals_abs_close_diff():
    close = pd.Series([10.0, 13.0, 12.0])
    filled_h = close
    filled_l = close
    tr = true_range(filled_h, filled_l, close)
    assert tr.iloc[1] == pytest.approx(3.0)
    assert tr.iloc[2] == pytest.approx(1.0)


def test_tr_kind_crash_is_not_stop():
    close = [100.0] * 16 + [90.0]
    high = [100.0] * 16 + [140.0]
    low = [100.0] * 16 + [90.0]
    vol = [20.0] * 16 + [28.0]
    vol_high = [20.0] * 16 + [32.0]
    vol_low = [20.0] * 16 + [20.0]
    full = compute_strategy1(
        _bars(close, vol, high, low, vol_high, vol_low), _s(), atr_kind="tr"
    )
    assert full["daily"]["price_atr_up"][-1] is False
    assert full["cells"][-1] != "stop"


def test_tr_kind_stop_on_up_day_true_range():
    close = [100.0 + i * 5.0 for i in range(16)] + [176.0]
    high = [c for c in close[:-1]] + [200.0]
    low = list(close)
    vol = [20.0 + i * 1.0 for i in range(16)] + [36.0]
    vol_high = [v for v in vol[:-1]] + [50.0]
    vol_low = list(vol)
    full = compute_strategy1(
        _bars(close, vol, high, low, vol_high, vol_low), _s(), atr_kind="tr"
    )
    assert full["daily"]["price_atr_up"][-1] is True
    assert full["daily"]["vol_atr_up"][-1] is True
    assert full["cells"][-1] == "stop"


def test_close_and_tr_books_diverge_on_wick():
    close = [100.0 + i * 5.0 for i in range(16)] + [176.0]
    high = [c for c in close[:-1]] + [200.0]
    low = list(close)
    vol = [20.0 + i * 1.0 for i in range(16)] + [36.0]
    vol_high = [v for v in vol[:-1]] + [50.0]
    vol_low = list(vol)
    bars = _bars(close, vol, high, low, vol_high, vol_low)
    close_book = compute_strategy1(bars, _s(), atr_kind="close")
    tr_book = compute_strategy1(bars, _s(), atr_kind="tr")
    assert close_book["daily"]["price_atr_up"][-1] is False
    assert tr_book["daily"]["price_atr_up"][-1] is True
    assert close_book["cells"][-1] != tr_book["cells"][-1]


def test_tr_kind_no_lookahead_prefix_stable():
    n = 40
    close = [100.0 + (i % 5) for i in range(n)]
    high = [c + 1.0 for c in close]
    low = [c - 1.0 for c in close]
    vol = [20.0 + (i % 3) * 0.2 for i in range(n)]
    vol_high = [v + 0.5 for v in vol]
    vol_low = [v - 0.5 for v in vol]
    settings = _s()
    bars = _bars(close, vol, high, low, vol_high, vol_low)
    full = compute_strategy1(bars, settings, atr_kind="tr")
    extra = _bars(
        close + [200.0],
        vol + [80.0],
        high + [250.0],
        low + [150.0],
        vol_high + [90.0],
        vol_low + [70.0],
    )
    again = compute_strategy1(extra, settings, atr_kind="tr")
    assert again["cells"][:n] == full["cells"]
    assert again["short"]["positions"][:n] == full["short"]["positions"]
```

`test_tr_kind_stop_on_up_day_true_range` 与 `test_close_and_tr_books_diverge_on_wick` 共用同一串：最后 ΔC=1，此前步进 5，`atr_n=3` 时收盘 ATR≈5，故 close 账最后不是价格脉冲；上影把 TR 抬到远大于 ATR，且收盘上涨，故 tr 账是 `stop`。

- [ ] **Step 2: Run new tests to verify they fail**

Run: `conda run -n web4_vi python -m pytest tests/test_strategy1.py::test_tr_kind_crash_is_not_stop tests/test_strategy1.py::test_tr_kind_stop_on_up_day_true_range tests/test_strategy1.py::test_close_and_tr_books_diverge_on_wick -v`

Expected: FAIL（`compute_strategy1` 尚无 `atr_kind`，或 tr 脉冲仍用收盘差）

- [ ] **Step 3: Implement `atr_kind`**

把 `compute_strategy1` 签名改为 `compute_strategy1(bars, settings, atr_kind: str = "close")`。在填完标的 high/low 之后，用同样方式填 vol：

```python
    if atr_kind not in {"close", "tr"}:
        raise ValueError(f"atr_kind must be 'close' or 'tr', got {atr_kind!r}")

    v_high = df["vol_high"].astype(float) if "vol_high" in df.columns else vol
    v_low = df["vol_low"].astype(float) if "vol_low" in df.columns else vol
    v_high = v_high.fillna(vol)
    v_low = v_low.fillna(vol)

    p_diff = close.diff()
    v_diff = vol.diff()
    if atr_kind == "tr":
        p_tr = true_range(high, low, close)
        v_tr = true_range(v_high, v_low, vol)
        p_atr = true_atr(high, low, close, st.atr_n)
        v_atr = true_atr(v_high, v_low, vol, st.atr_n)
        price_atr_up = ((p_tr > p_atr) & (p_diff > 0)).where(
            p_atr.notna() & p_tr.notna() & p_diff.notna()
        )
        vol_atr_up = ((v_tr > v_atr) & (v_diff > 0)).where(
            v_atr.notna() & v_tr.notna() & v_diff.notna()
        )
    else:
        p_atr = close_atr(close, st.atr_n)
        v_atr = close_atr(vol, st.atr_n)
        price_atr_up = (p_diff > p_atr).where(p_atr.notna() & p_diff.notna())
        vol_atr_up = (v_diff > v_atr).where(v_atr.notna() & v_diff.notna())
```

删除函数里原来无条件的 `p_atr = close_atr(...)` 那四行，其余（盒子、L、四格、三本账）不动。

- [ ] **Step 4: Run strategy1 tests**

Run: `conda run -n web4_vi python -m pytest tests/test_strategy1.py -v`

Expected: PASS（含全部旧测试）

- [ ] **Step 5: Commit**

```bash
git add metrics/strategy1.py tests/test_strategy1.py
git commit -m "feat(strategy1): atr_kind=tr pulse is TR>ATR and up-close"
```

---

### Task 3: payload `atr` / `atr_close` / `strategy1_tr`

**Files:**
- Modify: `metrics/series.py`
- Modify: `tests/test_series.py`

**Interfaces:**
- Consumes: `compute_strategy1(bars, settings, atr_kind)`、`true_atr`、`close_atr`、`slice_strategy1`
- Produces: 每个 range dict 含
  - `"atr"`: 标的标准 ATR（与策略 A 价格 ATR 同一定义）
  - `"atr_close"`: 标的收盘 ATR
  - `"strategy1"`: `slice_strategy1(compute_strategy1(..., "close"), dates)`
  - `"strategy1_tr"`: `slice_strategy1(compute_strategy1(..., "tr"), dates)`
  - 空窗口同样带 `atr_close: []` 与 `strategy1_tr`

- [ ] **Step 1: Write failing tests**

在 `tests/test_series.py` 追加（可放在 `test_atr_uses_history_before_window` 旁）：

```python
def test_payload_has_atr_close_and_strategy1_tr():
    bars = pd.DataFrame(
        {
            "date": pd.date_range("2026-05-01", periods=10, freq="B"),
            "underlying_close": [100, 102, 101, 103, 104, 105, 104, 106, 107, 108],
            "vol_close": [20] * 10,
            "source": ["test"] * 10,
        }
    )
    payload = build_series_payload(bars, "1M", load_settings())
    assert "atr_close" in payload
    assert len(payload["atr_close"]) == len(payload["dates"])
    assert "strategy1_tr" in payload
    assert set(payload["strategy1_tr"]) >= {"ls", "long", "short", "daily"}
    assert payload["atr"] == payload["atr_close"]


def test_atr_differs_from_atr_close_when_wicks_exist():
    n = 80
    close = [100.0 + i * 0.1 for i in range(n)]
    bars = pd.DataFrame(
        {
            "date": pd.date_range("2025-01-01", periods=n, freq="B"),
            "underlying_open": close,
            "underlying_high": [c + 5.0 for c in close],
            "underlying_low": [c - 5.0 for c in close],
            "underlying_close": close,
            "vol_close": [15.0] * n,
            "source": ["t"] * n,
        }
    )
    payload = build_series_payload(bars, "6M", load_settings())
    assert payload["atr"] != payload["atr_close"]
    assert payload["atr"][0] is not None
    assert payload["atr_close"][0] is not None
```

并把现有 `test_atr_uses_history_before_window` 增加：

```python
    assert "atr_close" in p6
    assert all(v is not None for v in p6["atr_close"])
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi python -m pytest tests/test_series.py::test_payload_has_atr_close_and_strategy1_tr tests/test_series.py::test_atr_differs_from_atr_close_when_wicks_exist -v`

Expected: FAIL（无 `atr_close` / `strategy1_tr`，或 `atr` 仍是收盘 ATR 因而与带 wick 的真幅相同）

- [ ] **Step 3: Implement series.py**

1. import 改为：`from metrics.strategy1 import slice_strategy1, compute_strategy1, close_atr, true_atr`

2. 空窗口 dict 增加 `"atr_close": []`、`"strategy1_tr": _empty_strategy1()`。

3. 在 `close_warm = ...` 之后计算两条 ATR。缺 high/low 列时用 close：

```python
    def _hlc(prefix: str) -> tuple[pd.Series, pd.Series, pd.Series]:
        c = warm[f"{prefix}_close"].astype(float)
        h = warm[f"{prefix}_high"].astype(float) if f"{prefix}_high" in warm.columns else c
        lo = warm[f"{prefix}_low"].astype(float) if f"{prefix}_low" in warm.columns else c
        return h.fillna(c), lo.fillna(c), c

    u_high, u_low, u_close = _hlc("underlying")
    atr_list = _tolist(pd.Series(true_atr(u_high, u_low, u_close, atr_n).iloc[-n:]).reset_index(drop=True))
    atr_close_list = _tolist(pd.Series(close_atr(u_close, atr_n).iloc[-n:]).reset_index(drop=True))
```

`rv_list` 仍用 `close_warm`（或 `u_close`）。删掉旧的 `atr_list = close_atr(close_warm, ...)`。

4. return 里 `"atr": atr_list`，新增 `"atr_close": atr_close_list`。dates 列表先算出来复用：

```python
    dates = [d.strftime("%Y-%m-%d") for d in window["date"]]
    ...
    "strategy1": slice_strategy1(compute_strategy1(bars, settings, "close"), dates),
    "strategy1_tr": slice_strategy1(compute_strategy1(bars, settings, "tr"), dates),
```

- [ ] **Step 4: Run series tests**

Run: `conda run -n web4_vi python -m pytest tests/test_series.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add metrics/series.py tests/test_series.py
git commit -m "feat(series): dual strategy1 books; atr is true-range"
```

---

### Task 4: API overlay tokens + `atr_close`

**Files:**
- Modify: `api/schemas.py`
- Modify: `api/routes.py`
- Modify: `tests/test_api_routes.py`

**Interfaces:**
- Consumes: cache 里的 `strategy1` / `strategy1_tr` / `atr` / `atr_close`
- Produces:
  - `SeriesResponse.atr_close: list[float | None] = []`
  - `book_map`：`strategy1_ls|long|short` → `strategy1` 的 ls/long/short；`strategy1_ls_a` / `strategy1_long_a` / `strategy1_short_a` → `strategy1_tr` 的 ls/long/short
  - `atr=series.get("atr") or []`（有键则不得用 RV 冒充；空列表保持空）
  - 未知 overlay 仍忽略

- [ ] **Step 1: Write failing API test**

在 `tests/test_api_routes.py` 的 `test_series_strategy1_overlay_filter` 末尾追加断言，或新开：

```python
def test_series_strategy1_tr_overlay_and_atr_close(tmp_path):
    _seed(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    body = client.get("/api/markets/us_spx_vix/series?range=3M").json()
    assert "atr_close" in body
    assert body["strategy1_markers"] == []
    a = client.get(
        "/api/markets/us_spx_vix/series?range=3M&overlays=strategy1_ls_a"
    ).json()
    assert a["strategy1_status"]["overlay"] == "strategy1_ls_a"
    assert a["strategy1_status"]["position"] in {"flat", "long", "short"}
    assert a["strategy1_status"]["cell"] in {"cover", "stop", "hold", "build", "none"}
    close_ls = client.get(
        "/api/markets/us_spx_vix/series?range=3M&overlays=strategy1_ls"
    ).json()
    assert close_ls["strategy1_status"]["overlay"] == "strategy1_ls"
    junk = client.get(
        "/api/markets/us_spx_vix/series?range=3M&overlays=strategy1_ls_a,not_a_token"
    )
    assert junk.status_code == 200
    assert junk.json()["strategy1_status"]["overlay"] == "strategy1_ls_a"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi python -m pytest tests/test_api_routes.py::test_series_strategy1_tr_overlay_and_atr_close -v`

Expected: FAIL（`atr_close` 缺或 `_a` overlay 被忽略导致 status 空）

- [ ] **Step 3: Implement schema + routes**

`api/schemas.py` 的 `SeriesResponse` 在 `atr` 后增加：

```python
    atr_close: list[float | None] = Field(default_factory=list)
```

`api/routes.py` 把 `book_map` 与选取逻辑换成：

```python
    book_map = {
        "strategy1_short": ("strategy1", "short"),
        "strategy1_long": ("strategy1", "long"),
        "strategy1_ls": ("strategy1", "ls"),
        "strategy1_short_a": ("strategy1_tr", "short"),
        "strategy1_long_a": ("strategy1_tr", "long"),
        "strategy1_ls_a": ("strategy1_tr", "ls"),
    }
    s1_markers: list = []
    s1_holds: list = []
    s1_status: dict = {}
    s1_daily: dict = {}
    for tok in tokens:
        mapped = book_map.get(tok)
        if not mapped:
            continue
        blob_key, book_key = mapped
        blob = series.get(blob_key) or {}
        book = blob.get(book_key) or {}
        s1_markers = book.get("markers") or []
        s1_holds = book.get("holds") or []
        s1_status = {
            "overlay": tok,
            "position": book.get("position") or "flat",
            "cell": book.get("cell") or "none",
            "warmup": bool(book.get("warmup")),
        }
        s1_daily = blob.get("daily") or {}
        break
```

`SeriesResponse(...)` 里：

```python
        realized_vol_pct=series.get("realized_vol_pct") or [],
        atr=series.get("atr") or [],
        atr_close=series.get("atr_close") or [],
```

不要再写 `series.get("atr") or series.get("realized_vol_pct")`。

- [ ] **Step 4: Run API tests**

Run: `conda run -n web4_vi python -m pytest tests/test_api_routes.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add api/schemas.py api/routes.py tests/test_api_routes.py
git commit -m "feat(api): strategy1_tr overlays and atr_close"
```

---

### Task 5: 下拉文案、副图三分、i18n

**Files:**
- Modify: `web/js/risk.js`
- Modify: `web/js/state.js`（仅确认 `selectedSubplot: "atr"`，不必改默认值）
- Modify: `web/i18n/zh-CN.json`、`zh-TW.json`、`en.json`、`ja.json`、`ko.json`
- Modify: `tests/test_i18n.py`

**Interfaces:**
- Consumes: API `atr` / `atr_close` / 六个 overlay token
- Produces:
  - overlay 顺序：无、背离、LS、LS-A、OL、OL-A、OS、OS-A
  - 五语言 overlay 文案均为 `策略1-LS` / `策略1-OL` / `策略1-OS` / `策略1-LS-A` / `策略1-OL-A` / `策略1-OS-A`
  - subplot：`atr`（默认，标准 ATR）→ `atr_close` → `rv`；`onchange` 只接受这三值
  - `isStrategyOverlay` 识别六个 token；`overlayDisplayName` 覆盖六个
  - 切 overlay 不改 `selectedSubplot`

- [ ] **Step 1: Write failing i18n / frontend tests**

`tests/test_i18n.py` 的 `test_i18n_files_share_keys` 增加：

```python
    assert "detail.overlayStrategy1LsA" in base
    assert "detail.overlayStrategy1LongA" in base
    assert "detail.overlayStrategy1ShortA" in base
    assert "detail.legendCloseAtr" in base
```

`test_app_js_default_range_and_no_stats_table` 增加：

```python
    assert 'value="strategy1_ls_a"' in text
    assert 'value="strategy1_long_a"' in text
    assert 'value="strategy1_short_a"' in text
    assert 'value="atr_close"' in text
```

并追加：

```python
def test_overlay_codes_are_identical_across_langs():
    packs = {
        lang: json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
        for lang in LANGS
    }
    keys = (
        "overlayStrategy1Ls",
        "overlayStrategy1Long",
        "overlayStrategy1Short",
        "overlayStrategy1LsA",
        "overlayStrategy1LongA",
        "overlayStrategy1ShortA",
    )
    expected = {
        "overlayStrategy1Ls": "策略1-LS",
        "overlayStrategy1Long": "策略1-OL",
        "overlayStrategy1Short": "策略1-OS",
        "overlayStrategy1LsA": "策略1-LS-A",
        "overlayStrategy1LongA": "策略1-OL-A",
        "overlayStrategy1ShortA": "策略1-OS-A",
    }
    for lang in LANGS:
        for key, label in expected.items():
            assert packs[lang]["detail"][key] == label, (lang, key)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi python -m pytest tests/test_i18n.py::test_overlay_codes_are_identical_across_langs tests/test_i18n.py::test_i18n_files_share_keys tests/test_i18n.py::test_app_js_default_range_and_no_stats_table -v`

Expected: FAIL（缺键或旧文案「策略1-多空」）

- [ ] **Step 3: i18n**

五份 JSON 的 `detail` 中：

- 改 `overlayStrategy1Ls` / `Long` / `Short` 为上表代码名
- 在 `overlayStrategy1Short` 后插入 `overlayStrategy1LsA` / `LongA` / `ShortA`（同代码名）
- `legendRv`：
  - zh-CN: `20日标准 ATR`
  - zh-TW: `20日標準 ATR`
  - en: `20-day standard ATR`
  - ja: `20日標準 ATR`
  - ko: `20일 표준 ATR`
- 在 `legendRv` 旁新增 `legendCloseAtr`：
  - zh-CN: `20日收盘 ATR`
  - zh-TW: `20日收盤 ATR`
  - en: `20-day close ATR`
  - ja: `20日終値 ATR`
  - ko: `20일 종가 ATR`

- [ ] **Step 4: Frontend**

`web/js/risk.js` 的 overlay `<select>` 换成：

```javascript
      <option value="">${t("detail.overlayNone")}</option>
      <option value="divergence">${t("detail.overlayDiv")}</option>
      <option value="strategy1_ls">${t("detail.overlayStrategy1Ls")}</option>
      <option value="strategy1_ls_a">${t("detail.overlayStrategy1LsA")}</option>
      <option value="strategy1_long">${t("detail.overlayStrategy1Long")}</option>
      <option value="strategy1_long_a">${t("detail.overlayStrategy1LongA")}</option>
      <option value="strategy1_short">${t("detail.overlayStrategy1Short")}</option>
      <option value="strategy1_short_a">${t("detail.overlayStrategy1ShortA")}</option>
```

subplot `<select>` 换成：

```javascript
      <option value="atr">${t("detail.legendRv")}</option>
      <option value="atr_close">${t("detail.legendCloseAtr")}</option>
      <option value="rv">${t("detail.legendRealizedVol")}</option>
```

`bindSubplotSelects`：

```javascript
      const allowed = new Set(["atr", "atr_close", "rv"]);
      appState.selectedSubplot = allowed.has(sel.value) ? sel.value : "atr";
```

禁止再写 `sel.value === "rv" ? "rv" : "atr"`。

`isStrategyOverlay`：

```javascript
export function isStrategyOverlay(ov) {
  return ov === "strategy1_ls" || ov === "strategy1_long" || ov === "strategy1_short"
    || ov === "strategy1_ls_a" || ov === "strategy1_long_a" || ov === "strategy1_short_a";
}
```

`overlayDisplayName` 增加三个 `_a` 分支，分别 `t("detail.overlayStrategy1LsA")` 等。

`loadSeries` 里副图序列：

```javascript
  let legendSub = t("detail.legendRv");
  let subSeries = s.atr || [];
  let subAxisName = "ATR";
  if (appState.selectedSubplot === "rv") {
    legendSub = t("detail.legendRealizedVol");
    subSeries = s.realized_vol_pct || [];
    subAxisName = "%";
  } else if (appState.selectedSubplot === "atr_close") {
    legendSub = t("detail.legendCloseAtr");
    subSeries = s.atr_close || [];
  }
```

不要把空的 `atr` 回退成 `realized_vol_pct`。

- [ ] **Step 5: Run tests**

Run: `conda run -n web4_vi python -m pytest tests/test_i18n.py tests/test_api_routes.py tests/test_series.py tests/test_strategy1.py -v`

Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add web/js/risk.js web/i18n/*.json tests/test_i18n.py
git commit -m "feat(ui): strategy1 ATR books and standard-ATR subplot"
```

---

## Spec coverage

| Spec | Task |
|------|------|
| §3 标准 ATR / 不含当日 / 无昨收 H−L | Task 1 |
| §3 副图 `atr` = 标的标准 ATR | Task 3 |
| §4 A 脉冲 TR∧上涨；崩盘不 stop | Task 2 |
| §4 收盘账不改 | Task 2 默认 `close` |
| §5 两套账 / daily 跟 ATR | Task 2–3 |
| §6 overlay token / `atr_close` / 不冒充 RV | Task 4 |
| §7 下拉顺序与代码名 / 副图三分 | Task 5 |
| §8 测试清单 | 各 task 测试 |
| 不改 settings.json | 全局约束 |

部署后需 rebuild market cache（本计划不跑生产 ingest）。
