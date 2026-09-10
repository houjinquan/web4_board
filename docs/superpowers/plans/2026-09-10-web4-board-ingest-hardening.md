# Web4 Board 行情 Ingest 硬化 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 按优先级硬化行情全量/增量策略：日常清脏行、短窗自愈代替动辄 20Y、削弱 close-only fallback、拆开 provenance、审计告警、统一 repair sync；暂缓 vol ffill 标记。

**Architecture:** 所有写盘仍走 `upsert_bars` 字段级合并。`refresh_market` 末尾统一 `drop_underlying_bad_rows`。overlap 坏行改为 `heal` 短窗重拉（默认 90 天）；仅全局标的 OHLC 覆盖率 &lt;80% 才升真·20Y `backfill`。Yahoo/pair 失败路径在已有完整标的历史时禁止 close-only 写入。schema 增加可选 `underlying_source` / `vol_source`；`source` 保留为展示用合成串。

**Tech Stack:** Python 3.11（conda `web4_vi`）、pytest、pandas；配置 `config/settings.json` + `Settings` dataclass。

## Global Constraints

- 前置真源：`docs/superpowers/specs/2026-09-10-web4-board-ohlc-volume-repair-design.md`（字段级合并 / 只盯标的 OHLC / volume 尽力）
- 本轮评审建议优先级 1→6 必做；**建议 7（vol ffill 标记）本 plan 明确不做**（YAGNI）
- **仅** `conda run -n web4_vi python -m pytest …`
- 不改宏观 ingest；不改前端量柱；不改策略公式
- `heal` ≠ `backfill`：heal 只缩短 `start`；仍 upsert+合并，不删库
- 用户未要求时可暂缓 git commit，但步骤仍写出

### 已锁定决策

| # | 决策 |
|---|------|
| 1 | 每次 `refresh_market` 成功 upsert 后都 `drop_underlying_bad_rows`（含二次 heal/backfill 之后） |
| 2 | overlap 坏行 → `mode="heal"`（`last − ohlc_heal_lookback_days`，默认 **90**）；`needs_ohlc_backfill` → 仍 `mode="backfill"`（20Y） |
| 3 | 已有标的 OHLC 覆盖率 ≥80%（或 `needs_ohlc_backfill` 为假）时，禁止用 Yahoo series close-only 作为 underlying 写入 |
| 4 | 新增列 `underlying_source` / `vol_source`；`source` = 展示串（优先 `underlying_source+vol_source` 或既有约定） |
| 5 | 分组 refresh / `run_refresh_all` 结束后跑审计：坏行或近 1Y&lt;100% → **打 WARNING**，默认不 fail |
| 6 | `repair_ohlc` 增加可选 `--sync`；默认仍不 sync |
| 7 | vol ffill 可视化标记：**不做** |

---

## File Structure

```text
config/settings.json              + ohlc_heal_lookback_days: 90
config/__init__.py                Settings.ohlc_heal_lookback_days
storage/parquet_store.py          OPTIONAL sources；merge 规则；heal_start()
ingest/vol_indices.py             写 underlying_source / vol_source；source 合成
ingest/yahoo.py / ifund.py / akshare_cn.py  填 provenance
ingest/orchestrator.py            heal 模式；drop 脏行；禁 close-only；fetch start 覆盖
jobs/asia_refresh.py / us_refresh via backfill_all._run_group
jobs/backfill_all.py              刷新后 audit warn
api/refresh_service.py            run_refresh_all 后 audit warn
jobs/repair_ohlc.py               --sync
jobs/audit_ohlc.py                供 warn 复用的纯函数可留在 storage/ohlc_audit.py
storage/ohlc_audit.py             + format/warn helper（可选）
tests/...                         各任务单测
README.md                         heal / --sync / 审计告警说明
```

---

### Task 1: `refresh_market` 末尾始终清脏行

**Files:**
- Modify: `ingest/orchestrator.py`
- Modify: `jobs/repair_ohlc.py`（去掉重复 drop，或保留幂等二次 drop——推荐 **refresh 内统一做**，repair 删掉重复逻辑以免双 rebuild）
- Modify: `tests/test_orchestrator_ifund.py`

**Interfaces:**
- Consumes: `drop_underlying_bad_rows(market_id, data_dir) -> int`
- Produces: `refresh_market` 在写 cache **之前** drop；若 dropped&gt;0 仍用清理后的 bars 建 cache

- [ ] **Step 1: Write failing test**

```python
def test_refresh_market_drops_underlying_bad_rows(tmp_path, monkeypatch):
    last = date.today() - timedelta(days=1)
    # 完整行 + 周末脏行
    upsert_bars(
        "us_spx_vix",
        pd.DataFrame(
            {
                "date": pd.to_datetime([last.isoformat(), (last + timedelta(days=1)).isoformat()]),
                "underlying_open": [100.0, pd.NA],
                "underlying_high": [101.0, pd.NA],
                "underlying_low": [99.0, pd.NA],
                "underlying_close": [100.5, 100.5],
                "vol_close": [15.0, 15.0],
                "source": ["yahoo", "yahoo"],
            }
        ),
        tmp_path,
    )

    def fake_fetch(market, settings, mode="intraday", data_dir=None):
        return IngestResult(
            _bars("yahoo").assign(date=pd.to_datetime([last.isoformat()])),
            {"underlying_close": 100.5, "vol_close": 15.2},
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
    out = read_bars("us_spx_vix", tmp_path)
    assert underlying_bad_mask(out).sum() == 0
```

注意：脏行日期若落在 overlap 内，旧逻辑可能先升 backfill；本测试通过 `needs_ohlc_backfill=False` 且 fake 只返回完整日，依赖 **末尾 drop** 删掉第二行。若 `last+1day` 不在 overlap 外也无所谓——drop 应删所有 bad。

- [ ] **Step 2: Run to verify fail**

Run: `conda run -n web4_vi python -m pytest tests/test_orchestrator_ifund.py::test_refresh_market_drops_underlying_bad_rows -v`

Expected: FAIL（脏行仍在）

- [ ] **Step 3: Implement**

在 `refresh_market`，`upsert_bars` 与（若有）二次 fetch/upsert **全部完成后**：

```python
from storage.parquet_store import drop_underlying_bad_rows, ...

    upsert_bars(...)
    # ... heal/backfill secondary upsert if any ...
    dropped = drop_underlying_bad_rows(market.id, data_dir)
    if dropped:
        logger.info("dropped %s underlying-incomplete rows for %s", dropped, market.id)
    cache = rebuild_market_cache(...)
```

`repair_ohlc`：删除循环内独立的 drop+rebuild_market_cache；依赖 `refresh_market` 已 drop。保留 summary rebuild。

- [ ] **Step 4: Run tests**

Run: `conda run -n web4_vi python -m pytest tests/test_orchestrator_ifund.py tests/test_repair_ohlc.py -v`

Expected: PASS（repair 测试若仍 patch `drop_underlying_bad_rows`，改为断言 refresh 被调用即可，或 patch orchestrator 内 drop）

- [ ] **Step 5: Commit**

```bash
git add ingest/orchestrator.py jobs/repair_ohlc.py tests/test_orchestrator_ifund.py tests/test_repair_ohlc.py
git commit -m "fix(ingest): drop incomplete underlying rows after every refresh"
```

---

### Task 2: overlap 坏行改为短窗 `heal`（默认 90 天）

**Files:**
- Modify: `config/settings.json`（`ohlc_heal_lookback_days`: 90）
- Modify: `config/__init__.py`（`Settings.ohlc_heal_lookback_days`）
- Modify: `storage/parquet_store.py`（`heal_start(...)`）
- Modify: `ingest/orchestrator.py`（`_fetch_start` / `fetch_market_bars` 支持 `mode="heal"`）
- Modify: `tests/test_parquet_store.py`、`tests/test_orchestrator_ifund.py`

**Interfaces:**
- Produces:
  - `Settings.ohlc_heal_lookback_days: int`（默认 90）
  - `heal_start(data_dir, market_id, settings) -> str`：`max(last - lookback, full_backfill_floor)`
  - `fetch_market_bars(..., mode="intraday"|"backfill"|"heal")`
  - overlap 坏行路径调用 `mode="heal"`，**不再** `mode="backfill"`
  - `needs_ohlc_backfill` 路径仍 `mode="backfill"`

- [ ] **Step 1: Write failing tests**

```python
def test_heal_start_uses_lookback(tmp_path):
    from storage.parquet_store import heal_start, upsert_bars
    today = date.today()
    last = today - timedelta(days=10)
    upsert_bars("us_spx_vix", _sample_bars(last.isoformat()), tmp_path)
    settings = load_settings()
    start = heal_start(tmp_path, "us_spx_vix", settings)
    expected = (last - timedelta(days=settings.ohlc_heal_lookback_days)).isoformat()
    floor = (today - timedelta(days=365 * settings.backfill_years)).isoformat()
    assert start == max(expected, floor)


def test_refresh_overlap_bad_uses_heal_not_backfill(tmp_path, monkeypatch):
    # 同既有 overlap_still_bad 测试，但断言 modes == ["intraday", "heal"]
    ...
```

- [ ] **Step 2: Run to verify fail**

Run: `conda run -n web4_vi python -m pytest tests/test_parquet_store.py::test_heal_start_uses_lookback tests/test_orchestrator_ifund.py::test_refresh_overlap_bad_uses_heal_not_backfill -v`

Expected: FAIL

- [ ] **Step 3: Implement**

`settings.json`：

```json
"ingest_overlap_days": 5,
"ohlc_heal_lookback_days": 90,
```

`parquet_store.heal_start`：

```python
def heal_start(data_dir: Path, market_id: str, settings: Settings | None = None) -> str:
    settings = settings or load_settings()
    end = date.today()
    floor = end - timedelta(days=365 * settings.backfill_years)
    last = last_bar_date(market_id, data_dir)
    if last is None:
        return floor.isoformat()
    lookback = max(int(settings.ohlc_heal_lookback_days), int(settings.ingest_overlap_days))
    start = last.date() - timedelta(days=lookback)
    return max(start, floor).isoformat()
```

`_fetch_start`：

```python
    if mode == "heal" and data_dir is not None and market_id:
        return heal_start(data_dir, market_id, settings)
    force_full = mode == "backfill"
    ...
```

`refresh_market` 二次拉取：

```python
            bf = fetch_market_bars(
                market, settings, mode="heal", data_dir=data_dir
            )
```

更新旧测试名/断言：`test_refresh_market_backfills_when_overlap_still_bad` → heal。

- [ ] **Step 4: Run tests**

Run: `conda run -n web4_vi python -m pytest tests/test_parquet_store.py tests/test_orchestrator_ifund.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add config/settings.json config/__init__.py storage/parquet_store.py ingest/orchestrator.py tests/
git commit -m "fix(ingest): heal short window on overlap gaps instead of 20y backfill"
```

---

### Task 3: 禁止在完整历史上用 close-only fallback 写入

**Files:**
- Modify: `ingest/orchestrator.py`（`fetch_market_bars` Yahoo fallback 分支）
- Modify: `tests/test_orchestrator_ifund.py`（或新建 `tests/test_orchestrator_fallback.py`）

**Interfaces:**
- Consumes: `read_bars` + `needs_ohlc_backfill` / `ohlc_row_coverage`
- Produces: 当 `data_dir` 已有标的且 **不** `needs_ohlc_backfill(existing)` 时，`fetch_yahoo_ohlc` 空 → **不要** `fetch_yahoo_series` 拼 close-only；返回失败的 `IngestResult`（或仅 vol 成功但无 underlying 则整体失败）

- [ ] **Step 1: Write failing test**

```python
def test_yahoo_fallback_skips_close_only_when_history_complete(tmp_path, monkeypatch):
    last = date.today() - timedelta(days=1)
    upsert_bars(
        "hk_hsi_vhsi",
        _bars("yahoo").assign(date=pd.to_datetime([last.isoformat()])),
        tmp_path,
    )
    market = get_market("hk_hsi_vhsi")

    monkeypatch.setattr(
        "ingest.orchestrator.fetch_yahoo_pair",
        lambda *a, **k: IngestResult(pd.DataFrame(), None, "yahoo", False, "pair fail"),
    )
    monkeypatch.setattr("ingest.orchestrator.fetch_yahoo_ohlc", lambda *a, **k: pd.DataFrame())
    series_called = {"n": 0}

    def boom_series(*a, **k):
        series_called["n"] += 1
        return pd.Series([1.0], index=pd.to_datetime([last.isoformat()]))

    monkeypatch.setattr("ingest.orchestrator.fetch_yahoo_series", boom_series)
    result = fetch_market_bars(
        market, load_settings(), mode="intraday", data_dir=tmp_path
    )
    assert not result.ok
    assert series_called["n"] == 0
```

- [ ] **Step 2: Run to verify fail**

Run: `conda run -n web4_vi python -m pytest tests/test_orchestrator_ifund.py::test_yahoo_fallback_skips_close_only_when_history_complete -v`

Expected: FAIL（仍走 series）

- [ ] **Step 3: Implement**

在 `fetch_market_bars` fallback 中：

```python
        u_ohlc = fetch_yahoo_ohlc(u.symbol, start)
        if u_ohlc.empty:
            existing = read_bars(market.id, data_dir) if data_dir is not None else pd.DataFrame()
            if not existing.empty and not needs_ohlc_backfill(existing):
                return IngestResult(
                    pd.DataFrame(), None, "yahoo", False,
                    "yahoo OHLC empty; refusing close-only overwrite",
                )
            u_df = fetch_yahoo_series(...)
            ...
```

空表 / 真·backfill（`needs_ohlc_backfill` 真）时仍允许 close-only 救急。

- [ ] **Step 4: Run tests**

Run: `conda run -n web4_vi python -m pytest tests/test_orchestrator_ifund.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add ingest/orchestrator.py tests/test_orchestrator_ifund.py
git commit -m "fix(ingest): refuse close-only yahoo fallback when OHLC history is healthy"
```

---

### Task 4: `underlying_source` / `vol_source` provenance

**Files:**
- Modify: `storage/parquet_store.py`（`OPTIONAL_SOURCE = ("underlying_source", "vol_source")`；merge 时字符串空不盖非空；`source` 展示规则）
- Modify: `ingest/yahoo.py`、`ingest/ifund.py`、`ingest/akshare_cn.py`、`ingest/vol_indices.py`
- Modify: `metrics/build_cache.py`（若只读 `source` 列则可不改；确保缺列不炸）
- Modify: 相关 tests

**Interfaces:**
- Produces:
  - 可选列 `underlying_source` / `vol_source`
  - `merge_bars_frames`：对这两列用「新非空则用新，否则保留旧」
  - `source` 最终：`f"{underlying_source}|{vol_source}"` 若两者都有，否则退回既有单 `source`
  - Yahoo pair：两者 `"yahoo"`；iFinD：两者 `"ifund"`；AKShare：underlying=`akshare_em` 等，vol=`akshare`；`merge_underlying_vol`：underlying 保留原列或 `"yahoo"`，vol=`vol_result.source`

- [ ] **Step 1: Write failing tests**

```python
def test_merge_preserves_underlying_source():
    existing = pd.DataFrame({
        "date": pd.to_datetime(["2026-06-26"]),
        "underlying_close": [1.0],
        "vol_close": [2.0],
        "underlying_source": ["yahoo"],
        "vol_source": ["yahoo"],
        "source": ["yahoo|yahoo"],
    })
    incoming = pd.DataFrame({
        "date": pd.to_datetime(["2026-06-26"]),
        "underlying_close": [1.1],
        "vol_close": [2.1],
        "underlying_source": [pd.NA],
        "vol_source": ["investing_api:x"],
        "source": ["investing_api:x"],
    })
    row = merge_bars_frames(existing, incoming).iloc[0]
    assert row["underlying_source"] == "yahoo"
    assert row["vol_source"] == "investing_api:x"


def test_yahoo_pair_sets_provenance(monkeypatch):
    # fake_download OHLC；断言 bars 有 underlying_source/vol_source == "yahoo"
    ...
```

- [ ] **Step 2: Run to verify fail**

Run: `conda run -n web4_vi python -m pytest tests/test_parquet_store.py::test_merge_preserves_underlying_source tests/test_yahoo_ingest.py -k provenance -v`

Expected: FAIL

- [ ] **Step 3: Implement**

- `_ensure_optional_columns` 含 provenance 列  
- `compose_source(u_src, v_src, fallback) -> str`  
- 各 ingest 出口赋值  
- `merge_underlying_vol`：不要只用 vol source 覆盖整行；设置 `vol_source=source` 参数，保留 `underlying_source` 若已有  

脚注仍用 cache 的 `source`（合成串），前端可不改。

- [ ] **Step 4: Run tests**

Run: `conda run -n web4_vi python -m pytest tests/test_parquet_store.py tests/test_yahoo_ingest.py tests/test_ifund.py tests/test_akshare_ingest.py tests/test_vol_indices.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add storage/parquet_store.py ingest/ metrics/build_cache.py tests/
git commit -m "feat(ingest): track underlying_source and vol_source separately"
```

---

### Task 5: 刷新后审计告警（默认不 fail）

**Files:**
- Modify: `storage/ohlc_audit.py`（`warn_if_unhealthy(reports) -> list[str]`）
- Modify: `jobs/backfill_all.py` `_run_group`（asia/us 共用）
- Modify: `api/refresh_service.py` `run_refresh_all`（summary 前）
- Modify: `tests/test_ohlc_audit.py`
- Modify: `README.md`（一句）

**Interfaces:**
- Produces: `warn_if_unhealthy(reports) -> list[str]`：若 `bad_rows>0` 或 `ohlc_coverage_1y < 1.0` 生成警告文案；调用方 `logger.warning`；**不**改退出码 / 不 raise

- [ ] **Step 1: Write failing test**

```python
def test_warn_if_unhealthy_flags_1y_gap():
    from storage.ohlc_audit import warn_if_unhealthy
    msgs = warn_if_unhealthy([
        {"market_id": "hk_hsi_vhsi", "bad_rows": 0, "ohlc_coverage_1y": 0.99, "ohlc_coverage": 1.0},
    ])
    assert any("hk_hsi_vhsi" in m for m in msgs)
```

- [ ] **Step 2: Run to verify fail**

Run: `conda run -n web4_vi python -m pytest tests/test_ohlc_audit.py::test_warn_if_unhealthy_flags_1y_gap -v`

Expected: FAIL

- [ ] **Step 3: Implement**

```python
def warn_if_unhealthy(reports: list[dict]) -> list[str]:
    msgs = []
    for r in reports:
        if r.get("bad_rows", 0) > 0 or float(r.get("ohlc_coverage_1y") or 0) < 1.0:
            msgs.append(
                f"ohlc unhealthy {r['market_id']}: bad={r.get('bad_rows')} "
                f"ohlc_1y={r.get('ohlc_coverage_1y')}"
            )
    return msgs
```

在 `_run_group` / `run_refresh_all` 写 summary 之前：

```python
from storage.ohlc_audit import audit_all, warn_if_unhealthy
for msg in warn_if_unhealthy(audit_all(data_dir)):
    logger.warning(msg)
```

- [ ] **Step 4: Run tests**

Run: `conda run -n web4_vi python -m pytest tests/test_ohlc_audit.py tests/test_refresh_service.py -v`

Expected: PASS（refresh_service 单测若需 mock audit，monkeypatch `audit_all` → `[]`）

- [ ] **Step 5: Commit**

```bash
git add storage/ohlc_audit.py jobs/backfill_all.py api/refresh_service.py tests/ README.md
git commit -m "feat(ops): warn on OHLC audit gaps after market refresh"
```

---

### Task 6: `repair_ohlc --sync` + README

**Files:**
- Modify: `jobs/repair_ohlc.py`
- Modify: `tests/test_repair_ohlc.py`
- Modify: `README.md`

**Interfaces:**
- Produces: `--sync` 时在 summary 后调用 `maybe_auto_sync(data_dir)`；默认不调用

- [ ] **Step 1: Write failing test**

```python
def test_repair_ohlc_sync_flag(tmp_path, monkeypatch):
    called = {"sync": 0}
    # ... 同现有 fixtures ...
    monkeypatch.setattr(mod, "maybe_auto_sync", lambda *a, **k: called.__setitem__("sync", called["sync"] + 1))
    assert mod.main(["--market", "hk_hscei_vhscei"]) == 0
    assert called["sync"] == 0
    assert mod.main(["--market", "hk_hscei_vhscei", "--sync"]) == 0
    assert called["sync"] == 1
```

- [ ] **Step 2: Run to verify fail**

Run: `conda run -n web4_vi python -m pytest tests/test_repair_ohlc.py::test_repair_ohlc_sync_flag -v`

Expected: FAIL

- [ ] **Step 3: Implement**

```python
parser.add_argument("--sync", action="store_true", help="scp to Aliyun after repair")
...
from scripts.sync_to_aliyun import maybe_auto_sync
...
write_summary_cache(...)
if args.sync:
    maybe_auto_sync(data_dir)
```

README：补充 heal 90d、`--sync`、刷新后审计 WARNING、禁 close-only。

- [ ] **Step 4: Run tests + 相关回归**

Run: `conda run -n web4_vi python -m pytest tests/test_repair_ohlc.py tests/test_orchestrator_ifund.py tests/test_parquet_store.py tests/test_ohlc_audit.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add jobs/repair_ohlc.py tests/test_repair_ohlc.py README.md
git commit -m "feat(jobs): optional --sync on repair_ohlc; document heal path"
```

---

## Spec coverage（自检）

| 评审项 | Task |
|--------|------|
| 1 日常清脏行 | T1 |
| 2 短窗自愈 | T2 |
| 3 禁 close-only | T3 |
| 4 provenance | T4 |
| 5 审计监控 | T5 |
| 6 sync 策略统一 | T6 |
| 7 vol ffill 标记 | **明确不做** |

## Placeholder scan

- 无 TBD；`heal` / `backfill` / `intraday` 三模式写死  
- provenance 展示串格式在 Task 4 固定为 `underlying|vol`（若仅一侧有值则用该侧，再否则 fallback `source`）
