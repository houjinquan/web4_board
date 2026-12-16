# Equity supply and Macro stack

**Date:** 2026-12-16  
**Status:** confirmed (grill-with-docs)  
**Repo:** `web4_project/web4_board`  
**ADRs:** `docs/adr/0003-equity-supply-uses-fed-efa.md`, `docs/adr/0004-company-cash-lives-under-equity-supply.md`

Add a peer US macro tab, **Equity supply** (中文 **股权供应**), and change `#/macro` from a card hub into a **Macro stack** aligned with `#/m/b/index` navigation: one page, chips scroll to a section, default section is rates.

## 1. Goals and non-goals

### Goals

- Observe US equity supply next to rates, inflation, labor, and growth.
- Drill from market-wide Fed flows into nine tracked stocks’ discrete-quarter cash and net share issuance.
- Keep options detail pages as price + OAS + strategy returns.

### Non-goals

- Reconstruct Acadian net-issuance / market-cap share.
- SPAC aggregates, GS, SPY, QQQ, or article-only names (MSFT, META, ORCL).
- Company cash charts or jump links on options **Detail board**.
- A fourth refresh lane.

## 2. Information architecture

| Surface | Behavior |
|---|---|
| `#/macro` | **Macro stack**. Scroll to rates. No hub cards. No 「综合」 chip. |
| `#/macro/{tab}` | Same stack, scrolled to that section. `#/macro/cn` is the China section. |
| `#/macro/supply` | Stack scrolled to **Equity supply**, family `market`. |
| `#/macro/supply/{family}` | Stack scrolled to **Equity supply**, that family open. Company families use ticker ids (`GOOGL`). |
| `#/macro/rates/{family}` etc. | Unchanged family deep links; stack shows that section and family. |
| `#/macro/i/{id}` | Existing redirect into tab/family. |
| Options `#/options/{ticker}` | No company-cash block. |

**Macro stack** section order and chips:

`rates` → `inflation` → `labor` → `growth` → `supply` → `cn`

Rates, inflation, and **Equity supply** keep in-section family pills. Labor and growth stay single-family stacks. China keeps its existing margin / IPO / holder pills.

Data-center mega lists the new tab and links `#/macro/supply`. Home 「查看全部宏观」 stays `#/macro`.

Home US macro cards add one net-issuance card (latest **Equity supply market family** net issuance) linking to `#/macro/supply/market`. Existing spread / CPI / NFP cards stay.

## 3. Equity supply families

Default family: `market`. Label: 全市场 / Market.

Company families, chip order after dropping ETFs and GS:

`USAR`, `MP`, `RKLB`, `SPCX`, `TSLA`, `GOOGL`, `AAPL`, `IBM`, `AMZN`

Pill labels are the tickers.

### 3.1 Market family

Source of truth: Fed EFA CSV

- Quarterly: `https://www.federalreserve.gov/releases/efa/equity-issuance-retirement-quarterly-historical.csv`
- Monthly: `https://www.federalreserve.gov/releases/efa/equity-issuance-retirement-monthly-historical.csv`

Series (display unit: billions USD, quarterly or monthly flow, not SAAR):

| id | EFA column | frequency |
|---|---|---|
| `eq_net` | Issuance, Net | quarterly |
| `eq_gross` | Issuance, Gross | quarterly |
| `eq_retire_gross` | Retirement, Gross | quarterly |
| `eq_buyback` | Retirements, Repurchases | quarterly |
| `eq_ma` | Retirements, Mergers and Acquisitions | quarterly |
| `eq_ipo` | Issuance, IPO | monthly |
| `eq_seo` | Issuance, SEO | monthly |

FRED `BOGZ1FA103164155Q` is fallback for `eq_net` only. Convert SAAR millions to quarterly billions (`value / 4 / 1000`) before display. Decomposition and IPO/SEO have no FRED fallback.

Charts: one bar chart per series (same stacked-family pattern as labor/growth history charts). Summary table: latest, previous, change, as-of.

Footnote must say: Fed EFA; US nonfinancial corporates, excluding eREITs; quarterly/monthly dollar flows; **not** Acadian share-of-market-cap. If `eq_net` came from FRED, say so and that the other series remain EFA-only.

### 3.2 Company family

Two charts, both in billions USD, discrete fiscal quarters, x = fiscal period end date:

1. Grouped bars: **Operating cash flow**, **Capital expenditure** (positive cash spent), **Cash-flow gap** = OCF − CapEx.
2. Bars: **Net share issuance**. Positive = company is a net seller of shares.

Primary source: SEC `companyfacts` (`data.sec.gov`), declared User-Agent. Reconstruct discrete quarters from YTD cash-flow facts: Q1 as reported; Q2 = H1 − Q1; Q3 = 9M − H1; Q4 = FY − 9M. If a discrete quarter cannot be reconstructed, leave a gap.

CapEx tags, first hit wins: `PaymentsToAcquirePropertyPlantAndEquipment`, then `PaymentsToAcquireProductiveAssets` (AMZN).

Net share issuance: prefer cash-flow net issuance (`Net Common Stock Issuance` or issuance proceeds minus repurchase payments). If the dollar series is missing, fallback = change in shares outstanding × period-end price.

Yahoo fundamentals / shares history is fallback only when SEC fails for that ticker. Yahoo history is short; footnote must say so.

Missing quarter: plot available points, leave gaps. If the whole ticker has no usable series, show empty state. Do not forward-fill.

SPCX short history is valid; show what exists.

Signed bars (`eq_net`, **Cash-flow gap**, **Net share issuance**): existing macro up/down colors (non-negative = up color). Other flow bars: single color.

Range pills: shared `macroSelectedRange`, default `3Y`, same `MACRO_RANGES` as other macro charts.

## 4. Refresh

**Equity supply** (EFA + nine company facts) rides the **macro** refresh lane.

- Header 「刷新宏观」 and **Macro stack** 「刷新本 tab」 refresh all US macro tabs including `supply`, plus China.
- No per-ticker cash refresh control.
- Options price refresh does not fetch company cash.
- **Rebuild** (`WEB4_BOARD_REFRESH_INGEST=0`) rebuilds cache from local parquet only; no EFA/SEC/Yahoo calls.
- SEC requests send a declared User-Agent.

## 5. Search

Header search keeps grouped results. `GOOGL` / `SPCX` / … appear in:

- Macro → `#/macro/supply/{TICKER}`
- Options → `#/options/{TICKER}`

Also searchable: 股权供应 / Equity supply / 全市场 / Market.

## 6. Copy and i18n

Update `en`, `zh-CN`, `zh-TW`, `ja`, `ko` together.

| key | zh-CN | en |
|---|---|---|
| `tabs.supply` | 股权供应 | Equity supply |
| `macro.families.market` | 全市场 | Market |

Company family labels are the ticker in every language.

Do not use 「股票供应」 as the tab name. Do not use 「自有现金流」; use 经营现金流.

## 7. Success

- `#/macro` shows the stack, rates first, China pills present.
- **Equity supply** families switch like rates.
- Market charts match EFA columns and units.
- GOOGL company family shows two charts when SEC data exists.
- Options GOOGL detail has no cash charts.
- Search returns both macro and options hits for GOOGL.
