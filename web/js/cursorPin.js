/** Detail-chart cursor pin & keyboard stepping state machine (ArrowLeft/ArrowRight/Escape). */
import { dispatchDetailZoom } from "./charts.js";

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
  dispatchDetailZoom(charts, { start: newStart, end: newEnd });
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
