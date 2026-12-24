/** i18n, API, formatting, theme, header chrome (re-exports auth.js & nav.js). */
import {
  LANGS, THEME_KEY, TOOLTIP_PREF_KEY, TOKEN_KEY, appState, hub,
} from "./state.js";
import { renderAccount } from "./auth.js";
import { parseHash, renderTabs } from "./nav.js";

export {
  userInitial, bindAuthMenuOutsideClose, renderAccount, setAuthError, setAuthMsg,
  openAuthModal, closeAuthModal, submitAuth, restoreSession, bindAuthModal,
} from "./auth.js";
export {
  parseHash, boardOverviewHref, marketBoard, defaultMarketForBoard,
  sortBoardMarkets, renderTabs,
} from "./nav.js";

export function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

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
  hub.renderRefreshMenu();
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
  const onMacro = route.view === "macro" || route.view === "macro-overview";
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
