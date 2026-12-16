# Macro overview and family panels

**Date:** 2026-12-16  
**Status:** approved  
**Repo:** `web4_project/web4_board`  
**ADRs:** `docs/adr/0005-macro-overview-then-family-panel.md`  
**Glossary:** **Macro overview**, **Macro family panel**, **Equity supply**

Replace the **Macro stack** with the same two-step pattern as sentiment: a **Macro overview** of clickable family cards, then one **Macro family panel**. Data sources, family charts, Equity supply ingest, and options pages stay as they are.

## 1. Intent

People opening 数据中心 → 宏观 should see a pile of pills, then enter one data panel. The stack copied chip-scroll from `#/m/b/index` but kept every macro chart on one page. The intended analog is the sentiment overview cards, then a focused panel.

## 2. Goals and non-goals

### Goals

- `#/macro` and `#/macro/{tab}` are the **Macro overview**.
- Overview body lists family cards grouped by tab, including missing families.
- Clicking a card opens that **Macro family panel**.
- Home cards, search, and the data-center mega menu land on the overview or the matching panel as specified below.
- Existing family charts, ranges, footnotes, and Equity supply data stay on the panel.

### Non-goals

- Changing EFA, FRED, SEC, Yahoo, or China ingest.
- Putting company cash back on options **Detail board**.
- A fourth refresh lane.
- Reconstructing Acadian or adding GS / ETFs / MSFT / META / ORCL.
- Changing the desktop 「数据中心」 click, which still opens `#/m/b/index`.
- A 「综合」 chip on macro overview or panels.

### Anti-goals

- Keeping the stack as the default macro page.
- Auto-opening a default family panel from `#/macro/{tab}`.
- Sending 「数据中心」 to `#/macro` while the user is on a macro route.

## 3. Approaches

1. **Chosen: one overview page plus isolated family panels.** Model the overview on `renderBoardOverview`: all tab groups on one page, tab chips scroll. Reuse the current family summary/charts as the panel. This matches sentiment and the confirmed hashes.
2. **Rejected: keep the stack, restyle chips.** Does not create a panel step.
3. **Rejected: restore the old two-step card hub.** `#/macro` would show only tab cards, then a second page of family cards. Sentiment does not insert that extra hop.

## 4. Information architecture

Tab order stays `rates` → `inflation` → `labor` → `growth` → `supply` → `cn`.

| Surface | Behavior |
|---|---|
| `#/macro` | **Macro overview**. Scroll to rates. Rates chip active. |
| `#/macro/{tab}` | Same overview, scrolled to that tab group. That tab chip active. Includes `#/macro/cn`. |
| `#/macro/{tab}/{family}` | **Macro family panel** for that family. |
| `#/macro/labor/labor` | Labor panel. |
| `#/macro/growth/growth` | Growth panel. |
| `#/macro/cn/margin` | China margin panel. |
| `#/macro/cn/ipo` | China IPO panel. |
| `#/macro/cn/holder` | China shareholder-changes panel. |
| `#/macro/cn/cn` | Unknown China family. Redirect to `#/macro/cn` overview. |
| `#/macro/i/{id}` | Redirect to the owning family panel. Unknown id → `#/macro`. Labor/growth series land on `#/macro/labor/labor` or `#/macro/growth/growth`. |
| Unknown tab | `#/macro`. |
| Known tab, unknown or `ui_hidden` family | `#/macro/{tab}` overview. |
| `#/m/b/index` | Unchanged sentiment overview. Desktop 「数据中心」 still goes here. |
| Options `#/options/{ticker}` | Unchanged. No company-cash block. |

Do not auto-open `us_yields`, `cpi`, or `market` from a tab hash.

### 4.1 Overview chrome

Top bar: six tab chips, same labels as today. Clicking a chip stays on the overview and scrolls to that group. No 「综合」 chip.

Body: one section per tab, heading = tab name, then family cards in the existing macro card layout: title, as-of, latest, change.

Visible families:

- rates: `us_yields`, `us_10y3m`, `us_10y2y`, `us_debt`, `us_fed_treasuries`. `us_10y1y` stays hidden.
- inflation: `cpi`, `cpi_core`, `pce`, `pce_core`, `ppi`.
- labor: one card, family `labor`.
- growth: one card, family `growth`.
- supply: `market`, then `USAR`, `MP`, `RKLB`, `SPCX`, `TSLA`, `GOOGL`, `AAPL`, `IBM`, `AMZN`. Company titles are the tickers. Card value is latest **Net share issuance**.
- cn: three cards, matching the current China blocks and home China cards: `margin` (融资融券), `ipo` (IPO), `holder` (股东增减持). Card values reuse the current home China card numbers: margin latest, IPO `total`, holder `buy_count`. Missing values are —. Do not split China further into individual series buttons.

Missing families still render and remain clickable; numbers are —. The panel may show the existing missing/footnote empty state.

Overview does not show 「刷新本 tab」.

### 4.2 Panel chrome

Rates, inflation, **Equity supply**, and China panels: top bar is that tab’s visible family chips, no 「综合」. Body is the current family summary and charts. No second family-pill row in the body.

Labor and growth panels: top bar is the six tab chips. Clicking another tab goes to that tab’s overview hash (`#/macro/{tab}`), not to a default family panel. The current tab chip is active.

No extra back-to-overview control. Return paths are mega 「宏观」 / tab names and browser back.

US family panel content, footnotes, signed bars, default `3Y`, macro max `20Y`, and shared `macroSelectedRange` stay. Switching US family or tab does not reset that range.

Each China panel shows only that one block: its chart, series buttons, table, and IPO/holder weekly-monthly toggle. China keeps its existing per-block range storage and default, not the US macro `3Y` range.

## 5. Entry points

### Home

- 「查看全部宏观」 → `#/macro`.
- 利差 → `#/macro/rates/us_10y2y`.
- CPI → `#/macro/inflation/cpi`.
- 非农 → `#/macro/labor/labor`.
- 股权净发行 → `#/macro/supply/market`.
- 融资融券 → `#/macro/cn/margin`.
- IPO → `#/macro/cn/ipo`.
- 股东增减持 → `#/macro/cn/holder`.

### Search

- Tab names, including 股权供应 / Equity supply and the other five tab labels in the active language plus existing English aliases already used for supply → `#/macro/{tab}` overview.
- If a query matches a tab display name, return one macro hit to that tab overview, even when labor / growth reuse the same words for their only family card. The panel is reached by clicking that overview card. 中国宏观 is a tab name and goes to `#/macro/cn`.
- Family ids, China block names, and series names still open the family panel. `labor` → `#/macro/labor/labor`. `融资融券` / `margin` → `#/macro/cn/margin`. Supply families keep `#/macro/supply/{family}`. Non-supply families no longer stop at `#/macro/{tab}`.
- `GOOGL` still returns both the macro panel hit and `#/options/GOOGL`.

### Data-center mega

- 「宏观」 → `#/macro`.
- Tab names → `#/macro/{tab}` overview.
- Rates / inflation / supply / China hover lists visible families; a family link opens that panel.
- Labor / growth have no second hover layer.

Mobile / coarse-pointer 「数据中心」 still toggles the mega menu instead of navigating. Unchanged.

## 6. Refresh

Stays on the macro lane. Options price refresh still does not fetch company cash. Rebuild still skips EFA / SEC / Yahoo.

- Header 「刷新宏观」: all non-daily US macro, Equity supply (EFA + nine company cash files), and China.
- Overview: no 「刷新本 tab」.
- Rates / inflation / labor / growth panel 「刷新本 tab」: that tab’s macro refresh, without adding daily yield series. Daily yields stay on the existing daily entries (header vol+rates, index board refresh, `jobs.macro_refresh --daily`).
- Equity supply panel 「刷新本 tab」: EFA + nine company cash files. Not China, not other US tabs.
- Any China family panel 「刷新本 tab」: China only. Refreshing one China block still refreshes the whole China cache.

## 7. Copy and i18n

Update `en`, `zh-CN`, `zh-TW`, `ja`, `ko` together for any new overview headings or search aliases. Existing tab and family labels stay. Do not use 「股票供应」. Do not use 「自有现金流」.

## 8. Docs

Update `README.md` macro navigation and refresh sentences. Update `docs/data_ingest/CURRENT.md` only if a refresh sentence still describes stack 「刷新本 tab」 as a full macro refresh. Glossary already names **Macro overview** and **Macro family panel**.

## 9. Success

- `#/macro` is the overview, rates group first, no stacked charts.
- Clicking 「10Y与TIPS」 or `GOOGL` opens only that panel.
- `#/macro/cn` is the overview China group with three cards; `#/macro/cn/margin`, `#/macro/cn/ipo`, and `#/macro/cn/holder` are the China panels.
- Home, search, and mega land as in section 5.
- Options GOOGL still has no cash charts.
- Overview has no 「刷新本 tab」; a family panel does.

## 10. Left to the builder

- Whether unused stack render helpers are deleted or left unrouted.
- Exact CSS reuse of `trend-pill` / `macro-card` / `sentiment-board-section`.
- Test file split, as long as the hashes, overview cards, panel chrome, search, home, mega, and refresh visibility above are covered.
- How overview China cards treat a missing China cache, beyond showing —.
- Whether an old `#/macro/cn/cn` bookmark redirects to `#/macro/cn` overview. Recommended: yes.
