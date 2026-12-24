# Macro uses one labor/growth tab, chart-first panels, and a longer macro history floor

Employment and growth share one **Macro overview** tab and two **Macro family panel**s. US macro panels open on charts and no longer show the summary table. Macro ingest and display may keep source-available history, while volatility OHLC stays on the shared 20-year `backfill_years` by default (per-market `history_start` overrides are governed by ADR-0008). An empty macro store seeds that longer window on first ingest. After parquet exists, page macro refresh stays incremental; lengthening already-seeded local history is a local `--force-full --all`.

## Considered Options

- Keep separate labor and growth tabs and only equalize card width — rejected; each group still had one stretched card, and the overview stayed uneven.
- Raise global `backfill_years` — rejected; that would also lengthen volatility OHLC.
- Add a page force-full button — rejected; the existing local CLI already owns full rebuilds.
