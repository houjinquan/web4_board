/** Macro tabs: rates / inflation / labor / growth. */
import {
  MACRO_RANGES, RANGE_MONTHS, FAMILY_TAB, LEGACY_TO_FAMILY, appState, hub, saveSessionUi,
} from "./state.js";
import {
  t, api, signedClass, canSeeTooltips, subtabEqualHtml, syncStickyOffsets,
  scrollMacroChartIntoView, scrollActiveSubtabIntoView,
  currentTheme, macroTabRefreshBtn, parseHash,
} from "./core.js";
import {
  disposeCharts, chartTheme, fmtChartValue, tooltipCommon, tooltipSeriesValue,
  overviewBarTooltip, barRadiusForValue, overviewBarAxisBounds,
  overviewBarSeriesLabel, syncSplitOverviewCharts, detailInsideDataZoom,
} from "./charts.js";

const echarts = window.echarts;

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

export function bindMacroTabRefresh(tab) {
  document.querySelector(".tab-refresh")?.addEventListener("click", () => {
    hub.startMacroRefresh(tab, { quietBanner: true });
  });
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
    location.replace("#/macro/rates");
    return;
  }
  appState.macroFocusId = resolved.familyId;
  if (resolved.tab === "labor" || resolved.tab === "growth" || resolved.tab === "rates") {
    appState.macroScrollSeries = resolved.seriesId;
    appState.macroPendingScroll = true;
  }
  location.replace(`#/macro/${resolved.tab}`);
}

export function fmtMacroNum(v, unit) {
  if (v == null || Number.isNaN(Number(v))) return "—";
  const n = Number(v);
  if (unit === "thousands") return n.toFixed(0);
  if (unit === "index") return n.toFixed(1);
  if (unit === "trillions") return n.toFixed(2);
  return n.toFixed(2);
}

export function sliceMacroByRange(dates, values, rangeKey) {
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

function zoomMacroChart(chart, rangeKey) {
  if (!chart || chart.isDisposed?.()) return;
  const x = chart.getOption?.()?.xAxis?.[0];
  const dates = x && x.type === "category" ? x.data : null;
  if (!Array.isArray(dates) || !dates.length || !/^\d{4}-\d{2}-\d{2}/.test(String(dates[0]))) return;
  const z = calendarWindowPercent(dates, rangeKey);
  chart.dispatchAction({ type: "dataZoom", start: z.start, end: z.end });
}

function bindMacroChartZoom(chart) {
  const zr = chart.getZr();
  zr.off("dblclick");
  zr.on("dblclick", () => zoomMacroChart(chart, appState.macroSelectedRange));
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
    tooltip: canSeeTooltips()
      ? { trigger: "axis", confine: true, valueFormatter: fmtChartValue }
      : { show: false },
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

export function familyChartsHtml(chartRows, opts = {}) {
  const rangeBtns = MACRO_RANGES.map((r) => (
    `<button type="button" data-range="${r}" class="${r === appState.macroSelectedRange ? "active" : ""}">${t(`range.${r}`)}</button>`
  )).join("");
  if (opts.combo && opts.familyId) {
    const familyId = opts.familyId;
    return `<section class="family-chart-block" id="fam-block-${familyId}" data-family="${familyId}" data-combo="1">
      <div class="wide-chart-head family-chart-head">
        <div class="range-pills macro-range">${rangeBtns}</div>
        <h3 class="split-title">${familyLabel(familyId)}</h3>
      </div>
      <div class="chart chart-focus-wide" id="fam-chart-combo"></div>
    </section>`;
  }
  return (chartRows || []).map((c, idx) => {
    const unit = unitLabel(c.unit);
    const title = `${chartRoleLabel(c.role)} · ${t(`macro.indicators.${c.series_id}`)}${unit ? ` (${unit})` : ""}`;
    return `<section class="family-chart-block" id="fam-block-${c.series_id}" data-series="${c.series_id}">
      <div class="wide-chart-head family-chart-head">
        <div class="range-pills macro-range">${rangeBtns}</div>
        <h3 class="split-title">${title}</h3>
      </div>
      <div class="chart chart-focus-wide" id="fam-chart-${idx}" data-unit="${unit || ""}"></div>
    </section>`;
  }).join("");
}

export function renderMacroTable(tab) {
  disposeCharts();
  const app = document.getElementById("app");
  if (!appState.macroSummaryCache) {
    app.innerHTML = `<p class="muted">${t("macro.empty")}</p>`;
    return;
  }
  const families = macroFamilies(tab);
  if (!families.length) {
    app.innerHTML = `<p class="muted">${t("macro.empty")}</p>`;
    return;
  }
  if (tab === "labor" || tab === "growth") {
    renderMacroStackTab(tab, families[0]);
    return;
  }
  if (!appState.macroFocusId || !families.some((f) => f.id === appState.macroFocusId)) {
    appState.macroFocusId = (families.find((f) => !f.missing) || families[0]).id;
  }
  const summaryRows = macroSummaryRows(tab);
  const tableRows = summaryRows || families.map((f) => ({
    id: f.id,
    family_id: f.id,
    series_id: f.primary_series_id || f.id,
    unit: f.unit,
    latest: f.latest,
    previous: f.previous,
    as_of: f.as_of,
    missing: f.missing,
  }));
  if (appState.macroScrollSeries && !tableRows.some((r) => (r.series_id || r.id) === appState.macroScrollSeries)) {
    appState.macroScrollSeries = null;
    appState.macroPendingScroll = false;
  }
  const chips = families.map((row) => {
    return `<div class="summary-chip${row.id === appState.macroFocusId ? " active" : ""}${row.missing ? " stale" : ""}" data-id="${row.id}">
      <div class="summary-chip-name">${familyLabel(row.id)}</div>
    </div>`;
  }).join("");
  const body = tableRows.map((row) => {
    const seriesId = row.series_id || row.id;
    const latest = row.missing ? "—" : fmtMacroNum(row.latest, row.unit);
    const prev = row.missing ? "—" : fmtMacroNum(row.previous, row.unit);
    const delta = fmtMacroDelta(row);
    const d = macroDelta(row);
    const active = seriesId === appState.macroScrollSeries ? " active" : "";
    const name = summaryRows ? summaryRowLabel(row) : familyLabel(row.id);
    return `<tr class="macro-row${active}" data-family="${row.family_id || row.id}" data-series="${seriesId}">
      <td>${name}</td>
      <td class="num">${latest}</td>
      <td class="num">${prev}</td>
      <td class="num ${signedClass(d)}">${delta}</td>
      <td>${row.as_of || "—"}</td>
    </tr>`;
  }).join("");
  const latestTitle = tab === "inflation" ? t("macro.chartLatestYoy") : t("macro.chartLatest");
  const colLatest = tab === "inflation" ? t("macro.colLatestYoy") : t("macro.colLatest");
  const colPrevious = tab === "inflation" ? t("macro.colPreviousYoy") : t("macro.colPrevious");
  const collapseLabel = appState.macroChartCollapsed ? t("ui.expandSummary") : t("ui.collapseSummary");
  const overviewBlock = appState.macroChartCollapsed
    ? ""
    : `<div class="split-panel">
        <div class="split-chart">
          <h3 class="split-title">${latestTitle}</h3>
          <div id="macro-overview-chart" class="chart chart-overview"></div>
        </div>
        <div class="split-table">
          <table class="macro-table stats narrow-table">
            <thead><tr>
              <th>${t("macro.colName")}</th>
              <th>${colLatest}</th>
              <th>${colPrevious}</th>
              <th>${t("macro.colChange")}</th>
              <th>${t("macro.colAsOf")}</th>
            </tr></thead>
            <tbody>${body}</tbody>
          </table>
        </div>
      </div>`;
  app.innerHTML = `
    <section class="board-panel macro-panel">
      <div class="subtabs overview-tools${appState.macroChartCollapsed ? " summary-only" : ""}">
        <h2 class="panel-title">${t(`tabs.${tab}`)} · ${t("macro.summaryTitle")}</h2>
        ${macroTabRefreshBtn(tab)}
        <button type="button" class="chart-toggle" id="macro-chart-toggle">${collapseLabel}</button>
      </div>
      ${overviewBlock}
      <div class="subtab-strip sticky-subtabs" role="tablist">
        ${subtabEqualHtml(chips)}
      </div>
      <div class="wide-charts">
        <div class="wide-chart-panel">
          <div id="family-chart-list" class="family-chart-list">${t("macro.loading")}</div>
        </div>
      </div>
    </section>`;
  const selectFamily = (familyId) => {
    appState.macroFocusId = familyId;
    const fam = families.find((f) => f.id === familyId);
    appState.macroScrollSeries = fam?.primary_series_id || null;
    appState.macroPendingScroll = false;
    renderMacroTable(tab);
  };
  const selectSeries = (familyId, seriesId) => {
    appState.macroFocusId = familyId;
    appState.macroScrollSeries = seriesId;
    appState.macroPendingScroll = true;
    renderMacroTable(tab);
  };
  app.querySelectorAll(".summary-chip[data-id]").forEach((el) => {
    el.onclick = () => selectFamily(el.dataset.id);
  });
  app.querySelectorAll(".macro-row[data-family]").forEach((el) => {
    el.onclick = () => selectSeries(el.dataset.family, el.dataset.series);
  });
  const toggle = document.getElementById("macro-chart-toggle");
  if (toggle) {
    toggle.onclick = () => {
      appState.macroChartCollapsed = !appState.macroChartCollapsed;
      saveSessionUi();
      renderMacroTable(tab);
    };
  }
  if (!appState.macroChartCollapsed) {
    const overviewRows = tableRows.map((r) => ({
      id: r.series_id || r.id,
      series_id: r.series_id || r.id,
      family_id: r.family_id || r.id,
      latest: r.latest,
      missing: r.missing,
    }));
    paintMacroOverviewChart(overviewRows, (id) => {
      const row = overviewRows.find((r) => r.id === id);
      if (!row) return;
      selectSeries(row.family_id, row.series_id);
    }, (row) => {
      const full = tableRows.find((r) => (r.series_id || r.id) === row.id);
      if (!full) return row.id;
      return summaryRows ? summaryRowLabel(full) : familyLabel(full.id);
    });
  }
  loadAndPaintMacroFamily(appState.macroFocusId);
  bindMacroTabRefresh(tab);
  syncStickyOffsets();
  scrollActiveSubtabIntoView();
}

export async function renderMacroStackTab(tab, familyRow) {
  const app = document.getElementById("app");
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
  const body = tableCharts.map((c) => {
    const latest = c.missing ? "—" : fmtMacroNum(c.latest, c.unit);
    const prev = c.missing ? "—" : fmtMacroNum(c.previous, c.unit);
    const delta = fmtMacroDelta(c);
    const d = macroDelta(c);
    const unit = unitLabel(c.unit);
    const name = `${t(`macro.indicators.${c.series_id}`)}${unit ? ` (${unit})` : ""}`;
    const active = appState.macroScrollSeries === c.series_id ? " active" : "";
    return `<tr class="macro-row${active}" data-series="${c.series_id}">
      <td>${name}</td>
      <td class="num">${latest}</td>
      <td class="num">${prev}</td>
      <td class="num ${signedClass(d)}">${delta}</td>
      <td>${c.as_of || "—"}</td>
    </tr>`;
  }).join("");
  const collapseLabel = appState.macroChartCollapsed ? t("ui.expandSummary") : t("ui.collapseSummary");
  const overviewRows = tableCharts.map((c) => ({
    id: c.series_id,
    latest: c.latest,
    missing: c.missing,
  }));
  const laborOverview = tab === "labor"
    ? `<div class="split-chart">
          <div class="labor-overview-charts">
            <div class="labor-ov-pane">
              <h3 class="split-title">${t("macro.overviewThousands")}</h3>
              <div id="macro-overview-thousands" class="chart chart-overview"></div>
            </div>
            <div class="labor-ov-pane">
              <h3 class="split-title">${t("macro.overviewPercent")}</h3>
              <div id="macro-overview-pct" class="chart chart-overview"></div>
            </div>
          </div>
        </div>`
    : `<div class="split-chart">
          <h3 class="split-title">${t("macro.chartLatest")}</h3>
          <div id="macro-overview-chart" class="chart chart-overview"></div>
        </div>`;
  const overviewBlock = appState.macroChartCollapsed
    ? ""
    : `<div class="split-panel">
        ${laborOverview}
        <div class="split-table">
          <table class="macro-table stats narrow-table">
            <thead><tr>
              <th>${t("macro.colName")}</th>
              <th>${t("macro.colLatest")}</th>
              <th>${t("macro.colPrevious")}</th>
              <th>${t("macro.colChange")}</th>
              <th>${t("macro.colAsOf")}</th>
            </tr></thead>
            <tbody>${body || `<tr><td colspan="5" class="muted">${t("macro.empty")}</td></tr>`}</tbody>
          </table>
        </div>
      </div>`;
  app.innerHTML = `
    <section class="board-panel macro-panel">
      <div class="subtabs overview-tools${appState.macroChartCollapsed ? " summary-only" : ""}">
        <h2 class="panel-title">${t(`tabs.${tab}`)} · ${t("macro.summaryTitle")}</h2>
        ${macroTabRefreshBtn(tab)}
        <button type="button" class="chart-toggle" id="macro-chart-toggle">${collapseLabel}</button>
      </div>
      ${overviewBlock}
      <div class="wide-charts">
        <div class="wide-chart-panel">
          <div id="family-chart-list" class="family-chart-list">${familyChartsHtml(tableCharts)}</div>
        </div>
      </div>
    </section>`;
  app.querySelectorAll(".macro-row[data-series]").forEach((tr) => {
    tr.onclick = () => {
      appState.macroScrollSeries = tr.dataset.series;
      const block = document.getElementById(`fam-block-${tr.dataset.series}`);
      if (block) {
        document.querySelectorAll(".family-chart-block").forEach((b) => b.classList.remove("highlight"));
        block.classList.add("highlight");
        scrollMacroChartIntoView(block);
      }
      app.querySelectorAll(".macro-row").forEach((r) => {
        r.classList.toggle("active", r.dataset.series === tr.dataset.series);
      });
    };
  });
  const toggle = document.getElementById("macro-chart-toggle");
  if (toggle) {
    toggle.onclick = () => {
      appState.macroChartCollapsed = !appState.macroChartCollapsed;
      saveSessionUi();
      renderMacroTable(tab);
    };
  }
  bindMacroRangePills(tab);
  if (!appState.macroChartCollapsed) {
    const onSelect = (id) => {
      const row = app.querySelector(`.macro-row[data-series="${id}"]`);
      if (row) row.click();
    };
    const labelFn = (row) => t(`macro.indicators.${row.id}`);
    if (tab === "labor") {
      paintMacroLaborOverview(overviewRows, onSelect, labelFn);
    } else {
      paintMacroOverviewChart(overviewRows, onSelect, labelFn);
    }
  }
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
  bindMacroTabRefresh(tab);
  syncStickyOffsets();
}

export function bindMacroRangePills(tab) {
  document.querySelectorAll(".macro-range button").forEach((btn) => {
    btn.onclick = () => {
      appState.macroSelectedRange = btn.dataset.range;
      saveSessionUi();
      document.querySelectorAll(".macro-range button").forEach((el) => {
        el.classList.toggle("active", el.dataset.range === appState.macroSelectedRange);
      });
      const charts = (appState.charts || []).filter((c) => c && !c.isDisposed?.());
      if (charts.length) {
        charts.forEach((c) => zoomMacroChart(c, appState.macroSelectedRange));
        return;
      }
      renderMacroTable(tab);
    };
  });
}

export async function loadAndPaintMacroFamily(familyId) {
  const list = document.getElementById("family-chart-list");
  if (!list) return;
  try {
    if (!appState.macroFamilyCache[familyId]) {
      list.textContent = t("macro.loading");
      appState.macroFamilyCache[familyId] = await api(`/api/macro/families/${familyId}`);
    }
  } catch (err) {
    console.error(err);
    if (appState.macroFocusId === familyId && document.getElementById("family-chart-list") === list) {
      list.textContent = t("macro.missing");
    }
    return;
  }
  if (appState.macroFocusId !== familyId || document.getElementById("family-chart-list") !== list) return;
  const d = appState.macroFamilyCache[familyId];
  const chartRows = d.charts || [];
  if (!chartRows.length) {
    list.textContent = t("macro.missing");
    return;
  }
  const useCombo = !!d.combo_chart && !!resolveComboSlots(chartRows).diff;
  list.innerHTML = familyChartsHtml(chartRows, useCombo ? { combo: true, familyId } : {});
  const route = parseHash();
  bindMacroRangePills(route.tab || "rates");
  if (useCombo) {
    const el = document.getElementById("fam-chart-combo");
    if (el) paintRatesComboChart(el, chartRows, familyId);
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
  const block = document.getElementById(`fam-block-${appState.macroScrollSeries}`);
  if (!block) return;
  document.querySelectorAll(".family-chart-block").forEach((b) => b.classList.remove("highlight"));
  block.classList.add("highlight");
  if (shouldScroll) {
    setTimeout(() => scrollMacroChartIntoView(block), 50);
  }
}

export function paintMacroOverviewChart(rows, onSelect, labelFn) {
  const el = document.getElementById("macro-overview-chart");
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
  const panel = document.querySelector(".macro-panel .split-panel");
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
    "macro-overview-thousands",
    rows.filter((r) => thousandsIds.has(r.id)),
  );
  paintPane(
    "macro-overview-pct",
    rows.filter((r) => pctIds.has(r.id)),
  );
  syncSplitOverviewCharts(panel);
}
