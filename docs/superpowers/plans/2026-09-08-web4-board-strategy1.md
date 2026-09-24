# Web4 Board 策略1 Overlay Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 按 `2026-09-07-web4-board-strategy1-design.md` 在情绪详情页增加策略1 三本账 overlay：因果 Donchian 价格状态 + 收盘 ATR 脉冲 + L 分位 → 买卖箭头与持仓灰带。

**Architecture:** 全历史在 `metrics/strategy1.py` 算完三本账，`build_series_payload` 按 range 切片写入 cache；API 用 `overlays=` 过滤；前端 ECharts `markPoint`/`markArea` 画在主图与两张 K 上。ATR **只用收盘差**，不用 OHLC 真幅。

**Tech Stack:** Python 3.11（conda `web4_vi`）、pytest、pandas、FastAPI；前端 vanilla JS + ECharts；五语 i18n JSON。

## Global Constraints

- 规格真源：`docs/superpowers/specs/2026-09-07-web4-board-strategy1-design.md`（rev.3，收盘 ATR）
- **仅**使用 conda `web4_vi`：`conda run -n web4_vi python -m pytest …`
- 无未来函数：盒子上沿、收盘 ATR 窗口均止于 \(t-1\)；\(L/W\) 分位样本右端为 \(t\)
- 不做回测、不画 Donchian 通道、不改融资图、不改宏观 tab、不修正现有背离图窗分位
- 匹配顺序：`cover` → `stop` → `build` → `hold` → `none`
- 用户未要求时可暂缓 git commit，但步骤仍写出

---

## File Structure

```text
config/settings.json          + strategy1 块
config/__init__.py            + Strategy1Settings / Settings.strategy1
metrics/strategy1.py          新建：盒子、收盘 ATR、四格、三本账、切片
metrics/series.py             build_series_payload 接入 strategy1
api/schemas.py                SeriesResponse 策略字段
api/routes.py                 overlays= 过滤
web/app.js                    下拉、三图箭头/灰带、状态行
web/styles.css                灰带若需极淡色（可只用 JS rgba）
web/i18n/{zh-CN,zh-TW,en,ja,ko}.json
tests/test_config.py          strategy1 阈值
tests/test_strategy1.py       新建
tests/test_series.py          payload 含 strategy1
tests/test_api_routes.py      overlay 过滤
```

---

### Task 1: `strategy1` config

**Files:**
- Modify: `config/settings.json`
- Modify: `config/__init__.py`
- Modify: `tests/test_config.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class Strategy1Settings` 字段：`donchian_n: int`、`atr_n: int`、`percentile_years: int`、`min_percentile_samples: int`、`warmup_bars: int`、`width_pct_max: float`、`l_climax: float`、`l_hold_max: float`
  - `Settings.strategy1: Strategy1Settings`
  - `load_settings()` 解析根级 `"strategy1"`（缺字段即配置错误）

- [ ] **Step 1: Write failing test**

在 `tests/test_config.py` 追加：

```python
def test_strategy1_settings():
    s = load_settings()
    st = s.strategy1
    assert st.donchian_n == 20
    assert st.atr_n == 20
    assert st.percentile_years == 10
    assert st.min_percentile_samples == 10
    assert st.warmup_bars == 252
    assert st.width_pct_max == 40
    assert st.l_climax == 90
    assert st.l_hold_max == 80
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi python -m pytest tests/test_config.py::test_strategy1_settings -v`

Expected: FAIL（`Settings` 无 `strategy1`）

- [ ] **Step 3: Add config**

`config/settings.json` 在 `"divergence"` 同级加入：

```json
"strategy1": {
  "donchian_n": 20,
  "atr_n": 20,
  "percentile_years": 10,
  "min_percentile_samples": 10,
  "warmup_bars": 252,
  "width_pct_max": 40,
  "l_climax": 90,
  "l_hold_max": 80
}
```

`config/__init__.py`：在 `RegimeSettings` 后增加 `Strategy1Settings`；`Settings` 增加 `strategy1: Strategy1Settings`；`load_settings` 读 `raw["strategy1"]` 并传入。

- [ ] **Step 4: Run test to verify it passes**

Run: `conda run -n web4_vi python -m pytest tests/test_config.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add config/settings.json config/__init__.py tests/test_config.py
git commit -m "feat(strategy1): add strategy1 settings block"
```

---

### Task 2: 收盘 ATR + 价格盒子 + 四格 + 三本账

**Files:**
- Create: `metrics/strategy1.py`
- Create: `tests/test_strategy1.py`

**Interfaces:**
- Consumes: `Settings.strategy1`（Task 1）
- Produces:
  - `close_atr(close: pd.Series, n: int) -> pd.Series`
  - `compute_strategy1(bars: pd.DataFrame, settings: Settings) -> dict` 全历史
  - `slice_strategy1(full: dict, dates: list[str]) -> dict` 三本账切片
  - 全历史 dict：`dates: list[str]`、`cells: list[str]`、`short`/`long`/`ls` 各为 `{markers, holds, positions}`（`positions` 与 `dates` 等长）
  - marker：`{date, side: buy|sell, kind: open|close|reverse, cell}`
  - hold：`{start, end}` 闭区间 `YYYY-MM-DD`
  - 切片后每本账：`{markers, holds, position, cell, warmup}`（窗末日状态；`warmup` 为该日有效 bar 计数 \(\le\) `warmup_bars`）

- [ ] **Step 1: Write failing tests**

创建 `tests/test_strategy1.py`（合成 `freq="B"` 序列；测试内把 `warmup_bars` 降到 5，避免 252 根噪音）。用 `dataclasses.replace` 覆盖 `settings.strategy1`：

```python
from dataclasses import replace

import pandas as pd
import pytest

from config import load_settings
from metrics.strategy1 import close_atr, compute_strategy1, slice_strategy1


def _s(**kwargs):
    base = load_settings()
    st = replace(base.strategy1, warmup_bars=5, donchian_n=3, atr_n=3, min_percentile_samples=3, percentile_years=10)
    st = replace(st, **kwargs) if kwargs else st
    return replace(base, strategy1=st)


def _bars(n, close, vol, high=None, low=None):
    df = pd.DataFrame({
        "date": pd.date_range("2020-01-01", periods=n, freq="B"),
        "underlying_close": close,
        "vol_close": vol,
        "source": ["t"] * n,
    })
    if high is not None:
        df["underlying_high"] = high
        df["underlying_low"] = low
    return df
```

必须包含这些测试（名称固定）：

1. `test_close_atr_excludes_today`：`close = [10, 11, 12, 16]`，`n=2`。第 4 点 ATR = mean(|11-10|, |12-11|) = 1.0，不得把 `|16-12|` 算进 ATR。断言 `close_atr(s, 2).iloc[3] == pytest.approx(1.0)`。
2. `test_no_lookahead_prefix_stable`：算完 `n=40` 后追加一根 vol/price 暴涨 bar，前缀 `cells` 与 `short["positions"]` 不变。
3. `test_donchian_upper_from_yesterday`：high 序列让第 t 根 high 极大，断言 t 的上沿等于 `max(high[t-n:t])` **不含** 当日 high（用 `shift(1).rolling` 语义）。
4. `test_cover_beats_hold`：构造 `price_state=down` 且 `L>=90` 且 `L` 同时 `<80` 不可能——改为 `L>=90` 时 cell 为 `cover` 不是 `hold`。
5. `test_build_beats_hold_when_coil_and_vol_atr`：横盘收敛 + `vol_atr_up` + `L<80` → `build` 不是 `hold`。
6. `test_wide_range_vol_atr_is_hold_not_build`：`range` 但不收敛 + `vol_atr_up` + `L<80` → `hold`。
7. `test_stop_on_dual_close_atr`：价格与 vol 同日收盘涨幅都大于各自收盘 ATR → `stop`。
8. `test_short_book_open_cover`：flat+`build`→short 卖开；short+`cover`→flat 买平；只空遇 `cover` 仓位不是 long。
9. `test_long_book_cover_is_open`：flat+`cover`→long 买开；long+`build`→flat 卖平。
10. `test_ls_reverse_same_bar`：short + `cover` → long，一根 `kind=reverse` 买箭头，hold 不断开。
11. `test_warmup_blocks_entries`：`warmup_bars=5` 时前 5 根有效 bar `positions` 全 `flat` 且无 markers。
12. `test_slice_intersects_holds`：全历史 hold 跨窗外，切片后 `start/end` 夹在窗内；窗内某日 `cell` 与全历史同一日相同。
13. `test_missing_vol_is_none`：某日 `vol_close` 为 NA → 该日 `cells` 为 `none`；若前一日 short，当日 position 仍 short。

`close_atr` / `compute_strategy1` 尚未存在，测试应 FAIL。

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi python -m pytest tests/test_strategy1.py -v`

Expected: FAIL（import error 或断言失败）

- [ ] **Step 3: Implement `metrics/strategy1.py`**

实现要点（必须遵守）：

```python
def close_atr(close: pd.Series, n: int) -> pd.Series:
    amp = close.diff().abs()
    return amp.shift(1).rolling(n, min_periods=n).mean()
```

- 价格上沿/下沿：`high.fillna(close).shift(1).rolling(donchian_n, min_periods=donchian_n).max()`（low 同理 min）。缺 OHLC 列则 high=low=close。
- 粘性状态按 spec §3.2 逐日循环。
- \(W_t\)、\(L_t\)：对每个 t 取日期 \(\in[t-Y,t]\) 且非 NA，\(n\ge min_percentile_samples\)，否则缺失。**不要**调用会在样本不足时退回全历史的 `expanding_percentile` 兜底。
- `price_coil`：`range` 且 \(W \le width_pct_max\)。
- `price_atr_up` / `vol_atr_up`：`(close.diff() > close_atr)`（diff>ATR 已蕴含为正）。
- 四格顺序：`cover`（down 且 L≥l_climax）→ `stop`（两 ATR）→ `build`（coil 且 vol_atr_up）→ `hold`（range|down 且 L<l_hold_max）→ `none`。盒子/状态缺失 → `none`。
- 有效 bar：close 与 vol 均非空。热身：从第一根有效 bar 起计，`valid_n <= warmup_bars` 的日子三本账强制 `flat`、不写 markers（格子仍写入 `cells`）。
- 三本账按 spec §5.1–5.3；`holds` 由连续 `position != flat` 合并；反手不断开。
- `slice_strategy1`：marker 日期 ∈ 窗口；hold 与窗口日期闭区间求交；`position`/`cell` 取窗口最后一日在全历史中的值（无则 flat/none）。

`compute_strategy1` 返回：

```python
{
  "dates": [...],
  "cells": [...],
  "short": {"markers": [], "holds": [], "positions": []},
  "long":  {...},
  "ls":    {...},
}
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi python -m pytest tests/test_strategy1.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add metrics/strategy1.py tests/test_strategy1.py
git commit -m "feat(strategy1): causal donchian, close ATR, three books"
```

---

### Task 3: 接入 `build_series_payload`

**Files:**
- Modify: `metrics/series.py`
- Modify: `tests/test_series.py`

**Interfaces:**
- Consumes: `compute_strategy1`、`slice_strategy1`
- Produces: 每个 range payload 增加 `"strategy1": {"short": {markers, holds, position, cell}, "long": ..., "ls": ...}`

- [ ] **Step 1: Write failing test**

在 `tests/test_series.py` 追加（用 ≥260 根 bar，使默认 warmup=252 后仍有开仓机会，或在测试里 rebuild 时用已改 settings——**payload 测试用真实 `load_settings()`**）。最短路径：断言空窗口结构存在：

```python
def test_series_payload_includes_strategy1():
    bars = pd.DataFrame({
        "date": pd.date_range("2016-01-01", periods=400, freq="B"),
        "underlying_close": [100.0 + i * 0.01 for i in range(400)],
        "vol_close": [20.0] * 400,
        "source": ["t"] * 400,
    })
    payload = build_series_payload(bars, "3M", load_settings())
    s1 = payload["strategy1"]
    assert set(s1) == {"short", "long", "ls"}
    for book in s1.values():
        assert "markers" in book and "holds" in book
        assert book["position"] in {"flat", "long", "short"}
        assert book["cell"] in {"cover", "stop", "hold", "build", "none"}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi python -m pytest tests/test_series.py::test_series_payload_includes_strategy1 -v`

Expected: FAIL（KeyError `strategy1`）

- [ ] **Step 3: Wire `metrics/series.py`**

在 `build_series_payload` 中，对**完整** `bars`（函数入参，不是切完的 `window`）调用 `compute_strategy1(bars, settings)`，再用 `window` 的 dates 调用 `slice_strategy1`。空 window 时返回：

```python
"strategy1": {
    "short": {"markers": [], "holds": [], "position": "flat", "cell": "none"},
    "long":  {"markers": [], "holds": [], "position": "flat", "cell": "none"},
    "ls":    {"markers": [], "holds": [], "position": "flat", "cell": "none"},
}
```

不得在切完的图窗上重算盒子/ATR。

- [ ] **Step 4: Run tests**

Run: `conda run -n web4_vi python -m pytest tests/test_series.py tests/test_strategy1.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add metrics/series.py tests/test_series.py
git commit -m "feat(strategy1): attach sliced books to series payload"
```

---

### Task 4: API overlay 过滤

**Files:**
- Modify: `api/schemas.py`
- Modify: `api/routes.py`
- Modify: `tests/test_api_routes.py`

**Interfaces:**
- Produces: `SeriesResponse.strategy1_markers: list[dict]`、`strategy1_holds: list[dict]`、`strategy1_status: dict`（默认 `markers=[]`、`holds=[]`、`status={}`）
- `overlays` token：`divergence` | `strategy1_ls` | `strategy1_long` | `strategy1_short`
- 映射：`strategy1_short`→`short`，`strategy1_long`→`long`，`strategy1_ls`→`ls`

- [ ] **Step 1: Write failing test**

在 `tests/test_api_routes.py` 的 `_seed` 已有 30 根 bar（warmup 内无开仓也可）。追加：

```python
def test_series_strategy1_overlay_filter(tmp_path):
    _seed(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    none = client.get("/api/markets/us_spx_vix/series?range=3M").json()
    assert none["strategy1_markers"] == []
    assert none["strategy1_holds"] == []
    assert none["divergence_markers"] == [] or True  # 未带 overlays 时背离点清空（现有行为）
    short = client.get(
        "/api/markets/us_spx_vix/series?range=3M&overlays=strategy1_short"
    ).json()
    assert "strategy1_markers" in short
    assert "strategy1_holds" in short
    assert short["strategy1_status"]["overlay"] == "strategy1_short"
    assert short["strategy1_status"]["position"] in {"flat", "long", "short"}
    assert short["strategy1_status"]["cell"] in {"cover", "stop", "hold", "build", "none"}
    div = client.get(
        "/api/markets/us_spx_vix/series?range=3M&overlays=divergence"
    ).json()
    assert div["strategy1_markers"] == []
```

修正注释：未带 overlays 时 `divergence_markers` 必须为 `[]`（与现 `routes.py` 一致）。断言 `none["divergence_markers"] == []`。

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi python -m pytest tests/test_api_routes.py::test_series_strategy1_overlay_filter -v`

Expected: FAIL（字段不存在）

- [ ] **Step 3: Implement schema + route**

`SeriesResponse` 增加默认空字段。`market_series`：

```python
BOOK = {
    "strategy1_short": "short",
    "strategy1_long": "long",
    "strategy1_ls": "ls",
}
tokens = [t for t in overlays.split(",") if t]
s1 = series.get("strategy1") or {}
markers, holds, status = [], [], {}
for tok in tokens:
    key = BOOK.get(tok)
    if key:
        book = s1.get(key) or {}
        markers = book.get("markers") or []
        holds = book.get("holds") or []
        status = {
            "overlay": tok,
            "position": book.get("position") or "flat",
            "cell": book.get("cell") or "none",
        }
        break
# 旧 cache 无 strategy1：保持空，不 500
```

背离过滤逻辑保持原样。UI 一次一个 overlay，取第一个匹配的 `strategy1_*` 即可。

- [ ] **Step 4: Run tests**

Run: `conda run -n web4_vi python -m pytest tests/test_api_routes.py tests/test_series.py -v`

Expected: PASS（`_seed` 30 根会跑 `compute_strategy1`，须能在短序列上返回空仓而不抛错）

- [ ] **Step 5: Commit**

```bash
git add api/schemas.py api/routes.py tests/test_api_routes.py
git commit -m "feat(strategy1): filter series overlay markers in API"
```

---

### Task 5: i18n 五语

**Files:**
- Modify: `web/i18n/zh-CN.json`、`zh-TW.json`、`en.json`、`ja.json`、`ko.json`

**Interfaces:**
- Produces 键（五语必须同构，否则 `test_i18n_files_share_keys` 失败）：

`detail.overlayStrategy1Ls` / `overlayStrategy1Long` / `overlayStrategy1Short`

`strategy1.position.flat` / `long` / `short`

`strategy1.cell.build` / `hold` / `stop` / `cover` / `none`

`strategy1.action.open` / `close` / `reverse` / `hold`

`strategy1.note`：`{name} · {position} · 当日：{cell}（{action}）`（en：`{name} · {position} · {cell} ({action})`）

`strategy1.warmup`：`{name} · {position} · 样本不足`（en：`sample too short`）

zh-CN 示例：

```json
"detail": {
  "overlayStrategy1Ls": "策略1-多空",
  "overlayStrategy1Long": "策略1-多",
  "overlayStrategy1Short": "策略1-空"
},
"strategy1": {
  "position": { "flat": "空仓", "long": "多头持仓", "short": "空头持仓" },
  "cell": {
    "build": "暗度陈仓",
    "hold": "钝刀割肉",
    "stop": "空头屠宰场",
    "cover": "经典大底",
    "none": "none"
  },
  "action": { "open": "开", "close": "平", "reverse": "反手", "hold": "持" },
  "note": "{name} · {position} · 当日：{cell}（{action}）",
  "warmup": "{name} · {position} · 样本不足"
}
```

格子→动作用：`cover`→平，`stop`→损（action 键用 `close` 表示出场，状态行「损」用单独判断：cell 为 `stop` 时文案用「损」）。为避免混淆，增加 `strategy1.action.stop` = 「损」，`build` 开仓用 `open`。状态行：`build`→开，`cover`→平，`stop`→损，`hold`→持，`none`→不显示括号或显示 none。

补键：`strategy1.action.build`「开」、`strategy1.action.stop`「损」、`strategy1.action.cover`「平」、`strategy1.action.hold`「持」、`strategy1.action.reverse`「反手」。`strategy1.note` 的 `{action}` 用这些。

en：build=Open, stop=Stop, cover=Cover, hold=Hold, reverse=Reverse。ja/ko/zh-TW 按语义翻译，勿缺键。

- [ ] **Step 1: Add keys to all five files**

- [ ] **Step 2: Run i18n test**

Run: `conda run -n web4_vi python -m pytest tests/test_i18n.py::test_i18n_files_share_keys -v`

Expected: PASS

- [ ] **Step 3: Commit**

```bash
git add web/i18n/*.json
git commit -m "feat(strategy1): overlay and status i18n"
```

---

### Task 6: 前端下拉、三图箭头/灰带、状态行

**Files:**
- Modify: `web/app.js`
- Modify: `web/styles.css`（可选：`--hold-shade`）

**Interfaces:**
- Consumes: series `strategy1_markers` / `strategy1_holds` / `strategy1_status`
- overlay 值：`""` | `divergence` | `strategy1_ls` | `strategy1_long` | `strategy1_short`

- [ ] **Step 1: Overlay `<select>`**

`chartToolbarHtml` 在背离选项后增加三个 `<option>`，value 与 API token 一致，文案 `t("detail.overlayStrategy1Ls")` 等。

- [ ] **Step 2: `strategyOverlaySeries(s)` helper**

```javascript
function isStrategyOverlay(ov) {
  return ov === "strategy1_ls" || ov === "strategy1_long" || ov === "strategy1_short";
}

function holdMarkArea(holds) {
  const shade = "rgba(128,128,128,0.16)";
  return (holds || []).map((h) => [{ xAxis: h.start, itemStyle: { color: shade } }, { xAxis: h.end }]);
}

function markerPoints(dates, yForIndex, markers, th) {
  return (markers || []).map((m) => {
    const idx = dates.indexOf(m.date);
    if (idx < 0) return null;
    const y = yForIndex(idx, m.side);
    return {
      name: m.kind,
      coord: [m.date, y],
      value: m.cell,
      symbol: "arrow",
      symbolSize: 12,
      symbolRotate: m.side === "buy" ? 0 : 180,
      itemStyle: { color: m.side === "buy" ? th.up : th.down },
    };
  }).filter(Boolean);
}
```

category 轴 `data` 为日期字符串时，`coord[0]` 用日期。`markArea.data` 用 `{xAxis: start}` / `{xAxis: end}`。z 低于主序列（`z: 0`），箭头 `z: 8`。

- [ ] **Step 3: Main chart**

`loadSeries` 在 `overlay === "divergence"` 的 scatter 之外：若 `isStrategyOverlay(overlay)`，给 vol 线所在 grid 加 `markPoint`（y = `s.vol[idx]`）和 `markArea`。不要和背离叠图。

- [ ] **Step 4: K 线**

扩展 `renderCandles(chart, dates, ohlc, available, name, extra)`。`extra` 为 `{markers, holds}` 或空。

- 有 K 线：买点 y=`ohlc.low[i]`，卖点 y=`ohlc.high[i]`；缺则用 close。
- 折线退化：y=close。
- `series[0].markArea = { silent: true, itemStyle: { color: "rgba(128,128,128,0.16)" }, data: holdMarkArea(holds) }`
- `series[0].markPoint = { data: markerPoints(...) }`
- tooltip 用 `t("strategy1.action." + (kind==="reverse"?"reverse": cellAction(cell)))` + `t("strategy1.cell."+cell)`。`cellAction`：`build→build`，`cover→cover`，`stop→stop`，`hold→hold`。

`loadSeries` 调用：

```javascript
const extra = isStrategyOverlay(overlay)
  ? { markers: s.strategy1_markers || [], holds: s.strategy1_holds || [] }
  : null;
renderCandles(uChart, s.dates, s.underlying_ohlc, s.underlying_ohlc_available, tm("detail.chartUnderlyingK"), extra);
renderCandles(vChart, s.dates, s.vol_ohlc, s.vol_ohlc_available, tm("detail.chartVolK"), extra);
```

`renderMarginChart` 不传 extra。

- [ ] **Step 5: 状态行**

替换 `loadSeries` 末尾 `#divergence-note` 逻辑：

- overlay `""`：隐藏。
- `divergence`：保持现有 `divergence.${code}`。
- 策略：读 `s.strategy1_status`。若 `cell==="none"` 且 `position==="flat"` 且 markers/holds 皆空且 dates.length < 252 的**市场 as_of 仍在热身**——API status 不带 warmup 旗，前端用：`position==="flat" && cell==="none" && !(s.strategy1_holds||[]).length && detailCache` 不够稳。改为 API status 增加可选 `warmup: bool`：切片时若窗末日在全历史的有效 bar 序号 `<= warmup_bars` 则为 true。

**补进 Task 2/4：** `slice_strategy1` 每本账加 `"warmup": bool`（窗末日有效 bar 计数 ≤ `warmup_bars`）。`strategy1_status.warmup` 从 book 带出。前端 `warmup===true` 用 `strategy1.warmup`，否则 `strategy1.note`，`{name, position, cell, action}` 从 i18n 填。`none` 的 cell 文案为 `none`，action 可空字符串（`strategy1.action.none`: `""`）。**五语补 `strategy1.action.none`。**

- [ ] **Step 6: Manual check list（无浏览器自动化则按验收）**

- 五选一下拉；策略1 三图有灰带/箭头；融资图无。
- 买红上卖绿下；反手一根新方向箭头。
- 切 3M/10Y 同一日格子不改（需 rebuild cache 后）。
- 背离 overlay 行为与现在相同。

本地验证：`conda run -n web4_vi python -m pytest tests/test_strategy1.py tests/test_series.py tests/test_api_routes.py tests/test_i18n.py tests/test_config.py -v`

部署后对本机跑一次 cache 重建（现有 `jobs.markets_cache_rebuild` / 刷新），旧 cache 无 `strategy1` 时 API 已空列表不 500。

- [ ] **Step 7: Commit**

```bash
git add web/app.js web/styles.css web/i18n/*.json metrics/strategy1.py api/schemas.py api/routes.py
git commit -m "feat(strategy1): chart arrows, hold shading, status line"
```

---

## Spec coverage

| Spec | Task |
|---|---|
| §3 收盘 ATR、Donchian、粘性、W/L | 2 |
| §4 四格顺序 | 2 |
| §5 三本账 / 反手 / holds | 2 |
| §6 config | 1 |
| §7 cache + API overlay | 3, 4 |
| §8 前端 | 5, 6 |
| §9 测试清单 | 2–4 |
| 无回测 / 无通道线 / 融资图不画 | 6（不实现） |

## Placeholder scan

无 TBD。`warmup` 旗在 Task 6 Step 5 回写 Task 2 返回值：实现 Task 2 时 **直接带上 `warmup`**，避免二次返工。
