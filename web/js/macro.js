/** Macro family panel router, loader, and rates/inflation/labor/growth painters. */
import {
  FAMILY_TAB, LEGACY_TO_FAMILY, appState, saveSessionUi,
} from "./state.js";
import { renderCnMacro } from "./cnMacro.js";
import {
  t, api, syncStickyOffsets, scrollMacroChartIntoView,
  scrollActiveSubtabIntoView, parseHash,
} from "./core.js";
import { disposeCharts, chartTheme, detailInsideDataZoom } from "./charts.js";
import {
  familyLabel, indicatorLabel, chartRoleLabel, unitLabel, footnoteHtml,
  macroChartBlockHtml, calendarWindowPercent, zoomMacroChart, bindMacroChartZoom,
  comboTooltip, paintLineChart,
} from "./macroChartKit.js";
import {
  MARKET_SERIES_BLOCK, isCompanyFamily, companyFamilyChartsHtml,
  paintCompanyCashCharts, marketFamilyChartsHtml, paintMarketFamilyCharts,
} from "./macroSupply.js";
import {
  capexCacheId, capexCompareChartsHtml, capexCompanyChartsHtml,
  paintCapexCompareChart, paintCapexCompanyAnnualChart, paintCapexCompanyCashCombo,
} from "./macroCapex.js";

const echarts = window.echarts;

export { familyLabel };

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

export function alignMacroComboSeries(slots) {
  const parts = [slots.long, slots.short, slots.diff].filter(Boolean);
  const sliced = parts.map((c) => ({ chart: c, dates: c.dates || [], values: c.values || [] }));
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

export function paintRatesComboChart(el, chartRows) {
  if (!el || typeof echarts === "undefined") return null;
  el.textContent = "";
  const slots = resolveComboSlots(chartRows);
  if (!slots.long && !slots.short && !slots.diff) {
    el.textContent = t("macro.missing");
    return null;
  }
  const aligned = alignMacroComboSeries(slots);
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

export function familyChartsHtml(chartRows, opts = {}) {
  if (opts.combo && opts.familyId) {
    const familyId = opts.familyId;
    return macroChartBlockHtml({
      blockId: `fam-block-${familyId}`,
      chartId: "fam-chart-combo",
      title: familyLabel(familyId),
      dataAttrs: `data-family="${familyId}" data-combo="1"`,
    });
  }
  return (chartRows || []).map((c, idx) => {
    const unit = unitLabel(c.unit);
    const title = `${chartRoleLabel(c.role)} · ${t(`macro.indicators.${c.series_id}`)}${unit ? ` (${unit})` : ""}`;
    return macroChartBlockHtml({
      blockId: `fam-block-${c.series_id}`,
      chartId: `fam-chart-${idx}`,
      title,
      dataAttrs: `data-series="${c.series_id}"`,
      chartAttrs: `data-unit="${unit || ""}"`,
    });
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
          <div id="family-chart-list" class="family-chart-list">${t("macro.loading")}</div>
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
          <div id="family-chart-list" class="family-chart-list">${familyChartsHtml(tableCharts)}</div>
        </div>
      </div>
    </section>`;
  bindMacroRangePills(tab, familyId);
  tableCharts.forEach((c, idx) => {
    const el = document.getElementById(`fam-chart-${idx}`);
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
    const block = document.getElementById(`fam-block-${appState.macroScrollSeries}`);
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
  const list = document.getElementById("family-chart-list");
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
    const el = document.getElementById("fam-chart-combo");
    if (el) paintRatesComboChart(el, chartRows);
  } else {
    chartRows.forEach((c, idx) => {
      const el = document.getElementById(`fam-chart-${idx}`);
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

function routeFamilyForTab(tab) {
  const route = parseHash();
  if (route.tab === tab && route.family) return route.family;
  const fams = macroFamilies(tab);
  return (fams.find((f) => !f.missing) || fams[0])?.id || null;
}

export function highlightMacroSeriesBlock(shouldScroll) {
  if (!appState.macroScrollSeries) return;
  const comboBlock = document.querySelector(".family-chart-block[data-combo=\"1\"]");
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
  const block = document.getElementById(`fam-block-${scrollId}`) || document.getElementById(`fam-block-${appState.macroScrollSeries}`);
  if (!block) return;
  document.querySelectorAll(".family-chart-block").forEach((b) => b.classList.remove("highlight"));
  block.classList.add("highlight");
  if (shouldScroll) {
    setTimeout(() => scrollMacroChartIntoView(block), 50);
  }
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
