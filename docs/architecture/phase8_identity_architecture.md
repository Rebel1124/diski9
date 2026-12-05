# Phase 8 identity correction: shared matchup identity, State A and State B stamps, Your View compatibility

Register: P8-IDENT (owner decisions 1-4, 5 Dec 2026).

It supersedes:

* the Option 1B rule that a saved view of another matchup followed the R3 re-expression
  path (`phase8_option1b_fixture_versions.md`, "Your View");
* the deferral of the State A identity enhancement to INTEGRITY-REVIEW-1.

The identity, fixture-identity and saved-view parts of INTEGRITY-REVIEW-1 are completed
here. The Lucy-specific verification remains before CP9.7 (see "Integrity review" below).

There is no migration, no app or Supabase schema change, no grant change, no change to
any stored stamp, edition, submission, seal or revision, and no change to the Goal Model
or market-fit methodology.

## 1. The defect corrected

The accepted R3 rule kept a saved view's absolute estimated goals whenever its stamp no
longer matched the current starting point. The view was re-expressed against the new
baseline and used in Match Lab calculations until the participant edited, reset or
resaved it.

That rule is right when the same matchup's baseline changes. It is wrong when the
matchup itself changes. The previous estimate was then applied to a different pairing.

Before this correction, the stamp could not tell the two apart:

* State A stamps carried no identity at all.
* State B carried the Option 1B tag only inside a hash, so it could not be read back.

The exposure reached three places:

* the Match Lab;
* rolling Weekly Challenge rounds, which carry research views into portfolio
  probabilities, review and `submission_views`;
* State A cached forecasts, between a fixture change and the next cache refresh.

## 2. Initial architecture review (findings)

| Component | Identity it relied on | Finding |
|---|---|---|
| State A stamp `"<GM version>\|<fixture>\|<home>\|<away>"` (`lab.model_context`) | numbers + fixture | no matchup; identical numbers of two matchups were identical stamps |
| State B stamp `mi<fit>:<input id>\|…` | input id; Option 1B tag hashed inside it when late | distinguishes matchups but cannot be read back to judge compatibility |
| Goal Model version / params hash | `GOAL_MODEL_VERSION`; `params_hash` in payloads, forecast snapshots, round snapshots | methodology only; unaffected |
| `fixture_versions` (Option 1B) | ordered identity, periods | authoritative record of matchup periods |
| Screener cache `screener_results` | payload records competition, season, both team ids | a payload computed before a team change stays active until the next refresh (ingestion does not refresh it); nothing checked it |
| `forecast_snapshots` (calibration) | fixture + lambdas hash; no team ids | dedupe cannot see a matchup change with identical lambdas. Calibration uses only probabilities, so this has no numerical effect. Recorded as a limitation; not changed (no migration) |
| Session `lab-store` `_ctx` stamps | exact stamp equality, then R3 | R3 re-expressed any other stamp of the fixture |
| Account `your_view_adjustments.model_context` | exact equality, then PRESERVED when `preserving` | same as above, on the server |
| Rolling round contexts | edition baseline stamp (no identity) | carried research views and round rows of another matchup were PRESERVED |
| `integration.rolling_personal` (portfolio) | stamp numbers only | applied any saved view of the fixture |
| Non-rolling round contexts | single frozen snapshot, exact equality | sound: one snapshot is one matchup |
| `review.view_record` / `submission_views` | ACTIVE/PRESERVED views | recorded whatever the view service returned; `methodology` = whole method field |
| Guest adoption (`adoption.py`) | exact stamp equality | sound once stamps carry the marker |
| Weekly Challenge editions | `snapshot_fixtures` (competition, team names) | no matchup period recorded |
| Phase 9 research input / provenance / reuse / seals | own stamps (`with_live_starting_point`, no identity), exact equality in owner comparisons | see section 10 |

**Consumers by kind of identity:**

* Exact stamp equality: the session store, the server's ACTIVE status, adoption, the
  owner-tool comparisons and non-rolling rounds.
* Numerical equality: R3 re-expression and the rolling portfolio.
* Independent matchup identity: only the Option 1B resolver.

**Consumers with a fixed stamp shape:**

* `STAMP_RE` (app) and `_CONTEXT_RE` (server): 4 fields, method 1-32 characters with no
  `|` or whitespace.
* `parse_stamp` and `_stamp_parts`.
* The "Goal Model version has changed" wording, which compares method fields.
* `integration.personal_probabilities`, which compares the stamp after the method field.

## 3. Shared matchup identity contract (`diski9/matchup.py`, `db/fixture_history.py`)

**Matchup identity.** The identity is `(competition, season, home team id, away team
id)`, recorded by `fixture_versions`. A **period** is a maximal run of consecutive versions
with the same identity.

* Kick-off, venue, status and wording changes stay within a period.
* A team change, a home/away reversal, a competition reassignment or a season
  reassignment starts a new period.
* So does a return to an earlier pairing.

**Matchup marker.** The marker is `sha256(identity tag)[:10]`, where the tag is
`"<comp>:<season>:<home>:<away>@<period start>"`. This is the Option 1B
`identity_tag`; the period start is its `recorded_at`.

* The first period has no marker if its details held from the fixture's first sighting
  (origin `insert` or `migration_unchanged`).
* Every later period has one, as does a first period known only from a pre-migration
  change (`migration_changed`).
* A marker can never be re-created by returning to an earlier pairing.
* `FixtureHistory.marker()` gives the current period's marker; `periods()` gives every
  period with its identity, start and marker.
* Ordering follows the Option 1B guarantees: versions ordered by `(recorded_at, id)` and
  written atomically by triggers.
* Nothing is manufactured. A fixture without recorded history has no periods, and any
  saved view for it is "unverified".

**Your View context stamp.** The context stamp is the baseline stamp with the marker
appended to its method field, and only when the fixture's identity history starts late.

| | Format |
|---|---|
| State A, previous (unchanged) | `1.1\|<fixture>\|1.80\|1.20` |
| State A, enhanced | `1.1~<marker>\|<fixture>\|1.80\|1.20` |
| State B, previous (unchanged) | `mi1.1:<input id 12>\|<fixture>\|1.55\|1.15` |
| State B, enhanced | `mi1.1:<input id 12>~<marker>\|<fixture>\|1.55\|1.15` |
| Frozen / edition (State A or B) | the edition's baseline stamp + the marker the edition **recorded** |

* The method field stays within 32 characters (State B: 29), so `STAMP_RE` and
  `_CONTEXT_RE` accept the enhanced form unchanged.
* Legacy and enhanced stamps are told apart by the presence of a well-formed `~` + 10
  lowercase hex suffix (`matchup.split_method`). Anything else is not a marker.
* `with_marker` never marks a stamp twice.
* The accepted market-fit stamp (`MarketFit.stamp()`, the Option 1B input identity) is
  unchanged. The marker is a separate Your View layer applied to State A and State B
  alike.
* The live State B payload also carries `matchup_marker`, so a payload built outside
  `lab_context` cannot lose it.

**Compatibility.** A saved view is compatible with the context shown only if both
conditions hold:

1. the context records matchup identity;
2. the two markers are equal (both absent, or the same period).

* Numerical equality never establishes compatibility.
* Exact stamp equality implies it.

## 4. State A identity and legacy compatibility

* **Unchanged fixtures.** Stamps are byte-identical to the legacy form, through migration
  0005 and afterwards. This is tested by migrating a 0004 store.
* **Fixtures whose identity history starts late.** These are fixtures that changed teams,
  order, competition or season after migration 0005, or changed in any way before it.
  Their stamps carry the marker.
* **Legacy stamps.** A legacy (unmarked) stamp means "made during the first period".
  This holds only while that first period is complete. Otherwise the view is reported
  as unverified and is not applied.
* **No claim of recorded identity.** A legacy record is never treated as recording an
  identity it lacks.
* **Methodology unchanged.** Goal Model version and parameter-hash provenance are
  unchanged. The view record's `methodology` and the review slot `ver` hold the method
  **without** the marker (`Stamp.base_method`); the full stamp, marker included, stays in
  `original_baseline_identity.stamp`.
* **Validation.** Canonical estimated-goal validation is unchanged: the same regexes and
  the same fixture check. Malformed marked stamps are refused (tested).

## 5. State A forecast and cache identity

* **Self-describing payloads.** A cached Screener payload records the identity it was
  computed for.
* **Screener load.** `ScreenerData._load` leaves out (`_identity_gate`) every payload
  whose identity differs from the fixture's current row, and reports the count as
  `Snapshot.stale_identity`. A payload without a recorded identity is kept only while
  the fixture's identity has held throughout.
* **Weekly Challenge builder.** `build_live_snapshot` treats such a payload as missing
  and counts it in `fixtures_with_stale_screener_payload`. That gives the existing R5
  handling: a member without outcomes and with no estimated goals.
* **Development mirror snapshots.** These skip stale payloads in the same way.
* **Result.** The fixture is not shown with the earlier matchup's teams, form or
  estimated goals, and no other state stands in for it. The next normal cache refresh
  restores it. Nothing triggers a refresh or external collection.
* **Why forecasts are trusted across periods.** A forecast computed for A v B during an
  earlier A v B period is still an A v B forecast, because its inputs are the identity
  itself. This differs from market observations, which do not record which teams they
  priced. That is why Option 1B restricts observations to the current period, and the
  restriction is unchanged.

## 6. Your View compatibility mechanism

**Session (`lab.stored_adjustment`, `preserved_estimate`, `adjustment_notice`):**

* For research keys and rolling-round keys, an incompatible saved stamp returns no state.
* The view is not re-expressed and gives no `_kept` state, so it never enters
  probabilities, value checks, edge or EV.
* The stored record stays in the browser store.
* Your View starts from the current baseline. Only an explicit adjustment (a new view) or
  Reset writes the store.
* No render path writes it (tested).

**Account (`your_view._view`):**

* In a preserving context (live, or a rolling round), an incompatible row returns
  `INCOMPATIBLE`, with no state and its absolute estimate for display only.
* `lab_persist.load` keeps the stamp and estimate under `_was` / `_wasg`. The row and its
  version are untouched.

**Weekly Challenge:**

* Rolling rounds carry a research row only if its marker equals the edition's recorded
  marker.
* `review.view_record` and `submission_views` therefore record the fallback, never
  another matchup's view (tested on PostgreSQL).
* `integration.rolling_personal` and `personal_probabilities` apply the same rule to the
  portfolio.

**Wording (`lab.MATCHUP_NOTICES`).** The wording is derived from the recorded periods
(`matchup.reason`) and is shown in the existing gold notice. It is followed, when known,
by "Your earlier estimate (h–a goals) is kept but not used; adjusting starts from the
current starting point."

| Cause | Wording |
|---|---|
| Teams changed | "Your saved view was for a different pairing of teams and is not applied." |
| Reversal | "…a different pairing of teams (home and away were the other way round)…" |
| Competition or season reassignment | "…when this match was listed in a different competition / season…" (no claim that the teams changed) |
| Return to an earlier pairing | "…made before this match's teams were changed and later changed back, so it is not applied." |
| Unverifiable | "We cannot confirm that your saved view belongs to the current matchup. It has not been applied." |

## 7. Same-matchup R3 and transitions

* **Ordinary R3 is unchanged when markers are equal.** This covers a new baseline, a fresh
  to historical fit, kick-off and venue changes, and the owner example: saved 2.10–1.00
  against 1.80–1.20, baseline now 1.90–1.10, estimate kept at 2.10–1.00.
* **Transitions between State A and State B** within one period keep the estimate.
* **After an incompatible change**, nothing carries, whatever the state, State C
  included.
* **Late-start fixtures keep R3.** A view saved after a matchup change carries the new
  marker, so later baseline changes in that corrected matchup keep R3. R3 is withheld
  only where legacy metadata cannot establish compatibility.

## 8. Weekly Challenge editions and historical records

* **New editions.** Each new edition records `{fixture: marker}` for its late fixtures
  (`{}` when none) in its existing `feasibility` metadata (`matchup_markers`), written
  once with the edition. The record is not part of the fingerprint, so no stored
  fingerprint changes. Round stamps (`frozen_context`, the server's round resolution and
  the Match Lab round context) carry the recorded marker.
* **Editions stored before P8-IDENT.** These record no markers, and nothing is ever added
  to them. Their stamps are exactly as before.
  * In rolling rounds, the round's own rows qualify only while every edition of the
    round records the same competition and ordered team names for the fixture.
  * Carried research views are not applied.
  * Non-rolling (historical) rounds keep their exact identity rule.
* **Untouched records.** No frozen stamp, frozen model identity, edition, confirmed
  submission, selection, result, research stamp, seal or revision is modified (tested:
  earlier editions byte-identical after a new one).

## 9. Legacy uncertainty and conservative limitations

| Case | Behaviour | Kind |
|---|---|---|
| Fixture changed before migration 0005 (49 finished domestic matches in the real-data copy) | live stamps marked; earlier views unverified, not applied | unavoidable legacy |
| Rolling edition stored before P8-IDENT | carried research views not applied; round rows need constant recorded teams | legacy (development data only; resolves at the next edition) |
| Change recorded only when ingested (Option 1B) | a view saved between the real change and its ingestion belongs to the earlier period | inherent recording delay |
| Cached State A payload after a team change, before the refresh | fixture hidden until recomputed | conservative, transient |
| `forecast_snapshots` dedupe | identical-lambda forecasts across matchups not distinguished; no numerical effect | recorded, not changed |
| In-page notice after an edit | the "not applied" notice remains until the next render (as the R3 notice does today); the next load is correct | presentation |

Newly saved views carry the current period's marker, so none of the legacy limitations
affect them.

## 10. Phase 9 compatibility (applied at integration; see the integration record)

* Phase 9's research input uses the fresh-only `with_live_starting_point` without a
  matchup check. The temporary Lucy boundary must refuse fixtures whose identity history
  starts late, or reuse the shared check, until CP9.5-D.
* Owner-tool comparisons use exact stamp equality. Marked edition stamps therefore never
  match an unmarked research stamp, which is conservative. Method display should use the
  method without the marker.
* Existing research stamps, seals and revisions keep their original contracts. No
  identity is added to them retrospectively.

## 11. Integrity review (INTEGRITY-REVIEW-1, identity scope)

**Completed here.** The relationships between these identities are now defined:

* matchup identity;
* State A and State B baseline identity;
* model version and parameter hash;
* market-fit version and input identity;
* saved Your View identity;
* frozen edition identity.

Research provenance, input, reuse and seal identity are covered in section 10 and
completed at integration.

**Remaining before CP9.7.** A Lucy-specific integrity verification must cover:

* how Lucy's proposed adjustment is applied;
* explicit owner approval;
* live and frozen context compatibility;
* prevention of silent rebasing.
