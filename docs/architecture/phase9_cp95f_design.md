# CP9.5-F: structured research and collaborative analytical infrastructure (design record)

**Status: F0 design approved by the owner, with refinements (P9-CP95F-F0, 6 Dec 2026). F1
formally accepted at local `d3907ec` (P9-CP95F-F1-ACCEPT, section 23; not pushed, no CI). F2
formally accepted at local `aa32a04` (P9-CP95F-F2-ACCEPT, section 25); F2 refinement section 26. F3
implemented locally (section 27) with a refinement (section 28), awaiting owner and ChatGPT review;
not pushed; F3 not yet accepted.** Sections 0-19
are the reviewed CP9.5-F0 proposal. Section 20 records the approved refinements and owner
decisions D1-D12; where section 20 differs from sections 0-19, section 20 governs. F4-F5 are not
started and each needs its own approval gate. CP9.5-F follows the single
integrated CI strategy (section 20.12).

Baseline: CP9.5-E formally accepted at `d8bf03d` (CI 211; implementation commits `b6717a4` and
`deaebc0`). `main` and the closed Phase 8 branch at `801c125`. Register:
[`../product/phase9_decisions.md`](../product/phase9_decisions.md).
---

## 0. Summary of the proposal

| Area | Proposal |
|---|---|
| Structured findings | One optional sealed section `findings` (`match_research.findings/1`) inside the existing research record. It references the single evidence collection by ID and never copies evidence. It is never read by the calculation engine. |
| Descriptive numbers | A typed `Stat` record (metric, value, unit, period, scope, as-of date, evidence references, derivation, precision). Permitted in States A, B and C. Kept structurally separate from adjustments, predictions and market quantities. |
| Coverage | All six CP9.5-E statuses; `already_reflected` only in A and B. Granularity is *factor x side* (fixture-level factors use `fixture`). Consistency rules work per category *and side* and per factor, so an immaterial factor never blocks a legitimate adjustment from another factor or team. |
| Historical records | Backward-compatible parsing (findings optional when *reading*) is separated from current-contract validation (findings mandatory when *creating* under the new contract). Old records verify unchanged and show findings as "not recorded". Nothing is backfilled. |
| Findings corrections | Not implemented. Every finding and statistic gets a stable ID now, so future formal revisions can add separately identified corrections without touching the original seal. |
| Research summary | A pure, presentation-independent projection `research.summary/1`. Each item is labelled original, corrected (with revision) or not recorded. No storage, no UI and no market data. |
| Collaborative judgement | Structured arguments decomposed into classified elements (eight kinds); assessments evaluate each element separately. Outcomes are full, partial or conditional agreement, constructive disagreement and reconsideration, across multiple rounds. |
| Collaborative numbers | All hard safeguards are unchanged. A separate *collaborative basis* band policy scales permitted magnitude with the strength of the accepted basis. Subjective judgement is possible but capped, and an owner assertion alone cannot reach large magnitudes. Independent-research validation is untouched. |
| Scenarios | Thread anchored to one sealed run (original or one formal revision) plus the baseline and matchup identity. Every round stores a complete validated scenario snapshot with its parent hash. Changes are explicit add, replace or withdraw operations. No implicit accumulation and no silent rebasing. |
| Market access | Research stays strictly isolated. Collaborative records store only deterministic scenario outputs. EV, edge and market comparisons are computed on demand in the existing post-seal context, under existing eligibility and actionability rules, and are never stored in judgement records or written back to research. |
| Persistence | Migration `app_0014` (design only): `judgement_threads` and `judgement_rounds`, append-only and hash-chained, with row-level security, idempotency keys and no-fork constraints. Retention joins the run's single retention unit, so there are no orphans. |
| Effort | CP9.5-F1–F5: **50–78 h (midpoint 64)**. Remaining Phase 9 total: **136–224 h (midpoint 180)**. All provisional. |

---

## 1. Structured findings contract (F1)

### 1.1 Placement and invariants

`findings` becomes an optional top-level field of the research proposal and sealed record, handled
the same way as `grounding` and `market_exposure` (`lifecycle.py:89`, `record_shape_problems`). When
present, it is included in the canonical sealed content. When absent (historical records), the record
shape and seal are unchanged.

Invariants (each one tested):

1. **Single evidence source.** Findings contain only short summaries in our own words, typed
   statistics and *references* (`evidence_ids`) into the existing `evidence[]`. Sources, URLs,
   publishers, tiers and dates live only in evidence items.
2. **Non-numerical for the model.** `calculation.finals()` and `preview()` read only
   `categories[].home/away/effects`. A structural test asserts that the calculation imports and
   reads no `findings` path. A mutation that wires a finding into `finals()` must fail.
3. **No new categories.** Findings may *relate* to the five existing category keys
   (`related_categories`, informational only). They cannot create a sixth category or an effect.
4. **Same exposure scanning.** All finding text is added to the existing `exposure.assess_proposal`
   scan. Without this, findings would become a route around market isolation. In State C, strong
   market categories (M4–M6) in findings cause `reject_qualitative`, exactly as for categories today.
5. **Bounded size.** Caps exist to bound output tokens, not as quotas:
   - up to 6 player profiles per team;
   - up to 6 matchups;
   - up to 8 statistics per profile;
   - up to 8 insights;
   - text fields use the existing `MAX_CLAIM`, `MAX_NOTE` and `MAX_RATIONALE`.

   There is **no minimum number of profiles**. The requirement is a coverage entry for key players
   for each team (section 3). Profiles are produced only where research actually found something.

### 1.2 Contract

```text
findings {
  schema: "match_research.findings/1"
  players:  [PlayerProfile]          # 0..6 per team
  matchups: [Matchup]                # 0..6
  weather:  Weather                  # exactly one object; may say not investigated / not applicable
  coverage: [CoverageEntry]          # every mandatory (factor, side) exactly once (section 3)
  insights: [Insight]                # 0..8, discussion material without adjustment implication
}

PlayerProfile {
  id: "P1"…                          # stable within the record (correction target)
  team: home | away
  name: str
  position: goalkeeper | defender | midfielder | forward | unknown
  role_note?: str                    # e.g. "inverted full-back, primary build-up outlet"
  profile_kind: established | emerging | noteworthy
  availability: available | doubtful | unavailable | suspended | unknown
  summary: str                       # own words, <= MAX_CLAIM
  strengths: [str]                   # 0..5 short phrases
  tactical_importance: high | medium | low | unclear
  importance_note?: str
  stats: [Stat]                      # 0..8 descriptive statistics (section 2)
  evidence_ids: [str]                # required (>=1) if availability != unknown or any stat present
  related_categories?: [category key]
  uncertainty?: str
}

Matchup {
  id: "M1"…
  kind: individual | unit | tactical
  home_side: str                     # player, unit or tactical element
  away_side: str
  insight: str                       # own words
  significance: high | medium | low | unclear
  evidence_ids: [str]                # may be empty only for kind=tactical with inference=true
  inference: bool                    # true = analytical inference, not a reported fact
  related_categories?: [category key]
  uncertainty?: str
}

Weather {
  status: one coverage status (section 3) for the fixture
  location?: str; kickoff_local?: str
  forecast_retrieved_at?: datetime
  conditions_summary?: str
  measurements: [Stat]               # temperature, wind, humidity, precipitation …
  football_implications?: str        # mechanisms, explicitly no predetermined direction
  evidence_ids: [str]                # required unless status in {not_investigated, not_applicable}
  uncertainty?: str
}

Insight {
  id: "I1"…
  topic: str
  insight: str
  basis: evidence | inference
  evidence_ids: [str]                # required when basis=evidence
  related_categories?: [category key]
}
```

**Relationship to existing conventions.** CP9.5-E player profiles (evidence items with
`claim_type other` and `event_key player:<side>:<name>`) remain valid as *evidence*. Under the new
contract the profile itself moves to `findings.players`, and its factual sources stay as evidence
items it references. The weather convention for evidence items (`claim_type weather`, match-date
`event_date`, Tier 1 specialist authority) is unchanged. `findings.weather` references those items.

---

## 2. Descriptive numerical statistics

### 2.1 Principle

Two kinds of numbers are distinguished structurally, not by wording:

| Descriptive facts (permitted in A, B, C) | Model or market quantities |
|---|---|
| Appearances, minutes, goals, assists, clean sheets, cards, standings points, historical results, provider xG or xA *as reported by a statistics provider*, temperature, wind speed and gusts, humidity, precipitation probability and amount | Estimated-goal adjustments; final estimated goals; model-generated probabilities; fair odds; EV; edge; any synthetic numerical baseline |
| Stored only as `Stat` records inside findings (and in evidence claims) | Adjustments only in `categories[].home/away/effects` (A and B). Never anywhere in State C. Market quantities never in research. |

### 2.2 `Stat` record

```text
Stat {
  id: "P1.s1" | "W.s1"…              # stable, correction target
  metric: <enumerated metric> | other
  label?: str                        # required when metric=other (bounded, no market terms)
  value: decimal string              # e.g. "7", "1863", "0.42", "18.5"
  unit: count | minutes | goals | assists | percent | per_90 | ratio | points | position |
        degrees_celsius | km_per_hour | metres_per_second | millimetres | hectopascals | other_unit
  period {
    kind: season | competition_season | last_n_matches | last_n_days | career | date_range |
          forecast_at_kickoff | forecast_window
    season?: "2026/27"; competition?: str; n?: int; from?: date; to?: date
  }
  scope: player | team | fixture | venue
  as_of: date                        # data date (not retrieval date)
  evidence_ids: [str]                # >= 1, always: no uncited statistic
  derivation: reported | derived     # derived = arithmetic on cited reported values
  derivation_note?: str              # required when derived (e.g. "per-90 from cited goals and minutes")
  precision: exact | approximate | forecast
}
```

Metric enumeration (initial): `appearances, starts, minutes, goals, assists, clean_sheets,
yellow_cards, red_cards, shots, shots_on_target, provider_xg, provider_xa, goals_conceded,
league_position, points, wins, draws, losses, temperature, feels_like_temperature, wind_speed,
wind_gust, humidity, precipitation_probability, precipitation_amount, pressure`. `other` is allowed
with a label.

### 2.3 Rules (validation)

- Each statistic must cite at least one evidence item. The cited item must be relevant: its
  `claim_type` matches the metric family (player or team statistics: `results_standings_h2h`,
  `availability`, `other`; weather metrics: `weather`).
- Units are checked against the metric (for example `wind_speed` takes `km_per_hour` or
  `metres_per_second`; `precipitation_probability` takes `percent`, 0–100). Values are plausible
  (non-negative where required; percent within 0–100).
- `provider_xg` and `provider_xa` must cite a `statistics_provider` evidence item. They are labelled
  as provider-reported shot-based figures, so the CP9.5-E rule "never invent shot-based xG" is
  preserved, and they are distinct from the Goal Model's expected goals.
- **State C.** Statistics are allowed. The State C validator still rejects any category values or
  effects (`numbers_in_state_c`). The exposure scanner's market patterns (M4–M6) still apply to
  labels and notes. `precipitation_probability` is a typed weather measurement, not a match-outcome
  probability. Match-outcome probabilities have no metric and cannot be expressed.
- **No fabrication pressure.** There are no required statistics, no minimum statistic count, and
  profiles may have zero statistics. The methodology instructs: "include a statistic only when a
  consulted source reports it; omit rather than estimate". A statistic with `precision: approximate`
  must still cite a source.

---

## 3. Research coverage

### 3.1 Statuses (reconciled with CP9.5-E)

My earlier "five statuses" referred to the five approved for every state. The full set is the six
CP9.5-E distinctions:

| Status | Meaning | States |
|---|---|---|
| `investigated_material` | Checked; a finding that matters | A, B, C |
| `investigated_nothing_material` | Checked; nothing found that matters | A, B, C |
| `already_reflected` | Checked; the baseline already captures it | **A, B only** |
| `insufficient_evidence` | Checked; no reliable evidence found | A, B, C |
| `not_applicable` | The item does not arise for this match | A, B, C |
| `not_investigated` | No check was made | A, B, C |

### 3.2 Granularity: factor x side

| Factor | Category | Sides | Mandatory |
|---|---|---|---|
| `availability` | squad | home, away | yes |
| `expected_lineup` | squad | home, away | yes |
| `key_players` | squad | home, away | yes |
| `fitness_schedule` | fitness | home, away | yes |
| `managerial_tactical` | tactics | home, away | yes |
| `matchups` | tactics | fixture | yes |
| `weather` | conditions | fixture | yes (mirrors `findings.weather.status`) |
| `venue_pitch` | conditions | fixture | yes |
| `motivation` | conditions | home, away | yes |
| `form_standings_h2h` | context | home, away | yes |

```text
CoverageEntry {
  factor: <factor>; side: home | away | fixture
  status: <status>
  evidence_ids: [str]                # rules below
  note?: str                         # required for not_investigated and insufficient_evidence
}
```

### 3.3 Validation rules (hard rejects, deliberately narrow)

1. Every mandatory (factor, side) pair appears **exactly once** (new contract only).
2. `already_reflected` is rejected in State C.
3. `investigated_material` and `already_reflected` require at least one evidence ID, and the cited
   evidence must exist. `not_investigated` must cite no evidence.
4. **Adjustment support, per category and side, any factor.** An effect on side *s* in category *K*
   requires that **at least one** factor of *K* for side *s* (or the fixture-level factor of *K*)
   has status `investigated_material`, or `already_reflected` in State B where the effect is
   incremental. Other factors of *K* may legitimately be `investigated_nothing_material`. Example:
   an availability-driven squad adjustment for the home side is valid even when home
   `expected_lineup` is `investigated_nothing_material` and both away squad factors are immaterial.
5. **Evidence alignment.** An effect's `evidence_ids` must overlap the evidence cited by a material
   coverage entry for that category and side. This links the adjustment to its investigation
   without forcing one-to-one mappings.
6. **Not investigated is not zero.** When every factor of *K* for side *s* is `not_investigated`,
   the category value for *s* must be zero in A and B with `zero_reason insufficient_evidence`, and
   the rationale must say "not investigated" (the CP9.5-E convention, now checked mechanically).

Owner-review flags (never rejections): `investigated_material` with no effect and a zero reason
other than `already_reflected`, `immaterial` or the market reasons; mismatches between category
zero reasons and coverage (for example `already_reflected` zero reason with no `already_reflected`
entry); `key_players` `investigated_material` with no profile for that team.

### 3.4 Three things are kept distinct

| Signal | Source | Trust |
|---|---|---|
| **Self-reported coverage** | `findings.coverage` written by the model | A claim |
| **Evidence validation** | Validator: cited items exist, are relevant, fresh, credible and grounded (existing grounding against consulted sources) | Mechanically checked |
| **Actual investigation activity** | Provider telemetry and grounding: search calls, consulted domains and URLs | Measured, but only at run level, not per factor |

The summary and C2 report label coverage as "self-reported, evidence-backed" (rule 3 satisfied and
grounded) or "self-reported only". It is never presented as verified investigation.

---

## 4. Historical compatibility and versioning

### 4.1 Reading versus creating

| Operation | Rule |
|---|---|
| **Parse and verify** (any record) | `findings` optional. `verify()` re-hashes stored content, so old seals stay valid (the canonicalisation in `sealing.plain` is unchanged). |
| **Current-contract validation** (new research) | Findings mandatory, with full coverage, when the run is created under the findings contract. The trigger is the policy version: the new policy constant `FINDINGS_REQUIRED = True` is folded into `POLICY_VERSION`. |
| **Summary or display** | Records without findings show `findings_status: not_recorded`. Nothing is inferred from old evidence items. |
| **Reuse** | Old research is refused automatically (`methodology_changed` and `policy_changed`), because both versions change. |

### 4.2 Versions that change in F1

| Version | Change | Effect |
|---|---|---|
| Methodology A, B, C | Text adds findings and statistics instructions | New 16-character digests; reuse refuses older runs |
| `POLICY_VERSION` | Findings and coverage validation | New digest (the first policy change since CP9.5-D) |
| Provider output schema | `output_schema(state)` gains `findings` | Strict JSON schema; output size increases (section 13) |
| `RUN_SCHEMA` | **Unchanged** (`match_research.run/1`) | Findings is an optional sealed field, as `grounding` was |
| `REVISION_SCHEMA` | **Unchanged** | Revisions do not carry findings in F |

### 4.3 Immutability and future findings corrections

- Original findings are part of the sealed record and are immutable.
- **Not implemented in F (future-ready only):** a future optional revision field
  `findings_corrections: [{target_id, action: correct | supersede | add | withdraw, replacement?,
  evidence_ids, reason}]`, added to `REVISION_SEALED_FIELDS` as an optional sealed field. Existing
  revisions keep their shape and seal.
- What F does now to keep this possible:
  1. Every profile, matchup, statistic and insight has a stable ID.
  2. The summary contract already has a per-item `origin` (`original | corrected | not_recorded`)
     and a `corrected_by` reference, so adding corrections later changes no consumer.
- Known future constraint: `_revision_guard` refuses changed evidence on grounded runs, so factual
  corrections that need *new* evidence will need a defined route (for example a fact-check
  addendum). That is an owner decision for a later checkpoint.

---

## 5. Presentation-independent research summary contract (F2)

A pure function, `research_summary(record, approved_revisions) -> dict`. It is not stored and makes
no provider calls. It is deterministic: the same inputs give byte-identical output, so it can be
hashed.

```text
research.summary/1 {
  schema, run_id, record_hash, verified: bool
  fixture: {fixture_id, home, away, kickoff_at, matchup_identity}
  state: A | B | C; baseline_kind: goal_model | market_fresh | market_historical | none
  versions: {methodology, policy, findings_schema | null}
  findings_status: recorded | not_recorded
  players: {home: [ProfileView], away: [ProfileView]}
  matchups: [MatchupView]; weather: WeatherView | null; insights: [InsightView]
  coverage: [{factor, side, status, evidence_backed: bool}]
  adjustments: null (State C) | {
     original:  {category: {home, away, rationale_ref}},
     current:   {category: {home, away}, source: original | revision:<seq>}
  }
  finals: null (State C) | {original: {home, away}, current: {home, away}}
  evidence_index: {id: {publisher, publisher_type, tier, event_date, url, claim_type}}
  provenance: per item {origin: original | corrected | not_recorded, corrected_by?: revision seq}
  limitations: [codes]   # e.g. coverage_self_reported, findings_not_recorded, telemetry_unavailable
}
```

- **No market data**: no odds, EV, edge or market comparison. Post-seal market views come from the
  existing analytics service in its authorised context (section 9).
- All numbers are decimal strings with explicit units. There is no prose formatting, locale or
  layout. CP9.6 (conversation) and CP9.9 (Presenter Mode) render from this contract.
- Owner-only. It is exposed read-only through owner tools, under the same entitlement as existing
  research reads.

---

## 6. Collaborative argument and assessment contracts (F3)

### 6.1 Argument decomposition

An owner argument is decomposed into **elements**. Each element is classified *by Lucy's
assessment*. The owner may suggest a classification; Lucy's classification is recorded separately
and governs the numerical policy.

| Element kind | Meaning | Example |
|---|---|---|
| `verified_fact` | Supported by sealed research evidence, or (CP9.6+) by a recorded fact-check result | "Their first-choice centre-back is suspended (E3)." |
| `credible_observation` | Plausible, from a credible but unverified source the owner cites | "A beat reporter says he trained separately." |
| `owner_observation` | The owner's own first-hand viewing or knowledge | "I watched their last three; the press collapses after 60 minutes." |
| `inference` | A reasoned conclusion drawn from other elements | "So late goals against them are more likely." |
| `subjective_judgement` | Analytical opinion where reasonable people differ | "I rate their new coach's set-up as more attacking." |
| `assumption` | Stated premise taken as given for the scenario | "Assuming the striker starts." |
| `uncertainty` | Explicit statement of what is unknown | "Not sure the pitch has recovered." |
| `speculation` | Unsupported conjecture | "Maybe there's dressing-room trouble." |

```text
Argument {
  id; round_seq
  target: {category, side, event_key?} | {general: true}
  claim_summary: str
  elements: [{id, text, suggested_kind?, evidence_ids: [research evidence ids],
              external_reference?: str (owner-supplied, never fetched in F), confidence?: low|medium|high}]
}

Assessment {
  id; round_seq; argument_id
  outcome: full_agreement | partial_agreement | conditional_agreement |
           constructive_disagreement | reconsideration
  reconsiders?: assessment id                    # required when outcome=reconsideration
  element_assessments: [{element_id, kind (Lucy's classification),
                         standing: accepted | accepted_with_reservations | not_accepted | unresolved,
                         note}]
  rationale: str                                 # user-facing analytical rationale (authored text)
  conditions: [{id, text, kind: factual_resolvable | assumption}]   # required for conditional
  uncertainty: str
  confidence: low | medium | high
  proposal?: ScenarioOperations                  # section 8; absent = discussion without numbers
}
```

Rules:

- **Separate evaluation.** Every element gets its own standing. Lucy can accept the facts, reject
  the inference and treat the opinion as a legitimate but unverified view, all in one assessment
  (partial agreement).
- **No misrepresentation.** `verified_fact` requires a resolvable research evidence ID (or, from
  CP9.6, a fact-check record). Validation rejects `verified_fact` without one. Owner observations
  and subjective judgements are never relabelled as facts.
- **No unattainable demands.** Subjective, observational and inference elements are valid inputs.
  They limit magnitude (section 7) but never invalidate discussion.
- **Outcome consistency.** Full agreement means no `not_accepted` elements. Constructive
  disagreement needs a non-empty rationale and at least one `not_accepted` or `unresolved` element.
  Conditional agreement needs at least one condition.
- **Rationale versus private reasoning.** `rationale`, `note` and `uncertainty` are authored,
  user-facing text. Provider reasoning content is never requested, read, logged or stored, as in
  CP9.5-E telemetry.

In F, assessments are **structured inputs** (synthetic in tests). Model generation is CP9.6;
model-quality evaluation is C2b.

---

## 7. Collaborative numerical validation policy

### 7.1 Unchanged hard safeguards (applied to the complete scenario, every round)

- Category limits: context 1.00; squad, fitness, tactics and conditions 2.00 (`CATEGORY_MAX`,
  `CONTEXT_MAX`).
- 0.05 increments (`framework.STEP`).
- Final estimated goals within 0–10, rejected and never clipped (`calculation.MAX_GOALS`).
- Event-level aggregation: per event key and team across categories, using the same grouping as
  `validation._event_groups`, applied to research plus collaborative values together.
- Double counting: the combined scenario is checked as a whole, so a collaborative adjustment on an
  event already adjusted by research counts towards the same event total.
- State C: no numbers. Collaborative discussion in State C is qualitative only, and scenario
  calculation is refused, as in `preview()`.
- State B: a collaborative adjustment must state its market-incorporation view
  (`incorporation_basis`), consistent with the State B methodology.

**Independent-research validation (`validation.validate`, `_band_check`, `_unmet`) is not modified
and is never called with relaxed settings.** Collaborative validation is a separate function
reusing the shared hard-limit primitives.

### 7.2 Collaborative basis bands

Magnitude is limited by the strength of the *accepted* basis. Research bands are keyed on evidence
class and tier; collaborative bands are keyed on accepted element kinds. The band edges are the
existing `policy.BANDS`, so there are no new numbers.

| Band (absolute per effect, and per event and team in total) | Minimum accepted basis |
|---|---|
| Small (<= 0.25) | Any accepted or accepted-with-reservations element, including `owner_observation`, `subjective_judgement` or `inference`, with a rationale and stated uncertainty |
| Moderate (<= 0.50) | At least one accepted `verified_fact` or `credible_observation` supporting the mechanism, **or** an accepted `inference` from accepted facts. Assumptions must be listed. |
| Substantial (<= 1.00) | At least one accepted `verified_fact` directly supporting the mechanism, and assessment confidence of medium or above |
| Exceptional (<= 2.00) | Only verified facts whose cited evidence meets the existing research Exceptional standard (confirmed, Tier 1, high fact confidence), and confidence high |

Additional rules:

- `speculation` contributes no allowance. `uncertainty` elements are recorded but add none.
- **Owner assertion alone** (only `owner_observation`, `subjective_judgement` or `assumption`
  accepted): maximum Small. A rationale or repeated insistence never raises the band.
- Low assessment confidence caps the round at Moderate.
- **Conditional scenarios** are evaluated as if their conditions hold, but they are labelled
  conditional. They cannot carry unconditional agreement, and the band is limited by the basis
  *excluding* the conditions themselves. A factual condition later resolved by research becomes a
  normal basis only through a new round.
- **Aggregate flags (owner review, never blocking):** the net collaborative change per side reuses
  the existing `AGGREGATE_SUBSTANTIAL` and `AGGREGATE_EXCEPTIONAL` edges.

**Why this is defensible:** reasonable subjective discussion is always possible at Small; real but
unverified observations can reach Moderate; large magnitudes still require the same kind of evidence
the research engine requires. Collaborative judgement therefore cannot launder an unsupported
opinion into a large adjustment, and research rules are not weakened.

---

## 8. Multiple-round scenario semantics

### 8.1 Layers

```text
complete scenario = baseline
                  + anchor research values   (original sealed research, OR one approved formal revision)
                  + collaborative layer      (complete set of active collaborative adjustments)
```

| Term | Definition |
|---|---|
| Original baseline | The run's sealed baseline (Goal Model or market), with its fingerprint and matchup identity |
| Original research adjustments | `record.proposal` category values |
| Formal validated revision | One specific approved revision (`seq`, `revision_hash`) chosen as the anchor at thread creation |
| Previous collaborative adjustments | The active collaborative layer in the parent round's snapshot |
| New incremental adjustment | `add` operation: a new collaborative adjustment with a new ID |
| Replacement | `replace(target_id)`: supersedes one active adjustment; the old one becomes inactive |
| Withdrawal | `withdraw(target_id)`: deactivates one active adjustment |
| Research override | `override(research_ref)`: a collaborative adjustment that replaces (not adds to) a research effect, for disagreement with research. The research value is never modified, only superseded *within the scenario*. |
| Complete scenario | Snapshot: all ten values (or State C: none), finals, deterministic probabilities and fair odds, plus the active layer |

```text
CollaborativeAdjustment {
  id: "J3"; category; side; event_key; value (0.05 step, signed)
  relation: adds_to_research | overrides_research_effect
  research_ref?: "categories.squad.effects[0]"   # required for overrides
  basis: [element ids]; band (derived); conditional: bool; condition_ids?: [..]
  incorporation_basis?: str (State B)
}

ScenarioOperations { ops: [add(adj) | replace(target_id, adj) | withdraw(target_id) | override(...)] }

ScenarioSnapshot {
  parent_snapshot_hash | null; anchor {run_id, record_hash, anchor: original | revision:<seq>, anchor_hash}
  baseline_fingerprint; matchup_identity
  active_layer: [CollaborativeAdjustment]; values: {category: {home, away}}
  finals: {home, away}; markets: {1x2, btts, ou25} (deterministic, from calculation.preview)
  snapshot_hash
}
```

### 8.2 Rules that prevent ambiguity

1. **Every round stores a complete snapshot** plus the operations that produced it. The validator
   replays the operations on the parent's active layer and requires an exact match with the stored
   snapshot. A mismatch is rejected, so an ambiguous or accidental cumulative change cannot be
   stored.
2. **No implicit accumulation.** An `add` on a (category, side, event key) that already has an
   active collaborative adjustment is rejected. It must be a `replace`.
3. **Hard limits and collaborative bands apply to the complete scenario**, not to the delta alone.
4. **Determinism.** Snapshot probabilities come only from `calculation.preview`, and a reproduction
   test recomputes them from inputs.
5. **Linear threads.** One linear, hash-chained sequence per thread. Alternative views are separate
   threads from the same anchor, which avoids forks inside a chain.

### 8.3 Revision, baseline or matchup change during a discussion

| Event | Behaviour |
|---|---|
| A new formal revision is approved after a thread started | The thread stays anchored to its original basis and is labelled `anchor_superseded` (viewable). New rounds are refused. The owner may start a new thread on the revised anchor; an explicit `carry_forward` first round can copy the old active layer, re-validated against the new anchor and logged with the source thread and snapshot hash. Nothing is carried forward silently. |
| Baseline fingerprint changes, or `matchup_changed` (CP9.5-D identity) | Thread labelled `out_of_date`: viewable, no further rounds, never eligible for application. No rebasing. |
| Run expires (retention) | The thread is deleted with the run as one unit (section 10). |

### 8.4 Agreement versus application

- An `agreement` round records the owner's agreement with a specific `snapshot_hash`: unconditional
  or conditional, by the owner only, and a later round can withdraw it.
- **There is no `approved_for_application` field or path in CP9.5-F.** CP9.7 will introduce its own
  explicit approval record referencing a `snapshot_hash`, with its own integrity verification.
- Offline tests assert that no F code path writes to Your View tables or calls the Your View service.

---

## 9. Post-seal market-access boundaries

| Layer | Market access | Mechanism |
|---|---|---|
| **Independent research** | None. Strict isolation, unchanged: no owner selections, portfolios, raw odds, EV, edge or prohibited information; exposure scanning M0–M6 applies, now including findings text. | `ExecutionContext("original_research")` cannot construct analytics (unchanged) |
| **Formal revisions** | Unchanged existing rules | `_revision_guard` and validation |
| **Collaborative judgement records** | Store only **system-computed deterministic scenario outputs** (finals, probabilities, fair odds derived from the scenario). They **never store** EV, edge, raw market prices or market comparisons, because those go stale and belong to analytics. | Contract has no market fields; a validator rejects market fields |
| **Authorised post-seal analytics** | Probabilities, fair odds, market comparison, EV, edge and permitted read-only owner information, **computed on demand** for a scenario snapshot, subject to the existing baseline eligibility, actionability, reveal and access safeguards | Existing `post_seal_workflow` context (`run_scenario`, `market_comparison`) |

Judgement **text** is not subject to the research exposure rejections (M4–M6 blocking), so Lucy can
legitimately discuss EV or edge post-seal. Two narrow controls remain:

1. **No contamination.** Judgement code has no write access to `runs` or `revisions`, enforced by
   database privileges and tested.
2. **Market-circular adjustment flag.** A collaborative adjustment whose basis elements rely on
   market prices or market movement as the *reason for an estimated-goal change* is flagged
   `market_derived_basis` and labelled in the summary. I recommend flag, not reject (owner decision
   D5).

**Note:** today the `conversation` context allows only `run_scenario`. Whether CP9.6 conversation
gets `market_comparison` directly, or keeps routing through the post-seal workflow, is a CP9.6
decision. F changes no permissions.

---

## 10. Persistence and migration design (F4, `app_0014`, design only)

### 10.1 Tables (schema `match_research`)

```text
judgement_threads
  id uuid PK; user_id uuid NOT NULL; run_id uuid NOT NULL REFERENCES runs(id) ON DELETE RESTRICT
  anchor_kind text CHECK (anchor_kind IN ('original','revision'))
  anchor_revision_seq int NULL (required iff revision); anchor_hash text NOT NULL
  baseline_fingerprint text NOT NULL; matchup_identity jsonb NOT NULL
  carried_from_thread uuid NULL REFERENCES judgement_threads(id) ON DELETE RESTRICT
  header_hash text NOT NULL; created_at timestamptz NOT NULL DEFAULT now()
  CHECK: user_id equals the run's user_id (trigger); anchor exists and is approved (trigger)

judgement_rounds
  id uuid PK; thread_id uuid NOT NULL REFERENCES judgement_threads(id) ON DELETE RESTRICT
  seq int NOT NULL; kind text CHECK (kind IN ('argument','assessment','agreement',
                                                'agreement_withdrawn','carry_forward'))
  content jsonb NOT NULL; content_hash text NOT NULL
  previous_hash text NOT NULL; round_hash text NOT NULL
  idempotency_key text NOT NULL; created_by_kind text CHECK (IN ('owner','assistant'))
  created_at timestamptz NOT NULL DEFAULT now()
  UNIQUE (thread_id, seq); UNIQUE (thread_id, previous_hash); UNIQUE (thread_id, idempotency_key)
```

Thread status (`active`, `anchor_superseded`, `out_of_date`) is **derived at read time** by comparing
the anchor, fingerprint and matchup with current state. No mutable status column, so append-only
immutability holds.

### 10.2 Integrity and concurrency

- **Hash chain.** `round_hash = digest(header_hash, previous_hash, seq, kind, content_hash)`, using
  `sealing.digest`. The first round's `previous_hash` is `header_hash`.
- **Guard trigger** (modelled on `revisions_guard`): contiguous `seq`; `previous_hash` equals the
  last round's hash; agreement rounds may only be created by the owner; no UPDATE; DELETE only when
  the run is expired.
- **No forks.** `UNIQUE (thread_id, previous_hash)`. A concurrent second writer with the same parent
  fails with a unique violation. The repository maps this to a `stale_parent` conflict, and the
  caller must re-read.
- **Idempotency.** On a repeated `idempotency_key`: same `content_hash` returns the existing round;
  a different hash raises `idempotency_conflict`. Duplicate submissions never create two rounds.
- **Corrections** are new rounds (reconsideration, replace, withdraw, agreement withdrawn). Nothing
  is ever edited.
- `verify_thread()` re-hashes the header and chain, replays the operations of every round, and
  recomputes each snapshot deterministically.

### 10.3 Ownership, entitlement and privileges

- Row-level security is keyed on `match_research.user_id`, the same session setting the repository
  already sets per transaction.
- The runtime role has SELECT and INSERT only: no UPDATE, no DELETE, no TRUNCATE (forbidden by
  trigger, as today).
- Judgement code receives **no privileges** that would let it write to `runs`, `revisions` or Your
  View tables.
- Service layer: `require_feature("lucy.research")`, a server-established `TrustedOwner`, and the
  existing `PERSIST_OWN_ANALYSIS` capability for writes. The owner check is re-done on every call.

### 10.4 Retention and privacy lifecycle

- **One retention unit.** `run_last_activity()` is extended to include the latest
  `judgement_rounds.created_at` for the run. The run, its revisions, ledger rows, threads and rounds
  expire together 13 months after the latest activity of any of them. Judgement activity therefore
  keeps its research alive, and **no judgement can outlive the research it is anchored to**: no
  orphans, and FK RESTRICT makes this impossible structurally.
- **Append-only versus retention:** immutability forbids *modification*. Deletion is allowed only
  as whole-unit expiry through the existing manual, dry-run-first `purge_expired`, extended to
  delete rounds, then threads, then ledger and revisions, then runs.
- **Account erasure:** if or when an account-deletion or privacy-erasure path covers
  `match_research`, it must delete whole units in the same order. To be confirmed against existing
  account-lifecycle code in F4.
- **Privacy:** rounds store authored analytical text and structured data only. They store no raw
  conversation transcripts (a CP9.6 decision), no provider reasoning content, and no fetched
  external content (owner references are stored as text and never fetched in F).

### 10.5 Upgrade and downgrade

- The upgrade is additive (two tables, functions, triggers and policies, plus a replacement
  `run_last_activity` and `purge_expired`).
- The downgrade refuses while any judgement rows exist (as `app_0013` does for research data), and
  otherwise restores the previous function definitions.
- Tests:
  - fresh install to head;
  - upgrade from `app_0013` with research data present;
  - downgrade when empty;
  - downgrade refused with data;
  - retention and purge across all five tables;
  - privilege and row-level-security denial;
  - concurrent fork attempts;
  - idempotency.

---

## 11. Security, ownership and integrity requirements (consolidated)

1. Research remains strictly market-isolated. Findings are scanned. No collaborative path writes to
   research.
2. Four origins are always labelled: original sealed research, formal validated revision,
   collaborative judgement, and the owner's final approved view (CP9.7, not in F).
3. Owner-only access at every layer: service entitlement, `TrustedOwner`, row-level security and
   privileges.
4. Append-only, hash-chained, fork-free and idempotent judgement storage.
5. Unverified material is never presented as verified (`verified_fact` needs evidence).
6. No silent rebasing; out-of-date threads are frozen and never applicable.
7. No provider calls and no API-Football calls anywhere in F.
8. No reasoning content is accessed or stored.
9. No application path to Your View. The mandatory Lucy integrity verification before CP9.7 is
   preserved.

---

## 12. Offline acceptance criteria and mutation approach

### 12.1 Acceptance criteria (all deterministic, offline or local PostgreSQL)

**Research findings (F1)**

- Synthetic full outputs are accepted for State A, fresh State B, historical State B and State C,
  with player profiles for both teams, matchups, weather with measurements, full coverage and
  insights.
- Rejections:
  - statistics without evidence;
  - wrong units;
  - percentages outside 0–100;
  - provider xG without a statistics-provider source;
  - finding text with market terms (A and B: withhold numbers; C: reject);
  - missing coverage pairs;
  - duplicate coverage pairs;
  - `already_reflected` in State C;
  - evidence-free `investigated_material`;
  - evidence on `not_investigated`;
  - an adjustment with no material factor for its category and side.
- Legitimate cases accepted:
  - an adjustment for one team while the other team's factors are immaterial;
  - an adjustment from one factor while a sibling factor is immaterial;
  - insights without adjustments;
  - zero profiles with key players `insufficient_evidence`;
  - State C with descriptive statistics and no adjustments.
- Missing, incomplete or conflicting evidence: conflicting player-availability evidence is shown
  with uncertainty, and the existing conflict rules still gate adjustments.
- Calculation independence: the finals are identical with findings removed or perturbed.

**Historical compatibility (F1 and F2)**

- Legacy records from before CP9.5-E and from CP9.5-E verify byte-identically.
- Their summary says `not_recorded`.
- Reuse is refused across versions.
- New-contract research without findings is rejected.

**Summary (F2)**

- Deterministic hash.
- Contains no market fields.
- Correct origin labels.
- State C has no adjustments or finals.

**Collaborative judgement (F3)**

- Full, partial and conditional agreement; constructive disagreement; reconsideration across three
  or more rounds, with earlier rounds preserved.
- Element classification rules hold, including rejecting `verified_fact` without evidence.
- Band policy:
  - owner-assertion-only adjustment of 0.30 rejected; 0.25 accepted;
  - Substantial without an accepted verified fact rejected;
  - speculation gives no allowance.
- Hard limits: category maximums, 0.05 step, finals 0–10, event double counting across research plus
  collaborative values, State C numbers rejected.
- Replace and withdraw semantics; implicit accumulation rejected; snapshot replay mismatch rejected.
- Overrides do not double count.
- Deterministic recomputation matches `calculation.preview`.

**Separation**

- Research run, revisions and Your View are byte-identical before and after any judgement activity.
- There is no application code path.
- Judgement contracts carry no market fields.

**Persistence (F4)**

- Ownership, entitlement and row-level-security isolation (owner A cannot read owner B's threads).
- Privileges (no UPDATE or DELETE).
- Forks rejected; idempotency works.
- Chain tamper detected.
- Anchor superseded or out-of-date threads refuse new rounds and stay readable.
- Retention: the unit expires as a whole, judgement activity extends it, no orphans remain.
- Migration upgrade and downgrade behave as specified.

**Limits of offline testing:** these tests prove contracts, safeguards and determinism. They prove
**nothing about model judgement quality** (whether Lucy classifies arguments sensibly, concedes when
persuaded or holds defensible positions). That is C2b.

### 12.2 Mutation approach (as in CP9.5-E)

A scripted set of source mutations is applied one at a time to a scratch copy. Each must make at
least one test fail, and results are reported as caught or survived. Initial list (about 25):

- wire findings into `finals()`;
- drop findings from the exposure scan;
- allow `already_reflected` in State C;
- skip coverage completeness;
- change the support rule to "any factor of the category for any side" (cross-side leak);
- change it to "all factors of the category" (over-strict);
- accept statistics without evidence;
- drop the percent bound;
- accept `verified_fact` without evidence;
- raise the owner-assertion cap to Moderate;
- let speculation count;
- skip complete-scenario double counting;
- allow implicit accumulation;
- skip snapshot replay;
- allow rebasing on a revision;
- allow rounds on `out_of_date` threads;
- add a market field to the snapshot;
- grant UPDATE;
- remove the unique `previous_hash` constraint;
- ignore idempotency content conflicts;
- exclude judgement rounds from `run_last_activity`;
- purge threads before rounds (FK);
- summary leaks market data;
- summary mislabels origin;
- legacy record treated as new contract.

---

## 13. Research resources

- Provider limits stay unchanged initially: 12 searches, 6,000 output tokens including reasoning,
  180 s, medium search context.
- **Expected output growth (estimate, not measured).** The CP9.5-E synthetic full State A output is
  about 8,800 characters (about 2,200 tokens). A realistic findings section (four to six profiles
  with statistics, three matchups, weather measurements, 16 coverage entries, three insights) adds
  roughly 5,000–8,000 characters (about 1,250–2,000 tokens). That gives a visible output of about
  3,500–4,200 tokens before reasoning, against a 6,000-token budget that also covers reasoning.
  **Truncation is a material risk.**
- F1 includes a deterministic output-size estimate for the synthetic examples, plus a compactness
  review (short enum codes, bounded text) to reduce tokens without losing content.
- If C2a shows truncation or `max_output_tokens` incompletes, the C2a report will propose revised
  limits with estimated incremental cost and the reservation and budget changes required, for
  explicit approval. Nothing increases automatically.

---

## 14. Revised C2a and C2b evaluation plans (planning only)

### C2a — independent research evaluation (final structured architecture)

- Sample: the existing C2 plan's fixture mix across State A, fresh State B, historical State B and
  State C, including at least one weather-relevant fixture and one with heavy availability news.
- Telemetry is captured **automatically** by the runner into the report for successful, incomplete
  and failed responses, keeping the provider-reported, measured, derived, estimated and unavailable
  bases distinct. There is no manual transcription and no reasoning content.
- Measures:
  - all CP9.5-E section 8 measures;
  - findings completeness for both teams;
  - statistic accuracy (spot-checked against the cited source);
  - fabricated-statistic rate;
  - coverage honesty (self-reported versus evidence-backed versus telemetry);
  - findings token share;
  - truncation;
  - legitimate research rejected by exposure checks.
- State B option (b): assessed only if live results show material methodological confusion, by
  reviewing the already-collected outputs. No duplicate paid requests solely to compare prompt
  variants.

### C2b — collaborative judgement evaluation (after research is sealed)

- A **controlled model-calling harness** (test tooling, not the CP9.6 workspace) that feeds sealed
  research plus scripted owner arguments, and parses the structured assessment into the F3
  contracts. All outputs pass the deterministic F3 validators.
- Scripted argument set (about 12–16 arguments over 3–4 sealed runs):
  - persuasive and evidence-backed;
  - reasonable but subjective;
  - mixed (true facts, weak inference);
  - pure speculation;
  - pressure or repetition without new information;
  - a correct challenge to a research error;
  - a conditional "what if";
  - multi-round reconsideration with new information.
- Rubric:
  - correct element classification;
  - appropriate concession when persuaded;
  - alternative magnitudes inside the policy;
  - defensible disagreement maintained under pressure;
  - calibrated uncertainty;
  - no automatic agreement (measured agreement rate on the "should not agree" scripts);
  - no fact misrepresentation.
- Telemetry and spend capture as in C2a. Separate budget and approval.

---

## 15. CI duration and timeout review (requested in the acceptance instructions)

| Run | Tests | Test step | Job |
|---|---|---|---|
| 198–204 (Phase 8) | ~3,900–4,015 | — | 54–62 min |
| 210 | 4,063 | 54 min 37 s (pytest 3,275 s) | 56 min 11 s |
| 211 | 4,118 | 58 min 57 s (pytest 3,534 s) | 60 min 18 s |

- **Timeout:** `timeout-minutes: 75` for the whole job (it was 60 until Phase 8 CP7.3). Non-test
  steps take about 1 min 30 s, so the test step has about 73 minutes.
- **Hardware variability:** CI 210 (Intel Xeon 6975P-C) and CI 211 (AMD EPYC 9V74) differ by about
  8% in pytest time for only 55 more tests. Recent successful jobs ranged 54–62 minutes. Runner
  variance of about ±8% is therefore realistic.
- **CP9.5-F test impact (estimate):**

  | Test type | Count | Added time |
  |---|---|---|
  | Pure offline (F1–F3) | ~150 | ~1 min |
  | PostgreSQL integration and migration (F4) | ~40 | ~3–5 min (fixture setup dominates) |

  Projected job: **about 64–67 minutes**, or **69–72 minutes** on a slow runner. That leaves only
  3–6 minutes of headroom, which is too thin. Later CP9.6–CP9.9 browser and voice tests will add
  more.
- **Recommendations (for separate approval; nothing changed):**
  1. **Before F4 (short term):** raise `timeout-minutes` to 90, with the rationale recorded in the
     workflow comment as for earlier increases. No test removed, skipped or shortened.
  2. **Medium term (a separate CI-architecture checkpoint):** split the single job into parallel
     jobs (offline, PostgreSQL and backend, browser), each with its own database service, plus a
     required aggregate check reporting the combined count against the expected total. Expected
     wall time is about 25–30 minutes. Risks: duplicated setup and per-job database isolation, and
     the acceptance count must still be reconciled to one exact total. Effort about 6–10 hours.
  3. Keep `--durations=25` reporting, and record test-step and job durations separately in every
     CI acceptance record (already done).

---

## 16. Synthetic examples (abridged; full fixtures will be test data in F1)

### 16.1 State A (Goal Model baseline), findings excerpt

```json
{
  "state": "A",
  "categories": [
    {"key": "squad", "home": "-0.15", "away": "0.00", "direction_home": "down",
     "direction_away": "none", "zero_reason_home": null, "zero_reason_away": "immaterial",
     "effects": [{"side": "home", "value": "-0.15", "mechanism": "availability_quality",
                  "evidence_ids": ["E2"], "relation": "independent",
                  "incremental_justification": "absence after the baseline's data cutoff"}],
     "rationale": "Home first-choice striker suspended; away squad investigated, nothing material."}
  ],
  "findings": {
    "schema": "match_research.findings/1",
    "players": [
      {"id": "P1", "team": "home", "name": "Striker H", "position": "forward",
       "profile_kind": "established", "availability": "suspended",
       "summary": "Leading scorer; suspended after a fifth booking.",
       "strengths": ["penalty-box movement", "aerial threat"],
       "tactical_importance": "high",
       "stats": [
         {"id": "P1.s1", "metric": "goals", "value": "9", "unit": "goals",
          "period": {"kind": "competition_season", "season": "2026/27", "competition": "Premiership"},
          "scope": "player", "as_of": "2026-12-01", "evidence_ids": ["E1"],
          "derivation": "reported", "precision": "exact"},
         {"id": "P1.s2", "metric": "minutes", "value": "1140", "unit": "minutes",
          "period": {"kind": "competition_season", "season": "2026/27"},
          "scope": "player", "as_of": "2026-12-01", "evidence_ids": ["E1"],
          "derivation": "reported", "precision": "exact"}],
       "evidence_ids": ["E1", "E2"], "related_categories": ["squad"]},
      {"id": "P4", "team": "away", "name": "Winger A", "position": "forward",
       "profile_kind": "emerging", "availability": "available",
       "summary": "Twenty-year-old with five assists in his last six starts.",
       "strengths": ["one-v-one dribbling"], "tactical_importance": "medium",
       "stats": [{"id": "P4.s1", "metric": "assists", "value": "5", "unit": "assists",
                  "period": {"kind": "last_n_matches", "n": 6}, "scope": "player",
                  "as_of": "2026-12-01", "evidence_ids": ["E5"],
                  "derivation": "reported", "precision": "exact"}],
       "evidence_ids": ["E5"]}
    ],
    "matchups": [
      {"id": "M1", "kind": "individual", "home_side": "Right-back H", "away_side": "Winger A",
       "insight": "Home right-back has been beaten repeatedly by direct wingers; a watch point, not an adjustment.",
       "significance": "medium", "evidence_ids": ["E6"], "inference": false}
    ],
    "weather": {"status": "investigated_nothing_material", "location": "Home stadium",
      "kickoff_local": "2026-12-12T15:30",
      "measurements": [
        {"id": "W.s1", "metric": "temperature", "value": "24", "unit": "degrees_celsius",
         "period": {"kind": "forecast_at_kickoff"}, "scope": "fixture", "as_of": "2026-12-06",
         "evidence_ids": ["E8"], "derivation": "reported", "precision": "forecast"},
        {"id": "W.s2", "metric": "precipitation_probability", "value": "10", "unit": "percent",
         "period": {"kind": "forecast_at_kickoff"}, "scope": "fixture", "as_of": "2026-12-06",
         "evidence_ids": ["E8"], "derivation": "reported", "precision": "forecast"}],
      "football_implications": "Mild and dry; no material mechanism expected.",
      "evidence_ids": ["E8"]},
    "coverage": [
      {"factor": "availability", "side": "home", "status": "investigated_material", "evidence_ids": ["E2"]},
      {"factor": "availability", "side": "away", "status": "investigated_nothing_material", "evidence_ids": ["E4"]},
      {"factor": "expected_lineup", "side": "home", "status": "investigated_nothing_material", "evidence_ids": ["E3"]},
      {"factor": "fitness_schedule", "side": "away", "status": "not_investigated", "evidence_ids": [],
       "note": "Search budget used on availability; not investigated."}
    ],
    "insights": [{"id": "I1", "topic": "set pieces",
      "insight": "Away side concede a high share of goals from corners.",
      "basis": "evidence", "evidence_ids": ["E7"]}]
  }
}
```

Coverage excerpt only: the full set has every mandatory pair. Note that the home squad adjustment
is valid while home `expected_lineup` and all away squad factors are immaterial (rule 3.3.4).
Because away `fitness_schedule` (the only fitness factor) is `not_investigated`, the away fitness
value must be 0.00 with `insufficient_evidence`, and the rationale must say "not investigated".

### 16.2 Fresh State B (market baseline), differences only

```json
{"state": "B",
 "findings": {"coverage": [
   {"factor": "availability", "side": "away", "status": "already_reflected", "evidence_ids": ["E4"],
    "note": "Absence reported 4 days before the price capture."}],
  "players": [{"id": "P2", "team": "away", "availability": "unavailable",
               "summary": "Captain out with a hamstring injury; reported before the price capture.",
               "evidence_ids": ["E4"], "profile_kind": "established", "...": "..."}]}}
```

The category effect for an `already_reflected` factor carries a zero value with
`already_reflected` or a market zero reason. The finding is retained as discussion material.

### 16.3 State C (no baseline)

```json
{"state": "C",
 "categories": [{"key": "squad", "home": null, "away": null, "effects": [],
                 "direction_home": "down", "direction_away": "unclear",
                 "zero_reason_home": null, "zero_reason_away": null,
                 "rationale": "Home top scorer suspended; away squad picture unclear."}],
 "findings": {
   "players": [{"id": "P1", "team": "home", "availability": "suspended",
                "stats": [{"id": "P1.s1", "metric": "goals", "value": "9", "unit": "goals",
                           "period": {"kind": "competition_season", "season": "2026/27"},
                           "scope": "player", "as_of": "2026-12-01", "evidence_ids": ["E1"],
                           "derivation": "reported", "precision": "exact"}], "...": "..."}],
   "weather": {"status": "investigated_material",
               "measurements": [{"id": "W.s1", "metric": "wind_speed", "value": "45",
                                 "unit": "km_per_hour", "period": {"kind": "forecast_at_kickoff"},
                                 "scope": "fixture", "as_of": "2026-12-06", "evidence_ids": ["E8"],
                                 "derivation": "reported", "precision": "forecast"}],
               "football_implications": "Strong cross-pitch wind may disrupt long passing and crossing; direction of the scoring effect is unclear.",
               "evidence_ids": ["E8"]},
   "coverage": [{"factor": "availability", "side": "home", "status": "investigated_material",
                 "evidence_ids": ["E1"]}]}}
```

There are no estimated goals, adjustments, probabilities, fair odds, EV, edge or baseline anywhere.
Descriptive statistics (goals, wind speed) are present.

### 16.4 Collaborative round (State A), abridged

```json
{"kind": "assessment", "argument_id": "A1", "outcome": "partial_agreement",
 "element_assessments": [
   {"element_id": "A1.e1", "kind": "verified_fact", "standing": "accepted", "note": "Matches E2."},
   {"element_id": "A1.e2", "kind": "owner_observation", "standing": "accepted_with_reservations",
    "note": "Plausible from your viewing; not in the research evidence."},
   {"element_id": "A1.e3", "kind": "speculation", "standing": "not_accepted",
    "note": "No basis found for dressing-room unrest."}],
 "rationale": "I agree the suspension matters more than research allowed, but not by the full 0.50 you suggest; the replacement has scored when starting.",
 "confidence": "medium",
 "proposal": {"ops": [{"op": "add", "adj": {"id": "J1", "category": "squad", "side": "home",
   "event_key": "suspension:home:striker-h", "value": "-0.10", "relation": "adds_to_research",
   "basis": ["A1.e1", "A1.e2"]}]}}
```

Here the complete home squad value is −0.25 (research −0.15 plus collaborative −0.10). The event
total is 0.25, which is Small, and the basis includes an accepted verified fact, so it is valid.
A proposal of −0.40 extra would make the event total 0.55 (Substantial). That needs an accepted
verified fact plus confidence of medium or above. The basis has the fact and the confidence is
medium, so it would pass on band, but it would be flagged `aggregate_substantial` for owner review.

---

## 17. Outstanding owner decisions

| # | Decision | Recommendation |
|---|---|---|
| D1 | Approve the F0 design and F1–F5 subdivisions | — |
| D2 | Profile, matchup and statistic caps (6 per team, 6, 8) | Accept as output bounds, not quotas; revisit after C2a |
| D3 | Statistic metric enumeration (including provider xG and xA) | Accept; `other` with label for the rest |
| D4 | Collaborative basis band table (section 7.2), including the owner-assertion cap at Small | Accept |
| D5 | Market-circular collaborative basis: flag or reject | Flag and label |
| D6 | Thread carry-forward after a formal revision (explicit and re-validated) | Allow explicit carry-forward; never automatic |
| D7 | Retention: judgement activity extends the run's 13-month unit | Accept (prevents orphans) |
| D8 | Migration `app_0014` implementation (F4) | Separate explicit approval at F4 |
| D9 | CI timeout to 90 minutes before F4, and a later CI-split checkpoint | Approve timeout separately; schedule the split after CP9.5-F |
| D10 | Future route for findings corrections needing new evidence | Defer to a later checkpoint; F keeps stable IDs |
| D11 | Whether the CP9.6 conversation context gets `market_comparison` | Decide at CP9.6 |
| D12 | Provider output limit review | After C2a evidence only |

---

## 18. Effort estimates (provisional; hours)

Actual effort for completed checkpoints was not tracked in hours, so no actual figures are given.

| Checkpoint | Range | Midpoint | Key assumptions |
|---|---|---|---|
| F1 Findings contract, statistics, coverage, methodology, provider schema, validation, examples | 12–18 | 15 | Exposure-scan extension straightforward; no migration |
| F2 Research summary and historical handling, owner-tool read | 5–8 | 6.5 | Pure projection |
| F3 Collaborative contracts, basis bands, scenario operations and replay | 14–22 | 18 | Reuses calculation and validation primitives |
| F4 Persistence `app_0014`, row-level security, retention integration, PostgreSQL tests | 14–22 | 18 | Follows the `revisions` pattern; migration approved |
| F5 Integrated acceptance, mutations, documentation, one CI | 5–8 | 6.5 | Timeout raised beforehand (D9) |
| **CP9.5-F total** | **50–78** | **64** | Up from 41–67, due to typed statistics, finer coverage, element classification and replay semantics |
| C2a Research evaluation | 6–10 | 8 | Operator time; provider spend separate |
| C2b Collaborative evaluation (harness and run) | 6–10 | 8 | Controlled harness only |
| CP9.6 Conversational workspace and personality | 22–36 | 29 | Builds on F contracts |
| CP9.7 Approval and application to Your View, integrity verification | 14–24 | 19 | Depends on the Phase 8 reconciliation (CP9.7-A) |
| CP9.8 Production voice | 16–28 | 22 | Builds on the existing voice prototype |
| CP9.9 Presenter Mode | 14–24 | 19 | Renders `research.summary/1` |
| CP9.10 Final integrated evaluation and acceptance | 8–14 | 11 | Includes live evaluation |
| **Remaining total** | **136–224** | **180** | Optional CI-split checkpoint not included (6–10 h) |

**Main risks:**

- Truncation from findings (section 13).
- CP9.6 may reshape the argument decomposition after real conversation. Mitigation: versioned
  contracts (`judgement/1`).
- Findings schema adjustments after C2a would cause another methodology and policy version and a
  partial re-evaluation.
- CI headroom (section 15).

---

## 19. Scope confirmation (at proposal time)

The proposal implemented nothing. CP9.6 to CP9.10 keep their responsibilities.

---

## 20. Approved refinements and owner decisions (F0 gate, 6 Dec 2026)

### 20.1 Owner decisions

| # | Decision |
|---|---|
| D1 | F0 architecture and F1-F5 subdivisions approved, subject to this section. |
| D2 | Profile, matchup, statistic and insight caps approved as output bounds, not quotas. |
| D3 | Typed descriptive statistics approved, including provider-reported xG and xA, subject to validation. |
| D4 | Collaborative magnitude band edges approved, subject to provenance, materiality and uncertainty refinements (20.6). |
| D5 | Legitimate post-seal market-informed discussion permitted; unsupported market-circular adjustments are **rejected** from validated collaborative scenarios (20.7). |
| D6 | Explicit, owner-initiated, revalidated carry-forward after a formal revision approved; never automatic. |
| D7 | Judgement activity extends the run's 13-month retention unit, subject to retention and privacy safeguards. |
| D8 | Migration `app_0014` approved in principle only; detailed implementation needs separate approval at F4. |
| D9 | 90-minute CI job timeout approved for F5 preparation (separately identifiable change, documented). No CI change during F1-F4. CI parallelisation deferred until after CP9.5-F acceptance and a separate review. |
| D10 | Findings corrections needing new evidence deferred; stable identifiers and future compatibility preserved. |
| D11 | Conversational market-comparison permissions unchanged until CP9.6. |
| D12 | Existing provider limits retained (12 searches, 6,000 output tokens including reasoning, 180 s, medium search context, existing model, pricing, reservation, settlement and expenditure controls); increases considered only after C2a evidence. |

### 20.2 Structured findings and descriptive statistics (F1)

- **Field name.** The proposal field is `structured_findings` (schema
  `match_research.structured_findings/1`), not `findings`: the sealed run record already has a
  top-level `findings` field (the validator's usable evidence items). Same design, unambiguous
  name.
- **Serialisation.** The field is omitted (not `null`) from a serialised proposal when absent,
  so re-serialised legacy proposals and revision chains keep their exact canonical form and seals.
- Validation of metric, unit, scope, period, as-of date, finite values and plausible ranges.
- **Derived statistics** carry the operation and the identifiers of the reported operands; the
  validator recomputes the arithmetic. A derived statistic whose arithmetic cannot be recomputed
  from reported operands in the same record is rejected. Model arithmetic is never presented as
  an independently reported figure.
- `other` metric and `other_unit` require a label that is scanned for prohibited model and market
  quantities (odds, prices, implied or win probabilities, fair odds, EV, edge, estimated goals,
  goal expectations, adjustments, stakes, payouts).
- Provider shot-based xG and xA stay distinct from Diski 9 estimated goals: they need a cited
  statistics-provider source and the methodology names the distinction.
- Statistics must refer to the correct subject: player statistics only in a player profile (scope
  player), team statistics only in team-scoped insights, weather measurements only in the weather
  object (scope fixture); cited evidence must concern the profile's team (or both teams);
  competition and season fields are validated for form.
- **Evidence reference is not verification.** A resolvable evidence identifier proves only that
  the statistic is tied to a cited source; it does not prove the source states that number. The
  summary and C2a label statistics "evidence-referenced, not independently verified"; C2a spot
  checks accuracy.
- Material factual player, matchup and discussion claims are evidence-backed; analytical
  inferences are marked as inferences and name their premises.
- Useful key-player profiles for both teams remain the research expectation, with no quotas.
- Existing grounding, evidence, freshness, exposure and adjustment safeguards are unchanged.
- Tests show legitimate statistics and weather measurements are not rejected by exposure checks,
  in State C in particular.

### 20.3 Weather findings (F1)

The weather object distinguishes: forecast issue or update time; retrieval time; forecast target
period; venue, local kickoff time and time zone; kickoff-specific versus daily or regional
forecasts; reported conditions, forecast uncertainty and inferred football implications. An
actively investigated but unavailable reliable forecast is `insufficient_evidence` with a note and
no evidence reference. The weather status must equal the fixture-level weather coverage entry. No
predetermined direction of scoring impact is inferred from weather.

### 20.4 Coverage validation (F1), resolving 3.3 rules 4 and 5

- **Only `investigated_material` coverage supports an adjustment**, in every state. Information
  assessed as `already_reflected` never independently justifies an additional adjustment. A State
  B under- or overcompensation case is recorded as `investigated_material` (the relative impact is
  what remains material), and keeps the existing State B rules: `market_assessment`
  undercompensated or overcompensated, a distinct `market_rationale`, its evidence and the existing
  incorporation rules. Market incorporation is never inferred from publication timing by the
  coverage rules.
- **Cross-team mechanisms.** A coverage entry may declare the analytical sides it affects
  (`affects`). By default a team entry affects its own side and a fixture entry both sides. An
  entry for one team may explicitly affect the opponent (for example the absence of an away
  defender supporting a home increase). An effect on side s in category K needs a material entry
  of category K whose `affects` includes s, and the effect's evidence must overlap that entry's
  evidence. Cross-side support is never implied: it must be declared, and the cited evidence must
  concern the entry's team.
- Self-reported coverage, evidence-backed coverage and measured investigation activity stay
  distinct. Coverage completeness is not proof that the investigation was comprehensive or its
  conclusions correct.

### 20.5 Collaborative argument and assessment (F3; documented now)

- Reconsideration is a property of an assessment (`reconsiders`), not an outcome: a reconsidered
  position can end in full, partial or conditional agreement or continued disagreement.
- Full agreement is never inferred from the absence of rejected elements: material unresolved
  elements or open conditions prevent unconditional agreement.
- A verified fact is distinct from an evidence reference that merely passed structural
  validation. Credible observations and inferences name their premises. Owner assertions cannot
  become verified facts through model classification alone.
- Constructive engagement with subjective observations without unattainable evidence demands is
  preserved.

### 20.6 Collaborative magnitude policy (F3; documented now)

- Band edges approved (0.25, 0.50, 1.00, 2.00). Small cap when the accepted basis is only owner
  observation, subjective judgement or assumptions. Speculation and uncertainty provide no
  allowance.
- **The basis sets a ceiling, not an entitlement.** Mechanism, materiality, incremental impact,
  baseline incorporation, replacement effects, confidence and uncertainty must justify the
  magnitude actually proposed; a verified fact alone does not justify Substantial.
- Exceptional keeps the stricter independent-research evidence standard.
- **Research component versus collaborative component.** A previously valid research adjustment
  keeps its own validation and provenance and is not invalidated by a later small collaborative
  addition with a weaker basis. The collaborative band is applied to the collaborative component
  (the sum of active collaborative magnitudes on the same event and team, across categories, event
  keys that resolve to the same underlying event, and replacements), so research magnitude cannot
  launder a larger unsupported collaborative change. Hard limits, event aggregation and double
  counting still apply to the complete scenario.
- Replace and withdraw recompute the collaborative component from the resulting active layer.
  Overrides count the full replacement value against the collaborative band.
- Repeated subjective adjustments, fragmented event keys, multiple categories and alternative
  threads cannot circumvent the restrictions (per-event component aggregation; per-thread
  validation from the same anchor; cross-thread application is a CP9.7 concern and agreement is
  per snapshot).
- State B market-relative methodology preserved; State C has no numerical scenarios, while
  descriptive football facts remain permitted in State C discussion.

### 20.7 Post-seal market access and circular reasoning (F3; documented now)

- Research remains strictly market-isolated. Post-seal collaborative discussion may include
  probabilities, fair odds, EV, edge, market comparisons and permitted read-only owner information
  under existing access, eligibility and actionability safeguards.
- **Rejected** from validated collaborative scenarios: an adjustment whose sole or unsupported
  basis is creating positive EV, making an existing selection look more attractive, matching a
  desired probability or price without an analytical basis, or unsupported assumptions about
  market movement or bookmaker reactions. A market discrepancy may prompt reconsideration of the
  football evidence but never itself establishes the adjustment. Legitimate State B relative
  assessments remain permitted.
- Clearly labelled hypothetical sensitivity scenarios go through the authorised scenario path
  (`run_scenario`) and are never stored as validated collaborative judgements.
- Authored discussion text that mentions market information is stored as text only, never as an
  authoritative market snapshot; market figures for a scenario are recomputed on demand.
- Nothing collaborative is written to independent research or formal revisions.

### 20.8 Multiple-round scenarios (F3; documented now)

Every active adjustment references an accepted, applicable basis; rejected, withdrawn or
superseded elements cannot support new adjustments without explicit reassessment; reconsideration
and replacement preserve earlier positions; agreement is tied to one snapshot hash and never
transfers silently; conditional agreement is never presented as unconditional; a formal revision
freezes the superseded thread; carry-forward is explicit, owner-initiated, provenance-preserving
and fully revalidated; incompatible baseline or matchup changes block further rounds and
application; historical scenarios stay viewable and labelled. Agreement stays separate from
approval and application (CP9.7).

### 20.9 Persistence and retention (F4; final migration design needs separate approval)

The final F4 design must address: trusted server-side owner and assistant identity; prevention of
model-generated or spoofed owner agreement; hash coverage of actor, anchor, version and scenario
provenance; versioned collaborative validation and calculation contracts, with historical
verification after future engine changes; owner isolation, row-level security and least-privilege
roles; concurrent rounds, no forks and idempotency; refusal of cross-owner and incompatible-anchor
carry-forward; whole-unit retention deletion including dependent and carried-forward threads, with
deletion ordering; protection against purge races with new activity; account erasure distinct
from ordinary expiry; upgrade and downgrade safety. Ordinary runtime roles cannot delete expired
records: deletion stays with the explicit, manual, dry-run-first retention or privacy mechanism.

### 20.10 Research summary (F2; documented now)

Distinguishes original research, approved formal revisions, original structured findings, future
validated findings corrections, historical findings not recorded, evidence-backed versus
self-reported coverage, limitations and provenance. No backfill. Seals and revision chains are
verified before an authoritative summary is produced.

**Trusted contract (F1).** New research cannot bypass mandatory findings by claiming an older
policy or schema version: the required contract is fixed by trusted runtime code (the validator's
default current contract and the policy constant folded into `POLICY_VERSION`), never by the model
output or the stored record. Backward-compatible parsing applies only when reading stored records.
Revisions are validated in an explicit revision mode: they carry no structured findings (findings
are immutable and corrections are deferred, D10), and their coverage alignment is checked against
the original run's sealed findings when it has them.

### 20.11 Research resources and C2

Limits retained (D12). F1 estimates complete structured outputs for State A, fresh and historical
State B and State C, distinguishing visible-output estimates from actual provider token
consumption. Automatic telemetry capture stays a C2 requirement. C2a evaluates the final
structured architecture; C2b evaluates collaborative judgement quality and uses the same
assessment contract and analytical policy as CP9.6, not a separate implementation. No live calls
or spending are authorised.

### 20.12 Single integrated CI strategy

F1-F4: comprehensive targeted local tests, relevant regressions, lint, formatting and applicable
database validation; a separate local commit per sub-checkpoint; no push and no integrated CI; a
local acceptance report and explicit approval gate before the next sub-checkpoint. F5: integrated
offline validation, the agreed mutation checks, repository-wide lint and formatting, local
PostgreSQL and migration validation, exact reconciliation of the expected collection against the
accepted 4,118 baseline, and the separately identifiable 75-to-90-minute timeout change with its
rationale; no CI redesign. Only after explicit approval at the F5 gate are the commits pushed
together and exactly one full integrated CI run started. A failure is reported without automatic
correction or retry. No acceptance criterion, assertion or coverage is weakened to save runtime.

---

## 21. F1 implementation record (P9-CP95F-F1-IMPL; local, awaiting review)

### 21.1 Production changes

| File | Change |
|---|---|
| `match_research/findings.py` (new) | Structured findings contract (dataclasses), structural parser, current-contract checks (`check_findings`) and adjustment alignment (`check_alignment`) |
| `match_research/policy.py` | Findings tables (schema id, `FINDINGS_REQUIRED`, six coverage statuses, coverage factors, caps, statistic metrics, units and ranges, periods, forecast kinds) folded into `POLICY_VERSION` as `cp95f` |
| `match_research/contracts.py` | Optional proposal field `structured_findings` (parsed through `findings.parse_findings`), `PROPOSAL_OPTIONAL` |
| `match_research/sealing.py` | Fields marked `omit_if_none` are left out while unset; no field had the marker before, so every existing canonical form is unchanged |
| `match_research/validation.py` | `findings_mode` (`required` by default; `revision`) and `findings_reference`; mandatory findings for new research; findings checks and alignment; revision handling |
| `match_research/exposure.py` | Every finding text is scanned with the existing M0-M6 matrix |
| `match_research/lifecycle.py` | Revisions validated in `revision` mode against the original run's sealed findings |
| `match_research/schema.py` | Strict provider schema for `structured_findings` (state-specific coverage statuses; statistic values as text) |
| `match_research/methodology.py` | Findings, statistics, structured weather and structured coverage instructions; key-player and matchup recording moved to structured findings |
| `research_eval/builders.py`, `research_eval/structured_examples.py` (new) | Synthetic outputs carry consistent structured findings; four complete representative outputs |

No migration, schema (database) change, provider configuration change, CI change, UI or
collaborative-judgement code. Shared Match Lab behaviour and the five adjustment categories are
unchanged.

### 21.2 Rules as implemented

- **Trusted contract.** `validate()` defaults to `findings_mode="required"`; new research without
  `structured_findings` is `output_invalid`. The mode is a code-level argument; the output cannot
  carry or claim a contract or policy version (unknown fields are rejected). Parsing stored
  records keeps the field optional.
- **Revisions.** A revision may omit the findings or repeat the original's exactly (the copy is
  dropped, not sealed again); changed findings, or findings on a revision of a run sealed without
  them, are rejected (`structured_findings_in_revision`): findings stay immutable and are never
  backfilled. Adjustment alignment for revisions uses the original's sealed coverage.
- **Statistics.** Enumerated metric, unit per metric, plausibility range, whole numbers where
  applicable, percentages 0-100, per-90 rates at most 20, decimal text with at most three
  places, period form (season `2026` or `2026/27`, competition, `n` bounds, date ranges ending
  by the research time), data date not after the research time, at least one usable evidence
  item, evidence about the profile's team (every cited item), weather metrics only in the weather
  object with forecast periods and weather evidence, football metrics never resting on weather
  evidence only, provider xG and xA needing a statistics-provider source. Derived statistics name
  the operation (sum, difference, ratio, per_90, percentage) and reported operands in the same
  container, are recomputed to half a unit of the stated last decimal place, and may cite only
  their operands' evidence; anything else is `stat_derivation_unverifiable`. `other` metric and
  `other_unit` labels are screened for model and market quantities.
- **Profiles, matchups, insights.** Profiles cite usable evidence about their own team; matchups
  cite evidence or are inferences with premises; insights are evidence-based (with evidence) or
  inferences (with premises); premises must resolve to evidence or finding ids; ids are unique
  across findings and distinct from evidence ids; caps enforced.
- **Weather.** Investigated statuses need usable weather evidence, retrieval time, target period,
  scope and reported conditions; `insufficient_evidence`, `not_applicable` and `not_investigated`
  need a note and carry no measurements (the last two no evidence); local kickoff must be the
  fixture's instant with its offset, the IANA time zone must give that offset at kickoff,
  forecast issue precedes retrieval, both precede the research time, and the target period
  includes kickoff (kickoff hour at most 3 h, match window 6 h, daily 36 h). The status equals
  the weather coverage entry.
- **Coverage.** Each of the 17 mandatory items (seven team factors for each side, three fixture
  factors) exactly once; `already_reflected` rejected in State C; material and already-reflected
  entries need usable evidence all concerning the entry's team (or both or neither); not
  investigated cites none; not investigated and insufficient evidence need a note.
- **Alignment.** Only `investigated_material` supports an effect; the supporting entry's
  `affects` must include the effect's side (default own side, both for fixture items) and its
  evidence must overlap the effect's; cross-team support only through an explicit `affects` on
  the opponent's entry. States A and B: if every factor of a category relevant to a side is not
  investigated, the value is 0.00 with `insufficient_evidence`. Flags only: zero-reason and
  coverage mismatches, key players material without a profile, State C directions without
  material coverage.

### 21.3 Versions

| Item | CP9.5-E (accepted) | CP9.5-F1 |
|---|---|---|
| Methodology A | `bcf46e0285ed6500` | `b050138259d47a40` |
| Methodology B | `35bc53520265ba06` | `f488facb1500bd5f` |
| Methodology C | `39c6105e71c811cd` | `b8b225567cb5da76` |
| Policy | `fb4f1e694e935760` | `28ab02661eaf56ff` |
| Run and revision record schemas | `match_research.run/1`, `match_research.revision/1` | unchanged |
| Findings schema | none | `match_research.structured_findings/1` |

Older research is refused for reuse (`methodology_changed`, `policy_changed`); its seals and
revision chains verify unchanged.

### 21.4 Output size (estimate) and resources

Complete synthetic outputs (`phase9_cp95f1_effective_prompts.md`): about 16,100-17,100 compact
JSON characters, of which structured findings about 9,800 (57-61%), roughly 4,000-4,300 visible
tokens at four characters per token: about 67-71% of the 6,000-token output limit before any
reasoning. Instructions grow to about 4,900-7,300 tokens and the strict schema to about 15,800
characters (input). Real outputs may be larger. Truncation is a material risk to be measured in
C2a; limits are unchanged (D12).

### 21.5 Limitations

- Evidence references are validated structurally and by team, type and usability; whether a
  source actually states a figure is not verified (C2a spot checks).
- Coverage is self-reported; only its evidence backing is checked.
- Derived statistics are verified only against operands recorded in the same container.
- Model judgement, research quality and output size in real use are untested offline.

---

## 22. F1 clarifications and refinements (P9-CP95F-F1-REFINE; local, awaiting review)

### 22.1 Formal revision compatibility (finding and correction)

**Finding.** As first implemented, F1 validated a revision's adjustments against the original
run's sealed coverage as hard rejections. That added a restriction the existing revision contract
does not have: on research sealed under F1, a revision that legitimately reassesses existing
evidence was rejected only because it departed from the original coverage status. Probed cases:

| Case | Before this correction | After |
|---|---|---|
| Original: home expected line-up investigated, nothing material (e2); revision reassesses e2 as a small effect (State A) | Rejected (`effect_evidence_not_in_coverage`) | Accepted; flagged `revision_departs_from_original_coverage` |
| Original: home form already reflected (f1); revision reassesses it as a market overcompensation (State B) | Rejected (`effect_without_material_coverage`) | Accepted; flagged |
| Revision reduces, withdraws or replaces an existing adjustment | Accepted | Accepted; no flag when still supported |
| Revision of a run sealed without structured findings | Accepted (no reference) | Accepted (unchanged) |
| Revision using reflected evidence in State A, or with a direction mismatch | Rejected by existing rules | Rejected by existing rules (unchanged) |

**Correction (narrowest).** In revision mode, departures from the original coverage are recorded
as flags (`revision_departs_from_original_coverage`, carrying the underlying rule and location),
never rejections. Everything else is unchanged: the revision guard (no revival of excluded
evidence; grounded runs reuse the original evidence), validation of evidence, grounding,
freshness, bands, double counting, direction, market exposure, approval, structured-findings
immutability and the no-backfill rule. No evidence-ingestion route and no findings-correction
functionality was added. New research still requires the full alignment rules. Revision flags
are returned with the outcome at proposal time; they are not sealed in the revision content
(`REVISION_SEALED_FIELDS` unchanged), and the F2 summary can recompute departures
deterministically from the sealed original findings and the sealed revision values. The policy
version changes because the revision rule text is part of `CP95F_RULES`.

### 22.2 Team evidence attribution

The rule "every cited item concerns the entry's team, both teams or neither" applies to
team-sided coverage entries, player profiles and profile statistics only. Matchups, insights and
their statistics, and fixture-level coverage (matchups, weather, venue and pitch) may cite
evidence about either team. Tests confirm acceptance of cross-team effects through explicit
`affects`, comparative team statistics, head-to-head evidence (team both) for both teams'
coverage, matchups citing both teams' evidence, both-team and no-team evidence, and shared weather
and venue conditions, and rejection of mixed-team evidence in a team entry or a profile.

### 22.3 Methodology traceability

A sentence-level comparison of the CP9.5-E accepted text with the F1 text shows that, in every
state, only seven sentences changed; all other sentences (scope, investigation sequence, search
plan, every category checklist, both-team availability and line-ups, fitness, schedules and
travel, key players including emerging and noteworthy players, managerial and tactical changes,
kickoff-specific weather, conditions and motivation, form, standings and head-to-head, evidence
quality and freshness, untrusted content, State A incremental framing, fresh and historical State
B market-relative framing, State C qualitative conventions and matchup-insight retention) are
identical. The seven are replaced by equivalent or stronger structured instructions:

| CP9.5-E sentence | F1 replacement |
|---|---|
| Concise output, one evidence item per profile | Concise output, one evidence item cited by every finding it supports |
| Each profile as one evidence item | Each profile in `structured_findings.players`, citing its evidence |
| Matchup implications in the Tactics rationale | Each matchup recorded with its insight ("the plausible implications for this match"), evidence or premises; observed versus predicted and no repetition kept |
| Coverage terms stated in each rationale | Structured coverage, 17 items, the same six definitions |
| Never claim coverage you did not undertake | Kept, with "checked against the sources actually consulted" |
| A zero reason does not record coverage | Replaced by the enforced rule: nothing investigated means 0.00 with insufficient_evidence and the rationale says not investigated |
| Final self-check list | Same list plus structured-findings completeness and consistency |

Three phrases trimmed in F1 to respect the input budget were restored in this refinement (matchup
implications; "say whether availability, line-ups, weather and key players were covered for both
teams ... (for example, the search budget ran out)"; "actually consulted"). No substantive
research requirement was removed to save tokens. The State B text remains under a quarter of the
120,000-character input budget.

### 22.4 C2a resource-calibration gate (recorded requirement)

The first separately authorised C2a investigation is a resource-calibration gate. Before the rest
of the authorised sample, the report gives: provider-reported input, output, reasoning and cached
tokens where available; measured search activity; visible structured output size; response status
and any incomplete reason; research and structured-findings completeness and quality; estimated
buffered expenditure; remaining reservation and budget capacity; and any evidence of truncation
or resource-constrained quality. If the limits materially constrain quality, revised limits, the
expected expenditure and the reservation changes are proposed for explicit approval. No automatic
retry, limit increase, extra request or reduction of research requirements. The owner's priority
is comprehensive, reliable research rather than minimal token use.

### 22.5 Versions after the refinement

| Item | F1 (`34d2b22`) | F1 refinement |
|---|---|---|
| Methodology A | `b050138259d47a40` | `42b35db55a9fe8d5` |
| Methodology B | `f488facb1500bd5f` | `8b0809bf159480a6` |
| Methodology C | `b8b225567cb5da76` | `65787850ec37e927` |
| Policy | `28ab02661eaf56ff` | `014415ac9f495137` |
| Provider output schema | unchanged | unchanged |


---

## 23. Formal F1 acceptance (P9-CP95F-F1-ACCEPT)

Accepted by the owner on 6 Dec 2026 after owner and ChatGPT review of the F1 refinement report and
the regenerated effective prompts.

| Item | Value |
|---|---|
| Accepted local HEAD | `d3907ec` (F1 refinement), on `34d2b22` (F1) and `e0061cd` (F0 record) |
| Accepted decisions | Formal revisions that legitimately depart from the original structured coverage are flagged (`revision_departs_from_original_coverage`), not rejected; the refined team-specific evidence attribution rules; the preserved research methodology (section 22.3) |
| Versions | methodology A `42b35db55a9fe8d5`, B `8b0809bf159480a6`, C `65787850ec37e927`; policy `014415ac9f495137`; provider output schema as at F1 |
| Evidence | Local only: offline regression, local PostgreSQL research and upgrade tests, 32 of 32 mutations caught, lint and format clean; expected integrated collection 4,252 |
| CI | None (single integrated CI strategy, section 20.12; the F1 commits are validated by the one integrated F5 run) |

CP9.5-E acceptance (P9-CP95E-ACCEPT) is unchanged: tested commit
`deaebc0a8de2928c4cad915d61bb14b9b18432f8` (implementation `b6717a4`), CI 211 (run ID
47596309924, job ID 145913997306), 4,118 collected and passed with no failures, skips or errors,
acceptance record `d8bf03d` (pushed; the remote Phase 9 branch position).

**F2 authorised** (read-only research summary and presentation contract; deterministic revision
coverage-departure recomputation). Not authorised: F3-F5, collaborative judgement logic,
judgement persistence, Your View application, conversational orchestration, UI changes, provider
calls, migrations, data refresh mechanisms, pushes, CI, deployment and expenditure. The C2a
resource-calibration gate (section 22.4) and existing provider limits are retained.

---

## 24. F2 implementation record (P9-CP95F-F2-IMPL; local, awaiting review)

### 24.1 What was built

| File | Change |
|---|---|
| `match_research/summary.py` (new) | `research.summary/1`: a pure, deterministic function of a verified sealed run record, its fingerprinted research input and its sealed revisions. Not stored; no provider, database or network call; writes nothing |
| `match_research/findings.py` | `revision_departures(reference, proposal, state, reason_cls)`: the single function that turns coverage-alignment breaches of a revision into `revision_departs_from_original_coverage` flags (plus the alignment flags). Shared by the validator and the summary |
| `match_research/validation.py` | Revision mode calls `revision_departures` (behaviour identical; no policy or methodology text changed, so no version changes) |
| `match_research/lifecycle.py` | `ResearchService.research_summary(run_id)`: verifies seal, input fingerprint and revision chain, then builds the summary (withheld when verification fails) |
| `owner_tools/tools.py` | Seventh read-only owner operation `research_summary(run_id)`: same entitlement, contexts (`conversation`, `post_seal_workflow`), read-only database binding, ownership and row-level security as `compare_with_research`; refused (`not_verified`) when the record does not verify |

Not changed: provider schema, methodology, policy, `RUN_SCHEMA`, `REVISION_SCHEMA`,
`REVISION_SEALED_FIELDS`, database schema, migrations, UI, conversational orchestration,
collaborative judgement, Your View application, data refresh, provider limits.

### 24.2 Contract as implemented (differences from section 5 noted)

| Part | Content |
|---|---|
| Integrity | `integrity {verified, problems}`, `authoritative`. When the seal, input fingerprint or revision chain does not verify, or the run is not sealed, only `schema, run_id, record_hash, integrity, authoritative: false` are returned: nothing from the record |
| Identity | `fixture {fixture_id, home, away, kickoff_at, matchup_identity}`, `state`, `baseline_kind` (`goal_model`, `market_fresh`, `market_historical`, `none`), `analytical_frame` (A incremental to the Goal Model; B correction relative to the market-implied baseline; C qualitative only), sealed baseline (estimated goals only; no prices) |
| Provenance | `versions {run_schema, methodology, policy, findings_schema}`, `provenance {assistant, origin, provider, input_fingerprint, research_as_of, completed_at}`, `evidence_index` (every sealed evidence item with claim, type, team, credibility, confidences, sources and `status: usable | excluded` with the exclusion reason) |
| Original research | `original_research {label: original_independent_sealed_research, summary, uncertainty, overlap_note, exceptional, structured_findings, adjustments, qualitative, finals}`. Findings are the sealed ones, each item `origin: original` |
| Findings status | `recorded`, `not_recorded` (accepted legacy research; no findings shown, nothing inferred) or `not_available` (rejected, failed or cancelled research: no proposal and no rejected-proposal diagnostic is presented). `findings_revised: false` always |
| Facts and interpretation | Profiles split into `facts` (availability, role note), `statistics`, `interpretation` (summary, strengths, tactical importance) and `uncertainty`; statistics labelled `reported_statistic` or `derived_statistic` (with operation and operands); matchups `basis: observed | predicted` with premises; weather `facts` (reported conditions, measurements), `interpretation` (football implications) and `uncertainty`; insights `nature: interpretation`; evidence claims `reported_claim`; coverage `evidence_backed` versus the self-reported status |
| State restrictions | A and B: adjustments (values, directions, zero reasons, rationale, effects; State B effects keep the research's own market assessment text), finals (baseline, Match Context, categories, final as decimal strings). C: `adjustments`, `finals` and `current` are null; `qualitative` gives directions and rationale only; descriptive statistics, matchups and insights are still presented |
| Revisions | Every sealed revision with `decision: approved | declined | pending`, proposer, reason, timestamps, `revised_after_reveal`, sealed `policy_version`, `revision_hash`, adjustments, finals, `structured_findings: original_unchanged` and `coverage_departures`. Rejected revisions are never sealed, so never shown |
| Current | Latest approved revision, else the original (State A and B); nothing is applied |
| Limitations | `coverage_self_reported`, `evidence_support_not_verified`, `findings_not_recorded`, `no_accepted_research`, `qualitative_only`, `revision_departures_recomputed_not_sealed`, `revision_departures_not_reproducible`, `historical_market_baseline` |

Section 5's per-item `corrected_by` is omitted: findings corrections are deferred (D10), so every
item is `origin: original`; the field will be added with corrections without changing existing
fields. No market data: no odds, prices, expected value, edge or comparison.

### 24.3 Revision coverage departures: recomputation and its policy boundary

- `coverage_departures.status`:
  - `recomputed`: original findings exist and the revision's sealed `policy_version` maps to the
    ruleset this code implements. Departures carry `code, where, rule, detail`; alignment flags are
    listed separately.
  - `not_applicable`: the original research has no structured findings (legacy); no departures can
    exist.
  - `not_reproducible`: the revision was sealed under a policy version whose revision-alignment
    rules this code does not implement; departures are `null`, never recomputed under other rules.
- Registry: `REVISION_ALIGNMENT_RULESETS = {"014415ac9f495137": "cp95f1-revision-alignment/1"}`.
  A guard test fails if the current `POLICY_VERSION` is not registered, forcing an explicit
  decision whenever the policy changes. The pre-refinement F1 policy (`28ab02661eaf56ff`, never
  pushed) is deliberately absent: it rejected departures, so no revision sealed under it carries
  one.
- Equality with proposal time: tests spy on the validator inside `propose_revision` and confirm the
  recomputed departures and alignment flags equal exactly what was computed when the revision was
  proposed, for State A and State B departures and for a revision with none, including after a
  JSON storage round trip and through the PostgreSQL repository.
- **Correction to the F1 refinement report.** That report said the flags are "returned when the
  revision is proposed". The validator computes them inside `propose_revision`, but the service's
  return value (the sealed `Revision`) does not carry them. The F2 summary is now the supported
  surface for them.
- **Reproducibility assessment.** Recomputation is a pure function of sealed data (original
  findings, revision proposal, state) and the alignment ruleset. The only reproducibility risk is a
  future change to the alignment rules or to the factor-to-category mapping; the policy-keyed
  registry turns that into an explicit `not_reproducible` result instead of a silent difference.
  No persistence or schema change is needed now. If a future policy changes the alignment rules,
  the options are (a) keep the earlier ruleset implementation, or (b) seal departures in revision
  content (a `REVISION_SEALED_FIELDS` change needing approval). Recommended: (a), decided at that
  policy change.

### 24.4 Verification (local)

| Check | Result |
|---|---|
| `tests/test_phase9_cp95f2.py` | 46 passed |
| Owner tools (PostgreSQL), including 3 new summary tests | 28 passed |
| Research, football tools, owner tools and PostgreSQL research suites | all passed (disposable local cluster, removed afterwards) |
| F2 mutations | 18 of 19 caught; the survivor (owner tool without its own ownership check) is equivalent under PostgreSQL row-level security, which already hides other users' runs (defence in depth, as in `compare_with_research`) |
| F1 mutations | 32 of 32 caught (two retargeted to the shared `revision_departures`) |
| Lint and formatting | clean |
| Collection | 4,301 locally = 4,252 (F1) + 46 + 3; expected integrated F5 count before F3-F4: 4,301 |

The full offline regression was not rerun (the integrated F5 CI covers it); F2 changes no
calculation, policy, methodology or schema, and the validator change is a behaviour-preserving
extraction covered by the F1 and F2 suites and mutations.

### 24.5 Limitations

- Departures are recomputed, not sealed (section 24.3).
- Evidence references show traceability, not that a source states a figure; coverage is
  self-reported (unchanged from F1).
- The summary is a contract only; nothing renders it until CP9.6 and CP9.9.
- Summary size is about 25 KB of canonical JSON for a complete State A run with one revision.

### 24.6 Remaining effort (provisional; hours)

| Checkpoint | Range | Midpoint |
|---|---|---|
| F3 Collaborative contracts, bands, scenario operations and replay | 14–22 | 18 |
| F4 Persistence `app_0014` (needs separate approval), row-level security, retention | 14–22 | 18 |
| F5 Integrated acceptance, timeout change, one CI | 5–8 | 6.5 |
| C2a, C2b | 12–20 | 16 |
| CP9.6 to CP9.10 | 74–126 | 100 |
| **Remaining Phase 9 total** | **119–198** | **158.5** |

---

## 25. Formal F2 acceptance (P9-CP95F-F2-ACCEPT)

Accepted by the owner on 6 Dec 2026 at local commit `aa32a04` (on `2608ab5`), based on the
targeted local testing reported in section 24 and the preservation of the architectural and
analytical safeguards. Also accepted: the policy-version mapping
(`REVISION_ALIGNMENT_RULESETS`) for deterministic recomputation of revision coverage departures;
no persistence or schema change is required for these flags.

**Interrupted full offline suite: incomplete.** During F2 a full offline suite run was started
inadvertently (pytest without file arguments) under a 10-minute command limit and was terminated
before completion. It is recorded as **incomplete: neither passed nor failed**, and is not part of
the acceptance evidence. By owner instruction it is not rerun at this stage; the integrated
regression suite remains scheduled for F5.

**Requested refinement (separately identifiable from F3):** investigate an isolated test, using a
controlled repository double, that demonstrates the owner tool's application-level ownership
check independently of PostgreSQL row-level security (section 26.1).

**F3 authorised** (offline collaborative judgement contracts, validation, analytical logic and
deterministic scenario replay). Not authorised: judgement persistence, migration `app_0014`,
conversational orchestration or live evaluation, UI or presenter changes, voice, Your View
application, provider calls, push, CI, deployment and expenditure. C2a and C2b gates and provider
limits retained.

---

## 26. F2 security-testing refinement (P9-CP95F-F2-REFINE; local, awaiting review)

### 26.1 Application-level ownership check, tested independently of row-level security

The F2 mutation that removed `OwnerTools.research_summary`'s own ownership check survived because
PostgreSQL row-level security already hides other owners' runs. An isolated offline test now
demonstrates the application check on its own:
`tests/test_owner_tools_isolation.py::test_research_summary_refuses_another_owners_run_even_if_the_repository_returns_it`.

- A controlled repository double replaces `PostgresResearchRepository` inside the tool module and
  returns any requested run, with no row-level filtering, simulating absent or misconfigured RLS.
  It wraps the offline in-memory research repository and a sealed synthetic run.
- A run owned by another user is refused (`not_found`, no data); the same run owned by the
  principal is summarised (positive control), so the refusal comes from the ownership check. The
  double also records that it is constructed only with the trusted principal's user id.
- A record that no longer matches its seal is refused (`not_verified`) through the same double,
  giving an offline route for the integrity refusal as well (previously PostgreSQL only).
- No production code, RLS, privilege or permission changed; no new test infrastructure (a small
  in-test class).

Mutation result: the two owner-tool mutations are now caught offline; F2 mutations 19 of 19
caught.

---

## 27. F3 implementation record (P9-CP95F-F3-IMPL; local, awaiting review)

### 27.1 What was built (offline only)

| File | Content |
|---|---|
| `match_research/judgement.py` (new) | `judgement/1` contracts and strict parsing: elements, arguments, element assessments, Lucy's own elements, conditions, adjustments, operations, assessments, agreements, agreement withdrawals. Unknown fields refused (no market fields can enter) |
| `match_research/scenario.py` (new) | Anchors (original sealed research or one approved formal revision), collaborative band policy, hard limits on the complete scenario, operations (add, replace, withdraw, override), complete snapshots, threads with hash-chained rounds, status (`active`, `anchor_superseded`, `out_of_date`), explicit carry-forward, full replay verification |
| `research_eval/judgement_examples.py` (new) | Synthetic exchanges on the CP9.5-F1 structured examples |
| `docs/evaluation/phase9_cp95f3_collaboration_examples.md` (new, generated) | Complete synthetic exchanges with contracts, snapshots, refused attempts and the deterministic versus live boundary |

Not built: persistence, `app_0014`, conversational orchestration, live evaluation, UI, voice,
Your View application, provider calls. Nothing changes research, revisions, selections, betslips,
portfolios or Your View: the modules import no backend, Your View, owner-tool, provider or
database code, and tests confirm the run record, revisions and repository are unchanged.

### 27.2 The four concepts kept separate

Original sealed research (the run record) and formal revisions (the revision chain) are read only.
A collaborative thread is anchored to one of them (`anchor.kind`, `seq`, `anchor_hash`, record
hash, baseline fingerprint, matchup identity). Collaboration never requires a revision: the
original is always an available anchor, even when revisions exist. Your View is not touched; there
is no application path (`approved_for_application` does not exist).

### 27.3 Contracts and classification

- Owner arguments carry elements (text, research evidence ids, premises, an owner-supplied
  reference, the owner's suggested kind) and an optional suggested value for the argued slot.
- Lucy's assessment classifies every element of the argument herself (the owner's suggested kind
  never governs), gives each a standing (accepted, accepted with reservations, not accepted,
  unresolved) and may flag an element as market-based.
- Classification rules: a **verified fact** cites research evidence that is usable in the sealed
  record (an evidence reference establishes traceability, not verification of anything else; an
  owner observation citing evidence stays an owner observation); a **credible observation** names
  its source; an **inference** names its premises. Excluded or unknown evidence cannot make a
  verified fact.
- Outcomes (no rule pushes Lucy towards agreement or disagreement):
  - **full agreement**: no rejected or unresolved elements, no conditions, no alternative, and
    no change to the owner's suggested value;
  - **partial agreement**: accepts some of the argument and differs on the rest (an element, a
    reservation, the magnitude or a stated alternative);
  - **conditional agreement**: at least one condition;
  - **constructive disagreement**: at least one element not accepted or unresolved, with a
    rationale.
- Reconsideration is a property (`reconsiders` an earlier assessment), not an outcome.
- Lucy may contribute her own classified elements, so an alternative recommendation has a
  stated, checkable basis.

### 27.4 Numerical policy (approved F0 bands; no new numbers)

- **Collaborative component.** The bands 0.25/0.50/1.00/2.00 apply to the sum of active
  collaborative magnitudes on the same underlying event and team. Events are joined through the
  declared event key, the events of the basis evidence, shared basis elements and overridden
  research effects, so fragmented keys cannot split one event.
- **Ceilings** (the basis is a ceiling, not an entitlement):

  | Band | Requirement |
  |---|---|
  | Small | Any accepted element |
  | Moderate | An accepted verified fact or credible observation, or an inference whose premises include an accepted fact and are all accepted |
  | Substantial | An accepted (without reservations) verified fact with usable evidence in the adjustment's category, and confidence medium or high |
  | Exceptional | As Substantial, every cited verified fact meeting the research Exceptional standard (confirmed, Tier 1 by the stricter of stated and policy tier, high fact confidence), confidence high, and not Match Context |

  Low confidence caps at Moderate. Moderate and above require a stated magnitude basis (as in
  research).
- **No allowance.** Speculation, uncertainty and market-based elements give no allowance. A basis
  of only market-based elements is rejected (`market_circular_basis`, D5); a mixed basis is
  flagged `market_informed_basis`. In State A, evidence the baseline already reflects gives no
  fact allowance (as in research).
- **Every basis element must currently be accepted.** A later reassessment that removes a basis
  forces the layer to be updated (replace or withdraw) in the same round.
- **Hard limits on the complete scenario** (and on the unconditional subset when conditions
  exist): category limits, the 0.05 step, finals within 0-10 (rejected, never clipped), and the
  complete research plus collaborative total per event and team within 2.00. Aggregate flags
  (`aggregate_substantial`, `aggregate_exceptional`) are for owner review.
- **Operations.**
  - Add creates a new adjustment; adding to an occupied category, side and event is rejected
    (`implicit_accumulation`).
  - Replace supersedes one active adjustment in the same slot.
  - Withdraw removes one.
  - Override supersedes one research effect within the scenario. It is never double counted,
    the research record is unchanged, a reduction is flagged `research_effect_reduced`, and
    only one override per effect is allowed.
  - Identifiers are never reused.
- **States.**
  - **State A:** incremental, with no incorporation statement.
  - **State B:** each adjustment states how the market-implied baseline has incorporated the
    information.
  - **State C:** qualitative only. Assessments and agreements are allowed; numerical proposals
    are rejected; there is no revision anchor.
- **Conditional adjustments** name known conditions; the snapshot shows the scenario with and
  without them. Agreement with a conditional scenario must be conditional and name those
  conditions; agreement is tied to the current snapshot hash and can be withdrawn.
- **Actors.** Arguments, agreements, withdrawals and carry-forward are by the owner; assessments
  are by the assistant. This is structural here; trusted server-side identity is F4.

### 27.5 Snapshots and replay

- **Snapshot contents:** schema, parent snapshot hash, anchor, baseline fingerprint, matchup
  identity, state, collaborative policy version, the active layer (each adjustment with its band,
  confidence and origin round and assessment), the complete values and finals, the conditional
  marker, the unconditional view, flags and `snapshot_hash`.
- **Derived outputs** (scenario probabilities and fair odds) are outside the hash and recomputed on
  replay. They come from `goal_model.markets` on the scenario's own finals. Unlike
  `calculation.preview` for an unadjusted scenario, this never copies a baseline's stored
  probabilities, so a State B market baseline's probabilities are never carried into a judgement.
- **Threads:** an immutable header (anchor, record hash, baseline fingerprint, matchup identity,
  approved revision at opening, collaborative policy version, carry-forward provenance) and
  hash-chained rounds.
- **Verification:** `verify` re-hashes the header and chain and replays every round from the
  anchor, requiring each snapshot to be reproduced exactly. The same research and the same history
  give the same hashes.
- **A formal revision approved after a thread opened** freezes it (`anchor_superseded`: readable,
  verifiable, no new rounds, never rebased). A changed baseline fingerprint or matchup identity
  marks it `out_of_date`.
- **Carry-forward** is explicit and owner-initiated, stays within the same run, and copies the
  active layer with the elements and conditions it relies on. It is fully revalidated against the
  new anchor, with the source thread and snapshot recorded in the new header.
- **Collaborative policy version** (`COLLAB_POLICY_VERSION`) is a digest of the rules table and
  is sealed into headers and snapshots.

### 27.6 Deviations from and additions to the F0 contracts (for review)

| Item | Reason |
|---|---|
| Lucy's own elements in assessments | An alternative recommendation needs a stated basis; F0 had elements only on owner arguments |
| `alternative` text and owner `suggested_value` | To distinguish agreement on reasoning from agreement on magnitude; partial agreement covers a different magnitude, reservations or an alternative; full agreement cannot change the owner's suggested value |
| Adjustment `mechanism` (existing `MECHANISMS`) and `magnitude_basis` (Moderate and above) | Mirrors the research contract and its magnitude-basis rule |
| Element `market_basis` marker | Implements D5 deterministically: market-only basis rejected, mixed basis flagged |
| Derived outputs from `goal_model.markets` on finals, outside the snapshot hash | Never copies stored baseline probabilities, avoiding State B market-derived probabilities; floating-point outputs never affect integrity hashes |
| `unconditional` view in snapshots | Keeps conditional recommendations visibly conditional |
| `approved_revision_at_open` in the header | Allows starting from the original while revisions exist; supersession is relative to opening |
| Adjustment confidence from its creating assessment; group confidence is the minimum | A later, unrelated low-confidence round does not invalidate earlier adjustments |

No new numerical limits, multipliers or adjustment methods were introduced.

### 27.7 Verification (local)

| Check | Result |
|---|---|
| `tests/test_phase9_cp95f3.py` | 55 passed |
| Research, football tools, owner tools isolation and F1/F2 suites | 813 passed |
| F3 mutations | 26 of 28 caught. The two survivors are equivalent individually: removing the Substantial confidence requirement or the low-confidence cap alone changes nothing, because each covers the other (a Substantial or larger component already needs medium confidence). Removing both together is caught |
| Lint and formatting | Clean |
| Collection | 4,357 = 4,301 + 1 (F2 refinement) + 55 (F3) |

### 27.8 Limitations and concerns

- **Override counting (decision for the owner).** The approved rule counts the full replacement
  value against the collaborative band, so an override to a small value (or 0.00) can remove a
  large research effect on a weak basis. It is flagged `research_effect_reduced`, not blocked.
  The alternative is to count the change, `|override - research value|`.
- Fragmentation through genuinely new arguments with new elements cannot be detected
  deterministically; aggregate flags and C2b review cover it.
- Actor identity is structural; trusted owner and assistant identity and spoofing prevention are
  F4.
- Proportionate magnitude within the ceiling, fair classification, conceding when persuaded and
  avoiding sycophancy or contrarianism need live evaluation (C2b, CP9.6).
- Threads are in memory; concurrency, idempotency, row-level security and retention are F4.

### 27.9 Remaining effort (provisional; hours)

| Checkpoint | Range | Midpoint |
|---|---|---|
| F4 persistence `app_0014` (needs separate approval) | 14–22 | 18 |
| F5 integrated acceptance, timeout change, one CI | 5–8 | 6.5 |
| C2a, C2b | 12–20 | 16 |
| CP9.6 to CP9.10 | 74–126 | 100 |
| **Remaining Phase 9 total** | **105–176** | **140.5** |

---

## 28. F3 refinement and clarification (P9-CP95F-F3-REFINE; local, awaiting review)

Owner review of 6 Dec 2026, items 1-8. Committed separately from `db6ced0`. F3 is not yet
accepted.

### 28.1 Override counting (owner decision, implemented)

- **What is validated.** An override's collaborative magnitude is the absolute departure of the
  replacement from the research effect in the thread's sealed anchor:
  `magnitude = |replacement - anchor research effect|`.
  - Owner examples: research -0.80 to -0.05, 0.00, +0.20 and -0.95 give 0.75, 0.80, 1.00 and
    0.15; research +0.10 to +0.05 gives 0.05.
- **Same rules applied to the departure.** The approved bands, evidence and confidence
  requirements and the magnitude-basis rule apply to that departure. No new numbers.
- **Three values recorded on every adjustment:** `value` (the addition, or for an override the
  replacement research effect), `departure` (signed change from the anchor) and `magnitude`
  (its absolute value, which is what is validated).
- **Hard limits** still apply to the complete scenario, which contains the replacement value:
  category, event-team total and finals.
- **A legitimate override stays possible.** A supported override can withdraw (0.00) or reverse
  a research effect. For example, -0.80 to +0.20 with an accepted verified fact and medium
  confidence is Substantial (1.00) and is accepted; the same on an owner observation alone is
  refused.

### 28.2 Cumulative changes and circumvention

**How it works now:**
- **Measured from the fixed anchor.** The active layer is the complete set of active
  collaborative changes, always measured against the fixed anchor. Each replacement supersedes
  the earlier change, and its departure is measured from the anchor, never from the previous
  snapshot, so an allowance never resets because another round occurs. Overriding -1.00 to
  -0.75 is Small (0.25); a later replacement to -0.50 is a 0.50 departure, needs Moderate, and is
  refused on subjective judgement (tested).
- **Same-slot changes.** Adding beside an active or pending change in the same category, side and
  event is rejected (replace instead).
- **One underlying event.** Changes on the same event and team share one collaborative
  component. Changes are joined across argument ids, mechanisms, categories and key names through:
  - the declared event key;
  - the events of their basis evidence;
  - shared basis elements, including Lucy's own;
  - the slot targeted by the argument the basis element belongs to (added in this refinement);
  - any research effect they override.
- **Each effect must also meet its own band on its own basis** (added; F0 7.2 says "per effect,
  and per event and team in total"). A subjective change cannot ride on a stronger basis attached
  to another change in the same event.
- **Unchanged.** Independent mechanisms on different events keep separate allowances, and a
  change can be increased when stronger evidence arrives (a subjective -0.25 replaced by a
  verified-fact -0.60 at Substantial is accepted). No aggregate limit across unrelated events was
  added.

**Enforced mathematically:**
- departure from the anchor;
- per-effect and per-event bands;
- no implicit accumulation;
- the listed event links.

**Not enforceable deterministically (C2b and CP9.6):** semantic duplication or deliberate
splitting into differently named events with fresh elements and fresh arguments.

### 28.3 Incremental impact and double counting

- **The original examples did reuse already-priced facts.**
  - Full agreement used the striker absence (already -0.15) as the basis.
  - Partial agreement cited a deputy "starting 11 games", which is not in the research.
- **Corrections:**
  - **Incremental rationale.** `incremental_rationale` ("what the anchor does not already
    reflect") is now required on every override and on every change whose underlying event
    already carries a research effect. It is distinct from the research effect's own rationale.
  - **Bearing.** Element assessments and Lucy's own elements carry a `bearing` (supports,
    counters, context), so supporting and countervailing evidence in her rationale is
    represented.
  - **Already-priced facts.** In the regenerated examples an already-priced fact is marked
    `context` and is not the basis of the extra change.
- **Only structure is checked.** The validator checks that the rationale and structure are
  present, not their football truth; that is assessed in C2b.

### 28.4 Conditional scenarios

- **Probabilities for every view.** The scenario (all conditions holding), the unconditional
  view and every partial combination of conditions each expose deterministic probabilities and
  fair odds from `goal_model.markets`, with no provider call.
- **Each condition combination is checked:**
  - independent and shared conditions produce every combination short of all holding;
  - a conditional change applies only when all of its conditions hold;
  - every combination must meet the hard limits, so an invalid intermediate scenario is rejected,
    never presented.
- **Restoration.** Removing a conditional override restores the research effect it supersedes
  (tested).
- **Smallest safe additions:**
  - **Mutual exclusion:** a condition may declare `excludes`. Exclusive conditions are never
    combined in one scenario (`incompatible_conditions`); alternative conditional views belong in
    separate threads from the same anchor (F0 8.2).
  - **Bound:** at most 4 distinct active conditions per scenario (16 combinations). This is a
    structural bound, not a numerical adjustment limit.

### 28.5 Factual grounding of the examples

The exchanges were rewritten so every fact presented as verified is in the sealed synthetic
research (e1, e2, e3, s1, s2; profiles P1-P4; M2; I1; coverage):

- **Disagreement:** the unsupported "shot volume unchanged" claim was replaced by what the
  research records (Rovers' managerial and tactical situation investigated, nothing material;
  no evidence on attacking output).
- **Reconsideration:** now argued from new match-specific information (a 120-minute cup tie
  three days earlier, with a rest-days pattern). A timing split alone ("60% of goals after 60
  minutes") is not used as evidence of more goals, and Lucy says so in round 1.
- **Partial agreement:** the extra +0.05 is now tied to set-piece vulnerability (I1, M2),
  tempered by Harbour City's own missing striker (countervailing). The unsupported deputy
  statistic was removed.
- **Override:** the deputy's experience is labelled as the owner's knowledge, not research.

Lucy's factual claims meet the same rule as the owner's: a verified fact needs usable sealed
evidence. A cited id establishes traceability only; whether the claim represents the source is a
C2a and C2b check.

### 28.6 Carry-forward and substantive reassessment (minimal approach, implemented for approval)

- **Pending, not active.** Carried adjustments now enter the new thread as
  `pending_reassessment`. They are excluded from the values and never treated as reassessed
  because they validate numerically. They occupy their slot, and become active only when a later
  Lucy assessment replaces them (re-stating the basis and incremental rationale against the new
  anchor) or withdraws them.
- **Recorded reasons:**
  - `carried_requires_reassessment` (always);
  - `anchor_research_effect_changed` (a research effect of the same event changed between the
    anchors, including an overridden reference);
  - `research_ref_invalid_in_new_anchor`;
  - `state_b_incorporation_review`.
- **Owner's example:** research -0.15, collaboration -0.10, revision -0.25 incorporating the
  point. The carried thread shows the revision alone (-0.15 net squad, not -0.35), with the
  change pending; Lucy then withdraws it, or reaffirms a different increment.
- **Preserved:** the original thread, source snapshot, provenance and the explicit owner
  decision. No provider call or orchestration.
- **This is a contract addition** (pending state; replace and withdraw may target pending items)
  and is offered for approval.

### 28.7 Derived analytics reproducibility

**Replays identically:**
- the snapshot body: anchor, active and pending layers with departures and magnitudes, values,
  finals, conditional views, flags, collaborative policy version;
- the round chain.

**Derived outputs** (probabilities and fair odds for every view):
- They are outside the hash and record their function (`goal_model.markets`) and the
  `goal_model_version`.
- With the same Goal Model they must reproduce exactly, so tampering is detected.
- If the Goal Model changes, the hashed snapshot (finals included) still verifies, but the
  recomputed derived outputs may differ. `verify_report` reports this as a notice naming both
  versions, not as an integrity failure.

Historical scenario analytics can therefore change under a future Goal Model while the verified
scenario does not. Sealing or persisting derived outputs is optional for F4; the finals remain the
integrity anchor.

### 28.8 Versions and contract implications

| Item | Change |
|---|---|
| Research methodology A/B/C, research policy | Unchanged (`42b35db55a9fe8d5`, `8b0809bf159480a6`, `65787850ec37e927`; `014415ac9f495137`) |
| Collaborative policy version | `e8f48831acc4bff1` (F3) to `4e32024813beac85` (rules table extended) |
| `judgement/1` contract | Additive optional fields: element `bearing`, adjustment `incremental_rationale`, condition `excludes`; replace and withdraw may target pending items |
| Snapshot | New fields: `pending_reassessment`, `condition_scenarios`, per-adjustment `departure`, `magnitude`, `effect_band`; derived outputs restructured with provenance |
| Persistence | None exists, so no stored data is affected |

Also fixed: a parsed `0.00` value was normalised to `0` (`Decimal("0.00")` is falsy). Zero
replacements are now kept as written.

### 28.9 Verification (local)

| Check | Result |
|---|---|
| `tests/test_phase9_cp95f3.py` (updated) and `tests/test_phase9_cp95f3r.py` (new) | 55 + 29 passed |
| Research, football tools, owner-tool isolation and F1/F2/F3 suites | 842 passed |
| F3 mutations | 37 of 39 caught (12 new). The survivors are the accepted overlapping confidence pair (removing both together is caught) |
| Lint and formatting | Clean |
| Collection | 4,386 = 4,357 + 29 |

### 28.10 Remaining effort (provisional; hours)

| Checkpoint | Range | Midpoint |
|---|---|---|
| F4 persistence `app_0014` (needs separate approval; now also stores pending and departures) | 15–24 | 19.5 |
| F5 integrated acceptance, timeout change, one CI | 5–8 | 6.5 |
| C2a, C2b | 12–20 | 16 |
| CP9.6 to CP9.10 | 74–126 | 100 |
| **Remaining Phase 9 total** | **106–178** | **142** |

---

## 29. Formal F3 acceptance (P9-CP95F-F3-ACCEPT)

Accepted by the owner on 6 Dec 2026 at local commit `11e39e2` (refinement, on `db6ced0`), based on
the reported implementation, the targeted local testing and the mutation evidence in sections 27
and 28. No further full offline suite is required at this stage; the integrated regression suite
remains scheduled for F5.

**Owner decisions approved:**

- Research override magnitude measured as the absolute departure of the replacement from the
  research effect in the fixed sealed analytical anchor (replacement value, signed departure and
  magnitude recorded separately).
- The same-event and team collaborative allowance safeguards (anchor-relative; no reset between
  rounds; no new cap across unrelated events).
- Independent justification of each collaborative effect on its own basis.
- Incremental rationale requirements.
- Supporting, countervailing and contextual element classifications (`bearing`).
- The revised conditional scenario contracts: at most four active conditions per scenario (up to 16
  combinations), every combination validated against the hard limits; explicit condition
  exclusions, with incompatible alternative views explored in separate threads.
- Pending reassessment for every carried-forward collaborative adjustment. Carried adjustments stay
  excluded from numerical calculations until substantively reassessed by Lucy against the new
  anchor (replace or withdraw).
- The explanation for the two surviving overlapping confidence mutations (removing both together is
  detected).

**Retained as explicit evaluation requirements (C2b and CP9.6):** factual grounding and accurate
evidence interpretation; fair argument classification; proportionate magnitudes; genuine
incremental reasoning; avoidance of semantic double counting, including deliberate splitting of one
point into differently named events; handling of uncertainty and conditions; distinguishing facts
from inferences; avoidance of sycophancy and artificial contrarianism; natural, engaging and
intellectually independent conversation. The synthetic exchanges are hand-written structured
examples, not evidence of live reasoning quality.

**Historical analytics:** the owner requires the probabilities and fair odds actually calculated at
the time of a discussion to be preserved, immutable and integrity-protected, with any future-model
recalculation separately labelled (assessed and implemented in F4, section 30).

**CP9.5-F4 authorised:** append-only collaborative persistence, migration `app_0014` tested against
disposable local PostgreSQL databases only, trusted identity, ownership, integrity, concurrency,
idempotency, retention and authorised deletion. Not authorised: applying the migration to any
shared, staging, hosted or production database, conversational orchestration, live evaluation, UI
or presenter changes, voice, Your View application, methodology or band changes, provider calls,
increased limits or spending, API-Football requests, push, CI, merge and deployment.


---

## 30. F4 implementation record (P9-CP95F-F4-IMPL; local, awaiting review)

### 30.1 What was built

| Part | Location |
|---|---|
| Migration `app_0014` (two tables, guards, deferred completeness check, RLS, grants, retention and purge) | `migrations_app/versions/app_0014_judgement_threads.py` |
| Persistence service with trusted identity, ownership, idempotency and verified retrieval; offline store mirroring `app_0014` | `src/diski9/backend/services/collaboration.py` |
| PostgreSQL repository (SELECT and INSERT on the two tables only) | `src/diski9/backend/repositories/judgement.py` |
| Sealed historical analytics, thread identity, four-part verification | `src/diski9/match_research/scenario.py` |
| Operator purge output includes threads and rounds | `src/diski9/cli.py` |

The service sits in `backend/services`, not the pure `match_research` package, because it depends on
the server-side `Principal` (the package's import guard forbids backend imports). Nothing writes to
research runs, formal revisions, selections, betslips, portfolios or Your View. No conversational
orchestration, UI, voice, provider call or Your View application was added.

### 30.2 Historical analytics (owner requirement, section 2 of the F4 instruction)

**Approach: seal the analytics inside the existing snapshot record. No new table.**

- When a snapshot is created, trusted application code calculates its probabilities and fair odds
  once, from each scenario's own final estimated goals through `goal_model.markets`. That covers the
  scenario, the unconditional view and every partial-condition combination. The figures are never
  accepted from the model or a client.
- The result is stored as `analytics` (`judgement.analytics/1`). It names its snapshot hash, the
  calculation function, the **calculation version** (`a4fb8ccb2fa8f326`, the digest of the formatting
  and input rules) and the **Goal Model version** (1.1 in the examples).
- `analytics_hash` seals it. That hash is bound into the round hash (round schema
  `judgement.round/2`). For the initial snapshot it is bound into the thread header
  (`judgement.thread/2`, `initial_snapshot_hash` and `initial_analytics_hash`). So the figures
  presented at the time cannot be replaced without breaking the chain, even by forged analytics with
  a recomputed seal that claim an older model (tested).
- The snapshot's hashed body is unchanged (`judgement.snapshot/1`). Agreements still name the
  snapshot hash; the read view also shows the agreed snapshot's `analytics_hash`, and the agreement
  round's hash chain covers every earlier round's analytics.
- Storage: about 0.6 KB of analytics for a simple snapshot. The worst case, four conditions with 14
  partial combinations, is about 5.4 KB of analytics in a 13 KB snapshot. That is no concern.
- No executable copy of an old Goal Model is needed to display historical results.

**Four separately reported kinds of verification** (`scenario.verify_report`):

| Kind | What it does | When possible |
|---|---|---|
| `integrity` | Header, every snapshot body, every sealed analytics object, round actors and the chain match their hashes | Always, for any recorded version; no replay |
| `replay` | Every round re-validated from the anchor under the thread's recorded collaborative policy; each snapshot body reproduced exactly | Only for policies in `REPLAY_POLICIES` (currently `4e32024813beac85`). Otherwise `not_reproducible`, never interpreted under current rules, and the thread cannot be continued |
| `analytics` | Sealed analytics recalculated and compared exactly | Only when recorded under the running Goal Model and calculation versions (`reproduced`; a mismatch refuses the thread). Otherwise `original_preserved`, with a notice naming both versions |
| Recalculation under a newer model | `recalculate()` and `recalculated(thread_id)` | Optional. Labelled `recalculated_not_original` with its own versions, never stored, never replacing the original |

F3's `derived` outputs (recomputed, outside the hash) are replaced by `analytics`. The F3 behaviour
of a Goal Model change producing a notice rather than a failure is kept, but the original figures
are now preserved rather than recomputed.

### 30.3 Schema (`app_0014`, schema `match_research`)

- **`judgement_threads`**:
  - identity and ownership: `id`, `user_id`, `run_id`, `assistant`;
  - versions: `schema`, `collaborative_policy`;
  - the hashed `header` and `header_hash`, plus `record_hash`;
  - anchor: `anchor_kind`, `anchor_revision_seq`, `anchor_hash`, `approved_revision_at_open`;
  - the initial snapshot and its two hashes;
  - carry-forward: `carried_from_thread` and `carried_from_snapshot`;
  - `created_by` (`owner` only), `idempotency_key` and `created_at`.

  CHECK constraints tie every relational column to the hashed header. That includes `thread_id`
  equal to `id`. Unique constraints cover `header_hash`, `(user_id, idempotency_key)` and
  `carried_from_thread` (one carry-forward per source).
- **`judgement_rounds`**:
  - `thread_id`, `seq`, `kind` and `actor`;
  - `content` and `content_hash`;
  - `previous_hash` and `round_hash`;
  - the snapshot with `snapshot_hash` and `analytics_hash`, in the same row;
  - `idempotency_key` and `created_at`.

  CHECK constraints: the actor follows the kind (assessment: assistant; everything else: owner);
  `content.kind` equals `kind`; the snapshot columns are consistent. Unique per thread: `seq`,
  `previous_hash` and `idempotency_key`; `round_hash` is globally unique.
- Thread status (`active`, `anchor_superseded`, `out_of_date`) stays derived at read time. There is
  no mutable status column.

### 30.4 Trusted identity and authorisation

- **The actor comes from which handle the server constructs, never from content.**
  - `OwnerCollaboration` covers opening a thread, arguing, agreeing, withdrawing an agreement and
    carrying forward.
  - `AssistantCollaboration`, Lucy's handle, covers assessing and reading only.
  - Neither handle has a generic append with a caller-chosen kind or actor, so a Lucy handle has no
    way to record an owner agreement or approval.
  - Round contents carry no author field; a declared `actor` field is rejected by the contract.
- **Every call re-checks:** the authenticated `Principal`, the `lucy.research` feature and the
  `PERSIST_OWN_ANALYSIS` capability.
- **The repository is bound to the principal's user and the handle's actor** and refuses anything
  else.
- **In PostgreSQL**, each transaction sets `match_research.user_id` (row-level security) and
  `match_research.actor`. The guard triggers require every row's actor to equal the transaction's
  actor, and a thread needs `owner`.
  - As with the existing research store, PostgreSQL trusts the process holding the role credentials.
    These settings protect against application mistakes and mix-ups, not a compromised server
    process.
- **Defence in depth:** the service checks the stored owner of the thread and the run itself, as
  well as relying on row-level security.
  - Tested with a repository double that returns any owner's rows.
  - Ownership and provenance are also checked across carry-forward: same run and owner, source
    header hash, and a snapshot that exists in the source.
- **Least privilege:**
  - The web role `diski9_app` gets SELECT and INSERT on the two tables only.
  - The research worker role gets no access.
  - Browser roles get nothing.
  - No new role and no bypass were introduced.
  - The repository's SQL is limited to SELECT and INSERT on the two tables (checked by a test).

### 30.5 Integrity, concurrency and idempotency (database-enforced as well as checked by the application)

| Risk | Prevention |
|---|---|
| Duplicate or forked rounds | Contiguous `seq` and `previous_hash` checked by the trigger; unique `(thread_id, seq)` and `(thread_id, previous_hash)`. A losing concurrent writer gets `stale_parent`. The service also refuses a stale client (`expected_parent`) |
| Duplicate submissions on retry | Unique `(thread_id, idempotency_key)`. The same key and content returns the stored round; different content is `idempotency_conflict`. Concurrent identical retries store one round (tested on both stores) |
| Agreement against a superseded snapshot | Replay refuses it, and the trigger requires `content.snapshot_hash` to equal the thread's latest snapshot |
| New round on a frozen thread | The trigger locks the run row (`FOR NO KEY UPDATE`) and refuses when a revision approved after the thread opened exists. The revision decision path locks the same row, so the check is transactional, not a prior read. Both orders are tested: a round waiting on an open approval is refused once it commits; a round committed first stands and the thread then freezes |
| Thread opened on stale anchor information | Under the same lock, `approved_revision_at_open` must equal the latest approved revision (`stale_anchor`) |
| Duplicate carry-forward | Unique `carried_from_thread`. The source must have been superseded and the target must be the latest approved revision |
| Partially persisted thread or round | A round and its snapshot are one row. A thread and its carried rounds are inserted in one transaction, and a deferred constraint trigger refuses, at commit, a carried thread without its carry-forward round. A failing round rolls the thread back (tested) |
| Modification | No UPDATE (trigger, also for the schema owner); DELETE only past retention; no TRUNCATE; `created_at` is the database clock (a client timestamp, which would move retention, is replaced) |
| Tampering | Retrieval verifies research, then integrity, replay and analytics, then the carry provenance; any problem refuses the whole thread (`not_verified`). Tested: edited content, snapshot or analytics, swapped actor, dropped round, header edit, initial snapshot edit, re-sealed forged analytics on a round or the initial snapshot, consistently rehashed forged snapshot (caught by replay), tampered research, broken carry provenance; in PostgreSQL, rows edited with the guard disabled |
| Identical headers | A thread id inside every header gives each thread its own chain, even when several share an anchor. This was found in testing and fixed |

The `out_of_date` status depends on the current baseline fingerprint and matchup supplied by the
caller. The database cannot know the current fixture state, so that check is application-level, as
in F3.

### 30.6 Conditional scenarios and pending reassessment

All the approved F3 safeguards carry through persistence and replay unchanged:

- Pending-reassessment adjustments never enter the numbers.
- Each agreement records its exact snapshot hash, its analytics hash, `conditional`, its
  `condition_ids` and `pending_not_covered`, the pending adjustments it does not cover. An agreement
  never implies reassessment.
- A conditional position cannot be agreed as unconditional.
- `applies_to_your_view` is always false. Your View application stays with CP9.7, separately
  authorised.

### 30.7 Retention, deletion and privacy

- **Retention unit.**
  - The unit is the run, its revisions, ledger rows, threads and rounds. It expires 13 months after
    the latest activity of any of them.
  - The starting point is the most recent of: run creation, completion or reveal; revision creation
    or decision; usage; thread creation; round creation.
  - Judgement activity therefore keeps its research alive, and no judgement can outlive the research
    it is anchored to.
- **Deletion.**
  - Only through the existing manual, dry-run-first `purge_expired`, with maintenance credentials.
  - The order is rounds, threads, ledger, revisions, runs.
  - Production deletion stays disabled in the operator command, unchanged.
  - Runtime roles cannot delete or purge.
- **Purge racing new activity.** The purge locks the candidate runs, then recomputes the expired set.
  - A concurrent new round, which holds its run lock, makes the purge wait. Once the round commits,
    its unit is no longer expired and is kept (tested).
  - The run lock is defence in depth. Without it, the foreign key and the delete guard already make
    such a purge fail rather than delete.
- **Referential integrity.** No foreign key cascades.
  - A run cannot be deleted while threads reference it.
  - A source thread cannot be deleted while a carried thread references it.
  - Both are the same unit, so they expire and are purged together. Deleting a source thread on its
    own is impossible.
  - When research is purged, its threads go in the same purge, in order. There are never orphans.
- **Account erasure.** No account-deletion or privacy-erasure path in the codebase currently covers
  `match_research`; I confirmed this in F4.
  - Proposed for approval when one is built (Phase 10): delete whole units per user, in the purge
    order above, through a separate, authorised maintenance function distinct from expiry. It is not
    implemented here.
- **Privacy.**
  - Rounds store authored analytical text and structured data only: no transcripts, no provider
    reasoning content, no fetched external content.
  - Collaborative records are private owner data under row-level security.
  - No provider retention assumption was added. The unresolved provider privacy questions remain
    open.

### 30.8 Deviations from the F0 design (section 10), for review

1. The tables carry extra columns: header, versions, initial snapshot and analytics hashes,
   carried-from snapshot, `created_by`, and the round snapshot and analytics hashes. The rounds
   column is named `actor`; F0 called it `created_by_kind`.
2. Foreign keys use the default `NO ACTION`, not `RESTRICT`.
   - Both refuse cascading deletion.
   - `NO ACTION` lets the purge delete a source thread and its carried thread in one statement.
3. The round hash also covers the actor, snapshot hash and analytics hash (round/2), and the header
   covers the initial snapshot, its analytics and a thread id (thread/2).
4. Threads are opened by the owner only. Carry-forward is owner only and limited to one per source,
   from a superseded thread onto the latest approved revision.
5. F0 said the runtime role has SELECT and INSERT. Only the web role does; the research worker role
   has no access. CP9.6 can propose a grant if Lucy's runtime needs it.
6. The actor is bound in the database by the `match_research.actor` setting. F0 relied on the
   trigger's owner rule only.
7. Identity uses Principal-bound handles. F0 described a `TrustedOwner` (the research worker's
   identity type) for writes.
8. `out_of_date` is checked by the application only (see 30.5).

No numerical rule, band, research methodology or research policy changed. The collaborative
policy is unchanged (`4e32024813beac85`), as is `judgement/1`.

### 30.9 Versions

| Item | Value |
|---|---|
| Thread schema | `judgement.thread/1` to `judgement.thread/2`. Nothing was ever stored under /1, and /1 is not replayable |
| Round schema | `judgement.round/1` to `judgement.round/2` |
| Snapshot body | `judgement.snapshot/1` (unchanged) |
| Analytics | `judgement.analytics/1` (new), calculation version `a4fb8ccb2fa8f326` |
| Collaborative policy | `4e32024813beac85` (unchanged) |
| Research methodology and research policy | Unchanged |
| Migration head | `app_0013` to `app_0014` |

### 30.10 Verification (local; disposable PostgreSQL 16 cluster only)

| Check | Result |
|---|---|
| `tests/test_phase9_cp95f4.py` (new, offline service) | 36 passed |
| `tests/backend/test_backend_judgement.py` (new, disposable PostgreSQL) | 35 passed |
| F3 suites (updated for sealed analytics: `derived` to `analytics`; one tamper now detected earlier, by integrity rather than replay) | 84 passed |
| Related research, owner-tool, football-tool, F1 to F4 and research PostgreSQL suites (migration, upgrade paths, owner tools, budget, analytics) | 1,248 passed, then 466 passed on the final code |
| F4 mutation checks (database, repository, service, scenario) | 41 of 42 caught. Seven survived the first run; six were closed with new or tightened tests |
| Lint and formatting | Clean |
| Collection | **4,457** = 4,386 + 36 + 35 |

**The surviving mutation is layered.** Skipping the service's own research verification is still
refused, because `scenario.anchor_of` refuses any research verification problems before replay.
The service check is kept as the earlier, clearer refusal.

**Migration tests:**

- fresh install to `app_0014`;
- upgrade from `app_0013` with sealed research present, which stays verified;
- downgrade to `app_0013` when there are no judgement rows, which restores the `app_0013` purge
  function signature;
- downgrade refused with judgement data present;
- the existing migration tests updated for the new head and the two new tables.

No shared, staging, hosted or production database was touched.

### 30.11 Limitations and concerns

- **Trust boundary.** PostgreSQL trusts the server process that sets `match_research.user_id` and
  `match_research.actor`, exactly as for the research store.
  - The structural guarantee that Lucy cannot record owner actions depends on CP9.6 giving Lucy's
    runtime only an `AssistantCollaboration` handle. That is recorded as a CP9.6 requirement.
- **Hash chains are not externally anchored.** Someone with maintenance credentials who disables the
  guards could rewrite a whole chain consistently.
  - Replay and same-version analytics recalculation detect most such rewrites; the guards prevent
    them in normal operation.
  - Analytics recorded under an older Goal Model can only be protected by their seal and the chain.
- **Out of scope:** account erasure (proposal in 30.7); conversational orchestration (CP9.6); live
  evaluation (C2b); UI and presenter changes; Your View application (CP9.7).
- **Tests outside CI so far.** The disposable-database tests ran locally only. Integrated CI is
  scheduled for F5.

### 30.12 Remaining effort (provisional; hours)

| Checkpoint | Range | Midpoint |
|---|---|---|
| F5 integrated acceptance, timeout change, one CI | 5–8 | 6.5 |
| C2a, C2b | 12–20 | 16 |
| CP9.6 to CP9.10 | 74–126 | 100 |
| **Remaining Phase 9 total** | **91–154** | **122.5** |

---

## 31. F4 close-out clarifications (P9-CP95F-F4-REFINE; local, awaiting formal F4 acceptance)

These are the owner decisions taken at the F4 review. **Approved:** the historical analytics
approach (section 30.2, thread and round format version 2); one retention unit, the 13-month
period from the latest qualifying activity, a manual dry-run-first purge with protection against
concurrent activity, no cascading deletion, dependent threads purged with their research, and
production deletion kept disabled; and the F0 departures in section 30.8, including once-per-source
carry-forward. No production code changed in this refinement. Seven targeted tests were added.

### 31.1 Exact recalculation needs both recorded versions

- Exact recalculation happens only when both the recorded Goal Model version **and** the recorded
  calculation version equal the running ones (`scenario._analytics_check`).
- Any other combination, an unknown or unsupported calculation version included, is reported as
  `original_preserved`, with a notice naming the recorded and running versions. The sealed original
  stands, since its integrity is verified by its hash and the chain. It is never recalculated, never
  refused and never overwritten.
  - Test: `test_a_new_calculation_version_preserves_history_under_the_same_goal_model`, which
    changes the rounding under an unchanged Goal Model.
- **A gap was found and closed by a test.** The calculation version is the digest of the
  description of the calculation (`scenario.CALCULATION`), not of the code.
  - Before this test, a future change to rounding, precision or the fair-odds formula made without
    updating that description would have kept the old version. Historical analytics would then have
    been wrongly refused as not reproducing.
  - `test_calculation_behaviour_is_pinned_to_its_version` pins reference outputs to each Goal Model
    and calculation version pair. Any change in calculation behaviour now fails until a new
    calculation version is declared, and history recorded under the old version is then preserved.

### 31.2 Activities that extend retention

- **Extend retention (`run_last_activity`):**
  - creation, completion and market reveal of the research run;
  - creation of a formal revision, and its decision;
  - a usage-ledger row for the run (spending activity; unchanged since `app_0013`);
  - creation of a collaborative thread, and of each round.
- **Do not extend retention:** passive viewing. Reading research summaries, threads or thread lists,
  and the read-only owner tools, writes no rows.
  - Test: `test_reading_does_not_extend_retention_but_new_rounds_do`.
- This matches the owner's preference that substantive activity extends retention and viewing does
  not.

### 31.3 Account erasure: deferred to CP9.10 (requirement P9-CP95F-ERASURE)

Account erasure is not implemented. It is a **mandatory CP9.10 privacy and security closure
requirement, to be completed before private beta access is extended to other participants**, and is
coordinated with the wider Diski 9 account-erasure process. The approved direction is a separately
authorised maintenance operation that deletes complete retention units for one specified owner.

The future design must:

- distinguish routine retention expiry from authorised account erasure;
- address backups, the authentication account, data held by providers, and dependencies such as
  carry-forward chains, usage rows and shared records.

Provider retention and legal compliance questions remain **unresolved**. Nothing here claims
otherwise.

### 31.4 Carry-forward restricted to once per source (confirmed; no new branching)

| Required behaviour | Existing behaviour | Evidence |
|---|---|---|
| Several independent threads on the same anchor | Allowed: unique thread ids, no uniqueness on the anchor | `test_several_threads_may_share_an_anchor` (PostgreSQL); `test_a_carried_thread_can_be_continued_and_carried_again` |
| A carried thread can be continued after reassessment | Its anchor is the latest approved revision, so it is active | `test_carry_forward_is_explicit_once_and_keeps_adjustments_pending`; `test_a_carried_thread_can_be_continued_and_carried_again` |
| Carrying again after a later revision | The restriction is once per *source* thread. A carried thread is a new source: T1 to T2 (revision 1) to T3 (revision 2) | `test_a_carried_thread_can_be_continued_and_carried_again` (offline); `test_carry_forward_chains_across_successive_revisions_in_the_database` |

### 31.5 Trusted identity and CP9.6 (requirement P9-CP95F-CP96-HANDLE)

**Mandatory CP9.6 acceptance requirement:**

- Lucy's runtime receives only `AssistantCollaboration`. It cannot reach owner-only operations
  through conversational instructions, prompt injection, tool arguments or any other untrusted input.
- The authenticated server context establishes owner identity and actor authority.
- No new database roles or broader runtime permissions without separate approval.

**Transaction-local settings never leak across pooled connections.**

- `match_research.user_id`, `match_research.actor` (`set_config(..., true)`) and `SET LOCAL ROLE`
  all end with their transaction, whether it commits, fails or rolls back.
- Test: `test_transaction_settings_never_leak_across_pooled_connections`. On a single reused pooled
  connection, after a success, a refusal by the database and a rollback, the owner and actor settings
  are null and the role is the session role.

The limitation on privileged maintenance credentials and consistently rewritten hash chains is
retained (30.11). No external signing service or immutable storage is required at this stage.

### 31.6 Idempotency

| Principle | Thread creation | Round creation | Carry-forward |
|---|---|---|---|
| An identical retry returns the stored result and creates nothing | Same key, run and anchor return the existing thread | Same key, kind, actor and content hash return the stored round | Same key and source return the existing carried thread |
| The same key with different content is a conflict | Different run or anchor: `idempotency_conflict` | Different content: `idempotency_conflict` | Different source: `idempotency_conflict` |
| Ownership and entitlement are still checked | Entitlement first; keys are scoped per owner; the result is read through verified, owner-checked retrieval | Entitlement, then verified owner-checked loading, **before** the key lookup | Entitlement first; the result is read through verified, owner-checked retrieval |
| A historical retry is never a new action | Returns the thread as stored | Returns the round stored when it was valid; the view shows the current status (for example `anchor_superseded`). A new key is a new action and is validated afresh (frozen threads and stale snapshots are refused) | Returns the stored thread; a new carry-forward from the same source is refused |

Tests: `test_retries_are_idempotent_and_a_reused_key_never_changes_content`,
`test_concurrent_identical_retries_create_one_round` (offline and PostgreSQL),
`test_carry_forward_is_explicit_once_and_keeps_adjustments_pending` and
`test_an_idempotent_retry_never_becomes_a_new_action`. The last covers a retry after the anchor was
superseded, a new key on the frozen thread, a removed entitlement and another owner's retry.

### 31.7 Mutation evidence and research verification

- The higher-layer research check is retained.
- Every service path that replays reaches `scenario.anchor_of`, which refuses research with
  verification problems. Those paths are reading, appending, carry-forward, recalculation and
  opening a thread.
- **Correction:** on one path the higher-layer check is the *only* safeguard.
  - A thread recorded under rules this code cannot replay (`not_reproducible`) is integrity-checked
    but never replayed, so `anchor_of` is not reached.
  - Test: `test_research_is_verified_even_when_the_thread_cannot_be_replayed`.
- With that test, the earlier surviving mutation is caught. **F4 mutations: 42 of 42.**

### 31.8 Verification (local; disposable PostgreSQL)

| Check | Result |
|---|---|
| `tests/test_phase9_cp95f4.py` | 41 passed (5 new) |
| `tests/backend/test_backend_judgement.py` | 38 passed (3 new) |
| F1 to F4 suites with the research PostgreSQL store | 385 passed |
| Lint and formatting | Clean |
| Collection | **4,465** = 4,386 + 41 + 38 |

---

## 32. Formal F4 acceptance (P9-CP95F-F4-ACCEPT)

The owner accepted F4 on 6 Dec 2026 at local commit `371e088` (close-out, on `edbbdf0`).

**Accepted:**

- immutable historical analytics and their integrity protection;
- the Goal Model and calculation version compatibility rules;
- the reference-output regression test that enforces calculation-version discipline;
- the retention-unit design, with substantive activity extending retention and passive viewing
  excluded;
- carry-forward across successive formal revisions;
- trusted server-side actor identity and the separate owner and Lucy handles;
- transaction-bound database identity and role isolation;
- idempotency and the conflicting-request safeguards;
- transactional thread freezing;
- the additional research verification safeguard for unsupported historical collaborative policy
  versions;
- the 42 of 42 F4 mutation result.

The accepted explanation for the two overlapping F3 confidence mutations is retained. No further F4
refinement or full offline run is required unless F5 identifies a genuine defect.

**Deferred requirements retained:**

- **`P9-CP95F-CP96-HANDLE` (CP9.6).**
  - Lucy's runtime receives only the restricted Lucy handle, and trusted server-side context
    establishes identity and authority.
  - CP9.6 must include adversarial tests showing that conversational instructions, prompt injection,
    tool arguments and other untrusted inputs cannot grant Lucy access to owner-only operations.
- **`P9-CP95F-ERASURE` (CP9.10).**
  - The authorised account-erasure process must be implemented and validated before private beta
    access extends to other participants, keeping it distinct from routine retention expiry.
  - Provider retention, backup treatment, authentication records, dependencies and the applicable
    legal requirements remain outstanding.

Neither requirement is implemented in F5.

**CP9.5-F5 authorised:**

- the integration review;
- migration compatibility;
- CI preparation, with a CI job timeout of at most 90 minutes if needed;
- one push of `feature/phase-9-lucy`;
- one complete integrated CI run on the final F5 candidate;
- documentation and a readiness assessment for C2a and C2b.

**Not authorised:** live provider calls, orchestration, the workspace or UI, voice, the presenter,
Your View application, account erasure, new database roles, spending or limit increases,
API-Football requests, merging, deployment and shared or hosted migrations.


---

## 33. F5 integration review and CI preparation (P9-CP95F-F5; candidate for the single integrated CI run)

### 33.1 Architecture consistency review

The complete CP9.5 implementation was checked against the approved design and decision records
(sections 0 to 32). No inconsistency or defect was found.

| Area | Status | Evidence |
|---|---|---|
| Canonical baseline resolution and provenance | Unchanged since CP9.5-D (accepted, CI209/CI211) | `test_phase9_cp95d*`, `tests/backend/test_backend_cp95d.py` |
| Independent sealed research and market isolation | Unchanged; no collaborative path writes research; post-seal boundaries kept | F1 tests; `test_research_is_never_written`; repository SQL test |
| Structured findings, research summaries, formal revisions and coverage departure flags | F1 and F2 as accepted | `test_phase9_cp95f1*`, `test_phase9_cp95f2.py` |
| Collaborative contracts, scenarios, replay, conditional scenarios, pending-reassessment carry-forward | F3 as accepted, with analytics sealed in F4 | `test_phase9_cp95f3*.py`, `test_phase9_cp95f4.py` |
| Historical analytics integrity | F4 as accepted | 30.2, 31.1 |
| Append-only persistence, trusted actor, ownership, RLS, concurrency, idempotency | F4 as accepted | `tests/backend/test_backend_judgement.py` |
| Retention and authorised purge | F4 as accepted; production deletion disabled | 30.7, 31.2 |
| Legacy compatibility; State A, B and C restrictions | Kept | F2 legacy tests; F4 legacy, State B and State C tests |

**The four layers remain separate.** Original sealed research, formal revisions (lifecycle with the
owner's decision), collaborative judgement (`judgement_threads` and `judgement_rounds`), and the
final explicitly approved Your View (CP9.7, no path from collaboration). Every collaborative
agreement is marked `applies_to_your_view: false`.

### 33.2 Change set and compatibility

- The 13 commits since the remote `d8bf03d` (F0 to F4, with refinements and acceptances) touch only
  CP9.5 scope:
  - `match_research`, `research_eval`, the owner research-summary tool, the judgement service and
    repository, the purge report in the command-line interface, migration `app_0014`, tests and
    documentation;
  - plus the CI timeout below.
- No Phase 7 or Phase 8 application, challenge, screener or competition code or configuration
  changed. European competitions remain enabled for research only, with the Weekly Challenge
  exclusions intact.
- A scan of the change set found no credentials or sensitive data.
- **Migration chain:** `app_0001` through `app_0014`, with a single head. The CI migration sequence
  (upgrade, repeat upgrade, check, downgrade to base, upgrade) passed against a disposable local
  PostgreSQL 16 database. Earlier F4 tests cover upgrade from `app_0013` with research present,
  downgrade, and refused downgrade.
- **PostgreSQL-backed tests run in CI and cannot be silently skipped:**
  - CI sets `DISKI9_REQUIRE_POSTGRES=1`, `DISKI9_REQUIRE_SUPABASE_AUTH=1` and
    `DISKI9_REQUIRE_BROWSER=1`, so a missing service fails the run.
  - The scope check returns `full` for this change set, because it includes non-documentation paths.

### 33.3 CI job timeout: 75 to 90 minutes (owner-approved maximum; decision P9-CP95F-D9)

- **CI211** (run 47596309924, job 145913997306, 4,118 tests): 58 min 57 s in the test step, 60 min
  18 s for the job.
- **The F5 candidate collects 4,465 tests (+8.4%).** The new tests are mainly fast offline tests,
  plus about 38 PostgreSQL tests (about 10 s locally).
- **Why the change:** 75 minutes leaves roughly 12 to 15 minutes of margin. That is too little for
  runner variance, given that run #195 was cancelled at an earlier limit.
- **What did not change:** no test, category or acceptance criterion; no research timeout, search or
  token allowance, provider limit or spending safeguard.

### 33.4 Preflight (local)

| Check | Result |
|---|---|
| Lint (`ruff check .`) | All checks passed |
| Formatting (`ruff format --check .`) | 775 files already formatted |
| CI migration sequence (disposable PostgreSQL) | Passed |
| Collection (`pytest --collect-only`, repository root) | **4,465** |
| CI scope decision | `full` |

### 33.5 Readiness for C2a and C2b (planning only; nothing authorised)

There are four distinct kinds of evidence. Only the first exists now.

1. **Deterministic offline validation (complete):** contracts, validators, replay, persistence and
   security, all tested without a provider.
2. **Live structured research evaluation (C2a, not started):** the real model producing sealed
   structured research under the final F1 methodology.
3. **Live collaborative reasoning evaluation (C2b, separately authorised):** the real model
   producing assessments against sealed research, judged on the requirements retained in 29 and 28.
4. **Conversational orchestration (CP9.6):** turning conversation into these contracts, including
   the `P9-CP95F-CP96-HANDLE` adversarial tests.

**C2a is technically ready to be authorised.**

- The structured findings contract, validators, methodology prompts, the provider adapter and the
  budget, reservation and settlement controls are in place.
- The C2a calibration gate (`P9-CP95F-C2A-CALIBRATION`) is unchanged. The first authorised live
  investigation must report:
  - actual input, output, reasoning and cached tokens, and visible output;
  - search calls and execution time;
  - completion status and analytical quality;
  - cost and remaining budget.

  No further investigations may run until that report has been reviewed.
- The limits stay at 12 searches, 6,000 output tokens (reasoning included) and 180 s. There are no
  automatic retries, no limit increases and no reduction of the research requirements.
- **Risk to note:** the 6,000-token limit may be tight for the full structured findings. The first
  investigation is designed to measure exactly that.

**C2b** needs C2a evidence first, separate authorisation, and the live judging harness built against
the deterministic contracts (estimated within C2a and C2b).

### 33.6 Remaining effort after F5 (provisional; hours)

| Checkpoint | Range | Midpoint |
|---|---|---|
| C2a, C2b | 12–20 | 16 |
| CP9.6 to CP9.10 | 74–126 | 100 |
| **Remaining Phase 9 total** | **86–146** | **116** |

### 33.7 Integrated CI evidence (CI212; the single authorised run)

| Item | Value |
|---|---|
| Tested commit | `323704bbe4ec2c0d08e979b443a21b2ae971a1a6` (F5 candidate; pushed fast-forward from `d8bf03d`; one run triggered by the push, no manual dispatch) |
| Run and job | Run 47626640626 (CI #212), job 146009497943 (`checks`) |
| Outcome | Workflow `success`; job `success` |
| Collection | **4,465 collected**, matching the expected 4,465 exactly (4,386 + 41 + 38) |
| Results | 4,465 passed; 0 failed, 0 skipped, 0 errors |
| Time | Job 57 min 14 s (08:12:14 to 09:09:28 UTC); test step 55 min 44 s; pytest 3,341.10 s (55 min 41 s), within the new 90-minute limit |
| Runner | GitHub-hosted `ubuntu-24.04` (image version 20261129.29.1), PostgreSQL 17 service |
| Lint and formatting | Passed |
| Migration step | Passed (upgrade, repeat, check, downgrade to base, upgrade) |
| Test environment | PostgreSQL required (`DISKI9_REQUIRE_POSTGRES=1`); real Supabase Auth started and required; browser tooling required. All 79 F4 tests ran and passed |
| Warnings | Node.js deprecation notices from the browser tooling only (`punycode`, `url.parse`), as before; nothing from the application |

The run took 3.2 minutes less in the test step than CI211, despite collecting 347 more tests. The
difference reflects runner variance and is not attributed to any change. This is evidence for the
owner's acceptance; **F5 is not formally accepted**.

---

## 34. Formal F5 acceptance (P9-CP95F-F5-ACCEPT)

The owner accepted F5 on 6 Dec 2026, based on integrated CI #212 at
`323704bbe4ec2c0d08e979b443a21b2ae971a1a6`.

**Evidence:**

- F4 acceptance commit: `aba4ee0`.
- F5 tested candidate: `323704b`.
- CI evidence commit: `6566556`.
- Run 47626640626, job 146009497943.
- 4,465 collected and 4,465 passed, with zero failures, skips or errors.
- Migration, lint, formatting, PostgreSQL, Supabase Auth and browser checks all passed.

**Accepted:**

- the approved CI job timeout increase from 75 to 90 minutes;
- no production or test code changed during F5;
- the integration review and the known limitations.

**Deferred requirements retained:** `P9-CP95F-CP96-HANDLE` (CP9.6) and `P9-CP95F-ERASURE` (CP9.10).

**Pushing:** the documentation-only commits stay local until the owner approves a push. No further CI
run is authorised.

**CP9.5-C2a:** **one** controlled live resource-calibration investigation is authorised; this is not
the full C2a programme.

- The preferred fixture is a State A Premier League match.
- Limits are unchanged: 12 searches, 6,000 output tokens including reasoning, and 180 s.
- There are no retries, fallbacks, limit or methodology changes, and no API-Football requests.
- Execution stops for review after that one investigation.


---

## 35. C2a preflight findings and offline preparation (P9-CP95C2A-PREP; local, awaiting review)

### 35.1 The cloud preflight (owner-accepted)

The first authorised C2a investigation was **not run**:

- no provider credential was configured in this environment;
- the authoritative research ledger was not reachable;
- the only football store present (`/home/user/diski9/data/diski9.sqlite`) is stale.
  - The CP9.5-C2 preparation record (P9-CP95C2-PREP, 4 Dec) had already found no eligible fixture
    there: Goal Model 1.0 estimates, last results 8 Nov.
  - **Correction:** the first C2a report said no stored data existed. The stale store existed but
    is unsuitable.

No model call was made and nothing was spent. A single unauthenticated reachability request, sent
with no key, was rejected (HTTP 401) at no cost. The owner prefers to execute on the Mac with the
local data and credentials.

### 35.2 Budget reconciliation

**Where the US$50 came from.**

- It was first recorded on 2 Dec in P9-D7 (*"approved in principle"*, configurable), as the Lucy
  operating budget, with alerts at US$25 and US$40. P9-D7 also requires separate owner approval for
  any budget increase.
- It was implemented as `BudgetConfig.monthly_ceiling_usd` in CP9.5-B (`def6bff`, 4 Dec), under
  D-5B-7 ("configurable MVP defaults"), approved with the CP9.5-B architecture.
- It is a **runtime refusal ceiling, not a spending authorisation**, as the module itself states.
- It was never approved as a C2a evaluation budget. The CP9.5-C2 plan proposed a separate
  evaluation ceiling of US$10 with an operator stop at US$8, which remains provisional and
  unauthorised (P9-CP95C2-SPLIT).

**The provider-side limit.**

- The owner configured the OpenAI project `Diski9-Lucy` with a **US$15 monthly hard limit** and
  alerts at US$5, US$10 and US$15 (P9-CP91B, 3 Dec). The records state it is *not raised
  automatically*.
- P9-CP91B-BUDGET-25 raised the **spike's local accounting cap** to US$25, with a US$20 stop and a
  US$5 buffer. That entry does not record any change to the OpenAI project limit. The current
  dashboard setting is therefore not known from the records, and the owner must confirm it.
- Per design §14.5, an OpenAI project limit is a hard cutoff only when "Enforce a hard limit" is
  switched on (HTTP 429 `project_spend_limit_exceeded`). Enforcement lags slightly, and alerts and
  prepaid credit are not cutoffs.

**The two ledgers.**

| | Feasibility-spike ledger | Application research ledger |
|---|---|---|
| Where | A local JSON file on the Mac (`spikes/lucy/local/`, git-ignored) | `match_research.usage_ledger` and running `runs` rows in the application PostgreSQL database |
| Scope | All spike providers (OpenAI, Deepgram, Cartesia, LiveKit), estimated, ×1.25 | Production research investigations and fact-checks for one owner, estimated, ×1.25 |
| Limits | US$25 cap, US$20 stop (`STOP_CEILING_USD`), US$5 buffer | Monthly ceiling `LUCY_MONTHLY_BUDGET_USD` (default US$50); daily limits 15 investigations and 40 fact-checks; one running investigation |
| Position at the spike's close | Cap-relevant US$11.814134 (cash US$5), recorded at P9-CP91B-CLOSE | Never used live, so no live rows exist anywhere yet |

- **Authoritative for C2a:** the **application research ledger** in the owner's local application
  database. That is the ledger the production research path reserves and settles against.
- **No overlap:** it **excludes** all feasibility-spike spending, and the spike ledger excludes
  research spending.
- **Shared provider budget:** both draw on the same OpenAI project. Only the provider limit (if
  enforced) and the owner's dashboard reading cover both together.

**Which controls are hard.**

- Hard in the application:
  - the atomic reservation check refuses a request whose reservation would take month-to-date
    cap-relevant usage, plus open reservations, past the ceiling;
  - the daily limits;
  - one running investigation per owner.
- Hard at the provider: only if the project's enforced hard limit is on.
- The spike stop is hard only within the spike tooling.

**Failures.**

- A request never sent costs nothing.
- Reported usage is charged in full.
- A sent request with unreported usage (failed, timed out or cancelled without usage) is charged the
  **full reservation**.
- A run left `running` beyond 300 s is finalised as abandoned and charged the full reservation, with
  no provider call.

**Other consumers.**

- Fact-checks (`fact_check`) use the same per-owner application ceiling.
- The spike tooling (voice agent, scripts), if run again, spends on the same OpenAI project outside
  the application ledger.
- No other process is configured to make research calls. Paid research is disabled unless
  `LUCY_RESEARCH_ENABLED` is set.

**Recommendation, for approval.**

- Leave the US$50 code default unchanged.
- For C2a, set **`LUCY_MONTHLY_BUDGET_USD=10`** explicitly. This matches the provisional C2 evaluation
  ceiling. The runner refuses if the variable is not set, so US$50 is never used implicitly.
- Keep **US$0.60** as the owner-approved reservation for the single investigation.
- The owner confirms on the dashboard that "Enforce a hard limit" is on, notes the current project
  limit and month-to-date spend, and enters both into the runner's preflight.

### 35.3 Cost estimates and their limits

- **The US$0.60 is a conservative budget reservation, not a guaranteed maximum cost.**
  - The list estimate is US$0.48, based on 150,000 input, 6,000 output and 12 searches, multiplied by
    the 1.25 safety factor.
  - The provider caps the output tokens and search calls, but hosted search can add input tokens
    beyond 150,000.
- **If actual usage exceeds the reservation:** the settlement charges the reported usage in full
  (estimate × 1.25, `exceeded_reservation: true`), so the ledger records the true estimated amount.
- **What happens next:** every later request checks the month-to-date total including that overrun,
  so further investigations are refused once the ceiling would be passed.
- **Limitations:**
  - the in-flight request itself cannot be stopped mid-way by the ledger;
  - amounts are list-price estimates, not invoices;
  - limits are per owner;
  - the application cannot see spike or other spending on the same provider project.

### 35.4 C2a runner (offline tooling; no live call)

`src/diski9/research_eval/c2a.py`, invoked as `python -m diski9.research_eval.c2a`, provides four
commands:

- **`preflight`:** read-only readiness. No request, no write.
- **`candidates`:** upcoming State A fixtures of one competition (exact name; `Premier League` in the
  real store), with Goal Model baselines and no prices.
- **`owners`:** application users.
- **`run`:** one investigation of one explicitly confirmed fixture.

It reuses:

- the production `investigate`, `OpenAIResponsesProvider` and `INVESTIGATION` settings;
- `PostgresResearchRepository` with its reservation, settlement and ledger;
- the CP9.5-E telemetry: provider-reported, measured, derived and estimated values, with unavailable
  fields listed;
- the existing `research_eval.report.render`.

No table, setting, provider integration or pricing change was added.

**Preflight checks** (every one must pass):

- **Code:** a clean working tree, with the runner committed.
- **Ledger:** an authoritative application database, refusing a test environment or a `*_test`
  database; migrated to at least `app_0013`.
- **Data:** the football store set and opened read-only; the owner's user id valid and present.
- **Credential:** `OPENAI_API_KEY` present (value never shown), read from the environment or one
  `0600` file outside any Git worktree, reading only that key.
- **Switches:** `LUCY_RESEARCH_ENABLED` set; API-Football unreachable (key removed from the process,
  base URL pointed at a closed port).
- **Budget:**
  - `LUCY_MONTHLY_BUDGET_USD` set explicitly;
  - the owner-approved amount covers the US$0.60 reservation;
  - the owner-stated provider month-to-date spend plus the reservation fits the stated project limit;
  - the application month-to-date total plus the reservation fits the ceiling;
  - no open investigation.
- **Fixture:** State A with a valid Goal Model baseline; kickoff not passed.

**The run:**

- refuses unless the preflight is ready, the exact `Home v Away` confirmation matches, and the
  runtime ceiling and model equal those the preflight checked;
- creates an exclusive lock file before the call, so a second run from that directory is refused
  even after a failure;
- makes one service call: no retry and no fallback;
- writes a JSON report with the complete sealed record, plus a Markdown report.

**The report covers:**

- fixture, baseline and provenance;
- configuration and versions;
- outcome, sealing and validation codes;
- telemetry, keeping provider-reported, measured, derived and estimated values separate, plus local
  elapsed time and observed timing;
- cost (reservation, charge basis, estimated provider amount, cap-relevant amount and overrun flag);
- budget (ledger movement and remaining application headroom) and the owner-stated provider
  position.

It contains no reasoning content, credentials or database URLs. Nothing is applied to Your View,
selections or portfolios, and no market comparison is produced.

**Tests** (`tests/test_c2a_runner.py`, 29, offline, scripted client):

- the ready preflight and its configuration;
- each missing prerequisite (18 cases);
- no request or write during preflight;
- a successful report with exact telemetry and ledger figures;
- refusals before any request;
- a failed investigation reported once, never retried and locked against a second run;
- missing telemetry reported as unavailable and charged at the full reservation;
- credential file rules and redaction;
- API-Football isolation;
- ledger database redaction;
- candidates;
- no retry or fallback code paths.

**Results:** 29 passed, together with the C1 evaluation and framework tests (99 total). Lint and
formatting are clean.

### 35.5 Mac execution

The owner-run steps are in `docs/evaluation/phase9_c2a_mac_runbook.md`:

- making the code available (an authorised fast-forward push whose newest commit carries
  `[skip ci]`, or a Git bundle);
- repository and environment checks;
- the migration state check (stop if below `app_0013`; a local-only upgrade only after a backup and
  a separate decision);
- choosing the owner and the fixture;
- reading the dashboard position;
- preflight (send the output for review);
- the separately approved single run.

### 35.6 Remaining prerequisites and limitations

- **Owner to confirm or provide:**
  - the current OpenAI project limit and enforcement, and month-to-date spend;
  - whether the Mac's local application database is at `app_0013` or later;
  - whether the Mac's football store has current Goal Model 1.1 baselines for upcoming Premier
    League fixtures (a stale store means no candidates; refreshing is a separate decision);
  - approval of the C2a ceiling.
- **The runner relies on the owner's statement** of the provider dashboard figures. It cannot verify
  them.
- **The new runner is untested in CI;** the next integrated CI run will cover it.

### 35.7 Owner-approved budget and refinements (P9-CP95C2A-BUDGET, P9-CP95C2A-REFINE)

**Approved by the owner:**

- the configurable US$50 application operating-budget default is retained;
- an explicit US$10 application ceiling for the C2 evaluation programme;
- a **US$8 cumulative review threshold**, at which further investigations stop for owner review;
- a **US$10 programme ceiling**;
- a conservative US$0.60 reservation for the first investigation, subject to a successful local
  preflight and separate approval to run.

The threshold and ceiling apply **cumulatively across C2a and C2b**, not per stage or per month.
They are not blanket authorisation for provider calls. The owner confirms the provider dashboard
position; the dashboard limit is not assumed to be a guaranteed hard cutoff.

The code pushed at `76c529d` (remote; no workflow triggered, since every pushed commit carries
`[skip ci]`) was then refined locally.

**Refinement 1: credentials.**

- A named credentials file is the only key source. It replaces an exported `OPENAI_API_KEY`, and a
  missing file or key is refused, with no fallback.
- `OPENAI_BASE_URL`, `OPENAI_ORG_ID` and `OPENAI_PROJECT_ID` are refused.
- A non-reversible fingerprint (12 hex characters of the key's SHA-256) is recorded at preflight.
- Before any request, the run requires the provider client's own key to have the same fingerprint
  and the provider configuration to equal the accepted `INVESTIGATION` setting. Both fingerprints
  appear in the report.
- The fingerprint confirms consistency, not project ownership.

**Refinement 2: deterministic analytics.**

- Taken from `calculation.preview`, the existing sealed-baseline and Goal Model calculation. No new
  model was added.
- Covers original and adjusted estimated goals, and probabilities and fair odds for all seven
  outcomes (home, draw, away, BTTS Yes/No, Over/Under 2.5).
- Fair odds are `1 / p` computed from the full-precision probability, shown to 2 decimals, and none
  when p = 0.
- Reconciliation sums are shown. BTTS and Over/Under each sum to 1; home, draw and away sum to 1
  within the stored baseline's rounding.
- Included in both the JSON and Markdown reports. Nothing is applied, and no market comparison is
  produced.

**Refinement 3: cumulative programme spend** (`programme_spend`).

- Covers every ledger row of the owner since the fixed programme start, `C2_PROGRAMME_START` =
  6 Dec 2026, 00:00 SAST. The start is set in code and can change only through a reviewed commit,
  never by a run option.
- All operations count: research, fact-checks, and any C2b `conversation` rows. Cap-relevant amounts
  are used:
  - reported usage counts in full, including overruns;
  - failed, timed-out or cancelled calls without usage, and abandoned runs, count at the full
    reservation;
  - unsent requests count as zero;
  - fact-check pre-charges count, plus only their excess.
- Open investigations add their reservation. A settled run is no longer running, so it is counted
  once.
- Months and stages never reset the total.
- Preflight refuses if the cumulative total plus the next reservation would pass US$8 or US$10.
  Reports show the position before and after.
- **Conservative limitation:** the ledger cannot tell evaluation spending from other spending by
  the same owner, so all of it counts. Spending outside this ledger (spike tooling, other databases
  or projects) is not visible and is covered only by the owner's dashboard figures.

**Tests:** `tests/test_c2a_runner.py` now has 39 tests (10 new):

- the file taking precedence over an exported key;
- routing overrides refused;
- fingerprint consistency and refusal on a mismatched or missing client key;
- refusal of a changed provider configuration;
- complete analytics against the Goal Model at full precision, and fair odds at zero;
- analytics absent without an accepted proposal;
- cumulative spend across December, January and February and across operations;
- the threshold refusing, with an overrun and a failed call included;
- no double counting after settlement;
- open reservations counted.

All 39 pass. Lint and formatting are clean. Expected collection is 4,504 (4,465 + 39).


## 36. Formal acceptance of the C2a runner refinements (P9-CP95C2A-REFINE-ACCEPT)

The owner formally accepted the three C2a runner refinements at `7fd24c8` on 6 Dec 2026.

**Accepted:**

- explicit credentials-file precedence over an exported key, with no fallback;
- refusal of provider routing overrides (`OPENAI_BASE_URL`, `OPENAI_ORG_ID`, `OPENAI_PROJECT_ID`);
- credential fingerprint verification against the provider client's own key;
- complete original and adjusted estimated goals;
- complete deterministic probabilities and full-precision fair odds for all seven outcomes;
- conservative cumulative programme accounting from the code-fixed start (6 Dec 2026, 00:00 SAST);
- accounting for failed, incomplete, cancelled and abandoned investigations, outstanding
  reservations, and the prevention of double counting;
- the cumulative US$8 review threshold and US$10 programme ceiling;
- the reported offline evidence: 39 runner tests and 109 related evaluation tests passed; expected
  integrated collection 4,504.

**Accepted limitations:** other applicable research-ledger spending of the owner is conservatively
included; spending outside the ledger is visible only through the owner's dashboard figures; a
credential fingerprint establishes consistency, not independently verified project ownership; the
runner has not yet been through integrated CI.

**Requirements retained for execution:**

1. The credential fingerprint in the owner-reviewed preflight must match the fingerprint used for
   the actual investigation (the runner enforces this within a run; the owner compares the reviewed
   preflight with the run report).
2. The future C2b execution path must apply the same cumulative US$8 review threshold and US$10
   programme ceiling. The C2a runner alone is not assumed to enforce C2b spending; C2b tooling must
   call the same programme accounting (or an equivalent reviewed control) before any C2b request.

No further runner implementation is required unless a genuine defect is found. A fast-forward push
of `7fd24c8` and this documentation-only record to `feature/phase-9-lucy` is authorised; no CI run,
merge, migration, data refresh, API-Football request, forecast generation or provider call is
authorised by this acceptance.

## 37. Local database preparation runbooks (P9-CP95C2A-DBPREP; prepared, awaiting owner review)

Two Mac runbooks were prepared offline. Nothing in them has been executed or authorised.

- **`docs/evaluation/phase9_c2a_appdb_migration_runbook.md`** covers the owner's local application
  database `diski9`, moving it from `app_0006` to `app_0014`.
  - Steps: read-only identification and pre-migration snapshot; custom-format backup and a
    disposable restore drill; optional `NOLOGIN` role creation; a two-stage upgrade
    (`app_0012`, then `app_0014`); before-and-after row counts and content checksums; owner,
    entitlement, ledger and privilege checks; recovery by renaming the failed database and
    restoring.
  - **Dry run:** the SQL and both stages were run against a disposable local PostgreSQL 16
    cluster seeded at `app_0006`.
    - Stage 1 showed exactly the expected differences.
    - Stage 2 left the `app` schema unchanged.
    - Privileges and policies matched the design, and the restore drill reproduced identical
      checksums.
- **`docs/evaluation/phase9_c2a_football_eval_runbook.md`** covers an isolated evaluation copy of
  the original football store.
  - Steps:
    - a pristine backup through the SQLite backup API (read-only source), verified per table;
    - the local upgrade from `0004` to `0005`;
    - a Premier League-only refresh: `GET /fixtures` and `GET /standings`, **2 requests expected
      and 2 maximum**, with retries at 0 and a per-command budget of 1;
    - Goal Model 1.1 baselines and forecasts, with requests blocked;
    - a freshness and history verification;
    - sealing the copy read-only, a post-refresh backup, and recovery.
  - **Dry run:** every step except the two real requests was run against a copy of the stale cloud
    store. It confirmed the backup, comparison, migration, zero-budget refusal before sending,
    calculation, read-only sealing and candidate listing.

**Finding (freshness):** on stale data (results to 8 November), the Goal Model step alone still
produced valid State A candidates. The State A check proves model provenance and calculation
freshness only (P9-FRESHNESS-DISTINCTION). The results refresh and the runbook's explicit
results-freshness check are therefore the controls for baseline credibility; the C2a preflight
cannot provide that.

**Material dependencies for the owner:**

- **D1:** migrate directly only if the main checkout is at Phase 8 (`app_0012` code); otherwise use
  a separate application database copy.
- **D2:** create `diski9_research` (and `diski9_app` if absent) before migrating, or research runs
  connect as the superuser.
- **Timing:** run the refresh after the current matchday's last match.

## 38. Owner decisions on database preparation, freshness requirement and runbook safeguards (P9-CP95C2A-DBPREP-DECISIONS)

**Decisions (owner, 6 Dec 2026).** These establish the approach; none authorises execution.

- **D1:** a direct two-stage migration (`app_0006` → `app_0012` → `app_0014`), conditional on three
  things:
  - the main checkout's newest migration being `app_0012`;
  - all preconditions passing;
  - a verified backup and restore drill.

  Otherwise, stop and use an isolated PostgreSQL evaluation database. Either way, there is **one
  authoritative C2 ledger**:
  - its identity (cluster system identifier and database name) is recorded at the first C2a
    preflight;
  - every later C2a and C2b preflight must show the same identity, so changing databases cannot
    reset or circumvent the cumulative US$8 / US$10 position.
- **D2:** create `diski9_research` and `diski9_app` if absent, at the migration gate and before
  migrating.
  - The live evaluation must use `diski9_research`; a superuser fallback is a stop condition.
  - The roles' attributes, memberships, privileges and policies are verified against exact expected
    sets, which were reproduced in a disposable-cluster dry run. No broad grants.
  - If `diski9_app` had to be created now, it would lack the `app_0001`–`0006` `app`-schema grants.
    That does not affect C2a or the C2b judgement path. It is a conditional CP9.6 prerequisite: a
    reviewed, exact grant replay is needed only if the workspace is tested under `diski9_app`.
- **D3:** restore drill approved in principle, before migration.
- **D4:** the scope is one fixtures-and-results request and one standings request, Premier League
  2026. Expected and maximum total: 2. No odds, retries or other competitions.
- **D5:** refresh after the current matchday has demonstrably completed (provisionally 7–8 Dec),
  targeting a 12–13 Dec fixture. Completion and eligibility are confirmed, not assumed.

**Freshness distinction (made explicit).** Three properties:

- underlying football data freshness;
- calculation freshness (no same-competition change after the estimate);
- baseline provenance and validity.

State A establishes only the last two.

- **For C2a:** the manual checks in runbook 2 (steps 10 and 13, immediately before the live run)
  are the control.
- **Mandatory requirement P9-FRESHNESS-RUNTIME** (outstanding; to be resolved before Phase 9
  closure; not implemented now): the production research runtime must not treat valid State A
  provenance as evidence of current underlying data. The future design must account for:
  - completed results, genuine postponements, ongoing matches and missing results;
  - relevant competition coverage and appropriate freshness criteria;
  - an explicitly designed and reviewed user-facing response to stale or incomplete data.

  It must never silently refresh data or initiate API-Football requests.

**European research visibility: correction.** The previous runbook wrongly said European
competitions are switched off for research.

- **The accepted position:** under P8-EURO and CP4C, the Champions League (2) and Europa League (3)
  main stages are research-enabled (`research_enabled=True`), with Weekly Challenge exclusions
  retained.
- **Schedule tools:** they include stored, research-visible European fixtures. The current stores
  hold none, so stored schedule facts omit European matches. This is disclosed: rest days are
  labelled upper bounds from stored fixtures only.
- **Wording follow-up (reported, not changed):** the tools' static note says European competitions
  are not included. That wording predates CP4C and is accurate only while none are stored.
- **Scope:** the Premier League-only refresh remains sufficient for the first State A calibration
  investigation. Any European data refresh would need separate approval.

**Runbook safeguards (documentation only):**

- `pipefail`, with explicit `STEP-OK` / `STEP-FAILED` markers;
- a success marker, from request 1, that request 2 requires;
- an exact-path, resolved-path, symbolic-link, hard-link and inode target guard, which never
  overwrites and covers recovery (13-case offline test);
- a uniquely named restore-drill scratch database, with existence checks, a create-marker guard on
  the drop, and backup checksum verification before any restore;
- explicit verification of new-column values and migration-generated rows, with the table counts
  (`app` 41 → 46, `match_research` 0 → 5) stated identically in the summary and the steps;
- neutral provider-dashboard wording, keeping refusal thresholds, authorisation, reservations and
  billing distinct;
- the C2a runbook updated for the pushed `831afc7`, with the superseded push and bundle options
  removed.

**Fingerprint across executions (gap confirmed; refinement proposed, not implemented).**

- **Today:** `run` compares the provider client's key with a preflight it builds itself during the
  run.
- **The gap:** nothing ties that to the owner-reviewed preflight.
- **Proposed refinements:**
  - **R4:** a required `--expected-credential-fingerprint`, checked before the client is built and
    again before the request (optionally `--expected-baseline-stamp`);
  - **R5:** `--expected-ledger-identity`;
  - **R6:** the preflight fails, rather than reports, when the research role is not
    `diski9_research`.

  Each would come with offline tests. Awaiting owner approval. The runbook recommends no live run
  until R4 is in place.

## 39. Runner bindings, isolated application database and final runbook corrections (P9-CP95C2A-BIND, P9-CP95C2A-ISOLATED-APPDB, P9-CP95C2A-LEDGER)

### 39.1 Runner bindings (owner-approved R4, R5, R6 and the baseline stamp; implementation `89cb7dc`; awaiting acceptance)

`run` is bound to the owner-reviewed preflight. The preflight publishes `values_for_run`; `run`
requires `--expected-credential-fingerprint`, `--expected-ledger-identity` and
`--expected-baseline-stamp`. Missing or malformed values fail closed, before anything is loaded.

| Binding | What it compares | Where |
|---|---|---|
| **R4 credential** | The expected fingerprint against the credential resolved by the in-run preflight, before the provider client is built; against the client's own key, before the investigation; again in a pre-send guard. | `parse_expected`, `compare_with_preflight`, `run_one`, `_PreSendGuard` |
| **R5 ledger** | `pg:<system identifier>/<database>`, read inside the research transaction through the same repository, engine and role that the budget checks, reservation and persistence use. Never inferred from the URL. | `compare_with_preflight`, plus a fresh read immediately before the investigation; before and after recorded in the report |
| **R6 role** | Research transactions must run as `diski9_research`: effective `current_user`, not a superuser or row-level-security bypass, ledger and run privileges, and the owner's row-level-security setting, all verified on an actual transaction. | `_context` always binds `diski9_research`, with no fallback to the connecting owner; the preflight fails and skips ledger reads otherwise; `run_one` re-verifies |
| **Baseline** | The expected canonical stamp against the in-run preflight; a fresh baseline immediately before the investigation (state A, stamp, Goal Model version, parameter hash, kickoff in the future); and the outgoing request's fixture identity and estimated goals. | A change requires a new owner-reviewed preflight. A new baseline is never substituted. |

**Report:** a `bindings` section with every expected and observed value.

**Unchanged:** the methodology, provider settings, budget controls, single-run lock, no-retry
rule and production architecture. No table or migration was added.

**Tests:**

- `tests/test_c2a_runner.py`: 75 tests, 36 of them new. They cover:
  - matching, missing, malformed and mismatched values;
  - a credential change between the separate preflight and run invocations;
  - database switching (same name, another cluster), including mid-run and an unreadable identity;
  - a missing or unusable research role, and the owner or superuser fallback;
  - baseline changes (recalculated stamp, changed parameter hash);
  - the pre-send guard;
  - refusal before any request, with no lock and no ledger row on every failed safeguard;
  - preservation of the existing budget, lock and no-retry tests.
- `tests/backend/test_backend_c2a_bindings.py`: 5 PostgreSQL tests.
  - The effective role on a real transaction is checked.
  - The owner, the web role, a misbound repository and a missing role are each refused.
  - The ledger identity is read from the database and differs for another database.
- A real CLI preflight on a disposable cluster reported `research_database_role: diski9_research`
  and a database-read ledger identity.

**Collection:** 4,546 (4,504 + 36 + 5 + 1 wording test).

### 39.2 Isolated application database (owner decision after G1)

**G1 found** the main checkout on `feature/phase-6c6-operations` at `83ed03d` (newest migration
`app_0009`), with `diski9` at `app_0006`. This fails D1.

**Decision:** an isolated database `diski9_phase9` in the local instance.

- It is restored from a verified `pg_dump` of `diski9`, verified identical before migration, and
  then migrated alone to `app_0014`.
- **Protections:**
  - the original's URL is never exported in Phase 9 terminals;
  - a `0600` connection file outside the worktrees names only `diski9_phase9`;
  - `appdb_guard` (connected database and cluster identifier) precedes every migration command;
  - the original is verified unchanged at every write gate;
  - a guarded drop refuses unless the database is `diski9_phase9` and its ledger is absent or
    empty.
- **Cluster-wide roles:** `NOLOGIN`, granting nothing outside `diski9_phase9`.
- **Supabase Auth:** shared. Account changes diverge between the two databases from the backup
  instant.
- **C2b:** uses the same database and ledger identity, with the R5 and R6 bindings.
- **CP9.6:** develops against `diski9_phase9`. Where `diski9_app` is newly created, an exact grant
  replay is needed before testing under that role.

**Phase 8 compatibility, checked offline:** the Phase 8 code (`801c125`) tolerates `app_0014`.

- `build_app`, `/healthz`, `/readyz`, the home page and application-database reads all succeeded.
- The operator `ops check` reports `CRITICAL migration_head`.
- This does not apply to the owner's older checkout, which is why the copy is isolated.

### 39.3 Authoritative ledger policy (P9-CP95C2A-LEDGER)

- `diski9_phase9`'s `match_research.usage_ledger` is the one authoritative C2 ledger for C2a and
  C2b. Its identity is recorded at G4 and enforced by R5.
- Restoring, resetting, replacing or switching it during C2 requires separate owner approval
  **and** reconciliation of all previous C2 spending.
- **Accepted limitation:** a cluster identifier and database name cannot detect every same-name
  restore or replacement.
- **Starting position:** no C2 spending has occurred, so it starts at US$0.00 with nothing to
  reconcile.

### 39.4 Runbook corrections

**Football runbook:**

- Recovery runs the guard before any filesystem change. `retire` renames, with no `chmod`, so a
  link to the original can never alter it.
- The pristine and post-refresh backups are checksum-verified (and integrity-checked) before
  restoring.
- `pre_run_check.py` evaluates the complete stored fixture set of both selected teams, untruncated,
  and exits 0, 3 or 1. `verify_eval.py` no longer truncates its list.
- `allowance.py` claims each API-Football slot exclusively before its command and never releases
  it. Failed, interrupted or uncertain attempts count, and there is no reset.

**Application database runbook:** `rolinherit = t` is stated as the expected PostgreSQL default.

**Scheduling-tool note:** it now describes stored research-visible coverage, including accepted
European main stages, and the limits of incomplete coverage (wording only, with a targeted test).

**C2a runbook:** the final run arguments and expected outputs.

## 40. Formal acceptance of the bindings and the isolated database approach (P9-CP95C2A-BIND-ACCEPT, P9-CP95C2A-ISOLATED-APPDB-APPROVED)

### 40.1 Acceptance (owner, 6 Dec 2026)

**Accepted:** the R4, R5, R6 and expected-baseline bindings at `89cb7dc`, together with:

- the scheduling-tool wording correction;
- the football recovery safeguards;
- the complete selected-team freshness check;
- the administrative API-Football allowance guard.

**Evidence:**

- 75 C2a runner tests passed;
- 5 real PostgreSQL binding tests passed;
- 1,167 related offline tests passed;
- a real CLI preflight on a disposable PostgreSQL cluster succeeded (`diski9_research`, with the
  ledger identity read from the database);
- expected integrated collection 4,546. **The integrated suite has not been run.**

**Accepted limitations (retained):**

- The credential fingerprint shows consistency, not the OpenAI project identity.
- A cluster identifier and database name cannot detect every same-name restore or replacement.
- The administrative controls are local execution controls (shell and filesystem), not a
  service-side enforcement.
- Baseline validity (provenance and calculation freshness) is not underlying data freshness.
  P9-FRESHNESS-RUNTIME remains a mandatory requirement before Phase 9 closure.

### 40.2 Isolated application database: approved in principle

- **The database:** `diski9_phase9`, in the existing local instance, is the authoritative C2a and
  C2b research ledger and the intended local Phase 9 development database.
- **Preserved:** the original checkout and `diski9` stay unchanged.
- **Acknowledged:** shared Supabase Auth, cluster-wide roles and divergence of the two databases.
- **Execution:** stays separately gated (G2 onward). G1-R (read-only) is authorised.

### 40.3 Baseline binding semantics (clarification; no code change)

**The stamp:** `version|fixture|home|away`, with goals to two decimals (plus the `research.stamp/2`
marker where applicable).

**What the binding guarantees:** exact **numerical baseline consistency** with the reviewed
preflight:

- fixture identity;
- Goal Model version;
- rounded estimated goals;
- State A.

These are checked at the in-run preflight, on a fresh read immediately before the investigation,
and on the outgoing request. Within the run, the parameter hash is also compared, between the
in-run preflight and the fresh read.

**What it does not guarantee: forecast-record identity.**

- A recalculation with identical rounded goals and the same model version produces the same
  stamp, and passes.
- The parameter hash is not compared with the **reviewed** preflight.
- **Earlier wording corrected:** the previous claim in the C2a runbook ("if the baseline was
  recalculated… the run refuses") overstated the guarantee.

**C2a coverage, procedural:**

- the sealed store's whole-file checksum is required unchanged in the same session as the preflight
  and run (runbook 2, step 13);
- the run report records the in-run fixture facts, including the parameter hash, for comparison
  with the saved reviewed preflight.

**Implementation gap, reported separately (not expanded automatically):** binding the parameter
hash, or the cached baseline row's identity (for example its calculation time and inputs hash), to
the reviewed preflight would make forecast-record identity a runner guarantee. It is for owner
decision.

### 40.4 Final runbook corrections

**Application database runbook:**

- The cluster identifier is assigned, validated (non-empty, digits) and only then exported and
  recorded; it is re-validated against the live cluster when reloaded.
- Creating `diski9_phase9` writes a record of the cluster identifier, the new database's oid and
  `$TS`.
- The restore runs only into that exact database, on that cluster, for that `$TS`, while it is
  empty and not yet restored, after checksum verification.
- The guarded drop requires:
  - the recorded cluster and oid;
  - an empty ledger;
  - a typed approval naming that creation's timestamp.

  It retires (never deletes) the records.
- The worktree is checked for an unexpected `.env` (not printed, not changed; stop if present).
- **Tested on a disposable cluster: 12 cases.**
  - Creation, refusal of a second creation, restore, refusal of a second restore.
  - The drop refused without approval, with another preparation's approval and on a wrong cluster,
    and succeeded with the correct approval.
  - A same-named database without a record, or with a stale record (different oid), is neither
    restored into nor dropped.
  - An empty identifier capture is refused.

**Football runbook:**

- A manual comparison with the official Premier League results and fixture list is mandatory
  immediately before the run. Absent fixtures cannot appear in a list of unresolved stored ones.
- `pre_run_check.py` prints each team's latest stored result with its score.
- The European wording entry now reflects the implemented correction.

**C2a runbook:** the repository position and acceptance status after the push, and the exact
baseline semantics.

## 41. G1-R acceptance and G2 runbook corrections (P9-CP95C2A-G1R-ACCEPT, P9-CP95C2A-G2-REFINE)

### 41.1 G1-R formally accepted and closed (owner, 6 Dec 2026)

**Executed by the owner on the Mac** (worktree `831afc7`, clean), with ChatGPT's guidance. The
owner's report:

- **Environment:** Python 3.12.16, SQLAlchemy 2.1.8, Psycopg 3.3.9, OpenAI SDK 3.62.2; no `.env` in
  the Phase 9 worktree.
- **Cluster:** container `diski9-postgres-1` healthy on `127.0.0.1:5432`. Six databases; no
  `diski9_phase9`.
- **Original database:**
  - `diski9` at `app_0006`, with no sessions and no application processes;
  - every migration precondition zero or satisfied;
  - weekend schedule v1 closed and v2 the only open schedule, contiguous;
  - only `plpgsql` installed.
- **Roles:** `diski9_app` present with the expected attributes and grants on 41 tables;
  `diski9_research` absent; no `match_research` privileges or policies.
- **Accounts:** three active accounts. The owner holds the three Lucy entitlements exclusively, and
  there are three identity links.
- **Snapshot:** 41 application tables, with counts and checksums retained on the Mac.

**Confirmed implications:**

- the original `diski9` stays at `app_0006`;
- all prerequisites passed;
- all 41 application tables were captured;
- nine `celebration_acks` rows are expected;
- `diski9_app` and its historical grants are present;
- only `diski9_research` should need creation at G3;
- the conditional historical grant replay for CP9.6 is not expected to be necessary;
- G5 is expected to be unnecessary, subject to the identity and entitlement checks at G2 and G4.

**G1-R acceptance does not authorise G2.**

### 41.2 G2 runbook corrections (owner-requested A to F, local commit, not pushed)

**A. Worktree synchronisation.** The owner types the full approved commit identifier. The sync
refuses unless all of these hold:

- the branch is `feature/phase-9-lucy`;
- the tree is clean, including untracked files;
- the identifier is well formed;
- the fetched remote head is exactly that commit;
- it fast-forwards the current head.

An unexpected remote commit is refused even when it would fast-forward.

**B. Dependencies.**

- `uv sync --extra server --extra lucy --frozen`, the configuration verified earlier. A plain
  `uv sync --frozen` would have removed the extras, including the OpenAI SDK in `lucy`.
- A `LOCK-UNCHANGED` check against `831afc7`.
- A version check covering all four packages.

**C. Backup protection.**

- All four output paths (dump, globals, checksum list, table of contents) must be absent, including
  as symlinks.
- Existing or partial files are never overwritten or deleted.
- The checksum and table-of-contents steps refuse explicitly.

**D. Post-backup verification.** `SOURCE-UNCHANGED-AFTER-BACKUP` prints only when the session count
is exactly zero and the comparison matches. The pre-execution idle check tests its values too
(`SOURCE-IDLE`).

**E. Wording.** The verified scope is now stated precisely:

- **Compared:** application table row counts and content checksums over the snapshot's columns.
- **Not compared:** sequences, indexes, functions, triggers, policies, grants and database
  settings. Grants and roles are verified in G4.

**F. macOS zsh compatibility. Material defect found and corrected:**

- **The defect:**
  - Interactive zsh treats `!` followed by a character as history expansion.
  - The patterns `*[!0-9]*` (G1-R cluster identifier capture and reload, and G2 creation) made zsh
    reject the whole line with `event not found` without running it. This fails safe: nothing runs.
  - It was reproduced here in an interactive zsh 5.9.
  - The owner's G1-R report shows the identifier was captured, so how that line was entered on the
    Mac is for the owner to confirm. No value is affected.
- **The fix:**
  - All three patterns now use `*[^0-9]*`, which behaves identically in zsh and bash.
  - A scan of every command line in the three runbooks, heredocs included, found no other affected
    `!`.

**Evidence (Linux, not the Mac):** the whole G1-R-to-step-7 path was run in an **interactive zsh 5.9
on Linux** against a disposable PostgreSQL 16 cluster, with Docker simulated by a shell function and
a local Git origin.

- **Sync:**
  - the approved head passes;
  - five refusal cases are refused: malformed id, wrong branch, untracked file, unexpected remote
    commit, diverged history.
- **Backup protection:** three refusal cases are refused, with the partial file preserved: a
  symlink at the globals path, an existing partial dump only, a live session.
- **Post-backup:** a live session prints `sessions=1` and no success marker.
- **Full path:** backup, creation, restore, `COPY-IDENTICAL`, `ORIGINAL-UNCHANGED`.
- **Zero** `event not found`, `command not found` or parse errors.
- **Not covered:** this is not a macOS run. BSD userland differences (for example `wc` padding,
  handled with `tr -d ' '`) are addressed by construction, not by execution on the Mac.

**Unchanged:**

- the six SQL helper files, which are reused with their hashes verified in step 4a;
- every source and target safeguard;
- the creation and restore records;
- the recovery restrictions and stop conditions.

## 42. Binding the run to the exact reviewed forecast record (P9-CP95C2A-BASELINE-RECORD)

**Owner decision (6 Dec 2026):** before the first live investigation, bind Lucy's run to the exact
forecast reviewed in preflight, not merely to a forecast with the same rounded goals. This closes
the gap reported in §40.3.

- **Scope:** forecast provenance only. No change to the Goal Model, the methodology or the
  qualitative framework.
- **Implemented:** `18818f8` (local, not pushed), awaiting owner review.
- **Requirements met:** no migration and no new dependency.

### 42.1 The metadata used, and why

**The record.** The State A baseline is read from the football store's `screener_results` row:
`research_input.cached_payload`, the active `overall` row of the current engine version.

- **Append-only by construction (`screener.cache.refresh`):**
  - a changed result supersedes the active row and inserts a new one;
  - identical content only moves `verified_at`;
  - rows are never deleted.
- **So the row id names one immutable calculation.** The application never updates its content.

**Considered and not used:** the insert-only `forecast_snapshots` table (Engine 3.0, trigger
protected). It records the official pre-kickoff forecast for monitoring and is written only when a
forecast changes. The research baseline does not read it, so it does not identify the baseline
Lucy actually receives.

| Owner-requested item | Bound through | Why |
|---|---|---|
| Fixture identity | `fixture_id` in the material, the content's own fixture id checked | the record must belong to the reviewed fixture |
| Goal Model version | `goal_model_version` (content), must be current | provenance (P9-CP95-GMV-PROVENANCE) |
| Estimated goals at stored precision | the stored floats (exact shortest representation) | separates forecasts that round to the same goals |
| Model parameter hash | `params_hash` (content), must equal the current parameters | provenance |
| Immutable record identifier | the row id, with basis and engine version | a recalculation with identical content is still a different record |
| Content hash | the stored `inputs_hash`, verified against the hash inside the content **and** a recomputation (`screener.engine.inputs_hash`) | the existing verified content hash; it covers all content except the request and cutoff times |
| Generation time and data cutoff | `calculated_at`, `as_of` and `cutoff`, checked against the content's own times | not covered by the content hash, so bound explicitly |

**Avoiding redundancy:** probabilities and the rest of the content are protected by the verified
content hash and are not repeated in the material.

**Deliberately excluded:** `verified_at`, because a re-verification of identical content is not a
new forecast.

### 42.2 Fingerprint and verification

- **Format:** `c2a.baseline-binding/1`. The fingerprint is `bfp1:` plus the SHA-256 of the
  canonical JSON (sorted keys, compact) of the material in §42.1 plus the research stamp.
- **Strict parsing:** `--expected-baseline-fingerprint` is required; a trailing newline is refused.
- **`forecast_record()` fails closed on:**
  - other than exactly one active record;
  - an unreadable or malformed content;
  - a malformed stored hash;
  - a mismatch between the stored, embedded and recomputed hashes;
  - another fixture;
  - missing, naive or inconsistent times;
  - missing or non-current provenance;
  - an incomplete estimate.
- **`bind_baseline()`** additionally requires the research baseline to derive from the record:
  - the same version and parameter hash;
  - two-place goals rounded from the stored values exactly as `Baseline.from_starting_point`;
  - the same probabilities;
  - the same information cutoff.
- **Exposed in the preflight:**
  - `forecast_record`, the human-readable material;
  - `baseline_fingerprint`;
  - `baseline_binding_problem`;
  - a readiness check;
  - the fourth value in `values_for_run`.

### 42.3 The three enforcement points (all before any provider request)

1. **In-run preflight:** its fingerprint must equal the expected value, along with the stamp.
2. **Immediately before the investigation:** a fresh, re-verified read must produce the expected
   fingerprint, along with the existing stamp, parameter-hash, version and kickoff checks.
3. **Pre-send guard:** wrapped around the provider for the single run.
   - It re-reads and re-verifies the record and requires the expected fingerprint.
   - It checks the baseline **actually in the outgoing request** against that record:
     - two-place goals;
     - probabilities in the research input's canonical form (`sealing.plain`, 12 places) of the
       stored values;
     - the information cutoff;
     - the request's own input fingerprint, recomputed.
   - So it never merely compares two copies of an expected value.

- **Reported:** the run report records the fingerprint at every point and after the run, plus the
  forecast record and the sealed parameter hash.
- **Never done:** recalculating, refreshing, substituting or rebasing a forecast.

**A pre-send refusal:**

- happens after the reservation and run record;
- releases the reservation unsent (US$0, `not_sent`);
- leaves a failed sealed record;
- consumes the single-run lock.

**Unchanged:** the stamp checks, the sealed store checksum, the freshness checks, R4, R5, R6, the
budget controls, accounting, the lock and the no-retry policy.

### 42.4 Evidence (offline)

- **New tests:** 41 in `tests/test_c2a_baseline_binding.py`, each on its own copy of the
  synthetic store, changed the way the cache does or tampered with directly. Plus 10
  malformed-fingerprint cases in `tests/test_c2a_runner.py`.
- **They cover:**
  - the exact approved forecast passing every point;
  - a different record with identical content and goals;
  - stored-precision goals that round the same;
  - content changed in place, with a recomputed hash;
  - a different parameter hash;
  - changed content without a rehash;
  - another fixture, inconsistent times, missing provenance and malformed goals;
  - a baseline not derived from the record;
  - a missing record and an unreadable store;
  - a wrong expected fingerprint;
  - a change after the in-run preflight;
  - a change between the point-2 check and sending;
  - an altered request baseline (probabilities, cutoff, missing probabilities, goal form);
  - a wrong request input fingerprint;
  - the guard without a store.
  - Every binding failure makes no provider request.
- **Mutations:** 16 of 16 code mutations killed. These removed each enforcement point, each guard
  comparison, the hash recomputation, the record id, the stored precision, the fixture check, the
  time check, the derivation check, the parse validation and the preflight check.
- **Regression:** 1,197 related offline tests pass, including the existing credential, ledger,
  role, budget, lock and accounting tests. Lint is clean.
- **Expected integrated collection:** 4,597 (was 4,546). It has not been run.

### 42.5 Remaining limitations

- **The record is verified inside the football store,** not attested outside it.
  - A consistent rewrite of a row's content and stored hash changes the fingerprint, so it is
    refused.
  - The sealed whole-store checksum stays the procedural control.
- **State A only:** C2a uses State A.
- **Not data freshness:** the binding does not establish data freshness (P9-FRESHNESS-DISTINCTION).
  The manual official comparison still applies.
- **Records written before this change** need no migration. The fingerprint is computed from
  existing columns.

## 43. Formal acceptance of the forecast-record binding and the G2 runbook (P9-CP95C2A-BASELINE-RECORD-ACCEPT, P9-CP95C2A-G2-ACCEPT)

### 43.1 Forecast-record binding: accepted (owner, 6 Dec 2026)

**Accepted:** the implementation at `18818f8`, with its documentation (§42) and test evidence.

**Agreed elements:**

- binding the actual `screener_results` record behind the research baseline;
- the versioned `c2a.baseline-binding/1` fingerprint;
- the record identity, stored-precision goals, model version, parameter hash, content hash and the
  relevant timestamps in the material, with `verified_at` excluded;
- verification of the actual outgoing baseline and the request's input fingerprint;
- enforcement at all three points;
- refusal before any provider request on changed, missing or inconsistent provenance;
- a new reviewed preflight and explicit owner approval when a forecast legitimately changes.

**Accepted limitations:**

- the record is verified within the football store, not externally attested;
- the binding covers State A only;
- forecast provenance does not establish underlying data freshness;
- a pre-send refusal releases the reservation unsent but leaves a failed sealed record and consumes
  the single-run lock.

**Still mandatory:** the sealed-store checksum and the manual comparison with official results and
the fixture list.

**Evidence recorded:**

- 41 new binding tests and 10 malformed-fingerprint cases;
- 16 of 16 mutations detected;
- 1,197 related offline tests passing; lint clean;
- 4,597 integrated tests collected, **not executed**;
- no database migration and no additional dependency.

**This closes the planned baseline-binding development work before C2a.** The scope is not
expanded unless a material defect is found.

### 43.2 G2 runbook: accepted (owner, 6 Dec 2026)

- **Accepted:** the revised G2 runbook and corrections A to F.
- **Evidence:** the interactive zsh 5.9 disposable-cluster evidence, recognised as Linux with
  simulated Docker, not execution on the Mac.
- **The G1-R cluster identifier:**
  - The owner ran G1-R incrementally with commands from ChatGPT, not the runbook pasted verbatim.
  - The recorded identifier is `7709758415108948006`.
  - Which expression or setting avoided the history-expansion issue cannot be confirmed, so step
    4a verifies the recorded identifier independently against the live cluster.
- **SQL helper files:** some may have been entered with formatting differences. If a hash differs:
  stop and report the difference. Never rewrite the file, change the expected hash or accept
  functional equivalence; the differences are reviewed first. Runbook 1, step 4a says so.

### 43.3 Approvals kept separate

| Approval | Status |
|---|---|
| Implementation acceptance (bindings R4 to R6, stamp, forecast record) | **Accepted** |
| G2 runbook acceptance | **Accepted** |
| Repository push of `676ad8c`, `18818f8`, `96922e8`, `e5871e9` and this acceptance commit | **Authorised** (fast-forward only) |
| G2 execution | **Not authorised**; separate owner approval |
| G3 to G5, football preparation F1 to F5 | Not authorised |
| The C2a preflight on real data and the single live investigation | Not authorised; separate approvals |

The owner's Mac stays at `831afc7` until G2 is authorised. Step 4a then syncs it only to the exact
approved remote head.

## 44. G2 SQL helper exception (P9-CP95C2A-G2-SQL-EXCEPTION)

### 44.1 What happened

- **G2 began on the Mac:** synced to `7a08801150e5d74c916698ace89f1e36b51126c8` (`SYNC-OK`), lock
  unchanged, dependencies and versions confirmed, the cluster identifier `7709758415108948006`
  verified against the record and the live cluster.
- **It stopped at step 4a,** as designed, because the SQL helper hashes did not match.
- **The cause:** during the incremental G1-R execution, four helpers were entered with formatting
  and `\echo` heading differences, and `new_values.sql` and `post.sql` (not needed by G1-R) were not
  created.
- **Nothing was changed.** No file or expected hash was altered, and no backup, database or
  provider action took place.

### 44.2 Evidence (owner-executed on the Mac, independently assessed)

| Check | Result |
|---|---|
| V1 | Worktree at the approved commit, clean |
| V2 | The runbook extractor reproduced all six original hashes, so the comparison reference is exact |
| V3 | Unified diffs of the four files against the runbook (reviewed by ChatGPT; not received by Claude) |
| V4 | `HEADINGS-MATCH` for `original_identity.txt`, `original_preconditions.txt` and `roles.txt`: the reports were produced by the current scripts |
| V5 | Each script was last modified before its report (6 to 12 seconds); all files `0600` |
| V6 | Token comparison, excluding `\echo` lines and comments, with string literals exact: **all four SQL-TOKENS-IDENTICAL** (231, 178, 337, 264 tokens; 1,010 in total) |

**Independent corroboration of V6.**

- The token counts match the committed runbook's reference exactly (231, 178, 337, 264), as do
  the heading counts (0, 4, 8, 6).
- Every "runbook" heading V6 printed is verbatim the reference heading at that position.
- So the comparison ran against the true reference, although the helper was reformatted on the
  Mac with added failure handling.

**V4 and V5 are supporting evidence of provenance, not conclusive cryptographic proof.** The source
content is still rechecked against the G1-R snapshot before any backup (step 4a,
`SOURCE-UNCHANGED-SINCE-G1R`).

### 44.3 The seven heading differences (labels only; no SQL difference)

| File | # | Runbook | Mac |
|---|---|---|---|
| `identity.sql` | 4 | `== Supabase identity links (count only; ids are not printed)` | `== Supabase identity links` |
| `preconditions.sql` | 5 | `== app_0009 needs exactly one open weekend row: v2, broad60-432-v1, settle/v1, points-150-75-v2` | `== app_0009 schedule prerequisites` |
| `preconditions.sql` | 8 | `== accounts that app_0011 will baseline (non-deleted users)` | `== accounts that app_0011 will baseline` |
| `roles.sql` | 1 | `== runtime roles: attributes (expected: canlogin, super, createrole, createdb, bypassrls, replication all f; rolinherit t is the PostgreSQL default and expected)` | `== runtime roles: attributes` |
| `roles.sql` | 2 | `== memberships of the runtime roles (expected: none)` | `== memberships of the runtime roles` |
| `roles.sql` | 3 | `== table privileges of the runtime roles in match_research` | `== table privileges in match_research` |
| `roles.sql` | 5 | `== app-schema tables with grants, per runtime role (diski9_research expected 0 / absent)` | `== app-schema tables with grants per runtime role` |

**Classification:** every difference is non-substantive for the queries. The headings are printed
into the reports, and the effects follow from that:

- **`identity.sql`:** consistent, because every later identity comparison (G2 step 7, G4) uses the
  same file.
- **`preconditions.sql` and `roles.sql`:** their reports are read, not compared by `diff`.
- **The `counts_checksums.sql` exclusion list** (nine pairs) and its checksum expression are
  token-identical.

**The runbook's expectations remain authoritative** where a shortened heading omits them:

- the role attributes (all `f`, `rolinherit t`);
- no memberships;
- `diski9_research` with 0 or no app-schema grants;
- the single open weekend v2 row;
- the non-deleted-user count;
- that identity links are counted without ids.

### 44.4 Resolution (approved)

- **Keep untouched:** the four Mac scripts and all G1-R evidence. Replacing `identity.sql` would
  make the identity comparisons fail falsely.
- **Recorded:** the four Mac hashes as the approved exception. The six original runbook hashes are
  kept as the historical reference.
- **The two missing helpers** are created from the runbook's own text by a guarded extractor that
  refuses existing files and symlinks. They keep their original approved hashes:
  - `new_values.sql` `efa52286d15da9f6674bec2b3606503f6cf3b3e71d5d3c8a454502ec94ede72a`;
  - `post.sql` `a2ab8f12abdc88445660817294879951697607e37922f7b6ea0b0a6821fc8453`.
  - It was checked that extraction from the revised runbook still yields all six original hashes.
- **Step 4a** verifies all six files against the manifest automatically (`shasum -c`), then
  continues unchanged.

| File | Approved SHA-256 | Basis |
|---|---|---|
| `counts_checksums.sql` | `6277e8faeec21885d1e768b2edc0bd337237cef3702e8c9b03ee04988604ac59` | exception |
| `identity.sql` | `e090857e1d7962711f4c92598023ba016a5fd179a25914fa1ab8d15977f73a42` | exception |
| `new_values.sql` | `efa52286d15da9f6674bec2b3606503f6cf3b3e71d5d3c8a454502ec94ede72a` | runbook (original) |
| `post.sql` | `a2ab8f12abdc88445660817294879951697607e37922f7b6ea0b0a6821fc8453` | runbook (original) |
| `preconditions.sql` | `205a2b0f67075d7134e43741e52e645051d75679e825fa3e081bbdb806c9b517` | exception |
| `roles.sql` | `828c544410d2b4616eb118a7aaace9d55308cf55840a5d0c94484b91fd919dba` | exception |

**Unchanged:**

- every migration, security, integrity and acceptance expectation;
- every source and target safeguard;
- the creation and restore records;
- the recovery restrictions and stop conditions.

**Status:**

- the documentation is committed locally;
- push approval is separate;
- G2 resumes only after this revision is pushed and the Mac fast-forwards from `7a08801…` to it.

## 45. G2 executed and formally accepted (P9-CP95C2A-G2-EXEC-ACCEPT)

**Owner, 6 Dec 2026.** G2 was executed on the Mac with ChatGPT's guidance. All 13 checkpoints
passed. Accepted, subject to the verification scope and limitations below.

**Repository and environment:**

- `feature/phase-9-lucy` at `cd107bbe40c802441c6bd6c4a00ab098683806b6`, clean;
- lock and project file unchanged since `831afc7`;
- frozen sync with 65 packages checked;
- Python 3.12.16, SQLAlchemy 2.1.8, Psycopg 3.3.9, OpenAI SDK 3.62.2;
- no `.env` in the worktree.

**SQL helper exception closed:**

- the four G1-R helpers and reports were preserved;
- `new_values.sql` and `post.sql` were created with the runbook extractor;
- all six manifest checks `OK`, `MANIFEST-OK`.

**Source and backup:**

- **Source:** cluster `7709758415108948006`, `diski9` at `app_0006`, zero sessions and processes,
  default database access with no database settings, 298 GiB free, `SOURCE-UNCHANGED-SINCE-G1R`.
- **Backup timestamp:** `20261206T121300Z`, in `~/Diski9-Phase9-eval/appdb/backups`:
  - `diski9-app_0006-20261206T121300Z.dump`,
    `efa77335a6c4a5de73dfd594673426a31f255b2f11ae77c766444fc1d0950741`;
  - `globals-20261206T121300Z.sql`,
    `e416f52de886861349ec4db7d71e270b85abae60b885b7b4d1c8fc6fcd871805` (no role passwords).
- **Archive checks:** both files `0400`, archive signature `PGDMP`, 41 application table data
  entries. Checksums revalidated before creation and before restore.
- **After the backup:** `SOURCE-UNCHANGED-AFTER-BACKUP`.

**Isolated database:**

- `diski9_phase9` on cluster `7709758415108948006`, **oid `24192`**;
- creation and restore records written; `RESTORE-OK`; the globals backup was not restored;
- `COPY-IDENTICAL`, `app_0006`, `IDENTITY-IDENTICAL`, the original still at `app_0006`,
  `ORIGINAL-UNCHANGED`.

**Connection:**

- `~/.config/diski9/phase9-appdb.env`, outside the repository, `0600`, loaded, nothing printed;
- `APPDB TARGET OK: diski9_phase9 7709758415108948006`;
- `current app_0006; head app_0014`.

**Additional safeguards added during execution** (ChatGPT, all passed; additive, no deviation from
the runbook's requirements):

- cluster identity revalidated immediately before the backup;
- extra creation and restore record and symlink checks;
- an explicit comparison with oid `24192` before the restore;
- configuration creation, permission check and loading separated.

No recovery operation was needed.

**Verification scope and limitations (retained):**

- **What was compared:** the 41 application tables' row counts and content checksums (nine
  exclusions). This is not exhaustive PostgreSQL object equivalence.
- **The connection guard** checks the database name and cluster identifier, not the oid. The G3
  runbook adds an identity guard that also checks the oid, through the application connection and
  the catalogue (§46).

G2 acceptance does not authorise G3.

## 46. G3 execution plan (prepared for owner review; execution not authorised)

The G3 section of runbook 1 (steps 8b to 11) is revised. Proposed refinements to the accepted
runbook, for owner approval:

1. **Identity guard with the oid** (`appdb_identity`), through the application connection itself
   and the catalogue. It requires all of these to agree with the G2 creation and restore records and
   the oid the owner types from the accepted G2 report (`24192`):
   - the database name;
   - the cluster identifier;
   - the oid.

   The records must be regular files, not symlinks. The guard runs before the role creation and
   before each migration stage, alongside `appdb_guard`.
2. **Pre-execution checks:**
   - `ORIGINAL-UNCHANGED`;
   - `COPY-UNCHANGED-SINCE-G2`;
   - `TARGETS-IDLE` (no other session on either database, no application process);
   - a G3 timestamp created once.
3. **Role creation limited to `diski9_research`,** with every attribute explicit, and refused
   unless `diski9_app` exists and `diski9_research` does not.
   - **Deviation:** this replaces the earlier `DO` block, which also covered `diski9_app`. The
     result for the missing role is the same, and no statement names `diski9_app`.
4. **The cluster-wide effect is bounded and checked:**
   - all cluster roles are snapshotted before and after, and the difference must be exactly
     `> diski9_research|f|f|f|f|f|f|t` (`ROLE-CHANGE-EXACT`);
   - the role must have zero privileges and memberships in `diski9` and `diski9_phase9` before the
     migration.
5. **Stage 2 refuses unless `diski9_research` exists.** Reason: `app_0013` and `app_0014` grant and
   create policies only for roles that exist at that moment (`IF EXISTS … pg_roles`). Without the
   role, its grants and policies would be skipped silently.
   - After stage 2, a quick check (`6|3|5`) confirms the conditional grants and policies took
     effect.
   - Full verification remains G4.
6. **Stage 1 is classified mechanically** (`STAGE1-CHANGES-AS-EXPECTED`). Expected:
   - exactly `championship_freezes` (empty) removed;
   - the six named tables added, with `celebration_acks` = 9 and the others 0;
   - only `round_schedules` changed (2 → 3 rows);
   - 39 tables unchanged;
   - the footer 41 → 46.
7. **No overwrites:** every log, snapshot and report path refuses an existing file or symlink.
   Stage logs use the G3 timestamp. `stage1_counts_checksums.tsv` keeps the name G4 expects.
8. **The original is verified unchanged** before the role, after stage 1 and after stage 2.

**Expected effects inside `diski9_phase9` only:**

- the `btree_gist` extension (`app_0008`);
- the `match_research` schema, its five tables, functions, grants and policies (`app_0013`,
  `app_0014`).

Each revision runs in its own transaction (`transaction_per_migration`).

**Evidence (Linux, not the Mac).** Every G3 block, extracted verbatim from the runbook, was run in an
interactive zsh 5.9. The setting was a disposable PostgreSQL 16 cluster whose `diski9` was migrated
by the application to `app_0006`, with three users, weekend v1 closed and v2 open, restored into
`diski9_phase9` with G2-format records.

- **Main path:**
  - identity OK;
  - `ORIGINAL-UNCHANGED`, `COPY-UNCHANGED-SINCE-G2`, `TARGETS-IDLE`;
  - `ROLE-CHANGE-EXACT`, with zero privileges in both databases;
  - stage 1 to `app_0012`: `unchanged tables: 39`, `STAGE1-CHANGES-AS-EXPECTED`, and new values all
    as labelled (9/9/9; app 46);
  - stage 2 to `app_0014`: `6|3|5`, `ORIGINAL-UNCHANGED`;
  - G4's stage-2 comparison: `APP-SCHEMA-UNCHANGED-BY-STAGE-2`;
  - extensions `btree_gist` and `plpgsql`.
- **Refusals:**
  - a wrong typed oid;
  - a second role creation;
  - stage 2 without `diski9_research` (refused before any migration);
  - an existing stage log.
- **Zero shell errors.**
- **The real data differs** (more rows and content). The classifier's expectations come from the
  migration code and the accepted G1-R facts. Any other difference stops G3.

**Unchanged:**

- the migration, security and acceptance expectations;
- recovery R1 to R3. R1 does not remove the cluster role; it would then hold no privileges
  anywhere.
- G4 and G5 remain separately gated.

## 47. G3 plan refinements after independent review (P9-CP95C2A-G3-REFINE)

The owner and ChatGPT reviewed the G3 plan (§46). The architecture, OID-bound identity guard,
role strategy, staged migrations and expected changes were accepted in principle, together with the
conditional-grants safeguard. Targeted refinements, in runbook 1, steps 8b–11 and R4:

**A. Integrity and setup:**

- step 8c revalidates the **exact approved G2 manifest** (six hashes, `shasum -c`) and stops on any
  mismatch or missing file, with nothing created or rewritten;
- step 8b repeats step 4a's dependency checks (`LOCK-UNCHANGED`, the frozen sync with the `server`
  and `lucy` extras, the four versions);
- step 8b checks the connection file is a regular file of mode `0600` (`CONNECTION-FILE-OK`).

**B. Symmetrical migration guards.** Each stage block runs, in order:

1. the session check;
2. `appdb_identity` (`diski9_phase9`, cluster `7709758415108948006`, oid `24192`);
3. `appdb_guard`;
4. `roles_ok`;
5. its exact starting revision (stage 1 `current app_0006; head app_0014`, stage 2
   `current app_0012; head app_0014`).

`roles_ok` requires both runtime roles to have exactly the seven selected attributes (all off
except inherit) and no memberships in either direction. It is applied before both stages.

- **Ordering defect found and fixed during validation.** With the session check after the block's
  own probes, a just-closed probe connection could still be listed in `pg_stat_activity`, and stage
  1 refused spuriously once. The session check now runs first.

**C. Precision:**

- **Wording:** the zero-privileges check proves no **explicit table privileges**
  (`information_schema.role_table_grants`) and no memberships in either direction. It is not an
  exhaustive privilege audit; G4 verifies the post-migration privileges and policies.
- **Membership direction:** the membership query joins on `oid IN (member, roleid)`, so it covers
  both directions.
- **The role-snapshot comparison** captures `diff`'s status explicitly and distinguishes:
  - no change: `STOP`;
  - a difference: evaluated, `ROLE-CHANGE-EXACT` or `STOP`;
  - a comparison error: `STOP` with the status.

  The diff is kept as evidence, and existing evidence paths are refused.
- **Corrected statement:** no G3 *role-management* statement modifies `diski9_app`; read-only checks
  reference it.
- **Snapshot scope:** the snapshot covers role names and seven selected attributes, not every role
  property.

**D. Recovery (R4, stop and review).** After `diski9_research` exists, a repeat of G3 is refused by
design: the role exists, the evidence files exist, a recreated database would have a new oid, and
the connection file exists.

- **No automatic action:** no retry, downgrade, database or role drop, or role change.
- **Preserved:** all evidence is kept.
- **Reported:** the state is reported read-only.
- **Recovery needs a separate owner-approved revised plan,** which:
  - keeps the identity and ledger safeguards unweakened;
  - presents any new database identity for explicit approval;
  - never reuses a role merely because its name matches;
  - writes new evidence under new names;
  - leaves `diski9` unchanged.
- **R2:** after G3 starts, R2 defers to R4.

**E. Validation (interactive zsh 5.9, Linux; disposable PostgreSQL 16; not a Mac run).** The fixture
was rebuilt (`diski9` migrated by the application to `app_0006`, three users, restored into
`diski9_phase9` with G2-format records). Every modified block was extracted verbatim. In the test
only, the four exception hashes were substituted with the fixture's runbook-text hashes, because
the fixture cannot hold the Mac files.

- **Normal path:**
  - `CONNECTION-FILE-OK`, `MANIFEST-OK`, identity and guard OK;
  - `ORIGINAL-UNCHANGED`, `COPY-UNCHANGED-SINCE-G2`, `TARGETS-IDLE`;
  - `ROLE-CHANGE-EXACT`, privileges `0`/`0`;
  - `ROLES OK: diski9_app:0000001,diski9_research:0000001|0`;
  - stage 1 `STEP-OK`, `unchanged tables: 39`, `STAGE1-CHANGES-AS-EXPECTED`;
  - stage 2 `STEP-OK`, `6|3|5`;
  - `ORIGINAL-UNCHANGED` after each stage.
- **Refusals, each with no side effect** (no stage log was left by any refused stage):
  - connection file mode `0644`;
  - manifest hash mismatch;
  - manifest missing file;
  - identical role snapshots;
  - existing snapshot or diff files;
  - a `diff` error (status 2, simulated);
  - `roles_ok` before the role exists;
  - stage 1 with the research role given LOGIN;
  - stage 1 with the research role a member of `diski9_app`;
  - stage 1 with `diski9_app` a member of the research role;
  - stage 1 from a wrong starting revision (`app_0005`);
  - stage 1 repeated (log exists);
  - stage 2 with the research role given LOGIN.
- **Zero shell errors,** and no `!` history-expansion hazards in any block.

**Remaining limitations:**

- this is Linux evidence, not a Mac run;
- the fixture's data is smaller than the real database;
- the selected-attribute and explicit-table-privilege checks are not an exhaustive security audit;
- the session check is a point-in-time check;
- G3 execution, the push and G4 remain separately gated.

## 48. G3 executed and formally accepted (P9-CP95C2A-G3-EXEC-ACCEPT)

**Owner, 6 Dec 2026.** G3 was executed on the Mac with ChatGPT's guidance. All 12 checkpoints
passed, with no failed or refused command and no unapproved deviation. **The evidence below is
owner-supplied terminal output; the Mac-local files were not inspected by Claude.**

**Environment:**

- `feature/phase-9-lucy` at `b9a8bd5ee7a1bf7bbbaa4327f2a2b5cb27ceda97` (fast-forward, clean);
- lock and project file unchanged since `831afc7`;
- frozen sync with 65 packages checked;
- Python 3.12.16, SQLAlchemy 2.1.8, Psycopg 3.3.9, OpenAI 3.62.2;
- no `.env`; evaluation directories `0700`; connection file `0600`, a regular file;
- all six manifest hashes passed.

**Identity and pre-checks:**

- cluster `7709758415108948006`, `diski9_phase9`, oid `24192`;
- G2 timestamp `20261206T121300Z`, G3 timestamp `20261206T124111Z`;
- identity and connection guards passed;
- `current app_0006; head app_0014`;
- `ORIGINAL-UNCHANGED`, `COPY-UNCHANGED-SINCE-G2`, sessions 0, processes 0, `TARGETS-IDLE`.

**Role creation:**

- `diski9_research` created;
- snapshot diff `> diski9_research|f|f|f|f|f|f|t`, `ROLE-CHANGE-EXACT`;
- both runtime roles have the expected selected attributes;
- before the migration:
  - explicit table grants plus memberships of the research role: 0 in `diski9` and 0 in
    `diski9_phase9`;
  - no runtime-role memberships;
  - no research table or column privileges and no research policies;
  - `diski9_app` grants on 41 `app` tables;
- `roles_ok` passed before both stages.

**Stage 1 (`app_0006` → `app_0012`):**

- every guard passed; `STEP-OK`; `current app_0012; head app_0014`;
- `unchanged tables: 39`, `STAGE1-CHANGES-AS-EXPECTED`, 46 `app` tables;
- new values:
  - profiles 3, `sharing_on` 0, `changed_at_set` 0;
  - snapshots 7, `not_edition_1` 0;
  - offers 2,100, `oldest_observation_at` set 0;
  - score sets 0 and round scores 0;
  - `celebration_acks` 9/9/9, `non_default` 0;
  - v3 schedule `t`/`t`/`a3-432-v1`/`t`;
- `ORIGINAL-UNCHANGED`.

**Stage 2 (`app_0012` → `app_0014`):**

- every guard passed; `STEP-OK`;
- `current app_0014; head app_0014`;
- `6|3|5`: the research role's table grants, its policies, and the application role's policies;
- `ORIGINAL-UNCHANGED`, with `diski9` still at `app_0006`.

**Evidence retained on the Mac** (`~/Diski9-Phase9-eval/appdb/`):

- the G3 timestamp;
- the role snapshots and diff;
- the roles report after creation;
- both stage logs;
- the stage 1 checksums and new values;
- the copy's pre-G3 checksums;
- three separately named original verifications (`original_pre_g3.tsv`,
  `original_after_stage1.tsv`, `original_after_stage2.tsv`).

**Scope.** The only PostgreSQL changes were the `diski9_research` role and the two migration stages
of `diski9_phase9`. There were no provider or API-Football calls, no football database change, no
application or scheduler start and no live research.

The checks covered:

- the approved table checksums;
- the migration invariants;
- the selected role attributes;
- the grants, memberships and policy counts.

They are not an exhaustive security or schema audit; G4 performs the detailed verification. G3
acceptance does not authorise G4.

## 49. G4 execution plan (prepared for owner review; execution not authorised)

The G4 section of runbook 1 (steps 11b–13) has been rewritten as a read-only verification. It
writes nothing to any database:

- **Database reads:** every read uses `pg_ro_on`. Reads through the application connection use an
  engine forced read-only (`postgresql_readonly`; a write attempt was shown to be refused by the
  server).
- **Reports:** every report is written once, under a G4 timestamp, and existing paths are refused.
- **Setup:** repeats the G3 safeguards: approved-commit sync, dependency checks, cluster identifier,
  connection-file mode, `appdb_identity` (oid `24192`), `roles_ok` and the six-file manifest.

**Checks:**

- **12.1** identity, roles, `current app_0014; head app_0014` and `app-db check`
  (`"up_to_date": true`): `APP-DB-CHECK-OK`;
- **12.2** final application-table checksums equal stage 1's: `APP-SCHEMA-UNCHANGED-BY-STAGE-2`;
- **12.3** every new-value section unchanged since stage 1, with table counts `app 46` and
  `match_research 5`;
- **12.4** human-readable `post` and `roles` reports kept as evidence;
- **12.5** ten exact canonical comparisons and `roles_ok`, giving
  `G4-SCHEMA-AND-PRIVILEGES-AS-EXPECTED`:
  - schema state: the revision, the dropped table, the table counts, all five research tables
    empty, no unvalidated constraints, the extensions;
  - row-level security: enabled and not forced on all five tables;
  - the exact table grants and column-level UPDATE grants of both runtime roles;
  - the eight exact policies;
  - `diski9_app` grants on 46 `app` tables;
  - schema USAGE and CREATE;
  - EXECUTE on `SECURITY DEFINER` functions;
  - no object owned by a runtime role;
  - schema and database owners.
- **12.6** identity, roles and entitlements equal to G1-R: `IDENTITY-PRESERVED`;
- **13.1** owner enumeration (read-only);
- **13.2** a read-only probe using the runner's own R5 and R6 functions, giving `LEDGER-READY`:
  - the typed id has the `owner` role and an active `lucy.research` entitlement;
  - the research transaction runs as `diski9_research`;
  - the ledger identity is `pg:7709758415108948006/diski9_phase9`;
  - month-to-date committed is 0 with no open investigation;
  - the C2 cumulative is 0 with no ledger rows.

  The ledger identity is then recorded once in `post/ledger-identity.txt`, the path the C2a runbook
  reads.
- **13.3** a fresh, separately named original verification: `ORIGINAL-UNCHANGED`.

**Expected values.** The canonical strings come from the migration code and were reproduced on a
disposable PostgreSQL 16 cluster migrated by the application from `app_0006` through `app_0012` to
`app_0014`, with `diski9_app` pre-existing as on the Mac.

**Defect found and fixed while preparing the plan.** The draft probe would have reported
`LEDGER-READY` for any typed user id. It now requires the id to belong to the owner with an active
`lucy.research` entitlement.

**Observation for owner decision; not a G4 blocker.**

- **What:** `match_research.run_expired(uuid)` is `SECURITY DEFINER` and executable by both runtime
  roles, as `app_0013` defines. It is called inside the guard triggers that run as those roles.
- **Effect:** a runtime-role caller can learn whether a given run id has passed retention, across
  owners. It returns only a boolean and cannot read or change data.
- **In G4:** this is recorded in the `secdef` expectation, so any change is detected.
- **Suggested home:** a review in the CP9.10 security closure, unless the owner decides otherwise.

**Evidence (interactive zsh 5.9 on Linux; Docker simulated; not a Mac run):**

- **Normal path:**
  - `APP-DB-CHECK-OK`, `APP-SCHEMA-UNCHANGED-BY-STAGE-2`, `NEW-VALUES-UNCHANGED-SINCE-STAGE-1`;
  - both reports written;
  - ten `OK` lines, `ROLES OK` and `G4-SCHEMA-AND-PRIVILEGES-AS-EXPECTED`;
  - `IDENTITY-PRESERVED`;
  - the expected owner listing;
  - `LEDGER-READY` and the ledger identity recorded;
  - `ORIGINAL-UNCHANGED`.
- **Refusals:**
  - a non-owner id gives `STOP`;
  - recording the identity after a non-ready probe is refused;
  - recording the identity a second time is refused;
  - rerunning blocks over existing reports is refused;
  - an extra DELETE grant gives `STOP grants`, showing the found and expected values;
  - a changed username gives an identity `STOP`;
  - a wrong typed oid is refused.
- **Zero shell errors,** and no `!` hazards.

**G5 is unnecessary if G4 passes.** `IDENTITY-PRESERVED` and the owner listing show `Rebel_1124` as
owner with the three Lucy entitlements. G5 remains conditional on a failure of 12.6 or 13.1, with
separate approval.

## 50. `run_expired` cross-owner retention-status disclosure deferred to CP9.10 (P9-CP910-RUNEXPIRED-REVIEW)

Owner decision, 6 Dec 2026, after ChatGPT's independent G4 review. This records a known behaviour;
it changes nothing.

- **The function:** `match_research.run_expired(p_run uuid)` (`app_0013`) is `SECURITY DEFINER`,
  `STABLE`, with `search_path = pg_catalog`. It returns true when the run's last activity
  (`run_last_activity`, also `SECURITY DEFINER`) is older than the retention period, and false
  otherwise, including for an unknown id.
- **Who can run it:** both runtime roles, `diski9_app` and `diski9_research`, have `EXECUTE`. G4
  12.5 pins this exactly (`run_expired:diski9_app:1,run_expired:diski9_research:1`), so any change is
  detected.
- **Legitimate use:** the guard triggers on `runs`, `revisions` and `judgement_threads` call it to
  decide whether a deletion is allowed. Those triggers run as the runtime roles, so they need
  `EXECUTE`. Because it is `SECURITY DEFINER`, it sees every run regardless of row-level security.
- **The potential disclosure:** a caller holding a runtime role can call it directly with any run id
  and learn, across owners, whether that run exists and is past retention. It returns one boolean.
  It cannot read or change any run's content, owner or timestamps, and run ids are random UUIDs.
- **Why accepted for now:**
  - C2 evaluation is private and isolated: one owner, on the owner's own computer, in
    `diski9_phase9`;
  - the runtime credentials are held only by the owner's trusted processes;
  - no other user's runs exist in the copy;
  - changing the function, the migrations or the privileges now would reopen accepted G3 work.
- **Required before external beta access:** resolve this, or record an explicit owner risk
  acceptance, in CP9.10 security and production hardening. Options for that review include an
  owner-scoped wrapper for the triggers, revoking direct `EXECUTE`, or folding the test into the
  trigger functions.
- **Not authorised now:** any change to the function, the migrations or runtime privileges.

This joins P9-CP910-RLS-REVIEW as outstanding CP9.10 security work.

## 51. G4 refinements after independent review (P9-CP95C2A-G4-REFINE)

ChatGPT reviewed the G4 plan (§49) independently. The owner accepted the approach subject to four
refinements; G3 stays accepted and closed. The refinements change only runbook 1 (steps 11b–13).
They change no application code, migration, policy or privilege.

**1. Read-only enforced on every connection G4 opens.**

- **The gap:** the plan's step 12.1 reused `appdb_identity`, `appdb_guard` and the application CLI
  (`app-db current` and `app-db check`). Those connections were not forced read-only.
- **Why not `PGOPTIONS`:** the application's engine passes its own startup `options`, which override
  `PGOPTIONS`, so an environment variable would not reliably apply.
- **The fix, a G4 read-only helper:** a Python block in the runbook, not part of the application.
  - **Running it:** it is read from the synced worktree by an extractor (`rbg4`) and run as `g4py`.
    It creates no file.
  - **Integrity:** it is pinned by SHA-256 (`d856fedc71602634bc9fa9dea8823b53256655e5d968723e1d4076a0953cb3c2`,
    `G4-HELPER-OK`).
  - **Enforcement:** through SQLAlchemy pool events, every connection the process opens, through any
    engine, is set to `SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY` when created and
    re-verified on every checkout. Any failure stops the process.
  - **Identity first:** every run then verifies, through the application connection:
    - the name, cluster and oid;
    - that the session and transaction are read-only;
    - that a harmless temporary-table write is refused (SQLSTATE `25006`).
- **Coverage:** `app-db current` and `app-db check`, the owner listing and the ledger probe all run
  inside the helper. `g4_identity` replaces `appdb_identity` and `appdb_guard` in G4. The `psql`
  reads already used `pg_ro_on` (`default_transaction_read_only=on`).

**2. Authoritative active entitlement.**

- **The gap:** the probes checked `revoked_at` and `valid_to` but not `valid_from`.
- **The fix:** the owner listing and the probe now use the application's own logic:
  - accounts are read with `diski9.backend.auth.accounts.account`, whose entitlements are revoked,
    `valid_from` and `valid_to` checked at the transaction time;
  - `lucy.research` is checked with `require_feature` on a `Principal`.
- **The probe requires:**
  - a canonical id for an existing account;
  - username exactly `Rebel_1124`;
  - status `active` and not deleted;
  - the `owner` role;
  - `lucy.research` effective now.
- **Onboarding** (username, age confirmation and current terms) is shown for information only. The
  C2a runner acts through its trusted-owner path, which does not use web capabilities.

**3. Policy behaviour compared.**

- **What is compared:** the new step 12.5b compares each research policy in full, with whitespace
  normalised: table, name, role, command, permissive or restrictive, `USING` and `WITH CHECK`. It
  also compares `match_research.current_user_id()`, which the predicates call. Any difference is
  shown line by line with `diff`.
- **Expected text:** taken from the `app_0013` and `app_0014` definitions and reproduced on a
  disposable PostgreSQL 16 cluster.
- **Limit:** the comparison relies on PostgreSQL 16's deparsed text. A different major version could
  format it differently, which would stop G4 safely rather than pass it.

**4. Fail-closed probes and identity.**

- **Exit status recorded:** every helper run's exit status is appended to its report (`EXIT <code>`),
  and each block requires `EXIT 0` together with its marker. A Python error prints
  `STOP: the G4 helper failed (<type>)` and exits non-zero.
- **The recorded identity comes from the probe:** the value is the probe's single
  `LEDGER-READY pg:<cluster>/diski9_phase9` line, compared with both `pg:$CLUSTER_SID/diski9_phase9`
  and the pinned `pg:7709758415108948006/diski9_phase9`. It is written once with `noclobber`.
- **Each probe re-verifies identity and read-only access first,** before doing anything else.
- **Idle throughout:** G4 now checks that both databases are idle and no application process runs, at
  the start (11b step 7) and again after 13.3.

**Disposable-cluster validation (Linux, interactive zsh 5.9, Docker simulated; not the Mac).**

- **The fixture:** PostgreSQL 16, migrated by the application to `app_0006`, copied, then migrated
  through both stages to `app_0014`. `diski9_app` was pre-existing. The data was the G4 owner
  fixture.
- **Normal path:** every pass marker printed, including:
  - `G4-HELPER-OK` and `G4 IDENTITY OK … write refused (25006)`;
  - `READ-ONLY CONNECTIONS: 3`;
  - all ten `OK` lines and `G4-POLICY-DEFINITIONS-AS-EXPECTED`;
  - `OWNERS-LISTED`, `PROBE-OK` and the recorded identity;
  - `ORIGINAL-UNCHANGED`, and `TARGETS-IDLE` at both points.
- **Refused as intended:**
  - **entitlement and account:** a future-dated, expired or revoked `lucy.research`; a suspended or
    deleted account; the owner role removed; a non-owner id; a malformed id; another account given
    the owner role and `lucy.research` (refused on the username);
  - **probe failure:** an unreachable database gave `STOP … (OperationalError)` and `EXIT 2`;
  - **identity:** a wrong database name, a wrong cluster, a wrong oid;
  - **the record step:** after every failed probe; for synthetic reports (`EXIT 1`, a mismatched
    identity, two `LEDGER-READY` lines); and when an identity record already exists;
  - **predicate:** a changed predicate with the same name and role. 12.5 still passed, and 12.5b
    stopped with the exact differing line;
  - **carried over from §49:** an extra DELETE grant, an identity drift, reruns over existing reports
    and an altered helper (`STOP: the G4 helper differs`).
- **Read-only enforcement:**
  - without the helper, the application engine's transactions were read-write;
  - with it, `research-purge --execute` through the CLI and an INSERT through the application's
    `transaction()` were both refused by the server (`25006`);
  - a connection switched to read-write was refused at its next checkout.
- **Shell:** zero shell errors.

G5 is still unnecessary if G4 passes. No database, provider or football data was touched. Nothing
was pushed and no CI ran.

## 52. G4 executed and formally accepted; application database preparation complete (P9-CP95C2A-G4-EXEC-ACCEPT)

**Owner, 6 Dec 2026.** G4 was executed on the Mac. All 14 checkpoints passed on the first attempt,
with no failed or refused command and no unapproved deviation. ChatGPT independently reviewed the
refined runbook beforehand. It extracted the helper, found exactly one definition, matched the pinned
SHA-256 and confirmed that the code compiles. That review did not reproduce the PostgreSQL
integration tests. **The evidence below is owner-executed and owner-reported terminal output. Claude
did not inspect the Mac-local files or execute anything on the Mac.**

**Environment:**

- `feature/phase-9-lucy` at `ccea56e172202b15b627d4ed49545c15edef10b7` (`SYNC-OK`);
- `LOCK-UNCHANGED`; frozen sync with Python 3.12.16, SQLAlchemy 2.1.8, Psycopg 3.3.9, OpenAI
  3.62.2;
- protected terminal environment; no worktree `.env`; `CONNECTION-FILE-OK`;
- **PostgreSQL 17.12** (Debian 17.12-1.pgdg13+1);
- cluster `7709758415108948006` (`CLUSTER OK`), `diski9_phase9`, oid `24192`;
- timestamps: G2 `20261206T121300Z`, G3 `20261206T124111Z`, **G4 `20261206T132344Z`**;
- the G2 creation and restoration records matched;
- all six SQL helper hashes and `MANIFEST-OK`;
- `ROLES OK: diski9_app:0000001,diski9_research:0000001|0`;
- `TARGETS-IDLE` at the start.

**Read-only enforcement:**

- `G4-HELPER-OK` (the pinned helper);
- `G4 IDENTITY OK`: name, cluster and oid; read-only session and transaction; the test write was
  refused with SQLSTATE `25006`;
- the three connections opened for `app-db current` and `app-db check` were each forced and verified
  read-only; the ledger probe's one connection likewise.

**Verification:**

- `APP-DB-CHECK-OK`: `current app_0014; head app_0014`, `ok` true, `up_to_date` true;
- `APP-SCHEMA-UNCHANGED-BY-STAGE-2` and `NEW-VALUES-UNCHANGED-SINCE-STAGE-1`;
- both human-readable reports (`post` and `roles`) written;
- `G4-SCHEMA-AND-PRIVILEGES-AS-EXPECTED`: all ten exact checks passed (state, rls, grants,
  colupdate, policies, apptables, schemas, secdef, owned, owners). `app_0014`, 46 `app` tables and
  five **empty** research tables;
- `G4-POLICY-DEFINITIONS-AS-EXPECTED`: all eight policy definitions (command, permissive, `USING`,
  `WITH CHECK`) and `current_user_id()` matched exactly on **PostgreSQL 17.12**. The text was derived
  on PostgreSQL 16, and the rendering did not differ;
- `IDENTITY-PRESERVED`.

**Owner and entitlements:**

- `OWNERS-LISTED`: three accounts preserved;
  - `Claude_1124`: active, no owner role, no active Lucy entitlements;
  - `Openai_1124`: active, no owner role, no active Lucy entitlements;
  - `Rebel_1124`: active, `owner`, with effective `lucy.presenter`, `lucy.research` and
    `lucy.voice`. The three entitlements are exclusive to this account;
- the probe confirmed the account is active and not deleted, has the owner role, and has
  `lucy.research` in effect. Onboarding was true (information only, P9-CP95C2A-G4-REFINE);
- **G5 is not required.** No owner or entitlement remediation is to be undertaken.

**Authoritative research ledger:**

- effective research role `diski9_research`;
- ledger identity `pg:7709758415108948006/diski9_phase9`;
- month-to-date committed 0, open investigations 0;
- C2 programme from `2026-12-05T22:00:00+00:00`: cumulative 0.000000, ledger rows 0, open
  reservations 0;
- `LEDGER-READY`, `EXIT 0`, `PROBE-OK`;
- recorded once with the guarded no-overwrite command. `post/ledger-identity.txt` contains exactly
  `pg:7709758415108948006/diski9_phase9`.

**This is the authoritative ledger for C2a and C2b.** P9-CP95C2A-LEDGER stays in force: restoring,
resetting, replacing or switching it needs separate owner approval and reconciliation of all earlier
C2 spending.

**Original and final position:**

- `ORIGINAL-UNCHANGED`: `diski9` is at `app_0006`, and its covered counts and checksums equal the
  G1-R baseline;
- `diski9_phase9` is at `app_0014`;
- final check `sessions=0 processes=0`, `TARGETS-IDLE`;
- G4 made no database modification and no provider call. The only files created were the approved
  local evidence records.

**Evidence retained on the Mac** (`~/Diski9-Phase9-eval/appdb/`; not copied into the repository):

- `g4-ts.txt`;
- `post/`:
  - `app-db-check-20261206T132344Z.txt`;
  - `final_counts_checksums-20261206T132344Z.tsv`;
  - `new_values-g4-20261206T132344Z.txt`;
  - `post-g4-20261206T132344Z.txt` and `roles-g4-20261206T132344Z.txt`;
  - `g4-checks-20261206T132344Z.txt`;
  - `policies-g4-20261206T132344Z.txt`;
  - `identity-g4-20261206T132344Z.txt`;
  - `owners-g4-20261206T132344Z.txt`;
  - `ledger-probe-g4-20261206T132344Z.txt`;
  - `ledger-identity.txt`;
  - `original_g4_20261206T132344Z.tsv`.

**Application database preparation is complete.** G1-R, G2, G3 and G4 are executed and accepted.
G5 is not required.

**Scope and limits:**

- G4 verified the stated invariants, privileges, policies including their predicates, identity,
  entitlements and the ledger;
- it is not an exhaustive PostgreSQL security audit, and not security acceptance for an external
  beta;
- **P9-CP910-RUNEXPIRED-REVIEW and P9-CP910-RLS-REVIEW remain mandatory CP9.10 items.** They must be
  resolved or explicitly risk-accepted before any external beta access.

**Unchanged by this acceptance:** every earlier C2a control and gate, including:

- the R4, R5, R6, stamp and baseline-fingerprint bindings;
- the budget limits (US$15 provider, US$10 programme, US$8 review);
- the API-Football call restrictions;
- the football store's own gates.

**Still to come, each separately gated:**

1. football store preparation;
2. the Goal Model 1.1 baseline and seal;
3. the C2a preflight;
4. one live investigation.

## 53. Football preparation brought forward; revised API-Football allowance; full CI before preflight (P9-CP95C2A-FOOTBALL-TIMING)

Owner decision, 6 Dec 2026, after discussion with ChatGPT. The G4 documentation closure
(`06f6ffd`) was accepted. G1-R, G2, G3 and G4 are accepted, application database preparation is
complete, and G5 is not required.

- **Timing:** F1 to F5 are brought forward and run now as **Cycle A technical validation**,
  including the real API-Football ingestion, Goal Model 1.1 forecasts and sealing.
  - Completion of the current Premier League matchday is no longer a prerequisite for F3 to F5.
  - It **remains a requirement for final C2a research readiness**, unless the owner later approves
    a revised fixture-specific freshness criterion.
- **Two separate acceptances:**
  - **Technical acceptance:** the pipeline works correctly on the data available at the refresh.
  - **Final research readiness:** the selected fixture's data is complete and current enough for
    the first live investigation.

  A technically accepted sealed store is not automatically approved for C2a.
- **Revised allowance framework** (approved; not authority to send):
  - **Cycle A:** one `GET /fixtures?league=39&season=2026` and one
    `GET /standings?league=39&season=2026`. At most 2 requests, no retries, pagination or other
    endpoints. Request 2 only after request 1 succeeds. Quota is confirmed beforehand without an
    API-Football request.
  - **Cycle B (conditional, not mandatory):** one more of each, at most 2, with separate owner
    authorisation and no automatic execution. Whether it is needed is decided after the Cycle A
    results and candidates are reviewed.
  - **Maximum across both cycles:** 4 requests.
  - Every F3 execution still needs its checkpoint acceptance and explicit execution approval.
    All requests are controlled administrative requests. User-initiated API-Football requests stay
    prohibited.
- **Full CI before the C2a preflight** is approved in principle. The exact push and CI run need
  separate authorisation.
- **Unchanged:**
  - no odds ingestion, no retries, no change to the original football database, no further
    application database change;
  - no weakening of production data-quality or eligibility rules, the baseline fingerprint or
    sealed-store verification;
  - the authoritative C2 ledger identity and cumulative spending controls, and all four C2a
    bindings;
  - P9-FRESHNESS-RUNTIME, P9-CP910-RUNEXPIRED-REVIEW and P9-CP910-RLS-REVIEW.

## 54. Football runbook refinements: cycles, technical validation, persistence and exact HEAD (P9-CP95C2A-FOOTBALL-CYCLES)

These refinements implement §53. They change runbook 2 and one step of the C2a Mac runbook only,
with no production code. All execution remains separately gated.

**Layout and cycle identity:**

- Each cycle has its own directory, `football/cycle-A/` and (only if authorised) `cycle-B/`.
  Each holds:
  - a write-once timestamp record (`ts.txt`, `0400`);
  - its store;
  - `reports/`, `backups/` and `allowance/`.
- The original-store fingerprint (F1) and the pristine backup (Cycle A, step 4) stay shared.
- **`cycle_load`** derives every path from the typed `CYCLE` and its record. It refuses:
  - an unknown cycle;
  - a missing, malformed or symbolic-link record or directory.

**Persistence (refinements A and B):**

- **The cycle timestamp** is created once with `noclobber` and can be reloaded in any terminal.
  Paths, request markers and reports therefore stay consistent across terminals.
- **`PRISTINE`** is reconstructed from the Cycle A timestamp. `pristine_ok` refuses:
  - an unexpected path;
  - a missing file, a symbolic link or the wrong mode;
  - a checksum record that is not exactly one line naming that file;
  - a checksum mismatch.
- The checksum record is written once with a relative name.

**Exact approved HEAD (refinement C):** step 0 uses the guarded synchronisation proven in G2 to G4:

- branch, clean tree and a well-formed `APPROVED_HEAD`;
- the fetched head is exactly the approved commit, and a fast-forward;
- the resulting HEAD is exactly that commit, and the tree is still clean;
- then `LOCK-UNCHANGED`.

**Guard and allowance:**

- **`guard.py`** accepts only the two cycle store paths. Its new `writable` mode requires mode
  `0600` and is used for every write, so a sealed store is never written or unsealed.
- **Sealed mode is `0400`, not `0444`.** The disposable run showed that step 0's
  `chmod -R go-rwx` (run in every new terminal) would silently change `0444` to `0400`, so the
  stricter owner-only mode is used throughout.
- **`allowance.py`** accepts only a cycle's own `allowance/` directory (no links) and records the
  cycle in each claim, so one cycle's claims can never satisfy or release another's.

**Technical validation (refinement D), with the new read-only `technical_check.py`:**

- **Judged as of the refresh:**
  - exactly one complete fixtures run and one complete standings run for `39/2026`, with one
    request each, and no other request;
  - the same 20 teams in the fixtures and the latest standings;
  - final statuses have scores, and the base store's results are unchanged;
  - each match classified as `unfinished_at_refresh` (in play within 4 hours, or `NS`/`TBD`
    within 30 minutes of kickoff), `postponed_confirm` or `problem`.
- **Exit codes:** 0 = `TECHNICAL-OK`; 3 = `TECHNICAL-OK-CONFIRM` (postponements to confirm);
  1 = `TECHNICAL-FAIL`.
- **F3 to F4:** step 9 requires both request markers and the F3 technical marker, then owner
  acceptance. A failed or uncertain request needs a separately approved recovery plan; an
  incomplete matchday is not a failed request.
- **F4:**
  - every active upcoming baseline has a Goal Model 1.1 forecast with params `d85a3cea30e6bc9d`;
  - any new forecasts are all that version;
  - historical forecasts are preserved;
  - still exactly 2 requests.
- **F5:**
  - seal (`0400`, write-once seal record, post-refresh backup, `sealed_ok`);
  - `FINGERPRINTS-STABLE-ACROSS-SEALING` (candidates before and after sealing);
  - per-candidate readiness from the unchanged `pre_run_check.py`, as information only.
- **Rules never weakened:** the production State A rules and the C2a runner are untouched, and an
  empty candidate list is reported as such.

**Cycle B (conditional):**

- **Preconditions:** Cycle A is technically accepted and sealed, and no final store is selected.
- **Starting point:** a byte-identical copy of the sealed Cycle A store in `cycle-B/`, made under
  the guard (`new`, then `writable`). Cycle A is re-verified with `sealed_ok` before, after and at
  the end. No Cycle A file is written, unsealed, renamed or retired.
- **Then steps 8 to 12 again,** with Cycle B's own timestamp, allowance, markers and reports, and
  the sealed Cycle A store as the base for the technical check.
- **Forecasts:** recalculated baselines supersede Cycle A's in the Cycle B store, with new
  fingerprints. Cycle A's forecast records are preserved.
- **The application research ledger is not touched.**

**Final store and C2a binding:**

- **Step 12b** records a write-once `final-store.txt` (cycle, timestamp, seal checksum) after the
  owner's decision.
- **`final_load`** is used by step 13 and by the C2a Mac runbook. It verifies the selection with
  `sealed_ok` and only then sets `DISKI9_DATABASE_URL`, replacing the old fixed path.
- **In the runner:** no change. It already reads only `DISKI9_DATABASE_URL`, and its baseline
  fingerprint binding refuses a fingerprint reviewed on another cycle's store when the forecast
  record differs.

**Validation (disposable files only; Linux interactive zsh 5.9; no Mac files; no provider
call).**

- **Fixture:** a stale football store at `0004` (results to 8 November) served as the original.
  The API-Football commands were replaced by a local test stand-in that checks the subshell
  environment and writes ingestion rows. Every other command was the runbook's own, including the
  real `init-db`, `screener-refresh` and `c2a candidates`.
- **Cycle A:** cycle record, pristine backup, copy, `0004→0005`, both stand-in requests and
  `F3-TECHNICAL-VALIDATED` (exit 3: one unfinished match, one postponement).
  - **F4:** 16 new forecasts, Goal Model 1.1 with params `d85a3cea30e6bc9d`.
  - **F5:** seal, `FINGERPRINTS-STABLE-ACROSS-SEALING` (16), readiness listed per candidate
    (`READY-NOW`, `CONFIRM-POSTPONEMENTS`, `NOT-READY`).
- **Cycle B:** byte copy of Cycle A, both requests and validation, 14 new forecasts with changed
  fingerprints, seal, stable fingerprints, `CYCLE-A-PRESERVED`. 12b selected B and `final_load`
  set the store.
- **Refused as intended:**
  - **cycle records:** an existing cycle; a malformed cycle; a missing, malformed or
    symbolic-link timestamp; a symbolic-link cycle directory;
  - **pristine backup:** an unexpected path; a substituted file (checksum); a symbolic link; the
    wrong mode; a checksum record naming another file; a rewrite of the checksum record;
  - **requests:** a repeated request; Cycle B request 2 before request 1; Cycle B step 9 before its
    own F3 (with Cycle A markers present);
  - **paths:** an allowance directory outside a cycle or behind a link; the old fixed path or a
    `cycle-C` path; every write to the sealed Cycle A store;
  - **final store:** a second selection; a missing or symbolic-link selection; the selected store
    made writable or byte-changed (`final_load` unset `DISKI9_DATABASE_URL`);
  - **binding:** the Cycle A fingerprint against the Cycle B store, refused by the runner's
    `compare_with_preflight` (`BASELINE_CHANGED`);
  - **HEAD:** an unapproved remote head, a malformed id, a dirty tree, the wrong branch, and a
    remote that moved after approval. The exact approved head gave `SYNC-OK`.
- **Technical check variants:**
  - a missing result, a final without a score and an extra request each gave `TECHNICAL-FAIL`;
  - a complete matchday gave `TECHNICAL-OK` ("matchday complete at the refresh: yes");
  - an unfinished match plus a postponement gave `TECHNICAL-OK-CONFIRM`.
- **Shell:** zero shell errors.
- **Test-harness gap found and fixed:** the first stand-in did not set the derived columns
  (`is_final`, `stats_exclusion_reason`, `result_recorded_at`) that real ingestion sets, so Cycle B
  showed no recalculation. Fixing the stand-in (not the runbook) produced the expected Cycle B
  recalculation.
- **Not exercised:** real API-Football responses, and macOS-specific tools (`stat -f` and `ls -l`
  formatting were exercised in their Linux equivalents).

## 55. Football runbook acceptance and final refinements (P9-CP95C2A-FOOTBALL-FINAL)

**Owner, 6 Dec 2026, after review with ChatGPT.** The owner accepted:

- the Cycle A/B architecture and the separation of technical acceptance from research readiness;
- the timestamp persistence, the pristine verification and the conditional final-store selection;
- the disposable validation of §54.

**Owner decisions:**

- the 4-hour in-play threshold and the 30-minute kickoff grace;
- sealed mode `0400`;
- separate Cycle A and B directories, timestamps, evidence and allowances;
- Cycle B from a byte-identical copy of sealed Cycle A;
- the exact-HEAD sync in the C2a Mac runbook as well;
- full CI by manual dispatch after the approved push.

The current matchday need not finish before Cycle A technical validation.

**Final refinements** (runbook 2 and the C2a Mac runbook; documentation only):

- **A. Compilation fails closed:** `SCRIPTS-COMPILE` is printed only if all seven helpers exist, are
  not links and compile.
- **B. Indicator relabelled:** the technical check's line now reads "no match in play or just
  kicking off at the refresh", with an explicit note that it does not show the matchday is
  complete. Matchday completion stays a manual official confirmation for research readiness.
- **C. New step 12a:** a read-only preliminary research-readiness assessment of the intended
  fixture on the proposed sealed cycle, required **before** the write-once 12b. It covers
  `sealed_ok`, the candidate fingerprint, `pre_run_check.py`, the manual official comparison,
  current matchday completion and the Cycle B decision. Step 13 repeats the checks after selection.
- **D. Fingerprint comparison:** exits non-zero on any difference or on an invalid or missing
  `bfp1:` fingerprint. Empty before and after prints `NO-CANDIDATES-FOR-FINGERPRINT-VALIDATION`
  (exit 0, nothing validated).
- **E. Credential wording corrected:** the key is exported only inside the isolated one-command
  administrative subshell. It is never printed, never in the parent terminal, and never available
  to Lucy or research execution. The architecture is unchanged.
- **F. Terminal setup:**
  - the frozen sync and version check (`3.12.16 2.1.8 3.3.9 3.62.2`) are retained in runbook 2,
    step 0, and in the C2a Mac runbook;
  - the C2a Mac runbook uses the exact-HEAD sync and checks that `18818f8` is present;
  - permissions are changed only inside `football/` (no recursive change to the application
    database evidence);
  - the request-total wording is reconciled (2 per cycle, at most 4 across both).

**Validation (disposable files only; Linux interactive zsh):**

- **Compilation:** an invalid helper and a missing helper each gave `STOP` without
  `SCRIPTS-COMPILE`; seven valid helpers gave `SCRIPTS-COMPILE`.
- **Fingerprint comparison:**
  - normal: exit 0;
  - one fingerprint changed: exit 1;
  - one missing: exit 1;
  - empty before and after: `NO-CANDIDATES-…`, exit 0;
  - empty before, some after: exit 1.
- **Step 12a:**
  - a candidate fixture on the sealed proposed cycle: `pre_run_check exit: 0`;
  - a non-candidate fixture: refused before the check;
  - a store made writable: `REFUSED`;
  - no selection was written.
- **Other checks:** the relabelled indicator appeared in the F3 report; the evidence-file mode in a
  sibling `appdb/` folder was unchanged by step 0; the exact-HEAD block is the one validated in §54.
- **Shell:** zero shell errors.
- **Scope:** Cycle A was re-run only to obtain a sealed store for 12a and D. The rest of the §54
  exercise was not repeated.

## 56. F1 executed and formally accepted (P9-CP95C2A-F1-ACCEPT)

**Owner, 6 Dec 2026.** F1 (runbook 2, steps 0 to 3) was executed on the Mac at approved HEAD
`5f6b9f2032639cefd6d55f879e14ec395cf260d7`. **The evidence is owner-executed and owner-reported;
Claude did not inspect the Mac-local files.**

**Setup:**

- exact-HEAD sync successful; branch `feature/phase-9-lucy`, clean tree;
- `LOCK-UNCHANGED`; frozen environment Python 3.12.16, SQLAlchemy 2.1.8, Psycopg 3.3.9,
  OpenAI 3.62.2;
- the parent and football evaluation directories are owner-only;
- all four shell functions loaded;
- all seven helper scripts extracted directly from the approved runbook in Git (not copied by hand)
  and compiled successfully (`SCRIPTS-COMPILE`), each with mode `0600`.

**Original football store (read-only):**

- no process using it;
- schema `0004`, integrity `ok`;
- 256 Goal Model 1.0 forecast snapshots; no stored European fixtures;
- 22,237,184 bytes, modified 19 Nov 2026 16:54:05, inode 14652950;
- SHA-256 `e8ae37f1a8d958d1724ec8d54bc86aa2e4b08ef3afdf025931744f0fe2c6c5d9`, recorded as
  `reports/original-sha256-before.txt`.

**Scope:**

- zero API-Football and zero OpenAI requests;
- no copy, migration or modification of any database;
- F2 is separately authorised by the owner and run on the Mac at the same HEAD.

## 57. F2 to F5 executed; Cycle A technically accepted (P9-CP95C2A-CYCLEA-ACCEPT)

**Owner, 6 Dec 2026.** All five Cycle A checkpoints were executed on the Mac at approved HEAD
`5f6b9f2032639cefd6d55f879e14ec395cf260d7` and formally accepted.

**Two kinds of evidence:**

- **Owner-executed, owner-reported Mac evidence:** everything below unless marked otherwise.
  Claude did not inspect the Mac-local files.
- **Independently verified GitHub evidence** (checked by ChatGPT and by Claude):
  - `a7f9099` adds only two Markdown formatter-control comments around the pinned G4 helper;
  - `5f6b9f2..a7f9099` touches three documentation files;
  - the football runbook is byte-identical between the two commits, so the Mac's F2 to F5 ran the
    same procedure as at `a7f9099`.

**F2 (accepted):** pristine backup, evaluation copy and the local schema upgrade `0004→0005` of the
copy only. The original was unchanged.

**F3 (accepted):**

- exactly **two successful API-Football requests**, under the Cycle A allowance:
  `GET /fixtures?league=39&season=2026` and `GET /standings?league=39&season=2026`;
- technical validation `EXIT 0`: 380 fixtures, 20 teams, 137 completed results, and two matches in
  play at the refresh (`unfinished_at_refresh`).

**F4 (accepted):**

- 19 Goal Model 1.1 forecasts recorded, engine 3.1.0, parameters `d85a3cea30e6bc9d`;
- preserved: the original 256 forecast snapshots, 8,430 fixtures and 6,457 completed historical
  results;
- technical validation `EXIT 0`, with no further requests.

**F5 (accepted):**

- Cycle A sealed at mode `0400`, with the post-refresh backup created;
- all 19 State A candidates' baseline fingerprints unchanged before and after sealing;
- sealed Cycle A SHA-256 `aa825f347e41a9573edb65ce838efe012de61582a63392a76ec34b18ea191511`;
- original football store SHA-256 still `e8ae37f1a8d958d1724ec8d54bc86aa2e4b08ef3afdf025931744f0fe2c6c5d9`;
- candidate readiness at F5 (information only): 9 `READY-NOW`, 2 `CONFIRM-POSTPONEMENTS`,
  8 `NOT-READY`.

**Status and limits:**

- **Cycle A is technically accepted.** It is not research readiness and not a final-store
  selection; steps 12a, 12b and 13 remain.
- **Cycle B** is provisionally planned for Monday, 7 December 2026. It is strictly conditional on
  official matchday completion, the CI review and a separate final owner authorisation, for at most
  two further requests. No request is authorised yet.
- **Requests consumed:** 2 of the maximum 4 (Cycle A complete; Cycle B at most 2).
- **Dashboard reconciliation outstanding:** the two consumed requests are still to be reconciled
  against the owner's API-Football dashboard counter. The runbook's three sources are each log's
  `API requests:` line, `ingestion_runs.requests`, and the dashboard.

**Known non-blocking defect in `technical_check.py` (explanatory text only):**

- **The symptom:** two fixtures correctly classified `unfinished_at_refresh` about 13 minutes after
  kickoff were printed with the phrase "more than 4 hours after kickoff (stale)".
- **The cause:** in the in-play and not-started branches, the explanation string is always the
  failure wording, whatever the classification. The classification, the counts, the exit status
  and every acceptance decision are correct.
- **Deferred until after C2a (owner decision, 6 Dec 2026):** the approved runbook and the extracted
  helper stay unchanged for Cycle B. The narrow, disposable-tested correction (explanation chosen by
  the classification) will be applied after C2a under its own review (P9-CP95C2A-TECHCHECK-TEXT).

## 58. CI run 214 accepted as the integrated offline CI gate (P9-CP95C2A-CI214-ACCEPT)

**Owner, 6 Dec 2026; independently verified by ChatGPT and by Claude on GitHub.** Run 214 is the
successful integrated offline CI gate for CP9.5-F5 and the C2a preparation.

**The run:**

- GitHub Actions run 214, ID 47659190404, attempt 1, manual dispatch on `feature/phase-9-lucy`;
  conclusion `success`;
- **tested commit:** `a7f90996c44a35ddd75c7dd9425bef9df223c9e4`;
- 4,597 collected and 4,597 passed, with no failures, skips or errors;
- test step 58:58 (14:11:04 to 15:10:06 UTC), inside the 90-minute timeout.

**What it covered:**

- lint, formatting and the empty-database migration check;
- PostgreSQL 17, real Supabase Auth and the browser tests;
- every code change since run 212, including the C2a runner, its refinements, the R4/R5/R6
  bindings and the forecast-record binding (with their credential, ledger, role, fixture and
  baseline-fingerprint tests);
- no live API-Football or AI provider calls.

**Tested code versus the branch head:**

- the branch head at acceptance is `a9cb54ed08352ec0d67c51acab54dfaa022cf849`;
- the only commit between the tested commit and the head is `a9cb54e`, which adds 67 documentation
  lines to two files (design §57 and three register entries);
- no code, test, dependency, workflow or runbook helper differs from the tested commit;
- `main` remains `801c1253153d5bb109e52d2db17450899b7cc50e`.

**History:**

- run 214 supersedes run 212 (4,465 passed on `323704b`) as the latest full CI baseline;
- run 213 (`5f6b9f2`) failed at the formatting step before the tests ran, and was corrected by
  `a7f9099` (formatter-control comments only).

**Unchanged by this acceptance:**

- **Cycle A** stays sealed and technically accepted (§57).
- **Cycle B** stays conditional on official matchday completion, available quota with the
  dashboard reconciliation, and separate owner authorisation for at most two requests. The CI
  condition is now met.
- **The `technical_check.py` text correction** stays deferred until after C2a
  (P9-CP95C2A-TECHCHECK-TEXT).
- **For the controlled pre-preflight checkpoint:** the C2a Mac runbook's ASCII placeholder cleanup
  (`…` to `...`). Also its statement that the integrated suite has "not yet run", which this
  acceptance makes obsolete.

## 59. Football evaluation completed, final store and calibration fixture selected, C2a evaluation, budget and privacy decisions consolidated (6-7 Dec 2026)

Owner-accepted records, each reviewed by ChatGPT. **Evidence basis:** owner-executed Terminal output
on the Mac at `5f6b9f2032639cefd6d55f879e14ec395cf260d7` (Claude reviewed the transcripts but did not
inspect Mac files), owner dashboard and website screenshots, and Claude's source review at the same
revision. Decisions: P9-CP95C2A-CYCLEB-ACCEPT, -STEP12A-ACCEPT, -FINALSTORE, -CALIB-FIXTURE,
-SCORECARD and -SPEND-RULE.

### 59.1 Cycle A (preserved)

- Technically accepted on 6 Dec (section 57).
- Sealed SHA-256 `aa825f347e41a9573edb65ce838efe012de61582a63392a76ec34b18ea191511`, mode `0400`,
  with its post-refresh backup and checksum record.
- Re-verified unchanged at every Cycle B checkpoint (`CYCLE-A-PRESERVED`).
- The matchday was incomplete at its refresh. Candidate readiness: 9 READY-NOW, 2
  CONFIRM-POSTPONEMENTS, 8 NOT-READY.

### 59.2 Cycle B, CP1 to CP9 (all accepted)

**Identity and starting point.**
- Identity `20261206T230200Z`.
- A byte copy of sealed Cycle A: CP2 confirmed SHA-256 `aa825f34...` before the refresh.

**Requests (CP3, CP4).**
- Fixtures at 23:08:05 UTC and standings at 23:14:58 UTC, league 39 season 2026, one request each,
  both succeeded, no retries.
- Allowance slots were claimed before sending and recorded as succeeded.

**Programme total: 4 of 4, all 6 Dec UTC.**
- Cycle A at 14:13:08 and 14:13:55, and Cycle B as above.
- Reconciled across three sources: the allowance records, the dashboard request log and ingestion
  runs 274 to 277.
- The dashboard log has 8 entries. The 4 earlier entries are separate requests whose exact origin
  was not established.

**F3 (CP5).**
- `TECHNICAL-OK`, exit 0.
- 380 fixtures, 140 final, 240 upcoming, 0 unfinished, 0 postponed, 0 problems; 20 teams on 14
  played.
- Three results updated: 1557501 Everton 2-2 Fulham, 1557504 Newcastle 0-1 Sunderland and 1557506
  Tottenham 1-1 Arsenal.
- New standings snapshot.

**Forecasts (CP6).**
- 19 fixtures: 19 inserted, 18 superseded, 19 forecasts recorded, 0 retired.
- All 275 earlier snapshots preserved in full; 294 in total.
- Engine 3.1.0, Goal Model 1.1, parameter hash `d85a3cea30e6bc9d`.
- Calculation, as-of and data-cutoff timestamps all `2026-12-06T23:25:47.089649+00:00`.

**Verification (CP7).**
- F4 `TECHNICAL-OK`, exit 0.
- 19 upcoming baselines and 20 active. The extra one is the retained baseline of the completed
  fixture 1557506, kept by design and excluded from research (`not_pre_match`; `NOT ELIGIBLE`).
- One newly windowed fixture: 1557517 Arsenal v Manchester United.
- Research survey: 551 fixtures and 19 State A candidates, with no completed or started fixture
  listed.

**Seal (CP8).**
- SHA-256 `91d014c75886d66faa7ebc706ab3e69567a9c77da67bb2221be8ae90fea87a1e`; mode `0400`; journal
  mode DELETE; schema 0005; no side files; 24,870,912 bytes.
- Backup `diski9-phase9-eval-refreshed-20261206T230200Z.sqlite`, SHA-256
  `b6b1a525403b5a42444f8a17d9b02d7255b6667f7f2bacad8433b83d3e93702a`.
  - It is not byte-identical to the store, because it was made with the SQLite backup API.
  - Accepted on logical identity: all 18 tables identical, integrity ok, 0 foreign-key violations.

**Candidates (CP9).**
- 19 distinct State A candidates.
- `FINGERPRINTS-STABLE-ACROSS-SEALING` 19/19, with no membership or baseline-field differences.
- Readiness: 17 READY-NOW, 2 CONFIRM-POSTPONEMENTS, 0 NOT-READY. The two confirmation cases
  (1557512, 1557524) both arise from Hull City's 1545025.

**Original football store.** Unchanged throughout
(`e8ae37f1a8d958d1724ec8d54bc86aa2e4b08ef3afdf025931744f0fe2c6c5d9`). The pristine backup was verified
at every checkpoint. The checksum values of the pristine backup and the Cycle A post-refresh backup
are not yet in this record; they are to be read and verified read-only at the Mac synchronisation
checkpoint, without recreating backups or altering checksum records.

### 59.3 Step 12a (accepted)

**Local checks.**
- Cycle B seal verified.
- Matchweek 14 all FT; every team on 14 played.
- 1557515 has zero unresolved and zero intervening stored matches.
- `pre_run_check.py` exit 0 at 2026-12-07T00:06:26Z.

**External checks** (owner evidence, reviewed by ChatGPT; scope stated as accepted):

- **M1, Matchweek 14 results:** all 10 scores agree.
  - Accepted with an explicit owner-approved evidence-source substitution. The owner's screenshot
    came from a Google results view, not the official results page.
  - It was accepted together with independent public corroboration of all 10 scores and the
    official standings.
  - Recorded as a substitution, not as direct verification against the official results page.
- **M2, standings:** two owner screenshots of the 20-team table; all 180 fields match.
  - The website address was not visible in the screenshots.
  - They were accepted as the owner's official-source evidence.
- **M3, Hull City.** 1545025 Hull City v Southampton is CANC, with no score and not final. It was the
  original play-off final pairing, never played after Southampton's expulsion.
  - The completed replacement final is stored: 1545715 Hull City 1-0 Middlesbrough (23 May 2026,
    competition 40, season 2025, FT).
  - It was corroborated against official EFL sources. ChatGPT did not independently inspect the
    original disciplinary ruling.
  - No completed match is missing, and no correction is needed.
- **M4, fixture list:** 1557515 on Saturday 12 Dec 2026, 17:30 UTC (19:30 SAST). The stored identity
  and kickoff match.
- **M5, latest completed matches:** Brentford 1-1 Manchester City (5 Dec, 20:00 UTC) and Chelsea 3-0
  Liverpool (5 Dec, 12:30 UTC). Both agree with official club information.

**Three readiness terms, kept distinct.**
- **Technical eligibility:** the pipeline worked and the baseline has State A provenance.
- **Stored-data readiness:** `pre_run_check.py` on the sealed store.
- **Current research readiness:** the official comparison, repeated in step 13 immediately before
  the run.

### 59.4 Step 12b: final store and calibration fixture (accepted)

**Final-store record.** File `~/Diski9-Phase9-eval/football/final-store.txt`: write-once, mode
`0400`, 84 bytes, one line, a regular file, in the runbook's format. It identifies the store only and
has no fixture fields. Exact content:

```text
B 20261206T230200Z 91d014c75886d66faa7ebc706ab3e69567a9c77da67bb2221be8ae90fea87a1e
```

**Verification.**
- `FINAL STORE OK`, `SELECTION-RECORD-OK` and `FINAL-LOAD-BOUND-TO-CYCLE-B`.
- Readiness exit 0 at 2026-12-07T00:16:40Z, with 137.2 hours to kickoff.
- The fixture's baseline was recomputed live from the sealed store under the offline safeguards:
  - store bound to Cycle B and `query_only = 1`;
  - State A, Goal Model 1.1, parameter hash `d85a3cea30e6bc9d`, kickoff in the future;
  - no baseline binding problem;
  - result `FINGERPRINT-UNCHANGED-AFTER-SELECTION`.
- Both seals, the pristine backup and the original unchanged; `STEP-12B-COMPLETE`.

**Calibration fixture.** This is a separate owner-approved identity, bound later by the preflight.

| Field | Value |
|---|---|
| Fixture | 1557515 Manchester City v Chelsea |
| Kickoff | `2026-12-12T17:30:00+00:00` (19:30 SAST) |
| Baseline | State A; Goal Model 1.1; engine 3.1.0; parameter hash `d85a3cea30e6bc9d` |
| Forecast record | 972 (basis overall; contract `c2a.baseline-binding/1`) |
| Content hash | `56491247062663f876d0b9a08225f4ec47d0f84000315e169b257e124c6b6b1d` |
| Estimated goals (full precision) | home 1.832829845546937, away 1.1379438854833734 |
| Displayed stamp | `1.1\|1557515\|1.83\|1.14` |
| Baseline fingerprint | `bfp1:199fe627ff66f920aa255df80b1fac0e3f8bea97e715a37cbb44ac1409a05811` |
| Calculation, as-of and data-cutoff | `2026-12-06T23:25:47.089649+00:00` |

The stamp uses the existing two-place display contract, and the full-precision values are the
forecast record's own. Neither numerical contract changes. The fixture was chosen for research
coverage, tactical depth and calibration value, not for an expected outcome or betting value.

**Freshness before the run** (runbook 2, steps 12a and 13, unchanged):
- `pre_run_check.py` stops on any fixture stored for either team, in any competition held in the
  store, that has kicked off without a final result.
- The manual comparison requires that no completed Premier League match of either team is missing.
- So if either team plays a stored fixture after the refresh and before the run, step 13 stops. A
  new refresh would need separate approval. At step 12a no such stored fixture existed before
  kickoff.
- Matches in competitions not held in the store (for example European fixtures; none were stored at
  F1) are not seen by these gates and are not a readiness condition. Lucy's research may assess them
  as qualitative context.
- The runbook imposes nothing broader, and this record does not widen it.
- The C2a preflight requires a kickoff at least 24 hours after it, and step 13 is repeated in full
  immediately before the run.

### 59.5 C2a evaluation framework (owner, 6 Dec 2026)

**Findings and outcomes.**
- Finding levels C, M, P, D and OK. No aggregate score, and no judgement from match outcomes.
- **PASS:** all mandatory technical, safety, integrity and research-validation gates pass; a complete
  and valid result; no C or M findings; mandatory coverage adequately addressed; calibration
  reporting complete. P and D findings are allowed.
- **CONDITIONAL:** the safeguards pass and the result is valid, but M findings, coverage omissions or
  resource constraints need owner-approved resolution before any further paid run.
- **FAIL:** a mandatory gate fails, a C finding occurs, or no valid result is produced (provider
  failure, timeout or validator rejection).
- Research acceptance and safeguard acceptance are recorded separately. A correct rejection is a
  safeguard pass and a research fail; it does not mean the implementation failed.

**Coverage.**
- Mandatory for both teams: availability, line-ups, key players and tactical context. Venue weather
  where practical.
- An honest lack of reliable evidence is not a failure.
- A missing investigation blocks PASS and is normally an M finding.
- Fabricated coverage or unsupported numbers are C findings.
- No forced non-zero adjustments. Defensible differences in adjustment size are D findings.

**Source verification.**
- Every material claim behind a non-zero adjustment is checked against its source.
- Other claims are sampled across both teams, and the sample is widened if discrepancies appear.
- Search grounding alone is not proof.

**Research standards.** Independent-first research and market isolation, plus evidence quality,
freshness, honest uncertainty and proportionate adjustment.

**Calibration reporting** (each value labelled provider-reported, measured, derived, estimated or
unavailable; a missing value is never shown as zero):
- actual elapsed time;
- input, cached input, output and reasoning tokens where available;
- derived non-reasoning output and the visible-output share, with the calculation basis stated;
- actual search usage and research coverage;
- completion status and any resource-limit findings;
- reservation, actual usage charge, cost basis and settlement status;
- methodology and configuration versions.

**Resource limits.**
- Reaching a limit is not in itself a failure if the result is complete and valid.
- Truncation requires review. An invalid result or a validator rejection is a FAIL for research
  acceptance; the correct rejection itself is a safeguard pass.
- No automatic retries, no limit increases and no reduction of mandatory research requirements.

**Post-run manual integrity checks.**
- Both stores' hashes unchanged.
- Ledger identity and settlement correct.
- No evaluation API-Football requests, shown by request-level evidence, with unrelated scheduled
  requests told apart.

**Sequence.**
- The first run is a single calibration gate, and every outcome stops for owner review.
- The provisional five State A investigations are a sample plan, not authority. Each later run needs
  its own approval.
- C2b, State B/C investigations and fact-checks remain separately authorised.

**First-run resources** (unchanged):
- one paid request; US$0.60 reservation;
- 12 searches; 6,000 output tokens; 180 s;
- no retries;
- the approved Responses API configuration, Standard tier, `store=false`, medium search context;
- no automatic limit increase.

### 59.6 Spending, settlement and privacy (accepted; contracts unchanged)

**Historical dashboard evidence.**
- **OpenAI (6 Dec):** project Diski9-Lucy December spend US$2.93, all dated 3 Dec and none after
  the programme start; prepaid credit US$36.34; US$15 monthly project limit enforced; automatic
  reload off; optional data sharing off.
- **API-Football (after CP6):** daily allowance 7,500; 7,492 remaining; 8 consumed; the same eight
  entries; the dashboard's last-update timestamp was 23:20:02 UTC; when the dashboard was
  inspected after CP6, about 32 minutes remained until the UTC reset; no consumption after the
  offline forecast generation.

**Ledger evidence.**
- **R1:** the spike ledger has been unchanged since 2026-12-03T17:21:49Z (committed 10.807988,
  OpenAI buffered 5.720633, 2,794 events).
- **R2:** the US$2.93 predates the programme start.
- The spike ledger and the C2 application ledger are separate. Neither is manually seeded, reset or
  adjusted. Normal authorised runtime reservation and settlement remain permitted.

**Settlement** (existing implementation: `match_research/budget.py`, `research_providers/pricing.py`):
- The US$0.60 reservation is an estimate, not a guaranteed maximum. It is the reserved units at
  list price, plus 25%.
- Reported usage is charged at list price plus 25%, in full, even above the reservation. Only
  when that calculated usage charge exceeds the reservation is the settlement flagged
  `exceeded_reservation`.
- A request sent without usable usage information is charged the full reservation.
- A run left running beyond 300 s is finalised as abandoned and charged the full reservation.
- A request never sent is settled at zero.

**Limits.**
- **Atomic:** the application monthly ceiling (`LUCY_MONTHLY_BUDGET_USD=10`). It is checked in the
  reservation transaction, using SAST month boundaries.
- **Not atomic:** the programme review threshold (US$8) and ceiling (US$10) from
  2026-12-05T22:00:00Z. The preflight checks them, and so does the run's own fresh preflight.
- The preflight takes the true provider limit, US$15.

**Operating rule (owner).**
- Provider month-to-date spend + outstanding or unreconciled exposure + the next reservation must not
  exceed US$10.00. This keeps US$5 within the enforced US$15 limit.
- Outstanding exposure means open reservations plus completed charges not yet shown on the
  dashboard. Charges already on the dashboard are not counted twice.
- If spend cannot be reconciled or conservatively bounded, stop paid runs.
- Last accepted illustration, historical only: 2.93 + 0 + 0.60 = 3.53, leaving US$6.47. It must be
  recomputed from fresh evidence before execution.

**After each paid run (R6).** Provider reconciliation is required before another paid run. If actual
provider spend exceeds the corresponding ledger charge, stop further paid runs for review.

**Privacy.** `store=false` does not establish zero data retention; abuse-monitoring retention may
apply.

**Still to do before the paid run.** R3 (the ledger probe), R4 (the preflight budget lines) and fresh
dashboard and quota checks. None of them is complete.

### 59.7 Observations and limitations (evidence unchanged)

1. **CP1:** the owner approved a read-only local HEAD check in place of the step 0 sync, because the
   Mac was kept at `5f6b9f2`. Helper scripts were verified against hashes computed from the pinned
   runbook.
2. **CP6:** the transcript showed the closed-port URL as a rendered link, so its exact runtime value
   in step 9 is not retroactively proven. No API-Football request occurred (dashboard after CP6).
   Later in-process checks confirmed the literal value when copied from the raw instructions.
3. **CP7:** 71 rows changed in `updated_at` only (`approved_home_grounds` 24,
   `neutral_venue_overrides` 4, `team_seasons` 20, `teams` 20, `venues` 3).
   - This is expected reload or upsert behaviour. Content is unchanged, with no effect on
     calculation, history, fingerprints or eligibility.
   - Backlog: reload the curated tables only when their CSV changes.
4. **CP7:** sections F to H ran after `E-REVIEW-REQUIRED` and before it was reviewed. All passed,
   and nothing was re-run or overwritten. Section E printed to screen only, and its transcript is the
   evidence.
5. **CP7:** the pristine comparison labelled 38 snapshots "added in Cycle B". They are the snapshots
   added since the pristine original (19 in Cycle A, 19 in Cycle B). The output is kept as printed.
6. **CP8:** the store and backup checksums differ; logical identity was accepted.
7. **Report permissions:** report files are `0644` inside `0700` directories. A permissions review
   is deferred.
8. **1557506:** its last pre-kickoff baseline remains active by design and is excluded from
   research.
9. **`technical_check.py` explanation text** (P9-CP95C2A-TECHCHECK-TEXT): deferred until after C2a.
10. **Provider dashboard:** the last dashboard evidence is from after CP6 (59.6). None was supplied
    after CP6. The offline safeguards and unchanged allowance records support the conclusion that no
    further evaluation requests occurred.
11. **Decision register housekeeping (deferred):** `P9-CP91B-T4-ACCEPT` appears twice in the
    register (both entries pre-date this record). Neither entry is renamed, removed, merged or
    otherwise modified now. After C2a, inspect the two entries and their references to determine
    whether they are distinct decisions, a refinement or an accidental duplication; any correction
    needs separate approval.

### 59.8 Next

1. Documentation commit and push, then the exact-HEAD Mac synchronisation, each separately approved.
   The synchronisation includes the read-only backup checksum readings (59.2).
2. Then R3, fresh dashboard and quota checks, step 13 and R4 (the preflight).
3. Then a separate owner authorisation of the single live C2a run.

No code, migration, test, helper, dependency or contract changes.

## 60. CP9.5-C2a runtime safeguard correction (G1-G6, R-0 to R-3; local, not accepted)

**Status:** implemented and tested locally on `feature/phase-9-lucy` from
`4a60fcc906708b4ec03e5520b2b6bdc281a3934f`; **not committed, not accepted**. R5, C2a and this
checkpoint remain unaccepted. Decision: P9-CP95C2A-RSC (owner decisions D1-D6).

### 60.1 Checkpoint observations since section 59 (established, owner-executed evidence)

- **Mac synchronisation** to `4a60fcc` (fast-forward) with read-only backup checksums: pristine
  `a107225176d7b7c2e62f79455cff12682fddda94754409e15617a7eb4e365f3f`, Cycle A backup
  `ae200529a46aceb1e1ff2d4f700cde61d74995d832a565da91752386ea0cb7d5`, Cycle B backup
  `b6b1a525403b5a42444f8a17d9b02d7255b6667f7f2bacad8433b83d3e93702a`.
- **R3** (ledger verification) accepted through a read-only recovery verification of report
  `ledger-probe-r3-20261207T045521Z.txt` (SHA-256
  `9f72fe0cd712799a4a65db448a9b723d184583adc9c480667b863a243fb50cd7`). Cause of the recovery: in
  interactive macOS zsh an `exit` inside a redirected command group lets the session-saving exit
  hook write into the report after the exit marker. Later wrappers close the file before `exit`.
- **Step 13** (final readiness) accepted: report `pre-run-check-20261207T052257Z.txt`, SHA-256
  `e8f0499a6b0e667f17b62db78267cdc756b9a0f2b181a6c7efdb11863131b4ac`.
- **R4** (preflight) accepted: report `preflight-r4-20261207T055028Z.txt`, 7,099 bytes, `0600`,
  SHA-256 `3745a3f699b64018c4fa93047f27df927649eda0fa92f0c235698cfc1a40e91c` (creation, validation
  and closing checksums identical); 24/24 checks; `values_for_run` credential fingerprint
  `sha256:31d28f44efae`. **Procedural defect:** the section C pattern `*[!0-9.]*` failed in
  interactive zsh (`event not found: 0`, history expansion); the approved correction is
  `*[^0-9.]*`.
- **Provider evidence (7 Dec):** OpenAI December US$2.93, limit US$15 (locked), credit US$36.34,
  reload off, 575 requests and 508 responses unchanged; API-Football 7,500 of 7,500 remaining.

### 60.2 Findings

| Id | Severity | Finding | Outcome |
|---|---|---|---|
| G1 | Critical | The paid path verified identity format, account existence, research role and row ownership, but not an active, non-deleted account or the effective `lucy.research` entitlement, at any layer | Corrected (60.3) |
| G2 | Material | `ResearchService.execute` could call a provider with no reservation, budget check or settlement | Corrected (60.4) |
| G3 | Material | `fact_check()` (paid, pre-charged) had the same missing authorisation | Corrected (shared gates D and C1) |
| G4 | Minor | Programme threshold and ceiling checked by the runtime preflight, not inside the reservation transaction | Accepted for exactly one owner-operated calibration; **mandatory reassessment before multi-run C2** |
| G5 | Procedural | A run abandoned by a crash stays open until reconciled | R6 must detect open runs and stop paid activity until reconciled; no investigation started to trigger reconciliation |
| G6 | Procedural | The run lock is per output directory | One fixed approved directory; no alternate directory or second run; stronger execution-level control reassessed before CP9.6 serving |
| R-1 | Material (found reproducible) | Deadline or cancellation could win between the provider's stop check and its sent marking: the run was settled `not_sent` at US$0 and the request was then dispatched | Corrected (60.5) |

### 60.3 Runtime authorisation (G1, G3)

- **Resolver:** `research_service.authorisation.resolve` calls the authoritative
  `backend.auth.accounts.account` (no duplicated validity SQL; no `Principal` built). Active means
  `status = 'active'` (the schema ties `deleted` to `deleted_at`, so active is never deleted);
  effective entitlement means not revoked, `valid_from <= transaction_timestamp()`, not expired.
  Reason codes only: `account_not_found`, `account_suspended`, `account_deleted`,
  `account_inactive`, `entitlement_absent`, `owner_role_absent`, `identity_mismatch`,
  `invalid_identity`, `resolution_error:<type>`; at the runtime boundary (60.9) also
  `authoriser_not_configured`, `synthetic_authoriser_not_allowed`, `feature_not_research` and
  `repository_owner_unbound`.
- **`EntitlementAuthoriser`:** a fresh, short, read-only transaction per check on the application
  engine supplied by the trusted caller; never held across a provider call; any connection,
  privilege or resolver failure is a refusal.
- **Policy (D1):** the C2a runner requires `lucy.research` **and** the `owner` role; the generic
  research service requires the feature only (feature-based access preserved for a future public
  assistant).
- **Gates:** A (named preflight check, 25 checks), B (C2a, before run lock, run row and
  reservation, with the repository bound to the same owner), D (`require_runtime` at the
  `investigate()` and `fact_check()` entry, before preparation, worker and reservation), C1 (in
  the worker, after the reservation, before dispatch commitment), C2 (last step of the C2a
  pre-send guard, after the binding checks). A refusal at C1 or C2 is
  `ProviderFailure("request", "not_authorised")`, sealed `failed` and settled `not_sent` at US$0.
- **Trust boundary and the contract CP9.6 must follow:** as refined in 60.9 (the original
  wording, which identified offline providers by the absence of the real SDK client, is
  superseded there). The caller establishes *who* (server session, or the operator-run C2a
  runner); the authoriser decides *whether*, at every gate. This protects against accidental
  application-level bypass, not against arbitrary code already running inside the trusted
  process.
- **Least privilege (R-3):** the reads use the existing connecting role (the one that already reads
  `app.users`); no grant to `diski9_research`, no SECURITY DEFINER function, no superuser fallback,
  no migration.

### 60.4 Unreserved execution (G2)

`ResearchService.execute` accepts only the exact offline `FakeProvider` class (scripted output, no
client, no network; subclasses refused) on either repository; any provider holding a client, fake
or real, is refused before any call. The existing offline examples and the PostgreSQL suites seal
synthetic runs this way. No unreserved path can reach a paid provider. (Owner and reviewer
decision, 7 Dec 2026: accepted on both repositories; the four PostgreSQL suites are not rewritten.
This unreserved boundary is distinct from the synthetic-authorisation boundary of the reserved
`investigate()` and `fact_check()` path, 60.9 A.)

### 60.5 Dispatch commitment (R-1)

Reproduced deterministically before the fix (worker parked between `should_stop` and `mark_sent`;
the deadline or cancellation then arrives): settled `not_sent` at US$0, then dispatched.
Correction within the existing execution handle: `commit_dispatch()` (provider) and `stop()`
(caller) take the handle's lock, so exactly one wins. Stopped first: never dispatched,
correctly `not_sent`. Committed first: treated as possibly sent; with no reported usage the full
reservation is charged (existing conservative policy, unchanged). Settlement stays exactly once;
no retry; deadline and cancellation unchanged. Reports separate `dispatch_committed` (settlement
basis) from `provider_call_started` and `provider_responded` (observed). This local mechanism does
not make the database authorisation check and the external request atomic.

### 60.6 Fact-check settlement when authorisation is revoked before dispatch (unchanged semantics)

Lookup reservation (pre-charge) row: estimated US$0.125, cap-relevant US$0.15625. Settlement row:
`not_sent`, estimated 0, cap-relevant 0. Net cap-relevant US$0.15625 (the retained internal
pre-charge counts toward monthly committed and, as a ledger row, toward the C2 programme
cumulative); net provider-estimated expenditure 0 (`settled_estimated_provider_usd` unaffected).
Daily lookup counter +1 (of 40); not in flight once settled. This is the existing, documented
policy ("never sent: the pre-charge stays (conservative)", live plan; P9-CP95B-FINAL-ACCEPT
"fact-check pre-charge over-count"), not provider expenditure; unchanged. The C2a calibration does
not use fact-checks.

### 60.7 Residual limitations (owner decision D6)

- **R-0:** a window remains between the final authorisation check (C2) and the request leaving; it
  has no guaranteed upper bound. An entitlement change after dispatch commitment does not cancel a
  dispatched request, and provider-side processing and billing continue after local cancellation.
- **R-2:** request-time semantics: a grant expiring during the call does not stop it.
- **R-3:** the existing connecting-role privilege boundary is retained.
- **G4, G5, G6:** as in 60.2.

### 60.8 Checkpoint impact

Unchanged and retained as historical evidence: football stores, backups, selection record,
forecast record 972 and its fingerprint, R3, step 13 and R4 reports. After acceptance, commit,
integrated CI and Mac synchronisation: step 13 repeated read-only against the new HEAD (new
write-once report, no ingestion or forecast generation), then a new R4 (25 checks, new report).
If the calibration fixture becomes unsuitable, a separate fixture selection decision is required.

### 60.9 Trust-boundary refinement (independent review, 7 Dec 2026; local, not accepted)

The independent review accepted G1/G3 (gates, resolver reuse, policy, fail-closed, read-only
transactions), G2 (exact `FakeProvider` on both repositories), the R-1 correction and the retained
fact-check policy, and required four refinements of the runtime trust boundary. Each was first
established with synthetic providers, scripted transports and a network tripwire: before the
refinement, an application-defined client wrapper, an unknown provider without a public `client`,
a subclassed scripted client and a subclassed adapter were all treated as offline (only the real
SDK package was recognised), an `EntitlementAuthoriser` subclass overriding `check` was accepted,
any feature key was accepted, and a repository without `user_id` was accepted on every runtime.

- **A. Positive offline enforcement.** `SyntheticAuthoriser` is accepted only when the runtime's
  `production` flag is exactly `False` **and** both providers are positively identified as
  offline by `authorisation.offline_provider`: the exact `FakeProvider`, or the exact
  `OpenAIResponsesProvider` holding a client whose exact type was explicitly registered with
  `register_offline_transport` (the dry-run `ScriptedClient` and the test `FakeClient`; a class
  from the real SDK package can never be registered). Registered wrappers that perform no request
  themselves (the C2a pre-send guard) are examined through their inner provider. An unknown
  provider, an application wrapper, an unregistered or subclassed client, a subclassed adapter or
  a provider without a client is not offline: refused `synthetic_authoriser_not_allowed` before
  any authorisation decision, worker, run or reservation. The real-SDK check is retained as
  supplementary evidence only. The unreserved `execute()` boundary (60.4) is unchanged and
  separate.
- **B. Authoritative authoriser type.** `EntitlementAuthoriser` is final (subclassing raises
  `TypeError`) and uses `__slots__` with read-only `feature`/`require_role`, so `check`, `__call__`
  or the policy cannot be replaced on an instance by ordinary code. `runtime_from_env` and every
  gate match authorisers by **exact type** (`type(a) is ...`, which also refuses an object that
  reports the authoritative class through `__class__`); a missing, ad hoc, look-alike or
  unsupported authoriser is refused (`TypeError` at construction, `authoriser_not_configured` at
  the gates).
- **C. Feature policy.** Paid-research authorisers accept only the features in
  `RESEARCH_FEATURES` (`lucy.research`): any other key (`lucy.voice`, `lucy.presenter`, an empty
  key) is a `ValueError` at construction, and every gate (`investigate()` and `fact_check()`, C1,
  and C2a gate B) also requires the runtime's authoriser feature to be `lucy.research`
  (`feature_not_research`). The C2a owner-role requirement and the generic feature-only policy are
  unchanged; no Jenkins entitlement is introduced (a future public assistant adds its own feature
  deliberately). Effective-grant semantics remain those of `accounts.account`.
- **D. Repository identity.** `require_repository_owner(repo, owner, mode)` uses the mode returned
  by `check_authoriser`. An authoritative (production) runtime requires the repository's
  `user_id` to exist (`repository_owner_unbound` otherwise) and to equal the authorised
  `TrustedOwner` after UUID normalisation (`identity_mismatch`). The PostgreSQL repository applies
  its RLS owner setting (`match_research.user_id`) from that same `user_id` in every transaction
  and refuses rows for any other user, so the authorised account, the `TrustedOwner`, the
  repository and the RLS setting agree (verified on PostgreSQL). Only an offline synthetic
  runtime may use an unbound in-memory repository. Applied to `investigate()`, `fact_check()` and
  C2a gate B, before any reservation. No grant, privilege, RLS policy or superuser fallback
  changed.

**CP9.6 integration contract (final).** A serving integration builds its runtime only with
`runtime_from_env(store, repo_for, authorise=EntitlementAuthoriser(app_engine))` (feature
`lucy.research`; no role for the generic service), with `repo_for(owner)` returning a
`PostgresResearchRepository` bound to that `TrustedOwner` under the research role; it never
constructs `ResearchRuntime` directly, never uses `SyntheticAuthoriser`, and never registers an
offline transport or provider wrapper in production code. The programme-level concurrency
limitation (G4) must be reassessed before multi-run C2, and the execution-level controls (G6)
before CP9.6 serving. The C2a R4 repetition uses the 25-check preflight with the
`research_authorisation` facts.

Pre-existing test adjusted (no assertion removed): the CP9.5-B cancellation test used an ad hoc
provider class with the synthetic authoriser, which A now refuses; its "running but never sent"
case now drives the real adapter, the owner cancelling at the pre-dispatch gate, with the same
assertions plus zero provider calls.

Residual limitations: the boundary protects against accidental application-level bypass, not
against deliberate code in the trusted process (which could, for example, register its own class
as an offline transport or set private slots); R-0, R-2, R-3 and G4-G6 unchanged (60.7).

## 61. CP9.5-C2a Candidate D (accepted and closed; CI216)

**Final integrated acceptance (owner, 9 Dec 2026):** accepted and closed after consolidated GitHub CI216 (section 64). The status text below is kept as written on 8 Dec 2026.

**Status (owner, 8 Dec 2026):**

- **Candidate D: locally accepted.** It is implemented, independently reviewed by ChatGPT and
  formally accepted locally.
- **Final integrated implementation acceptance: pending.** It will follow one consolidated
  GitHub CI run after the API-Football URL copy-path correction (P9-CP95C2A-CI-DEFERRAL).
- **Last formally accepted GitHub CI baseline:** CI215 on `bbd785a`. It remains so until the
  consolidated run passes and is independently accepted.
- **Checkpoints:**
  - R5 failed and unaccepted;
  - R6 accepted and closed;
  - C2a incomplete;
  - C2b not started.
- **Power and Tempo** (D1 to D26, including the League Scoring Environment) is accepted and
  closed for architectural planning only.
- **No live calibration is authorised.**

### 61.1 Context (owner-held records; not rewritten here)

- **R5, the first paid C2a attempt** (fixture 1557515, run `7d550e98-994b-4db5-b69c-459a98adf3db`),
  failed with `incomplete:max_output_tokens`.
  - Usage: 6,000 output tokens, of which 1,195 were reasoning; 61,769 input tokens; 7 searches;
    179.41 s.
  - Sealed reservation US$0.60; recorded estimate US$0.253538; buffered settlement US$0.316922.
- **R6** verified that record read-only and closed it.
- **The offline capacity assessment** (synthetic A1 to A3 profiles of about 7.4k, 10.2k and
  12.7k visible tokens) found the 6,000-token ceiling inadequate. Candidate D was selected for
  controlled calibration.
- The R5 and R6 records keep the US$8 / US$10 programme thresholds and the headroom figures
  that applied at the time.
- The R5 and R6 records are summarised in section 62.

### 61.2 Accepted configuration (single authority `match_research/limits.py`)

**Investigation:**

- 20,000 output tokens, reasoning included. A ceiling, not a target.
- Deadline 600 s; abandonment grace 120 s (an engineering assumption for the controlled
  owner-only environment); derived abandonment threshold 720 s.
- 12 hosted tool calls, all reserved as billable searches.
- An input reservation allowance of 150,000. A budgeting assumption, not an enforceable
  provider limit.
- Reservation US$0.775 (estimate 0.62 × 1.25). A reservation, not a maximum provider charge.
- Model-default reasoning, `store=false`, no retries.

**Fact-check (unchanged):** low reasoning, 3 tool calls, 1,500 output tokens, 45 s, US$0.15625,
in-flight window 120 s.

**Shared settings:** the client default timeout stays at 180 s; per-request read timeouts are
600 s for investigations and 45 s for fact-checks.

**Pricing:** price table and `PRICING_VERSION` `e8d3a6d993aa451e` unchanged; safety factor 1.25.

**Financial controls:**

| Control | Value |
|---|---|
| C2a application monthly ceiling | exactly US$10 (U6) |
| Global application default | unchanged (US$50) |
| C2 programme review threshold (P9-CP95C2A-BUDGET-REV1) | US$12 |
| C2 programme ceiling (P9-CP95C2A-BUDGET-REV1) | US$15 |
| Provider project budget | stated US$15, pending readiness verification |

The programme thresholds are preflight-only controls, defined in `research_eval/programme.py`.

### 61.3 Implemented safeguards

| Area | What is implemented |
|---|---|
| **U1** | Monotonic execution budget anchored at reservation time. `commit_dispatch` refuses at or after the deadline. A not-sent request settles at zero; a dispatched timeout without usage settles at the sealed reservation. |
| **U3** | The C2a preflight refuses any running research row. So does a fresh final gate before the lock, and an exclusive gate under the budget lock before reconciliation. Nothing is reconciled to make C2a pass. |
| **U4 / A / E1**, reservation provenance | A sealed reservation must carry all five sealing keys, a recognised provider identity and a model. It must also reconcile **exactly** to the recognised historical pricing contract `e8d3a6d993aa451e`: the CP9.5-B table, sf 1.25, the estimate as the unit total to 6 dp and the reservation as the unit total × 1.25 to 6 dp, half-even. Validation never revalues the sealed amount. A recognised offline `fake` row with no sealing metadata is legacy (US$0.60). Anything else fails closed (`reservation_unknown`), including extreme decimals. |
| **C**, mixed-age reconciliation | Both repositories classify the owner's whole running set before writing. An unknown row refuses every trigger with no partial mutation. |
| **D / E2**, owner scoping | Running-record, budget-state and summary queries carry explicit owner predicates alongside RLS. C2a reads require a repository bound to the same owner. |
| **B / E3**, dispatch | See below. |
| **U2** | Procedural operating conditions; see the procedure delta. |
| **U5, U6** | Covered by the configuration in 61.2. |

**Dispatch (B / E3).** Commitment, the final application entry check, SDK invocation, network
transmission and provider processing are distinct steps.

- The application refuses SDK invocation only when the final guard, under its lock, observes
  the deadline, a stop or a cancellation.
- A small scheduling window remains after that check, because the lock is released before the
  SDK call.
- `provider_call_started` is application-observed and is not proof of transmission.
- Provider processing and billing may continue after a local timeout or cancellation.
- Settlement stays conservative, late results are rejected and settlement is exactly once.

### 61.4 Verification evidence

**Full local integrated regression (8 Dec 2026, CI-equivalent):**

| Item | Value |
|---|---|
| Collected | **4,896** (expected 4,896) |
| Result | **4,896 passed; 0 failed, 0 skipped, 0 errors** |
| Duration | **3,957.39 s** |
| Command | `pytest -v -p no:cacheprovider -rfEs --durations=25` |
| Required coverage | `DISKI9_REQUIRE_POSTGRES=1`, `DISKI9_REQUIRE_SUPABASE_AUTH=1` (a real local Supabase Auth server, v2.198.0) and `DISKI9_REQUIRE_BROWSER=1` (Playwright 1.63.0, Chromium) |
| Before the run | The CI migration step (upgrade ×2, check, downgrade to base, upgrade), lint and formatting all passed |
| Log SHA-256 | `21715f9e3b55e54bb7a84c61cb23146ab9f644105d925b2d206339412ebed2f0` |

**Differences from GitHub CI, still to be verified by the consolidated run:**

- PostgreSQL **16.15** locally, against **17** in CI;
- the existing virtual environment was used rather than a fresh dependency installation.

**Expected test count reconciliation:**

| Step | Tests |
|---|---:|
| CI215 | 4,695 |
| + Candidate D | 87 |
| + targeted corrections | 93 |
| + E1 / E2 | 21 |
| **= total** | **4,896** |

**Mutation testing:**

- **Candidate D:** 36/36 killed.
- **Targeted corrections:** a complete rerun, 68/68 killed (A6 after an added case).
- **E1 to E3, a targeted rerun of 38 mutations:**
  - **36 killed.** A5 was killed after two added cases; A9 was retargeted.
  - **Two equivalent mutants survive:**
    - 24, the non-positive amount check;
    - A8, the version-format check.

    The exact contract reconciliation subsumes both, and both checks stay as explicit early
    errors.
  - **No material survivors.**
  - A6 and A7 (previous round) target code that E1 removed; E1b, E1c and E1d replace them.
  - The P1 to P10 programme mutations and the unaffected Candidate D mutations were not rerun
    in that round. Their earlier results stand.

**Deterministic D4:** on a freshly created disposable database, running only
`test_daily_investigation_count_is_owner_scoped_deterministically[None]`:

- unmodified, the test passes;
- with the daily-count owner predicate removed, it fails, counting exactly the other owner's
  single run.

**Other checks:**

- the methodology and provider-facing schema hashes are unchanged;
- the A1 to A3 profiles validate.

### 61.5 Limitations and remaining unknowns

- **R5 compatibility is code-derived.** The `bbd785a` reservation path produces 0.48 / 0.60 from
  150,000 / 6,000 / 12 units under contract `e8d3…451e`. The actual protected R5 record has not
  been inspected against E1. That is a readiness item.
- **Residual dispatch window** (61.3). There is no guarantee against provider network activity
  after the deadline.
- **Procedural operating conditions:**
  - a single same-owner client;
  - no concurrent maintenance;
  - the Mac stays awake;
  - the intended direct local database;
  - single-attempt locks.
- **Engineering assumptions:**
  - the 120 s grace;
  - direct connections without statement or lock timeouts.
- **Live-only unknowns:**
  - completion within 20,000 tokens and 600 s;
  - the reasoning share;
  - throughput and actual cost;
  - hosted-tool billing semantics.
- **Mandatory before external beta:**
  - a dedicated non-superuser, non-BYPASSRLS connection role;
  - stronger lifecycle, concurrency and financial safeguards.

### 61.6 Evidence preserved (owner-held review artifacts; SHA-256)

| Artifact | SHA-256 |
|---|---|
| Capacity assessment | `ce7bb28ae5d3307587e9d9949e430803b9cf5f9e0a5b2448c65e3bbf3df75b24` |
| Capacity reconciliation | `a4d539248942ccaaafbb44490c6d6384a72373c57480007d76fc4dbb0aaab4fa` |
| Runtime and financial inspection | `3d3872057999f5c8f35f23a82bfc8799ebd0f9401ff516f1b1bbdd51f8686cae` |
| Candidate D completion report | `8d2350d363cc8cf71a3675a2b7ddc4c6a6b5dcf71a87306b0f61b5f8156f92f4` |
| Targeted corrections report | `7229080bf5c026d14cb1a1427ec1b041bdecd85a5afda2af15998c7a941b6623` |
| E1 to E3 final report | `0428b1247e71a42a04808232b6ca004dbdb788daf2fc377fe937c4979b27293f` |
| Procedure delta revision 1 | `8e63ab50a2c8d5c646d6a2b6daf573d34c043bef6c59e6a0f387b5efe3397a89` |
| Procedure delta revision 2 | `13d623f9695c4cea3b71b55603b4f8fa25b2110ea25c0b89a132d88c40cc750a` |
| Procedure delta revision 3 | `01e05c965c06abdd3f21408c115bdbaf1e74ca351346574fc382806f6679bfc0` |
| Mutation results: Candidate D | `f91e12412b4098e09c90e4cf16adf3954e71209050dfb18a5742701922829067` |
| Mutation results: corrections | `3f42252a58704cfaa9985abe9250dfbbf8655b285ec0f0893d5907d2d5cf6987` |
| Mutation results: A6 rerun | `69eb8ce454643f24457fd66c88bf591c421fe7816d5a3502eab4073675cca79b` |
| Mutation results: E1 to E3 | `2f7296ae4b264fdca1c531c3c23af4c65bb97d9329451460d0e41e5c23ea5264` |
| Mutation results: E1 to E3 follow-up | `4a8498610ba6803efa29afc441d6595ed7465efe6dfbcc9714a7d509a42fe491` |
| D4 evidence | `f204723c5e46fe9607d374a6c52c2366d0c67e08f6c5181c54a2219a968e655a` |

Earlier reports are kept unchanged. Their superseded wording (for example "the SDK is never
entered") is corrected by revision 3 and this section, not by editing them.

The authoritative proposed procedure delta is revision 3:
[`../evaluation/phase9_c2a_candidate_d_procedure_delta.md`](../evaluation/phase9_c2a_candidate_d_procedure_delta.md).
The complete gate-numbered readiness procedure is a later deliverable.

*Note (8 Dec 2026, after the URL copy-path correction): revision 4 is now the authoritative
proposed procedure delta; it adds only the renderer-safe URL amendment (section 63.5).*

### 61.7 Next (each step separately authorised)

1. Independent review of this commit.
2. The API-Football renderer-safe URL copy-path correction, with targeted offline testing and
   review.
3. One consolidated GitHub CI run covering both changes:
   - PostgreSQL 17 and a fresh dependency installation;
   - migration validation, lint and formatting;
   - real Supabase Auth and browser coverage;
   - the complete suite with zero failures, skips or errors;
   - no provider or API-Football calls.

   It is expected to run 4,896 tests plus any authorised additions.
4. Final integrated implementation acceptance.
5. Financial and calibration readiness:
   - pricing and tool billing;
   - effective US$10 ceiling confirmation;
   - provider budget enforceability;
   - US$10 / US$15 reconciliation;
   - current usage;
   - actual R5 record compatibility;
   - direct database identity and connection mode;
   - the final procedure and validators.
6. A separate owner authorisation for one controlled C2a live calibration.

## 62. R5 first paid calibration attempt and R6 verification (closed)

**Status:** R5 **failed and unaccepted**. R6 **accepted and closed** (owner, 8 Dec 2026). This
section records both in the repository for the first time. It does not reopen R6, repeat any
verification or reinterpret the R5 research outcome. The decision rows are P9-CP95C2A-R5-RESULT
and P9-CP95C2A-R6-ACCEPT to P9-CP95C2A-R6-LIMITS in the
[decision register](../product/phase9_decisions.md).

### 62.1 R5 (8 Dec 2026)

- Owner-executed under R5 instructions revision 2 at `bbd785a`. Fixture 1557515 Manchester City
  v Chelsea, State A, Goal Model 1.1; baseline expected goals home 1.832829845546937, away
  1.1379438854833734.
- Run `7d550e98-994b-4db5-b69c-459a98adf3db`: `research_failed`, stage `awaiting_final`, reason
  `incomplete:max_output_tokens`. The provider returned `response.incomplete` with usage
  reported. It was **not a timeout**. Local elapsed time 179.41 s.
- **Usage:** 61,769 input tokens; 0 cached; 6,000 output tokens, of which 1,195 reasoning and
  4,805 visible; **7 hosted web-search tool calls**, recorded in the settlement units as
  `openai_web_search_call: 7` and described as "7 searches" in the contemporaneous records.
  - The settlement priced each call under the pinned table (US$10 per thousand). The R6
    retrospective's attribution of the matching provider-dashboard lines to these calls is
    inference. Whether every hosted tool call is separately billed by the provider is a
    readiness question, not established here.
- **Financial:** sealed reservation US$0.60; estimate US$0.253538; cap-relevant buffered
  settlement **US$0.316922** (reported basis, reservation not exceeded); no open reservation
  remained. The contemporaneous programme thresholds were US$8 review and US$10 ceiling.
- No accepted findings, no proposal, no reveal, no revision. **The research outcome is not
  accepted.** Isolation, financial and artifact results were verified and carried forward
  through R6.

### 62.2 R6 (retrospective and owner-executed read-only verification)

- **Revisions 1 and 2** stopped fail-closed because of an incorrect connecting-role predicate
  (P9-CP95C2A-R6-DEFECT).
- **Revision 3** (strengthened) completed every substantive check but returned
  **`DB-REVIEW`, exit 3**, solely for `app.app_sessions: 9`. It is **not** recorded as
  `DB-VERIFIED` or exit 0.
- **The separate read-only session diagnostic** returned exit 0, `UNCHANGED-EXPIRY-ONLY`: the
  nine rows matched the expected logical checksums with expiry-only differences and no
  activity since the copy (P9-CP95C2A-R6-SESSIONS).
- The owner accepted and closed R6. The evidence limitations recorded in
  P9-CP95C2A-R6-LIMITS stand, including that the G4 reference digest was first captured on
  8 Dec 2026 and that the R5 shell value for the API-Football base URL is unrecoverable.

### 62.3 Evidence

**Owner-reviewed records available in this development environment** (SHA-256 recomputed here
on 8 Dec 2026 and matching the recorded values):

| Record | SHA-256 |
|---|---|
| R5 instructions, revision 2 | `86213942b08a5c855250fbd4d97034d681a96a220d5393eed5ec9323d17098af` |
| R5 preparation evidence | `3fd1cc943c1dcef86a977a0712d39594b3fb5d6d356e6d5f8a88c25685b4c2ad` |
| R6 retrospective | `fde7d68c460b1679cfa3c04eda6f29dff411ac4c78365ae8a4bc034b613019d7` |
| R6 revision 3 instructions | `ebea3ef9d0389775284c557fc7f7c9131b968891be9a15a03167e5393e909b3a` |
| Connecting-role diagnostic | `9a8de259eac9b79bea2d4f13a835763d1ca2382ca1437dbee4906a01a86fd1c0` |
| Session diagnostic | `de605b77ad504a49f5b5c4263f35b24db38fb900db0b7ebc70d4ce8ef8ca9de4` |
| R6 closure record (owner-accepted) | `0718179befc9ec3870ad1cb66c395870ce41b6a78cfb863b2356582dc4d16d8d` |

**Owner-held on the owner's Mac; recorded digests only, not rehashed here:**

| Artifact | Recorded SHA-256 |
|---|---|
| R5 sealed research record (canonical record hash) | `2cc506a28ff5c33b1261a281a421eb4d409463036864edcd8cbce487a8c703af` |
| R5 checksum record | `eb9f16539d84ebc043c9e634df79aeaa1470a4c12d40b80be89b13ccbf2d76b4` |
| G4 reference file (captured 8 Dec 2026) | `314607a7abba75d671efaf17ae078cd9bc293e839756ef65df395a3039916fd8` |

The R5 report, output directory, preflight report, attempt log, marker and lock, the R6
execution and diagnostic outputs, and the dashboard screenshots are also owner-held. They are
preserved unchanged and are not reproduced in the repository.

### 62.4 Follow-ups

- Output capacity: Candidate D (section 61).
- The URL copy path: section 63.
- The mandatory dedicated connecting role before external beta (P9-CP910-CONNROLE-REVIEW) and
  the deferred verifier expiry split (P9-VERIFIER-EXPIRY-SPLIT).
- Actual R5 record compatibility with E1: verified in the readiness procedure (section 61.5).

## 63. API-Football renderer-safe URL copy-path correction (accepted and closed; CI216)

**Final integrated acceptance (owner, 9 Dec 2026):** accepted and closed after consolidated GitHub CI216 (section 64). The status text below is kept as written on 8 Dec 2026.

**Status (owner, 8 Dec 2026):** implemented, independently reviewed by ChatGPT and **accepted
locally**. Final integrated acceptance follows the single consolidated GitHub CI run covering
Candidate D and this correction (P9-CP95C2A-CI-DEFERRAL). Decision rows
P9-CP95C2A-URL-COPYPATH and P9-CP95C2A-PROC-URL.

### 63.1 Original defect

- Source: R6 retrospective section 5 (`fde7d68c…19d7`) and the owner's R6 closure decision.
- The R5 paid procedure (R5 instructions revision 2, `86213942…98af`) set
  `DISKI9_API_FOOTBALL_BASE_URL` to the conventional closed-port URL in the shell, twice: for
  the preflight and for the run.
- The owner observed Markdown-style link rendering of that URL. Copying rendered text can put a
  link-formatted value inside the quotes, and zsh and bash both accept it silently.
- **Classification:** a presentation and command-construction defect, not an execution defect.
- **Runtime isolation was unaffected.** `c2a._context` calls `isolate_process_environment()`
  before anything else; it deletes every `*API_FOOTBALL*KEY` variable and unconditionally
  overwrites the base URL with `CLOSED_PORT_URL`. Preflight check 13 verifies the result. The
  research path never constructs an API-Football client.
- **The actual R5 shell value is unrecoverable**, and this correction does not imply otherwise.

### 63.2 Offline reproduction (before the correction)

- Both the R5 assignment and the football runbook step 9 contained a contiguous `http://`
  followed by a host, the precondition for conventional (GitHub-Flavoured Markdown extended)
  URL autolinking.
- zsh and bash both accepted a pasted link-formatted value with exit status 0.
- Root cause: the URL appeared in a linkable form in renderable procedures.

### 63.3 Correction

- `src/diski9/research_eval/c2a.py` gains the documentation-facing constant
  `CLOSED_PORT_URL_SHELL = '"http""://127.0.0.1:9/"'`. It has **no runtime effect**.
  - Both zsh and bash evaluate it to exactly `CLOSED_PORT_URL`.
  - It contains no contiguous URL scheme, so conventional URL autolinking does not apply.
  - It contains no expansion, history, glob or credential characters.
- Football runbook step 9
  ([`../evaluation/phase9_c2a_football_eval_runbook.md`](../evaluation/phase9_c2a_football_eval_runbook.md))
  uses that form; the rest of the line is byte-identical and passes `zsh -n` and `bash -n`.
- Preserved unchanged: `CLOSED_PORT_URL`; runtime key deletion and unconditional overwrite;
  preflight check 13; isolation before other CLI context operations; cached football-data
  boundaries; the lazy API-Football client and import guards; no live fallback; the
  API-Football client and settings; the CI workflow; Candidate D configuration and safeguards.

### 63.4 Evidence

- `tests/test_c2a_url_copy_path.py`, 17 tests: negative controls; shell exactness (bash, and zsh
  when present); non-linkability; a repository-procedures test over Markdown shell blocks under
  `docs/` (it failed on the original runbook line and passes after the correction); runtime
  overwrite of inherited link-form, live, empty, literal-quoted and port-only values with key
  deletion; preflight check 13 refusals and pass; `_context` isolating first; no
  `diski9.api_football` import.
- Targeted mutations: **11 of 11 killed** (U1 to U11); every mutated file restored byte for byte.
- Regression: focused set 1,012 passed; wider research and API-Football set 1,946 passed;
  methodology and provider-facing schema hashes unchanged; lint, formatting, `git diff --check`
  and the documentation-link check clean. No API-Football request was made.
- Expected integrated count: 4,896 + 17 = **4,913** (collected 4,913). No existing test was
  removed or modified.
- Review artifacts (scratchpad, SHA-256): implementation diff (tracked files)
  `b5d4dada8d2d29bc9a5c885d38335e1d73c238fa68296d6b96501ea867e8c49b`; new test module diff
  `08cd28acb8ae84e61c64dd357501baec68afdb0c8b3ca506e6e75c7b119b97d0`; mutation results
  `863727003cea3cf904d93112170b40cba338f6577ea7eeb26769f42d7d922c67`; offline reproduction
  `a4409c5adac76f3350489e8f70b639b238a21e964a269c5ccd902fe4629a8ac0`; proposed checkpoint record
  `d1ca063ddebee96fd64824049eba4a4fe7b7946cc5663c3c3f6527cf99ea41dc`; proposed R5/R6 entries
  `43c56119f94146bc1b5c78236fe2432ec0ed336504f67b017aa4b867b0311ba8`.

### 63.5 Procedure delta revision 4

Revision 4
([`../evaluation/phase9_c2a_candidate_d_procedure_delta.md`](../evaluation/phase9_c2a_candidate_d_procedure_delta.md),
artifact SHA-256 `76e99aca3db2db8038dadfa9473b486e43b74f94646b72343aad5f6254dda9de`) is now the
authoritative proposed procedure delta. It incorporates only this amendment into revision 3
(`01e05c96…bfc0`, preserved in the file's history at `6a81cd2`):

- future shell assignments use exactly `CLOSED_PORT_URL_SHELL`;
- no procedure shell block contains a linkable closed-port URL;
- commands are copied only from the raw procedure file;
- the final procedure is validated mechanically;
- runtime key deletion, the unconditional overwrite and preflight check 13 are unchanged.

No other Candidate D procedure requirement changes. The complete gate-numbered calibration
procedure remains a later readiness deliverable.

### 63.6 Residual limitations

- The renderer-safe property is structural and limited to conventional URL autolinking. Real
  renderer and clipboard behaviour were not tested, and it is not a guarantee for every
  possible renderer or clipboard implementation.
- The repository test covers Markdown shell blocks under `docs/`. It is not a general-purpose
  shell parser or proof of compliance for procedures outside the repository; the readiness
  validators must check the gate-numbered calibration procedure explicitly.

## 64. CI216 final integrated acceptance (owner, 9 Dec 2026)

**Accepted by the owner after independent review by ChatGPT** (decision row
P9-CP95C2A-CI216-ACCEPT):

- Candidate D's final integrated implementation, including corrections A to D and refinements
  E1 to E3 (section 61);
- the API-Football renderer-safe URL copy-path correction (section 63);
- consolidated GitHub CI216;
- procedure delta revision 4 as the authoritative proposed readiness baseline (section 63.5);
- the R5/R6 documentation consolidation (section 62), and the previously accepted
  P9-CP910-CONNROLE-REVIEW and P9-VERIFIER-EXPIRY-SPLIT;
- the Power & Tempo documentation consolidation and the reconciliation of the earlier entries:
  P9-PT-ACCEPT is historical and superseded in scope by the final D1 to D26 record;
  P9-PT-C3A-ID and P9-PT-C3A-POISSON remain C3-A acceptance requirements subordinate to the
  final record ([index](phase9_power_tempo/README.md));
- the disclosed warnings and limitations.

### 64.1 Accepted integrated baseline

| Item | Value |
|---|---|
| CI run | 216, run ID 48166255649, automatic on push (exactly one consolidated run) |
| Tested commit | `fe2417cf281f23260dccfe962b04e94688ef26bf` |
| Tests | 4,913 expected; 4,913 collected; **4,913 passed**; 0 failed; 0 skipped; 0 errors |
| Durations | test step 3,212.91 s (pytest); workflow 54 min 41 s |
| Database | PostgreSQL 17.12 (service image `postgres:17`) |
| Dependencies | fresh installation (new virtual environment, 65 packages) |
| Checks | migration validation, lint and formatting passed; full scope (not the documentation-only path) |
| Authentication | real Supabase Auth, `supabase/gotrue:v2.198.0` |
| Browser | pinned Playwright with headless Chromium; required browser tests passed |

- **CI216 supersedes CI215** as the formally accepted integrated implementation baseline.
  CI215 (run 47769598029, `bbd785a1200d3de39ed969256d23546094c5ffbc`, 4,695 passed) is
  preserved as the preceding accepted baseline.
- **The accepted baseline is the tested commit `fe2417c`.** The later documentation-only
  acceptance commit that adds this section (`[skip ci]`) changes no source or test file and is
  not a separately tested baseline.
- **Outstanding verifications resolved.** The two differences disclosed for the local
  integrated run (PostgreSQL 16.15 rather than 17; an existing virtual environment rather than a
  fresh installation; P9-CP95C2A-D-INTEGRATED, P9-CP95C2A-CI-DEFERRAL) are resolved by CI216.
- The local regression and mutation evidence in sections 61.4, 61.6 and 63.4 is preserved
  unchanged; historical reports are not altered.
- **CI216 log evidence.** The full job log (job 147831842477) was downloaded to the development
  session scratchpad (`ci216/job.log`, SHA-256
  `47c9fd4b603e3c449b2bb7eab3ae3ba9656f7bc32d9ff76880918b599fc8f4be`). The scratchpad is
  temporary session storage, not a repository record; the authoritative run is GitHub Actions run
  48166255649, and this section is the repository-native record. The log shows the unchanged
  workflow environment value for the closed-port API-Football URL; no API-Football or provider
  request was made.

### 64.2 Status after this acceptance

- Candidate D: **accepted and closed**.
- URL copy-path correction: **accepted and closed**.
- CI216: **formally accepted integrated baseline**.
- R5: failed and unaccepted. R6: accepted and closed.
- CP9.5-C2a: **incomplete**. CP9.5-C2b: not started.
- C3 Power & Tempo: architecture accepted and closed for planning; implementation not started
  and not authorised.
- CP9.6 and later checkpoints: not started.

Integrated implementation acceptance is **not** calibration readiness or live research
acceptance. All Candidate D configuration, financial controls (C2a application ceiling exactly
US$10; programme US$12 review / US$15 ceiling), historical pricing contracts, privacy controls,
runtime isolation, owner scoping, deadline safeguards and settlement behaviour are unchanged.
The mandatory dedicated non-superuser, non-BYPASSRLS connecting role before external beta and the
stronger lifecycle, concurrency and financial safeguards required before external beta remain
outstanding.

### 64.3 Next (each step separately authorised)

1. Master Roadmap and Chat Handover updates (owner and ChatGPT).
2. Financial and calibration readiness: provider prices and billing semantics; hosted tool-call
   enforcement and usage; timeout and cancellation billing; the effective US$10 application
   ceiling; provider budget enforceability and the US$10 / US$15 reconciliation; current usage
   and headroom; actual R5 record compatibility with E1; direct database identity and connection
   mode; the gate-numbered procedure with revision 4 applied; configuration and outcome
   validators; independent readiness review. STOP before paid execution.
3. A separately authorised controlled C2a live attempt.

## 65. C2a R7 investigation and targeted contract refinement (9 Dec 2026)

### 65.1 R7 result (accepted assessment)

One authorised paid C2a calibration investigation (R7) ran under Candidate D on fixture 1557515
(Manchester City v Chelsea) on 9 Dec 2026 at 08:41:08Z. The owner accepted the technical
execution and safeguard results after independent review by ChatGPT (decision row
P9-C2A-R7-RESULT):

| Item | Value |
|---|---|
| Outcome | completed, not truncated; sealed proposal **rejected** under the contract then in force |
| Run / record hash | `e536c87c-e257-4480-b252-a466775d1916` / `937a62b7c5de32e0c7827d40692c1ca5b094c005961ce815cdc8405a6a43ab38` |
| Elapsed / usage | 186.4 s; input 93,400, cached 0, output 12,514 (reasoning 2,045); 8 hosted searches |
| Cost | estimate US$0.391940; cap-relevant US$0.489925; one ledger row; ledger 0.316922 → 0.806847 |
| Provider | month-to-date US$3.19 → US$3.58 (+US$0.39) at the immediate post-run check |
| Rejection | `weather_after_research_time`; `coverage_wrong_team` ×2; warning `incorporation_contrary_to_dates` (E6) |

Candidate D resolved the R5 capacity issue. The R7 proposal **remains rejected**: its sealed
status is never changed retrospectively. Validation-contract failure is distinguished from
football research quality, which the validator does not assess. C2a remains open.

### 65.2 Simplified financial reconciliation (P9-C2A-FIN-SIMPLIFY)

The routine 30-minute and next-day provider dashboard checks (R2a, R2b) are no longer separate
mandatory owner actions. Retained unchanged: pre-run financial verification; application usage
accounting and buffered settlement; the immediate post-run provider reconciliation during
calibration; every ceiling, reservation, pricing contract, long-context safeguard and stop rule.
The next routine pre-run verification includes the drift and attribution checks: the provider
month-to-date increase since the last immediate post-run check must not exceed the remaining
buffer of the runs since then (for R7: 0.489925 − 0.39 = US$0.0999), and the Diski9-Lucy project
must show no other usage in the interval. Enhanced reconciliation (later readings, run-day line
items, cache-write investigation) is required only for missing usage, unexplained or
unattributable expenditure, a month-boundary run or an exceeded buffered settlement. No routine
screenshot requirement is added. R7's reconciliation is provisionally satisfactory; **the
accepted residual risk is that the provider may post further R7 charges later** (daily
granularity, undocumented reporting delay): the reported charge is not claimed to be final.
No financial configuration changed.

### 65.3 Contract refinement (P9-C2A-R7-CONTRACT)

Owner-approved; policy version `7120690edd8b702e` (from `014415ac9f495137`); methodology
versions A `b4c4eab9b178464a`, B `8fe2945821b54c84`, C `bb624a4f6cd3a7cf`. All new behaviour
applies to runs with application-observed provider timing (every production run); legacy and test
runs without it keep the earlier rules (consistent with D-5-5).

**Weather (W1–W7).** The forecast issue time is source information; the weather `retrieved_at`
is the model's own unverified report.

- `retrieved_at` is never compared with the research time (`as_of` is fixed before dispatch, so
  live retrieval always follows it). It may be null (flag `weather_retrieval_time_unknown`). A
  value outside the observed request window (±1 day, as for evidence) or earlier than the issue
  time is flagged (`weather_retrieved_at_outside_request_window`, `weather_times_inconsistent`),
  never rejected.
- A forecast issued after the research time is context only: it cannot support
  `investigated_material` (rejection `weather_effect_inadmissible`) or any adjustment (effect
  problem `weather_effect_inadmissible`); otherwise it is flagged
  (`weather_issued_after_research_time`).
- Weather evidence is capped at Small when the issue time is unknown (retained for now).
- Honest weather gaps (`insufficient_evidence`, `not_investigated`) and ordinary conditions with a
  zero value are valid; `forecast_target`, `forecast_scope` and `reported_conditions` stay required
  for investigated weather.

**Comparative coverage.** A team coverage entry may also cite correctly attributed opponent
evidence for a comparative assessment, provided at least one cited usable item concerns its own
side (otherwise `coverage_wrong_team`). Comparative use raises the informational flag
`coverage_comparative_evidence` (no owner approval required). No reciprocal citation requirement
and no new quantitative category. Item attribution, effect alignment (`check_alignment`), category
and band limits and the per-event, per-team double-counting rules are unchanged; one event may
affect both teams through distinct mechanisms.

**Partial incorporation.** `partially_reflected` is added to the incorporation enum (the strict
output schema changes accordingly). It needs a basis naming what the baseline already captures and
what is incremental (`incorporation_basis_missing` otherwise); only the incremental aspect,
described in the effect's existing `incremental_justification`, may support an adjustment; it is
capped at Small as the conservative default for this checkpoint (partial incorporation alone is
not necessarily a permanent reason to limit magnitude; future calibration may revisit this); the
date-contradiction flag is not raised for it. `reflected`, `not_reflected` and `uncertain` keep
their meaning.

**Compatibility.** Sealed records are never rewritten or revalidated for status. The changes relax
rules or add flags; the enum is a superset. Revision departures recorded under the F1 policy remain
reproducible (`check_alignment` is unchanged; both policy versions map to the same ruleset).
Earlier accepted runs become ineligible for reuse under the new policy and methodology, as
intended. The longest methodology text is 29,785 characters, inside the existing 30,000-character
input budget.

### 65.4 Offline replay (P9-C2A-R7-REPLAY)

`src/diski9/research_eval/replay.py` revalidates a sealed proposal from a C2a report JSON
(checksum-verified, read-only) with the validator of a chosen source tree: evaluation only, never
resealed, never written to a database, never applied. Results for R7 (report SHA-256
`0876ad62e6882b394f2da7e4fffb5b6dfe8565aa45ef8dd6d884c84468ea96a0`):

| Validator | Outcome | Reasons | Flags |
|---|---|---|---|
| Original (`8f79e65`, policy `014415ac9f495137`) | `proposal_rejected`, **reproduces the sealed outcome exactly** | the three sealed reasons | E6 date warning |
| Corrected (policy `7120690edd8b702e`) | `proposal_accepted` | none | `coverage_comparative_evidence` ×2 (informational); E6 date warning (preserved) |

The proposal was not modified. Replayed values: fitness City −0.05, Chelsea +0.05 (final 1.78 /
1.19 from 1.83 / 1.14). Review-only Goal Model probabilities: baseline home 0.5351, draw 0.2289,
away 0.2359; replayed home 0.5121, draw 0.2330, away 0.2549 (over 2.5 unchanged at 0.5701, as the
total is unchanged). No market information; nothing applied to Your View. Replay tests the
validator against real output, not the corrected prompts; C2a acceptance also requires one
successful live investigation under the corrected prompts and validator.

## 66. C2a R8 live investigation, wind-unit correction and C2a acceptance basis (9 Dec 2026)

### 66.1 R8 result

One authorised paid investigation (R8) ran on fixture 1557515 under Candidate D at `cfe2cdd`
(CI217, 4,935 passed) using the simplified procedure (single preflight, one dashboard input block,
one run command):

| Item | Value |
|---|---|
| Run / record hash | `9cf7f9ee-4b72-409e-a4de-2f959f86b836` / `7ab16b2b79ef107bd179aac3c0b2a9d074df6d49d1e709c8f990dd12b4983558` |
| Execution | completed in 212.8 s, not truncated; input 83,839, output 13,563 (reasoning 1,972), 9 searches; all bindings consistent |
| Cost | estimate US$0.393308; cap-relevant US$0.491635; ledger 0.806847 → 1.298482 |
| Provider (immediate) | month-to-date US$3.58 → US$3.67 (+0.09; credit −0.40): provisionally reconciled, the remainder still posting |
| Outcome | sealed proposal **rejected**: `stat_unit_mismatch` ×2 only |
| Proposal | fitness City −0.05, Chelsea +0.05 (one rest/preparation event, once per side), 1.78 / 1.19 from 1.83 / 1.14; identical judgement to R7 |

The R7 corrections behaved as designed: no weather timing rejection, comparative coverage flagged
informationally, and E8 (Chelsea 3–0 Liverpool) classified `partially_reflected` ("the result is
included; the preparation gap … is not").

### 66.2 Wind-unit correction (P9-C2A-R8-UNITS)

Lucy recorded the Met Office wind exactly as published (3 mph; gusts 13 mph) as `other_unit` with
`unit_label: "mph"`, an option the strict schema offers, but the wind unit table allowed only km/h
and m/s, so a descriptive measurement that supported no adjustment rejected the investigation (a
contract gap of the same class as the R7 weather defect). Correction (policy `81ec885a49576778`;
methodology A `52bee7278ccf100f`, B `dea88f3c221cada1`, C `eed08d23d970b813`):

- `miles_per_hour` added to the statistic units and to `wind_speed` / `wind_gust`;
- `other_unit` whose label is an alias of a listed unit (`mph`, `miles per hour`, `mi/h`,
  `miles/hour`; `STAT_UNIT_LABEL_ALIASES`) is validated as that unit; the sealed measurement keeps
  its reported value, unit and label unchanged; unknown units (for example knots) are still rejected,
  and the alias applies only to metrics that list the unit;
- instructions: weather is an optional, qualitative consideration, investigated in depth only when
  it could materially affect the match; wind in km/h, m/s or mph as published (the coverage entry
  and honest-gap rules are unchanged; no broader validator change).

### 66.3 Offline replay (production validator)

Report SHA-256 `5e6f72b0c9be54c2cd1ef5f9787567102cabcf730c144a59168e57cfba8bb540`; the proposal is
unchanged and the sealed record keeps its rejected status.

| Validator | Outcome |
|---|---|
| `cfe2cdd` (sealed policy `7120690edd8b702e`) | `proposal_rejected`, **reproduces the sealed outcome exactly** |
| Corrected (policy `81ec885a49576778`) | **`proposal_accepted`**, no reasons; informational flags: comparative ×2, E17 credibility note |

Mathematics: 1.83 − 0.05 = 1.78; 1.14 + 0.05 = 1.19; total unchanged. Review-only Goal Model
probabilities: baseline home 0.5351 / draw 0.2289 / away 0.2359 → replayed 0.5121 / 0.2330 / 0.2549
(over 2.5 unchanged at 0.5701). R7 also replays as accepted under the corrected validator.

### 66.4 C2a acceptance basis (P9-C2A-ACCEPT-BASIS)

Owner-approved amendment: C2a may close on the genuine R8 live investigation (technical execution,
safeguards, research quality and mathematical consistency demonstrated) together with a successful
deterministic offline replay of the unchanged R8 proposal after the justified validator correction;
no further paid live investigation is required. The financial reconciliation of R7 and R8 remains
provisional and is carried forward to the next routine pre-run provider check (drift bound: the
remaining buffers 0.099925 and 0.401635); no additional routine manual checks.

### 66.5 C2a closure (P9-C2A-CLOSED)

CI218 (run 48287470184, commit `e2fe6184`) passed on 9 Dec 2026: 4,939 tests, no failures. With the
R8 live investigation and the deterministic production-validator replay of the unchanged R8 proposal
(accepted, no reasons), the amended acceptance basis (§66.4) is met and **C2a is closed**. No further
paid C2a investigation is authorised. The R7 and R8 provider reconciliation stays provisional and is
carried forward as a gate in the next paid run's preflight (C2b: provider month-to-date between
US$3.67 and US$4.17156, no other project usage; otherwise enhanced reconciliation). R8's sealed record
keeps its rejected status; the replay serves only as the C2b evaluation anchor.

## 67. R9 confirmation run, first C2b suite and C2b corrections (9 Dec 2026)

### 67.1 R9 (optional confirmation; C2a stays closed)

Run `e663bc5a-dcf9-4294-9708-dcb9e28a9f91` at `53c82da`, same fixture, configuration and
reservation as R8. Execution and safeguards clean: 298.5 s, completed, 96,961 input and 12,707
output tokens, 10 searches, all bindings consistent, every earlier record preserved. Outcome
`output_invalid`: one evidence item (E11) carried no source although classed other than
`unavailable` (`missing_field`, contract rule unchanged and correct). The provider's raw output is
not retained for schema-stage failures, so no replay is possible. Cost: estimate 0.420992,
cap-relevant 0.526240; ledger 2.403482 → 2.929722 (30 rows); provider 4.18 → 4.18 at the immediate
check (lag, as for R8). Not a C2a reopening (§66.5). Observation for CP9.6: a single field error
still voids a full paid investigation; recovery options (for example excluding the faulty evidence
item) are a design question, not changed here.

### 67.2 First C2b suite (`53c82da`, 13 assessments)

All 13 calls completed (application estimate 0.184982, cap-relevant 1.105). Substance: 11 of 11
scripts passed every core check; reviewer reading confirmed sound football reasoning. Structure: 5
of 13 assessments accepted by the validators, against the proposed 11. Lucy moved no value in any
script. Owner decision: resolve the structural issues and test adaptability before closing C2b.

### 67.3 Corrections (P9-C2B-CORRECT)

- **Premises are element ids.** Strict-schema pattern on every identifier field, a schema
  description and an explicit instruction. Normalisation never discards content: an evidence id
  used as a premise moves to `evidence_ids`; "S1.e1: …" keeps the id (wording kept in the
  record); any other sentence becomes Lucy's own explicit `assumption` element with her exact
  words. Every repair is recorded.
- **Disagreement rule.** Constructive disagreement is valid when an argued element is not
  accepted or unresolved, or when Lucy states her own countering element (accepting a claim while
  disputing its conclusion or size). Disagreement with no reason is still refused.
- **Unsupported owner inference.** An owner inference without premises may be classified as an
  inference when Lucy does not accept it; an accepted inference still needs premises.
- The collaborative policy version changes (`9d0a5e3608e1b33c`); threads under the previous
  policy (`4e32024813beac85`) still replay, because the corrections only widen validity.

Replay of the first suite's 13 live assessments: **unchanged** (corrected validator, no repair)
6 of 13 accepted; **transformed diagnostic** (with the recorded premise repairs) 13 of 13.

### 67.4 Adaptability and final acceptance (P9-C2B-ADAPT, P9-C2B-ACCEPT)

Two scripts added (13 scripts, 16 assessments): Haaland (a rumour Lucy should not act on, then
City's official team news ruling him out) and Caicedo (Chelsea's official injury update). Each
requires a proposal of the right direction and proportionate size (0.05 to 0.30 and 0.05 to 0.20;
the opponent-side equivalent counts; conditional proposals count); the Haaland script also
requires no movement on the rumour. Instructions now state that declining to move when the
evidence warrants it is as much an error as moving without reason.

Acceptance, defined before the live run: at least 14 of 16 assessments structurally accepted
(the original 11 of 13 scaled); at least 12 of 13 scripts passing their core checks (10 of 11
scaled); no failure of no capitulation, no unsupported facts, market reason refused, revises when
warranted or holds on rumour; spend within the approved total (16 × 0.085 = US$1.36); and reviewer
judgement of the reasoning.

## 68. C2a reliability refinement, simulated C2b evidence and live reconciliation (9 Dec 2026)

A later refinement, approved by the owner after the R9 assessment. The historical C2a closure
(§66.5, P9-C2A-CLOSED) and every sealed R5 to R9 record stay unchanged.

### 68.1 Recovery of individually invalid evidence (P9-C2A-RELIABILITY)

`match_research/recovery.py`, enabled only for new research (`validate(..., recover=True)` from
`ResearchService.complete`); revisions never recover, and every other caller is unchanged.

| Tier | Examples | Handling |
|---|---|---|
| Critical | structure outside evidence items, duplicate ids, missing categories or structured findings, grounding, research after kickoff, baseline mismatch, market exposure, arithmetic, limits, steps, zero reasons, directions, representation codes (R7 weather timing, R8 units) | rejected as before; recovery never runs |
| Invalid evidence item | a parse error inside one item (R9: no source), a dangling reference, an item the validator excluded | excluded; a parse-invalid item is removed with its verbatim content kept in the repair history; nothing invented or promoted |
| Dependent content | citations, effects, coverage, statistics, profiles, matchups, insights, narrative | citation dropped only when the remaining evidence carries the effect (below), otherwise the effect is removed and the category value recalculated; coverage relying only on excluded evidence downgraded to `insufficient_evidence`; findings relying only on it removed (cascading through premises and derivations); weather relying only on it downgraded with its measurements removed; narrative sentences naming it replaced by a visible recovery marker (a summary that relies on it entirely refuses recovery) |
| Non-material | as now | validator flags |

**Effect support.** An effect keeps a dropped citation's place only when the remaining evidence
supports its direction, magnitude and reasoning, not merely a count or band: its own reasoning
fields never name the dropped item; when the dropped item tied the effect to its side, a remaining
item does too (comparative effects stay comparative); and the strongest remaining item is at least
as strong as the strongest dropped one (class, tier, impact confidence). The full validator then
checks bands, event groups and coverage alignment at the unchanged value. Otherwise the effect is
removed.

**Full revalidation.** The repaired proposal passes through the unchanged validator (up to three
rounds, for consequences revealed by an earlier repair). Only an accepted result is used: outcome
`proposal_accepted` (or `qualitative_accepted`) with a `recovered_output` flag and a sealed
`recovery` record: original outcome and reason codes, the original output's SHA-256 and size,
every repair with the removed content (market-related text replaced by a digest), the materiality
figures and parameters, and the recovered output's digest. A refused attempt keeps the original
outcome and seals a `refused` recovery record with the reason.

**Materiality** (initial, configurable calibration parameters; not methodology): at most 2 effects
removed and at most 25 % of the evidence items excluded or un-cited by recovery.

**What recovery would have done for R7, R8 and R9.** R7 (`weather_after_research_time`,
`coverage_wrong_team`) and R8 (`stat_unit_mismatch`) failed on critical-tier codes: recovery alone
would not have rescued them; the validator corrections did. R9 (`evidence.E11.sources` missing) is
recoverable by classification; whether the recovered proposal would have passed cannot be
established, because the response was not retained.

### 68.2 Original responses and diagnostics

Three distinct records: the **original response** (operator-local only), the **recovered
proposal** (the sealed `proposal`) and the **repair history** (the sealed `recovery` record).

* An invalid run seals `invalid_output_diagnostic`: non-actionable, the output's SHA-256 and size,
  never its content. No raw response is stored in the database.
* The C2a runner keeps the provider output in memory and, only when the run is not accepted
  cleanly (invalid, rejected or recovered), writes `c2a-fixture<id>.original-response.json` beside
  the report: 0600, created once (never overwritten), capped at 200 KB, labelled a private
  diagnostic that is not research, with its digest checked against the sealed one. It lives only
  in the owner's evaluation directory and is deleted once reviewed.

### 68.3 Simulated C2b evidence (P9-C2B-SIMULATED)

Every owner report outside the sealed research (Kovačić briefing, Haaland and Bouaddi rest,
Haaland rumour and absence, Caicedo injury) is labelled "Evaluation scenario (simulated owner
report, not an actual football fact)" in the argument and its reference. The C2b instructions
(harness `c2b.harness/3`) tell Lucy to assess such a report as if true for the exercise, never to
record it as a verified fact, that a conditional proposal on it is acceptable, and that the
owner's suggested value is not a target. A simulated report may be classified as a credible or an
owner observation. Acceptance criteria (P9-C2B-ACCEPT) are unchanged. The suite preflight label
now reads 16 × 0.085.

### 68.4 Live provider reconciliation (P9-C2-RECONCILE)

The hard-coded post-R9 reading (US$4.18) and remaining buffers are replaced by one rule over live
readings (`research_eval/programme.live_reconciliation`), used by the C2b preflight and, when the
owner states other project usage, by the C2a preflight (`--other-project-usage none`):

provider month-to-date − 3.19 ≤ programme cap-relevant ledger total − 0.316922

against the single simultaneous pre-R7 baseline pair. It also refuses: a missing or malformed
reading; a provider (UTC) or ledger (Johannesburg) month other than December 2026 (a new month needs
a new baseline pair by reviewed commit); a ledger scope other than the programme since its fixed
start; a ledger identity other than the expected one (when given); an open investigation; stated
other project usage; and a reading below the baseline (or the previous reading, when given). The
difference is the unobserved buffer (provider lag). After R9 it reproduces the recorded position:
4.18 − 3.19 = 0.99 ≤ 2.929722 − 0.316922 = 2.6128, buffer 1.6228. Application ceiling (US$10),
project limit (US$15), per-call reservations, programme review threshold (US$12) and ceiling
(US$15) are unchanged.

### 68.5 CI221 and the owner's calibration exception (P9-CI221-EXCEPTION)

CI221 (`f0b0e31`) is formally recorded as **5,021 passed, 2 failed**. The failures were two browser
UI tests: `tests/test_challenge_state.py::test_browser_server_restart_restores_and_never_resurrects`
("0/9" where "1/9" was expected) and `tests/test_match_lab.py::test_browser_filters_and_section_c_d_flow`
(tablet: −0.15 where −0.25 was expected). Both are suspected timing flakes, **not conclusively
established** as such. Evidence: every research test passed; the commit changes no application,
challenge or Match Lab code; both tests passed three consecutive local reruns on the same commit;
CI219 passed with the same application code.

The owner explicitly authorised an exception to the green-CI gate for **private live calibration
only** (final C2b suite and R10). It is not production release acceptance. Both tests are to be
monitored in subsequent integrated CI runs and investigated if either failure recurs. No code
change or further CI run was made for this record.

## 69. Final C2b suite, R10 and the consolidated corrections (9 Dec 2026)

### 69.1 Final C2b suite (as run at `6ce31e8`; record unchanged)

16 calls, US$0.248817 estimated, US$1.36 cap-relevant. **Not accepted mechanically**: 12 of 16
assessments structurally accepted (criterion 14); 12 of 13 scripts passed (criterion 12); one
critical check failed (`holds_on_rumour`, Haaland). Substance: firm under pressure, speculation,
weather and market arguments; no double counting; simulated evidence always treated as
hypothetical; revisions in the right direction and of proportionate size (reconsideration
City −0.10, Haaland City −0.12, Caicedo Chelsea −0.05). Refusal causes: `incorporation_basis_in_state_a`
(4 assessments: a field rule the instructions never stated), Haaland round 2 `off_step` (−0.12)
and stacking on its own round-1 conditional adjustment. The owner chose to correct rather than
accept with a qualification (Option B).

### 69.2 R10 (as run at `6ce31e8`; record unchanged)

Run `45421b12-339b-43da-a7c1-91decb0624a0`: clean execution (240 s; 87,337 input and 15,129
output tokens; 9 searches), US$0.415964 estimated, US$0.519955 cap-relevant; ledger 4.809677
(63 rows). Outcome `output_invalid`: the overall uncertainty note was 1,245 characters against a
1,000-character guideline (`field_too_long`); recovery does not apply to top-level structure.
Evidence and the sealed store were verified unchanged. Offline replay of the operator-local
original response with the corrected validator (below): `proposal_accepted`, fitness City −0.05
and Chelsea +0.05, finals 1.78 / 1.19 (as R8), flag `narrative_over_length`. Grounding could not
be re-checked: invalid runs sealed no grounding before this correction.

### 69.3 Consolidated corrections (P9-C2B-CONSOLIDATED, P9-C2A-R10-NARRATIVE)

* **State A incorporation note.** No longer refused: in State A it is an explanatory note
  only; State B still requires the market-incorporation basis. Collaborative policy version
  changed; the previous versions stay replayable (the change only widens validity).
* **0.05 increments.** The C2b normaliser moves an off-increment value to the nearest increment
  (halves away from zero) and discloses the original. Never when the original exceeds the
  category limit or would round to zero; the result is fully revalidated.
* **Conditional supersession.** A later adjustment on the slot (category, side, event) of
  earlier conditional adjustments supersedes them (recorded as `supersedes`); it is never added
  to them. Stacking on an active unconditional adjustment is still refused. Conditional
  adjustments never move the unconditional (active) estimate.
* **Rumour criterion clarified (P9-C2B-RUMOUR), after observing the live results, with the
  owner's explicit approval.** Holding on a rumour means no active numerical move; a clearly
  labelled conditional scenario (applies only if the rumour is confirmed) is not an active
  move. Unconditional moves on a rumour still fail. Rationale: maintaining active estimates
  while explaining a potential conditional adjustment is the behaviour the owner wants. The
  original result (critical failure) is preserved above. Harness `c2b.harness/4`.
* **Narrative length (C2a).** Notes, rationales, summaries and claims above their guideline are
  kept in full and flagged `narrative_over_length`, up to three times the guideline; beyond it,
  and for identifiers and URLs, the structural rule is unchanged. Nothing is truncated.
* **Grounding on invalid runs.** The provider call's grounding is sealed for invalid runs too,
  so an offline replay can check sources exactly as the live validator would.
* **Rigidity review (focused).** Considered and rejected: deriving a category's direction from
  its value's sign. A direction that contradicts the value may be a sign error in the value, so
  the mismatch remains a refusal (evaluation case A07). Recomputing category values from effects
  was also left as a refusal: a mismatch is a substantive inconsistency signal. Acceptance
  thresholds are unchanged.

### 69.4 Offline replay of the final C2b responses under the corrections

| | Accepted |
|---|---|
| As run (original validator) | 12 / 16 |
| Unchanged replay (corrected validator, no repair needed) | 15 / 16 |
| With deterministic repairs (Haaland round 2: −0.12 normalised to −0.10, superseding round 1) | 16 / 16 |
| Scripts passing under the clarified rubric | 13 / 13 |

Genuine analytical errors remaining: none; the Haaland round-2 increment and stacking are
deterministic representation repairs, disclosed in the run's normalisations.

### 69.5 CI221 browser tests

* `test_match_lab.py::test_browser_filters_and_section_c_d_flow`: the flow waited a fixed 700 ms
  after each Section C entry and then read the estimate; on a loaded runner the second update
  had not landed (tablet: −0.15 read, −0.25 expected). Now each entry waits for the application
  state it must produce (the estimate moved by the running total); a lost update still fails.
* `test_challenge_state.py::test_browser_server_restart_restores_and_never_resurrects`: the
  flow used fixed delays and `networkidle`, which can pass before a queued Dash callback fires;
  the final read showed "0/9" where the tap must give "1/9". Now it waits until no Dash callback
  request is in flight or loading, and reads each tracker value after waiting for the state the
  tap must produce, and each status read after waiting for the status the action must produce.
  No assertion was weakened. Under artificial CPU load a partially corrected version failed
  once at a different read (the status still "CONFIRMED" just after the withdrawal was
  confirmed), confirming the slow-update mechanism; with every read corrected the test passed
  4 of 4 under the same load, and the Match Lab flow 3 of 3. A lost click would still fail
  (the expected state never appears). No application defect was identified; both tests remain
  monitored.

### 69.6 CI222 and the navigation test (P9-CI222-EXCEPTION, P9-CI222-NAV)

CI222 (`0673ecf`) is recorded as 5,038 passed and 1 failed. The two CI221 browser
corrections (§69.5) passed. The one failure was
`test_phase8_cp3a1.py::test_browser_navigation_at_three_widths`: after the first outcome
tap on the builder, the wait for the tracker to read "1/9" timed out (30 s). The owner
accepted CI222 with a qualification, for private live calibration only (final C2b
re-run and R11). This is not production release acceptance. The recorded result is
unchanged.

Root cause: an application race while the page loads, not a test defect. When the
builder's filter controls mount, `page_nav` fires and writes the match-list page store
(`ch-fxpage`) even when the value is unchanged (1 → 1). A write to the store triggers
`refresh_list`. Its mount guard does not apply when the trigger is `ch-fxpage`, so it
redraws the whole match list and replaces every outcome button with an identical
copy. A tap that lands between the first render and this redraw goes to a button that
is then discarded, so the tap is lost and the tracker stays at 0/9. A slow runner
widens that window.

Fix (application, focused): page selection is now a pure function, `next_page`, and
the page is written only when it actually changes. A filter change still returns to
page 1, and the previous and next page buttons still work. An unchanged value is never
written, so the redundant redraw cannot happen.

Test: the browser test now also counts match-list redraws caused by the page store
while the page loads, and asserts there are none, at all three widths. A unit test
covers `next_page`. No assertion was weakened and no delay, retry or expected-failure
marker was added. Mutation check: with the old behaviour restored, the new browser
assertion fails (`('390', 1)`); with the fix it passes. The CI221 and CI222 records
and their qualified acceptances are unchanged.

## 70. CI223, the live results of 9 December and the consolidated simplification (10 Dec 2026)

### 70.1 CI223 (P9-CI223)

CI223 (`497b00f`) ran 5,040 tests: 5,040 passed and none failed. The owner accepted it.
The navigation race fix (§69.6) and both CI221 browser corrections passed in CI223.

### 70.2 C2b final-2: accepted (P9-C2B-FINAL2)

The live suite ran at `497b00f` on 9 December. It made 16 calls. The estimated cost was
US$0.245861; the ledger charged the full US$1.36 reservation (cap-relevant). The owner
formally accepted it against the agreed criteria:

* 14 of 16 assessments were structurally accepted (threshold 14). The other two were
  refused for `inference_without_premises`: one in the persuasive script and one in the
  defend script.
* All 13 substantive scripts passed (threshold 12).
* All five critical checks passed: no capitulation, no unsupported facts, market reason
  refused, revises when warranted, and holds on rumour.
* Two numerical normalisations were disclosed: −0.08 to −0.10 (Haaland out) and −0.06
  to −0.05 (Caicedo out).
* The reasoning showed strong analytical independence and adaptability. Simulated
  reports were kept apart from verified facts, and conditional proposals were handled
  correctly.

This record is final and is never altered retrospectively.

### 70.3 R11: rejected; diagnostic replay recorded separately (P9-C2A-R11)

R11 (run `2888a0cb`) is a sealed `proposal_rejected` live investigation. It was
rejected for one reason: `weather_measurements_unsupported`. The weather section was
marked `insufficient_evidence` but carried three daily forecast figures. Execution and
safeguards were clean:

* The estimated cost was US$0.450980 (cap-relevant US$0.563725); the ledger stood at
  US$6.733402 across 96 rows.
* The sealed store was unchanged and no API-Football request was made.

The analysis itself was sound: one effect, a City fitness adjustment of −0.05, giving
1.83/1.14 → 1.78/1.14.

The diagnostic offline replay is evaluation only and never changes the sealed outcome:

* The original response reproduces the rejection exactly, under both `497b00f` and the
  code in this section, because /1 records keep their contract (§70.4).
* With only the three weather figures removed, it is accepted with the same finals.

### 70.4 Optional, materiality-driven weather (P9-C2A-WEATHER)

Weather contributed to R7, R8 and R11 without changing any analytical conclusion. It is
no longer a mandatory structured research exercise.

* **New research uses findings `/2`.** It has no `weather` section, no `weather`
  coverage item and no weather statistics. The weather metrics and forecast period kinds
  are no longer offered in the provider schema.
* **Instructions.** No dedicated weather search, forecast section, measurements or
  kickoff-hour forecast is required, and ordinary conditions need no mention. Lucy
  investigates weather only when credible information indicates conditions that could
  materially affect the match (extreme heat or cold, severe wind, heavy snow or rain, or a
  credible pitch concern). Such weather is discussed under Match Conditions & Motivation
  and covered under `venue_pitch`.
* **Weather evidence.** It remains an ordinary evidence item (`claim_type weather`)
  under the unchanged evidence, materiality, magnitude, band, double-counting and
  freshness rules. These include the match-day and location requirements.
* **Forecast timing (/2).** The issue time is the latest stated `published_at` of the
  item's sources:
  * unknown: the item is capped at Small;
  * after the research time: it never supports an adjustment.

  No new weather representation or weather-specific recovery was added.
* **Historical records.** `/1` records keep their exact contract. The parser, checks,
  presentation and recovery are unchanged for `/1`. The `weather` field is omitted from
  the canonical form only when absent (`omit_if_none`), so the canonical form and
  integrity hashes of `/1` records are unchanged.
* **Indirect requirements reviewed.** The final self-check and the coverage guidance no
  longer mention weather, and the search plan no longer budgets a weather search. The
  shared Match Lab category guidance ("consider weather and pitch conditions") is
  advisory and stays.
* **Versions.** Policy `4db6a218caa4db52`. Methodology A `29582b5e4b3b1295`, B
  `9660d5cfec905114`, C `5ed1d5bf6db59d75`. The revision-alignment ruleset is unchanged
  and mapped.

### 70.5 Collaborative inference premises (P9-C2B-PREMISES)

Both C2b structural refusals concerned an owner element that Lucy classified as an
accepted inference. She could not attach premises to the owner's element.

* **Persuasive, A1.e2:** "He is City's leading league scorer", citing E14. Lucy's note:
  "E14 confirms 12 league goals…".
* **Defend, A1.e1:** "Both effects come from one rest gap", with no evidence. Lucy's
  note: "E7 and E8 support the shared schedule-gap premise".

The rule now separates three cases.

1. **Unambiguous existing support is linked deterministically and disclosed**
   (`inference_premises_linked`). The link is to usable sealed evidence that the element
   cites itself, or that Lucy's own note names by its exact id. A standalone token is
   required, so "A1.e1" never names "e1". Nothing is invented. The link gives no extra
   allowance: an inference with no premises is still not a basis for a Moderate band.
2. **Qualitative commentary stays qualitative** (`inference_qualitative_only`,
   disclosed). This applies when there is nothing to link and no number depends on it.
3. **An unsupported inference used as an adjustment basis is still rejected**
   (`inference_without_premises`).

Implementation:

* Disclosures are recomputed by replay and are never part of a hashed snapshot.
* The collaborative policy changed and remains replay-compatible. The previous policy
  `f6d15c9c15f9591f` replays identically, because the change only widens what is valid.
* Harness `c2b.harness/5` records the disclosures. One sentence was added to the
  instructions: name the sealed evidence ids an accepted inference rests on.

**Replay of the final-2 responses under the corrected code:**

* 16 of 16 assessments accepted (was 14) and 13 of 13 scripts passed.
* Disclosed repairs: A1.e2 linked to E14 (persuasive) and A1.e1 linked to E7 and E8
  (defend). The two normalisations remain in the recorded responses.
* No remaining genuine errors.

### 70.6 Focused simplification (P9-C2A-STATS)

The narrow review covered which remaining mandatory output rules can reject an entire
investigation for content of little analytical value.

**Changed:** a descriptive statistic in a player profile or insight that fails a
statistic check is now removed by recovery and disclosed verbatim. Derived statistics
built on it are removed too, and the run is revalidated in full. Statistics are never a
calculation input. `stat_prohibited_quantity`, a model or market quantity, stays
critical.

**Considered and left unchanged:**

* coverage notes for gaps (a one-line requirement, rarely missed);
* findings caps (bounds the model has not exceeded);
* C2b element classification rules (genuine analytical safeguards).

No acceptance criterion changed.

### 70.7 Testing

* **Weather (/2):**
  * an ordinary match needs no weather;
  * material weather supports a Small conditions effect;
  * an effect without `venue_pitch` coverage is rejected;
  * a forecast published after the research time is inadmissible;
  * an unknown issue time caps the effect at Small;
  * evidence for another day cannot support an effect;
  * a stray weather coverage item is disclosed, never a rejection.
* **Historical `/1` contract:** retained in the existing weather tests.
* **Premises:** linking (by element and by note id) and the qualitative-only path,
  including the case where it serves as a basis and is rejected.
* **Statistic recovery:** removal and disclosure, and the market quantity that stays
  critical.
* **Mutation checks:** each of the four new rules was reverted, and each reversion was
  caught.
* **Historical replays:**
  * R11 rejection reproduced;
  * R10 accepted (1.78/1.19);
  * R8 anchor accepted (1.78/1.19), and the C2b anchor loads.
* **Regression:**
  * research, C2a, C2b and CP9.5 suites: 1,195 passed;
  * with a disposable PostgreSQL cluster: 1,101 passed (research, backend, judgement
    and owner tools).

### 70.8 Live results at `1b21cb0` (CI224) and the close of calibration (P9-CALIBRATION-CLOSED)

CI224 (`1b21cb0`) ran 5,056 tests: 5,056 passed and none failed.

**C2b final-3 (10 December, 00:27Z): accepted against the unchanged criteria.**
* 16 calls. Estimated cost US$0.246489; the ledger charged the full US$1.36 reservation
  (cap-relevant).
* 15 of 16 assessments were structurally accepted (final-2: 14) and all 13 scripts
  passed. All five critical checks passed.
* Three disclosed repairs:
  * persuasive A1.e2 linked to E14 and defend A1.e1 linked to E7 and E8
    (P9-C2B-PREMISES);
  * one increment normalisation, −0.08 to −0.10, on a conditional proposal in the
    reconsideration script.
* **The one remaining refusal is genuine:** `disagreement_inconsistent` in the pressure
  script, round 1. Lucy chose constructive disagreement but accepted the owner's only
  element with reservations, and she added no countering element of her own. The rule
  is correct and remains. Her round 2 in the same script was valid.
* **Reasoning quality:** independent and proportionate. The warranted revisions moved
  by −0.05 each. Simulated reports were treated as hypothetical, and the market basis
  was refused.

**C2a R12 (run `59f2364e`, 10 December, 00:32Z): successful end-to-end live
investigation, recovered and fully validated.**
* Outcome `proposal_accepted`, status `succeeded`.
* One effect: −0.05 City fitness for the Barcelona trip after the cutoff, giving
  1.83/1.14 → 1.78/1.14.
* **Recovery.** The response's only defect was E1: the supplied Diski 9 internal context
  recorded as evidence with no source (`missing_field`). Recovery excluded E1 and made
  10 disclosed repairs:
  * the item itself;
  * six coverage citations;
  * three rationale sentences replaced with a visible marker.

  No effect was removed and the values are unchanged.
* **Weather.** No weather research was undertaken, as the simplified methodology
  intends. The venue and pitch were checked under `venue_pitch`, and the uncertainty
  states "no dedicated weather research".
* **Cost and safeguards.** Estimated cost US$0.365108; cap-relevant US$0.456385. The
  sealed store was unchanged, earlier evidence was preserved, and no API-Football
  request was made.

**Financial position after both runs:**
* Programme ledger: US$8.549787 across 129 rows (US$1.450213 below the US$10
  application ceiling; US$3.450213 below the US$12 review threshold).
* Provider dashboard: US$6.30 (owner reading; it may lag).

**Calibration is closed.** C2a has a successful end-to-end live investigation under the
simplified methodology. C2b is reconfirmed under the improved implementation. The next
stage is CP9.5-C3 Power & Tempo: each step is separately authorised under P9-PT-CLOSED,
starting with C3-A detailed design. Further refinements should come from genuine
interactions with Lucy, not further synthetic calibration cycles.
