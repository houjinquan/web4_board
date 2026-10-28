/** Data Board home: index left, options top-right, macro bottom-right. */
import { api, t, fmtNum, signedClass, parseHash } from "./core.js";
import { fmtChartValue } from "./charts.js";
import {
  DEFAULT_MARKET_ID, DEFAULT_OPTION_TICKER, HOME_MARKET_IDS, HOME_OPTION_TICKERS, appState,
} from "./state.js";

function esc(value) {
  const el = document.createElement("span");
  el.textContent = value ?? "";
  return el.innerHTML;
}

function indexCardHtml(market) {
  const id = market.id;
  const translated = t(`markets.${id}`);
  const name = translated === `markets.${id}` ? (market.display_name || id) : translated;
  const vol = market.vol_last;
  const chg = market.vol_change_5d;
  const pct = market.vol_percentile;
  const chgText = chg == null || Number.isNaN(Number(chg))
    ? "—"
    : `${Number(chg) >= 0 ? "+" : ""}${fmtNum(chg)}`;
  return `
    <a class="trend-pill home-card" href="#/m/${encodeURIComponent(id)}" data-market="${esc(id)}">
      <span class="pill-name">${esc(name)}</span>
      <span class="pill-date">${esc(market.as_of || "—")}</span>
      <span class="pill-price">${vol == null ? "—" : esc(fmtNum(vol))}</span>
      <span class="pill-change ${signedClass(chg)}">${esc(chgText)}</span>
      <span class="pill-pct">${pct == null ? "—" : esc(`${fmtNum(pct)}%`)}</span>
    </a>`;
}

function optionCardHtml(snap) {
  const ticker = snap?.ticker || "—";
  const price = snap?.price;
  const atmIv = snap?.atm_iv;
  const gex = snap?.gex;
  const ivText = atmIv == null || Number.isNaN(Number(atmIv))
    ? "—"
    : `${(Number(atmIv) * 100).toFixed(1)}%`;
  const gexText = gex == null || Number.isNaN(Number(gex)) ? "—" : fmtChartValue(gex);
  return `
    <a class="trend-pill home-card" href="#/options/${encodeURIComponent(ticker)}" data-option="${esc(ticker)}">
      <span class="pill-name">${esc(ticker)}</span>
      <span class="pill-date">${esc(snap?.as_of || "—")}</span>
      <span class="pill-price">${price == null ? "—" : esc(fmtNum(price))}</span>
      <span class="pill-change">IV ${esc(ivText)}</span>
      <span class="pill-pct">GEX ${esc(gexText)}</span>
    </a>`;
}

function macroCardHtml({ title, href, latest, previous, asOf }) {
  const delta = latest == null || previous == null ? null : Number(latest) - Number(previous);
  const latestText = latest == null || Number.isNaN(Number(latest)) ? "—" : fmtNum(latest);
  const chgText = delta == null || Number.isNaN(delta)
    ? "—"
    : `${delta >= 0 ? "+" : ""}${fmtNum(delta)}`;
  return `
    <a class="trend-pill home-card" href="${href}">
      <span class="pill-name">${esc(title)}</span>
      <span class="pill-date">${esc(asOf || "—")}</span>
      <span class="pill-price">${esc(latestText)}</span>
      <span class="pill-change ${signedClass(delta)}">${esc(chgText)}</span>
    </a>`;
}

async function loadOasSnap(ticker) {
  try {
    const payload = await api(`/api/options/${encodeURIComponent(ticker)}/oas-history`);
    if (!payload || payload.missing || !(payload.dates || []).length) {
      return { ticker, as_of: null, price: null, atm_iv: null, gex: null };
    }
    const i = payload.dates.length - 1;
    const cols = payload.columns || {};
    return {
      ticker,
      as_of: payload.as_of || payload.dates[i],
      price: cols.price?.[i] ?? null,
      atm_iv: cols.atm_iv?.[i] ?? null,
      gex: cols.gex_assumed?.[i] ?? null,
    };
  } catch {
    return { ticker, as_of: null, price: null, atm_iv: null, gex: null };
  }
}

function findMacroPoint(summary, { seriesId, familyId, tab }) {
  const groups = summary?.groups || [];
  for (const group of groups) {
    if (tab && group.id !== tab) continue;
    for (const row of group.summary_rows || []) {
      if ((row.series_id || row.id) === seriesId) {
        return { ...row, tab: group.id };
      }
    }
    for (const fam of group.families || []) {
      if (familyId && fam.id === familyId) return { ...fam, tab: group.id, series_id: fam.primary_series_id };
      if (seriesId && fam.primary_series_id === seriesId) {
        return { ...fam, tab: group.id, series_id: fam.primary_series_id };
      }
    }
  }
  return null;
}

function macroCardsHtml(summary) {
  const spread = findMacroPoint(summary, { seriesId: "us_10y2y", tab: "rates" });
  const cpi = findMacroPoint(summary, { seriesId: "cpi_yoy", familyId: "cpi", tab: "inflation" });
  const labor = findMacroPoint(summary, { seriesId: "nfp_change", familyId: "labor", tab: "labor" });
  return [
    macroCardHtml({
      title: t("home.macroSpread"),
      href: "#/macro/rates",
      latest: spread?.latest,
      previous: spread?.previous,
      asOf: spread?.as_of,
    }),
    macroCardHtml({
      title: t("home.macroInflation"),
      href: "#/macro/inflation",
      latest: cpi?.latest,
      previous: cpi?.previous,
      asOf: cpi?.as_of,
    }),
    macroCardHtml({
      title: t("home.macroLabor"),
      href: "#/macro/labor",
      latest: labor?.latest,
      previous: labor?.previous,
      asOf: labor?.as_of,
    }),
  ].join("");
}

export async function renderHome() {
  const app = document.getElementById("app");
  if (!app) return;
  const summary = appState.summaryCache;
  const byId = new Map((summary?.markets || []).map((m) => [m.id, m]));
  const indexCards = HOME_MARKET_IDS.map((id) => {
    const hit = byId.get(id);
    if (hit) return indexCardHtml(hit);
    return indexCardHtml({
      id, display_name: id, as_of: null, vol_last: null, vol_change_5d: null, vol_percentile: null,
    });
  }).join("");
  const regime = summary?.regime_text
    ? `<p class="home-regime">${esc(summary.regime_text)}</p>`
    : "";

  app.innerHTML = `
    <section class="hero home-hero">
      <div class="eyebrow">${esc(t("home.eyebrow"))}</div>
      <h1>${esc(t("home.headlineLine1"))}<br>${esc(t("home.headlineLine2"))}</h1>
      <p class="hero-copy">${esc(t("home.tagline"))}</p>
      ${regime}
    </section>
    <section class="home-content home-grid">
      <div class="home-grid-left">
        <div class="section-heading">
          <h2>${esc(t("home.marketsHeading"))}</h2>
          <a class="section-link" href="#/m/${DEFAULT_MARKET_ID}">${esc(t("home.viewAllMarkets"))}</a>
        </div>
        <div class="trend-pills home-cards home-cards-index">${indexCards}</div>
      </div>
      <div class="home-grid-right">
        <div>
          <div class="section-heading">
            <h2>${esc(t("home.optionsHeading"))}</h2>
            <a class="section-link" href="#/options/${DEFAULT_OPTION_TICKER}">${esc(t("home.viewAllOptions"))}</a>
          </div>
          <div class="trend-pills home-cards home-cards-options" id="home-options-cards">
            ${HOME_OPTION_TICKERS.map((ticker) => optionCardHtml({ ticker })).join("")}
          </div>
        </div>
        <div>
          <div class="section-heading">
            <h2>${esc(t("home.macroHeading"))}</h2>
            <a class="section-link" href="#/macro/rates">${esc(t("home.viewAllMacro"))}</a>
          </div>
          <div class="trend-pills home-cards home-cards-macro" id="home-macro-cards">
            ${macroCardsHtml(appState.macroSummaryCache)}
          </div>
        </div>
      </div>
    </section>`;

  const [optionSnaps, macroSummary] = await Promise.all([
    Promise.all(HOME_OPTION_TICKERS.map((ticker) => loadOasSnap(ticker))),
    appState.macroSummaryCache
      ? Promise.resolve(appState.macroSummaryCache)
      : api("/api/macro/summary").then((data) => {
        appState.macroSummaryCache = data;
        return data;
      }).catch(() => null),
  ]);
  if (parseHash().view !== "home") return;
  const optRoot = document.getElementById("home-options-cards");
  if (optRoot) optRoot.innerHTML = optionSnaps.map((snap) => optionCardHtml(snap)).join("");
  const macroRoot = document.getElementById("home-macro-cards");
  if (macroRoot) macroRoot.innerHTML = macroCardsHtml(macroSummary);
}

export function ensureHomeSummary() {
  const route = parseHash();
  if (route.view !== "home") return Promise.resolve();
  if (appState.summaryCache) return Promise.resolve(appState.summaryCache);
  return api("/api/summary").then((data) => {
    appState.summaryCache = data;
    return data;
  });
}
