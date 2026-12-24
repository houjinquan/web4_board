# Equity supply / Macro stack — native execution ledger

BASE SHA: `7294e3b165bcdcd25097406b0e7937421db4e941`

## Tasks

- Task 1–8: complete (prior session)
- Task 9: complete. README / CURRENT.md / GLOSSARY aligned. Focused set: 67 passed, 13 known `test_i18n.py` UI-contract failures. Full suite: 19 failed, 605 passed — same known set (`test_refresh_last_is_compact_help_after_menu`, 13 i18n UI contracts, investing_hk x2, OAS overlay, tune keys, vol gap fill). Browser: `#/macro` rates-first stack, 股权供应 chip, China pills, GOOGL two charts, collapse keeps GOOGL, TSLA 10Y issuance 2022-09-30 empty (max 158.59), options GOOGL no cash, search GOOGL dual hits, home `#/macro/supply/market`.

## Rulings

- Ruling: work stayed on current master; no commit unless asked — isolated worktree was not requested — cost if wrong: the feature stays mixed with later master work.
- Ruling: company families are synthesized in the macro cache rather than stored as FRED `macro.json` indicators — SEC/Yahoo parquet is not a FRED series — cost if wrong: family routing would look for missing indicator caches.
- Ruling: FRED SAAR conversion lives in `fetch_one_provider` — fallback must convert before upsert — cost if wrong: `eq_net` could mix SAAR millions with EFA billions.
- Ruling: FY-only cash-flow facts emit one annual observation — discrete reconstruction has no intra-year YTD points — cost if wrong: annual filers would disappear from company charts.
- Ruling: Aliyun supply relpaths include synthesized family JSON and company_cash parquet — remote cache cannot rebuild company families from FRED raws alone — cost if wrong: Aliyun supply company pages would be empty after sync.
- Ruling: `resolve_macro_family_id("GOOGL")` returns GOOGL — search and hash routing need the ticker family id — cost if wrong: GOOGL search would land on market.
- Ruling: company cash is skipped on daily-only `refresh_all_macro` — daily vol/rates refresh must not fetch SEC/Yahoo cash — cost if wrong: daily jobs would hit SEC and Yahoo.
- Ruling: `MacroRefreshRequest` also accepts `cn` — China remains a macro refresh target — cost if wrong: China-only refresh posts would 422.
- Ruling: header cash refresh lives in the orchestrator after EFA and before China — one macro lane, stable order — cost if wrong: cash could run twice or skip China.
- Ruling: Task 6/8/9 remain complete despite the pre-existing 13 `test_i18n.py` UI-contract failures — those assertions were already red before this feature — cost if wrong: a real new i18n regression could hide among those 13.
- Ruling: `rebuild_macro_tab_cache("supply")` inserts a missing supply group before `cn` — tab refresh previously appended after China — cost if wrong: summary group order could still drift for other new tabs.
- Ruling: supply overview bars key off `family_id` because company families share `primary_series_id=net_share_issuance` — otherwise every ticker labeled USAR — cost if wrong: click-to-scroll ids could diverge from rates series ids.
- Ruling: Macro stack 「刷新本 tab」 is a full macro refresh (US including supply + China) — spec line for stack tab refresh — cost if wrong: admins refreshing from a scrolled section would miss other macro tabs.
- Ruling: hash remains the family source of truth on stack rerender — collapse/scroll must not drop GOOGL back to market or rates — cost if wrong: family deep links would reset while using the rest of the stack.
- Ruling: split-like share jumps skip issuance fallback rather than plot billion-scale split artifacts — TSLA 2022-Q3 became 556.35 billions from 3-for-1 share math — cost if wrong: a true issuance quarter that happens to match a split ratio would show as a gap.

## Final review

Reviewer: [Review equity supply stack](25588e2e-9f6a-40e5-a04a-e48bedd65996). Verdict was Request changes. One fix pass, no second review.

- Final: fixed split-blind share-count fallback — `test_share_count_fallback_skips_split_like_share_jumps` RED→GREEN; live TSLA 2022-09-30 issuance is empty; 10Y chart max 158.59.
- Final: fixed Macro stack 「刷新本 tab」 hidden — `test_macro_stack_shows_tab_refresh_and_full_macro_intent`. Anonymous session cannot click the admin menu; source/test only.
- Final: fixed stack tab refresh scoped to one section — same UI contract; `intentForCurrentTab` returns `{ kind: "macro", force: false }`.
- Final: fixed combo highlight/scroll stealing to rates — live GOOGL summary row click kept `#/macro/supply/GOOGL` and supplyTop 0.
- Final: fixed collapse/rerender dropping the open family — live rates 「折叠摘要」 on `#/macro/supply/GOOGL` kept hash, GOOGL pill, two GOOGL charts.
- Final: fixed labor overview resize using the first stack split panel — `test_macro_stack_rerender_keeps_hash_family` labor selector contract.
- Final: fixed header refresh progress treating cash steps as skipped — progress_total includes cash; skipped_count is non-daily minus remaining series.
- Final: fixed FRED conversion seam untested — `tests/test_macro_efa.py` asserts `fetch_one_provider("fred", "BOGZ1FA103164155Q", ...)` quarterly billions.

- Final: Ruling: Acadian reconstruction stays out of scope — spec non-goal; market family uses Fed EFA — cost if wrong: article’s original private series is still unreplicated.
- Final: Ruling: SPAC / GS / ETF / MSFT / META / ORCL stay out — spec family list — cost if wrong: those names will not appear as supply families.
- Final: Ruling: options pages stay without company cash — spec and ADR 0004; live `#/options/GOOGL` has no cash headings — cost if wrong: options readers must switch to macro.
- Final: Ruling: no fourth refresh lane — spec keeps supply on the macro lane — cost if wrong: operators cannot refresh cash independently of other US macro.
- Final: Ruling: pre-existing 13 i18n UI-contract failures stay unfixed — unrelated to this feature — cost if wrong: those contracts remain red.
- Final: Ruling: October options docs and the RBAC spec stay untracked and untouched — unrelated to this feature — cost if wrong: those files remain local-only.
- Final: Ruling: Yahoo share-count dollar amounts in non-split quarters are accepted as the spec fallback — economic truth of that formula is out of review scope — cost if wrong: non-split fallback issuance can still be noisy.
- Final: Ruling: default SEC User-Agent is left as implemented — live SEC calls succeeded — cost if wrong: SEC could later reject the contact string.
- Final: Ruling: China series-chip wording beyond remaining margin / IPO / holder controls is out of scope — stack only required China pills present — cost if wrong: China chip copy could drift from the old dedicated page.
- Final: Ruling: stack first-paint timing before the rates scroll is accepted — `#/macro` settled on ratesTop 0 — cost if wrong: a slow first paint could flash later sections.
- Final: Ruling: ja/ko tab names `株式供給` / `주식 공급` stand — spec only constrains zh-CN/en — cost if wrong: those locales may want different wording.
- Final: Ruling: refresh RBAC stays pre-existing — this feature did not change auth — cost if wrong: anonymous users still cannot refresh.
- Final: Ruling: `#/options/GOOGL` visual check is now done in this session after the earlier blocked navigation — live page has no cash charts — cost if wrong: a later options layout change could add cash without this snapshot.

## Deferred minors

- Final: minor (deferred): EFA CSV is downloaded once per series.
- Final: minor (deferred): SEC ticker map is fetched per ticker.
- Final: minor (deferred): search labels are hardcoded bilingual strings.
- Final: minor (deferred): share-count fallback keeps `source="sec"`.
- Final: minor (deferred): `write_company_cash` is a direct parquet write.
- Final: minor (deferred): stale router comment still describes `#/macro` as a hub.
- Final: minor (deferred): company family pills have no dedicated wrapping flex rule.

## Browser

Local `http://127.0.0.1:8080`: stack rates-first, 股权供应 chip, China pills after chip click, GOOGL two charts + SEC footnote, collapse keeps GOOGL, TSLA 2022-Q3 gap, options GOOGL has no cash charts, search GOOGL returns `#/macro/supply/GOOGL` and `#/options/GOOGL`, home card `#/macro/supply/market`.
