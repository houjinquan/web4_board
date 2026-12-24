/** Shared mutable board state and cross-module callbacks. */
import { normalizeReturnOverlays } from "./returnOverlay.js";
export const LANGS = [
  { id: "zh-CN", label: "简体" },
  { id: "zh-TW", label: "繁體" },
  { id: "en", label: "EN" },
  { id: "ja", label: "日本語" },
  { id: "ko", label: "한국어" },
];
export const RANGES = ["1M", "3M", "6M", "1Y", "YTD", "3Y", "5Y", "10Y", "ALL"];
/** Index board markets kept off the top subtab row (still in Data Center mega). */
export const BOARD_TAB_HIDDEN_MARKETS = new Set([
  "cn_50etf_qvix",
  "cn_300etf_qvix",
]);
/** Admin-only focus pool on sentiment overview cards (yellow border). */
export const ADMIN_HIGHLIGHT_MARKETS = new Set([
  "us_dji_vxd",
  "us_spx_vix",
  "us_ndx_vxn",
  "jp_n225_jniv",
  "hk_hscei_vhscei",
  "us_rut_rvx",
  "us_efa_vxefa",
  "us_aapl_vxapl",
  "us_ibit_bitvx",
  "us_yinn_vhscei",
  "us_upro_vix",
  "us_tqqq_vix",
  "us_mstr_bitvx",
]);
/** Mid-series data gaps (2022–2025); overview cards sink these; admin also gets dim + ·缺. */
export const DATA_GAP_MARKETS = new Set([
  "us_fxi_vxfxi",
  "us_gdx_vxgdx",
  "us_slv_vxslv",
  "us_ung_vxung",
  "us_ief_vxief",
  "us_lqd_vxlqd",
  "us_hyg_vxhyg",
]);
/**
 * Sentiment board market order (shared by #/m/b/* overview, detail subtabs, and Data Center mega).
 * Gap markets still sink after this list. Boards omitted here keep summary / markets.json order.
 */
export const OVERVIEW_BOARD_ORDER = {
  index: [
    "us_dji_vxd",
    "us_spx_vix",
    "us_spx_vixeq",
    "us_ndx_vxn",
    "us_rut_rvx",
    "us_efa_vxefa",
    "us_ewz_vxewz",
    "us_eem_vxeem",
    "us_smh_vxsmh",
    "jp_n225_jniv",
    "hk_hsi_vhsi",
    "hk_hscei_vhscei",
    "us_vix_vvix",
  ],
  us_equity: [
    "us_yinn_vhscei",
    "us_upro_vix",
    "us_tqqq_vix",
    "us_mstr_bitvx",
    "us_aapl_vxapl",
    "us_amzn_vxazn",
    "us_googl_vxgog",
    "us_gs_vxgs",
    "us_ibm_vxibm",
  ],
  asset: [
    "us_ibit_bitvx",
    "us_gld_gvz",
    "us_uso_ovx",
  ],
};
export const MACRO_RANGES = ["1M", "3M", "6M", "1Y", "3Y", "5Y", "10Y", "20Y", "ALL"];
export const REFRESH_STALE_MS = 60 * 60 * 1000;
export const THEME_KEY = "web4_board_theme";
export const TOOLTIP_PREF_KEY = "web4_board_echarts_tooltips";
export const TOKEN_KEY = "web4_board_token";
export const UI_SESSION_KEY = "web4_board_ui_session";
export const MACRO_TABS = ["rates", "inflation", "labor", "supply", "capex", "cn"];
export const CN_FAMILIES = ["margin", "ipo", "holder"];
export const CAPEX_FAMILIES = ["six", "AMZN", "GOOGL", "META", "MSFT", "ORCL", "SPCX"];
export const RANGE_MONTHS = { "1M": 1, "3M": 3, "6M": 6, "1Y": 12, "3Y": 36, "5Y": 60, "10Y": 120, "20Y": 240 };
export const DEFAULT_MARKET_ID = "us_spx_vix";
export const HOME_MARKET_IDS = [
  "us_spx_vix",
  "us_ndx_vxn",
  "jp_n225_jniv",
  "hk_hscei_vhscei",
  "us_aapl_vxapl",
  "us_ibit_bitvx",
];
export const OAS_HISTORY_SERIES_KEY = "web4_board_oas_history_series";
export const OAS_EXPOSURE_VIEW_KEY = "web4_board_oas_exposure_view";
export const HOME_OPTION_TICKERS = ["QQQ", "SPY"];
export const SENTIMENT_BOARDS = ["index", "term", "us_equity", "asset", "bond"];
export const DEFAULT_MARKET_BY_BOARD = {
  index: "us_spx_vix",
  term: "us_spx_vix1d",
  us_equity: "us_aapl_vxapl",
  asset: "us_gld_gvz",
  bond: "us_tlt_vxtlt",
};
/** Fallback when summary cards are not loaded yet. Summary `board` wins once present. */
export const MARKET_BOARD = {
  us_dji_vxd: "index",
  us_spx_vix: "index",
  us_spx_vixeq: "index",
  us_ndx_vxn: "index",
  us_rut_rvx: "index",
  us_efa_vxefa: "index",
  jp_n225_jniv: "index",
  hk_hsi_vhsi: "index",
  hk_hscei_vhscei: "index",
  us_fxi_vxfxi: "index",
  cn_50etf_qvix: "index",
  cn_300etf_qvix: "index",
  us_ewz_vxewz: "index",
  us_eem_vxeem: "index",
  us_smh_vxsmh: "index",
  us_gdx_vxgdx: "index",
  us_vix_vvix: "index",
  us_spx_vix1d: "term",
  us_spx_vix9d: "term",
  us_spx_vix3m: "term",
  us_spx_vix6m: "term",
  us_spx_vix1y: "term",
  us_spx_vixmo: "term",
  us_aapl_vxapl: "us_equity",
  us_amzn_vxazn: "us_equity",
  us_googl_vxgog: "us_equity",
  us_gs_vxgs: "us_equity",
  us_ibm_vxibm: "us_equity",
  us_yinn_vhscei: "us_equity",
  us_upro_vix: "us_equity",
  us_tqqq_vix: "us_equity",
  us_mstr_bitvx: "us_equity",
  us_gld_gvz: "asset",
  us_slv_vxslv: "asset",
  us_uso_ovx: "asset",
  us_ung_vxung: "asset",
  us_ibit_bitvx: "asset",
  us_tlt_vxtlt: "bond",
  us_ief_vxief: "bond",
  us_hyg_vxhyg: "bond",
  us_lqd_vxlqd: "bond",
};
export const DEFAULT_OPTION_TICKER = "QQQ";
export const SUBPLOT_IDS = new Set(["atr", "rv"]);
export const PV_LINK_OVERLAYS = new Set([
  "p_v_link_ls",
  "p_v_link_ol",
  "p_v_link_os",
]);
export const RETIRED_PV_LINK_OVERLAYS = new Set([
  "p_v_link_ls_a",
  "p_v_link_ol_a",
  "p_v_link_os_a",
]);
const LEGACY_OVERLAYS = new Set([
  "strategy1_ls",
  "strategy1_long",
  "strategy1_short",
  "strategy1_ls_a",
  "strategy1_long_a",
  "strategy1_short_a",
  "donchian_mid",
  "donchian_long",
  "turtle_mid",
  "turtle_long",
]);

export const LEGACY_TO_FAMILY = {
  us_10y: "us_yields",
  us_tips_10y: "us_yields",
  us_breakeven_10y: "us_yields",
  us_1y: "us_10y1y",
  us_2y: "us_10y2y",
  us_3m: "us_10y3m",
  us_10y2y: "us_10y2y",
  us_10y3m: "us_10y3m",
  us_10y1y: "us_10y1y",
  cpi_nsa: "cpi",
  cpi_sa: "cpi",
  cpi_yoy: "cpi",
  cpi_mom: "cpi",
  cpi_core_nsa: "cpi_core",
  cpi_core_sa: "cpi_core",
  cpi_core_yoy: "cpi_core",
  cpi_core_mom: "cpi_core",
  pce_sa: "pce",
  pce_yoy: "pce",
  pce_mom: "pce",
  pce_core_sa: "pce_core",
  pce_core_yoy: "pce_core",
  pce_core_mom: "pce_core",
  ppi_level: "ppi",
  ppi_yoy: "ppi",
  ppi_mom: "ppi",
  nfp_change: "labor",
  unemployment: "labor",
  claims: "labor",
  gdp_yoy: "growth",
  retail_mom: "growth",
  ism_mfg: "growth",
  ism_services: "growth",
  us_debt_total: "us_debt",
  us_debt_public: "us_debt",
  us_debt_gdp: "us_debt",
  us_fed_treasuries: "us_fed_treasuries",
  eq_net: "market",
  eq_gross: "market",
  eq_retire_gross: "market",
  eq_buyback: "market",
  eq_ma: "market",
  eq_ipo: "market",
  eq_seo: "market",
};

export const FAMILY_TAB = {
  us_yields: "rates",
  us_10y3m: "rates",
  us_10y1y: "rates",
  us_10y2y: "rates",
  us_debt: "rates",
  us_fed_treasuries: "rates",
  cpi: "inflation",
  cpi_core: "inflation",
  pce: "inflation",
  pce_core: "inflation",
  ppi: "inflation",
  labor: "labor",
  growth: "labor",
  market: "supply",
  USAR: "supply",
  MP: "supply",
  RKLB: "supply",
  SPCX: "supply",
  TSLA: "supply",
  GOOGL: "supply",
  AAPL: "supply",
  IBM: "supply",
  AMZN: "supply",
  META: "supply",
  MSFT: "supply",
  ORCL: "supply",
};

export const appState = {
  i18n: {},
  lang: "zh-CN",
  summaryCache: null,
  detailCache: null,
  macroSummaryCache: null,
  cnMacroCache: null,
  macroDetailCache: null,
  selectedRange: "1Y",
  macroSelectedRange: "3Y",
  capexSelectedRange: "10Y",
  supplyMarketSelectedRange: "5Y",
  overlay: "",
  selectedSubplot: "atr",
  charts: [],
  /** idle | running | continue */
  refreshUiMode: "idle",
  /** Active Refresh lane: vol | options_prices | macro | null */
  refreshLane: null,
  /** Last refresh intent for 继续 */
  refreshIntent: null,
  combinedRefreshActive: false,
  currentUser: null,
  authMode: "login",
  riskChartCollapsed: false,
  macroChartCollapsed: false,
  lastBoardKey: "",
  macroFocusId: null,
  macroScrollSeries: null,
  macroPendingScroll: false,
  macroFamilyCache: {},
  overviewPctWindow: "5Y",
  macroComboChart: null,
  macroComboOption: null,
  macroComboSeriesNames: {},
  macroComboEmphasizeTimer: null,
  detailChartTrio: [],
  detailZoom: { start: 0, end: 100 },
  optionsSummaryCache: null,
  optionsFocusTicker: DEFAULT_OPTION_TICKER,
  optionStrategyProfile: "p_option_link_v1",
  klineMode: "candle",
  optionKlineMode: "candle",
  priceYScale: "linear",
  returnYScale: "linear",
  tuneCatalog: null,
  tuneCatalogs: {},
  tuneSession: false,
  tuneGroup: "index",
  tuneFamily: "p_v_link",
  tuneVariant: "",
  tuneSelection: {},
  tuneValues: {},
  tuneValuesGroup: "",
  tuneMarketIds: [],
  tuneStrategies: [],
  tuneRange: "1Y",
  tunePayload: null,
  tuneConfirmed: null,
  tuneBusy: false,
  tuneKeeping: false,
  tunePendingGroup: "",
  tunePendingKeep: null,
  returnOverlays: ["buy_hold"],
  returnTradesCollapsed: false,
};

/** Persist board UI across refresh (tab close clears sessionStorage). */
export function saveSessionUi() {
  try {
    const payload = {
      selectedRange: appState.selectedRange,
      macroSelectedRange: appState.macroSelectedRange,
      capexSelectedRange: appState.capexSelectedRange,
      supplyMarketSelectedRange: appState.supplyMarketSelectedRange,
      overlay: appState.overlay,
      selectedSubplot: appState.selectedSubplot,
      riskChartCollapsed: !!appState.riskChartCollapsed,
      macroChartCollapsed: !!appState.macroChartCollapsed,
      detailZoom: appState.detailZoom || { start: 0, end: 100 },
      optionStrategyProfile: appState.optionStrategyProfile,
      klineMode: appState.klineMode === "line" ? "line" : "candle",
      optionKlineMode: appState.optionKlineMode === "line" ? "line" : "candle",
      priceYScale: appState.priceYScale === "log" ? "log" : "linear",
      returnYScale: appState.returnYScale === "log" ? "log" : "linear",
      returnOverlays: appState.returnOverlays,
      returnTradesCollapsed: !!appState.returnTradesCollapsed,
      hash: location.hash || "",
    };
    sessionStorage.setItem(UI_SESSION_KEY, JSON.stringify(payload));
  } catch {
    /* ignore quota / private mode */
  }
}

export function restoreSessionUi() {
  let saved = null;
  try {
    const raw = sessionStorage.getItem(UI_SESSION_KEY);
    if (!raw) return null;
    saved = JSON.parse(raw);
  } catch {
    return null;
  }
  if (!saved || typeof saved !== "object") return null;
  if (RANGES.includes(saved.selectedRange)) appState.selectedRange = saved.selectedRange;
  if (MACRO_RANGES.includes(saved.macroSelectedRange)) {
    appState.macroSelectedRange = saved.macroSelectedRange;
  }
  if (MACRO_RANGES.includes(saved.capexSelectedRange)) {
    appState.capexSelectedRange = saved.capexSelectedRange;
  }
  if (MACRO_RANGES.includes(saved.supplyMarketSelectedRange)) {
    appState.supplyMarketSelectedRange = saved.supplyMarketSelectedRange;
  }
  if (
    saved.overlay === "divergence"
    || RETIRED_PV_LINK_OVERLAYS.has(saved.overlay)
    || LEGACY_OVERLAYS.has(saved.overlay)
  ) {
    appState.overlay = "p_v_link_ls";
  } else if (typeof saved.overlay === "string") {
    appState.overlay = saved.overlay;
  }
  if (saved.selectedSubplot === "atr_close") {
    appState.selectedSubplot = "atr";
  } else if (SUBPLOT_IDS.has(saved.selectedSubplot)) {
    appState.selectedSubplot = saved.selectedSubplot;
  }
  if (
    saved.optionStrategyProfile === "p_option_link_v1" ||
    saved.optionStrategyProfile === "p_option_link_v2" ||
    saved.optionStrategyProfile === "p_option_oas_ol" ||
    saved.optionStrategyProfile === "p_option_oas_ls"
  ) {
    appState.optionStrategyProfile = saved.optionStrategyProfile;
  } else {
    appState.optionStrategyProfile = "p_option_link_v1";
  }
  appState.returnOverlays = normalizeReturnOverlays(saved.returnOverlays);
  if (typeof saved.returnTradesCollapsed === "boolean") {
    appState.returnTradesCollapsed = saved.returnTradesCollapsed;
  }
  appState.klineMode = saved.klineMode === "line" ? "line" : "candle";
  appState.optionKlineMode = saved.optionKlineMode === "line" ? "line" : "candle";
  appState.priceYScale = saved.priceYScale === "log" ? "log" : "linear";
  appState.returnYScale = saved.returnYScale === "log" ? "log" : "linear";
  if (typeof saved.riskChartCollapsed === "boolean") {
    appState.riskChartCollapsed = saved.riskChartCollapsed;
  }
  if (typeof saved.macroChartCollapsed === "boolean") {
    appState.macroChartCollapsed = saved.macroChartCollapsed;
  }
  const z = saved.detailZoom;
  if (z && Number.isFinite(Number(z.start)) && Number.isFinite(Number(z.end))) {
    appState.detailZoom = {
      start: Math.max(0, Math.min(100, Number(z.start))),
      end: Math.max(0, Math.min(100, Number(z.end))),
    };
  }
  const hash = typeof saved.hash === "string" ? saved.hash : "";
  if (hash && hash.startsWith("#") && (!location.hash || location.hash === "#" || location.hash === "#/")) {
    history.replaceState(null, "", `${location.pathname}${location.search}${hash}`);
  }
  return saved;
}

export const hub = {
  render() {},
  routeTo() {},
  loadSeries() {},
  loadOptionsSeries() {},
  setLang() {},
};
