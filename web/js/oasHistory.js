/** OAS Options History chart + daily table. */
import { OAS_HISTORY_SERIES_KEY, appState } from "./state.js";
import { api, t, fmtNum } from "./core.js";
import {
  chartTheme, ensureChart, detailInsideDataZoom, fmtChartValue,
} from "./charts.js";

function oasAxisCommon(th) {
  return {
    axisLine: { lineStyle: { color: th.grid, width: 1 } },
    axisTick: { lineStyle: { color: th.grid } },
    axisLabel: { color: th.axis, fontSize: 11 },
    splitLine: { lineStyle: { color: th.grid, width: 1, type: "solid" } },
    nameTextStyle: { color: th.axis, fontSize: 11 },
  };
}

function oasChartGrid({ left = 52, right = 52, top = 28, bottom = 32 } = {}) {
  return { top, left, right, bottom };
}

const PRICE_AXIS = new Set(["price", "max_pain"]);
const PCT_AXIS = new Set([
  "atm_iv", "put_call", "expected_move", "hv_20d", "iv_rank", "vwiv", "skew_25d",
  "term_structure", "dividend_yield", "risk_free_rate", "spread",
]);
const DEFAULT_SERIES = ["price", "max_pain"];
const RANGE_PILLS = ["1M", "3M", "6M", "1Y", "All"];
const RANGE_DAYS = { "1M": 22, "3M": 66, "6M": 132, "1Y": 252, All: null };

const SERIES_COLORS = [
  "#1769e0", "#c84242", "#087a58", "#ca8a04", "#7c3aed", "#0891b2",
  "#db2777", "#65a30d", "#ea580c", "#4f46e5", "#0f766e", "#9333ea",
];

function seriesLabel(key) {
  const path = `options.oasSeries.${key}`;
  const hit = t(path);
  return hit === path ? key : hit;
}

function loadSelected() {
  try {
    const raw = JSON.parse(localStorage.getItem(OAS_HISTORY_SERIES_KEY) || "null");
    if (Array.isArray(raw)) return raw.map(String);
  } catch {
    /* ignore */
  }
  return [...DEFAULT_SERIES];
}

function saveSelected(keys) {
  localStorage.setItem(OAS_HISTORY_SERIES_KEY, JSON.stringify(keys));
}

function isPctCol(key) {
  return PCT_AXIS.has(key) && key !== "put_call" && key !== "spread";
}

function formatCell(key, value) {
  if (value == null || Number.isNaN(Number(value))) return "—";
  if (isPctCol(key)) return `${(Number(value) * 100).toFixed(2)}%`;
  if (key === "put_call" || key === "spread") return Number(value).toFixed(3);
  if (PRICE_AXIS.has(key)) return fmtNum(value);
  return fmtChartValue(value);
}

function sliceByRange(dates, columns, rangeCode) {
  const days = RANGE_DAYS[rangeCode];
  if (!days || dates.length <= days) return { dates, columns };
  const start = dates.length - days;
  const slicedCols = {};
  Object.keys(columns).forEach((key) => {
    slicedCols[key] = (columns[key] || []).slice(start);
  });
  return { dates: dates.slice(start), columns: slicedCols };
}

function paintHistoryChart(payload, selected, rangeCode) {
  const chart = ensureChart("opt-chart-oas");
  if (!chart) return;
  const th = chartTheme();
  if (!payload || payload.missing || !(payload.dates || []).length) {
    chart.clear();
    return;
  }
  const sliced = sliceByRange(payload.dates, payload.columns || {}, rangeCode);
  const dates = sliced.dates;
  const columns = sliced.columns;
  const active = selected.filter((key) => Array.isArray(columns[key]));
  const usePrice = active.some((k) => PRICE_AXIS.has(k));
  const usePct = active.some((k) => PCT_AXIS.has(k));
  const useQty = active.some((k) => !PRICE_AXIS.has(k) && !PCT_AXIS.has(k));
  const yAxis = [];
  const axisIndex = {};
  if (usePrice) {
    axisIndex.price = yAxis.length;
    yAxis.push({
      ...oasAxisCommon(th),
      type: "value",
      scale: true,
      position: "left",
      splitLine: { show: true, lineStyle: { color: th.border, type: "dashed" } },
    });
  }
  if (usePct) {
    axisIndex.pct = yAxis.length;
    yAxis.push({
      ...oasAxisCommon(th),
      type: "value",
      scale: true,
      position: "right",
      axisLabel: {
        color: th.axis,
        formatter: (v) => `${(Number(v) * 100).toFixed(0)}%`,
      },
      splitLine: { show: !usePrice },
    });
  }
  if (useQty) {
    axisIndex.qty = yAxis.length;
    yAxis.push({
      ...oasAxisCommon(th),
      type: "value",
      scale: true,
      position: "right",
      offset: usePct ? 56 : 0,
      splitLine: { show: false },
      axisLabel: { color: th.axis, formatter: (v) => fmtChartValue(v) },
    });
  }
  const series = active.map((key, i) => {
    let yAxisIndex = 0;
    if (PRICE_AXIS.has(key)) yAxisIndex = axisIndex.price ?? 0;
    else if (PCT_AXIS.has(key)) yAxisIndex = axisIndex.pct ?? 0;
    else yAxisIndex = axisIndex.qty ?? 0;
    return {
      name: seriesLabel(key),
      type: "line",
      showSymbol: false,
      yAxisIndex,
      data: columns[key],
      lineStyle: { width: th.lineWidthPrimary, color: SERIES_COLORS[i % SERIES_COLORS.length] },
      itemStyle: { color: SERIES_COLORS[i % SERIES_COLORS.length] },
    };
  });
  chart.setOption({
    backgroundColor: th.chartBg,
    animation: false,
    grid: oasChartGrid({ left: 48, right: useQty && usePct ? 96 : 48, top: 28, bottom: 48 }),
    legend: { show: false },
    tooltip: {
      trigger: "axis",
      backgroundColor: th.surface,
      borderColor: th.border,
      textStyle: { color: th.text },
      formatter: (params) => {
        const rows = (params || []).map((p) => {
          const key = active[p.seriesIndex];
          return `${p.marker}${p.seriesName}: <b>${formatCell(key, p.value)}</b>`;
        });
        return `${params?.[0]?.axisValue || ""}<br/>${rows.join("<br/>")}`;
      },
    },
    xAxis: {
      ...oasAxisCommon(th),
      type: "category",
      data: dates,
      boundaryGap: false,
    },
    yAxis,
    dataZoom: detailInsideDataZoom(),
    series,
  }, true);
}

function renderTable(root, payload) {
  if (!root) return;
  if (!payload || payload.missing || !(payload.dates || []).length) {
    root.innerHTML = `<p class="oas-empty">${t("options.oasMissing")}</p>`;
    return;
  }
  const cols = Object.keys(payload.columns || {});
  const n = payload.dates.length;
  const rows = [];
  // Newest first; show at most 10 rows (full history stays on the chart).
  const start = Math.max(0, n - 10);
  for (let i = n - 1; i >= start; i -= 1) {
    const cells = cols.map((key) => `<td>${formatCell(key, payload.columns[key]?.[i])}</td>`).join("");
    rows.push(`<tr><td>${payload.dates[i]}</td>${cells}</tr>`);
  }
  root.innerHTML = `
    <div class="oas-table-wrap">
      <table class="oas-table">
        <thead><tr><th>Date</th>${cols.map((key) => `<th>${seriesLabel(key)}</th>`).join("")}</tr></thead>
        <tbody>${rows.join("")}</tbody>
      </table>
    </div>`;
}

export function oasHistorySectionHtml() {
  const selected = new Set(loadSelected());
  const keys = [
    "price", "max_pain", "atm_iv", "gex_assumed", "dex_put_minus_call", "vega_exp_assumed",
    "vanna_assumed", "charm_flow_assumed", "vomma_assumed", "put_call", "expected_move",
    "hv_20d", "iv_rank", "vwiv", "skew_25d", "term_structure", "dividend_yield",
    "risk_free_rate", "spread", "call_volume", "put_volume", "call_oi", "put_oi",
  ];
  const buttons = keys.map((key) => (
    `<button type="button" class="oas-series-btn${selected.has(key) ? " is-on" : ""}" data-oas-series="${key}">${seriesLabel(key)}</button>`
  )).join("");
  const pills = RANGE_PILLS.map((code) => (
    `<button type="button" class="range-pill${(appState.oasHistoryRange || "1Y") === code ? " active" : ""}" data-oas-range="${code}">${code}</button>`
  )).join("");
  return `
    <div class="chart-wrap oas-history-wrap">
      <div class="chart-toolbar">
        <h3 class="chart-title">${t("options.oasTitle")}</h3>
        <div class="range-pills" id="oas-range-pills">${pills}</div>
      </div>
      <div class="oas-toolbar" id="oas-series-toolbar">${buttons}</div>
      <div id="opt-chart-oas" class="chart detail-primary"></div>
      <h3 class="chart-title" style="margin-top:0.75rem">${t("options.oasTable")}</h3>
      <div id="oas-history-table"></div>
    </div>`;
}

export function bindOasHistoryControls(reload) {
  const toolbar = document.getElementById("oas-series-toolbar");
  toolbar?.querySelectorAll("[data-oas-series]").forEach((btn) => {
    btn.onclick = () => {
      const key = btn.getAttribute("data-oas-series");
      const selected = new Set(loadSelected());
      if (selected.has(key)) selected.delete(key);
      else selected.add(key);
      saveSelected([...selected]);
      btn.classList.toggle("is-on", selected.has(key));
      reload();
    };
  });
  document.getElementById("oas-range-pills")?.querySelectorAll("[data-oas-range]").forEach((btn) => {
    btn.onclick = () => {
      appState.oasHistoryRange = btn.getAttribute("data-oas-range") || "1Y";
      document.querySelectorAll("#oas-range-pills .range-pill").forEach((el) => {
        el.classList.toggle("active", el === btn);
      });
      reload();
    };
  });
}

export async function loadAndPaintOasHistory(ticker) {
  const symbol = String(ticker || "").toUpperCase();
  let payload = { missing: true, dates: [], columns: {} };
  try {
    payload = await api(`/api/options/${encodeURIComponent(symbol)}/oas-history`);
  } catch {
    payload = { missing: true, dates: [], columns: {} };
  }
  appState.oasHistoryCache = payload;
  const selected = loadSelected().filter((key) => !payload.missing || DEFAULT_SERIES.includes(key));
  const rangeCode = appState.oasHistoryRange || "1Y";
  if (payload.missing) {
    const chart = ensureChart("opt-chart-oas");
    chart?.clear();
    renderTable(document.getElementById("oas-history-table"), payload);
    return payload;
  }
  paintHistoryChart(payload, selected.length ? selected : DEFAULT_SERIES, rangeCode);
  renderTable(document.getElementById("oas-history-table"), payload);
  return payload;
}
