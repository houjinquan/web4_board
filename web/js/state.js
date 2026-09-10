/** Shared mutable board state and cross-module callbacks. */
export const LANGS = [
  { id: "zh-CN", label: "简体" },
  { id: "zh-TW", label: "繁體" },
  { id: "en", label: "EN" },
  { id: "ja", label: "日本語" },
  { id: "ko", label: "한국어" },
];
export const RANGES = ["1M", "3M", "6M", "1Y", "YTD", "3Y", "5Y", "10Y"];
export const MACRO_RANGES = ["1M", "3M", "6M", "1Y", "3Y", "5Y", "10Y", "20Y"];
export const REFRESH_STALE_MS = 60 * 60 * 1000;
export const THEME_KEY = "web4_board_theme";
export const TOKEN_KEY = "web4_board_token";
export const MACRO_TABS = ["rates", "inflation", "labor", "growth"];
export const RANGE_MONTHS = { "1M": 1, "3M": 3, "6M": 6, "1Y": 12, "3Y": 36, "5Y": 60, "10Y": 120, "20Y": 240 };
export const DEFAULT_MARKET_ID = "us_spx_vix";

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
  growth: "growth",
};

export const appState = {
  i18n: {},
  lang: "zh-CN",
  summaryCache: null,
  detailCache: null,
  macroSummaryCache: null,
  macroDetailCache: null,
  selectedRange: "6M",
  macroSelectedRange: "3Y",
  overlay: "",
  selectedSubplot: "atr",
  charts: [],
  refreshPollTimer: null,
  refreshPollStartedAt: null,
  macroRefreshPollTimer: null,
  macroRefreshPollStartedAt: null,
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
};

export const hub = {
  render() {},
  routeTo() {},
  loadSeries() {},
  setLang() {},
  startRefresh() {},
  startMacroRefresh() {},
  startCombinedRefresh() {},
};
