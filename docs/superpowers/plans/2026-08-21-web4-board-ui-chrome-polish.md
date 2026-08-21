# Web4 Board UI Chrome Polish Implementation Plan

> **For agentic workers:** Implement task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Unify chip layout, move chart hints into ECharts, center macro titles/units, fix overview tooltip clipping and growth bar labels.

**Architecture:** Frontend-only polish in `web/app.js` + `web/styles.css`, reusing existing i18n hint keys inside chart options. No API/cache changes.

**Tech Stack:** Vanilla JS, ECharts, CSS custom properties, JSON i18n.

## Global Constraints

- Conda env: `web4_vi` when running pytest.
- Do not change global font/palette or ingest pipeline.
- Keep chip content as name-only (no meta second line).
- Prefer ECharts `confine` over custom tooltip DOM.

---

### Task 1: Chip grid + centering CSS

**Files:**
- Modify: `web/styles.css`

- [x] Widen `.summary-strip` minmax to ~11.5rem
- [x] Make `.summary-chip` flex centered with shared `min-height`
- [x] Center `.summary-chip-name`; allow up to 2 lines with balanced wrap
- [x] Center `.family-chart-block .split-title` and macro focus titles as needed

### Task 2: Remove selectRow hint + center macro chart titles in JS/HTML

**Files:**
- Modify: `web/app.js`

- [x] Remove `ui.selectRow` paragraph from `renderMacroTable`
- [x] Update `familyChartsHtml` / `paintLineChart` so unit is on Y-axis name and titles read centered via CSS

### Task 3: Move chart hints into ECharts; tooltip confine + format

**Files:**
- Modify: `web/app.js`

- [x] Remove standalone `chartMainHint` / `chartMarginHint` paragraphs from `marketDetailChartsHtml`
- [x] Set main/margin chart `title.subtext` from those i18n keys
- [x] Add `confine: true` + formatted values to overview bar tooltips (`paintRiskOverviewChart`, `paintMacroOverviewChart`, `paintMacroLaborOverview`)
- [x] Extend `tooltipCommon` with `confine: true` if safe for all charts

### Task 4: Growth overview height + negative bars

**Files:**
- Modify: `web/app.js`

- [x] After `sizeSplitChartToTable`, enforce min height from category count so all Y labels show
- [x] Fix bar `borderRadius` for negative values

### Task 5: Manual verify

- [x] Spot-check syntax (`node --check web/app.js`)
- [ ] Spot-check `#/m/us_spx_vix`, `#/macro/rates`, `#/macro/growth` in browser if server up
