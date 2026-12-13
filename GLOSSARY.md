# web4_board

Board for volatility, macro, options, and strategy overlays. Terms below are the shared language for refresh, detail views, and data modes.

## Language

**Detail board**:
The detail view for one focused instrument — a market or an options ticker — including its K-line charts, strategy-return panel, and peer compare. Specialty chrome (hero/margin vs OAS) sits behind adapters; the shared lifecycle is one module.
_Avoid_: detail page, instrument view, twin board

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
