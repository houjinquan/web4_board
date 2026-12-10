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
