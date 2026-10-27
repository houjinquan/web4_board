# web4_board 前端改版 + OAS History Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把 web4_board 顶栏改成 Data Board + 首页/数据中心/研究中心 + 搜索，首页展示四组指数对摘要；美股期权去掉 OI/VolPCR、加上 OAS History 图与表；web4_option 用 JSON 批量下载 OAS；折线主线宽降为 60%。

**Architecture:** 壳与路由仍在 `web/js/core.js` + `app.js`（hash SPA）。首页消费现有 `GET /api/summary`。搜索新增 board 侧 `GET /api/search`。OAS 仍落在 `web4_option/data/oas_daily/parquet/`；board 新增只读 History API，期权刷新服务里 best-effort 调用 `run_oas_daily_update`。期权页 History 用独立 ECharts + 按钮条，不改 OptionCharts 缓存 schema。

**Tech Stack:** Python 3.11、FastAPI、pandas/parquet、vanilla ES modules、ECharts 5、五份 `web/i18n/*.json`、pytest；`web4_option` 与 `web4_board` 为**两个独立 git 仓库**。

**Spec:** `docs/superpowers/specs/2026-10-27-web4-board-frontend-oas-redesign-design.md`

## Global Constraints

- 顶栏左→右：`Data Board` → 搜索 → 首页 | 数据中心 | 研究中心 → 登录/语言/主题/刷新。浅色靠拢 coffee；深色开关保留。
- `#/` 为首页；数据中心默认 `#/m/us_spx_vix`；子 tab 顺序不变（`SENTIMENT_BOARDS` + options + `MACRO_TABS`）。
- 研究中心全员可见；非管理员页内权限不足；管理员仍进策略优化。
- 首页四卡：`us_spx_vix`, `us_ndx_vxn`, `jp_n225_jniv`, `hk_hscei_vhscei`；字段来自 summary；无 sparkline、无早报。
- 搜索：`GET /api/search?q=` → `markets` / `macro` / `options`；不含 tune。
- OAS JSON：`web4_option/config/oas_daily_tickers.json`，七标的；`--ticker all` 读它。期权 chips **不**改由此驱动。
- History：默认叠加 `price`+`max_pain`；仅 `OAS_DAILY_COLUMNS`；与价图独立 zoom；无文件空态。
- `lineWidthPrimary`：light `1.5`，dark `1.2`。
- 除非用户另行要求，**不要** `git commit`（两仓皆然）。

## Review Focus

- `#/` 不得再跳到 `us_spx_vix`；点数据中心才进默认板。Task 4 用路由/渲染钉住。
- 未登录与普通用户都能看见「研究中心」，点开是权限不足而不是 404/隐藏 tab。Task 4 钉住。
- `--ticker all` 缺 JSON 或空列表要明确失败，不得默默只跑 USAR。Task 1 钉住。
- 某 ticker 无 OAS parquet 时，价图 API 仍 200，History API 返回空/404 约定且 UI 空态。Task 2 + Task 7 钉住。
- 期权刷新在 OAS upsert 抛错时，Yahoo/cache 路径仍标记成功（OAS 失败只记日志）。Task 2 钉住。

## File map

| 区域 | 新建 | 修改 |
|------|------|------|
| OAS 多标的 | `web4_option/config/oas_daily_tickers.json` | `ingest/oas_daily/__main__.py`, `pipeline.py`（可选小助手）, `tests/test_oas_daily.py`, README |
| Board OAS API | `api/oas_history.py`（或 `metrics/oas_history.py`）, 路由挂在 `options_routes.py` | `options_refresh_service.py`, tests |
| 壳/首页/搜索 | `web/js/home.js`, `web/js/search.js`, `api/search.py` | `index.html`, `styles.css`, `core.js`, `app.js`, `risk.js`（去掉 redirect home）, `state.js`, i18n×5 |
| 期权 History UI | （可内聚在 `options.js` 或拆 `oasHistory.js`） | `options.js`, i18n, styles |
| 线宽 | — | `web/js/charts.js` |

---

### Task 1: web4_option — OAS 多标的 JSON + `--ticker all`

**Files:**
- Create: `web4_option/config/oas_daily_tickers.json`
- Modify: `web4_option/ingest/oas_daily/__main__.py`
- Modify: `web4_option/ingest/oas_daily/pipeline.py`（若抽出 `load_oas_daily_tickers(root) -> list[str]`）
- Test: `web4_option/tests/test_oas_daily.py`
- Modify: `web4_option/README.md`（一句 CLI 说明）

**Interfaces:**
- Produces: `load_oas_daily_tickers(root: Path | None = None) -> list[str]`，读 `config/oas_daily_tickers.json` 的 `tickers`（uppercase、去重保序）。文件缺失或非空 list 校验失败时抛 `ValueError`。
- Produces: CLI `--ticker all` 对列表逐个调用现有 `run_oas_daily_update`；任一失败则进程 exit code ≠ 0，但仍继续跑完其余（或失败即停——**选继续跑完并汇总**，打印每票 status）。
- Consumes: 现有 `run_oas_daily_update(ticker, ...)`。

- [ ] **Step 1: Write the failing test**

```python
def test_load_oas_daily_tickers_from_json(tmp_path, monkeypatch):
    cfg = tmp_path / "config"
    cfg.mkdir()
    (cfg / "oas_daily_tickers.json").write_text(
        '{"tickers":["qqq","SPY","USAR","MP","RKLB","SPCX","TSLA"]}',
        encoding="utf-8",
    )
    from ingest.oas_daily.pipeline import load_oas_daily_tickers
    assert load_oas_daily_tickers(tmp_path) == [
        "QQQ", "SPY", "USAR", "MP", "RKLB", "SPCX", "TSLA"
    ]

def test_cli_ticker_all_invokes_each(monkeypatch, tmp_path):
    # stub load list to ["AA","BB"]; stub run_oas_daily_update; invoke main(["update","--ticker","all"])
    # assert call order AA, BB and exit 0 when both ok
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_oas_daily.py::test_load_oas_daily_tickers_from_json tests/test_oas_daily.py::test_cli_ticker_all_invokes_each -v`  
（cwd: `web4_option`）  
Expected: FAIL（符号未定义或 CLI 不认 `all`）

- [ ] **Step 3: Implement JSON + CLI**

写入七标的默认 JSON。`__main__.py`：若 `args.ticker.strip().upper() == "ALL"` 则加载列表并循环；否则保持单票。`--json-file` / `--html-file` 与 `all` 互斥（同时出现则 argparse error）。

- [ ] **Step 4: Run test to verify it passes**

Run: 同上 pytest 命令  
Expected: PASS

- [ ] **Step 5: Do not commit**

---

### Task 2: Board — OAS History 只读 API + 刷新顺带 upsert

**Files:**
- Create: `web4_board/metrics/oas_history.py`（读 parquet → 列字典）
- Modify: `web4_board/api/options_routes.py`（在 `/options/{ticker}` **之前**注册更具体路由）
- Modify: `web4_board/api/schemas.py`（可选 Pydantic 模型）
- Modify: `web4_board/api/options_refresh_service.py`（`run_options_rebuild` 循环内 best-effort）
- Test: `web4_board/tests/test_oas_history_api.py`（新建）
- Modify: `web4_board/tests/test_options_refresh_service.py`

**Interfaces:**
- Produces: `read_oas_daily_history(option_root: Path, ticker: str) -> dict | None`  
  有文件时返回  
  `{ "ticker", "dates": [...], "columns": { <col>: list[float|null] }, "as_of": str|null }`  
  列集合 = `OAS_DAILY_COLUMNS` 去掉 `date`；百分数保持 parquet 小数。无文件 → `None`。
- Produces: `GET /api/options/{ticker}/oas-history` → 200 + 上式；无文件 → **200 + `{ "ticker", "missing": true, "dates": [], "columns": {} }`**（便于前端空态，避免与价图 404 混淆）。
- Produces: `run_options_rebuild` 在每个 `sym` 的 Yahoo/cache 逻辑之后调用 `run_oas_daily_update(sym, root=option_root)`（或等价 import）；异常只 `logger.exception`，不写入 `failed_tickers`。

- [ ] **Step 1: Write the failing tests**

```python
def test_oas_history_missing_returns_empty_payload(client_with_tmp):
    r = client_with_tmp.get("/api/options/QQQ/oas-history")
    assert r.status_code == 200
    body = r.json()
    assert body["missing"] is True
    assert body["dates"] == []

def test_oas_history_reads_parquet(client_with_fixture):
    # plant minimal parquet under option_root/data/oas_daily/parquet/MP.parquet
    body = client_with_fixture.get("/api/options/MP/oas-history").json()
    assert body["missing"] is False
    assert "price" in body["columns"]
    assert len(body["dates"]) == len(body["columns"]["price"])

def test_options_refresh_oas_failure_does_not_fail_job(tmp_path, monkeypatch):
    # monkeypatch run_oas_daily_update to raise; Yahoo path succeeds
    # assert refresh status state == "done"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_oas_history_api.py tests/test_options_refresh_service.py -k oas -v`  
（cwd: `web4_board`）  
Expected: FAIL

- [ ] **Step 3: Implement reader, route, refresh hook**

用现有 `default_option_root()` / `web4_option_path()` 解析根目录。刷新处动态 import `ingest.oas_daily.pipeline.run_oas_daily_update`，避免硬依赖导致 board 单测 import 失败时再 skip/mock。

- [ ] **Step 4: Run tests to verify they pass**

Run: 同上  
Expected: PASS

- [ ] **Step 5: Do not commit**

---

### Task 3: 折线 `lineWidthPrimary` × 0.6

**Files:**
- Modify: `web4_board/web/js/charts.js`（`chartTheme` 内 light/dark 常量）

**Interfaces:**
- Produces: `lineWidthPrimary` light `1.5`，dark `1.2`；secondary/tertiary 不变。

- [ ] **Step 1: 改常量**

```javascript
lineWidthPrimary: isLight ? 1.5 : 1.2,
```

- [ ] **Step 2: 手动或现有 charts 单测确认无其它硬编码 2.5 主线宽**

Run: `rg "lineWidthPrimary|2\\.5" web/js/charts.js web/js/risk.js web/js/options.js`  
Expected: 主宽只来自 `chartTheme`

- [ ] **Step 3: Do not commit**

---

### Task 4: 顶栏三枢纽 + 路由 + 研究中心权限可见

**Files:**
- Modify: `web4_board/web/index.html`（header 结构：brand 链接、`#global-search` 槽、`#hub-nav`、原 actions）
- Modify: `web4_board/web/js/core.js`（`renderTabs` → 一级 hub + 条件二级子 tab；研究中心始终渲染）
- Modify: `web4_board/web/js/app.js` / `web4_board/web/js/risk.js`（`renderHome` 不再 `location.replace`）
- Modify: `web4_board/web/js/tune.js`（非管理员渲染权限不足页，而不是 `return null` 早退导致空白）
- Modify: `web4_board/web/js/state.js`（如需 `HUBS` / `HOME_MARKET_IDS`）
- Modify: `web4_board/web/i18n/zh-CN.json`, `en.json` 及其余 locale（`hubs.home|data|research`、`auth.insufficientPermission`、brand 相关）
- Modify: `web4_board/web/styles.css`（coffee 向顶栏：白底、72px 量级、一级 nav 底边 active）
- Test: `web4_board/tests/test_i18n.py`（更新仍断言旧「仅 admin 才有 tune tab」的部分）

**Interfaces:**
- Produces: 一级 hub `home` → `#/`；`data` → `#/m/us_spx_vix`（若当前已在 data 子路由则只高亮、不强制跳转——**实现选：点击 data 若已在 market/options/macro 则保持当前 hash，仅从 home/research 点入才进默认板**）；`research` → `#/tune`。
- Produces: 二级子 tab 仅当 `route` 属 data 中心时显示，顺序同现 `renderTabs` 内容。
- Produces: `isAdmin()` 为 false 时仍显示研究中心链接；`#/tune` 正文为权限不足。

- [ ] **Step 1: Write/adjust failing i18n or轻量 DOM 契约测试**

更新 `tests/test_i18n.py` 中断言「仅 admin 渲染 tune」的逻辑：改为断言 i18n 含 `hubs.research` / `auth.insufficientPermission`，且 `core.js`/`tune.js` 含权限不足路径。

- [ ] **Step 2: Run to verify fail/旧断言需改**

Run: `python -m pytest tests/test_i18n.py -v`  
Expected: 按新断言 FAIL 或旧断言 FAIL

- [ ] **Step 3: Implement header + hubs + stop home redirect**

`risk.js` 的 `renderHome` 改为调用新 `home.js`（Task 5 可先留空壳）。`app.js` `routeTo` 对 `view==="home"` 渲染首页。

- [ ] **Step 4: Run tests**

Run: `python -m pytest tests/test_i18n.py -v`  
Expected: PASS

- [ ] **Step 5: Do not commit**

---

### Task 5: 首页四卡

**Files:**
- Create: `web4_board/web/js/home.js`
- Modify: `web4_board/web/js/app.js`（import `renderHome` from `home.js`，去掉对 `risk.js` redirect home 的依赖）
- Modify: `web4_board/web/js/risk.js`（删除或改写旧 `renderHome` redirect）
- Modify: `web4_board/web/js/state.js` — `HOME_MARKET_IDS = ["us_spx_vix","us_ndx_vxn","jp_n225_jniv","hk_hscei_vhscei"]`
- Modify: i18n（`home.tagline`, `home.marketsHeading`）
- Modify: `styles.css`（hero + trend-pill 类，可参考 coffee，避免整页抄报告区）

**Interfaces:**
- Consumes: `GET /api/summary`（现有 `SummaryResponse`：`regime_text`, `markets[]`）。
- Produces: `renderHome(root)` 填充 tagline、可选 regime 一行、四卡；只展示 `HOME_MARKET_IDS` 中且出现在 `markets` 的项，缺失卡显示「—」。

- [ ] **Step 1: 实现 `home.js` + 接线**

固定文案用 spec §3。卡字段：`display_name`（或 i18n short）、`as_of`、`vol_last`、`vol_change_5d`、`vol_percentile`；`href=#/m/{id}`。

- [ ] **Step 2: 手动核对**

浏览器或临时：确认 `#/` 不再跳转；四卡可点进行情。

- [ ] **Step 3: Do not commit**

---

### Task 6: 全局搜索 API + 顶栏搜索 UI

**Files:**
- Create: `web4_board/api/search.py`
- Modify: `web4_board/api/routes.py`（`GET /search`）
- Create: `web4_board/web/js/search.js`（对齐 coffee：debounce、Ctrl+K、Escape、分组、窄屏 toggle）
- Modify: `web4_board/web/js/app.js`（`initGlobalSearch()`）
- Modify: `web4_board/web/js/api.js`（`search(q)`）
- Modify: `index.html` / `styles.css`
- Test: `web4_board/tests/test_search_api.py`

**Interfaces:**
- Produces: `search_board(query: str, *, markets_meta, macro_meta, option_tickers) -> dict`  
  返回  
  `{ "markets": [{"id","label","href"}], "macro": [...], "options": [{"id","label","href":"#/options/QQQ"}] }`  
  空 query → 三组皆 `[]`。匹配：id/display_name/i18n 名 casefold 包含。
- Produces: 前端分组标签 i18n：`search.groupMarkets|Macro|Options`。

- [ ] **Step 1: Write failing API test**

```python
def test_search_markets_and_options(client):
    r = client.get("/api/search?q=spx")
    assert r.status_code == 200
    data = r.json()
    assert any(x["id"] == "us_spx_vix" for x in data["markets"])
    assert "macro" in data and "options" in data
    empty = client.get("/api/search?q=").json()
    assert empty == {"markets": [], "macro": [], "options": []}
```

- [ ] **Step 2: Run to verify fail**

Run: `python -m pytest tests/test_search_api.py -v`  
Expected: FAIL

- [ ] **Step 3: Implement search backend + coffee-like UI in header slot**

数据源：`load_markets` / macro 家族或 indicators 列表 / `option_chip_tickers()`（与板上 chips 一致）。

- [ ] **Step 4: Run tests**

Run: `python -m pytest tests/test_search_api.py -v`  
Expected: PASS

- [ ] **Step 5: Do not commit**

---

### Task 7: 期权页 — 去 OI/VolPCR，加 History 图+表

**Files:**
- Create（推荐）: `web4_board/web/js/oasHistory.js`
- Modify: `web4_board/web/js/options.js`（布局：chips → 价图 → History → 表 → 策略收益；删除 `paintOiChart` / `paintVolPcrChart` 调用与 DOM）
- Modify: i18n（序列按钮标签、空态、表头）
- Modify: `styles.css`（按钮条、表横滚）

**Interfaces:**
- Consumes: `GET /api/options/{ticker}/oas-history`（Task 2）。
- Produces: 按钮条 key = columns keys；默认选中 `["price","max_pain"]`；`localStorage` key `web4_board_oas_history_series`（JSON string[]，未知 key 丢弃，空数组允许）。
- Produces: 轴分组常量：  
  - left: `price`, `max_pain`  
  - right: `atm_iv`, `put_call`, `expected_move`, `hv_20d`, `iv_rank`, `vwiv`, `skew_25d`, `term_structure`, `dividend_yield`, `risk_free_rate`, `spread`  
  - qty: 其余 greeks + `call_volume`/`put_volume`/`call_oi`/`put_oi`
- Produces: History 自有 range pills（1M/3M/6M/1Y/All）与 dataZoom，**不** `bindDetailZoomLink` 到价图。
- Produces: 表：日期倒序；列 = date + 全部 columns；`missing` 时图+表区域文案 `options.oasMissing`。

- [ ] **Step 1: 拆掉 OI/Vol 容器与 paint 调用，接上 History 壳**

保证策略选择与价图、策略收益仍工作。

- [ ] **Step 2: 实现 `oasHistory.js` 按钮条 + 多轴 ECharts + 表**

百分比列展示乘 100 + `%`（与板内其它 IV 展示一致则跟随现有 `fmtPct` 习惯）。

- [ ] **Step 3: 手动核对**

有 parquet 的 ticker：默认两条线、切换 ATM IV、缩放互不影响。无文件 ticker：空态。

- [ ] **Step 4: Do not commit**

---

### Task 8: 冒烟与文档收口

**Files:**
- Modify: `web4_board/docs/data_ingest/CURRENT.md`（若有期权节：补一句 OAS Daily 独立车道 + History API）
- Modify: `web4_option/README.md`（若 Task 1 未写全）

- [ ] **Step 1: 跑相关 pytest**

```bash
# web4_option
python -m pytest tests/test_oas_daily.py -v
# web4_board
python -m pytest tests/test_oas_history_api.py tests/test_search_api.py tests/test_options_refresh_service.py tests/test_i18n.py tests/test_options_api.py -v
```

Expected: PASS（或仅与本改版无关的既有失败需记录，不得无说明留下）

- [ ] **Step 2: 浏览器冒烟清单**

1. `#/` 首页四卡 + tagline  
2. 搜索 Ctrl+K 跳转行情/宏观/期权  
3. 数据中心子 tab 顺序与改版前一致  
4. 非管理员见研究中心 → 权限不足  
5. 期权页无 OI/VolPCR；History 可叠加；折线明显变细  
6. （可选）`python -m ingest.oas_daily update --ticker all` 在 option 仓对 fixtures/网络冒烟  

- [ ] **Step 3: Do not commit**（等用户明确要求再分别在两仓提交）

---

## Self-review notes

- Spec §2–§7 均有对应 Task：IA/首页/搜索 → 4–6；OAS JSON → 1；History API/刷新 → 2；期权 UI → 7；线宽 → 3。
- 两仓独立：Task 1 只动 `web4_option`；其余主战场 `web4_board`。
- 执行时建议顺序 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8（2 可与 3 并行；4 依赖 5 的 home 接线可先空壳）。
