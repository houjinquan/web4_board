# Strategy Rename P_V_LINK / P_OPTION_LINK Implementation Plan

> **路径注记（2026-09-24）：** 文中 `metrics/p_v_link.py` 已迁至 `strategy/p_v_link.py`。见 `docs/superpowers/specs/2026-09-24-strategy-package-align-design.md`。正文旧路径不改。

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 全链路把 board「策略1」改为 `P_V_LINK`（子 overlay LS/OL/OS），把 option「策略1/2」改为 `P_OPTION_LINK_V1/V2`；语义零变更。

**Architecture:** Board 模块/settings/market series/API/overlay/i18n 硬改名；option 共享 `build_daily_signals(..., profile=)` 合法值改为新字符串，并新增薄入口 `strategy/p_option_link_v{1,2}.py`；options cache 双轨键同步；旧 cache/localStorage 硬切无迁移。历史 spec/plan/sdd 不改。

**Tech Stack:** Python 3.11+、pandas、pytest；board `conda run -n web4_vi`；前端 ES modules + 五语 i18n。

## Global Constraints

- 规格真源：`web4_board/docs/superpowers/specs/2026-09-24-strategy-rename-design.md`
- **纯重命名**：不得改叙事谓词、几何门、PCR 门、成交、默认回测轨（仍默认 V1）
- 展示大写 `P_*`；代码/键小写蛇形（B1）
- 硬切无迁移（A1）：不留 `compute_strategy1` 别名；读到旧 overlay/profile 回落新默认
- 内部账本仍 `ls|long|short`；overlay 键 `p_v_link_ls|ol|os`（H1/G1）
- 文档仅 CURRENT / CHANGELOG / README（C1）；不改历史 superpowers/sdd
- `web4_board` 与 `web4_option` 为**两个独立 git 仓库**；commit 在对应仓库执行；用户未要求 commit 时可跳过 commit 步骤但仍写出
- Board 测试：`conda run -n web4_vi python -m pytest …`（在 `web4_board` 根）
- Option 测试：在 `web4_option` 根 `python -m pytest …`（或项目惯用解释器）

### 命名速查（实现时对照）

| 域 | 旧 → 新 |
|----|---------|
| Board 模块 | `metrics/strategy1.py` → `p_v_link.py`；`compute_strategy1` → `compute_p_v_link`；`slice_strategy1` → `slice_p_v_link` |
| Settings | `Strategy1Settings` → `PVLinkSettings`；`settings.strategy1` → `settings.p_v_link`；JSON 键 `"strategy1"` → `"p_v_link"` |
| Market cache | series blob `"strategy1"` → `"p_v_link"`；`strategy1_ledger` → `p_v_link_ledger` |
| Series API 字段 | `strategy1_markers/holds/status/daily` → `p_v_link_markers/holds/status/daily` |
| Overlay | `strategy1_ls/long/short` → `p_v_link_ls/ol/os`（映射账本 `ls/long/short`） |
| i18n 根 | `"strategy1": {…}` → `"p_v_link": {…}`；`detail.overlayStrategy1*` → `overlayPVLink*`；`options.strategy1/2` → `options.pOptionLinkV1/V2` |
| Option profile | `strategy1/2` → `p_option_link_v1/v2` |
| Options cache | `daily/markers.strategy1/2` → `p_option_link_v1/v2` |
| 几何 helper | `attach_strategy1_geometry` → `attach_p_v_link_geometry` |

---

## File Structure

```text
web4_board/
  metrics/strategy1.py              # RENAME → p_v_link.py（函数/内部 settings 引用）
  metrics/series.py                 # MOD: import + blob 键
  metrics/build_cache.py            # MOD: p_v_link_ledger
  metrics/options_cache.py          # MOD: 几何名 + option 新 profile/键 + 薄入口
  config/__init__.py                # MOD: PVLinkSettings
  config/settings.json              # MOD: "p_v_link"
  backtest/runner.py                # MOD
  api/schemas.py                    # MOD: p_v_link_* 字段
  api/routes.py                     # MOD: ledger / book_map / response
  api/options_routes.py             # MOD: 新键；删旧 strategy1/2 兼容（A1）
  web/js/state.js                   # MOD: overlay + optionStrategyProfile
  web/js/risk.js                    # MOD: overlay + t("p_v_link…") + series 字段
  web/js/options.js                 # MOD: profile 键与文案
  web/i18n/{zh-CN,zh-TW,en,ja,ko}.json
  tests/test_strategy1.py           # RENAME → test_p_v_link.py + 全文替换
  tests/test_options_cache_strategy2.py  # RENAME → test_options_cache_p_option_link.py + 替换
  tests/test_options_api.py         # MOD
  tests/test_i18n.py                # MOD
  tests/test_config.py              # MOD
  tests/test_series.py              # MOD
  tests/test_api_routes.py          # MOD
  tests/test_backtest_*.py          # MOD（若引用旧名）
  docs/strategy_change_log/CURRENT.md
  docs/strategy_change_log/CHANGELOG.md
  README.md
  docs/superpowers/specs/2026-09-24-strategy-rename-design.md  # 状态→实现中

web4_option/
  strategy/signals.py               # MOD: 默认 profile
  strategy/p_option_link_v1.py      # NEW 薄入口
  strategy/p_option_link_v2.py      # NEW 薄入口
  patterns/panic.py                 # MOD: 合法 profile
  patterns/distribution.py          # MOD: 合法 profile
  tests/test_signals.py             # MOD
  tests/test_panic_strategy2.py     # RENAME → test_panic_p_option_link_v2.py
  tests/test_distribution_strategy2.py  # RENAME → test_distribution_p_option_link_v2.py
  docs/strategy_change_log/CURRENT.md
  docs/strategy_change_log/CHANGELOG.md
  README.md
```

---

### Task 1: Board settings + `p_v_link` 模块

**Files:**
- Rename: `web4_board/metrics/strategy1.py` → `web4_board/metrics/p_v_link.py`
- Modify: `web4_board/metrics/p_v_link.py`（函数名与 `settings.p_v_link`）
- Modify: `web4_board/config/__init__.py`
- Modify: `web4_board/config/settings.json`
- Rename: `web4_board/tests/test_strategy1.py` → `web4_board/tests/test_p_v_link.py`
- Modify: `web4_board/tests/test_config.py`（若断言旧键）

**Interfaces:**
- Produces:
  - `class PVLinkSettings`（字段同原 `Strategy1Settings`）
  - `Settings.p_v_link: PVLinkSettings`
  - `compute_p_v_link(bars: pd.DataFrame, settings: Settings) -> dict[str, Any]`
  - `slice_p_v_link(full: dict[str, Any], dates: list[str]) -> dict[str, Any]`
  - 其它原 `strategy1.py` 导出（`donchian_upper_lower`、`true_atr`、`NARRATIVES` 等）保持原名，仅随模块搬家
- 不产生：`compute_strategy1` 别名

- [ ] **Step 1: Rename files**

```bash
cd web4_board
git mv metrics/strategy1.py metrics/p_v_link.py
git mv tests/test_strategy1.py tests/test_p_v_link.py
```

- [ ] **Step 2: Update settings dataclasses + JSON**

在 `config/__init__.py`：

```python
@dataclass(frozen=True)
class PVLinkSettings:
    """P_V_LINK：Donchian 盒子、标准 ATR、L 分位与热身。"""
    # …同 Strategy1Settings 全部字段…
```

`Settings` 字段：`p_v_link: PVLinkSettings`  
`load_settings`：`s1 = raw["p_v_link"]`；`p_v_link=PVLinkSettings(...)`  
校验消息：`strategy1.min_trend_days` → `p_v_link.min_trend_days`

`config/settings.json`：顶层键 `"strategy1"` 整块改名为 `"p_v_link"`（内容不动）。

- [ ] **Step 3: Rename functions inside `p_v_link.py`**

```python
def compute_p_v_link(bars: pd.DataFrame, settings: Settings) -> dict[str, Any]:
    st = settings.p_v_link
    # …其余逻辑不变…

def slice_p_v_link(full: dict[str, Any], dates: list[str]) -> dict[str, Any]:
    # …其余逻辑不变…
```

全文把模块内 `settings.strategy1` → `settings.p_v_link`；docstring「策略1」→「P_V_LINK」。

- [ ] **Step 4: Update `test_p_v_link.py` + `test_config.py`**

机械替换：

- `from metrics.strategy1` → `from metrics.p_v_link`
- `compute_strategy1` → `compute_p_v_link`
- `slice_strategy1` → `slice_p_v_link`
- 测试函数名含 `strategy1` 的改为 `p_v_link`（如 `test_compute_p_v_link_exposes_daily_pcl`）
- 若 fixture 用 `settings.strategy1` → `settings.p_v_link`

- [ ] **Step 5: Run tests**

```bash
conda run -n web4_vi python -m pytest tests/test_p_v_link.py tests/test_config.py -q
```

Expected: PASS（若其它模块仍 import 旧路径，先只跑能独立加载的；否则立刻进入 Task 2 修断链）

- [ ] **Step 6: Commit (board)**

```bash
git add metrics/p_v_link.py metrics/strategy1.py config/__init__.py config/settings.json tests/test_p_v_link.py tests/test_config.py
git commit -m "$(cat <<'EOF'
rename board strategy1 module/settings to p_v_link

EOF
)"
```

---

### Task 2: Board market series / backtest / series API

**Files:**
- Modify: `web4_board/metrics/series.py`
- Modify: `web4_board/metrics/build_cache.py`
- Modify: `web4_board/backtest/runner.py`
- Modify: `web4_board/api/schemas.py`
- Modify: `web4_board/api/routes.py`
- Modify: `web4_board/tests/test_series.py`
- Modify: `web4_board/tests/test_api_routes.py`
- Modify: `web4_board/tests/test_backtest_runner.py`（及任何仍引用旧名的 backtest 测试）

**Interfaces:**
- Consumes: `compute_p_v_link`, `slice_p_v_link`, `settings.p_v_link`
- Produces:
  - market cache：`strategy1_ledger` → `p_v_link_ledger: "tr"`
  - `series_by_range[*].p_v_link`（原 `.strategy1` blob）
  - `SeriesResponse.p_v_link_markers|holds|status|daily`
  - overlay token map：`p_v_link_ls→(p_v_link, ls)`，`p_v_link_ol→(p_v_link, long)`，`p_v_link_os→(p_v_link, short)`

- [ ] **Step 1: Wire `series.py` / `build_cache.py` / `backtest/runner.py`**

```python
# series.py
from metrics.p_v_link import compute_p_v_link, slice_p_v_link, true_atr
# …
atr_n = int(settings.p_v_link.atr_n)
# empty blob helper rename _empty_strategy1 → _empty_p_v_link
"p_v_link": slice_p_v_link(compute_p_v_link(bars, settings), dates),
```

```python
# build_cache.py
"p_v_link_ledger": "tr",
```

```python
# backtest/runner.py
from metrics.p_v_link import compute_p_v_link
st = settings.p_v_link
full = compute_p_v_link(bars, use)
```

- [ ] **Step 2: Update series API schema + routes**

`api/schemas.py`：

```python
p_v_link_markers: list[dict[str, Any]] = Field(default_factory=list)
p_v_link_holds: list[dict[str, Any]] = Field(default_factory=list)
p_v_link_status: dict[str, Any] = Field(default_factory=dict)
p_v_link_daily: dict[str, Any] = Field(default_factory=dict)
```

`api/routes.py`（关键片段）：

```python
if payload.get("p_v_link_ledger") != "tr":
    raise HTTPException(
        status_code=409,
        detail="market cache missing p_v_link_ledger=tr; rebuild market cache",
    )
book_map = {
    "p_v_link_os": ("p_v_link", "short"),
    "p_v_link_ol": ("p_v_link", "long"),
    "p_v_link_ls": ("p_v_link", "ls"),
}
# …变量可改名 s1_* → pv_* …
return SeriesResponse(
    …
    p_v_link_markers=pv_markers,
    p_v_link_holds=pv_holds,
    p_v_link_status=pv_status,
    p_v_link_daily=pv_daily,
)
```

Docstring「策略1」→「P_V_LINK」。

- [ ] **Step 3: Update tests**

替换断言中的键名与 import。`test_api_routes` 里 overlay query `strategy1_ls` → `p_v_link_ls`，响应字段同改。

- [ ] **Step 4: Run tests**

```bash
conda run -n web4_vi python -m pytest tests/test_series.py tests/test_api_routes.py tests/test_backtest_runner.py tests/test_backtest_engine.py -q
```

Expected: PASS

- [ ] **Step 5: Commit (board)**

```bash
git add metrics/series.py metrics/build_cache.py backtest/runner.py api/schemas.py api/routes.py tests/
git commit -m "$(cat <<'EOF'
rename market series and API fields to p_v_link

EOF
)"
```

---

### Task 3: Board UI overlay + i18n（波动率页）

**Files:**
- Modify: `web4_board/web/js/state.js`
- Modify: `web4_board/web/js/risk.js`
- Modify: `web4_board/web/i18n/zh-CN.json`（及 zh-TW / en / ja / ko）
- Modify: `web4_board/tests/test_i18n.py`

**Interfaces:**
- Produces:
  - `PV_LINK_OVERLAYS = Set("p_v_link_ls","p_v_link_ol","p_v_link_os")`
  - `RETIRED_PV_LINK_OVERLAYS = Set("p_v_link_ls_a","p_v_link_ol_a","p_v_link_os_a")`
  - 默认 `overlay = "p_v_link_ls"`
  - 读到旧 `strategy1_*`（含退役）→ 回落 `p_v_link_ls`
  - i18n：`detail.overlayPVLinkLs/Ol/Os` 文案分别为 `P_V_LINK_LS` / `P_V_LINK_OL` / `P_V_LINK_OS`
  - i18n 根对象 `strategy1` → `p_v_link`；`risk.js` 全部 `t("strategy1.…")` → `t("p_v_link.…")`
  - `risk.js` 读 `s.p_v_link_markers|holds|status|daily`
  - `isLong = overlay === "p_v_link_ol"`（原 `strategy1_long`）

- [ ] **Step 1: Update `state.js`**

```javascript
export const PV_LINK_OVERLAYS = new Set([
  "p_v_link_ls",
  "p_v_link_ol",
  "p_v_link_os",
]);
export const RETIRED_PV_LINK_OVERLAYS = new Set([
  "p_v_link_ls_a",
  "p_v_link_ol_a",
  "p_v_link_os_a",
]);
```

hydrate 逻辑：

```javascript
const LEGACY_OVERLAYS = new Set([
  "strategy1_ls", "strategy1_long", "strategy1_short",
  "strategy1_ls_a", "strategy1_long_a", "strategy1_short_a",
]);
if (RETIRED_PV_LINK_OVERLAYS.has(saved.overlay) || LEGACY_OVERLAYS.has(saved.overlay)) {
  appState.overlay = "p_v_link_ls";
}
// 默认与合法集合检查改用 PV_LINK_OVERLAYS
```

全仓 JS 把 `STRATEGY1_OVERLAYS` 引用改为 `PV_LINK_OVERLAYS`（grep `STRATEGY1_OVERLAYS`）。

- [ ] **Step 2: Update five i18n packs**

每个语言文件：

1. 顶层键 `"strategy1": { … }` → `"p_v_link": { … }`（对象内容可保留；仅键名）
2. `detail.overlayStrategy1Ls` → `overlayPVLinkLs`: `"P_V_LINK_LS"`（三语种键都改；五语文案相同）
3. 同理 `Ol` / `Os`
4. 删除或不再使用旧 `overlayStrategy1*` 键（`test_i18n` 以新键为准）

- [ ] **Step 3: Update `risk.js`**

- 下拉 `value="p_v_link_ls|ol|os"` + `t("detail.overlayPVLinkLs|Ol|Os")`
- 所有 `t("strategy1.` → `t("p_v_link.`
- `s.strategy1_*` → `s.p_v_link_*`
- overlay 分支 `strategy1_long` → `p_v_link_ol`；`strategy1_short` → `p_v_link_os`；`strategy1_ls` → `p_v_link_ls`

- [ ] **Step 4: Update `test_i18n.py`**

断言键改为 `p_v_link.pcl…`、`detail.overlayPVLinkLs`、文案 `P_V_LINK_LS` 等。

- [ ] **Step 5: Run tests**

```bash
conda run -n web4_vi python -m pytest tests/test_i18n.py -q
```

Expected: PASS

- [ ] **Step 6: Commit (board)**

```bash
git add web/js/state.js web/js/risk.js web/i18n/ tests/test_i18n.py
git commit -m "$(cat <<'EOF'
rename vol overlay and i18n to P_V_LINK

EOF
)"
```

---

### Task 4: Option profile 字符串 + 薄入口

**Files:**
- Modify: `web4_option/strategy/signals.py`
- Modify: `web4_option/patterns/panic.py`
- Modify: `web4_option/patterns/distribution.py`
- Create: `web4_option/strategy/p_option_link_v1.py`
- Create: `web4_option/strategy/p_option_link_v2.py`
- Modify: `web4_option/tests/test_signals.py`
- Rename: `web4_option/tests/test_panic_strategy2.py` → `test_panic_p_option_link_v2.py`
- Rename: `web4_option/tests/test_distribution_strategy2.py` → `test_distribution_p_option_link_v2.py`
- Grep 其它 option 测试/脚本中的 `profile="strategy1|2"` 并替换

**Interfaces:**
- Produces:
  - `build_daily_signals(..., profile: str = "p_option_link_v1")`
  - `detect_panic` / `detect_distribution` 合法 `profile in ("p_option_link_v1", "p_option_link_v2")`；分支原 `strategy2` → `p_option_link_v2`，原 `strategy1` → `p_option_link_v1`
  - 薄入口：

```python
# strategy/p_option_link_v1.py
from __future__ import annotations
import pandas as pd
from strategy import signals as _signals

def build_daily_signals(df: pd.DataFrame, **kwargs) -> pd.DataFrame:
    kwargs.pop("profile", None)
    return _signals.build_daily_signals(df, profile="p_option_link_v1", **kwargs)
```

```python
# strategy/p_option_link_v2.py  — 同上，profile 写死 p_option_link_v2
```

- [ ] **Step 1: Write failing thin-entry smoke + update profile tests**

在 `tests/test_signals.py` 增加：

```python
def test_thin_v1_matches_explicit_profile():
    from strategy.p_option_link_v1 import build_daily_signals as build_v1
    from strategy.signals import build_daily_signals as build_core
    df = …  # 沿用现有 fixture
    a = build_v1(df, enable_bear_trap=False, ticker="USAR")
    b = build_core(df, enable_bear_trap=False, ticker="USAR", profile="p_option_link_v1")
    assert a.equals(b)

def test_default_profile_is_v1():
    # 不传 profile 应等于显式 v1
    …
```

把现有 `profile="strategy1|2"` 全部改为新字符串；测试文件改名后函数名可含 `p_option_link_v2`。

- [ ] **Step 2: Run to see import/fail**

```bash
cd web4_option
python -m pytest tests/test_signals.py::test_thin_v1_matches_explicit_profile -v
```

Expected: FAIL（模块不存在或旧 profile）

- [ ] **Step 3: Implement profile rename + thin modules**

`panic.py` / `distribution.py` 示例：

```python
_PROFILES = ("p_option_link_v1", "p_option_link_v2")
if profile not in _PROFILES:
    raise ValueError(...)
if profile == "p_option_link_v2":
    # 原 strategy2 分支
```

`signals.py` 默认 `profile: str = "p_option_link_v1"`。

创建两个薄入口文件（见 Interfaces）。

- [ ] **Step 4: Run option tests**

```bash
python -m pytest tests/test_signals.py tests/test_panic_p_option_link_v2.py tests/test_distribution_p_option_link_v2.py -q
```

Expected: PASS

另 grep 确认无残留：

```bash
rg "profile=\"strategy[12]\"|profile='strategy[12]'" --glob '*.py'
```

Expected: 无匹配（历史 docs 除外）

- [ ] **Step 5: Commit (option)**

```bash
git add strategy/ patterns/ tests/
git commit -m "$(cat <<'EOF'
rename option profiles to p_option_link_v1/v2 and add thin entry modules

EOF
)"
```

---

### Task 5: Board options cache / API / 期权页 UI

**Files:**
- Modify: `web4_board/metrics/options_cache.py`
- Modify: `web4_board/api/options_routes.py`
- Modify: `web4_board/web/js/options.js`
- Modify: `web4_board/web/js/state.js`（`optionStrategyProfile`）
- Modify: `web4_board/web/i18n/*.json`（`options.pOptionLinkV1/V2`）
- Rename: `web4_board/tests/test_options_cache_strategy2.py` → `test_options_cache_p_option_link.py`
- Modify: `web4_board/tests/test_options_api.py`
- Modify: `web4_board/tests/test_i18n.py`（期权键）

**Interfaces:**
- Consumes: `compute_p_v_link`；option `strategy.p_option_link_v1/v2.build_daily_signals`（或 core + 新 profile）
- Produces:
  - `attach_p_v_link_geometry(aligned, settings) -> DataFrame`
  - cache `markers` / `daily` 子键：`p_option_link_v1`、`p_option_link_v2`
  - `options_routes`：**删除**对 `strategy1`/`strategy2` 的兼容填充；缺省只建新键空壳（A1）
  - 前端默认 `optionStrategyProfile = "p_option_link_v1"`；旧 `strategy1|2` 回落 v1
  - 下拉文案：`P_OPTION_LINK_V1` / `P_OPTION_LINK_V2`

- [ ] **Step 1: Update `options_cache.py`**

```python
from metrics.p_v_link import compute_p_v_link, donchian_upper_lower, true_atr

OPTION_PROFILES = ("p_option_link_v1", "p_option_link_v2")

def attach_p_v_link_geometry(aligned: pd.DataFrame, settings: Settings) -> pd.DataFrame:
    atr_n = int(settings.p_v_link.atr_n)
    s1 = compute_p_v_link(bars, settings)
    # …其余不变…
```

双跑（推荐薄入口）：

```python
with web4_option_path(option_root):
    from strategy.p_option_link_v1 import build_daily_signals as build_v1
    from strategy.p_option_link_v2 import build_daily_signals as build_v2
    sig1 = build_v1(aligned, ticker=ticker)
    sig2 = build_v2(aligned, ticker=ticker)
```

`_slice_payload` / markers 循环：`for profile in OPTION_PROFILES`；空壳键用新名。

- [ ] **Step 2: Harden `options_routes.py` (A1)**

去掉把旧 list/`strategy1` 提升为双轨的逻辑；改为：

```python
def _normalize_markers(raw):
    if isinstance(raw, dict):
        return {
            "p_option_link_v1": list(raw.get("p_option_link_v1") or []),
            "p_option_link_v2": list(raw.get("p_option_link_v2") or []),
        }
    return {"p_option_link_v1": [], "p_option_link_v2": []}

def _normalize_daily(daily: dict) -> dict:
    for key in ("p_option_link_v1", "p_option_link_v2"):
        if key not in daily or not isinstance(daily[key], dict):
            daily[key] = {k: [] for k in _SIGNAL_KEYS}
    # 不要把扁平 signal 键抬进旧 strategy1
    return daily
```

- [ ] **Step 3: Frontend `state.js` + `options.js` + i18n**

```javascript
optionStrategyProfile: "p_option_link_v1",
// hydrate:
if (saved.optionStrategyProfile === "p_option_link_v1"
    || saved.optionStrategyProfile === "p_option_link_v2") {
  appState.optionStrategyProfile = saved.optionStrategyProfile;
} else {
  appState.optionStrategyProfile = "p_option_link_v1"; // 含旧 strategy1|2
}
```

```javascript
const allowed = new Set(["p_option_link_v1", "p_option_link_v2"]);
<option value="p_option_link_v1">${t("options.pOptionLinkV1")}</option>
<option value="p_option_link_v2">${t("options.pOptionLinkV2")}</option>
```

i18n 五语：`"pOptionLinkV1": "P_OPTION_LINK_V1"`，`"pOptionLinkV2": "P_OPTION_LINK_V2"`；删除旧 `options.strategy1/2`（或留着但测试不再引用——推荐删除）。

读 `daily[profile]` / `markers[profile]` 的代码改用新默认 profile。

- [ ] **Step 4: Update options tests**

`test_options_cache_p_option_link.py`：`attach_p_v_link_geometry`；断言 `markers["p_option_link_v1"]` 等。  
`test_options_api.py`：构造与断言全部新键。  
`test_i18n.py`：`options.pOptionLinkV1` 存在。

- [ ] **Step 5: Run board options + i18n tests**

```bash
conda run -n web4_vi python -m pytest tests/test_options_cache_p_option_link.py tests/test_options_api.py tests/test_i18n.py -q
```

Expected: PASS

- [ ] **Step 6: Commit (board)**

```bash
git add metrics/options_cache.py api/options_routes.py web/js/options.js web/js/state.js web/i18n/ tests/
git commit -m "$(cat <<'EOF'
rename options dual-track keys to p_option_link_v1/v2

EOF
)"
```

---

### Task 6: 现行文档 + 终验

**Files:**
- Modify: `web4_board/docs/strategy_change_log/CURRENT.md`
- Modify: `web4_board/docs/strategy_change_log/CHANGELOG.md`
- Modify: `web4_board/README.md`
- Modify: `web4_option/docs/strategy_change_log/CURRENT.md`
- Modify: `web4_option/docs/strategy_change_log/CHANGELOG.md`
- Modify: `web4_option/README.md`
- Modify: `web4_board/docs/superpowers/specs/2026-09-24-strategy-rename-design.md`（状态 → 实现中/已落地）

**Interfaces:** 无代码接口；文档对照表须含「旧策略1/2 = 现名」一句。

- [ ] **Step 1: Board CURRENT / CHANGELOG / README**

CURRENT：

- 标题「策略1」→「P_V_LINK」
- 真源路径 `metrics/p_v_link.py`；`settings.json` → `p_v_link`
- overlay 正名 `p_v_link_ls|ol|os`（注明映射账本 `ls|long|short`）
- 链到 rename spec

CHANGELOG 首条（日期 2026-09-24）：

```markdown
## 2026-09-24
- **纯重命名：** 策略1 → `P_V_LINK`（overlay `P_V_LINK_LS/OL/OS`；模块 `p_v_link`）；语义不变。见 `docs/superpowers/specs/2026-09-24-strategy-rename-design.md`。
```

README：架构树、`compute_p_v_link`、章节标题、pytest 路径、`settings` 键、overlay 正名全部替换；历史 spec 文件名可保留在「设计真源」列表。

- [ ] **Step 2: Option CURRENT / CHANGELOG / README**

CURRENT：

- 「策略1/策略2」章节 → `P_OPTION_LINK_V1` / `P_OPTION_LINK_V2`
- `profile="p_option_link_v1|v2"`；薄入口路径
- 几何：`compute_p_v_link`；cache 键新名
- 注明：历史稿中的策略1/2 = 现名；不改 2026-09-23 spec 正文
- 链到 board rename spec

CHANGELOG / README 同步；README 开篇双轨说明改新名。

- [ ] **Step 3: Repo-wide live-code grep**

在 `web4_board`（排除 `docs/superpowers/**` 历史稿）：

```bash
rg "strategy1|strategy2|策略1|策略2" --glob '!docs/superpowers/**' --glob '!**/.superpowers/**'
```

允许命中：CHANGELOG 旧条目、注释「旧称」、本 rename spec/plan。  
不允许命中：`metrics/`、`api/`、`web/js/`、`config/settings.json`、活测试里的旧策略标识。

在 `web4_option` 同样 grep（排除历史 superpowers/sdd）。

- [ ] **Step 4: Full related pytest**

```bash
# board
conda run -n web4_vi python -m pytest tests/test_p_v_link.py tests/test_config.py tests/test_series.py tests/test_api_routes.py tests/test_backtest_runner.py tests/test_backtest_engine.py tests/test_i18n.py tests/test_options_cache_p_option_link.py tests/test_options_api.py -q

# option
cd ../web4_option
python -m pytest tests/test_signals.py tests/test_panic_p_option_link_v2.py tests/test_distribution_p_option_link_v2.py -q
```

Expected: 全部 PASS

- [ ] **Step 5: Manual smoke（本机有服务时）**

1. rebuild market cache + options cache（否则 409 / 空双轨）
2. 波动率页 overlay 三选项文案为 `P_V_LINK_LS/OL/OS`，切换账本正常
3. 期权页下拉 `P_OPTION_LINK_V1/V2`，markers/tip 随 profile 变

- [ ] **Step 6: Commit docs (each repo)**

```bash
# board
git add docs/strategy_change_log/ README.md docs/superpowers/specs/2026-09-24-strategy-rename-design.md
git commit -m "$(cat <<'EOF'
docs: adopt P_V_LINK naming in living strategy docs

EOF
)"

# option
git add docs/strategy_change_log/ README.md
git commit -m "$(cat <<'EOF'
docs: adopt P_OPTION_LINK_V1/V2 naming in living strategy docs

EOF
)"
```

---

## Self-review (plan author)

1. **Spec coverage:** A/A1/B1/C1/D1/E2/F1/G1/H1/I1 均有对应 Task；market series API 与 `strategy1_ledger`、i18n 根 `strategy1`、options_routes 硬切已写入（spec §设计 隐含全链路）。
2. **Placeholders:** 无 TBD；大文件依赖机械替换 + 关键片段。
3. **Types:** `PVLinkSettings` / `compute_p_v_link` / `p_option_link_v*` / overlay `ol→long` 前后一致。

---

## Execution Handoff

Plan complete and saved to `web4_board/docs/superpowers/plans/2026-09-24-strategy-rename.md`.

**Two execution options:**

1. **Subagent-Driven (recommended)** — 每任务新子代理，任务间复查  
2. **Inline Execution** — 本会话按 executing-plans 连续做

Which approach?
