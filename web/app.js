/** 看板前端：hash 路由、i18n、鉴权、刷新轮询、ECharts。 */
const LANGS = [
  { id: "zh-CN", label: "简体" },
  { id: "zh-TW", label: "繁體" },
  { id: "en", label: "EN" },
  { id: "ja", label: "日本語" },
  { id: "ko", label: "한국어" },
];
const RANGES = ["1M", "3M", "6M", "1Y", "YTD", "3Y", "5Y", "10Y"];
const MACRO_RANGES = ["1M", "3M", "6M", "1Y", "3Y", "5Y", "10Y", "20Y"];
const REFRESH_STALE_MS = 60 * 60 * 1000;
const THEME_KEY = "web4_board_theme";

let i18n = {};
let lang = "zh-CN";
let summaryCache = null;
let detailCache = null;
let macroSummaryCache = null;
let macroDetailCache = null;
let selectedRange = "6M";
let macroSelectedRange = "3Y";
let overlay = "";
let charts = [];
let refreshPollTimer = null;
let refreshPollStartedAt = null;
let macroRefreshPollTimer = null;
let macroRefreshPollStartedAt = null;
const TOKEN_KEY = "web4_board_token";
let currentUser = null;
let authMode = "login";
const MACRO_TABS = ["rates", "inflation", "labor", "growth"];
const RANGE_MONTHS = { "1M": 1, "3M": 3, "6M": 6, "1Y": 12, "3Y": 36, "5Y": 60, "10Y": 120, "20Y": 240 };
const DEFAULT_MARKET_ID = "us_spx_vix";
let riskChartCollapsed = false;
let macroChartCollapsed = false;
let lastBoardKey = "";
let macroFocusId = null;
let macroScrollSeries = null;
let macroPendingScroll = false;
let macroFamilyCache = {};
let overviewPctWindow = "5Y";
let macroComboChart = null;
let macroComboOption = null;
let macroComboSeriesNames = {};
let macroComboEmphasizeTimer = null;

const LEGACY_TO_FAMILY = {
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

const FAMILY_TAB = {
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

function detectLang() {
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

function lookup(obj, key) {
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

function t(key, params = {}) {
  /** 取当前语言包文案，支持 {name} 插值。 */
  let text = lookup(i18n, key);
  if (text === undefined) text = key;
  return String(text).replace(/\{(\w+)\}/g, (_, name) => (
    params[name] !== undefined && params[name] !== null ? String(params[name]) : ""
  ));
}

function marketPair(id) {
  /** 当前市场的标的名 / 波动率名。 */
  return {
    underlying: t(`marketNames.${id}.underlying`),
    vol: t(`marketNames.${id}.vol`),
  };
}

function tm(key, extra = {}) {
  /** 带上当前详情页标的/波动率名的 t()。 */
  const id = detailCache && detailCache.id;
  const pair = id ? marketPair(id) : {};
  return t(key, { ...pair, ...extra });
}

async function loadI18n(id) {
  /** 加载 /i18n/{id}.json 并更新 document.lang。 */
  const res = await fetch(`/i18n/${id}.json`, { cache: "no-store" });
  if (!res.ok) throw new Error(`i18n ${id} ${res.status}`);
  i18n = await res.json();
  lang = id;
  document.documentElement.lang = id;
  document.title = t("meta.title");
  const skip = document.getElementById("skip-link");
  if (skip) skip.textContent = t("nav.skip");
}

function authHeaders(extra = {}) {
  /** 若已登录则附带 Bearer JWT。 */
  const token = localStorage.getItem(TOKEN_KEY);
  const headers = { ...extra };
  if (token) headers.Authorization = `Bearer ${token}`;
  return headers;
}

function isAdmin() {
  return currentUser && currentUser.role === "admin";
}

async function api(path) {
  /** GET JSON；非 2xx 抛错。 */
  const res = await fetch(path, { credentials: "include", cache: "no-store", headers: authHeaders() });
  if (!res.ok) throw new Error(`${path} -> ${res.status}`);
  return res.json();
}

async function postRefresh(scope, marketId) {
  /** 管理员触发全部或单市场刷新。 */
  const body = scope === "all" ? { scope: "all" } : { scope: "market", market_id: marketId };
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

function setRefreshUiBusy(busy, text, { showBanner = true } = {}) {
  document.querySelectorAll(".btn-refresh, .card-refresh, .row-refresh, .tab-refresh").forEach((el) => {
    el.disabled = busy;
    el.classList.toggle("loading", busy && el.classList.contains("btn-refresh"));
  });
  const banner = document.getElementById("refresh-banner");
  if (text && showBanner) {
    banner.hidden = false;
    banner.textContent = text;
  } else {
    banner.hidden = true;
    banner.textContent = "";
  }
}

function latestMarketAsOf(markets) {
  const dates = (markets || []).map((m) => m.as_of).filter(Boolean).sort();
  return dates.length ? dates[dates.length - 1] : "—";
}

function macroDelta(row) {
  if (row.missing || row.latest == null || row.previous == null) return null;
  return Number(row.latest) - Number(row.previous);
}

function fmtMacroDelta(row) {
  const d = macroDelta(row);
  if (d == null || Number.isNaN(d)) return "—";
  const abs = fmtMacroNum(Math.abs(d), row.unit);
  return `${d > 0 ? "+" : d < 0 ? "−" : ""}${abs}`;
}

async function postMacroRefresh(tab) {
  const body = tab ? { tab } : {};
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

async function pollMacroRefreshUntilDone({ showBanner = true } = {}) {
  try {
    const status = await getMacroRefreshStatus();
    const start = parseBjMs(status && status.started_at_bj) ?? macroRefreshPollStartedAt;
    if (status.state === "running" && start != null && Date.now() - start >= REFRESH_STALE_MS) {
      return { ...status, state: "failed", error: "timeout" };
    }
    if (status.state === "running") {
      setRefreshUiBusy(true, t("refresh.running", {
        done: status.progress?.done ?? 0,
        total: status.progress?.total ?? 0,
      }), { showBanner });
    }
    if (status.state === "done" || status.state === "failed" || status.state === "idle") {
      return status;
    }
    return new Promise((resolve) => {
      macroRefreshPollTimer = setTimeout(async () => {
        resolve(await pollMacroRefreshUntilDone({ showBanner }));
      }, 2000);
    });
  } catch (err) {
    return { state: "failed", error: err && err.message ? err.message : String(err) };
  }
}

async function startMacroRefresh(tab, { quietBanner = false } = {}) {
  if (macroRefreshPollTimer) clearTimeout(macroRefreshPollTimer);
  macroRefreshPollStartedAt = Date.now();
  setRefreshUiBusy(true, quietBanner ? "" : t("refresh.running", { done: 0, total: 1 }), { showBanner: !quietBanner });
  const res = await postMacroRefresh(tab);
  if (res.status === 401 || res.status === 403) {
    setRefreshUiBusy(false, "");
    macroRefreshPollStartedAt = null;
    showToast(t("auth.needAdmin"));
    return { state: "failed", error: "auth" };
  }
  if (res.status === 409) {
    showToast(t("refresh.busy"));
    setRefreshUiBusy(false, "");
    macroRefreshPollStartedAt = null;
    return { state: "failed", error: "busy" };
  }
  if (!res.ok && res.status !== 202) {
    setRefreshUiBusy(false, "");
    macroRefreshPollStartedAt = null;
    showToast(t("refresh.failed", { error: res.status }));
    return { state: "failed", error: String(res.status) };
  }
  const final = await pollMacroRefreshUntilDone({ showBanner: !quietBanner });
  setRefreshUiBusy(false, "");
  macroRefreshPollStartedAt = null;
  if (final.state === "done") {
    try {
      macroSummaryCache = await api("/api/macro/summary");
    } catch (err) {
      console.error(err);
    }
    macroDetailCache = null;
    macroFamilyCache = {};
    await routeTo();
    showToast(t("refresh.done"));
  } else if (final.state === "failed") {
    toastRefreshFinal(final);
  }
  return final;
}

async function startCombinedRefresh() {
  const volFinal = await startRefresh("all", null, { quiet: true });
  if (volFinal.state !== "done") {
    toastRefreshFinal(volFinal);
    return;
  }
  await startMacroRefresh();
}

function showToast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.hidden = false;
  setTimeout(() => { el.hidden = true; }, 2500);
}

function parseBjMs(value) {
  if (!value) return null;
  const ms = Date.parse(String(value).replace(" ", "T") + "+08:00");
  return Number.isNaN(ms) ? null : ms;
}

function isRefreshTimedOut(status) {
  const start = parseBjMs(status && status.started_at_bj) ?? refreshPollStartedAt;
  if (start == null) return false;
  return Date.now() - start >= REFRESH_STALE_MS;
}

function toastRefreshFinal(final) {
  if (final.state === "failed") {
    showToast(final.error === "timeout" ? t("refresh.timeout") : t("refresh.failed", {
      error: final.error || "unknown",
    }));
  }
}

async function pollRefreshUntilDone({ showBanner = true } = {}) {
  /** 每 2 秒轮询 /api/refresh/status，直到 done/failed/idle，或超时/出错。 */
  try {
    const status = await getRefreshStatus();
    if (status.state === "running" && isRefreshTimedOut(status)) {
      return { ...status, state: "failed", error: "timeout" };
    }
    if (status.state === "running") {
      setRefreshUiBusy(true, t("refresh.running", {
        done: status.progress?.done ?? 0,
        total: status.progress?.total ?? 0,
      }), { showBanner });
    }
    if (status.state === "done" || status.state === "failed" || status.state === "idle") {
      return status;
    }
    return new Promise((resolve) => {
      refreshPollTimer = setTimeout(async () => {
        resolve(await pollRefreshUntilDone({ showBanner }));
      }, 2000);
    });
  } catch (err) {
    return { state: "failed", error: err && err.message ? err.message : String(err) };
  }
}

async function reloadAfterRefresh(scope, marketId) {
  summaryCache = await api("/api/summary");
  if (scope === "all") {
    try {
      macroSummaryCache = await api("/api/macro/summary");
      macroDetailCache = null;
      macroFamilyCache = {};
    } catch (err) {
      console.error(err);
    }
  }
  renderHeader();
  const route = parseHash();
  if (route.view === "home") {
    renderHome();
  } else if (route.view === "market" && route.id) {
    if (scope === "all" || route.id === marketId) {
      detailCache = await api(`/api/markets/${route.id}`);
      renderMarketDetail();
      await loadSeries();
    }
  } else if (scope === "all" && (route.view === "macro" || route.view === "macro-detail")) {
    await routeTo();
  }
}

async function startRefresh(scope, marketId, { quiet = false, quietBanner = false } = {}) {
  /** 点刷新：409 表示已有任务；完成后重拉 summary/详情。 */
  if (refreshPollTimer) clearTimeout(refreshPollTimer);
  refreshPollStartedAt = Date.now();
  const showBanner = !quietBanner;
  setRefreshUiBusy(
    true,
    showBanner ? t("refresh.running", { done: 0, total: scope === "all" ? 7 : 1 }) : "",
    { showBanner },
  );
  const res = await postRefresh(scope, marketId);
  if (res.status === 401 || res.status === 403) {
    setRefreshUiBusy(false, "");
    refreshPollStartedAt = null;
    if (!quiet) showToast(t("auth.needAdmin"));
    return { state: "failed", error: "auth" };
  }
  if (res.status === 409) {
    if (!quiet) showToast(t("refresh.busy"));
    setRefreshUiBusy(false, "");
    refreshPollStartedAt = null;
    return { state: "failed", error: "busy" };
  }
  if (!res.ok && res.status !== 202) {
    setRefreshUiBusy(false, "");
    refreshPollStartedAt = null;
    if (!quiet) showToast(t("refresh.failed", { error: res.status }));
    return { state: "failed", error: String(res.status) };
  }
  const final = await pollRefreshUntilDone({ showBanner });
  setRefreshUiBusy(false, "");
  refreshPollStartedAt = null;
  if (final.state === "done") {
    await reloadAfterRefresh(scope, marketId);
    if (!quiet) showToast(t("refresh.done"));
  } else if (final.state === "failed" && !quiet) {
    toastRefreshFinal(final);
  }
  return final;
}

function parseHash() {
  /** #/ 波动率首页；#/m/{id} 市场详情；#/macro/{tab}；#/macro/i/{id}。 */
  const raw = (location.hash || "#/").replace(/^#/, "");
  const parts = raw.split("/").filter(Boolean);
  if (parts[0] === "m" && parts[1]) return { view: "market", id: parts[1] };
  if (parts[0] === "macro" && parts[1] === "i" && parts[2]) {
    return { view: "macro-detail", id: parts[2] };
  }
  if (parts[0] === "macro" && parts[1] && MACRO_TABS.includes(parts[1])) {
    return { view: "macro", tab: parts[1] };
  }
  return { view: "home" };
}

function renderTabs(route) {
  const nav = document.getElementById("board-tabs");
  if (!nav) return;
  const items = [
    {
      id: "risk",
      href: `#/m/${DEFAULT_MARKET_ID}`,
      active: route.view === "home" || route.view === "market",
    },
    ...MACRO_TABS.map((tab) => ({
      id: tab,
      href: `#/macro/${tab}`,
      active: route.view === "macro" && route.tab === tab,
    })),
  ];
  nav.innerHTML = items.map((item) => (
    `<a class="board-tab${item.active ? " active" : ""}" href="${item.href}">${t(`tabs.${item.id}`)}</a>`
  )).join("");
}

function marketShortName(id) {
  return t(`marketNames.${id}.underlying`);
}

function isCnMarginMarket(id) {
  return id === "cn_50etf_qvix" || id === "cn_300etf_qvix";
}

function fmtNum(v, digits = 2) {
  if (v == null || Number.isNaN(v)) return "—";
  return Number(v).toFixed(digits);
}

function fmtPct(v) {
  if (v == null || Number.isNaN(v)) return "—";
  return `${v >= 0 ? "+" : ""}${v.toFixed(1)}%`;
}

function signedClass(v) {
  if (v == null) return "";
  if (v > 0) return "pos";
  if (v < 0) return "neg";
  return "";
}

function disposeCharts() {
  if (macroComboEmphasizeTimer) {
    clearTimeout(macroComboEmphasizeTimer);
    macroComboEmphasizeTimer = null;
  }
  macroComboChart = null;
  macroComboOption = null;
  macroComboSeriesNames = {};
  charts.forEach((c) => c.dispose());
  charts = [];
}

function chartTheme() {
  const cs = getComputedStyle(document.documentElement);
  const v = (name) => cs.getPropertyValue(name).trim();
  const isLight = currentTheme() === "light";
  return {
    grid: v("--chart-grid") || v("--grid"),
    accent: v("--accent"),
    linePrimary: v("--chart-line-primary") || v("--accent"),
    lineSecondary: v("--chart-line-secondary") || v("--chart-muted"),
    lineTertiary: v("--chart-line-tertiary") || v("--accent"),
    muted: v("--muted"),
    mutedLine: v("--chart-line-muted") || v("--chart-muted"),
    up: v("--up"),
    down: v("--down"),
    accentSoft: v("--accent-soft"),
    text: v("--text"),
    surface: v("--surface"),
    chartBg: v("--chart-bg") || v("--surface"),
    border: v("--border"),
    axis: v("--chart-axis") || v("--muted"),
    crosshair: v("--chart-crosshair"),
    lineWidthPrimary: isLight ? 2.5 : 2,
    lineWidthSecondary: isLight ? 2 : 1.6,
    lineWidthTertiary: isLight ? 2 : 1.6,
  };
}

function fmtChartValue(v) {
  if (v == null || Number.isNaN(Number(v))) return "—";
  return Number(v).toFixed(2);
}

function tooltipCommon(th) {
  return {
    trigger: "axis",
    confine: true,
    backgroundColor: th.surface,
    borderColor: th.border,
    borderWidth: 1,
    padding: [8, 12],
    textStyle: { color: th.text, fontSize: 12 },
    valueFormatter: fmtChartValue,
    axisPointer: {
      type: "cross",
      crossStyle: { color: th.crosshair, width: 1 },
      lineStyle: { color: th.crosshair, width: 1, type: "dashed" },
      label: { formatter: (p) => (typeof p.value === "number" ? fmtChartValue(p.value) : p.value) },
    },
  };
}

function tooltipSeriesValue(p) {
  const raw = Array.isArray(p.value) ? p.value[p.value.length - 1] : p.value;
  return fmtChartValue(raw);
}

function orderedAxisTooltip(th, seriesOrder, skipNames = []) {
  const skip = new Set(skipNames.filter(Boolean));
  const cfg = tooltipCommon(th);
  cfg.order = "seriesAsc";
  cfg.formatter = (params) => {
    const list = Array.isArray(params) ? params : [params];
    const byName = new Map();
    let axisLabel = "";
    for (const p of list) {
      if (!axisLabel) axisLabel = p.axisValueLabel || p.axisValue || "";
      const name = p.seriesName;
      if (!name || skip.has(name) || byName.has(name)) continue;
      byName.set(name, p);
    }
    const ordered = seriesOrder.filter((name) => byName.has(name));
    for (const name of byName.keys()) {
      if (!ordered.includes(name)) ordered.push(name);
    }
    const rows = ordered.map((name) => {
      const p = byName.get(name);
      return `${p.marker} ${name}&nbsp;&nbsp;<b>${tooltipSeriesValue(p)}</b>`;
    });
    return `<div>${axisLabel}</div>${rows.join("<br/>")}`;
  };
  return cfg;
}

function subtabEqualHtml(inner) {
  return `<div class="summary-strip market-subtabs"><div class="subtab-equal-row">${inner}</div></div>`;
}

function overviewBarTooltip() {
  return {
    trigger: "axis",
    confine: true,
    axisPointer: { type: "shadow" },
    valueFormatter: fmtChartValue,
  };
}

function barRadiusForValue(v) {
  if (v == null || Number.isNaN(Number(v))) return 0;
  return Number(v) >= 0 ? [0, 3, 3, 0] : [3, 0, 0, 3];
}

/** 横向摘要柱图：为柱外数值标签预留 x 轴空间（避免标签叠在柱内）。 */
function overviewBarAxisBounds(values) {
  const nums = values
    .filter((v) => v != null && !Number.isNaN(Number(v)))
    .map((v) => Number(v));
  if (!nums.length) return { min: 0, max: undefined };
  const maxVal = Math.max(...nums);
  const minVal = Math.min(...nums);
  const min = minVal < 0 ? minVal - Math.max(Math.abs(minVal) * 0.22, 0.5) : 0;
  let max;
  if (maxVal > 0) {
    const span = maxVal - Math.min(minVal, 0);
    max = maxVal + Math.max(span * 0.22, 0.5);
  } else if (maxVal === 0 && minVal === 0) {
    max = 1;
  } else {
    max = undefined;
  }
  return { min, max };
}

function overviewBarSeriesLabel(theme) {
  return {
    show: true,
    position: "right",
    distance: 6,
    align: "left",
    color: theme.text,
    fontSize: 10,
    formatter: (p) => (p.value == null ? "—" : Number(p.value).toFixed(2)),
  };
}

function axisCommon() {
  const th = chartTheme();
  return {
    axisLine: { lineStyle: { color: th.grid, width: 1 } },
    axisTick: { lineStyle: { color: th.grid } },
    axisLabel: { color: th.axis, fontSize: 11 },
    splitLine: { lineStyle: { color: th.grid, width: 1, type: "solid" } },
    nameTextStyle: { color: th.axis, fontSize: 11 },
  };
}

function legendCommon(th, data) {
  return {
    data,
    textStyle: { color: th.axis, fontSize: 12 },
    itemWidth: 14,
    itemHeight: 10,
    itemGap: 14,
    top: 4,
    icon: "roundRect",
  };
}

function chartGrid() {
  return { top: 40, left: 52, right: 52, bottom: 32 };
}

const LEGEND_FIT_TOP = 28;
const LEGEND_FIT_GAP = 10;
const LEGEND_FONT_MAX = 12;
const LEGEND_FONT_MIN = 9;
const legendFitByChart = new WeakMap();
let legendMeasureCtx = null;

function legendMeasureContext() {
  if (!legendMeasureCtx) {
    const canvas = document.createElement("canvas");
    legendMeasureCtx = canvas.getContext("2d");
  }
  return legendMeasureCtx;
}

/** 估算图例换行行数与高度；hint（icon:none）不计色块宽。 */
function estimateLegendWrap(chartWidth, entries, fontSize, itemGap = 14, itemWidth = 14) {
  const avail = Math.max((chartWidth || 320) * 0.92, 120);
  const ctx = legendMeasureContext();
  ctx.font = `${fontSize}px "IBM Plex Sans", "PingFang SC", "Noto Sans SC", "Segoe UI", sans-serif`;
  let rowWidth = 0;
  let lines = 1;
  const lineHeight = fontSize + 8;
  for (const entry of entries) {
    const name = typeof entry === "string" ? entry : entry.name;
    if (!name) continue;
    const noIcon = entry && typeof entry === "object" && entry.icon === "none";
    const textW = ctx.measureText(name).width;
    const w = textW + (noIcon ? 0 : itemWidth + 5) + itemGap;
    if (rowWidth > 0 && rowWidth + w > avail) {
      lines += 1;
      rowWidth = w;
    } else {
      rowWidth += w;
    }
  }
  return { lines, height: lines * lineHeight, fontSize };
}

/** 轴说明 + 图例同一行：用无图标的占位 series 把 hint 塞进 legend。 */
function legendRowWithHint(th, hint, seriesNames, fontSize = LEGEND_FONT_MAX) {
  const hintName = hint || "";
  return {
    ...legendCommon(th, [
      ...(hintName ? [{ name: hintName, icon: "none" }] : []),
      ...seriesNames,
    ]),
    top: LEGEND_FIT_TOP,
    left: "center",
    width: "92%",
    formatter: (name) => name,
    textStyle: { color: th.axis, fontSize },
  };
}

function fitLegendRowWithHint(th, hint, seriesNames, chartWidth) {
  const hintName = hint || "";
  const entries = [
    ...(hintName ? [{ name: hintName, icon: "none" }] : []),
    ...seriesNames.map((name) => ({ name })),
  ];
  let fontSize = LEGEND_FONT_MAX;
  let layout = estimateLegendWrap(chartWidth, entries, fontSize);
  while (layout.lines > 2 && fontSize > LEGEND_FONT_MIN) {
    fontSize -= 1;
    layout = estimateLegendWrap(chartWidth, entries, fontSize);
  }
  const gridTop = Math.ceil(LEGEND_FIT_TOP + layout.height + LEGEND_FIT_GAP);
  return {
    legend: legendRowWithHint(th, hint, seriesNames, fontSize),
    gridTop: Math.max(gridTop, 58),
    fontSize,
  };
}

function runLegendFit(chart) {
  const spec = legendFitByChart.get(chart);
  if (!spec || !chart || chart.isDisposed?.()) return;
  const width = chart.getWidth?.() || chart.getDom()?.clientWidth || 320;
  const { legend, gridTop } = fitLegendRowWithHint(spec.th, spec.hint, spec.seriesNames, width);
  const grid = spec.gridForTop(gridTop);
  chart.setOption({ legend, grid }, { lazyUpdate: true });
}

function registerLegendFit(chart, th, hint, seriesNames, gridForTop) {
  if (!chart) return;
  legendFitByChart.set(chart, { th, hint, seriesNames, gridForTop });
  runLegendFit(chart);
}

function refitAllLegendCharts() {
  charts.forEach((c) => runLegendFit(c));
}

function hintSeriesStub(hintName) {
  if (!hintName) return [];
  return [{
    name: hintName,
    type: "line",
    data: [],
    silent: true,
    showSymbol: false,
    tooltip: { show: false },
    lineStyle: { opacity: 0, width: 0 },
    itemStyle: { opacity: 0 },
    legendHoverLink: false,
  }];
}

function bindLegendHintLock(chart, hintName) {
  if (!chart || !hintName) return;
  chart.off("legendselectchanged");
  chart.on("legendselectchanged", (ev) => {
    if (ev.selected && ev.selected[hintName] === false) {
      chart.dispatchAction({ type: "legendSelect", name: hintName });
    }
  });
}

function syncStickyOffsets() {
  const header = document.querySelector(".header");
  if (!header) return;
  document.documentElement.style.setProperty(
    "--header-sticky-offset",
    `${Math.ceil(header.getBoundingClientRect().height)}px`,
  );
}

function stickyChromeHeight() {
  const header = document.querySelector(".header");
  const headerH = header ? header.getBoundingClientRect().height : 0;
  const subtabs = document.querySelector(".macro-panel .subtab-strip.sticky-subtabs");
  if (!subtabs) return headerH;
  const style = window.getComputedStyle(subtabs);
  if (style.position !== "sticky" && style.position !== "fixed") return headerH;
  return headerH + subtabs.getBoundingClientRect().height;
}

function scrollMacroChartIntoView(el) {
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

function scrollActiveSubtabIntoView() {
  const active = document.querySelector(".summary-strip.market-subtabs .summary-chip.active");
  if (!active) return;
  active.scrollIntoView({ inline: "center", block: "nearest", behavior: "smooth" });
}

function currentTheme() {
  const stored = localStorage.getItem(THEME_KEY);
  if (stored === "light" || stored === "dark") return stored;
  return document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
}

function applyTheme(theme) {
  const next = theme === "dark" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", next);
  localStorage.setItem(THEME_KEY, next);
}

function renderThemeToggle() {
  const el = document.getElementById("theme-toggle");
  if (!el) return;
  const theme = currentTheme();
  el.setAttribute("aria-label", t("theme.label"));
  el.innerHTML = `
    <button type="button" data-theme-opt="light" class="${theme === "light" ? "active" : ""}">${t("theme.light")}</button>
    <button type="button" data-theme-opt="dark" class="${theme === "dark" ? "active" : ""}">${t("theme.dark")}</button>`;
  el.querySelectorAll("button").forEach((btn) => {
    btn.onclick = () => {
      applyTheme(btn.dataset.themeOpt);
      renderThemeToggle();
      if (parseHash().view === "market" && detailCache) loadSeries();
    };
  });
}

function renderLangSelect() {
  const sel = document.getElementById("lang-select");
  sel.innerHTML = LANGS.map((item) => (
    `<option value="${item.id}"${item.id === lang ? " selected" : ""}>${item.label}</option>`
  )).join("");
  sel.onchange = () => setLang(sel.value);
}

function userInitial(email) {
  const local = String(email || "?").split("@")[0];
  const ch = [...local].find((c) => /[a-zA-Z0-9\u4e00-\u9fff]/.test(c));
  return (ch || "?").toUpperCase();
}

let authMenuOutsideBound = false;

function bindAuthMenuOutsideClose() {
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

function renderAccount() {
  const el = document.getElementById("auth-account");
  if (!el) return;
  if (!currentUser) {
    el.innerHTML = `<button type="button" class="auth-btn" id="auth-open-login">${t("auth.login")}</button>`;
    document.getElementById("auth-open-login").onclick = () => openAuthModal("login");
    return;
  }
  const email = currentUser.email || "";
  const initial = userInitial(email);
  el.innerHTML = `
    <button type="button" class="auth-avatar-btn" id="auth-user-btn" aria-label="${email}" title="${email}" aria-expanded="false" aria-haspopup="true">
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
    currentUser = null;
    render();
  };
  bindAuthMenuOutsideClose();
}

function setAuthError(msg) {
  const el = document.getElementById("auth-error");
  if (!msg) {
    el.hidden = true;
    el.textContent = "";
    return;
  }
  el.hidden = false;
  el.textContent = msg;
}

function setAuthMsg(msg) {
  const el = document.getElementById("auth-msg");
  if (!msg) {
    el.hidden = true;
    el.textContent = "";
    return;
  }
  el.hidden = false;
  el.textContent = msg;
}

function openAuthModal(mode) {
  /** 打开登录弹层；mode: login | register | forgot | reset。 */
  authMode = mode;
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

function closeAuthModal() {
  document.getElementById("auth-modal").hidden = true;
}

async function submitAuth(event) {
  /** 登录 / 注册 / 忘记密码 / 重置密码。 */
  event.preventDefault();
  setAuthError("");
  setAuthMsg("");
  const email = document.getElementById("auth-email").value.trim();
  const password = document.getElementById("auth-password").value;
  const token = document.getElementById("auth-token").value.trim();
  try {
    if (authMode === "forgot") {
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
    if (authMode === "reset") {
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
      currentUser = null;
      openAuthModal("login");
      setAuthMsg(t("auth.resetOk"));
      return;
    }
    const path = authMode === "register" ? "/api/auth/register" : "/api/auth/login";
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
    currentUser = body.user;
    closeAuthModal();
    render();
  } catch (err) {
    setAuthError(t("auth.error"));
  }
}

async function restoreSession() {
  /** 用 localStorage 中的 JWT 调 /api/auth/me。 */
  const token = localStorage.getItem(TOKEN_KEY);
  if (!token) {
    currentUser = null;
    return;
  }
  const res = await fetch("/api/auth/me", { headers: authHeaders(), cache: "no-store" });
  if (!res.ok) {
    localStorage.removeItem(TOKEN_KEY);
    currentUser = null;
    return;
  }
  currentUser = await res.json();
}

function bindAuthModal() {
  document.getElementById("auth-close").onclick = closeAuthModal;
  document.getElementById("auth-to-register").onclick = () => openAuthModal("register");
  document.getElementById("auth-to-login").onclick = () => openAuthModal("login");
  document.getElementById("auth-to-forgot").onclick = () => openAuthModal("forgot");
  document.getElementById("auth-form").onsubmit = submitAuth;
  document.getElementById("auth-modal").addEventListener("click", (e) => {
    if (e.target.id === "auth-modal") closeAuthModal();
  });
}

function renderRefreshMenu() {
  const menu = document.getElementById("refresh-menu");
  if (!menu) return;
  menu.hidden = !isAdmin();
  const btn = document.getElementById("refresh-menu-btn");
  if (!btn) return;
  btn.textContent = `${t("refresh.menu")} ▾`;
  btn.title = t("refresh.menu");
  menu.querySelector('[data-action="combined"]').textContent = t("refresh.combined");
  menu.querySelector('[data-action="vol"]').textContent = t("refresh.vol");
  menu.querySelector('[data-action="macro"]').textContent = t("refresh.macro");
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
      if (action === "combined") startCombinedRefresh();
      else if (action === "vol") startRefresh("all");
      else if (action === "macro") startMacroRefresh();
    };
  });
  document.addEventListener("click", () => {
    dropdown.hidden = true;
    btn.setAttribute("aria-expanded", "false");
  });
}

function macroTabRefreshBtn(tab) {
  if (!isAdmin()) return "";
  return `<button type="button" class="btn-refresh tab-refresh" data-tab="${tab}" title="${t("refresh.tab")}">↻ ${t("refresh.tab")}</button>`;
}

function bindMacroTabRefresh(tab) {
  document.querySelector(".tab-refresh")?.addEventListener("click", () => {
    startMacroRefresh(tab, { quietBanner: true });
  });
}

function riskTabRefreshBtn() {
  if (!isAdmin()) return "";
  return `<button type="button" class="btn-refresh tab-refresh risk-tab-refresh" title="${t("refresh.tab")}">↻ ${t("refresh.tab")}</button>`;
}

function bindRiskTabRefresh() {
  document.querySelector(".risk-tab-refresh")?.addEventListener("click", () => {
    startRefresh("all", null, { quietBanner: true });
  });
}

function windowPct(d, key) {
  if (key === "10Y") return d.vol_percentile == null ? null : Number(d.vol_percentile);
  if (key === "5Y") return d.vol_percentile_5y == null ? null : Number(d.vol_percentile_5y);
  const s = d.stats_by_window?.[key];
  return s?.vol_percentile == null ? null : Number(s.vol_percentile);
}

function gaugePoint(cx, cy, r, pct) {
  const clamped = Math.max(0, Math.min(100, pct));
  const rad = ((180 - clamped * 1.8) * Math.PI) / 180;
  return [cx + r * Math.cos(rad), cy - r * Math.sin(rad)];
}

function gaugeTickPoint(cx, cy, r, rel) {
  if (rel === 0) return [cx - r, cy + 22];
  if (rel === 100) return [cx + r, cy + 22];
  return gaugePoint(cx, cy, r + 24, rel);
}

function gaugeArcPath(cx, cy, r, fromPct, toPct) {
  const [x1, y1] = gaugePoint(cx, cy, r, fromPct);
  const [x2, y2] = gaugePoint(cx, cy, r, toPct);
  const large = toPct - fromPct > 50 ? 1 : 0;
  return `M ${x1.toFixed(2)} ${y1.toFixed(2)} A ${r} ${r} 0 ${large} 1 ${x2.toFixed(2)} ${y2.toFixed(2)}`;
}

function heroMetricHtml(label, valueHtml, valueClass = "", dataPct = "") {
  const valCls = valueClass ? ` ${valueClass}` : "";
  const inner = `<span class="label">${label}</span><span class="value${valCls}">${valueHtml}</span>`;
  if (dataPct) {
    return `<button type="button" class="hero-metric" data-hero-pct="${dataPct}">${inner}</button>`;
  }
  return `<div class="hero-metric">${inner}</div>`;
}

function applyHeroPctWindow(d, key, { reload = false } = {}) {
  if (!RANGES.includes(key)) return;
  selectedRange = key;
  const stats = d.stats_by_window?.[key];
  const volMin = stats?.vol_min == null ? null : Number(stats.vol_min);
  const volMax = stats?.vol_max == null ? null : Number(stats.vol_max);
  const volNow = d.vol_last == null ? null : Number(d.vol_last);
  const needle = document.querySelector(".vol-gauge-needle");
  const centerEl = document.querySelector(".vol-gauge-center");

  // 指针旋转基于所选窗口的“最小-最大值”区间，而不是 0-100 的分位刻度。
  const relPct = (
    volMin == null || volMax == null || volNow == null || !Number.isFinite(volMin) || !Number.isFinite(volMax) || !Number.isFinite(volNow)
      ? null
      : volMax === volMin
        ? 50
        : (volNow - volMin) / (volMax - volMin) * 100.0
  );
  const anglePct = relPct == null || Number.isNaN(relPct) ? null : Math.max(0, Math.min(100, relPct));

  if (needle) {
    const angle = anglePct == null ? -90 : -90 + anglePct * 1.8;
    needle.setAttribute("transform", `rotate(${angle} 130 128)`);
    needle.style.opacity = anglePct == null ? "0.28" : "1";
  }

  // 刻度文字显示为：所选窗口的最小/最大值（以及相对位置 30/70）。
  const tickEls = document.querySelectorAll(".vol-gauge-tick");
  if (tickEls && tickEls.length && volMin != null && volMax != null && Number.isFinite(volMin) && Number.isFinite(volMax) && volMax !== volMin) {
    const relToVal = (rel) => volMin + (volMax - volMin) * (rel / 100.0);
    tickEls.forEach((el) => {
      const rel = Number(el.dataset.rel);
      const v = relToVal(rel);
      el.textContent = Number.isFinite(v) ? fmtNum(v, 1) : "—";
    });
  }

  if (centerEl) {
    centerEl.textContent = volNow == null || Number.isNaN(volNow) ? "—" : fmtNum(volNow);
  }

  document.querySelectorAll("[data-hero-pct]").forEach((el) => {
    el.classList.toggle("active", el.dataset.heroPct === key);
  });
  syncRangePillsUI();
  if (reload) loadSeries();
}

function bindHeroPctControls(d) {
  document.querySelectorAll("[data-hero-pct]").forEach((el) => {
    el.onclick = () => applyHeroPctWindow(d, el.dataset.heroPct, { reload: true });
  });
  applyHeroPctWindow(d, selectedRange);
}

function percentileGaugeHtml(d) {
  const cx = 130;
  const cy = 128;
  const r = 96;
  const volLastTxt = d.vol_last == null ? "—" : fmtNum(d.vol_last);
  const stats0 = d.stats_by_window?.[selectedRange];
  const volMin0 = stats0?.vol_min == null ? null : Number(stats0.vol_min);
  const volMax0 = stats0?.vol_max == null ? null : Number(stats0.vol_max);
  const ticks = [0, 30, 70, 100].map((rel) => {
    const [x, y] = gaugeTickPoint(cx, cy, r, rel);
    const has = volMin0 != null && volMax0 != null && Number.isFinite(volMin0) && Number.isFinite(volMax0) && volMax0 !== volMin0;
    const v = has ? volMin0 + (volMax0 - volMin0) * (rel / 100.0) : null;
    const label = v == null ? "—" : fmtNum(v, 1);
    const end = rel === 0 || rel === 100 ? " tick-end" : "";
    return `<text class="vol-gauge-tick${end}" data-rel="${rel}" x="${x.toFixed(1)}" y="${y.toFixed(1)}" text-anchor="middle" dominant-baseline="middle">${label}</text>`;
  }).join("");
  const pills = RANGES.map((w) => (
    `<button type="button" class="vol-gauge-pill" data-hero-pct="${w}">${t(`statsWindow.${w}`)}</button>`
  )).join("");
  return `
    <div class="vol-gauge">
      <svg class="vol-gauge-svg" viewBox="0 4 260 172" role="img" aria-label="${t("detail.gaugeAria")}">
        <path class="vol-gauge-zone zone-low" d="${gaugeArcPath(cx, cy, r, 0, 30)}" />
        <path class="vol-gauge-zone zone-mid" d="${gaugeArcPath(cx, cy, r, 30, 70)}" />
        <path class="vol-gauge-zone zone-high" d="${gaugeArcPath(cx, cy, r, 70, 100)}" />
        <g class="vol-gauge-ticks">${ticks}</g>
        <g class="vol-gauge-needle" transform="rotate(-90 130 128)">
          <polygon points="130,38 135,118 125,118" />
          <circle class="vol-gauge-hub-ring" cx="130" cy="128" r="9" />
          <circle class="vol-gauge-hub-hole" cx="130" cy="128" r="4.5" />
        </g>
        <text class="vol-gauge-center" x="${cx}" y="98" text-anchor="middle" dominant-baseline="middle">${volLastTxt}</text>
      </svg>
      <div class="vol-gauge-pills" role="tablist">${pills}</div>
    </div>`;
}

function detailHeroHtml(d) {
  const chg5 = d.vol_change_5d;
  const ret1m = d.underlying_return_1m;
  const pctCell = (key) => {
    const v = windowPct(d, key);
    return heroMetricHtml(
      t("detail.windowPct", { window: t(`statsWindow.${key}`) }),
      v == null ? "—" : `${fmtNum(v, 1)}%`,
      "",
      key,
    );
  };
  return `
    <div class="detail-top detail-top-rich">
      <div class="hero-title-row">
        <h2>${t(`markets.${d.id}`)}</h2>
        <span class="hero-asof">${t("detail.heroAsOf", { time: d.as_of || "—" })}</span>
      </div>
      <div class="detail-hero-body">
        ${percentileGaugeHtml(d)}
        <div class="hero-metrics-panel">
          <div class="hero-metrics-grid">
            ${pctCell("1M")}
            ${pctCell("3M")}
            ${pctCell("6M")}
            ${pctCell("1Y")}
            ${pctCell("3Y")}
            ${pctCell("YTD")}
            ${pctCell("5Y")}
            ${pctCell("10Y")}
            ${heroMetricHtml(
              t("detail.change5d"),
              chg5 == null ? "—" : `${chg5 >= 0 ? "+" : ""}${fmtNum(chg5)}`,
              signedClass(chg5),
            )}
            ${heroMetricHtml(t("detail.return1m"), fmtPct(ret1m), signedClass(ret1m))}
          </div>
        </div>
      </div>
    </div>`;
}

function renderHeader() {
  /** 页头：标题、五主 tab、管理员刷新按钮；页脚放更新/缓存时间。 */
  document.getElementById("site-title").textContent = t("meta.title");
  document.getElementById("disclaimer").textContent = t("detail.disclaimer");
  renderLangSelect();
  renderAccount();
  renderThemeToggle();
  const route = parseHash();
  renderTabs(route);
  renderRefreshMenu();
  renderPageMeta(route);
  syncStickyOffsets();
}

function renderPageMeta(route) {
  const el = document.getElementById("page-meta");
  if (!el) return;
  if (!summaryCache) {
    el.textContent = "";
    return;
  }
  const parts = [
    t("home.dataUpdated", { time: latestMarketAsOf(summaryCache.markets) }),
    t("home.cacheGenerated", { time: summaryCache.generated_at_bj || "—" }),
  ];
  const onMacro = route.view === "macro";
  if (onMacro && macroSummaryCache?.generated_at_bj) {
    parts.push(t("macro.cacheGenerated", { time: macroSummaryCache.generated_at_bj }));
  }
  el.textContent = parts.join(" · ");
}

function renderHome() {
  location.replace(`#/m/${DEFAULT_MARKET_ID}`);
}

function pctForOverview(m) {
  if (overviewPctWindow === "5Y") {
    return m.vol_percentile_5y == null ? null : Number(m.vol_percentile_5y);
  }
  return m.vol_percentile == null ? null : Number(m.vol_percentile);
}

function familyLabel(id) {
  const key = `macro.families.${id}`;
  const v = t(key);
  return v === key ? id : v;
}

function indicatorLabel(id) {
  const key = `macro.indicators.${id}`;
  const v = t(key);
  return v === key ? id : v;
}

function chartRoleLabel(role) {
  const key = `macro.charts.${role}`;
  const v = t(key);
  return v === key ? role : v;
}

function unitLabel(unit) {
  if (!unit) return "";
  const key = `macro.units.${unit}`;
  const v = t(key);
  return v === key ? unit : v;
}

function resolveLegacyMacro(id) {
  if (FAMILY_TAB[id]) {
    return { familyId: id, tab: FAMILY_TAB[id], seriesId: id };
  }
  const familyId = LEGACY_TO_FAMILY[id];
  if (!familyId) return null;
  return { familyId, tab: FAMILY_TAB[familyId], seriesId: id };
}

function renderRiskBoard(selectedMarketId) {
  /** 柱/表 → 合并后的市场子 tab → 宽折线图。 */
  disposeCharts();
  const app = document.getElementById("app");
  const markets = summaryCache?.markets || [];
  const focusId = selectedMarketId || DEFAULT_MARKET_ID;
  const marketChips = markets.map((m) => {
    const active = m.id === focusId ? " active" : "";
    return `<a class="summary-chip market-chip${active}${m.stale ? " stale" : ""}" href="#/m/${m.id}">
      <div class="summary-chip-name">${t(`markets.${m.id}`)}</div>
    </a>`;
  }).join("");
  const tableRows = markets.map((m) => {
    const pct = pctForOverview(m);
    const pctTxt = pct == null ? "—" : `${fmtNum(pct, 1)}%`;
    const adminBtn = isAdmin()
      ? `<button type="button" class="row-refresh" data-market="${m.id}" title="${t("refresh.market")}">↻</button>`
      : "";
    return `<tr class="risk-row${m.id === focusId ? " active" : ""}" data-id="${m.id}">
      <td><a href="#/m/${m.id}">${t(`markets.${m.id}`)}</a>${adminBtn}</td>
      <td class="num">${fmtNum(m.vol_last)}</td>
      <td class="num">${pctTxt}</td>
      <td>${m.as_of || "—"}</td>
    </tr>`;
  }).join("");
  const collapseLabel = riskChartCollapsed ? t("ui.expandSummary") : t("ui.collapseSummary");
  const detailBlock = marketDetailChartsHtml(focusId);
  const pctPills = ["5Y", "10Y"].map((w) => (
    `<button type="button" data-pct="${w}" class="${w === overviewPctWindow ? "active" : ""}">${t(`home.pct${w}`)}</button>`
  )).join("");

  const overviewBlock = riskChartCollapsed
    ? ""
    : `<div class="split-panel">
        <div class="split-chart">
          <div class="wide-chart-head">
            <h3 class="split-title">${t("home.chartPct")}</h3>
            <div class="range-pills overview-pct">${pctPills}</div>
          </div>
          <div id="risk-overview-chart" class="chart chart-overview"></div>
        </div>
        <div class="split-table">
          <table class="macro-table stats narrow-table">
            <thead><tr>
              <th>${t("home.colMarket")}</th>
              <th>${t("home.colVol")}</th>
              <th>${t("home.percentileCol")}</th>
              <th>${t("home.asOf")}</th>
            </tr></thead>
            <tbody>${tableRows || `<tr><td colspan="4" class="muted">${t("detail.loading")}</td></tr>`}</tbody>
          </table>
        </div>
      </div>`;

  app.innerHTML = `
    <section class="board-panel">
      <div class="subtabs overview-tools${riskChartCollapsed ? " summary-only" : ""}">
        <h2 class="panel-title">${t("home.allMarkets")} · ${t("macro.summaryTitle")}</h2>
        ${riskTabRefreshBtn()}
        <button type="button" class="chart-toggle" id="risk-chart-toggle">${collapseLabel}</button>
      </div>
      ${overviewBlock}
      <div class="subtab-strip sticky-subtabs" role="tablist">
        ${subtabEqualHtml(marketChips || `<p class="muted">${t("detail.loading")}</p>`)}
      </div>
      <div class="wide-charts">${detailBlock}</div>
    </section>`;

  const toggle = document.getElementById("risk-chart-toggle");
  if (toggle) {
    toggle.onclick = () => {
      riskChartCollapsed = !riskChartCollapsed;
      renderRiskBoard(focusId);
    };
  }
  const pctHost = app.querySelector(".overview-pct");
  if (pctHost) {
    pctHost.onclick = (e) => {
      const btn = e.target.closest("button[data-pct]");
      if (!btn) return;
      e.preventDefault();
      e.stopPropagation();
      const next = btn.dataset.pct;
      if (!next || next === overviewPctWindow) return;
      overviewPctWindow = next;
      renderRiskBoard(focusId);
    };
  }
  app.querySelectorAll(".row-refresh").forEach((btn) => {
    btn.onclick = (e) => {
      e.preventDefault();
      e.stopPropagation();
      startRefresh("market", btn.dataset.market);
    };
  });
  app.querySelectorAll(".risk-row").forEach((tr) => {
    tr.onclick = (e) => {
      if (e.target.closest(".row-refresh")) return;
      location.hash = `#/m/${tr.dataset.id}`;
    };
  });
  if (!riskChartCollapsed) {
    paintRiskOverviewChart(markets);
  }
  bindMarketDetailCharts(focusId);
  bindRiskTabRefresh();
  syncStickyOffsets();
  scrollActiveSubtabIntoView();
}

function marketDetailChartsHtml(marketId) {
  const d = detailCache && detailCache.id === marketId ? detailCache : null;
  if (!d) {
    return `<p class="muted">${t("detail.loading")}</p>`;
  }
  const marginBlock = isCnMarginMarket(d.id) ? `
    <div class="chart-wrap">
      <div id="chart-margin" class="chart"></div>
    </div>
    <p class="footnote" id="fn-margin"></p>` : "";
  return `
    <div class="detail-inline">
      ${detailHeroHtml(d)}
      <section class="chart-section">
        <div class="chart-wrap">
          ${chartToolbarHtml({ range: true, overlay: true, refresh: true })}
          <div id="chart-main" class="chart combined"></div>
        </div>
        <p id="divergence-note" class="divergence-note"></p>
        <p class="footnote" id="fn-main"></p>
        <div class="chart-wrap">
          ${chartToolbarHtml({ overlay: true })}
          <div id="chart-u" class="chart kline"></div>
        </div>
        <p class="footnote" id="fn-u"></p>
        <div class="chart-wrap">
          ${chartToolbarHtml({ overlay: true })}
          <div id="chart-v" class="chart kline"></div>
        </div>
        <p class="footnote" id="fn-v"></p>
        ${marginBlock}
      </section>
    </div>`;
}

function bindMarketDetailCharts(marketId) {
  if (!detailCache || detailCache.id !== marketId) return;
  document.querySelector(".chart-refresh")?.addEventListener("click", () => {
    startRefresh("market", marketId);
  });
  bindOverlaySelects();
  bindRangePills();
  bindHeroPctControls(detailCache);
  loadSeries();
}

function renderMarketDetail() {
  renderRiskBoard(detailCache ? detailCache.id : parseHash().id);
}

function paintRiskOverviewChart(markets) {
  const el = document.getElementById("risk-overview-chart");
  if (!el || typeof echarts === "undefined") return;
  const panel = el.closest(".split-panel");
  const theme = chartTheme();
  const labels = markets.map((m) => t(`markets.${m.id}`));
  const values = markets.map((m) => pctForOverview(m));
  const chart = echarts.init(el);
  charts.push(chart);
  chart.setOption({
    backgroundColor: "transparent",
    grid: { left: 8, right: 36, top: 12, bottom: 4, containLabel: true },
    tooltip: overviewBarTooltip(),
    xAxis: {
      type: "value",
      max: 100,
      axisLabel: { color: theme.axis, formatter: "{value}%", fontSize: 10 },
      splitLine: { lineStyle: { color: theme.grid } },
    },
    yAxis: {
      type: "category",
      data: labels,
      inverse: true,
      axisLabel: {
        color: theme.text,
        width: 128,
        overflow: "truncate",
        interval: 0,
        fontSize: 12,
        fontWeight: 600,
        fontFamily: '"IBM Plex Sans", "PingFang SC", "Microsoft YaHei", "Noto Sans SC", sans-serif',
      },
      axisTick: { show: false },
    },
    series: [{
      type: "bar",
      data: values,
      barMaxWidth: 12,
      itemStyle: {
        color: theme.linePrimary,
        borderRadius: (p) => barRadiusForValue(p.value),
      },
      label: {
        show: true,
        position: "right",
        color: theme.muted,
        fontSize: 10,
        formatter: (p) => (p.value == null ? "—" : `${Number(p.value).toFixed(1)}%`),
      },
    }],
  });
  chart.on("click", (params) => {
    const m = markets[params.dataIndex];
    if (m) location.hash = `#/m/${m.id}`;
  });
  syncSplitOverviewCharts(panel);
}

function syncSplitOverviewCharts(panel) {
  /** 高度由 CSS --summary-split-height 写死；这里只让 ECharts 跟着容器 resize。 */
  if (!panel) return;
  const run = () => {
    panel.querySelectorAll(".chart-overview").forEach((el) => {
      const inst = charts.find((c) => c.getDom && c.getDom() === el);
      if (inst) inst.resize();
    });
  };
  requestAnimationFrame(() => {
    run();
    requestAnimationFrame(run);
  });
}

function rangePillsHtml() {
  return `<div class="range-pills chart-range-pills">${RANGES.map((r) => (
    `<button type="button" data-range="${r}" class="${r === selectedRange ? "active" : ""}">${t(`range.${r}`)}</button>`
  )).join("")}</div>`;
}

function chartToolbarHtml({ range = false, overlay = true, refresh = false } = {}) {
  const pills = range ? rangePillsHtml() : "";
  const ov = overlay ? `<label class="toolbar-overlay">${t("detail.overlayLabel")}
    <select class="overlay-select">
      <option value="">${t("detail.overlayNone")}</option>
      <option value="divergence">${t("detail.overlayDiv")}</option>
      <option value="strategy1_ls">${t("detail.overlayStrategy1Ls")}</option>
      <option value="strategy1_long">${t("detail.overlayStrategy1Long")}</option>
      <option value="strategy1_short">${t("detail.overlayStrategy1Short")}</option>
    </select></label>` : "";
  const ref = refresh && isAdmin() ? `<button type="button" class="btn-refresh chart-refresh" title="${t("refresh.market")}">↻</button>` : "";
  return `<div class="chart-toolbar">${pills}${ov}${ref}</div>`;
}

function bindOverlaySelects() {
  document.querySelectorAll(".overlay-select").forEach((sel) => {
    sel.value = overlay;
    sel.onchange = () => {
      overlay = sel.value;
      document.querySelectorAll(".overlay-select").forEach((s) => { s.value = overlay; });
      loadSeries();
    };
  });
}

function syncRangePillsUI() {
  document.querySelectorAll(".chart-toolbar .range-pills button[data-range]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.range === selectedRange);
  });
}

function bindRangePills() {
  syncRangePillsUI();
  document.querySelectorAll(".chart-toolbar .range-pills button[data-range]").forEach((btn) => {
    btn.onclick = () => {
      if (detailCache) {
        applyHeroPctWindow(detailCache, btn.dataset.range, { reload: true });
      } else {
        selectedRange = btn.dataset.range;
        syncRangePillsUI();
        loadSeries();
      }
    };
  });
}

function resizeDetailCharts() {
  ["chart-main", "chart-u", "chart-v", "chart-margin"].forEach((id) => {
    const el = document.getElementById(id);
    if (!el) return;
    const inst = echarts.getInstanceByDom(el);
    if (inst) inst.resize();
  });
  refitAllLegendCharts();
}

function footnote(elId, source, asOf, fallback) {
  const el = document.getElementById(elId);
  if (!el) return;
  const base = t("detail.footnote", { source: source || "—", as_of: asOf || "—" });
  el.textContent = fallback ? `${base} · ${t("detail.ohlcFallback")}` : base;
}

function ensureChart(domId) {
  const el = document.getElementById(domId);
  if (!el) return null;
  const existing = echarts.getInstanceByDom(el);
  if (existing) {
    existing.dispose();
    charts = charts.filter((c) => c !== existing);
  }
  const chart = echarts.init(el);
  charts.push(chart);
  return chart;
}

function isStrategyOverlay(ov) {
  return ov === "strategy1_ls" || ov === "strategy1_long" || ov === "strategy1_short";
}

function holdMarkArea(holds) {
  const shade = "rgba(128,128,128,0.16)";
  return (holds || []).map((h) => [
    { xAxis: h.start, itemStyle: { color: shade } },
    { xAxis: h.end },
  ]);
}

function cellAction(cell) {
  if (cell === "build" || cell === "cover" || cell === "stop" || cell === "hold") return cell;
  return "none";
}

function markerPoints(dates, yForIndex, markers, th) {
  return (markers || []).map((m) => {
    const idx = dates.indexOf(m.date);
    if (idx < 0) return null;
    const y = yForIndex(idx, m.side);
    if (y == null || !Number.isFinite(Number(y))) return null;
    const isLong = m.side === "buy";
    return {
      name: isLong ? "long" : "short",
      coord: [m.date, y],
      symbol: "path://M4 0 L8 6 L5.2 6 L5.2 20 L2.8 20 L2.8 6 L0 6 Z",
      symbolSize: [8, 20],
      symbolOffset: isLong ? [0, 14] : [0, -14],
      symbolRotate: isLong ? 0 : 180,
      itemStyle: { color: isLong ? th.up : th.down },
      label: { show: false },
    };
  }).filter(Boolean);
}

function strategyMarkExtras(dates, yForIndex, extra, th) {
  if (!extra) return {};
  return {
    markArea: {
      silent: true,
      z: 0,
      itemStyle: { color: "rgba(128,128,128,0.16)" },
      data: holdMarkArea(extra.holds),
    },
    markPoint: {
      z: 8,
      label: { show: false },
      tooltip: {
        trigger: "item",
        formatter: (p) => {
          const side = p.name === "long" ? "long" : "short";
          return t(`strategy1.signal.${side}`);
        },
      },
      data: markerPoints(dates, yForIndex, extra.markers, th),
    },
  };
}

function candleYForIndex(ohlc, available) {
  return (idx, side) => {
    if (available && ohlc) {
      const prefer = side === "buy" ? ohlc.low?.[idx] : ohlc.high?.[idx];
      if (prefer != null && Number.isFinite(Number(prefer))) return prefer;
    }
    return ohlc?.close?.[idx];
  };
}

function overlayDisplayName(ov) {
  if (ov === "strategy1_ls") return t("detail.overlayStrategy1Ls");
  if (ov === "strategy1_long") return t("detail.overlayStrategy1Long");
  if (ov === "strategy1_short") return t("detail.overlayStrategy1Short");
  return "";
}

function renderOverlayNote(s) {
  const note = document.getElementById("divergence-note");
  if (!note) return;
  if (!overlay) {
    note.textContent = "";
    note.style.display = "none";
    return;
  }
  if (overlay === "divergence") {
    const code = detailCache?.divergence?.code || "none";
    const msg = code !== "none" ? tm(`divergence.${code}`) : "";
    note.textContent = msg;
    note.style.display = msg ? "block" : "none";
    return;
  }
  if (!isStrategyOverlay(overlay)) {
    note.textContent = "";
    note.style.display = "none";
    return;
  }
  const st = s.strategy1_status || {};
  const name = overlayDisplayName(overlay);
  const position = t(`strategy1.position.${st.position || "flat"}`);
  if (st.warmup) {
    note.textContent = t("strategy1.warmup", { name, position });
    note.style.display = "block";
    return;
  }
  const cell = st.cell || "none";
  note.textContent = t("strategy1.note", {
    name,
    position,
    cell: t(`strategy1.cell.${cell}`),
    action: t(`strategy1.action.${cellAction(cell)}`),
  });
  note.style.display = "block";
}

function renderCandles(chart, dates, ohlc, available, name, extra) {
  /** OHLC 覆盖率够则画 K 线，否则退化为收盘折线。 */
  if (!chart) return;
  const th = chartTheme();
  const titleOpt = {
    text: name,
    left: "center",
    top: 6,
    textStyle: { color: th.text, fontSize: 13, fontWeight: 600 },
  };
  const gridOpt = { ...chartGrid(), top: 40 };
  const marks = strategyMarkExtras(dates, candleYForIndex(ohlc, available), extra, th);
  if (available && ohlc) {
    const data = dates.map((_, i) => [
      ohlc.open?.[i], ohlc.close?.[i], ohlc.low?.[i], ohlc.high?.[i],
    ]);
    chart.setOption({
      backgroundColor: th.chartBg,
      title: titleOpt,
      tooltip: tooltipCommon(th),
      grid: gridOpt,
      xAxis: { type: "category", data: dates, ...axisCommon(), splitLine: { show: false } },
      yAxis: { type: "value", scale: true, ...axisCommon() },
      series: [{
        name,
        type: "candlestick",
        data,
        itemStyle: { color: th.up, color0: th.down, borderColor: th.up, borderColor0: th.down },
        ...marks,
      }],
    }, { notMerge: true });
    return;
  }
  chart.setOption({
    backgroundColor: th.chartBg,
    title: titleOpt,
    tooltip: tooltipCommon(th),
    grid: gridOpt,
    xAxis: { type: "category", data: dates, ...axisCommon(), splitLine: { show: false } },
    yAxis: { type: "value", scale: true, ...axisCommon() },
    series: [{
      name,
      type: "line",
      data: ohlc?.close || [],
      showSymbol: false,
      lineStyle: { color: th.linePrimary, width: th.lineWidthPrimary },
      itemStyle: { color: th.linePrimary },
      ...marks,
    }],
  }, { notMerge: true });
}

function renderMarginChart(s) {
  /** A 股融资买入/成交额，虚线为兴奋阈值（默认 10%）。 */
  const chart = ensureChart("chart-margin");
  if (!chart) return;
  const dates = s.margin_dates || [];
  const values = s.margin_values || [];
  const line = s.margin_excited_line == null ? 10 : s.margin_excited_line;
  const th = chartTheme();
  const marginHint = t("detail.chartMarginHint");
  const legendMargin = t("detail.legendMargin");
  const legendExcited = t("detail.legendExcited");
  const seriesNames = [legendMargin, legendExcited];
  const width = chart.getWidth?.() || chart.getDom()?.clientWidth || 320;
  const fitted = fitLegendRowWithHint(th, marginHint, seriesNames, width);
  chart.setOption({
    backgroundColor: th.chartBg,
    title: {
      text: t("detail.chartMargin"),
      left: "center",
      top: 4,
      textStyle: { color: th.text, fontSize: 13, fontWeight: 600 },
    },
    tooltip: tooltipCommon(th),
    legend: fitted.legend,
    grid: { ...chartGrid(), top: fitted.gridTop },
    xAxis: { type: "category", data: dates, ...axisCommon(), splitLine: { show: false } },
    yAxis: { type: "value", name: "%", nameLocation: "middle", nameGap: 36, scale: true, ...axisCommon() },
    series: [
      ...hintSeriesStub(marginHint),
      {
        name: legendMargin,
        type: "line",
        data: values,
        showSymbol: false,
        lineStyle: { color: th.linePrimary, width: th.lineWidthPrimary },
        itemStyle: { color: th.linePrimary },
      },
      {
        name: legendExcited,
        type: "line",
        data: dates.map(() => line),
        showSymbol: false,
        lineStyle: { color: th.lineSecondary, width: th.lineWidthSecondary, type: "dashed" },
        itemStyle: { color: th.lineSecondary },
      },
    ],
  }, { notMerge: true });
  registerLegendFit(chart, th, marginHint, seriesNames, (gridTop) => ({ ...chartGrid(), top: gridTop }));
  bindLegendHintLock(chart, marginHint);
}

function paddedExtent(values, lo = 0.9, hi = 1.1) {
  const nums = (values || [])
    .filter((v) => v != null && Number.isFinite(Number(v)))
    .map(Number);
  if (!nums.length) return {};
  return { min: Math.min(...nums) * lo, max: Math.max(...nums) * hi };
}

async function loadSeries() {
  /** 拉当前 range 的序列并画主图、两张 K、融资 overlay（不销毁上方概览柱图）。 */
  if (!detailCache) return;
  const qs = overlay ? `&overlays=${overlay}` : "";
  const bust = `&_=${Date.now()}`;
  const s = await api(`/api/markets/${detailCache.id}/series?range=${selectedRange}${qs}${bust}`);
  const main = ensureChart("chart-main");
  const uChart = ensureChart("chart-u");
  const vChart = ensureChart("chart-v");

  const th = chartTheme();
  const legendVol = tm("detail.legendVol");
  const legendRet = tm("detail.legendRet");
  const legendRv = t("detail.legendRv");
  const mainHint = tm("detail.chartMainHint");
  const seriesNames = [legendVol, legendRet, legendRv];
  const atrSeries = (s.atr && s.atr.length) ? s.atr : (s.realized_vol_pct || []);
  const width = main?.getWidth?.() || main?.getDom()?.clientWidth || 320;
  const fitted = fitLegendRowWithHint(th, mainHint, seriesNames, width);
  const extra = isStrategyOverlay(overlay)
    ? { markers: s.strategy1_markers || [], holds: s.strategy1_holds || [] }
    : null;
  const divSeries = overlay === "divergence" && (s.divergence_markers || []).length
    ? [{
        name: t("detail.overlayDiv"),
        type: "scatter",
        xAxisIndex: 0,
        yAxisIndex: 0,
        data: s.divergence_markers.map((m) => {
          const idx = s.dates.indexOf(m.date);
          return idx >= 0 ? [idx, s.vol[idx]] : null;
        }).filter(Boolean),
        symbolSize: 11,
        itemStyle: { color: th.lineSecondary, borderColor: th.chartBg, borderWidth: 1 },
      }]
    : [];

  main?.setOption({
    backgroundColor: th.chartBg,
    title: {
      text: tm("detail.chartMain"),
      left: "center",
      top: 4,
      textStyle: { color: th.text, fontSize: 13, fontWeight: 600 },
    },
    tooltip: orderedAxisTooltip(th, [legendVol, legendRet, t("detail.overlayDiv"), legendRv], [mainHint]),
    legend: fitted.legend,
    axisPointer: {
      link: [{ xAxisIndex: [0, 1] }],
      label: {
        backgroundColor: th.axis,
        formatter: (p) => (typeof p.value === "number" ? fmtChartValue(p.value) : p.value),
      },
    },
    grid: [
      { top: fitted.gridTop, left: 56, right: 56, height: "52%" },
      { top: "74%", left: 56, right: 56, height: "18%" },
    ],
    xAxis: [
      {
        type: "category",
        data: s.dates,
        gridIndex: 0,
        ...axisCommon(),
        splitLine: { show: false },
        axisLabel: { show: false },
      },
      {
        type: "category",
        data: s.dates,
        gridIndex: 1,
        ...axisCommon(),
        splitLine: { show: false },
      },
    ],
    yAxis: [
      { type: "value", name: "Vol", nameLocation: "middle", nameGap: 36, gridIndex: 0, ...axisCommon() },
      { type: "value", name: "%", nameLocation: "middle", nameGap: 36, gridIndex: 0, ...axisCommon() },
      { type: "value", name: "ATR", gridIndex: 1, ...axisCommon(), ...paddedExtent(atrSeries) },
    ],
    series: [
      ...hintSeriesStub(mainHint),
      {
        name: legendVol,
        type: "line",
        xAxisIndex: 0,
        yAxisIndex: 0,
        data: s.vol,
        showSymbol: false,
        lineStyle: { color: th.linePrimary, width: th.lineWidthPrimary },
        itemStyle: { color: th.linePrimary },
        z: 3,
        ...(extra ? strategyMarkExtras(s.dates, (idx) => s.vol[idx], extra, th) : {}),
      },
      {
        name: legendRet,
        type: "line",
        xAxisIndex: 0,
        yAxisIndex: 1,
        data: s.underlying_return_pct,
        showSymbol: false,
        lineStyle: { color: th.lineSecondary, width: th.lineWidthSecondary },
        itemStyle: { color: th.lineSecondary },
        z: 2,
      },
      ...divSeries,
      {
        name: legendRv,
        type: "line",
        xAxisIndex: 1,
        yAxisIndex: 2,
        data: atrSeries,
        showSymbol: false,
        lineStyle: { color: th.lineTertiary, width: th.lineWidthTertiary },
        itemStyle: { color: th.lineTertiary },
        areaStyle: { color: th.accentSoft },
        z: 1,
      },
    ],
  }, { notMerge: true });
  if (main) {
    registerLegendFit(main, th, mainHint, seriesNames, (gridTop) => [
      { top: gridTop, left: 56, right: 56, height: "52%" },
      { top: "74%", left: 56, right: 56, height: "18%" },
    ]);
  }
  bindLegendHintLock(main, mainHint);

  renderCandles(uChart, s.dates, s.underlying_ohlc, s.underlying_ohlc_available, tm("detail.chartUnderlyingK"), extra);
  renderCandles(vChart, s.dates, s.vol_ohlc, s.vol_ohlc_available, tm("detail.chartVolK"), extra);
  renderMarginChart(s);

  footnote("fn-main", s.source, s.as_of, false);
  footnote("fn-u", s.source, s.as_of, !s.underlying_ohlc_available);
  footnote("fn-v", s.source, s.as_of, !s.vol_ohlc_available);
  if (document.getElementById("fn-margin")) {
    footnote("fn-margin", s.margin_source || s.source, s.as_of, false);
  }

  renderOverlayNote(s);
  requestAnimationFrame(() => {
    resizeDetailCharts();
    requestAnimationFrame(resizeDetailCharts);
  });
}

function render() {
  /** 按 hash 画首页、宏观或市场详情（不重新请求）。 */
  disposeCharts();
  renderHeader();
  const route = parseHash();
  if (route.view === "market") renderMarketDetail();
  else if (route.view === "macro") renderMacroTable(route.tab);
  else if (route.view === "macro-detail") redirectMacroDetail(route.id);
  else renderHome();
}

function redirectMacroDetail(legacyId) {
  const resolved = resolveLegacyMacro(legacyId);
  if (!resolved) {
    location.replace("#/macro/rates");
    return;
  }
  macroFocusId = resolved.familyId;
  if (resolved.tab === "labor" || resolved.tab === "growth" || resolved.tab === "rates") {
    macroScrollSeries = resolved.seriesId;
    macroPendingScroll = true;
  }
  location.replace(`#/macro/${resolved.tab}`);
}

function fmtMacroNum(v, unit) {
  if (v == null || Number.isNaN(Number(v))) return "—";
  const n = Number(v);
  if (unit === "thousands") return n.toFixed(0);
  if (unit === "index") return n.toFixed(1);
  if (unit === "trillions") return n.toFixed(2);
  return n.toFixed(2);
}

function sliceMacroByRange(dates, values, rangeKey) {
  const months = RANGE_MONTHS[rangeKey] || 3;
  if (!dates.length) return { dates: [], values: [] };
  const end = new Date(dates[dates.length - 1] + "T00:00:00");
  const start = new Date(end);
  start.setMonth(start.getMonth() - months);
  const outD = [];
  const outV = [];
  for (let i = 0; i < dates.length; i += 1) {
    const d = new Date(dates[i] + "T00:00:00");
    if (d >= start) {
      outD.push(dates[i]);
      outV.push(values[i]);
    }
  }
  return { dates: outD, values: outV };
}

function macroFamilies(tab) {
  const group = (macroSummaryCache?.groups || []).find((g) => g.id === tab);
  const rows = (group && group.families) || [];
  return rows.filter((f) => !f.ui_hidden);
}

function macroSummaryRows(tab) {
  const group = (macroSummaryCache?.groups || []).find((g) => g.id === tab);
  const rows = group && group.summary_rows;
  return Array.isArray(rows) && rows.length ? rows : null;
}

function summaryRowLabel(row) {
  const sid = row.series_id || row.id;
  if (sid) {
    const shortKey = `macro.summaryShort.${sid}`;
    const short = t(shortKey);
    if (short !== shortKey) return short;
    return indicatorLabel(sid);
  }
  return familyLabel(row.id);
}

function comboSeriesLabel(seriesId) {
  return summaryRowLabel({ series_id: seriesId });
}

function resolveComboSlots(chartRows) {
  const byRole = {};
  (chartRows || []).forEach((c) => {
    if (c && c.role) byRole[c.role] = c;
  });
  return {
    long: byRole.leg_long || null,
    short: byRole.leg_short || byRole.tips || null,
    diff: byRole.spread || byRole.breakeven || null,
  };
}

function alignMacroComboSeries(slots, rangeKey) {
  const parts = [slots.long, slots.short, slots.diff].filter(Boolean);
  const sliced = parts.map((c) => {
    const s = sliceMacroByRange(c.dates || [], c.values || [], rangeKey);
    return { chart: c, dates: s.dates, values: s.values };
  });
  const dateSet = new Set();
  sliced.forEach((s) => s.dates.forEach((d) => dateSet.add(d)));
  const dates = Array.from(dateSet).sort();
  const maps = sliced.map((s) => {
    const m = new Map();
    s.dates.forEach((d, i) => m.set(d, s.values[i]));
    return m;
  });
  return {
    dates,
    rows: sliced.map((s, i) => ({
      chart: s.chart,
      values: dates.map((d) => (maps[i].has(d) ? maps[i].get(d) : null)),
    })),
  };
}

function comboTooltip(th, seriesOrder, unitByName) {
  const cfg = tooltipCommon(th);
  cfg.order = "seriesAsc";
  cfg.formatter = (params) => {
    const list = Array.isArray(params) ? params : [params];
    const byName = new Map();
    let axisLabel = "";
    for (const p of list) {
      if (!axisLabel) axisLabel = p.axisValueLabel || p.axisValue || "";
      const name = p.seriesName;
      if (!name || byName.has(name)) continue;
      byName.set(name, p);
    }
    const ordered = seriesOrder.filter((name) => byName.has(name));
    for (const name of byName.keys()) {
      if (!ordered.includes(name)) ordered.push(name);
    }
    const rows = ordered.map((name) => {
      const p = byName.get(name);
      const unit = unitByName[name] || "";
      const val = tooltipSeriesValue(p);
      const suffix = unit && val !== "—" ? ` ${unit}` : "";
      return `${p.marker} ${name}&nbsp;&nbsp;<b>${val}${suffix}</b>`;
    });
    return `<div>${axisLabel}</div>${rows.join("<br/>")}`;
  };
  return cfg;
}

function paintRatesComboChart(el, chartRows, familyId) {
  if (!el || typeof echarts === "undefined") return null;
  el.textContent = "";
  const slots = resolveComboSlots(chartRows);
  if (!slots.long && !slots.short && !slots.diff) {
    el.textContent = t("macro.missing");
    return null;
  }
  const aligned = alignMacroComboSeries(slots, macroSelectedRange);
  if (!aligned.dates.length) {
    el.textContent = t("macro.missing");
    return null;
  }
  const byId = Object.fromEntries(aligned.rows.map((r) => [r.chart.series_id, r]));
  const theme = chartTheme();
  const longRow = slots.long && byId[slots.long.series_id];
  const shortRow = slots.short && byId[slots.short.series_id];
  const diffRow = slots.diff && byId[slots.diff.series_id];
  const longName = slots.long ? comboSeriesLabel(slots.long.series_id) : "";
  const shortName = slots.short ? comboSeriesLabel(slots.short.series_id) : "";
  const diffName = slots.diff ? comboSeriesLabel(slots.diff.series_id) : "";
  const leftUnit = unitLabel((slots.long || slots.short || {}).unit);
  const rightUnit = unitLabel((slots.diff || {}).unit);
  const seriesOrder = [longName, shortName, diffName].filter(Boolean);
  const unitByName = {};
  if (longName) unitByName[longName] = leftUnit;
  if (shortName) unitByName[shortName] = unitLabel(slots.short.unit) || leftUnit;
  if (diffName) unitByName[diffName] = rightUnit;

  macroComboSeriesNames = {};
  if (slots.long) macroComboSeriesNames[slots.long.series_id] = longName;
  if (slots.short) macroComboSeriesNames[slots.short.series_id] = shortName;
  if (slots.diff) macroComboSeriesNames[slots.diff.series_id] = diffName;

  const series = [];
  const diffIsBreakeven = !!(slots.diff && slots.diff.role === "breakeven");
  if (diffRow) {
    if (diffIsBreakeven) {
      series.push({
        name: diffName,
        type: "line",
        yAxisIndex: 1,
        showSymbol: aligned.dates.length < 40,
        data: diffRow.values,
        lineStyle: { width: theme.lineWidthTertiary, color: theme.lineTertiary },
        itemStyle: { color: theme.lineTertiary },
        z: 2,
      });
    } else {
      series.push({
        name: diffName,
        type: "bar",
        yAxisIndex: 1,
        barCategoryGap: "8%",
        data: diffRow.values.map((v) => {
          if (v == null || Number.isNaN(Number(v))) return null;
          const n = Number(v);
          return {
            value: n,
            itemStyle: { color: n >= 0 ? theme.up : theme.down },
          };
        }),
        z: 1,
        markLine: {
          silent: true,
          symbol: "none",
          label: { show: false },
          data: [{ yAxis: 0 }],
          lineStyle: { color: theme.axis, type: "dashed", width: 1, opacity: 0.85 },
        },
      });
    }
  }
  if (shortRow) {
    series.push({
      name: shortName,
      type: "line",
      yAxisIndex: 0,
      showSymbol: aligned.dates.length < 40,
      data: shortRow.values,
      lineStyle: { width: theme.lineWidthSecondary, color: theme.lineSecondary },
      itemStyle: { color: theme.lineSecondary },
      z: 3,
    });
  }
  if (longRow) {
    series.push({
      name: longName,
      type: "line",
      yAxisIndex: 0,
      showSymbol: aligned.dates.length < 40,
      data: longRow.values,
      lineStyle: { width: theme.lineWidthPrimary, color: theme.linePrimary },
      itemStyle: { color: theme.linePrimary },
      z: 4,
    });
  }

  const rightAxis = {
    type: "value",
    name: rightUnit,
    nameLocation: "middle",
    nameGap: rightUnit ? 42 : 28,
    nameTextStyle: { color: theme.axis, fontSize: 11 },
    scale: true,
    axisLabel: { color: theme.axis },
    splitLine: { show: false },
    axisLine: { show: false },
  };
  if (!diffIsBreakeven) {
    rightAxis.min = (ext) => Math.min(0, ext.min);
    rightAxis.max = (ext) => Math.max(0, ext.max);
  }

  const option = {
    backgroundColor: "transparent",
    legend: {
      top: 0,
      left: "center",
      data: seriesOrder,
      textStyle: { color: theme.text, fontSize: 11 },
      inactiveColor: theme.muted,
    },
    grid: { left: leftUnit ? 56 : 48, right: rightUnit ? 56 : 48, top: 36, bottom: 36 },
    tooltip: comboTooltip(theme, seriesOrder, unitByName),
    xAxis: {
      type: "category",
      data: aligned.dates,
      axisLabel: { color: theme.axis },
      axisLine: { lineStyle: { color: theme.axis } },
    },
    yAxis: [
      {
        type: "value",
        name: leftUnit,
        nameLocation: "middle",
        nameGap: leftUnit ? 42 : 28,
        nameTextStyle: { color: theme.axis, fontSize: 11 },
        scale: true,
        axisLabel: { color: theme.axis },
        splitLine: { lineStyle: { color: theme.grid } },
        axisLine: { show: false },
      },
      rightAxis,
    ],
    series,
  };

  const existing = echarts.getInstanceByDom(el);
  if (existing) {
    existing.dispose();
    charts = charts.filter((c) => c !== existing);
  }
  const chart = echarts.init(el);
  charts.push(chart);
  chart.setOption(option);
  macroComboChart = chart;
  macroComboOption = option;
  return chart;
}

function emphasizeComboSeries(seriesId) {
  const chart = macroComboChart;
  const base = macroComboOption;
  if (!chart || !base || chart.isDisposed?.()) return;
  const targetName = macroComboSeriesNames[seriesId];
  if (!targetName) return;
  const series = (base.series || []).map((s) => {
    const isTarget = s.name === targetName;
    if (s.type === "bar") {
      return {
        ...s,
        data: (s.data || []).map((d) => {
          if (d == null) return null;
          if (typeof d !== "object") {
            return { value: d, itemStyle: { opacity: isTarget ? 1 : 0.22 } };
          }
          return {
            ...d,
            itemStyle: { ...(d.itemStyle || {}), opacity: isTarget ? 1 : 0.22 },
          };
        }),
      };
    }
    return {
      ...s,
      lineStyle: {
        ...(s.lineStyle || {}),
        width: isTarget ? Math.max((s.lineStyle && s.lineStyle.width) || 2, 3.2) : 1.2,
        opacity: isTarget ? 1 : 0.22,
      },
      itemStyle: { ...(s.itemStyle || {}), opacity: isTarget ? 1 : 0.22 },
    };
  });
  chart.setOption({ series }, { lazyUpdate: true });
  if (macroComboEmphasizeTimer) clearTimeout(macroComboEmphasizeTimer);
  macroComboEmphasizeTimer = setTimeout(() => {
    if (macroComboChart === chart && macroComboOption === base && !chart.isDisposed?.()) {
      chart.setOption({ series: base.series }, { lazyUpdate: true });
    }
    macroComboEmphasizeTimer = null;
  }, 1500);
}

function boardKey(route) {
  if (route.view === "market" || route.view === "home") return "sentiment";
  if (route.view === "macro") return `macro:${route.tab || ""}`;
  return "";
}

function paintLineChart(el, dates, values, opts = {}) {
  if (!el || typeof echarts === "undefined") return;
  el.textContent = "";
  const sliced = sliceMacroByRange(dates || [], values || [], macroSelectedRange);
  if (!sliced.dates.length) {
    el.textContent = t("macro.missing");
    return;
  }
  const theme = chartTheme();
  const chart = echarts.init(el);
  charts.push(chart);
  const soft = currentTheme() === "dark" ? "rgba(96,165,250,0.28)" : "rgba(29,78,216,0.18)";
  const unit = opts.unit || "";
  chart.setOption({
    backgroundColor: "transparent",
    grid: { left: unit ? 56 : 48, right: 16, top: 20, bottom: 36 },
    tooltip: { trigger: "axis", confine: true, valueFormatter: fmtChartValue },
    xAxis: { type: "category", data: sliced.dates, axisLabel: { color: theme.axis } },
    yAxis: {
      type: "value",
      name: unit,
      nameLocation: "middle",
      nameGap: unit ? 42 : 28,
      nameTextStyle: { color: theme.axis, fontSize: 11, align: "center" },
      scale: true,
      axisLabel: { color: theme.axis },
      splitLine: { lineStyle: { color: theme.grid } },
    },
    series: [{
      type: "line",
      data: sliced.values,
      showSymbol: sliced.values.length < 40,
      lineStyle: { width: theme.lineWidthPrimary, color: theme.linePrimary },
      itemStyle: { color: theme.linePrimary },
      areaStyle: {
        color: {
          type: "linear",
          x: 0, y: 0, x2: 0, y2: 1,
          colorStops: [
            { offset: 0, color: soft },
            { offset: 1, color: "rgba(0,0,0,0)" },
          ],
        },
      },
    }],
  });
}

function familyChartsHtml(chartRows, opts = {}) {
  const rangeBtns = MACRO_RANGES.map((r) => (
    `<button type="button" data-range="${r}" class="${r === macroSelectedRange ? "active" : ""}">${t(`range.${r}`)}</button>`
  )).join("");
  if (opts.combo && opts.familyId) {
    const familyId = opts.familyId;
    return `<section class="family-chart-block" id="fam-block-${familyId}" data-family="${familyId}" data-combo="1">
      <div class="wide-chart-head family-chart-head">
        <div class="range-pills macro-range">${rangeBtns}</div>
        <h3 class="split-title">${familyLabel(familyId)}</h3>
      </div>
      <div class="chart chart-focus-wide" id="fam-chart-combo"></div>
    </section>`;
  }
  return (chartRows || []).map((c, idx) => {
    const unit = unitLabel(c.unit);
    const title = `${chartRoleLabel(c.role)} · ${t(`macro.indicators.${c.series_id}`)}${unit ? ` (${unit})` : ""}`;
    return `<section class="family-chart-block" id="fam-block-${c.series_id}" data-series="${c.series_id}">
      <div class="wide-chart-head family-chart-head">
        <div class="range-pills macro-range">${rangeBtns}</div>
        <h3 class="split-title">${title}</h3>
      </div>
      <div class="chart chart-focus-wide" id="fam-chart-${idx}" data-unit="${unit || ""}"></div>
    </section>`;
  }).join("");
}

function renderMacroTable(tab) {
  disposeCharts();
  const app = document.getElementById("app");
  if (!macroSummaryCache) {
    app.innerHTML = `<p class="muted">${t("macro.empty")}</p>`;
    return;
  }
  const families = macroFamilies(tab);
  if (!families.length) {
    app.innerHTML = `<p class="muted">${t("macro.empty")}</p>`;
    return;
  }
  if (tab === "labor" || tab === "growth") {
    renderMacroStackTab(tab, families[0]);
    return;
  }
  if (!macroFocusId || !families.some((f) => f.id === macroFocusId)) {
    macroFocusId = (families.find((f) => !f.missing) || families[0]).id;
  }
  const summaryRows = macroSummaryRows(tab);
  const tableRows = summaryRows || families.map((f) => ({
    id: f.id,
    family_id: f.id,
    series_id: f.primary_series_id || f.id,
    unit: f.unit,
    latest: f.latest,
    previous: f.previous,
    as_of: f.as_of,
    missing: f.missing,
  }));
  if (macroScrollSeries && !tableRows.some((r) => (r.series_id || r.id) === macroScrollSeries)) {
    macroScrollSeries = null;
    macroPendingScroll = false;
  }
  const chips = families.map((row) => {
    return `<div class="summary-chip${row.id === macroFocusId ? " active" : ""}${row.missing ? " stale" : ""}" data-id="${row.id}">
      <div class="summary-chip-name">${familyLabel(row.id)}</div>
    </div>`;
  }).join("");
  const body = tableRows.map((row) => {
    const seriesId = row.series_id || row.id;
    const latest = row.missing ? "—" : fmtMacroNum(row.latest, row.unit);
    const prev = row.missing ? "—" : fmtMacroNum(row.previous, row.unit);
    const delta = fmtMacroDelta(row);
    const d = macroDelta(row);
    const active = seriesId === macroScrollSeries ? " active" : "";
    const name = summaryRows ? summaryRowLabel(row) : familyLabel(row.id);
    return `<tr class="macro-row${active}" data-family="${row.family_id || row.id}" data-series="${seriesId}">
      <td>${name}</td>
      <td class="num">${latest}</td>
      <td class="num">${prev}</td>
      <td class="num ${signedClass(d)}">${delta}</td>
      <td>${row.as_of || "—"}</td>
    </tr>`;
  }).join("");
  const latestTitle = tab === "inflation" ? t("macro.chartLatestYoy") : t("macro.chartLatest");
  const colLatest = tab === "inflation" ? t("macro.colLatestYoy") : t("macro.colLatest");
  const colPrevious = tab === "inflation" ? t("macro.colPreviousYoy") : t("macro.colPrevious");
  const collapseLabel = macroChartCollapsed ? t("ui.expandSummary") : t("ui.collapseSummary");
  const overviewBlock = macroChartCollapsed
    ? ""
    : `<div class="split-panel">
        <div class="split-chart">
          <h3 class="split-title">${latestTitle}</h3>
          <div id="macro-overview-chart" class="chart chart-overview"></div>
        </div>
        <div class="split-table">
          <table class="macro-table stats narrow-table">
            <thead><tr>
              <th>${t("macro.colName")}</th>
              <th>${colLatest}</th>
              <th>${colPrevious}</th>
              <th>${t("macro.colChange")}</th>
              <th>${t("macro.colAsOf")}</th>
            </tr></thead>
            <tbody>${body}</tbody>
          </table>
        </div>
      </div>`;
  app.innerHTML = `
    <section class="board-panel macro-panel">
      <div class="subtabs overview-tools${macroChartCollapsed ? " summary-only" : ""}">
        <h2 class="panel-title">${t(`tabs.${tab}`)} · ${t("macro.summaryTitle")}</h2>
        ${macroTabRefreshBtn(tab)}
        <button type="button" class="chart-toggle" id="macro-chart-toggle">${collapseLabel}</button>
      </div>
      ${overviewBlock}
      <div class="subtab-strip sticky-subtabs" role="tablist">
        ${subtabEqualHtml(chips)}
      </div>
      <div class="wide-charts">
        <div class="wide-chart-panel">
          <div id="family-chart-list" class="family-chart-list">${t("macro.loading")}</div>
        </div>
      </div>
    </section>`;
  const selectFamily = (familyId) => {
    macroFocusId = familyId;
    const fam = families.find((f) => f.id === familyId);
    macroScrollSeries = fam?.primary_series_id || null;
    macroPendingScroll = false;
    renderMacroTable(tab);
  };
  const selectSeries = (familyId, seriesId) => {
    macroFocusId = familyId;
    macroScrollSeries = seriesId;
    macroPendingScroll = true;
    renderMacroTable(tab);
  };
  app.querySelectorAll(".summary-chip[data-id]").forEach((el) => {
    el.onclick = () => selectFamily(el.dataset.id);
  });
  app.querySelectorAll(".macro-row[data-family]").forEach((el) => {
    el.onclick = () => selectSeries(el.dataset.family, el.dataset.series);
  });
  const toggle = document.getElementById("macro-chart-toggle");
  if (toggle) {
    toggle.onclick = () => {
      macroChartCollapsed = !macroChartCollapsed;
      renderMacroTable(tab);
    };
  }
  if (!macroChartCollapsed) {
    const overviewRows = tableRows.map((r) => ({
      id: r.series_id || r.id,
      series_id: r.series_id || r.id,
      family_id: r.family_id || r.id,
      latest: r.latest,
      missing: r.missing,
    }));
    paintMacroOverviewChart(overviewRows, (id) => {
      const row = overviewRows.find((r) => r.id === id);
      if (!row) return;
      selectSeries(row.family_id, row.series_id);
    }, (row) => {
      const full = tableRows.find((r) => (r.series_id || r.id) === row.id);
      if (!full) return row.id;
      return summaryRows ? summaryRowLabel(full) : familyLabel(full.id);
    });
  }
  loadAndPaintMacroFamily(macroFocusId);
  bindMacroTabRefresh(tab);
  syncStickyOffsets();
  scrollActiveSubtabIntoView();
}

async function renderMacroStackTab(tab, familyRow) {
  const app = document.getElementById("app");
  const familyId = familyRow.id;
  macroFocusId = familyId;
  let detail = macroFamilyCache[familyId];
  if (!detail) {
    app.innerHTML = `<p class="muted">${t("macro.loading")}</p>`;
    try {
      detail = await api(`/api/macro/families/${familyId}`);
      macroFamilyCache[familyId] = detail;
    } catch (err) {
      console.error(err);
      app.innerHTML = `<p class="muted">${t("macro.empty")}</p>`;
      return;
    }
  }
  const tableCharts = detail.charts || [];
  const body = tableCharts.map((c) => {
    const latest = c.missing ? "—" : fmtMacroNum(c.latest, c.unit);
    const prev = c.missing ? "—" : fmtMacroNum(c.previous, c.unit);
    const delta = fmtMacroDelta(c);
    const d = macroDelta(c);
    const unit = unitLabel(c.unit);
    const name = `${t(`macro.indicators.${c.series_id}`)}${unit ? ` (${unit})` : ""}`;
    const active = macroScrollSeries === c.series_id ? " active" : "";
    return `<tr class="macro-row${active}" data-series="${c.series_id}">
      <td>${name}</td>
      <td class="num">${latest}</td>
      <td class="num">${prev}</td>
      <td class="num ${signedClass(d)}">${delta}</td>
      <td>${c.as_of || "—"}</td>
    </tr>`;
  }).join("");
  const collapseLabel = macroChartCollapsed ? t("ui.expandSummary") : t("ui.collapseSummary");
  const overviewRows = tableCharts.map((c) => ({
    id: c.series_id,
    latest: c.latest,
    missing: c.missing,
  }));
  const laborOverview = tab === "labor"
    ? `<div class="split-chart">
          <div class="labor-overview-charts">
            <div class="labor-ov-pane">
              <h3 class="split-title">${t("macro.overviewThousands")}</h3>
              <div id="macro-overview-thousands" class="chart chart-overview"></div>
            </div>
            <div class="labor-ov-pane">
              <h3 class="split-title">${t("macro.overviewPercent")}</h3>
              <div id="macro-overview-pct" class="chart chart-overview"></div>
            </div>
          </div>
        </div>`
    : `<div class="split-chart">
          <h3 class="split-title">${t("macro.chartLatest")}</h3>
          <div id="macro-overview-chart" class="chart chart-overview"></div>
        </div>`;
  const overviewBlock = macroChartCollapsed
    ? ""
    : `<div class="split-panel">
        ${laborOverview}
        <div class="split-table">
          <table class="macro-table stats narrow-table">
            <thead><tr>
              <th>${t("macro.colName")}</th>
              <th>${t("macro.colLatest")}</th>
              <th>${t("macro.colPrevious")}</th>
              <th>${t("macro.colChange")}</th>
              <th>${t("macro.colAsOf")}</th>
            </tr></thead>
            <tbody>${body || `<tr><td colspan="5" class="muted">${t("macro.empty")}</td></tr>`}</tbody>
          </table>
        </div>
      </div>`;
  app.innerHTML = `
    <section class="board-panel macro-panel">
      <div class="subtabs overview-tools${macroChartCollapsed ? " summary-only" : ""}">
        <h2 class="panel-title">${t(`tabs.${tab}`)} · ${t("macro.summaryTitle")}</h2>
        ${macroTabRefreshBtn(tab)}
        <button type="button" class="chart-toggle" id="macro-chart-toggle">${collapseLabel}</button>
      </div>
      ${overviewBlock}
      <div class="wide-charts">
        <div class="wide-chart-panel">
          <div id="family-chart-list" class="family-chart-list">${familyChartsHtml(tableCharts)}</div>
        </div>
      </div>
    </section>`;
  app.querySelectorAll(".macro-row[data-series]").forEach((tr) => {
    tr.onclick = () => {
      macroScrollSeries = tr.dataset.series;
      const block = document.getElementById(`fam-block-${tr.dataset.series}`);
      if (block) {
        document.querySelectorAll(".family-chart-block").forEach((b) => b.classList.remove("highlight"));
        block.classList.add("highlight");
        scrollMacroChartIntoView(block);
      }
      app.querySelectorAll(".macro-row").forEach((r) => {
        r.classList.toggle("active", r.dataset.series === tr.dataset.series);
      });
    };
  });
  const toggle = document.getElementById("macro-chart-toggle");
  if (toggle) {
    toggle.onclick = () => {
      macroChartCollapsed = !macroChartCollapsed;
      renderMacroTable(tab);
    };
  }
  bindMacroRangePills(tab);
  if (!macroChartCollapsed) {
    const onSelect = (id) => {
      const row = app.querySelector(`.macro-row[data-series="${id}"]`);
      if (row) row.click();
    };
    const labelFn = (row) => t(`macro.indicators.${row.id}`);
    if (tab === "labor") {
      paintMacroLaborOverview(overviewRows, onSelect, labelFn);
    } else {
      paintMacroOverviewChart(overviewRows, onSelect, labelFn);
    }
  }
  tableCharts.forEach((c, idx) => {
    const el = document.getElementById(`fam-chart-${idx}`);
    if (!el) return;
    if (c.missing || !c.dates || !c.dates.length) {
      el.textContent = t("macro.missing");
      return;
    }
    paintLineChart(el, c.dates, c.values, { unit: unitLabel(c.unit) });
  });
  requestAnimationFrame(() => {
    charts.forEach((c) => {
      try { c.resize(); } catch (_) { /* ignore disposed */ }
    });
  });
  if (macroScrollSeries) {
    const block = document.getElementById(`fam-block-${macroScrollSeries}`);
    if (block) {
      block.classList.add("highlight");
      setTimeout(() => scrollMacroChartIntoView(block), 50);
    }
  }
  bindMacroTabRefresh(tab);
  syncStickyOffsets();
}

function bindMacroRangePills(tab) {
  document.querySelectorAll(".macro-range button").forEach((btn) => {
    btn.onclick = () => {
      macroSelectedRange = btn.dataset.range;
      renderMacroTable(tab);
    };
  });
}

async function loadAndPaintMacroFamily(familyId) {
  const list = document.getElementById("family-chart-list");
  if (!list) return;
  try {
    if (!macroFamilyCache[familyId]) {
      list.textContent = t("macro.loading");
      macroFamilyCache[familyId] = await api(`/api/macro/families/${familyId}`);
    }
  } catch (err) {
    console.error(err);
    if (macroFocusId === familyId && document.getElementById("family-chart-list") === list) {
      list.textContent = t("macro.missing");
    }
    return;
  }
  if (macroFocusId !== familyId || document.getElementById("family-chart-list") !== list) return;
  const d = macroFamilyCache[familyId];
  const chartRows = d.charts || [];
  if (!chartRows.length) {
    list.textContent = t("macro.missing");
    return;
  }
  const useCombo = !!d.combo_chart && !!resolveComboSlots(chartRows).diff;
  list.innerHTML = familyChartsHtml(chartRows, useCombo ? { combo: true, familyId } : {});
  const route = parseHash();
  bindMacroRangePills(route.tab || "rates");
  if (useCombo) {
    const el = document.getElementById("fam-chart-combo");
    if (el) paintRatesComboChart(el, chartRows, familyId);
  } else {
    chartRows.forEach((c, idx) => {
      const el = document.getElementById(`fam-chart-${idx}`);
      if (!el) return;
      if (c.missing || !c.dates || !c.dates.length) {
        el.textContent = t("macro.missing");
        return;
      }
      paintLineChart(el, c.dates, c.values, { unit: unitLabel(c.unit) });
    });
  }
  highlightMacroSeriesBlock(macroPendingScroll);
  macroPendingScroll = false;
}

function highlightMacroSeriesBlock(shouldScroll) {
  if (!macroScrollSeries) return;
  const comboBlock = document.querySelector(".family-chart-block[data-combo=\"1\"]");
  if (comboBlock) {
    document.querySelectorAll(".family-chart-block").forEach((b) => b.classList.remove("highlight"));
    comboBlock.classList.add("highlight");
    if (shouldScroll) {
      setTimeout(() => scrollMacroChartIntoView(comboBlock), 50);
      emphasizeComboSeries(macroScrollSeries);
    }
    return;
  }
  const block = document.getElementById(`fam-block-${macroScrollSeries}`);
  if (!block) return;
  document.querySelectorAll(".family-chart-block").forEach((b) => b.classList.remove("highlight"));
  block.classList.add("highlight");
  if (shouldScroll) {
    setTimeout(() => scrollMacroChartIntoView(block), 50);
  }
}

function paintMacroOverviewChart(rows, onSelect, labelFn) {
  const el = document.getElementById("macro-overview-chart");
  if (!el || typeof echarts === "undefined") return;
  const panel = el.closest(".split-panel");
  const theme = chartTheme();
  const usable = rows.filter((r) => !r.missing && r.latest != null);
  const labels = usable.map((r) => labelFn(r));
  const values = usable.map((r) => Number(r.latest));
  const axisBounds = overviewBarAxisBounds(values);
  const chart = echarts.init(el);
  charts.push(chart);
  chart.setOption({
    backgroundColor: "transparent",
    grid: { left: 8, right: 56, top: 12, bottom: 4, containLabel: true },
    tooltip: overviewBarTooltip(),
    xAxis: {
      type: "value",
      min: axisBounds.min,
      max: axisBounds.max,
      axisLabel: { color: theme.axis, fontSize: 10 },
      splitLine: { lineStyle: { color: theme.grid } },
    },
    yAxis: {
      type: "category",
      data: labels,
      inverse: true,
      axisLabel: {
        color: theme.axis,
        width: 118,
        overflow: "truncate",
        interval: 0,
        fontSize: 10,
      },
      axisTick: { show: false },
    },
    series: [{
      type: "bar",
      data: values,
      barMaxWidth: 12,
      itemStyle: {
        color: (p) => {
          const row = usable[p.dataIndex];
          const activeKey = macroScrollSeries || macroFocusId;
          const isActive = row && (row.id === activeKey || row.series_id === activeKey);
          return isActive ? theme.lineSecondary : theme.linePrimary;
        },
        borderRadius: (p) => barRadiusForValue(p.value),
      },
      label: overviewBarSeriesLabel(theme),
    }],
  });
  chart.on("click", (params) => {
    const row = usable[params.dataIndex];
    if (row && onSelect) onSelect(row.id);
  });
  syncSplitOverviewCharts(panel);
}

function paintMacroLaborOverview(rows, onSelect, labelFn) {
  const thousandsIds = new Set(["nfp_change", "claims"]);
  const pctIds = new Set(["unemployment"]);
  const panel = document.querySelector(".macro-panel .split-panel");
  const paintPane = (elId, subset) => {
    const el = document.getElementById(elId);
    if (!el || typeof echarts === "undefined") return;
    const theme = chartTheme();
    const usable = subset.filter((r) => !r.missing && r.latest != null);
    const labels = usable.map((r) => labelFn(r));
    const values = usable.map((r) => Number(r.latest));
    const chart = echarts.init(el);
    charts.push(chart);
    chart.setOption({
      backgroundColor: "transparent",
      grid: { left: 6, right: 20, top: 10, bottom: 2, containLabel: true },
      tooltip: overviewBarTooltip(),
      xAxis: {
        type: "value",
        axisLabel: { color: theme.axis, fontSize: 10 },
        splitLine: { lineStyle: { color: theme.grid } },
      },
      yAxis: {
        type: "category",
        data: labels,
        inverse: true,
        axisLabel: {
          color: theme.axis,
          width: 88,
          overflow: "truncate",
          interval: 0,
          fontSize: 10,
        },
        axisTick: { show: false },
      },
      series: [{
        type: "bar",
        data: values,
        barMaxWidth: 12,
        itemStyle: {
          color: theme.linePrimary,
          borderRadius: (p) => barRadiusForValue(p.value),
        },
      }],
    });
    chart.on("click", (params) => {
      const row = usable[params.dataIndex];
      if (row && onSelect) onSelect(row.id);
    });
  };
  paintPane(
    "macro-overview-thousands",
    rows.filter((r) => thousandsIds.has(r.id)),
  );
  paintPane(
    "macro-overview-pct",
    rows.filter((r) => pctIds.has(r.id)),
  );
  syncSplitOverviewCharts(panel);
}

async function setLang(id) {
  if (id === lang) return;
  await loadI18n(id);
  localStorage.setItem("web4_board_lang", id);
  render();
}

async function init() {
  /** 启动：语言、会话、summary；若刷新正在跑则继续轮询。 */
  lang = detectLang();
  await loadI18n(lang);
  bindAuthModal();
  await restoreSession();
  bindRefreshMenu();
  renderRefreshMenu();
  renderHeader();
  document.getElementById("app").innerHTML = `
    <section class="board-panel">
      <div class="summary-strip">${"<div class='skeleton-card'></div>".repeat(4)}</div>
      <div class="split-panel">
        <div class="split-chart"><div class="skeleton-card skeleton-chart"></div></div>
        <div class="split-table"><div class="skeleton-card skeleton-table"></div></div>
      </div>
    </section>`;
  try {
    summaryCache = await api("/api/summary");
  } catch (err) {
    const meta = document.getElementById("page-meta");
    if (meta) meta.textContent = t("detail.errorMissing");
    console.error(err);
    renderHeader();
    return;
  }
  const st = await getRefreshStatus();
  if (st.state === "running") {
    refreshPollStartedAt = parseBjMs(st.started_at_bj) || Date.now();
    pollRefreshUntilDone().then(async (final) => {
      setRefreshUiBusy(false, "");
      refreshPollStartedAt = null;
      if (final.state === "done") {
        await reloadAfterRefresh(st.scope, st.market_id);
        showToast(t("refresh.done"));
      } else if (final.state === "failed") {
        toastRefreshFinal(final);
      }
    }).catch(() => {
      setRefreshUiBusy(false, "");
      refreshPollStartedAt = null;
    });
  }
  await routeTo();
}

async function routeTo() {
  /** hash 变化时拉详情 cache 再 render。 */
  const route = parseHash();
  const key = boardKey(route);
  if (key && key !== lastBoardKey) {
    riskChartCollapsed = false;
    macroChartCollapsed = false;
    lastBoardKey = key;
  }
  if (route.view === "market") {
    try {
      if (!detailCache || detailCache.id !== route.id) {
        selectedRange = "6M";
        detailCache = await api(`/api/markets/${route.id}`);
      }
    } catch (err) {
      console.error(err);
      detailCache = null;
    }
  } else if (route.view === "macro") {
    detailCache = null;
    macroDetailCache = null;
    const prevTab = macroFocusId && FAMILY_TAB[macroFocusId];
    if (prevTab && prevTab !== route.tab) {
      macroFocusId = null;
      macroScrollSeries = null;
      macroPendingScroll = false;
    }
    if (!macroSummaryCache) {
      try {
        macroSummaryCache = await api("/api/macro/summary");
      } catch (err) {
        console.error(err);
        macroSummaryCache = null;
      }
    }
  } else if (route.view === "macro-detail") {
    detailCache = null;
    redirectMacroDetail(route.id);
    return;
  } else {
    location.replace(`#/m/${DEFAULT_MARKET_ID}`);
    return;
  }
  render();
}

window.addEventListener("hashchange", () => { routeTo(); });
window.addEventListener("resize", () => {
  syncStickyOffsets();
  charts.forEach((c) => c.resize());
  refitAllLegendCharts();
});

init().catch((err) => {
  console.error(err);
  const meta = document.getElementById("page-meta");
  if (meta) meta.textContent = "Failed to load.";
});
