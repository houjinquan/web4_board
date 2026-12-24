/** Refresh controller: one deep module owning Refresh lanes, UI menu, banner, and last-run panel. */
import {
  MARKET_BOARD, REFRESH_STALE_MS, SENTIMENT_BOARDS, appState, hub,
} from "./state.js";
import {
  t, api, authHeaders, showToast, parseBjMs, parseHash, marketBoard,
  isAdmin, canSeeTooltips,
} from "./core.js";

const LANES = {
  vol: {
    id: "vol",
    statusPath: "/api/refresh/status",
    cancelPath: "/api/refresh/cancel",
    lastPath: "/api/refresh/last",
    successStates: new Set(["done", "done_with_errors"]),
  },
  options_prices: {
    id: "options_prices",
    statusPath: "/api/options/refresh/prices/status",
    cancelPath: "/api/options/refresh/prices/cancel",
    lastPath: "/api/options/refresh/prices/last",
    successStates: new Set(["done", "done_with_errors"]),
  },
  macro: {
    id: "macro",
    statusPath: "/api/macro/refresh/status",
    cancelPath: "/api/macro/refresh/cancel",
    lastPath: null,
    successStates: new Set(["done"]),
  },
};

const LANE_ORDER = ["vol", "options_prices", "macro"];

let hooks = {
  afterLane: async () => {},
  intentForCurrentSymbol: () => null,
};
let pollTimer = null;
let pollStartedAt = null;
let carrySkips = [];

export function attachRefresh({ afterLane, intentForCurrentSymbol } = {}) {
  hooks.afterLane = typeof afterLane === "function" ? afterLane : async () => {};
  if (typeof intentForCurrentSymbol === "function") {
    hooks.intentForCurrentSymbol = intentForCurrentSymbol;
  }
  hub.renderRefreshMenu = renderRefreshMenu;
}

export function renderRefreshMenu() {
  const menu = document.getElementById("refresh-menu");
  if (!menu) return;
  menu.hidden = !isAdmin();
  const btn = document.getElementById("refresh-menu-btn");
  if (!btn) return;
  const mode = appState.refreshUiMode || "idle";
  if (mode === "running") {
    btn.textContent = t("refresh.abort");
    if (canSeeTooltips()) btn.title = t("refresh.abort");
    else btn.removeAttribute("title");
  } else if (mode === "continue") {
    btn.textContent = `${t("refresh.continue")} ▾`;
    if (canSeeTooltips()) btn.title = t("refresh.continue");
    else btn.removeAttribute("title");
  } else {
    btn.textContent = `${t("refresh.menu")} ▾`;
    if (canSeeTooltips()) btn.title = t("refresh.menu");
    else btn.removeAttribute("title");
  }
  const resumeItem = menu.querySelector('[data-action="resume"]');
  if (resumeItem) {
    resumeItem.hidden = mode !== "continue";
    resumeItem.textContent = t("refresh.continue");
  }
  menu.querySelector('[data-action="combined"]').textContent = t("refresh.combined");
  menu.querySelector('[data-action="vol"]').textContent = t("refresh.vol");
  const laggingItem = menu.querySelector('[data-action="lagging"]');
  if (laggingItem) laggingItem.textContent = t("refresh.lagging");
  menu.querySelector('[data-action="options-prices"]').textContent = t("refresh.optionsPrices");
  menu.querySelector('[data-action="macro"]').textContent = t("refresh.macro");
  const asiaItem = menu.querySelector('[data-action="asia"]');
  if (asiaItem) asiaItem.textContent = t("refresh.asia");
  const route = parseHash();
  const symbolItem = menu.querySelector('[data-action="symbol"]');
  if (symbolItem) {
    const showSymbol = (route.view === "market" && route.id)
      || (route.view === "options" && route.ticker);
    symbolItem.hidden = !showSymbol;
    symbolItem.textContent = t("refresh.symbol");
  }
}

hub.renderRefreshMenu = renderRefreshMenu;

export function bindRefreshMenu() {
  const btn = document.getElementById("refresh-menu-btn");
  const dropdown = document.getElementById("refresh-dropdown");
  if (!btn || !dropdown || btn.dataset.bound) return;
  btn.dataset.bound = "1";
  btn.onclick = (e) => {
    e.stopPropagation();
    if (appState.refreshUiMode === "running") {
      abort().catch((err) => console.error(err));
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
        resumeLastIntent();
        return;
      }
      appState.refreshUiMode = "idle";
      appState.refreshIntent = null;
      if (action === "symbol") {
        const intent = hooks.intentForCurrentSymbol();
        if (intent) start(intent);
      } else if (action === "asia") {
        start({ kind: "vol", scope: "asia", force: true });
      } else if (action === "vol") {
        start({ kind: "vol", scope: "all", force: false });
      } else if (action === "lagging") {
        start({ kind: "vol", scope: "lagging", force: false });
      } else if (action === "options-prices") {
        start({ kind: "options_prices" });
      } else if (action === "macro") {
        start({ kind: "macro" });
      } else if (action === "combined") {
        start({ kind: "combined" });
      }
    };
  });
  document.addEventListener("click", () => {
    dropdown.hidden = true;
    btn.setAttribute("aria-expanded", "false");
  });
}

export function refreshItemLabel(page, itemId) {
  if (!itemId) return "";
  if (page === "vol" || SENTIMENT_BOARDS.includes(page)) {
    const key = `marketNames.${itemId}.underlying`;
    const name = t(key);
    return name === key ? itemId : name;
  }
  if (page === "rates" || page === "macro") {
    const key = `macro.indicators.${itemId}`;
    const name = t(key);
    return name === key ? itemId : name;
  }
  return String(itemId);
}

export function skipNames(skipped) {
  /** 整板跳过用板块名；一块里的市场都跳过时也收成板块名。 */
  const keys = Array.isArray(skipped) ? skipped : [];
  const labels = [];
  const seen = new Set();
  const add = (label) => {
    if (!label || seen.has(label)) return;
    seen.add(label);
    labels.push(label);
  };
  const marketIds = keys.filter((key) => key.startsWith("market:")).map((key) => key.slice(7));
  const byBoard = {};
  marketIds.forEach((id) => {
    const board = marketBoard(id);
    if (!byBoard[board]) byBoard[board] = [];
    byBoard[board].push(id);
  });
  const collapsed = new Set();
  Object.entries(byBoard).forEach(([board, ids]) => {
    const universe = Object.entries(MARKET_BOARD).filter(([, value]) => value === board).map(([id]) => id);
    if (universe.length && universe.every((id) => ids.includes(id))) collapsed.add(board);
  });
  keys.forEach((key) => {
    if (key.startsWith("board:")) add(t(`refresh.page.${key.slice(6)}`));
    else if (key.startsWith("macro:")) add(t(`refresh.page.${key.slice(6)}`));
    else if (key === "rates" || key === "options_prices") add(t(`refresh.page.${key}`));
    else if (key.startsWith("market:")) {
      const id = key.slice(7);
      const board = marketBoard(id);
      if (collapsed.has(board)) add(t(`refresh.page.${board}`));
      else add(refreshItemLabel("vol", id));
    }
  });
  return labels.join("、");
}

export function refreshStatusText(status, { failed = false } = {}) {
  const done = status?.progress?.done ?? 0;
  const total = status?.progress?.total ?? 0;
  const page = status?.page;
  const itemId = status?.item_id;
  const pageName = page ? t(`refresh.page.${page}`) : "";
  const item = page && itemId ? refreshItemLabel(page, itemId) : "";
  const names = skipNames(status?.skipped);
  if (failed) {
    if (pageName && item) return t("refresh.failedItem", { page: pageName, item });
    return t("refresh.failed", { error: status?.error || "unknown" });
  }
  if (status?.skipped_only && names) return t("refresh.doneSkipped", { names });
  let text = "";
  if (pageName && item) text = t("refresh.runningItem", { page: pageName, item, done, total });
  else text = t("refresh.running", { done, total });
  if (names) text += t("refresh.skipSuffix", { names });
  return text;
}

export function setRefreshUiBusy(busy, text, { showBanner = true, mode = null } = {}) {
  const nextMode = mode || (busy ? "running" : "idle");
  appState.refreshUiMode = nextMode;
  const running = nextMode === "running";
  document.querySelectorAll(".refresh-dropdown-item").forEach((el) => {
    el.disabled = running;
  });
  const btn = document.getElementById("refresh-menu-btn");
  if (btn) {
    btn.disabled = false;
    btn.classList.toggle("loading", running);
  }
  const dropdown = document.getElementById("refresh-dropdown");
  if (dropdown && running) {
    dropdown.hidden = true;
    if (btn) btn.setAttribute("aria-expanded", "false");
  }
  renderRefreshMenu();
  const banner = document.getElementById("refresh-banner");
  if (text && showBanner) {
    banner.hidden = false;
    banner.textContent = text;
  } else if (!showBanner || !text) {
    banner.hidden = true;
    banner.textContent = "";
  }
}

export function clearRefreshContinueMode() {
  if (appState.refreshUiMode !== "continue") return;
  appState.refreshUiMode = "idle";
  appState.refreshIntent = null;
  appState.refreshLane = null;
  appState.combinedRefreshActive = false;
  setRefreshUiBusy(false, "");
}

function clearPollTimer() {
  if (pollTimer) clearTimeout(pollTimer);
  pollTimer = null;
}

function withCarry(status) {
  const skipped = [...carrySkips, ...((status && status.skipped) || [])];
  const unique = [];
  skipped.forEach((key) => {
    if (key && !unique.includes(key)) unique.push(key);
  });
  return { ...(status || {}), skipped: unique };
}

function terminalRefreshState(state) {
  return state === "done" || state === "done_with_errors" || state === "failed"
    || state === "idle" || state === "cancelled";
}

function laneSuccess(laneId, state) {
  const lane = LANES[laneId];
  return Boolean(lane && lane.successStates.has(state));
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

function enterContinueMode(bannerText) {
  appState.refreshLane = null;
  setRefreshUiBusy(false, bannerText || t("refresh.cancelled"), {
    showBanner: true,
    mode: "continue",
  });
  showToast(t("refresh.cancelled"));
}

function rememberRefreshIntent(intent, { recordIntent = true } = {}) {
  if (!recordIntent || appState.combinedRefreshActive) return;
  appState.refreshIntent = intent;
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

async function postJson(path, body) {
  return fetch(path, {
    method: "POST",
    credentials: "include",
    cache: "no-store",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: body == null ? undefined : JSON.stringify(body),
  });
}

async function postVolRefresh(scope, marketId, force) {
  let body;
  if (scope === "all") body = { scope: "all", force: Boolean(force) };
  else if (scope === "asia") body = { scope: "asia", force: true };
  else if (scope === "lagging") body = { scope: "lagging" };
  else body = { scope: "market", market_id: marketId, force: true };
  return postJson("/api/refresh", body);
}

async function postMacroRefresh(force) {
  const body = {};
  if (force) body.force = true;
  return postJson("/api/macro/refresh", body);
}

async function postOptionsPricesRefresh(ticker, force) {
  const body = {};
  if (ticker) body.ticker = ticker;
  if (force) body.force = true;
  return postJson("/api/options/refresh/prices", body);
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
  const start = parseBjMs(status && status.started_at_bj) ?? pollStartedAt;
  if (start == null) return false;
  return Date.now() - start >= REFRESH_STALE_MS;
}

async function pollUntilDone(laneId, { showBanner = true } = {}) {
  const lane = LANES[laneId];
  try {
    const status = await api(lane.statusPath);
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
      pollTimer = setTimeout(async () => {
        resolve(await pollUntilDone(laneId, { showBanner }));
      }, 2000);
    });
  } catch (err) {
    return { state: "failed", error: err && err.message ? err.message : String(err) };
  }
}

function clearLaneUi() {
  pollStartedAt = null;
  appState.refreshLane = null;
}

async function handleAuthBusyErrors(res, { quiet = false } = {}) {
  if (res.status === 401 || res.status === 403) {
    setRefreshUiBusy(false, "");
    clearLaneUi();
    if (!quiet) showToast(t("auth.needAdmin"));
    return { state: "failed", error: "auth" };
  }
  if (res.status === 409) {
    if (!quiet) showToast(t("refresh.busy"));
    setRefreshUiBusy(false, "");
    clearLaneUi();
    return { state: "failed", error: "busy" };
  }
  return null;
}

async function finishLane(laneId, intent, final, {
  quiet = false,
  priorAllSkipped = null,
} = {}) {
  clearLaneUi();
  if (laneSuccess(laneId, final.state)) {
    if (quiet) setRefreshUiBusy(false, "");
    else settleRefreshBanner(final, priorAllSkipped == null ? null : Boolean(priorAllSkipped && final.skipped_only));
    await hooks.afterLane({ lane: laneId, intent, final, reason: "success" });
    if (laneId === "vol") {
      try {
        const last = await api(LANES.vol.lastPath);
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
    } else if (laneId === "options_prices") {
      if (!quiet) {
        if (final.state === "done_with_errors") {
          const last = await api(LANES.options_prices.lastPath).catch(() => final);
          showToast(t("refresh.donePartial", {
            ok: String((last.succeeded || []).length),
            fail: String((last.failed || []).length),
            skip: String((last.skipped || []).length),
          }));
        } else showToast(t("refresh.done"));
        await renderRefreshLast();
      }
    } else if (laneId === "macro") {
      if (!quiet) showToast(t("refresh.done"));
    }
  } else if (final.state === "cancelled") {
    await hooks.afterLane({ lane: laneId, intent, final, reason: "cancelled" });
    if (laneId === "vol" || laneId === "options_prices") await renderRefreshLast();
    if (!quiet && !appState.combinedRefreshActive) enterContinueMode();
    else if (!quiet) setRefreshUiBusy(false, "");
  } else if (final.state === "failed") {
    if (!quiet) {
      toastRefreshFinal(final);
      if (laneId === "vol") await renderRefreshLast();
    } else {
      setRefreshUiBusy(false, "");
    }
  } else {
    setRefreshUiBusy(false, "");
  }
  return final;
}

async function runLane({
  laneId,
  stored,
  recordIntent = true,
  showBanner = true,
  initialStatus,
  post,
  handleSpecialStatus = null,
  authQuiet = false,
  errorQuiet = false,
  finishQuiet = false,
  priorAllSkipped = null,
}) {
  clearPollTimer();
  pollStartedAt = Date.now();
  appState.refreshLane = laneId;
  rememberRefreshIntent(stored, { recordIntent });
  setRefreshUiBusy(
    true,
    showBanner ? refreshStatusText(initialStatus) : "",
    { showBanner, mode: "running" },
  );
  const res = await post();
  const early = await handleAuthBusyErrors(res, { quiet: authQuiet });
  if (early) return early;
  if (handleSpecialStatus) {
    const handled = await handleSpecialStatus(res);
    if (handled) return handled;
  }
  if (!res.ok && res.status !== 202) {
    setRefreshUiBusy(false, "");
    clearLaneUi();
    if (!errorQuiet) showToast(t("refresh.failed", { error: res.status }));
    return { state: "failed", error: String(res.status) };
  }
  if (showBanner) await applyRefreshBanner(res);
  const final = await pollUntilDone(laneId, { showBanner });
  return finishLane(laneId, stored, final, { quiet: finishQuiet, priorAllSkipped });
}

function startVol(intent) {
  const {
    scope,
    marketId = null,
    quiet = false,
    quietBanner = false,
    force = false,
    recordIntent = true,
  } = intent;
  const stored = { kind: "vol", scope, marketId, quiet, quietBanner, force };
  return runLane({
    laneId: "vol",
    stored,
    recordIntent,
    showBanner: !quietBanner,
    initialStatus: withCarry({
      page: scope === "asia" ? "asia" : "vol",
      item_id: scope === "asia" || scope === "lagging" ? "" : (marketId || ""),
      progress: {
        done: 0,
        total: scope === "all" || scope === "asia" || scope === "lagging" ? 0 : 1,
      },
    }),
    post: () => postVolRefresh(scope, marketId, scope === "market" || scope === "asia" ? true : force),
    authQuiet: quiet,
    errorQuiet: quiet,
    finishQuiet: quiet,
    handleSpecialStatus: async (res) => {
      if (res.status !== 400 || scope !== "lagging") return null;
      let detail = "";
      try {
        const body = await res.json();
        detail = body && body.detail;
      } catch (err) {
        console.error(err);
      }
      setRefreshUiBusy(false, "");
      clearLaneUi();
      if (detail === "no_lagging") {
        if (!quiet) showToast(t("refresh.noLagging"));
        return { state: "done", skipped_only: true, scope: "lagging" };
      }
      if (!quiet) showToast(t("refresh.failed", { error: res.status }));
      return { state: "failed", error: String(res.status) };
    },
  });
}

function startOptionsPrices(intent) {
  const {
    ticker = null,
    quietBanner = false,
    quiet = false,
    force = false,
    recordIntent = true,
  } = intent;
  const stored = { kind: "options_prices", ticker, quietBanner, quiet, force };
  return runLane({
    laneId: "options_prices",
    stored,
    recordIntent,
    showBanner: !quietBanner,
    initialStatus: {
      page: "options_prices",
      item_id: ticker || "",
      progress: { done: 0, total: ticker ? 1 : 0 },
    },
    post: () => postOptionsPricesRefresh(ticker, force),
    finishQuiet: quiet,
  });
}

function startMacro(intent) {
  const {
    quietBanner = false,
    force = false,
    priorAllSkipped = null,
    recordIntent = true,
  } = intent;
  const stored = { kind: "macro", quietBanner, force, priorAllSkipped };
  return runLane({
    laneId: "macro",
    stored,
    recordIntent,
    showBanner: !quietBanner,
    initialStatus: { page: "macro", progress: { done: 0, total: 1 } },
    post: () => postMacroRefresh(force),
    authQuiet: quietBanner,
    finishQuiet: quietBanner,
    priorAllSkipped,
  });
}

async function startCombined() {
  carrySkips = [];
  appState.combinedRefreshActive = true;
  appState.refreshIntent = { kind: "combined" };
  const volFinal = await start({
    kind: "vol", scope: "all", quiet: true, force: false, recordIntent: false,
  });
  if (!laneSuccess("vol", volFinal.state)) {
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
  const optFinal = await start({
    kind: "options_prices", quiet: true, force: false, recordIntent: false,
  });
  if (!laneSuccess("options_prices", optFinal.state)) {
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
  const macroFinal = await start({
    kind: "macro",
    force: false,
    priorAllSkipped: prior,
    recordIntent: false,
  });
  carrySkips = [];
  appState.combinedRefreshActive = false;
  if (macroFinal.state === "cancelled") enterContinueMode();
  return macroFinal;
}

export async function start(intent) {
  if (!intent || !intent.kind) {
    return { state: "failed", error: "bad_intent" };
  }
  if (intent.kind === "combined") return startCombined();
  if (intent.kind === "vol") return startVol(intent);
  if (intent.kind === "options_prices") return startOptionsPrices(intent);
  if (intent.kind === "macro") return startMacro(intent);
  return { state: "failed", error: "bad_intent" };
}

export async function abort() {
  const laneId = appState.refreshLane;
  const lane = laneId && LANES[laneId];
  if (!lane) return;
  await postJson(lane.cancelPath);
}

export async function resumeLastIntent() {
  const intent = appState.refreshIntent;
  appState.refreshUiMode = "idle";
  if (!intent) {
    setRefreshUiBusy(false, "");
    return;
  }
  return start(intent);
}

function statusStartMs(status) {
  return parseBjMs(status && status.started_at_bj) ?? 0;
}

async function attachRunningLane(laneId, status) {
  clearPollTimer();
  appState.refreshLane = laneId;
  pollStartedAt = statusStartMs(status) || Date.now();
  setRefreshUiBusy(true, refreshStatusText(withCarry(status)), { mode: "running" });
  const intent = laneId === "vol"
    ? {
      kind: "vol",
      scope: status.scope,
      marketId: status.market_id,
    }
    : laneId === "options_prices"
      ? { kind: "options_prices", ticker: status.item_id || status.ticker || null }
      : { kind: "macro" };
  try {
    const final = await pollUntilDone(laneId, { showBanner: true });
    if (laneSuccess(laneId, final.state)) {
      settleRefreshBanner(final);
      await hooks.afterLane({ lane: laneId, intent, final, reason: "success" });
      showToast(t("refresh.done"));
      if (laneId === "vol" || laneId === "options_prices") {
        await renderRefreshLast();
      }
    } else if (final.state === "cancelled") {
      await hooks.afterLane({ lane: laneId, intent, final, reason: "cancelled" });
      enterContinueMode();
    } else if (final.state === "failed") {
      toastRefreshFinal(final);
    } else {
      setRefreshUiBusy(false, "");
    }
  } catch (err) {
    console.error(err);
    setRefreshUiBusy(false, "");
  } finally {
    clearLaneUi();
  }
}

export async function resumeRunning() {
  const results = await Promise.all(LANE_ORDER.map(async (id) => {
    try {
      const status = await api(LANES[id].statusPath);
      return { id, status };
    } catch (err) {
      console.error(err);
      return { id, status: null };
    }
  }));
  const running = results.filter((row) => row.status && row.status.state === "running");
  if (!running.length) return null;
  running.sort((a, b) => statusStartMs(b.status) - statusStartMs(a.status));
  const pick = running[0];
  // Fire-and-follow; boot continues to route while poll runs.
  attachRunningLane(pick.id, pick.status);
  return pick.id;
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

export async function renderRefreshLast() {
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
      api(LANES.vol.lastPath),
      api(LANES.options_prices.lastPath),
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
