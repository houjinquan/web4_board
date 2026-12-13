/** Admin-only local tab: preview several P_V_LINK parameters for one group, then keep or discard. */
import { RANGES, appState } from "./state.js";
import {
  t, api, authHeaders, isAdmin, showToast, marketShortName, parseHash, signedClass, setRefreshUiBusy,
} from "./core.js";
import { chartTheme, ensureChart, axisCommon } from "./charts.js";

const echarts = window.echarts;
let tuneTimer = null;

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

function catalogRows() {
  return appState.tuneCatalog?.parameters || [];
}

function fieldText(row) {
  return String(appState.tuneValues?.[row.key] ?? "").trim();
}

function fieldOk(row) {
  const text = fieldText(row);
  if (!/^-?\d+$/.test(text)) return false;
  const value = Number(text);
  return value >= row.min && value <= row.max;
}

function currentOverrides() {
  const overrides = {};
  catalogRows().forEach((row) => {
    const text = fieldText(row);
    if (text !== String(row.value)) overrides[row.key] = Number(text);
  });
  return overrides;
}

function currentBody() {
  const family = appState.tuneFamily || "p_v_link";
  return {
    group: appState.tuneGroup,
    family,
    variant: family === "p_v_link" ? "" : (appState.tuneVariant || appState.tuneStrategies[0] || "mid"),
    overrides: currentOverrides(),
    markets: appState.tuneMarketIds.slice(),
    strategies: appState.tuneStrategies.slice(),
  };
}

function paramsDirty() {
  return catalogRows().some((row) => fieldText(row) !== String(row.value));
}

function isDirty() {
  return Boolean(appState.tunePayload) || paramsDirty();
}

function canConfirm() {
  if (appState.tuneBusy || appState.tuneKeeping) return false;
  if (!appState.tuneMarketIds.length || !appState.tuneStrategies.length) return false;
  if (!catalogRows().every(fieldOk)) return false;
  return Object.keys(currentOverrides()).length > 0;
}

function sameConfirmed() {
  const saved = appState.tuneConfirmed;
  if (!saved || appState.tuneBusy || appState.tuneKeeping) return false;
  const now = currentBody();
  return JSON.stringify(saved) === JSON.stringify(now);
}

function rememberSelection() {
  const group = appState.tuneGroup;
  appState.tuneSelection[group] = {
    markets: appState.tuneMarketIds.slice(),
    strategies: appState.tuneStrategies.slice(),
    family: appState.tuneFamily || "p_v_link",
    variant: appState.tuneVariant || "mid",
  };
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

function loadSavedValues(catalog) {
  const values = {};
  catalog.parameters.forEach((row) => {
    values[row.key] = String(row.value);
  });
  appState.tuneValues = values;
  appState.tuneValuesGroup = catalog.group;
}

function ensureSelection(catalog) {
  const group = catalog.group;
  if (!appState.tuneSelection[group]) {
    appState.tuneSelection[group] = {
      markets: catalog.defaults.markets.slice(),
      strategies: catalog.defaults.strategies.slice(),
    };
  }
  const saved = appState.tuneSelection[group];
  const allowed = new Set(catalog.strategies || []);
  appState.tuneMarketIds = saved.markets?.length
    ? saved.markets.slice()
    : catalog.defaults.markets.slice();
  saved.markets = appState.tuneMarketIds.slice();
  const strategies = saved.strategies.filter((name) => allowed.has(name));
  appState.tuneStrategies = strategies.length ? strategies : catalog.defaults.strategies.slice();
  saved.strategies = appState.tuneStrategies.slice();
  if (appState.tuneValuesGroup !== group) loadSavedValues(catalog);
  const ranges = tuneRanges();
  if (!ranges.includes(appState.tuneRange)) appState.tuneRange = "1Y";
}

function tuneRanges() {
  const fromCatalog = appState.tuneCatalog?.ranges;
  if (Array.isArray(fromCatalog) && fromCatalog.length) return fromCatalog;
  return RANGES.filter((code) => code !== "ALL");
}

function reportOnlyRanges() {
  const fromCatalog = appState.tuneCatalog?.report_only_ranges;
  if (Array.isArray(fromCatalog)) return fromCatalog;
  return ["OOS"];
}

function isReportOnlyRange(range) {
  return reportOnlyRanges().includes(range);
}

export function enterTunePage() {
  if (appState.tuneSession) return;
  appState.tuneSession = true;
  appState.tuneGroup = "index";
  appState.tuneFamily = "p_v_link";
  appState.tuneVariant = "";
  appState.tuneSelection = {};
  appState.tuneRange = "1Y";
  appState.tunePayload = null;
  appState.tuneConfirmed = null;
  appState.tuneValues = {};
  appState.tuneValuesGroup = "";
}

export function leaveTunePage() {
  appState.tuneSession = false;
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

function bookLabel(name) {
  const family = appState.tuneFamily || "p_v_link";
  if (name === "mid") return t(family === "turtle" ? "detail.overlayTurtleMid" : "detail.overlayDonchianMid");
  if (name === "long") return t(family === "turtle" ? "detail.overlayTurtleLong" : "detail.overlayDonchianLong");
  return t(`tune.book.${name}`);
}

function familyRadios() {
  const family = appState.tuneFamily || "p_v_link";
  const choice = (id, label) => {
    const checked = family === id ? " checked" : "";
    return `<label class="tune-check"><input type="radio" name="tune-family" data-family="${id}"${checked}>${esc(t(label))}</label>`;
  };
  return `<fieldset class="tune-field"><legend>${esc(t("tune.family"))}</legend><div class="tune-checks">${choice("p_v_link", "tune.familyPv")}${choice("donchian", "tune.familyDonchian")}${choice("turtle", "tune.familyTurtle")}</div></fieldset>`;
}

function groupButtons() {
  const locked = appState.tuneKeeping ? " disabled" : "";
  const active = (group) => (group === appState.tuneGroup ? " active" : "");
  return [
    `<button type="button" class="board-tab${active("index")}" data-group="index"${locked}>${esc(t("tabs.index"))}</button>`,
    `<button type="button" class="board-tab${active("us_equity")}" data-group="us_equity"${locked}>${esc(t("tabs.us_equity"))}</button>`,
    `<button type="button" class="board-tab${active("asset")}" data-group="asset"${locked}>${esc(t("tabs.asset"))}</button>`,
    `<button type="button" class="board-tab${active("bond")}" data-group="bond"${locked}>${esc(t("tabs.bond"))}</button>`,
  ].join("");
}

function actionButtons() {
  const locked = appState.tuneKeeping ? " disabled" : "";
  const confirmDisabled = !canConfirm() ? " disabled" : "";
  const keepDisabled = !sameConfirmed() ? " disabled" : "";
  const discardDisabled = appState.tuneBusy || appState.tuneKeeping || !isDirty() ? " disabled" : "";
  return `<div class="tune-actions">
      <button type="button" class="btn-refresh" id="tune-confirm"${confirmDisabled}${locked}>${esc(t("tune.confirm"))}</button>
      <button type="button" class="btn-refresh" id="tune-keep"${keepDisabled}${locked}>${esc(t("tune.keep"))}</button>
      <button type="button" class="btn-refresh" id="tune-discard"${discardDisabled}${locked}>${esc(t("tune.discard"))}</button>
    </div>`;
}

function controlsHtml() {
  const catalog = appState.tuneCatalog;
  const markets = catalog.markets.map((market) => {
    const checked = appState.tuneMarketIds.includes(market.id) ? " checked" : "";
    return `<label class="tune-check"><input type="checkbox" data-market="${esc(market.id)}"${checked}>${esc(marketShortName(market.id))}</label>`;
  }).join("");
  const single = catalog.family && catalog.family !== "p_v_link";
  const books = catalog.strategies.map((name) => {
    const checked = appState.tuneStrategies.includes(name) ? " checked" : "";
    if (single) {
      return `<label class="tune-check"><input type="radio" name="tune-variant" data-variant="${esc(name)}"${checked}>${esc(bookLabel(name))}</label>`;
    }
    return `<label class="tune-check"><input type="checkbox" data-book="${esc(name)}"${checked}>${esc(bookLabel(name))}</label>`;
  }).join("");
  const params = catalog.parameters.map((row) => {
    const bad = !fieldOk(row);
    const hint = bad
      ? t("tune.rangeError", { min: row.min, max: row.max })
      : `${row.min}–${row.max}`;
    return `<label class="tune-param">${esc(t(`tune.param.${row.key}`))}
      <input data-param="${esc(row.key)}" type="number" step="1" inputmode="numeric" value="${esc(appState.tuneValues[row.key] ?? "")}">
      <span class="${bad ? "tune-range-error" : "muted"}">${esc(hint)}</span>
    </label>`;
  }).join("");
  return `
    <div class="subtab-strip" role="tablist">${groupButtons()}</div>
    ${familyRadios()}
    <div class="tune-controls">
      <fieldset class="tune-field">
        <legend>${esc(t("tune.markets"))}</legend>
        <div class="tune-checks">${markets}</div>
      </fieldset>
      <fieldset class="tune-field">
        <legend>${esc(t("tune.books"))}</legend>
        <div class="tune-books-row">
          <div class="tune-checks">${books}</div>
          ${actionButtons()}
        </div>
      </fieldset>
      <div class="tune-params">${params}</div>
    </div>
    <p id="tune-status" class="muted"></p>`;
}

function dialogHtml() {
  return `<div id="tune-switch-dialog" class="auth-modal" hidden>
    <div class="auth-dialog" role="dialog" aria-modal="true">
      <p>${esc(t("tune.switchLose"))}</p>
      <div class="tune-actions">
        <button type="button" class="btn-refresh" data-action="switch-confirm">${esc(t("tune.confirm"))}</button>
        <button type="button" class="btn-refresh" data-action="switch-cancel">${esc(t("tune.cancel"))}</button>
      </div>
    </div>
  </div>`;
}

function rangeHtml() {
  const pills = tuneRanges().map((range) => {
    const active = range === appState.tuneRange ? "active" : "";
    const report = isReportOnlyRange(range) ? " tune-range-oos" : "";
    const title = isReportOnlyRange(range) ? esc(t("tune.oosHint")) : "";
    return `<button type="button" data-range="${range}" class="${active}${report}" title="${title}">${esc(t(`range.${range}`))}</button>`;
  }).join("");
  const note = isReportOnlyRange(appState.tuneRange)
    ? `<p class="muted tune-oos-note">${esc(t("tune.oosHint"))}</p>`
    : "";
  return `<div class="range-pills chart-range-pills" id="tune-ranges">${pills}</div>${note}`;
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
    const title = `${marketShortName(card.market_id)} · ${bookLabel(card.strategy)}`;
    if (card.error) {
      return `<article class="tune-card"><h3>${esc(title)}</h3><p class="muted">${esc(t("tune.emptyBars"))}</p></article>`;
    }
    const pack = card.windows?.[range];
    const compared = COMPARED.map(([key, label, format, colorDelta]) => metricHtml(key, label, format, pack, colorDelta)).join("");
    const benchmark = BENCHMARK.map(([key, label, format]) => benchmarkHtml(key, label, format, pack)).join("");
    return `<article class="tune-card">
      <h3>${esc(title)}</h3>
      <div class="tune-metrics">${compared}${benchmark}</div>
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

function clearTuneCharts() {
  appState.charts = appState.charts.filter((chart) => {
    const id = chart.getDom?.()?.id || "";
    if (!String(id).startsWith("tune-chart")) return true;
    chart.dispose();
    return false;
  });
}

function hideSwitchDialog() {
  const dialog = document.getElementById("tune-switch-dialog");
  if (dialog) dialog.hidden = true;
  appState.tunePendingGroup = "";
}

function showSwitchDialog(next) {
  appState.tunePendingSwitch = next;
  appState.tunePendingGroup = next.group || "";
  const dialog = document.getElementById("tune-switch-dialog");
  if (dialog) dialog.hidden = false;
}

async function applySwitch(next) {
  hideSwitchDialog();
  const group = next.group || appState.tuneGroup;
  if (next.group && next.group !== appState.tuneGroup) rememberSelection();
  appState.tuneGroup = group;
  if (!appState.tuneSelection[group]) {
    appState.tuneSelection[group] = { markets: [], strategies: [], family: "p_v_link", variant: "mid" };
  }
  const saved = appState.tuneSelection[group];
  if (next.family) {
    saved.family = next.family;
    saved.variant = next.family === "p_v_link" ? "mid" : (next.variant || "mid");
    saved.strategies = [];
  }
  if (next.variant && !next.family) {
    saved.family = appState.tuneFamily || saved.family;
    saved.variant = next.variant;
    saved.strategies = [next.variant];
  }
  appState.tuneFamily = saved.family || "p_v_link";
  appState.tuneVariant = appState.tuneFamily === "p_v_link" ? "" : (saved.variant || "mid");
  appState.tuneValuesGroup = "";
  appState.tunePayload = null;
  appState.tuneConfirmed = null;
  appState.tunePendingSwitch = null;
  await renderTune();
}

async function switchGroup(group) {
  await applySwitch({ group });
}

function paintBoard() {
  const root = document.getElementById("tune-root");
  if (!root || !appState.tuneCatalog) return;
  clearTuneCharts();
  root.innerHTML = `${controlsHtml()}<div class="tune-range">${rangeHtml()}</div><div id="tune-cards">${cardsHtml()}</div>${dialogHtml()}`;
  bindControls();
  paintCharts();
}

function bindControls() {
  document.querySelectorAll("#tune-root button[data-group]").forEach((button) => {
    button.onclick = () => {
      if (appState.tuneKeeping) return;
      const group = button.dataset.group;
      if (!group || group === appState.tuneGroup) return;
      if (isDirty()) showSwitchDialog({ group });
      else applySwitch({ group });
    };
  });
  document.querySelectorAll("#tune-root input[data-market]").forEach((input) => {
    input.onchange = () => {
      const id = input.dataset.market;
      const ids = new Set(appState.tuneMarketIds);
      if (input.checked) ids.add(id);
      else ids.delete(id);
      const order = appState.tuneCatalog.markets.map((market) => market.id);
      appState.tuneMarketIds = order.filter((marketId) => ids.has(marketId));
      rememberSelection();
      paintBoard();
    };
  });
  document.querySelectorAll("#tune-root input[data-book]").forEach((input) => {
    input.onchange = () => {
      const name = input.dataset.book;
      const names = new Set(appState.tuneStrategies);
      if (input.checked) names.add(name);
      else names.delete(name);
      appState.tuneStrategies = appState.tuneCatalog.strategies.filter((strategy) => names.has(strategy));
      rememberSelection();
      paintBoard();
    };
  });
  document.querySelectorAll("#tune-root input[data-param]").forEach((input) => {
    input.oninput = () => {
      appState.tuneValues[input.dataset.param] = input.value;
      paintBoard();
      const next = document.querySelector(`#tune-root input[data-param="${input.dataset.param}"]`);
      if (next) {
        next.focus();
        const pos = input.value.length;
        next.setSelectionRange?.(pos, pos);
      }
    };
  });
  document.getElementById("tune-confirm")?.addEventListener("click", confirmDraft);
  document.getElementById("tune-keep")?.addEventListener("click", keepDraft);
  document.getElementById("tune-discard")?.addEventListener("click", discardDraft);
  document.querySelectorAll("#tune-ranges button[data-range]").forEach((button) => {
    button.onclick = () => {
      appState.tuneRange = button.dataset.range;
      paintBoard();
    };
  });
  const dialog = document.getElementById("tune-switch-dialog");
  document.querySelectorAll("#tune-root input[data-family]").forEach((input) => {
    input.onchange = () => {
      const family = input.dataset.family;
      if (!family || family === appState.tuneFamily) return;
      const next = { family, variant: "mid" };
      if (isDirty()) {
        input.checked = false;
        const current = document.querySelector(`#tune-root input[data-family="${appState.tuneFamily || "p_v_link"}"]`);
        if (current) current.checked = true;
        showSwitchDialog(next);
      } else {
        applySwitch(next);
      }
    };
  });
  document.querySelectorAll("#tune-root input[data-variant]").forEach((input) => {
    input.onchange = () => {
      const variant = input.dataset.variant;
      if (!variant || variant === appState.tuneVariant) return;
      const next = { variant };
      if (isDirty()) {
        input.checked = false;
        const current = document.querySelector(`#tune-root input[data-variant="${appState.tuneVariant || "mid"}"]`);
        if (current) current.checked = true;
        showSwitchDialog(next);
      } else {
        applySwitch(next);
      }
    };
  });
  dialog?.querySelector("[data-action=switch-confirm]")?.addEventListener("click", () => {
    const pending = appState.tunePendingSwitch;
    if (pending) applySwitch(pending);
  });
  dialog?.querySelector("[data-action=switch-cancel]")?.addEventListener("click", hideSwitchDialog);
  if (dialog) {
    dialog.onclick = (event) => {
      if (event.target.id === "tune-switch-dialog") hideSwitchDialog();
    };
  }
  if (!appState.tuneEscapeBound) {
    document.addEventListener("keydown", (event) => {
      if (event.key !== "Escape") return;
      const open = document.getElementById("tune-switch-dialog");
      if (open && !open.hidden) hideSwitchDialog();
    });
    appState.tuneEscapeBound = true;
  }
}

async function confirmDraft() {
  if (!canConfirm()) return;
  const body = currentBody();
  appState.tuneBusy = true;
  paintBoard();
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
  const body = currentBody();
  appState.tunePendingKeep = body;
  appState.tuneKeeping = true;
  paintBoard();
  try {
    await postJson("/api/tune/keep", {
      group: body.group,
      family: body.family,
      variant: body.variant,
      overrides: body.overrides,
    });
    if (typeof appState.watchTuneKeep === "function") appState.watchTuneKeep();
    else pollTuneKeep();
  } catch (error) {
    appState.tuneKeeping = false;
    statusText(errorText(error));
    paintBoard();
  }
}

function discardDraft() {
  loadSavedValues(appState.tuneCatalog);
  appState.tunePayload = null;
  appState.tuneConfirmed = null;
  statusText("");
  paintBoard();
}

function applyKept() {
  const pending = appState.tunePendingKeep;
  const catalog = appState.tuneCatalogs?.[pending?.group] || appState.tuneCatalog;
  if (pending && catalog) {
    Object.entries(pending.overrides).forEach(([key, value]) => {
      const row = catalog.parameters.find((item) => item.key === key);
      if (row) row.value = value;
    });
    if (catalog.group === appState.tuneGroup) loadSavedValues(catalog);
  }
  appState.tunePendingKeep = null;
  appState.tunePayload = null;
  appState.tuneConfirmed = null;
}

export async function pollTuneKeep() {
  if (!isAdmin()) return null;
  let status = null;
  try {
    status = await api("/api/tune/status");
  } catch {
    return null;
  }
  if (status.state === "running" || (appState.tuneKeeping && status.state === "idle")) {
    appState.tuneKeeping = true;
    if (status.state !== "running") {
      appState.tuneIdlePolls = (appState.tuneIdlePolls || 0) + 1;
      if (appState.tuneIdlePolls > 5) {
        appState.tuneKeeping = false;
        appState.tuneIdlePolls = 0;
        setRefreshUiBusy(false, "");
        if (parseHash().view === "tune") paintBoard();
        return status;
      }
      clearTimeout(tuneTimer);
      tuneTimer = setTimeout(() => {
        if (typeof appState.watchTuneKeep === "function") appState.watchTuneKeep();
        else pollTuneKeep();
      }, 2000);
      return status;
    }
    appState.tuneIdlePolls = 0;
    const progress = status.progress || { done: 0, total: 0 };
    const item = status.item_id ? marketShortName(status.item_id) : "";
    setRefreshUiBusy(true, t("tune.keeping", {
      page: t(`tabs.${status.group}`),
      done: progress.done,
      total: progress.total,
      item,
    }), { mode: "running" });
    clearTimeout(tuneTimer);
    tuneTimer = setTimeout(() => {
      if (typeof appState.watchTuneKeep === "function") appState.watchTuneKeep();
      else pollTuneKeep();
    }, 2000);
    return status;
  }
  clearTimeout(tuneTimer);
  if (status.state === "done" && appState.tuneKeeping) {
    applyKept();
    appState.tuneKeeping = false;
    setRefreshUiBusy(false, "");
    showToast(t("tune.rebuilt"));
    if (parseHash().view === "tune") paintBoard();
    return status;
  }
  if (status.state === "failed" && appState.tuneKeeping) {
    appState.tuneKeeping = false;
    setRefreshUiBusy(true, t("tune.failed"), { mode: "failed" });
    if (parseHash().view === "tune") paintBoard();
    return status;
  }
  return status;
}

async function loadCatalog(group) {
  if (!appState.tuneCatalogs) appState.tuneCatalogs = {};
  const saved = appState.tuneSelection?.[group];
  const family = saved?.family || "p_v_link";
  const variant = family === "p_v_link" ? "" : (saved?.variant || "mid");
  appState.tuneFamily = family;
  appState.tuneVariant = variant;
  const key = `${group}|${family}|${variant}`;
  if (!appState.tuneCatalogs[key]) {
    const query = new URLSearchParams({ group, family, variant: variant || "mid" });
    appState.tuneCatalogs[key] = await api(`/api/tune/catalog?${query}`);
  }
  appState.tuneCatalog = appState.tuneCatalogs[key];
  ensureSelection(appState.tuneCatalog);
}

export async function renderTune() {
  const stamp = (appState.tuneRenderStamp = (appState.tuneRenderStamp || 0) + 1);
  const app = document.getElementById("app");
  if (!isAdmin()) {
    const loginHint = appState.token
      ? ""
      : ` <button type="button" class="auth-link" id="perm-login">${esc(t("auth.login"))}</button>`;
    app.innerHTML = `<section class="board-panel perm-denied"><p>${esc(t("auth.insufficientPermission"))}${loginHint}</p></section>`;
    document.getElementById("perm-login")?.addEventListener("click", () => {
      document.getElementById("auth-account")?.querySelector("button")?.click();
    });
    return;
  }
  enterTunePage();
  app.innerHTML = `<section class="board-panel tune-panel"><div id="tune-root"></div></section>`;
  try {
    await loadCatalog(appState.tuneGroup || "index");
  } catch (error) {
    const detail = String(error.message || "");
    const message = detail.includes("403") ? t("tune.localOnly") : t("tune.needAdmin");
    document.getElementById("tune-root").innerHTML = `<p>${esc(message)}</p>`;
    return;
  }
  if (appState.tuneRenderStamp !== stamp || parseHash().view !== "tune") return;
  paintBoard();
}
