/** Data-center hub overview pages (sentiment / options / macro). */
import { t, parseHash, syncStickyOffsets, scrollActiveSubtabIntoView } from "./core.js";
import {
  HOME_OPTION_TICKERS, MACRO_TABS, SENTIMENT_BOARDS, BOARD_TAB_HIDDEN_MARKETS,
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
