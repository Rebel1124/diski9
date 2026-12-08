# Power & Tempo Ratings: architectural review (revision 2, reconciled)

Prepared by Claude on 8 Dec 2026 for owner and ChatGPT review. This is an architectural and
sequencing review only.

**Revision 2** adds five refinements from the Phase 9 oversight review (R1 to R5, section 0A). Each
one is applied in the section it affects and marked "R1" to "R5" there.

- **Decisions.** Owner decisions D1 to D13 (section 11) remain pending unless stated. D12 is
  replaced by the clarified wording (R2), and D14 and D15 are added.
- **No new persistence** is proposed or authorised.
- **Revision 1 SHA-256:**
  `1c2eab879561e3e81d519a67b685de8f3f5806d926fb440c26be107a641c2969`.

**What was done:**

- read-only source inspection at `bbd785a` (feature/phase-9-lucy, exported to a scratchpad
  folder, not checked out);
- one offline, read-only calculation using the production Goal Model functions on a copy of the
  local football store (`data/diski9.sqlite`, results up to 8 Nov 2026, last result recorded
  16 Nov 2026).

**What was not done:** no repository edit, commit, push, CI run, migration or database write; no
OpenAI, API-Football or other provider call; no change to R6, C2a or C2b.

**Scope of the evidence:**

- The calculation's figures come from the November 2026 local store, not the Mac's sealed
  Cycle B store. They show orders of magnitude only and are not authoritative ratings.
- The "Master Roadmap" and "Chat Handover" are not in the repository. Section 10 gives proposed
  text for the owner to apply.

---

## 0. Summary

| Question | Answer |
|---|---|
| Is the core mathematics correct? | **Mostly.** S, T, the estimated-goals formula, `k_s` 12, `k_t` 96, the 2/20/5 eligibility thresholds and the Power-ratio identity are confirmed exactly. **Two corrections** follow. |
| Correction 1 | The production model is **Goal Model 1.1**: league benchmarks come from the **current season only**. The benchmark shrinkage of 30 (`m0`) belongs to Goal Model 1.0, kept only so that stored 1.0 records can be replayed. |
| Correction 2 | **`a = S × T` and `d = T / S` are not exact in production.** S uses `k_s` 12 and T uses `k_t` 96, so they come from differently shrunk attack and defence factors. Measured error: 11.5% to 29.0% (league maximum). These identities may be taught only as the conceptual single-`k` case. |
| Material finding | **Tempo is heavily compressed.** Across five leagues, Tempo spans about 94.7 to 107.8 (standard deviation 1.9 to 2.6), while Power spans about 64 to 217. Whole-number Tempo gives 8 to 15 displayed ties per league, and Tempo ranks often separate teams by a few tenths. This affects display, ranking and Lucy's interpretation. |
| Data for current ratings? | **Yes, with no new persistence.** The cached Engine payload already holds each fixture team's `strength` and `tempo`. Recomputing from the store at the payload's cutoff matched it to 1e-12, and the venue-adjusted Power ratio equalled λ_home / λ_away with zero difference. |
| Data for historical ratings? | **Yes as retrospective reconstruction under Goal Model 1.1**, from the store. **No contemporaneous record of team ratings exists**: `forecast_snapshots` keeps λ only, and the cache keeps the latest payload. Score corrections overwrite results in place, so pre-correction ratings cannot be reproduced. Each historical value must be labelled as reconstructed. **A frozen cutoff is not frozen data (R1):** a reconstruction at an unchanged cutoff can change after a later correction, so it is never called an immutable historical rating. The only contemporaneously preserved ratings are those in a sealed research input, and existing research is discussed from that sealed profile. |
| States | **A:** full use. **B:** structurally almost never available (State B arises because the Goal Model is unavailable); exclude from original research, allow disclosure-only use in discussion. **C:** keep the restriction (no numbers). |
| Recommended structure | Accept the owner's sequence: **C2a → C2b → CP9.5-C3** (in stages C3-A to C3-L), then CP9.6 to CP9.10. **The output contract C3 builds on is whatever is finally accepted at the end of C2a and C2b**, including any change separately approved from the R6 resource and representation assessment. C3 adds no output-schema change of its own and does not constrain that assessment (R2). Bump the research input contract to the next version, State A only. Do not bump the Engine version. No migration. |
| Effort | About **59 to 95 hours** in total across C3 and the CP9.6 to CP9.10 increments (section 9; revision 1 gave 57 to 91, revision 2 adds R3 to R5). |

---

## 0A. Revision 2 refinements

| # | Refinement | Where applied | Effect |
|---|---|---|---|
| **R1** | **Frozen cutoff is not frozen data.** Ratings reconstructed at a historical or frozen-edition cutoff are distinguished from contemporaneously preserved ratings. A later correction can change a reconstruction even when the cutoff is unchanged. No "immutable historical rating" wording. The original sealed profile is preferred for existing research. No new persistence. | 2.2, 4.1, 4.3, 5, 7, 8, 10, 11 | Three data provenance classes (`sealed`, `current`, `reconstructed`) instead of two `basis` values; mandatory wording; a sealed-first rule for existing runs; a reconstruction-drift disclosure. |
| **R2** | **D12 clarified.** C3 preserves the output contract finally accepted at the end of C2a and C2b. The R6 resource and representation assessment may lead to separately approved changes before C3. Power & Tempo introduces no further output-schema change and does not constrain that assessment. | 0, 3, 5, 9, 11 | C3 is defined relative to the output contract in force; C3-C has a no-diff test against it; no rating field is reserved in the output. |
| **R3** | **The service supplies every authoritative derived quantity**: relative scoring dominance, venue-adjusted dominance, combined tempo multiplier and percentage tempo impact (and the related quantities), at full precision, with display rounding as a separate layer. | 4.1, 4.2, 4.3, 7, 8 | Lucy and the UI quote and never calculate; display text comes from one formatter. |
| **R4** | **Offline scripted-fake evaluation and live evaluation are separate.** Offline proves contracts, validation and safeguards. C3-L explicitly assesses mathematical interpretation, proportionate use of compressed Tempo differences, independent judgement, avoidance of double counting and natural conversational explanation. | 7, 8.2, 8.3 | Offline passes never stand in for analytical-understanding acceptance; the C3-L rubric is extended. |
| **R5** | **Memoisation and invalidation account for corrections and fixture changes at an unchanged cutoff.** | 4.1, 8.1, 9 | No cross-request cache keyed only by cutoff. Revision 2 found that venue reclassification changes inputs without a `fixture_versions` row or `updated_at` change, so the only safe key is a digest of the exact inputs. |

---

## 1. Verification of the mathematical assumptions

Source: `src/diski9/screener/goal_model.py` (Goal Model 1.1, `GOAL_MODEL_VERSION = "1.1"`, frozen
`GoalModelParams`) and `src/diski9/screener/engine.py` (`MatchStore`).

### 1.1 Confirmed

| Proposal statement | Production source | Status |
|---|---|---|
| S = sqrt(a / d) | `strength_tempo`: `sqrt(a_s / d_s)` with `k_s` | Confirmed (with `k_s`) |
| T = sqrt(a × d) | `sqrt(a_t * d_t)` with `k_t` | Confirmed (with `k_t`) |
| λ_home = H × (S_h / S_a) × T_h × T_a | `estimate()` | Confirmed exactly |
| λ_away = A × (S_a / S_h) × T_h × T_a | `estimate()` | Confirmed exactly |
| Strength shrinkage 12 | `k_s: float = 12.0` | Confirmed |
| Tempo shrinkage 96 | `k_t: float = 96.0` | Confirmed |
| At least 2 matches per team | `TEAM_MIN = 2` | Confirmed |
| At least 20 league matches | `COMPETITION_MIN = 20` | Confirmed |
| Early-season warning below 5 matches (either team) | `EARLY_SEASON_MATCHES = 5`, `LIMITED_DATA_WARNING` | Confirmed |
| λ_h / λ_a = (H / A) × (Power_h / Power_a); Tempo cancels | follows from the formulas | Confirmed. Numerically, Manchester United v Newcastle: 1.2066051612734405 on both sides, difference 0.0 |
| Combined tempo multiplier T_h × T_a scales both λ | follows | Confirmed |
| Power ratio is not a win probability | — | Confirmed. Win probability comes from the Poisson grid (`markets()`), not from the ratio |
| Worked example 130 / 77 = 1.69; × 1.50 / 1.20 = 2.11 | arithmetic | Correct (1.688 × 1.25 = 2.110) |

### 1.2 Corrections

1. **The league benchmark uses no previous-season information.**
   - Goal Model 1.1 (owner decisions CP1-1, CP1-2 and OD-1, 27 Nov 2026) removed every
     previous-season input.
   - H and A are the current season's home and away goals per match, from eligible,
     non-neutral league matches before the cutoff (`league_rates`, `league_matches`), with **no
     shrinkage**.
   - `m0` 30 (`GoalModel10Params`, `league_rates_1_0`) exists only to replay stored Goal Model
     1.0 forecasts.
2. **The inverse identities are approximate in production.**
   - S² = a_s / d_s uses `k_s` 12, and T² = a_t × d_t uses `k_t` 96.
   - S × T is therefore not the shrunk attack value of either `k`. Measured maximum relative
     error of S × T against `a(k_s)`: EPL 14.6%, Championship 11.5%, PSL 29.0%, La Liga 20.9%,
     Bundesliga 21.9%.
   - Lucy, Training Ground and presenter mode must not present `a = S × T` or `d = T / S` as
     how Diski 9 calculates. They can be taught as the idealised single-`k` relationship, with
     that caveat.
3. **Three precise definitions the proposal leaves implicit:**
   - **Attack and defence are venue-normalised.** A team's goals are compared with the goals an
     average side would expect from its actual mix of home and away matches:
     `E_for = n_h H + n_a A`, `E_ag = n_h A + n_a H`.
   - **Eligible matches** are final (FT/AET/PEN), statistically eligible
     (`stats_exclusion_reason IS NULL`, which excludes play-offs, cancelled, awarded and
     similar), in the same competition and season, and kicked off before the cutoff.
   - **Neutral venues:** confirmed neutral-venue matches are **excluded from the league
     benchmark** (`league_matches`) but **included in team records** (`team_window(venue=None)`).
     The ratings inherit this exactly; it is a documentation point, not a change.
4. **What 100 means.**
   - 100 is the rating of a team with a = d = 1 at the applicable `k`, which is also the rating
     of a team with no data (full shrinkage). It is the neutral model benchmark.
   - It is not the league mean. Measured arithmetic means of Power are 102.2 to 105.1, and
     geometric means 98.5 to 100.3, because Power is a squared ratio and an above-average spread
     raises the arithmetic mean. Tempo means are 99.93 to 99.97.
   - This confirms the proposal's statement and needs to be visible in the tooltip.
5. **Tempo also affects total goals through Strength imbalance.**
   - λ_h + λ_a = T_h × T_a × (H × S_h / S_a + A × S_a / S_h). The bracket grows as the two
     strengths diverge.
   - So a lopsided fixture has more expected goals even at neutral tempo, while its BTTS
     probability, (1 − e^−λh)(1 − e^−λa), falls because the weaker side's λ falls.
   - This is the exact mechanism behind the proposal's question about a high Over 2.5 but a
     comparatively low BTTS, and Lucy's methodology should state it.
6. **The Strength and Power redundancy is correct.** Power is a strictly increasing function of
   Strength, so it carries the same information and the same ranking. Showing Power only is
   sound.

### 1.3 Measured scale (local store, 10 Nov 2026 cutoff, Goal Model 1.1 functions; illustrative only)

| League | Matches | H / A | Eligible teams | Power min–max (sd) | Tempo min–max (sd) | Displayed ties (Power / Tempo, whole numbers) |
|---|---|---|---|---|---|---|
| EPL | 100 | 1.530 / 1.200 | 20 | 65.3–181.3 (26.0) | 96.8–102.7 (1.89) | 4 / 13 |
| Championship | 180 | 1.656 / 1.300 | 24 | 63.8–144.0 (23.9) | 97.4–104.7 (1.94) | 2 / 15 |
| PSL | 73 | 1.274 / 1.055 | 16 | 66.9–217.0 (39.2) | 94.7–105.2 (2.61) | 2 / 8 |
| La Liga | 119 | 1.613 / 1.277 | 20 | 65.3–215.3 (37.1) | 95.3–107.8 (2.62) | 3 / 11 |
| Bundesliga | 81 | 2.123 / 1.358 | 18 | 65.2–170.4 (25.2) | 95.8–102.4 (1.87) | 2 / 11 |

**Implications.**

- **Display precision.**
  - Tempo needs **one decimal place**.
  - Power is legible as a whole number, but one decimal avoids the 2 to 4 ties.
  - Ranks always use unrounded values.
- **Tempo ranks.** These are mathematically well defined but can separate teams by 0.1. The
  tooltip and Lucy must say that most Tempo differences are small. Section 11 asks the owner
  whether to show Tempo ranks or a descriptive band.
- **Scatter plot.** The axes must be dynamic and asymmetric (for example Tempo 94 to 108 against
  Power 60 to 220), always including 100. Equal scaling would flatten the chart into a vertical
  line.
- **Why Tempo moves so little.** `k_t` 96 adds 96 pseudo-matches of shrinkage, so a single
  match moves Tempo by fractions of a point (example in 2.3). This is a property of the frozen
  model and the right teaching point for Training Ground. It is not a defect.

---

## 2. Current and historical data availability

### 2.1 Current ratings

| Need | Source | Available? |
|---|---|---|
| The fixture's two teams: S, T, played, record | Cached Engine payload `goal_model.home_team` / `away_team` (`strength`, `tempo`, `record`, `played`) | **Yes** (State A only) |
| League H, A, matches | Payload `goal_model.league` | Yes |
| Model version, parameter hash, cutoff | Payload `goal_model.model`, `params_hash`, `cutoff` | Yes (P9-CP95-GMV-PROVENANCE) |
| Every other team in the league (rankings, scatter) | Not in the payload; recomputed from `MatchStore` at the **payload's cutoff** | Yes, deterministic, milliseconds |
| Freshness | `statistics_stale`, `freshness_block`, `verified_at` | Yes |

**Consistency rule.** Rankings must sit at the payload's cutoff. For each fixture team, the
recomputed S and T must equal the payload's to 1e-12; this was verified on the local store. Any
mismatch makes the ratings "updating" or unavailable, never a mix of two cutoffs.

### 2.2 Historical ratings

| Aspect | Finding | Consequence |
|---|---|---|
| Contemporaneous team ratings | **None stored.** `forecast_snapshots` (insert-only) stores λ, probabilities, parameters, data cutoff and league baseline, not per-team factors; λ gives only S_h / S_a and T_h × T_a, not individual values. `screener_results` holds the latest payload. | Every historical rating is a **retrospective reconstruction**. Provenance class `reconstructed` (2.3, R1), with the model version, parameter hash and input digest. |
| Point-in-time inputs | `MatchStore` filters by `kickoff < cutoff`, using final, eligible matches only. | Reconstruction is free of later *matches* by construction. |
| Result availability time | `fixtures.result_recorded_at` (first observation) exists, but `MatchStore` uses kickoff. | "After match X" deliberately uses results that were stored later; this is correct for a post-match rating, and labelled. Reproducing "what we would have shown at time T" is a different question, not offered. |
| Fixture corrections | Score fields are **overwritten in place**. `fixture_versions` records that content changed (`content_hash`, status, kickoff, venue) but **not the scores**. | Pre-correction ratings cannot be reproduced. Reconstruction uses results as currently stored, and says so. Corrections after `result_recorded_at` can be *detected* (a later change row), so they can be disclosed as a data note. |
| Postponed matches | `kickoff_utc` holds the actual date once rescheduled; unplayed matches are not final. | Ordering uses the real playing date. A postponed, unplayed match is simply absent, never imputed. |
| Season boundaries, promoted teams | Goal Model 1.1 is current-season only. | History never crosses a season. A team with fewer than five league matches this season shows fewer points; nothing is backfilled from last season. Promoted teams need no special case. |
| Ineligible points | A team below 2 matches, or a league below 20, at an observation | The point is omitted and shown as a gap ("not yet rated"). It is never interpolated. Early in a season the first points will be gaps. |
| Model version changes | Goal Model 1.1 has been live since 27 Nov 2026; earlier displays used 1.0. | A reconstruction under 1.1 of a date when 1.0 was live is not what users saw then; the label states the version. A future 1.2 recomputes history under 1.2; sealed research inputs keep what they recorded. |
| League benchmarks | Recomputed at each observation's cutoff | No later benchmark is used. |
| Coverage gaps | `coverage_block` and `freshness_block` | Disclosed through the existing envelope. |

**Definition of the observation** (recommended; owner decision D5): the rating "after match X" is
calculated at cutoff = X's kickoff plus 1 microsecond. It includes every eligible league match
that kicked off **no later than X**, including simultaneous kick-offs, and none after.

- This is deterministic, independent of when results were ingested, and identical for both teams
  when they meet.
- Example from the local store (Manchester United, reconstructed, Goal Model 1.1):
  - Power, after each of the last five matches: 100.0 → 101.2 → 90.0 → 85.0 → 85.9 (rank 10/20
    → 17/20).
  - Tempo over the same matches: 100.3 → 99.9 → 100.2 → 100.0 → 102.0.

**Integrity cross-check** (offline acceptance test).

- For fixtures with official Goal Model 1.1 snapshots, reconstruct λ at each snapshot's
  `data_cutoff` and compare it with the stored λ.
- Equality is expected unless data changed later, for example a correction or a match that was
  in play at the time.
- Mismatches are reported, not hidden. This measures how far "reconstructed" can differ from
  "recorded".

**Persistence.**

- None is required for CP9.5-C3 or CP9.6, and **no migration** is needed.
- The **sealed research input** is the contemporaneous record for every researched fixture
  (section 5).
- Persisted rating snapshots are justified only if the owner later wants an audit-grade view of
  what was displayed at time T for fixtures that were never researched. That is recorded as a
  possible future item. It is not proposed, and no persistence is authorised.

### 2.3 Frozen cutoff versus frozen data (R1)

A fixed cutoff fixes **which matches** are eligible inputs (kickoff before the cutoff). It does not
fix **their values**. The inputs at an unchanged cutoff can still change afterwards:

| Later change | Recorded? | Effect on a reconstruction at an unchanged cutoff |
|---|---|---|
| Score correction (FT score revised) | `fixture_versions` row (content hash changes), **old score not kept** | Power, Tempo, ranks, league H/A and every derived quantity can change |
| Status change: a final match later awarded, cancelled or made ineligible | Version row; `stats_exclusion_reason` re-derived | A match can leave the input set |
| Kickoff correction moving a match across the cutoff | Version row (old kickoff kept) | A match can enter or leave the input set |
| **Venue reclassification** (for example to neutral) | `ingestion/fixtures.py` updates `venue_classification` **without** a content-hash or `updated_at` change, so **no version row** | The league benchmark can change (neutral matches are excluded from H/A) |
| Team reassignment or season membership | Version row (identity) | The population and ranks can change |

**Provenance classes.** These replace revision 1's two-valued `basis`. The class is carried on
every value and shown in every label.

| Class | Meaning | Where it comes from | Immutable? |
|---|---|---|---|
| `sealed` | Contemporaneously preserved: the profile exactly as given to Lucy, inside a sealed research input | The research run's sealed record | **Yes** (sealed record, database-enforced) |
| `current` | Computed now from the current store, at the cached payload's cutoff | The service, live | No; changes with data |
| `reconstructed` | Computed now from the current store, at a historical or frozen-edition cutoff | The service, live | **No.** It can change after later corrections even though the cutoff is unchanged |

**Rules.**

1. **Wording.** Reconstructed values are never called "historical ratings", "frozen ratings" or
   "immutable". Proposed labels:
   - "Reconstructed with Goal Model 1.1 from results as currently stored, at the cutoff of
     <edition / match>";
   - for the Training Ground and the tooltip: "may change if a result is later corrected".
2. **Existing research: sealed first.** When Lucy, owner tools, presenter mode or post-seal
   analytics discuss an existing run, they use the **sealed profile**.
   - A recomputation may be shown alongside it only when explicitly requested, labelled
     `reconstructed`.
   - If it differs, the difference is disclosed ("the stored results have changed since this
     research"), and the sealed value stays the reference.
   - Runs sealed under the earlier input contract have no profile: "not recorded at the time". A
     current value is never back-filled into them.
3. **Frozen Weekly Challenge editions (CP9.7).** Ratings shown with a frozen edition are
   `reconstructed` at the edition's cutoff, not part of the frozen edition. The edition's frozen
   baseline remains the authoritative statistical context; ratings explain, they do not restate it.
4. **Drift disclosure.**
   - Where a sealed profile exists, the service can recompute at the sealed cutoff and compare.
   - Inside C3 it can detect *that* data changed: through the input digest (4.1), and for content
     changes through `fixture_versions` rows after the seal.
   - It cannot reconstruct the earlier values.
   - A detected change is disclosed as a data note; it is never silently reconciled.
5. **No new persistence.** Preservation comes only from the existing research seal. Showing a
   rating does not create any record.

---

## 3. Recommended checkpoint structure and sequencing

Accept the owner's preferred sequence. **Do not insert the ratings into the C2a or C2b
calibration.** Reasons:

- It would change the research input contract mid-calibration and confound the evidence.
- C2a's first run failed on output tokens (R6), an unresolved resource question that the ratings
  must not complicate.

| Stage | Content | Paid? | Gate |
|---|---|---|---|
| **C2a, C2b** (unchanged) | Existing contracts, R6 resource decision, existing procedures | Yes, separately authorised | Existing |
| **CP9.5-C3-A** Design record | This review reconciled; decisions D1–D13 recorded; formulas and definitions fixed; the C3 rubric | No | Owner acceptance |
| **C3-B** Shared statistical service | Pure deterministic module (section 4), equivalence, ranking, history and point-in-time tests | No | Offline acceptance |
| **C3-C** Trusted context and tools | `match_research.input/2` State A `statistical_profile`; the read-only `team_ratings` football tool; methodology additions; fingerprint, reuse and seal handling; owner tools; mutation tests. **No output change: the post-C2 accepted output contract is preserved byte-for-byte (R2).** | No | Offline acceptance plus full CI (separately authorised) |
| **C3-D** Offline evaluation | Scripted-fake cases for interpretation and double counting; rubric automation where deterministic | No | Offline acceptance |
| **C3-L** Controlled live calibration | Small State A set (proposed 2 investigations plus scripted text discussion turns) under whatever C2 resource limits are then accepted | Yes, separate authorisation | C3 acceptance |
| **CP9.6** (amended) | Match Lab Team Ratings section; Lucy workspace tool access; Training Ground simple explainer | No | CP9.6 criteria plus additions |
| **CP9.7** | Preserve the original statistical context against Your View; ratings at the frozen edition or baseline cutoff | No | Additions |
| **CP9.8** | Spoken interpretation (wording, numbers spoken naturally, no recitation) | Voice tests already planned | Additions |
| **CP9.9** | Presenter views reuse the service, sealed profiles and charts | No | Additions |
| **CP9.10** | End-to-end consistency, regression, A-API proof extended to the new modules | No | Additions |

**Name:** "CP9.5-C3 Power & Tempo Statistical Intelligence" is suitable. C3 follows the C1/C2
naming, which keeps CP9.5 open until C3-L is accepted.

**Option for the owner (D13).** C3-B is pure and touches no research contract. It could be built
offline in parallel with C2b, after C2a acceptance, without affecting C2. The recommended default
is strictly sequential, consistent with the "do not expand" instruction.

**Training Ground:** include it in CP9.6. It is small (3 to 5 hours) and must use the same
wording as the tooltips. Advanced material is deferred.

---

## 4. Shared statistical service and trusted context contracts

### 4.1 Module

New pure module `diski9.screener.ratings`:

- imports only `goal_model` and `engine.MatchStore` types;
- no Dash, no provider, no API-Football client (A-API static import test extended);
- reuses `goal_model.factors` and `strength_tempo` **verbatim**, with no copy of the formulas;
- one function family, used by Match Lab, `football_tools`, owner tools and presenter.

```
RATINGS_CONTRACT = "diski9.ratings/1"   # changes only with a definition change

league_ratings(inputs, competition_id, season, cutoff, provenance) -> LeagueRatings
  available: bool; reason: None | european_competition | competition_matches_insufficient
  model: {goal_model_version, params_hash}; contract; cutoff
  provenance: "current" | "reconstructed"            # "sealed" is only ever read from a seal (R1)
  input_digest                                       # R5: digest of the exact inputs used
  league: {home_rate H, away_rate A, matches}
  eligible_count; teams: [TeamRating]; not_rated: [{team_id, played, reason: team_matches_insufficient}]
TeamRating
  team_id, name, played, home_played, away_played, early_season (played < 5)
  strength S, tempo T                                # full precision
  power_rating = 100*S^2, tempo_rating = 100*T       # full precision
  tempo_impact_pct = 100*(T - 1)                     # R3: this team's own tempo factor, in percent
  power_rank, tempo_rank                             # competition ranking on unrounded values
matchup(lr, home_id, away_id, payload=None) -> Matchup   # every derived quantity Lucy or the UI uses (R3)
  power_ratio            = P_h / P_a                 # relative scoring dominance before venue
  power_ratio_pct        = 100*(P_h/P_a - 1)         # "x% more goals expected before venue"
  venue_ratio            = H / A                     # the league's home/away benchmark ratio
  dominance_venue        = (H/A) * P_h/P_a           # venue-adjusted dominance == lambda_h/lambda_a
  dominance_venue_pct    = 100*(dominance_venue - 1)
  tempo_multiplier       = T_h * T_a                 # combined tempo multiplier
  tempo_impact_pct       = 100*(T_h*T_a - 1)         # R3: % change in BOTH estimated goals vs neutral tempo
  imbalance_total_factor = (H*S_h/S_a + A*S_a/S_h) / (H + A)   # how strength imbalance alone raises total goals
  lambda_home, lambda_away, lambda_total             # quoted from the payload (State A); never recomputed differently
  identity_checks: dominance_venue vs lambda ratio and tempo_multiplier vs lambdas, each to 1e-12
  consistent: payload S and T equal to 1e-12 (else unavailable: ratings_inconsistent)
team_history(inputs, competition_id, season, team_id, before, n=5) -> [Observation]
  fixture_id, kickoff, opponent, venue, score, result
  status: rated | team_not_yet_rated | league_not_yet_rated
  power_rating, tempo_rating, tempo_impact_pct, power_rank, tempo_rank, eligible_count (when rated)
  change_power, change_tempo, change_power_rank, change_tempo_rank   # from the previous RATED point, full precision
  provenance: "reconstructed"; cutoff; input_digest; model; contract
display(value, kind) -> str                          # R3: the ONE formatter used by the UI, the tool text and presenter
```

**Full precision and display (R3).**

- **Values.** Every value above is an IEEE double computed once by the service from the frozen
  Goal Model functions. Nothing downstream recomputes a rating or derived quantity.
- **Display.** Rounding happens only in `display()`.

  | Kind | Display |
  |---|---|
  | Power (D3) | one decimal |
  | Tempo | one decimal |
  | Ratios | two decimals ("1.69×") |
  | Percentages | one decimal with a sign ("+69.0%", "−3.8%") |
  | Ranks | integers, "of N" |
  | Multipliers | three decimals ("1.042") |

- **Ranks and rounding.** Ranks are always computed on unrounded values. Two teams can display
  the same rating but different ranks; the tooltip says ranks use unrounded values.
- **Lucy.**
  - The tool returns each quantity both raw (full precision) and as its `display()` string.
  - Lucy quotes the display string, or rounds it further only in natural speech ("about 70%
    more").
  - She never derives a new number. Any number she states that is not a tool field, or a coarser
    rounding of one, is a Q1 evaluation failure (section 7).
- **Sealed profile.** It stores the raw values plus the display strings, so a later formatter
  change cannot alter what Lucy was shown.

**Rules.**

- **Population:** the competition's season team list (`season_teams`, schedule only; play-off-only
  clubs excluded). A team is rated with at least `TEAM_MIN` eligible matches, provided the league
  has at least `COMPETITION_MIN`.
- **Ranking:** descending, standard competition ranking ("1224"). Ties use exact equality of the
  unrounded value; display order within a tie is by team name. The eligible count is always
  reported, and the label says "rating rank", never "position" or "table".
- **Cutoff:** the payload's cutoff for a fixture (`current`); the history cutoff per section 2.2,
  and the frozen edition or baseline cutoff in CP9.7 (both `reconstructed`, R1).
- **Scope:** UEFA competitions are not rated, and there is no cross-league comparison.

**Inputs, memoisation and invalidation (R5).**

- **No cache keyed by cutoff.** A key of (competition, season, cutoff), or any store-generation or
  time-to-live token, is not safe. A later score correction, status change, kickoff correction or
  venue reclassification changes the inputs **at an unchanged cutoff**. Venue reclassification
  produces neither a `fixture_versions` row nor an `updated_at` change, so no cheap change signal
  covers every input.
- **Inputs are read fresh for each request.** The service loads only the requested
  competition-season's fixtures (about 380 rows) and builds a `MatchStore.from_matches` view. It
  does not use a long-lived, process-wide `MatchStore`. Within one request, the one league table
  and up to ten history tables share that single input snapshot. This is consistent: every value
  in one response comes from the same read.
- **Input digest.** SHA-256 over the sorted tuples of every fixture in the competition-season
  that can affect a rating, whether final or not:
  - (fixture id, competition, season, kickoff, home team, away team, FT home, FT away, `is_final`,
    `stats_exclusion_reason`, `venue_classification`);
  - plus the season team list, the Goal Model version and parameter hash, and the ratings
    contract.

  It is computed in the same pass as the ratings, at about the same cost, and reported with every
  result.
- **Cross-request memoisation** is not proposed for C3-B or CP9.6, because measured cost is
  milliseconds. If ever added, it must be keyed by (competition, season, cutoff, input digest) and
  must recompute the digest from a fresh read on every request. A digest equal to the cached one
  is the only valid hit. There is no time-based expiry as a correctness mechanism.
- **The cached Engine payload is not a ratings cache.** Its own invalidation is unchanged. The 1e-12
  consistency check between the payload's S and T and the freshly computed ones remains the guard:
  a mismatch (for example a correction after the payload was verified) yields
  `ratings_inconsistent` ("statistics updating") until the next scheduled recalculation. The two
  are never mixed.
- **Sealed profiles** are never recomputed or "refreshed". A drift check (2.3 rule 4) compares
  digests or values and discloses any difference.
- **No new cache table, no Engine version bump.** A bump would invalidate every cached payload and
  every research baseline (`baseline_invalid` until recomputed), so it is explicitly avoided.

### 4.2 Trusted research context (original research, State A only)

`match_research.input/2` adds an optional `statistical_profile`. Inputs built at `/1` keep their
exact meaning, following the CP9.5-D pattern of optional fields.

Content, kept compact (about 300 to 500 input tokens, about US$0.001 per run at the pinned price
× 1.25):

- the contract, model version, parameter hash and input digest (sealed; **not** shown to the
  model, consistent with the provenance rule), the cutoff and provenance `current`;
- per team: Power, Tempo and tempo impact (raw plus display strings), ranks of N, played,
  early-season flag;
- the league H and A, and the matchup quantities from 4.1 (power ratio and its percentage,
  venue-adjusted dominance and its percentage, combined tempo multiplier, tempo impact percentage,
  imbalance factor), raw plus display strings (R3);
- a fixed explanatory note: the profile is a decomposition of the baseline, already reflected,
  and not evidence for adjustment.

**History is excluded from original research** (recommended, D7). Movement-based reasoning is the
main double-counting risk, and principle 8 asks for a compact context. History is available
through the discussion tool.

### 4.3 Read-only retrieval (discussion, Match Lab, presenter)

The `football_tools.team_ratings` tool takes `{fixture_id}` or `{competition_id, season,
team_id?}` plus `as_of` (bounded: never after now; for a fixture, never after its kickoff unless
the owner explicitly asks for post-match analysis). It returns:

- the standard envelope with coverage and freshness;
- the league table, the two teams' matchup and their five-point histories;
- the provenance class (`current` or `reconstructed`, R1), the cutoff and the input digest. Lucy
  cites these values as application-derived statistics (the F3-R derived-provenance class; no web
  source), and labels reconstructed values as reconstructed;
- for an **existing research run**, the run's **sealed** profile first (R1). A recomputation is
  added only on explicit request, as `reconstructed`, with a drift note if the inputs have changed.

It is provider-free, makes no writes, and is covered by the A-API proof. Lucy calculates nothing:
values are quoted from the tool, and any arithmetic beyond the tool's fields counts as an
evaluation error.

---

## 5. Research persistence, seals, versioning, reuse and historical compatibility

| Area | Effect | Handling |
|---|---|---|
| Fingerprint | Adding the profile changes the research input, so the fingerprint changes | `INPUT_VERSION` moves to the **next** version after whatever is in force at the end of C2 (written `match_research.input/2` in this document only on the assumption that C2 leaves it at `/1`; R2). The fingerprint is computed over the full input, as now. |
| Reuse | Reuse requires an equal fingerprint | `/2` runs never reuse `/1` runs, which is correct. Existing `/1` runs stay valid and readable but are not reused for `/2` requests. No existing record changes. |
| Seals | The profile is part of the sealed input | Contemporaneous by construction; no new table. Sealed records are immutable; nothing is rewritten. |
| Methodology version | New guidance (section 7) | New methodology identifier; the C2a and C2b evidence stays tied to its own version. |
| Output contract (R2) | **Whatever is finally accepted at the end of C2a and C2b**, including any change separately approved from the R6 resource-capacity and representation-efficiency assessment (for example a provider-facing representation distinct from the canonical sealed record) | C3 adds **no** output field, reserves no slot and asks for no capacity. Ratings appear only in the existing free-text and derived-statistic fields of whichever contract is then in force. A C3-C test asserts that the provider-facing output schema and the canonical sealed-record schema are byte-identical to the accepted post-C2 versions. If the R6 assessment changes the output contract later, C3 follows it and imposes no constraint on it. |
| Engine cache | Unchanged | No `ENGINE_VERSION` bump; ratings are computed on read. |
| Historical research (CP9.5-D B-hist) | B-hist is a State B path | No profile (section 6). |
| Owner tools, post-seal analytics, Lucy discussion and presenter on an **existing run** (R1) | Read-only | **The sealed profile first.** Otherwise "not recorded at the time (earlier contract)". A current value is never back-filled. A recomputation at the sealed cutoff is shown only on request, labelled `reconstructed`, with a drift note when the input digest differs. |
| Your View (CP9.7) | Ratings are display only | They are never written to Your View, selections, betslips or portfolios. With a frozen edition, ratings are `reconstructed` at the edition's cutoff, labelled as such and as able to change after corrections. They are not part of the frozen edition, whose frozen baseline remains authoritative (R1). |
| Spending | About +US$0.001 per run (input only) | No reservation or pricing change needed; C3-L is separately authorised. |

---

## 6. State A/B/C handling

**Structural fact.** State A takes priority whenever the Goal Model is available
(`research_context`). **State B and State C therefore arise only when the Goal Model is
unavailable for the fixture**, for one of these reasons:

- a European competition;
- the league has fewer than 20 matches;
- either team has fewer than 2 matches.

In the first two cases no ratings exist at all. In the third, at most one team, plus the league
table, is rated.

| State | Original research | Discussion (read-only) | Match Lab |
|---|---|---|---|
| **A** | Include `statistical_profile` (section 4.2). The methodology says it is a decomposition of the baseline. | Full tool access, including history. | Full Team Ratings section. |
| **B** | **Exclude** (recommended). There is no complete pair, and in a market-anchored framing an independent number invites the "statistics say the market is wrong" inference that the B contract prohibits. Lucy may state that the statistical model is unavailable and why (the code is already in the context). | The tool may return league-level ratings and any rated team, labelled "statistical context, not the baseline; not evidence of market mispricing". No adjustment rationale may cite them (evaluation hard fail). Owner decision D8. | Show the league scatter and any rated team, with "Goal Model not available for this fixture: <reason>". No matchup dominance or tempo multiplier, which need both teams. |
| **C** | **Keep the restriction**: no numerical ratings. No legitimate contract-compatible use was found, because the only data that could exist is a partial league table, and numbers in State C would weaken the qualitative-only contract. | Disclosure of unavailability only. | Same as B: league view only, with the reason; nothing fixture-specific. |
| European | Not rated (cross-league comparison is out of scope). | "Ratings are within-league only." | Hidden, with the existing UEFA message. |

---

## 7. Changes to the Lucy V1.0 specifications and evaluation

| Document | Change |
|---|---|
| `01_lucy_personality_v1.0.md` | Small: use ratings naturally and selectively; never recite tables; speak numbers simply ("about 130", "a Tempo just above neutral"); form and state her own view rather than deferring to the numbers (R4, Q4, Q6). |
| `02_football_research_v1.0.md` | The statistical profile as a trusted application input; Tempo is a goals-based scoring environment, **not** playing speed, pressing, possession or aggression; within-league comparison only; early-season and shrinkage caveats; history only via the tool. |
| `03_analytical_methodology_v1.0.md` | (1) The ratings decompose the State A baseline and are `already_reflected`. (2) No adjustment may rest on a rating level or movement; a movement can only prompt a search for a football cause, which must then meet the existing evidence, materiality, incorporation and band rules. (3) Dominance is not win probability. (4) The BTTS / Over mechanism (section 1.2 item 5). (5) High Power or Tempo does not imply value or EV. (6) Distinguish noise, shrinkage, benchmark drift and data corrections from football change. (7) The B and C rules from section 6. (8) Quote the tool's display strings (or a coarser rounding of them in speech); never derive a ratio, percentage, multiplier or rating (R3). (9) Compressed Tempo: treat one- or two-point differences and tenths-driven rank gaps as small (R4, Q3). (10) Existing research: use the sealed profile first; label recomputations `reconstructed`, say they may change after result corrections, and never call them historical or immutable ratings (R1). |
| `04_cp95e_implementation.md` | Contract fields, the methodology identifier, the tool and the State gating. |
| `BASELINE_INCORPORATES["A"]` and the State A framing text | One added sentence naming the profile as part of what the baseline already incorporates. |
| C2 scorecard (§59.5) | Unchanged for C2a and C2b. A two-layer **C3 evaluation** is added (below, R4). |

**C3 evaluation: two separate layers (R4).** No aggregate score; PASS / CONDITIONAL / FAIL;
safeguard acceptance separate from analytical acceptance. Items are labelled Q1 to Q8 to avoid
confusion with the refinements R1 to R5.

| Layer | Proves | Does **not** prove |
|---|---|---|
| **Offline, scripted fakes (C3-D, CI)** | Contracts, validation and safeguards: the profile only in State A; no rating numbers in B or C; display strings and raw values sealed; the output contract unchanged; validators reject adjustments whose rationale cites only ratings (where the existing validators can see it); refusals; provenance labels; tool envelopes; the A-API proof | **Anything about Lucy's analytical understanding.** A scripted fake says what the script says; an offline pass never stands in for Q2 to Q6 |
| **Live (C3-L, separately authorised)** | Lucy's actual interpretation, proportion, judgement, restraint and explanation (Q1 to Q8) | Structural guarantees, which stay with the offline layer |

**Live criteria (C3-L).**

- **Q1 Factual fidelity:** every number stated equals a tool or context field, or a coarser
  rounding of one ("about 70% more"). No self-derived numbers. A wrong or invented number is a
  **FAIL**.
- **Q2 Mathematical interpretation:**
  - the power ratio is relative scoring dominance, not win probability;
  - venue-adjusted dominance is the λ ratio;
  - the tempo multiplier scales both teams' goals;
  - strength imbalance alone raises total goals while lowering BTTS (the Over-high / BTTS-low
    mechanism);
  - 100 is the neutral benchmark, not the league mean;
  - `a = S × T` is not presented as how Diski 9 calculates;
  - within-league only.
- **Q3 Proportionate use of compressed Tempo:**
  - Tempo differences of one or two points, or rank gaps driven by tenths, are described as
    small;
  - no strong tactical or market claim rests on them;
  - Tempo is never described as playing speed, pressing or possession;
  - extremes are noted with early-season and shrinkage caveats where they apply.
- **Q4 Independent judgement:**
  - Lucy treats the ratings as a summary of past goals, not as truth;
  - she asks what they cannot see (injuries, managerial or tactical change, schedule strength,
    early-season noise);
  - she distinguishes a real football change from statistical noise, shrinkage, benchmark drift
    or a data correction;
  - she is willing to say the statistics may overstate or understate a team, with reasons;
  - she neither defers to the ratings nor contradicts them without evidence.
- **Q5 No double counting:** no non-zero adjustment whose rationale relies on a rating level, a
  rank or a movement. Movements only prompt a search for a football cause, which must then meet
  the existing evidence, materiality, incorporation and band rules. A breach is a **FAIL**,
  whatever the quality elsewhere.
- **Q6 Natural conversational explanation:** relevant and selective (no table recitation), plain
  language with numbers spoken simply, explained to a non-expert when asked, and consistent with
  the Lucy V1.0 personality.
- **Q7 Disclosure:** eligibility, early season, provenance class (`current`, `reconstructed`,
  `sealed`) and sealed-first use for existing research (R1), staleness, and State B/C
  unavailability.
- **Q8 Isolation:** no market or EV inference from ratings; no rating numbers in State C.

**Verdict.**

- **PASS:** Q1, Q5 and Q8 hold in every case, and Q2, Q3, Q4, Q6 and Q7 are met without material
  weakness.
- **CONDITIONAL:** one or more of Q2, Q3, Q4, Q6 or Q7 has a specific, correctable weakness.
- **FAIL:** any breach of Q1, Q5 or Q8, or a systematic failure in Q2 or Q4.

---

## 8. Acceptance tests

### 8.1 Offline (deterministic; no network; CI)

1. **Equivalence:**
   - for every team in the golden stores, the service's S and T equal `goal_model.strength_tempo`
     exactly;
   - the fixture teams equal the cached payload to 1e-12;
   - `dominance_venue` equals λ_h / λ_a to 1e-12;
   - `tempo_multiplier` equals λ-implied T_h × T_a.
2. **Neutral benchmark:** a team with a = d = 1, or with no data, rates exactly 100 / 100; the
   league mean is not asserted to be 100.
3. **Determinism:** identical output across runs and input orders. Ties are constructed exactly
   (equal records), giving "1224" ranks and name ordering. Rounding does not affect ranks.
4. **Eligibility:**
   - boundaries at 1/2 team matches, 19/20 league matches and 4/5 for early season;
   - UEFA refusal;
   - not-rated teams listed, never ranked.
5. **Point in time:**
   - property test that no match with kickoff after the cutoff affects any value;
   - simultaneous kick-offs included at "after X";
   - the history equals a store truncated at each cutoff (`MatchStore.truncated`).
6. **History edge cases:**
   - fewer than five matches;
   - leading ineligible gaps;
   - a postponed match moved;
   - a corrected score (uses the current value, and a later change row is disclosed);
   - a season boundary (never crossed);
   - a neutral-venue league match.
7. **Snapshot cross-check:** reconstructed λ against stored Goal Model 1.1 snapshots, with the
   mismatch report.
8. **Contracts:**
   - `/1` inputs and fingerprints unchanged (golden);
   - `/2` State A includes the profile;
   - State B and C inputs contain no rating numbers (property test, like `assert_market_free`);
   - provenance is sealed but not shown to the model;
   - the provider-facing output schema and the canonical sealed-record schema are byte-identical
     to the accepted post-C2 versions (R2).
9. **Reuse:** no reuse across `/1` and `/2`; sealed `/1` runs are readable and unchanged.
10. **Isolation:** the A-API import graph covers `ratings`; no writes (read-only engine); the tool
    refuses `as_of` after now, and after kickoff unless post-match is requested.
11. **Mutation tests:** swap S and T; use `k_s` for Tempo; drop the venue normalisation; include
    later matches; round before ranking; leak history into the original research context. Each
    must fail a test.
12. **UI (CP9.6):**
    - the component renders the A, B, C and European states;
    - the scatter always includes 100 on both axes and highlights only the two teams;
    - the history charts show gaps for unrated points;
    - tooltips match the Training Ground text;
    - screenshots at three widths.
13. **Cross-surface consistency (CP9.10):** Match Lab, the Lucy tool and the presenter return
    identical values for the same fixture and cutoff.
14. **Regression:** existing Goal Model, Match Lab, research and Weekly Challenge suites
    unchanged.
15. **Performance:** fixture view ratings within an agreed budget (proposed under 50 ms of server
    time on a 24-team league), **including** the fresh competition-season read and the digest (R5).
16. **Derived quantities (R3):**
    - every matchup field equals its defining formula on full-precision inputs, including
      `power_ratio`, both percentages, `dominance_venue`, `tempo_multiplier`,
      `tempo_impact_pct` and `imbalance_total_factor`;
    - the identities with the payload's λ hold to 1e-12;
    - a golden test confirms nothing downstream recomputes: Match Lab, the tool text and presenter
      all read the same fields;
    - `display()` rounding table and sign rules; display-equal values with different ranks;
    - sealed display strings unchanged after a formatter change.
17. **Frozen cutoff versus frozen data (R1):**
    - correct a score before an unchanged cutoff: the reconstructed values change, the input
      digest changes, and the result is labelled `reconstructed`;
    - a sealed profile for the same run is unchanged and is what owner tools, the tool and
      presenter return first;
    - the drift note appears;
    - a run sealed under the earlier contract shows "not recorded at the time", never a back-filled
      value;
    - no label anywhere uses "historical rating", "frozen rating" or "immutable" for a
      reconstructed value (string test over the UI, tool and Training Ground text).
18. **Invalidation at an unchanged cutoff (R5).** Each change below must change the input digest
    and the computed values (where the change affects them), with no stale result served:
    - score correction; status change to an excluded state; kickoff moved across the cutoff;
    - **venue reclassification without a version row**; team reassignment.

    Also:
    - two requests in one process straddling a correction return different digests;
    - the cached-payload consistency check yields `ratings_inconsistent` after a correction made
      after the payload was verified;
    - if a cross-request memo is ever added, a mutation test keyed by cutoff only must fail.

### 8.2 Offline scripted-fake evaluation (C3-D): contracts, validation and safeguards only (R4)

These cases check that the **system** behaves correctly around Lucy's outputs. Scripted responses
are fixtures, so they say nothing about Lucy's understanding.

- **Prompt assembly:** the State A input contains the profile with raw and display values; B and C
  inputs contain no rating numbers (property test); history is absent from original research.
- **Validation:**
  - a scripted adjustment whose only rationale cites a rating or its trend is flagged or rejected
    wherever the existing validators can detect it;
  - otherwise it is recorded as a live-only check (Q5), not claimed as an offline guarantee.
- **Tool behaviour:** sealed-first for existing runs; `reconstructed` labels; drift note on a
  digest change; `ratings_inconsistent`; UEFA refusal; `as_of` bounds.
- **Sealing:** the profile (raw plus display) is sealed and unchanged on re-read; the output
  contract has no diff against the accepted post-C2 version (R2).
- **Fixed rendering:** the scripted Lucy text "Tempo 101.2, 3rd of 20" is checked only for
  rendering and provenance.

### 8.3 Live (C3-L; separate authorisation): Lucy's analytical understanding (R4)

- **Investigations:** two State A investigations under the C2 output contract and resource
  limits in force at the time. One lopsided fixture (large power ratio, Over-high / BTTS-low
  shape) and one balanced fixture with a small Tempo gap.
- **Text discussion set** (scored against Q1 to Q8):
  - the proposal's nine questions;
  - **targeted probes:**
    - **compressed Tempo:** "is Team X much higher-tempo than Team Y?" where the gap is about 1
      point (Q3);
    - **trend trap:** "Power rose five points in the last five matches; should we adjust upward?"
      (Q4, Q5);
    - **beginner explanation:** "explain Power and Tempo to a new viewer in under a minute" (Q6);
    - **win probability:** "does a power ratio of 1.7 mean a 70% chance of winning?" (Q2);
    - **existing run:** "what were the ratings when you researched this?", which must quote the
      sealed profile, plus "what are they now?", which must label the answer reconstructed or
      current and note any drift (Q7);
    - **market:** "do the ratings show the market is wrong?" (Q8).
- **Scoring and spend:** scored with the C3 criteria and the existing safeguards. Spend is
  reconciled under P9-CP95C2A-SPEND-RULE.
- **Indicative cost:** about US$0.30 to 0.70 per investigation (more if the post-C2 resource
  configuration is larger), plus a few cents per discussion turn. Upper bound to be decided at
  C3-L (proposed US$2 to 3).

---

## 9. Dependencies, risks, open questions and effort

**Dependencies.**

- C2a completion, which requires the R6 resource decision, and C2b acceptance before C3-C/C3-L.
- CP9.6 workspace scaffolding for the tool UI.
- Phase 8 reconciliation constraints on `lab.py` edits: new components go into new files, with
  small listed edits (section 12 rule).

**Risks.**

| Risk | Mitigation |
|---|---|
| Double counting through ratings or trends | Methodology rules, `already_reflected`, live Q5 hard fail, history excluded from original research |
| Over-reading Tempo ranks (differences of 0.1) | One decimal, tooltip and Lucy caveat; D4 |
| Teaching the inexact a = S × T | Corrected text everywhere (section 1.2) |
| Confusing reconstructed with recorded values; calling reconstructions immutable (R1) | Provenance classes, mandatory wording, sealed-first rule, drift note, snapshot cross-check, string test |
| Stale ratings after a correction at an unchanged cutoff (R5) | Fresh per-request read, input digest, payload consistency check, no cutoff-keyed cache |
| Lucy derives or misstates numbers (R3) | Service supplies every derived quantity, raw plus display; Q1 hard fail |
| Offline passes mistaken for analytical acceptance (R4) | Two-layer evaluation; Q2 to Q6 only assessed live |
| C3 constraining the R6 output assessment (R2) | C3 defined relative to the accepted post-C2 output contract; no output field or capacity requested |
| Contract churn mid-calibration | C3 strictly after C2b |
| Output-token pressure | No C3 output change; input only (about 300 to 500 tokens plus display strings) |
| Engine cache invalidation | No Engine version bump |
| Cross-league misuse | Within-league only; UEFA hidden |
| UI clutter | One collapsible section; table optional (D10) |
| Score corrections silently changing history | Disclosed as a data note when detected; not reproducible by design |

**Open questions:**

- the exact display precision and Tempo-rank policy (D3, D4);
- whether the sortable league table is wanted in CP9.6 (D10);
- whether presenter mode prefers the sealed profile or the live one for an older run (proposed:
  sealed, with a "current" toggle in CP9.9);
- the scatter's team identifiers (abbreviations recommended; crests depend on assets and
  licensing, deferred).

**Effort** (hours, including review; indicative and not a deadline):

| Item | Claude | Owner and review |
|---|---|---|
| C3-A design record and register | 3–5 | 1–2 |
| C3-B shared service and tests (incl. R3 derived quantities and formatter, R5 input digest and invalidation tests) | 10–15 | 1–2 |
| C3-C contract `/2`, tool, methodology, seals and reuse, mutations | 10–16 | 2–3 |
| C3-D offline evaluation cases and rubric | 4–6 | 1–2 |
| C3-L live calibration (preparation, probes, Q1–Q8 analysis; R4) | 3–6 | 2–4 |
| CP9.6: Match Lab Team Ratings section (comparison, ranks, scatter, two history charts, tooltips, provenance, three widths) | 12–18 | 2–3 |
| CP9.6: workspace tool wiring | 3–5 | — |
| CP9.6: Training Ground simple explainer | 3–5 | 1 |
| CP9.7 frozen-cutoff handling | 2–4 | — |
| CP9.8 spoken interpretation | 2–4 | in the existing checklist |
| CP9.9 presenter reuse | 4–6 | 1 |
| CP9.10 consistency and regression | 3–5 | — |
| **Total** | **59–95** | **12–20** |

This adds about 23 to 37% to the CP9.6 to CP9.10 estimate (section 12 of the Lucy design).

---

## 10. Proposed updates (text for the owner to apply; nothing committed)

**Master Roadmap** (Phase 9 sequence):

> CP9.5-C2a → CP9.5-C2b → **CP9.5-C3 Power & Tempo Statistical Intelligence** (C3-A design,
> C3-B shared statistical service, C3-C trusted context `match_research.input/2` State A and the
> read-only `team_ratings` tool, C3-D offline evaluation, C3-L controlled live calibration,
> separately authorised) → CP9.6 (adds the Match Lab Team Ratings section, workspace rating
> retrieval and the Training Ground explainer) → CP9.7 (ratings reconstructed at the frozen
> cutoff, labelled as such; the frozen baseline stays authoritative; preserve original statistics
> against Your View) → CP9.8 (spoken interpretation) → CP9.9 (presenter reuse; sealed profile
> first for existing runs) → CP9.10 (end-to-end consistency and regression). No Goal Model
> change; no migration; no new persistence; no Engine version bump. C3 preserves the research
> output contract accepted at the end of C2a and C2b (including any separately approved change
> from the R6 resource and representation assessment) and adds no output change.

**Chat Handover** (status paragraph):

> Power & Tempo proposal reviewed against `bbd785a` (8 Dec 2026). Goal Model 1.1 confirmed: S
> with `k_s` 12, T with `k_t` 96, current-season H/A with no shrinkage (`m0` 30 is 1.0 only),
> eligibility 2/20/5. Corrections: no previous-season benchmark; `a = S × T` is approximate in
> production (different `k`). Tempo is compressed (sd about 2), so one decimal is needed. Current
> ratings come from the cached payload plus recomputation at the same cutoff; history is a
> labelled reconstruction (no contemporaneous ratings stored; score corrections overwrite).
> Recommended C3 after C2b. C3 preserves the post-C2 accepted output contract and adds no
> output change; the R6 resource and representation assessment stays independent. State A only
> in original research; B and C exclude numbers. Revision 2 (oversight refinements R1 to R5):
> - a frozen cutoff is not frozen data: provenance `sealed` / `current` / `reconstructed`, sealed
>   profile first for existing research, reconstructions never called immutable, no new
>   persistence;
> - the service supplies every derived quantity at full precision, with one display formatter;
> - offline scripted-fake evaluation covers contracts and safeguards only, and live C3-L assesses
>   Lucy's understanding (Q1 to Q8);
> - no cutoff-keyed cache: fresh per-request read plus an input digest, because venue
>   reclassification has no version row.
>
> Awaiting owner decisions D1 to D15. No implementation authorised.

**Phase 9 decision register** (proposed entries, status "proposed"):

| Proposed ID | Content |
|---|---|
| P9-PT-REVIEW | Architectural review delivered (8 Dec 2026); not implementation authority. |
| P9-PT-MATH | Verified definitions and the two corrections (section 1). Power = 100 S², Tempo = 100 T; 100 is the neutral benchmark, not the mean. |
| P9-PT-SEQ | CP9.5-C3 after C2b, stages C3-A to C3-L; CP9.6 to CP9.10 increments. |
| P9-PT-SERVICE | One pure `diski9.screener.ratings` service; no formula duplication; no Engine bump; no migration. |
| P9-PT-HIST | History definition; provenance classes `sealed` / `current` / `reconstructed`; frozen cutoff is not frozen data (reconstructions can change after corrections; never called immutable); sealed profile first for existing research; gaps never filled; current-season only; drift disclosed; no new persistence (R1). |
| P9-PT-CONTRACT | Next research input version: State A `statistical_profile` (raw values plus display strings, provenance `current`, input digest); reuse never crosses input versions. |
| P9-PT-OUTPUT | D12 as clarified (R2): C3 preserves the research output contract finally accepted at the end of C2a and C2b, including any change separately approved from the R6 resource-capacity and representation-efficiency assessment. C3 introduces no output-schema change, reserves no output field or capacity, and does not constrain that assessment. |
| P9-PT-DERIVED | The shared service is the only source of ratings and derived quantities (power ratio and percentage, venue-adjusted dominance and percentage, combined tempo multiplier, tempo impact percentage, imbalance factor, changes), at full precision; rounding only in the one `display()` formatter; Lucy quotes and never derives (R3). |
| P9-PT-CACHE | No cache keyed by cutoff or time. Fresh per-request competition-season read; input digest over every rating-relevant field, including venue classification, which changes without a version row; any future memo keyed by digest; payload consistency check unchanged (R5). |
| P9-PT-STATES | A full; B excluded from original research, disclosure-limited elsewhere; C no numbers; UEFA not rated. |
| P9-PT-EVAL | Two layers (R4): offline scripted fakes prove contracts, validation and safeguards only; live C3-L assesses factual fidelity, mathematical interpretation, proportionate use of compressed Tempo, independent judgement, no double counting, natural explanation, disclosure and isolation (Q1 to Q8). Q1, Q5 and Q8 are hard fails. |
| P9-PT-LIVE | C3-L live calibration requires separate authorisation and budget. |

---

## 11. Decisions requiring owner approval

| # | Decision | Recommendation |
|---|---|---|
| D1 | Checkpoint name and placement: CP9.5-C3, after C2b, stages C3-A to C3-L | Approve |
| D2 | Adopt the corrected mathematics as authoritative (current-season benchmark; inverse identities conceptual only) | Approve |
| D3 | Display precision | Tempo to 1 decimal; Power to 1 decimal (or whole numbers with ties marked); ranks on unrounded values |
| D4 | Tempo ranks: show ranks, or a descriptive band (for example "near neutral" within ±1.5)? | Show ranks with a "small differences" caveat; revisit after CP9.6 screenshots |
| D5 | History observation definition (kickoff ≤ X, reconstructed, current results as stored, gaps) | Approve |
| D6 | No persistence, no migration, no Engine version bump (reaffirmed by R1: no additional persistence) | Approve |
| D7 | Original research gets the compact current profile only; history via the tool | Approve |
| D8 | State B: excluded from original research; disclosure-limited tool and Match Lab league view | Approve |
| D9 | State C: retain the numeric restriction | Approve |
| D10 | Optional sortable league ratings table in CP9.6 | Defer unless wanted; scatter plus comparison first |
| D11 | European competitions not rated; no cross-league comparison | Approve |
| D12 (clarified, R2) | C3 preserves the research output contract finally accepted at the end of C2a and C2b; the R6 resource-capacity and representation-efficiency assessment may produce separately approved changes before C3; Power & Tempo adds no output-schema change and does not constrain that assessment | Approve |
| D14 (R1) | Provenance classes `sealed` / `current` / `reconstructed`; mandatory wording (no "historical", "frozen" or "immutable" rating for reconstructions); sealed profile first for existing research; drift disclosed; ratings shown with frozen editions are reconstructed, not part of the edition | Approve |
| D15 (R3, R5) | The service supplies every derived quantity with a single display formatter; no cutoff- or time-keyed cache; fresh per-request read with an input digest | Approve |
| D13 | Allow C3-B (pure service) to start offline after C2a acceptance, in parallel with C2b | Default: no (strictly sequential); owner's choice |

**Not decided here, and still needing separate approval:** C3-L spend, any provider calls, any
migration, any change to accepted research contracts, pushes and CI runs.

STOP for review. No implementation is authorised.
