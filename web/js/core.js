/** i18n, API, auth, theme, header chrome. */
import {
  LANGS, MACRO_TABS, CN_FAMILIES, DEFAULT_MARKET_ID, DEFAULT_OPTION_TICKER, THEME_KEY, TOOLTIP_PREF_KEY,
  TOKEN_KEY, SENTIMENT_BOARDS, DEFAULT_MARKET_BY_BOARD, MARKET_BOARD, BOARD_TAB_HIDDEN_MARKETS,
  DATA_GAP_MARKETS, OVERVIEW_BOARD_ORDER, appState, hub,
} from "./state.js";

let authMenuOutsideBound = false;

export function detectLang() {
  /** 优先 localStorage，否则按浏览器语言。 */
  const stored = localStorage.getItem("web4_board_lang");
  if (stored && LANGS.some((l) => l.id === stored)) return stored;
  const nav = (navigator.language || "en").toLowerCase();
  if (nav.startsWith("zh-tw") || nav.startsWith("zh-hk") || nav.includes("hant")) return "zh-TW";
  if (nav === "zh" || nav.startsWith("zh-cn") || nav.startsWith("zh-hans")) return "zh-CN";
  if (nav.startsWith("ja")) return "ja";
  if (nav.startsWith("ko")) return "ko";
  return "en";
}

export function lookup(obj, key) {
  const parts = key.split(".");
  let acc = obj;
  for (let i = 0; i < parts.length; i += 1) {
    if (acc && acc[parts.slice(i).join(".")] !== undefined) {
      return acc[parts.slice(i).join(".")];
    }
    if (!acc || acc[parts[i]] === undefined) return undefined;
    acc = acc[parts[i]];
  }
  return acc;
}

export function t(key, params = {}) {
  /** 取当前语言包文案，支持 {name} 插值。 */
  let text = lookup(appState.i18n, key);
  if (text === undefined) text = key;
  return String(text).replace(/\{(\w+)\}/g, (_, name) => (
    params[name] !== undefined && params[name] !== null ? String(params[name]) : ""
  ));
}

export function marketPair(id) {
  /** 当前市场的标的名 / 波动率名；缺 key 时不回传 raw path。 */
  const undKey = `marketNames.${id}.underlying`;
  const volKey = `marketNames.${id}.vol`;
  const und = t(undKey);
  const vol = t(volKey);
  return {
    underlying: und === undKey ? "" : und,
    vol: vol === volKey ? "" : vol,
  };
}

export const MARKET_CHART_CODE = {
  us_dji_vxd: "DIA",
  us_spx_vix: "SPY",
  us_spx_vixeq: "SPY",
  us_ndx_vxn: "QQQ",
  us_rut_rvx: "IWM",
  us_efa_vxefa: "EFA",
  jp_n225_jniv: "N225",
  hk_hsi_vhsi: "HSI",
  hk_hscei_vhscei: "HSCEI",
  us_fxi_vxfxi: "FXI",
  cn_50etf_qvix: "510050",
  cn_300etf_qvix: "510300",
  us_ewz_vxewz: "EWZ",
  us_eem_vxeem: "EEM",
  us_smh_vxsmh: "SMH",
  us_gdx_vxgdx: "GDX",
  us_spx_vix1d: "SPY",
  us_spx_vix9d: "SPY",
  us_spx_vix3m: "SPY",
  us_spx_vix6m: "SPY",
  us_spx_vix1y: "SPY",
  us_spx_vixmo: "SPY",
  us_aapl_vxapl: "AAPL",
  us_amzn_vxazn: "AMZN",
  us_googl_vxgog: "GOOGL",
  us_gs_vxgs: "GS",
  us_gld_gvz: "GLD",
  us_slv_vxslv: "SLV",
  us_uso_ovx: "USO",
  us_ung_vxung: "UNG",
  us_ibit_bitvx: "IBIT",
  us_tlt_vxtlt: "TLT",
  us_ief_vxief: "IEF",
  us_hyg_vxhyg: "HYG",
  us_lqd_vxlqd: "LQD",
};

const TERM_CHART_SUFFIX = {
  us_spx_vix1d: "1D",
  us_spx_vix9d: "9D",
  us_spx_vix3m: "3M",
  us_spx_vix6m: "6M",
  us_spx_vix1y: "1Y",
};

export function termTenorLabel(id) {
  /** 标普期限短标：1D / 9D / 3M / 6M / 1Y / VIXMO。 */
  if (id in TERM_CHART_SUFFIX) return TERM_CHART_SUFFIX[id];
  if (id === "us_spx_vixmo") return "VIXMO";
  return "";
}

export function marketUnderlyingChartTitle(id) {
  /** 行情 K 线图标题：本地化名称 + 括号代码（标普期限带 标普500-3M（SPY） 前缀）。 */
  const pair = id ? marketPair(id) : {};
  let base = pair.underlying || "";
  if (id in TERM_CHART_SUFFIX) {
    const spx = marketPair("us_spx_vix").underlying || "S&P 500";
    base = `${spx}-${TERM_CHART_SUFFIX[id]}`;
  } else if (id === "us_spx_vixmo") {
    const spx = marketPair("us_spx_vix").underlying || "S&P 500";
    base = base ? `${spx}-${base}` : spx;
  }
  const code = MARKET_CHART_CODE[id] || "";
  if (!code || base.toUpperCase() === code.toUpperCase()) return base;
  const lang = appState.lang || "zh-CN";
  const cjk = lang.startsWith("zh") || lang === "ja";
  return cjk ? `${base}（${code}）` : `${base} (${code})`;
}

export function tm(key, extra = {}) {
  /** 带上当前详情页标的/波动率名的 t()。 */
  const id = appState.detailCache && appState.detailCache.id;
  const pair = id ? marketPair(id) : {};
  return t(key, { ...pair, ...extra });
}

export async function loadI18n(id) {
  /** 加载 /i18n/{id}.json 并更新 document.lang。 */
  const res = await fetch(`/i18n/${id}.json`, { cache: "no-store" });
  if (!res.ok) throw new Error(`i18n ${id} ${res.status}`);
  appState.i18n = await res.json();
  appState.lang = id;
  document.documentElement.lang = id;
  document.title = t("meta.title");
  const skip = document.getElementById("skip-link");
  if (skip) skip.textContent = t("nav.skip");
}

export function authHeaders(extra = {}) {
  /** 若已登录则附带 Bearer JWT。 */
  const token = localStorage.getItem(TOKEN_KEY);
  const headers = { ...extra };
  if (token) headers.Authorization = `Bearer ${token}`;
  return headers;
}

export function isAdmin() {
  return appState.currentUser && appState.currentUser.role === "admin";
}

const TOOLTIP_VIEWER_EMAIL = "13127891253@163.com";

export function canSeeTooltips() {
  const email = appState.currentUser && appState.currentUser.email;
  return typeof email === "string" && email.trim().toLowerCase() === TOOLTIP_VIEWER_EMAIL;
}

/** Persisted ECharts tooltip preference; default on. HTML title= tips ignore this. */
export function echartsTooltipsPrefOn() {
  const stored = localStorage.getItem(TOOLTIP_PREF_KEY);
  if (stored === null || stored === "") return true;
  return stored !== "0" && stored !== "false" && stored !== "off";
}

export function setEchartsTooltipsPref(on) {
  localStorage.setItem(TOOLTIP_PREF_KEY, on ? "1" : "0");
}

/** Gate for floating ECharts tooltips (email allowlist ∩ user toggle). */
export function echartsTooltipsEnabled() {
  return canSeeTooltips() && echartsTooltipsPrefOn();
}

export function tooltipTitle(text) {
  if (!canSeeTooltips() || text == null || text === "") return "";
  const safe = String(text).replace(/&/g, "&amp;").replace(/"/g, "&quot;");
  return ` title="${safe}"`;
}

export async function api(path) {
  /** GET JSON；非 2xx 抛错。 */
  const res = await fetch(path, { credentials: "include", cache: "no-store", headers: authHeaders() });
  if (!res.ok) throw new Error(`${path} -> ${res.status}`);
  return res.json();
}

export function showToast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.hidden = false;
  setTimeout(() => { el.hidden = true; }, 2500);
}

export function parseBjMs(value) {
  if (!value) return null;
  const ms = Date.parse(String(value).replace(" ", "T") + "+08:00");
  return Number.isNaN(ms) ? null : ms;
}

export function latestMarketAsOf(markets) {
  const dates = (markets || []).map((m) => m.as_of).filter(Boolean).sort();
  return dates.length ? dates[dates.length - 1] : "—";
}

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
    || route.view === "macro-hub"
    || route.view === "macro-cn"
    || route.view === "macro-stack"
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
  if (tab === "labor") return ["labor", "growth"];
  const fallback = {
    rates: ["us_yields", "us_10y3m", "us_10y2y", "us_debt", "us_fed_treasuries"],
    inflation: ["cpi", "cpi_core", "pce", "pce_core", "ppi"],
    supply: ["market", "USAR", "MP", "RKLB", "SPCX", "TSLA", "GOOGL", "AAPL", "IBM", "AMZN", "META", "MSFT", "ORCL"],
    capex: ["six", "AMZN", "GOOGL", "META", "MSFT", "ORCL", "SPCX"],
  };
  const group = (appState.macroSummaryCache?.groups || []).find((g) => g.id === tab);
  const rows = ((group && group.families) || []).filter((f) => !f.ui_hidden).map((f) => f.id);
  return rows.length ? rows : (fallback[tab] || []);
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
  const activeTab = (route.overviewRoot || route.stackRoot) ? "rates" : (route.tab || "rates");
  nav.hidden = false;
  nav.innerHTML = MACRO_TABS.map((tab) => (
    boardTabLink(`#/macro/${tab}`, t(`tabs.${tab}`), tab === activeTab)
  )).join("");
}

function renderMacroHubSubtabs(nav, activeTab = "") {
  renderMacroOverviewChips(nav, { tab: activeTab || "rates", overviewRoot: !activeTab });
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

function renderMacroSubtabs(nav, route) {
  const tab = route.tab;
  const overview = route.view === "macro-overview";
  const group = (appState.macroSummaryCache?.groups || []).find((g) => g.id === tab);
  const families = ((group && group.families) || []).filter((f) => !f.ui_hidden);
  const overviewLink = boardTabLink(`#/macro/${tab}`, t("tabs.overview"), overview);
  nav.hidden = false;
  if (tab === "labor" || tab === "growth" || !families.length) {
    const fam = families[0];
    const detailHref = fam ? `#/macro/${tab}/${fam.id}` : `#/macro/${tab}`;
    nav.innerHTML = overviewLink + (fam
      ? boardTabLink(detailHref, t(`tabs.${tab}`), !overview)
      : "");
    return;
  }
  if (!overview) {
    const focus = route.family || appState.macroFocusId;
    if (!focus || !families.some((f) => f.id === focus)) {
      appState.macroFocusId = (families.find((f) => !f.missing) || families[0]).id;
    } else {
      appState.macroFocusId = focus;
    }
  }
  nav.innerHTML = overviewLink + families.map((row) => {
    const active = !overview && row.id === (route.family || appState.macroFocusId);
    const labelPath = `macro.families.${row.id}`;
    const label = t(labelPath) === labelPath ? row.id : t(labelPath);
    return boardTabLink(`#/macro/${tab}/${row.id}`, label, active);
  }).join("");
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
  if (route.view === "macro-stack" || route.view === "macro-hub" || route.view === "macro-cn") {
    renderMacroOverviewChips(nav, route);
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

export function marketShortName(id) {
  const key = `marketNames.${id}.underlying`;
  const name = t(key);
  if (name !== key) return name;
  const marketsKey = `markets.${id}`;
  const full = t(marketsKey);
  if (full !== marketsKey) {
    const head = String(full).split("/")[0].trim();
    if (head) return head;
  }
  return id;
}

export function isCnMarginMarket(id) {
  return id === "cn_50etf_qvix" || id === "cn_300etf_qvix";
}

export function fmtNum(v, digits = 2) {
  if (v == null || Number.isNaN(v)) return "—";
  return Number(v).toFixed(digits);
}

export function fmtPct(v) {
  if (v == null || Number.isNaN(v)) return "—";
  return `${v >= 0 ? "+" : ""}${v.toFixed(1)}%`;
}

export function signedClass(v) {
  if (v == null) return "";
  if (v > 0) return "pos";
  if (v < 0) return "neg";
  return "";
}

export function subtabEqualHtml(inner) {
  return `<div class="summary-strip market-subtabs"><div class="subtab-equal-row">${inner}</div></div>`;
}

export function subtabScrollHtml(inner) {
  return `<div class="summary-strip market-subtabs options-ticker-strip"><div class="subtab-scroll-row">${inner}</div></div>`;
}

export function syncStickyOffsets() {
  const header = document.querySelector(".header");
  if (!header) return;
  document.documentElement.style.setProperty(
    "--header-sticky-offset",
    `${Math.ceil(header.getBoundingClientRect().height)}px`,
  );
}

export function stickyChromeHeight() {
  const header = document.querySelector(".header");
  const headerH = header ? header.getBoundingClientRect().height : 0;
  const subtabs = document.querySelector(".macro-panel .subtab-strip.sticky-subtabs");
  if (!subtabs) return headerH;
  const style = window.getComputedStyle(subtabs);
  if (style.position !== "sticky" && style.position !== "fixed") return headerH;
  return headerH + subtabs.getBoundingClientRect().height;
}

export function scrollMacroChartIntoView(el) {
  if (!el) return;
  const stickyH = stickyChromeHeight();
  const rect = el.getBoundingClientRect();
  const viewH = Math.max(window.innerHeight - stickyH, 1);
  const topGap = rect.height >= viewH
    ? stickyH + 8
    : stickyH + (viewH - rect.height) / 2;
  const top = window.scrollY + rect.top - topGap;
  window.scrollTo({ top: Math.max(0, top), behavior: "smooth" });
}

export function scrollActiveSubtabIntoView() {
  const active = document.querySelector("#board-tabs .board-tab.active")
    || document.querySelector(".summary-strip.market-subtabs .summary-chip.active");
  if (!active) return;
  active.scrollIntoView({ inline: "center", block: "nearest", behavior: "smooth" });
}

export function currentTheme() {
  const stored = localStorage.getItem(THEME_KEY);
  if (stored === "light" || stored === "dark") return stored;
  return document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
}

export function applyTheme(theme) {
  const next = theme === "dark" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", next);
  localStorage.setItem(THEME_KEY, next);
}

const THEME_ICON_SUN = `<svg class="theme-icon" viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" focusable="false"><circle cx="12" cy="12" r="4" fill="none" stroke="currentColor" stroke-width="1.75"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round"/></svg>`;
const THEME_ICON_MOON = `<svg class="theme-icon" viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" focusable="false"><path d="M21 14.5A8.5 8.5 0 0 1 9.5 3 7 7 0 1 0 21 14.5z" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linejoin="round"/></svg>`;

export function renderThemeToggle() {
  const el = document.getElementById("theme-toggle");
  if (!el) return;
  const theme = currentTheme();
  const next = theme === "light" ? "dark" : "light";
  const label = `${t("theme.label")}: ${next === "dark" ? t("theme.dark") : t("theme.light")}`;
  const safeLabel = label.replace(/"/g, "&quot;");
  const icon = theme === "light" ? THEME_ICON_MOON : THEME_ICON_SUN;
  el.innerHTML = `<button type="button" class="theme-toggle-btn" aria-label="${safeLabel}" title="${safeLabel}">${icon}</button>`;
  const btn = el.querySelector("button");
  if (!btn) return;
  btn.onclick = () => {
    applyTheme(next);
    renderThemeToggle();
    if (parseHash().view === "market" && appState.detailCache) hub.loadSeries();
  };
}

const TOOLTIP_ICON_ON = `<svg class="theme-icon" viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" focusable="false"><path d="M4 5h16v10H8l-4 4V5z" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linejoin="round"/><path d="M8 9h8M8 12h5" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round"/></svg>`;
const TOOLTIP_ICON_OFF = `<svg class="theme-icon" viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" focusable="false"><path d="M4 5h16v10H8l-4 4V5z" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linejoin="round"/><path d="M5 5l14 14" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round"/></svg>`;

export function renderTooltipToggle() {
  const el = document.getElementById("tooltip-toggle");
  if (!el) return;
  if (!canSeeTooltips()) {
    el.hidden = true;
    el.innerHTML = "";
    return;
  }
  el.hidden = false;
  const on = echartsTooltipsPrefOn();
  const label = on ? t("tooltipToggle.on") : t("tooltipToggle.off");
  const safeLabel = label.replace(/"/g, "&quot;");
  const icon = on ? TOOLTIP_ICON_ON : TOOLTIP_ICON_OFF;
  el.innerHTML = `<button type="button" class="theme-toggle-btn tooltip-toggle-btn${on ? "" : " is-off"}" aria-pressed="${on ? "true" : "false"}" aria-label="${safeLabel}" title="${safeLabel}">${icon}</button>`;
  const btn = el.querySelector("button");
  if (!btn) return;
  btn.onclick = () => {
    setEchartsTooltipsPref(!on);
    renderTooltipToggle();
    const route = parseHash();
    if (route.view === "market" && appState.detailCache && typeof hub.loadSeries === "function") {
      hub.loadSeries();
    } else if (typeof hub.render === "function") {
      hub.render();
    }
  };
}

export function renderLangSelect() {
  const sel = document.getElementById("lang-select");
  sel.innerHTML = LANGS.map((item) => (
    `<option value="${item.id}"${item.id === appState.lang ? " selected" : ""}>${item.label}</option>`
  )).join("");
  sel.onchange = () => hub.setLang(sel.value);
}

export function userInitial(email) {
  const local = String(email || "?").split("@")[0];
  const ch = [...local].find((c) => /[a-zA-Z0-9\u4e00-\u9fff]/.test(c));
  return (ch || "?").toUpperCase();
}

export function bindAuthMenuOutsideClose() {
  if (authMenuOutsideBound) return;
  authMenuOutsideBound = true;
  document.addEventListener("click", (e) => {
    const root = document.getElementById("auth-account");
    const menu = document.getElementById("auth-menu");
    const btn = document.getElementById("auth-user-btn");
    if (!menu || menu.hidden) return;
    if (root && root.contains(e.target)) return;
    menu.hidden = true;
    if (btn) btn.setAttribute("aria-expanded", "false");
  });
}

export function renderAccount() {
  const el = document.getElementById("auth-account");
  if (!el) return;
  if (!appState.currentUser) {
    el.innerHTML = `<button type="button" class="auth-btn" id="auth-open-login">${t("auth.login")}</button>`;
    document.getElementById("auth-open-login").onclick = () => openAuthModal("login");
    return;
  }
  const email = appState.currentUser.email || "";
  const initial = userInitial(email);
  el.innerHTML = `
    <button type="button" class="auth-avatar-btn" id="auth-user-btn" aria-label="${email}"${tooltipTitle(email)} aria-expanded="false" aria-haspopup="true">
      <span class="auth-avatar" aria-hidden="true">${initial}</span>
    </button>
    <div class="auth-dropdown" id="auth-menu" hidden>
      <div class="auth-dropdown-email">${email}</div>
      <button type="button" id="auth-logout">${t("auth.logout")}</button>
    </div>`;
  const btn = document.getElementById("auth-user-btn");
  const menu = document.getElementById("auth-menu");
  btn.onclick = () => {
    menu.hidden = !menu.hidden;
    btn.setAttribute("aria-expanded", menu.hidden ? "false" : "true");
  };
  document.getElementById("auth-logout").onclick = () => {
    localStorage.removeItem(TOKEN_KEY);
    appState.currentUser = null;
    hub.render();
  };
  bindAuthMenuOutsideClose();
}

export function setAuthError(msg) {
  const el = document.getElementById("auth-error");
  if (!msg) {
    el.hidden = true;
    el.textContent = "";
    return;
  }
  el.hidden = false;
  el.textContent = msg;
}

export function setAuthMsg(msg) {
  const el = document.getElementById("auth-msg");
  if (!msg) {
    el.hidden = true;
    el.textContent = "";
    return;
  }
  el.hidden = false;
  el.textContent = msg;
}

export function openAuthModal(mode) {
  /** 打开登录弹层；mode: login | register | forgot | reset。 */
  appState.authMode = mode;
  const modal = document.getElementById("auth-modal");
  modal.hidden = false;
  setAuthError("");
  setAuthMsg("");
  const titleKey = {
    login: "auth.login",
    register: "auth.register",
    forgot: "auth.forgot",
    reset: "auth.reset",
  }[mode];
  document.getElementById("auth-title").textContent = t(titleKey);
  document.getElementById("auth-email-label").textContent = t("auth.email");
  document.getElementById("auth-password-label").textContent = mode === "reset"
    ? t("auth.newPassword")
    : t("auth.password");
  document.getElementById("auth-token-label").textContent = t("auth.token");
  document.getElementById("auth-submit").textContent = t("auth.submit");
  document.getElementById("auth-to-register").textContent = t("auth.register");
  document.getElementById("auth-to-login").textContent = t("auth.login");
  document.getElementById("auth-to-forgot").textContent = t("auth.forgot");
  document.getElementById("auth-to-register").hidden = mode === "register";
  document.getElementById("auth-to-login").hidden = mode === "login";
  document.getElementById("auth-to-forgot").hidden = mode === "forgot";
  document.getElementById("auth-token-row").hidden = mode !== "reset";
  document.getElementById("auth-password-row").hidden = mode === "forgot";
  document.getElementById("auth-password").required = mode !== "forgot";
  document.getElementById("auth-token").required = mode === "reset";
  if (mode !== "reset") document.getElementById("auth-token").value = "";
  if (mode !== "reset") document.getElementById("auth-password").value = "";
}

export function closeAuthModal() {
  document.getElementById("auth-modal").hidden = true;
}

export async function submitAuth(event) {
  /** 登录 / 注册 / 忘记密码 / 重置密码。 */
  event.preventDefault();
  setAuthError("");
  setAuthMsg("");
  const email = document.getElementById("auth-email").value.trim();
  const password = document.getElementById("auth-password").value;
  const token = document.getElementById("auth-token").value.trim();
  try {
    if (appState.authMode === "forgot") {
      const res = await fetch("/api/auth/forgot", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) {
        setAuthError(body.detail || t("auth.error"));
        return;
      }
      if (body.reset_token) {
        document.getElementById("auth-token").value = body.reset_token;
        openAuthModal("reset");
        setAuthMsg(t("auth.resetTokenHint"));
      } else {
        setAuthMsg(t("auth.forgotNoMail"));
      }
      return;
    }
    if (appState.authMode === "reset") {
      const res = await fetch("/api/auth/reset", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, token, password }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) {
        setAuthError(typeof body.detail === "string" ? body.detail : t("auth.error"));
        return;
      }
      localStorage.removeItem(TOKEN_KEY);
      appState.currentUser = null;
      openAuthModal("login");
      setAuthMsg(t("auth.resetOk"));
      return;
    }
    const path = appState.authMode === "register" ? "/api/auth/register" : "/api/auth/login";
    const res = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) {
      const detail = body.detail;
      setAuthError(typeof detail === "string" ? detail : t("auth.error"));
      return;
    }
    localStorage.setItem(TOKEN_KEY, body.token);
    appState.currentUser = body.user;
    closeAuthModal();
    hub.render();
  } catch (err) {
    setAuthError(t("auth.error"));
  }
}

export async function restoreSession() {
  /** 用 localStorage 中的 JWT 调 /api/auth/me。 */
  const token = localStorage.getItem(TOKEN_KEY);
  if (!token) {
    appState.currentUser = null;
    return;
  }
  const res = await fetch("/api/auth/me", { headers: authHeaders(), cache: "no-store" });
  if (!res.ok) {
    localStorage.removeItem(TOKEN_KEY);
    appState.currentUser = null;
    return;
  }
  appState.currentUser = await res.json();
}

export function bindAuthModal() {
  document.getElementById("auth-close").onclick = closeAuthModal;
  document.getElementById("auth-to-register").onclick = () => openAuthModal("register");
  document.getElementById("auth-to-login").onclick = () => openAuthModal("login");
  document.getElementById("auth-to-forgot").onclick = () => openAuthModal("forgot");
  document.getElementById("auth-form").onsubmit = submitAuth;
  document.getElementById("auth-modal").addEventListener("click", (e) => {
    if (e.target.id === "auth-modal") closeAuthModal();
  });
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

export function renderHeader() {
  /** 页头：Brand、搜索、枢纽、子 tab、管理员刷新；页脚放更新/缓存时间。 */
  document.title = t("meta.title");
  const searchInput = document.querySelector("[data-global-search-input]");
  if (searchInput) searchInput.placeholder = t("search.placeholder");
  document.getElementById("disclaimer").textContent = t("detail.disclaimer");
  renderLangSelect();
  renderAccount();
  renderThemeToggle();
  renderTooltipToggle();
  const route = parseHash();
  renderTabs(route);
  renderRefreshMenu();
  renderPageMeta(route);
  syncStickyOffsets();
}

export function renderPageMeta(route) {
  const el = document.getElementById("page-meta");
  if (!el) return;
  if (!appState.summaryCache) {
    el.textContent = "";
    return;
  }
  const parts = [
    t("home.dataUpdated", { time: latestMarketAsOf(appState.summaryCache.markets) }),
    t("home.cacheGenerated", { time: appState.summaryCache.generated_at_bj || "—" }),
  ];
  const onMacro = route.view === "macro"
    || route.view === "macro-overview"
    || route.view === "macro-hub"
    || route.view === "macro-cn"
    || route.view === "macro-stack";
  if (onMacro && appState.macroSummaryCache?.generated_at_bj) {
    parts.push(t("macro.cacheGenerated", { time: appState.macroSummaryCache.generated_at_bj }));
  }
  if ((route.view === "options" || route.view === "options-overview") && appState.optionsSummaryCache) {
    const opt = appState.optionsSummaryCache;
    parts.push(t("options.cacheGenerated", {
      time: opt.generated_at_bj || opt.as_of || "—",
    }));
  }
  el.textContent = parts.join(" · ");
}

export function setRefreshUiBusy(busy, text, { showBanner = true, mode = null } = {}) {
  const nextMode = mode || (busy ? "running" : "idle");
  appState.refreshUiMode = nextMode;
  const running = nextMode === "running";
  const canAbort = running;
  document.querySelectorAll(".refresh-dropdown-item").forEach((el) => {
    el.disabled = running;
  });
  const btn = document.getElementById("refresh-menu-btn");
  if (btn) {
    btn.disabled = false;
    btn.classList.toggle("loading", canAbort);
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
