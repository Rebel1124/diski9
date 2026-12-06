# Phase 9 CP9.5-E: research instruction refinement and offline validation

**Status: formally accepted** (P9-CP95E-ACCEPT, 6 Dec 2026; CI 211, 4,118 passed; tested
commit `deaebc0a8de2928c4cad915d61bb14b9b18432f8`, original implementation `b6717a4`).
Accepted methodology versions: A `bcf46e0285ed6500`, B `35bc53520265ba06`, C
`39c6105e71c811cd`; policy `fb4f1e694e935760` unchanged. All contracts, safeguards and
limitations below are preserved as accepted (section 14). CP9.5-F and live CP9.5-C2,
CP9.6 and all later checkpoints have not started.

Baseline: `main` and the closed Phase 8 branch at `801c125`; Phase 9 at `1f3e024`
(CP9.5-D accepted, CI 210: 4,063 passed, 0 failed, skipped or errors).

Owner-approved behavioural requirements (V1.0, 5 December 2026), stored verbatim in
[`docs/product/phase9_specs/`](../product/phase9_specs/):

| Document | Use in CP9.5-E |
|---|---|
| 1. [Lucy personality and conversation](../product/phase9_specs/01_lucy_personality_v1.0.md) | Recorded for CP9.6 (text), CP9.8 (voice) and CP9.9 (presenter). Not implemented; never enters research |
| 2. [Football research instructions](../product/phase9_specs/02_football_research_v1.0.md) | Implemented in the research methodology |
| 3. [Analytical methodology and safeguards](../product/phase9_specs/03_analytical_methodology_v1.0.md) | Implemented where it concerns original research; collaborative discussion recorded for CP9.6-CP9.10 |
| 4. [CP9.5-E implementation instructions](../product/phase9_specs/04_cp95e_implementation.md) | Scope, restrictions and stop gate |

Effective prompts, synthetic inputs and the unchanged fact-check prompt:
[`phase9_cp95e_effective_prompts.md`](../evaluation/phase9_cp95e_effective_prompts.md).

## 1. What changed

| File | Change |
|---|---|
| `src/diski9/match_research/methodology.py` | Shared investigation protocol plus state-specific analytical sections (below). Every number is rendered from `framework`, `policy` or `calculation` |
| `src/diski9/research_eval/builders.py` | `baseline_b_fresh_current()`: a fresh State B baseline with the CP9.5-D fields, for synthetic examples and tests |
| `tests/test_phase9_cp95e.py` | 38 new tests |
| `tests/test_match_research_framework.py` | One test amended (section 9) |
| `docs/...` | This record, the effective prompts appendix, the stored specifications, the C2 checklist and plan additions, the decisions register |

Nothing else changed. In particular there are no changes to:

- validation;
- the output schema;
- policy tables;
- the provider adapter or its limits;
- the fact-check prompt;
- the research input builder;
- sealing, reuse, post-seal analytics or owner tools;
- the shared Match Lab framework text;
- migrations, grants or the database.

## 2. Prompt architecture

`methodology_text(state)` is still the only research instruction text, keyed by state
(A, B, C). The provider request assembly is unchanged. The order inside the text is:

1. **Header and state framing.** State A and State B framings are unchanged. State C
   keeps its framing.
2. **What the baseline incorporates** (A and B only; unchanged).
3. **Shared protocol** (every state, state-neutral):
   - scope (one trusted fixture, no substitution, no refresh or football-data API call,
     UTC kickoff converted to venue-local time);
   - investigation sequence (internal context first; mandatory web checks of both teams'
     availability and expected or confirmed line-ups; mandatory weather; key players;
     schedule, tactics and motivation; verification);
   - search plan (budget is a boundary, not a target; cover both teams, weather and key
     players before it runs out; combine sources; keep the output concise).
4. **Categories.**
   - A and B: the unchanged Match Lab factor lists, limits and guidance, each followed
     by the research-only expanded checklist. Section B uses the Match Lab note for A
     and a market-relative note for B.
   - C: factor lists and checklists only, with no limits.
5. **Fitness and scheduling.** The existing two-way schedule guidance for A and B; a
   qualitative variant for C.
6. **Key players, matchups and weather** (shared).
7. **State-specific analytical rules.**
   - A and B:
     - existing factors and caution notes (`FACTORS_NOTE` for A only);
     - a tendency note (the shared guidance's rain, wind and motivation remarks are
       tendencies, not predetermined directions);
     - key players are not automatic adjustments;
     - Section D, fact versus impact confidence, incorporation;
     - evidence bands derived from `policy.BANDS`;
     - double counting with the 2.00 combined ceiling;
     - final estimated goals between 0.00 and `calculation.MAX_GOALS` (10.00), never
       clipped.
   - C: qualitative conventions (null values, empty effects and zero reasons, directions
     or `unclear`, factual statistics allowed, no numbers including zero, no substitute
     baseline, `baseline_incorporation` set to `uncertain` because there is no
     baseline), plus Section D and confidence wording without numbers.
8. **Shared evidence rules.** Classes and tiers, with national weather services as
   Tier 1 for weather and Tier 4 alone at most speculative. "Tier 4 alone never supports
   a number" is added for A and B only.
9. **Remaining shared rules:**
   - readable freshness windows (72 hours, 14 days, 30 days, 7 days, weather 72 hours
     with the match-day tolerance);
   - timing distinctions;
   - untrusted web content;
   - stored statistics;
   - schedule coverage.
10. **State B only:**
    - fresh baseline section (new);
    - observation window (unchanged text; its 0.25 is now rendered from `policy.BANDS`);
    - historical baseline (unchanged).
11. **Coverage disclosure and final self-check** (every state). "Already reflected" is
    offered as a coverage term in A and B only.

State C contains no numerical limits, bands, steps, final range or incorporation
guidance. Its only mentions of "market" and "adjustment" are prohibitions, and a test
enforces this. Personality, owner identity, conversation history and preferences never
appear; a test enforces this too.

## 3. Reconciliation with the runtime: discrepancies and resolutions

Where the specifications and the accepted runtime differ, the stricter accepted policy is
kept and nothing in validation changes.

| # | Specification | Runtime | Resolution |
|---|---|---|---|
| R1 | Doc 3: C prompt has no numerical bands or incorporation guidance | C prompt carried the A/B numerical text | Separated. One existing test changed (section 9) |
| R2 | Doc 2/3: weather has no predetermined direction | The shared Match Lab text says heavy rain or wind "often lowers scoring" | Framework unchanged (Doc 4). A and B add the tendency note. C omits the category guidance |
| R3 | Doc 2: weather recorded in existing fields with location and kickoff | The validator already requires a `relevance_note` and a match-day `event_date` (±1 day) for cited weather, but the prompt half-stated this | The prompt now states both, `publisher_type specialist_authority` and `published_at` as issue time. Validator unchanged |
| R4 | Freshness windows readable | Rendered as `3 days, 0:00:00` | Rendered from `policy.FRESHNESS` as "72 hours" or "14 days" |
| R5 | Final goals 0-10 stated | Validator-only (`final_outside_0_10`) | Stated for A and B, from `calculation.MAX_GOALS` |
| R6 | "Aggregate maximum 2.00" | Event-group bands up to 2.00 (`beyond_limits` above); aggregate flags at 0.50 and 1.00 never block | Interpreted as the per-event-and-team combined ceiling, which the prompt now states. Aggregate flags unchanged |
| R7 | Doc 3 bands "moderate 0.30-0.50 ..." | Existing bands and evidence gates in `policy`/`validation` | Prompt rendered from `policy.BANDS`. Gating requirements unchanged and stricter where they differ (for example, moderate needs `not_reflected` and medium impact confidence) |
| R8 | Coverage statuses incl. "not investigated" | No `not_investigated` zero reason | Carried in the rationale and uncertainty text with fixed terms. A not-investigated category still needs an existing zero reason (normally `insufficient_evidence`, with the rationale saying "not investigated"). Option for later: a dedicated zero reason (policy and schema change; needs approval) |
| R9 | Key-player profiles | No dedicated field | One evidence item per player (`claim_type other`, `event_key player:<side>:<name>`). Uncited items are kept as findings and never gate numbers. Option for later: a dedicated insights field (schema change; needs approval) |
| R10 | Fresh and historical B separated | One State B methodology version | One B text with labelled fresh and historical sections. A per-freshness version would change the lifecycle and reuse contract (keyed by state); not proposed now |
| R11 | Doc 2: venue-local kickoff | Input gives the UTC kickoff and venue name only | The prompt requires establishing the location and local time. No input change |
| R12 | "Confirmed line-ups" | Usually published shortly before kickoff, after research | Prompt asks to distinguish expected from confirmed and to disclose |
| R13 | Search and output limits stated | Provider config (12 searches, 6,000 tokens) | The prompt says limits exist without stating numbers (no second source of truth, and no methodology version change when config changes). Limits unchanged |
| R14 | Player profiles may use transfer or value language | Exposure M5 rejects "overpriced"/"underpriced" anywhere in model text | Prompt warns against betting vocabulary. A negative-control test shows the existing rule catches it |
| R15 | Doc 3 B: no Goal Model wording | B prompt carried `FACTORS_NOTE` ("not included in the statistical model") and the A-framed Section B note | `FACTORS_NOTE` is A only. B uses a market-relative Section B note and a note that category guidance is not a correction size |
| R16 | "Use only information before cutoff or kickoff" | Validator excludes publication after the research time | Prompt now says "before the research time and kickoff" |

Shared-framework note: Match Lab's factor lists and guidance are unchanged and still
shared by name. The expanded checklist is research-only (`methodology.CHECKLIST`).

## 4. Versioning and compatibility (P9-CP95E-VERSION)

- **Methodology versions** are digests of the text, so all three change:

  | State | Before (CP9.5-D) | After (CP9.5-E) |
  |---|---|---|
  | A | `37df7753a44e80f7` | `0d8466a1b946d626` |
  | B | `4638f38735f0dcfd` | `788c8840938fc429` |
  | C | `249a3d949f458635` | `b1ce46abe390d00b` |

  The follow-up commit (section 11) changes all three again; these are the versions new
  research will seal:

  | State | `b6717a4` | Follow-up (current) |
  |---|---|---|
  | A | `0d8466a1b946d626` | `bcf46e0285ed6500` |
  | B | `788c8840938fc429` | `35bc53520265ba06` |
  | C | `b1ce46abe390d00b` | `39c6105e71c811cd` |

- **Policy version unchanged** (`fb4f1e694e935760`). Validation behaviour is identical,
  so the policy identity is not bumped.
- **Sealed records** keep their methodology versions. Seals, fingerprints, revision
  chains and stamp contracts (`research.stamp/1` and `/2`) are untouched, and nothing is
  backfilled. Tests check that an old seal verifies after the change.
- **Reuse:** the existing `methodology_changed` check means earlier research can never
  qualify as reuse under the new methodology. A test covers this, and a mutation that
  disables the check is caught.
- **Unchanged CP9.5-D behaviour:**
  - fixture period and cache reconfirmation;
  - historical window;
  - freshness and actionability;
  - original price reconstruction;
  - refusals (`baseline_invalid`, `matchup_unverified`, `matchup_changed`);
  - genuine State C.
- **No other changes:** no Goal Model, market fit, frozen edition, Your View or
  historical data change.

## 5. Traceability (requirement → runtime → test)

Tests are in `tests/test_phase9_cp95e.py` unless named.

| Requirement (doc §) | Runtime | Test |
|---|---|---|
| One trusted fixture, no substitution, no refresh or API-Football (D2 scope) | `SCOPE_GUIDANCE` | `test_shared_protocol_is_in_every_state` |
| Venue location and local kickoff, daylight saving (D2 scope, weather) | `SCOPE_GUIDANCE`, `WEATHER_GUIDANCE` | `test_weather_instructions_...` |
| Sequence: internal first, verify (D2 sequence) | `INVESTIGATION_GUIDANCE` | `test_both_teams_and_mandatory_checks_are_explicit` |
| Availability and line-ups for both teams, mandatory; expected vs confirmed (D2) | `INVESTIGATION_GUIDANCE`, `CHECKLIST["squad"]` | same; `test_expanded_checklist_...` |
| Weather mandatory, sources, variables, uncertainty, mechanisms, absence, recording (D2 weather) | `WEATHER_GUIDANCE`, `evidence_guidance` | `test_weather_instructions_...`; `test_weather_effect_rules_unchanged` |
| Missing forecast and ordinary conditions (D2, D4 tests) | `WEATHER_GUIDANCE` | `test_full_coverage_outputs_...[weather False]` |
| Expanded checklist per category (D2 categories) | `CHECKLIST` | `test_expanded_checklist_covers_the_review_gaps` |
| Key players 2-4, flexible, verified, descriptive, no automatic adjustment (D2, D3) | `KEY_PLAYERS_GUIDANCE`, `NUMERIC_KEY_PLAYERS_NOTE` | `test_key_players_...`; `test_player_insights_with_zero_...` |
| Individual and team matchups (D2) | `MATCHUP_GUIDANCE` | `test_shared_protocol_...` |
| Search plan within limits, no self-increase (D2 resources, D4) | `SEARCH_PLAN_GUIDANCE`; provider config unchanged | `test_provider_request_shape_and_limits_unchanged` |
| Coverage disclosure using existing fields; no claimed coverage (D2, D3) | `coverage_guidance` | `test_full_coverage_outputs_fit_existing_fields_and_validator` |
| Final self-check (D2, D3) | `final_check` | `test_shared_protocol_...` (last line) |
| A statistical framing only (D3 State A) | `STATE_FRAMING["A"]`, `FACTORS_NOTE` A-only | `test_state_a_and_b_framings_are_separated` |
| B relative-market, zero for appropriate or uncertain, no invented reaction (D3 State B) | `STATE_FRAMING["B"]`, `B_CONTEXT_NOTE`, `B_GUIDANCE_NOTE`; exposure M6 | same; `test_invented_market_reaction_in_state_b_is_rejected` |
| Fresh vs historical, original window, later reporting vs new information (D3) | `FRESH_BASELINE_GUIDANCE`, `OBSERVATION_WINDOW_GUIDANCE`, `HISTORICAL_BASELINE_GUIDANCE` | `test_state_a_and_b_framings_...`; existing CP9.5-D BH01-BH04 |
| C qualitative only, factual statistics allowed, no numerical zeros (D3 State C) | `C_GUIDANCE`, schema, `numbers_in_state_c` | `test_state_c_has_no_numerical_...`; `test_state_c_factual_statistics_...` |
| Integrity refusals are not C (D2, D3) | `research_input` (CP9.5-D, unchanged) | existing CP9.5-D tests |
| Limits, 0.05 steps, final 0-10, no clipping (D3 numerical) | `_categories`, `final_range_guidance` (from constants) | `test_numbers_come_from_the_existing_constants`; `test_final_goal_bound_unchanged` |
| Bands, evidence gates, aggregate 2.00 (D3) | `bands_guidance` from `policy.BANDS`; validator unchanged | `test_numbers_come_from_...`; existing validation suites |
| Readable freshness from constants (D4) | `freshness_guidance`, `readable_window` | `test_freshness_is_readable_and_derived_from_policy` |
| Source tiers, corroboration, syndication (D3 evidence) | `evidence_guidance` | existing validation suites |
| Timing distinctions; no hindsight (D2, D3) | `TIMING_GUIDANCE` | existing timing suites |
| Untrusted web content (D3) | `UNTRUSTED_CONTENT_GUIDANCE` (unchanged) | existing P01 case |
| Market isolation, exposure (D3) | exposure and leakage unchanged; vocabulary warning | `test_betting_vocabulary_in_a_player_profile_is_caught` |
| Personality and owner data never in research (D1, D3, D4) | methodology has no personality inputs | `test_methodology_stays_personality_and_owner_free` |
| Version bump; old seals verify; no old reuse (D4) | digest versioning; `reuse.assess` | `test_methodology_versions_bumped_...`; `test_old_seal_...`; `test_old_research_never_qualifies_...`; `test_new_research_seals_...` |
| Fact-check scope unchanged (D4) | `fact_check.INSTRUCTIONS` | SHA-256 pin in `test_provider_request_shape_...` |
| Existing validator unchanged | no diff to `validation.py` | all validation suites; `test_weather_effect_rules_unchanged` |
| Matchup insights retained without adjustment, all states; no manufactured adjustment (follow-up) | `MATCHUP_RETENTION`, `matchup_guidance` | `test_matchup_insights_retained_without_adjustment_in_every_state` |
| State B precedence over the statistical framing of the shared guidance (follow-up) | `B_PRECEDENCE_NOTE` | `test_state_b_precedence_over_statistical_framing` |
| Explicit weather precedence over shared examples (follow-up) | `WEATHER_GUIDANCE` (all states), `TENDENCY_NOTE` (A/B) | `test_weather_precedence_is_explicit` |
| Coverage terms distinct and defined; zero reason is not coverage (follow-up) | `coverage_guidance` | `test_coverage_terms_are_distinct_and_defined` |
| State C field convention is not a licence (follow-up) | `C_GUIDANCE` | `test_state_c_field_convention_is_not_a_licence` |
| Usage telemetry: reasoning, derived, estimated, unavailable, incomplete, no reasoning content, not sealed (follow-up) | `openai_responses.usage_telemetry`, `ProviderResult.telemetry`, `ProviderFailure.telemetry`, `InvestigationResult.telemetry` | the ten `test_telemetry_*`, `test_missing_*`, `test_malformed_*`, `test_incomplete_*` tests |

Not traced to runtime, because they are deferred: the Document 1 personality, and the
Document 3 collaborative discussion (section 7).

## 6. Output burden (estimate, not a live claim)

| Item | Size |
|---|---|
| Instructions (input tokens, not output) | A about 5,200 tokens; B about 6,100; C about 4,000 |
| Instructions before CP9.5-E | about 2,300 / 3,200 / 2,100 tokens |
| Instructions as a share of the 120,000-character pre-send budget | at most 24,430 characters |
| Synthetic full-coverage State A output | 8,791 characters, about 2,200 tokens (about 37% of the 6,000-token output limit before reasoning) |

The synthetic output includes availability for both teams, six player profiles, a
matchup, weather, coverage statements and one effect.

- **Truncation risk.** The output limit also covers the model's reasoning tokens (default
  reasoning). Real outputs with fuller rationales and more evidence will be larger. The
  risk is material and is a primary CP9.5-C2 measurement (output truncation, `incomplete`
  responses, searches used).
- **Limits.** No limit change is proposed or activated. If C2 shows truncation or search
  exhaustion, I will recommend a specific increase with the observed costs and benefits,
  for separate approval.
- **Cost.** The added input tokens cost a little more per investigation. That will be
  measured in C2.

## 7. Future checkpoint boundaries (recorded, not implemented)

**Document 1 (personality):**

- CP9.6: text conversation, warmth and appreciation, forms of address, initiative,
  research partnership behaviour.
- CP9.8: voice mode.
- CP9.9: presenter mode.

Jenkins keeps a separate personality and shares the research. The Lucy spike prompts are
unchanged, and the review findings (compliments only as a prohibition, a closing reminder
that leans towards banter, voice rules inside the shared rules) are for CP9.6.

**Document 3 (collaborative analytical discussion):**

- CP9.6: discussion in text, and conversation state.
- CP9.7: explicit owner approval and application.
- CP9.8: spoken debate.
- CP9.9: presenter display.
- CP9.10: evaluation.

**Read-only assessment of how the four concepts could be represented:**

| Concept | Exists today | Gap |
|---|---|---|
| Original independent research | Sealed run (`run.outcome.proposal`, record hash, methodology and policy versions) | None |
| Formal validated revision | Revision chain (`Revision`, `previous_hash`, validated by the same validator, `revised_after_reveal`) | None for formal revisions. Fact-check alone never revises (unchanged) |
| Collaborative judgement or hypothetical scenario | `analytics.scenario(baseline, values)` computes a transient, read-only scenario | **No record type.** Needs:<ul><li>origin (owner or assistant);</li><li>reasoning and uncertainty;</li><li>label ("collaborative judgement", not validated);</li><li>link to the sealed run and baseline stamp;</li><li>no ability to stand in for a validated revision.</li></ul>Persistence would need a schema decision (not authorised) |
| Owner's final approved view | Your View (absolute values, Section D manual adjustment), owner tools read-only, `application_supported` false | **No approval and application flow** (CP9.7). It would need to record which concept a value came from, refuse incompatible matchup or baseline application (CP9.5-D markers), never silently rebase, and keep live and frozen contexts and saved-view identity |

Consequences:

- Collaborative judgement must never pass through the formal revision path. That path
  would either fail validation or, if relaxed, become a backdoor.
- The Lucy-specific integrity verification before CP9.7 remains mandatory.
- Nothing above is implemented, and no schema or migration is proposed for approval yet.

## 8. CP9.5-C2 evaluation plan updates (planning only)

- **Review checklist.** Section D added (coverage and completeness), and C11-C13 added
  (output truncation, search count against the limit, prompt version).
- **Live plan.** Section 7 added: research quality is kept separate from validation and
  from predictive accuracy, and resource recommendations follow observation.
- **Unchanged:**
  - first-request review and the rule against replacements and retries;
  - US$10 ceiling and US$8 stop (still provisional and unauthorised);
  - batch sequence.
- **C2 is not executed.**

## 9. Test evidence

**New tests:** `tests/test_phase9_cp95e.py`, 38 tests. They cover:

- effective prompts in every state;
- both-team and mandatory checks;
- the expanded checklist;
- key players;
- weather;
- readable and derived freshness;
- numbers derived from constants;
- State C exclusions;
- A/B separation;
- personality isolation;
- provider limits and the fact-check pin;
- version bump with policy unchanged;
- full-coverage outputs in A, fresh B, historical B and C, with and without a forecast,
  accepted by the unchanged validator;
- player insights with zero;
- C factual statistics and numerical zero rejection;
- betting vocabulary in a profile;
- invented market reaction;
- weather effect rules;
- the final-goal bound;
- output size;
- old research not reused;
- an old seal verifies with its record unchanged;
- new research seals the new version.

**Amended test:**
`tests/test_match_research_framework.py::test_methodology_is_generated_from_the_framework`.

- Its numerical assertions (limits, "0.00 is valid", "Tier 4 alone never supports a
  number", "opposite effects do not cancel", `FACTORS_CAUTION`) now apply to A and B.
- For C, the same assertions are inverted: those phrases must be absent, as Document 3
  requires.
- Label, factor, Section D and xG assertions still apply to all states.
- No other existing assertion changed.

**Mutation checks:** 12 of 12 caught (temporary edits, each restored):

| Safeguard removed or broken | Caught |
|---|---|
| Weather block dropped | Yes |
| Bands leaked into C | Yes |
| Raw timedelta freshness | Yes |
| Hand-written band numbers | Yes |
| Historical section dropped | Yes |
| Coverage disclosure dropped | Yes |
| A framing in B | Yes |
| Final range omitted | Yes |
| Personality leak (caught after the test was tightened to word boundaries) | Yes |
| Reuse ignores methodology | Yes |
| Incorporation guidance in C | Yes |
| Validator weather rule removed | Yes |

**Local results.** No external calls.

- Targeted research suites: 378 and 423 passed.
- PostgreSQL research backend and service suites: 320 passed.
- Repository-wide `ruff check` and `ruff format --check`: clean.
- App migrations on a disposable PostgreSQL 16 (upgrade twice, check, downgrade to base,
  upgrade): passed.
- The full local run is reported in the delivery report.

## 10. Limitations

- **Instructions are not behaviour.** Instructions do not prove coverage, and schema
  acceptance does not prove completeness. Actual research quality, coverage, truncation
  and cost are C2 questions.
- **Unverified coverage claims.** Coverage statements are model-written text. They are
  not checked automatically against consulted sources; the C2 checklist asks the reviewer
  to do this.
- **Player profiles** use the generic `claim_type other`. Their statistics are not
  validated beyond class and tier consistency, and uncited items are never gated.
- **Not-investigated categories** reuse an existing zero reason plus rationale text
  (R8).
- **One State B methodology version** covers both fresh and historical baselines (R10).
- **Larger prompts** increase input cost and may increase output length. The truncation
  risk is unmeasured.
- **The shared Match Lab guidance** still contains direction-suggesting remarks. They are
  mitigated for research by the tendency note, not edited (Doc 4 keeps the framework
  unchanged).

## 11. Follow-up: owner-approved refinements after the pre-push review (P9-CP95E-REFINE)

The pre-push check of the seven requested confirmations found two discrepancies:

- tactical matchups in States A and B were not marked as worth keeping without an
  adjustment;
- State B still received two sentences of the shared guidance framed on what "this
  season's results" reflect.

The owner approved fixes in a separate commit, keeping `b6717a4` unchanged. All wording
quoted as the owner's is verbatim.

- **Matchups (all states).** The matchup instruction now ends with the owner's principle:
  "Retain useful tactical and individual player matchup insights as valuable football
  discussion material, even when they do not justify an estimated-goal adjustment. Do not
  manufacture an adjustment merely to justify including an interesting observation."
  State C gets the same principle without adjustment wording ("Do not manufacture a
  direction or conclusion ...") so it stays strictly qualitative. Key-player profiles
  were already kept independently of adjustments in every state.
- **State B precedence (option (a)).** `B_PRECEDENCE_NOTE` carries the owner's text,
  placed after the shared category guidance. The shared Match Lab text is unchanged.
  - CP9.5-C2 consideration: if live research shows persistent confusion between State A
    and State B, separate research wording for the category guidance (option (b)) may be
    reconsidered.
- **Weather precedence.**
  - The shared weather instruction (every state) now says the research-specific weather
    instructions take precedence over any general example about weather and scoring.
  - `TENDENCY_NOTE` (A and B) calls the shared examples "illustrative tendencies, not
    predetermined scoring directions or adjustment magnitudes" and says the
    research-specific instructions take precedence.
- **Coverage.** Each term is defined:
  - investigated, material;
  - investigated, nothing material;
  - already reflected (A and B only);
  - insufficient evidence after a search;
  - not applicable;
  - not investigated.

  "Not investigated" is stated never to equal the others. In A and B, a zero reason does
  not record coverage. No new schema field or zero reason.
- **State C convention.** The `baseline_incorporation` value is "a required field value
  only: it does not permit baseline-incorporation analysis, incremental or relative
  assessment against any baseline, or any numerical adjustment in State C".
- **Policy version unchanged** (`fb4f1e694e935760`). No policy discrepancy was found.

## 12. Usage telemetry (P9-CP95E-TELEMETRY)

**Feasibility.** The installed SDK (`openai==3.62.2`) defines
`ResponseUsage.output_tokens_details.reasoning_tokens`, plus `input_tokens_details` and
`total_tokens`, on the response the adapter already receives. Every authorised condition
is met:

- no extra request;
- no migration or schema change;
- no change to limits, reasoning configuration, model, pricing, reservations, settlement
  or expenditure controls.

**Implementation.**

- `openai_responses.usage_telemetry(resp, searches, visible_text=...)` returns
  `research.usage_telemetry/1`:

  | Group | Contents |
  |---|---|
  | `provider_reported` | input, cached input, output, reasoning and total tokens (`None` when absent or malformed: never zero) |
  | `completion` | provider status and incomplete reason |
  | `measured` | search calls counted by the application; characters of the visible structured output |
  | `derived` | `non_reasoning_output_tokens` = output - reasoning, only when both are valid and consistent. It covers all non-reasoning output, not an exact visible-output count |
  | `estimated` | visible output tokens at four characters per token |
  | `unavailable` | the list of missing fields |
  | `inconsistent` | present when reasoning tokens exceed output tokens |

- It is attached to `ProviderResult.telemetry` (successful calls), `ProviderFailure.telemetry`
  (failures carrying a response, including incomplete responses) and
  `InvestigationResult.telemetry` (in memory, for evaluation reports).

**Backward compatibility.**

- `usage_from` and the billable `usage` dictionary are unchanged, so pricing, reservation,
  settlement and the usage ledger are untouched.
- Telemetry is not sealed or persisted: sealed records and failure diagnostics are
  byte-for-byte unchanged in shape.
- Only token counts are read; reasoning content is never read, exposed or stored.

**Limitations.**

- Telemetry exists only in memory for the call. Persisting it for later review would need
  a separate approval.
- Reasoning tokens depend on the provider reporting them; when it does not, they are
  marked unavailable.
- Telemetry is untested against the live service (no live request authorised).

## 13. Future requirements recorded (no implementation authorised)

**Dedicated structured fields.** Key-player profiles, tactical matchups and coverage are
carried in existing fields for now. Dedicated fields remain an explicit evaluation and
design consideration, particularly for CP9.9 Presenter Mode, and are assessed from CP9.5-C2
evidence. No schema change is authorised.

**Collaborative-judgement architecture review (mandatory before CP9.6 and CP9.7).** An
explicit design review must distinguish four things:

1. original independent sealed research;
2. formal validated research revisions;
3. collaborative analytical judgement;
4. the owner's final approved analytical view.

The review must cover:

- preservation of reasoning, provenance and uncertainty;
- original and revised adjustments;
- baseline (matchup and stamp) compatibility;
- approval status.

Constraints on the design:

- Collaborative judgement must never bypass the formal revision safeguards or be presented
  as independently validated research.
- Transient conversational context and `analytics.scenario` calculations are not assumed
  to meet the eventual persistence requirements.
- No implementation, persistence change or migration is authorised at CP9.5-E.

## 14. Formal acceptance and next sequence (P9-CP95E-ACCEPT)

Accepted by the owner on 6 Dec 2026 after review of CI 211, whose job and logs ChatGPT
verified independently.

| Evidence | Value |
|---|---|
| Tested commit | `deaebc0a8de2928c4cad915d61bb14b9b18432f8` (follow-up); original implementation `b6717a4` |
| CI | run 211, run ID 47596309924, job ID 145913997306 |
| Tests | 4,118 collected, 4,118 passed, 0 failed, 0 skipped, 0 errors (4,063 + 38 + 17) |
| Durations | pytest 3,534.46 s; total job 60 min 18 s |
| Runner | AMD EPYC 9V74 80-Core; SciPy OpenBLAS, SkylakeX kernel |
| Numerical reconciliation | SkylakeX-AVX512F and Haswell-AVX2 kernel-family reconciliations passed; market, model and personal 512-state reconciliation paths passed |
| Other checks | PostgreSQL password-protection test passed; repository-wide lint and formatting, empty-database migration, Supabase Auth and browser integration checks passed |

Limitations retained as accepted:

- Live research quality, coverage and judgement are unmeasured until authorised live
  evaluation.
- Output truncation risk is unmeasured.
- Structured research findings (key players, matchups, weather, coverage) still use
  existing fields; dedicated structures are proposed for CP9.5-F.
- Usage telemetry is in memory only.

### Outstanding C2 requirement: automatic telemetry capture

The authorised CP9.5-C2 evaluation runner must capture the available diagnostic
telemetry automatically into the evaluation report before the investigation result is
discarded. Manual transcription is not the intended route. This covers successful,
incomplete and failed responses where provider metadata is available.

The report must keep provider-reported, measured, derived, estimated and unavailable
values distinct. Missing values are reported as unavailable, never as zero.

No raw reasoning content may be accessed, exposed or persisted. No production
persistence, migration or further telemetry implementation is authorised by this
requirement.

### Revised development sequence (owner, 6 Dec 2026)

1. CP9.5-E: formally accepted.
2. CP9.5-F0: detailed design review, proposed (instructions to follow). It includes a
   review of the CI job timeout (currently 75 minutes) and the runtime headroom given
   CI 211's 60 min 18 s total.
3. CP9.5-F1 to F5: structured research and collaborative analytical infrastructure.
   Subject to design and implementation approval.
4. CP9.5-C2a: independent research evaluation.
5. CP9.5-C2b: collaborative judgement evaluation.
6. CP9.6 to CP9.10.

No CP9.5-F implementation, schema change, migration, provider call or expenditure is
authorised by this acceptance.
