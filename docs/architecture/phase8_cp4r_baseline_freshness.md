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

## Browser verification (5 Dec 2026; 390, 768 and 1280 px; no horizontal scroll, no page errors)

| Basis | Store and clock | Evidence |
|---|---|---|
| Fresh State B, historical replay | Disposable copy of the real CP4B store; controlled test clock 4 Dec 23:15 UTC (stored observation 23:10) | Arsenal v Real Madrid, AC Milan v Sunderland: Market-implied Model, no Historical tag, "Prices behind this estimate" (current prices), bookmaker card Fresh with "seen by Diski 9" and provider update, Your View available |
| Naturally stale State B, actual time | Same copy; real clock 5 Dec 03:10 UTC, after the provider-time expiry (03:06-03:08 UTC) | Same fixtures: Historical tag, "Based on the last reliable market prices, seen by Diski 9 Sat 05 Dec, 01:10 (4 h ago). Current prices may differ.", estimated goals and probabilities retained, fit prices (9/7/7 groups) with "the bookmaker card shows the latest available reference prices, which did not produce it", bookmaker card Stale with both timestamps, Your View available |
| Synthetic deterministic cases | `tests/test_phase8_cp2b2.py` store in a disposable file; test clock; test-process-only hooks | Fresh and historical State B; State C with no odds ("No bookmaker prices are available for this match."); State C with prices but no reliable fit ("never supported a reliable…" + "Fewer than 3 independent bookmaker groups…", reference prices shown); Screener "stale odds" / "Prices stale · Not ranked"; saved Your View unchanged from fresh to historical ("Adjusted by you"); after a new snapshot with other prices, R3 "The starting point for this match has changed since you saved Your View…" |

European switches were enabled only inside the isolated verification processes; no committed
enablement, no API-Football request, no change to stored data. Weekly Challenge exclusion is
evidenced by the unchanged pool tests and the CP4B validation (0 European fixtures in any pool);
the research week shown (30 Nov-6 Dec) does not include European matchday 6.

## CP4C targeted verification and permanent enablement (5 Dec 2026)

* **Cache:** freshness, kick-off and status are re-judged on every call before a cached
  search result is used; the cache key holds only immutable search inputs (fixture, latest
  retrieval, kick-off, last fixture change, rules, limit, methodology). Tests:
  `test_cached_results_never_keep_a_fresh_label_across_either_boundary`,
  `test_observation_boundary_with_a_recent_provider_time`,
  `test_new_observations_and_new_inputs_replace_the_cached_result`,
  `test_started_and_unscheduled_matches_have_no_market_baseline`,
  `test_kickoff_change_retires_snapshots_observed_before_it`,
  `test_app_snapshots_resolve_again_after_each_reload` (one app snapshot keeps one clock; a
  reload re-resolves).
* **Scoped corrections:** State B only for scheduled fixtures (NS/TBD; otherwise
  `fixture_not_scheduled`); snapshots observed before the fixture's last provider-reported
  change after first ingestion are not reused (`fixture_changed`). No kick-off history is
  stored, so any such change retires earlier snapshots conservatively.
* **Enablement:** `research_enabled=True` for both competitions. Browser (permanent
  configuration, no in-process switch change, real CP4B data copy, 390/768/1280): real
  clock - Champions League and Europa League Match Lab historical State B with tag, note,
  fit prices, Stale reference card, both timestamps, Your View; domestic State A unchanged.
  Controlled test clock Mon 7 Dec 08:00 UTC (research week only) - Screener lists the UCL
  matchday-6 rows as "No model · Prices stale · Not ranked"; no edge or EV.

## Option 1B refinement (owner-approved, 5 Dec 2026)

The CP4C fixture-change rule above has been superseded: earlier snapshots are no longer
retired because a fixture changed. A reliable fit is now kept through kick-off, venue and
cosmetic changes, as long as the matchup identity (ordered teams, competition, season)
is verified from the new append-only `fixture_versions` record. When it can't be
verified the result is `matchup_unverified`. A change made after the prices were
observed is disclosed, and those pre-change prices are not actionable until a
retrieval after the change. The status gate (`fixture_not_scheduled`) is unchanged.
The CP4C text above is kept as history. See
[phase8_option1b_fixture_versions.md](phase8_option1b_fixture_versions.md) (register
P8-OPT1B).
