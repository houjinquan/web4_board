/** Hash routing, Data Center mega menu, and board/macro/options subtabs. */
import {
  MACRO_TABS, CN_FAMILIES, MACRO_TAB_FAMILIES, DEFAULT_MARKET_ID, DEFAULT_OPTION_TICKER,
  SENTIMENT_BOARDS, DEFAULT_MARKET_BY_BOARD, MARKET_BOARD, BOARD_TAB_HIDDEN_MARKETS,
  DATA_GAP_MARKETS, OVERVIEW_BOARD_ORDER, appState,
} from "./state.js";
import { t, marketShortName } from "./core.js";

export function parseHash() {
  /** #/ 首页；#/m 情绪综合页顶；#/m/b/{board} 综合页滚到该板；#/m/{id} 详情；
   *  #/options 期权综合；#/options/{ticker}；#/macro 宏观总览；#/macro/{tab} 类综合；
   *  #/macro/{tab}/{family} 宏观详情；#/macro/i/{id}。 */
  const raw = (location.hash || "#/").replace(/^#/, "");
  const parts = raw.split("/").filter(Boolean);
  if (parts[0] === "m") {
    // Bare #/m and invalid #/m/b/... land on 指数情绪 overview (no separate 综合 page).
    if (!parts[1]) return { view: "board-overview", board: "index" };
    if (parts[1] === "b") {
      const board = SENTIMENT_BOARDS.includes(parts[2]) ? parts[2] : "";
      if (!board) return { view: "board-overview", board: "index", boardInvalid: true };
      return { view: "board-overview", board };
    }
    return { view: "market", id: parts[1] };
  }
  if (parts[0] === "options") {
    if (!parts[1]) return { view: "options-overview" };
    return { view: "options", ticker: parts[1].toUpperCase() };
  }
  if (parts[0] === "tune") return { view: "tune" };
  if (parts[0] === "macro") {
    if (!parts[1]) return { view: "macro-overview", tab: "rates", overviewRoot: true };
    if (parts[1] === "i" && parts[2]) {
      return { view: "macro-detail", id: parts[2] };
    }
    if (parts[1] === "growth") {
      if (parts[2]) {
        return { view: "macro", tab: "labor", family: parts[2], laborAlias: true };
      }
      return { view: "macro-overview", tab: "labor", laborAlias: true };
    }
    if (MACRO_TABS.includes(parts[1])) {
      if (parts[2]) return { view: "macro", tab: parts[1], family: parts[2] };
      return { view: "macro-overview", tab: parts[1] };
    }
    return { view: "macro-overview", tab: "rates", overviewRoot: true, macroInvalid: true };
  }
  return { view: "home" };
}

export function boardOverviewHref(board) {
  return `#/m/b/${board}`;
}

export function marketBoard(id) {
  /** 市场所属情绪板：summary 卡片优先，否则用静态表，再否则指数板。 */
  const markets = appState.summaryCache?.markets || [];
  const hit = markets.find((m) => m.id === id);
  if (hit && SENTIMENT_BOARDS.includes(hit.board)) return hit.board;
  if (id && MARKET_BOARD[id]) return MARKET_BOARD[id];
  return "index";
}

export function defaultMarketForBoard(board) {
  return DEFAULT_MARKET_BY_BOARD[board] || DEFAULT_MARKET_ID;
}

export function sortBoardMarkets(boardId, items, getId = (item) => item.id) {
  const order = OVERVIEW_BOARD_ORDER[boardId] || [];
  return (items || [])
    .map((item, i) => ({ item, i, id: getId(item) }))
    .sort((a, b) => {
      const gap = Number(DATA_GAP_MARKETS.has(a.id)) - Number(DATA_GAP_MARKETS.has(b.id));
      if (gap) return gap;
      if (order.length) {
        const ia = order.indexOf(a.id);
        const ib = order.indexOf(b.id);
        const pa = ia === -1 ? order.length + a.i : ia;
        const pb = ib === -1 ? order.length + b.i : ib;
        if (pa !== pb) return pa - pb;
      }
      return a.i - b.i;
    })
    .map(({ item }) => item);
}

function isDataCenterRoute(route) {
  return route.view === "market"
    || route.view === "board-overview"
    || route.view === "options"
    || route.view === "options-overview"
    || route.view === "macro"
    || route.view === "macro-overview"
    || route.view === "macro-detail";
}

function dataHubHref(_route) {
  return boardOverviewHref("index");
}

function sentimentTabHref(board, _route) {
  /** Mega 板名一律进该板综合页；具体品种仍走悬停下拉。 */
  return boardOverviewHref(board);
}

function boardMarketsHtml(board) {
  const markets = (appState.summaryCache?.markets || []).filter((m) => m.board === board);
  const rawIds = markets.length
    ? markets.map((m) => m.id)
    : Object.keys(MARKET_BOARD).filter((id) => MARKET_BOARD[id] === board);
  const ids = sortBoardMarkets(board, rawIds, (id) => id);
  if (!ids.length) return "";
  return `
    <div class="hub-mega-markets" role="menu">
      ${ids.map((id) => (
        `<a href="#/m/${id}">${marketShortName(id)}</a>`
      )).join("")}
    </div>`;
}

function megaSentimentLinksHtml(route) {
  return SENTIMENT_BOARDS.map((board) => {
    const href = sentimentTabHref(board, route);
    const label = t(`tabs.${board}`);
    return `
      <div class="hub-mega-board" data-mega-board="${board}">
        <a href="${href}">${label}</a>
        ${boardMarketsHtml(board)}
      </div>`;
  }).join("");
}

function megaRow(catKey, catHref, linksHtml) {
  return `
    <div class="hub-mega-row">
      <a class="hub-mega-cat" href="${catHref}">${t(`hubs.cats.${catKey}`)}</a>
      <span class="hub-mega-sep" aria-hidden="true">|</span>
      <div class="hub-mega-links">${linksHtml}</div>
    </div>`;
}

function megaMacroFamilyIds(tab) {
  if (tab === "cn") return CN_FAMILIES;
  if (tab === "labor") return MACRO_TAB_FAMILIES.labor;
  const group = (appState.macroSummaryCache?.groups || []).find((g) => g.id === tab);
  const rows = ((group && group.families) || []).filter((f) => !f.ui_hidden).map((f) => f.id);
  return rows.length ? rows : (MACRO_TAB_FAMILIES[tab] || []);
}

function megaMacroFamilyLabel(tab, familyId) {
  if (tab === "cn") {
    const titles = {
      margin: t("cnMacro.titleMargin"),
      ipo: t("cnMacro.titleIpo"),
      holder: t("cnMacro.titleHolder"),
    };
    return titles[familyId] || familyId;
  }
  if (tab === "supply" && familyId !== "market") return familyId;
  if (tab === "capex" && familyId !== "six") return familyId;
  return macroFamilyChipLabel(familyId);
}

function megaMacroLinksHtml() {
  return MACRO_TABS.map((tab) => {
    const href = `#/macro/${tab}`;
    const families = megaMacroFamilyIds(tab);
    if (!families.length) {
      return `<a href="${href}">${t(`tabs.${tab}`)}</a>`;
    }
    const hrefs = tab === "cn"
      ? { margin: "#/macro/cn/margin", ipo: "#/macro/cn/ipo", holder: "#/macro/cn/holder" }
      : {};
    const links = families.map((familyId) => (
      `<a href="${hrefs[familyId] || `#/macro/${tab}/${familyId}`}">${megaMacroFamilyLabel(tab, familyId)}</a>`
    )).join("");
    return `
      <div class="hub-mega-board" data-mega-macro="${tab}">
        <a href="${href}">${t(`tabs.${tab}`)}</a>
        <div class="hub-mega-markets" role="menu">${links}</div>
      </div>`;
  }).join("");
}

function dataCenterMegaHtml(route) {
  const optionsLinks = `<a href="#/options">${t("tabs.options")}</a>`;
  const macroLinks = megaMacroLinksHtml();
  return `
    <div class="hub-mega" role="menu">
      ${megaRow("sentiment", boardOverviewHref("index"), megaSentimentLinksHtml(route))}
      ${megaRow("options", "#/options", optionsLinks)}
      ${megaRow("macro", "#/macro", macroLinks)}
    </div>`;
}

let dataHubMegaBound = false;
function bindDataHubMega() {
  if (dataHubMegaBound) return;
  dataHubMegaBound = true;
  document.addEventListener("click", (event) => {
    const wrap = document.querySelector("[data-hub-mega]");
    if (!wrap) return;
    const dataLink = event.target.closest?.('[data-hub="data"]');
    const coarse = window.matchMedia("(hover: none), (max-width: 768px)").matches;
    if (dataLink && wrap.contains(dataLink) && coarse) {
      event.preventDefault();
      wrap.classList.toggle("is-open");
      return;
    }
    if (!wrap.contains(event.target)) wrap.classList.remove("is-open");
  });
}

function renderHubNav(route) {
  const nav = document.getElementById("hub-nav");
  if (!nav) return;
  // Brand (Data Board) is home; hubs are data + research only, centered like coffee.
  const dataActive = isDataCenterRoute(route);
  nav.innerHTML = `
    <div class="hub-item-mega" data-hub-mega>
      <a class="hub-link${dataActive ? " active" : ""}" data-hub="data" href="${dataHubHref(route)}">${t("hubs.data")}</a>
      ${dataCenterMegaHtml(route)}
    </div>
    <a class="hub-link${route.view === "tune" ? " active" : ""}" data-hub="research" href="#/tune">${t("hubs.research")}</a>`;
  bindDataHubMega();
}

function boardTabLink(href, label, active) {
  return `<a class="board-tab${active ? " active" : ""}" href="${href}">${label}</a>`;
}

function renderSentimentSubtabs(nav, route) {
  if (route.view === "board-overview") {
    const active = SENTIMENT_BOARDS.includes(route.board) ? route.board : "index";
    nav.innerHTML = SENTIMENT_BOARDS.map((board) => boardTabLink(
      boardOverviewHref(board),
      t(`tabs.${board}`),
      board === active,
    )).join("");
    return;
  }
  const focusId = route.id || DEFAULT_MARKET_ID;
  const currentBoard = marketBoard(focusId);
  const markets = sortBoardMarkets(
    currentBoard,
    (appState.summaryCache?.markets || []).filter((m) => (
      m.board === currentBoard
      && (!BOARD_TAB_HIDDEN_MARKETS.has(m.id) || m.id === focusId)
    )),
  );
  if (!markets.length) {
    nav.innerHTML = boardTabLink(
      `#/m/${defaultMarketForBoard(currentBoard)}`,
      t("detail.loading"),
      true,
    );
    return;
  }
  nav.innerHTML = markets.map((m) => boardTabLink(
    `#/m/${m.id}`,
    marketShortName(m.id),
    m.id === focusId,
  )).join("");
}

function renderOptionsSubtabs(nav, route) {
  const overview = route.view === "options-overview";
  const focus = overview ? null : (route.ticker || DEFAULT_OPTION_TICKER).toUpperCase();
  const summary = appState.optionsSummaryCache || { tickers: [], missing: [] };
  const missing = new Set(summary.missing || []);
  const tickers = (summary.tickers || []).filter((id) => String(id).toUpperCase() !== "OAS_DAILY");
  const overviewLink = boardTabLink("#/options", t("tabs.overview"), overview);
  if (!tickers.length) {
    nav.innerHTML = overviewLink + (focus
      ? boardTabLink(`#/options/${focus}`, focus, !overview)
      : "");
    return;
  }
  nav.innerHTML = overviewLink + tickers.map((id) => {
    const active = !overview && id === focus;
    const stale = missing.has(id) ? " stale" : "";
    return `<a class="board-tab${active ? " active" : ""}${stale}" href="#/options/${id}">${id}</a>`;
  }).join("");
}

function renderMacroOverviewChips(nav, route) {
  const activeTab = route.overviewRoot ? "rates" : (route.tab || "rates");
  nav.hidden = false;
  nav.innerHTML = MACRO_TABS.map((tab) => (
    boardTabLink(`#/macro/${tab}`, t(`tabs.${tab}`), tab === activeTab)
  )).join("");
}

function macroFamilyChipLabel(familyId) {
  const key = `macro.families.${familyId}`;
  const label = t(key);
  return label === key ? familyId : label;
}

function renderMacroPanelChips(nav, route) {
  nav.hidden = false;
  if (route.tab === "labor") {
    const chips = [
      { family: "labor", href: "#/macro/labor/labor" },
      { family: "growth", href: "#/macro/labor/growth" },
    ];
    nav.innerHTML = chips.map(({ family, href }) => (
      boardTabLink(href, macroFamilyChipLabel(family), family === route.family)
    )).join("");
    return;
  }
  if (route.tab === "cn") {
    const titles = {
      margin: t("cnMacro.titleMargin"),
      ipo: t("cnMacro.titleIpo"),
      holder: t("cnMacro.titleHolder"),
    };
    nav.innerHTML = CN_FAMILIES.map((family) => (
      boardTabLink(`#/macro/cn/${family}`, titles[family], family === route.family)
    )).join("");
    return;
  }
  const group = (appState.macroSummaryCache?.groups || []).find((g) => g.id === route.tab);
  const families = ((group && group.families) || []).filter((f) => !f.ui_hidden);
  nav.innerHTML = families.map((row) => (
    boardTabLink(`#/macro/${route.tab}/${row.id}`, macroFamilyChipLabel(row.id), row.id === route.family)
  )).join("");
}

export function renderTabs(route) {
  renderHubNav(route);
  const nav = document.getElementById("board-tabs");
  if (!nav) return;
  if (!isDataCenterRoute(route)) {
    nav.innerHTML = "";
    nav.hidden = true;
    return;
  }
  if (route.view === "macro-detail") {
    nav.innerHTML = "";
    nav.hidden = true;
    return;
  }
  nav.hidden = false;
  if (route.view === "macro-overview") {
    renderMacroOverviewChips(nav, route);
    return;
  }
  if (route.view === "macro") {
    renderMacroPanelChips(nav, route);
    return;
  }
  if (route.view === "market" || route.view === "board-overview") {
    renderSentimentSubtabs(nav, route);
    return;
  }
  if (route.view === "options" || route.view === "options-overview") {
    renderOptionsSubtabs(nav, route);
  }
}
