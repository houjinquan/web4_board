/** ECharts theme, legend fit, tooltip, instance helpers. */
import { t, currentTheme } from "./core.js";
import { appState } from "./state.js";

const echarts = window.echarts;
const LEGEND_FIT_TOP = 28;
const LEGEND_FIT_GAP = 10;
const LEGEND_FONT_MAX = 12;
const LEGEND_FONT_MIN = 9;
const legendFitByChart = new WeakMap();
let legendMeasureCtx = null;

export function disposeCharts() {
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
    lineWidthPrimary: isLight ? 2.5 : 2,
    lineWidthSecondary: isLight ? 2 : 1.6,
    lineWidthTertiary: isLight ? 2 : 1.6,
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

export function detailInsideDataZoom(xAxisIndex = 0) {
  return [{
    type: "inside",
    xAxisIndex,
    filterMode: "filter",
    zoomOnMouseWheel: true,
    moveOnMouseMove: false,
    moveOnMouseWheel: false,
    minValueSpan: 20,
  }];
}

export function resetDetailZoom(chartList) {
  (chartList || []).filter(Boolean).forEach((c) => {
    c.dispatchAction({ type: "dataZoom", start: 0, end: 100 });
  });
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

export function tooltipCommon(th) {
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

export function orderedAxisTooltip(th, seriesOrder, skipNames = [], footerHtml) {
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
    const rows = ordered.map((name) => {
      const p = byName.get(name);
      return `${p.marker} ${name}&nbsp;&nbsp;<b>${tooltipSeriesValue(p)}</b>`;
    });
    const foot = typeof footerHtml === "function" ? footerHtml(axisLabel) : (footerHtml || "");
    const tail = foot ? `<br/>${foot}` : "";
    return `<div>${axisLabel}</div>${rows.join("<br/>")}${tail}`;
  };
  return cfg;
}

export function overviewBarTooltip() {
  return {
    trigger: "axis",
    confine: true,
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
  return { top: 40, left: 52, right: 52, bottom: 32 };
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
  ctx.font = `${fontSize}px "IBM Plex Sans", "PingFang SC", "Noto Sans SC", "Segoe UI", sans-serif`;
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
    gridTop: Math.max(gridTop, 58),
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
  ["chart-main", "chart-u", "chart-v", "chart-margin"].forEach((id) => {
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
