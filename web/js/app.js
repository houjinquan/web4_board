/** Board entry: hash routing, refresh polling, boot. */
import {
  DEFAULT_MARKET_ID, DEFAULT_OPTION_TICKER, FAMILY_TAB, REFRESH_STALE_MS, appState, hub,
  restoreSessionUi, saveSessionUi,
} from "./state.js";
import {
  t, api, authHeaders, parseHash, renderHeader, bindAuthModal, restoreSession,
  detectLang, loadI18n, showToast, parseBjMs, setRefreshUiBusy, syncStickyOffsets,
  renderRefreshMenu, refreshStatusText, skipNames, marketBoard,
} from "./core.js";
import { disposeCharts, refitAllLegendCharts } from "./charts.js";
import { renderHome, renderMarketDetail, loadSeries } from "./risk.js";
import { redirectMacroDetail, renderMacroTable } from "./macro.js";
import { renderOptionsBoard, loadOptionsSeries } from "./options.js";
import { renderTune } from "./tune.js";

let carrySkips = [];

function withCarry(status) {
  const skipped = [...carrySkips, ...((status && status.skipped) || [])];
  const unique = [];
  skipped.forEach((key) => {
    if (key && !unique.includes(key)) unique.push(key);
  });
  return { ...(status || {}), skipped: unique };
}

function settleRefreshBanner(final, announceAllSkipped) {
  const announce = announceAllSkipped == null
    ? Boolean(final && final.skipped_only)
    : Boolean(announceAllSkipped);
  const merged = withCarry(final);
  if (announce && merged.skipped.length) {
    setRefreshUiBusy(false, t("refresh.doneSkipped", { names: skipNames(merged.skipped) }), { showBanner: true });
  } else {
    setRefreshUiBusy(false, "");
  }
}

async function postRefresh(scope, marketId, board, force) {
  /** 管理员触发全部、单板或单市场刷新。指数板的利率由服务端追加。 */
  let body;
  if (scope === "all") body = { scope: "all", force: Boolean(force) };
  else if (scope === "board") body = { scope: "board", board, force: Boolean(force) };
  else body = { scope: "market", market_id: marketId, force: true };
  const res = await fetch("/api/refresh", {
    method: "POST",
    credentials: "include",
    cache: "no-store",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(body),
  });
  return res;
}

async function getRefreshStatus() {
  return api("/api/refresh/status");
}

async function postMacroRefresh(tab, force) {
  const body = {};
  if (tab) body.tab = tab;
  if (force) body.force = true;
  return fetch("/api/macro/refresh", {
    method: "POST",
    credentials: "include",
    cache: "no-store",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(body),
  });
}

async function getMacroRefreshStatus() {
  return api("/api/macro/refresh/status");
}

async function postOptionsRefresh(ticker, force) {
  const body = {};
  if (ticker) body.ticker = ticker;
  if (force) body.force = true;
  return fetch("/api/options/refresh", {
    method: "POST",
    credentials: "include",
    cache: "no-store",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(body),
  });
}

async function getOptionsRefreshStatus() {
  return api("/api/options/refresh/status");
}

async function pollOptionsRefreshUntilDone({ showBanner = true } = {}) {
  try {
    const status = await getOptionsRefreshStatus();
    const start = parseBjMs(status && status.started_at_bj) ?? appState.optionsRefreshPollStartedAt;
    if (status.state === "running" && start != null && Date.now() - start >= REFRESH_STALE_MS) {
      return { ...status, state: "failed", error: "timeout" };
    }
    if (status.state === "running") {
      setRefreshUiBusy(true, refreshStatusText(withCarry(status)), { showBanner });
    }
    if (status.state === "done" || status.state === "failed" || status.state === "idle") {
      return status;
    }
    return new Promise((resolve) => {
      appState.optionsRefreshPollTimer = setTimeout(async () => {
        resolve(await pollOptionsRefreshUntilDone({ showBanner }));
      }, 2000);
    });
  } catch (err) {
    return { state: "failed", error: err && err.message ? err.message : String(err) };
  }
}

async function startOptionsRefresh(ticker, { quietBanner = false, quiet = false, force = false } = {}) {
  if (appState.optionsRefreshPollTimer) clearTimeout(appState.optionsRefreshPollTimer);
  appState.optionsRefreshPollStartedAt = Date.now();
  setRefreshUiBusy(
    true,
    quietBanner ? "" : refreshStatusText({
      page: "options",
      item_id: ticker || "",
      progress: { done: 0, total: ticker ? 1 : 0 },
    }),
    { showBanner: !quietBanner },
  );
  const res = await postOptionsRefresh(ticker, force);
  if (res.status === 401 || res.status === 403) {
    setRefreshUiBusy(false, "");
    appState.optionsRefreshPollStartedAt = null;
    showToast(t("auth.needAdmin"));
    return { state: "failed", error: "auth" };
  }
  if (res.status === 409) {
    showToast(t("refresh.busy"));
    setRefreshUiBusy(false, "");
    appState.optionsRefreshPollStartedAt = null;
    return { state: "failed", error: "busy" };
  }
  if (!res.ok && res.status !== 202) {
    setRefreshUiBusy(false, "");
    appState.optionsRefreshPollStartedAt = null;
    showToast(t("refresh.failed", { error: res.status }));
    return { state: "failed", error: String(res.status) };
  }
  if (!quietBanner) await applyRefreshBanner(res);
  const final = await pollOptionsRefreshUntilDone({ showBanner: !quietBanner });
  appState.optionsRefreshPollStartedAt = null;
  if (final.state === "done") {
    if (quiet) setRefreshUiBusy(false, "");
    else settleRefreshBanner(final);
    try {
      appState.optionsSummaryCache = await api("/api/options");
    } catch (err) {
      console.error(err);
    }
    await routeTo();
    if (!quiet) showToast(t("refresh.done"));
  } else if (final.state === "failed") {
    if (!quiet) toastRefreshFinal(final);
    else setRefreshUiBusy(false, "");
  } else {
    setRefreshUiBusy(false, "");
  }
  return final;
}

async function pollMacroRefreshUntilDone({ showBanner = true } = {}) {
  try {
    const status = await getMacroRefreshStatus();
    const start = parseBjMs(status && status.started_at_bj) ?? appState.macroRefreshPollStartedAt;
    if (status.state === "running" && start != null && Date.now() - start >= REFRESH_STALE_MS) {
      return { ...status, state: "failed", error: "timeout" };
    }
    if (status.state === "running") {
      setRefreshUiBusy(true, refreshStatusText(withCarry(status)), { showBanner });
    }
    if (status.state === "done" || status.state === "failed" || status.state === "idle") {
      return status;
    }
    return new Promise((resolve) => {
      appState.macroRefreshPollTimer = setTimeout(async () => {
        resolve(await pollMacroRefreshUntilDone({ showBanner }));
      }, 2000);
    });
  } catch (err) {
    return { state: "failed", error: err && err.message ? err.message : String(err) };
  }
}

async function startMacroRefresh(tab, { quietBanner = false, force = false, priorAllSkipped = null } = {}) {
  if (appState.macroRefreshPollTimer) clearTimeout(appState.macroRefreshPollTimer);
  appState.macroRefreshPollStartedAt = Date.now();
  setRefreshUiBusy(
    true,
    quietBanner ? "" : refreshStatusText({ page: "macro", progress: { done: 0, total: 1 } }),
    { showBanner: !quietBanner },
  );
  const res = await postMacroRefresh(tab, force);
  if (res.status === 401 || res.status === 403) {
    setRefreshUiBusy(false, "");
    appState.macroRefreshPollStartedAt = null;
    showToast(t("auth.needAdmin"));
    return { state: "failed", error: "auth" };
  }
  if (res.status === 409) {
    showToast(t("refresh.busy"));
    setRefreshUiBusy(false, "");
    appState.macroRefreshPollStartedAt = null;
    return { state: "failed", error: "busy" };
  }
  if (!res.ok && res.status !== 202) {
    setRefreshUiBusy(false, "");
    appState.macroRefreshPollStartedAt = null;
    showToast(t("refresh.failed", { error: res.status }));
    return { state: "failed", error: String(res.status) };
  }
  if (!quietBanner) await applyRefreshBanner(res);
  const final = await pollMacroRefreshUntilDone({ showBanner: !quietBanner });
  appState.macroRefreshPollStartedAt = null;
  if (final.state === "done") {
    const announce = priorAllSkipped == null ? null : Boolean(priorAllSkipped && final.skipped_only);
    settleRefreshBanner(final, announce);
    try {
      appState.macroSummaryCache = await api("/api/macro/summary");
    } catch (err) {
      console.error(err);
    }
    appState.macroDetailCache = null;
    appState.macroFamilyCache = {};
    await routeTo();
    showToast(t("refresh.done"));
  } else if (final.state === "failed") {
    toastRefreshFinal(final);
  }
  return final;
}

async function startCombinedRefresh() {
  carrySkips = [];
  const volFinal = await startRefresh("all", null, { quiet: true, force: false });
  if (volFinal.state !== "done") {
    carrySkips = [];
    toastRefreshFinal(volFinal);
    return;
  }
  carrySkips = [...(volFinal.skipped || [])];
  const optFinal = await startOptionsRefresh(null, { quiet: true, force: false });
  if (optFinal.state !== "done") {
    carrySkips = [];
    toastRefreshFinal(optFinal);
    return;
  }
  carrySkips = [...carrySkips, ...(optFinal.skipped || [])];
  const prior = Boolean(volFinal.skipped_only && optFinal.skipped_only);
  await startMacroRefresh(null, { force: false, priorAllSkipped: prior });
  carrySkips = [];
}

function startCurrentTabRefresh() {
  carrySkips = [];
  const route = parseHash();
  if (route.view === "options") return startOptionsRefresh(null, { force: true });
  if (route.view === "macro") return startMacroRefresh(route.tab, { force: true });
  const board = marketBoard(route.id || DEFAULT_MARKET_ID);
  return startRefresh("board", null, { board, force: true });
}

async function applyRefreshBanner(res) {
  try {
    const started = await res.json();
    setRefreshUiBusy(true, refreshStatusText(withCarry(started)), { showBanner: true });
  } catch (err) {
    console.error(err);
  }
}

function isRefreshTimedOut(status) {
  const start = parseBjMs(status && status.started_at_bj) ?? appState.refreshPollStartedAt;
  if (start == null) return false;
  return Date.now() - start >= REFRESH_STALE_MS;
}

function toastRefreshFinal(final) {
  if (final.state !== "failed") return;
  if (final.error === "timeout") {
    setRefreshUiBusy(false, "");
    showToast(t("refresh.timeout"));
    return;
  }
  const text = refreshStatusText(final, { failed: true });
  setRefreshUiBusy(false, text);
  showToast(text);
}

async function pollRefreshUntilDone({ showBanner = true } = {}) {
  /** 每 2 秒轮询 /api/refresh/status，直到 done/failed/idle，或超时/出错。 */
  try {
    const status = await getRefreshStatus();
    if (status.state === "running" && isRefreshTimedOut(status)) {
      return { ...status, state: "failed", error: "timeout" };
    }
    if (status.state === "running") {
      setRefreshUiBusy(true, refreshStatusText(withCarry(status)), { showBanner });
    }
    if (status.state === "done" || status.state === "failed" || status.state === "idle") {
      return status;
    }
    return new Promise((resolve) => {
      appState.refreshPollTimer = setTimeout(async () => {
        resolve(await pollRefreshUntilDone({ showBanner }));
      }, 2000);
    });
  } catch (err) {
    return { state: "failed", error: err && err.message ? err.message : String(err) };
  }
}

async function reloadAfterRefresh(scope, marketId, board) {
  /** 全量或指数板会改日度利率，需要重拉宏观缓存；个股和资产板不动。 */
  appState.summaryCache = await api("/api/summary");
  const reloadMacro = scope === "all" || (scope === "board" && board === "index");
  if (reloadMacro) {
    try {
      appState.macroSummaryCache = await api("/api/macro/summary");
      appState.macroDetailCache = null;
      appState.macroFamilyCache = {};
    } catch (err) {
      console.error(err);
    }
  }
  renderHeader();
  const route = parseHash();
  if (route.view === "home") {
    renderHome();
  } else if (route.view === "market" && route.id) {
    if (scope === "all" || scope === "board" || route.id === marketId) {
      appState.detailCache = await api(`/api/markets/${route.id}`);
      renderMarketDetail();
      await loadSeries();
    }
  } else if (reloadMacro && (route.view === "macro" || route.view === "macro-detail")) {
    await routeTo();
  }
}

async function startRefresh(scope, marketId, { quiet = false, quietBanner = false, board = null, force = false } = {}) {
  /** 点刷新：409 表示已有任务；完成后重拉 summary/详情。 */
  const boardId = scope === "board" ? (board || marketId) : null;
  if (appState.refreshPollTimer) clearTimeout(appState.refreshPollTimer);
  appState.refreshPollStartedAt = Date.now();
  const showBanner = !quietBanner;
  setRefreshUiBusy(
    true,
    showBanner ? refreshStatusText(withCarry({
      page: scope === "board" ? (board || "vol") : "vol",
      item_id: scope === "board" ? "" : (marketId || ""),
      progress: { done: 0, total: scope === "all" || scope === "board" ? 0 : 1 },
    })) : "",
    { showBanner },
  );
  const res = await postRefresh(scope, marketId, boardId, scope === "market" ? true : force);
  if (res.status === 401 || res.status === 403) {
    setRefreshUiBusy(false, "");
    appState.refreshPollStartedAt = null;
    if (!quiet) showToast(t("auth.needAdmin"));
    return { state: "failed", error: "auth" };
  }
  if (res.status === 409) {
    if (!quiet) showToast(t("refresh.busy"));
    setRefreshUiBusy(false, "");
    appState.refreshPollStartedAt = null;
    return { state: "failed", error: "busy" };
  }
  if (!res.ok && res.status !== 202) {
    setRefreshUiBusy(false, "");
    appState.refreshPollStartedAt = null;
    if (!quiet) showToast(t("refresh.failed", { error: res.status }));
    return { state: "failed", error: String(res.status) };
  }
  if (showBanner) await applyRefreshBanner(res);
  const final = await pollRefreshUntilDone({ showBanner });
  appState.refreshPollStartedAt = null;
  if (final.state === "done") {
    if (quiet) setRefreshUiBusy(false, "");
    else settleRefreshBanner(final);
    await reloadAfterRefresh(scope, marketId, boardId);
    if (!quiet) showToast(t("refresh.done"));
  } else if (final.state === "failed" && !quiet) {
    toastRefreshFinal(final);
  }
  return final;
}

function bindRefreshMenu() {
  const btn = document.getElementById("refresh-menu-btn");
  const dropdown = document.getElementById("refresh-dropdown");
  if (!btn || !dropdown || btn.dataset.bound) return;
  btn.dataset.bound = "1";
  btn.onclick = (e) => {
    e.stopPropagation();
    const open = dropdown.hidden;
    dropdown.hidden = !open;
    btn.setAttribute("aria-expanded", String(open));
  };
  dropdown.querySelectorAll(".refresh-dropdown-item").forEach((item) => {
    item.onclick = (e) => {
      e.stopPropagation();
      dropdown.hidden = true;
      btn.setAttribute("aria-expanded", "false");
      const action = item.dataset.action;
      if (action === "tab") startCurrentTabRefresh();
      else if (action === "combined") startCombinedRefresh();
      else if (action === "vol") startRefresh("all", null, { force: false });
      else if (action === "options") startOptionsRefresh();
      else if (action === "macro") startMacroRefresh();
    };
  });
  document.addEventListener("click", () => {
    dropdown.hidden = true;
    btn.setAttribute("aria-expanded", "false");
  });
}

function render() {
  /** 按 hash 画首页、宏观、期权或市场详情（不重新请求）。 */
  disposeCharts();
  renderHeader();
  const route = parseHash();
  if (route.view === "market") renderMarketDetail();
  else if (route.view === "options") renderOptionsBoard(route.ticker);
  else if (route.view === "macro") renderMacroTable(route.tab);
  else if (route.view === "macro-detail") redirectMacroDetail(route.id);
  else if (route.view === "tune") renderTune();
  else renderHome();
}

function boardKey(route) {
  if (route.view === "market" || route.view === "home") {
    return `sentiment:${marketBoard(route.id || DEFAULT_MARKET_ID)}`;
  }
  if (route.view === "options") return `options:${route.ticker || ""}`;
  if (route.view === "tune") return "tune";
  if (route.view === "macro") return `macro:${route.tab || ""}`;
  return "";
}

async function setLang(id) {
  if (id === appState.lang) return;
  await loadI18n(id);
  localStorage.setItem("web4_board_lang", id);
  render();
}

async function init() {
  /** 启动：语言、会话、summary；若刷新正在跑则继续轮询。 */
  appState.lang = detectLang();
  await loadI18n(appState.lang);
  restoreSessionUi();
  bindAuthModal();
  await restoreSession();
  bindRefreshMenu();
  renderRefreshMenu();
  renderHeader();
  window.addEventListener("pagehide", saveSessionUi);
  document.getElementById("app").innerHTML = `
    <section class="board-panel">
      <div class="summary-strip">${"<div class='skeleton-card'></div>".repeat(4)}</div>
      <div class="split-panel">
        <div class="split-chart"><div class="skeleton-card skeleton-chart"></div></div>
        <div class="split-table"><div class="skeleton-card skeleton-table"></div></div>
      </div>
    </section>`;
  try {
    appState.summaryCache = await api("/api/summary");
  } catch (err) {
    const meta = document.getElementById("page-meta");
    if (meta) meta.textContent = t("detail.errorMissing");
    console.error(err);
    renderHeader();
    return;
  }
  const st = await getRefreshStatus();
  if (st.state === "running") {
    appState.refreshPollStartedAt = parseBjMs(st.started_at_bj) || Date.now();
    pollRefreshUntilDone().then(async (final) => {
      setRefreshUiBusy(false, "");
      appState.refreshPollStartedAt = null;
      if (final.state === "done") {
        await reloadAfterRefresh(st.scope, st.market_id, st.board);
        showToast(t("refresh.done"));
      } else if (final.state === "failed") {
        toastRefreshFinal(final);
      }
    }).catch(() => {
      setRefreshUiBusy(false, "");
      appState.refreshPollStartedAt = null;
    });
  }
  await routeTo();
}

async function routeTo() {
  /** hash 变化时拉详情 cache 再 render。 */
  const route = parseHash();
  const key = boardKey(route);
  if (key && key !== appState.lastBoardKey) {
    if (appState.lastBoardKey && key.startsWith("sentiment:")) {
      appState.riskChartCollapsed = false;
    }
    appState.lastBoardKey = key;
  }
  if (route.view === "market") {
    try {
      if (!appState.detailCache || appState.detailCache.id !== route.id) {
        appState.detailCache = await api(`/api/markets/${route.id}`);
      }
    } catch (err) {
      console.error(err);
      appState.detailCache = null;
    }
  } else if (route.view === "options") {
    appState.detailCache = null;
    appState.optionsFocusTicker = (route.ticker || DEFAULT_OPTION_TICKER).toUpperCase();
    try {
      appState.optionsSummaryCache = await api("/api/options");
    } catch (err) {
      console.error(err);
    }
    if (!route.ticker) {
      const summary = appState.optionsSummaryCache;
      location.replace(`#/options/${summary?.default || DEFAULT_OPTION_TICKER}`);
      return;
    }
  } else if (route.view === "macro") {
    appState.detailCache = null;
    appState.macroDetailCache = null;
    const prevTab = appState.macroFocusId && FAMILY_TAB[appState.macroFocusId];
    if (prevTab && prevTab !== route.tab) {
      appState.macroFocusId = null;
      appState.macroScrollSeries = null;
      appState.macroPendingScroll = false;
    }
    if (!appState.macroSummaryCache) {
      try {
        appState.macroSummaryCache = await api("/api/macro/summary");
      } catch (err) {
        console.error(err);
        appState.macroSummaryCache = null;
      }
    }
  } else if (route.view === "macro-detail") {
    appState.detailCache = null;
    redirectMacroDetail(route.id);
    return;
  } else if (route.view === "tune") {
    appState.detailCache = null;
  } else {
    location.replace(`#/m/${DEFAULT_MARKET_ID}`);
    return;
  }
  saveSessionUi();
  render();
}

hub.render = render;
hub.routeTo = routeTo;
hub.loadSeries = loadSeries;
hub.loadOptionsSeries = loadOptionsSeries;
hub.setLang = setLang;
hub.startRefresh = startRefresh;
hub.startMacroRefresh = startMacroRefresh;
hub.startOptionsRefresh = startOptionsRefresh;
hub.startCombinedRefresh = startCombinedRefresh;

window.addEventListener("hashchange", () => { routeTo(); });
window.addEventListener("resize", () => {
  syncStickyOffsets();
  appState.charts.forEach((c) => c.resize());
  refitAllLegendCharts();
});

init().catch((err) => {
  console.error(err);
  const meta = document.getElementById("page-meta");
  if (meta) meta.textContent = "Failed to load.";
});
