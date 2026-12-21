/** 中国宏观：融资融券、IPO、股东增减持。图的开关方式对齐期权 Options History。 */
import { appState } from "./state.js";
import { api, t, fmtNum } from "./core.js";
import { chartTheme, ensureChart, detailInsideDataZoom } from "./charts.js";

const RANGE_KEY = "web4_board_cn_macro_range";
const SERIES_KEY = "web4_board_cn_macro_series";
const FREQ_KEY = "web4_board_cn_macro_freq";
const CN_RANGES = ["1M", "3M", "6M", "1Y", "3Y", "5Y", "10Y", "ALL"];
const RANGE_DAYS = {
  "1M": 31, "3M": 92, "6M": 183, "1Y": 365, "3Y": 1095, "5Y": 1825, "10Y": 3650,
};
const COLORS = [
  "#1769e0", "#c84242", "#087a58", "#ca8a04", "#7c3aed", "#0891b2",
  "#db2777", "#65a30d", "#ea580c", "#4f46e5", "#0f766e", "#9333ea",
];

const MARGIN_KEYS = [
  "fin_balance", "fin_buy_amt", "loan_balance", "loan_sell_amt", "margin_balance",
  "balance_ratio", "trade_amt_ratio", "security_org_num", "operate_dept_num",
  "personal_investor_num", "org_investor_num", "investor_num", "marginliab_investor_num",
  "total_guarantee", "avg_guarantee_ratio",
];
const IPO_KEYS = ["total", "sh_main", "sz_main", "chinext", "star", "bse"];
const HOLDER_KEYS = ["buy_count", "sell_count", "buy_value", "sell_value"];
const DEFAULT_SERIES = {
  margin: ["fin_balance", "fin_buy_amt", "loan_balance"],
  ipo: ["total"],
  holder: [...HOLDER_KEYS],
};
const AXIS = {
  fin_balance: "yi", fin_buy_amt: "yi", loan_balance: "yi", loan_sell_amt: "yi",
  margin_balance: "yi", total_guarantee: "yi",
  balance_ratio: "pct", trade_amt_ratio: "pct", avg_guarantee_ratio: "pct",
  security_org_num: "count", operate_dept_num: "count", personal_investor_num: "count",
  org_investor_num: "count", investor_num: "count", marginliab_investor_num: "count",
  total: "count", sh_main: "count", sz_main: "count", chinext: "count", star: "count", bse: "count",
  buy_count: "count", sell_count: "count", buy_value: "yi", sell_value: "yi",
};
const KEYS = { margin: MARGIN_KEYS, ipo: IPO_KEYS, holder: HOLDER_KEYS };

function loadJson(key, fallback) {
  try {
    const raw = JSON.parse(localStorage.getItem(key) || "null");
    if (raw && typeof raw === "object") return raw;
  } catch {
    /* ignore */
  }
  return fallback;
}

function loadRange(block) {
  const raw = localStorage.getItem(RANGE_KEY);
  if (raw && CN_RANGES.includes(raw)) return raw;
  const saved = loadJson(RANGE_KEY, {});
  return CN_RANGES.includes(saved[block]) ? saved[block] : "5Y";
}

function saveRange(block, code) {
  const raw = localStorage.getItem(RANGE_KEY);
  const saved = raw && CN_RANGES.includes(raw)
    ? { margin: raw, ipo: raw, holder: raw }
    : loadJson(RANGE_KEY, {});
  saved[block] = code;
  localStorage.setItem(RANGE_KEY, JSON.stringify(saved));
}

function loadSeries(block) {
  const saved = loadJson(SERIES_KEY, {});
  const picked = Array.isArray(saved[block]) ? saved[block].map(String) : DEFAULT_SERIES[block];
  const known = new Set(KEYS[block]);
  const next = picked.filter((key) => known.has(key));
  return next.length || picked.length === 0 ? next : [...DEFAULT_SERIES[block]];
}

function saveSeries(block, keys) {
  const saved = loadJson(SERIES_KEY, {});
  saved[block] = keys;
  localStorage.setItem(SERIES_KEY, JSON.stringify(saved));
}

function loadFreq(block) {
  const saved = loadJson(FREQ_KEY, {});
  return saved[block] === "weekly" ? "weekly" : "monthly";
}

function saveFreq(block, freq) {
  const saved = loadJson(FREQ_KEY, {});
  saved[block] = freq;
  localStorage.setItem(FREQ_KEY, JSON.stringify(saved));
}

function shiftIso(iso, days) {
  const [y, m, d] = String(iso).split("-").map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d));
  dt.setUTCDate(dt.getUTCDate() + days);
  return dt.toISOString().slice(0, 10);
}

function sliceBlock(block, range) {
  const dates = block?.dates || [];
  const columns = block?.columns || {};
  if (!dates.length || range === "ALL" || !RANGE_DAYS[range]) {
    return { dates, columns };
  }
  const start = shiftIso(dates[dates.length - 1], -RANGE_DAYS[range]);
  const from = dates.findIndex((day) => day >= start);
  const idx = from < 0 ? dates.length : from;
  const sliced = {};
  Object.keys(columns).forEach((key) => {
    sliced[key] = (columns[key] || []).slice(idx);
  });
  return { dates: dates.slice(idx), columns: sliced };
}

function displayDate(iso, freq) {
  if (freq !== "monthly") return iso;
  const match = /^(\d{4})-(\d{2})-\d{2}$/.exec(String(iso));
  if (!match) return iso;
  return `${match[1]}-${Number(match[2])}`;
}

function seriesLabel(key) {
  const text = t(`cnMacro.series.${key}`);
  return text === `cnMacro.series.${key}` ? key : text;
}

function formatCell(key, value) {
  if (value == null || Number.isNaN(Number(value))) return "—";
  const unit = AXIS[key] || "yi";
  const num = Number(value);
  if (unit === "pct") return `${fmtNum(num)}%`;
  if (unit === "count" && Number.isInteger(num)) return String(num);
  return fmtNum(num);
}

function blockOf(payload, id) {
  if (!payload) return { dates: [], columns: {} };
  if (id === "margin") return payload.margin || { dates: [], columns: {} };
  const freq = loadFreq(id);
  return payload[id]?.[freq] || { dates: [], columns: {} };
}

function buttonsHtml(id, selected) {
  const on = new Set(selected);
  return KEYS[id].map((key) => (
    `<button type="button" class="oas-series-btn${on.has(key) ? " is-on" : ""}" data-cn-series="${key}" data-cn-block="${id}">${seriesLabel(key)}</button>`
  )).join("");
}

function freqHtml(id) {
  const freq = loadFreq(id);
  return `
    <div class="oas-exposure-toggle" role="group">
      <button type="button" class="oas-exposure-btn${freq === "weekly" ? " is-on" : ""}" data-cn-freq="weekly" data-cn-block="${id}">${t("cnMacro.weekly")}</button>
      <button type="button" class="oas-exposure-btn${freq === "monthly" ? " is-on" : ""}" data-cn-freq="monthly" data-cn-block="${id}">${t("cnMacro.monthly")}</button>
    </div>`;
}

function rangeHtml(id) {
  const active = loadRange(id);
  const pills = CN_RANGES.map((code) => (
    `<button type="button" class="${active === code ? "active" : ""}" data-cn-range="${code}" data-cn-block="${id}">${t(`range.${code}`)}</button>`
  )).join("");
  return `<div class="range-pills chart-range-pills cn-chart-ranges" data-cn-ranges="${id}">${pills}</div>`;
}

function sectionHtml(id, titleKey) {
  const selected = loadSeries(id);
  const freq = id === "margin" ? "" : freqHtml(id);
  return `
    <section class="chart-wrap oas-history-wrap" data-cn-section="${id}">
      <div class="chart-toolbar">
        ${rangeHtml(id)}
        <div class="chart-toolbar-title">${t(titleKey)}</div>
        ${freq}
      </div>
      <div class="oas-toolbar" data-cn-toolbar="${id}">${buttonsHtml(id, selected)}</div>
      <div id="cn-chart-${id}" class="chart detail-primary"></div>
      <div data-cn-table="${id}"></div>
    </section>`;
}

const BLOCK_TITLES = {
  margin: "cnMacro.titleMargin",
  ipo: "cnMacro.titleIpo",
  holder: "cnMacro.titleHolder",
};

export function cnMacroHtml(block) {
  const id = KEYS[block] ? block : "margin";
  return `
    <section class="board-panel macro-panel">
      ${sectionHtml(id, BLOCK_TITLES[id])}
    </section>`;
}

function paintChart(domId, block, selected, freq) {
  const chart = ensureChart(domId);
  if (!chart) return;
  const th = chartTheme();
  const active = selected.filter((key) => Array.isArray(block.columns?.[key]));
  if (!block.dates?.length || !active.length) {
    chart.clear();
    return;
  }
  const units = [];
  active.forEach((key) => {
    const unit = AXIS[key] || "yi";
    if (!units.includes(unit)) units.push(unit);
  });
  const axisIndex = {};
  const yAxis = units.map((unit, i) => {
    axisIndex[unit] = i;
    return {
      type: "value",
      scale: true,
      position: i === 0 ? "left" : "right",
      offset: i > 1 ? (i - 1) * 52 : 0,
      axisLabel: { color: th.axis, fontSize: 11 },
      splitLine: { show: i === 0, lineStyle: { color: th.grid } },
    };
  });
  chart.setOption({
    backgroundColor: th.chartBg,
    animation: false,
    grid: {
      top: 28,
      left: 56,
      right: units.length > 2 ? 108 : 56,
      bottom: 48,
    },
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
      type: "category",
      data: (block.dates || []).map((iso) => displayDate(iso, freq)),
      boundaryGap: false,
      axisLabel: { color: th.axis, fontSize: 11 },
    },
    yAxis,
    dataZoom: detailInsideDataZoom(0, { start: 0, end: 100 }),
    series: active.map((key, i) => ({
      name: seriesLabel(key),
      type: "line",
      showSymbol: false,
      yAxisIndex: axisIndex[AXIS[key] || "yi"] || 0,
      data: block.columns[key],
      lineStyle: { width: th.lineWidthPrimary || 1.5, color: COLORS[i % COLORS.length] },
      itemStyle: { color: COLORS[i % COLORS.length] },
    })),
  }, true);
}

function renderTable(root, block, id, freq) {
  if (!root) return;
  const cols = KEYS[id];
  const dates = block.dates || [];
  if (!dates.length) {
    root.innerHTML = `<p class="oas-empty">${t("cnMacro.empty")}</p>`;
    return;
  }
  const start = Math.max(0, dates.length - 10);
  const rows = [];
  for (let i = dates.length - 1; i >= start; i -= 1) {
    const cells = cols.map((key) => `<td>${formatCell(key, block.columns[key]?.[i])}</td>`).join("");
    rows.push(`<tr><td>${displayDate(dates[i], freq)}</td>${cells}</tr>`);
  }
  root.innerHTML = `
    <div class="oas-table-wrap">
      <table class="oas-table">
        <thead><tr><th>${t("cnMacro.tableDate")}</th>${cols.map((key) => `<th>${seriesLabel(key)}</th>`).join("")}</tr></thead>
        <tbody>${rows.join("")}</tbody>
      </table>
    </div>`;
}

function paintBlock(id) {
  const full = blockOf(appState.cnMacroCache, id);
  const freq = id === "margin" ? "" : loadFreq(id);
  paintChart(`cn-chart-${id}`, sliceBlock(full, loadRange(id)), loadSeries(id), freq);
  renderTable(document.querySelector(`[data-cn-table="${id}"]`), full, id, freq);
}

function paintAll() {
  ["margin", "ipo", "holder"].forEach((id) => {
    if (document.getElementById(`cn-chart-${id}`)) paintBlock(id);
  });
}

export function bindCnMacro() {
  document.querySelectorAll("[data-cn-range]").forEach((btn) => {
    btn.onclick = () => {
      const id = btn.getAttribute("data-cn-block");
      const code = btn.getAttribute("data-cn-range");
      if (!KEYS[id] || !CN_RANGES.includes(code)) return;
      saveRange(id, code);
      document.querySelectorAll(`[data-cn-ranges="${id}"] [data-cn-range]`).forEach((el) => {
        el.classList.toggle("active", el.getAttribute("data-cn-range") === code);
      });
      paintBlock(id);
    };
  });
  document.querySelectorAll("[data-cn-series]").forEach((btn) => {
    btn.onclick = () => {
      const id = btn.getAttribute("data-cn-block");
      const key = btn.getAttribute("data-cn-series");
      const selected = new Set(loadSeries(id));
      if (selected.has(key)) selected.delete(key);
      else selected.add(key);
      const ordered = KEYS[id].filter((item) => selected.has(item));
      saveSeries(id, ordered);
      btn.classList.toggle("is-on", selected.has(key));
      paintAll();
    };
  });
  document.querySelectorAll("[data-cn-freq]").forEach((btn) => {
    btn.onclick = () => {
      const id = btn.getAttribute("data-cn-block");
      const freq = btn.getAttribute("data-cn-freq") === "weekly" ? "weekly" : "monthly";
      saveFreq(id, freq);
      const host = btn.closest(".oas-exposure-toggle");
      if (host) host.outerHTML = freqHtml(id);
      bindCnMacro();
      paintAll();
    };
  });
}

export async function renderCnMacro(root, block) {
  const app = root || document.getElementById("app");
  if (!app) return;
  if (!appState.cnMacroCache) {
    try {
      appState.cnMacroCache = await api("/api/macro/cn");
    } catch {
      appState.cnMacroCache = null;
    }
  }
  const id = KEYS[block] ? block : "margin";
  app.innerHTML = cnMacroHtml(id);
  bindCnMacro();
  paintBlock(id);
}
