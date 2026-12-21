/** Data-center hub overview pages (sentiment / options / macro). */
import { t, parseHash, syncStickyOffsets, scrollActiveSubtabIntoView } from "./core.js";
import {
  CN_FAMILIES, HOME_OPTION_TICKERS, MACRO_TABS, SENTIMENT_BOARDS, BOARD_TAB_HIDDEN_MARKETS,
  DATA_GAP_MARKETS, OVERVIEW_BOARD_ORDER, appState,
} from "./state.js";
import {
  indexCardHtml, optionCardHtml, macroCardHtml, loadOasSnaps,
} from "./home.js";
import { disposeCharts } from "./charts.js";
import { familyLabel, macroFamilies } from "./macro.js";

function esc(value) {
  const el = document.createElement("span");
  el.textContent = value ?? "";
  return el.innerHTML;
}

function sectionHeading(title) {
  return `<div class="section-heading"><h2>${esc(title)}</h2></div>`;
}

export function renderBoardOverview(board) {
  disposeCharts();
  const app = document.getElementById("app");
  if (!app) return;
  const focus = SENTIMENT_BOARDS.includes(board) ? board : "";
  const summaryMarkets = appState.summaryCache?.markets || [];
  const sections = SENTIMENT_BOARDS.map((boardId) => {
    const order = OVERVIEW_BOARD_ORDER[boardId] || [];
    const markets = summaryMarkets
      .filter((m) => m.board === boardId && !BOARD_TAB_HIDDEN_MARKETS.has(m.id))
      .map((m, i) => ({ m, i }))
      // Custom overview order, then mid-gap markets sink within the board.
      .sort((a, b) => {
        const gap = Number(DATA_GAP_MARKETS.has(a.m.id)) - Number(DATA_GAP_MARKETS.has(b.m.id));
        if (gap) return gap;
        if (order.length) {
          const ia = order.indexOf(a.m.id);
          const ib = order.indexOf(b.m.id);
          const pa = ia === -1 ? order.length + a.i : ia;
          const pb = ib === -1 ? order.length + b.i : ib;
          if (pa !== pb) return pa - pb;
        }
        return a.i - b.i;
      })
      .map(({ m }) => m);
    const cards = markets.length
      ? markets.map((m) => indexCardHtml(m)).join("")
      : `<p class="muted">${esc(t("detail.loading"))}</p>`;
    return `
      <section class="sentiment-board-section" id="sentiment-board-${boardId}">
        ${sectionHeading(t(`tabs.${boardId}`))}
        <div class="trend-pills home-cards hub-overview-cards">${cards}</div>
      </section>`;
  }).join("");
  app.innerHTML = `<section class="board-panel hub-overview">${sections}</section>`;
  syncStickyOffsets();
  scrollActiveSubtabIntoView();
  const target = focus ? document.getElementById(`sentiment-board-${focus}`) : null;
  if (target) target.scrollIntoView({ block: "start" });
  else window.scrollTo(0, 0);
}

export async function renderOptionsOverview() {
  disposeCharts();
  const app = document.getElementById("app");
  if (!app) return;
  const summary = appState.optionsSummaryCache || { tickers: [] };
  const tickers = (summary.tickers || [])
    .filter((id) => String(id).toUpperCase() !== "OAS_DAILY")
    .map((id) => String(id).toUpperCase());
  const list = tickers.length ? tickers : HOME_OPTION_TICKERS;
  app.innerHTML = `
    <section class="board-panel hub-overview">
      ${sectionHeading(t("tabs.options"))}
      <div class="trend-pills home-cards hub-overview-cards" id="options-overview-cards">
        ${list.map((ticker) => optionCardHtml({ ticker })).join("")}
      </div>
    </section>`;
  syncStickyOffsets();
  scrollActiveSubtabIntoView();
  const snaps = await loadOasSnaps(list);
  if (parseHash().view !== "options-overview") return;
  const root = document.getElementById("options-overview-cards");
  if (root) root.innerHTML = snaps.map((snap) => optionCardHtml(snap)).join("");
}

const OVERVIEW_FAMILIES = {
  rates: ["us_yields", "us_10y3m", "us_10y2y", "us_debt", "us_fed_treasuries"],
  inflation: ["cpi", "cpi_core", "pce", "pce_core", "ppi"],
  labor: ["labor", "growth"],
  supply: ["market", "USAR", "MP", "RKLB", "SPCX", "TSLA", "GOOGL", "AAPL", "IBM", "AMZN", "META", "MSFT", "ORCL"],
  capex: ["six", "AMZN", "GOOGL", "META", "MSFT", "ORCL", "SPCX"],
};

function familyCardTitle(_tab, familyId) {
  if (familyId === "labor" || familyId === "growth") return familyLabel(familyId);
  if (_tab === "supply" && familyId !== "market") return familyId;
  if (_tab === "capex" && familyId !== "six") return familyId;
  return familyLabel(familyId);
}

function macroFamilyOverviewPoint(cacheTab, familyId) {
  const fam = macroFamilies(cacheTab).find((f) => f.id === familyId);
  if (fam) return fam;
  return { id: familyId, latest: null, previous: null, as_of: null };
}

function overviewFamilies(tab) {
  const group = (appState.macroSummaryCache?.groups || []).find((g) => g.id === tab);
  const rows = ((group && group.families) || []).filter((f) => !f.ui_hidden);
  const byId = new Map(rows.map((row) => [row.id, row]));
  const ids = rows.length
    ? rows.map((row) => row.id)
    : (OVERVIEW_FAMILIES[tab] || []);
  const ordered = [...ids];
  (OVERVIEW_FAMILIES[tab] || []).forEach((id) => {
    if (!ordered.includes(id)) ordered.push(id);
  });
  return ordered.map((id) => byId.get(id) || { id, latest: null, previous: null, as_of: null });
}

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

function chinaOverviewCards() {
  const cn = appState.cnMacroCache;
  const margin = {
    latest: cn?.margin?.latest ?? null,
    previous: cn?.margin?.previous ?? null,
    asOf: cn?.margin?.as_of || null,
  };
  const ipo = cnSeriesPoint(cn?.ipo, "total");
  const holder = cnSeriesPoint(cn?.holder, "buy_count");
  const titles = {
    margin: t("cnMacro.titleMargin"),
    ipo: t("cnMacro.titleIpo"),
    holder: t("cnMacro.titleHolder"),
  };
  const points = { margin, ipo, holder };
  const hrefs = {
    margin: "#/macro/cn/margin",
    ipo: "#/macro/cn/ipo",
    holder: "#/macro/cn/holder",
  };
  return CN_FAMILIES.map((family) => macroCardHtml({
    title: titles[family],
    href: hrefs[family],
    latest: points[family].latest,
    previous: points[family].previous,
    asOf: points[family].asOf,
  })).join("");
}

function laborOverviewCards() {
  const pairs = [
    { cacheTab: "labor", familyId: "labor" },
    { cacheTab: "growth", familyId: "growth" },
  ];
  return pairs.map(({ cacheTab, familyId }) => {
    const fam = macroFamilyOverviewPoint(cacheTab, familyId);
    return macroCardHtml({
      title: familyCardTitle("labor", familyId),
      href: `#/macro/labor/${familyId}`,
      latest: fam.latest,
      previous: fam.previous,
      asOf: fam.as_of,
    });
  }).join("");
}

function overviewGroupCards(tab) {
  if (tab === "cn") return chinaOverviewCards();
  if (tab === "labor") return laborOverviewCards();
  const families = overviewFamilies(tab);
  if (!families.length) return `<p class="muted">${esc(t("detail.loading"))}</p>`;
  return families.map((fam) => macroCardHtml({
    title: familyCardTitle(tab, fam.id),
    href: `#/macro/${tab}/${fam.id}`,
    latest: fam.latest,
    previous: fam.previous,
    asOf: fam.as_of,
    // Capex cards show YoY: six = annual diff, companies = same quarter a year earlier.
    ...(tab === "capex"
      ? { change: fam.yoy_delta ?? null, pct: fam.yoy_pct ?? null }
      : {}),
  })).join("");
}

export function renderMacroOverview(route) {
  disposeCharts();
  const app = document.getElementById("app");
  if (!app) return;
  const focus = MACRO_TABS.includes(route?.tab) ? route.tab : "rates";
  const missing = !appState.macroSummaryCache;
  const sections = MACRO_TABS.map((tab) => `
      <section class="sentiment-board-section" id="macro-overview-${tab}">
        ${sectionHeading(t(`tabs.${tab}`))}
        <div class="trend-pills home-cards hub-overview-cards">${overviewGroupCards(tab)}</div>
      </section>`).join("");
  app.innerHTML = `<section class="board-panel hub-overview macro-overview">${missing ? `<p class="muted">${esc(t("detail.loading"))}</p>` : ""}${sections}</section>`;
  syncStickyOffsets();
  scrollActiveSubtabIntoView();
  const target = document.getElementById(`macro-overview-${focus}`);
  if (target) target.scrollIntoView({ block: "start" });
  else window.scrollTo(0, 0);
}

export function renderMacroHub() {
  disposeCharts();
  const app = document.getElementById("app");
  if (!app) return;
  const summary = appState.macroSummaryCache;
  const cards = MACRO_TABS.map((tab) => {
    const group = (summary?.groups || []).find((g) => g.id === tab);
    const fam = ((group && group.families) || []).find((f) => !f.ui_hidden && !f.missing)
      || ((group && group.families) || []).find((f) => !f.ui_hidden);
    return macroCardHtml({
      title: t(`tabs.${tab}`),
      href: `#/macro/${tab}`,
      latest: fam?.latest,
      previous: fam?.previous,
      asOf: fam?.as_of,
    });
  }).join("");
  app.innerHTML = `
    <section class="board-panel hub-overview">
      ${sectionHeading(t("hubs.cats.macro"))}
      <div class="trend-pills home-cards hub-overview-cards">${cards}</div>
    </section>`;
  syncStickyOffsets();
  scrollActiveSubtabIntoView();
}

export function renderMacroTabOverview(tab) {
  disposeCharts();
  const app = document.getElementById("app");
  if (!app) return;
  const families = macroFamilies(tab);
  let cards;
  if (tab === "labor" || tab === "growth" || families.length <= 1) {
    const fam = families[0];
    const href = fam ? `#/macro/${tab}/${fam.id}` : `#/macro/${tab}`;
    cards = macroCardHtml({
      title: t(`tabs.${tab}`),
      href,
      latest: fam?.latest,
      previous: fam?.previous,
      asOf: fam?.as_of,
    });
  } else {
    cards = families.map((fam) => macroCardHtml({
      title: familyLabel(fam.id),
      href: `#/macro/${tab}/${fam.id}`,
      latest: fam.latest,
      previous: fam.previous,
      asOf: fam.as_of,
      ...(tab === "capex"
        ? { change: fam.yoy_delta ?? null, pct: fam.yoy_pct ?? null }
        : {}),
    })).join("");
  }
  app.innerHTML = `
    <section class="board-panel hub-overview">
      ${sectionHeading(t(`tabs.${tab}`))}
      <div class="trend-pills home-cards hub-overview-cards">${cards}</div>
    </section>`;
  syncStickyOffsets();
  scrollActiveSubtabIntoView();
}
