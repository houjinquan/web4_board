# Options universe + OAS CLI + Web prices-only — design

**Date:** 2026-10-30  
**Status:** Confirmed (grill)  
**Supersedes (partial):** `2026-10-29-options-price-history-refresh-split-design.md` — Web **history refresh** UI/API is **out of scope**; OAS is CLI-only. Prices refresh remains a first-class Web job and expands beyond chips.

## Problem

Options History (OAS Daily) is useful, but the chip list is only 12 tickers and Web「刷新期权」bundles Yahoo + best-effort OAS. Pulling S&P 500 ∪ Nasdaq-100 ∪ custom names needs a clear universe, polite CLI seed/incr, and Web that never hammers OAS.

## Decision summary

| Topic | Choice |
|-------|--------|
| Universes | Four JSON lists under `web4_option/config/`: `universe_sp500.json`, `universe_ndx100.json`, `universe_custom_stocks.json`, `universe_custom_etfs.json` |
| Chips / tabs | `option_chips.json` (migrated from `oas_daily_tickers.json`); **must be ⊆** deduped union of the four; then remove/rename old file |
| Index membership | `--refresh-universe` from Wikipedia; on failure keep prior file; document in `web4_board/docs/data_ingest/CURRENT.md` |
| Custom lists | Manual only; not updated by `--refresh-universe` |
| Dedup | One fetch/store per ticker; `--market` may be multi-valued or `all` |
| OAS | CLI only: `--mode seed\|incr`, `--market`, print deduped count, default `--sleep 1.5`, optional `--daily-limit`, require `--yes` before HTTP, resume list on 429/challenge |
| Seed default | One-shot full selected markets (no default daily cap); `--daily-limit` optional |
| Incr default market | `all` if `--market` omitted |
| Web refresh | **Prices only** (Yahoo → main parquet → board cache); universe = same deduped union as OAS `all`; background job + progress/cancel |
| Web history refresh | **Not exposed** (no menu, no detail ↻ 历史, no `/refresh/history` routes in v1) |
| Stamps | Prefer `options_prices` (migrate legacy `options` → prices). No Web `options_history` job/stamp required in v1 |
| Scheduling | CLI + CURRENT.md cron examples only; no in-repo timer |
| Overlap estimate | ~580±30 tickers after SP500∪NDX∪customs; ~15–20 min OAS seed @ 1.5s sleep |

## Non-goals (v1)

- Official OAS API key
- In-repo cron/systemd
- Expanding chips UI beyond reading `option_chips.json`
- Multi-year OAS backfill beyond public ~252-day window
- Web OAS / history refresh family from the 2026-10-29 plan

## Migration note

Initial chips = current 12 symbols. Place `SPY`/`QQQ` in `universe_custom_etfs.json`; remaining equities in `universe_custom_stocks.json`; seed empty-or-placeholder SP500/NDX files until first `--refresh-universe` (or commit Wikipedia snapshot in the same change).
