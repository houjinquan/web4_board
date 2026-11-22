# IBIT×MSTR 双价格与同信号双收益 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在 `us_ibit_bitvx` 详情页叠加 MSTR 收盘价，并用同一套 IBIT 策略买卖点回放 IBIT 与 MSTR 两条策略收益曲线。

**Architecture:** MSTR 走 BRK 式 sidecar parquet；cache/series 只对 `us_ibit_bitvx` 嵌入对齐后的 `mstr_close` 与并行的 `mstr_strategy_windows`。回放复用 `simulate_marker_window`（海龟先把 fills 收成 markers，缺收盘日顺延）。前端在 `#chart-u` 加右轴折线，在现有策略收益区下方加专用双曲线图。

**Tech Stack:** Python 3.11、yfinance、现有 `metrics.window_return`、vanilla ES modules、ECharts、pytest、五份 `web/i18n/*.json`。

**Spec:** `docs/superpowers/specs/2026-11-22-web4-board-ibit-mstr-pair-design.md`

## Global Constraints

- 只碰 `us_ibit_bitvx`；不进 `markets.json`；图例固定 `IBIT` / `MSTR`。
- 成交时钟：收盘对收盘，`FEE_BPS = 2`；海龟不跟 IBIT 成交价。
- 日期轴 = IBIT `dates`；缺 MSTR 收盘则价格 `null`，成交顺延到下一有价日。
- 双收益从 range 内双腿都有有效收盘的首日共同从 0 起算。
- MSTR 刷新失败只打日志，不挡行情。
- 测试命令前缀：`conda run -n web4_vi python -m pytest …`
- 不提交 git，除非用户另外要求。

## Review Focus

- 有成交量副图时，MSTR 右轴必须挂在价格 grid，不得占用成交量 yAxis。Task 5 用带 volume 的 series 钉住。
- 信号日无 MSTR 收盘时，成交落在其后第一个有价日，且费率仍按一次换手计。Task 2 钉住。
- 海龟 fills 含 `add` 时，MSTR 侧只反映净仓位变化时点，不用 IBIT `price`。Task 2 钉住。
- `mstr.parquet` 缺失时 series 仍 200，且无折线、无专用收益图。Task 3 + Task 6 钉住。
- 换 overlay / range 时双收益与主图 marker 同源；旧请求不得盖新图。Task 6 钉住。

---

### Task 1: MSTR sidecar ingest

**Files:**
- Create: `ingest/mstr.py`
- Modify: `tests/conftest.py`（stub `refresh_mstr_price`，与 BRK stub 并列）
- Test: `tests/test_mstr_ingest.py`
- Modify: `docs/data_ingest/CURRENT.md`（旁路表加一行 MSTR）

**Interfaces:**
- Consumes: `ingest.yahoo._normalize_yahoo_ohlc`、`config.load_settings`
- Produces:
  - `MSTR_SYMBOL = "MSTR"`
  - `mstr_parquet_path(data_dir: Path) -> Path` → `data/parquet/mstr.parquet`
  - `read_mstr(data_dir: Path) -> pd.DataFrame`（空时列 `date, open, high, low, close`）
  - `refresh_mstr_price(data_dir: Path, settings: Settings | None = None) -> None`

- [ ] **Step 1: Write the failing test**

```python
def test_read_mstr_empty_and_roundtrip(tmp_path, monkeypatch):
    from ingest import mstr as mstr_mod

    empty = mstr_mod.read_mstr(tmp_path)
    assert list(empty.columns) == ["date", "open", "high", "low", "close"]
    assert empty.empty

    import pandas as pd
    frame = pd.DataFrame(
        {
            "date": pd.to_datetime(["2024-01-02", "2024-01-03"]),
            "open": [100.0, 110.0],
            "high": [105.0, 115.0],
            "low": [99.0, 109.0],
            "close": [104.0, 112.0],
        }
    )
    monkeypatch.setattr(mstr_mod, "_fetch", lambda start: frame)
    mstr_mod.refresh_mstr_price(tmp_path)
    out = mstr_mod.read_mstr(tmp_path)
    assert len(out) == 2
    assert float(out["close"].iloc[-1]) == 112.0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi python -m pytest tests/test_mstr_ingest.py::test_read_mstr_empty_and_roundtrip -v`

Expected: FAIL（模块不存在）

- [ ] **Step 3: Implement `ingest/mstr.py` mirroring `ingest/brk.py`**

符号 `MSTR`；路径 `mstr.parquet`；逻辑同 `refresh_brk_price` / `read_brk`。

- [ ] **Step 4: Run test to verify it passes**

Run: `conda run -n web4_vi python -m pytest tests/test_mstr_ingest.py -v`

Expected: PASS

- [ ] **Step 5: Stub in conftest + note in data_ingest CURRENT**

`conftest` 对 `api.refresh_service.refresh_mstr_price` 打空 stub（refresh 接线在 Task 4）。`docs/data_ingest/CURRENT.md` 旁路段落写明 `mstr.parquet` / Yahoo `MSTR` / 仅 `us_ibit_bitvx`。

- [ ] **Step 6: Do not commit**

---

### Task 2: 对齐、顺延 marker、双曲线回放

**Files:**
- Create: `metrics/mstr_pair.py`
- Test: `tests/test_mstr_pair.py`

**Interfaces:**
- Consumes: `metrics.window_return.simulate_marker_window`、`FEE_BPS`
- Produces:
  - `align_closes_to_dates(dates: Sequence[str], frame_dates: Sequence[str], closes: Sequence[Any]) -> list[float | None]`
  - `defer_markers_to_closes(markers: Sequence[dict], closes: Sequence[float | None], dates: Sequence[str]) -> list[dict]`
  - `markers_from_turtle_fills(fills: Sequence[dict]) -> list[dict]`（由 `units_after` / kind 推出 `open|close|reverse` + `side`；忽略 fill `price`）
  - `joint_rebase_curves(ibit_curve, mstr_curve, ibit_closes, mstr_closes) -> tuple[list, list]`（双腿都有价的首日前为 `None`，该日两者为 `0.0`，之后为相对该日权益的收益）
  - `simulate_mstr_marker_window(dates, mstr_closes, markers, *, fee_bps=FEE_BPS) -> dict`（先 `defer_markers_to_closes` 再 `simulate_marker_window`）

- [ ] **Step 1: Write the failing tests**

钉住至少：

1. `align_closes_to_dates`：中间缺日 → `None`。
2. `defer_markers_to_closes`：marker 在缺收盘日 → 挪到下一有价日；连续两日缺收盘只产生一笔。
3. `markers_from_turtle_fills`：`open` 后 `add` 不新增 marker；`close` 产生平仓 marker；断言不含 IBIT price 字段依赖。
4. `joint_rebase_curves`：前段一侧缺失时两侧 `None`，共同首日均为 `0.0`。

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi python -m pytest tests/test_mstr_pair.py -v`

Expected: FAIL

- [ ] **Step 3: Implement `metrics/mstr_pair.py`**

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi python -m pytest tests/test_mstr_pair.py -v`

Expected: PASS

- [ ] **Step 5: Do not commit**

---

### Task 3: series / cache / API 嵌入

**Files:**
- Modify: `metrics/series.py`（仅 `market_id == "us_ibit_bitvx"` 时读 MSTR 并写入字段）
- Modify: `api/routes.py`（组装 `mstr_strategy_windows`；切 range 时与 `strategy_windows` 同步）
- Modify: `api/schemas.py`（若响应模型列字段）
- Test: `tests/test_api_routes.py` 或 `tests/test_mstr_series.py`

**Interfaces:**
- Consumes: `read_mstr`、`align_closes_to_dates`、`simulate_mstr_marker_window`、`markers_from_turtle_fills`、`joint_rebase_curves`、现有 `_strategy_windows_for_series`
- Produces: `us_ibit_bitvx` series 含：
  - `mstr_close: list[float | null]`（与 `dates` 等长）
  - `mstr_available: bool`
  - 经 API 后 `mstr_strategy_windows[overlay] = { curve, metrics }`，其中 `curve` 已与对应 IBIT `strategy_windows[overlay].curve` 做 `joint_rebase`（IBIT 曲线若需展示在专用图，用 rebase 后的副本，**不要**改写现有 `strategy_windows` 里给原收益图用的 curve）

专用图 IBIT 腿：从原 `strategy_windows[overlay]` 复制 curve 后与 MSTR 一起 rebase，放进 `mstr_strategy_windows` 结构时建议形状：

```python
mstr_strategy_windows[overlay] = {
  "ibit_curve": [...],   # rebase 后
  "mstr_curve": [...],   # rebase 后
  "ibit_metrics": {...}, # 基于 rebase 后权益重算或窗口 metrics 的展示用副本
  "mstr_metrics": {...},
}
```

若重算 metrics 成本高：允许 `ibit_metrics` 直接用原 window `metrics`，`mstr_metrics` 用 MSTR simulate 的 `metrics`，但 **curve 必须 joint rebase**。计划选定：**curve joint rebase；metrics 各用各自 simulate 的原始 metrics**（实现简单、与「各自策略收益」语义一致）。前端 metrics 条读 `ibit_metrics`/`mstr_metrics`。

- [ ] **Step 1: Write the failing API/series test**

对种了 IBIT cache + 最小 `mstr.parquet` 的 fixture：`GET /api/markets/us_ibit_bitvx/series?range=1Y&overlays=p_v_link_ol` 含 `mstr_available is True`、`len(mstr_close)==len(dates)`、`mstr_strategy_windows["p_v_link_ol"]` 有 `mstr_curve` 与 `ibit_curve`。无 mstr 文件时 `mstr_available is False` 且 `mstr_strategy_windows == {}`。其他市场（如 `us_spx_vix`）响应无这些字段或为空。

- [ ] **Step 2: Run test to verify it fails**

- [ ] **Step 3: Wire series + routes**

`build_series_payload` 在 `us_ibit_bitvx` 时 `read_mstr` → align。`market_series` 在算完 `strategy_windows` 后，对每个 overlay：取 markers（海龟用 `markers_from_turtle_fills`），`simulate_mstr_marker_window`，再 `joint_rebase_curves` 写入 `mstr_strategy_windows`。

- [ ] **Step 4: Run tests to verify they pass**

- [ ] **Step 5: Do not commit**

---

### Task 4: 刷新接线

**Files:**
- Modify: `api/refresh_service.py`（三处 BRK 旁加 MSTR：批量含 asset、单卡 `us_ibit_bitvx`）
- Modify: `tests/test_refresh_service.py`
- Modify: `tests/conftest.py`（确认 stub 生效）

**Interfaces:**
- Consumes: `ingest.mstr.refresh_mstr_price`
- Produces: 与 spec 刷新时机一致；失败 `logger.warning`，可记入 `failed` 列表 id=`mstr`（仿 `brk_b`）但不中断后续市场。

- [ ] **Step 1: Write failing refresh tests**（asset 板刷新调用 MSTR；纯 index 板不调用；单卡 `us_ibit_bitvx` 调用）

- [ ] **Step 2: Run to verify fail**

- [ ] **Step 3: Implement hooks**

- [ ] **Step 4: Run to verify pass**

- [ ] **Step 5: Do not commit**

---

### Task 5: `#chart-u` MSTR 折线 + 买卖点

**Files:**
- Modify: `web/js/risk.js`（`renderCandles` 或调用处传入 MSTR；仅 `us_ibit_bitvx`）
- Modify: `web/js/charts.js`（若轴/tooltip 辅助需要）
- Test: 现有前端静态断言测试（若有 `test_i18n` / UI 字符串检查）或新增最小 node/纯函数测；至少用 pytest 扫 `risk.js` 含 `MSTR` / `mstr_close` 引用

**Interfaces:**
- Consumes: series.`mstr_close`、`mstr_available`、现有 `p_v_link_markers`
- Produces: 价格 grid 右轴 + `name: "MSTR"` 折线；MSTR `markPoint` 与 IBIT 同源日期；无第二套 `markArea`

- [ ] **Step 1: Write failing assertion test**（源码含右轴 / `mstr_close` 消费）

- [ ] **Step 2: Implement chart overlay**

有 volume 时 yAxis 顺序约定：`[priceLeft@grid0, volume@grid1, mstrRight@grid0]`，MSTR series `yAxisIndex` 指向 mstrRight；`dataZoom` x 轴联动保持原样。

- [ ] **Step 3: Run tests**

- [ ] **Step 4: Do not commit**

---

### Task 6: 专用双收益图

**Files:**
- Modify: `web/js/strategyReturn.js` 或新建 `web/js/mstrPairReturn.js`（推荐新建，避免继续膨胀）
- Modify: `web/js/risk.js`（`marketDetailChartsHtml` 在 strategy-return 后插入容器；`paintMarketStrategyReturn` 旁调用 paint）
- Modify: `web/styles.css`（间距）
- Modify: `web/i18n/*.json`（标题等；图例 `IBIT`/`MSTR` 可硬编码，标题键如 `returns.mstrPairTitle`）
- Test: `tests/test_i18n.py` 钉五语新键；可选纯函数测 rebase 已在 Task 2

**Interfaces:**
- Consumes: `mstr_strategy_windows[overlay]`、`appState.overlay`、`appState.range`、现有 marker 绘制辅助
- Produces: `#mstr-pair-return` section；双曲线 + 双端 marker + 双列 metrics；无 overlay 或 `!mstr_available` 时 `hidden`

- [ ] **Step 1: Write failing i18n / DOM id tests**

- [ ] **Step 2: Implement section HTML + paint**

- [ ] **Step 3: Run `test_i18n` + 相关 pytest**

- [ ] **Step 4: Do not commit**

---

### Task 7: 文档收尾与手工验收清单

**Files:**
- Modify: `docs/data_ingest/CURRENT.md`（若 Task 1 未写全）
- Modify: `README.md`（资产板比特币详情一句：可叠 MSTR）

- [ ] **Step 1: 补文档**

- [ ] **Step 2: 手工验收清单写进 plan 底部（已写）**

- [ ] **Step 3: Do not commit**

**手工验收：**

1. 刷新资产板或 `us_ibit_bitvx` 后存在 `data/parquet/mstr.parquet`。
2. rebuild `us_ibit_bitvx` cache。
3. 打开 `#/m/us_ibit_bitvx`：主图有 MSTR 折线与右轴；有量时量轴仍正常。
4. 选 `P_V_LINK_OL`：下方专用图两条曲线 + 双 metrics；买卖点日期与主图一致。
5. 切唐奇安 / 海龟：专用图跟随；现有策略收益图行为不变。
6. 删/改名 `mstr.parquet` 后刷新页：IBIT 正常，无 MSTR 线、无专用图。

---

## Self-review notes

- Spec 全覆盖：sidecar、主图、时钟、全 overlay、专用图、API 字段、降级、刷新均有 task。
- `joint_rebase` 不改写原 `strategy_windows`，避免破坏现有收益图。
- 成交量与右轴冲突写进 Review Focus + Task 5。
