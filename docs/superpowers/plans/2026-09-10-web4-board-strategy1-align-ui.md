# Web4 Board 策略1 三本账对齐与详情 UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 暗度陈仓加 \(L<80\)；只多/只空/多空独立跑；L/W 改近 3 年（满 252 根才有分位）；详情 K 线 tooltip、开平损、箭头锚点/颜色、标的成交量副图按 spec 落地。

**Architecture:** `compute_strategy1` 仍按 `atr_kind` 算两套格子；三本账各跑 `_run_book(..., book)`，删除 `_project_side`。`build_series_payload` 增加 `underlying_volume`。前端 axis tooltip 合并 K+开平损+PCL；`markPoint` 不抢悬停；主图箭头挂收益% 线；仅 `#chart-u` 有量时拆量柱。

**Tech Stack:** Python 3.11（conda `web4_vi`）、pytest、pandas、FastAPI；前端 `web/js` ES modules + ECharts；五语 i18n JSON。

## Global Constraints

- 规格真源：`docs/superpowers/specs/2026-09-10-web4-board-strategy1-align-ui-design.md`（delta）；冲突处覆盖 09-07 / 09-09 / 09-10「成交量不进 UI」
- **仅**使用 conda `web4_vi`：`conda run -n web4_vi python -m pytest …`
- 无未来函数；热身 252；六个 overlay token 与 `atr_kind` 分流不改
- 建仓：`coil && vol_atr_up && L < l_hold_max`；L 缺失不能建/持/平
- 只多/只空独立；空损开多、多损开空仅 LS
- 部署后必须 rebuild market cache
- 用户未要求时可暂缓 git commit，但步骤仍写出

---

## File Structure

```text
config/settings.json          strategy1.percentile_years=3；min_percentile_samples=252
metrics/strategy1.py          建加 L；_transition(book)；删 _project_side
metrics/series.py             + underlying_volume
api/schemas.py + routes.py    SeriesResponse.underlying_volume
web/js/risk.js                tooltip、开平损、箭头锚点、量柱、extra.overlay
web/js/charts.js              orderedAxisTooltip 可追加 footer
web/styles.css                --signal-long / --signal-short
web/i18n/{zh-CN,zh-TW,en,ja,ko}.json
tests/test_config.py          3 / 252
tests/test_strategy1.py       建要 L、独立账、空仓不开反向
tests/test_series.py          volume 列表
tests/test_api_routes.py      volume 缺键 → []
tests/test_i18n.py            新键 + 前端源码契约
```

不改 overlay 下拉、不改宏观 tab、不改 parquet schema。

---

### Task 1: 配置 L/W 三年窗

**Files:**
- Modify: `config/settings.json`
- Modify: `tests/test_config.py`

**Interfaces:**
- Consumes: `Strategy1Settings.percentile_years` / `min_percentile_samples`（字段名不变）
- Produces: 生产配置 `percentile_years=3`，`min_percentile_samples=252`；全局根级 `percentile_years` 仍为 10

- [ ] **Step 1: Write failing test**

把 `tests/test_config.py` 的 `test_strategy1_settings` 改为：

```python
def test_strategy1_settings():
    s = load_settings()
    st = s.strategy1
    assert st.donchian_n == 20
    assert st.atr_n == 20
    assert st.percentile_years == 3
    assert st.min_percentile_samples == 252
    assert st.warmup_bars == 252
    assert st.width_pct_max == 40
    assert st.l_climax == 90
    assert st.l_hold_max == 80
    assert s.percentile_years == 10
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi python -m pytest tests/test_config.py::test_strategy1_settings -v`

Expected: FAIL（`percentile_years == 10` 或 `min_percentile_samples == 10`）

- [ ] **Step 3: Update settings.json**

`config/settings.json` 里 `strategy1` 块改为：

```json
"strategy1": {
  "donchian_n": 20,
  "atr_n": 20,
  "percentile_years": 3,
  "min_percentile_samples": 252,
  "warmup_bars": 252,
  "width_pct_max": 40,
  "l_climax": 90,
  "l_hold_max": 80
}
```

根级 `"percentile_years": 10` 不动。

- [ ] **Step 4: Run test to verify it passes**

Run: `conda run -n web4_vi python -m pytest tests/test_config.py::test_strategy1_settings -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add config/settings.json tests/test_config.py
git commit -m "feat(strategy1): L/W percentile window is 3y with 252-bar floor"
```

---

### Task 2: 暗度陈仓必须 \(L<80\)

**Files:**
- Modify: `metrics/strategy1.py`（`_classify_cells`）
- Modify: `tests/test_strategy1.py`

**Interfaces:**
- Consumes: `st.l_hold_max`、`l_ok`、`coil`、`vau`
- Produces: `build = coil and vau and l_ok and float(l) < st.l_hold_max`；L 缺失不能建

现有 `test_build_beats_hold_when_coil_and_vol_atr` 用 `vol=[15]*19+[25]`，末日 L≈100，改完格子后不再是 `build`。必须先改测试数据，再加高潮区负例。

- [ ] **Step 1: Write failing tests**

在 `tests/test_strategy1.py` 增加辅助函数（放在 `_bars` 之后），并改/加测试：

```python
def _coil_close_vol(*, high_l: bool):
    close = []
    for i in range(12):
        close.append(80.0 if i % 2 == 0 else 120.0)
    close.extend([100.0] * 8)
    if high_l:
        vol = [15.0] * 19 + [25.0]
    else:
        vol = [40.0] * 5 + [15.0] * 14 + [25.0]
    return close, vol


def test_build_beats_hold_when_coil_and_vol_atr():
    close, vol = _coil_close_vol(high_l=False)
    full = compute_strategy1(_bars(close, vol), _s())
    assert full["cells"][-1] == "build"
    assert full["daily"]["l_pct"][-1] < 80


def test_high_l_coil_vol_pulse_is_not_build():
    close, vol = _coil_close_vol(high_l=True)
    full = compute_strategy1(_bars(close, vol), _s())
    assert full["cells"][-1] != "build"
    assert full["cells"][-1] != "hold"
```

把原来 `test_build_beats_hold_when_coil_and_vol_atr` 整段替换成上面两段（保留函数名的那条改 vol）。`test_short_book_open_cover` / `test_ls_reverse_same_bar` / `test_short_close_opens_long_same_bar` / `test_slice_intersects_holds` / `test_missing_vol_is_none` 里若仍用 `[15]*19+[25]` 开空，同样改成 `_coil_close_vol(high_l=False)` 再拼后续 cover 段，否则开仓日不是 `build`，后面断言会碎。

`test_short_book_open_cover` 替换构造为：

```python
def test_short_book_open_cover():
    close, vol = _coil_close_vol(high_l=False)
    close2 = list(close) + [70.0, 70.0, 70.0]
    vol2 = list(vol) + [15.0, 15.0, 50.0]
    full = compute_strategy1(_bars(close2, vol2), _s())
    sides = {(m["date"], m["side"], m["kind"]) for m in full["short"]["markers"]}
    assert any(s == "sell" and k == "open" for _, s, k in sides)
    assert any(s == "buy" and k == "close" for _, s, k in sides)
    assert "long" not in full["short"]["positions"]
```

同样把 `test_ls_reverse_same_bar`、`test_short_close_opens_long_same_bar`、`test_slice_intersects_holds`、`test_missing_vol_is_none` 的前 20 根 close/vol 换成 `_coil_close_vol(high_l=False)` 的展开（再各自 append 原来的尾巴）。

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi python -m pytest tests/test_strategy1.py::test_high_l_coil_vol_pulse_is_not_build tests/test_strategy1.py::test_build_beats_hold_when_coil_and_vol_atr -v`

Expected: `test_high_l_coil_vol_pulse_is_not_build` FAIL（末日仍是 `build`）

- [ ] **Step 3: Change `_classify_cells`**

`metrics/strategy1.py` 里 `build = coil and vau` 改为：

```python
        build = coil and vau and l_ok and float(l) < st.l_hold_max
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi python -m pytest tests/test_strategy1.py -v`

Expected: PASS（含原有 ATR / 热身 / 切片；若 Task 3 的投影测试仍在，`test_long_close_opens_short_same_bar` 此时应仍 PASS，因为还没拆账）

- [ ] **Step 5: Commit**

```bash
git add metrics/strategy1.py tests/test_strategy1.py
git commit -m "feat(strategy1): stealth build requires L below 80"
```

---

### Task 3: 三本账独立（删除 LS 投影）

**Files:**
- Modify: `metrics/strategy1.py`（`_transition`、`_run_book`、`compute_strategy1`；删除 `_project_side`）
- Modify: `tests/test_strategy1.py`

**Interfaces:**
- Consumes: 同一条 `cells`
- Produces: `_run_book(cells, dates, valid, warmup_bars, book: str) -> dict`，`book` 为 `"ls"|"long"|"short"`；只空/只多出场 `kind=close`；LS 反手 `kind=reverse`

- [ ] **Step 1: Write failing tests**

删除 `test_long_close_opens_short_same_bar` 和 `test_short_close_opens_long_same_bar`，换成：

```python
def test_flat_hold_and_stop_do_not_enter():
    close = [100.0] * 16 + [80.0] * 4
    vol = [20.0] * 16 + [18.0] * 4
    full = compute_strategy1(_bars(close, vol), _s())
    assert full["cells"][-1] in {"hold", "none"}
    assert full["short"]["positions"][-1] == "flat"
    assert full["long"]["positions"][-1] == "flat"
    assert full["ls"]["positions"][-1] == "flat"


def test_long_hold_closes_without_opening_short():
    close = [100.0] * 12 + [80.0, 80.0, 80.0] + [80.0] * 10
    vol = [30.0] * 12 + [10.0, 10.0, 40.0] + [20.0] * 10
    full = compute_strategy1(_bars(close, vol), _s())
    long_closes = [m for m in full["long"]["markers"] if m["kind"] == "close"]
    assert long_closes
    for m in long_closes:
        if m["cell"] == "hold":
            idx = full["dates"].index(m["date"])
            assert full["short"]["positions"][idx] == "flat"
            assert full["ls"]["positions"][idx] == "short"
            ls = [x for x in full["ls"]["markers"] if x["date"] == m["date"]]
            assert ls and ls[0]["kind"] == "reverse" and ls[0]["side"] == "sell"


def test_short_stop_closes_without_opening_long():
    close, vol = _coil_close_vol(high_l=False)
    close2 = list(close) + [100.0, 112.0]
    vol2 = list(vol) + [16.0, 28.0]
    full = compute_strategy1(_bars(close2, vol2), _s())
    assert full["cells"][-1] == "stop"
    assert full["short"]["positions"][-1] == "flat"
    assert full["long"]["positions"][-1] == "flat"
    assert full["ls"]["positions"][-1] == "long"
    revs = [m for m in full["ls"]["markers"] if m["date"] == full["dates"][-1]]
    assert revs and revs[0]["kind"] == "reverse" and revs[0]["side"] == "buy"


def test_cover_opens_long_and_closes_short_independently():
    close, vol = _coil_close_vol(high_l=False)
    close2 = list(close) + [70.0, 70.0, 70.0]
    vol2 = list(vol) + [15.0, 15.0, 50.0]
    full = compute_strategy1(_bars(close2, vol2), _s())
    assert full["cells"][-1] == "cover"
    assert full["short"]["positions"][-1] == "flat"
    assert full["long"]["positions"][-1] == "long"
    assert full["ls"]["positions"][-1] == "long"
```

`test_ls_reverse_same_bar` 保留（cover 反手）。`test_short_book_open_cover` 保留。

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi python -m pytest tests/test_strategy1.py::test_long_hold_closes_without_opening_short tests/test_strategy1.py::test_short_stop_closes_without_opening_long -v`

Expected: FAIL（只空仍从 LS 投影，hold/stop 日会对边开仓）

- [ ] **Step 3: Implement independent books**

替换 `metrics/strategy1.py` 中 `_transition`、`_run_book`、`compute_strategy1` 末尾三本账，并删除 `_project_side`：

```python
def _transition(old: str, cell: str, book: str) -> tuple[str, dict[str, str] | None]:
    if book == "short":
        if old == "flat" and cell == "build":
            return "short", {"side": "sell", "kind": "open", "cell": cell}
        if old == "short" and cell in {"cover", "stop"}:
            return "flat", {"side": "buy", "kind": "close", "cell": cell}
        if old == "short":
            return "short", None
        return "flat", None
    if book == "long":
        if old == "flat" and cell == "cover":
            return "long", {"side": "buy", "kind": "open", "cell": cell}
        if old == "long" and cell in {"build", "hold"}:
            return "flat", {"side": "sell", "kind": "close", "cell": cell}
        if old == "long":
            return "long", None
        return "flat", None
    if old == "flat" and cell == "build":
        return "short", {"side": "sell", "kind": "open", "cell": cell}
    if old == "flat" and cell == "cover":
        return "long", {"side": "buy", "kind": "open", "cell": cell}
    if old == "short" and cell == "cover":
        return "long", {"side": "buy", "kind": "reverse", "cell": cell}
    if old == "long" and cell == "build":
        return "short", {"side": "sell", "kind": "reverse", "cell": cell}
    if old == "short" and cell == "stop":
        return "long", {"side": "buy", "kind": "reverse", "cell": cell}
    if old == "long" and cell == "hold":
        return "short", {"side": "sell", "kind": "reverse", "cell": cell}
    if old == "short":
        return "short", None
    if old == "long":
        return "long", None
    return "flat", None


def _run_book(
    cells: list[str],
    dates: list[str],
    valid: list[bool],
    warmup_bars: int,
    book: str,
) -> dict[str, Any]:
    pos = "flat"
    positions: list[str] = []
    markers: list[dict[str, str]] = []
    valid_n = 0
    for i, cell in enumerate(cells):
        if valid[i]:
            valid_n += 1
        warming = valid_n <= warmup_bars
        if warming:
            pos = "flat"
            positions.append(pos)
            continue
        new, marker = _transition(pos, cell, book)
        pos = new
        positions.append(pos)
        if marker:
            markers.append({"date": dates[i], **marker})
    return {
        "markers": markers,
        "holds": _holds_from_positions(dates, positions),
        "positions": positions,
    }
```

`compute_strategy1` 里：

```python
    for book in BOOKS:
        ran = _run_book(cells, dates, valid, st.warmup_bars, book)
        out[book] = {
            "markers": ran["markers"],
            "holds": ran["holds"],
            "positions": ran["positions"],
        }
```

删掉 `ls_book = _run_book(...)` 以及 `out["long"] = _project_side(...)` / `out["short"] = _project_side(...)`。

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi python -m pytest tests/test_strategy1.py -v`

Expected: PASS。`test_short_stop_closes_without_opening_long` 若末日不是 `stop`，把 `close2`/`vol2` 的最后一跳加大（价、vol 都要超过各自收盘 ATR），直到 `cells[-1]=="stop"` 且前一日 `short`。

- [ ] **Step 5: Commit**

```bash
git add metrics/strategy1.py tests/test_strategy1.py
git commit -m "feat(strategy1): run long/short books independently of LS"
```

---

### Task 4: `underlying_volume` 进 payload 与 API

**Files:**
- Modify: `metrics/series.py`
- Modify: `api/schemas.py`
- Modify: `api/routes.py`
- Modify: `tests/test_series.py`
- Modify: `tests/test_api_routes.py`

**Interfaces:**
- Consumes: `window["underlying_volume"]`（缺列则全 `None`）
- Produces: payload / `SeriesResponse.underlying_volume: list[float | None]` 与 `dates` 等长；`<=0`、非有限、NA → `None`；旧 cache 缺键 API 返回 `[]`

- [ ] **Step 1: Write failing tests**

`tests/test_series.py` 追加：

```python
def test_payload_underlying_volume_nulls_zero_and_missing():
    n = 10
    bars = pd.DataFrame(
        {
            "date": pd.date_range("2026-05-01", periods=n, freq="B"),
            "underlying_close": [100.0 + i for i in range(n)],
            "vol_close": [20.0] * n,
            "underlying_volume": [100.0, 0.0, pd.NA, 50.0, -1.0, 1.0, 2.0, 3.0, 4.0, 5.0],
            "source": ["t"] * n,
        }
    )
    payload = build_series_payload(bars, "1M", load_settings())
    vol = payload["underlying_volume"]
    assert len(vol) == len(payload["dates"])
    assert vol[0] == pytest.approx(100.0)
    assert vol[1] is None
    assert vol[2] is None
    assert vol[3] == pytest.approx(50.0)
    assert vol[4] is None

    bare = bars.drop(columns=["underlying_volume"])
    empty = build_series_payload(bare, "1M", load_settings())
    assert empty["underlying_volume"] == [None] * len(empty["dates"])
```

空窗口分支：若 `build_series_payload` 在 `window.empty` 时无此键，测试会 FAIL。

`tests/test_api_routes.py` 的 `test_series_has_realized_vol` 增加：

```python
    assert "underlying_volume" in body
    assert isinstance(body["underlying_volume"], list)
```

再追加：

```python
def test_series_volume_missing_key_is_empty_list(tmp_path):
    _seed(tmp_path)
    path = tmp_path / "cache" / "markets" / "us_spx_vix.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    for block in payload["series_by_range"].values():
        block.pop("underlying_volume", None)
    path.write_text(json.dumps(payload), encoding="utf-8")
    client = TestClient(create_app(data_dir=tmp_path))
    body = client.get("/api/markets/us_spx_vix/series?range=3M").json()
    assert body["underlying_volume"] == []
```

文件顶部增加 `import json`（若还没有）。

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi python -m pytest tests/test_series.py::test_payload_underlying_volume_nulls_zero_and_missing tests/test_api_routes.py::test_series_volume_missing_key_is_empty_list -v`

Expected: FAIL（无字段或 0 未被打成 `None`）

- [ ] **Step 3: Implement**

`metrics/series.py` 增加：

```python
def _volume_list(df: pd.DataFrame) -> list[float | None]:
    n = len(df)
    if n == 0 or "underlying_volume" not in df.columns:
        return [None] * n
    out: list[float | None] = []
    for v in df["underlying_volume"]:
        if v is None or pd.isna(v):
            out.append(None)
            continue
        fv = float(v)
        out.append(None if (not np.isfinite(fv) or fv <= 0) else fv)
    return out
```

在文件顶部 `import numpy as np`（若尚未导入）。

`window.empty` 的 return dict 增加 `"underlying_volume": []`。

有数据的 return dict 增加 `"underlying_volume": _volume_list(window)`。

`api/schemas.py` 的 `SeriesResponse` 增加：

```python
    underlying_volume: list[float | None] = Field(default_factory=list)
```

`api/routes.py` 的 `SeriesResponse(...)` 增加：

```python
        underlying_volume=series.get("underlying_volume") or [],
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi python -m pytest tests/test_series.py tests/test_api_routes.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add metrics/series.py api/schemas.py api/routes.py tests/test_series.py tests/test_api_routes.py
git commit -m "feat(series): expose underlying_volume on market series"
```

---

### Task 5: i18n 叙事、涨幅、成交量、L 行

**Files:**
- Modify: `web/i18n/zh-CN.json`、`zh-TW.json`、`en.json`、`ja.json`、`ko.json`
- Modify: `tests/test_i18n.py`

**Interfaces:**
- Produces: 五语言同键；`strategy1.pcl.day` 无 `{action}`；`strategy1.note` 无 `{action}`；新增 `detail.candleClose` / `detail.candleChange` / `detail.legendVolume`

- [ ] **Step 1: Write failing test**

`tests/test_i18n.py` 的 `test_i18n_files_share_keys` 增加：

```python
    assert "detail.candleClose" in base
    assert "detail.candleChange" in base
    assert "detail.legendVolume" in base
```

追加：

```python
def test_strategy1_day_and_note_have_no_action_placeholder():
    packs = {
        lang: json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
        for lang in LANGS
    }
    for lang, pack in packs.items():
        day = pack["strategy1"]["pcl"]["day"]
        note = pack["strategy1"]["note"]
        assert "{action}" not in day, lang
        assert "{action}" not in note, lang
        assert "{cell}" in day and "{cell}" in note
    assert packs["zh-CN"]["strategy1"]["pcl"]["day"] == "当日：{cell}"
    assert packs["zh-CN"]["strategy1"]["note"] == "{name} · {position} · 当日：{cell}"
    assert packs["zh-CN"]["strategy1"]["pcl"]["lHold"] == "L: {n}（<80 可持/可建）"
    assert packs["zh-CN"]["strategy1"]["pcl"]["lMid"] == "L: {n}（80–90 非持非平非建）"
    assert packs["zh-CN"]["detail"]["candleClose"] == "收盘"
    assert packs["zh-CN"]["detail"]["candleChange"] == "涨幅"
    assert packs["zh-CN"]["detail"]["legendVolume"] == "成交量"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi python -m pytest tests/test_i18n.py::test_strategy1_day_and_note_have_no_action_placeholder -v`

Expected: FAIL

- [ ] **Step 3: Update five JSON files**

`detail` 内（`legendRealizedVol` 旁）增加三键：

| 键 | zh-CN | zh-TW | en | ja | ko |
|----|-------|-------|----|----|----|
| `candleClose` | 收盘 | 收盤 | Close | 終値 | 종가 |
| `candleChange` | 涨幅 | 漲幅 | Change | 騰落率 | 등락률 |
| `legendVolume` | 成交量 | 成交量 | Volume | 出来高 | 거래량 |

`strategy1.pcl.day`：

- zh-CN / ja：`当日：{cell}`
- zh-TW：`當日：{cell}`
- en：`Day: {cell}`
- ko：`당일：{cell}`

`strategy1.note`：

- zh-CN / ja：`{name} · {position} · 当日：{cell}`
- zh-TW：`{name} · {position} · 當日：{cell}`
- en：`{name} · {position} · {cell}`
- ko：`{name} · {position} · 당일：{cell}`

`lHold` / `lMid`：

- zh-CN：`L: {n}（<80 可持/可建）` / `L: {n}（80–90 非持非平非建）`
- zh-TW：`L: {n}（<80 可持/可建）` / `L: {n}（80–90 非持非平非建）`
- en：`L: {n} (<80 hold/build)` / `L: {n} (80–90 neither)`
- ja：`L: {n}（<80 保有/建て可）` / `L: {n}（80–90 非保有非返済非建て）`
- ko：`L: {n}（<80 보유/개시 가능）` / `L: {n}（80–90 비보유·비청산·비개시）`

`renderOverlayNote` 已传 `action:` 的，Task 6 会删参数；本任务只改 JSON 模板，多传的 `action` 会被忽略。

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi python -m pytest tests/test_i18n.py -v`

Expected: PASS（`test_i18n_files_share_keys` 五语言键集仍相等）

- [ ] **Step 5: Commit**

```bash
git add web/i18n tests/test_i18n.py
git commit -m "feat(i18n): drop cell action suffix; add close/change/volume labels"
```

---

### Task 6: Tooltip、开平损、箭头锚点与颜色

**Files:**
- Modify: `web/styles.css`
- Modify: `web/js/charts.js`（`orderedAxisTooltip`）
- Modify: `web/js/risk.js`
- Modify: `tests/test_i18n.py`（前端源码契约）

**Interfaces:**
- Consumes: `extra.overlay`、`extra.dates`、`extra.closes`、`extra.markers`、`extra.daily`
- Produces: `markerActionLines(m, overlay) -> string[]`；`closeChangePct(closes, i) -> number | null`；K tooltip 无 O/H/L；`markPoint.tooltip.show=false`；主图箭头 y=`underlying_return_pct`

- [ ] **Step 1: Write failing source tests**

`tests/test_i18n.py` 的 `test_app_js_default_range_and_no_stats_table` 追加（或新函数 `test_strategy1_align_ui_frontend_contracts`）：

```python
def test_strategy1_align_ui_frontend_contracts():
    text = _frontend_js()
    css = (WEB / "styles.css").read_text(encoding="utf-8")
    assert "--signal-long: #e11d48" in css
    assert "--signal-short: #0891b2" in css
    assert "--signal-long: #fb7185" in css
    assert "--signal-short: #22d3ee" in css
    assert "function markerActionLines" in text
    assert "function closeChangePct" in text
    assert "detail.candleClose" in text
    assert "detail.candleChange" in text
    assert "open ${" not in text
    assert "lowest ${" not in text
    assert "highest ${" not in text
    assert "underlying_return_pct[idx]" in text
    assert "tooltip: { show: false }" in text or "show: false" in text
```

主图箭头从 vol 改到收益线后，`loadSeries` 里应出现 `s.underlying_return_pct[idx]`（或等价）。若实现写成 `(idx) => s.underlying_return_pct[idx]`，断言匹配。

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi python -m pytest tests/test_i18n.py::test_strategy1_align_ui_frontend_contracts -v`

Expected: FAIL

- [ ] **Step 3: CSS colors**

`web/styles.css` light：

```css
  --signal-long: #e11d48;
  --signal-short: #0891b2;
```

`[data-theme="dark"]`：

```css
  --signal-long: #fb7185;
  --signal-short: #22d3ee;
```

- [ ] **Step 4: `orderedAxisTooltip` footer**

`web/js/charts.js`：

```javascript
export function orderedAxisTooltip(th, seriesOrder, skipNames = [], footerHtml) {
  const skip = new Set(skipNames.filter(Boolean));
  const cfg = tooltipCommon(th);
  cfg.order = "seriesAsc";
  cfg.formatter = (params) => {
    const list = Array.isArray(params) ? params : [params];
    const byName = new Map();
    let axisLabel = "";
    for (const p of list) {
      if (!axisLabel) axisLabel = p.axisValueLabel || p.axisValue || "";
      const name = p.seriesName;
      if (!name || skip.has(name) || byName.has(name)) continue;
      byName.set(name, p);
    }
    const ordered = seriesOrder.filter((name) => byName.has(name));
    for (const name of byName.keys()) {
      if (!ordered.includes(name)) ordered.push(name);
    }
    const rows = ordered.map((name) => {
      const p = byName.get(name);
      return `${p.marker} ${name}&nbsp;&nbsp;<b>${tooltipSeriesValue(p)}</b>`;
    });
    const foot = typeof footerHtml === "function" ? footerHtml(axisLabel) : (footerHtml || "");
    const tail = foot ? `<br/>${foot}` : "";
    return `<div>${axisLabel}</div>${rows.join("<br/>")}${tail}`;
  };
  return cfg;
}
```

- [ ] **Step 5: risk.js helpers + tooltip + 锚点**

在 `cellAction` 旁增加：

```javascript
export function closeChangePct(closes, i) {
  if (!closes || i < 0) return null;
  const cur = closes[i];
  if (cur == null || !Number.isFinite(Number(cur))) return null;
  for (let j = i - 1; j >= 0; j--) {
    const prev = closes[j];
    if (prev == null || !Number.isFinite(Number(prev)) || Number(prev) === 0) continue;
    return (Number(cur) / Number(prev) - 1) * 100;
  }
  return null;
}

export function formatChangePct(pct) {
  if (pct == null || Number.isNaN(Number(pct))) return t("strategy1.pcl.dash");
  const n = Number(pct);
  const sign = n > 0 ? "+" : "";
  return `${sign}${n.toFixed(2)}%`;
}

export function markerActionLines(m, overlay) {
  if (!m) return [];
  const longS = t("strategy1.signal.long");
  const shortS = t("strategy1.signal.short");
  const openS = t("strategy1.kind.open");
  const closeS = t("strategy1.kind.close");
  const stopS = t("strategy1.action.stop");
  const isLs = overlay === "strategy1_ls" || overlay === "strategy1_ls_a";
  const isLong = overlay === "strategy1_long" || overlay === "strategy1_long_a";
  if (m.kind === "reverse") {
    if (m.cell === "cover") return [`${shortS} · ${closeS}`, `${longS} · ${openS}`];
    if (m.cell === "build") return [`${longS} · ${closeS}`, `${shortS} · ${openS}`];
    if (m.cell === "stop") return [`${shortS} · ${stopS}`, `${longS} · ${openS}`];
    if (m.cell === "hold") return [`${longS} · ${stopS}`, `${shortS} · ${openS}`];
    return [`${m.side === "buy" ? longS : shortS} · ${t("strategy1.kind.reverse")}`];
  }
  if (isLs) {
    const side = m.side === "buy" ? longS : shortS;
    return [`${side} · ${openS}`];
  }
  const book = isLong ? longS : shortS;
  if (m.kind === "open") return [`${book} · ${openS}`];
  const loss = m.cell === "stop" || m.cell === "hold";
  return [`${book} · ${loss ? stopS : closeS}`];
}
```

`strategyPclHtml`：`includeSignal` 时用 `markerActionLines` 多行；叙事用 `t("strategy1.pcl.day", { cell })`（不要 `action`）。

`candleAxisTooltip`：有 candlestick 时只输出 `detail.candleClose` + `detail.candleChange`（`closeChangePct(extra.closes, extra.dates.indexOf(date))`）。删除 open/lowest/highest 行。然后 `strategyPclHtml(..., { includeSignal: true })`。

`strategyMarkExtras` 的 `markPoint`：

```javascript
      tooltip: { show: false },
```

删掉原来的 `formatter`。

`renderOverlayNote` 的 `t("strategy1.note", …)` 去掉 `action` 字段。

`loadSeries` 组 `extra`：

```javascript
    ? {
      overlay: appState.overlay,
      markers: s.strategy1_markers || [],
      holds: s.strategy1_holds || [],
      daily: s.strategy1_daily || {},
      dates: s.dates,
      closes: s.underlying_ohlc?.close || [],
    }
```

`renderCandles` 给 K 用的 extra 对标的图要把 `closes` 设成该图 close：`loadSeries` 里

```javascript
  const extraU = extra ? { ...extra, closes: s.underlying_ohlc?.close || [] } : null;
  const extraV = extra ? { ...extra, closes: s.vol_ohlc?.close || [] } : null;
```

主图 `strategyMarkExtras` 从 vol series 挪到 `legendRet` 那条：

```javascript
        ...(extra ? strategyMarkExtras(
          s.dates,
          (idx) => s.underlying_return_pct[idx],
          extra,
          th,
        ) : {}),
```

vol 系列不要再 `...strategyMarkExtras`。

主图 tooltip：

```javascript
    tooltip: orderedAxisTooltip(
      th,
      [legendVol, legendRet, t("detail.overlayDiv"), legendSub],
      [mainHint],
      extra
        ? (date) => strategyPclHtml(date, extra, { includeSignal: true })
        : "",
    ),
```

- [ ] **Step 6: Run tests**

Run: `conda run -n web4_vi python -m pytest tests/test_i18n.py -v`

Expected: PASS。若 `open ${` 仍命中别处，把断言收窄到 `risk.js` 全文里 `candleAxisTooltip` 不再包含那三个模板。

- [ ] **Step 7: Commit**

```bash
git add web/styles.css web/js/charts.js web/js/risk.js tests/test_i18n.py
git commit -m "feat(ui): strategy tooltips, magenta/cyan arrows on return line"
```

---

### Task 7: 标的 K 成交量副图

**Files:**
- Modify: `web/js/risk.js`（`renderCandles`、`loadSeries`）
- Modify: `tests/test_i18n.py`

**Interfaces:**
- Consumes: `underlying_volume` 与 dates 等长；`hasEffectiveVolume(vol)` 为至少一根 `>0`
- Produces: 仅 `#chart-u` 在有量时双 grid 量柱；`#chart-v` 不传 volume

- [ ] **Step 1: Write failing test**

`tests/test_i18n.py` 追加：

```python
def test_volume_subplot_only_on_underlying_chart():
    risk = (JS_DIR / "risk.js").read_text(encoding="utf-8")
    assert "function hasEffectiveVolume" in risk
    assert "detail.legendVolume" in risk
    assert "renderCandles(uChart" in risk
    assert "underlying_volume" in risk
    assert "renderCandles(vChart" in risk
    # 波动率 K 调用不得把 volume 数组当作第 7 参
    import re
    vcall = re.search(r"renderCandles\(vChart[\s\S]*?\);", risk)
    assert vcall
    assert "underlying_volume" not in vcall.group(0)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi python -m pytest tests/test_i18n.py::test_volume_subplot_only_on_underlying_chart -v`

Expected: FAIL

- [ ] **Step 3: Implement `renderCandles` volume pane**

```javascript
export function hasEffectiveVolume(vol) {
  return (vol || []).some((v) => v != null && Number(v) > 0);
}

function volumeBarColor(th, ohlc, available, i) {
  if (available && ohlc?.close && ohlc?.open
      && ohlc.close[i] != null && ohlc.open[i] != null) {
    return Number(ohlc.close[i]) >= Number(ohlc.open[i]) ? th.up : th.down;
  }
  const closes = ohlc?.close || [];
  const pct = closeChangePct(closes, i);
  if (pct == null) return th.muted;
  return pct >= 0 ? th.up : th.down;
}

export function renderCandles(chart, dates, ohlc, available, name, extra, volume) {
  if (!chart) return;
  const th = chartTheme();
  const titleOpt = {
    text: name,
    left: "center",
    top: 6,
    textStyle: { color: th.text, fontSize: 13, fontWeight: 600 },
  };
  const marks = strategyMarkExtras(dates, candleYForIndex(ohlc, available), extra, th);
  const showVol = hasEffectiveVolume(volume);
  const candleData = available && ohlc
    ? dates.map((_, i) => [ohlc.open?.[i], ohlc.close?.[i], ohlc.low?.[i], ohlc.high?.[i]])
    : (ohlc?.close || []);
  const mainSeries = available && ohlc
    ? {
        name,
        type: "candlestick",
        data: candleData,
        itemStyle: {
          color: th.up,
          color0: "transparent",
          borderColor: th.up,
          borderColor0: th.down,
          borderWidth: 1.5,
        },
        ...marks,
      }
    : {
        name,
        type: "line",
        data: candleData,
        showSymbol: false,
        lineStyle: { color: th.linePrimary, width: th.lineWidthPrimary },
        itemStyle: { color: th.linePrimary },
        ...marks,
      };
  const volumeSeries = showVol
    ? [{
        name: t("detail.legendVolume"),
        type: "bar",
        xAxisIndex: 1,
        yAxisIndex: 1,
        data: dates.map((_, i) => {
          const v = volume[i];
          if (v == null || !(Number(v) > 0)) return null;
          return { value: v, itemStyle: { color: volumeBarColor(th, ohlc, available, i) } };
        }),
      }]
    : [];
  const option = {
    backgroundColor: th.chartBg,
    title: titleOpt,
    tooltip: candleAxisTooltip(th, extra),
    xAxis: showVol
      ? [
          { type: "category", data: dates, gridIndex: 0, ...axisCommon(), splitLine: { show: false }, axisLabel: { show: false } },
          { type: "category", data: dates, gridIndex: 1, ...axisCommon(), splitLine: { show: false } },
        ]
      : { type: "category", data: dates, ...axisCommon(), splitLine: { show: false } },
    yAxis: showVol
      ? [
          { type: "value", scale: true, gridIndex: 0, ...axisCommon() },
          { type: "value", scale: true, gridIndex: 1, splitNumber: 2, ...axisCommon() },
        ]
      : { type: "value", scale: true, ...axisCommon() },
    grid: showVol
      ? [
          { top: 40, left: 56, right: 56, height: "52%" },
          { top: "74%", left: 56, right: 56, height: "18%" },
        ]
      : { ...chartGrid(), top: 40 },
    axisPointer: showVol ? { link: [{ xAxisIndex: [0, 1] }] } : undefined,
    series: [mainSeries, ...volumeSeries],
  };
  chart.setOption(option, { notMerge: true });
}
```

`loadSeries`：

```javascript
  renderCandles(uChart, s.dates, s.underlying_ohlc, s.underlying_ohlc_available, tm("detail.chartUnderlyingK"), extraU, s.underlying_volume || []);
  renderCandles(vChart, s.dates, s.vol_ohlc, s.vol_ohlc_available, tm("detail.chartVolK"), extraV);
```

量柱 series 不要并入策略 `markArea`（只在主 K series 上）。

- [ ] **Step 4: Run tests**

Run: `conda run -n web4_vi python -m pytest tests/test_i18n.py tests/test_strategy1.py tests/test_series.py tests/test_api_routes.py tests/test_config.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add web/js/risk.js tests/test_i18n.py
git commit -m "feat(ui): volume bars under underlying candles when data exists"
```

---

## Self-review vs spec

| Spec | Task |
|------|------|
| §3 建加 L | Task 2 |
| §4 独立三本账 / LS 反手 | Task 3 |
| §5 percentile 3 / min 252 | Task 1 |
| §6 underlying_volume API | Task 4 |
| §7.1–7.2 叙事与开平损 | Task 5 + 6 |
| §7.3 tooltip 去 OHL、列悬停 | Task 6 |
| §7.4 箭头色 | Task 6 |
| §7.3 主图钉收益% | Task 6 |
| §7.5 标的量柱 | Task 7 |
| 不做向上趋势出场 / 不改 ATR 分流 | 无任务（保持） |
| rebuild cache | 验收说明，不写进代码任务 |

无 TBD。`_run_book` 在 Task 3 增加 `book` 参数，后续任务不再改签名。
