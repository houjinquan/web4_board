/** ECharts theme, legend fit, tooltip, instance helpers. */
import { t, currentTheme, echartsTooltipsEnabled } from "./core.js";
import { appState, saveSessionUi } from "./state.js";

const echarts = window.echarts;
const LEGEND_FIT_TOP = 8;
const LEGEND_FIT_GAP = 10;
const LEGEND_FONT_MAX = 12;
const LEGEND_FONT_MIN = 9;
const legendFitByChart = new WeakMap();
let legendMeasureCtx = null;

export function disposeCharts() {
  clearDetailCursorPin();
  if (appState.macroComboEmphasizeTimer) {
    clearTimeout(appState.macroComboEmphasizeTimer);
    appState.macroComboEmphasizeTimer = null;
  }
  appState.macroComboChart = null;
  appState.macroComboOption = null;
  appState.macroComboSeriesNames = {};
  appState.charts.forEach((c) => c.dispose());
  appState.charts = [];
}

export function chartTheme() {
  const cs = getComputedStyle(document.documentElement);
  const v = (name) => cs.getPropertyValue(name).trim();
  const isLight = currentTheme() === "light";
  return {
    grid: v("--chart-grid") || v("--grid"),
    accent: v("--accent"),
    linePrimary: v("--chart-line-primary") || v("--accent"),
    lineSecondary: v("--chart-line-secondary") || v("--chart-muted"),
    lineTertiary: v("--chart-line-tertiary") || v("--accent"),
    muted: v("--muted"),
    mutedLine: v("--chart-line-muted") || v("--chart-muted"),
    up: v("--up"),
    down: v("--down"),
    signalLong: v("--signal-long") || "#ca8a04",
    signalShort: v("--signal-short") || "#2563eb",
    accentSoft: v("--accent-soft"),
    text: v("--text"),
    surface: v("--surface"),
    chartBg: v("--chart-bg") || v("--surface"),
    border: v("--border"),
    axis: v("--chart-axis") || v("--muted"),
    crosshair: v("--chart-crosshair"),
    lineWidthPrimary: isLight ? 1.1 : 0.9,
    lineWidthSecondary: isLight ? 1.4 : 1.1,
    lineWidthTertiary: isLight ? 1.4 : 1.1,
  };
}

export function fmtChartValue(v) {
  if (v == null || Number.isNaN(Number(v))) return "—";
  return Number(v).toFixed(2);
}

/** Compact axis/tooltip: 999, 1.23K, 3.36M, 1.2B */
export function fmtCompactNumber(v) {
  if (v == null || Number.isNaN(Number(v))) return "—";
  const n = Math.abs(Number(v));
  const sign = Number(v) < 0 ? "-" : "";
  const trim = (x) => {
    const s = x >= 100 ? x.toFixed(0) : x >= 10 ? x.toFixed(1) : x.toFixed(2);
    return s.replace(/\.0+$/, "").replace(/(\.\d*?)0+$/, "$1");
  };
  if (n >= 1e9) return `${sign}${trim(n / 1e9)}B`;
  if (n >= 1e6) return `${sign}${trim(n / 1e6)}M`;
  if (n >= 1e3) return `${sign}${trim(n / 1e3)}K`;
  return `${sign}${trim(n)}`;
}

let zoomSyncLock = false;

export function detailInsideDataZoom(xAxisIndex = 0, zoom = null) {
  const z = zoom || { start: 0, end: 100 };
  return [{
    type: "inside",
    xAxisIndex,
    filterMode: "filter",
    zoomOnMouseWheel: true,
    moveOnMouseMove: true,
    moveOnMouseWheel: false,
    minValueSpan: 20,
    start: z.start,
    end: z.end,
  }];
}

export function zoomPercentsForBounds(n, bounds) {
  if (!n || n < 2 || !Array.isArray(bounds) || bounds.length < 2) {
    return { start: 0, end: 100 };
  }
  const last = n - 1;
  const i0 = Math.max(0, Math.min(last, Number(bounds[0]) || 0));
  const i1 = Math.max(i0, Math.min(last, Number(bounds[1])));
  return { start: (i0 / last) * 100, end: (i1 / last) * 100 };
}

export function rangeZoomForSeries(dates, windows, rangeKey) {
  const zoom = zoomPercentsForBounds((dates || []).length, windows && windows[rangeKey]);
  appState.detailRangeWindow = zoom;
  return zoom;
}

function dispatchZoom(chartList, zoom) {
  zoomSyncLock = true;
  try {
    (chartList || []).filter(Boolean).forEach((c) => {
      c.dispatchAction({ type: "dataZoom", start: zoom.start, end: zoom.end });
    });
  } finally {
    zoomSyncLock = false;
  }
}

export function showDetailRange(chartList, dates, windows, rangeKey) {
  const zoom = rangeZoomForSeries(dates, windows, rangeKey);
  appState.detailZoom = { ...zoom };
  appState.detailZoomUser = false;
  saveSessionUi();
  dispatchZoom(chartList, zoom);
  return zoom;
}

export function resetDetailZoom(chartList) {
  const z = appState.detailRangeWindow || { start: 0, end: 100 };
  appState.detailZoom = { start: z.start, end: z.end };
  appState.detailZoomUser = false;
  saveSessionUi();
  dispatchZoom(chartList, z);
}

export function restoreDetailZoom(chartList) {
  const z = appState.detailZoom || { start: 0, end: 100 };
  const start = Number(z.start);
  const end = Number(z.end);
  if (!Number.isFinite(start) || !Number.isFinite(end)) return;
  if (start <= 0 && end >= 100) return;
  zoomSyncLock = true;
  try {
    (chartList || []).filter(Boolean).forEach((c) => {
      c.dispatchAction({ type: "dataZoom", start, end });
    });
  } finally {
    zoomSyncLock = false;
  }
}

export function bindDetailZoomLink(chartList) {
  const charts = (chartList || []).filter(Boolean);
  charts.forEach((chart) => {
    chart.off("datazoom");
    chart.on("datazoom", (e) => {
      if (zoomSyncLock) return;
      const batch = e.batch ? e.batch[0] : e;
      const start = batch.start;
      const end = batch.end;
      if (start == null || end == null) return;
      appState.detailZoom = { start, end };
      saveSessionUi();
      zoomSyncLock = true;
      try {
        charts.forEach((other) => {
          if (other === chart) return;
          other.dispatchAction({ type: "dataZoom", start, end });
        });
      } finally {
        zoomSyncLock = false;
      }
    });
    const zr = chart.getZr();
    zr.off("dblclick");
    zr.on("dblclick", () => resetDetailZoom(charts));
  });
}

const PIN_CLICK_PX = 5;
let tipSyncLock = false;
const tipSeriesCache = new WeakMap();
let pinState = {
  charts: [],
  dates: [],
  index: null,
  activeIndex: null,
  shownIndex: null,
  hovering: false,
  leaveTimer: null,
  keyHandler: null,
  bound: [],
  raf: 0,
  pendingTip: null,
};

function zoomWindowIndices(chart, n) {
  const opt = chart?.getOption?.() || {};
  const dz = (opt.dataZoom || [])[0] || {};
  const start = dz.start != null ? Number(dz.start) : 0;
  const end = dz.end != null ? Number(dz.end) : 100;
  const last = Math.max(n - 1, 1);
  const i0 = Math.floor((start / 100) * last);
  const i1 = Math.ceil((end / 100) * last);
  return { i0, i1, start, end };
}

export function ensurePinnedVisible(charts, index, n) {
  if (index == null || n <= 0) return;
  const chart = (charts || []).find(Boolean);
  if (!chart) return;
  const { i0, i1, start, end } = zoomWindowIndices(chart, n);
  if (index >= i0 && index <= i1) return;
  const last = Math.max(n - 1, 1);
  const spanPct = Math.max(end - start, (20 / last) * 100);
  let newStart = (index / last) * 100 - spanPct / 2;
  newStart = Math.max(0, Math.min(100 - spanPct, newStart));
  const newEnd = newStart + spanPct;
  zoomSyncLock = true;
  try {
    (charts || []).filter(Boolean).forEach((c) => {
      c.dispatchAction({ type: "dataZoom", start: newStart, end: newEnd });
    });
  } finally {
    zoomSyncLock = false;
  }
}

function seriesListOf(chart) {
  let raw = chart?.getOption?.()?.series;
  if (!raw) return [];
  if (!Array.isArray(raw)) return [raw];
  // ECharts getOption sometimes nests series as [[{...}, ...]]
  if (
    raw.length === 1
    && Array.isArray(raw[0])
    && raw[0].length
    && raw[0][0]
    && typeof raw[0][0] === "object"
    && raw[0][0].type
  ) {
    return raw[0];
  }
  return raw;
}

function seriesHasPlotData(s) {
  const data = s?.data;
  if (!Array.isArray(data) || data.length === 0) return false;
  // Cheap probe: check ends + a few samples instead of scanning whole series
  const probes = [0, data.length - 1, (data.length / 2) | 0, 1, data.length - 2];
  for (const i of probes) {
    if (i < 0 || i >= data.length) continue;
    const d = data[i];
    if (d == null || d === "-") continue;
    if (Array.isArray(d)) {
      if (d.some((x) => x != null && x !== "-")) return true;
      continue;
    }
    if (typeof d === "object") {
      const v = d.value;
      if (Array.isArray(v)) {
        if (v.some((x) => x != null && x !== "-")) return true;
      } else if (v != null && v !== "-") return true;
      continue;
    }
    return true;
  }
  return false;
}

function computeTipSeriesIndex(chart) {
  const series = seriesListOf(chart);
  for (let i = 0; i < series.length; i += 1) {
    const s = series[i];
    if (!s || s.type === "custom") continue;
    if (s.tooltip && s.tooltip.show === false) continue;
    if (!seriesHasPlotData(s)) continue;
    return i;
  }
  for (let i = 0; i < series.length; i += 1) {
    if (series[i] && series[i].type !== "custom") return i;
  }
  return 0;
}

function cachedTipSeriesIndex(chart) {
  if (tipSeriesCache.has(chart)) return tipSeriesCache.get(chart);
  const idx = computeTipSeriesIndex(chart);
  tipSeriesCache.set(chart, idx);
  return idx;
}

function showPinnedTip(charts, index, { force = false, skipChart = null } = {}) {
  if (index == null || index < 0) return;
  if (tipSyncLock) return;
  if (!force && pinState.shownIndex === index) return;
  pinState.shownIndex = index;
  tipSyncLock = true;
  try {
    (charts || []).filter(Boolean).forEach((c) => {
      if (c === skipChart || c.isDisposed?.()) return;
      try {
        c.dispatchAction({
          type: "showTip",
          seriesIndex: cachedTipSeriesIndex(c),
          dataIndex: index,
        });
      } catch {
        /* ignore disposed / missing series */
      }
    });
  } finally {
    tipSyncLock = false;
  }
}

function scheduleShowTip(charts, index, opts = {}) {
  if (index == null || index < 0) return;
  if (!opts.force && pinState.shownIndex === index) return;
  pinState.pendingTip = { charts, index, opts };
  if (pinState.raf) return;
  pinState.raf = requestAnimationFrame(() => {
    pinState.raf = 0;
    const job = pinState.pendingTip;
    pinState.pendingTip = null;
    if (!job) return;
    showPinnedTip(job.charts, job.index, job.opts);
  });
}

function hidePinnedTip(charts) {
  pinState.shownIndex = null;
  pinState.pendingTip = null;
  if (pinState.raf) {
    cancelAnimationFrame(pinState.raf);
    pinState.raf = 0;
  }
  if (tipSyncLock) return;
  tipSyncLock = true;
  try {
    (charts || []).filter(Boolean).forEach((c) => {
      if (c.isDisposed?.()) return;
      try {
        c.dispatchAction({ type: "hideTip" });
      } catch {
        /* ignore */
      }
    });
  } finally {
    tipSyncLock = false;
  }
}

function indexFromAxisValue(val, dates) {
  if (val == null || !dates?.length) return -1;
  if (typeof val === "number" && Number.isFinite(val)) {
    const idx = Math.round(val);
    return idx >= 0 && idx < dates.length ? idx : -1;
  }
  const raw = String(val);
  let i = dates.indexOf(raw);
  if (i >= 0) return i;
  const key = raw.slice(0, 10);
  if (key && key !== raw) {
    i = dates.findIndex((d) => String(d).slice(0, 10) === key);
    if (i >= 0) return i;
  }
  return -1;
}

function indexFromPixel(chart, dates, offsetX, offsetY) {
  if (!chart || !dates?.length) return -1;
  try {
    const h = chart.getHeight?.() || 0;
    const w = chart.getWidth?.() || 0;
    if (w > 0 && h > 0 && (offsetX < 0 || offsetY < 0 || offsetX > w || offsetY > h)) {
      return -1;
    }
    const x = chart.convertFromPixel({ xAxisIndex: 0 }, [offsetX, offsetY]);
    const val = Array.isArray(x) ? x[0] : x;
    return indexFromAxisValue(val, dates);
  } catch {
    return -1;
  }
}

function indexFromAxisPointerEvent(event, dates) {
  if (!event || !dates?.length) return -1;
  if (event.dataIndex != null && event.dataIndex >= 0) {
    const di = Math.round(Number(event.dataIndex));
    if (di >= 0 && di < dates.length) return di;
  }
  const axes = event.axesInfo || [];
  for (let i = 0; i < axes.length; i += 1) {
    const ax = axes[i];
    if (!ax) continue;
    const dim = ax.axisDim || "";
    if (dim && dim !== "x" && !String(dim).startsWith("x")) continue;
    const idx = indexFromAxisValue(ax.value, dates);
    if (idx >= 0) return idx;
  }
  return -1;
}

function indexFromClick(chart, dates, params) {
  if (params?.dataIndex != null && params.dataIndex >= 0) {
    const di = Math.round(Number(params.dataIndex));
    if (di >= 0 && di < dates.length) return di;
  }
  const ev = params?.event;
  if (!ev) return -1;
  return indexFromPixel(chart, dates, ev.offsetX, ev.offsetY);
}

export function clearDetailCursorPin() {
  if (pinState.leaveTimer) {
    clearTimeout(pinState.leaveTimer);
    pinState.leaveTimer = null;
  }
  if (pinState.keyHandler) {
    document.removeEventListener("keydown", pinState.keyHandler);
    pinState.keyHandler = null;
  }
  if (pinState.raf) {
    cancelAnimationFrame(pinState.raf);
    pinState.raf = 0;
  }
  pinState.bound.forEach(({ chart, zrHandlers, chartHandlers }) => {
    if (!chart || chart.isDisposed?.()) return;
    const zr = chart.getZr?.();
    if (zr && zrHandlers) {
      zr.off("mousedown", zrHandlers.down);
      zr.off("mouseup", zrHandlers.up);
      zr.off("globalout", zrHandlers.out);
      zr.off("mousemove", zrHandlers.move);
    }
    if (chartHandlers) {
      chart.off("click", chartHandlers.click);
      chart.off("updateAxisPointer", chartHandlers.axisPointer);
    }
  });
  hidePinnedTip(pinState.charts);
  pinState = {
    charts: [],
    dates: [],
    index: null,
    activeIndex: null,
    shownIndex: null,
    hovering: false,
    leaveTimer: null,
    keyHandler: null,
    bound: [],
    raf: 0,
    pendingTip: null,
  };
}

export function bindDetailCursorPin({ charts, dates }) {
  clearDetailCursorPin();
  const list = (charts || []).filter(Boolean);
  const ds = dates || [];
  if (!list.length || !ds.length) return;
  pinState.charts = list;
  pinState.dates = ds;
  list.forEach((c) => {
    tipSeriesCache.set(c, computeTipSeriesIndex(c));
  });

  const setPin = (index) => {
    pinState.index = index;
    pinState.activeIndex = index;
    pinState.hovering = true;
    ensurePinnedVisible(list, index, ds.length);
    showPinnedTip(list, index, { force: true });
  };
  const clearPinOnly = () => {
    pinState.index = null;
    hidePinnedTip(list);
  };
  const moveTip = (index) => {
    pinState.activeIndex = index;
    pinState.hovering = true;
    if (pinState.index != null) pinState.index = index;
    ensurePinnedVisible(list, index, ds.length);
    showPinnedTip(list, index, { force: true });
  };
  const markHover = (index) => {
    if (pinState.leaveTimer) {
      clearTimeout(pinState.leaveTimer);
      pinState.leaveTimer = null;
    }
    pinState.hovering = true;
    if (index >= 0) pinState.activeIndex = index;
  };
  const scheduleLeave = () => {
    if (pinState.leaveTimer) clearTimeout(pinState.leaveTimer);
    pinState.leaveTimer = setTimeout(() => {
      pinState.hovering = false;
      pinState.leaveTimer = null;
      if (pinState.index == null) hidePinnedTip(list);
    }, 150);
  };
  const syncHoverTip = (sourceChart, idx) => {
    markHover(idx);
    const tipIdx = pinState.index != null ? pinState.index : idx;
    // Source chart keeps native axis tip; sync the others (or all when pinned).
    if (pinState.index != null) {
      scheduleShowTip(list, tipIdx);
    } else {
      scheduleShowTip(list, tipIdx, { skipChart: sourceChart });
    }
  };

  pinState.keyHandler = (ev) => {
    if (ev.key === "Escape") {
      if (pinState.index != null) clearPinOnly();
      return;
    }
    if (ev.key !== "ArrowLeft" && ev.key !== "ArrowRight") return;
    if (pinState.index == null && !pinState.hovering && pinState.activeIndex == null) return;
    const base = pinState.index != null ? pinState.index : pinState.activeIndex;
    if (base == null) return;
    const tag = (ev.target && ev.target.tagName) || "";
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
    ev.preventDefault();
    const delta = ev.key === "ArrowLeft" ? -1 : 1;
    const next = Math.max(0, Math.min(ds.length - 1, base + delta));
    moveTip(next);
  };
  document.addEventListener("keydown", pinState.keyHandler);

  list.forEach((chart) => {
    let down = null;
    const zr = chart.getZr();
    const zrHandlers = {
      down: (e) => {
        down = { x: e.offsetX, y: e.offsetY };
      },
      up: () => {
        if (pinState.index == null) return;
        ensurePinnedVisible(list, pinState.index, ds.length);
        showPinnedTip(list, pinState.index, { force: true });
      },
      out: () => {
        down = null;
        scheduleLeave();
      },
      move: (e) => {
        if (tipSyncLock) return;
        // Fallback when updateAxisPointer does not fire (e.g. empty gaps)
        const idx = indexFromPixel(chart, ds, e.offsetX, e.offsetY);
        if (idx >= 0) syncHoverTip(chart, idx);
      },
    };
    zr.on("mousedown", zrHandlers.down);
    zr.on("mouseup", zrHandlers.up);
    zr.on("globalout", zrHandlers.out);
    zr.on("mousemove", zrHandlers.move);

    const chartHandlers = {
      axisPointer: (event) => {
        if (tipSyncLock) return;
        const idx = indexFromAxisPointerEvent(event, ds);
        if (idx >= 0) syncHoverTip(chart, idx);
        else if (!event?.axesInfo?.length) scheduleLeave();
      },
      click: (params) => {
        if (down) {
          const ox = params.event?.offsetX ?? down.x;
          const oy = params.event?.offsetY ?? down.y;
          const dx = Math.abs(ox - down.x);
          const dy = Math.abs(oy - down.y);
          if (dx > PIN_CLICK_PX || dy > PIN_CLICK_PX) {
            down = null;
            return;
          }
        }
        down = null;
        if (pinState.index != null) {
          clearPinOnly();
          return;
        }
        const idx = indexFromClick(chart, ds, params);
        if (idx < 0) return;
        setPin(idx);
      },
    };
    chart.on("updateAxisPointer", chartHandlers.axisPointer);
    chart.on("click", chartHandlers.click);
    pinState.bound.push({ chart, zrHandlers, chartHandlers });
  });
}

export function tooltipCommon(th) {
  const tipsOn = echartsTooltipsEnabled();
  return {
    trigger: "axis",
    confine: true,
    backgroundColor: th.surface,
    borderColor: th.border,
    borderWidth: 1,
    padding: [8, 12],
    textStyle: { color: th.text, fontSize: 12 },
    /* ~60% of prior content-width strategy tooltips; allow wrap */
    extraCssText: "max-width: 16.5rem; white-space: normal; word-break: break-word;",
    valueFormatter: fmtChartValue,
    /* Keep show=true so crosshair + dual-chart showTip sync still work; only hide the box. */
    show: true,
    showContent: tipsOn,
    axisPointer: {
      type: "cross",
      crossStyle: { color: th.crosshair, width: 1 },
      lineStyle: { color: th.crosshair, width: 1, type: "dashed" },
      label: { formatter: (p) => (typeof p.value === "number" ? fmtChartValue(p.value) : p.value) },
    },
  };
}

export function tooltipSeriesValue(p) {
  const raw = Array.isArray(p.value) ? p.value[p.value.length - 1] : p.value;
  return fmtChartValue(raw);
}

export function orderedAxisTooltip(th, seriesOrder, skipNames = [], footerHtml, headerHtml) {
  const skip = new Set(skipNames.filter(Boolean));
  const cfg = tooltipCommon(th);
  cfg.order = "seriesAsc";
  cfg.formatter = (params) => {
    const list = Array.isArray(params) ? params : [params];
    const byName = new Map();
    let axisLabel = "";
    for (const p of list) {
      if (!axisLabel) axisLabel = p.axisValueLabel || p.axisValue || "";
      const name = p.seriesName;
      if (!name || skip.has(name) || byName.has(name)) continue;
      byName.set(name, p);
    }
    const ordered = seriesOrder.filter((name) => byName.has(name));
    for (const name of byName.keys()) {
      if (!ordered.includes(name)) ordered.push(name);
    }
    const rows = [`<div>${axisLabel}</div>`];
    const head = typeof headerHtml === "function" ? headerHtml(axisLabel) : (headerHtml || "");
    if (head) rows.push(head);
    for (const name of ordered) {
      const p = byName.get(name);
      rows.push(`${p.marker} ${name}&nbsp;&nbsp;<b>${tooltipSeriesValue(p)}</b>`);
    }
    const foot = typeof footerHtml === "function" ? footerHtml(axisLabel) : (footerHtml || "");
    if (foot) rows.push(foot);
    return rows.join("<br/>");
  };
  return cfg;
}

export function overviewBarTooltip() {
  return {
    trigger: "axis",
    confine: true,
    show: true,
    showContent: echartsTooltipsEnabled(),
    axisPointer: { type: "shadow" },
    valueFormatter: fmtChartValue,
  };
}

export function barRadiusForValue(v) {
  if (v == null || Number.isNaN(Number(v))) return 0;
  return Number(v) >= 0 ? [0, 3, 3, 0] : [3, 0, 0, 3];
}

export function overviewBarAxisBounds(values) {
  const nums = values
    .filter((v) => v != null && !Number.isNaN(Number(v)))
    .map((v) => Number(v));
  if (!nums.length) return { min: 0, max: undefined };
  const maxVal = Math.max(...nums);
  const minVal = Math.min(...nums);
  const min = minVal < 0 ? minVal - Math.max(Math.abs(minVal) * 0.22, 0.5) : 0;
  let max;
  if (maxVal > 0) {
    const span = maxVal - Math.min(minVal, 0);
    max = maxVal + Math.max(span * 0.22, 0.5);
  } else if (maxVal === 0 && minVal === 0) {
    max = 1;
  } else {
    max = undefined;
  }
  return { min, max };
}

export function overviewBarSeriesLabel(theme) {
  return {
    show: true,
    position: "right",
    distance: 6,
    align: "left",
    color: theme.text,
    fontSize: 10,
    formatter: (p) => (p.value == null ? "—" : Number(p.value).toFixed(2)),
  };
}

export function axisCommon() {
  const th = chartTheme();
  return {
    axisLine: { lineStyle: { color: th.grid, width: 1 } },
    axisTick: { lineStyle: { color: th.grid } },
    axisLabel: { color: th.axis, fontSize: 11 },
    splitLine: { lineStyle: { color: th.grid, width: 1, type: "solid" } },
    nameTextStyle: { color: th.axis, fontSize: 11 },
  };
}

export function legendCommon(th, data) {
  return {
    data,
    textStyle: { color: th.axis, fontSize: 12 },
    itemWidth: 14,
    itemHeight: 10,
    itemGap: 14,
    top: 4,
    icon: "roundRect",
  };
}

export function chartGrid() {
  return { top: 28, left: 52, right: 52, bottom: 32 };
}

/**
 * Price + volume dual grids with a fixed px seam.
 * Vol height ≈ volRatio of chart H at paint time; main pane takes the rest.
 * Anchor with top/bottom px so resize keeps the gap (main stretches).
 */
export function detailVolumeGrids({
  chartHeight,
  plotTop,
  left = 56,
  right = 56,
  gap = 8,
  volRatio = 0.18,
  bottom = 36,
} = {}) {
  const H = Math.max(Number(chartHeight) || 0, 200);
  const topPx = Math.max(Number(plotTop) || 0, 0);
  const gapPx = Math.max(Number(gap) || 0, 0);
  const bottomPx = Math.max(Number(bottom) || 0, 24);
  const volH = Math.max(Math.round(H * volRatio), 40);
  return [
    { top: topPx, left, right, bottom: bottomPx + volH + gapPx },
    { left, right, height: volH, bottom: bottomPx },
  ];
}

export function legendMeasureContext() {
  if (!legendMeasureCtx) {
    const canvas = document.createElement("canvas");
    legendMeasureCtx = canvas.getContext("2d");
  }
  return legendMeasureCtx;
}

export function estimateLegendWrap(chartWidth, entries, fontSize, itemGap = 14, itemWidth = 14) {
  const avail = Math.max((chartWidth || 320) * 0.92, 120);
  const ctx = legendMeasureContext();
  ctx.font = `${fontSize}px Inter, "PingFang SC", "Microsoft YaHei", "Noto Sans SC", sans-serif`;
  let rowWidth = 0;
  let lines = 1;
  const lineHeight = fontSize + 8;
  for (const entry of entries) {
    const name = typeof entry === "string" ? entry : entry.name;
    if (!name) continue;
    const noIcon = entry && typeof entry === "object" && entry.icon === "none";
    const textW = ctx.measureText(name).width;
    const w = textW + (noIcon ? 0 : itemWidth + 5) + itemGap;
    if (rowWidth > 0 && rowWidth + w > avail) {
      lines += 1;
      rowWidth = w;
    } else {
      rowWidth += w;
    }
  }
  return { lines, height: lines * lineHeight, fontSize };
}

export function legendRowWithHint(th, hint, seriesNames, fontSize = LEGEND_FONT_MAX) {
  const hintName = hint || "";
  return {
    ...legendCommon(th, [
      ...(hintName ? [{ name: hintName, icon: "none" }] : []),
      ...seriesNames,
    ]),
    top: LEGEND_FIT_TOP,
    left: "center",
    width: "92%",
    formatter: (name) => name,
    textStyle: { color: th.axis, fontSize },
  };
}

export function fitLegendRowWithHint(th, hint, seriesNames, chartWidth) {
  const hintName = hint || "";
  const entries = [
    ...(hintName ? [{ name: hintName, icon: "none" }] : []),
    ...seriesNames.map((name) => ({ name })),
  ];
  let fontSize = LEGEND_FONT_MAX;
  let layout = estimateLegendWrap(chartWidth, entries, fontSize);
  while (layout.lines > 2 && fontSize > LEGEND_FONT_MIN) {
    fontSize -= 1;
    layout = estimateLegendWrap(chartWidth, entries, fontSize);
  }
  const gridTop = Math.ceil(LEGEND_FIT_TOP + layout.height + LEGEND_FIT_GAP);
  return {
    legend: legendRowWithHint(th, hint, seriesNames, fontSize),
    gridTop: Math.max(gridTop, 36),
    fontSize,
  };
}

export function runLegendFit(chart) {
  const spec = legendFitByChart.get(chart);
  if (!spec || !chart || chart.isDisposed?.()) return;
  const width = chart.getWidth?.() || chart.getDom()?.clientWidth || 320;
  const { legend, gridTop } = fitLegendRowWithHint(spec.th, spec.hint, spec.seriesNames, width);
  const grid = spec.gridForTop(gridTop);
  chart.setOption({ legend, grid }, { lazyUpdate: true });
}

export function registerLegendFit(chart, th, hint, seriesNames, gridForTop) {
  if (!chart) return;
  legendFitByChart.set(chart, { th, hint, seriesNames, gridForTop });
  runLegendFit(chart);
}

export function refitAllLegendCharts() {
  appState.charts.forEach((c) => runLegendFit(c));
}

export function hintSeriesStub(hintName) {
  if (!hintName) return [];
  return [{
    name: hintName,
    type: "line",
    data: [],
    silent: true,
    showSymbol: false,
    tooltip: { show: false },
    lineStyle: { opacity: 0, width: 0 },
    itemStyle: { opacity: 0 },
    legendHoverLink: false,
  }];
}

export function bindLegendHintLock(chart, hintName) {
  if (!chart || !hintName) return;
  chart.off("legendselectchanged");
  chart.on("legendselectchanged", (ev) => {
    if (ev.selected && ev.selected[hintName] === false) {
      chart.dispatchAction({ type: "legendSelect", name: hintName });
    }
  });
}

export function resizeDetailCharts() {
  ["chart-u", "chart-v", "chart-r", "chart-margin", "chart-return", "opt-chart-price", "opt-chart-oi", "opt-chart-vol"].forEach((id) => {
    const el = document.getElementById(id);
    if (!el) return;
    const inst = echarts.getInstanceByDom(el);
    if (inst) inst.resize();
  });
  refitAllLegendCharts();
}

export function footnote(elId, source, asOf, fallback) {
  const el = document.getElementById(elId);
  if (!el) return;
  const base = t("detail.footnote", { source: source || "—", as_of: asOf || "—" });
  el.textContent = fallback ? `${base} · ${t("detail.ohlcFallback")}` : base;
}

export function ensureChart(domId) {
  const el = document.getElementById(domId);
  if (!el) return null;
  const existing = echarts.getInstanceByDom(el);
  if (existing) {
    existing.dispose();
    appState.charts = appState.charts.filter((c) => c !== existing);
  }
  const chart = echarts.init(el);
  appState.charts.push(chart);
  return chart;
}

export function syncSplitOverviewCharts(panel) {
  /** 高度由 CSS --summary-split-height 写死；这里只让 ECharts 跟着容器 resize。 */
  if (!panel) return;
  const run = () => {
    panel.querySelectorAll(".chart-overview").forEach((el) => {
      const inst = appState.charts.find((c) => c.getDom && c.getDom() === el);
      if (inst) inst.resize();
    });
  };
  requestAnimationFrame(() => {
    run();
    requestAnimationFrame(run);
  });
}
