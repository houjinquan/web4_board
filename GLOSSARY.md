# web4_board

Board for volatility, macro, options, and strategy overlays. Terms below are the shared language for refresh and data modes.

## Language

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

**RefreshJobStatus**:
The shared progress/cancel/reconcile module for a refresh lane (vol, macro, or options prices), parameterized by status filename. Each lane keeps its own status file and cancel exception.
_Avoid_: refresh last (the finished-run summary file), lock file
