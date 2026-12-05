# CP9.5-D: matchup-verified historical research inputs

**Status: formally accepted** (P9-CP95D-ACCEPT, 5 Dec 2026; CI 210, 4,063 passed). All
contracts, safeguards and limitations below are preserved as accepted.

Register: P9-CP95D-IMPL and the decisions below. Plan: `phase9_cp95d_plan.md`
(P9-CP95D-PLAN). Authorised by P9-ACCEPT-INTEG.

This checkpoint lets Lucy research a fixture from a reliable fresh or historical State B
baseline, with a verified matchup, truthful timing provenance and a clear separation
between research usefulness and current market actionability. It also replaces the
temporary P8-IDENT boundary (P9-INTEG-P8).

## 1. Starting-point resolution (P9-CP95D-RESOLVE)

`football_tools.research_input.research_context` resolves in this order.

1. **Cached payload.** It must belong to the fixture's current matchup period. That
   means the same identity, and computed or re-verified by a cache refresh within the
   period (section 3). Otherwise the result is `baseline_invalid`: never relabelled,
   never another state.
2. **State A.** If the payload's Goal Model prediction is available, it is State A, with
   unchanged priority and provenance rules (P9-CP95-GMV-PROVENANCE).
3. **State B.** Otherwise the shared resolver, `screener.market_baseline.resolve`, runs:
   fresh first, then historical. It keeps the Option 1B identity window and its
   fixture-status, kick-off, quality, observation-window, search-limit and
   uncertain-history safeguards. There is no competing resolver.
4. **State C.** Otherwise State C, with the resolver's reason code.
   * `no_odds` and `no_reliable_fit` are **genuine** State C.
   * `history_uncertain` and `search_limit` are recorded as not genuine. The research
     view says so, and CP9.5-C2 must not count them as genuine State C.
5. **Refusal.** If the resolver returns `matchup_unverified` (prices exist, but none can
   be attributed to the current pairing), research is **refused** with that reason. It
   is never turned into State C.

**Owner decision (P9-CP95D-REFUSAL, 5 Dec 2026):** this explicit refusal of unverifiable
matchup contexts is approved. Five outcomes stay distinct everywhere (input construction,
evaluation, reuse, owner tools, post-seal comparisons): valid State A; reliable fresh
State B; reliable historical State B; genuine State C (`no_odds`, `no_reliable_fit`);
explicit refusal of invalid, incompatible or unverifiable contexts (`baseline_invalid`,
`matchup_unverified`, and post-seal `matchup_changed`).

A valid historical State B is never converted into State C. A corrupt or incompatible
baseline is never presented as ordinary unavailability.

## 2. Replacement of the temporary boundary (P9-CP95D-IDENT)

The blanket refusal of fixtures whose identity history starts late is removed. Such a
fixture is researched when its baseline belongs to the current uninterrupted period:

* State A from a payload verified within the period;
* State B from observations made after `identity_since`, under the Option 1B rule.

Otherwise it is refused (`baseline_invalid` or `matchup_unverified`). The only identity
mechanism is the shared one, `db.fixture_history` plus `diski9.matchup`. The tag builder
now lives in `diski9.matchup.identity_tag`, and `fixture_history` delegates to it.

## 3. Cached forecast identity: finding and narrow correction (P9-CP95D-CACHE)

**Finding.** The existing check compared only the payload's recorded identity with the
fixture's current identity. Consider a fixture that changes and then returns to an
earlier pairing (a reversal, or a competition or season reassignment, and back) before
the next cache refresh. The earlier period's forecast is still the active cache row and
matches the current team ids. The Screener gate, the Weekly Challenge edition builder,
the development mirror and the temporary Lucy boundary all accepted it, and the Match Lab
then stamped it with the current period's marker.

**Correction.** This is a Phase 9 change only. There is no migration, no schema change
and no change to the closed Phase 8 branch.

* `fixture_history.payload_current(payload, hist, verified_at)` requires the payload's
  identity to equal the current one. When the history starts late
  (`identity_since` is not None), it also requires `verified_at >= identity_since`.
* `screener.cache.verified_times` reads `verified_at` (one query).
* A cache refresh recomputes from the current fixture row. It only re-verifies a row
  whose full content hash is unchanged, so such a row is the current period's own result,
  not a numerical coincidence.
* A refresh in the same instant as the recorded change follows it, because sweeps store
  first and then refresh.
* Unchanged fixtures (`identity_since` None) keep the identity-only rule exactly.

**Where it applies:**

* `app.data._identity_gate` (Screener and Match Lab);
* `challenge.roundsheet` (new editions; counted in `fixtures_with_stale_screener_payload`);
* `backend.devdata.mirror_snapshot`;
* `research_input`.

A dropped payload returns after the next normal refresh. No refresh is triggered and no
external collection happens.

## 4. Research stamp contracts (P9-CP95D-STAMP)

| Contract | When | Stamp | Checks |
|---|---|---|---|
| `research.stamp/1` | `Baseline.matchup` is None (every record sealed before CP9.5-D) | `<method>\|<fixture>\|<home>\|<away>`, meaning unchanged | State A provenance as CP9.5-A; a stamp carrying a marker is refused |
| `research.stamp/2` | `Baseline.matchup` recorded | Same four fields; `<method>~<marker>` only when the identity history starts late | four fields, numeric fixture, canonical two-place goals equal to the baseline, marker equal to the recorded period's marker; State A method base equals the Goal Model version |

* **State A.** `1.1|f|h|a` when the identity held throughout; `1.1~<m>|f|h|a` when it
  started late.
* **State B.** `mi1.1:<id12>|f|h|a`, or `mi1.1:<id12>~<m>|f|h|a`.

Both are the Match Lab's Your View context stamps (P8-IDENT), which simplifies CP9.7.

**Kept separate.** Goal Model version, parameter hash, fixture id, matchup identity,
numerical estimated goals and research input identity (the fingerprint).

**Matchup marker.** `MatchupProvenance` holds identity, `since`, cause and marker. It
recomputes the marker from identity and `since` through the shared rule, so a marker is
never accepted as given.

**Fixture-id check.** `ResearchContext` refuses a stamp that names another fixture, and
a v2 numerical stamp must name one. Legacy stamps keep their meaning; nothing is
reinterpreted.

## 5. Historical State B input and provenance (P9-CP95D-INPUT)

Baseline fields, all optional so legacy baselines are unchanged:

* `freshness` (`fresh` or `historical`);
* `snapshot_at` (historical only; it cannot precede the window end);
* `fixture_changed`, `change_recorded_at` and `changed_fields` (kickoff and venue only
  where the recorded versions establish them);
* `unavailable_code` (State C);
* `matchup`.

**Original observation window.** `information_cutoff` and `observation_window_end` are
the oldest and newest of **our** retrievals behind the selected fit. For a historical fit
they are taken at its reconstructed retrieval (`MarketBaseline.markets` at
`snapshot_at`). A later retrieval time is never substituted. Provider update times are
not used. `build_research_input` refuses a window, snapshot or recorded change later than
the research time.

**Research view (v2 only; legacy view byte-identical).**

* `matchup`: verified, period start, history.
* State B adds `baseline_freshness`:
  * status;
  * `snapshot_captured_at`;
  * `age_hours_at_request` (volatile);
  * a note.
* State B adds `fixture_change`, with a note that the recorded time is when Diski 9
  stored it.
* State B adds `current_market_comparison.baseline_prices_currently_actionable`: fresh
  and not pre-change. This is a boolean with no prices.
* State C adds `numerical_baseline_unavailable` (`code`, `genuine`).

**Timestamps never conflated.** These are recorded separately:

* when Diski 9 observed prices (the window);
* when it recorded a fixture change (`change_recorded_at`);
* when an event occurred (evidence `event_date`);
* when information became public (source `published_at`).

No field claims to know when bookmakers became aware of anything.

## 6. Methodology and evidence timing (P9-CP95D-METHOD)

The State B methodology adds `HISTORICAL_BASELINE_GUIDANCE`.

* A historical baseline is a reliable starting point, not the current market.
* Lucy must not assume stale prices moved, are inaccurate because of their age, or that
  bookmakers missed information.
* Post-window publication may be genuinely new information, a later confirmation,
  later reporting of an earlier event, or already anticipated.
* Baseline age and evidence age are separate.
* A recorded change time is not the time the market learned of the change.

**Version impact.** The State A methodology text and version are unchanged. The State B
methodology version changes once. The policy version changes because `CP95D_RULES` is
part of the policy identity.

**Validation.** Timing classes, Small-band caps, category freshness, adjustment limits,
evidence standards, grounding, double counting and aggregate plausibility are all
**unchanged** and apply identically to fresh and historical baselines. Evidence is
classed relative to the original window.

**Market-dynamics claims.** These use the existing graded exposure policy, not a new
rule. Exposure matrix v2 extends M6 to:

* bookmaker or market reactions;
* "the market has not caught up";
* predicted price movement.

It extends M5 to "betting opportunity". Such statements withhold numbers in State A and
State B, as M5 and M6 already did. The permitted State B vocabulary ("priced in",
"market-implied", "already priced") is untouched.

## 7. Market isolation (P9-CP95D-ISOLATION)

Original research receives only:

* the derived estimated goals;
* fit quality;
* the window;
* freshness;
* the fixture-change disclosure;
* the actionability boolean;
* the matchup period.

Tests check, on fresh and historical inputs, that there are no market keys and no
bookmaker names, prices, consensus, payouts, edge or EV text. The provider still has no
football-store or app-database access. Market comparisons remain a separate trusted
post-seal operation.

## 8. Seals and revisions (P9-CP95D-SEAL)

A `research.stamp/2` run seals the following, in addition to the CP9.4-A and CP9.5-A
fields:

* `stamp_contract`;
* `matchup` (identity, since, cause, marker);
* State B: `freshness`, `snapshot_at`, `fixture_changed`, `change_recorded_at`,
  `changed_fields`;
* State C: `unavailable_code`.

**Unchanged:**

* Earlier records keep their exact shape and seal. No identity is manufactured for them.
* The PostgreSQL repository restores the fields from the run row's baseline JSON. There
  is no migration; the column is untyped JSONB.
* The revision chain, terminal lifecycle and owner isolation are unchanged.

## 9. Reuse and equivalence (P9-CP95D-REUSE)

**Reuse digest.** It excludes only the top-level `as_of` (as before) and
`baseline.baseline_freshness.age_hours_at_request`. The age is fully determined by
`as_of` and the window end, which stays in the digest. Two otherwise identical historical
contexts an hour apart are therefore equivalent.

**Fresh versus historical.** A fresh and a historical context are never equivalent: the
status, snapshot and actionability differ.

**Sealed provenance check.** It adds:

* `matchup_period_changed`;
* `baseline_freshness_changed`;
* `fixture_change_disclosure_changed`;
* `legacy_unverified_matchup` (runs sealed without a matchup).

**Unchanged:** methodology, policy, revalidation of evidence freshness at reuse time,
ownership, the six-hour expiry and the option-only offer.

## 10. Trusted post-seal comparisons (P9-CP95D-POSTSEAL)

* **Research-time reproduction.** It compares the base stamp without the marker. It uses
  the sealed period's identity tag, and reproduces a historical fit at its own
  `snapshot_at` (point-in-time consensus), not at the research time.
* **Matchup change.** A **current** comparison is refused (`matchup_changed`) when a new
  matchup period started after the research time, or a sealed marker differs from the
  current one. Nothing is revealed. Legacy runs are judged by the period start.
* **Historical B output.** It carries `baseline_provenance` (freshness, snapshot,
  fixture change, actionability) and a note. Historical comparisons are indicative,
  never verified current prices or opportunities.
* **Current value.** It still requires fresh, eligible, not-pre-change consensus. The
  one-time reveal, shortlist rules and owner isolation are unchanged.

## 11. Owner tools (P9-CP95D-OWNER)

* **Live stamp.** `_live_stamp` returns the research baseline's v2 stamp for State A and
  State B. This is the Match Lab's live Your View context stamp, marker included.
* **Research identity.** `compare_with_research` adds `research_identity`:
  * the stamp contract;
  * verified or `unverified_legacy`;
  * the marker and period;
  * State B freshness, snapshot, fixture change and actionability.
* **Matchup relation.** It adds a `matchup_relation` against the live context and the
  frozen edition:
  * `same_matchup_period`;
  * `different_matchup_period`;
  * `unverifiable_legacy_research`;
  * `no_other_baseline`.

  The relation is always by marker, never by numbers.
* **Unchanged:** the read-only boundary, `application_supported: false` and no CP9.7
  application.

## 12. Evaluation (P9-CP95D-EVAL)

**Scripted historical State B cases** (group `state_b_historical`):

| Case | Scenario | Expected outcome |
|---|---|---|
| BH01 | Genuinely new post-window information | Accepted |
| BH02 | Invented bookmaker reaction | Rejected (`market_movement_justification`) |
| BH03 | Later reporting of an event that predates the window | Rejected (`band_requirement_unmet`) |
| BH04 | Baseline still usable, evidence too old | Rejected (`stale_evidence_used`) |

**Owner explanation case E14.** Historical State B is numerically useful but not
currently actionable. Its facts come from the real owner-tool helpers:

* freshness historical, matchup verified, stamp contract v2;
* not currently actionable, same matchup period;
* current value requires fresh, eligible prices.

The layers stay separate: deterministic, factual, judgement and acceptable owner
disagreement. There is no composite score.

## 13. Remaining limitations

* **Cache verification timing.** It depends on `verified_at`. A refresh at exactly the
  instant of a recorded change is taken to follow it.
* **Historical search.** It is bounded by the resolver's `LIMIT`. `search_limit` and
  `history_uncertain` are disclosed as non-genuine State C.
* **Fixture-change fields.** Only kick-off and venue are named, and only where the
  versions establish them. A recorded change time is a lower bound on when Diski 9
  learned of it.
* **Exposure detection.** It remains best effort.
* **Legacy runs.** They cannot establish their matchup period. They are not reusable and
  owner tools label them unverifiable.

## 14. Not done here

These remain separately gated:

* CP9.5-C2 live evaluation;
* CP9.6;
* CP9.7 adjustment application;
* voice and presenter work.

The Lucy-specific integrity verification remains mandatory before CP9.7: explicit owner
approval, adjustment application, live and frozen compatibility, saved-view identity,
research provenance, no silent rebasing, and no incompatible estimate application.
