# Per-market history floor for VIX / VIXMO (1990) and BRK-B (1996)

`us_spx_vix` and `us_spx_vixmo` override the shared 20-year `backfill_years` via an optional per-market `history_start: "1990-01-02"` in `config/markets.json` (honored by `incremental_start` and `heal_start`), and the **B_V_LINK** sidecar `brk_b.parquet` seeds from `1996-05-09` (Class B IPO). Cboe back-calculated the post-2003 SPX model-free VIX formula to `1990-01-02`, so extending only these two markets unlocks 2000 dot-com bubble research without lengthening all other volatility markets (whose Cboe term/index series start in 2006–2022 anyway).

## Considered Options

- Raise global `backfill_years` to 36+ — rejected; widens every market's backfill window even though only `VIX` and `VIXMO` have pre-2006 Cboe data.
- Start `VIX` at `1992-01-02` to skip 1990–1991 flat OHLC (`O=H=L=C`) — rejected; keeping 1990–1991 lets those 505 close-valid rows serve as **P_V_LINK** warmup and trailing-percentile seed before real intraday OHLC begins in 1992.
- Splice `BRK-A` onto `BRK-B` before `1996-05-09` — rejected; avoid synthetic cross-share-class stitching, so **B_V_LINK** stays cash before Class B existed and rotates normally across the 2000 bubble.
- One-off manual backfill without persisting `history_start` — rejected; any future `backfill` **Ingest** calls `replace_bars` and would silently truncate 1990–2006 back to 20 years.

## Consequences

- `us_spx_vix` is `SPX_LEADER_ID`; extending its history back to 1990 changes its 2006–2009 warmup and trailing-percentile signals, so follower caches (`us_dji_vxd`, `us_ndx_vxn`, `us_rut_rvx`, `us_efa_vxefa`, `jp_n225_jniv`) and `summary.json` must be rebuilt together.
- Amends ADR-0006's blanket 20-year volatility floor to allow explicit per-market `history_start` overrides.
