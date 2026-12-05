# Phase 8 CP4R: baseline availability and freshness

Register: P8-CP4R-DESIGN (accepted design), P8-CP4R (implementation), P8-CP4R-REPRO
(reconstruction limits). Code: `src/diski9/screener/market_baseline.py`.

## Concepts

| Concept | Values | Decides |
|---|---|---|
| Baseline availability | State A / B / C | where the estimated goals come from |
| Baseline freshness | fresh / historical | how current the market information behind State B is |
| Market-fit quality | good / approximate / rejected | whether a market-implied fit is acceptable |
| Current market eligibility | fresh and eligible / not | whether a market comparison can be actionable |

State A (the independent Goal Model) always has priority. State B is a reliable
market-implied fit, fresh or historical. State C has neither. Time alone never removes a
reliable State B. The 24-hour observation and provider-update rules, the three
independent bookmaker groups, the fit-quality bands and Weekly Challenge eligibility are
unchanged.

## Selection

1. **Fresh:** `market_fit.live_fit` on today's display consensus, unchanged (the CP4B
   gates and `research/european_validation.py` keep using it).
2. **Historical:** otherwise, the fixture's own retrieval times before kick-off and no
   later than now, newest first, at most `LIMIT` (500). At each retrieval `t` the
   consensus of every market is rebuilt as of `t` (`odds.consensus.fixture_consensus`,
   quote episodes first seen at or before `t` only) and passed to the same `live_fit` as
   if evaluated at `t`. The first reliable fit is used. Markets never come from
   different retrievals; the display's per-market stale fallback is never used to build
   a number.
3. **Unavailable (State C):** `no_odds` (no prices ever observed), `no_reliable_fit`
   (prices observed, none ever supported a reliable fit; the latest specific reason is
   shown), `history_uncertain` (an older snapshot may have qualified but the stored
   history cannot confirm it), `search_limit` (the newest 500 retrievals searched, older
   ones not: not proof of absence), `fixture_started`. Invalid data raises; it is never
   State C.

The fit keeps the `live` context, so its input identity and Your View stamp depend only
on the fixture, fit version and exact input probabilities: freshness-only changes keep
the stamp; a new snapshot with other prices, or State A, changes it and the existing R3
preservation applies (saved absolute estimate kept, explicit resave). Frozen Weekly
Challenge fits (`frozen` context) can never match.

## What the stored history establishes

* **No look-ahead** (tested): a snapshot never uses a price, observation or provider time
  recorded after it.
* **Exact** at a retrieval that was the latest observation of every quote in it.
* **Conservative, possibly unconfirmable** at an older retrieval whose quote episode stayed
  unchanged afterwards while the provider time moved: only the first and last provider
  times are kept and the accepted rule judges by the first. Such a snapshot is never
  treated as qualifying. If re-evaluating it with the most favourable provider time the
  history allows (the last recorded, never later than the snapshot) would give a
  reliable fit, the outcome is `history_uncertain`, or, when an older snapshot qualifies
  exactly, that older fit flagged `newer_uncertain`. No fixture-level provider time is
  substituted.

## Presentation

* Screener: latest displayable reference prices; stale prices keep the "stale odds" pill
  and "Prices stale · Not ranked"; a dash only when unavailable (unchanged).
* Match Lab starting point: historical fits carry a gold "Historical" tag and "Based on
  the last reliable market prices, seen by Diski 9 {time} ({age}). Current prices may
  differ." Estimated goals, probabilities and Your View remain. "Prices behind this
  estimate" lists the fit's own consensus odds, independent groups and both timestamps,
  and says that the bookmaker card shows the latest prices, which did not produce a
  historical estimate.
* Bookmaker card: "seen by Diski 9 …; provider update …" with the caveat that the provider
  time is when the provider refreshed its record, not necessarily when a bookmaker changed
  a price.
* No edge or EV from market-implied estimates; nothing stale is ranked, actionable or
  challenge-eligible.

## Performance (measured 5 Dec 2026)

| Case | Uncached | Cached |
|---|---|---|
| Real fixtures with odds (CP4B store, 3 evaluation times; 143 fixtures) | median 2-25 ms, p95 ≤ 39 ms | 2-4 ms |
| 500+ rejected snapshots (synthetic worst case) | 1.0-2.1 s (≈ 2-4 ms per snapshot) | 6-11 ms |

Results are cached per fixture, latest retrieval, kick-off, rules, limit and methodology,
and per app snapshot; only fixtures without a Goal Model estimate are resolved, when
their Match Lab opens.
