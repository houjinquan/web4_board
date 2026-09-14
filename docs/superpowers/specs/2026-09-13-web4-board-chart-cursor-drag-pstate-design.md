# Web4 Board — 图表光标钉住 / 左键拖移 / P状态 tooltip

**日期:** 2026-09-13  
**状态:** 已确认（grill-me 2026-09-13）；实现计划见 `docs/superpowers/plans/2026-09-13-web4-board-chart-cursor-drag-pstate.md`  
**仓库路径:** `web4_project/web4_board`  
**前置:**  
- `docs/superpowers/specs/2026-09-10-web4-board-detail-ui-polish-design.md`（三图 `dataZoom` inside、滚轮缩放、双击复位）  
- `docs/superpowers/specs/2026-09-10-web4-board-strategy1-align-ui-design.md`（K tooltip / PCL）  
- 近期 tooltip 拆行：`formatPStateLine` + `formatPPulseLine`（P 状态与价格脉冲分两行）  
**运行环境:** conda `web4_vi`

不改写前置 spec 正文。策略格子、仓位机、脉冲定义、六 overlay、热身与切片规则均沿用。冲突处以本 delta 为准。**不** rebuild market cache（纯前端交互与文案）。

## 1. 目标与非目标

### 1.1 目标

1. **光标钉住（仅情绪与风险偏好页）：** 点击详情三图（`chart-main` / `chart-u` / `chart-v`）任一交易日，钉住十字光标与 tooltip；左右方向键按交易日一根一根移动；走到当前可见窗口边缘时视窗跟着平移，使光标保持可见。三图共享同一钉住日期。
2. **左键拖移（全部日期横轴图）：** 滚轮缩放后，按住左键左右拖可平移视窗。覆盖情绪页三图、融资图、宏观各图；首页分位柱图不加（非时间轴）。
3. **P 状态行文案：** tooltip 第一行由 `P: …` 改为 `P状态: …`；状态值固定小写英文 `up` / `down` / `range`；`range` 仍附本地化收敛说明（含 coil 缺失时的「收敛未知」）。价格脉冲第二行仍用 `P: …`，不动。

成功标准：情绪页可钉光标并用左右键巡日；日期横轴图可拖移；策略 overlay 下 P 状态行符合 §4；宏观/融资仅拖移不钉光标。

### 1.2 非目标

- 改策略逻辑、cache、API、rebuild。
- 首页概览柱图加缩放/拖移。
- 宏观 / 融资图加光标钉住或键盘巡日。
- 改 C / L1 / L3 / W / 盒行或价格脉冲行语义（除 P 状态行标签与值）。
- 触控手势专门优化（可选跟 ECharts 默认；本 spec 不强制）。

## 2. 已锁定决策（grilling）

| 主题 | 选择 |
|------|------|
| 左右键语义 | **Q1=A（2026-09-14 修订）**：绘图区悬停（可出 tip）或钉住时，按交易日逐根移动；到窗口边视窗平移，光标保持可见。**不必先点击** |
| 解锁 | **Q2=A**：再点图内任意处解锁；Esc 也可 |
| 钉的范围 | **Q3=A**：点三图任一张钉同一天；左右键三图光标一起走 |
| 拖移覆盖 | **Q4=A**：所有日期横轴图（情绪三图、融资、宏观）；首页分位柱图不加 |
| P 状态文案 | **Q5=B**：`P状态: up\|down\|range`；range 附本地化收敛/未收敛；coil 缺失 → `range（收敛未知）` |
| 钉住时再点 | 短点解锁，**不**顺手钉到新的一天（换日：先解锁再点，或用左右键） |
| 点 vs 拖 | 按下后移动超过约 **5px** → 只平移，不切换钉住状态 |
| 清钉时机 | 换 overlay / 换 range / 离开市场页；双击复位缩放**保留**钉 |

## 3. 光标钉住（情绪页）

### 3.1 范围

- 仅 `#/m/...` 市场详情内的 `chart-main`、`chart-u`、`chart-v`。
- 融资图 `chart-margin`、宏观图、首页柱图：**不**钉光标、**不**响应左右键。

### 3.2 钉住 / 解锁

- **短点**（按下到抬起位移 ≤ ~5px）：若未钉 → 钉住该日；若已钉 → 解锁，回到鼠标悬停跟随。
- **Esc**：解锁。
- 钉住期间：鼠标在图上移动**不再**带动轴指针/tooltip；轴指针与 tooltip 固定在钉住日。
- 实现可用 ECharts `dispatchAction({ type: 'showTip' / 'updateAxisPointer', ... })` 或等价 API；三图同步同一 `dates` 索引。

### 3.3 左右键

- 在详情三图**绘图区悬停**（可出 axis tooltip / 能解析到交易日）**或**已钉住时生效；`preventDefault` 避免页面滚动。
- 不必先点击钉住；悬停时以当前悬停日为基准，`ArrowLeft` / `ArrowRight` 索引 ±1，夹在 `[0, dates.length-1]`，三图 tip 同步。
- 若目标日落在当前 `dataZoom` 可见窗口外：平移窗口使该日进入可见区（保持大致相同窗口宽度），再更新三图轴指针。
- 三图已有 `bindDetailZoomLink`：键盘触发的视窗平移须走同一联动，避免窗口漂移。
- 点击钉住仍可用：钉住后鼠标移动不再带走光标；Esc / 再点解锁。

### 3.4 生命周期

- `loadSeries` / 换 overlay / 换 range / 路由离开：清钉、解绑键盘。
- 双击复位缩放（现有 `resetDetailZoom`）：**保留**钉住日（若该日仍在全序列内）。

## 4. 左键拖移（日期横轴图）

### 4.1 行为

- 在已有或新增的 ECharts `dataZoom`（`type: "inside"`）上：
  - `zoomOnMouseWheel: true`（情绪三图已有；融资/宏观若尚无则补齐）
  - `moveOnMouseMove: true`（按住左键拖移）
  - `moveOnMouseWheel: false`（滚轮只缩放，不平移）
- `minValueSpan`：情绪三图沿用约 20；融资/宏观采用合理下限（可与情绪一致或略松，实现时选一并不写死产品差异）。

### 4.2 覆盖

| 图 | 滚轮缩放 | 左键拖移 | 钉光标 / 左右键 |
|----|----------|----------|-----------------|
| `chart-main` / `chart-u` / `chart-v` | 是（已有，保持联动） | 是 | 是 |
| `chart-margin` | 是（新增） | 是 | 否 |
| 宏观各日期横轴图 | 是（新增若缺） | 是 | 否 |
| 首页 `risk-overview-chart` | 否 | 否 | 否 |

情绪三图拖移后窗口仍经 `bindDetailZoomLink` 同步。

### 4.3 与钉住的关系

- 拖移只改视窗；若处于钉住状态，钉住日不变。拖移结束后若钉住日已不可见：**必须**自动轻微平移窗口使其回到可见区（与 §3.3 边缘跟移同一套逻辑），避免「钉住了但看不见」。

## 5. P 状态 tooltip

### 5.1 行结构（不变的部分）

策略 PCL 仍为：当日格子 → **P 状态行** → **价格脉冲行**（`P: …`）→ ATR 数字 → C → L1/L3 → W → 盒…  
本 delta **只**改 P 状态行（`formatPStateLine` + 相关 i18n）。

### 5.2 文案规则

- 标签：五语本地化（如 zh-CN `P状态:`、en `P state:`）。
- 状态词：**始终**小写英文 `up` / `down` / `range`，不随界面语言翻译。
- `up` → `{label} up`（不再追加「非横盘」）。
- `down` → `{label} down`（不再追加「非横盘」）。
- `range` 且 `coil === true` → `{label} range（收敛）`（本地化括号文案）。
- `range` 且 `coil === false` → `{label} range（未收敛）`。
- `range` 且 `coil` 缺失（`null`/`undefined`）→ `{label} range（收敛未知）`。
- `price_state` 缺失 → `{label} —`。

英文界面括号用现有或新增键，例如 `(coiling)` / `(not coiled)` / `(coil unknown)`；标签为 `P state:`。

### 5.3 第二行

`formatPPulseLine` 仍使用 `strategy1.pcl.pLine`（`P: {body}`），价格脉冲：上/下/无 不变。

## 6. 实现触点（指引，非计划）

- `web/js/charts.js` — `detailInsideDataZoom` 打开 `moveOnMouseMove`；可选抽出共用 inside zoom 工厂给融资/宏观；钉住/键盘/轴指针辅助若放此处便于复用。
- `web/js/risk.js` — 详情三图钉住绑定、清钉、`formatPStateLine`；融资图补 `dataZoom`。
- `web/js/macro.js` — 日期横轴图补 inside zoom + 拖移。
- `web/i18n/*.json` — `pLine` 状态行改为 `pStateLine`（或改写现有键）；新增/调整收敛未知等键；五语齐全。
- `tests/test_i18n.py` — 断言状态行标签、英文 up/down/range、coil 缺失文案、脉冲行仍用 `pLine`。

## 7. 测试与验收

### 7.1 自动化

- i18n：五语含 P 状态标签与 `range（收敛未知）` 等价键；`formatPStateLine` 源码含 `up`/`down`/`range` 字面量路径；脉冲行仍引用 `pLine`。
- 静态：`detailInsideDataZoom`（或等价）`moveOnMouseMove: true`；情绪页有 keydown / showTip（或文档约定的钉住 API）痕迹。

### 7.2 手工

1. 情绪页点标的 K 某日 → 三图十字线钉住；左右键换日；到边视窗跟移。  
2. 再点解锁；Esc 解锁。  
3. 滚轮缩小后左键拖移；三图窗口一致。  
4. 融资图、任选宏观图：可滚轮+拖移；左右键无钉住行为。  
5. 策略 overlay：tooltip 见 `P状态: range（未收敛）` 等；脉冲行仍 `P: 价格脉冲：…`。  
6. 换 range / overlay：钉消失。

## 8. 自检清单

- [x] 无 TBD；grilling Q1–Q5 与钉/拖细则已写入 §2  
- [x] coil 缺失明确为 `range（收敛未知）`，非裸 `range`  
- [x] 光标钉住仅情绪三图；拖移含融资+宏观；首页柱图排除  
- [x] 不 rebuild cache；不改策略后端  
