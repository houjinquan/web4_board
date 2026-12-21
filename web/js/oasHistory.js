/** OAS Options History chart + daily table. */
import {
  OAS_HISTORY_SERIES_KEY, OAS_EXPOSURE_VIEW_KEY, RANGES, appState,
} from "./state.js";
import { api, t, fmtNum } from "./core.js";
import {
  chartTheme, ensureChart, detailInsideDataZoom, fmtChartValue,
} from "./charts.js";
import { boldTipLabel, tipChild } from "./detailBoard.js";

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
  "atm_iv", "atm_iv_7d", "atm_iv_30d", "atm_iv_90d",
  "put_call", "expected_move", "hv_20d", "hv_60d", "iv_rank", "iv_percentile",
  "vwiv", "skew_25d", "skew_10d", "call_iv_25d", "put_iv_25d",
  "term_structure", "gamma_concentration", "dividend_yield", "risk_free_rate", "spread",
]);
/** First visit (no localStorage): price/max pain + newly added OAS series. */
const DEFAULT_SERIES = [
  "price", "max_pain",
  "atm_iv_7d", "atm_iv_30d", "atm_iv_90d",
  "hv_60d", "iv_percentile", "skew_10d", "call_iv_25d", "put_iv_25d", "gamma_concentration",
];
/** Align with board settings.range_trading_days (+ YTD / ALL). */
const RANGE_DAYS = {
  "1M": 22, "3M": 66, "6M": 126, "1Y": 252, "3Y": 756, "5Y": 1260, "10Y": 2520,
};

function normalizeOasRange(code) {
  if (code === "All" || code === "all") return "ALL";
  if (RANGES.includes(code)) return code;
  return "1Y";
}

const SERIES_COLORS = [
  "#1769e0", "#c84242", "#087a58", "#ca8a04", "#7c3aed", "#0891b2",
  "#db2777", "#65a30d", "#ea580c", "#4f46e5", "#0f766e", "#9333ea",
];

/** Assumed dealer book ↔ Long OI pairs (DEX is shared). */
const EXPOSURE_PAIRS = [
  ["gex_assumed", "gex_long_oi"],
  ["vega_exp_assumed", "vega_exp_long_oi"],
  ["vanna_assumed", "vanna_long_oi"],
  ["charm_flow_assumed", "charm_flow_long_oi"],
  ["vomma_assumed", "vomma_long_oi"],
];
const ASSUMED_TO_LONG = Object.fromEntries(EXPOSURE_PAIRS);
const LONG_TO_ASSUMED = Object.fromEntries(EXPOSURE_PAIRS.map(([a, l]) => [l, a]));
const ASSUMED_KEYS = new Set(EXPOSURE_PAIRS.map(([a]) => a));
const LONG_KEYS = new Set(EXPOSURE_PAIRS.map(([, l]) => l));

function pctileText(value) {
  if (value == null || Number.isNaN(Number(value))) return "—";
  return Number(value).toFixed(1);
}

function gateMark(flag, th) {
  if (flag == null) return "—";
  const word = flag ? t("options.tip.oasPass") : t("options.tip.oasFail");
  const color = flag ? th?.up : th?.down;
  if (!color) return word;
  return `<span style="color:${color}">${word}</span>`;
}

/** Day-over-day % after a value; green up / red down. Omit when not computable. */
function dayChangePctHtml(curr, prev, th) {
  const c = Number(curr);
  const p = Number(prev);
  if (!Number.isFinite(c) || !Number.isFinite(p) || p === 0) return "";
  const pct = (c / p - 1) * 100;
  const color = pct > 0 ? th?.up : pct < 0 ? th?.down : th?.text;
  const signed = `${pct > 0 ? "+" : ""}${pct.toFixed(2)}%`;
  if (!color) return ` (${signed})`;
  return ` <span style="color:${color}">(${signed})</span>`;
}

function positionName(code) {
  if (Number(code) === 1) return t("returns.position.long");
  if (Number(code) === -1) return t("returns.position.short");
  return t("returns.position.flat");
}

function tipPct2(value) {
  if (value == null || Number.isNaN(Number(value))) return "—";
  return `${(Number(value) * 100).toFixed(2)}%`;
}

function tipSlopePct(value) {
  if (value == null || Number.isNaN(Number(value))) return "—";
  return `${(Number(value) * 100).toFixed(1)}%`;
}

function tipGateTail(l1, l3, bottom, top) {
  return t("options.tip.oasGateTail", { l1, l3, bottom, top });
}

/** Gate readout — same boldTipLabel / tipChild rhythm as vol (p_v_link) tips. */
export function oasGateLines(gates, i, th, { targetKey } = {}) {
  if (!gates || i == null || i < 0 || !gates.narrative) return [t("options.tip.oasUnavailable")];
  const narrative = gates.narrative[i] || "none";
  const narrativeLabel = t(`options.oasNarrativeName.${narrative}`);
  const rows = [];
  rows.push(boldTipLabel(t("options.tip.oasHeadTitle", { narrative: narrativeLabel })));
  if (targetKey) {
    rows.push(tipChild(t("options.tip.oasHeadTarget", {
      position: positionName(gates[targetKey]?.[i]),
    })));
  } else {
    rows.push(tipChild(t("options.tip.oasHeadTargets", {
      ol: positionName(gates.target_ol?.[i]),
      ls: positionName(gates.target_ls?.[i]),
    })));
  }

  rows.push(boldTipLabel(t("options.tip.oasGapLine", { gap: tipPct2(gates.gap_iv?.[i]) })));
  rows.push(tipChild(tipGateTail(
    pctileText(gates.gap_iv_l1?.[i]),
    pctileText(gates.gap_iv_l3?.[i]),
    gateMark(gates.gap_bottom?.[i], th),
    gateMark(gates.gap_top?.[i], th),
  )));

  rows.push(boldTipLabel(t("options.tip.oasPcrLine", { pcr: tipPct2(gates.put_call?.[i]) })));
  rows.push(tipChild(tipGateTail(
    pctileText(gates.put_call_l1?.[i]),
    pctileText(gates.put_call_l3?.[i]),
    gateMark(gates.pcr_bottom?.[i], th),
    gateMark(gates.pcr_top?.[i], th),
  )));

  rows.push(boldTipLabel(t("options.tip.oasSlopeLine", { slope: tipSlopePct(gates.slope_22?.[i]) })));
  rows.push(tipChild(tipGateTail(
    pctileText(gates.slope_22_l1?.[i]),
    pctileText(gates.slope_22_l3?.[i]),
    gateMark(gates.slope_bottom?.[i], th),
    gateMark(gates.slope_top?.[i], th),
  )));

  const diag = gates.skew_diag?.[i] || "abstain";
  rows.push(boldTipLabel(t("options.tip.oasSkewLine", { skew: tipPct2(gates.skew_25d?.[i]) })));
  rows.push(tipChild(t(`options.oasDiag.${diag}`)));
  return rows;
}

function sliceGates(gates, start) {
  if (!gates || start <= 0) return gates || null;
  const out = {};
  Object.keys(gates).forEach((key) => {
    const column = gates[key];
    out[key] = Array.isArray(column) ? column.slice(start) : column;
  });
  return out;
}

function dateKey(value) {
  return String(value || "").slice(0, 10);
}

/** Map OAS columns onto the price chart calendar (null where OAS has no bar). */
function alignColumnsToAxis(srcDates, columns, axisDates) {
  const idx = new Map();
  (srcDates || []).forEach((d, i) => {
    const key = dateKey(d);
    if (key && !idx.has(key)) idx.set(key, i);
  });
  const out = {};
  Object.keys(columns || {}).forEach((key) => {
    const col = columns[key] || [];
    out[key] = (axisDates || []).map((d) => {
      const i = idx.get(dateKey(d));
      return i == null ? null : (col[i] ?? null);
    });
  });
  return out;
}

function alignGatesToAxis(srcDates, gates, axisDates) {
  if (!gates) return null;
  const idx = new Map();
  (srcDates || []).forEach((d, i) => {
    const key = dateKey(d);
    if (key && !idx.has(key)) idx.set(key, i);
  });
  const out = {};
  Object.keys(gates).forEach((key) => {
    const col = gates[key];
    if (!Array.isArray(col)) {
      out[key] = col;
      return;
    }
    out[key] = (axisDates || []).map((d) => {
      const i = idx.get(dateKey(d));
      return i == null ? null : (col[i] ?? null);
    });
  });
  return out;
}

function seriesLabel(key) {
  const path = `options.oasSeries.${key}`;
  const hit = t(path);
  return hit === path ? key : hit;
}

function loadExposureView() {
  try {
    return localStorage.getItem(OAS_EXPOSURE_VIEW_KEY) === "long_oi" ? "long_oi" : "assumed";
  } catch {
    return "assumed";
  }
}

function saveExposureView(view) {
  localStorage.setItem(OAS_EXPOSURE_VIEW_KEY, view === "long_oi" ? "long_oi" : "assumed");
}

function resolveForView(key, view) {
  if (view === "long_oi" && ASSUMED_TO_LONG[key]) return ASSUMED_TO_LONG[key];
  if (view === "assumed" && LONG_TO_ASSUMED[key]) return LONG_TO_ASSUMED[key];
  return key;
}

function remapKeys(keys, view) {
  const out = [];
  const seen = new Set();
  (keys || []).forEach((key) => {
    const next = resolveForView(String(key), view);
    if (seen.has(next)) return;
    seen.add(next);
    out.push(next);
  });
  return out;
}

function loadSelected(view = loadExposureView()) {
  try {
    const raw = JSON.parse(localStorage.getItem(OAS_HISTORY_SERIES_KEY) || "null");
    if (Array.isArray(raw)) return remapKeys(raw.map(String), view);
  } catch {
    /* ignore */
  }
  return [...DEFAULT_SERIES];
}

function saveSelected(keys) {
  localStorage.setItem(OAS_HISTORY_SERIES_KEY, JSON.stringify(keys));
}

function measureKeys(view) {
  const pick = (assumed) => (view === "long_oi" ? ASSUMED_TO_LONG[assumed] : assumed);
  return [
    "price", "max_pain", "atm_iv", "atm_iv_7d", "atm_iv_30d", "atm_iv_90d",
    pick("gex_assumed"), "dex_put_minus_call",
    pick("vega_exp_assumed"), pick("vanna_assumed"), pick("charm_flow_assumed"),
    pick("vomma_assumed"), "put_call", "expected_move", "hv_20d", "hv_60d",
    "iv_rank", "iv_percentile", "vwiv", "skew_25d", "skew_10d",
    "call_iv_25d", "put_iv_25d", "term_structure", "gamma_concentration",
    "dividend_yield", "risk_free_rate", "spread",
    "call_volume", "put_volume", "call_oi", "put_oi",
  ];
}

function isPctCol(key) {
  return PCT_AXIS.has(key) && key !== "put_call" && key !== "spread";
}

/** Table compact: 99619.05 → 99.62K; 1.5e6 → 1.50M; always 2dp. */
function fmtTableCompact(value) {
  if (value == null || Number.isNaN(Number(value))) return "—";
  const n = Number(value);
  const abs = Math.abs(n);
  const sign = n < 0 ? "-" : "";
  if (abs >= 1e6) return `${sign}${(abs / 1e6).toFixed(2)}M`;
  if (abs >= 1e3) return `${sign}${(abs / 1e3).toFixed(2)}K`;
  return `${sign}${abs.toFixed(2)}`;
}

function formatCell(key, value) {
  if (value == null || Number.isNaN(Number(value))) return "—";
  if (isPctCol(key) || key === "put_call") return `${(Number(value) * 100).toFixed(2)}%`;
  if (key === "spread") return Number(value).toFixed(3);
  if (PRICE_AXIS.has(key)) return fmtNum(value);
  return fmtTableCompact(value);
}

function sliceStartIndex(dates, rangeCode) {
  const code = normalizeOasRange(rangeCode);
  if (!dates.length || code === "ALL") return 0;
  if (code === "YTD") {
    const year = String(dates[dates.length - 1]).slice(0, 4);
    const idx = dates.findIndex((d) => String(d).startsWith(year));
    return idx < 0 ? 0 : idx;
  }
  const days = RANGE_DAYS[code];
  if (!days || dates.length <= days) return 0;
  return dates.length - days;
}

function sliceByRange(dates, columns, rangeCode) {
  const start = sliceStartIndex(dates, rangeCode);
  if (start <= 0) return { dates, columns };
  const slicedCols = {};
  Object.keys(columns).forEach((key) => {
    slicedCols[key] = (columns[key] || []).slice(start);
  });
  return { dates: dates.slice(start), columns: slicedCols };
}

function tableColumnKeys(columns, view) {
  return Object.keys(columns || {}).filter((key) => {
    if (ASSUMED_KEYS.has(key)) return view === "assumed";
    if (LONG_KEYS.has(key)) return view === "long_oi";
    return true;
  });
}

function paintHistoryChart(payload, selected, rangeCode, axisDates = null) {
  const chart = ensureChart("opt-chart-oas");
  if (!chart) return;
  const th = chartTheme();
  if (!payload || payload.missing || !(payload.dates || []).length) {
    chart.clear();
    return;
  }
  let dates;
  let columns;
  let gates;
  const selectedKeys = (selected || []).filter((key) => Array.isArray(payload.columns?.[key]));
  if (Array.isArray(axisDates) && axisDates.length) {
    // Same category axis as price so dataZoom % / cursor index stay aligned.
    dates = axisDates;
    const srcCols = {};
    selectedKeys.forEach((key) => {
      srcCols[key] = payload.columns[key];
    });
    columns = alignColumnsToAxis(payload.dates, srcCols, axisDates);
    gates = alignGatesToAxis(payload.dates, payload.gates, axisDates);
  } else {
    const sliced = sliceByRange(payload.dates, payload.columns || {}, rangeCode);
    dates = sliced.dates;
    columns = sliced.columns;
    gates = sliceGates(payload.gates, sliceStartIndex(payload.dates, rangeCode));
  }
  const active = selectedKeys.filter((key) => Array.isArray(columns[key]));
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
    const heavy = dates.length > 1500;
    return {
      name: seriesLabel(key),
      type: "line",
      showSymbol: false,
      yAxisIndex,
      data: columns[key],
      // Full price calendar can be 5k+ points; keep hover sync without melting the tab.
      ...(heavy ? { sampling: "lttb", large: true, largeThreshold: 800 } : {}),
      lineStyle: { width: th.lineWidthPrimary, color: SERIES_COLORS[i % SERIES_COLORS.length] },
      itemStyle: { color: SERIES_COLORS[i % SERIES_COLORS.length] },
    };
  });
  const zoom = appState.detailRangeWindow || appState.detailZoom || { start: 0, end: 100 };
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
        const i = params?.[0]?.dataIndex;
        const rows = (params || []).map((p) => {
          const key = active[p.seriesIndex];
          let change = "";
          if (key === "price" || key === "max_pain" || key === "put_call") {
            const prev = i > 0 ? columns[key]?.[i - 1] : null;
            change = dayChangePctHtml(p.value, prev, th);
          }
          return `${p.marker}${p.seriesName}: <b>${formatCell(key, p.value)}</b>${change}`;
        });
        const gateRows = oasGateLines(gates, i, th);
        return `${params?.[0]?.axisValue || ""}<br/>${rows.join("<br/>")}<br/><br/>${gateRows.join("<br/>")}`;
      },
    },
    xAxis: {
      ...oasAxisCommon(th),
      type: "category",
      data: dates,
      boundaryGap: false,
    },
    yAxis,
    dataZoom: detailInsideDataZoom(0, zoom),
    series,
  }, true);
}

function renderTable(root, payload, view) {
  if (!root) return;
  if (!payload || payload.missing || !(payload.dates || []).length) {
    root.innerHTML = `<p class="oas-empty">${t("options.oasMissing")}</p>`;
    return;
  }
  const cols = tableColumnKeys(payload.columns, view);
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

function exposureHint(view) {
  const key = view === "long_oi" ? "options.oasExposure.longOiHint" : "options.oasExposure.assumedHint";
  const hit = t(key);
  return hit === key ? "" : hit;
}

function seriesToolbarHtml(view, selected) {
  const selectedSet = new Set(selected);
  return measureKeys(view).map((key) => (
    `<button type="button" class="oas-series-btn${selectedSet.has(key) ? " is-on" : ""}" data-oas-series="${key}">${seriesLabel(key)}</button>`
  )).join("");
}

function exposureToggleHtml(view) {
  const assumedTitle = exposureHint("assumed").replace(/"/g, "&quot;");
  const longTitle = exposureHint("long_oi").replace(/"/g, "&quot;");
  return `
    <div class="oas-exposure" id="oas-exposure-view">
      <span class="oas-exposure-label">Exposure view</span>
      <div class="oas-exposure-toggle" role="group" aria-label="Exposure view">
        <button type="button" class="oas-exposure-btn${view === "assumed" ? " is-on" : ""}" data-oas-exposure="assumed" title="${assumedTitle}">Assumed dealer book</button>
        <button type="button" class="oas-exposure-btn${view === "long_oi" ? " is-on" : ""}" data-oas-exposure="long_oi" title="${longTitle}">Long OI</button>
      </div>
    </div>`;
}

export function oasHistorySectionHtml() {
  const view = loadExposureView();
  const selected = loadSelected(view);
  const activeRange = normalizeOasRange(appState.selectedRange || "1Y");
  // Use data-range so options bindOptRangePills keeps OAS in the shared window.
  const pills = RANGES.map((code) => (
    `<button type="button" class="${activeRange === code ? "active" : ""}" data-range="${code}">${t(`range.${code}`)}</button>`
  )).join("");
  return `
    <div class="chart-wrap oas-history-wrap">
      <div class="chart-toolbar">
        <div class="range-pills chart-range-pills" id="oas-range-pills">${pills}</div>
        <div class="chart-toolbar-title">${t("options.oasTitle")}</div>
        ${exposureToggleHtml(view)}
      </div>
      <div class="oas-toolbar" id="oas-series-toolbar">${seriesToolbarHtml(view, selected)}</div>
      <div id="opt-chart-oas" class="chart detail-primary"></div>
      <h3 class="chart-title" style="margin-top:0.75rem">${t("options.oasTable")}</h3>
      <div id="oas-history-table"></div>
    </div>`;
}

function refreshExposureChrome(view) {
  const root = document.getElementById("oas-exposure-view");
  if (root) root.outerHTML = exposureToggleHtml(view);
  const toolbar = document.getElementById("oas-series-toolbar");
  if (toolbar) toolbar.innerHTML = seriesToolbarHtml(view, loadSelected(view));
}

export function bindOasHistoryControls(reload) {
  const bindSeries = () => {
    document.getElementById("oas-series-toolbar")?.querySelectorAll("[data-oas-series]").forEach((btn) => {
      btn.onclick = () => {
        const key = btn.getAttribute("data-oas-series");
        const view = loadExposureView();
        const selected = new Set(loadSelected(view));
        if (selected.has(key)) selected.delete(key);
        else selected.add(key);
        saveSelected([...selected]);
        btn.classList.toggle("is-on", selected.has(key));
        reload();
      };
    });
  };
  bindSeries();
  const bindExposure = () => {
    document.querySelectorAll("[data-oas-exposure]").forEach((btn) => {
      btn.onclick = () => {
        const next = btn.getAttribute("data-oas-exposure") === "long_oi" ? "long_oi" : "assumed";
        const selected = remapKeys(loadSelected(loadExposureView()), next);
        saveExposureView(next);
        saveSelected(selected);
        refreshExposureChrome(next);
        bindExposure();
        bindSeries();
        reload();
      };
    });
  };
  bindExposure();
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
  const view = loadExposureView();
  const selected = loadSelected(view).filter((key) => !payload.missing || DEFAULT_SERIES.includes(key));
  const rangeCode = normalizeOasRange(appState.selectedRange || "1Y");
  const axisDates = appState.optionsSeriesCache?.dates || null;
  if (payload.missing) {
    const chart = ensureChart("opt-chart-oas");
    chart?.clear();
    renderTable(document.getElementById("oas-history-table"), payload, view);
    return payload;
  }
  paintHistoryChart(payload, selected.length ? selected : DEFAULT_SERIES, rangeCode, axisDates);
  // Table stays newest-10 of full OAS payload (not range-filtered).
  renderTable(document.getElementById("oas-history-table"), payload, view);
  return payload;
}
