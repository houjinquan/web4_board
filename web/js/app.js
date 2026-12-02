/** Board entry: hash routing, refresh polling, boot. */
import {
  DEFAULT_MARKET_ID, DEFAULT_OPTION_TICKER, FAMILY_TAB, REFRESH_STALE_MS, appState, hub,
  restoreSessionUi, saveSessionUi,
} from "./state.js";
import {
  t, api, authHeaders, parseHash, renderHeader, bindAuthModal, restoreSession,
  detectLang, loadI18n, showToast, parseBjMs, setRefreshUiBusy, syncStickyOffsets,
  renderRefreshMenu, refreshStatusText, skipNames, marketBoard, clearRefreshContinueMode,
  isAdmin,
} from "./core.js";
import { disposeCharts, refitAllLegendCharts } from "./charts.js";
import { renderMarketDetail, loadSeries } from "./risk.js";
import { renderHome } from "./home.js";
import { initGlobalSearch } from "./search.js";
import { redirectMacroDetail, renderMacroTable } from "./macro.js";
import { renderOptionsBoard, loadOptionsSeries } from "./options.js";
import {
  renderBoardOverview, renderOptionsOverview, renderMacroHub, renderMacroTabOverview,
} from "./overview.js";
import { renderTune, leaveTunePage, pollTuneKeep } from "./tune.js";
import { renderCnMacro } from "./cnMacro.js";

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
  /** 管理员触发全部、单板、亚盘、迟滞子集或单市场刷新。指数板的利率由服务端追加。 */
  let body;
  if (scope === "all") body = { scope: "all", force: Boolean(force) };
  else if (scope === "board") body = { scope: "board", board, force: Boolean(force) };
  else if (scope === "asia") body = { scope: "asia", force: true };
  else if (scope === "lagging") body = { scope: "lagging" };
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

async function postOptionsPricesRefresh(ticker, force) {
  const body = {};
  if (ticker) body.ticker = ticker;
  if (force) body.force = true;
  return fetch("/api/options/refresh/prices", {
    method: "POST",
    credentials: "include",
    cache: "no-store",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(body),
  });
}

async function getOptionsPricesRefreshStatus() {
  return api("/api/options/refresh/prices/status");
}

function terminalRefreshState(state) {
  return state === "done" || state === "done_with_errors" || state === "failed" || state === "idle" || state === "cancelled";
}

function volRefreshOk(state) {
  return state === "done" || state === "done_with_errors";
}

async function postRefreshCancel(path) {
  return fetch(path, {
    method: "POST",
    credentials: "include",
    cache: "no-store",
    headers: authHeaders({ "Content-Type": "application/json" }),
  });
}

async function abortActiveRefresh() {
  const family = appState.refreshFamily;
  if (family === "vol") await postRefreshCancel("/api/refresh/cancel");
  else if (family === "options_prices") await postRefreshCancel("/api/options/refresh/prices/cancel");
  else if (family === "macro") await postRefreshCancel("/api/macro/refresh/cancel");
}

function rememberRefreshIntent(intent, { recordIntent = true } = {}) {
  if (!recordIntent || appState.combinedRefreshActive) return;
  if (appState.refreshIntent && appState.refreshIntent.kind === "tab") return;
  appState.refreshIntent = intent;
}

function enterContinueMode(bannerText) {
  appState.refreshFamily = null;
  setRefreshUiBusy(false, bannerText || t("refresh.cancelled"), {
    showBanner: true,
    mode: "continue",
  });
  showToast(t("refresh.cancelled"));
}

async function resumeLastRefresh() {
  const intent = appState.refreshIntent;
  appState.refreshUiMode = "idle";
  if (!intent) {
    setRefreshUiBusy(false, "");
    return;
  }
  if (intent.kind === "combined") return startCombinedRefresh();
  if (intent.kind === "tab") return startCurrentTabRefresh();
  if (intent.kind === "vol") {
    return startRefresh(intent.scope, intent.marketId, intent.opts || {});
  }
  if (intent.kind === "options_prices") {
    return startOptionsPricesRefresh(intent.ticker, intent.opts || {});
  }
  if (intent.kind === "macro") {
    return startMacroRefresh(intent.tab, intent.opts || {});
  }
}

async function pollOptionsPricesRefreshUntilDone({ showBanner = true } = {}) {
  try {
    const status = await getOptionsPricesRefreshStatus();
    const start = parseBjMs(status && status.started_at_bj) ?? appState.optionsRefreshPollStartedAt;
    if (status.state === "running" && start != null && Date.now() - start >= REFRESH_STALE_MS) {
      return { ...status, state: "failed", error: "timeout" };
    }
    if (status.state === "running") {
      setRefreshUiBusy(true, refreshStatusText(withCarry(status)), { showBanner, mode: "running" });
    }
    if (terminalRefreshState(status.state)) {
      return status;
    }
    return new Promise((resolve) => {
      appState.optionsRefreshPollTimer = setTimeout(async () => {
        resolve(await pollOptionsPricesRefreshUntilDone({ showBanner }));
      }, 2000);
    });
  } catch (err) {
    return { state: "failed", error: err && err.message ? err.message : String(err) };
  }
}

async function startOptionsPricesRefresh(ticker, { quietBanner = false, quiet = false, force = false, recordIntent = true } = {}) {
  if (appState.optionsRefreshPollTimer) clearTimeout(appState.optionsRefreshPollTimer);
  appState.optionsRefreshPollStartedAt = Date.now();
  appState.refreshFamily = "options_prices";
  rememberRefreshIntent({ kind: "options_prices", ticker, opts: { quietBanner, quiet, force } }, { recordIntent });
  setRefreshUiBusy(
    true,
    quietBanner ? "" : refreshStatusText({
      page: "options_prices",
      item_id: ticker || "",
      progress: { done: 0, total: ticker ? 1 : 0 },
    }),
    { showBanner: !quietBanner, mode: "running" },
  );
  const res = await postOptionsPricesRefresh(ticker, force);
  if (res.status === 401 || res.status === 403) {
    setRefreshUiBusy(false, "");
    appState.optionsRefreshPollStartedAt = null;
    appState.refreshFamily = null;
    showToast(t("auth.needAdmin"));
    return { state: "failed", error: "auth" };
  }
  if (res.status === 409) {
    showToast(t("refresh.busy"));
    setRefreshUiBusy(false, "");
    appState.optionsRefreshPollStartedAt = null;
    appState.refreshFamily = null;
    return { state: "failed", error: "busy" };
  }
  if (!res.ok && res.status !== 202) {
    setRefreshUiBusy(false, "");
    appState.optionsRefreshPollStartedAt = null;
    appState.refreshFamily = null;
    showToast(t("refresh.failed", { error: res.status }));
    return { state: "failed", error: String(res.status) };
  }
  if (!quietBanner) await applyRefreshBanner(res);
  const final = await pollOptionsPricesRefreshUntilDone({ showBanner: !quietBanner });
  appState.optionsRefreshPollStartedAt = null;
  appState.refreshFamily = null;
  if (volRefreshOk(final.state)) {
    if (quiet) setRefreshUiBusy(false, "");
    else settleRefreshBanner(final);
    try {
      appState.optionsSummaryCache = await api("/api/options");
    } catch (err) {
      console.error(err);
    }
    await routeTo();
    if (!quiet) {
      if (final.state === "done_with_errors") {
        const last = await api("/api/options/refresh/prices/last").catch(() => final);
        showToast(t("refresh.donePartial", {
          ok: String((last.succeeded || []).length),
          fail: String((last.failed || []).length),
          skip: String((last.skipped || []).length),
        }));
      } else showToast(t("refresh.done"));
      await renderRefreshLast();
    }
  } else if (final.state === "cancelled") {
    try {
      appState.optionsSummaryCache = await api("/api/options");
    } catch (err) {
      console.error(err);
    }
    await routeTo();
    if (!quiet && !appState.combinedRefreshActive) enterContinueMode();
    else if (!quiet) setRefreshUiBusy(false, "");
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
      setRefreshUiBusy(true, refreshStatusText(withCarry(status)), { showBanner, mode: "running" });
    }
    if (terminalRefreshState(status.state)) {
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

async function startMacroRefresh(tab, { quietBanner = false, force = false, priorAllSkipped = null, recordIntent = true } = {}) {
  if (appState.macroRefreshPollTimer) clearTimeout(appState.macroRefreshPollTimer);
  appState.macroRefreshPollStartedAt = Date.now();
  appState.refreshFamily = "macro";
  rememberRefreshIntent({ kind: "macro", tab, opts: { quietBanner, force, priorAllSkipped } }, { recordIntent });
  setRefreshUiBusy(
    true,
    quietBanner ? "" : refreshStatusText({ page: "macro", progress: { done: 0, total: 1 } }),
    { showBanner: !quietBanner, mode: "running" },
  );
  const res = await postMacroRefresh(tab, force);
  if (res.status === 401 || res.status === 403) {
    setRefreshUiBusy(false, "");
    appState.macroRefreshPollStartedAt = null;
    appState.refreshFamily = null;
    showToast(t("auth.needAdmin"));
    return { state: "failed", error: "auth" };
  }
  if (res.status === 409) {
    showToast(t("refresh.busy"));
    setRefreshUiBusy(false, "");
    appState.macroRefreshPollStartedAt = null;
    appState.refreshFamily = null;
    return { state: "failed", error: "busy" };
  }
  if (!res.ok && res.status !== 202) {
    setRefreshUiBusy(false, "");
    appState.macroRefreshPollStartedAt = null;
    appState.refreshFamily = null;
    showToast(t("refresh.failed", { error: res.status }));
    return { state: "failed", error: String(res.status) };
  }
  if (!quietBanner) await applyRefreshBanner(res);
  const final = await pollMacroRefreshUntilDone({ showBanner: !quietBanner });
  appState.macroRefreshPollStartedAt = null;
  appState.refreshFamily = null;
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
    appState.cnMacroCache = null;
    await routeTo();
    showToast(t("refresh.done"));
  } else if (final.state === "cancelled") {
    try {
      appState.macroSummaryCache = await api("/api/macro/summary");
    } catch (err) {
      console.error(err);
    }
    appState.macroDetailCache = null;
    appState.macroFamilyCache = {};
    await routeTo();
    if (!appState.combinedRefreshActive) enterContinueMode();
    else setRefreshUiBusy(false, "");
  } else if (final.state === "failed") {
    toastRefreshFinal(final);
  }
  return final;
}

async function startCombinedRefresh() {
  carrySkips = [];
  appState.combinedRefreshActive = true;
  appState.refreshIntent = { kind: "combined" };
  const volFinal = await startRefresh("all", null, { quiet: true, force: false, recordIntent: false });
  if (!volRefreshOk(volFinal.state)) {
    carrySkips = [];
    appState.combinedRefreshActive = false;
    if (volFinal.state === "cancelled") {
      enterContinueMode();
      return volFinal;
    }
    toastRefreshFinal(volFinal);
    return volFinal;
  }
  carrySkips = [...(volFinal.skipped || [])];
  const optFinal = await startOptionsPricesRefresh(null, { quiet: true, force: false, recordIntent: false });
  if (!volRefreshOk(optFinal.state)) {
    carrySkips = [];
    appState.combinedRefreshActive = false;
    if (optFinal.state === "cancelled") {
      enterContinueMode();
      return optFinal;
    }
    toastRefreshFinal(optFinal);
    return optFinal;
  }
  carrySkips = [...carrySkips, ...(optFinal.skipped || [])];
  const prior = Boolean(volFinal.skipped_only && optFinal.skipped_only);
  const macroFinal = await startMacroRefresh(null, {
    force: false,
    priorAllSkipped: prior,
    recordIntent: false,
  });
  carrySkips = [];
  appState.combinedRefreshActive = false;
  if (macroFinal.state === "cancelled") enterContinueMode();
  return macroFinal;
}

function startCurrentTabRefresh() {
  carrySkips = [];
  appState.refreshIntent = { kind: "tab" };
  const route = parseHash();
  if (route.view === "options" || route.view === "options-overview") {
    return startOptionsPricesRefresh(null, { force: false, recordIntent: false });
  }
  if (route.view === "macro" || route.view === "macro-overview" || route.view === "macro-cn") {
    return startMacroRefresh(route.tab, { force: false, recordIntent: false });
  }
  if (route.view === "macro-hub") {
    return startMacroRefresh(null, { force: false, recordIntent: false });
  }
  if (route.view === "board-overview") {
    return startRefresh("board", null, { board: route.board || "index", force: false, recordIntent: false });
  }
  const board = marketBoard(route.id || DEFAULT_MARKET_ID);
  return startRefresh("board", null, { board, force: false, recordIntent: false });
}

function startCurrentSymbolRefresh() {
  carrySkips = [];
  const route = parseHash();
  if (route.view === "options" && route.ticker) {
    return startOptionsPricesRefresh(route.ticker, { force: true });
  }
  if (route.view === "market" && route.id) {
    return startRefresh("market", route.id, { force: true });
  }
}

async function applyRefreshBanner(res) {
  try {
    const started = await res.json();
    setRefreshUiBusy(true, refreshStatusText(withCarry(started)), { showBanner: true, mode: "running" });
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

function toastVolFinal(final) {
  if (final.state === "done_with_errors") {
    showToast(t("refresh.donePartial", {
      ok: String((final.succeeded && final.succeeded.length) || 0),
      fail: String((final.failed && final.failed.length) || 0),
      skip: String((final.skipped && final.skipped.length) || 0),
    }));
    return;
  }
  if (final.state === "done") showToast(t("refresh.done"));
}

function refreshLastClock(last) {
  const raw = String(last?.finished_at_bj || last?.started_at_bj || "").trim();
  if (!raw) return "—";
  const m = raw.match(/(\d{1,2}:\d{2})(?::\d{2})?/);
  return m ? m[1] : raw;
}

function bindRefreshLastHover(box) {
  if (!box || box.dataset.hoverBound === "1") return;
  box.dataset.hoverBound = "1";
  box.addEventListener("mouseenter", () => {
    box.open = true;
  });
  box.addEventListener("mouseleave", () => {
    if (box.contains(document.activeElement)) return;
    box.open = false;
  });
}

async function renderRefreshLast() {
  const box = document.getElementById("refresh-last");
  const summary = document.getElementById("refresh-last-summary");
  const body = document.getElementById("refresh-last-body");
  if (!box || !summary || !body) return;
  bindRefreshLastHover(box);
  if (!isAdmin()) {
    box.hidden = true;
    box.open = false;
    return;
  }
  try {
    const [volLast, pricesLast] = await Promise.all([
      api("/api/refresh/last"),
      api("/api/options/refresh/prices/last"),
    ]);
    const lasts = [
      ["refresh.volLastDetail", volLast],
      ["refresh.optionsPricesLastDetail", pricesLast],
    ].filter(([, last]) => last && last.state);
    if (!lasts.length) {
      box.hidden = true;
      box.open = false;
      return;
    }
    const label = t("refresh.lastHelp");
    summary.textContent = "?";
    summary.setAttribute("aria-label", label);
    summary.title = label;
    const renderDetailHead = ([detailKey, last]) => t(detailKey, {
      time: refreshLastClock(last),
      state: last.state,
      ok: String((last.succeeded || []).length),
      fail: String((last.failed || []).length),
      skip: String((last.skipped || []).length),
    });
    body.textContent = lasts.map((item) => {
      const last = item[1];
      const failLines = (last.failed || []).map((f) => `${f.id}: ${f.error || ""}`).join("\n");
      return [
        renderDetailHead(item),
        t("refresh.lastMeta", {
          started: last.started_at_bj || "—",
          finished: last.finished_at_bj || "—",
          scope: last.scope || "—",
        }),
        t("refresh.lastSucceeded", { names: (last.succeeded || []).join(", ") || "—" }),
        t("refresh.lastFailed", { detail: failLines || "—" }),
        t("refresh.lastSkipped", { names: (last.skipped || []).join(", ") || "—" }),
      ].join("\n");
    }).join("\n\n");
    box.hidden = false;
  } catch (err) {
    console.error(err);
  }
}

async function pollRefreshUntilDone({ showBanner = true } = {}) {
  /** 每 2 秒轮询 /api/refresh/status，直到 done/failed/idle/cancelled，或超时/出错。 */
  try {
    const status = await getRefreshStatus();
    if (status.state === "running" && isRefreshTimedOut(status)) {
      return { ...status, state: "failed", error: "timeout" };
    }
    if (status.state === "running") {
      setRefreshUiBusy(true, refreshStatusText(withCarry(status)), { showBanner, mode: "running" });
    }
    if (terminalRefreshState(status.state)) {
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
  /** 刷新成功后强制重拉 summary/详情并重绘当前路由，避免还要硬刷新。 */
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
  const route = parseHash();
  const refreshCurrentMarket = route.view === "market" && route.id && (
    scope === "all" || scope === "board" || scope === "asia" || scope === "lagging"
    || route.id === marketId
  );
  if (refreshCurrentMarket || route.view === "board-overview" || route.view === "home") {
    appState.detailCache = null;
  }
  await routeTo();
  if (refreshCurrentMarket) {
    await loadSeries();
  }
}

async function startRefresh(scope, marketId, {
  quiet = false, quietBanner = false, board = null, force = false, recordIntent = true,
} = {}) {
  /** 点刷新：409 表示已有任务；完成后重拉 summary/详情。 */
  const boardId = scope === "board" ? (board || marketId) : null;
  const opts = { quiet, quietBanner, board, force };
  if (appState.refreshPollTimer) clearTimeout(appState.refreshPollTimer);
  appState.refreshPollStartedAt = Date.now();
  appState.refreshFamily = "vol";
  rememberRefreshIntent({ kind: "vol", scope, marketId, opts }, { recordIntent });
  const showBanner = !quietBanner;
  const bannerPage = scope === "board"
    ? (board || "vol")
    : (scope === "asia" ? "asia" : (scope === "lagging" ? "vol" : "vol"));
  setRefreshUiBusy(
    true,
    showBanner ? refreshStatusText(withCarry({
      page: bannerPage,
      item_id: scope === "board" || scope === "asia" || scope === "lagging" ? "" : (marketId || ""),
      progress: {
        done: 0,
        total: scope === "all" || scope === "board" || scope === "asia" || scope === "lagging" ? 0 : 1,
      },
    })) : "",
    { showBanner, mode: "running" },
  );
  const res = await postRefresh(
    scope,
    marketId,
    boardId,
    scope === "market" || scope === "asia" ? true : force,
  );
  if (res.status === 401 || res.status === 403) {
    setRefreshUiBusy(false, "");
    appState.refreshPollStartedAt = null;
    appState.refreshFamily = null;
    if (!quiet) showToast(t("auth.needAdmin"));
    return { state: "failed", error: "auth" };
  }
  if (res.status === 409) {
    if (!quiet) showToast(t("refresh.busy"));
    setRefreshUiBusy(false, "");
    appState.refreshPollStartedAt = null;
    appState.refreshFamily = null;
    return { state: "failed", error: "busy" };
  }
  if (res.status === 400 && scope === "lagging") {
    let detail = "";
    try {
      const body = await res.json();
      detail = body && body.detail;
    } catch (err) {
      console.error(err);
    }
    setRefreshUiBusy(false, "");
    appState.refreshPollStartedAt = null;
    appState.refreshFamily = null;
    if (detail === "no_lagging") {
      if (!quiet) showToast(t("refresh.noLagging"));
      return { state: "done", skipped_only: true, scope: "lagging" };
    }
    if (!quiet) showToast(t("refresh.failed", { error: res.status }));
    return { state: "failed", error: String(res.status) };
  }
  if (!res.ok && res.status !== 202) {
    setRefreshUiBusy(false, "");
    appState.refreshPollStartedAt = null;
    appState.refreshFamily = null;
    if (!quiet) showToast(t("refresh.failed", { error: res.status }));
    return { state: "failed", error: String(res.status) };
  }
  if (showBanner) await applyRefreshBanner(res);
  const final = await pollRefreshUntilDone({ showBanner });
  appState.refreshPollStartedAt = null;
  appState.refreshFamily = null;
  if (volRefreshOk(final.state)) {
    if (quiet) setRefreshUiBusy(false, "");
    else settleRefreshBanner(final);
    await reloadAfterRefresh(scope, marketId, boardId);
    try {
      const last = await api("/api/refresh/last");
      if (last) {
        final.succeeded = last.succeeded;
        final.failed = last.failed;
        final.skipped = last.skipped || final.skipped;
      }
    } catch (err) {
      console.error(err);
    }
    if (!quiet || final.state === "done_with_errors") toastVolFinal(final);
    await renderRefreshLast();
  } else if (final.state === "cancelled") {
    await reloadAfterRefresh(scope, marketId, boardId);
    await renderRefreshLast();
    if (!quiet && !appState.combinedRefreshActive) enterContinueMode();
    else if (!quiet) setRefreshUiBusy(false, "");
  } else if (final.state === "failed" && !quiet) {
    toastRefreshFinal(final);
    await renderRefreshLast();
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
    if (appState.refreshUiMode === "running") {
      abortActiveRefresh().catch((err) => console.error(err));
      return;
    }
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
      if (action === "resume") {
        resumeLastRefresh();
        return;
      }
      appState.refreshUiMode = "idle";
      appState.refreshIntent = null;
      if (action === "symbol") startCurrentSymbolRefresh();
      else if (action === "asia") startRefresh("asia", null, { force: true });
      else if (action === "tab") startCurrentTabRefresh();
      else if (action === "vol") startRefresh("all", null, { force: false });
      else if (action === "lagging") startRefresh("lagging", null, { force: false });
      else if (action === "options-prices") startOptionsPricesRefresh();
      else if (action === "macro") startMacroRefresh();
      else if (action === "combined") startCombinedRefresh();
    };
  });
  document.addEventListener("click", () => {
    dropdown.hidden = true;
    btn.setAttribute("aria-expanded", "false");
  });
}

function render() {
  /** 按 hash 画首页、综合页、宏观、期权或市场详情（不重新请求）。 */
  disposeCharts();
  renderHeader();
  const route = parseHash();
  if (route.view !== "tune") leaveTunePage();
  if (route.view === "board-overview") renderBoardOverview(route.board || "");
  else if (route.view === "market") renderMarketDetail();
  else if (route.view === "options-overview") renderOptionsOverview();
  else if (route.view === "options") renderOptionsBoard(route.ticker);
  else if (route.view === "macro-hub") renderMacroHub();
  else if (route.view === "macro-cn") renderCnMacro();
  else if (route.view === "macro-overview") renderMacroTabOverview(route.tab);
  else if (route.view === "macro") renderMacroTable(route.tab, route.family);
  else if (route.view === "macro-detail") redirectMacroDetail(route.id);
  else if (route.view === "tune") renderTune();
  else renderHome();
}

function boardKey(route) {
  if (route.view === "home") return "home";
  if (route.view === "board-overview") return "sentiment:overview";
  if (route.view === "market") {
    return `sentiment:${marketBoard(route.id || DEFAULT_MARKET_ID)}`;
  }
  if (route.view === "options-overview") return "options:overview";
  if (route.view === "options") return `options:${route.ticker || ""}`;
  if (route.view === "tune") return "tune";
  if (route.view === "macro-hub") return "macro:hub";
  if (route.view === "macro-cn") return "macro:cn";
  if (route.view === "macro-overview") return `macro:${route.tab || ""}:overview`;
  if (route.view === "macro") return `macro:${route.tab || ""}:${route.family || ""}`;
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
  initGlobalSearch();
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
    appState.refreshFamily = "vol";
    appState.refreshPollStartedAt = parseBjMs(st.started_at_bj) || Date.now();
    setRefreshUiBusy(true, refreshStatusText(withCarry(st)), { mode: "running" });
    pollRefreshUntilDone().then(async (final) => {
      appState.refreshPollStartedAt = null;
      appState.refreshFamily = null;
      if (final.state === "done") {
        settleRefreshBanner(final);
        await reloadAfterRefresh(st.scope, st.market_id, st.board);
        showToast(t("refresh.done"));
      } else if (final.state === "cancelled") {
        await reloadAfterRefresh(st.scope, st.market_id, st.board);
        enterContinueMode();
      } else if (final.state === "failed") {
        toastRefreshFinal(final);
      } else {
        setRefreshUiBusy(false, "");
      }
    }).catch(() => {
      setRefreshUiBusy(false, "");
      appState.refreshPollStartedAt = null;
      appState.refreshFamily = null;
    });
  }
  appState.watchTuneKeep = watchTuneKeep;
  await watchTuneKeep();
  await routeTo();
  await renderRefreshLast();
}

async function watchTuneKeep() {
  const status = await pollTuneKeep();
  if (status && status.state === "done") {
    const group = status.group === "index" ? "index" : status.group;
    await reloadAfterRefresh("board", null, group);
  }
}

async function routeTo() {
  /** hash 变化时拉详情 cache 再 render。 */
  clearRefreshContinueMode();
  const route = parseHash();
  const key = boardKey(route);
  if (key && key !== appState.lastBoardKey) {
    if (appState.lastBoardKey && key.startsWith("sentiment:")) {
      appState.riskChartCollapsed = false;
    }
    appState.lastBoardKey = key;
  }
  if (route.view === "board-overview") {
    appState.detailCache = null;
    if (route.boardInvalid) {
      location.replace("#/m/b/index");
      return;
    }
  } else if (route.view === "market") {
    try {
      if (!appState.detailCache || appState.detailCache.id !== route.id) {
        appState.detailCache = await api(`/api/markets/${route.id}`);
      }
    } catch (err) {
      console.error(err);
      appState.detailCache = null;
    }
  } else if (route.view === "options-overview") {
    appState.detailCache = null;
    try {
      appState.optionsSummaryCache = await api("/api/options");
    } catch (err) {
      console.error(err);
    }
  } else if (route.view === "options") {
    appState.detailCache = null;
    appState.optionsFocusTicker = (route.ticker || DEFAULT_OPTION_TICKER).toUpperCase();
    try {
      appState.optionsSummaryCache = await api("/api/options");
    } catch (err) {
      console.error(err);
    }
  } else if (route.view === "macro-cn") {
    appState.detailCache = null;
    try {
      appState.cnMacroCache = await api("/api/macro/cn");
    } catch (err) {
      console.error(err);
      appState.cnMacroCache = null;
    }
  } else if (route.view === "macro-hub" || route.view === "macro-overview" || route.view === "macro") {
    appState.detailCache = null;
    appState.macroDetailCache = null;
    if (route.view === "macro" && route.family) {
      appState.macroFocusId = route.family;
    }
    const prevTab = appState.macroFocusId && FAMILY_TAB[appState.macroFocusId];
    if (route.tab && prevTab && prevTab !== route.tab) {
      if (route.view !== "macro" || !route.family) {
        appState.macroFocusId = null;
        appState.macroScrollSeries = null;
        appState.macroPendingScroll = false;
      }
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
  } else if (route.view === "home") {
    appState.detailCache = null;
  } else {
    location.replace("#/");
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
hub.startOptionsPricesRefresh = startOptionsPricesRefresh;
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
