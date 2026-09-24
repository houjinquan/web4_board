# 策略命名统一：P_V_LINK / P_OPTION_LINK（纯重命名）

> **路径注记（2026-09-24）：** 文中 `metrics/p_v_link.py` 已迁至 `strategy/p_v_link.py`。见 `docs/superpowers/specs/2026-09-24-strategy-package-align-design.md`。正文旧路径不改。

**日期：** 2026-09-24  
**状态：** 已落地（grilling 已确认；实现计划：`docs/superpowers/plans/2026-09-24-strategy-rename.md`）  
**范围：**

- `web4_board` — 波动率策略与 overlay、settings、几何入口、期权页下拉与 options cache 键
- `web4_option` — profile 标识、薄入口模块、检测器/合成默认值、测试文件名
- 两边 `docs/strategy_change_log/CURRENT.md`、`CHANGELOG.md`、`README.md`（及 board 侧活 UI/i18n）

**真源优先级（落地后）：** 本 spec + 实现代码；冲突时以代码与本文件为准。策略**语义不变**；本轮只改名称与模块边界（薄入口）。

**关联：**

- Board 现行快照：`docs/strategy_change_log/CURRENT.md`（落地后改称 P_V_LINK）
- Option 现行快照：`web4_option/docs/strategy_change_log/CURRENT.md`（落地后改称 P_OPTION_LINK_V1/V2）
- 期权双轨几何设计（历史名）：`web4_option/docs/superpowers/specs/2026-09-23-option-strategy2-price-geometry-design.md`（**不改正文/文件名**；CURRENT 注明旧「策略1/2」= 现名）

---

## 问题

`web4_board` 与 `web4_option` 共用同一 UI 后，「策略1 / 策略2」在波动率页与期权页含义不同，无法从名称区分产品线。

## 目标

1. Board 波动率策略展示与代码标识统一为 **P_V_LINK**；子 overlay **P_V_LINK_LS / OL / OS**。
2. Option 双轨展示与代码标识统一为 **P_OPTION_LINK_V1 / V2**。
3. Python 模块、settings 键、cache/API 键、JS overlay、i18n 文案、现行文档同步改名。
4. **零语义变更**（叙事、几何门、PCR 门、成交规则、回测默认轨均不变）。

## 非目标

- 改任何策略谓词 / 门槛 / 默认回测轨（仍默认 V1）
- 迁移旧 options cache / localStorage（硬切）
- 改写历史 `docs/superpowers/specs|plans/*` 与 `.superpowers/sdd/*` 正文或文件名
- 把内部账本 id `long`/`short`/`ls` 改成 `ol`/`os`
- 抽取跨仓共享库包

---

## 已锁定决策（grilling）

| 主题 | 选择 |
|------|------|
| 改名深度 | **A** 全链路硬改（代码 + 键 + UI + 现行文档） |
| 旧 cache / localStorage | **A1** 硬切；无迁移；读到旧键则回落新默认 |
| 大小写 | **B1** 展示大写 `P_*`；代码/键小写蛇形 |
| 文档范围 | **C1** 仅 CURRENT / CHANGELOG / README（+ 活代码引用）；历史 spec 不改 |
| UI 文案 | **D1** 五语同一套代码名 |
| option PY | **E2+F1** 新增薄入口两文件；逻辑不复制 |
| overlay 代码键 | **G1** `p_v_link_ls` / `p_v_link_ol` / `p_v_link_os` |
| 内部账本 | **H1** 仍 `ls` / `long` / `short`；UI 键映射到账本 |
| spec 位置 | **I1** 本文件在 `web4_board`；option 文档互链 |

---

## 命名对照表

### Board（波动率）

| 旧 | 新（展示） | 新（代码 / 键） |
|----|------------|-----------------|
| 策略1 | `P_V_LINK` | `p_v_link` |
| 策略1-LS | `P_V_LINK_LS` | `p_v_link_ls` → 账本 `ls` |
| 策略1-OL | `P_V_LINK_OL` | `p_v_link_ol` → 账本 `long` |
| 策略1-OS | `P_V_LINK_OS` | `p_v_link_os` → 账本 `short` |
| `metrics/strategy1.py` | — | `metrics/p_v_link.py` |
| `compute_strategy1` | — | `compute_p_v_link` |
| `attach_strategy1_geometry` | — | `attach_p_v_link_geometry` |
| `Strategy1Settings` / `settings.strategy1` | — | `PVLinkSettings` / `settings.p_v_link` |
| `settings.json` → `"strategy1"` | — | `"p_v_link"` |
| `tests/test_strategy1.py` | — | `tests/test_p_v_link.py` |
| 退役 overlay `strategy1_*_a` | — | `p_v_link_*_a`（若仍保留退役集合；语义不变，仅键名） |

### Option（期权）

| 旧 | 新（展示） | 新（代码 / 键） |
|----|------------|-----------------|
| 策略1 | `P_OPTION_LINK_V1` | `p_option_link_v1` |
| 策略2 | `P_OPTION_LINK_V2` | `p_option_link_v2` |
| `profile="strategy1"` | — | `profile="p_option_link_v1"`（默认） |
| `profile="strategy2"` | — | `profile="p_option_link_v2"` |
| cache `daily.strategy1` / `markers.strategy1` | — | `daily.p_option_link_v1` / `markers.p_option_link_v1` |
| cache `daily.strategy2` / `markers.strategy2` | — | `daily.p_option_link_v2` / `markers.p_option_link_v2` |
| （无独立模块） | — | `strategy/p_option_link_v1.py`、`strategy/p_option_link_v2.py`（薄入口） |
| `test_*_strategy2.py` 等 | — | `test_*_p_option_link_v2.py` 等（随测名） |

---

## 设计

### 1. Board 模块与配置

1. `git mv`（或等价）`metrics/strategy1.py` → `metrics/p_v_link.py`；导出 `compute_p_v_link`（可短期留 `compute_strategy1 = compute_p_v_link` **仅若测试需要**——本轮 **不留** 旧别名，与 A1 一致）。
2. 全仓替换 import / 调用：`series.py`、`build_cache.py`、`backtest/runner.py`、`api/routes.py`、`options_cache.py`、相关测试。
3. `config/__init__.py`：`Strategy1Settings` → `PVLinkSettings`；`Settings.strategy1` → `Settings.p_v_link`；`load_settings` 读 `"p_v_link"`。
4. `config/settings.json` 键改名；校验错误信息中的 `strategy1.*` 同步。

### 2. Board UI / overlay

1. `web/js/state.js`：`STRATEGY1_OVERLAYS` → `PV_LINK_OVERLAYS`（或同等清晰名）；集合值为 `p_v_link_ls|ol|os`；默认 overlay `p_v_link_ls`。
2. 退役集合键同步改前缀；读到旧 `strategy1_*` → 回落 `p_v_link_ls`（A1）。
3. `risk.js` 下拉 value / 标签映射改新键；i18n 五语 value 改为 `P_V_LINK_LS` 等（D1）；i18n **key** 建议同步为 `overlayPVLinkLs` 等（避免名实不符；测试 `test_i18n.py` 一起改）。
4. 期权页：`optionStrategyProfile` 默认 `p_option_link_v1`；下拉文案 `P_OPTION_LINK_V1/V2`；allowed set 换新键；旧 `strategy1|2` 回落 v1。

### 3. Options cache / API

1. `metrics/options_cache.py`：
   - 几何：`attach_p_v_link_geometry` → 内部 `compute_p_v_link`。
   - 双跑：优先调用 option 薄入口（见 §4）；或等价 `build_daily_signals(..., profile="p_option_link_v*")`。
   - 落盘键：`daily` / `markers` 使用 `p_option_link_v1` / `p_option_link_v2`。
2. `api/schemas.py`、`api/options_routes.py`、前端 `options.js` 读新键。
3. 不写旧键兼容层；重建 cache 后旧 JSON 自然失效。

### 4. Option 薄入口（F1）

新建（建议路径）：

```text
web4_option/strategy/p_option_link_v1.py
web4_option/strategy/p_option_link_v2.py
```

各自暴露例如：

```python
def build_daily_signals(df, **kwargs):
    return signals.build_daily_signals(df, profile="p_option_link_v1", **kwargs)
```

（v2 同理写死 `p_option_link_v2`。）

共享实现仍在 `strategy/signals.py` + `patterns/*`；`profile` 合法值改为上述两字符串。Board `options_cache` 与 option 测试可：

- **对外**优先 `from strategy.p_option_link_v1 import build_daily_signals`；
- 检测器单测仍可显式传 `profile=`。

回测 / validation / LOTO：**默认仍 V1**（仅改名，不切默认轨）。

### 5. 文档（C1）

**Board**

- `docs/strategy_change_log/CURRENT.md`：标题/真源路径/`strategy1` 字样 → P_V_LINK / `p_v_link.py` / `settings.p_v_link`；overlay 正名改为 `p_v_link_ls|ol|os`。
- `CHANGELOG.md`：追加一条「2026-09-24 纯重命名 → P_V_LINK…」。
- `README.md`：凡「策略1」用户可见处改为 `P_V_LINK`。

**Option**

- `CURRENT.md`：策略1/2 章节改称 P_OPTION_LINK_V1/V2；注明旧文档中的策略1/2 对照；几何来源改为 `compute_p_v_link`。
- `CHANGELOG.md`：纯重命名条目。
- `README.md`：同步。
- 在 CURRENT 或 README 链到本 spec。

**不改：** 历史 spec/plan/sdd 文件名与正文。

### 6. 测试

- Board：`test_p_v_link.py`、`test_options_cache_*.py`、`test_options_api.py`、`test_i18n.py`、`test_config.py`、`test_series.py`、`test_api_routes.py`、`test_backtest_*` 中旧名全替换。
- Option：`test_panic_p_option_link_v2.py`、`test_distribution_p_option_link_v2.py`、`test_signals.py` profile 字符串；可增薄入口 import 烟测。
- 语义断言保持原期望（同输入同输出）。

---

## 风险与注意

1. **硬切后**本地/线上 options cache 与浏览器 localStorage 需依赖重建与回落；首次打开可能重置 overlay / 期权 profile 选择。
2. **阿里云同步**：本机改源码 + 重建 cache 后再 sync；只同步代码不同步 cache 会导致 API 键与前端不一致。
3. 内部账本仍为 `long`/`short`：文档与 UI 写 OL/OS 时须注明映射，避免读者以为 cache 单元格键也改了。
4. 历史 spec 仍写「策略1/2」——以 CURRENT 对照表为准，避免实现时误改历史稿。

---

## 验收

1. 全库活代码无残留用户路径上的 `strategy1`/`strategy2` 策略标识（允许历史 docs；允许注释中的「旧称」一句）。
2. 波动率页 overlay 三选项显示 `P_V_LINK_LS/OL/OS`；期权页下拉显示 `P_OPTION_LINK_V1/V2`。
3. `settings.p_v_link` 加载成功；`compute_p_v_link` 单测通过。
4. options cache 新键双轨可读；旧键不出现。
5. option 薄入口可 import；`profile` 默认 v1；V1/V2 几何差分测例仍绿。
6. 两边 CURRENT / CHANGELOG / README 已用新名；本 spec 已互链。

---

## 实现顺序建议

1. Board：`p_v_link` 模块 + settings + 单测改名  
2. Board：UI overlay / i18n / state  
3. Option：profile 字符串 + 薄入口 + 检测器/测试  
4. Board：`options_cache` / API / 期权页接新键与薄入口  
5. 文档 CURRENT / CHANGELOG / README  
6. 全量相关 pytest + 手动点选 overlay / 期权下拉  

（详细 checkbox 计划另开 `docs/superpowers/plans/2026-09-24-strategy-rename.md`。）
