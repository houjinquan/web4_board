/** 看板前端：hash 路由、i18n、鉴权、刷新轮询、ECharts。 */
const LANGS = [
  { id: "zh-CN", label: "简体" },
  { id: "zh-TW", label: "繁體" },
  { id: "en", label: "EN" },
  { id: "ja", label: "日本語" },
  { id: "ko", label: "한국어" },
];
const RANGES = ["1M", "3M", "6M", "1Y", "3Y", "5Y", "10Y"];
const STAT_WINDOWS = ["1M", "3M", "6M", "1Y", "3Y", "5Y", "10Y"];
const REFRESH_STALE_MS = 60 * 60 * 1000;
const THEME_KEY = "web4_board_theme";

let i18n = {};
let lang = "zh-CN";
let summaryCache = null;
let detailCache = null;
let macroSummaryCache = null;
let macroDetailCache = null;
let selectedRange = "3M";
let macroSelectedRange = "3M";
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
const RANGE_MONTHS = { "1M": 1, "3M": 3, "6M": 6, "1Y": 12, "3Y": 36, "5Y": 60, "10Y": 120 };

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

function setRefreshUiBusy(busy, text) {
  document.querySelectorAll(".btn-refresh, .card-refresh").forEach((el) => {
    el.disabled = busy;
    el.classList.toggle("loading", busy && el.classList.contains("btn-refresh"));
  });
  const banner = document.getElementById("refresh-banner");
  if (text) {
    banner.hidden = false;
    banner.textContent = text;
  } else {
    banner.hidden = true;
    banner.textContent = "";
  }
}

async function postMacroRefresh() {
  return fetch("/api/macro/refresh", {
    method: "POST",
    credentials: "include",
    cache: "no-store",
    headers: authHeaders({ "Content-Type": "application/json" }),
    body: "{}",
  });
}

async function getMacroRefreshStatus() {
  return api("/api/macro/refresh/status");
}

async function pollMacroRefreshUntilDone() {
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
      }));
    }
    if (status.state === "done" || status.state === "failed" || status.state === "idle") {
      return status;
    }
    return new Promise((resolve) => {
      macroRefreshPollTimer = setTimeout(async () => {
        resolve(await pollMacroRefreshUntilDone());
      }, 2000);
    });
  } catch (err) {
    return { state: "failed", error: err && err.message ? err.message : String(err) };
  }
}

async function startMacroRefresh() {
  if (macroRefreshPollTimer) clearTimeout(macroRefreshPollTimer);
  macroRefreshPollStartedAt = Date.now();
  setRefreshUiBusy(true, t("refresh.running", { done: 0, total: 1 }));
  const res = await postMacroRefresh();
  if (res.status === 401 || res.status === 403) {
    setRefreshUiBusy(false, "");
    macroRefreshPollStartedAt = null;
    showToast(t("auth.needAdmin"));
    return;
  }
  if (res.status === 409) {
    showToast(t("refresh.busy"));
  } else if (!res.ok && res.status !== 202) {
    setRefreshUiBusy(false, "");
    macroRefreshPollStartedAt = null;
    showToast(t("refresh.failed", { error: res.status }));
    return;
  }
  const final = await pollMacroRefreshUntilDone();
  setRefreshUiBusy(false, "");
  macroRefreshPollStartedAt = null;
  if (final.state === "done") {
    try {
      macroSummaryCache = await api("/api/macro/summary");
    } catch (err) {
      console.error(err);
    }
    macroDetailCache = null;
    await routeTo();
    showToast(t("refresh.done"));
  } else if (final.state === "failed") {
    toastRefreshFinal(final);
  }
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

async function pollRefreshUntilDone() {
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
      }));
    }
    if (status.state === "done" || status.state === "failed" || status.state === "idle") {
      return status;
    }
    return new Promise((resolve) => {
      refreshPollTimer = setTimeout(async () => {
        resolve(await pollRefreshUntilDone());
      }, 2000);
    });
  } catch (err) {
    return { state: "failed", error: err && err.message ? err.message : String(err) };
  }
}

async function reloadAfterRefresh(scope, marketId) {
  summaryCache = await api("/api/summary");
  renderHeader();
  const route = parseHash();
  if (route.view === "home") {
    renderHome();
  } else if (route.view === "market" && route.id) {
    if (scope === "all" || route.id === marketId) {
      detailCache = await api(`/api/markets/${route.id}`);
      renderMarketDetail();
    }
  }
}

async function startRefresh(scope, marketId) {
  /** 点刷新：409 表示已有任务；完成后重拉 summary/详情。 */
  if (refreshPollTimer) clearTimeout(refreshPollTimer);
  refreshPollStartedAt = Date.now();
  setRefreshUiBusy(true, t("refresh.running", { done: 0, total: scope === "all" ? 7 : 1 }));
  const res = await postRefresh(scope, marketId);
  if (res.status === 401 || res.status === 403) {
    setRefreshUiBusy(false, "");
    refreshPollStartedAt = null;
    showToast(t("auth.needAdmin"));
    return;
  }
  if (res.status === 409) {
    showToast(t("refresh.busy"));
  } else if (!res.ok && res.status !== 202) {
    setRefreshUiBusy(false, "");
    refreshPollStartedAt = null;
    showToast(t("refresh.failed", { error: res.status }));
    return;
  }
  const final = await pollRefreshUntilDone();
  setRefreshUiBusy(false, "");
  refreshPollStartedAt = null;
  if (final.state === "done") {
    await reloadAfterRefresh(scope, marketId);
    showToast(t("refresh.done"));
  } else if (final.state === "failed") {
    toastRefreshFinal(final);
  }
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
    { id: "risk", href: "#/", active: route.view === "home" || route.view === "market" },
    ...MACRO_TABS.map((tab) => ({
      id: tab,
      href: `#/macro/${tab}`,
      active: (route.view === "macro" && route.tab === tab)
        || (route.view === "macro-detail" && macroDetailCache && macroDetailCache.tab === tab),
    })),
  ];
  nav.innerHTML = items.map((item) => (
    `<a class="board-tab${item.active ? " active" : ""}" href="${item.href}">${t(`tabs.${item.id}`)}</a>`
  )).join("");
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

function tooltipCommon(th) {
  return {
    trigger: "axis",
    backgroundColor: th.surface,
    borderColor: th.border,
    borderWidth: 1,
    padding: [8, 12],
    textStyle: { color: th.text, fontSize: 12 },
    axisPointer: {
      type: "cross",
      crossStyle: { color: th.crosshair, width: 1 },
      lineStyle: { color: th.crosshair, width: 1, type: "dashed" },
    },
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
    itemWidth: 18,
    itemHeight: 10,
    itemGap: 16,
    top: 4,
    icon: "roundRect",
  };
}

function chartGrid() {
  return { top: 40, left: 52, right: 52, bottom: 32 };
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

function renderAccount() {
  const el = document.getElementById("auth-account");
  if (!el) return;
  if (!currentUser) {
    el.innerHTML = `<button type="button" class="auth-btn" id="auth-open-login">${t("auth.login")}</button>`;
    document.getElementById("auth-open-login").onclick = () => openAuthModal("login");
    return;
  }
  el.innerHTML = `
    <button type="button" class="auth-menu-btn" id="auth-user-btn">${currentUser.email}</button>
    <div class="auth-dropdown" id="auth-menu" hidden>
      <button type="button" id="auth-logout">${t("auth.logout")}</button>
    </div>`;
  const btn = document.getElementById("auth-user-btn");
  const menu = document.getElementById("auth-menu");
  btn.onclick = () => { menu.hidden = !menu.hidden; };
  document.getElementById("auth-logout").onclick = () => {
    localStorage.removeItem(TOKEN_KEY);
    currentUser = null;
    render();
  };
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

function renderHeader() {
  /** 页头：标题、Regime、缓存时间、管理员刷新按钮。 */
  document.getElementById("site-title").textContent = t("meta.title");
  document.getElementById("disclaimer").textContent = t("detail.disclaimer");
  renderLangSelect();
  renderAccount();
  renderThemeToggle();
  const route = parseHash();
  renderTabs(route);
  const refreshAllBtn = document.getElementById("refresh-all-btn");
  refreshAllBtn.title = t("refresh.all");
  refreshAllBtn.hidden = !isAdmin();
  const refreshMacroBtn = document.getElementById("refresh-macro-btn");
  refreshMacroBtn.title = t("refresh.macro");
  const onMacro = route.view === "macro" || route.view === "macro-detail";
  refreshMacroBtn.hidden = !isAdmin() || !onMacro;
  if (!summaryCache) {
    document.getElementById("regime-text").textContent = t("detail.loading");
    document.getElementById("cache-time").textContent = "";
    return;
  }
  const extras = (summaryCache.regime?.extras || [])
    .map((code) => t(`regime.${code}`))
    .filter(Boolean);
  const code = summaryCache.regime?.code;
  document.getElementById("regime-text").textContent = code
    ? [t(`regime.${code}`), ...extras].join(" ")
    : (summaryCache.regime_text || "");
  let cacheText = t("home.cacheGenerated", {
    time: summaryCache.generated_at_bj || "—",
  });
  if (onMacro && macroSummaryCache?.generated_at_bj) {
    cacheText += " · " + t("macro.cacheGenerated", { time: macroSummaryCache.generated_at_bj });
  }
  document.getElementById("cache-time").textContent = cacheText;
}

function renderHome() {
  /** 美国 / 亚太两组市场卡片。 */
  const app = document.getElementById("app");
  const markets = summaryCache?.markets || [];
  const us = markets.filter((m) => m.job_group === "us");
  const asia = markets.filter((m) => m.job_group !== "us");
  const card = (m) => {
    const pct = m.vol_percentile == null ? 0 : Math.max(0, Math.min(100, Number(m.vol_percentile)));
    return `
    <div class="card${m.stale ? " stale" : ""}">
      ${isAdmin() ? `<button type="button" class="card-refresh" data-market="${m.id}" title="${t("refresh.market")}">↻</button>` : ""}
      <a class="card-link" href="#/m/${m.id}">
        <h3>${t(`markets.${m.id}`)}</h3>
        <div class="vol">${fmtNum(m.vol_last)}</div>
        <div class="pct-track" aria-hidden="true"><span style="width:${pct}%"></span></div>
        <div class="meta">${t("home.percentile")} ${fmtNum(m.vol_percentile, 1)}%</div>
        <div class="meta">${t("home.asOf")} ${m.as_of || "—"}</div>
      </a>
    </div>`;
  };
  app.innerHTML = `
    <section class="group">
      <h2>${t("home.groupUs")}</h2>
      <div class="cards">${us.map(card).join("")}</div>
    </section>
    <section class="group">
      <h2>${t("home.groupAsia")}</h2>
      <div class="cards">${asia.map(card).join("")}</div>
    </section>`;
  app.querySelectorAll(".card-refresh").forEach((btn) => {
    btn.onclick = (e) => {
      e.preventDefault();
      e.stopPropagation();
      startRefresh("market", btn.dataset.market);
    };
  });
}

function renderStatsTable(stats) {
  const rows = STAT_WINDOWS.map((key) => {
    const row = (stats && stats[key]) || {};
    return `<tr>
      <td>${t(`statsWindow.${key}`)}</td>
      <td>${fmtNum(row.vol_percentile, 1)}</td>
      <td>${fmtNum(row.vol_mean)}</td>
      <td>${fmtNum(row.vol_min)}</td>
      <td>${fmtNum(row.vol_max)}</td>
      <td class="${signedClass(row.underlying_return)}">${fmtPct(row.underlying_return)}</td>
    </tr>`;
  }).join("");
  return `<h2>${t("detail.statsTitle")}</h2>
    <table class="stats">
      <thead><tr>
        <th>${t("detail.colWindow")}</th>
        <th>${t("detail.colPct")}</th>
        <th>${t("detail.colMean")}</th>
        <th>${t("detail.colMin")}</th>
        <th>${t("detail.colMax")}</th>
        <th>${tm("detail.colRet")}</th>
      </tr></thead>
      <tbody>${rows}</tbody>
    </table>`;
}

function rangePillsHtml() {
  return `<div class="range-pills">${RANGES.map((r) => (
    `<button type="button" data-range="${r}" class="${r === selectedRange ? "active" : ""}">${t(`range.${r}`)}</button>`
  )).join("")}</div>`;
}

function chartToolbarHtml({ range = false, overlay = true, refresh = false } = {}) {
  const pills = range ? rangePillsHtml() : "";
  const ov = overlay ? `<label class="toolbar-overlay">${t("detail.overlayLabel")}
    <select class="overlay-select">
      <option value="">${t("detail.overlayNone")}</option>
      <option value="divergence">${t("detail.overlayDiv")}</option>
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

function renderMarketDetail() {
  /** 详情：KPI、分窗口表、主图/K 线容器；A 股多融资图。 */
  const app = document.getElementById("app");
  if (!detailCache) {
    app.innerHTML = `<button class="back" id="back-home">${t("nav.back")}</button>
      <p>${t("detail.errorMissing")}</p>`;
    document.getElementById("back-home").onclick = () => { location.hash = "#/"; };
    return;
  }
  const d = detailCache;
  const pct = d.vol_percentile;
  const zone = d.market_regime?.vol_zone || "mid";
  const vol5d = d.market_regime?.vol_5d || "flat";
  const status = `${t(`marketRegime.vol_zone.${zone}`)} ${tm(`marketRegime.vol_5d.${vol5d}`)}`;
  app.innerHTML = `
    <div class="detail-head">
      <button class="back" id="back-home">${t("nav.back")}</button>
      <h2>${t(`markets.${d.id}`)}</h2>
      <p class="regime">${status}</p>
    </div>
    <div class="detail-top">
      <div class="detail-a">
        <div class="big">${fmtNum(d.vol_last)}</div>
        <div class="muted">${t("detail.currentVol")}</div>
        <div class="hero-gauge">
          <div class="gauge" style="--p:${pct == null ? 0 : pct}"><span>${fmtNum(pct, 1)}%</span></div>
          <div class="muted">${t("detail.percentile10y")}<br/>${t("detail.percentileHint")}</div>
        </div>
      </div>
      <div class="detail-b kpis-row">
        <div class="kpi">
          <div class="label">${t("detail.change5d")}</div>
          <div class="value ${signedClass(d.vol_change_5d)}">${d.vol_change_5d == null ? "—" : `${d.vol_change_5d >= 0 ? "+" : ""}${fmtNum(d.vol_change_5d)}`}</div>
          <div class="muted">${t("detail.change5dHint")}</div>
        </div>
        <div class="kpi">
          <div class="label">${t("detail.return1m")}</div>
          <div class="value ${signedClass(d.underlying_return_1m)}">${fmtPct(d.underlying_return_1m)}</div>
          <div class="muted">${tm("detail.return1mHint")}</div>
        </div>
      </div>
    </div>
    <div class="stats-wrap">${renderStatsTable(d.stats_by_window)}</div>
    <section class="chart-section">
    <h3>${tm("detail.chartMain")}</h3>
    <p class="muted">${tm("detail.chartMainHint")}</p>
    <div class="chart-wrap">
      ${chartToolbarHtml({ range: true, overlay: true, refresh: true })}
      <div id="chart-main" class="chart combined"></div>
    </div>
    <p id="divergence-note" class="divergence-note"></p>
    <p class="footnote" id="fn-main"></p>
    <h3>${tm("detail.chartUnderlyingK")}</h3>
    <div class="chart-wrap">
      ${chartToolbarHtml({ overlay: true })}
      <div id="chart-u" class="chart kline"></div>
    </div>
    <p class="footnote" id="fn-u"></p>
    <h3>${tm("detail.chartVolK")}</h3>
    <div class="chart-wrap">
      ${chartToolbarHtml({ overlay: true })}
      <div id="chart-v" class="chart kline"></div>
    </div>
    <p class="footnote" id="fn-v"></p>
    ${["cn_50etf_qvix", "cn_300etf_qvix"].includes(d.id) ? `
    <h3>${t("detail.chartMargin")}</h3>
    <p class="muted">${t("detail.chartMarginHint")}</p>
    <div class="chart-wrap">
      <div id="chart-margin" class="chart"></div>
    </div>
    <p class="footnote" id="fn-margin"></p>` : ""}
    </section>`;

  document.getElementById("back-home").onclick = () => { location.hash = "#/"; };
  document.querySelector(".chart-refresh")?.addEventListener("click", () => {
    startRefresh("market", d.id);
  });
  bindOverlaySelects();
  bindRangePills();
  loadSeries();
}

function bindRangePills() {
  document.querySelectorAll(".range-pills button").forEach((btn) => {
    btn.onclick = () => {
      selectedRange = btn.dataset.range;
      document.querySelectorAll(".range-pills button").forEach((b) => {
        b.classList.toggle("active", b.dataset.range === selectedRange);
      });
      loadSeries();
    };
  });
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
  if (existing) existing.dispose();
  const chart = echarts.init(el);
  charts.push(chart);
  return chart;
}

function renderCandles(chart, dates, ohlc, available, name) {
  /** OHLC 覆盖率够则画 K 线，否则退化为收盘折线。 */
  if (!chart) return;
  const th = chartTheme();
  if (available && ohlc) {
    const data = dates.map((_, i) => [
      ohlc.open?.[i], ohlc.close?.[i], ohlc.low?.[i], ohlc.high?.[i],
    ]);
    chart.setOption({
      backgroundColor: th.chartBg,
      tooltip: tooltipCommon(th),
      grid: chartGrid(),
      xAxis: { type: "category", data: dates, ...axisCommon(), splitLine: { show: false } },
      yAxis: { type: "value", scale: true, ...axisCommon() },
      series: [{
        name,
        type: "candlestick",
        data,
        itemStyle: { color: th.up, color0: th.down, borderColor: th.up, borderColor0: th.down },
      }],
    }, { notMerge: true });
    return;
  }
  chart.setOption({
    backgroundColor: th.chartBg,
    tooltip: tooltipCommon(th),
    grid: chartGrid(),
    xAxis: { type: "category", data: dates, ...axisCommon(), splitLine: { show: false } },
    yAxis: { type: "value", scale: true, ...axisCommon() },
    series: [{
      name,
      type: "line",
      data: ohlc?.close || [],
      showSymbol: false,
      lineStyle: { color: th.linePrimary, width: th.lineWidthPrimary },
      itemStyle: { color: th.linePrimary },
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
  chart.setOption({
    backgroundColor: th.chartBg,
    tooltip: tooltipCommon(th),
    legend: legendCommon(th, [t("detail.legendMargin"), t("detail.legendExcited")]),
    grid: { ...chartGrid(), top: 44 },
    xAxis: { type: "category", data: dates, ...axisCommon(), splitLine: { show: false } },
    yAxis: { type: "value", name: "%", scale: true, ...axisCommon() },
    series: [
      {
        name: t("detail.legendMargin"),
        type: "line",
        data: values,
        showSymbol: false,
        lineStyle: { color: th.linePrimary, width: th.lineWidthPrimary },
        itemStyle: { color: th.linePrimary },
      },
      {
        name: t("detail.legendExcited"),
        type: "line",
        data: dates.map(() => line),
        showSymbol: false,
        lineStyle: { color: th.lineSecondary, width: th.lineWidthSecondary, type: "dashed" },
        itemStyle: { color: th.lineSecondary },
      },
    ],
  }, { notMerge: true });
}

function paddedExtent(values, lo = 0.9, hi = 1.1) {
  const nums = (values || [])
    .filter((v) => v != null && Number.isFinite(Number(v)))
    .map(Number);
  if (!nums.length) return {};
  return { min: Math.min(...nums) * lo, max: Math.max(...nums) * hi };
}

async function loadSeries() {
  /** 拉当前 range 的序列并画主图、两张 K、融资 overlay。 */
  if (!detailCache) return;
  const qs = overlay ? `&overlays=${overlay}` : "";
  const s = await api(`/api/markets/${detailCache.id}/series?range=${selectedRange}${qs}`);
  disposeCharts();
  const main = ensureChart("chart-main");
  const uChart = ensureChart("chart-u");
  const vChart = ensureChart("chart-v");

  const th = chartTheme();
  const legendVol = tm("detail.legendVol");
  const legendRet = tm("detail.legendRet");
  const legendRv = t("detail.legendRv");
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
    tooltip: tooltipCommon(th),
    legend: legendCommon(th, [legendVol, legendRet, legendRv]),
    axisPointer: {
      link: [{ xAxisIndex: [0, 1] }],
      label: { backgroundColor: th.axis },
    },
    grid: [
      { top: 44, left: 52, right: 52, height: "56%" },
      { top: "73%", left: 52, right: 52, height: "20%" },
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
      { type: "value", name: "Vol", gridIndex: 0, ...axisCommon() },
      { type: "value", name: "%", gridIndex: 0, ...axisCommon() },
      { type: "value", name: "%", gridIndex: 1, ...axisCommon(), ...paddedExtent(s.realized_vol_pct) },
    ],
    series: [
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
        data: s.realized_vol_pct,
        showSymbol: false,
        lineStyle: { color: th.lineTertiary, width: th.lineWidthTertiary },
        itemStyle: { color: th.lineTertiary },
        areaStyle: { color: th.accentSoft },
        z: 1,
      },
    ],
  }, { notMerge: true });

  renderCandles(uChart, s.dates, s.underlying_ohlc, s.underlying_ohlc_available, tm("detail.chartUnderlyingK"));
  renderCandles(vChart, s.dates, s.vol_ohlc, s.vol_ohlc_available, tm("detail.chartVolK"));
  renderMarginChart(s);

  footnote("fn-main", s.source, s.as_of, false);
  footnote("fn-u", s.source, s.as_of, !s.underlying_ohlc_available);
  footnote("fn-v", s.source, s.as_of, !s.vol_ohlc_available);
  if (document.getElementById("fn-margin")) {
    footnote("fn-margin", s.margin_source || s.source, s.as_of, false);
  }

  const note = document.getElementById("divergence-note");
  if (note) {
    const code = overlay === "divergence" ? (detailCache.divergence?.code || "none") : "none";
    const msg = code !== "none" ? tm(`divergence.${code}`) : "";
    note.textContent = msg;
    note.style.display = msg ? "block" : "none";
  }
}

function render() {
  /** 按 hash 画首页、宏观表/详情或市场详情（不重新请求）。 */
  disposeCharts();
  renderHeader();
  const route = parseHash();
  if (route.view === "market") renderMarketDetail();
  else if (route.view === "macro") renderMacroTable(route.tab);
  else if (route.view === "macro-detail") renderMacroDetail();
  else renderHome();
}

function fmtMacroNum(v, unit) {
  if (v == null || Number.isNaN(Number(v))) return "—";
  const n = Number(v);
  if (unit === "thousands") return n.toFixed(0);
  if (unit === "index") return n.toFixed(1);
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

function renderMacroTable(tab) {
  const app = document.getElementById("app");
  if (!macroSummaryCache) {
    app.innerHTML = `<p class="muted">${t("macro.empty")}</p>`;
    return;
  }
  const group = (macroSummaryCache.groups || []).find((g) => g.id === tab);
  const rows = (group && group.indicators) || [];
  if (!rows.length) {
    app.innerHTML = `<p class="muted">${t("macro.empty")}</p>`;
    return;
  }
  const body = rows.map((row) => {
    const name = t(`macro.indicators.${row.id}`);
    const latest = row.missing ? "—" : fmtMacroNum(row.latest, row.unit);
    const prev = row.missing ? "—" : fmtMacroNum(row.previous, row.unit);
    return `<tr class="macro-row" data-id="${row.id}">
      <td>${name}</td>
      <td class="num">${latest}</td>
      <td class="num">${prev}</td>
      <td>${row.as_of || "—"}</td>
    </tr>`;
  }).join("");
  app.innerHTML = `
    <section class="macro-panel">
      <h2>${t(`tabs.${tab}`)}</h2>
      <table class="macro-table stats">
        <thead><tr>
          <th>${t("macro.colName")}</th>
          <th>${t("macro.colLatest")}</th>
          <th>${t("macro.colPrevious")}</th>
          <th>${t("macro.colAsOf")}</th>
        </tr></thead>
        <tbody>${body}</tbody>
      </table>
    </section>`;
  app.querySelectorAll(".macro-row").forEach((tr) => {
    tr.onclick = () => { location.hash = `#/macro/i/${tr.dataset.id}`; };
  });
}

function renderMacroDetail() {
  const app = document.getElementById("app");
  if (!macroDetailCache) {
    app.innerHTML = `<p class="muted">${t("macro.missing")}</p>
      <p><a href="#/macro/rates">${t("macro.back")}</a></p>`;
    return;
  }
  const d = macroDetailCache;
  const tab = d.tab || "rates";
  const name = t(`macro.indicators.${d.id}`);
  const latest = d.missing ? "—" : fmtMacroNum(d.latest, d.unit);
  const prev = d.missing ? "—" : fmtMacroNum(d.previous, d.unit);
  const rangeBtns = RANGES.map((r) => (
    `<button type="button" class="range-btn${r === macroSelectedRange ? " active" : ""}" data-range="${r}">${t(`range.${r}`)}</button>`
  )).join("");
  app.innerHTML = `
    <section class="macro-detail">
      <p><a href="#/macro/${tab}">← ${t("macro.back")}</a></p>
      <h2>${name}</h2>
      <div class="macro-kpis">
        <div><div class="muted">${t("macro.colLatest")}</div><div class="vol">${latest}</div></div>
        <div><div class="muted">${t("macro.colPrevious")}</div><div class="num">${prev}</div></div>
        <div><div class="muted">${t("macro.colAsOf")}</div><div>${d.as_of || "—"}</div></div>
      </div>
      <div class="range-bar">${rangeBtns}</div>
      <div id="macro-chart" class="chart" style="height:360px"></div>
      <p class="muted footnote">${t("detail.footnote", { source: d.source || "—", as_of: d.as_of || "—" })}</p>
    </section>`;
  app.querySelectorAll(".range-btn").forEach((btn) => {
    btn.onclick = () => {
      macroSelectedRange = btn.dataset.range;
      renderMacroDetail();
    };
  });
  if (d.missing || !d.dates || !d.dates.length) {
    document.getElementById("macro-chart").textContent = t("macro.missing");
    return;
  }
  const sliced = sliceMacroByRange(d.dates, d.values, macroSelectedRange);
  const chart = echarts.init(document.getElementById("macro-chart"));
  charts.push(chart);
  const theme = document.documentElement.getAttribute("data-theme") === "dark";
  chart.setOption({
    backgroundColor: "transparent",
    grid: { left: 48, right: 24, top: 24, bottom: 40 },
    tooltip: { trigger: "axis" },
    xAxis: {
      type: "category",
      data: sliced.dates,
      axisLabel: { color: theme ? "#9aa4b2" : "#5b6573" },
    },
    yAxis: {
      type: "value",
      scale: true,
      axisLabel: { color: theme ? "#9aa4b2" : "#5b6573" },
      splitLine: { lineStyle: { color: theme ? "#2a3340" : "#e8edf2" } },
    },
    series: [{
      type: "line",
      data: sliced.values,
      showSymbol: sliced.values.length < 40,
      lineStyle: { width: 2, color: "#1d4ed8" },
      itemStyle: { color: "#1d4ed8" },
    }],
  });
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
  document.getElementById("refresh-all-btn").title = t("refresh.all");
  document.getElementById("refresh-all-btn").onclick = () => startRefresh("all");
  document.getElementById("refresh-macro-btn").title = t("refresh.macro");
  document.getElementById("refresh-macro-btn").onclick = () => startMacroRefresh();
  renderHeader();
  document.getElementById("app").innerHTML = `
    <section class="group">
      <h2>${t("home.groupUs")}</h2>
      <div class="cards">${"<div class='skeleton-card'></div>".repeat(2)}</div>
    </section>
    <section class="group">
      <h2>${t("home.groupAsia")}</h2>
      <div class="cards">${"<div class='skeleton-card'></div>".repeat(5)}</div>
    </section>`;
  try {
    summaryCache = await api("/api/summary");
  } catch (err) {
    document.getElementById("regime-text").textContent = t("detail.errorMissing");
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
  if (route.view === "market") {
    try {
      if (!detailCache || detailCache.id !== route.id) {
        detailCache = await api(`/api/markets/${route.id}`);
      }
    } catch (err) {
      console.error(err);
      detailCache = null;
    }
  } else if (route.view === "macro") {
    detailCache = null;
    macroDetailCache = null;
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
    if (!macroSummaryCache) {
      try {
        macroSummaryCache = await api("/api/macro/summary");
      } catch (err) {
        console.error(err);
        macroSummaryCache = null;
      }
    }
    try {
      if (!macroDetailCache || macroDetailCache.id !== route.id) {
        macroDetailCache = await api(`/api/macro/indicators/${route.id}`);
      }
    } catch (err) {
      console.error(err);
      macroDetailCache = null;
    }
  } else {
    detailCache = null;
    macroDetailCache = null;
  }
  render();
}

window.addEventListener("hashchange", () => { routeTo(); });
window.addEventListener("resize", () => { charts.forEach((c) => c.resize()); });

init().catch((err) => {
  console.error(err);
  document.getElementById("regime-text").textContent = "Failed to load.";
});
