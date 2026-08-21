# Web4 Board Macro Incremental Ingest Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Change macro refresh from full `backfill_years` pulls to per-series incremental ingest with frequency-aware overlap, CLI-only `--force-full`, and incremental empty-result short-circuit on fallbacks.

**Architecture:** Add `macro_incremental_start` beside `macro_store` (mirror market `incremental_start`). `refresh_all_macro` computes each raw series start from local parquet + frequency overlap; BLS/Treasury year windows derive from that start; incremental successful empty DataFrames stop the fallback chain. Cache still fully rebuilt after ingest.

**Tech Stack:** Python 3.11 (`conda web4_vi`), pandas, pyarrow, pytest, argparse; existing FRED/BLS/Treasury/Yahoo adapters unchanged in HTTP shape.

## Global Constraints

- Spec truth: `docs/superpowers/specs/2026-08-21-web4-board-macro-incremental-ingest-design.md`
- Only use conda env `web4_vi`: `conda run -n web4_vi …`
- Do not change frontend, macro read-only API schemas, or lock/status file paths
- `POST /api/macro/refresh` always incremental (no `force_full` body)
- Overlap: daily = `ingest_overlap_days`; weekly=28; monthly=93; quarterly=400; unknown → monthly (93)
- Tests must not hit the network (monkeypatch providers)
- Commit steps are optional unless the user asks to commit; still write them for completeness

---

## File Structure

```text
storage/macro_store.py          # + last_macro_date, macro_overlap_days, macro_incremental_start
ingest/macro_orchestrator.py    # per-series start; empty short-circuit; force_full; year windows from start
jobs/macro_refresh.py           # --force-full
api/macro_refresh_service.py    # pass force_full=False explicitly if signature gains it
tests/test_macro_store.py       # incremental start cases
tests/test_macro_orchestrator.py # empty short-circuit + year window + force_full path
README.md                       # default incremental + --force-full
docs/superpowers/specs/2026-08-21-web4-board-macro-incremental-ingest-design.md  # status → plan link
```

---

### Task 1: `macro_incremental_start` in macro_store

**Files:**
- Modify: `storage/macro_store.py`
- Modify: `tests/test_macro_store.py`

**Interfaces:**
- Consumes: `read_macro_series`, `config.load_settings` / `Settings`
- Produces:
  - `last_macro_date(series_id: str, data_dir: Path) -> pd.Timestamp | None`
  - `macro_overlap_days(frequency: str, settings: Settings | None = None) -> int`
  - `macro_incremental_start(series_id: str, data_dir: Path, *, frequency: str, force_full: bool = False, settings: Settings | None = None) -> str`  # ISO date `YYYY-MM-DD`

- [x] **Step 1: Write the failing tests**
- [x] **Step 2: Run tests to verify they fail**
- [x] **Step 3: Implement helpers in `storage/macro_store.py`**
- [x] **Step 4: Run tests to verify they pass**
- [ ] **Step 5: Commit (optional)**

Append to `tests/test_macro_store.py`:

```python
from datetime import date, timedelta

import pandas as pd

from config import load_settings
from storage.macro_store import (
    last_macro_date,
    macro_incremental_start,
    macro_overlap_days,
    upsert_macro_series,
)


def _one_row(day: str, value: float = 1.0) -> pd.DataFrame:
    return pd.DataFrame({
        "date": pd.to_datetime([day]),
        "value": [value],
        "source": ["fred"],
    })


def test_macro_overlap_days_by_frequency():
    s = load_settings()
    assert macro_overlap_days("daily", s) == s.ingest_overlap_days
    assert macro_overlap_days("weekly", s) == 28
    assert macro_overlap_days("monthly", s) == 93
    assert macro_overlap_days("quarterly", s) == 400
    assert macro_overlap_days("weird", s) == 93


def test_macro_incremental_start_empty_uses_backfill(tmp_path):
    start = macro_incremental_start("dgs10", tmp_path, frequency="daily")
    full = date.today() - timedelta(days=365 * load_settings().backfill_years)
    assert pd.Timestamp(start).normalize() == pd.Timestamp(full.isoformat()).normalize()


def test_macro_incremental_start_daily_uses_overlap(tmp_path):
    last = date.today() - timedelta(days=10)
    upsert_macro_series("dgs10", _one_row(last.isoformat()), tmp_path)
    start = macro_incremental_start("dgs10", tmp_path, frequency="daily")
    expected = (last - timedelta(days=load_settings().ingest_overlap_days)).isoformat()
    assert start == expected
    assert last_macro_date("dgs10", tmp_path) == pd.Timestamp(last).normalize()


def test_macro_incremental_start_monthly_uses_93(tmp_path):
    last = date.today() - timedelta(days=40)
    upsert_macro_series("cpiaucsl", _one_row(last.isoformat()), tmp_path)
    start = macro_incremental_start("cpiaucsl", tmp_path, frequency="monthly")
    assert start == (last - timedelta(days=93)).isoformat()


def test_macro_incremental_start_force_full_ignores_existing(tmp_path):
    last = date.today() - timedelta(days=2)
    upsert_macro_series("dgs10", _one_row(last.isoformat()), tmp_path)
    start = macro_incremental_start("dgs10", tmp_path, frequency="daily", force_full=True)
    full = date.today() - timedelta(days=365 * load_settings().backfill_years)
    assert pd.Timestamp(start).normalize() == pd.Timestamp(full.isoformat()).normalize()
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```powershell
cd c:\Users\13127\PycharmProjects\web4_project\web4_board
conda run -n web4_vi pytest tests/test_macro_store.py::test_macro_overlap_days_by_frequency tests/test_macro_store.py::test_macro_incremental_start_empty_uses_backfill tests/test_macro_store.py::test_macro_incremental_start_daily_uses_overlap tests/test_macro_store.py::test_macro_incremental_start_monthly_uses_93 tests/test_macro_store.py::test_macro_incremental_start_force_full_ignores_existing -v
```

Expected: FAIL (`ImportError` / not defined)

- [ ] **Step 3: Implement helpers in `storage/macro_store.py`**

Add imports and functions (keep existing `read`/`upsert`):

```python
from datetime import date, timedelta

from config import Settings, load_settings


def last_macro_date(series_id: str, data_dir: Path) -> pd.Timestamp | None:
    """parquet 最晚观测日；空表返回 None。"""
    df = read_macro_series(series_id, data_dir)
    if df.empty or "date" not in df.columns:
        return None
    last = df["date"].max()
    return None if pd.isna(last) else pd.Timestamp(last).normalize()


def macro_overlap_days(frequency: str, settings: Settings | None = None) -> int:
    """频次感知 overlap（天）。unknown → monthly(93)。"""
    settings = settings or load_settings()
    freq = (frequency or "monthly").strip().lower()
    if freq == "daily":
        return max(int(settings.ingest_overlap_days), 0)
    if freq == "weekly":
        return 28
    if freq == "quarterly":
        return 400
    return 93


def macro_incremental_start(
    series_id: str,
    data_dir: Path,
    *,
    frequency: str,
    force_full: bool = False,
    settings: Settings | None = None,
) -> str:
    """已有 parquet 时 last_date - overlap；空表或 force_full 用 backfill_years 地板。"""
    settings = settings or load_settings()
    end = date.today()
    full_start = end - timedelta(days=365 * settings.backfill_years)
    if force_full:
        return full_start.isoformat()
    last = last_macro_date(series_id, data_dir)
    if last is None:
        return full_start.isoformat()
    overlap = macro_overlap_days(frequency, settings)
    inc_start = last.date() - timedelta(days=overlap)
    return max(inc_start, full_start).isoformat()
```

- [ ] **Step 4: Run tests to verify they pass**

Run the same pytest command as Step 2.  
Expected: PASS

- [ ] **Step 5: Commit (optional)**

```bash
git add storage/macro_store.py tests/test_macro_store.py
git commit -m "feat(macro): add frequency-aware incremental start helper"
```

---

### Task 2: Orchestrator incremental fetch + empty short-circuit + year windows

**Files:**
- Modify: `ingest/macro_orchestrator.py`
- Modify: `tests/test_macro_orchestrator.py`

**Interfaces:**
- Consumes: `macro_incremental_start`, `last_macro_date` from `storage.macro_store`
- Produces:
  - `fetch_one_provider(..., start: str, years_back: int)` — BLS/Treasury years derived from `year(start)` through current year
  - `fetch_one_raw(..., *, allow_empty_fallback: bool, ...)` — when `allow_empty_fallback` is False, successful empty stops chain
  - `refresh_all_macro(data_dir, *, ingest=None, progress_cb=None, force_full: bool = False) -> None`

- [ ] **Step 1: Write the failing tests**

Replace/extend `tests/test_macro_orchestrator.py` so existing fallback-on-empty-local still works, and add:

```python
import pandas as pd

from ingest import macro_orchestrator as orch
from storage.macro_store import read_macro_series, upsert_macro_series


def test_orchestrator_fallback_and_cache(tmp_path, monkeypatch):
    """空本地：FRED 空表仍可 fallback 到 treasury（全量语义）。"""
    calls = []

    def fake_fred(symbol, start, client=None):
        calls.append(("fred", symbol, start))
        return pd.DataFrame()

    def fake_treasury(symbol, years, real=False, client=None):
        calls.append(("treasury", symbol, tuple(years)))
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
    monkeypatch.setattr("ingest.macro_orchestrator.ingest_enabled", lambda: True)
    monkeypatch.setattr("ingest.macro_orchestrator.maybe_auto_sync", lambda *a, **k: None)
    orch.refresh_all_macro(tmp_path, ingest=True, force_full=False)
    assert any(c[0] == "fred" and c[1] == "DGS10" for c in calls)
    assert any(c[0] == "treasury" and c[1] == "DGS10" for c in calls)
    assert (tmp_path / "cache" / "macro" / "summary.json").exists()


def test_incremental_empty_fred_does_not_fallback(tmp_path, monkeypatch):
    upsert_macro_series(
        "dgs10",
        pd.DataFrame({
            "date": pd.to_datetime(["2026-01-02"]),
            "value": [4.0],
            "source": ["fred"],
        }),
        tmp_path,
    )
    calls = []

    def fake_fred(symbol, start, client=None):
        calls.append(("fred", symbol, start))
        return pd.DataFrame()

    def fake_treasury(symbol, years, real=False, client=None):
        calls.append(("treasury", symbol, tuple(years)))
        return pd.DataFrame({
            "date": pd.to_datetime(["2026-01-03"]),
            "value": [9.9],
            "source": ["treasury"],
        })

    monkeypatch.setattr(orch, "fetch_fred_series", fake_fred)
    monkeypatch.setattr(orch, "fetch_treasury_tenor", fake_treasury)
    monkeypatch.setattr(orch, "fetch_bls_series", lambda *a, **k: pd.DataFrame())
    monkeypatch.setattr(orch, "fetch_bea_pce", lambda *a, **k: pd.DataFrame())
    monkeypatch.setattr(orch, "fetch_census_retail", lambda *a, **k: pd.DataFrame())
    monkeypatch.setattr(orch, "fetch_yahoo_tnx", lambda *a, **k: pd.DataFrame())
    monkeypatch.setattr("ingest.macro_orchestrator.ingest_enabled", lambda: True)
    monkeypatch.setattr("ingest.macro_orchestrator.maybe_auto_sync", lambda *a, **k: None)

    from config import load_macro

    series = next(s for s in load_macro().raw_series if s.id == "dgs10")
    orch.fetch_one_raw(
        series,
        "2025-12-01",
        tmp_path,
        years_back=10,
        allow_empty_fallback=False,
    )
    assert any(c[0] == "fred" for c in calls)
    assert not any(c[0] == "treasury" for c in calls)
    out = read_macro_series("dgs10", tmp_path)
    assert float(out.iloc[-1]["value"]) == 4.0


def test_incremental_fred_error_falls_back(tmp_path, monkeypatch):
    upsert_macro_series(
        "dgs10",
        pd.DataFrame({
            "date": pd.to_datetime(["2026-01-02"]),
            "value": [4.0],
            "source": ["fred"],
        }),
        tmp_path,
    )
    calls = []

    def fake_fred(symbol, start, client=None):
        calls.append("fred")
        raise RuntimeError("boom")

    def fake_treasury(symbol, years, real=False, client=None):
        calls.append("treasury")
        return pd.DataFrame({
            "date": pd.to_datetime(["2026-01-03"]),
            "value": [4.5],
            "source": ["treasury"],
        })

    monkeypatch.setattr(orch, "fetch_fred_series", fake_fred)
    monkeypatch.setattr(orch, "fetch_treasury_tenor", fake_treasury)
    from config import load_macro

    series = next(s for s in load_macro().raw_series if s.id == "dgs10")
    orch.fetch_one_raw(
        series,
        "2025-12-01",
        tmp_path,
        allow_empty_fallback=False,
    )
    assert calls == ["fred", "treasury"]
    out = read_macro_series("dgs10", tmp_path)
    assert float(out.iloc[-1]["value"]) == 4.5


def test_bls_years_follow_start(monkeypatch):
    seen = {}

    def fake_bls(series_id, start_year, end_year, client=None):
        seen["args"] = (series_id, start_year, end_year)
        return pd.DataFrame()

    monkeypatch.setattr(orch, "fetch_bls_series", fake_bls)
    orch.fetch_one_provider("bls", "CUSR0000SA0", "2024-11-15", years_back=10)
    assert seen["args"][1] == 2024
    assert seen["args"][2] >= 2024


def test_treasury_years_follow_start(monkeypatch):
    seen = {}

    def fake_treasury(symbol, years, real=False, client=None):
        seen["years"] = list(years)
        return pd.DataFrame()

    monkeypatch.setattr(orch, "fetch_treasury_tenor", fake_treasury)
    orch.fetch_one_provider("treasury", "DGS10", "2025-06-01", years_back=10)
    assert seen["years"][0] == 2025
    assert seen["years"][-1] >= 2025
```

- [ ] **Step 2: Run tests to verify new ones fail (or old behavior mismatches)**

Run:

```powershell
cd c:\Users\13127\PycharmProjects\web4_project\web4_board
conda run -n web4_vi pytest tests/test_macro_orchestrator.py -v
```

Expected: FAIL on new tests until orchestrator updated.

- [ ] **Step 3: Update `ingest/macro_orchestrator.py`**

Key changes:

1. Import `last_macro_date`, `macro_incremental_start` from `storage.macro_store`.
2. Change `fetch_one_provider` so BLS/Treasury use `start`:

```python
def _years_from_start(start: str) -> list[int]:
    start_year = pd.Timestamp(start).year
    end_year = date.today().year
    if start_year > end_year:
        return [end_year]
    return list(range(start_year, end_year + 1))


def fetch_one_provider(
    provider: str,
    symbol: str,
    start: str,
    years_back: int,
    *,
    client: httpx.Client | None = None,
) -> pd.DataFrame:
    if provider == "fred":
        return fetch_fred_series(symbol, start, client=client)
    if provider == "treasury":
        return fetch_treasury_tenor(
            symbol,
            years=_years_from_start(start),
            real=symbol.upper().startswith("DFII"),
            client=client,
        )
    if provider == "bls":
        years = _years_from_start(start)
        return fetch_bls_series(symbol, years[0], years[-1], client=client)
    if provider == "bea":
        return fetch_bea_pce(symbol, client=client)
    if provider == "census":
        return fetch_census_retail(symbol, client=client)
    if provider == "yahoo":
        return fetch_yahoo_tnx(start)
    logger.warning("Unknown macro provider: %s", provider)
    return pd.DataFrame(columns=["date", "value", "source"])
```

Note: `years_back` remains in the signature for compatibility but is unused for year-window providers (windows come from `start`). Full-backfill callers pass a `start` already at the backfill floor, so year lists stay long enough.

3. Update `fetch_one_raw`:

```python
def fetch_one_raw(
    series: MacroRawSeries,
    start: str,
    data_dir: Path,
    *,
    years_back: int = 10,
    allow_empty_fallback: bool = True,
    client: httpx.Client | None = None,
) -> pd.DataFrame:
    """按 fallbacks 顺序尝试；成功非空则 upsert 并返回。"""
    for src in series.fallbacks:
        try:
            df = fetch_one_provider(
                src.provider,
                src.symbol,
                start,
                years_back,
                client=client,
            )
        except Exception as exc:
            logger.warning(
                "macro %s via %s/%s failed: %s",
                series.id,
                src.provider,
                src.symbol,
                exc,
            )
            continue
        if df is None or df.empty:
            if not allow_empty_fallback:
                return pd.DataFrame(columns=["date", "value", "source"])
            continue
        upsert_macro_series(series.id, df, data_dir)
        return df
    return pd.DataFrame(columns=["date", "value", "source"])
```

4. Update `refresh_all_macro`:

```python
def refresh_all_macro(
    data_dir: Path,
    *,
    ingest: bool | None = None,
    progress_cb=None,
    force_full: bool = False,
) -> None:
    settings = load_settings()
    cfg = load_macro()
    do_ingest = ingest_enabled() if ingest is None else ingest
    total = len(cfg.raw_series)
    if do_ingest:
        with httpx.Client(timeout=30.0) as client:
            for i, series in enumerate(cfg.raw_series):
                if not series.fallbacks:
                    if progress_cb:
                        progress_cb(i + 1, total)
                    continue
                start = macro_incremental_start(
                    series.id,
                    data_dir,
                    frequency=series.frequency,
                    force_full=force_full,
                    settings=settings,
                )
                allow_empty_fallback = force_full or last_macro_date(series.id, data_dir) is None
                fetch_one_raw(
                    series,
                    start,
                    data_dir,
                    years_back=settings.backfill_years,
                    allow_empty_fallback=allow_empty_fallback,
                    client=client,
                )
                if progress_cb:
                    progress_cb(i + 1, total)
    rebuild_all_macro_cache(data_dir)
    maybe_auto_sync(data_dir)
```

Remove unused `_observation_start` / `_year_list` if nothing else references them.

- [ ] **Step 4: Run orchestrator tests**

```powershell
conda run -n web4_vi pytest tests/test_macro_orchestrator.py -v
```

Expected: PASS

- [ ] **Step 5: Commit (optional)**

```bash
git add ingest/macro_orchestrator.py tests/test_macro_orchestrator.py
git commit -m "feat(macro): incremental fetch with empty short-circuit"
```

---

### Task 3: CLI `--force-full`

**Files:**
- Modify: `jobs/macro_refresh.py`
- Create: `tests/test_macro_refresh_cli.py`

**Interfaces:**
- Consumes: `refresh_all_macro(..., force_full: bool)`
- Produces: `python -m jobs.macro_refresh [--force-full]`; `parse_args(argv) -> Namespace`

- [ ] **Step 1: Write a small failing CLI test**

Create `tests/test_macro_refresh_cli.py`:

```python
import jobs.macro_refresh as job


def test_parse_force_full_default_false():
    ns = job.parse_args([])
    assert ns.force_full is False


def test_parse_force_full_flag():
    ns = job.parse_args(["--force-full"])
    assert ns.force_full is True
```

- [ ] **Step 2: Run to verify fail**

```powershell
conda run -n web4_vi pytest tests/test_macro_refresh_cli.py -v
```

Expected: FAIL (`parse_args` missing)

- [ ] **Step 3: Implement CLI**

Replace `jobs/macro_refresh.py` with:

```python
"""本机宏观刷新入口：python -m jobs.macro_refresh [--force-full]"""

from __future__ import annotations

import argparse
import logging
import sys

from config import PROJECT_ROOT
from ingest.macro_orchestrator import refresh_all_macro

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Refresh macro raw series + rebuild cache")
    p.add_argument(
        "--force-full",
        action="store_true",
        help="Pull full backfill_years window and keep empty→fallback semantics",
    )
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    data_dir = PROJECT_ROOT / "data"
    try:
        refresh_all_macro(data_dir, force_full=bool(args.force_full))
    except Exception as exc:
        logger.error("macro refresh failed: %s", exc)
        return 1
    logger.info("macro refresh done%s", " (force-full)" if args.force_full else "")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

Confirm `api/macro_refresh_service.run_macro_refresh` still calls `refresh_all_macro(data_dir, progress_cb=...)` without `force_full` (defaults False). No HTTP change required.

- [ ] **Step 4: Run CLI + orchestrator + store tests**

```powershell
conda run -n web4_vi pytest tests/test_macro_refresh_cli.py tests/test_macro_store.py tests/test_macro_orchestrator.py -v
```

Expected: PASS

- [ ] **Step 5: Commit (optional)**

```bash
git add jobs/macro_refresh.py tests/test_macro_refresh_cli.py
git commit -m "feat(macro): add --force-full CLI flag for full backfill"
```

---

### Task 4: README + spec status

**Files:**
- Modify: `README.md` (宏观观察 section ~L50 and command examples ~L62/L80/L197)
- Modify: `docs/superpowers/specs/2026-08-21-web4-board-macro-incremental-ingest-design.md` status line

- [ ] **Step 1: Update README prose**

In the 宏观观察 paragraph after mentioning `POST /api/macro/refresh`, add that **默认增量拉取**（按系列 `last_date` + 频次 overlap）；全量仅本机：

```text
conda run -n web4_vi python -m jobs.macro_refresh --force-full
```

Keep existing default command as incremental. Example wording to merge into L50:

> 宏观 raw 默认增量拉取（日/周/月/季不同 overlap）；HTTP「刷新宏观」始终增量。本机全量：`python -m jobs.macro_refresh --force-full`。

Near L197 command list, add a sibling line for `--force-full`.

- [ ] **Step 2: Point spec at this plan**

Change spec header status from `待写实现计划` to:

`已确认（grill-me 收敛）；实现计划见 docs/superpowers/plans/2026-08-21-web4-board-macro-incremental-ingest.md`

- [ ] **Step 3: Regression smoke**

```powershell
cd c:\Users\13127\PycharmProjects\web4_project\web4_board
conda run -n web4_vi pytest tests/test_macro_store.py tests/test_macro_orchestrator.py tests/test_macro_refresh_cli.py tests/test_macro_api.py -v
```

Expected: PASS

- [ ] **Step 4: Commit (optional)**

```bash
git add README.md docs/superpowers/specs/2026-08-21-web4-board-macro-incremental-ingest-design.md docs/superpowers/plans/2026-08-21-web4-board-macro-incremental-ingest.md
git commit -m "docs(macro): incremental ingest README and plan link"
```

---

## Spec coverage checklist

| Spec item | Task |
|---|---|
| Per-series incremental start + backfill floor | Task 1–2 |
| Frequency overlaps 5/28/93/400 | Task 1 |
| BLS/Treasury `start_year = year(start)` | Task 2 |
| Incremental empty ≠ fallback; error → fallback | Task 2 |
| Always `rebuild_all_macro_cache` | Task 2 (unchanged call) |
| CLI `--force-full`; HTTP always incremental | Task 3 |
| Overlap constants not new settings keys | Task 1 |
| README | Task 4 |
| Delta spec only (no rewrite of 2026-08-20 body) | Task 4 status only |

## Placeholder / consistency scan

- No TBD steps; function names `macro_incremental_start`, `allow_empty_fallback`, `force_full` consistent across tasks.
- `years_back` kept on `fetch_one_provider` signature but unused for year bounds after Task 2 (windows from `start`); full path still correct because `start` is the backfill floor.
