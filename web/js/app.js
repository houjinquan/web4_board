/** Board entry: hash routing, refresh menu intents, boot. */
import {
  CAPEX_FAMILIES, CN_FAMILIES, DEFAULT_MARKET_ID, DEFAULT_OPTION_TICKER, FAMILY_TAB, appState, hub,
  restoreSessionUi, saveSessionUi,
} from "./state.js";
import {
  t, api, parseHash, renderHeader, bindAuthModal, restoreSession,
  detectLang, loadI18n, syncStickyOffsets,
  renderRefreshMenu, marketBoard, clearRefreshContinueMode,
} from "./core.js";
import { disposeCharts, refitAllLegendCharts } from "./charts.js";
import { renderMarketDetail, loadSeries } from "./risk.js";
import { renderHome } from "./home.js";
import { initGlobalSearch } from "./search.js";
import { redirectMacroDetail, renderMacroFamilyPanel } from "./macro.js";
import { renderOptionsBoard, loadOptionsSeries } from "./options.js";
import {
  renderBoardOverview, renderOptionsOverview, renderMacroOverview,
} from "./overview.js";
import { renderTune, leaveTunePage, pollTuneKeep } from "./tune.js";
import {
  attachRefresh, start, abort, resumeRunning, resumeLastIntent, renderRefreshLast,
} from "./refresh.js";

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

async function afterRefreshLane({ lane, intent, reason }) {
  if (lane === "vol") {
    const scope = intent?.scope;
    const marketId = intent?.marketId ?? null;
    const board = intent?.board ?? null;
    const boardId = scope === "board" ? (board || marketId) : board;
    await reloadAfterRefresh(scope, marketId, boardId);
    return;
  }
  if (lane === "options_prices") {
    try {
      appState.optionsSummaryCache = await api("/api/options");
    } catch (err) {
      console.error(err);
    }
    await routeTo();
    return;
  }
  if (lane === "macro") {
    try {
      appState.macroSummaryCache = await api("/api/macro/summary");
    } catch (err) {
      console.error(err);
    }
    appState.macroDetailCache = null;
    appState.macroFamilyCache = {};
    if (reason === "success") appState.cnMacroCache = null;
    await routeTo();
  }
}

function intentForCurrentTab() {
  const route = parseHash();
  if (route.view === "options" || route.view === "options-overview") {
    return { kind: "options_prices", force: false };
  }
  if (route.view === "macro") {
    if (route.tab === "labor" && (route.family === "labor" || route.family === "growth")) {
      return { kind: "macro", tab: "labor", force: false };
    }
    return { kind: "macro", tab: route.tab, force: false };
  }
  if (route.view === "macro-overview" || route.view === "macro-hub" || route.view === "macro-cn") {
    return { kind: "macro", force: false };
  }
  if (route.view === "board-overview") {
    return {
      kind: "vol",
      scope: "board",
      board: route.board || "index",
      force: false,
    };
  }
  const board = marketBoard(route.id || DEFAULT_MARKET_ID);
  return { kind: "vol", scope: "board", board, force: false };
}

function intentForCurrentSymbol() {
  const route = parseHash();
  if (route.view === "options" && route.ticker) {
    return { kind: "options_prices", ticker: route.ticker, force: true };
  }
  if (route.view === "market" && route.id) {
    return { kind: "vol", scope: "market", marketId: route.id, force: true };
  }
  return null;
}

function bindRefreshMenu() {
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
        const intent = intentForCurrentSymbol();
        if (intent) start(intent);
      } else if (action === "asia") {
        start({ kind: "vol", scope: "asia", force: true });
      } else if (action === "tab") {
        start(intentForCurrentTab());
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

function allowedMacroFamily(tab, family) {
  if (!tab || !family) return false;
  if (tab === "cn") return CN_FAMILIES.includes(family);
  if (tab === "labor") return family === "labor" || family === "growth";
  if (tab === "capex") {
    const group = (appState.macroSummaryCache?.groups || []).find((g) => g.id === tab);
    const families = ((group && group.families) || []).filter((f) => !f.ui_hidden);
    if (families.length) return families.some((f) => f.id === family);
    return CAPEX_FAMILIES.includes(family);
  }
  const group = (appState.macroSummaryCache?.groups || []).find((g) => g.id === tab);
  const families = ((group && group.families) || []).filter((f) => !f.ui_hidden);
  if (families.length) return families.some((f) => f.id === family);
  if (family === "us_10y1y") return false;
  return FAMILY_TAB[family] === tab;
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
  else if (route.view === "macro-overview") renderMacroOverview(route);
  else if (route.view === "macro") {
    renderMacroFamilyPanel(route);
  }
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
  if (route.view === "macro-overview") {
    return `macro-overview:${route.tab || "rates"}`;
  }
  if (route.view === "macro-stack" || route.view === "macro-hub" || route.view === "macro-cn" || route.view === "macro") {
    return `macro:${route.tab || "rates"}:${route.family || ""}`;
  }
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
  attachRefresh({ afterLane: afterRefreshLane });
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
  resumeRunning();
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

function canonicalLaborHash(route) {
  if (route.view === "macro-overview") return "#/macro/labor";
  if (route.view === "macro" && route.family) return `#/macro/labor/${route.family}`;
  return "#/macro/labor";
}

async function routeTo() {
  /** hash 变化时拉详情 cache 再 render。 */
  clearRefreshContinueMode();
  const route = parseHash();
  if (route.laborAlias) {
    location.replace(canonicalLaborHash(route));
    return;
  }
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
  } else if (route.view === "macro-overview" && route.macroInvalid) {
    location.replace("#/macro");
    return;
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
  } else if (route.view === "macro-cn" || route.view === "macro-stack" || route.view === "macro-hub" || route.view === "macro-overview" || route.view === "macro") {
    appState.detailCache = null;
    const needsChina = route.view === "macro-overview"
      || (route.view === "macro" && route.tab === "cn");
    if (needsChina && !appState.cnMacroCache) {
      try {
        appState.cnMacroCache = await api("/api/macro/cn");
      } catch (err) {
        console.error(err);
        appState.cnMacroCache = null;
      }
    }
    appState.detailCache = null;
    appState.macroDetailCache = null;
    if (!appState.macroSummaryCache) {
      try {
        appState.macroSummaryCache = await api("/api/macro/summary");
      } catch (err) {
        console.error(err);
        appState.macroSummaryCache = null;
      }
    }
    if (route.view === "macro") {
      if (route.tab === "cn" && route.family === "cn") {
        location.replace("#/macro/cn");
        return;
      }
      if (!allowedMacroFamily(route.tab, route.family)) {
        location.replace(`#/macro/${route.tab}`);
        return;
      }
      appState.macroFocusId = route.family;
    }
    const focusId = appState.macroFocusId;
    const prevTab = focusId && (
      (route.tab === "capex" && CAPEX_FAMILIES.includes(focusId))
        ? "capex"
        : FAMILY_TAB[focusId]
    );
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
