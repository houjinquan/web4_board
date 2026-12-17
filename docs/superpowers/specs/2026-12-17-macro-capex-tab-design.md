# Macro capital-expenditure tab

**Date:** 2026-12-17  
**Status:** approved  
**Repo:** `web4_project/web4_board`  
**ADRs:** `docs/adr/0004-company-cash-lives-under-equity-supply.md`, `docs/adr/0005-macro-overview-then-family-panel.md`, `docs/adr/0007-capex-tab-and-equity-supply-universe.md`  
**Glossary:** **Capital expenditure tab**, **Equity supply**, **Equity supply company family**, **Capital expenditure**, **Capex guidance**, **Capex forecast**, **Operating cash flow**, **Cash-flow gap**, **Net share issuance**, **Macro overview**, **Macro family panel**

Add a peer US macro tab, **Capital expenditure tab** (中文 **资本开支**), for six named companies’ actual spend, company **Capex guidance**, and sourced **Capex forecast** through 2030. Keep **Equity supply** as the issuance and historical-cash tab. Add META, MSFT, and ORCL to **Equity supply** with the same two historical charts as the current nine stocks. Do not put guidance or 2030 charts on **Equity supply**.

## 1. Intent and why

Public hyperscaler charts mix already-spent capex with company guidance and multi-year forecasts. That belongs on its own macro tab. **Equity supply** stays about issuance, buybacks, and historical company cash. The two tabs share company-cash actuals so a reader can compare cash generation with spend, without turning issuance chips into a forecast board.

## 2. Goals, non-goals, anti-goals

### Goals

- Open **资本开支** from the macro overview, between **股权供应** and **中国宏观**.
- Show a six-company stacked annual chart of actual spend, calendar-year guidance remainder where the company published a calendar-year dollar outlook, and S&P **Capex forecast** for 2027–2030.
- Give each of AMZN, GOOGL, META, MSFT, ORCL, and SPCX a company panel with the existing cash combo chart plus an annual “already spent / still guided” chart.
- Add META, MSFT, and ORCL to **Equity supply** company families with the same two historical charts as the current nine.
- Keep options chips unchanged.
- Refresh actuals through the existing SEC company-cash path. Keep guidance and the 2030 table as a sourced manual table.

### Non-goals

- Drawing **Capex guidance** or **Capex forecast** on **Equity supply**.
- Copying **Net share issuance** onto the capex tab.
- Adding META, MSFT, or ORCL to options chips, options search, or strategy-return rows.
- Tracking NVDA, AAPL, TSLA, IBM, USAR, MP, or RKLB on the capex tab.
- Charting China Cloud, Tier-2 / neocloud, or sovereign-AI baskets as companies.
- Auto-scraping earnings releases or research notes for guidance or 2030 numbers.
- A home-page capex card.
- A fourth refresh lane.
- Reconstructing Acadian, or putting company cash back on options **Detail board**.
- Using S&P actuals to fill missing company history.
- Splitting Oracle FY guidance across calendar years on the compare chart.

### Anti-goals

- Mixing company guidance and 2030 research numbers into one unlabeled bar.
- Inventing a full-year SPCX dollar target from a quarterly guide.
- Writing the capex tab’s default `10Y` window into **Equity supply** or other US macro tabs.
- Auto-opening a family panel from `#/macro/capex`.

## 3. Approaches

1. **Chosen: new capex tab, equity supply keeps historical charts and gains three names.** Capex guidance and 2030 forecasts live only on **资本开支**. **Equity supply** adds META, MSFT, and ORCL so those names still have cash and issuance history next to GOOGL and AMZN. Options chips stay the current twelve.
2. **Rejected: put guidance and 2030 charts on Equity supply.** The user split the topics. Issuance and forecast capex on one tab would mix two questions.
3. **Rejected: capex tab only, Equity supply unchanged.** The user still wants META, MSFT, and ORCL on Equity supply, with Equity supply charts only.
4. **Rejected: expand options chips so Equity supply stays “chips minus ETFs and GS”.** That would also grow options tabs and strategy-return rows. The user kept chips still.

## 4. Information architecture

Tab order:

`rates` → `inflation` → `labor` → `supply` → `capex` → `cn`

Employment and growth stay one overview group with two family cards. `#/macro` still scrolls to rates.

| Surface | Behavior |
|---|---|
| `#/macro` | **Macro overview**. Scroll to rates. |
| `#/macro/capex` | Same overview, scrolled to the capex group. Do not auto-open a panel. |
| `#/macro/capex/six` | Capex compare **Macro family panel**. |
| `#/macro/capex/{TICKER}` | Capex company panel. Tickers: `AMZN`, `GOOGL`, `META`, `MSFT`, `ORCL`, `SPCX`. |
| `#/macro/supply` | Unchanged overview scroll to Equity supply. |
| `#/macro/supply/{TICKER}` | Equity supply company panel, now also `META`, `MSFT`, `ORCL`. |
| Unknown capex family | `#/macro/capex` overview. |
| Options `#/options/{ticker}` | Unchanged. No company-cash block. META / MSFT / ORCL are not chips. |

Follow ADR-0005: overview cards, then one family panel. Do not restore the macro stack.

### 4.1 Overview and panel chips

Data-center mega menu lists **资本开支** and links `#/macro/capex`. Home 「查看全部宏观」 stays `#/macro`. Home US macro cards stay as they are.

Capex overview cards, in order: `six`, then `AMZN`, `GOOGL`, `META`, `MSFT`, `ORCL`, `SPCX`. Card title for `six` is 六家 / Six. Company card titles are the ticker.

Overview card latest / change, builder call matching the existing “latest actual” cards:

- Company cards: latest disclosed fiscal-quarter actual **Capital expenditure**, change versus the previous disclosed quarter.
- `six` card: latest completed calendar-year sum of the six companies’ actual capex, change versus the prior completed calendar year.
- Do not put guidance remainder or 2030 forecast on the overview cards.

Equity supply overview cards stay `market` first, then the previous nine in current order, then `META`, `MSFT`, `ORCL`.

Capex panel top chips match the card order. Equity supply panel chips match the new card order.

### 4.2 Range

Capex panels use the same pills as other US macro charts: `1M` `3M` `6M` `1Y` `3Y` `5Y` `10Y` `20Y` `ALL`. Default is `10Y`, stored separately from `macroSelectedRange`. Switching away from a capex panel does not write `10Y` into Equity supply or other US macro tabs. China keeps its own range storage.

The quarterly cash combo on a capex company panel uses the capex tab’s range.

## 5. Universes

**Options chips** stay:

`SPY`, `QQQ`, `USAR`, `MP`, `RKLB`, `SPCX`, `TSLA`, `GOOGL`, `AAPL`, `IBM`, `GS`, `AMZN`

**Equity supply company families**:

`USAR`, `MP`, `RKLB`, `SPCX`, `TSLA`, `GOOGL`, `AAPL`, `IBM`, `AMZN`, `META`, `MSFT`, `ORCL`

**Capex tab companies**:

`AMZN`, `GOOGL`, `META`, `MSFT`, `ORCL`, `SPCX`

GS, SPY, and QQQ stay off both company lists.

## 6. Charts

Units are billions USD. Actual **Capital expenditure** stays a positive outflow.

### 6.1 Equity supply company family

Unchanged two charts, now also for META, MSFT, and ORCL:

1. Operating cash flow / Capital expenditure / Cash-flow gap combo.
2. Net share issuance bars plus YoY line, same rules as today.

No guidance markers, no 2030 bars, no annual guidance chart.

### 6.2 Capex compare family `six`

One stacked annual bar chart.

- X: calendar year.
- Each year stacks the six companies in chip order: AMZN, GOOGL, META, MSFT, ORCL, SPCX.
- No total overlay line.
Year roles are relative to the current calendar year, not frozen at 2026:

- Completed calendar years: each segment is that company’s actual capex for the year.
- Current calendar year:
  - A company whose current dollar guidance is a calendar-year figure: segment = actual year-to-date plus remainder to the guidance midpoint. Remainder is `max(0, midpoint − actual YTD)`.
  - ORCL, while its dollar guidance is a fiscal-year figure: actual only. Do not calendarize FY guidance into the remainder. Footnote: Oracle guidance is fiscal-year and is not split onto the calendar compare bar.
  - SPCX, while the company has only a quarterly dollar guide: actual only. Do not treat the quarterly guide as a full-year remainder. Footnote names the quarterly guide.
  - If a company has no disclosed quarter yet in the current year, omit both its actual segment and its remainder. Do not treat missing YTD as zero spent, and do not draw the full midpoint as remainder.
- Calendar years after the current calendar year: S&P **Capex forecast** segments for those years, visually distinct from actual and from guidance remainder. Legend names them as forecast, not guidance. While 2026 is current, that is 2027–2030. When 2027 becomes current, 2027 switches to the current-year actual / remainder rules; forecast starts at 2028.
- Do not plot S&P historical actuals or a current-year S&P forecast on this chart. Completed and current actuals come from our company-cash series.
- Missing actual: omit that company-year segment. Do not fill from S&P. Footnote names the gap.

A calendar year stays current until our series covers that company’s full calendar year. A missing last quarter keeps the year current.

### 6.3 Capex company family

Two charts.

1. The same cash combo as the Equity supply company family: OCF line, CapEx line, signed gap bars, discrete fiscal quarters.
2. Annual capex chart for that company:
   - Every completed year in the company’s available history: one actual bar. This is not limited to years that once had guidance.
   - Current guidance period: actual-to-date plus remainder to the guidance midpoint, same remainder rule as §6.2.
   - Future periods with no dollar guidance: omitted.
   - 2030 forecast: omitted. Forecast lives only on `six`.
   - If the current period has no disclosed actual yet, omit remainder as well.
   - Period follows the company’s published guidance period, not the compare chart’s calendar year.
   - ORCL current bar is FY2027 (2026-06 through 2027-05): actual is the sum of disclosed fiscal quarters whose period end falls in that FY; remainder uses the FY midpoint.
   - MSFT current bar follows the published guidance period. The 2026 seed guidance is calendar-year, so that bar is calendar 2026.
   - SPCX, while only a quarterly dollar guide exists: annual bars show actuals only; annotate the guided quarter and its range. Do not invent a full-year remainder.
   - Range footnote: low, high, midpoint, and the company’s stated basis (cash capex, finance leases, and so on).
   - If actual already exceeds the midpoint, remainder is 0 and the footnote says the midpoint is already exceeded. Keep the original range in the footnote.

Latest published guidance for a period wins if the company revises it.

## 7. Actuals, guidance, and forecast

### 7.1 Actual Capital expenditure

Reuse the existing company-cash ingest: SEC companyfacts, discrete fiscal quarters, Yahoo fallback. Add META, MSFT, and ORCL to that ticker walk. Capex tab companies are a subset of the Equity supply twelve, so one parquet per ticker serves both tabs.

Annual actual for a period = sum of disclosed discrete-quarter capex whose `period_end` falls inside that period. Do not estimate an undisclosed quarter. Do not interpolate MSFT or ORCL fiscal quarters onto a calendar year by month-weighting. Calendar-year actuals on the compare chart use the same `period_end`-in-year sum.

### 7.2 Capex guidance seed

Manual table, not SEC. Each row stores ticker, period start, period end, period label, low, high, point or midpoint, unit, basis text, source, source date, and as-of. Seed the first table with the latest published dollar guides known at design time:

| Ticker | Period | Guide | Basis | Source date |
|---|---|---|---|---|
| AMZN | calendar 2026 | about $220B | cash capital expenditures | 2026-10-29 |
| GOOGL | calendar 2026 | $195–205B | company-wide capex | 2026-10-28 |
| META | calendar 2026 | $135–145B | capex including finance-lease principal | 2026-10-21 |
| MSFT | calendar 2026 | about $170B | capex including finance leases | 2026-10-28 |
| ORCL | FY2027 (2026-06 to 2027-05) | $90–95B | capex; net cash capex separately guided not more than $70B | 2026-09-10 |
| SPCX | 2026 Q4 | $35–40B | quarterly capex | 2026-10 Q3 call |

A point guide uses that point as the bar value. A range uses the midpoint. About-figures use the stated point.

No 2027 dollar guidance is in the seed. Qualitative “spend more next year” comments do not create a bar.

### 7.3 Capex forecast seed

Manual table from S&P Global, “AI and the New Economics of Innovation”, 2026-12-03. Calendar-year figures, USD billions. Microsoft June year-end and Oracle May year-end are already calendarized in that table. Use only 2027e–2030e on the compare chart:

| Year | GOOGL | AMZN | META | MSFT | ORCL | SPCX |
|---|---|---|---|---|---|---|
| 2027e | 352.0 | 318.4 | 225.3 | 222.6 | 97.5 | 245.2 |
| 2028e | 386.0 | 340.7 | 252.8 | 256.1 | 95.0 | 396.9 |
| 2029e | 429.3 | 342.7 | 280.9 | 287.8 | 85.0 | 296.2 |
| 2030e | 476.2 | 347.8 | 297.9 | 316.6 | 80.0 | 271.6 |

Footnote: S&P Global Ratings estimates, 2026-12-03; not company guidance. The builder stores the source URL with the table.

When the operator replaces the S&P table, the chart follows the new table. Do not blend Citi, JPMorgan, or Bloomberg consensus into the same bars.

## 8. Refresh

Capex actuals ride the existing macro refresh lane.

- Header 「刷新宏观」 refreshes Equity supply EFA plus the twelve company-cash tickers, then China, in the current macro order with the three new tickers included in the cash walk.
- Equity supply 「刷新本 tab」 refreshes EFA plus the twelve company-cash tickers.
- Capex 「刷新本 tab」 refreshes the six capex tickers’ company cash and reloads the manual guidance and S&P tables. It does not call an external forecast API.
- After any company-cash parquet write, rebuild both the Equity supply and Capex family caches that read those tickers, so the two tabs do not disagree. Builder call: shared ingest, both caches.
- Capex tab refresh always reloads the manual tables, even when same-day cash ingest is skipped as already fresh. Builder call: table edits must show up without waiting for the next calendar day.
- Daily rates refresh still skips company cash.
- **Rebuild** rebuilds cache from local parquet and the local manual tables. No SEC, Yahoo, or remote forecast fetch.
- No per-ticker cash refresh control.

## 9. Search

Header search keeps grouped results.

- `AMZN`, `GOOGL`, `SPCX`, `MSFT`, `META`, `ORCL` return `#/macro/supply/{TICKER}` and `#/macro/capex/{TICKER}`.
- `AMZN`, `GOOGL`, `SPCX` keep their existing options hits.
- `META`, `MSFT`, `ORCL` do not gain options hits.
- Also searchable: 资本开支 / Capex / Capital expenditure → `#/macro/capex`.
- Equity supply aliases stay.

## 10. Copy and i18n

Update `en`, `zh-CN`, `zh-TW`, `ja`, and `ko` together.

| key | zh-CN | en |
|---|---|---|
| `tabs.capex` | 资本开支 | Capex |
| `macro.families.six` | 六家 | Six |

Company family labels stay the ticker in every language.

Chart titles and footnotes must distinguish actual, **Capex guidance**, and **Capex forecast**. Do not label S&P 2027–2030 bars as 指引.

## 11. Left to the builder

- File path and JSON shape of the manual guidance and forecast tables, as long as the fields in §7 are stored.
- Cache payload shape for capex families.
- Exact color tokens, using the existing macro palette so actual, guidance remainder, and forecast are distinguishable.
- How year-completeness is detected from each ticker’s historical `period_end` cadence, as long as §6.2’s rule holds.
- Test file names and fixture layout.

## 12. Success

- Macro overview and panel chips show 资本开支 between 股权供应 and 中国宏观.
- `#/macro/capex` stays on the overview. `#/macro/capex/six` opens the stacked compare chart.
- Equity supply shows META, MSFT, and ORCL with the two historical charts and no guidance or 2030 chart.
- Capex company panels show the cash combo and the annual actual/guidance chart. They do not show net share issuance.
- Compare chart current-year remainders appear only for calendar-year guides. ORCL and SPCX current-year segments are actual-only, with footnotes.
- Compare chart years after the current calendar year use the S&P seed and say forecast. While 2026 is current, that is 2027–2030.
- Search finds META on Equity supply and Capex, not on options.
- Options chips are unchanged.
- Capex default range is `10Y` and does not change Equity supply’s stored range.
- Header macro refresh and Equity supply tab refresh pull twelve company-cash tickers. Capex tab refresh pulls six and reloads the manual tables.
