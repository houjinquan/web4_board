const LANGS = [
  { id: "zh-CN", label: "简体" },
  { id: "zh-TW", label: "繁體" },
  { id: "en", label: "EN" },
  { id: "ja", label: "日本語" },
  { id: "ko", label: "한국어" },
];
const RANGES = ["1M", "3M", "6M", "1Y", "3Y", "5Y", "10Y"];
const STAT_WINDOWS = ["10Y", "5Y", "3Y", "1Y", "6M", "3M", "1M"];
const GRID = "#EFEAE2";
const ACCENT = "#C46B3A";
const MUTED_LINE = "#A89F92";
const UP = "#2F6B3A";
const DOWN = "#A33B2B";

let i18n = {};
let lang = "zh-CN";
let summaryCache = null;
let detailCache = null;
let selectedRange = "3M";
let overlay = "";
let charts = [];

function detectLang() {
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
  let text = lookup(i18n, key);
  if (text === undefined) text = key;
  return String(text).replace(/\{(\w+)\}/g, (_, name) => (
    params[name] !== undefined && params[name] !== null ? String(params[name]) : ""
  ));
}

async function loadI18n(id) {
  const res = await fetch(`/i18n/${id}.json`, { cache: "no-store" });
  if (!res.ok) throw new Error(`i18n ${id} ${res.status}`);
  i18n = await res.json();
  lang = id;
  document.documentElement.lang = id;
  document.title = t("meta.title");
}

async function api(path) {
  const res = await fetch(path, { credentials: "include", cache: "no-store" });
  if (!res.ok) throw new Error(`${path} -> ${res.status}`);
  return res.json();
}

function parseHash() {
  const raw = (location.hash || "#/").replace(/^#/, "");
  const parts = raw.split("/").filter(Boolean);
  if (parts[0] === "m" && parts[1]) return { view: "market", id: parts[1] };
  return { view: "home" };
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

function axisCommon() {
  return {
    axisLine: { lineStyle: { color: MUTED_LINE } },
    axisLabel: { color: "#8A7F72" },
    splitLine: { lineStyle: { color: GRID, width: 1 } },
  };
}

function renderLangSwitch() {
  const root = document.getElementById("lang-switch");
  root.innerHTML = LANGS.map((item) => (
    `<button type="button" data-lang="${item.id}" class="${item.id === lang ? "active" : ""}">${item.label}</button>`
  )).join("");
  root.querySelectorAll("button").forEach((btn) => {
    btn.onclick = () => setLang(btn.dataset.lang);
  });
}

function renderHeader() {
  document.getElementById("site-title").textContent = t("meta.title");
  document.getElementById("disclaimer").textContent = t("detail.disclaimer");
  renderLangSwitch();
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
  document.getElementById("cache-time").textContent = t("home.cacheGenerated", {
    time: summaryCache.generated_at_bj || "—",
  });
}

function renderHome() {
  const app = document.getElementById("app");
  const markets = summaryCache?.markets || [];
  const us = markets.filter((m) => m.job_group === "us");
  const asia = markets.filter((m) => m.job_group !== "us");
  const card = (m) => `
    <a class="card${m.stale ? " stale" : ""}" href="#/m/${m.id}">
      <h3>${t(`markets.${m.id}`)}</h3>
      <div class="vol">${fmtNum(m.vol_last)}</div>
      <div class="meta">${t("home.percentile")} ${fmtNum(m.vol_percentile, 1)}%</div>
      <div class="meta">${t("home.asOf")} ${m.as_of || "—"}</div>
    </a>`;
  app.innerHTML = `
    <section class="group">
      <h2>${t("home.groupUs")}</h2>
      <div class="cards">${us.map(card).join("")}</div>
    </section>
    <section class="group">
      <h2>${t("home.groupAsia")}</h2>
      <div class="cards">${asia.map(card).join("")}</div>
    </section>`;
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
        <th>${t("detail.colRet")}</th>
      </tr></thead>
      <tbody>${rows}</tbody>
    </table>`;
}

function rangePillsHtml() {
  return `<div class="range-pills">${RANGES.map((r) => (
    `<button type="button" data-range="${r}" class="${r === selectedRange ? "active" : ""}">${t(`range.${r}`)}</button>`
  )).join("")}</div>`;
}

function renderMarketDetail() {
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
  const status = `${t(`marketRegime.vol_zone.${zone}`)} ${t(`marketRegime.vol_5d.${vol5d}`)}`;
  app.innerHTML = `
    <button class="back" id="back-home">${t("nav.back")}</button>
    <h2>${t(`markets.${d.id}`)}</h2>
    <p class="regime">${status}</p>
    <div class="hero">
      <div>
        <div class="big">${fmtNum(d.vol_last)}</div>
        <div class="muted">${t("detail.currentVol")}</div>
      </div>
      <div class="gauge" style="--p:${pct == null ? 0 : pct}"><span>${fmtNum(pct, 1)}%</span></div>
      <div class="muted">${t("detail.percentile10y")}<br/>${t("detail.percentileHint")}</div>
    </div>
    <div class="kpis">
      <div class="kpi">
        <div class="label">${t("detail.change5d")}</div>
        <div class="value ${signedClass(d.vol_change_5d)}">${d.vol_change_5d == null ? "—" : `${d.vol_change_5d >= 0 ? "+" : ""}${fmtNum(d.vol_change_5d)}`}</div>
        <div class="muted">${t("detail.change5dHint")}</div>
      </div>
      <div class="kpi">
        <div class="label">${t("detail.return1m")}</div>
        <div class="value ${signedClass(d.underlying_return_1m)}">${fmtPct(d.underlying_return_1m)}</div>
        <div class="muted">${t("detail.return1mHint")}</div>
      </div>
    </div>
    ${renderStatsTable(d.stats_by_window)}
    <div class="controls">
      <label>${t("detail.overlayLabel")}
        <select id="overlay-select">
          <option value="">${t("detail.overlayNone")}</option>
          <option value="divergence">${t("detail.overlayDiv")}</option>
        </select>
      </label>
    </div>
    <p id="divergence-note" class="divergence-note"></p>
    <h3>${t("detail.chartMain")}</h3>
    <p class="muted">${t("detail.chartMainHint")}</p>
    <div class="chart-wrap">${rangePillsHtml()}<div id="chart-main" class="chart"></div></div>
    <p class="footnote" id="fn-main"></p>
    <h3>${t("detail.chartRv")}</h3>
    <div class="chart-wrap"><div id="chart-sub" class="chart sub"></div></div>
    <p class="footnote" id="fn-sub"></p>
    <h3>${t("detail.chartUnderlyingK")}</h3>
    <div class="chart-wrap"><div id="chart-u" class="chart kline"></div></div>
    <p class="footnote" id="fn-u"></p>
    <h3>${t("detail.chartVolK")}</h3>
    <div class="chart-wrap"><div id="chart-v" class="chart kline"></div></div>
    <p class="footnote" id="fn-v"></p>`;

  document.getElementById("back-home").onclick = () => { location.hash = "#/"; };
  const sel = document.getElementById("overlay-select");
  sel.value = overlay;
  sel.onchange = () => {
    overlay = sel.value;
    loadSeries();
  };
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
  if (!chart) return;
  if (available && ohlc) {
    const data = dates.map((_, i) => [
      ohlc.open?.[i], ohlc.close?.[i], ohlc.low?.[i], ohlc.high?.[i],
    ]);
    chart.setOption({
      backgroundColor: "transparent",
      tooltip: { trigger: "axis" },
      grid: { top: 24, left: 48, right: 24, bottom: 28 },
      xAxis: { type: "category", data: dates, ...axisCommon(), splitLine: { show: false } },
      yAxis: { type: "value", scale: true, ...axisCommon() },
      series: [{
        name,
        type: "candlestick",
        data,
        itemStyle: { color: UP, color0: DOWN, borderColor: UP, borderColor0: DOWN },
      }],
    }, { notMerge: true });
    return;
  }
  chart.setOption({
    backgroundColor: "transparent",
    tooltip: { trigger: "axis" },
    grid: { top: 24, left: 48, right: 24, bottom: 28 },
    xAxis: { type: "category", data: dates, ...axisCommon(), splitLine: { show: false } },
    yAxis: { type: "value", scale: true, ...axisCommon() },
    series: [{
      name,
      type: "line",
      data: ohlc?.close || [],
      showSymbol: false,
      lineStyle: { color: ACCENT, width: 1.8 },
      itemStyle: { color: ACCENT },
    }],
  }, { notMerge: true });
}

async function loadSeries() {
  if (!detailCache) return;
  const qs = overlay ? `&overlays=${overlay}` : "";
  const s = await api(`/api/markets/${detailCache.id}/series?range=${selectedRange}${qs}`);
  disposeCharts();
  const main = ensureChart("chart-main");
  const sub = ensureChart("chart-sub");
  const uChart = ensureChart("chart-u");
  const vChart = ensureChart("chart-v");

  const divSeries = (s.divergence_markers || []).length
    ? [{
        name: t("detail.overlayDiv"),
        type: "scatter",
        yAxisIndex: 0,
        data: s.divergence_markers.map((m) => {
          const idx = s.dates.indexOf(m.date);
          return idx >= 0 ? [idx, s.vol[idx]] : null;
        }).filter(Boolean),
        symbolSize: 10,
        itemStyle: { color: "#C46B3A" },
      }]
    : [];

  main?.setOption({
    backgroundColor: "transparent",
    tooltip: { trigger: "axis" },
    legend: { data: [t("detail.legendVol"), t("detail.legendRet")], textStyle: { color: "#8A7F72" }, top: 0 },
    grid: { top: 36, left: 48, right: 48, bottom: 28 },
    xAxis: { type: "category", data: s.dates, ...axisCommon(), splitLine: { show: false } },
    yAxis: [
      { type: "value", name: "Vol", ...axisCommon() },
      { type: "value", name: "%", ...axisCommon() },
    ],
    series: [
      {
        name: t("detail.legendVol"),
        type: "line",
        data: s.vol,
        yAxisIndex: 0,
        showSymbol: false,
        lineStyle: { color: ACCENT, width: 2 },
        itemStyle: { color: ACCENT },
      },
      {
        name: t("detail.legendRet"),
        type: "line",
        data: s.underlying_return_pct,
        yAxisIndex: 1,
        showSymbol: false,
        lineStyle: { color: MUTED_LINE, width: 1.6 },
        itemStyle: { color: MUTED_LINE },
      },
      ...divSeries,
    ],
  }, { notMerge: true });

  sub?.setOption({
    backgroundColor: "transparent",
    tooltip: { trigger: "axis" },
    legend: { data: [t("detail.legendRv")], textStyle: { color: "#8A7F72" } },
    grid: { top: 28, left: 48, right: 24, bottom: 28 },
    xAxis: { type: "category", data: s.dates, ...axisCommon(), splitLine: { show: false } },
    yAxis: { type: "value", name: "%", ...axisCommon() },
    series: [{
      name: t("detail.legendRv"),
      type: "line",
      data: s.realized_vol_pct,
      showSymbol: false,
      lineStyle: { color: ACCENT, width: 1.6 },
      areaStyle: { color: "rgba(196,107,58,0.12)" },
    }],
  }, { notMerge: true });

  renderCandles(uChart, s.dates, s.underlying_ohlc, s.underlying_ohlc_available, t("detail.chartUnderlyingK"));
  renderCandles(vChart, s.dates, s.vol_ohlc, s.vol_ohlc_available, t("detail.chartVolK"));

  footnote("fn-main", s.source, s.as_of, false);
  footnote("fn-sub", s.source, s.as_of, false);
  footnote("fn-u", s.source, s.as_of, !s.underlying_ohlc_available);
  footnote("fn-v", s.source, s.as_of, !s.vol_ohlc_available);

  const note = document.getElementById("divergence-note");
  if (note) {
    const code = overlay === "divergence" ? (detailCache.divergence?.code || "none") : "none";
    const msg = code !== "none" ? t(`divergence.${code}`) : "";
    note.textContent = msg;
    note.style.display = msg ? "block" : "none";
  }
}

function render() {
  disposeCharts();
  renderHeader();
  const route = parseHash();
  if (route.view === "market") renderMarketDetail();
  else renderHome();
}

async function setLang(id) {
  if (id === lang) return;
  await loadI18n(id);
  localStorage.setItem("web4_board_lang", id);
  render();
}

async function init() {
  lang = detectLang();
  await loadI18n(lang);
  try {
    summaryCache = await api("/api/summary");
  } catch (err) {
    document.getElementById("regime-text").textContent = t("detail.errorMissing");
    console.error(err);
    renderHeader();
    return;
  }
  await routeTo();
}

async function routeTo() {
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
  } else {
    detailCache = null;
  }
  render();
}

window.addEventListener("hashchange", () => { routeTo(); });
window.addEventListener("resize", () => { charts.forEach((c) => c.resize()); });

init().catch((err) => {
  console.error(err);
  document.getElementById("regime-text").textContent = "Failed to load.";
});
