# Web4 Board Mobile & Typography Fix Implementation Plan

> **For agentic workers:** Implement task-by-task. Steps use checkbox syntax for tracking.

**Goal:** Fix mobile subtab occlusion, typography hierarchy, 6M default chart load, remove stats table.

**Architecture:** Frontend-only in `web/app.js` + `web/styles.css`. No API changes.

**Tech Stack:** Vanilla JS, ECharts, CSS custom properties.

---

### Task 1: CSS — subtab scroll + mobile no-sticky + typography

**Files:** `web/styles.css`

- [ ] `.market-subtabs` always horizontal flex scroll
- [ ] `@media (max-width: 768px)` disable `.sticky-subtabs` sticky
- [ ] Adjust header h1, board-tab, chip, header-actions font sizes

### Task 2: JS — remove stats, fix 6M, resize charts

**Files:** `web/app.js`

- [ ] Remove `STAT_WINDOWS`, `renderStatsTable`, `stats-wrap` HTML
- [ ] Reset `selectedRange` on market change in `routeTo`
- [ ] Scope `bindRangePills` to chart toolbar only
- [ ] Add post-`loadSeries` chart resize

### Task 3: Tests

**Files:** `tests/test_i18n.py`

- [ ] Replace `STAT_WINDOWS` assertion with 6M default / no stats-wrap checks

### Task 4: Verify

- [ ] `node --check web/app.js`
- [ ] `pytest tests/test_i18n.py -q`
