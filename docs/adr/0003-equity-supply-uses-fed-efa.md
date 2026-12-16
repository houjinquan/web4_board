# Equity supply uses Fed EFA, not Acadian

**Equity supply** tracks US nonfinancial-corporate issuance and retirement from the Federal Reserve EFA files (quarterly net/gross issuance, buybacks, M&A retirements, monthly IPO/SEO). FRED Z.1 net issuance is the fallback for the net series only. The Bloomberg/Acadian “public equity +4.8% of market cap” series is private (Bloomberg + CRSP) and is not reconstructed.

## Considered Options

- Rebuild an Acadian-style market-cap net issuance share — rejected; it needs a maintained all-US equity universe and still would not match Acadian’s published figure.
- FRED Z.1 net issuance alone — rejected as the primary; it lacks the EFA decomposition and monthly IPO/SEO the tab is meant to show.
