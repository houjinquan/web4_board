# Macro overview cards, combined labor/growth, and Equity supply charts

**Date:** 2026-12-16  
**Status:** approved  
**Repo:** `web4_project/web4_board`  
**ADRs:** `docs/adr/0005-macro-overview-then-family-panel.md`, `docs/adr/0006-macro-labor-growth-tab-and-history.md`  
**Glossary:** **Macro overview**, **Macro family panel**, **Equity supply**, **Net share issuance**, **Operating cash flow**, **Capital expenditure**, **Cash-flow gap**

Revise the **Macro overview** and **Macro family panel** after the first overview landing: equal-width family cards, one employment-and-growth tab, no US macro summary block, regrouped **Equity supply** charts, and longer US macro history behind `ALL`.

## 1. Intent

The overview cards should read as one equal grid, like a full row of index-sentiment cards. Employment and growth should sit in one tab with two family cards. A family panel should open on charts, not a summary table. Equity-supply charts should show issuance vs retirement, the two retirement legs, and IPO/SEO with year-over-year change. History should be able to run longer than the current ~20-year local window.

## 2. Goals and non-goals

### Goals

- Every **Macro overview** family card keeps the same width as a full-row index-sentiment card, including leftover cards and narrow viewports.
- One overview tab and group for employment and growth, with two family cards and two panels.
- US **Macro family panel** bodies start at the first chart. China history tables stay.
- **Equity supply market family** charts follow the confirmed combo layouts, colors, titles, and YoY rules.
- **Equity supply company family** cash chart and **Net share issuance** chart follow the confirmed combo layouts. Issuance tooltips name the reconstruction method after the next company-cash refresh.
- US macro and **Equity supply** range pills gain `ALL`. Default stays `3Y`. Longer history appears only after a local force-full ingest that includes daily rates.

### Non-goals

- Changing sentiment or options overview card CSS.
- Putting company cash back on options **Detail board**.
- Reconstructing Acadian, or adding GS / ETFs / MSFT / META / ORCL.
- A new page-level force-full button.
- Changing volatility OHLC `backfill_years`.
- Repairing suspicious share-count fallback prints such as TSLA 158.59 / 68.77.
- Changing China range storage, default `5Y`, or China history tables.
- A 「综合」 chip on macro overview or panels.

### Anti-goals

- Stretching leftover overview cards to fill the row.
- Auto-opening a family panel from `#/macro/{tab}`.
- Computing YoY when the year-ago value is missing, zero, or negative.
- Using page 「刷新宏观」 or 「刷新本 tab」 as the history-lengthening path. Those stay incremental.

## 3. Approaches

1. **Chosen: keep overview → panel, regroup labor/growth in the UI, restyle confirmed charts, and lengthen only the macro history floor.** Old `#/macro/growth*` hashes remain aliases. Macro ingest and cache stop using the shared 20-year floor. Page refresh stays incremental.
2. **Rejected: equalize cards only.** Leaves one-card labor/growth groups and the summary block.
3. **Rejected: raise global `backfill_years`.** Would also lengthen volatility OHLC, which this change does not own.
4. **Rejected: add a UI force-full control.** History lengthening stays the existing local CLI.

## 4. Information architecture

Visible overview tabs, in order:

`rates` → `inflation` → `labor` → `supply` → `cn`

The `labor` tab label is the combined name. `growth` is no longer a top-level tab. Family ids `labor` and `growth` stay.

| Surface | Behavior |
|---|---|
| `#/macro` | **Macro overview**. Scroll to rates. Rates chip active. |
| `#/macro/rates` `#/macro/inflation` `#/macro/supply` `#/macro/cn` | Same overview, scrolled to that group. |
| `#/macro/labor` | Overview scrolled to the employment-and-growth group. Combined chip active. |
| `#/macro/growth` | Alias of `#/macro/labor`. Combined chip active. |
| `#/macro/labor/labor` | Employment family panel. Top chips: 就业, 增长. |
| `#/macro/labor/growth` | Growth family panel. Top chips: 就业, 增长. |
| `#/macro/growth/growth` | Alias of `#/macro/labor/growth`. |
| `#/macro/{tab}/{family}` for rates, inflation, supply, cn | Unchanged panel hashes. |
| `#/macro/i/{id}` | Existing redirect into the owning family panel. Labor series land on `#/macro/labor/labor`. Growth series land on `#/macro/labor/growth`. |
| Unknown tab | `#/macro`. |
| Known tab, unknown or `ui_hidden` family | That tab’s overview hash. `#/macro/labor/cpi` → `#/macro/labor`. |
| `#/m/b/index` | Unchanged. Desktop 「数据中心」 still goes here. |

Do not auto-open `labor` or `growth` from `#/macro/labor`.

### 4.1 Overview cards

Reuse the current family-card content: title, as-of, latest, change.

Card width equals a full-row index-sentiment card on the same viewport. Use a non-stretching grid (`auto-fill` or an equivalent fixed column track). A group with 1, 2, 3, or 5 cards keeps that width; leftover space stays empty. Narrow viewports drop columns the same way sentiment does; cards on that screen stay equal and the last card does not grow.

Groups:

- rates: `us_yields`, `us_10y3m`, `us_10y2y`, `us_debt`, `us_fed_treasuries`
- inflation: `cpi`, `cpi_core`, `pce`, `pce_core`, `ppi`
- labor: two cards, `labor` titled 就业 / Labor / … and `growth` titled 增长 / Growth / …. Values stay latest `nfp_change` and `gdp_yoy`.
- supply: `market`, then the nine tickers
- cn: `margin`, `ipo`, `holder`

Missing families still render and stay clickable.

Overview has no 「刷新本 tab」.

### 4.2 Panel chrome

Rates, inflation, supply, China, employment, and growth panels: top bar is that tab’s family chips. Employment and growth share the two chips 就业 and 增长, linking to `#/macro/labor/labor` and `#/macro/labor/growth`.

US panels no longer render 「数据摘要」, the latest-value bars, the summary table, the labor thousands/percent summary panes, or 「折叠摘要」. Body starts at the first chart and its range pills. Footnotes stay under the charts. Header 「刷新本 tab」 stays.

China panels keep the chart, series buttons, weekly/monthly toggle, and history table.

No extra back-to-overview control.

Shared `macroSelectedRange` still applies to US macro and **Equity supply**. Switching family or tab does not reset it. China keeps its own range storage.

## 5. Entry points

### Home

- 「查看全部宏观」 → `#/macro`
- 利差 → `#/macro/rates/us_10y2y`
- CPI → `#/macro/inflation/cpi`
- 非农 → `#/macro/labor/labor`
- 股权净发行 → `#/macro/supply/market`
- China cards unchanged

### Search

- Combined tab names and the localized tab names 就业 / 增长 / 就業 / 增長 / 雇用 / 成長 / 고용 / 성장, plus `Labor & growth`, → `#/macro/labor`
- Family ids are case-insensitive. `labor` / `Labor` → `#/macro/labor/labor`. `growth` / `Growth` → `#/macro/labor/growth`. This keeps the existing split: localized tab names open the overview, family ids open the panel.
- Series names still open the family panel. `nfp_change` → employment panel. `gdp_yoy` → growth panel.
- Other tab names, China names, supply families, and `GOOGL` dual hits stay as in the overview-panel spec.

### Data-center mega

- 「宏观」 → `#/macro`
- Combined tab label → `#/macro/labor`, hover lists 就业 and 增长
- Rates / inflation / supply / China hover lists unchanged
- Old mega labels 就业 and 增长 are not separate top-level items

## 6. Charts

Range pills on US macro and **Equity supply**: `1M` `3M` `6M` `1Y` `3Y` `5Y` `10Y` `20Y` `ALL`. Default `3Y`. `ALL` shows every stored point. Shared range still syncs those charts.

YoY = `(current / year-ago - 1) * 100`. Monthly series use lag 12. Quarterly series use lag 4. Company discrete quarters use lag 4. Draw YoY only when the year-ago value is `> 0`. Otherwise leave a gap. Do not clip or cap the right axis.

Colors, light theme:

- primary `#1d4ed8`
- secondary `#b45309`
- tertiary `#0f766e`
- up `#15803d`
- down `#b91c1c`

Dark theme uses the existing dark tokens for the same roles.

### 6.1 Equity supply market family

Four charts, in this order:

1. **股权发行与注销**  
   Lines: 股权总发行 `eq_gross` in primary, 股权总注销 `eq_retire_gross` in secondary.  
   Bars: 股权净发行 `eq_net`, up/down by sign.  
   One billions axis.

2. **股份回购与并购注销**  
   Bars: 股份回购 `eq_buyback` in primary, 并购注销 `eq_ma` in secondary.  
   Lines on the right percent axis: 股份回购同比, 并购注销同比, same colors as their bars.

3. **IPO募资**  
   Bars: `eq_ipo` in primary. Line: 同比 in secondary on the right percent axis.

4. **增发募资**  
   Bars: `eq_seo` in primary. Line: 同比 in secondary on the right percent axis.

Keep the EFA footnote. FRED fallback wording for `eq_net` stays.

### 6.2 Equity supply company family

Two charts:

1. Title stays 经营现金流 / 资本开支 / 现金流缺口.  
   Lines: **Operating cash flow** in primary, **Capital expenditure** in secondary, CapEx still plotted positive.  
   Bars: **Cash-flow gap**, up/down by sign.  
   One billions axis.

2. Title stays 股份净发行.  
   Bars: **Net share issuance**, up/down by sign.  
   Line: 同比 in tertiary on the right percent axis.

Tooltip on a **Net share issuance** bar names the method for that quarter:

- `sec_net`: SEC `NetCommonStockIssuance`
- `sec_legs`: issuance proceeds minus repurchase payments
- `share_price`: share-count change times period-end price
- `yahoo`: Yahoo `Net Common Stock Issuance`

If the stored file has no method yet, tooltip shows the existing `sec` / `yahoo` source only. After the next company-cash refresh, methods are stored per quarter. SPCX with no issuance series keeps the empty state.

Company footnote stays.

### 6.3 Other US macro families

Keep current chart types. Only the summary block goes away, and `ALL` is added to the range pills.

## 7. History and refresh

Macro ingest, company-cash cache trim, and US macro display trim use the source-available history, not `settings.backfill_years`. Volatility OHLC keeps `backfill_years = 20`.

Known source starts used as the lower bound check:

- EFA quarterly: 1996 Q4
- EFA monthly IPO/SEO: 1994-01
- CPIAUCSL: 1947-01
- PAYEMS: 1939-01
- GDPC1: 1947-01
- Company cash: whatever SEC / Yahoo reconstruction returns
- China: unchanged local history; already has `ALL`

If a macro series has no local parquet, the first ingest — including the first page 「刷新宏观」 or 「刷新本 tab」 on an empty store — seeds source-available history, the same window `--force-full` uses. After parquet exists, page 「刷新宏观」 and panel 「刷新本 tab」 stay incremental. They do not prepend years before the current first local date.

Employment or growth panel 「刷新本 tab」 refreshes both labor and growth series. Rates panel refresh still skips daily yields. Supply panel refresh stays EFA + nine company files. China panel refresh stays China-only. Header 「刷新宏观」 stays non-daily US macro + supply + China.

To lengthen local history, run:

```text
python -m jobs.macro_refresh --force-full --all
```

`--all` is required because rates charts use daily series that header 「刷新宏观」 does not fetch. Rebuild (`WEB4_BOARD_REFRESH_INGEST=0`) rewrites cache from local parquet only.

On a machine that already has the ~20-year parquet, `ALL` stays on that window until `--force-full --all` finishes. A fresh empty store does not need that extra step after its first ingest.

## 8. Copy and i18n

Update `en`, `zh-CN`, `zh-TW`, `ja`, `ko` together.

| key | zh-CN | zh-TW | en | ja | ko |
|---|---|---|---|---|---|
| combined tab | 就业和增长 | 就業和增長 | Labor & growth | 雇用と成長 | 고용과 성장 |
| issuance combo title | 股权发行与注销 | equivalent | equivalent | equivalent | equivalent |
| buyback/M&A combo title | 股份回购与并购注销 | equivalent | equivalent | equivalent | equivalent |
| YoY legend suffix | 同比 | 同比 | YoY | 前年比 | 전년비 |

Family card labels 就业 / 增长 stay. Do not use 「股票供应」. Do not use 「自有现金流」.

## 9. Docs

Update `README.md` macro navigation, range, and refresh sentences. Update `docs/data_ingest/CURRENT.md` so the macro floor is no longer described as the shared 20-year `backfill_years`, and so `--force-full --all` is the history-lengthening path. Glossary already reflects the combined tab, chart-first panels, and **Net share issuance** reconstruction order. ADR-0006 records the IA and history-floor change.

## 10. Success

- Macro overview cards match index-sentiment full-row width, including labor/growth, China, and leftover cards.
- One 「就业和增长」 tab, two cards, two panels, old growth hashes still work.
- `#/macro/inflation/cpi` and every other US macro panel open on charts, with no summary block.
- Market family shows the four confirmed charts. Company family shows the two confirmed charts.
- YoY gaps when year-ago `<= 0`.
- `ALL` is present; default remains `3Y`.
- After `--force-full --all`, EFA quarterly can start at 1996 Q4 and CPI can start at 1947, subject to source data.
- Options GOOGL still has no cash charts.
- China tables remain.

## 11. Left to the builder

- Exact CSS that locks card width without stretching leftovers.
- Whether unused summary render helpers are deleted or left unrouted.
- Internal names of the issuance-method column and YoY cache fields.
- Test file split, as long as hashes, aliases, card width, search, mega, refresh scope, chart series, YoY gaps, `ALL`, and the unchanged China/options surfaces are covered.
- How BEA/Census payloads that ignore `start` are trimmed once the display floor lifts.
