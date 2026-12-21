/** Macro tabs: rates / inflation / labor / growth. */
import {
  MACRO_RANGES, MACRO_TABS, RANGE_MONTHS, FAMILY_TAB, LEGACY_TO_FAMILY, appState, saveSessionUi,
} from "./state.js";
import { renderCnMacro } from "./cnMacro.js";
import {
  t, api, signedClass, echartsTooltipsEnabled, syncStickyOffsets,
  scrollMacroChartIntoView, scrollActiveSubtabIntoView,
  currentTheme, parseHash,
} from "./core.js";
import {
  disposeCharts, chartTheme, fmtChartValue, tooltipCommon, tooltipSeriesValue,
  overviewBarTooltip, barRadiusForValue, overviewBarAxisBounds,
  overviewBarSeriesLabel, syncSplitOverviewCharts, detailInsideDataZoom,
} from "./charts.js";

const echarts = window.echarts;
let stackPaintTab = "";

function mid(name) {
  return stackPaintTab ? `${stackPaintTab}-${name}` : name;
}

function byId(name) {
  return document.getElementById(mid(name));
}

function defaultStackFamily(tab, route) {
  const families = macroFamilies(tab);
  if (!families.length) return null;
  if (route?.tab === tab && route.family && families.some((f) => f.id === route.family)) {
    return route.family;
  }
  if (tab === "supply") {
    const market = families.find((f) => f.id === "market");
    if (market) return market.id;
  }
  return (families.find((f) => !f.missing) || families[0]).id;
}

function stackFamilyPills(tab, activeId) {
  if (tab !== "rates" && tab !== "inflation" && tab !== "supply") return "";
  const families = macroFamilies(tab);
  return `<div class="macro-family-pills">${families.map((row) => {
    const active = row.id === activeId ? " active" : "";
    return `<a class="board-tab${active}" href="#/macro/${tab}/${row.id}">${familyLabel(row.id)}</a>`;
  }).join("")}</div>`;
}

export function macroDelta(row) {
  if (row.missing || row.latest == null || row.previous == null) return null;
  return Number(row.latest) - Number(row.previous);
}

export function fmtMacroDelta(row) {
  const d = macroDelta(row);
  if (d == null || Number.isNaN(d)) return "—";
  const abs = fmtMacroNum(Math.abs(d), row.unit);
  return `${d > 0 ? "+" : d < 0 ? "−" : ""}${abs}`;
}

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

export function resolveLegacyMacro(id) {
  if (FAMILY_TAB[id]) {
    return { familyId: id, tab: FAMILY_TAB[id], seriesId: id };
  }
  const familyId = LEGACY_TO_FAMILY[id];
  if (!familyId) return null;
  return { familyId, tab: FAMILY_TAB[familyId], seriesId: id };
}

export function redirectMacroDetail(legacyId) {
  const resolved = resolveLegacyMacro(legacyId);
  if (!resolved) {
    location.replace("#/macro");
    return;
  }
  appState.macroFocusId = resolved.familyId;
  if (resolved.tab === "labor" || resolved.tab === "rates" || resolved.tab === "supply") {
    appState.macroScrollSeries = resolved.seriesId;
    appState.macroPendingScroll = true;
  }
  location.replace(`#/macro/${resolved.tab}/${resolved.familyId}`);
}

export function fmtMacroNum(v, unit) {
  if (v == null || Number.isNaN(Number(v))) return "—";
  const n = Number(v);
  if (unit === "thousands") return n.toFixed(0);
  if (unit === "index") return n.toFixed(1);
  if (unit === "trillions" || unit === "billions") return n.toFixed(2);
  return n.toFixed(2);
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

export function sliceMacroByRange(dates, values, rangeKey) {
  if (rangeKey === "ALL") return { dates, values };
  const months = RANGE_MONTHS[rangeKey] || 3;
  if (!dates.length) return { dates: [], values: [] };
  const end = new Date(dates[dates.length - 1] + "T00:00:00");
  const start = new Date(end);
  start.setMonth(start.getMonth() - months);
  const outD = [];
  const outV = [];
  for (let i = 0; i < dates.length; i += 1) {
    const d = new Date(dates[i] + "T00:00:00");
    if (d >= start) {
      outD.push(dates[i]);
      outV.push(values[i]);
    }
  }
  return { dates: outD, values: outV };
}

export function macroFamilies(tab) {
  const group = (appState.macroSummaryCache?.groups || []).find((g) => g.id === tab);
  const rows = (group && group.families) || [];
  return rows.filter((f) => !f.ui_hidden);
}

export function macroSummaryRows(tab) {
  const group = (appState.macroSummaryCache?.groups || []).find((g) => g.id === tab);
  const rows = group && group.summary_rows;
  return Array.isArray(rows) && rows.length ? rows : null;
}

export function summaryRowLabel(row) {
  const sid = row.series_id || row.id;
  if (sid) {
    const shortKey = `macro.summaryShort.${sid}`;
    const short = t(shortKey);
    if (short !== shortKey) return short;
    return indicatorLabel(sid);
  }
  return familyLabel(row.id);
}

export function comboSeriesLabel(seriesId) {
  return summaryRowLabel({ series_id: seriesId });
}

export function resolveComboSlots(chartRows) {
  const byRole = {};
  (chartRows || []).forEach((c) => {
    if (c && c.role) byRole[c.role] = c;
  });
  return {
    long: byRole.leg_long || null,
    short: byRole.leg_short || byRole.tips || null,
    diff: byRole.spread || byRole.breakeven || null,
  };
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

export function capexAnnualZoomWindow(years, rangeKey, anchorYear) {
  const n = (years || []).length;
  if (!n) return { startValue: 0, endValue: 0 };
  const last = n - 1;
  const months = RANGE_MONTHS[rangeKey];
  if (!months) return { startValue: 0, endValue: last };
  const span = Math.max(1, Math.ceil(months / 12));
  let anchor = years.findIndex((y) => Number(y) >= Number(anchorYear));
  if (anchor < 0) anchor = last;
  const anchorValue = Number(years[anchor]);
  let start = years.findIndex((y) => Number(y) > anchorValue - span);
  if (start < 0 || start > anchor) start = anchor;
  return { startValue: start, endValue: last };
}

const capexZoomers = new WeakMap();

function zoomMacroChart(chart, rangeKey) {
  if (!chart || chart.isDisposed?.()) return;
  const capexZoom = capexZoomers.get(chart);
  if (capexZoom) {
    capexZoom(rangeKey);
    return;
  }
  const x = chart.getOption?.()?.xAxis?.[0];
  const dates = x && x.type === "category" ? x.data : null;
  if (!Array.isArray(dates) || !dates.length || !/^\d{4}-\d{2}-\d{2}/.test(String(dates[0]))) return;
  const z = calendarWindowPercent(dates, rangeKey);
  chart.dispatchAction({ type: "dataZoom", start: z.start, end: z.end });
}

function bindMacroChartZoom(chart, rangeKeyName = "macroSelectedRange") {
  const zr = chart.getZr();
  zr.off("dblclick");
  zr.on("dblclick", () => zoomMacroChart(chart, appState[rangeKeyName]));
}

export function alignMacroComboSeries(slots, rangeKey) {
  const parts = [slots.long, slots.short, slots.diff].filter(Boolean);
  const sliced = parts.map((c) => {
    if (!rangeKey) return { chart: c, dates: c.dates || [], values: c.values || [] };
    const s = sliceMacroByRange(c.dates || [], c.values || [], rangeKey);
    return { chart: c, dates: s.dates, values: s.values };
  });
  const dateSet = new Set();
  sliced.forEach((s) => s.dates.forEach((d) => dateSet.add(d)));
  const dates = Array.from(dateSet).sort();
  const maps = sliced.map((s) => {
    const m = new Map();
    s.dates.forEach((d, i) => m.set(d, s.values[i]));
    return m;
  });
  return {
    dates,
    rows: sliced.map((s, i) => ({
      chart: s.chart,
      values: dates.map((d) => (maps[i].has(d) ? maps[i].get(d) : null)),
    })),
  };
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

export function paintRatesComboChart(el, chartRows, familyId) {
  if (!el || typeof echarts === "undefined") return null;
  el.textContent = "";
  const slots = resolveComboSlots(chartRows);
  if (!slots.long && !slots.short && !slots.diff) {
    el.textContent = t("macro.missing");
    return null;
  }
  const aligned = alignMacroComboSeries(slots, null);
  if (!aligned.dates.length) {
    el.textContent = t("macro.missing");
    return null;
  }
  const byId = Object.fromEntries(aligned.rows.map((r) => [r.chart.series_id, r]));
  const theme = chartTheme();
  const longRow = slots.long && byId[slots.long.series_id];
  const shortRow = slots.short && byId[slots.short.series_id];
  const diffRow = slots.diff && byId[slots.diff.series_id];
  const longName = slots.long ? comboSeriesLabel(slots.long.series_id) : "";
  const shortName = slots.short ? comboSeriesLabel(slots.short.series_id) : "";
  const diffName = slots.diff ? comboSeriesLabel(slots.diff.series_id) : "";
  const leftUnit = unitLabel((slots.long || slots.short || {}).unit);
  const rightUnit = unitLabel((slots.diff || {}).unit);
  const seriesOrder = [longName, shortName, diffName].filter(Boolean);
  const unitByName = {};
  if (longName) unitByName[longName] = leftUnit;
  if (shortName) unitByName[shortName] = unitLabel(slots.short.unit) || leftUnit;
  if (diffName) unitByName[diffName] = rightUnit;

  appState.macroComboSeriesNames = {};
  if (slots.long) appState.macroComboSeriesNames[slots.long.series_id] = longName;
  if (slots.short) appState.macroComboSeriesNames[slots.short.series_id] = shortName;
  if (slots.diff) appState.macroComboSeriesNames[slots.diff.series_id] = diffName;

  const series = [];
  const diffIsBreakeven = !!(slots.diff && slots.diff.role === "breakeven");
  if (diffRow) {
    if (diffIsBreakeven) {
      series.push({
        name: diffName,
        type: "line",
        yAxisIndex: 1,
        showSymbol: aligned.dates.length < 40,
        data: diffRow.values,
        lineStyle: { width: theme.lineWidthTertiary, color: theme.lineTertiary },
        itemStyle: { color: theme.lineTertiary },
        z: 2,
      });
    } else {
      series.push({
        name: diffName,
        type: "bar",
        yAxisIndex: 1,
        barCategoryGap: "8%",
        data: diffRow.values.map((v) => {
          if (v == null || Number.isNaN(Number(v))) return null;
          const n = Number(v);
          return {
            value: n,
            itemStyle: { color: n >= 0 ? theme.up : theme.down },
          };
        }),
        z: 1,
        markLine: {
          silent: true,
          symbol: "none",
          label: { show: false },
          data: [{ yAxis: 0 }],
          lineStyle: { color: theme.axis, type: "dashed", width: 1, opacity: 0.85 },
        },
      });
    }
  }
  if (shortRow) {
    series.push({
      name: shortName,
      type: "line",
      yAxisIndex: 0,
      showSymbol: aligned.dates.length < 40,
      data: shortRow.values,
      lineStyle: { width: theme.lineWidthSecondary, color: theme.lineSecondary },
      itemStyle: { color: theme.lineSecondary },
      z: 3,
    });
  }
  if (longRow) {
    series.push({
      name: longName,
      type: "line",
      yAxisIndex: 0,
      showSymbol: aligned.dates.length < 40,
      data: longRow.values,
      lineStyle: { width: theme.lineWidthPrimary, color: theme.linePrimary },
      itemStyle: { color: theme.linePrimary },
      z: 4,
    });
  }

  const rightAxis = {
    type: "value",
    name: rightUnit,
    nameLocation: "middle",
    nameGap: rightUnit ? 42 : 28,
    nameTextStyle: { color: theme.axis, fontSize: 11 },
    scale: true,
    axisLabel: { color: theme.axis },
    splitLine: { show: false },
    axisLine: { show: false },
  };
  if (!diffIsBreakeven) {
    rightAxis.min = (ext) => Math.min(0, ext.min);
    rightAxis.max = (ext) => Math.max(0, ext.max);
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
    grid: { left: leftUnit ? 56 : 48, right: rightUnit ? 56 : 48, top: 36, bottom: 36 },
    tooltip: comboTooltip(theme, seriesOrder, unitByName),
    dataZoom: detailInsideDataZoom(0, calendarWindowPercent(aligned.dates, appState.macroSelectedRange)),
    xAxis: {
      type: "category",
      data: aligned.dates,
      axisLabel: { color: theme.axis },
      axisLine: { lineStyle: { color: theme.axis } },
    },
    yAxis: [
      {
        type: "value",
        name: leftUnit,
        nameLocation: "middle",
        nameGap: leftUnit ? 42 : 28,
        nameTextStyle: { color: theme.axis, fontSize: 11 },
        scale: true,
        axisLabel: { color: theme.axis },
        splitLine: { lineStyle: { color: theme.grid } },
        axisLine: { show: false },
      },
      rightAxis,
    ],
    series,
  };

  const existing = echarts.getInstanceByDom(el);
  if (existing) {
    existing.dispose();
    appState.charts = appState.charts.filter((c) => c !== existing);
  }
  const chart = echarts.init(el);
  appState.charts.push(chart);
  chart.setOption(option);
  appState.macroComboChart = chart;
  appState.macroComboOption = option;
  bindMacroChartZoom(chart);
  return chart;
}

export function emphasizeComboSeries(seriesId) {
  const chart = appState.macroComboChart;
  const base = appState.macroComboOption;
  if (!chart || !base || chart.isDisposed?.()) return;
  const targetName = appState.macroComboSeriesNames[seriesId];
  if (!targetName) return;
  const series = (base.series || []).map((s) => {
    const isTarget = s.name === targetName;
    if (s.type === "bar") {
      return {
        ...s,
        data: (s.data || []).map((d) => {
          if (d == null) return null;
          if (typeof d !== "object") {
            return { value: d, itemStyle: { opacity: isTarget ? 1 : 0.22 } };
          }
          return {
            ...d,
            itemStyle: { ...(d.itemStyle || {}), opacity: isTarget ? 1 : 0.22 },
          };
        }),
      };
    }
    return {
      ...s,
      lineStyle: {
        ...(s.lineStyle || {}),
        width: isTarget ? Math.max((s.lineStyle && s.lineStyle.width) || 2, 3.2) : 1.2,
        opacity: isTarget ? 1 : 0.22,
      },
      itemStyle: { ...(s.itemStyle || {}), opacity: isTarget ? 1 : 0.22 },
    };
  });
  chart.setOption({ series }, { lazyUpdate: true });
  if (appState.macroComboEmphasizeTimer) clearTimeout(appState.macroComboEmphasizeTimer);
  appState.macroComboEmphasizeTimer = setTimeout(() => {
    if (appState.macroComboChart === chart && appState.macroComboOption === base && !chart.isDisposed?.()) {
      chart.setOption({ series: base.series }, { lazyUpdate: true });
    }
    appState.macroComboEmphasizeTimer = null;
  }, 1500);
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

const COMPANY_FAMILY_IDS = new Set(["USAR", "MP", "RKLB", "SPCX", "TSLA", "GOOGL", "AAPL", "IBM", "AMZN", "META", "MSFT", "ORCL"]);
const CAPEX_TICKERS = ["AMZN", "GOOGL", "META", "MSFT", "ORCL", "SPCX"];
const SIGNED_BAR_SERIES = new Set(["eq_net", "gap", "net_share_issuance"]);
const MARKET_SERIES_BLOCK = {
  eq_gross: "issuance",
  eq_retire_gross: "issuance",
  eq_net: "issuance",
  eq_buyback: "buyback-ma",
  eq_ma: "buyback-ma",
  eq_ipo: "ipo",
  eq_seo: "seo",
};

function isCompanyFamily(familyId) {
  return COMPANY_FAMILY_IDS.has(familyId);
}

function footnoteHtml(detail) {
  const keys = detail?.footnote_keys || [];
  if (!keys.length) return "";
  return `<p class="footnote macro-footnote">${keys.map((key) => t(key)).join(" · ")}</p>`;
}

export function paintBarChart(el, dates, values, opts = {}) {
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
  const unit = opts.unit || "";
  const signed = Boolean(opts.signed);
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
      axisLabel: { color: theme.axis },
      splitLine: { lineStyle: { color: theme.grid } },
    },
    series: [{
      type: "bar",
      data: plotValues,
      itemStyle: {
        color: (p) => {
          const v = p.value;
          if (!signed) return theme.linePrimary;
          if (v == null || Number.isNaN(Number(v))) return theme.mutedLine;
          return Number(v) >= 0 ? theme.up : theme.down;
        },
        borderRadius: (p) => {
          const v = p.value;
          if (v == null || Number.isNaN(Number(v))) return 0;
          return Number(v) >= 0 ? [3, 3, 0, 0] : [0, 0, 3, 3];
        },
      },
    }],
  });
  bindMacroChartZoom(chart);
}

export function paintGroupedBarChart(el, dates, series, opts = {}) {
  if (!el || typeof echarts === "undefined") return;
  el.textContent = "";
  const plotDates = dates || [];
  if (!plotDates.length) {
    el.textContent = t("macro.missing");
    return;
  }
  const theme = chartTheme();
  const chart = echarts.init(el);
  appState.charts.push(chart);
  const unit = opts.unit || "";
  const palette = [theme.linePrimary, theme.lineSecondary, theme.lineTertiary];
  chart.setOption({
    backgroundColor: "transparent",
    grid: { left: unit ? 56 : 48, right: 16, top: 28, bottom: 36 },
    legend: { top: 0, textStyle: { color: theme.axis, fontSize: 11 } },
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
      axisLabel: { color: theme.axis },
      splitLine: { lineStyle: { color: theme.grid } },
    },
    series: (series || []).map((row, idx) => ({
      name: row.name,
      type: "bar",
      data: row.values,
      itemStyle: {
        color: (p) => {
          if (!row.signed) return palette[idx % palette.length];
          const v = p.value;
          if (v == null || Number.isNaN(Number(v))) return theme.mutedLine;
          return Number(v) >= 0 ? theme.up : theme.down;
        },
      },
    })),
  });
  bindMacroChartZoom(chart);
}

export function companyFamilyChartsHtml(detail) {
  const rangeBtns = MACRO_RANGES.map((r) => (
    `<button type="button" data-range="${r}" class="${r === appState.macroSelectedRange ? "active" : ""}">${t(`range.${r}`)}</button>`
  )).join("");
  return `
    <section class="family-chart-block" id="${mid("fam-block-cash-flow")}" data-series="gap">
      <div class="wide-chart-head family-chart-head">
        <div class="range-pills macro-range">${rangeBtns}</div>
        <h3 class="split-title">${t("macro.charts.cashFlow")}</h3>
      </div>
      <div class="chart chart-focus-wide" id="${mid("fam-chart-cash-flow")}"></div>
    </section>
    <section class="family-chart-block" id="${mid("fam-block-net_share_issuance")}" data-series="net_share_issuance">
      <div class="wide-chart-head family-chart-head">
        <div class="range-pills macro-range">${rangeBtns}</div>
        <h3 class="split-title">${t("macro.indicators.net_share_issuance")}</h3>
      </div>
      <div class="chart chart-focus-wide" id="${mid("fam-chart-net-issuance")}"></div>
    </section>
    ${footnoteHtml(detail)}`;
}

export function capexCacheId(familyId) {
  return familyId === "six" ? "six" : `capex_${familyId}`;
}

export function paintCompanyCashCharts(detail) {
  const companyIssuanceTooltip = (theme, seriesOrder, unitByName, methods, source) => {
    const cfg = comboTooltip(theme, seriesOrder, unitByName);
    const inner = cfg.formatter;
    cfg.formatter = (params) => {
      let html = inner(params);
      const list = Array.isArray(params) ? params : [params];
      const idx = list[0]?.dataIndex;
      if (Array.isArray(methods)) {
        const method = methods[idx];
        if (method) html += `<br/>${t(`macro.issuanceMethod.${method}`)}`;
      } else if (source === "sec" || source === "yahoo") {
        html += `<br/>${source}`;
      }
      return html;
    };
    return cfg;
  };
  const charts = detail?.charts || [];
  const byIdMap = Object.fromEntries(charts.map((c) => [c.series_id, c]));
  const ocf = byIdMap.ocf;
  const capex = byIdMap.capex;
  const gap = byIdMap.gap;
  const issuance = byIdMap.net_share_issuance;
  const cash = alignMarketCharts([ocf, capex, gap]);
  const theme = marketComboTheme();
  const bn = unitLabel((ocf && ocf.unit) || "billions");
  const pct = unitLabel("percent");
  const ocfName = t("macro.indicators.ocf");
  const capexName = t("macro.indicators.capex");
  const gapName = t("macro.indicators.gap");
  paintMarketComboChart(byId("fam-chart-cash-flow"), {
    dates: cash.dates,
    leftUnit: bn,
    rangeKeyName: "macroSelectedRange",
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
  const issEl = byId("fam-chart-net-issuance");
  if (!issEl) return;
  const issDates = issuance?.dates || [];
  const issVals = issuance?.values || [];
  if (!issuance || issuance.missing || !issDates.length) {
    issEl.textContent = t("macro.missing");
    return;
  }
  const issName = t("macro.indicators.net_share_issuance");
  const yoyName = t("macro.charts.yoy");
  const yoy = yoyFromSeries(issDates, issVals, 4);
  const methods = Object.prototype.hasOwnProperty.call(issuance, "issuance_method")
    ? issuance.issuance_method
    : null;
  paintMarketComboChart(issEl, {
    dates: issDates,
    leftUnit: bn,
    rightUnit: pct,
    rangeKeyName: "macroSelectedRange",
    seriesOrder: [issName, yoyName],
    unitByName: { [issName]: bn, [yoyName]: pct },
    tooltip: companyIssuanceTooltip(
      theme,
      [issName, yoyName],
      { [issName]: bn, [yoyName]: pct },
      methods,
      issuance.source,
    ),
    series: [
      {
        name: issName,
        type: "bar",
        data: signedBarData(issVals, theme),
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
        name: yoyName,
        type: "line",
        yAxisIndex: 1,
        showSymbol: issDates.length < 40,
        data: yoy.values,
        lineStyle: { width: theme.lineWidthTertiary, color: theme.lineTertiary },
        itemStyle: { color: theme.lineTertiary },
        z: 3,
      },
    ],
  });
}

export function paintCapexCompareChart(detail) {
  const panel = detail?.capex_panel;
  const el = byId("fam-chart-capex-compare");
  if (!el) return;
  if (!panel || panel.kind !== "compare" || !(panel.years || []).length) {
    el.textContent = t("macro.missing");
    return;
  }
  const years = panel.years.map(String);
  const tickers = panel.tickers || CAPEX_TICKERS;
  const actualName = t("macro.charts.capexActual");
  const remainderName = t("macro.charts.capexRemainder");
  const forecastName = t("macro.charts.capexForecast");
  const border = chartTheme().chartBg;
  const series = [];
  tickers.forEach((ticker, idx) => {
    const segment = (name, values, base) => ({
      name,
      type: "bar",
      stack: "capex",
      data: (values || []).map((v) => capexStackPoint(v, ticker)),
      itemStyle: { color: capexShade(base, idx, tickers.length), borderColor: border, borderWidth: 1 },
    });
    series.push(segment(actualName, panel.actual?.[ticker], "#1d4ed8"));
    series.push(segment(remainderName, panel.remainder?.[ticker], "#b45309"));
    series.push(segment(forecastName, panel.forecast?.[ticker], "#0f766e"));
  });
  initCapexBarChart(el, years, series, {
    years,
    anchorYear: panel.current_year,
    legend: [actualName, remainderName, forecastName],
    tooltip: {
      trigger: "axis",
      confine: true,
      show: true,
      showContent: echartsTooltipsEnabled(),
      formatter: (params) => {
        const list = Array.isArray(params) ? params : [params];
        const axis = String(list[0]?.axisValueLabel || list[0]?.axisValue || "");
        const rows = list.filter((p) => p.data != null && p.data.value != null).map((p) => {
          const ticker = p.data.ticker || "";
          return `${p.marker} ${ticker} ${p.seriesName}&nbsp;&nbsp;<b>${fmtChartValue(p.data.value)}</b>`;
        });
        return `<div>${axis}</div>${rows.join("<br/>")}`;
      },
    },
  });
  const note = byId("fam-capex-compare-footnote");
  if (note) {
    const unit = unitLabel("billions");
    const bits = [];
    (panel.guide_notes || []).forEach((g) => {
      const params = {
        ticker: g.ticker,
        period: capexPeriodLabel(g.kind, g.period_year, g.period_quarter),
        range: capexRangeText(g, unit),
      };
      if (g.kind === "fiscal") bits.push(t("macro.footnotes.orclFyCompare", params));
      else if (g.kind === "quarter") bits.push(t("macro.footnotes.spcxQuarterGuide", params));
    });
    const gaps = Object.entries(panel.missing || {})
      .filter(([, list]) => (list || []).length)
      .map(([ticker, list]) => `${ticker} ${capexYearRanges(list.map(Number), String)}`);
    if (gaps.length) {
      bits.push(t("macro.footnotes.capexMissingActuals", { list: gaps.join("; ") }));
    }
    bits.push(t("macro.footnotes.capexStackOrder", { list: tickers.join(", ") }));
    if (panel.source_date) {
      bits.push(t("macro.footnotes.capexForecastSource", { date: panel.source_date }));
    }
    note.textContent = bits.join(" · ");
  }
}

export function paintCapexCompanyAnnualChart(detail) {
  const panel = detail?.capex_panel;
  const el = byId("fam-chart-capex-annual");
  if (!el) return;
  const periods = panel?.periods || [];
  if (!panel || panel.kind !== "company_annual" || !periods.length) {
    el.textContent = t("macro.missing");
    return;
  }
  const labels = periods.map((p) => capexPeriodLabel(p.period_kind, p.period_year));
  const years = periods.map((p) => String(p.period_year));
  const actualName = t("macro.charts.capexActual");
  const remainderName = t("macro.charts.capexRemainder");
  const forecastName = t("macro.charts.capexForecast");
  const yoyName = t("macro.charts.yoy");
  const hasForecast = periods.some((p) => p.forecast != null);
  const hasYoy = periods.some((p) => p.yoy_pct != null);
  const ticker = panel.ticker;
  const unit = unitLabel("billions");
  const pct = unitLabel("percent");
  const guide = panel.guide;
  const current = periods.find((p) => p.current);
  const quarterMark = guide && guide.kind === "quarter"
    ? t("macro.charts.capexQuarterGuideMark", {
      period: capexPeriodLabel("quarter", guide.period_year, guide.period_quarter),
      range: capexRangeText(guide, unit),
    })
    : "";
  const actualData = periods.map((p) => {
    const point = capexStackPoint(p.actual, ticker);
    if (point && p.current && quarterMark) {
      point.label = { show: true, position: "top", formatter: quarterMark, fontSize: 11 };
    }
    return point;
  });
  const series = [
    {
      name: actualName,
      type: "bar",
      stack: "capex",
      data: actualData,
      itemStyle: { color: "#1d4ed8" },
    },
    {
      name: remainderName,
      type: "bar",
      stack: "capex",
      data: periods.map((p) => capexStackPoint(p.remainder, ticker)),
      itemStyle: { color: "#b45309" },
    },
  ];
  const legend = [actualName, remainderName];
  const unitByName = { [actualName]: unit, [remainderName]: unit };
  if (hasForecast) {
    series.push({
      name: forecastName,
      type: "bar",
      stack: "capex",
      data: periods.map((p) => (p.forecast != null ? capexStackPoint(p.forecast, ticker) : null)),
      itemStyle: { color: "#0f766e" },
    });
    legend.push(forecastName);
    unitByName[forecastName] = unit;
  }
  if (hasYoy) {
    series.push({
      name: yoyName,
      type: "line",
      yAxisIndex: 1,
      connectNulls: false,
      showSymbol: periods.length < 40,
      data: periods.map((p) => (p.yoy_pct != null ? Number(p.yoy_pct) : null)),
      lineStyle: { width: 2, color: "#7c3aed" },
      itemStyle: { color: "#7c3aed" },
      z: 3,
    });
    legend.push(yoyName);
    unitByName[yoyName] = pct;
  }
  const seriesOrder = legend;
  initCapexBarChart(el, labels, series, {
    years,
    anchorYear: current ? current.period_year : years[years.length - 1],
    legend,
    rightUnit: hasYoy ? pct : "",
    tooltip: hasYoy ? comboTooltip(marketComboTheme(), seriesOrder, unitByName) : undefined,
  });
  const note = byId("fam-capex-annual-footnote");
  if (note) {
    const bits = [];
    if (guide) {
      const params = {
        period: capexPeriodLabel(guide.kind, guide.period_year, guide.period_quarter),
        low: capexNum(guide.low),
        high: capexNum(guide.high),
        mid: capexNum(guide.midpoint),
        basis: guide.basis || "",
        unit,
      };
      bits.push(guide.low != null && guide.high != null
        ? t("macro.footnotes.capexGuideRange", params)
        : t("macro.footnotes.capexGuidePoint", params));
      if (guide.kind === "quarter") {
        bits.push(t("macro.footnotes.spcxQuarterGuide", {
          ticker, period: params.period, range: capexRangeText(guide, unit),
        }));
      }
      if (guide.exceeded) bits.push(t("macro.footnotes.capexMidpointExceeded"));
    } else if (current) {
      bits.push(t("macro.footnotes.capexNoGuide"));
    }
    const gaps = panel.missing || [];
    if (gaps.length) {
      const kind = gaps[0].period_kind;
      const list = capexYearRanges(gaps.map((g) => Number(g.period_year)), (y) => capexPeriodLabel(kind, y));
      bits.push(t("macro.footnotes.capexMissingActuals", { list }));
    }
    if (hasForecast && panel.forecast_source_date) {
      bits.push(t("macro.footnotes.capexForecastSource", { date: panel.forecast_source_date }));
    }
    if (hasForecast && guide && guide.kind === "fiscal") {
      bits.push(t("macro.footnotes.capexForecastBasisSwitch"));
    }
    if (hasYoy) {
      bits.push(t("macro.footnotes.capexYoyNote"));
    }
    note.textContent = bits.join(" · ");
  }
}

function capexStackPoint(value, ticker) {
  if (value == null || Number.isNaN(Number(value))) return null;
  return { value: Number(value), ticker };
}

function capexPeriodLabel(kind, year, quarter) {
  if (kind === "fiscal") return t("macro.charts.capexFiscalYear", { year });
  if (kind === "quarter") return t("macro.charts.capexQuarter", { year, q: quarter });
  return t("macro.charts.capexCalendarYear", { year });
}

function capexNum(value) {
  if (value == null || Number.isNaN(Number(value))) return "—";
  return Number(value).toFixed(1).replace(/\.0$/, "");
}

function capexRangeText(guide, unit) {
  const body = guide.low != null && guide.high != null
    ? `${capexNum(guide.low)}–${capexNum(guide.high)}`
    : capexNum(guide.point ?? guide.midpoint);
  return unit ? `${body} ${unit}` : body;
}

function capexYearRanges(years, fmt) {
  const sorted = Array.from(new Set(years)).filter((y) => Number.isFinite(y)).sort((a, b) => a - b);
  const parts = [];
  let i = 0;
  while (i < sorted.length) {
    let j = i;
    while (j + 1 < sorted.length && sorted[j + 1] === sorted[j] + 1) j += 1;
    parts.push(j > i ? `${fmt(sorted[i])}–${fmt(sorted[j])}` : fmt(sorted[i]));
    i = j + 1;
  }
  return parts.join(", ");
}

function capexShade(hex, idx, count) {
  const mix = count > 1 ? (idx / (count - 1)) * 0.55 : 0;
  const rgb = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
  return `#${rgb.map((v) => Math.round(v + (255 - v) * mix).toString(16).padStart(2, "0")).join("")}`;
}

function capexRangeButtonsHtml() {
  return macroRangeButtonsHtml("capexSelectedRange");
}

function capexLeftYAxis(unit, theme) {
  return {
    type: "value",
    name: unit,
    nameLocation: "middle",
    nameGap: unit ? 42 : 28,
    nameTextStyle: { color: theme.axis, fontSize: 11, align: "center" },
    axisLabel: { color: theme.axis },
    splitLine: { lineStyle: { color: theme.grid } },
  };
}

function initCapexBarChart(el, categories, series, extra = {}) {
  if (!el || typeof echarts === "undefined") return;
  el.textContent = "";
  if (!categories.length) {
    el.textContent = t("macro.missing");
    return;
  }
  const theme = chartTheme();
  const unit = extra.unit || unitLabel("billions");
  const rightUnit = extra.rightUnit || "";
  const years = extra.years || categories;
  const windowFor = (rangeKey) => capexAnnualZoomWindow(years, rangeKey, extra.anchorYear);
  const initial = windowFor(appState.capexSelectedRange);
  const zoom = {
    ...detailInsideDataZoom(0)[0],
    minValueSpan: 0,
    startValue: initial.startValue,
    endValue: initial.endValue,
  };
  delete zoom.start;
  delete zoom.end;
  const chart = echarts.init(el);
  appState.charts.push(chart);
  chart.setOption({
    backgroundColor: "transparent",
    legend: {
      top: 0,
      left: "center",
      data: extra.legend || [],
      textStyle: { color: theme.text, fontSize: 11 },
      inactiveColor: theme.muted,
    },
    grid: { left: unit ? 56 : 48, right: rightUnit ? 56 : 16, top: 36, bottom: 36 },
    tooltip: extra.tooltip || {
      trigger: "axis",
      confine: true,
      show: true,
      showContent: echartsTooltipsEnabled(),
      valueFormatter: fmtChartValue,
    },
    dataZoom: [zoom],
    xAxis: {
      type: "category",
      data: categories,
      axisLabel: { color: theme.axis },
      axisLine: { lineStyle: { color: theme.axis } },
    },
    yAxis: rightUnit
      ? [
        capexLeftYAxis(unit, theme),
        {
          type: "value",
          name: rightUnit,
          nameLocation: "middle",
          nameGap: 42,
          nameTextStyle: { color: theme.axis, fontSize: 11 },
          scale: true,
          axisLabel: { color: theme.axis },
          splitLine: { show: false },
          axisLine: { show: false },
        },
      ]
      : capexLeftYAxis(unit, theme),
    series,
  });
  capexZoomers.set(chart, (rangeKey) => {
    const w = windowFor(rangeKey);
    chart.dispatchAction({ type: "dataZoom", startValue: w.startValue, endValue: w.endValue });
  });
  bindMacroChartZoom(chart, "capexSelectedRange");
}

function paintCapexCompanyCashCombo(detail) {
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
  paintMarketComboChart(byId("fam-chart-cash-flow"), {
    dates: cash.dates,
    leftUnit: bn,
    rangeKeyName: "capexSelectedRange",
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

function capexCompareChartsHtml() {
  const rangeBtns = capexRangeButtonsHtml();
  return `
    <section class="family-chart-block" id="${mid("fam-block-capex-compare")}" data-series="capex">
      <div class="wide-chart-head family-chart-head">
        <div class="range-pills macro-range">${rangeBtns}</div>
        <h3 class="split-title">${t("macro.charts.capexCompare")}</h3>
      </div>
      <div class="chart chart-focus-wide" id="${mid("fam-chart-capex-compare")}"></div>
      <p class="footnote macro-footnote" id="${mid("fam-capex-compare-footnote")}"></p>
    </section>`;
}

function capexCompanyChartsHtml(detail) {
  const rangeBtns = capexRangeButtonsHtml();
  return `
    <section class="family-chart-block" id="${mid("fam-block-cash-flow")}" data-series="gap">
      <div class="wide-chart-head family-chart-head">
        <div class="range-pills macro-range">${rangeBtns}</div>
        <h3 class="split-title">${t("macro.charts.cashFlow")}</h3>
      </div>
      <div class="chart chart-focus-wide" id="${mid("fam-chart-cash-flow")}"></div>
    </section>
    <section class="family-chart-block" id="${mid("fam-block-capex-annual")}" data-series="capex">
      <div class="wide-chart-head family-chart-head">
        <div class="range-pills macro-range">${rangeBtns}</div>
        <h3 class="split-title">${t("macro.charts.capexAnnual")}</h3>
      </div>
      <div class="chart chart-focus-wide" id="${mid("fam-chart-capex-annual")}"></div>
      <p class="footnote macro-footnote" id="${mid("fam-capex-annual-footnote")}"></p>
    </section>
    ${footnoteHtml(detail)}`;
}

export function familyChartsHtml(chartRows, opts = {}) {
  const rangeBtns = MACRO_RANGES.map((r) => (
    `<button type="button" data-range="${r}" class="${r === appState.macroSelectedRange ? "active" : ""}">${t(`range.${r}`)}</button>`
  )).join("");
  if (opts.combo && opts.familyId) {
    const familyId = opts.familyId;
    return `<section class="family-chart-block" id="${mid(`fam-block-${familyId}`)}" data-family="${familyId}" data-combo="1">
      <div class="wide-chart-head family-chart-head">
        <div class="range-pills macro-range">${rangeBtns}</div>
        <h3 class="split-title">${familyLabel(familyId)}</h3>
      </div>
      <div class="chart chart-focus-wide" id="${mid("fam-chart-combo")}"></div>
    </section>`;
  }
  return (chartRows || []).map((c, idx) => {
    const unit = unitLabel(c.unit);
    const title = `${chartRoleLabel(c.role)} · ${t(`macro.indicators.${c.series_id}`)}${unit ? ` (${unit})` : ""}`;
    return `<section class="family-chart-block" id="${mid(`fam-block-${c.series_id}`)}" data-series="${c.series_id}">
      <div class="wide-chart-head family-chart-head">
        <div class="range-pills macro-range">${rangeBtns}</div>
        <h3 class="split-title">${title}</h3>
      </div>
      <div class="chart chart-focus-wide" id="${mid(`fam-chart-${idx}`)}" data-unit="${unit || ""}"></div>
    </section>`;
  }).join("");
}

export function renderMacroTable(tab, familyId = null, options = {}) {
  if (options.dispose !== false) disposeCharts();
  const app = options.root || document.getElementById("app");
  if (!appState.macroSummaryCache) {
    app.innerHTML = `<p class="muted">${t("macro.empty")}</p>`;
    return;
  }
  const families = macroFamilies(tab);
  if (!families.length) {
    app.innerHTML = `<p class="muted">${t("macro.empty")}</p>`;
    return;
  }
  if (familyId && families.some((f) => f.id === familyId)) {
    appState.macroFocusId = familyId;
  }
  if (tab === "labor" || tab === "growth") {
    const fam = families.find((f) => f.id === appState.macroFocusId) || families[0];
    renderMacroStackTab(tab, fam, options);
    return;
  }
  if (!appState.macroFocusId || !families.some((f) => f.id === appState.macroFocusId)) {
    appState.macroFocusId = (families.find((f) => !f.missing) || families[0]).id;
  }
  const summaryRows = macroSummaryRows(tab);
  const knownSeries = summaryRows
    ? summaryRows.map((r) => r.series_id || r.id)
    : families.map((f) => f.primary_series_id || f.id);
  if (appState.macroScrollSeries && !knownSeries.includes(appState.macroScrollSeries)) {
    appState.macroScrollSeries = null;
    appState.macroPendingScroll = false;
  }
  app.innerHTML = `
    <section class="board-panel macro-panel">
      <div class="wide-charts">
        <div class="wide-chart-panel">
          <div id="${mid("family-chart-list")}" class="family-chart-list">${t("macro.loading")}</div>
        </div>
      </div>
    </section>`;
  if (!options.deferPaint) loadAndPaintMacroFamily(appState.macroFocusId, tab);
  syncStickyOffsets();
  scrollActiveSubtabIntoView();
}

export async function renderMacroStackTab(tab, familyRow, options = {}) {
  const app = options.root || document.getElementById("app");
  const familyId = familyRow.id;
  appState.macroFocusId = familyId;
  let detail = appState.macroFamilyCache[familyId];
  if (!detail) {
    app.innerHTML = `<p class="muted">${t("macro.loading")}</p>`;
    try {
      detail = await api(`/api/macro/families/${familyId}`);
      appState.macroFamilyCache[familyId] = detail;
    } catch (err) {
      console.error(err);
      app.innerHTML = `<p class="muted">${t("macro.empty")}</p>`;
      return;
    }
  }
  const tableCharts = detail.charts || [];
  if (appState.macroScrollSeries && !tableCharts.some((c) => c.series_id === appState.macroScrollSeries)) {
    appState.macroScrollSeries = null;
    appState.macroPendingScroll = false;
  }
  app.innerHTML = `
    <section class="board-panel macro-panel">
      <div class="wide-charts">
        <div class="wide-chart-panel">
          <div id="${mid("family-chart-list")}" class="family-chart-list">${familyChartsHtml(tableCharts)}</div>
        </div>
      </div>
    </section>`;
  bindMacroRangePills(tab, familyId);
  tableCharts.forEach((c, idx) => {
    const el = byId(`fam-chart-${idx}`);
    if (!el) return;
    if (c.missing || !c.dates || !c.dates.length) {
      el.textContent = t("macro.missing");
      return;
    }
    paintLineChart(el, c.dates, c.values, { unit: unitLabel(c.unit) });
  });
  requestAnimationFrame(() => {
    appState.charts.forEach((c) => {
      try { c.resize(); } catch (_) { /* ignore disposed */ }
    });
  });
  if (appState.macroScrollSeries) {
    const block = byId(`fam-block-${appState.macroScrollSeries}`);
    if (block) {
      block.classList.add("highlight");
      setTimeout(() => scrollMacroChartIntoView(block), 50);
    }
  }
  syncStickyOffsets();
}

/** Which appState key a macro range pill row drives (each page keeps its own window). */
export function macroRangeKeyName(tab, familyId = null) {
  if (tab === "capex") return "capexSelectedRange";
  if (tab === "supply" && familyId === "market") return "supplyMarketSelectedRange";
  return "macroSelectedRange";
}

function macroRangeButtonsHtml(rangeKeyName) {
  const selected = appState[rangeKeyName];
  return MACRO_RANGES.map((r) => (
    `<button type="button" data-range="${r}" class="${r === selected ? "active" : ""}">${t(`range.${r}`)}</button>`
  )).join("");
}

export function bindMacroRangePills(tab, familyId = null) {
  const rangeKeyName = macroRangeKeyName(tab, familyId);
  document.querySelectorAll(".macro-range button").forEach((btn) => {
    btn.onclick = () => {
      appState[rangeKeyName] = btn.dataset.range;
      saveSessionUi();
      document.querySelectorAll(".macro-range button").forEach((el) => {
        el.classList.toggle("active", el.dataset.range === appState[rangeKeyName]);
      });
      const charts = (appState.charts || []).filter((c) => c && !c.isDisposed?.());
      if (charts.length) {
        charts.forEach((c) => zoomMacroChart(c, appState[rangeKeyName]));
        return;
      }
      rerenderMacroView(tab, routeFamilyForTab(tab));
    };
  });
}

export async function loadAndPaintMacroFamily(familyId, tab = null) {
  const list = byId("family-chart-list");
  if (!list) return;
  const route = parseHash();
  const resolvedTab = tab || route.tab || "rates";
  const cacheId = resolvedTab === "capex" ? capexCacheId(familyId) : familyId;
  try {
    if (!appState.macroFamilyCache[cacheId]) {
      list.textContent = t("macro.loading");
      appState.macroFamilyCache[cacheId] = await api(`/api/macro/families/${cacheId}`);
    }
  } catch (err) {
    console.error(err);
    if (list.isConnected) {
      list.textContent = t("macro.missing");
    }
    return;
  }
  if (!list.isConnected) return;
  const d = appState.macroFamilyCache[cacheId];
  const chartRows = d.charts || [];
  const capexPanel = d.capex_panel;
  if (!chartRows.length && !(resolvedTab === "capex" && capexPanel)) {
    list.textContent = t("macro.missing");
    return;
  }
  const useCombo = !!d.combo_chart && !!resolveComboSlots(chartRows).diff;
  const company = isCompanyFamily(familyId);
  const isMarket = familyId === "market";
  const isCapex = resolvedTab === "capex";
  if (isCapex && (familyId === "six" || capexPanel?.kind === "compare")) {
    list.innerHTML = capexCompareChartsHtml();
    bindMacroRangePills(resolvedTab, familyId);
    paintCapexCompareChart(d);
    highlightMacroSeriesBlock(appState.macroPendingScroll);
    appState.macroPendingScroll = false;
    return;
  }
  if (isCapex && company) {
    list.innerHTML = capexCompanyChartsHtml(d);
    bindMacroRangePills(resolvedTab, familyId);
    paintCapexCompanyCashCombo(d);
    paintCapexCompanyAnnualChart(d);
    highlightMacroSeriesBlock(appState.macroPendingScroll);
    appState.macroPendingScroll = false;
    return;
  }
  if (company) {
    list.innerHTML = companyFamilyChartsHtml(d);
  } else if (isMarket) {
    list.innerHTML = marketFamilyChartsHtml(d);
  } else {
    list.innerHTML = familyChartsHtml(chartRows, useCombo ? { combo: true, familyId } : {}) + footnoteHtml(d);
  }
  bindMacroRangePills(resolvedTab, familyId);
  if (company) {
    paintCompanyCashCharts(d);
  } else if (isMarket) {
    paintMarketFamilyCharts(d);
  } else if (useCombo) {
    const el = byId("fam-chart-combo");
    if (el) paintRatesComboChart(el, chartRows, familyId);
  } else {
    chartRows.forEach((c, idx) => {
      const el = byId(`fam-chart-${idx}`);
      if (!el) return;
      if (c.missing || !c.dates || !c.dates.length) {
        el.textContent = t("macro.missing");
        return;
      }
      paintLineChart(el, c.dates, c.values, { unit: unitLabel(c.unit) });
    });
  }
  highlightMacroSeriesBlock(appState.macroPendingScroll);
  appState.macroPendingScroll = false;
}

function marketComboTheme() {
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

function marketChartById(charts, seriesId) {
  return (charts || []).find((c) => c && c.series_id === seriesId) || null;
}

function alignMarketCharts(rows) {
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

function signedBarData(values, theme) {
  return (values || []).map((v) => {
    if (v == null || Number.isNaN(Number(v))) return null;
    const n = Number(v);
    return {
      value: n,
      itemStyle: { color: n >= 0 ? theme.up : theme.down },
    };
  });
}

function paintMarketComboChart(el, spec) {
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

function yoySeriesName(seriesId) {
  return t("macro.charts.yoyOf", { name: indicatorLabel(seriesId) });
}

function marketFamilyChartsHtml(detail) {
  const rangeBtns = macroRangeButtonsHtml("supplyMarketSelectedRange");
  const block = (id, title) => `<section class="family-chart-block" id="${mid(`fam-block-${id}`)}" data-series="${id}">
      <div class="wide-chart-head family-chart-head">
        <div class="range-pills macro-range">${rangeBtns}</div>
        <h3 class="split-title">${title}</h3>
      </div>
      <div class="chart chart-focus-wide" id="${mid(`fam-chart-${id}`)}"></div>
    </section>`;
  return [
    block("issuance", t("macro.charts.issuanceCombo")),
    block("buyback-ma", t("macro.charts.buybackMaCombo")),
    block("ipo", t("macro.charts.eq_ipo")),
    block("seo", t("macro.charts.eq_seo")),
    footnoteHtml(detail),
  ].join("");
}

function paintMarketFamilyCharts(detail) {
  const charts = detail?.charts || [];
  const theme = marketComboTheme();
  const bn = unitLabel("billions");
  const pct = unitLabel("percent");
  const gross = marketChartById(charts, "eq_gross");
  const retire = marketChartById(charts, "eq_retire_gross");
  const net = marketChartById(charts, "eq_net");
  const buyback = marketChartById(charts, "eq_buyback");
  const ma = marketChartById(charts, "eq_ma");
  const ipo = marketChartById(charts, "eq_ipo");
  const seo = marketChartById(charts, "eq_seo");

  const issuance = alignMarketCharts([gross, retire, net]);
  const grossName = indicatorLabel("eq_gross");
  const retireName = indicatorLabel("eq_retire_gross");
  const netName = indicatorLabel("eq_net");
  paintMarketComboChart(byId("fam-chart-issuance"), {
    dates: issuance.dates,
    leftUnit: bn,
    rangeKeyName: "supplyMarketSelectedRange",
    seriesOrder: [grossName, retireName, netName],
    unitByName: { [grossName]: bn, [retireName]: bn, [netName]: bn },
    series: [
      {
        name: netName,
        type: "bar",
        data: signedBarData(issuance.valuesFor(net), theme),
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
        name: retireName,
        type: "line",
        showSymbol: issuance.dates.length < 40,
        data: issuance.valuesFor(retire),
        lineStyle: { width: theme.lineWidthSecondary, color: theme.lineSecondary },
        itemStyle: { color: theme.lineSecondary },
        z: 3,
      },
      {
        name: grossName,
        type: "line",
        showSymbol: issuance.dates.length < 40,
        data: issuance.valuesFor(gross),
        lineStyle: { width: theme.lineWidthPrimary, color: theme.linePrimary },
        itemStyle: { color: theme.linePrimary },
        z: 4,
      },
    ],
  });

  const buy = alignMarketCharts([buyback, ma]);
  const buyName = indicatorLabel("eq_buyback");
  const maName = indicatorLabel("eq_ma");
  const buyYoyName = yoySeriesName("eq_buyback");
  const maYoyName = yoySeriesName("eq_ma");
  const buyVals = buy.valuesFor(buyback);
  const maVals = buy.valuesFor(ma);
  const buyYoy = yoyFromSeries(buy.dates, buyVals, 4);
  const maYoy = yoyFromSeries(buy.dates, maVals, 4);
  paintMarketComboChart(byId("fam-chart-buyback-ma"), {
    dates: buy.dates,
    leftUnit: bn,
    rangeKeyName: "supplyMarketSelectedRange",
    rightUnit: pct,
    seriesOrder: [buyName, maName, buyYoyName, maYoyName],
    unitByName: {
      [buyName]: bn,
      [maName]: bn,
      [buyYoyName]: pct,
      [maYoyName]: pct,
    },
    series: [
      {
        name: buyName,
        type: "bar",
        data: buyVals,
        itemStyle: { color: theme.linePrimary },
        z: 1,
      },
      {
        name: maName,
        type: "bar",
        data: maVals,
        itemStyle: { color: theme.lineSecondary },
        z: 1,
      },
      {
        name: buyYoyName,
        type: "line",
        yAxisIndex: 1,
        showSymbol: buy.dates.length < 40,
        data: buyYoy.values,
        lineStyle: { width: theme.lineWidthPrimary, color: theme.linePrimary },
        itemStyle: { color: theme.linePrimary },
        z: 3,
      },
      {
        name: maYoyName,
        type: "line",
        yAxisIndex: 1,
        showSymbol: buy.dates.length < 40,
        data: maYoy.values,
        lineStyle: { width: theme.lineWidthSecondary, color: theme.lineSecondary },
        itemStyle: { color: theme.lineSecondary },
        z: 3,
      },
    ],
  });

  const paintFlow = (elId, row, lag) => {
    const name = indicatorLabel(row?.series_id || "");
    const yoyName = t("macro.charts.yoy");
    const dates = row?.dates || [];
    const values = row?.values || [];
    const yoy = yoyFromSeries(dates, values, lag);
    paintMarketComboChart(byId(elId), {
      dates,
      leftUnit: bn,
      rangeKeyName: "supplyMarketSelectedRange",
      rightUnit: pct,
      seriesOrder: [name, yoyName],
      unitByName: { [name]: bn, [yoyName]: pct },
      series: [
        {
          name,
          type: "bar",
          data: values,
          itemStyle: { color: theme.linePrimary },
          z: 1,
        },
        {
          name: yoyName,
          type: "line",
          yAxisIndex: 1,
          showSymbol: dates.length < 40,
          data: yoy.values,
          lineStyle: { width: theme.lineWidthSecondary, color: theme.lineSecondary },
          itemStyle: { color: theme.lineSecondary },
          z: 3,
        },
      ],
    });
  };
  paintFlow("fam-chart-ipo", ipo, 12);
  paintFlow("fam-chart-seo", seo, 12);
}

function routeFamilyForTab(tab) {
  const route = parseHash();
  if (route.tab === tab && route.family) return route.family;
  return defaultStackFamily(tab, route);
}

export function highlightMacroSeriesBlock(shouldScroll) {
  if (!appState.macroScrollSeries) return;
  const comboRoot = stackPaintTab
    ? document.getElementById(`macro-section-${stackPaintTab}`)
    : document;
  const comboBlock = comboRoot && comboRoot.querySelector(".family-chart-block[data-combo=\"1\"]");
  if (comboBlock) {
    document.querySelectorAll(".family-chart-block").forEach((b) => b.classList.remove("highlight"));
    comboBlock.classList.add("highlight");
    if (shouldScroll) {
      setTimeout(() => scrollMacroChartIntoView(comboBlock), 50);
      emphasizeComboSeries(appState.macroScrollSeries);
    }
    return;
  }
  const marketBlock = MARKET_SERIES_BLOCK[appState.macroScrollSeries];
  const scrollId = marketBlock
    || ((appState.macroScrollSeries === "ocf"
      || appState.macroScrollSeries === "capex"
      || appState.macroScrollSeries === "gap")
      ? "cash-flow"
      : appState.macroScrollSeries);
  const block = byId(`fam-block-${scrollId}`) || byId(`fam-block-${appState.macroScrollSeries}`);
  if (!block) return;
  document.querySelectorAll(".family-chart-block").forEach((b) => b.classList.remove("highlight"));
  block.classList.add("highlight");
  if (shouldScroll) {
    setTimeout(() => scrollMacroChartIntoView(block), 50);
  }
}

export function paintMacroOverviewChart(rows, onSelect, labelFn) {
  const el = byId("macro-overview-chart");
  if (!el || typeof echarts === "undefined") return;
  const panel = el.closest(".split-panel");
  const theme = chartTheme();
  const usable = rows.filter((r) => !r.missing && r.latest != null);
  const labels = usable.map((r) => labelFn(r));
  const values = usable.map((r) => Number(r.latest));
  const axisBounds = overviewBarAxisBounds(values);
  const chart = echarts.init(el);
  appState.charts.push(chart);
  chart.setOption({
    backgroundColor: "transparent",
    grid: { left: 8, right: 56, top: 12, bottom: 4, containLabel: true },
    tooltip: overviewBarTooltip(),
    xAxis: {
      type: "value",
      min: axisBounds.min,
      max: axisBounds.max,
      axisLabel: { color: theme.axis, fontSize: 10 },
      splitLine: { lineStyle: { color: theme.grid } },
    },
    yAxis: {
      type: "category",
      data: labels,
      inverse: true,
      axisLabel: {
        color: theme.axis,
        width: 118,
        overflow: "truncate",
        interval: 0,
        fontSize: 10,
      },
      axisTick: { show: false },
    },
    series: [{
      type: "bar",
      data: values,
      barMaxWidth: 12,
      itemStyle: {
        color: (p) => {
          const row = usable[p.dataIndex];
          const activeKey = appState.macroScrollSeries || appState.macroFocusId;
          const isActive = row && (row.id === activeKey || row.series_id === activeKey);
          return isActive ? theme.lineSecondary : theme.linePrimary;
        },
        borderRadius: (p) => barRadiusForValue(p.value),
      },
      label: overviewBarSeriesLabel(theme),
    }],
  });
  chart.on("click", (params) => {
    const row = usable[params.dataIndex];
    if (row && onSelect) onSelect(row.id);
  });
  syncSplitOverviewCharts(panel);
}

export function paintMacroLaborOverview(rows, onSelect, labelFn) {
  const thousandsIds = new Set(["nfp_change", "claims"]);
  const pctIds = new Set(["unemployment"]);
  const thousandsEl = document.getElementById(mid("macro-overview-thousands"));
  const panel = thousandsEl ? thousandsEl.closest(".split-panel") : null;
  const paintPane = (elId, subset) => {
    const el = document.getElementById(elId);
    if (!el || typeof echarts === "undefined") return;
    const theme = chartTheme();
    const usable = subset.filter((r) => !r.missing && r.latest != null);
    const labels = usable.map((r) => labelFn(r));
    const values = usable.map((r) => Number(r.latest));
    const chart = echarts.init(el);
    appState.charts.push(chart);
    chart.setOption({
      backgroundColor: "transparent",
      grid: { left: 6, right: 20, top: 10, bottom: 2, containLabel: true },
      tooltip: overviewBarTooltip(),
      xAxis: {
        type: "value",
        axisLabel: { color: theme.axis, fontSize: 10 },
        splitLine: { lineStyle: { color: theme.grid } },
      },
      yAxis: {
        type: "category",
        data: labels,
        inverse: true,
        axisLabel: {
          color: theme.axis,
          width: 88,
          overflow: "truncate",
          interval: 0,
          fontSize: 10,
        },
        axisTick: { show: false },
      },
      series: [{
        type: "bar",
        data: values,
        barMaxWidth: 12,
        itemStyle: {
          color: theme.linePrimary,
          borderRadius: (p) => barRadiusForValue(p.value),
        },
      }],
    });
    chart.on("click", (params) => {
      const row = usable[params.dataIndex];
      if (row && onSelect) onSelect(row.id);
    });
  };
  paintPane(
    mid("macro-overview-thousands"),
    rows.filter((r) => thousandsIds.has(r.id)),
  );
  paintPane(
    mid("macro-overview-pct"),
    rows.filter((r) => pctIds.has(r.id)),
  );
  syncSplitOverviewCharts(panel);
}

function rerenderMacroView(tab, familyId) {
  const route = parseHash();
  if (route.view === "macro") {
    renderMacroFamilyPanel(route);
    return;
  }
  renderMacroTable(tab, familyId);
}

export async function renderMacroFamilyPanel(route = parseHash()) {
  disposeCharts();
  const app = document.getElementById("app");
  if (!app) return;
  stackPaintTab = "";
  const tab = route.tab;
  const family = route.family;
  if (!tab || !family) {
    app.innerHTML = `<p class="muted">${t("macro.empty")}</p>`;
    return;
  }
  appState.macroFocusId = family;
  if (tab === "cn") {
    await renderCnMacro(app, family);
    return;
  }
  if (!appState.macroSummaryCache) {
    app.innerHTML = `<p class="muted">${t("macro.empty")}</p>`;
    return;
  }
  if (tab === "labor" && (family === "labor" || family === "growth")) {
    const cacheTab = family;
    const fam = macroFamilies(cacheTab).find((f) => f.id === family) || { id: family };
    await renderMacroStackTab(cacheTab, fam);
    return;
  }
  renderMacroTable(tab, family, { dispose: false });
}

export async function renderMacroStack(route = parseHash()) {
  disposeCharts();
  const app = document.getElementById("app");
  if (!app) return;
  if (!appState.macroSummaryCache) {
    app.innerHTML = `<p class="muted">${t("macro.empty")}</p>`;
    return;
  }
  app.innerHTML = MACRO_TABS.map((tab) => (
    `<section class="macro-stack-section" id="macro-section-${tab}" data-macro-tab="${tab}"></section>`
  )).join("");
  for (const tab of MACRO_TABS) {
    const section = document.getElementById(`macro-section-${tab}`);
    stackPaintTab = tab;
    if (tab === "cn") {
      await renderCnMacro(section);
      continue;
    }
    const familyId = defaultStackFamily(tab, route);
    if (familyId) appState.macroFocusId = familyId;
    if (tab === "labor" || tab === "growth") {
      const fam = macroFamilies(tab).find((f) => f.id === familyId) || macroFamilies(tab)[0];
      if (fam) await renderMacroStackTab(tab, fam, { root: section });
      continue;
    }
    renderMacroTable(tab, familyId, { root: section, dispose: false, deferPaint: true });
    await loadAndPaintMacroFamily(familyId, tab);
  }
  const scrollTab = route.stackRoot ? "rates" : (route.tab || "rates");
  const target = document.getElementById(`macro-section-${scrollTab}`);
  stackPaintTab = "";
  if (target) target.scrollIntoView({ block: "start" });
  else window.scrollTo(0, 0);
  syncStickyOffsets();
  scrollActiveSubtabIntoView();
}
