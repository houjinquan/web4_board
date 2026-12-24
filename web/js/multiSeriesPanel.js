/** Shared multi-series panel: 12-color palette, multi-axis line chart, and recent-10 table. */
import {
  chartTheme, ensureChart, axisCommon, tooltipCommon, detailInsideDataZoom,
} from "./charts.js";

export const MULTI_SERIES_COLORS = [
  "#1769e0", "#c84242", "#087a58", "#ca8a04", "#7c3aed", "#0891b2",
  "#db2777", "#65a30d", "#ea580c", "#4f46e5", "#0f766e", "#9333ea",
];

/**
 * Paint a multi-axis line chart with unified theme, axisCommon, and tooltipCommon
 * (honoring the global tooltip toggle).
 */
export function paintMultiSeriesChart({
  domId,
  dates,
  columns,
  activeKeys,
  yAxes,
  axisIndexFor,
  seriesLabel,
  formatTooltip,
  zoom = { start: 0, end: 100 },
  grid = { top: 28, left: 52, right: 52, bottom: 48 },
}) {
  const chart = ensureChart(domId);
  if (!chart) return null;
  const th = chartTheme();
  const plotDates = dates || [];
  const active = (activeKeys || []).filter((key) => Array.isArray(columns?.[key]));
  if (!plotDates.length || !active.length) {
    chart.clear();
    return chart;
  }
  const heavy = plotDates.length > 1500;
  const axis = axisCommon();
  const series = active.map((key, i) => {
    const color = MULTI_SERIES_COLORS[i % MULTI_SERIES_COLORS.length];
    return {
      name: seriesLabel(key),
      type: "line",
      showSymbol: false,
      yAxisIndex: axisIndexFor(key),
      data: columns[key],
      ...(heavy ? { sampling: "lttb", large: true, largeThreshold: 800 } : {}),
      lineStyle: { width: th.lineWidthPrimary || 1.5, color },
      itemStyle: { color },
    };
  });
  const tip = tooltipCommon(th);
  tip.formatter = (params) => formatTooltip(params, { active, th });
  chart.setOption({
    backgroundColor: th.chartBg,
    animation: false,
    grid,
    legend: { show: false },
    tooltip: tip,
    xAxis: {
      ...axis,
      type: "category",
      data: plotDates,
      boundaryGap: false,
    },
    yAxis: yAxes.map((cfg) => ({ ...axis, ...cfg })),
    dataZoom: detailInsideDataZoom(0, zoom),
    series,
  }, true);
  return chart;
}

/** Render a newest-first recent-N table (default 10 rows) with shared `.oas-table` markup. */
export function renderRecentTable({
  root,
  dates,
  columns,
  columnKeys,
  dateHeader,
  emptyText,
  seriesLabel,
  formatCell,
  formatDate = (d) => d,
  limit = 10,
}) {
  if (!root) return;
  const list = dates || [];
  if (!list.length) {
    root.innerHTML = `<p class="oas-empty">${emptyText}</p>`;
    return;
  }
  const cols = columnKeys || [];
  const start = Math.max(0, list.length - limit);
  const rows = [];
  for (let i = list.length - 1; i >= start; i -= 1) {
    const cells = cols.map((key) => `<td>${formatCell(key, columns?.[key]?.[i])}</td>`).join("");
    rows.push(`<tr><td>${formatDate(list[i])}</td>${cells}</tr>`);
  }
  root.innerHTML = `
    <div class="oas-table-wrap">
      <table class="oas-table">
        <thead><tr><th>${dateHeader}</th>${cols.map((key) => `<th>${seriesLabel(key)}</th>`).join("")}</tr></thead>
        <tbody>${rows.join("")}</tbody>
      </table>
    </div>`;
}
