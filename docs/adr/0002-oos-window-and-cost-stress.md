# OOS window and cost stress (first cut)

**P_V_LINK** validation adds a labeled **OOS window** (last two calendar years) for report-only metrics; `#/tune` keep stays soft — OOS is shown but must not drive parameter selection. **Cost stress** lives on the backtest CLI path: baseline 5 bp next-open, plus 2×/3× fee and +1 bar fill delay, without changing signal logic; board default curves remain baseline. **B_V_LINK** joins fee/delay stress; it does not get its own tune OOS card.

## Considered Options

- Hard-block keep when OOS looks better — deferred; soft labeling first.
- Full walk-forward this same change — deferred to a later round.
- Put stress multipliers on the detail-board primary curve — rejected so research display stays one baseline truth.
