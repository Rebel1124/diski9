# CP9.5-D implementation plan (reconciled with Option 1B and P8-IDENT)

**Status: implemented** (P9-CP95D-IMPL); see `phase9_cp95d_historical_research.md`. The plan
below is kept as written.

Register: P9-CP95D-PLAN. Earlier requirements are kept in full: P9-CP95D-CARRY,
P9-CP95D-OPT1B, the CP9.5-C2 sequence and INTEGRITY-REVIEW-1-SCOPE.

## Scope

**1. Historical State B through the shared resolver.** Research input uses
`screener.market_baseline.resolve` (fresh, then historical, then State C with a reason)
instead of the fresh-only `with_live_starting_point`. State A keeps priority. A valid
historical State B is never turned into State C.

**2. Verified matchup identity.** The input carries:

* the matchup identity;
* `identity_since` and the cause;
* the matchup marker (`FixtureHistory.marker`).

It replaces the temporary refusal of late-start identities (P9-INTEG-P8). The research
stamp contract gains an explicitly versioned extension for the marker. Legacy research
stamps and seals keep their original contract.

**3. Enhanced State A provenance.** Goal Model version, parameter hash and the
cached-payload identity check (`payload_identity`) are recorded together. A payload of
another matchup is invalid, never re-labelled.

**4. Observation window.** The input carries the original window: oldest and latest
retrievals, provider range and `snapshot_at`. Option 1B's rule applies: only
observations after `identity_since`.

**5. Fixture-change disclosures.** The input carries `fixture_changed`,
`change_recorded_at` and `changed_fields`. A recorded change time is when Diski 9
learned of the change, never when the market did.

**6. Freshness versus actionability.** Temporal freshness, current market actionability
(`pre_change`), baseline age and evidence freshness are kept distinct. Research is
relative to the historical estimated goals.

**7. No unsupported inference.** Lucy must not assume:

* that stale prices mean the market moved;
* that ingestion time means market awareness;
* that later publication proves information was unanticipated.

Double-counting safeguards are preserved.

**8. Reuse equivalence.**

* State, baseline stamp, marker, observation window and methodology are part of
  equivalence.
* `age_hours_at_request` is assessed as volatile metadata. Excluding it must not exclude
  material freshness or provenance changes.
* Fresh and historical contexts are not reuse-equivalent.

**9. Seals and revisions.** Existing seals and revision chains are untouched. New seals
record the identity fields. Trusted post-seal market comparisons stay separate.

**10. Evaluation.**

* Historical State B evaluation and owner explanation case E14.
* Legacy identity uncertainty (`migration_changed`, unrecorded editions) is reported
  explicitly.

## Invariants

* Original research receives no raw prices, bookmaker identities, EV or edge.
* `application_supported` stays false until CP9.7.
* The Lucy-specific integrity verification precedes CP9.7.

## CP9.5-C2 sequence (unchanged)

* Five State A investigations and four factual lookups.
* Two fresh State B investigations.
* Two historical State B investigations and four factual lookups.
* Three genuine State C investigations.

No stale or unsupported baseline is converted into State C. Genuine State C may be
deferred under the agreed mechanism; it remains a final Phase 9 acceptance obligation.
Any refresh, collection, research request or expenditure needs separate owner approval.

## Estimate

12-18 hours. This adds the identity-field and research-stamp versioning work to the
earlier 11-16 hours.
