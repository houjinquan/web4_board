/** Data Board home: index left, options top-right, macro bottom-right. */
import { api, t, fmtNum, signedClass, parseHash, marketPair, marketShortName } from "./core.js";
import { HOME_MARKET_IDS, HOME_OPTION_TICKERS, appState } from "./state.js";

const NARRATIVE_BULL = new Set(["bottom", "short_slaughter", "up_stable"]);
const NARRATIVE_BEAR = new Set(["top", "coil_build", "dull_knife"]);

function esc(value) {
  const el = document.createElement("span");
  el.textContent = value ?? "";
  return el.innerHTML;
}

function signedDeltaText(chg, pct) {
  if (chg == null || Number.isNaN(Number(chg))) return "—";
  const chgPart = `${Number(chg) >= 0 ? "+" : ""}${fmtNum(chg)}`;
  if (pct == null || Number.isNaN(Number(pct))) return chgPart;
  const pctPart = `${Number(pct) >= 0 ? "+" : ""}${fmtNum(pct)}%`;
  return `${chgPart} (${pctPart})`;
}

function dayChange(latest, previous) {
  if (latest == null || previous == null) return { chg: null, pct: null };
  const a = Number(latest);
  const b = Number(previous);
  if (Number.isNaN(a) || Number.isNaN(b)) return { chg: null, pct: null };
  const chg = a - b;
  const pct = b === 0 ? null : (a / b - 1) * 100;
  return { chg, pct };
}

function narrativeClass(code) {
  if (NARRATIVE_BULL.has(code)) return "pos";
  if (NARRATIVE_BEAR.has(code)) return "neg";
  return "pill-narrative-neutral";
}

function emptyOasSnap(ticker) {
  return {
    ticker,
    as_of: null,
    price: null,
    price_change_1d: null,
    price_change_1d_pct: null,
    atm_iv: null,
    iv_change_1d_pp: null,
    iv_change_1d_pct: null,
    max_pain: null,
  };
}

export function indexCardHtml(market) {
  const id = market.id;
  const pair = marketPair(id);
  const nameKey = `marketNames.${id}.underlying`;
  const name = pair.underlying === nameKey ? (marketShortName(id) || market.display_name || id) : pair.underlying;
  const volKey = `marketNames.${id}.vol`;
  const volName = pair.vol === volKey ? "Vol" : pair.vol;
  const code = market.narrative || "none";
  const narrativeKey = `p_v_link.narrative.${code}`;
  const narrativeHit = t(narrativeKey);
  const narrativeText = narrativeHit === narrativeKey ? t("p_v_link.narrative.none") : narrativeHit;
  const narrativeLine = (code === "none" || !market.narrative)
    ? t("p_v_link.pcl.dayNone")
    : t("p_v_link.pcl.day", { narrative: narrativeText });
  const undPrice = market.underlying_last;
  const volPrice = market.vol_last;
  const undDelta = signedDeltaText(market.underlying_change_1d, market.underlying_change_1d_pct);
  const volDelta = signedDeltaText(market.vol_change_1d, market.vol_change_1d_pct);
  return `
    <a class="trend-pill home-card pill-stack index-card" href="#/m/${encodeURIComponent(id)}" data-market="${esc(id)}">
      <span class="pill-head">
        <span class="pill-name">${esc(name)}</span>
        <span class="pill-date">${esc(market.as_of || "—")}</span>
      </span>
      <span class="pill-narrative ${narrativeClass(code)}">${esc(narrativeLine)}</span>
      <span class="pill-row">
        <span class="pill-price">${undPrice == null ? "—" : esc(fmtNum(undPrice))}</span>
        <span class="pill-change ${signedClass(market.underlying_change_1d)}">${esc(undDelta)}</span>
      </span>
      <span class="pill-row">
        <span class="pill-vol-label">${esc(volName)}</span>
        <span class="pill-price">${volPrice == null ? "—" : esc(fmtNum(volPrice))}</span>
        <span class="pill-change ${signedClass(market.vol_change_1d)}">${esc(volDelta)}</span>
      </span>
    </a>`;
}

export function optionCardHtml(snap) {
  const ticker = snap?.ticker || "—";
  const price = snap?.price;
  const atmIv = snap?.atm_iv;
  const maxPain = snap?.max_pain;
  const ivText = atmIv == null || Number.isNaN(Number(atmIv))
    ? "—"
    : `${(Number(atmIv) * 100).toFixed(1)}%`;
  const priceDelta = signedDeltaText(snap?.price_change_1d, snap?.price_change_1d_pct);
  const ivDelta = signedDeltaText(snap?.iv_change_1d_pp, snap?.iv_change_1d_pct);
  const maxPainLabel = t("options.oasSeries.max_pain");
  return `
    <a class="trend-pill home-card pill-stack option-card" href="#/options/${encodeURIComponent(ticker)}" data-option="${esc(ticker)}">
      <span class="pill-head">
        <span class="pill-name">${esc(ticker)}</span>
        <span class="pill-date">${esc(snap?.as_of || "—")}</span>
      </span>
      <span class="pill-row">
        <span class="pill-price">${price == null ? "—" : esc(fmtNum(price))}</span>
        <span class="pill-change ${signedClass(snap?.price_change_1d)}">${esc(priceDelta)}</span>
      </span>
      <span class="pill-row">
        <span class="pill-vol-label">IV</span>
        <span class="pill-price">${esc(ivText)}</span>
        <span class="pill-change ${signedClass(snap?.iv_change_1d_pp)}">${esc(ivDelta)}</span>
      </span>
      <span class="pill-row">
        <span class="pill-vol-label">${esc(maxPainLabel)}</span>
        <span class="pill-price">${maxPain == null ? "—" : esc(fmtNum(maxPain))}</span>
      </span>
    </a>`;
}

export function macroCardHtml({ title, href, latest, previous, asOf }) {
  const delta = latest == null || previous == null ? null : Number(latest) - Number(previous);
  const latestText = latest == null || Number.isNaN(Number(latest)) ? "—" : fmtNum(latest);
  const chgText = delta == null || Number.isNaN(delta)
    ? "—"
    : `${delta >= 0 ? "+" : ""}${fmtNum(delta)}`;
  return `
    <a class="trend-pill home-card pill-stack macro-card" href="${href}">
      <span class="pill-head">
        <span class="pill-name">${esc(title)}</span>
        <span class="pill-date">${esc(asOf || "—")}</span>
      </span>
      <span class="pill-row">
        <span class="pill-price">${esc(latestText)}</span>
        <span class="pill-change ${signedClass(delta)}">${esc(chgText)}</span>
      </span>
    </a>`;
}

export async function loadOasSnap(ticker) {
  try {
    const payload = await api(`/api/options/${encodeURIComponent(ticker)}/oas-history`);
    if (!payload || payload.missing || !(payload.dates || []).length) {
      return emptyOasSnap(ticker);
    }
    const i = payload.dates.length - 1;
    const cols = payload.columns || {};
    const price = cols.price?.[i] ?? null;
    const prevPrice = i > 0 ? (cols.price?.[i - 1] ?? null) : null;
    const atmIv = cols.atm_iv?.[i] ?? null;
    const prevIv = i > 0 ? (cols.atm_iv?.[i - 1] ?? null) : null;
    const priceMove = dayChange(price, prevPrice);
    let iv_change_1d_pp = null;
    let iv_change_1d_pct = null;
    if (atmIv != null && prevIv != null && !Number.isNaN(Number(atmIv)) && !Number.isNaN(Number(prevIv))) {
      iv_change_1d_pp = (Number(atmIv) - Number(prevIv)) * 100;
      iv_change_1d_pct = Number(prevIv) === 0
        ? null
        : ((Number(atmIv) / Number(prevIv)) - 1) * 100;
    }
    return {
      ticker,
      as_of: payload.as_of || payload.dates[i],
      price,
      price_change_1d: priceMove.chg,
      price_change_1d_pct: priceMove.pct,
      atm_iv: atmIv,
      iv_change_1d_pp,
      iv_change_1d_pct,
      max_pain: cols.max_pain?.[i] ?? null,
    };
  } catch {
    return emptyOasSnap(ticker);
  }
}

export function findMacroPoint(summary, { seriesId, familyId, tab }) {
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
      id, display_name: id, as_of: null, vol_last: null, vol_change_1d: null, vol_change_1d_pct: null,
      underlying_last: null, underlying_change_1d: null, underlying_change_1d_pct: null,
      narrative: null,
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
          <a class="section-link" href="#/m">${esc(t("home.viewAllMarkets"))}</a>
        </div>
        <div class="trend-pills home-cards home-cards-index">${indexCards}</div>
      </div>
      <div class="home-grid-right">
        <div>
          <div class="section-heading">
            <h2>${esc(t("home.optionsHeading"))}</h2>
            <a class="section-link" href="#/options">${esc(t("home.viewAllOptions"))}</a>
          </div>
          <div class="trend-pills home-cards home-cards-options" id="home-options-cards">
            ${HOME_OPTION_TICKERS.map((ticker) => optionCardHtml({ ticker })).join("")}
          </div>
        </div>
        <div>
          <div class="section-heading">
            <h2>${esc(t("home.macroHeading"))}</h2>
            <a class="section-link" href="#/macro">${esc(t("home.viewAllMacro"))}</a>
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
