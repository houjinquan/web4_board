# web4_board

Board for volatility, macro, options, and strategy overlays. Terms below are the shared language for refresh, detail views, and data modes.

## Language

**Detail board**:
The detail view for one focused instrument — a market or an options ticker — including its K-line charts, strategy-return panel, and peer compare. Specialty chrome (hero/margin vs OAS) sits behind adapters; the shared lifecycle is one module.
_Avoid_: detail page, instrument view, twin board

**Term ratio**:
The ratio of headline 30-day VIX to a tenor VIX series (`VIX / tenor VIX`) on the S&P term **Detail board**, aligned on common trading days.
_Avoid_: tenor-over-VIX ratio, term spread, VIX slope

**Term structure**:
The ordering of S&P 500 implied volatility across maturities (`1D`, `9D`, `VIX`, `3M`, `6M`, `1Y`) on the S&P term **Detail board**. Classified as **Contango** when `VIX < VIX3M`, **Backwardation** (short: `Back`) when `VIX > VIX3M`, and **Flat** when equal.
_Avoid_: VIX curve shape, vol slope (when naming the Contango/Backwardation state)

**Strategy overlay**:
The primary strategy identity selected on a **Detail board** — it drives chart markers/holds/bands and which packed return curve is primary. Distinct from return-curve compare overlays, which only add sibling curves.
_Avoid_: overlay mode, strategy profile (as the umbrella name), chart strategy

**Window packing**:
Turning a strategy book (and range windows) into per-range packs — curve, metrics, trades, position — stored under `strategy_windows`. **Strategy overlay** catalog and family→builder dispatch belong with this process.
_Avoid_: packed returns (as a product name), window simulate (the lower simulator step alone)

**RefreshMode**:
Whether a refresh job may pull external market data (**Ingest**) or may only rebuild board caches from local parquet (**Rebuild**). Chosen by the deploy environment, not by the page the operator clicked.
_Avoid_: sync mode, offline mode, cache-only flag (as a product name)

**Ingest**:
The **RefreshMode** that fetches from external sources (Yahoo, Cboe, Investing, iFinD, AKShare, etc.) before writing parquet and board cache.
_Avoid_: refresh (alone), download, pull

**Rebuild**:
The **RefreshMode** that reads existing local parquet (and related stores) and rewrites board JSON cache without calling external market sources.
_Avoid_: recompute-only, cache refresh (ambiguous with **Ingest**)

**Options price refresh**:
The job that updates option underlier OHLC for the price universe and then writes the options board cache. Under **Ingest** it upserts Yahoo prices into `web4_option` parquet first; under **Rebuild** it only runs the cache write.
_Avoid_: options rebuild (ambiguous), OAS refresh (OAS is a separate lane)

**VolRefreshPlan**:
The single plan for a volatility refresh job: which markets, whether rates/margin/sync run, force/skip steps, and **RefreshMode**. HTTP preview and job execution both come from this plan.
_Avoid_: refresh request body (the HTTP DTO), refresh status (progress only)

**Refresh lane**:
One independently runnable refresh channel — vol, macro, or **Options price refresh** — each with its own **RefreshJobStatus** file and cancel path. The operator menu may start one lane or sequence several; **RefreshMode** is not chosen per lane click.
_Avoid_: refresh family, refresh page, refresh kind (as the lane name)

**RefreshJobStatus**:
The shared progress/cancel/reconcile module for a **Refresh lane**, parameterized by status filename. Each lane keeps its own status file and cancel exception.
_Avoid_: refresh last (the finished-run summary file), lock file

## Strategy overlays

**P_V_LINK**:
The price×volatility narrative strategy on a market: six mutually exclusive narratives drive three **Strategy books** (short-only, long-only, and long-short).
_Avoid_: strategy1, 策略1

**B_V_LINK**:
The index-board sleeve that stays long the index while the **P_V_LINK** long book is on, and otherwise holds Berkshire B as the alternate sleeve.
_Avoid_: BRK rotate, index-BRK pair (as the strategy name)

**Inverse-leg pair**:
A **P_V_LINK** market paired with a hidden inverse ETF (`YINN`/`YANG`, `UPRO`/`SPXU`, `TQQQ`/`SQQQ`) whose short signals in the long-short and short-only **Strategy books** go long the inverse ETF instead of shorting the main ETF. The inverse ETF is not displayed as a standalone market or price series.
_Avoid_: short-leg proxy, reverse ETF market, fourth overlay

**Signal follower**:
A market whose **P_V_LINK** narratives and **Strategy books** follow a designated leader market (aligned to next local open), while keeping its own underlier price, volatility, percentiles, and Donchian levels. Updating a leader must cascade cache rebuilds to its followers.
_Avoid_: proxy market, copied market, inherited ticker

**Strategy book**:
One ledger of positions for a **Strategy overlay** — for **P_V_LINK**, short-only, long-only, or long-short.
_Avoid_: account, ATR ledger (retired), overlay token (the UI id)

**Signal day**:
The bar whose close (and same-bar features) forms the narrative and desired position. Chart markers for **P_V_LINK** / **B_V_LINK** stay on the **Signal day**.
_Avoid_: trade day, fill day (those name **Execution day**)

**Execution day**:
The earliest session open at which a position change from a **Signal day** is assumed filled — next open for **P_V_LINK**; per-leg next open for **B_V_LINK**.
_Avoid_: signal day, marker day

**Return window**:
A calendar slice of a single full-history equity path used for display metrics. Pre-window positions stay on the path. A plain **Return window** is in-sample unless labeled as an **OOS window**.
_Avoid_: independent backtest, ALL-range restart

**OOS window**:
A held-out **Return window** reserved for reporting only — not for choosing **P_V_LINK** tune parameters. First cut: the last two calendar years of the sample.
_Avoid_: test set (ambiguous with unit tests), validation window (when meaning the tunable slice)

**Cost stress**:
Replaying the same signals under harsher trading assumptions (higher fees and/or later fills) without changing narratives or books. Board default curves stay on the baseline fee.
_Avoid_: live risk limit, scenario PnL (as the product name)

**Adjusted underlier**:
Split- and dividend-adjusted OHLC for the market underlier used by board strategies. Volatility index series are not adjusted this way.
_Avoid_: raw Yahoo close (as the board underlier default), Adj Close column (implementation detail)

## Macro observation

**Equity supply**:
The US macro tab for equity issuance. It is a peer of rates, inflation, the combined employment-and-growth tab, **Capital expenditure tab**, and China macro. Its **Macro overview** group lists the market family, then one family per tracked nonfinancial stock.
_Avoid_: 股票供应 (as the tab name), Acadian net-issuance share-of-cap, **Capex guidance** / **Capex forecast** charts

**Equity supply market family**:
The default **Equity supply** family: US nonfinancial-corporate net issuance, gross issuance, buybacks, M&A retirements, and monthly IPO/SEO flows.
_Avoid_: all-market public equity supply, Acadian share-of-cap

**Equity supply company family**:
An **Equity supply** family for one tracked stock: discrete-quarter **Operating cash flow**, **Capital expenditure**, **Cash-flow gap**, and **Net share issuance**. The tracked set is the options chips minus ETFs and GS, plus META, MSFT, and ORCL. These families keep the historical cash and issuance charts; they do not carry **Capex guidance** or **Capex forecast** charts.
_Avoid_: options Detail board cash panel, fundamentals, capex-tab forecast panel

**Capital expenditure tab**:
The US macro tab for company **Capital expenditure**, including completed spend, **Capex guidance**, and **Capex forecast**. It is a peer of **Equity supply**. Its families are a six-company compare family, then AMZN, GOOGL, META, MSFT, ORCL, and SPCX.
_Avoid_: drawing these charts on **Equity supply**, hyperscaler capex as an equity-supply family

**Macro overview**:
The data-center macro landing. Tab chips scroll among groups, and each group lists that tab’s family cards. Employment and growth share one group with two family cards. Charts open on a **Macro family panel**, not on this landing.
_Avoid_: Macro stack, macro hub, stacked macro page

**Macro family panel**:
The macro chart view for one family. Rates, inflation, employment and growth, **Equity supply**, the **Capital expenditure tab**, and China macro switch sibling families from the top chips. The panel body is the family charts; US macro no longer opens with a summary table.
_Avoid_: Detail board, stacked macro section, in-panel family pill row, data summary

## Company cash and issuance

**Operating cash flow**:
Cash generated by a company's operations in a reporting period, before capital expenditure.
_Avoid_: 自有现金流, free cash flow (that is after **Capital expenditure**)

**Capital expenditure**:
Cash spent on property, plant, equipment, and similar productive assets in a reporting period.
_Avoid_: investing cash flow (broader), **Capex guidance**, **Capex forecast**

**Capex guidance**:
A dollar **Capital expenditure** outlook the company itself has published for a named period. It is not completed spend and not an outside estimate.
_Avoid_: 2030 plan, consensus, analyst estimate, **Capex forecast**

**Capex forecast**:
An external, sourced estimate of future **Capital expenditure**, including multi-year paths such as public 2030 charts. Distinct from **Capex guidance**.
_Avoid_: company guidance, actual **Capital expenditure**

**Cash-flow gap**:
**Operating cash flow** minus **Capital expenditure** for the same period. Negative means operations did not cover capital spending.
_Avoid_: free cash flow (when the product name is the gap), surplus cash

**Net share issuance**:
Dollar value of a company's equity issued minus equity retired in a reporting period. Positive means the company is a net seller of shares to the market. It is reconstructed, in order, from the SEC net-issuance fact, issuance proceeds minus repurchase payments, then share-count change times period-end price.
_Avoid_: share-count change alone (that is only the fallback when dollar issuance is missing), dividends
