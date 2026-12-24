/** Shared macro chart kit: labels, date alignment, YoY, zoom, combo & line painters. */
import { MACRO_RANGES, RANGE_MONTHS, appState } from "./state.js";
import { t, echartsTooltipsEnabled, currentTheme } from "./core.js";
import {
  chartTheme, fmtChartValue, tooltipCommon, tooltipSeriesValue, detailInsideDataZoom,
} from "./charts.js";

const echarts = window.echarts;
const customZoomers = new WeakMap();

export function familyLabel(id) {
  const key = `macro.families.${id}`;
  const v = t(key);
  return v === key ? id : v;
}

export function indicatorLabel(id) {
  const key = `macro.indicators.${id}`;
  const v = t(key);
  return v === key ? id : v;
}

export function chartRoleLabel(role) {
  const key = `macro.charts.${role}`;
  const v = t(key);
  return v === key ? role : v;
}

export function unitLabel(unit) {
  if (!unit) return "";
  const key = `macro.units.${unit}`;
  const v = t(key);
  return v === key ? unit : v;
}

export function yoySeriesName(seriesId) {
  return t("macro.charts.yoyOf", { name: indicatorLabel(seriesId) });
}

export function footnoteHtml(detail) {
  const keys = detail?.footnote_keys || [];
  if (!keys.length) return "";
  return `<p class="footnote macro-footnote">${keys.map((key) => t(key)).join(" · ")}</p>`;
}

export function macroRangeButtonsHtml(rangeKeyName) {
  const selected = appState[rangeKeyName];
  return MACRO_RANGES.map((r) => (
    `<button type="button" data-range="${r}" class="${r === selected ? "active" : ""}">${t(`range.${r}`)}</button>`
  )).join("");
}

export function macroChartBlockHtml({
  blockId,
  chartId,
  title,
  rangeKeyName = "macroSelectedRange",
  dataAttrs = "",
  chartAttrs = "",
  footnoteId = "",
}) {
  const rangeBtns = macroRangeButtonsHtml(rangeKeyName);
  const attrs = dataAttrs ? ` ${dataAttrs}` : "";
  const cAttrs = chartAttrs ? ` ${chartAttrs}` : "";
  const note = footnoteId
    ? `\n      <p class="footnote macro-footnote" id="${footnoteId}"></p>`
    : "";
  return `<section class="family-chart-block" id="${blockId}"${attrs}>
      <div class="wide-chart-head family-chart-head">
        <div class="range-pills macro-range">${rangeBtns}</div>
        <h3 class="split-title">${title}</h3>
      </div>
      <div class="chart chart-focus-wide" id="${chartId}"${cAttrs}></div>${note}
    </section>`;
}

export function yoyFromSeries(dates, values, lag) {
  const srcDates = dates || [];
  const srcValues = values || [];
  const nLag = Number(lag) || 0;
  const out = srcValues.map((current, i) => {
    if (i < nLag) return null;
    const ago = srcValues[i - nLag];
    if (current == null || Number.isNaN(Number(current))) return null;
    if (ago == null || Number.isNaN(Number(ago)) || Number(ago) <= 0) return null;
    const nowDate = srcDates[i];
    const agoDate = srcDates[i - nLag];
    if (!nowDate || !agoDate) return null;
    const days = Math.abs(
      new Date(`${nowDate}T00:00:00`) - new Date(`${agoDate}T00:00:00`),
    ) / 86400000;
    if (days < 345 || days > 385) return null;
    return (Number(current) / Number(ago) - 1) * 100;
  });
  return { dates: srcDates, values: out };
}

export function calendarWindowPercent(dates, rangeKey) {
  const months = RANGE_MONTHS[rangeKey];
  if (!dates || !dates.length || !months) return { start: 0, end: 100 };
  const end = new Date(`${dates[dates.length - 1]}T00:00:00`);
  const start = new Date(end);
  start.setMonth(start.getMonth() - months);
  let i0 = 0;
  for (let i = 0; i < dates.length; i += 1) {
    if (new Date(`${dates[i]}T00:00:00`) >= start) {
      i0 = i;
      break;
    }
  }
  const last = dates.length - 1;
  if (last <= 0) return { start: 0, end: 100 };
  return { start: (i0 / last) * 100, end: 100 };
}

export function registerMacroZoomer(chart, fn) {
  customZoomers.set(chart, fn);
}

export function zoomMacroChart(chart, rangeKey) {
  if (!chart || chart.isDisposed?.()) return;
  const custom = customZoomers.get(chart);
  if (custom) {
    custom(rangeKey);
    return;
  }
  const x = chart.getOption?.()?.xAxis?.[0];
  const dates = x && x.type === "category" ? x.data : null;
  if (!Array.isArray(dates) || !dates.length || !/^\d{4}-\d{2}-\d{2}/.test(String(dates[0]))) return;
  const z = calendarWindowPercent(dates, rangeKey);
  chart.dispatchAction({ type: "dataZoom", start: z.start, end: z.end });
}

export function bindMacroChartZoom(chart, rangeKeyName = "macroSelectedRange") {
  const zr = chart.getZr();
  zr.off("dblclick");
  zr.on("dblclick", () => zoomMacroChart(chart, appState[rangeKeyName]));
}

export function comboTooltip(th, seriesOrder, unitByName) {
  const cfg = tooltipCommon(th);
  cfg.order = "seriesAsc";
  cfg.formatter = (params) => {
    const list = Array.isArray(params) ? params : [params];
    const byName = new Map();
    let axisLabel = "";
    for (const p of list) {
      if (!axisLabel) axisLabel = p.axisValueLabel || p.axisValue || "";
      const name = p.seriesName;
      if (!name || byName.has(name)) continue;
      byName.set(name, p);
    }
    const ordered = seriesOrder.filter((name) => byName.has(name));
    for (const name of byName.keys()) {
      if (!ordered.includes(name)) ordered.push(name);
    }
    const rows = ordered.map((name) => {
      const p = byName.get(name);
      const unit = unitByName[name] || "";
      const val = tooltipSeriesValue(p);
      const suffix = unit && val !== "—" ? ` ${unit}` : "";
      return `${p.marker} ${name}&nbsp;&nbsp;<b>${val}${suffix}</b>`;
    });
    return `<div>${axisLabel}</div>${rows.join("<br/>")}`;
  };
  return cfg;
}

export function marketComboTheme() {
  const theme = chartTheme();
  if (currentTheme() !== "light") return theme;
  return {
    ...theme,
    linePrimary: "#1d4ed8",
    lineSecondary: "#b45309",
    lineTertiary: "#0f766e",
    up: "#15803d",
    down: "#b91c1c",
  };
}

export function marketChartById(charts, seriesId) {
  return (charts || []).find((c) => c && c.series_id === seriesId) || null;
}

export function alignMarketCharts(rows) {
  const parts = (rows || []).filter((c) => c && Array.isArray(c.dates));
  const dateSet = new Set();
  parts.forEach((c) => (c.dates || []).forEach((d) => dateSet.add(d)));
  const dates = Array.from(dateSet).sort();
  const valuesFor = (c) => {
    if (!c || !c.dates) return dates.map(() => null);
    const m = new Map();
    c.dates.forEach((d, i) => m.set(d, (c.values || [])[i]));
    return dates.map((d) => (m.has(d) ? m.get(d) : null));
  };
  return { dates, valuesFor };
}

export function signedBarData(values, theme) {
  return (values || []).map((v) => {
    if (v == null || Number.isNaN(Number(v))) return null;
    const n = Number(v);
    return {
      value: n,
      itemStyle: { color: n >= 0 ? theme.up : theme.down },
    };
  });
}

export function paintLineChart(el, dates, values, opts = {}) {
  if (!el || typeof echarts === "undefined") return;
  el.textContent = "";
  const plotDates = dates || [];
  const plotValues = values || [];
  if (!plotDates.length) {
    el.textContent = t("macro.missing");
    return;
  }
  const theme = chartTheme();
  const chart = echarts.init(el);
  appState.charts.push(chart);
  const soft = currentTheme() === "dark" ? "rgba(96,165,250,0.28)" : "rgba(29,78,216,0.18)";
  const unit = opts.unit || "";
  chart.setOption({
    backgroundColor: "transparent",
    grid: { left: unit ? 56 : 48, right: 16, top: 20, bottom: 36 },
    tooltip: {
      trigger: "axis",
      confine: true,
      show: true,
      showContent: echartsTooltipsEnabled(),
      valueFormatter: fmtChartValue,
    },
    dataZoom: detailInsideDataZoom(0, calendarWindowPercent(plotDates, appState.macroSelectedRange)),
    xAxis: { type: "category", data: plotDates, axisLabel: { color: theme.axis } },
    yAxis: {
      type: "value",
      name: unit,
      nameLocation: "middle",
      nameGap: unit ? 42 : 28,
      nameTextStyle: { color: theme.axis, fontSize: 11, align: "center" },
      scale: true,
      axisLabel: { color: theme.axis },
      splitLine: { lineStyle: { color: theme.grid } },
    },
    series: [{
      type: "line",
      data: plotValues,
      showSymbol: plotValues.length < 40,
      lineStyle: { width: theme.lineWidthPrimary, color: theme.linePrimary },
      itemStyle: { color: theme.linePrimary },
      areaStyle: {
        color: {
          type: "linear",
          x: 0, y: 0, x2: 0, y2: 1,
          colorStops: [
            { offset: 0, color: soft },
            { offset: 1, color: "rgba(0,0,0,0)" },
          ],
        },
      },
    }],
  });
  bindMacroChartZoom(chart);
}

export function paintMarketComboChart(el, spec) {
  if (!el || typeof echarts === "undefined") return;
  el.textContent = "";
  const dates = spec.dates || [];
  if (!dates.length) {
    el.textContent = t("macro.missing");
    return;
  }
  const theme = marketComboTheme();
  const leftUnit = spec.leftUnit || "";
  const rightUnit = spec.rightUnit || "";
  const seriesOrder = spec.seriesOrder || spec.series.map((s) => s.name);
  const unitByName = spec.unitByName || {};
  const leftAxis = {
    type: "value",
    name: leftUnit,
    nameLocation: "middle",
    nameGap: leftUnit ? 42 : 28,
    nameTextStyle: { color: theme.axis, fontSize: 11 },
    scale: false,
    axisLabel: { color: theme.axis },
    splitLine: { lineStyle: { color: theme.grid } },
    axisLine: { show: false },
  };
  const yAxis = [leftAxis];
  if (spec.rightUnit != null || spec.series.some((s) => s.yAxisIndex === 1)) {
    yAxis.push({
      type: "value",
      name: rightUnit,
      nameLocation: "middle",
      nameGap: rightUnit ? 42 : 28,
      nameTextStyle: { color: theme.axis, fontSize: 11 },
      scale: true,
      axisLabel: { color: theme.axis },
      splitLine: { show: false },
      axisLine: { show: false },
    });
  }
  const option = {
    backgroundColor: "transparent",
    legend: {
      top: 0,
      left: "center",
      data: seriesOrder,
      textStyle: { color: theme.text, fontSize: 11 },
      inactiveColor: theme.muted,
    },
    grid: {
      left: leftUnit ? 56 : 48,
      right: yAxis.length > 1 ? (rightUnit ? 56 : 48) : 16,
      top: 36,
      bottom: 36,
    },
    tooltip: spec.tooltip || comboTooltip(theme, seriesOrder, unitByName),
    dataZoom: detailInsideDataZoom(0, calendarWindowPercent(dates, appState[spec.rangeKeyName || "macroSelectedRange"])),
    xAxis: {
      type: "category",
      data: dates,
      axisLabel: { color: theme.axis },
      axisLine: { lineStyle: { color: theme.axis } },
    },
    yAxis,
    series: spec.series,
  };
  const existing = echarts.getInstanceByDom(el);
  if (existing) {
    existing.dispose();
    appState.charts = appState.charts.filter((c) => c !== existing);
  }
  const chart = echarts.init(el);
  appState.charts.push(chart);
  chart.setOption(option);
  bindMacroChartZoom(chart, spec.rangeKeyName || "macroSelectedRange");
}

export function paintCompanyCashFlowCombo(detail, rangeKeyName) {
  const charts = detail?.charts || [];
  const byIdMap = Object.fromEntries(charts.map((c) => [c.series_id, c]));
  const ocf = byIdMap.ocf;
  const capex = byIdMap.capex;
  const gap = byIdMap.gap;
  const cash = alignMarketCharts([ocf, capex, gap]);
  const theme = marketComboTheme();
  const bn = unitLabel((ocf && ocf.unit) || "billions");
  const ocfName = t("macro.indicators.ocf");
  const capexName = t("macro.indicators.capex");
  const gapName = t("macro.indicators.gap");
  paintMarketComboChart(document.getElementById("fam-chart-cash-flow"), {
    dates: cash.dates,
    leftUnit: bn,
    rangeKeyName,
    seriesOrder: [ocfName, capexName, gapName],
    unitByName: { [ocfName]: bn, [capexName]: bn, [gapName]: bn },
    series: [
      {
        name: gapName,
        type: "bar",
        data: signedBarData(cash.valuesFor(gap), theme),
        z: 1,
        markLine: {
          silent: true,
          symbol: "none",
          label: { show: false },
          data: [{ yAxis: 0 }],
          lineStyle: { color: theme.axis, type: "dashed", width: 1, opacity: 0.85 },
        },
      },
      {
        name: capexName,
        type: "line",
        showSymbol: cash.dates.length < 40,
        data: cash.valuesFor(capex),
        lineStyle: { width: theme.lineWidthSecondary, color: theme.lineSecondary },
        itemStyle: { color: theme.lineSecondary },
        z: 3,
      },
      {
        name: ocfName,
        type: "line",
        showSymbol: cash.dates.length < 40,
        data: cash.valuesFor(ocf),
        lineStyle: { width: theme.lineWidthPrimary, color: theme.linePrimary },
        itemStyle: { color: theme.linePrimary },
        z: 4,
      },
    ],
  });
}
