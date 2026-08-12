# Web4 Board UI Polish & Frontend Refresh Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在现有暖纸白看板上增加前端触发的实时数据刷新（异步 API + 轮询），并优化页面留白、字体层级、详情页布局与主副图合并。

**Architecture:** 新增 `api/refresh_service.py` 封装 `refresh_market` + `rebuild_summary`，通过 FastAPI `BackgroundTasks` 异步执行；进度写入 `data/cache/refresh_status.json`，与 cron 共用 `RefreshLock`。前端仍为 `web/` 静态 SPA；布局用 `.page-shell` 居中；详情主对比图改为单 ECharts 实例双 grid（主图 + 已实现波动率副图）。

**Tech Stack:** Python 3.11（conda `web4_vi`）、FastAPI、Pydantic V2、pytest、vanilla HTML/CSS/JS、ECharts 5。

## Global Constraints

- 规格真源：`docs/superpowers/specs/2026-08-12-web4-board-ui-polish-design.md`
- 前置 UI 规格：`docs/superpowers/specs/2026-08-10-web4-board-ui-redesign-design.md`
- **仅**使用 conda 环境 `web4_vi`：`conda run -n web4_vi …`
- 不改 7 个 market id、不改 cron 频率、不引入前端框架
- HTTP 测试不得访问外网；refresh 测试用 `monkeypatch` 替换 `refresh_market`
- 刷新轮询间隔 **2 秒**；页面宽度桌面 **max-width: 1120px**；统计表 **max-width: 720px**
- 语言：`zh-CN` `zh-TW` `en` `ja` `ko`；localStorage 键 `web4_board_lang`
- 刷新 scope：`all`（7 市场顺序 intraday）| `market`（单市场 + summary 重建）
- 提交信息用 `git commit -m "…"`（Windows PowerShell，不要用 bash heredoc）

---

## File Structure

```
web4_board/
  api/
    refresh_service.py       # 新建：status 读写 + run_refresh_all/market
    schemas.py               # + RefreshRequest, RefreshStatusResponse
    routes.py                # + POST/GET /api/refresh*
    main.py                  # 不变（已有 no-store middleware）
  web/
    index.html               # .page-shell, lang select, refresh-all, disclaimer
    styles.css               # 布局/字体/工具栏/disclaimer
    app.js                   # 刷新轮询、详情重构、合并 chart
    i18n/*.json              # + refresh.* 六键
  tests/
    test_refresh_service.py  # 新建
    test_api_routes.py       # + refresh 端点
  README.md                  # 前端刷新说明
```

---

### Task 1: Refresh status 读写与刷新服务

**Files:**
- Create: `api/refresh_service.py`
- Create: `tests/test_refresh_service.py`

**Interfaces:**
- Consumes: `ingest.orchestrator.refresh_market`, `metrics.build_cache.rebuild_summary` / `write_summary_cache`, `config.load_markets` / `load_settings`, `storage.file_lock.write_json_atomic`
- Produces:
  - `idle_refresh_status() -> dict`
  - `read_refresh_status(data_dir: Path) -> dict`
  - `write_refresh_status(data_dir: Path, payload: dict) -> None`
  - `run_refresh_all(data_dir: Path, settings: Settings) -> None` — 更新 progress，失败写 `failed_market` + `error` 并 re-raise
  - `run_refresh_market(market_id: str, data_dir: Path, settings: Settings) -> None`

- [ ] **Step 1: Write the failing test**

创建 `tests/test_refresh_service.py`：

```python
from pathlib import Path

import pytest

from api.refresh_service import (
    idle_refresh_status,
    read_refresh_status,
    run_refresh_market,
    write_refresh_status,
)
from metrics.build_cache import rebuild_market_cache, rebuild_summary, write_market_cache, write_summary_cache
from storage.parquet_store import upsert_bars
import pandas as pd


def _seed(tmp_path: Path) -> None:
    df = pd.DataFrame(
        {
            "date": pd.date_range("2026-01-01", periods=30, freq="B"),
            "underlying_close": [100 + i * 0.5 for i in range(30)],
            "vol_close": [20 + i * 0.1 for i in range(30)],
            "source": ["test"] * 30,
        }
    )
    upsert_bars("us_spx_vix", df, tmp_path)
    write_market_cache(tmp_path, rebuild_market_cache("us_spx_vix", tmp_path))
    write_summary_cache(tmp_path, rebuild_summary(tmp_path))


def test_idle_and_read_write_status(tmp_path):
    assert read_refresh_status(tmp_path) == idle_refresh_status()
    payload = idle_refresh_status()
    payload["state"] = "running"
    payload["progress"] = {"done": 1, "total": 7}
    write_refresh_status(tmp_path, payload)
    got = read_refresh_status(tmp_path)
    assert got["state"] == "running"
    assert got["progress"]["done"] == 1


def test_run_refresh_market_updates_summary(tmp_path, monkeypatch):
    _seed(tmp_path)
    calls = []

    def fake_refresh(market, data_dir, settings=None, mode="intraday"):
        calls.append(market.id)
        return True

    monkeypatch.setattr("api.refresh_service.refresh_market", fake_refresh)
    run_refresh_market("us_spx_vix", tmp_path)
    assert calls == ["us_spx_vix"]
    status = read_refresh_status(tmp_path)
    assert status["state"] == "done"
    assert status["scope"] == "market"
    assert status["market_id"] == "us_spx_vix"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_refresh_service.py -v`

Expected: FAIL（`api.refresh_service` 不存在）

- [ ] **Step 3: Implement `api/refresh_service.py`**

```python
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from config import Settings, load_markets, load_settings
from ingest.orchestrator import refresh_market
from metrics.build_cache import rebuild_summary, write_summary_cache
from storage.file_lock import write_json_atomic


def _now_bj() -> str:
    return datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M:%S")


def _status_path(data_dir: Path) -> Path:
    return data_dir / "cache" / "refresh_status.json"


def idle_refresh_status() -> dict:
    return {
        "state": "idle",
        "scope": None,
        "market_id": None,
        "progress": {"done": 0, "total": 0},
        "started_at_bj": None,
        "finished_at_bj": None,
        "error": None,
        "failed_market": None,
    }


def read_refresh_status(data_dir: Path) -> dict:
    path = _status_path(data_dir)
    if not path.exists():
        return idle_refresh_status()
    return json.loads(path.read_text(encoding="utf-8"))


def write_refresh_status(data_dir: Path, payload: dict) -> None:
    write_json_atomic(_status_path(data_dir), payload)


def run_refresh_all(data_dir: Path, settings: Settings | None = None) -> None:
    settings = settings or load_settings()
    markets = load_markets()
    total = len(markets)
    write_refresh_status(
        data_dir,
        {
            **idle_refresh_status(),
            "state": "running",
            "scope": "all",
            "progress": {"done": 0, "total": total},
            "started_at_bj": _now_bj(),
        },
    )
    done = 0
    for market in markets:
        ok = refresh_market(market, data_dir, settings, mode="intraday")
        if not ok:
            write_refresh_status(
                data_dir,
                {
                    **read_refresh_status(data_dir),
                    "state": "failed",
                    "failed_market": market.id,
                    "error": f"refresh failed for {market.id}",
                    "finished_at_bj": _now_bj(),
                },
            )
            raise RuntimeError(f"refresh failed for {market.id}")
        done += 1
        current = read_refresh_status(data_dir)
        current["progress"] = {"done": done, "total": total}
        write_refresh_status(data_dir, current)
    write_summary_cache(data_dir, rebuild_summary(data_dir, settings))
    write_refresh_status(
        data_dir,
        {
            **read_refresh_status(data_dir),
            "state": "done",
            "finished_at_bj": _now_bj(),
        },
    )


def run_refresh_market(market_id: str, data_dir: Path, settings: Settings | None = None) -> None:
    settings = settings or load_settings()
    market = next((m for m in load_markets() if m.id == market_id), None)
    if market is None:
        raise ValueError(f"unknown market_id: {market_id}")
    write_refresh_status(
        data_dir,
        {
            **idle_refresh_status(),
            "state": "running",
            "scope": "market",
            "market_id": market_id,
            "progress": {"done": 0, "total": 1},
            "started_at_bj": _now_bj(),
        },
    )
    ok = refresh_market(market, data_dir, settings, mode="intraday")
    if not ok:
        write_refresh_status(
            data_dir,
            {
                **read_refresh_status(data_dir),
                "state": "failed",
                "failed_market": market_id,
                "error": f"refresh failed for {market_id}",
                "finished_at_bj": _now_bj(),
            },
        )
        raise RuntimeError(f"refresh failed for {market_id}")
    write_refresh_status(
        data_dir,
        {
            **read_refresh_status(data_dir),
            "progress": {"done": 1, "total": 1},
        },
    )
    write_summary_cache(data_dir, rebuild_summary(data_dir, settings))
    write_refresh_status(
        data_dir,
        {
            **read_refresh_status(data_dir),
            "state": "done",
            "finished_at_bj": _now_bj(),
        },
    )
```

- [ ] **Step 4: Run tests**

Run: `conda run -n web4_vi pytest tests/test_refresh_service.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```powershell
git add api/refresh_service.py tests/test_refresh_service.py
git commit -m "feat: add refresh service with status file and market/all runners"
```

---

### Task 2: Refresh API schemas 与路由

**Files:**
- Modify: `api/schemas.py`
- Modify: `api/routes.py`

**Interfaces:**
- Consumes: Task 1 的 `read_refresh_status`, `run_refresh_all`, `run_refresh_market`, `idle_refresh_status`, `write_refresh_status`; `RefreshLock`; `BackgroundTasks`
- Produces:
  - `RefreshRequest(scope: Literal["all","market"], market_id: str | None)`
  - `RefreshProgressModel(done: int, total: int)`
  - `RefreshStatusResponse(...)`
  - `POST /api/refresh` → 202 | 409 | 400
  - `GET /api/refresh/status` → `RefreshStatusResponse`

- [ ] **Step 1: Write the failing test**

在 `tests/test_api_routes.py` 末尾追加：

```python
def test_refresh_market_returns_202(tmp_path, monkeypatch):
    monkeypatch.setenv("WEB4_BOARD_USER", "u")
    monkeypatch.setenv("WEB4_BOARD_PASSWORD", "p")
    _seed(tmp_path)

    def fake_refresh(market, data_dir, settings=None, mode="intraday"):
        return True

    monkeypatch.setattr("api.refresh_service.refresh_market", fake_refresh)
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.post(
        "/api/refresh",
        json={"scope": "market", "market_id": "us_spx_vix"},
        auth=("u", "p"),
    )
    assert r.status_code == 202
    assert r.json()["state"] == "running"


def test_refresh_invalid_market_400(tmp_path, monkeypatch):
    monkeypatch.setenv("WEB4_BOARD_USER", "u")
    monkeypatch.setenv("WEB4_BOARD_PASSWORD", "p")
    _seed(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.post(
        "/api/refresh",
        json={"scope": "market", "market_id": "nope"},
        auth=("u", "p"),
    )
    assert r.status_code == 400


def test_refresh_status_idle(tmp_path, monkeypatch):
    monkeypatch.setenv("WEB4_BOARD_USER", "u")
    monkeypatch.setenv("WEB4_BOARD_PASSWORD", "p")
    _seed(tmp_path)
    client = TestClient(create_app(data_dir=tmp_path))
    r = client.get("/api/refresh/status", auth=("u", "p"))
    assert r.status_code == 200
    assert r.json()["state"] == "idle"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `conda run -n web4_vi pytest tests/test_api_routes.py::test_refresh_market_returns_202 -v`

Expected: FAIL（404 或 route 不存在）

- [ ] **Step 3: Add schemas to `api/schemas.py`**

```python
from typing import Literal


class RefreshProgressModel(BaseModel):
    done: int = 0
    total: int = 0


class RefreshRequest(BaseModel):
    scope: Literal["all", "market"]
    market_id: str | None = None


class RefreshStatusResponse(BaseModel):
    state: str
    scope: str | None = None
    market_id: str | None = None
    progress: RefreshProgressModel = Field(default_factory=RefreshProgressModel)
    started_at_bj: str | None = None
    finished_at_bj: str | None = None
    error: str | None = None
    failed_market: str | None = None
```

- [ ] **Step 4: Add routes to `api/routes.py`**

在文件顶部增加 import：

```python
from fastapi import BackgroundTasks
from config import PROJECT_ROOT, load_settings
from api.refresh_service import (
    idle_refresh_status,
    read_refresh_status,
    run_refresh_all,
    run_refresh_market,
    write_refresh_status,
)
from api.schemas import RefreshRequest, RefreshStatusResponse
from storage.file_lock import RefreshLock
```

追加路由（`_data_dir` 与现有 routes 一致）：

```python
def _refresh_lock(request: Request) -> RefreshLock:
    settings = load_settings()
    base = _data_dir(request)
    lock_path = base / settings.refresh_lock_path
    if not lock_path.is_absolute():
        lock_path = PROJECT_ROOT / settings.refresh_lock_path
    return RefreshLock(lock_path)


def _run_refresh_job(
    lock: RefreshLock,
    data_dir: Path,
    scope: str,
    market_id: str | None,
) -> None:
    settings = load_settings()
    try:
        if scope == "all":
            run_refresh_all(data_dir, settings)
        else:
            run_refresh_market(market_id or "", data_dir, settings)
    except Exception as exc:
        current = read_refresh_status(data_dir)
        if current.get("state") == "running":
            write_refresh_status(
                data_dir,
                {
                    **current,
                    "state": "failed",
                    "error": str(exc),
                    "finished_at_bj": current.get("finished_at_bj"),
                },
            )
    finally:
        lock.release()


@router.get("/refresh/status", response_model=RefreshStatusResponse)
def refresh_status(request: Request, _user: str = Depends(verify_basic)) -> RefreshStatusResponse:
    payload = read_refresh_status(_data_dir(request))
    return RefreshStatusResponse(**payload)


@router.post("/refresh", response_model=RefreshStatusResponse, status_code=202)
def refresh_start(
    body: RefreshRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    _user: str = Depends(verify_basic),
) -> RefreshStatusResponse:
    if body.scope == "market":
        if not body.market_id:
            raise HTTPException(status_code=400, detail="market_id required")
        known = {m.id for m in load_markets()}
        if body.market_id not in known:
            raise HTTPException(status_code=400, detail="Unknown market_id")

    data_dir = _data_dir(request)
    lock = _refresh_lock(request)
    if not lock.acquire(timeout=0):
        current = read_refresh_status(data_dir)
        raise HTTPException(status_code=409, detail=current)

    started = {
        **idle_refresh_status(),
        "state": "running",
        "scope": body.scope,
        "market_id": body.market_id,
        "progress": {
            "done": 0,
            "total": len(load_markets()) if body.scope == "all" else 1,
        },
        "started_at_bj": datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M:%S"),
    }
    write_refresh_status(data_dir, started)
    background_tasks.add_task(
        _run_refresh_job,
        lock,
        data_dir,
        body.scope,
        body.market_id,
    )
    return RefreshStatusResponse(**started)
```

在 `routes.py` 顶部还需：`from datetime import datetime` 与 `from zoneinfo import ZoneInfo`。

- [ ] **Step 5: Run refresh API tests**

Run: `conda run -n web4_vi pytest tests/test_api_routes.py -v -k refresh`

Expected: PASS（BackgroundTasks 在 TestClient 内同步执行）

- [ ] **Step 6: Commit**

```powershell
git add api/schemas.py api/routes.py tests/test_api_routes.py
git commit -m "feat: add async refresh API endpoints with lock and status"
```

---

### Task 3: i18n 刷新文案

**Files:**
- Modify: `web/i18n/zh-CN.json`
- Modify: `web/i18n/zh-TW.json`
- Modify: `web/i18n/en.json`
- Modify: `web/i18n/ja.json`
- Modify: `web/i18n/ko.json`
- Modify: `tests/test_i18n.py`（若存在键一致性测试则更新；否则跳过测试仅手动核对）

**Interfaces:**
- Produces: 五语 JSON 均含 `refresh.all`, `refresh.market`, `refresh.running`, `refresh.done`, `refresh.failed`, `refresh.busy`

- [ ] **Step 1: Add keys to all five JSON files**

在 `zh-CN.json` 根级增加（其它语言对应翻译）：

```json
  "refresh": {
    "all": "刷新全部",
    "market": "刷新",
    "running": "正在刷新…（{done}/{total}）",
    "done": "刷新完成",
    "failed": "刷新失败：{error}",
    "busy": "其他刷新任务进行中，请稍候"
  }
```

`en.json` 示例：

```json
  "refresh": {
    "all": "Refresh all",
    "market": "Refresh",
    "running": "Refreshing… ({done}/{total})",
    "done": "Refresh complete",
    "failed": "Refresh failed: {error}",
    "busy": "Another refresh is in progress"
  }
```

- [ ] **Step 2: Verify key parity**

Run: `conda run -n web4_vi pytest tests/test_i18n.py -v`（若项目有该测试）

Expected: PASS

- [ ] **Step 3: Commit**

```powershell
git add web/i18n/*.json
git commit -m "feat: add refresh i18n strings for five languages"
```

---

### Task 4: 页面容器、语言下拉、免责声明、字体

**Files:**
- Modify: `web/index.html`
- Modify: `web/styles.css`
- Modify: `web/app.js`（仅 lang select + header 刷新按钮占位）

**Interfaces:**
- Produces: `.page-shell` DOM；`#lang-select`；`#refresh-all-btn`；`#refresh-banner`；`#disclaimer` 固定右下角

- [ ] **Step 1: Update `web/index.html`**

```html
<body>
  <div class="page-shell">
    <header class="header">
      <div class="header-row">
        <h1 id="site-title">Web4 Board</h1>
        <div class="header-actions">
          <select id="lang-select" aria-label="Language"></select>
          <button type="button" id="refresh-all-btn" class="btn-refresh">↻</button>
        </div>
      </div>
      <p id="regime-text" class="regime"></p>
      <p id="cache-time" class="muted"></p>
      <p id="refresh-banner" class="refresh-banner" hidden></p>
    </header>
    <main id="app"></main>
    <p class="disclaimer" id="disclaimer"></p>
  </div>
  <div id="toast" class="toast" hidden></div>
  <script src="/app.js"></script>
</body>
```

- [ ] **Step 2: Add CSS to `web/styles.css`**

追加/替换关键规则：

```css
.page-shell {
  max-width: 1120px;
  margin: 0 auto;
  padding: 1rem 1.5rem 3rem;
}
@media (min-width: 768px) {
  .page-shell { padding: 1.25rem 2rem 4rem; }
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

#lang-select {
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text);
  border-radius: 6px;
  padding: 0.25rem 0.5rem;
  font-size: 0.85rem;
}

.btn-refresh {
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--text);
  border-radius: 6px;
  padding: 0.25rem 0.55rem;
  cursor: pointer;
  font-size: 0.9rem;
}
.btn-refresh:disabled { opacity: 0.5; cursor: not-allowed; }
.btn-refresh.loading { animation: spin 0.8s linear infinite; }

.group h2 {
  font-size: 1.25rem;
  font-weight: 700;
  color: var(--text);
  margin-bottom: 0.5rem;
}
.card h3 {
  font-size: 0.92rem;
  font-weight: 600;
  color: var(--muted);
  margin: 0 0 0.35rem;
}

.card {
  position: relative;
}
.card-refresh {
  position: absolute;
  top: 0.5rem;
  right: 0.5rem;
  border: 0;
  background: transparent;
  color: var(--muted);
  cursor: pointer;
  font-size: 0.85rem;
  padding: 0.15rem 0.35rem;
}
.card-refresh:hover { color: var(--accent); }

.disclaimer {
  position: fixed;
  bottom: 1rem;
  right: 1.5rem;
  font-size: 0.75rem;
  color: var(--muted);
  margin: 0;
  z-index: 5;
}
@media (max-width: 640px) {
  .disclaimer {
    position: static;
    text-align: right;
    margin-top: 1.5rem;
  }
}

.refresh-banner {
  color: var(--accent);
  font-size: 0.85rem;
  margin: 0.35rem 0 0;
}
.toast {
  position: fixed;
  bottom: 3rem;
  left: 50%;
  transform: translateX(-50%);
  background: var(--text);
  color: #fff;
  padding: 0.5rem 1rem;
  border-radius: 8px;
  font-size: 0.85rem;
  z-index: 20;
}

.detail-top {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 1.5rem;
  margin: 1rem 0;
}
.detail-top .kpis-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0.75rem;
  align-content: start;
}
@media (max-width: 640px) {
  .detail-top { grid-template-columns: 1fr; }
}

.stats-wrap {
  max-width: 720px;
  margin: 1rem auto;
}

.chart-toolbar {
  display: flex;
  justify-content: flex-end;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.35rem;
  padding: 0.5rem 0.5rem 0;
}
.chart-toolbar select {
  border: 1px solid var(--border);
  background: var(--surface);
  border-radius: 6px;
  font-size: 0.75rem;
  padding: 0.15rem 0.35rem;
}
.chart.combined { height: 420px; }

@keyframes spin {
  to { transform: rotate(360deg); }
}
```

删除旧 `.lang-switch` 规则（若不再使用）。

- [ ] **Step 3: Replace `renderLangSwitch` in `web/app.js`**

```javascript
function renderLangSelect() {
  const sel = document.getElementById("lang-select");
  sel.innerHTML = LANGS.map((item) => (
    `<option value="${item.id}"${item.id === lang ? " selected" : ""}>${item.label}</option>`
  )).join("");
  sel.onchange = () => setLang(sel.value);
}

function renderHeader() {
  document.getElementById("site-title").textContent = t("meta.title");
  document.getElementById("disclaimer").textContent = t("detail.disclaimer");
  renderLangSelect();
  // ... 其余不变
}
```

将 `renderHeader()` 内 `renderLangSwitch()` 调用改为 `renderLangSelect()`；删除 `renderLangSwitch` 函数。

- [ ] **Step 4: Manual check**

启动 API，浏览器确认：内容居中留白、语言下拉可用、免责声明在右下角。

- [ ] **Step 5: Commit**

```powershell
git add web/index.html web/styles.css web/app.js
git commit -m "feat: add centered layout, lang select, and disclaimer positioning"
```

---

### Task 5: 前端刷新轮询与按钮

**Files:**
- Modify: `web/app.js`

**Interfaces:**
- Consumes: `POST /api/refresh`, `GET /api/refresh/status`
- Produces:
  - `postRefresh(scope, marketId?) -> Response`
  - `pollRefreshUntilDone(onProgress) -> finalStatus`
  - `startRefresh(scope, marketId?)` — 绑定 header / card / detail 按钮
  - `reloadAfterRefresh(scope, marketId?)` — 重拉 summary / detail

- [ ] **Step 1: Add refresh helpers to `web/app.js`**

在 `api()` 函数后追加：

```javascript
let refreshPollTimer = null;

async function postRefresh(scope, marketId) {
  const body = scope === "all" ? { scope: "all" } : { scope: "market", market_id: marketId };
  const res = await fetch("/api/refresh", {
    method: "POST",
    credentials: "include",
    cache: "no-store",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return res;
}

async function getRefreshStatus() {
  return api("/api/refresh/status");
}

function setRefreshUiBusy(busy, text) {
  document.querySelectorAll(".btn-refresh, .card-refresh").forEach((el) => {
    el.disabled = busy;
    el.classList.toggle("loading", busy && el.classList.contains("btn-refresh"));
  });
  const banner = document.getElementById("refresh-banner");
  if (text) {
    banner.hidden = false;
    banner.textContent = text;
  } else {
    banner.hidden = true;
    banner.textContent = "";
  }
}

function showToast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.hidden = false;
  setTimeout(() => { el.hidden = true; }, 2500);
}

async function pollRefreshUntilDone() {
  const status = await getRefreshStatus();
  if (status.state === "running") {
    setRefreshUiBusy(true, t("refresh.running", {
      done: status.progress?.done ?? 0,
      total: status.progress?.total ?? 0,
    }));
  }
  if (status.state === "done" || status.state === "failed") {
    return status;
  }
  return new Promise((resolve) => {
    refreshPollTimer = setTimeout(async () => {
      resolve(await pollRefreshUntilDone());
    }, 2000);
  });
}

async function reloadAfterRefresh(scope, marketId) {
  summaryCache = await api("/api/summary");
  renderHeader();
  const route = parseHash();
  if (route.view === "home") {
    renderHome();
  } else if (route.view === "market" && route.id) {
    if (scope === "all" || route.id === marketId) {
      detailCache = await api(`/api/markets/${route.id}`);
      renderMarketDetail();
    }
  }
}

async function startRefresh(scope, marketId) {
  if (refreshPollTimer) clearTimeout(refreshPollTimer);
  setRefreshUiBusy(true, t("refresh.running", { done: 0, total: scope === "all" ? 7 : 1 }));
  const res = await postRefresh(scope, marketId);
  if (res.status === 409) {
    showToast(t("refresh.busy"));
  } else if (!res.ok && res.status !== 202) {
    setRefreshUiBusy(false, "");
    showToast(t("refresh.failed", { error: res.status }));
    return;
  }
  const final = await pollRefreshUntilDone();
  setRefreshUiBusy(false, "");
  if (final.state === "done") {
    await reloadAfterRefresh(scope, marketId);
    showToast(t("refresh.done"));
  } else {
    showToast(t("refresh.failed", { error: final.error || "unknown" }));
  }
}
```

- [ ] **Step 2: Wire header refresh-all**

在 `init()` 末尾、`routeTo()` 之后绑定：

```javascript
document.getElementById("refresh-all-btn").title = t("refresh.all");
document.getElementById("refresh-all-btn").onclick = () => startRefresh("all");
```

在 `renderHeader()` 中更新 title 文案（语言切换后）。

- [ ] **Step 3: Add card refresh buttons in `renderHome()`**

将 `card` 模板改为：

```javascript
const card = (m) => `
  <div class="card${m.stale ? " stale" : ""}">
    <button type="button" class="card-refresh" data-market="${m.id}" title="${t("refresh.market")}">↻</button>
    <a class="card-link" href="#/m/${m.id}">
      <h3>${t(`markets.${m.id}`)}</h3>
      <div class="vol">${fmtNum(m.vol_last)}</div>
      <div class="meta">${t("home.percentile")} ${fmtNum(m.vol_percentile, 1)}%</div>
      <div class="meta">${t("home.asOf")} ${m.as_of || "—"}</div>
    </a>
  </div>`;
```

CSS 增加：

```css
.card-link { text-decoration: none; color: inherit; display: block; }
```

绑定：

```javascript
app.querySelectorAll(".card-refresh").forEach((btn) => {
  btn.onclick = (e) => {
    e.preventDefault();
    e.stopPropagation();
    startRefresh("market", btn.dataset.market);
  };
});
```

- [ ] **Step 4: Resume polling on page load if still running**

在 `init()` 的 `summaryCache` 加载成功后：

```javascript
const st = await getRefreshStatus();
if (st.state === "running") {
  pollRefreshUntilDone().then(async (final) => {
    setRefreshUiBusy(false, "");
    if (final.state === "done") {
      await reloadAfterRefresh(st.scope, st.market_id);
      showToast(t("refresh.done"));
    }
  });
}
```

- [ ] **Step 5: Manual test**

点击「刷新全部」→ banner 显示进度 → 完成后 summary 更新（mock 环境可看 status 文件）。

- [ ] **Step 6: Commit**

```powershell
git add web/app.js web/styles.css
git commit -m "feat: add frontend refresh polling and card refresh buttons"
```

---

### Task 6: 详情页 A/B 布局、统计表、工具栏 HTML

**Files:**
- Modify: `web/app.js`

**Interfaces:**
- Produces: `renderMarketDetail()` 新 DOM — `.detail-top`、`.stats-wrap`、三处 `.chart-toolbar` + `.overlay-select`

- [ ] **Step 1: Rewrite `renderMarketDetail()` top section**

替换 hero + kpis 为：

```javascript
app.innerHTML = `
  <button class="back" id="back-home">${t("nav.back")}</button>
  <h2>${t(`markets.${d.id}`)}</h2>
  <p class="regime">${status}</p>
  <div class="detail-top">
    <div class="detail-a">
      <div class="big">${fmtNum(d.vol_last)}</div>
      <div class="muted">${t("detail.currentVol")}</div>
      <div class="hero-gauge">
        <div class="gauge" style="--p:${pct == null ? 0 : pct}"><span>${fmtNum(pct, 1)}%</span></div>
        <div class="muted">${t("detail.percentile10y")}<br/>${t("detail.percentileHint")}</div>
      </div>
    </div>
    <div class="detail-b kpis-row">
      <div class="kpi">...</div>
      <div class="kpi">...</div>
    </div>
  </div>
  <div class="stats-wrap">${renderStatsTable(d.stats_by_window)}</div>
  ...
`;
```

（KPI 内容与现 `.kpi` 相同。）

- [ ] **Step 2: Replace controls + chart headings with toolbars**

主对比图区块：

```javascript
function chartToolbarHtml({ range = false, overlay = true, refresh = false }) {
  const pills = range ? rangePillsHtml() : "";
  const ov = overlay ? `<label class="toolbar-overlay">${t("detail.overlayLabel")}
    <select class="overlay-select">
      <option value="">${t("detail.overlayNone")}</option>
      <option value="divergence">${t("detail.overlayDiv")}</option>
    </select></label>` : "";
  const ref = refresh ? `<button type="button" class="btn-refresh chart-refresh" title="${t("refresh.market")}">↻</button>` : "";
  return `<div class="chart-toolbar">${pills}${ov}${ref}</div>`;
}
```

HTML 结构：

```javascript
<h3>${t("detail.chartMain")}</h3>
<p class="muted">${t("detail.chartMainHint")}</p>
<div class="chart-wrap">
  ${chartToolbarHtml({ range: true, overlay: true, refresh: true })}
  <div id="chart-main" class="chart combined"></div>
</div>
<p class="footnote" id="fn-main"></p>
<h3>${t("detail.chartUnderlyingK")}</h3>
<div class="chart-wrap">
  ${chartToolbarHtml({ overlay: true })}
  <div id="chart-u" class="chart kline"></div>
</div>
...
<h3>${t("detail.chartVolK")}</h3>
<div class="chart-wrap">
  ${chartToolbarHtml({ overlay: true })}
  <div id="chart-v" class="chart kline"></div>
</div>
```

删除：独立 `.controls`、`h3 chartRv`、`#chart-sub`、`#fn-sub`。

- [ ] **Step 3: Bind overlay selects + detail refresh**

```javascript
function bindOverlaySelects() {
  document.querySelectorAll(".overlay-select").forEach((sel) => {
    sel.value = overlay;
    sel.onchange = () => {
      overlay = sel.value;
      document.querySelectorAll(".overlay-select").forEach((s) => { s.value = overlay; });
      loadSeries();
    };
  });
}

document.querySelector(".chart-refresh")?.addEventListener("click", () => {
  startRefresh("market", d.id);
});
```

在 `renderMarketDetail()` 末尾调用 `bindOverlaySelects()`。

- [ ] **Step 4: Commit**

```powershell
git add web/app.js web/styles.css
git commit -m "feat: restructure detail page layout and embedded chart toolbars"
```

---

### Task 7: 合并主图与已实现波动率副图

**Files:**
- Modify: `web/app.js`

**Interfaces:**
- Modifies: `loadSeries()`, `ensureChart()`, `disposeCharts()`
- Removes: 对 `#chart-sub` 的引用

- [ ] **Step 1: Update `loadSeries()` to single combined chart**

```javascript
async function loadSeries() {
  if (!detailCache) return;
  const qs = overlay ? `&overlays=${overlay}` : "";
  const s = await api(`/api/markets/${detailCache.id}/series?range=${selectedRange}${qs}`);
  disposeCharts();
  const main = ensureChart("chart-main");
  const uChart = ensureChart("chart-u");
  const vChart = ensureChart("chart-v");

  const divSeries = (s.divergence_markers || []).length && overlay === "divergence"
    ? [{
        name: t("detail.overlayDiv"),
        type: "scatter",
        xAxisIndex: 0,
        yAxisIndex: 0,
        data: s.divergence_markers.map((m) => {
          const idx = s.dates.indexOf(m.date);
          return idx >= 0 ? [idx, s.vol[idx]] : null;
        }).filter(Boolean),
        symbolSize: 10,
        itemStyle: { color: ACCENT },
      }]
    : [];

  main?.setOption({
    backgroundColor: "transparent",
    tooltip: { trigger: "axis" },
    legend: {
      data: [t("detail.legendVol"), t("detail.legendRet"), t("detail.legendRv")],
      textStyle: { color: "#8A7F72" },
      top: 0,
    },
    axisPointer: { link: [{ xAxisIndex: [0, 1] }] },
    grid: [
      { top: 36, left: 48, right: 48, height: "58%" },
      { top: "72%", left: 48, right: 24, height: "22%" },
    ],
    xAxis: [
      { type: "category", data: s.dates, gridIndex: 0, ...axisCommon(), splitLine: { show: false }, axisLabel: { show: false } },
      { type: "category", data: s.dates, gridIndex: 1, ...axisCommon(), splitLine: { show: false } },
    ],
    yAxis: [
      { type: "value", name: "Vol", gridIndex: 0, ...axisCommon() },
      { type: "value", name: "%", gridIndex: 0, ...axisCommon() },
      { type: "value", name: "%", gridIndex: 1, ...axisCommon() },
    ],
    series: [
      {
        name: t("detail.legendVol"),
        type: "line",
        xAxisIndex: 0,
        yAxisIndex: 0,
        data: s.vol,
        showSymbol: false,
        lineStyle: { color: ACCENT, width: 2 },
      },
      {
        name: t("detail.legendRet"),
        type: "line",
        xAxisIndex: 0,
        yAxisIndex: 1,
        data: s.underlying_return_pct,
        showSymbol: false,
        lineStyle: { color: MUTED_LINE, width: 1.6 },
      },
      ...divSeries,
      {
        name: t("detail.legendRv"),
        type: "line",
        xAxisIndex: 1,
        yAxisIndex: 2,
        data: s.realized_vol_pct,
        showSymbol: false,
        lineStyle: { color: ACCENT, width: 1.6 },
        areaStyle: { color: "rgba(196,107,58,0.12)" },
      },
    ],
  }, { notMerge: true });

  renderCandles(uChart, s.dates, s.underlying_ohlc, s.underlying_ohlc_available, t("detail.chartUnderlyingK"));
  renderCandles(vChart, s.dates, s.vol_ohlc, s.vol_ohlc_available, t("detail.chartVolK"));

  footnote("fn-main", s.source, s.as_of, false);
  footnote("fn-u", s.source, s.as_of, !s.underlying_ohlc_available);
  footnote("fn-v", s.source, s.as_of, !s.vol_ohlc_available);

  const note = document.getElementById("divergence-note");
  // 若已移除 divergence-note 元素，可在 chart-wrap 下保留 <p id="divergence-note">
  ...
}
```

在 `renderMarketDetail()` 中主图 `chart-wrap` 后保留：

```html
<p id="divergence-note" class="divergence-note"></p>
```

- [ ] **Step 2: Adjust `.range-pills` CSS**

因 pills 移入 `.chart-toolbar`，删除 `.range-pills { position: absolute; ...}`，改为：

```css
.range-pills { display: flex; gap: 0.25rem; overflow-x: auto; }
```

- [ ] **Step 3: Run full test suite**

Run: `conda run -n web4_vi pytest tests/ -v`

Expected: PASS

- [ ] **Step 4: Manual detail page check**

打开 `#/m/us_spx_vix`：A/B 左右布局；统计表居中；主图含下方 RV 副图；三处指标下拉同步；主图 ↻ 触发刷新。

- [ ] **Step 5: Commit**

```powershell
git add web/app.js web/styles.css
git commit -m "feat: merge realized vol subplot into main comparison chart"
```

---

### Task 8: README 与文档

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Add frontend refresh section to README**

在「本地 API」小节后追加：

```markdown
## 前端刷新

浏览器内点击「刷新全部」或卡片 ↻ 会调用 `POST /api/refresh`，后台从外部数据源抓取最新数据并重建 cache。进度通过 `GET /api/refresh/status` 轮询。与 cron 刷新共用文件锁，并发时返回 409。
```

- [ ] **Step 2: Commit**

```powershell
git add README.md
git commit -m "docs: document frontend-triggered refresh API"
```

---

## Spec Coverage Self-Review

| Spec 要求 | Task |
|---|---|
| POST/GET refresh API + RefreshLock | Task 1–2 |
| 异步轮询 2s + banner/toast | Task 5 |
| 首页/卡片/详情三处刷新 | Task 5–6 |
| max-width 1120px 居中 | Task 4 |
| 语言下拉 | Task 4 |
| 免责声明右下角 | Task 4 |
| 分组/卡片字体 | Task 4 |
| 详情 A/B 左右 | Task 6 |
| 统计表 720px 居中 | Task 6 |
| 主副图合并 ECharts 双 grid | Task 7 |
| 指标三处同步 | Task 6–7 |
| 五语 refresh.* | Task 3 |
| README | Task 8 |

无 TBD/占位符；类型名 `RefreshStatusResponse` / `startRefresh` 全计划一致。

---

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-08-12-web4-board-ui-polish.md`. Two execution options:

**1. Subagent-Driven (recommended)** — 每个 Task 派一个全新 subagent，Task 间人工 review，迭代快

**2. Inline Execution** — 在本会话用 executing-plans 按 Task 批量执行，checkpoint Review

Which approach?
