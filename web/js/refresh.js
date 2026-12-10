/** Refresh controller: one deep module for all Refresh lanes. */
import { REFRESH_STALE_MS, appState } from "./state.js";
import {
  t, api, authHeaders, showToast, parseBjMs, setRefreshUiBusy,
  refreshStatusText, skipNames, isAdmin,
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

let hooks = { afterLane: async () => {} };
let pollTimer = null;
let pollStartedAt = null;
let carrySkips = [];

export function attachRefresh({ afterLane } = {}) {
  hooks.afterLane = typeof afterLane === "function" ? afterLane : async () => {};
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

async function postVolRefresh(scope, marketId, board, force) {
  let body;
  if (scope === "all") body = { scope: "all", force: Boolean(force) };
  else if (scope === "board") body = { scope: "board", board, force: Boolean(force) };
  else if (scope === "asia") body = { scope: "asia", force: true };
  else if (scope === "lagging") body = { scope: "lagging" };
  else body = { scope: "market", market_id: marketId, force: true };
  return postJson("/api/refresh", body);
}

async function postMacroRefresh(tab, force) {
  const body = {};
  if (tab) body.tab = tab;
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

async function startVol(intent) {
  const {
    scope,
    marketId = null,
    board = null,
    quiet = false,
    quietBanner = false,
    force = false,
    recordIntent = true,
  } = intent;
  const boardId = scope === "board" ? (board || marketId) : null;
  const stored = {
    kind: "vol",
    scope,
    marketId,
    board,
    quiet,
    quietBanner,
    force,
  };
  clearPollTimer();
  pollStartedAt = Date.now();
  appState.refreshLane = "vol";
  rememberRefreshIntent(stored, { recordIntent });
  const showBanner = !quietBanner;
  const bannerPage = scope === "board"
    ? (board || "vol")
    : (scope === "asia" ? "asia" : "vol");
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
  const res = await postVolRefresh(
    scope,
    marketId,
    boardId,
    scope === "market" || scope === "asia" ? true : force,
  );
  const early = await handleAuthBusyErrors(res, { quiet });
  if (early) return early;
  if (res.status === 400 && scope === "lagging") {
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
  }
  if (!res.ok && res.status !== 202) {
    setRefreshUiBusy(false, "");
    clearLaneUi();
    if (!quiet) showToast(t("refresh.failed", { error: res.status }));
    return { state: "failed", error: String(res.status) };
  }
  if (showBanner) await applyRefreshBanner(res);
  const final = await pollUntilDone("vol", { showBanner });
  return finishLane("vol", { ...stored, board: boardId }, final, { quiet });
}

async function startOptionsPrices(intent) {
  const {
    ticker = null,
    quietBanner = false,
    quiet = false,
    force = false,
    recordIntent = true,
  } = intent;
  const stored = {
    kind: "options_prices",
    ticker,
    quietBanner,
    quiet,
    force,
  };
  clearPollTimer();
  pollStartedAt = Date.now();
  appState.refreshLane = "options_prices";
  rememberRefreshIntent(stored, { recordIntent });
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
  const early = await handleAuthBusyErrors(res, { quiet: false });
  if (early) return early;
  if (!res.ok && res.status !== 202) {
    setRefreshUiBusy(false, "");
    clearLaneUi();
    showToast(t("refresh.failed", { error: res.status }));
    return { state: "failed", error: String(res.status) };
  }
  if (!quietBanner) await applyRefreshBanner(res);
  const final = await pollUntilDone("options_prices", { showBanner: !quietBanner });
  return finishLane("options_prices", stored, final, { quiet });
}

async function startMacro(intent) {
  const {
    tab = null,
    quietBanner = false,
    force = false,
    priorAllSkipped = null,
    recordIntent = true,
    quiet = false,
  } = intent;
  const stored = {
    kind: "macro",
    tab,
    quietBanner,
    force,
    priorAllSkipped,
  };
  clearPollTimer();
  pollStartedAt = Date.now();
  appState.refreshLane = "macro";
  rememberRefreshIntent(stored, { recordIntent });
  setRefreshUiBusy(
    true,
    quietBanner ? "" : refreshStatusText({ page: "macro", progress: { done: 0, total: 1 } }),
    { showBanner: !quietBanner, mode: "running" },
  );
  const res = await postMacroRefresh(tab, force);
  const early = await handleAuthBusyErrors(res, { quiet: quietBanner });
  if (early) return early;
  if (!res.ok && res.status !== 202) {
    setRefreshUiBusy(false, "");
    clearLaneUi();
    showToast(t("refresh.failed", { error: res.status }));
    return { state: "failed", error: String(res.status) };
  }
  if (!quietBanner) await applyRefreshBanner(res);
  const final = await pollUntilDone("macro", { showBanner: !quietBanner });
  return finishLane("macro", stored, final, {
    quiet: quietBanner,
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
      board: status.board,
    }
    : laneId === "options_prices"
      ? { kind: "options_prices", ticker: status.item_id || status.ticker || null }
      : { kind: "macro", tab: status.tab || null };
  try {
    const final = await pollUntilDone(laneId, { showBanner: true });
    if (laneSuccess(laneId, final.state)) {
      settleRefreshBanner(final);
      await hooks.afterLane({ lane: laneId, intent, final, reason: "success" });
      if (laneId === "vol" || laneId === "options_prices") {
        if (laneId === "vol") showToast(t("refresh.done"));
        else showToast(t("refresh.done"));
        await renderRefreshLast();
      } else {
        showToast(t("refresh.done"));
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
