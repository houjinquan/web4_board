/** Data Board home: index left, options top-right, macro bottom-right. */
import { api, t, fmtNum, signedClass, parseHash, marketPair, marketShortName, isAdmin } from "./core.js";
import { expectedAsOf, isAsOfLagging } from "./expectedAsOf.js";
import {
  HOME_MARKET_IDS, HOME_OPTION_TICKERS, ADMIN_HIGHLIGHT_MARKETS, DATA_GAP_MARKETS, appState,
} from "./state.js";

const NARRATIVE_BULL = new Set(["bottom", "short_slaughter", "up_stable"]);
const NARRATIVE_BEAR = new Set(["top", "coil_build", "dull_knife"]);

function esc(value) {
  const el = document.createElement("span");
  el.textContent = value ?? "";
  return el.innerHTML;
}

function signedDeltaText(chg, pct, digits = 2) {
  if (chg == null || Number.isNaN(Number(chg))) return "—";
  const chgPart = `${Number(chg) >= 0 ? "+" : ""}${fmtNum(chg, digits)}`;
  if (pct == null || Number.isNaN(Number(pct))) return chgPart;
  const pctPart = `${Number(pct) >= 0 ? "+" : ""}${fmtNum(pct, digits)}%`;
  return `${chgPart} (${pctPart})`;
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
  const name = pair.underlying || marketShortName(id) || market.display_name || id;
  const volName = pair.vol || "Vol";
  const code = market.narrative || "none";
  const narrativeKey = `p_v_link.narrative.${code}`;
  const narrativeHit = t(narrativeKey);
  const narrativeText = narrativeHit === narrativeKey ? t("p_v_link.narrative.none") : narrativeHit;
  const isNone = code === "none" || !market.narrative;
  const prevCode = market.narrative_prev;
  const hasPrev = Boolean(prevCode) && prevCode !== "none";
  let narrativeHtml;
  if (isNone && hasPrev) {
    const prevKey = `p_v_link.narrative.${prevCode}`;
    const prevHit = t(prevKey);
    const prevText = prevHit === prevKey ? String(prevCode) : prevHit;
    narrativeHtml = `<span class="pill-narrative pill-narrative-neutral">${esc(t("p_v_link.pcl.dayNone"))}<span class="${narrativeClass(prevCode)}">${esc(t("p_v_link.pcl.dayNonePrev", { prev: prevText }))}</span></span>`;
  } else {
    const narrativeLine = isNone
      ? t("p_v_link.pcl.dayNone")
      : t("p_v_link.pcl.day", { narrative: narrativeText });
    narrativeHtml = `<span class="pill-narrative ${narrativeClass(code)}">${esc(narrativeLine)}</span>`;
  }
  const undPrice = market.underlying_last;
  const volPrice = market.vol_last;
  const undDelta = signedDeltaText(market.underlying_change_1d, market.underlying_change_1d_pct);
  const volDelta = signedDeltaText(market.vol_change_1d, market.vol_change_1d_pct, 1);
  const admin = isAdmin();
  const highlight = admin && ADMIN_HIGHLIGHT_MARKETS.has(id);
  const dataGap = admin && DATA_GAP_MARKETS.has(id);
  const expected = expectedAsOf(market);
  const dateLag = admin && isAsOfLagging(market.as_of, expected);
  const classNames = [
    "trend-pill",
    "home-card",
    "pill-stack",
    "index-card",
    highlight ? "pill-admin-highlight" : "",
    dataGap ? "pill-data-gap" : "",
  ].filter(Boolean).join(" ");
  let nameHtml = esc(name);
  if (dataGap) {
    nameHtml += `<span class="pill-data-gap-mark">${esc(t("pill.dataGapSuffix"))}</span>`;
  }
  if (dateLag) {
    nameHtml += `<span class="pill-date-lag-mark">${esc(t("pill.dateLagSuffix"))}</span>`;
  }
  const lagTitle = dateLag
    ? t("pill.dateLagTitle", { actual: market.as_of || "—", expected })
    : "";
  const lagTitleAttr = lagTitle
    ? ` title="${esc(lagTitle).replace(/"/g, "&quot;")}"`
    : "";
  const dateClass = dateLag ? "pill-date pill-date-stale" : "pill-date";
  return `
    <a class="${classNames}" href="#/m/${encodeURIComponent(id)}" data-market="${esc(id)}"${lagTitleAttr}>
      <span class="pill-head">
        <span class="pill-name">${nameHtml}</span>
        <span class="${dateClass}">${esc(market.as_of || "—")}</span>
      </span>
      ${narrativeHtml}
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

/**
 * `change` / `pct` override the default latest-minus-previous delta, for cards whose
 * change is a YoY comparison (`pct` is then appended as `(+X%)`).
 */
export function macroCardHtml({ title, href, latest, previous, asOf, change, pct }) {
  const hasOverride = change !== undefined;
  const delta = hasOverride
    ? (change == null ? null : Number(change))
    : (latest == null || previous == null ? null : Number(latest) - Number(previous));
  const latestText = latest == null || Number.isNaN(Number(latest)) ? "—" : fmtNum(latest);
  const chgText = hasOverride
    ? signedDeltaText(change, pct)
    : (delta == null || Number.isNaN(delta)
      ? "—"
      : `${delta >= 0 ? "+" : ""}${fmtNum(delta)}`);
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

/** Batch card snaps — do not call full /oas-history (multi-MB + gates) per ticker. */
export async function loadOasSnaps(tickers) {
  const list = (tickers || []).map((id) => String(id).toUpperCase()).filter(Boolean);
  if (!list.length) return [];
  try {
    const qs = `tickers=${encodeURIComponent(list.join(","))}`;
    const body = await api(`/api/options/oas-snaps?${qs}`);
    const byId = new Map((body.snaps || []).map((row) => [String(row.ticker || "").toUpperCase(), row]));
    return list.map((ticker) => {
      const row = byId.get(ticker);
      if (!row || row.missing) return emptyOasSnap(ticker);
      return {
        ticker,
        as_of: row.as_of || null,
        price: row.price ?? null,
        price_change_1d: row.price_change_1d ?? null,
        price_change_1d_pct: row.price_change_1d_pct ?? null,
        atm_iv: row.atm_iv ?? null,
        iv_change_1d_pp: row.iv_change_1d_pp ?? null,
        iv_change_1d_pct: row.iv_change_1d_pct ?? null,
        max_pain: row.max_pain ?? null,
      };
    });
  } catch {
    return list.map((ticker) => emptyOasSnap(ticker));
  }
}

export async function loadOasSnap(ticker) {
  const [snap] = await loadOasSnaps([ticker]);
  return snap || emptyOasSnap(ticker);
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
      href: "#/macro/rates/us_10y2y",
      latest: spread?.latest,
      previous: spread?.previous,
      asOf: spread?.as_of,
    }),
    macroCardHtml({
      title: t("home.macroInflation"),
      href: "#/macro/inflation/cpi",
      latest: cpi?.latest,
      previous: cpi?.previous,
      asOf: cpi?.as_of,
    }),
    macroCardHtml({
      title: t("home.macroLabor"),
      href: "#/macro/labor/labor",
      latest: labor?.latest,
      previous: labor?.previous,
      asOf: labor?.as_of,
    }),
    macroCardHtml({
      title: t("home.macroSupply"),
      href: "#/macro/supply/market",
      latest: findMacroPoint(summary, { seriesId: "eq_net", familyId: "market", tab: "supply" })?.latest,
      previous: findMacroPoint(summary, { seriesId: "eq_net", familyId: "market", tab: "supply" })?.previous,
      asOf: findMacroPoint(summary, { seriesId: "eq_net", familyId: "market", tab: "supply" })?.as_of,
    }),
  ].join("");
}

/** Last two non-null values from a CN monthly/weekly column bucket. */
function cnSeriesPoint(block, seriesId) {
  const bucket = block?.monthly || block?.weekly || block;
  const dates = bucket?.dates || [];
  const values = bucket?.columns?.[seriesId] || [];
  let latest = null;
  let previous = null;
  let asOf = null;
  for (let i = values.length - 1; i >= 0; i--) {
    const v = values[i];
    if (v == null || Number.isNaN(Number(v))) continue;
    if (latest == null) {
      latest = Number(v);
      asOf = dates[i] || null;
      continue;
    }
    previous = Number(v);
    break;
  }
  return { latest, previous, asOf };
}

function cnMacroCardsHtml(cn) {
  const margin = {
    latest: cn?.margin?.latest ?? null,
    previous: cn?.margin?.previous ?? null,
    asOf: cn?.margin?.as_of || null,
  };
  const ipo = cnSeriesPoint(cn?.ipo, "total");
  const holder = cnSeriesPoint(cn?.holder, "buy_count");
  return [
    macroCardHtml({
      title: t("cnMacro.titleMargin"),
      href: "#/macro/cn/margin",
      latest: margin.latest,
      previous: margin.previous,
      asOf: margin.asOf,
    }),
    macroCardHtml({
      title: t("cnMacro.titleIpo"),
      href: "#/macro/cn/ipo",
      latest: ipo.latest,
      previous: ipo.previous,
      asOf: ipo.asOf,
    }),
    macroCardHtml({
      title: t("cnMacro.titleHolder"),
      href: "#/macro/cn/holder",
      latest: holder.latest,
      previous: holder.previous,
      asOf: holder.asOf,
    }),
  ].join("");
}

function homeMacroSectionHtml(usSummary, cnPayload) {
  return `
    <div class="home-macro-stack">
      <div>
        <h3 class="home-macro-subhead">${esc(t("home.macroUsSubheading"))}</h3>
        <div class="trend-pills home-cards home-cards-macro" id="home-macro-cards-us">
          ${macroCardsHtml(usSummary)}
        </div>
      </div>
      <div>
        <h3 class="home-macro-subhead">${esc(t("home.macroCnSubheading"))}</h3>
        <div class="trend-pills home-cards home-cards-macro" id="home-macro-cards-cn">
          ${cnMacroCardsHtml(cnPayload)}
        </div>
      </div>
    </div>`;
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
          <a class="section-link" href="#/m/b/index">${esc(t("home.viewAllMarkets"))}</a>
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
          <div id="home-macro-section">
            ${homeMacroSectionHtml(appState.macroSummaryCache, appState.cnMacroCache)}
          </div>
        </div>
      </div>
    </section>`;

  const [optionSnaps, macroSummary, cnMacro] = await Promise.all([
    loadOasSnaps(HOME_OPTION_TICKERS),
    appState.macroSummaryCache
      ? Promise.resolve(appState.macroSummaryCache)
      : api("/api/macro/summary").then((data) => {
        appState.macroSummaryCache = data;
        return data;
      }).catch(() => null),
    appState.cnMacroCache
      ? Promise.resolve(appState.cnMacroCache)
      : api("/api/macro/cn").then((data) => {
        appState.cnMacroCache = data;
        return data;
      }).catch(() => null),
  ]);
  if (parseHash().view !== "home") return;
  const optRoot = document.getElementById("home-options-cards");
  if (optRoot) optRoot.innerHTML = optionSnaps.map((snap) => optionCardHtml(snap)).join("");
  const macroSection = document.getElementById("home-macro-section");
  if (macroSection) macroSection.innerHTML = homeMacroSectionHtml(macroSummary, cnMacro);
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
