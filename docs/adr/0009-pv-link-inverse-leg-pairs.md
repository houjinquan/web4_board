# P_V_LINK inverse-leg pairs execute short signals via hidden inverse ETFs

For leveraged ETF markets on the US equity board (`YINN`/`YANG`, `UPRO`/`SPXU`, `TQQQ`/`SQQQ`), **P_V_LINK** replaces direct shorting of the bull ETF in-place: the `long-short` and `short-only` **Strategy books** go long the paired inverse ETF on short signals and hold cash on `flat`, warmup, or missing-price bars, while `long-only` stays bull-ETF / cash. Both legs fill on the same NY next open at 5 bp per side on **Adjusted underlier** prices across the board, `backtest` CLI (including **Cost stress**), and `#/tune`, while the inverse ETF stays hidden from the UI and Buy & Hold remains the displayed bull ETF.

## Considered Options

- Short the 3× bull ETF directly — rejected; leveraged ETF borrow/path mechanics make buying the paired inverse ETF the intended real-world execution.
- Add a separate fourth **Strategy overlay** (like **B_V_LINK**) — rejected; for these markets the inverse ETF is the canonical short leg of **P_V_LINK**, not an optional alternate sleeve.
- Expose `YANG` / `SPXU` / `SQQQ` as standalone board markets — rejected; they clutter the US equity board when only the bull ETF price series is meant to be displayed.
