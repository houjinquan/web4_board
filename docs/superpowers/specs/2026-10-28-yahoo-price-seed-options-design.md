# Yahoo price seed for options chips — Design

**Date:** 2026-10-28  
**Status:** Approved via grilling (Q1–Q12)

## Problem

`oas_daily_tickers.json` lists 12 chips. OAS Daily parquet exists for all 12, but main `web4_option/data/parquet/{TICKER}.parquet` exists only for 7. `refresh_option_prices` **skips** tickers with no stored dates, so Yahoo never runs, board cache never writes, and the main price chart 404s for GOOGL/AAPL/IBM/GS/AMZN.

Directory layout is **not** the root cause: main store is already flat under `data/parquet/`; `data/{TICKER}/` is an optional workspace. OAS History is a separate lane.

## Goals

1. Chip list tickers without main parquet get a **Yahoo-seeded** price parquet and a board options cache so the **main price chart** renders.
2. Keep OAS Daily and main parquet as **separate schemas/paths**.
3. Treat OptionCharts as **historical / write-abandoned**; price path is Yahoo-only going forward.
4. No directory mega-move this round.

## Non-goals

- Merging OAS into main parquet or feeding P_OPTION_LINK from OAS/Longbridge.
- Deleting or relocating `data/{TICKER}/` workspaces.
- Restoring OptionCharts ingest.

## Decisions

| Topic | Choice |
|-------|--------|
| Success metric | Main price chart works for new chips |
| Schema lanes | Keep `data/parquet/` and `data/oas_daily/parquet/` separate |
| Missing main parquet | Yahoo seeds with `settings.backfill_years` depth |
| Workspace folders | Optional; not admission criteria |
| OptionCharts | No new writes; frozen historical columns OK |
| Chip list | Single `oas_daily_tickers.json` |
| Price-only UI | Draw OHLC; option features degrade |
| Strategies | Donchian/Turtle from OHLC; P_OPTION_LINK empty without option universe |
| Daily refresh | Yahoo seed/upsert → board cache → best-effort OAS |
| Delivery scope | Seed + cache + UI degrade; no store merge |

## Behavior

### `refresh_option_prices`

- If stored frame has dates: unchanged overlap start (`min(Date) - 7d`).
- If stored frame absent/empty: **seed** — call Yahoo from `today - backfill_years`, `upsert_price_columns`, mark `ok` (not `skipped`).
- Read exceptions that are not “empty store” may still skip/fail as today; empty DataFrame from `read_stored_frame` is the seed signal.
- Option columns are not required and not refreshed.

### Cache / API

- After successful seed/upsert, `write_options_cache` for that ticker (existing `run_options_rebuild` path).
- `missing: false` when `close` rows exist (already true in `build_ticker_cache`).
- Price-only rows keep `option_missing: true`; signals stay empty/FLAT.

### Frontend

- Chip not in `summary.missing` once cache file has `missing: false`.
- Footnote for price-only (all `option_missing` or no option universe): new i18n key, not “缓存缺失”.
- Keep prior fix: price-series 404 still loads OAS History.

## Verification

- Unit: no-parquet ticker → Yahoo called with backfill start → parquet + `ok`.
- Unit: existing parquet still uses min-date − 7d.
- Integration: rebuild GOOGL → `GET /api/options/GOOGL?range=ALL` 200 with dates; OAS history still 200.
- Manual: GOOGL main chart shows Price; strategy P_OPTION_LINK empty; Donchian selectable with channels.
