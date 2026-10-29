/** Data-center hub overview pages (sentiment / options / macro). */
import { t, parseHash, syncStickyOffsets, scrollActiveSubtabIntoView } from "./core.js";
import {
  HOME_OPTION_TICKERS, MACRO_TABS, SENTIMENT_BOARDS, BOARD_TAB_HIDDEN_MARKETS, appState,
} from "./state.js";
import {
  indexCardHtml, optionCardHtml, macroCardHtml, loadOasSnap,
} from "./home.js";
import { narrativeBoardHtml } from "./risk.js";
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
  const boardId = SENTIMENT_BOARDS.includes(board) ? board : "index";
  const summaryMarkets = appState.summaryCache?.markets || [];
  const markets = summaryMarkets.filter((m) => (
    m.board === boardId && !BOARD_TAB_HIDDEN_MARKETS.has(m.id)
  ));
  const cards = markets.length
    ? markets.map((m) => indexCardHtml(m)).join("")
    : `<p class="muted">${esc(t("detail.loading"))}</p>`;
  const narrative = markets.length
    ? `<div class="overview-narratives">${narrativeBoardHtml(markets, null)}</div>`
    : "";
  app.innerHTML = `
    <section class="board-panel hub-overview">
      ${sectionHeading(t(`tabs.${boardId}`))}
      <div class="trend-pills home-cards hub-overview-cards">${cards}</div>
      ${narrative}
    </section>`;
  syncStickyOffsets();
  scrollActiveSubtabIntoView();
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
  const snaps = await Promise.all(list.map((ticker) => loadOasSnap(ticker)));
  if (parseHash().view !== "options-overview") return;
  const root = document.getElementById("options-overview-cards");
  if (root) root.innerHTML = snaps.map((snap) => optionCardHtml(snap)).join("");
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
