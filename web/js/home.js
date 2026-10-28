/** Data Board home: coffee-style hero + four index–vol summary cards. */
import { api, t, fmtNum, signedClass, parseHash } from "./core.js";
import { DEFAULT_MARKET_ID, HOME_MARKET_IDS, appState } from "./state.js";

function esc(value) {
  const el = document.createElement("span");
  el.textContent = value ?? "";
  return el.innerHTML;
}

function cardHtml(market) {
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

export async function renderHome() {
  const app = document.getElementById("app");
  if (!app) return;
  const summary = appState.summaryCache;
  const byId = new Map((summary?.markets || []).map((m) => [m.id, m]));
  const cards = HOME_MARKET_IDS.map((id) => {
    const hit = byId.get(id);
    if (hit) return cardHtml(hit);
    return cardHtml({ id, display_name: id, as_of: null, vol_last: null, vol_change_5d: null, vol_percentile: null });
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
    <section class="home-content">
      <div class="section-heading">
        <h2>${esc(t("home.marketsHeading"))}</h2>
        <a class="section-link" href="#/m/${DEFAULT_MARKET_ID}">${esc(t("home.viewAllMarkets"))}</a>
      </div>
      <div class="trend-pills home-cards">${cards}</div>
    </section>`;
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
