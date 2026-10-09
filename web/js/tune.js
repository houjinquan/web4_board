/** Admin-only local tab: preview one P_V_LINK parameter, then keep or discard. */
import { RANGES, appState } from "./state.js";
import { t, api, authHeaders, isAdmin, showToast, marketShortName, parseHash, signedClass } from "./core.js";
import { chartTheme, ensureChart, axisCommon } from "./charts.js";

const echarts = window.echarts;

const COMPARED = [
  ["total_return", "returns.total", "pct", true],
  ["annualized_return", "returns.annualized", "pct", true],
  ["sharpe", "returns.sharpe", "sharpe", true],
  ["max_drawdown", "returns.maxDrawdown", "pct", true],
  ["n_trades", "returns.trades", "count", false],
  ["win_rate", "returns.winRate", "pct", true],
];
const BENCHMARK = [
  ["buy_hold_total_return", "returns.buyHoldTotal", "pct"],
  ["buy_hold_annualized_return", "returns.buyHoldAnnualized", "pct"],
  ["buy_hold_max_drawdown", "returns.buyHoldMaxDrawdown", "pct"],
];

function esc(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function paramRow() {
  const rows = appState.tuneCatalog?.parameters || [];
  return rows.find((row) => row.key === appState.tuneParameter) || null;
}

function selectionBody() {
  return {
    parameter: appState.tuneParameter,
    value: Number(appState.tuneValue),
    markets: appState.tuneMarketIds.slice(),
    strategies: appState.tuneStrategies.slice(),
  };
}

function integerInRange() {
  const row = paramRow();
  if (!row) return false;
  const text = String(appState.tuneValue ?? "").trim();
  if (!/^-?\d+$/.test(text)) return false;
  const value = Number(text);
  return value >= row.min && value <= row.max;
}

function canConfirm() {
  const row = paramRow();
  if (!row || appState.tuneBusy) return false;
  if (!appState.tuneMarketIds.length || !appState.tuneStrategies.length) return false;
  if (!integerInRange()) return false;
  return Number(appState.tuneValue) !== Number(row.value);
}

function sameConfirmed() {
  const saved = appState.tuneConfirmed;
  if (!saved || appState.tuneBusy) return false;
  const now = selectionBody();
  return saved.parameter === now.parameter
    && saved.value === now.value
    && saved.markets.join("\0") === now.markets.join("\0")
    && saved.strategies.join("\0") === now.strategies.join("\0");
}

function fmtCount(value, signed) {
  if (value == null || !Number.isFinite(Number(value))) return "—";
  const n = Math.round(Number(value));
  if (!signed) return String(n);
  const sign = n > 0 ? "+" : "";
  return `${sign}${n}`;
}

function fmtMetric(kind, value) {
  if (value == null || !Number.isFinite(Number(value))) return "—";
  if (kind === "count") return fmtCount(value, false);
  if (kind === "sharpe") return Number(value).toFixed(2);
  const n = Number(value) * 100;
  const sign = n > 0 ? "+" : "";
  return `${sign}${n.toFixed(2)}%`;
}

function fmtDelta(kind, before, after) {
  if (before == null || after == null) return "—";
  if (!Number.isFinite(Number(before)) || !Number.isFinite(Number(after))) return "—";
  const delta = Number(after) - Number(before);
  if (kind === "count") return fmtCount(delta, true);
  return fmtMetric(kind, delta);
}

function deltaClass(before, after) {
  if (before == null || after == null) return "";
  const delta = Number(after) - Number(before);
  if (!Number.isFinite(delta) || delta === 0) return "";
  return delta > 0 ? "pos" : "neg";
}

function ensureSelection(catalog) {
  if (appState.tuneReady) return;
  appState.tuneMarketIds = catalog.markets.map((market) => market.id);
  appState.tuneStrategies = catalog.strategies.slice();
  appState.tuneParameter = catalog.parameters[0]?.key || "atr_n";
  const row = catalog.parameters.find((item) => item.key === appState.tuneParameter);
  appState.tuneValue = row ? String(row.value) : "";
  if (!RANGES.includes(appState.tuneRange)) appState.tuneRange = "1Y";
  appState.tuneReady = true;
}

function statusText(message) {
  const el = document.getElementById("tune-status");
  if (el) el.textContent = message || "";
}

async function postJson(path, body) {
  const res = await fetch(path, {
    method: "POST",
    credentials: "include",
    cache: "no-store",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(body),
  });
  let data = {};
  try {
    data = await res.json();
  } catch {
    data = {};
  }
  if (!res.ok) {
    const error = new Error(data.detail || String(res.status));
    error.status = res.status;
    error.detail = data.detail;
    throw error;
  }
  return data;
}

function errorText(error) {
  if (error.detail === "local_only") return t("tune.localOnly");
  if (error.status === 409 || error.detail === "refresh_locked") return t("tune.lockBusy");
  return t("tune.failed");
}

function controlsHtml() {
  const catalog = appState.tuneCatalog;
  const markets = catalog.markets.map((market) => {
    const checked = appState.tuneMarketIds.includes(market.id) ? " checked" : "";
    return `<label class="tune-check"><input type="checkbox" data-market="${esc(market.id)}"${checked}>${esc(marketShortName(market.id))}</label>`;
  }).join("");
  const books = catalog.strategies.map((name) => {
    const checked = appState.tuneStrategies.includes(name) ? " checked" : "";
    return `<label class="tune-check"><input type="checkbox" data-book="${esc(name)}"${checked}>${esc(t(`tune.book.${name}`))}</label>`;
  }).join("");
  const options = catalog.parameters.map((row) => {
    const selected = row.key === appState.tuneParameter ? " selected" : "";
    return `<option value="${esc(row.key)}"${selected}>${esc(t(`tune.param.${row.key}`))}</option>`;
  }).join("");
  const row = paramRow();
  const hint = row ? `${row.min}–${row.max}` : "";
  return `
    <div class="tune-controls">
      <fieldset class="tune-field">
        <legend>${esc(t("tune.markets"))}</legend>
        <div class="tune-checks">${markets}</div>
      </fieldset>
      <fieldset class="tune-field">
        <legend>${esc(t("tune.books"))}</legend>
        <div class="tune-checks">${books}</div>
      </fieldset>
      <label class="tune-param">${esc(t("tune.parameter"))}
        <select id="tune-parameter">${options}</select>
      </label>
      <label class="tune-param">${esc(t("tune.value"))}
        <input id="tune-value" type="number" step="1" inputmode="numeric" value="${esc(appState.tuneValue)}" aria-describedby="tune-hint">
        <span id="tune-hint" class="muted">${esc(hint)}</span>
      </label>
      <div class="tune-actions">
        <button type="button" class="btn-refresh" id="tune-confirm">${esc(t("tune.confirm"))}</button>
        <button type="button" class="btn-refresh" id="tune-keep">${esc(t("tune.keep"))}</button>
        <button type="button" class="btn-refresh" id="tune-discard">${esc(t("tune.discard"))}</button>
      </div>
    </div>
    <p id="tune-status" class="muted"></p>`;
}

function rangeHtml() {
  const pills = RANGES.map((range) => (
    `<button type="button" data-range="${range}" class="${range === appState.tuneRange ? "active" : ""}">${esc(t(`range.${range}`))}</button>`
  )).join("");
  return `<div class="range-pills chart-range-pills" id="tune-ranges">${pills}</div>`;
}

function metricHtml(key, labelKey, format, pack, colorDelta) {
  const before = pack?.before?.metrics?.[key];
  const after = pack?.after?.metrics?.[key];
  const cls = colorDelta ? deltaClass(before, after) : "";
  return `<div class="tune-metric">
    <span class="label">${esc(t(labelKey))}</span>
    <span class="value">${esc(t("tune.before"))} ${esc(fmtMetric(format, before))}</span>
    <span class="value">${esc(t("tune.after"))} ${esc(fmtMetric(format, after))}</span>
    <span class="value ${cls}">${esc(t("tune.delta"))} ${esc(fmtDelta(format, before, after))}</span>
  </div>`;
}

function benchmarkHtml(key, labelKey, format, pack) {
  const metrics = pack?.before?.metrics;
  const value = metrics?.[key];
  const cls = signedClass(value);
  return `<div class="tune-metric">
    <span class="label">${esc(t(labelKey))}</span>
    <span class="value ${cls}">${esc(fmtMetric(format, value))}</span>
  </div>`;
}

function cardsHtml() {
  const payload = appState.tunePayload;
  if (!payload) return "";
  const range = appState.tuneRange;
  return payload.cards.map((card, index) => {
    const title = `${marketShortName(card.market_id)} · ${t(`tune.book.${card.strategy}`)}`;
    if (card.error) {
      return `<article class="tune-card"><h3>${esc(title)}</h3><p class="muted">${esc(t("tune.emptyBars"))}</p></article>`;
    }
    const pack = card.windows?.[range];
    const compared = COMPARED.map(([key, label, format, colorDelta]) => metricHtml(key, label, format, pack, colorDelta)).join("");
    const benchmark = BENCHMARK.map(([key, label, format]) => benchmarkHtml(key, label, format, pack)).join("");
    const metrics = compared + benchmark;
    return `<article class="tune-card">
      <h3>${esc(title)}</h3>
      <div class="tune-metrics">${metrics}</div>
      <div id="tune-chart-${index}" class="chart tune-chart"></div>
    </article>`;
  }).join("");
}

function align(pack, dates) {
  const byDate = new Map((pack?.dates || []).map((date, index) => [date, pack.curve[index]]));
  return dates.map((date) => (byDate.has(date) ? byDate.get(date) : null));
}

function paintCharts() {
  const payload = appState.tunePayload;
  if (!payload || typeof echarts === "undefined") return;
  const range = appState.tuneRange;
  const theme = chartTheme();
  payload.cards.forEach((card, index) => {
    if (card.error) return;
    const pack = card.windows?.[range];
    if (!pack) return;
    const chart = ensureChart(`tune-chart-${index}`);
    if (!chart) return;
    const dates = [...new Set([...(pack.before?.dates || []), ...(pack.after?.dates || [])])].sort();
    chart.setOption({
      backgroundColor: theme.chartBg,
      grid: { left: 64, right: 24, top: 28, bottom: 28 },
      legend: { top: 0, textStyle: { color: theme.text, fontSize: 11 } },
      tooltip: {
        trigger: "axis",
        backgroundColor: theme.surface,
        borderColor: theme.border,
        textStyle: { color: theme.text, fontSize: 12 },
        valueFormatter: (value) => fmtMetric("pct", value),
      },
      xAxis: { type: "category", data: dates, ...axisCommon(), splitLine: { show: false } },
      yAxis: {
        type: "value",
        scale: true,
        ...axisCommon(),
        axisLabel: {
          color: theme.axis,
          fontSize: 11,
          formatter: (value) => `${(Number(value) * 100).toFixed(1)}%`,
        },
      },
      series: [
        {
          type: "line",
          name: t("tune.before"),
          data: align(pack.before, dates),
          showSymbol: false,
          lineStyle: { color: theme.lineSecondary, width: theme.lineWidthSecondary, type: "dashed" },
          itemStyle: { color: theme.lineSecondary },
        },
        {
          type: "line",
          name: t("tune.after"),
          data: align(pack.after, dates),
          showSymbol: false,
          lineStyle: { color: theme.linePrimary, width: theme.lineWidthPrimary },
          itemStyle: { color: theme.linePrimary },
        },
      ],
    }, { notMerge: true });
    requestAnimationFrame(() => chart.resize());
  });
}

function syncButtons() {
  const confirm = document.getElementById("tune-confirm");
  const keep = document.getElementById("tune-keep");
  const discard = document.getElementById("tune-discard");
  if (confirm) confirm.disabled = !canConfirm();
  if (keep) keep.disabled = !sameConfirmed();
  if (discard) discard.disabled = appState.tuneBusy || (!appState.tunePayload && !appState.tuneConfirmed);
}

function clearTuneCharts() {
  appState.charts = appState.charts.filter((chart) => {
    const id = chart.getDom?.()?.id || "";
    if (!String(id).startsWith("tune-chart")) return true;
    chart.dispose();
    return false;
  });
}

function paintBoard() {
  const root = document.getElementById("tune-root");
  if (!root || !appState.tuneCatalog) return;
  clearTuneCharts();
  root.innerHTML = `${controlsHtml()}<div class="tune-range">${rangeHtml()}</div><div id="tune-cards">${cardsHtml()}</div>`;
  bindControls();
  paintCharts();
  syncButtons();
}

function bindControls() {
  document.querySelectorAll("#tune-root input[data-market]").forEach((input) => {
    input.onchange = () => {
      const id = input.dataset.market;
      const ids = new Set(appState.tuneMarketIds);
      if (input.checked) ids.add(id);
      else ids.delete(id);
      const order = appState.tuneCatalog.markets.map((market) => market.id);
      appState.tuneMarketIds = order.filter((marketId) => ids.has(marketId));
      syncButtons();
    };
  });
  document.querySelectorAll("#tune-root input[data-book]").forEach((input) => {
    input.onchange = () => {
      const name = input.dataset.book;
      const names = new Set(appState.tuneStrategies);
      if (input.checked) names.add(name);
      else names.delete(name);
      appState.tuneStrategies = appState.tuneCatalog.strategies.filter((strategy) => names.has(strategy));
      syncButtons();
    };
  });
  const select = document.getElementById("tune-parameter");
  if (select) {
    select.onchange = () => {
      appState.tuneParameter = select.value;
      const row = paramRow();
      appState.tuneValue = row ? String(row.value) : "";
      appState.tunePayload = null;
      appState.tuneConfirmed = null;
      paintBoard();
    };
  }
  const value = document.getElementById("tune-value");
  if (value) {
    value.oninput = () => {
      appState.tuneValue = value.value;
      syncButtons();
    };
  }
  document.getElementById("tune-confirm")?.addEventListener("click", confirmDraft);
  document.getElementById("tune-keep")?.addEventListener("click", keepDraft);
  document.getElementById("tune-discard")?.addEventListener("click", discardDraft);
  document.querySelectorAll("#tune-ranges button[data-range]").forEach((button) => {
    button.onclick = () => {
      appState.tuneRange = button.dataset.range;
      paintBoard();
    };
  });
}

async function confirmDraft() {
  if (!canConfirm()) return;
  const body = selectionBody();
  appState.tuneBusy = true;
  syncButtons();
  statusText(t("tune.busy"));
  try {
    appState.tunePayload = await postJson("/api/tune/preview", body);
    appState.tuneConfirmed = body;
    statusText("");
  } catch (error) {
    statusText(errorText(error));
  } finally {
    appState.tuneBusy = false;
    paintBoard();
  }
}

async function keepDraft() {
  if (!sameConfirmed()) return;
  const saved = appState.tuneConfirmed;
  appState.tuneBusy = true;
  syncButtons();
  statusText(t("tune.busy"));
  try {
    const written = await postJson("/api/tune/keep", {
      parameter: saved.parameter,
      value: saved.value,
    });
    const row = paramRow();
    if (row && row.key === written.parameter) row.value = written.value;
    appState.tuneValue = String(written.value);
    appState.tunePayload = null;
    appState.tuneConfirmed = null;
    showToast(t("tune.rebuilt"));
    statusText("");
  } catch (error) {
    statusText(errorText(error));
  } finally {
    appState.tuneBusy = false;
    paintBoard();
  }
}

function discardDraft() {
  const row = paramRow();
  appState.tuneValue = row ? String(row.value) : "";
  appState.tunePayload = null;
  appState.tuneConfirmed = null;
  statusText("");
  paintBoard();
}

export async function renderTune() {
  const stamp = (appState.tuneRenderStamp = (appState.tuneRenderStamp || 0) + 1);
  const app = document.getElementById("app");
  if (!isAdmin()) {
    app.innerHTML = `<section class="board-panel"><p>${esc(t("tune.needAdmin"))}</p></section>`;
    return;
  }
  app.innerHTML = `<section class="board-panel tune-panel"><h2 class="panel-title">${esc(t("tune.title"))}</h2><div id="tune-root"></div></section>`;
  if (!appState.tuneCatalog) {
    try {
      appState.tuneCatalog = await api("/api/tune/catalog");
    } catch (error) {
      const detail = String(error.message || "");
      const message = detail.includes("403") ? t("tune.localOnly") : t("tune.needAdmin");
      document.getElementById("tune-root").innerHTML = `<p>${esc(message)}</p>`;
      return;
    }
  }
  if (appState.tuneRenderStamp !== stamp || parseHash().view !== "tune") return;
  ensureSelection(appState.tuneCatalog);
  paintBoard();
}
