# P_V_LINK next-open returns and adjusted underliers

Board **P_V_LINK** return windows and CLI/tune share one execution truth: **Signal day** close forms the position; fill on the next open at 5 bp per side; **Return window** slices carry pre-window positions. Underlier OHLC for board markets is **Adjusted underlier**; volatility indices stay unadjusted; re-ingest overwrites parquet so raw and adjusted history are never mixed. Donchian, Turtle, MSTR pair, and options signal windows keep their existing simulators.

## Considered Options

- Keep detail-board close-to-close 2 bp alongside next-open 5 bp (previous intentional split) — rejected because UI optimism misled research decisions.
- Change `simulate_marker_window` globally — rejected so Donchian / MSTR / options stay untouched.
- Defer Yahoo adjustment — rejected; false pulses from splits/dividends corrupt **P_V_LINK** features.
- Build walk-forward / OOS this same change — deferred; **Return window** remains an in-sample slice until a later validation track.
