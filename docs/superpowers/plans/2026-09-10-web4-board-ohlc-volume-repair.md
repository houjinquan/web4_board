# Web4 Board 标的 OHLC 修复与成交量入库 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 审计并修复 7 对标的缺 OHLC 的坏行，入库 `underlying_volume`，并用字段级合并阻止 close-only 冲掉完整 K 线；日常 overlap 内坏行自动升 backfill。

**Architecture:** `upsert_bars` 改为按日字段级合并（唯一写入口）。Ingest（Yahoo / iFinD / AKShare）拉标的时顺带取 volume。新增 `jobs.audit_ohlc` / `jobs.repair_ohlc`；`refresh_market` 在 `needs_ohlc_backfill`（仅标的）或 overlap 坏行时升 `mode=backfill`。本轮不改前端、不自动 sync。

**Tech Stack:** Python 3.11（conda `web4_vi`）、pytest、pandas、parquet；CLI via `python -m jobs.*`。

## Global Constraints

- 规格真源：`docs/superpowers/specs/2026-09-10-web4-board-ohlc-volume-repair-design.md`
- **仅**使用 conda `web4_vi`：`conda run -n web4_vi python -m pytest …`
- 缺陷 = 标的缺 open/high/low 任一；**不**把 vol 缺 OHLC 当缺陷
- 只存 `underlying_volume`；无量不失败；不进 UI / series JSON
- 字段级合并：O/H/L/volume 空不盖非空；close 新非空可盖旧；volume 有效值（非空且 ≠0）优先于无效
- 定点 = 全窗 backfill + 合并，**不删** parquet；repair **不** `maybe_auto_sync`
- 验收：全历史标的 OHLC ≥99%；近 1Y = 100%；volume 只报告
- 用户未要求时可暂缓 git commit，但步骤仍写出

---

## File Structure

```text
storage/parquet_store.py     + underlying_volume；字段级合并；quality helpers；needs_ohlc_backfill 仅标的
storage/ohlc_audit.py        NEW：单市场审计 dict（供 CLI 与测试）
ingest/yahoo.py              Volume → volume；pair 映射 underlying_volume
ingest/ifund.py              ohlc_frame 取 vol 列；pair 写入 underlying_volume
ingest/akshare_cn.py         ETF 成交量 → underlying_volume
ingest/vol_indices.py        rename_ohlc_prefix 保留 underlying 的 volume
ingest/orchestrator.py       overlap 坏行 → 二次 backfill
jobs/audit_ohlc.py           NEW CLI
jobs/repair_ohlc.py          NEW CLI（无 auto sync）
tests/test_parquet_store.py  合并 / needs_ohlc / volume
tests/test_ohlc_audit.py     NEW
tests/test_yahoo_ingest.py   volume
tests/test_ifund.py          volume
tests/test_akshare_ingest.py volume
tests/test_orchestrator_ifund.py  overlap 升级；needs 语义
tests/test_vol_indices.py    rename 保留 volume（若缺则补）
README.md                    审计/修复命令与合并说明
```

不改：`metrics/series.py`、`web/`、宏观、融资比、阿里云 ingest 开关。

---

### Task 1: 字段级合并 + `underlying_volume` + 质量辅助

**Files:**
- Modify: `storage/parquet_store.py`
- Modify: `tests/test_parquet_store.py`

**Interfaces:**
- Produces:
  - `OPTIONAL_VOLUME = ("underlying_volume",)`
  - `_ensure_optional_columns(df) -> DataFrame`（原 `_ensure_ohlc` 扩展，保证 OPTIONAL_OHLC + OPTIONAL_VOLUME）
  - `merge_bars_frames(existing: pd.DataFrame, incoming: pd.DataFrame) -> pd.DataFrame`
  - `underlying_bad_mask(df: pd.DataFrame) -> pd.Series`（bool，与行对齐）
  - `volume_coverage(df: pd.DataFrame) -> float`
  - `ohlc_coverage_since(df: pd.DataFrame, since: pd.Timestamp) -> float`
  - `needs_ohlc_backfill(df, min_coverage=0.8) -> bool`：**仅** `ohlc_row_coverage(df, "underlying") < min_coverage`
  - `upsert_bars` 改为调用 `merge_bars_frames`，不再 `drop_duplicates(keep="last")`

- [ ] **Step 1: Write failing tests**

在 `tests/test_parquet_store.py` 追加（并改写旧 `needs_ohlc` 测试）：

```python
from storage.parquet_store import (
    merge_bars_frames,
    needs_ohlc_backfill,
    ohlc_coverage_since,
    underlying_bad_mask,
    upsert_bars,
    volume_coverage,
)


def test_merge_preserves_ohlc_when_incoming_close_only():
    existing = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-06-27"]),
            "underlying_open": [7400.0],
            "underlying_high": [7500.0],
            "underlying_low": [7300.0],
            "underlying_close": [7450.0],
            "underlying_volume": [1.2e9],
            "vol_close": [20.0],
            "source": ["yahoo"],
        }
    )
    incoming = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-06-27"]),
            "underlying_close": [7460.84],
            "vol_close": [21.0],
            "source": ["investing_api:x"],
        }
    )
    out = merge_bars_frames(existing, incoming)
    row = out.iloc[0]
    assert row["underlying_open"] == 7400.0
    assert row["underlying_high"] == 7500.0
    assert row["underlying_low"] == 7300.0
    assert row["underlying_close"] == 7460.84
    assert row["underlying_volume"] == 1.2e9
    assert row["vol_close"] == 21.0
    assert row["source"] == "investing_api:x"


def test_merge_fills_missing_high_from_incoming():
    existing = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-06-27"]),
            "underlying_close": [7460.84],
            "vol_close": [20.0],
            "source": ["yahoo"],
        }
    )
    incoming = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-06-27"]),
            "underlying_open": [7400.0],
            "underlying_high": [7500.0],
            "underlying_low": [7300.0],
            "underlying_close": [7460.84],
            "vol_close": [20.0],
            "source": ["yahoo"],
        }
    )
    row = merge_bars_frames(existing, incoming).iloc[0]
    assert row["underlying_high"] == 7500.0


def test_merge_keeps_effective_volume_over_zero():
    existing = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-06-27"]),
            "underlying_close": [100.0],
            "underlying_volume": [500.0],
            "vol_close": [20.0],
            "source": ["yahoo"],
        }
    )
    incoming = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-06-27"]),
            "underlying_close": [100.0],
            "underlying_volume": [0.0],
            "vol_close": [20.0],
            "source": ["yahoo"],
        }
    )
    assert merge_bars_frames(existing, incoming).iloc[0]["underlying_volume"] == 500.0


def test_upsert_close_only_does_not_wipe_ohlc(tmp_path):
    full = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-06-27"]),
            "underlying_open": [1.0],
            "underlying_high": [3.0],
            "underlying_low": [0.5],
            "underlying_close": [2.0],
            "vol_close": [10.0],
            "source": ["yahoo"],
        }
    )
    upsert_bars("hk_hscei_vhscei", full, tmp_path)
    upsert_bars(
        "hk_hscei_vhscei",
        pd.DataFrame(
            {
                "date": pd.to_datetime(["2026-06-27"]),
                "underlying_close": [2.5],
                "vol_close": [11.0],
                "source": ["yahoo"],
            }
        ),
        tmp_path,
    )
    row = read_bars("hk_hscei_vhscei", tmp_path).iloc[0]
    assert row["underlying_open"] == 1.0
    assert row["underlying_close"] == 2.5


def test_needs_ohlc_backfill_ignores_vol_gaps():
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-08-08"]),
            "underlying_open": [100.0],
            "underlying_high": [101.0],
            "underlying_low": [99.0],
            "underlying_close": [100.5],
            "vol_close": [20.5],
            "source": ["yahoo"],
        }
    )
    assert needs_ohlc_backfill(df) is False


def test_needs_ohlc_backfill_when_underlying_incomplete():
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-08-08"]),
            "underlying_close": [100.5],
            "vol_open": [20.0],
            "vol_high": [21.0],
            "vol_low": [19.5],
            "vol_close": [20.5],
            "source": ["yahoo"],
        }
    )
    assert needs_ohlc_backfill(df) is True


def test_underlying_bad_mask_and_coverages():
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2025-01-02", "2026-06-27"]),
            "underlying_open": [1.0, pd.NA],
            "underlying_high": [2.0, pd.NA],
            "underlying_low": [0.5, pd.NA],
            "underlying_close": [1.5, 7460.84],
            "underlying_volume": [100.0, pd.NA],
            "vol_close": [10.0, 20.0],
            "source": ["yahoo", "yahoo"],
        }
    )
    mask = underlying_bad_mask(df)
    assert list(mask.astype(bool)) == [False, True]
    assert volume_coverage(df) == 0.5
    assert ohlc_coverage_since(df, pd.Timestamp("2026-01-01")) == 0.0
```

将原 `test_needs_ohlc_backfill_when_vol_open_missing` **删除或改名**为上面的 `test_needs_ohlc_backfill_when_underlying_incomplete`（close-only 行仍应 True，因标的也不完整）。原 `test_needs_ohlc_backfill_false_when_complete` 保留。

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi python -m pytest tests/test_parquet_store.py::test_merge_preserves_ohlc_when_incoming_close_only tests/test_parquet_store.py::test_upsert_close_only_does_not_wipe_ohlc tests/test_parquet_store.py::test_needs_ohlc_backfill_ignores_vol_gaps -v`

Expected: FAIL（`merge_bars_frames` 未定义或旧 `keep=last` 冲掉 OHLC）

- [ ] **Step 3: Implement**

在 `storage/parquet_store.py` 中：

1. 增加 `OPTIONAL_VOLUME = ("underlying_volume",)`；`_ensure_ohlc` 改名为 `_ensure_optional_columns`（或内部调用扩展），对 OPTIONAL_OHLC + OPTIONAL_VOLUME 补 `pd.NA`。
2. 实现合并辅助：

```python
def _is_effective_volume(val) -> bool:
    if pd.isna(val):
        return False
    try:
        return float(val) != 0.0
    except (TypeError, ValueError):
        return False


def _prefer_optional(old, new):
    if pd.isna(new):
        return old
    if pd.isna(old):
        return new
    return new


def _prefer_volume(old, new):
    if _is_effective_volume(new):
        return new
    if _is_effective_volume(old):
        return old
    if pd.isna(new):
        return old
    return new


def _prefer_close(old, new):
    if pd.isna(new):
        return old
    return new


def merge_bars_frames(existing: pd.DataFrame, incoming: pd.DataFrame) -> pd.DataFrame:
    """按 date 字段级合并；incoming 独有日期整行采用。"""
    if existing.empty:
        return _ensure_optional_columns(incoming.copy()).sort_values("date").reset_index(drop=True)
    if incoming.empty:
        return _ensure_optional_columns(existing.copy()).sort_values("date").reset_index(drop=True)

    left = _ensure_optional_columns(existing).drop_duplicates("date", keep="last").set_index("date")
    right = _ensure_optional_columns(incoming).drop_duplicates("date", keep="last").set_index("date")
    records = []
    for dt in left.index.union(right.index).sort_values():
        if dt not in right.index:
            rec = left.loc[dt].to_dict()
            rec["date"] = dt
            records.append(rec)
            continue
        if dt not in left.index:
            rec = right.loc[dt].to_dict()
            rec["date"] = dt
            records.append(rec)
            continue
        o = left.loc[dt]
        n = right.loc[dt]
        rec: dict = {"date": dt}
        adopted = False
        for col in OPTIONAL_OHLC:
            val = _prefer_optional(o[col], n[col])
            rec[col] = val
            if not pd.isna(n[col]) and (pd.isna(o[col]) or val == n[col]):
                adopted = True
        rec["underlying_volume"] = _prefer_volume(o["underlying_volume"], n["underlying_volume"])
        if _is_effective_volume(n["underlying_volume"]) and rec["underlying_volume"] == n["underlying_volume"]:
            adopted = True
        for col in ("underlying_close", "vol_close"):
            rec[col] = _prefer_close(o[col], n[col])
            if not pd.isna(n[col]):
                adopted = True
        rec["source"] = n["source"] if adopted else o["source"]
        records.append(rec)
    return pd.DataFrame(records).sort_values("date").reset_index(drop=True)
```

3. `upsert_bars`：

```python
def upsert_bars(market_id: str, df: pd.DataFrame, data_dir: Path) -> None:
    if df.empty:
        return
    incoming = df.copy()
    for col in REQUIRED_COLUMNS:
        if col not in incoming.columns:
            raise ValueError(f"Missing column {col}")
    incoming["date"] = pd.to_datetime(incoming["date"]).dt.normalize()
    incoming = _ensure_optional_columns(incoming)
    existing = read_bars(market_id, data_dir)
    merged = merge_bars_frames(existing, incoming)
    path = _parquet_path(data_dir, market_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    merged.to_parquet(path, index=False)
```

4. Quality helpers：

```python
def underlying_bad_mask(df: pd.DataFrame) -> pd.Series:
    df = _ensure_optional_columns(df)
    has_close = df["underlying_close"].notna()
    incomplete = (
        df["underlying_open"].isna()
        | df["underlying_high"].isna()
        | df["underlying_low"].isna()
    )
    return has_close & incomplete


def volume_coverage(df: pd.DataFrame) -> float:
    df = _ensure_optional_columns(df)
    has_close = df["underlying_close"].notna()
    n = int(has_close.sum())
    if n == 0:
        return 0.0
    vol = df.loc[has_close, "underlying_volume"]
    effective = vol.notna() & (pd.to_numeric(vol, errors="coerce") != 0)
    return float(effective.mean())


def ohlc_coverage_since(df: pd.DataFrame, since: pd.Timestamp) -> float:
    df = _ensure_optional_columns(df)
    sub = df[df["date"] >= pd.Timestamp(since).normalize()]
    return ohlc_row_coverage(sub, "underlying")


def needs_ohlc_backfill(df: pd.DataFrame, min_coverage: float = 0.8) -> bool:
    if df.empty:
        return False
    return ohlc_row_coverage(df, "underlying") < min_coverage
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `conda run -n web4_vi python -m pytest tests/test_parquet_store.py -v`

Expected: PASS（含既有 incremental 测试）

- [ ] **Step 5: Commit**

```bash
git add storage/parquet_store.py tests/test_parquet_store.py
git commit -m "fix(storage): field-merge bars so close-only cannot wipe OHLC"
```

---

### Task 2: Ingest 写入 `underlying_volume`

**Files:**
- Modify: `ingest/yahoo.py`
- Modify: `ingest/ifund.py`
- Modify: `ingest/akshare_cn.py`
- Modify: `ingest/vol_indices.py`（`rename_ohlc_prefix`）
- Modify: `tests/test_yahoo_ingest.py`
- Modify: `tests/test_ifund.py`
- Modify: `tests/test_akshare_ingest.py`
- Modify: `tests/test_vol_indices.py`（若无 volume 断言则追加）

**Interfaces:**
- Consumes: parquet 可选列 `underlying_volume`
- Produces: 各 fetch 路径在有量时带 `underlying_volume`；无则缺列（upsert 补 NA）

- [ ] **Step 1: Write failing tests**

`tests/test_yahoo_ingest.py`：

```python
def test_fetch_yahoo_pair_includes_underlying_volume(monkeypatch):
    def fake_download(tickers, start, end, progress=False, auto_adjust=False):
        idx = pd.date_range("2026-08-01", periods=2, freq="B")
        # fetch_yahoo_ohlc 对单 symbol 调用；按 symbol 返回
        sym = tickers
        return pd.DataFrame(
            {
                "Open": [100.0, 101.0],
                "High": [101.0, 103.0],
                "Low": [99.0, 100.5],
                "Close": [100.5, 102.0],
                "Volume": [1_000_000.0, 1_100_000.0],
            },
            index=idx,
        )

    monkeypatch.setattr("ingest.yahoo.yf.download", fake_download)
    result = fetch_yahoo_pair("^GSPC", "^VIX", start="2026-08-01")
    assert result.ok
    assert "underlying_volume" in result.bars.columns
    assert result.bars.iloc[-1]["underlying_volume"] == 1_100_000.0
```

`tests/test_ifund.py`：

```python
def test_ohlc_frame_from_ifund_keeps_volume():
    raw = pd.DataFrame(
        {
            "time": ["2026-08-03"],
            "ths_open_price_index": [100.0],
            "ths_high_price_index": [102.0],
            "ths_low_index": [99.0],
            "ths_close_price_index": [101.0],
            "ths_vol_index": [12345.0],
        }
    )
    out = ohlc_frame_from_ifund(raw)
    assert out.iloc[0]["volume"] == 12345.0
```

并追加 `test_fetch_ifund_pair_maps_underlying_volume`：monkeypatch `_ds` / session 过重时可只测 rename 路径——在 `fetch_ifund_spx_vix_pair` 测试里用 monkeypatch `ohlc_frame_from_ifund` 返回带 volume 的 spx。若现有无 pair 单测，最小做法：

```python
def test_ifund_pair_rename_includes_volume(monkeypatch):
    spx = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-08-03"]),
            "open": [100.0],
            "high": [101.0],
            "low": [99.0],
            "close": [100.5],
            "volume": [999.0],
        }
    )
    vix = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-08-03"]),
            "open": [15.0],
            "high": [16.0],
            "low": [14.0],
            "close": [15.5],
        }
    )
    monkeypatch.setattr("ingest.ifund.ifund_credentials", lambda: ("u", "p"))
    monkeypatch.setattr(
        "ingest.ifund._ifund_session",
        __import__("contextlib").contextmanager(lambda: (yield None)),
    )
    calls = {"n": 0}

    def fake_ds(*a, **k):
        calls["n"] += 1
        return spx if calls["n"] == 1 else vix

    monkeypatch.setattr("ingest.ifund._ds", fake_ds)
    monkeypatch.setattr(
        "ingest.ifund.ohlc_frame_from_ifund",
        lambda raw: raw if "close" in raw.columns else raw,
    )
    from ingest.ifund import fetch_ifund_spx_vix_pair

    # 若 _ds+ohlc 链路难 stub，改为直接断言 rename 逻辑的小纯函数，或简化为只测 ohlc_frame volume 列 + 手工 rename 断言
```

**务实切法（推荐写入实现）：**  
- 单测 `ohlc_frame_from_ifund` 含 `volume`  
- 单测 `fetch_yahoo_pair` 含 `underlying_volume`  
- AKShare：`fetch_etf_history` mock 东财表含「成交量」→ 结果有 `underlying_volume`  
- `rename_ohlc_prefix`：输入含 `volume` 且 prefix=`underlying` → 输出含 `underlying_volume`

`tests/test_akshare_ingest.py`：

```python
def test_fetch_etf_history_maps_volume(monkeypatch):
    raw = pd.DataFrame(
        {
            "日期": ["2026-08-03"],
            "开盘": [1.0],
            "最高": [1.2],
            "最低": [0.9],
            "收盘": [1.1],
            "成交量": [888.0],
        }
    )
    monkeypatch.setattr("ingest.akshare_cn._fetch_etf_em", lambda *a, **k: raw)
    monkeypatch.setattr(
        "ingest.akshare_cn._fetch_etf_sina",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("skip")),
    )
    df, src = fetch_etf_history("510050", "2026-01-01")
    assert src == "akshare_em"
    assert df.iloc[0]["underlying_volume"] == 888.0
```

`tests/test_vol_indices.py`：

```python
def test_rename_ohlc_prefix_keeps_underlying_volume():
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-08-03"]),
            "open": [1.0],
            "high": [2.0],
            "low": [0.5],
            "close": [1.5],
            "volume": [10.0],
        }
    )
    out = rename_ohlc_prefix(df, "underlying")
    assert out.iloc[0]["underlying_volume"] == 10.0
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `conda run -n web4_vi python -m pytest tests/test_yahoo_ingest.py::test_fetch_yahoo_pair_includes_underlying_volume tests/test_ifund.py::test_ohlc_frame_from_ifund_keeps_volume tests/test_akshare_ingest.py::test_fetch_etf_history_maps_volume tests/test_vol_indices.py::test_rename_ohlc_prefix_keeps_underlying_volume -v`

Expected: FAIL

- [ ] **Step 3: Implement**

`ingest/yahoo.py`：

```python
_OHLC_FIELDS = ("Open", "High", "Low", "Close", "Volume")
_OHLC_OUT = ("open", "high", "low", "close", "volume")
```

`_normalize_yahoo_ohlc` 已按 zip 映射，Volume 会进 `volume`。`fetch_yahoo_pair` 在 rename underlying 时加：

```python
u = u.rename(columns={..., "volume": "underlying_volume"})
# vol 侧的 volume 若存在则丢弃，不要写成 vol_volume
v = v.drop(columns=["volume"], errors="ignore")
```

`ingest/ifund.py` — `ohlc_frame_from_ifund`：

```python
vol_col = _pick_col(df, "ths_vol_index", "vol", "volume", "成交量")
...
"volume": pd.to_numeric(df[vol_col], errors="coerce") if vol_col else pd.NA,
```

空表 columns 改为含 `volume`。`fetch_ifund_spx_vix_pair` rename：

```python
u = spx.rename(columns={..., "volume": "underlying_volume"})
v = vix.drop(columns=["volume"], errors="ignore").rename(...)
```

`ingest/akshare_cn.py` — `fetch_etf_history` 的 rename 增加成交量 → `underlying_volume`，并加入 `keep`。

`ingest/vol_indices.py` — `rename_ohlc_prefix`：

```python
mapping = {..., "volume": f"{prefix}_volume"}
...
if prefix == "underlying" and f"{prefix}_volume" in out.columns:
    keep.append(f"{prefix}_volume")
```

- [ ] **Step 4: Run tests**

Run: `conda run -n web4_vi python -m pytest tests/test_yahoo_ingest.py tests/test_ifund.py tests/test_akshare_ingest.py tests/test_vol_indices.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add ingest/yahoo.py ingest/ifund.py ingest/akshare_cn.py ingest/vol_indices.py tests/test_yahoo_ingest.py tests/test_ifund.py tests/test_akshare_ingest.py tests/test_vol_indices.py
git commit -m "feat(ingest): map underlying volume from yahoo/ifind/akshare"
```

---

### Task 3: `refresh_market` overlap 坏行升 backfill

**Files:**
- Modify: `ingest/orchestrator.py`
- Modify: `tests/test_orchestrator_ifund.py`

**Interfaces:**
- Consumes: `needs_ohlc_backfill`, `underlying_bad_mask`, `read_bars`, `upsert_bars`
- Produces: `refresh_market` 在 intraday 成功写入后，若近 `ingest_overlap_days` 内仍有标的坏行，则再 `fetch_market_bars(..., mode="backfill")` + upsert + rebuild **一次**（避免循环）

- [ ] **Step 1: Write failing test**

```python
def test_refresh_market_backfills_when_overlap_still_bad(tmp_path, monkeypatch):
    last = date.today() - timedelta(days=1)
    # 已有完整历史，但 overlap 日缺 OHLC
    upsert_bars(
        "us_spx_vix",
        pd.DataFrame(
            {
                "date": pd.to_datetime([last.isoformat()]),
                "underlying_close": [90.0],
                "vol_close": [10.0],
                "source": ["yahoo"],
            }
        ),
        tmp_path,
    )
    # 先让 needs_ohlc_backfill 为 False：写入一条完整旧日 + 覆盖？ 
    # 更简单：monkeypatch needs_ohlc_backfill -> False，首轮 intraday 仍写入 close-only，
    # 然后断言第二次 fetch mode == backfill
    modes: list[str] = []

    def fake_fetch(market, settings, mode="intraday", data_dir=None):
        modes.append(mode)
        if mode == "intraday":
            bars = pd.DataFrame(
                {
                    "date": pd.to_datetime([last.isoformat()]),
                    "underlying_close": [91.0],
                    "vol_close": [11.0],
                    "source": ["yahoo"],
                }
            )
        else:
            bars = pd.DataFrame(
                {
                    "date": pd.to_datetime([last.isoformat()]),
                    "underlying_open": [90.0],
                    "underlying_high": [92.0],
                    "underlying_low": [89.0],
                    "underlying_close": [91.0],
                    "vol_close": [11.0],
                    "source": ["yahoo"],
                }
            )
        return IngestResult(
            bars,
            {"underlying_close": 91.0, "vol_close": 11.0},
            "yahoo",
            True,
        )

    monkeypatch.setattr("ingest.orchestrator.fetch_market_bars", fake_fetch)
    monkeypatch.setattr("ingest.orchestrator.needs_ohlc_backfill", lambda df: False)
    monkeypatch.setattr(
        "ingest.orchestrator.rebuild_market_cache",
        lambda *a, **k: {"market_id": "us_spx_vix"},
    )
    monkeypatch.setattr("ingest.orchestrator.write_market_cache", lambda *a, **k: None)
    market = get_market("us_spx_vix")
    assert refresh_market(market, tmp_path, load_settings(), mode="intraday")
    assert modes == ["intraday", "backfill"]
    out = read_bars("us_spx_vix", tmp_path)
    assert out.iloc[0]["underlying_high"] == 92.0
```

同时更新 `test_refresh_market_stays_intraday_when_ohlc_complete`：完整 OHLC 写入后不应二次 backfill（`modes == ["intraday"]`）。

更新 `test_refresh_market_backfills_when_ohlc_missing`：仍期望首轮直接 `backfill`（因 `needs_ohlc_backfill`）。

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi python -m pytest tests/test_orchestrator_ifund.py::test_refresh_market_backfills_when_overlap_still_bad -v`

Expected: FAIL（无二次 fetch）

- [ ] **Step 3: Implement**

在 `ingest/orchestrator.py` 的 `refresh_market`：

```python
from storage.parquet_store import (
    incremental_start,  # already
    needs_ohlc_backfill,
    read_bars,
    underlying_bad_mask,
    upsert_bars,
)

def _overlap_has_underlying_bad(bars: pd.DataFrame, settings: Settings) -> bool:
    if bars.empty:
        return False
    overlap = max(int(settings.ingest_overlap_days), 0)
    last = pd.Timestamp(bars["date"].max()).normalize()
    since = last - pd.Timedelta(days=overlap)
    window = bars[bars["date"] >= since]
    return bool(underlying_bad_mask(window).any())


def refresh_market(...):
    ...
    upsert_bars(market.id, result.bars, data_dir)
    if fetch_mode != "backfill":
        after = read_bars(market.id, data_dir)
        if _overlap_has_underlying_bad(after, settings):
            logger.info("overlap still has underlying OHLC gaps for %s; backfilling", market.id)
            bf = fetch_market_bars(market, settings, mode="backfill", data_dir=data_dir)
            if bf.ok and not bf.bars.empty:
                upsert_bars(market.id, bf.bars, data_dir)
                result = bf
    cache = rebuild_market_cache(...)
    ...
```

注意：首轮若已因 `needs_ohlc_backfill` 升为 backfill，则不再二次。

- [ ] **Step 4: Run tests**

Run: `conda run -n web4_vi python -m pytest tests/test_orchestrator_ifund.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add ingest/orchestrator.py tests/test_orchestrator_ifund.py
git commit -m "fix(ingest): backfill when overlap window still has bad OHLC"
```

---

### Task 4: `jobs.audit_ohlc` + `storage/ohlc_audit.py`

**Files:**
- Create: `storage/ohlc_audit.py`
- Create: `jobs/audit_ohlc.py`
- Create: `tests/test_ohlc_audit.py`

**Interfaces:**
- Produces:
  - `audit_market(market_id: str, data_dir: Path, sample_limit: int = 20) -> dict`
  - `audit_all(data_dir: Path, market_ids: list[str] | None = None) -> list[dict]`
  - CLI: `python -m jobs.audit_ohlc [--market ID]`；写 `data/cache/ohlc_audit.json`；退出 0（读失败非 0）

- [ ] **Step 1: Write failing tests**

```python
# tests/test_ohlc_audit.py
from pathlib import Path
import pandas as pd
from storage.ohlc_audit import audit_market
from storage.parquet_store import upsert_bars


def test_audit_market_counts_bad_rows(tmp_path):
    upsert_bars(
        "hk_hscei_vhscei",
        pd.DataFrame(
            {
                "date": pd.to_datetime(["2026-06-26", "2026-06-27"]),
                "underlying_open": [7400.0, pd.NA],
                "underlying_high": [7500.0, pd.NA],
                "underlying_low": [7300.0, pd.NA],
                "underlying_close": [7450.0, 7460.84],
                "underlying_volume": [1.0, pd.NA],
                "vol_close": [20.0, 21.0],
                "source": ["yahoo", "yahoo"],
            }
        ),
        tmp_path,
    )
    report = audit_market("hk_hscei_vhscei", tmp_path)
    assert report["rows"] == 2
    assert report["bad_rows"] == 1
    assert report["bad_samples"] == ["2026-06-27"]
    assert report["ohlc_coverage"] == 0.5
    assert 0.0 <= report["volume_coverage"] <= 1.0
```

- [ ] **Step 2: Run to verify fail**

Run: `conda run -n web4_vi python -m pytest tests/test_ohlc_audit.py -v`

Expected: FAIL（模块不存在）

- [ ] **Step 3: Implement**

`storage/ohlc_audit.py`：

```python
from __future__ import annotations
from datetime import date, timedelta
from pathlib import Path
import pandas as pd
from storage.parquet_store import (
    ohlc_coverage_since,
    ohlc_row_coverage,
    read_bars,
    underlying_bad_mask,
    volume_coverage,
)

def audit_market(market_id: str, data_dir: Path, sample_limit: int = 20) -> dict:
    df = read_bars(market_id, data_dir)
    if df.empty:
        return {
            "market_id": market_id,
            "rows": 0,
            "bad_rows": 0,
            "bad_pct": 0.0,
            "bad_first": None,
            "bad_last": None,
            "bad_samples": [],
            "ohlc_coverage": 0.0,
            "ohlc_coverage_1y": 0.0,
            "volume_coverage": 0.0,
        }
    mask = underlying_bad_mask(df)
    bad = df.loc[mask]
    samples = [
        pd.Timestamp(d).date().isoformat()
        for d in bad["date"].tolist()[:sample_limit]
    ]
    since = pd.Timestamp(date.today() - timedelta(days=365))
    n = len(df)
    b = int(mask.sum())
    return {
        "market_id": market_id,
        "rows": n,
        "bad_rows": b,
        "bad_pct": float(b / n) if n else 0.0,
        "bad_first": None if bad.empty else pd.Timestamp(bad["date"].min()).date().isoformat(),
        "bad_last": None if bad.empty else pd.Timestamp(bad["date"].max()).date().isoformat(),
        "bad_samples": samples,
        "ohlc_coverage": ohlc_row_coverage(df, "underlying"),
        "ohlc_coverage_1y": ohlc_coverage_since(df, since),
        "volume_coverage": volume_coverage(df),
    }


def audit_all(data_dir: Path, market_ids: list[str] | None = None) -> list[dict]:
    from config import load_markets
    ids = market_ids or [m.id for m in load_markets()]
    return [audit_market(mid, data_dir) for mid in ids]
```

`jobs/audit_ohlc.py`：argparse `--market`；打印表格；`json.dump` 到 `PROJECT_ROOT/data/cache/ohlc_audit.json`。

- [ ] **Step 4: Run tests**

Run: `conda run -n web4_vi python -m pytest tests/test_ohlc_audit.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add storage/ohlc_audit.py jobs/audit_ohlc.py tests/test_ohlc_audit.py
git commit -m "feat(jobs): add audit_ohlc for underlying candle gaps"
```

---

### Task 5: `jobs.repair_ohlc`

**Files:**
- Create: `jobs/repair_ohlc.py`
- Create: `tests/test_repair_ohlc.py`

**Interfaces:**
- Produces: CLI `python -m jobs.repair_ohlc (--all | --market ID)`；对目标调用 `refresh_market(..., mode="backfill")`；最后 `rebuild_summary`；**禁止**调用 `maybe_auto_sync`；用 `RefreshLock` 防并发

- [ ] **Step 1: Write failing test**

```python
def test_repair_ohlc_calls_backfill_without_sync(tmp_path, monkeypatch):
    from jobs import repair_ohlc as mod

    called = {"sync": 0, "modes": []}

    monkeypatch.setattr(mod, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(mod, "_data_dir", lambda: tmp_path)
    # lock: use real RefreshLock on tmp_path
    monkeypatch.setattr(
        mod,
        "load_markets",
        lambda: [type("M", (), {"id": "hk_hscei_vhscei"})()],
    )

    def fake_refresh(market, data_dir, settings=None, mode="intraday"):
        called["modes"].append(mode)
        return True

    monkeypatch.setattr(mod, "refresh_market", fake_refresh)
    monkeypatch.setattr(mod, "rebuild_summary", lambda *a, **k: {})
    monkeypatch.setattr(mod, "write_summary_cache", lambda *a, **k: None)

    def boom(*a, **k):
        called["sync"] += 1
        raise AssertionError("must not sync")

    monkeypatch.setattr(mod, "maybe_auto_sync", boom, raising=False)
    # 若未 import maybe_auto_sync，断言模块内无该调用即可
    assert mod.main(["--market", "hk_hscei_vhscei"]) == 0
    assert called["modes"] == ["backfill"]
    assert called["sync"] == 0
```

实现时 `main(argv: list[str] | None = None) -> int` 便于测试。

- [ ] **Step 2: Run to verify fail**

Run: `conda run -n web4_vi python -m pytest tests/test_repair_ohlc.py -v`

Expected: FAIL

- [ ] **Step 3: Implement**

`jobs/repair_ohlc.py` 结构对齐 `jobs/backfill_all.py`，但：

- 必选 `--all` 或 `--market`
- 只 `refresh_market(..., mode="backfill")`
- `write_summary_cache(rebuild_summary(...))`
- **不要** `from scripts.sync_to_aliyun import maybe_auto_sync` / 不要调用

- [ ] **Step 4: Run tests**

Run: `conda run -n web4_vi python -m pytest tests/test_repair_ohlc.py tests/test_ohlc_audit.py tests/test_parquet_store.py tests/test_orchestrator_ifund.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add jobs/repair_ohlc.py tests/test_repair_ohlc.py
git commit -m "feat(jobs): add repair_ohlc backfill without auto-sync"
```

---

### Task 6: README + 本机验收步骤

**Files:**
- Modify: `README.md`（「首次回填」附近新增一小节）
- Modify: `docs/superpowers/specs/2026-09-10-web4-board-ohlc-volume-repair-design.md` 状态行补上 plan 路径

- [ ] **Step 1: 更新 README**

在「首次回填」后增加：

```markdown
## 标的 OHLC 审计与修复

先统计缺 open/high/low 的坏行（只看标的，不含波动率指数）：

```bash
conda run -n web4_vi python -m jobs.audit_ohlc
conda run -n web4_vi python -m jobs.audit_ohlc --market hk_hscei_vhscei
```

报告写入 `data/cache/ohlc_audit.json`。按报告选择修复范围（全窗重拉 + 字段级合并，不删 parquet）：

```bash
conda run -n web4_vi python -m jobs.repair_ohlc --market hk_hscei_vhscei
conda run -n web4_vi python -m jobs.repair_ohlc --all
```

修复后再次 `audit_ohlc` 验收：全历史覆盖率 ≥99%，近 1Y =100%。本命令 **不会** 自动 sync；确认后再手动：

```bash
conda run -n web4_vi python -m scripts.sync_to_aliyun
```

日常增量写入使用字段级合并，避免 close-only 覆盖完整 OHLC；overlap 内仍有坏行会自动升一次 backfill。
```

- [ ] **Step 2: 本机跑审计（实现完成后由执行者跑）**

Run:

```bash
conda run -n web4_vi python -m jobs.audit_ohlc
```

Expected: 打印 7 对报告；记下坏行多的 market。

- [ ] **Step 3: 按报告 repair 后再审计**

```bash
conda run -n web4_vi python -m jobs.repair_ohlc --all   # 或按市场
conda run -n web4_vi python -m jobs.audit_ohlc
```

Expected: 近 1Y 覆盖率 100%；全历史 ≥99%。不达标则查源端，不得降级验收。

- [ ] **Step 4: Commit docs**

```bash
git add README.md docs/superpowers/specs/2026-09-10-web4-board-ohlc-volume-repair-design.md
git commit -m "docs: OHLC audit/repair commands and plan link"
```

- [ ] **Step 5: 操作者手动 sync（非自动）**

```bash
conda run -n web4_vi python -m scripts.sync_to_aliyun
```

---

## Spec coverage（自检）

| Spec 项 | Task |
|---------|------|
| 审计 CLI + 样例/覆盖率 | T4 |
| 字段级合并 / 禁残缺覆盖 | T1 |
| `underlying_volume` schema | T1 |
| Yahoo/iFinD/AKShare 取量 | T2 |
| `needs_ohlc_backfill` 仅标的 | T1 |
| overlap 坏行升 backfill | T3 |
| repair CLI 无 sync | T5 |
| 验收 99% / 1Y 100% | T6 |
| README | T6 |
| 不改 vol 强制 OHLC / UI / 宏观 | 全任务遵守 |

## Placeholder scan

- Task 2：ifund pair 整链 stub 可选；最低要求是 `ohlc_frame_from_ifund` 含 volume + yahoo/akshare/rename 单测。
- Task 5：若未 import `maybe_auto_sync`，测试改为断言源码/调用列表中无 sync 即可。
