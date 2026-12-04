# Phase 9 CP9.2: Football Research Framework (design proposal)

**Status (3 Dec 2026):**
- **Design** ACCEPTED at `aba9362` with the owner's refinements (P9-CP92-DESIGN-ACCEPT).
- **CP9.2-A** accepted at `7e0d448` / `08cdb66`.
- **CP9.2-B** accepted at `4bfd428`.
- **CP9.2-C** accepted at `776c40a` (§20): the State A/B methodology refinement, `app_0013_match_research` and the PostgreSQL repository.
- **CP9.2 FORMALLY ACCEPTED (owner, 3 Dec 2026, P9-CP92-FINAL-ACCEPT)** on full CI run #198 at `776c40a` (3,444 passed, 0 failed, 1 skipped, 0 errors; §20.8). Next engineering checkpoint: CP9.4 Internal Tools (not authorised).

- Authorisation: P9-CP92-DESIGN-AUTH in [`phase9_decisions.md`](../product/phase9_decisions.md).
- Parent design record: [`phase9_lucy_design.md`](phase9_lucy_design.md) §6 (framework and baseline states), §11 (privacy) and §12 (CP9.2 acceptance criteria).
- Baseline:
  - branch `feature/phase-9-lucy` at `2656e34`;
  - spike implementation frozen at `a48a1e1`;
  - Lucy personality `4a73b5ea3948cb07`;
  - 391 spike tests.

## Contents

0. [Facts verified for this design](#0-facts-verified-for-this-design)
1. [Package structure and dependency boundaries](#1-package-structure-and-dependency-boundaries)
2. [Spike components: reuse, adapt or retire](#2-spike-components-reuse-adapt-or-retire)
3. [Data structures and validation contracts](#3-data-structures-and-validation-contracts)
4. [Evidence classes and source credibility policy](#4-evidence-classes-and-source-credibility-policy)
5. [Adjustment governance and exceptional adjustments](#5-adjustment-governance-and-exceptional-adjustments)
6. [Temporal relevance and baseline incorporation](#6-temporal-relevance-and-baseline-incorporation)
7. [Cross-category double counting](#7-cross-category-double-counting)
8. [State A, B and C contracts](#8-state-a-b-and-c-contracts)
9. [Deterministic calculation integration](#9-deterministic-calculation-integration)
10. [Sealing, provenance and revision lifecycle](#10-sealing-provenance-and-revision-lifecycle)
11. [Database schema and migration](#11-database-schema-and-migration)
12. [Privacy and retention](#12-privacy-and-retention)
13. [Offline testing and acceptance criteria](#13-offline-testing-and-acceptance-criteria)
14. [Implementation sequencing and effort](#14-implementation-sequencing-and-effort)
15. [Remaining decisions and assumptions](#15-remaining-decisions-and-assumptions)
16. [Worked examples (synthetic)](#16-worked-examples-synthetic)
17. [CP9.2-A implementation record](#17-cp92-a-implementation-record)
18. [CP9.2-B implementation record](#18-cp92-b-implementation-record)
19. [CP9.2-C detailed persistence proposal](#19-cp92-c-detailed-persistence-proposal)
20. [CP9.2-C implementation record](#20-cp92-c-implementation-record)

---

## 0. Facts verified for this design

| Fact | Evidence | Consequence |
|---|---|---|
| `src/diski9/research/` **already exists**. It holds the offline statistical research modules: goal models, form, market-implied fitting, charts and validation. | `ls src/diski9/research` | The approved location conflicts with an existing package. The repository-convention proviso applies (§1.1). |
| `diski9.app` is **not** dependency-free. `app/__init__.py` imports the Dash app factory, and `lab.py` imports Dash and `diski9.api_football.markets`. | source | The shared category definitions cannot live under `diski9.app` (§1.3). |
| `diski9.screener.goal_model` **is** dependency-free (standard library only), and `screener/__init__.py` is empty. Its `markets(λh, λa)` returns all seven Match Lab outcomes: 1X2, BTTS yes/no and Over/Under 2.5. | source | Deterministic recalculation can reuse it directly, without the CP9.4 dependency moves (§9). |
| `diski9.odds.value` imports `diski9.api_football.markets`, whose package `__init__` loads the API-Football client. | source; design §13 finding 1 | Bookmaker comparison and EV stay in CP9.4, after the market enums move. CP9.2 does not need them. |
| **Migration head:** `app_0012` (`app_0012_portfolio_sharing`) on this branch and on Phase 8 (`feature/phase-6c6-operations` at `80e3144`). `main` is at `app_0006`. No remote branch contains `app_0013` or later. | `git ls-tree` over all remote branches | `app_0013` is free **today** but not reserved. Phase 8 is still open (CP4B, CP4C, closure) and may add a migration first, so the number is assigned at implementation (§11.10). |
| **Database conventions:** schemas are created by migration; roles are created outside migrations and granted conditionally; everything is revoked from `PUBLIC`, `anon` and `authenticated`; row-level security is on, with runtime-role policies; insert-only and set-once triggers (`app.forbid_change`, `app.set_once`); user identifiers are `uuid` keys of `app.users`; `app.audit_log` exists. | `app_0001`, `app_0002`, `app_0006` | The new schema follows the same patterns (§11). |
| Entitlement features `lucy.research`, `lucy.voice` and `lucy.presenter` are already seeded. | `app_0001` seed | Lucy's private access boundary reuses these. No schema change is needed for access. |
| The spike's `tests/test_framework_drift.py` parses `src/diski9/app/lab.py` with `ast`. | spike test | If `lab.py` imports its constants instead of defining them, that frozen test must be repointed (§1.3, decision D2). |

---

## 1. Package structure and dependency boundaries

### 1.1 Package location

The approved `src/diski9/research/` is taken by the existing statistical research
package. Its modules are scripts and analyses run by the owner (goal-model variants,
validation studies, charts), and they import numpy and other analysis libraries.
Placing the runtime framework there would mix offline studies with an application
service.

**Recommendation (decision D1): a new sibling package, `src/diski9/match_research/`.**
- The name is neutral about personality: Lucy now, Jenkins later.
- It says what the package does.
- It does not collide.

The alternative is a subpackage, `src/diski9/research/framework/`. That works
technically (the parent `__init__` is empty), but the two meanings of "research"
would be easy to confuse.

### 1.2 Layers (owner §2 separation)

| Concern | Location | CP9.2? |
|---|---|---|
| Shared research methodology: categories, limits, guidance, evidence rules, governance, validation | `diski9.match_research` | **Yes** |
| Deterministic mathematics | `diski9.screener.goal_model` (existing, unchanged), called through `match_research.calculation` | **Yes** (integration only) |
| Provider integration (OpenAI Responses and web search) | `match_research.provider` defines an interface and a test double. The real adapter is CP9.5 and lives outside the pure package (it needs the optional `lucy` extra, D-13). | Interface only |
| Persistence | `migrations_app/versions/app_00NN_match_research.py` and `diski9.backend.repositories.match_research` | **Yes** (Stage 3, §14) |
| Personality and conversational behaviour | the future `diski9.lucy` assistant configuration (spike `profiles.py` at `4a73b5ea3948cb07`) | No; unchanged |
| User interface and voice orchestration | CP9.6 to CP9.9 | No |

### 1.3 Modules

```
src/diski9/match_research/
  __init__.py      no side effects, no re-exports of heavy modules
  framework.py     the single source of truth for the five categories, labels, factors,
                   guidance, limits, the 0.05 step, ADJUST_MAX and the evidence classes.
                   Moved verbatim from lab.py; lab.py imports and re-exports them.
                   Also generates the methodology text.
  policy.py        source tiers, claim-type mapping, freshness guidelines, governance bands
                   (frozen dataclasses with defaults); policy_version = hash of the policy
  contracts.py     frozen dataclasses (§3) and strict parse-from-JSON (no coercion)
  schema.py        strict JSON output schemas for the provider, one per state,
                   generated from framework and contracts
  projection.py    allowlisted research input per state plus input_digest (from spike research.py)
  leakage.py       blocked bookmaker/odds domains and the price-term scan (spike, unchanged)
  validation.py    the validation pipeline, returning an Outcome (§3.4); never clamps
  calculation.py   deterministic preview through screener.goal_model (§9)
  sealing.py       canonical serialisation, SHA-256 seal, revision hash chain, verify (§10)
  lifecycle.py     run and revision state machine over a Repository protocol;
                   in-memory repository for tests
  provider.py      ResearchProvider protocol, failure taxonomy, FakeProvider for tests
```

**Moving the constants out of `lab.py` (decision D2).**
- `CATEGORIES`, `CATEGORY_KEYS`, `CATEGORY_GUIDANCE`, `CATEGORY_MAX`, `CONTEXT_MAX`, `CONTEXT_ADJUST_NOTE`, `FACTORS_NOTE`, `FACTORS_CAUTION`, `SLIDER_STEP`, `ADJUST_MAX` and `SIDES` move unchanged into `framework.py`.
- `lab.py` replaces their definitions with one import. Every `lab.X` name keeps the same object, so Match Lab behaviour is unchanged.
- A test asserts `lab.X is framework.X` and pins the literal values.
- The frozen spike keeps its own mirror. Only its drift test's parse target changes, from `lab.py` to `match_research/framework.py`. That is a one-line test change recorded against the spike, with no runtime or personality effect: the identity `4a73b5ea3948cb07` does not depend on `lab.py`.
- **Alternative:** leave `lab.py` untouched and make `framework.py` a tested copy. Zero Match Lab diff, but two sources of truth.

### 1.4 Import rules (enforced by a static import-graph test, like the A-API proof)

- `diski9.match_research` may import **only** the Python standard library and `diski9.screener.goal_model`.
- It must not import `dash`, `flask`, `diski9.app`, `diski9.api_football`, `diski9.odds` (until CP9.4), `diski9.ingestion`, `httpx`, `requests`, `openai`, `livekit`, `psycopg` or `sqlalchemy`.
- The test scans every module's imports, including function-level ones.
- No API-Football client, key or ingestion entry point can be reached (D-5).
- The repository module in `diski9.backend` imports `match_research.contracts`, never the reverse.

---

## 2. Spike components: reuse, adapt or retire

The spike (`spikes/lucy/`) stays frozen at `a48a1e1` as the feasibility reference. CP9.2
copies or adapts code into the application; it does not import the spike.

| Spike component | Decision | Notes |
|---|---|---|
| `framework.py`: mirrored constants, `RESEARCH_KEYS`, `LIMITS`, `on_step`, `validate_adjustments`, `methodology_text` | **Reuse** in `match_research.framework` and `validation` | Becomes the source of truth (§1.3). Same exact-decimal step check. The "refuse rather than clip" rule is kept. |
| `framework.EVIDENCE_CLASSES` | **Reuse unchanged** | confirmed, credible_report, speculative_or_conflicting, unavailable (owner §5). |
| `research.py` `SCHEMA` / `CATEGORY` / `FINDING` | **Adapt** | Extended with sources, dates, tiers, incorporation, effects and conflicts (§3). Kept strict (`additionalProperties: false`). |
| `research.py` `INDEPENDENCE_RULES`, `baseline_information`, `projection_for_research`, `input_digest` | **Adapt** | Split per state (§8). The information-cutoff rule is kept and strengthened (§6). |
| `research.py` `STAGES`, `classify`, `REASON_TEXT`, `ResearchFailed` | **Adapt** into `provider.py` | Failure taxonomy: failures never carry numbers. |
| `research.py` request building and `run` (OpenAI) | **Defer to CP9.5** | Real provider adapter. |
| `seal.py` `canonical_hash`, `Run`, `RunStore` | **Adapt** into `sealing.py` and `lifecycle.py` | The in-memory store becomes a repository protocol, then PostgreSQL (§11). |
| `leakage.py` | **Reuse** | Blocked domains and the price-term scan. |
| `markets.py` (mirrored `odds.value` formulas) | **Retire at CP9.4** | Not needed in CP9.2: no EV or comparison here. |
| `core.py` fixture resolution and Match Lab extract | **CP9.4** | CP9.2 consumes a Match Lab payload passed in as data. |
| `lookup.py` quick fact-check | **CP9.5** | Produces no proposals or sealed runs (design §6.5). |
| `budget.py` file ledger | **Retire at production**; its design informs `usage_ledger` (§11.6) | The spike ledger stays spike-only. |
| `profiles.py`, `persona.py`, `agent.py`, `terms.py`, `metrics_log.py`, `token_server.py`, client | **Untouched** | CP9.6 to CP9.8; personality unchanged. |

---

## 3. Data structures and validation contracts

All contracts are frozen dataclasses. Every adjustment is a `Decimal` on the 0.05
grid. Parsing is strict: unknown keys, wrong types or missing fields are a structural
rejection. There is no coercion, defaulting or clamping.

### 3.1 Request and baseline

```
ResearchRequest
  fixture_id: int, competition_id: int, home_team: str, away_team: str
  kickoff_at: datetime (UTC)            research refused at or after kickoff
  as_of: datetime (UTC)                 request time; the reference for freshness
  assistant: "lucy"                     a later value adds Jenkins
  user_id: UUID
  origin: "button" | "text" | "voice"   recorded as an enum, never the utterance
  baseline: Baseline

Baseline
  state: "A" | "B" | "C"
  source: "model" | "market" | None     None only in state C
  label: str                            "Diski 9 Goal Model" / "Market-implied Model"
  estimated_goals: {home, away} | None  rounded to 0.01 exactly as lab.baseline_rounded
  probabilities: 7-outcome dict | None  as shown in Match Lab
  stamp: str | None                     lab.model_context / MarketFit.stamp()
  information_cutoff: datetime | None   A: kickoff of the latest stored result in the model;
                                        B: market capture time
  incorporates: str                     what the baseline is built from (generated per state, §8)
  limitations: tuple[str, ...]          e.g. State B: "reflects prices, not football analysis"
  quality: str | None                   State B fit quality (good / approximate); never prices
  unavailable_reason: str | None        State C
```

### 3.2 Evidence

```
Source
  url: str, publisher: str, title: str | None
  publisher_type: "official" | "specialist_authority" | "journalist_publication"
                  | "statistics_provider" | "unverified_social_fan" | "unknown"
  published_at: datetime | None         None when not stated; never inferred
  retrieved_at: datetime                set by the application, not the model
  independent: bool                     not syndicated or copied from another cited source

EvidenceItem
  id: "e1".."eN"
  claim: str (at most 400 characters; Lucy's own paraphrase, no copied article text)
  team: "home" | "away" | "both" | "neither"
  claim_type: "availability" | "fitness_schedule" | "managerial" | "tactical"
              | "conditions" | "motivation" | "results_standings_h2h" | "other"
  categories: tuple[category key, ...]  which categories it may inform
  event_key: str                        short stable label of the underlying event (§7),
                                        e.g. "home:injury:first-choice-striker"
  evidence_class: one of the four existing classes
  sources: tuple[Source, ...]           at least one, except class "unavailable"
  event_date: date | None               when the event happened or was announced, if stated
  credibility_tier: 1 | 2 | 3 | 4       assessed for this claim (§4); derived by policy,
  credibility_note: str | None          a note is required when the model departs from the default
  temporal: "current" | "recent" | "dated_but_applicable" | "stale" | "undated"
  applicability_note: str | None        required for dated_but_applicable
  baseline_incorporation: "reflected" | "not_reflected" | "uncertain"
  incorporation_basis: str              required when the item supports a non-zero effect
  fact_confidence: "low" | "medium" | "high"
  impact_confidence: "low" | "medium" | "high"
  conflicts_with: tuple[evidence id, ...]
  conflict_resolution: str | None       required if conflicts exist and the class is not
                                        speculative_or_conflicting
  uncertainty: str | None
  post_kickoff: bool                    set by the validator from the dates
```

### 3.3 Category assessment and proposal

```
Effect                                   one reason a value is non-zero
  side: "home" | "away"                  whose estimated goals change
  value: Decimal (0.05 grid, non-zero)
  mechanism: one allowed for the category (§7.1)
  evidence_ids: tuple[str, ...]          at least one
  event_keys: tuple[str, ...]            the events this effect stems from
  relation: "primary" | "distinct_incremental"
  incremental_justification: str         why it is not already in the baseline and why it matters
  distinct_effect: str | None            required for distinct_incremental (§7)
  magnitude_basis: str | None            required from the Moderate band (§5)
  exceptional_justification: str | None  required for the Exceptional band

CategoryAssessment
  key: "context" | "squad" | "fitness" | "tactics" | "conditions"
  home: Decimal | None, away: Decimal | None   None only in state C
  direction_home / direction_away: "up" | "down" | "none" | "unclear"  (all states)
  zero_reason_home / zero_reason_away: ZeroReason | None   required when the value is 0.00
  effects: tuple[Effect, ...]            the effects for each side must sum exactly to the value
  rationale: str (at most 1,000 characters)

ZeroReason = "insufficient_evidence" | "already_reflected" | "immaterial" | "too_uncertain"
             | "conflicting_evidence" | "not_applicable"

ResearchProposal
  state: "A" | "B" | "C"
  categories: exactly the five keys, once each (never "manual"/Section D)
  evidence: tuple[EvidenceItem, ...]
  overlap_note: str
  summary: str, spoken_summary: str
  uncertainty: str
  exceptional: bool                      true if and only if any value or event group is in the Exceptional band
```

### 3.4 Validation outcome (no silent clamping)

The validator runs in a fixed order and returns:

```
Outcome
  status: "accepted" | "rejected"
  reasons: tuple[Reason, ...]            every failed rule, with a code, a location and plain text
  flags: tuple[Flag, ...]                non-blocking review items (§5.4, §6.3)
  preview: Preview | None                only when accepted and state A or B (§9)
```

| Stage | Rejection codes (examples) |
|---|---|
| 1. Structure | `parse_error`, `unknown_field`, `missing_category`, `duplicate_category`, `section_d_present`, `effects_do_not_sum`, `zero_without_reason`, `field_too_long` |
| 2. State | `numbers_in_state_c`, `numbers_missing_in_state_ab`, `baseline_mismatch` (the proposal echoes a different baseline), `research_after_kickoff` |
| 3. Bounds | `outside_category_limit`, `off_step`, `final_outside_0_10` |
| 4. Evidence | `unknown_evidence_ref`, `reflected_evidence_used`, `post_kickoff_evidence_used`, `blocked_domain_evidence_used`, `class_inconsistent_with_sources` (only when the item supports a non-zero effect) |
| 5. Governance | `band_requirement_unmet:<band>:<rule>`, `tier4_only_support`, `exceptional_not_declared`, `exceptional_in_section_b` (impossible within ±1.00, kept as a guard) |
| 6. Double counting | `shared_event_without_distinct_effect`, `event_group_band_unmet` |

**Rejection behaviour (decision D4).**
- The run is stored as `rejected`, with every reason and the evidence labelled "not validated".
- No numbers are shown, previewed or offered for application, and no partial acceptance is made.
- There is no automatic retry in CP9.2. CP9.5 may propose one bounded, budgeted retry.
- **Provider failure** (timeout, refusal, malformed transport) is `failed`, with the stage and reason code, and no numbers (spike behaviour).

---

## 4. Evidence classes and source credibility policy

### 4.1 Two separate dimensions

- **Evidence class** (existing, unchanged) describes the *status of the claim*: confirmed, credible report, speculative or conflicting, unavailable.
- **Credibility tier** (new) describes the *source's authority for this specific claim*.

A Tier 2 journalist can report a confirmed fact, for example quoting the manager's press conference. A Tier 1 club statement can be non-committal ("a late fitness test").

### 4.2 Tiers (owner starting framework) and claim-relative mapping

| Publisher type | Default tier |
|---|---|
| `official`: clubs, leagues, federations, direct statements by managers or players (including their verified accounts) | 1 |
| `specialist_authority`: e.g. a national weather service for conditions, a venue operator for venue changes | 1 for its own domain, else 3 |
| `journalist_publication`: established sports journalists, reputable publications | 2 |
| `statistics_provider`: recognised football statistics and information providers | 3 |
| `unverified_social_fan`: unverified social media, fan sites, rumours | 4 |
| `unknown` | 4 (until shown otherwise) |

**Claim-relative adjustments.** These are a small configurable table, not a mechanical hierarchy:

| Claim type | Adjustment |
|---|---|
| `results_standings_h2h` | A statistics provider is authoritative (effective Tier 1). The Diski 9 store is the primary source for stored facts. |
| `conditions` (weather) | A specialist authority is Tier 1. A club statement about the pitch is Tier 1. |
| `tactical` | Analysis by established journalists is the relevant authority (Tier 2). Tactical *speculation* in any source cannot be `confirmed`. |
| `availability` | Official is Tier 1. A journalist quoting an official is Tier 2 but can support `confirmed` (§4.3). Injury trackers are Tier 3. |

- The model proposes `publisher_type` and the tier. The policy computes the default tier for the claim type.
- A departure requires `credibility_note` and raises a review flag.
- A small configured domain list pins obvious cases: forum and fan domains are Tier 4, bookmaker and odds domains are blocked.
- A tier never overrides more relevant evidence. It only gates what can support numbers (§5).

### 4.3 Consistency rules (deterministic; enforced only for items that support a non-zero effect)

- `confirmed` requires at least one effective Tier 1 source, or at least two independent Tier 2 sources (distinct publisher domains with `independent: true`).
- A claim supported only by Tier 4 sources can at most be `speculative_or_conflicting`.
- Non-empty `conflicts_with` requires class `speculative_or_conflicting`, unless `conflict_resolution` explains which source prevails and why (e.g., a later official statement supersedes an earlier report).
- `unavailable` items carry no sources and support no effects.
- Missing dates or publishers are recorded as missing (`None`) and **never invented**. The model is instructed to leave them empty, and the validator rejects implausible dates (in the future, or after `retrieved_at`).

---

## 5. Adjustment governance and exceptional adjustments

### 5.1 Principles

- The bands are **governance rules, not calibrated football-impact estimates**.
- The requirements use only existing categorical inputs: evidence class, tier, the count of independent sources, confidence levels and freshness labels. There are no numeric scores, weights or probabilities, and therefore no false precision.
- The bands never relax the category limits: Match Context ±1.00, the other four ±2.00.
- **0.00 is always valid** and needs only a `ZeroReason`. Research is never required to produce a non-zero value.
- Fact confidence and impact confidence are checked **separately**. High fact confidence never satisfies an impact requirement.

### 5.2 Bands and requirements

A band is applied to each non-zero side value of a category **and** to each event group's total (§7.3).

| Band | Absolute value | Requirements for the supporting evidence and effect (all must hold) |
|---|---|---|
| **Small** | 0.05–0.25 | At least one supporting item with class `confirmed` or `credible_report`; best effective tier ≤ 3; incorporation is not `reflected`; `incremental_justification` present. |
| **Moderate** | 0.30–0.50 | Class `confirmed`, or `credible_report` from effective Tier ≤ 2 or corroborated by at least two independent sources; `impact_confidence` ≥ medium; incorporation `not_reflected`; item not `undated`, and not `stale` unless `dated_but_applicable`; `magnitude_basis` present. |
| **Substantial** | 0.55–1.00 | Class `confirmed` with `fact_confidence` high, **or** `credible_report` corroborated by at least two independent Tier ≤ 2 sources; `impact_confidence` ≥ medium; incorporation `not_reflected`; no unresolved conflict; `magnitude_basis` must address the mechanism, the replacement or alternative, and why this size rather than smaller. |
| **Exceptional** | 1.05–2.00 (four Section C categories only) | Every supporting item `confirmed` with effective Tier 1 and `fact_confidence` high (**confirmed material circumstances**); `impact_confidence` high; `exceptional_justification` present; the proposal's `exceptional` flag true; no unresolved conflicts. Always flagged for explicit owner attention at approval. |

The step is 0.05, so there is no gap between 0.25 and 0.30.

### 5.3 Implementation sketch

`policy.BANDS` is an ordered tuple of `(upper_bound, requirements)`, and
`governance.check(effect, evidence)` returns the failed rule names.
- Pure functions; table-driven tests cover every band edge (0.25 → 0.30, 0.50 → 0.55, 1.00 → 1.05) and every rule.
- A Tier-4-only effect fails with `tier4_only_support` at any size.
- An effect outside its band's requirements is **rejected, not reduced**.

### 5.4 Aggregate plausibility: flags only, no new caps

For each side, the validator computes the net total of the five categories and the sum
of their absolute values. It raises review flags using the **already approved band
edges**, with no new numbers:

| Flag | Condition | Owner attention |
|---|---|---|
| `aggregate_substantial` | net absolute value > 0.50 | Shown |
| `aggregate_exceptional` | net absolute value > 1.00 | Must be acknowledged at approval |
| `offsetting_adjustments` | sum of absolute values ≥ 1.00 while the net is ≤ 0.25 | Large movements that cancel out deserve review |

Flags never block and never change values. The existing 0–10 final range is the only
aggregate bound, and it rejects.

---

## 6. Temporal relevance and baseline incorporation

### 6.1 Freshness guidelines (configurable; not expiry rules)

| Category | Preferred window (defaults in `policy.FRESHNESS`) |
|---|---|
| Squad & Availability | 72 h before `as_of` (24–72 h preferred) |
| Fitness & Scheduling | the current fixture schedule and the preceding 14 days |
| Tactics & Management | 30 days, emphasising recent matches |
| Match Conditions & Motivation | the latest fixture-specific information. Default 7 days, and 72 h for weather forecasts (decision D7). |
| Match Context (Section B) | the latest results and standings. Head-to-head from earlier seasons is permitted but flagged (per `CONTEXT_ADJUST_NOTE`). |

- The validator computes the age from `event_date`, or else `published_at`.
- Inside the window an item is `current` or `recent`.
- Outside the window the model must label it `dated_but_applicable`, with an `applicability_note` saying why it still holds (e.g., a long-term injury confirmed a fortnight ago with no update). Otherwise it is `stale` and cannot support a non-zero effect.
- `undated` items can support at most the Small band (decision D5).

### 6.2 Three-valued baseline incorporation

Each item states `reflected`, `not_reflected` or `uncertain`, with an `incorporation_basis`.

The validator derives `cutoff_relation` (`before`, `after` or `unknown`) from the item's
dates and `Baseline.information_cutoff`. It records this as **evidence, never a
conclusion**:

| Combination | Treatment |
|---|---|
| `reflected`, any date | Cannot support a non-zero effect (`reflected_evidence_used`). |
| `not_reflected`, dated **after** the cutoff | Allowed. The basis must still explain why the baseline cannot contain it: publication after the cutoff alone is not proof, because the underlying fact may predate it. |
| `not_reflected`, dated **before** the cutoff | Allowed only with a structural basis (e.g., "the Goal Model uses league goals only; a cup match is not in its input"). Flagged `incorporation_contrary_to_dates` for review. |
| `uncertain` | May support at most the **Small** band (decision D5). |

**What each baseline incorporates.** `Baseline.incorporates` is given to the model in
the research input:

- **State A:** this season's league goals scored and conceded, the league's home and away scoring rates, results up to the information cutoff. Injuries, suspensions, managerial changes and schedule are **not inputs**, but their *effects* may already be in the results. For example, a striker absent for eight matches is partly reflected in those eight results. The model must reason about this, and the worked examples (§16.1, §16.4) are in the evaluation fixtures.
- **State B:** market prices at capture time, presumed to reflect public information available before capture. For band purposes, a State B item dated before the capture time and marked `not_reflected` is treated as `uncertain`, which allows at most the Small band. This conservative presumption is decision D5.

### 6.3 Post-kickoff and leakage

- Research is refused at or after kickoff.
- An evidence date at or after kickoff sets `post_kickoff`. Such an item cannot support any effect, and the run is flagged `post_match_information_found`.
- Evidence from a blocked bookmaker or odds domain cannot support any effect.
- A price-term hit in a claim, rationale or summary flags `possible_market_exposure` (spike `leakage.py`). In State A the flag is shown at approval.

---

## 7. Cross-category double counting

### 7.1 Mechanisms per category

Each effect names one mechanism from its category's allowed list. This keeps
attribution honest; for example, a weather effect cannot sit under Squad.

| Category | Allowed mechanisms |
|---|---|
| Match Context | `form_trend`, `standings_context`, `head_to_head` |
| Squad & Availability | `availability_quality`, `lineup_change` |
| Fitness & Scheduling | `fatigue_rotation`, `schedule_travel` |
| Tactics & Management | `managerial_change`, `tactical_setup`, `style_matchup` |
| Match Conditions & Motivation | `weather_pitch`, `venue`, `motivation` |

### 7.2 Event keys

Every evidence item carries an `event_key` naming the underlying real-world event, and
every effect lists the `event_keys` it stems from. The model assigns them; the
validator checks that each key is used consistently by the cited evidence.

Known overlaps in the Match Lab factor lists are called out in the methodology text:
- "Expected starting line-ups" (Squad) and "Squad rotation" (Fitness);
- "Managerial changes" (Tactics) and recent form (Match Context);
- "Title or relegation circumstances" (Conditions) and league position (Match Context).

### 7.3 Rules

1. **One primary effect per event and side.** Across all categories, an event key may have only one `primary` effect for each side. Any further effects from the same event for that side must be `distinct_incremental`, with a `distinct_effect` text naming what is genuinely different. For example: "squad covers the loss of the player's defensive quality; tactics covers the expected change to a back five, which lowers open play for both teams."
2. **Group band.** For each (event key, side), the validator sums the absolute values of all linked effects and applies the §5.2 band to that total. Splitting one 0.80 injury effect into 0.40 Squad plus 0.40 Tactics therefore still needs Substantial-band evidence and justification.
3. **Overlap note.** If any event spans categories, the proposal's `overlap_note` must name it.
4. **Honest limits.** Deterministic checks enforce *structure*: declared links, distinct justifications and group bands. They cannot prove that two texts describe different footballing effects. Semantic judgement stays with the owner at approval, helped by the overlap note and the group listing shown with the proposal.

Effects with no shared event key are independent by declaration. The evaluation set
(CP9.10) includes cases designed to check that the model links related evidence.

---

## 8. State A, B and C contracts

The state comes from the existing `lab.starting_point(r)` on the server, through a thin
adapter that extracts a `Baseline` from the payload. It is never chosen by the model or
the user interface. All three states use the same five categories, evidence rules and
sealing.

| | State A: Diski 9 model baseline | State B: market-implied estimated goals | State C: no suitable numerical baseline |
|---|---|---|---|
| Starting point | Goal Model estimated goals and probabilities | Reliable market fit (`MarketFit.payload`): estimated goals and fit quality | None (`unavailable_reason` recorded) |
| Research input (`projection.py`, allowlist) | fixture, baseline, cutoff, `incorporates`, form, positions, head-to-head, schedule, league baseline, freshness | the same, with the baseline labelled "market-implied starting point" plus its limitations and capture time | fixture, form, positions, head-to-head, schedule; no baseline numbers |
| Excluded from input (property test) | all odds, consensus, bookmaker names, market probabilities, EV, comparisons | **also** odds, consensus prices, bookmaker names, payouts, EV, residuals and market probabilities: only the derived estimated goals are passed (decision D9) | all of these, and all estimated goals and probabilities |
| Methodology framing | "adjust only for what the model cannot know" | "did the market over- or under-react? A known injury is not automatically an adjustment" (design §6.3) | "assess and explain; do not quantify" |
| Output | ten values with effects, evidence and directions | ten values (relative to the market baseline) | directions, evidence and zero reasons only; **every value `None`**; numbers are rejected (`numbers_in_state_c`) |
| Deterministic preview | yes | yes (labelled subjective; Your View value rules at CP9.7-A, D-4) | **none**: no estimated goals, probabilities, EV or adjustments |
| Market comparison / EV | only after the seal, deterministic (CP9.4) | **only after the seal**, deterministic (CP9.4); amended 3 Dec 2026 (P9-CP92B-PROV-ACCEPT, §20.2). Originally "never". | never |
| Seal | yes | yes | yes (qualitative record) |

For State B, the D-4 rule is unchanged: offered odds, payouts, expected value and
apparent betting opportunities are structurally absent from the research input and
are never produced by research.

---

## 9. Deterministic calculation integration

`calculation.preview(baseline, proposal) -> Preview`, for state A or B and accepted
proposals only:

1. **Base:** `Baseline.estimated_goals`, already rounded to 0.01 as `lab.baseline_rounded`.
2. **Totals per side:** `context` = Match Context value; `categories` = the sum of the four Section C values. Exact `Decimal` arithmetic.
3. **Final** = base + context + categories, computed exactly as `lab.breakdown` does with Section D = 0. A final outside 0–10 has already been **rejected** by validation; it is never clipped. The Match Lab display clip applies only to user-entered values and stays unchanged.
4. **Probabilities:**
   - **Unadjusted** (all values 0.00): the baseline's own probabilities, exactly as Match Lab shows them (`user_estimates` returns None).
   - **Adjusted:** `screener.goal_model.markets(final_home, final_away)`, covering all seven outcomes of the Match Lab markets (1X2, BTTS, Over/Under 2.5).
5. **The Preview keeps the original baseline**, the proposed scenario and the deltas side by side. It is labelled "proposed scenario", never "applied".

**Not in CP9.2:**
- the State A market comparison and EV after the seal (`odds.value`, CP9.4, after the enum move);
- applying a proposal to Your View, which happens in CP9.7 through the existing `save_your_view` after an explicit click. The user's Section D values are preserved, values are replaced rather than added to, and the D-9 refusals apply.

LLM-generated probabilities, odds or EV are never accepted. The output schema has no
fields for them, and the validator rejects unknown fields.

**Parity tests:**
- for random valid proposals, the preview finals equal `lab.breakdown(base, state)` finals with `manual = 0`;
- the preview probabilities equal `lab.adjusted_probabilities(...)`.

There are no automatic changes to the model, Your View or the portfolio.

---

## 10. Sealing, provenance and revision lifecycle

### 10.1 Run lifecycle

```
request ──state gate──► running ──► provider result ──► validate ──► sealed    (accepted)
   │ (refused: after kickoff,          │                        └──► rejected  (no numbers)
   │  ambiguous fixture, not visible,  └──► failed (stage + reason code, no numbers)
   │  over budget, duplicate running)  └──► cancelled
   ▼
 nothing stored except a ledger row if any cost was incurred
```

- **Seal.** `sealing.seal(run)` is SHA-256 over canonical JSON: sorted keys, compact separators, decimals as fixed two-place strings, UTC ISO timestamps. It covers:
  - request metadata (fixture, kickoff, assistant, origin);
  - the `Baseline` snapshot;
  - `input_digest`, `methodology_version` (hash of the generated methodology text) and `policy_version` (hash of the policy tables);
  - provider and model settings (no secrets);
  - the validated proposal and the outcome.
- Rejected runs are hashed in the same way, for audit.
- **Verification.** `verify(run)` recomputes the hash, which makes sealed runs reproducible.
- **Reveal (State A).** `revealed_at` is set once, by the deterministic comparison in CP9.4, and only on a sealed run.

### 10.2 Revisions (append-only, approval-gated)

- A revision is proposed by the assistant (after discussion) or by the user, with a reason. It carries the **full ten values**, so it replaces rather than adds, together with its effects and evidence references, which may include new evidence.
- It is validated by **the same validator**. An invalid revision is refused and not stored.
- `revised_after_reveal` is set when the run's `revealed_at` is not null. Those revisions are labelled "revised after market reveal".
- **Hash chain:** `revision_hash = sha256(previous_hash ‖ canonical(revision))`, where the first `previous_hash` is the run's seal. Verification walks the chain.
- **Explicit approval.** A set-once decision (`approved` or `declined`), with the deciding user and time. Only the run's own user, the owner of the Your View it would affect, can decide.
- The **current proposal** is the latest approved revision, or the sealed original. Declined and undecided revisions never become current.
- **Application** is a separate CP9.7 user action. It is recorded in `app.audit_log` (action `research.applied`, target the run or revision identifier and hash), and the sealed original stays immutable.

---

## 11. Database schema and migration

### 11.1 Schema name: `lucy` or a neutral name (decision D3)

| Option | For | Against |
|---|---|---|
| `lucy` (D-3 as approved in principle) | Matches the existing D-3 wording and the `lucy.*` entitlement keys | Jenkins (public) would keep its research in a schema named after the private personality, or the infrastructure gets duplicated. The name suggests the access boundary is the schema, when it is really entitlement plus row ownership. |
| **`match_research` (recommended)** | Neutral about personality. Matches the package. One analytical store for Lucy and Jenkins, keyed by `assistant`. | Amends the D-3 wording, a documentation change only. |
| `research` | Short | Easily confused with the existing `diski9.research` statistical package |

**Lucy's private boundary does not depend on the schema name.** It is enforced by:
- the `lucy.research` entitlement at the endpoint and in the service;
- the `assistant` column;
- every query being keyed by (`user_id`, `assistant`).

Jenkins later needs a new allowed `assistant` value, a `jenkins.*` feature seed and its
own service paths. A Jenkins code path can never read rows where `assistant = 'lucy'`,
which is tested.

### 11.2 Tables

**`match_research.runs`** (one row per structured research request that reached the provider)

| Column | Type | Notes |
|---|---|---|
| `id` | `uuid` PK, default `gen_random_uuid()` | |
| `user_id` | `uuid NOT NULL` FK `app.users(id)` | the requesting user; deletion is restricted (users are soft-deleted) |
| `assistant` | `text NOT NULL CHECK (assistant IN ('lucy'))` | extended by a later migration for Jenkins |
| `fixture_id` | `bigint NOT NULL` | football store identifier (SQLite today, so no FK) |
| `competition_id` | `integer NOT NULL` | |
| `kickoff_at` | `timestamptz NOT NULL` | |
| `origin` | `text NOT NULL CHECK (origin IN ('button','text','voice'))` | |
| `baseline_state` | `char(1) NOT NULL CHECK (baseline_state IN ('A','B','C'))` | |
| `baseline_home`, `baseline_away` | `numeric(4,2)` | `CHECK ((baseline_state = 'C') = (baseline_home IS NULL AND baseline_away IS NULL))` |
| `baseline_stamp` | `text` | null only in C |
| `information_cutoff` | `timestamptz` | |
| `baseline` | `jsonb NOT NULL` | the `Baseline` snapshot; contains no odds (checked by the application and by tests) |
| `input_digest` | `char(64) NOT NULL` | |
| `methodology_version`, `policy_version` | `char(16) NOT NULL` | |
| `provider`, `model` | `text NOT NULL` | |
| `provider_settings` | `jsonb NOT NULL` | reasoning, tool limits, timeout; **never credentials** |
| `status` | `text NOT NULL CHECK (status IN ('running','sealed','rejected','failed','cancelled'))` | |
| `record` | `jsonb` | the validated or attempted proposal and outcome (§3); null for running, failed and cancelled |
| `outcome_codes` | `text[] NOT NULL DEFAULT '{}'` | rejection codes, or the failure stage and reason |
| `flags` | `text[] NOT NULL DEFAULT '{}'` | e.g. `possible_market_exposure`, `aggregate_exceptional` |
| `record_hash` | `char(64)` | `CHECK ((status IN ('sealed','rejected')) = (record_hash IS NOT NULL))` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` | the retention clock |
| `finalised_at` | `timestamptz` | `CHECK ((status = 'running') = (finalised_at IS NULL))` |
| `revealed_at` | `timestamptz` | `CHECK (revealed_at IS NULL OR (status = 'sealed' AND baseline_state = 'A'))` |

**`match_research.revisions`**

| Column | Type | Notes |
|---|---|---|
| `id` | `bigint GENERATED ALWAYS AS IDENTITY` PK | |
| `run_id` | `uuid NOT NULL` FK `runs(id)` | the run must be `sealed` (trigger check) |
| `seq` | `integer NOT NULL CHECK (seq >= 1)` | `UNIQUE (run_id, seq)` |
| `proposed_by_kind` | `text NOT NULL CHECK (... IN ('assistant','user'))` | |
| `proposed_by_user` | `uuid NOT NULL` FK `app.users(id)` | the run's user |
| `reason` | `text NOT NULL CHECK (length(reason) BETWEEN 1 AND 1000)` | |
| `record` | `jsonb NOT NULL` | the full validated ten values with effects and evidence |
| `revised_after_reveal` | `boolean NOT NULL` | |
| `previous_hash`, `revision_hash` | `char(64) NOT NULL` | hash chain |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` | |
| `decision` | `text CHECK (decision IN ('approved','declined'))` | set once |
| `decided_by` | `uuid` FK `app.users(id)` | set once; must equal the run's `user_id` (trigger) |
| `decided_at` | `timestamptz` | set once; `CHECK ((decision IS NULL) = (decided_by IS NULL) AND (decision IS NULL) = (decided_at IS NULL))` |

**`match_research.usage_ledger`** (insert-only; counts and estimated costs only)

| Column | Type | Notes |
|---|---|---|
| `id` | `bigint GENERATED ALWAYS AS IDENTITY` PK | |
| `at` | `timestamptz NOT NULL DEFAULT now()` | |
| `user_id` | `uuid NOT NULL` FK `app.users(id)` | |
| `assistant` | `text NOT NULL CHECK (assistant IN ('lucy'))` | |
| `run_id` | `uuid` FK `runs(id)` | null for conversation or lookup usage |
| `operation` | `text NOT NULL CHECK (operation IN ('research','lookup','conversation','stt','tts','media'))` | CP9.2 writes only `research` |
| `provider`, `model` | `text NOT NULL` | |
| `units` | `jsonb NOT NULL` | tokens, searches, characters, seconds |
| `estimated_usd` | `numeric(10,6) NOT NULL CHECK (estimated_usd >= 0)` | |
| `safety_factor` | `numeric(4,2) NOT NULL` | |
| `cap_relevant_usd` | `numeric(10,6) NOT NULL` | |
| `basis` | `text NOT NULL CHECK (basis IN ('estimated','plan_covered'))` | |

**Evidence storage choice (decision D3b).**
- Evidence and sources live inside the sealed `record` JSONB, not in separate evidence tables.
- The record is hashed as one canonical document, validated by one application validator, purged with its run, and never queried relationally in Phase 9.
- Normalised `evidence` and `sources` tables would duplicate the sealed content and complicate the hash and purge.
- If calibration analysis is approved later (deferred, design §18), derived views or tables can be added then.

### 11.3 Constraints, triggers and indexes

- **`runs` guard trigger:**
  - `running` → a terminal status, once, setting `record`, `record_hash`, `outcome_codes`, `flags` and `finalised_at` together;
  - `revealed_at` set once on a sealed State A run;
  - every other UPDATE raised;
  - no TRUNCATE.
- **`revisions` guard:** insert-only apart from setting the three decision columns once (the `app.set_once` pattern); insert requires a sealed run; `decided_by` must equal the run's user.
- **`usage_ledger`:** insert-only.
- **DELETE on all three tables** is allowed **only for rows older than the retention period** (`created_at` or `at` < `now() - interval '13 months'`). The guard enforces this regardless of role, so even the owner role cannot delete young research by accident.
- **Indexes:**
  - `runs (user_id, assistant, created_at DESC)`;
  - `runs (user_id, assistant, fixture_id)`;
  - `runs (created_at)` for the purge;
  - a partial unique index on `runs (user_id, assistant, fixture_id) WHERE status = 'running'`, so there is one live research per fixture;
  - `revisions (run_id, seq)` (unique);
  - `usage_ledger (user_id, at)`, `usage_ledger (at)` and `usage_ledger (run_id)`.

### 11.4 Ownership and access control (existing conventions)

- **The schema is created by the migration owner.** `REVOKE ALL` from `PUBLIC`, `anon` and `authenticated`. Row-level security is enabled on every table, with explicit runtime-role policies.
- **Roles are created outside migrations** (docs/backend.md convention); grants apply only if the role exists:
  - **`diski9_app`** (web):
    - `USAGE`;
    - `SELECT` on all three tables;
    - `UPDATE (decision, decided_by, decided_at)` on `revisions` only;
    - `INSERT` on `revisions` (a user's own revision).
  - **Research worker role** (proposed name `diski9_research`; creation and deployment wiring wait for the Phase 6 approvals):
    - `USAGE`;
    - `INSERT` on `runs`, `revisions` and `usage_ledger`;
    - `UPDATE` on `runs` (finalisation and reveal only; guarded);
    - `SELECT`;
    - **no privileges in `app`** beyond the narrow read views defined in CP9.4.
  - **No runtime role has DELETE.**
- **Row ownership** is enforced in the service and repository layer (every query keyed by `user_id` and `assistant`), which matches the existing `app` schema pattern of runtime-role policies with service filtering. Tests prove that one user cannot read another's runs and that a non-Lucy assistant path cannot read Lucy rows.

### 11.5 Research-run lifecycle in the database

1. INSERT `running` (the partial unique index prevents duplicates).
2. A single UPDATE to `sealed`, `rejected`, `failed` or `cancelled`, with the hash.
3. Optional `revealed_at`.
4. Revisions INSERTed, then decided once.
5. Purge after 13 months.

### 11.6 Usage ledger design

- It mirrors the spike ledger's proven basis: estimated cost, a safety factor, a cap-relevant amount, and a plan-covered basis for Cartesia.
- One row is written per provider call or group of calls attributable to a run. Rows hold counts only: no prompts, responses, transcripts or audio.
- Per-user and per-assistant budget checks read it (CP9.5 and CP9.6).
- Per-beta-tester limits stay deferred (D-11).

### 11.7 Retention and purge behaviour (designed and tested, not scheduled)

- **Purge function.** `match_research.purge_expired() RETURNS TABLE (runs int, revisions int, ledger int)` is `SECURITY DEFINER`, owned by the migration owner, with `EXECUTE` revoked from all runtime roles. It deletes, in this order:
  1. ledger rows that are expired or belong to expired runs;
  2. revisions of expired runs;
  3. expired runs.
- **Guard.** The guard trigger independently refuses deletion of anything younger than 13 months.
- **Invocation.** Manual only, from an operator CLI command, in CP9.2. **No scheduler or Phase 6 change.** Wiring it into the job runner waits for the Phase 6 scheduler approvals.
- **Changing the period** requires a migration, which keeps the change deliberate and auditable.

### 11.8 Upgrade

The migration creates:
- the schema;
- the three tables, with their checks;
- the guard functions and triggers;
- the indexes;
- row-level security and policies;
- the conditional grants;
- the purge function.

It contains no data and no seed changes, because the `lucy.*` features already exist.

### 11.9 Downgrade

Downgrade drops the purge function, the triggers, the tables and the schema. **It
refuses with an exception if any row exists**, because research history must not be
destroyed by a schema rollback. An explicit operator procedure, documented, is
required to empty the tables first (decision D10).

The upgrade, the downgrade, the refusal and a repeat upgrade are tested on the
disposable PostgreSQL cluster.

### 11.10 Migration number

- The head is `app_0012` on this branch and on Phase 8 (`80e3144`), so `app_0013` is free today.
- Because Phase 8 (CP4B, CP4C, closure) may add a migration before the Phase 8 → Phase 9 merge, the number is **assigned at implementation**, after re-verifying both heads.
- If Phase 8 has taken `app_0013`, this migration takes the next number and revises the Phase 8 head after the approved merge.
- Stage 3 (§14) can wait for that merge if the owner prefers (decision D11).

---

## 12. Privacy and retention

| Item | Treatment |
|---|---|
| Full third-party articles | **Not stored.** Claims are Lucy's own paraphrases (400 characters at most), with citations: URL, title, publisher and dates. |
| Raw provider responses | **Not stored.** Only the parsed, validated record and usage counts. |
| Conversation transcripts and audio | **Not stored** (unchanged). Research records only the `origin` enum, never the utterance. |
| Credentials and configuration values | Never in `provider_settings`, records, logs or hashes. A test asserts that no environment values or key-shaped strings appear in stored records. |
| Retention | 13 months (D-3), subject to the provider content-retention terms **[A]**, privacy review and final schema approval. Purge tested, not scheduled. |
| Third-party citation terms | OpenAI requires clickable citations for web search results **[V]**. Retaining citations and summaries for 13 months is still to be confirmed against OpenAI's terms **[A]** (design §11, technical assumption 7). |
| Provider assurances | Retention, region, observability and contracts remain **open** (P9-CP91B-CLOSE). |

---

## 13. Offline testing and acceptance criteria

Everything runs offline: no network, no provider, no paid calls. The test layers are:

- **Unit and table tests:**
  - every validation stage and rejection code;
  - every governance band edge and rule;
  - the tier mapping and claim-relative table;
  - freshness windows;
  - the incorporation matrix;
  - event-group bands;
  - the zero-reason requirement.
- **Property tests** (hypothesis, already a dependency):
  - valid proposals always yield finals within 0–10 that equal `lab.breakdown`;
  - off-step, out-of-limit or Section D input always rejects;
  - the validator never returns modified values (no clamping);
  - the research input never contains odds or market keys or values, for each state.
- **Golden fixtures:** the seven worked examples in §16, plus malformed and adversarial variants (inflated values, split double counting, Tier-4-only support, invented dates, numbers in State C, LLM probabilities). The expected outcomes are stored as JSON.
- **Sealing:** hashes are reproducible, any tampered byte fails verification, and the revision chain verifies end to end.
- **Lifecycle (in memory):** state transitions, a duplicate running research, approvals by the wrong user, a revision before the seal, the reveal gate.
- **Boundaries:**
  - the import graph has no API-Football, Dash, provider or database imports;
  - `lab.X is framework.X`;
  - the spike drift test is repointed and passing;
  - the existing Match Lab test suite passes unchanged.
- **PostgreSQL (Stage 3, disposable cluster):**
  - upgrade, downgrade, downgrade refusal with data, repeat upgrade;
  - triggers (immutability, set-once, retention-guarded delete);
  - privileges for each role;
  - purge with back-dated rows;
  - row-ownership isolation.

**Acceptance criteria:**
1. Every proposal is validated against the limits, the 0.05 step and the 0–10 range. There is no clamping, and every rejection carries explicit codes.
2. Every non-zero effect cites evidence with a class, sources (or recorded absence) and dates, and meets its governance band. Effects supported only by Tier 4 sources are rejected.
3. Reflected evidence never supports a non-zero value. Uncertain incorporation is limited to the Small band. Post-kickoff and blocked-domain evidence support nothing.
4. Shared events across categories need distinct justifications, and event groups meet the band for their combined size.
5. An all-zero proposal is accepted, and its preview equals the baseline.
6. State C stores no numbers and returns no preview. State B carries no odds, prices or EV. State A input is market-free.
7. Preview probabilities come only from `goal_model.markets` and match the Match Lab functions.
8. Sealed runs reproduce their hash. Revisions are append-only, hash-chained and approval-gated. Nothing is applied automatically.
9. The migration upgrades and downgrades cleanly, refuses a destructive downgrade, enforces immutability and the retention-guarded purge, and grants match §11.4.
10. The full application suite passes, the spike suite (391) passes, ruff is clean, and there are no API-Football imports.

The CP9.2 criteria in the parent record (§12.1) are all included. Its "combined goals
outside 0–10" criterion becomes "rejected", consistent with "no silent clamping".

### 13.1 Revised regression strategy (owner, 3 Dec 2026; P9-CP92-TEST-STRATEGY)

- **After each sub-stage (A, B, C):**
  - cumulative targeted regression: every `test_match_research_*` file, plus the application tests that touch changed code (Match Lab, Your View, State A/B/C);
  - ruff lint and format;
  - dependency-isolation and API-Football guard checks;
  - the complete offline spike suite.
- **CP9.2-C adds:** migration (upgrade, downgrade, refusal), persistence, access-control and database-security tests on a disposable PostgreSQL cluster.
- **Commits:** a separate commit and acceptance record per sub-stage; intermediate commits use `[skip ci]`.
- **Final gate:** **one authoritative full GitHub CI run after CP9.2-C**, before final CP9.2 acceptance. The acceptance criteria above are not waived or reduced.
- **Provisional acceptance:** sub-stage acceptance is provisional until that run passes.
- **Superseded runs for `7e0d448`:** CI run #197 and a local full run were started before the change and cancelled or stopped deliberately. They are **not** passes (§17).

---

## 14. Implementation sequencing and effort

**Recommendation: three acceptance stages within CP9.2**, each ending with tests,
documentation and an owner review. The scope is cohesive, but persistence carries a
separate migration-approval and Phase 8 timing risk, and the analytical core deserves
review before anything is stored.

| Stage | Scope | Indicative effort |
|---|---|---|
| **CP9.2-A: analytical core** | `framework` (with the `lab.py` import and spike drift repoint), `policy`, `contracts`, `validation`, governance, temporal, incorporation and double-counting rules, `calculation`, golden fixtures for §16, property tests | 6–8 h |
| **CP9.2-B: research record** | `projection` per state, `schema` generation, `leakage`, `sealing`, `lifecycle` (in memory), `provider` interface with `FakeProvider` and failure taxonomy | 3–5 h |
| **CP9.2-C: persistence** | Migration (number assigned then), PostgreSQL repository, purge function and CLI command (manual), privilege and row-level-security tests, documentation | 4–6 h |
| **Total** | | **13–19 h** (about 3–4 working sessions) |

- This is above the parent record's 10–16 h, because of the governance bands, the claim-relative tiers, the cross-category double-counting rules and the explicit State C contract added by this brief.
- No paid usage.
- Stages A and B touch only new files, plus the one-line import change in `lab.py`.

---

## 15. Remaining decisions and assumptions

**Needed before CP9.2-A:**

| # | Decision | Recommendation |
|---|---|---|
| D1 | Package location | `src/diski9/match_research/`, because `src/diski9/research/` is taken |
| D2 | Constants source of truth | Move the constants into `framework.py`; `lab.py` imports and re-exports them; repoint the spike drift test (one line) |
| D4 | Rejection behaviour | Store as rejected, suppress numbers, label evidence "not validated", no automatic retry |
| D5 | Conservative presumptions | `uncertain` incorporation, `undated` evidence and State B pre-capture "not reflected" items limited to the Small band |
| D6 | Class and source consistency | `confirmed` requires Tier 1 or two independent Tier 2 sources; enforced only where an item supports a non-zero value |
| D7 | Freshness defaults | as §6.1; Conditions 7 days, weather 72 h |
| D8 | Governance band rules | as §5.2; aggregate flags only (§5.4) |
| D9 | State B research input | derived estimated goals only; no market probabilities, consensus or prices |
| — | Staging | three stages as §14 |

**Needed before CP9.2-C:**

| # | Decision | Recommendation |
|---|---|---|
| D3 | Schema name | `match_research` (amends the D-3 wording); keyed by `assistant` |
| D3b | Evidence storage | inside the sealed JSONB record; no normalised evidence tables |
| D10 | Downgrade | refuse while rows exist |
| D11 | Migration timing | assign the number at implementation; optionally wait for the Phase 8 merge |
| D12 | Worker role | name `diski9_research`; created outside migrations at deployment (Phase 6 approvals) |

**Open assumptions:**
- OpenAI terms on retaining third-party content for 13 months **[A]**.
- Provider retention, region, observability and contracts (open since P9-CP91B-CLOSE).
- How well the model fills the richer schema (event keys, dates, tiers) is untested. It is checked offline only with fakes; live behaviour is CP9.5 under a separately approved budget.
- The bands are uncalibrated governance; calibration is deferred (design §18).

**Unchanged safeguards (reconfirmed):**
- no direct or indirect, user-initiated API-Football calls, and no API-Football dependency in the package;
- existing approved ingestion unchanged;
- Lucy private to the owner and explicitly authorised beta users;
- Jenkins the future public personality, out of scope;
- portfolio review read-only;
- no paid or live provider calls, no provider upgrades or new recurring commitments;
- no scheduler or Phase 6 changes;
- `main` and production untouched; Phase 8 untouched;
- the accepted personality and provider configuration unchanged.

---

## 16. Worked examples (synthetic)

All teams, people, sources and dates are invented. The fixture is **Harbour City (home)
v Ridgeway Rovers (away)**, kickoff Saturday 15:00 UTC, research requested Friday
12:00 UTC. Probabilities are computed with `screener.goal_model.markets` and shown to
one decimal place. Values are estimated goals, not shot-based xG.

### 16.1 Confirmed injury, uncertain numerical impact (State A)

- **Baseline:** 1.48 v 1.12. Information cutoff: last Saturday. Probabilities: H 45.4 / D 25.9 / A 28.7; BTTS yes 52.0; Over 2.5 48.2.
- **Evidence e1:** "Harbour City's first-choice striker is out for three weeks with a hamstring injury sustained in Wednesday training."
  - Source: club website (official, Tier 1), Thursday.
  - `confirmed`, fact confidence high.
  - Incorporation: `not_reflected` (injured after the cutoff; he started every league match so far).
  - Impact confidence **low**: his replacement has scored in two cup starts, and the team's goals are spread across several players.
- **Valid proposal:** Squad home −0.15 (Small; mechanism `availability_quality`; justification and incremental reason given). All other values 0.00, with zero reasons.
  - Final 1.33 v 1.12.
  - Preview: H 41.5 / D 27.1 / A 31.4; BTTS yes 49.6; Over 2.5 44.3.
- **Invalid variant:** the model proposes Squad home −0.60 with impact confidence low. The result is **rejected** with `band_requirement_unmet:substantial:impact_confidence`. The value is not reduced to −0.25; the run stores the reasons and shows no numbers.

**Point illustrated:** fact certainty (high) does not satisfy the impact requirement.

### 16.2 One event affecting several categories (State A)

- **Baseline:** 1.60 v 1.24.
- **Evidence e2:** "Ridgeway's captain and holding midfielder is suspended (fifth booking)." League disciplinary list (Tier 1), `confirmed`, `not_reflected`. `event_key = away:suspension:captain`.
- **Evidence e3:** "The caretaker manager said he will 'stay compact' without the captain." Press conference quote reported by a newspaper (Tier 2), `credible_report`. Same event key.
- **Valid proposal:**
  - Squad home +0.15: primary. Losing the screening midfielder weakens Ridgeway's defence.
  - Tactics home −0.10 and Tactics away −0.05: `distinct_incremental`. The `distinct_effect` text: "a deeper, compact set-up lowers open play for both teams; this is the tactical response, not the loss of defensive quality."
  - Overlap note names the event.
  - Group check (home): |+0.15| + |−0.10| = 0.25 → Small, satisfied by e2 and e3.
  - Final 1.65 v 1.19. Preview: H 48.1 / D 24.3 / A 27.6; BTTS yes 56.2; Over 2.5 54.0.
- **Invalid variant:** Squad home +0.30 and Tactics home +0.30, both described as "the absence weakens the defence", with the second effect marked `primary`.
  - **Rejected:** `shared_event_without_distinct_effect`.
  - Had it been marked distinct, the group total of 0.60 would need Substantial-band evidence (`event_group_band_unmet`).

### 16.3 Conflicting team news (State A)

- **e4:** National newspaper (Tier 2), Thursday: "Harbour's goalkeeper trained fully and is expected to start."
- **e5:** Fan account (Tier 4), Friday: "Keeper out, back-up starts."
- **e6:** Manager's press conference (Tier 1), Friday: "He'll have a late fitness test."
- **Result:** the items conflict (`conflicts_with`), and the claim class is `speculative_or_conflicting`.
- **Valid proposal:** Squad away 0.00 (`conflicting_evidence`). The rationale preserves the conflict and states the direction if the keeper is ruled out (`direction_away: unclear`).
- **Invalid variant:** Squad away +0.40 citing e5. **Rejected:** `tier4_only_support`, plus `class_inconsistent_with_sources`.

**Point illustrated:** the conflict is preserved, not resolved by invention.

### 16.4 Information already in the baseline (State A)

- **e7:** "Ridgeway have won their last five league matches."
  - Source: statistics provider (effective Tier 1 for results), dated before the cutoff.
  - Incorporation: `reflected`. Context away 0.00 (`already_reflected`).
- **e8:** An article published **after** the cutoff reports that Ridgeway's winger "remains out with the knee injury he suffered in September".
  - Incorporation: `reflected` (in part). Eleven league matches without him are already in the results.
  - Squad away 0.00 (`already_reflected`).
  - **Point:** publication after the cutoff did not make the information new.
- **e9:** Ridgeway won a midweek cup tie after the cutoff.
  - `not_reflected` (structural: the model uses league goals only), but immaterial against lower-league opposition.
  - Context away 0.00 (`immaterial`).
- **Variant:** Context away +0.20 citing e7. **Rejected:** `reflected_evidence_used`.

### 16.5 All five adjustments zero (State A)

- A mid-table fixture: no new absences, normal rest, no managerial change, mild weather.
- All ten values are 0.00, each with a zero reason (`insufficient_evidence`, `not_applicable` or `immaterial`).
- **Accepted:** the preview is flagged unadjusted and the probabilities equal the baseline exactly.
- The run is sealed like any other.

**Point illustrated:** a zero result is a valid and complete research outcome.

### 16.6 Market-implied baseline (State B)

- **Fixture:** a European tie the Goal Model does not cover.
- **Baseline:** a reliable market fit (quality "good"), 1.62 v 1.05, captured Friday 10:00. The input contains only these estimated goals, the label, the limitations and the capture time: no prices, bookmakers or consensus.
- **e10:** Thursday report of a Harbour winger's illness.
  - Dated before capture; the market presumably knew.
  - Treated as `uncertain` (Small band at most). The model judges it already priced: 0.00 (`already_reflected`).
- **e11:** Club statement (Tier 1), Friday 13:00, **after capture**: "Ridgeway's first-choice centre-back has been ruled out."
  - `confirmed`, `not_reflected`; impact confidence medium.
  - Squad home +0.20 (Small).
  - Final 1.82 v 1.05. Preview (subjective, State B): H 55.4 / D 22.9 / A 21.7; BTTS yes 54.5; Over 2.5 54.7.
- No independent edge or EV is shown (D-4). The Your View value rules follow at CP9.7-A.
- **Variant:** if the output mentions "the odds have drifted, value on Harbour", the run is flagged `possible_market_exposure`, and any probability or EV field is rejected as `unknown_field`.

### 16.7 No valid numerical baseline (State C)

- **Fixture:** early season, below the model's minimum matches, and no reliable market fit (`unavailable_reason` recorded).
- **Output:** evidence and directions only. For example, Squad home `direction: down` with a confirmed striker absence; every value `None`; zero reasons where relevant.
- No preview, probabilities, estimated goals or EV.
- **Variant:** any numeric value is **rejected** with `numbers_in_state_c`.

---

## 17. CP9.2-A implementation record

**Scope delivered:** the analytical core only (owner authorisation P9-CP92-DESIGN-ACCEPT).
- Pure package `src/diski9/match_research/`: standard library plus `diski9.screener.goal_model`.
- Nothing persisted, no provider calls, no migration.

| Module | Content | Reuse |
|---|---|---|
| `framework.py` | The Match Lab categories, factors, guidance, limits, 0.05 increment, 0–10 range and `SIDES`, moved verbatim from `lab.py` (`lab.py` imports them, D2); research keys, limits, labels, evidence classes, exact `on_step` | spike `framework.py` |
| `policy.py` | Claim-relative tiers, freshness windows (including weather 72 h and the 14-day schedule look-ahead), governance bands, mechanisms, zero reasons, text limits, `POLICY_VERSION` | new (design §4–§7) |
| `contracts.py` | `Baseline` (State A/B/C; `from_starting_point`; `research_view` allowlist), `ResearchContext`, `Source`, `EvidenceItem`, `Effect`, `CategoryAssessment`, `ResearchProposal`; strict parser | spike `research.py` schema, extended |
| `validation.py` | The rule pipeline and `Outcome` (five kinds) | spike `validate_adjustments`, extended |
| `calculation.py` | Deterministic preview: `lab.breakdown` arithmetic and `goal_model.markets` | spike rule "refuse rather than clip" |
| `methodology.py` | Personality-neutral methodology text per state | spike `methodology_text` and `INDEPENDENCE_RULES` |
| `leakage.py` | Blocked domains and price-term scan | spike `leakage.py`, unchanged |

**Refinements made during implementation (all simplifications or owner-requested):**
1. **Event keys on effects are derived** from the cited evidence (no separate field), so an effect cannot claim an event its evidence does not support.
2. **Independence** uses `Source.derived_from`, the original report a source relays, in place of a free `independent` flag. Sources sharing an origin or a domain count as one line of reporting (D6: syndication and repeated quotes are not corroboration).
3. **Temporal relevance is computed**, not stated: freshness comes from the dates. Older evidence remains usable with an `applicability_note` (D7).
4. **Stated credibility tiers:** governance uses the stricter of the stated tier and the policy tier. A stated upgrade is flagged and never relaxes a gate.
5. **Future event dates** (a scheduled fixture, a match-day forecast) do not make information recent. Only past event dates and publication dates count for freshness and for the cutoff relation. (This was found by the weather test.)
6. **Combined event magnitude** is the sum of absolute values per event and team (D8). Opposite-signed effects never cancel for governance, and each effect is also checked on its own. A combined event magnitude above 2.00 is rejected (`…:beyond_limits`), because it exceeds the highest approved band. Owner review requested (P9-CP92A-IMPL).
7. **Fixture schedule** (owner instruction, 3 Dec 2026):
   - Fitness & Scheduling reviews the preceding 14 days and the upcoming 14 days for both teams.
   - Evidence may set `scheduled_event` (with the fixture date). An upcoming fixture is then pre-match information, not post-kickoff leakage.
   - Scheduled fixtures more than 14 days after kickoff cannot support a number.
   - A fixture list alone never justifies an adjustment (`schedule_alone_insufficient`); evidence of its effect on this match is required.
   - Effects in Squad, Tactics or Conditions share the fixture's event key, so the double-counting rules apply.
   - The Match Lab guidance text is unchanged; the instruction lives in the methodology.
8. **The voice summary is left out of the core contract.** `spoken_summary` belongs to the assistant layer, so the core stays personality-neutral.
9. **`leakage.py` and the per-state `research_view` arrive in A,** because the State and leakage acceptance criteria need them. The full research projection (form, positions, head-to-head) stays in CP9.2-B.

**Outcome kinds (D4):**

| Kind | Meaning |
|---|---|
| `proposal_accepted` | Valid numbers and a preview. The only actionable kind. |
| `qualitative_accepted` | State C, no numbers. |
| `proposal_rejected` | Findings retained; rejected values kept for diagnostics only; no preview. |
| `output_invalid` | Nothing retained. |
| `research_failed` | `Outcome.failed`; no numbers. |

**Limits stated:**
- Validation checks evidence structure, credibility, recency, incorporation status and arithmetic. It does not establish that a claim is true or that an adjustment is empirically correct.
- The double-counting checks enforce declared structure only; owner review remains.
- The bands are uncalibrated governance.

**Verification of CP9.2-A at `7e0d448` (targeted; full suite deferred per §13.1):**

| Check | Result |
|---|---|
| `ruff check .` and `ruff format --check .` | clean (663 files) |
| `tests/test_match_research_*` (framework, examples, validation, schedule) | **116 passed** |
| Cumulative targeted run: research tests, `test_match_lab`, `test_phase8_cp2b1`, `test_phase8_r3_edges`, `backend/test_backend_your_view` | **229 passed, 21 skipped** (the skips need PostgreSQL) |
| `backend/test_backend_your_view` on a disposable PostgreSQL 16 cluster (since removed) | **22 passed** |
| Dependency isolation and API-Football guards (package import scan, subprocess module check, spike `test_no_api_football`) | passed |
| Offline spike suite (drift test repointed) | **391 passed** |
| GitHub CI run #197 | **cancelled deliberately**. Lint, formatting and the empty-database migration step had passed; the test-suite step did not complete. **Not a pass.** |
| Local full application suite | **stopped deliberately at about 6%**, no failures observed. **Not a pass.** |
| Full application regression | **deferred** to the authoritative CI run after CP9.2-C |

---

## 18. CP9.2-B implementation record

**Owner decisions incorporated (P9-CP92A-PROV-ACCEPT):**
1. **Combined event magnitude rule retained.** A single underlying event whose combined absolute magnitude for one team exceeds 2.00 is **rejected**. It is a per-event, per-team governance restriction, not an aggregate cap. Category limits, individual effect validation, combined absolute validation, non-cancellation of opposing effects and aggregate warnings across independent events are all preserved. It may be revisited after real-world validation; no relaxation is authorised.
2. **Rejected runs are sealed for audit.** Record integrity (`Run.sealed`) is distinct from analytical validity (`Run.actionable`). Every terminal record is sealed: succeeded, rejected, failed and cancelled. Only a succeeded State A/B run with an accepted numerical proposal is actionable.

**New modules (pure; standard library plus the goal model):**

| Module | Content | Reuse |
|---|---|---|
| `projection.py` | Market-free research input: fixture and kickoff, baseline view and provenance, information cutoff, stored-data freshness, form, positions, head-to-head, previous and upcoming 14-day schedules *as known at the research time* (later-recorded entries dropped; reschedulings resolved to the version known then); `fingerprint` (SHA-256); `assert_market_free` | spike `projection_for_research` and `input_digest` |
| `schema.py` | Strict output schema per state, generated from the parser's own field lists and enums (one contract definition); State C values `null` with no effects | spike `SCHEMA` |
| `sealing.py` | Canonical JSON (two-place decimals, UTC timestamps, sorted keys); `digest`; revision `chain` | spike `seal.canonical_hash` |
| `provider.py` | `ResearchProvider` protocol, `ProviderRequest`/`ProviderResult`, `ProviderFailure` (stage and reason code only), `FakeProvider` | spike `STAGES`, `REASON_TEXT`, `reason_text` |
| `lifecycle.py` | `ResearchService`, `Run`, `Revision`, `InMemoryRepository` (enforces the future database's immutability), seal and verify, market reveal, revisions and decisions, current proposal | spike `seal.Run`/`RunStore`, extended |

**Validator additions (fixture-schedule temporal safeguards):**
- Evidence first published after the analysis cutoff (the research time) is excluded (`published_after_analysis_cutoff`), whatever it describes, including a newly announced or rescheduled fixture.
- A scheduled fixture can support a number only with a dated source published at or before the research time (`schedule_not_known_at_research`).
- The existing rules stay: the 14-day look-ahead, and that a fixture list alone is insufficient.

**Sealed fields** (`lifecycle.SEALED_FIELDS`):
- schema version, run id, user, assistant, origin;
- fixture id, kickoff, research time;
- baseline (state, source, label, estimated goals, stamp, cutoff, fit quality);
- **input fingerprint**, methodology version, **policy version**, **provider and model metadata**;
- status and **outcome kind**, **validation reasons and flags**, excluded evidence, **validated findings**;
- the accepted **proposal**, or the non-actionable rejected-proposal diagnostic;
- failure diagnostics (stage and reason code);
- **timing** and **usage**.

**Not sealed:**
- `revealed_at`: set once, after the seal;
- revisions: each has its own hash chain anchored on the run seal;
- revision decisions: set once.

The research input is bound by its fingerprint. Raw provider responses, article text and transcripts are never stored.

**Lifecycle:**
- `running` leads to exactly one of `succeeded`, `rejected`, `failed` or `cancelled`. A repeated completion, failure or cancellation is refused, and the record is unchanged.
- Provider failures and unusable output are `failed`, with no findings or numbers. There is one provider call and no retries.
- **Market reveal** happens after a sealed, accepted proposal, once, and never changes the sealed record. *Amended in CP9.2-C (§20.2): States A **and B** are eligible; State C, rejected, failed and cancelled runs never are.*
- **Revisions:**
  - each carries the full ten values and passes the same validator (at the revision time, pre-match);
  - each is hash-chained from the run seal and labelled `revised_after_reveal` when made after the reveal;
  - a revision of a rejected, failed or cancelled run, or before the seal, is refused, and an invalid revision is refused and not stored.
- **Approval:** only the run's own user decides, once. The current proposal is the latest approved revision, otherwise the original. **Approval never applies anything** (no apply operation exists; CP9.7).

**Verification at CP9.2-B (targeted; full suite deferred per §13.1):**

| Check | Result |
|---|---|
| ruff check and format | clean (670 files) |
| `tests/test_match_research_*` (A and B) | **169 passed** (116 from A, 53 new) |
| Cumulative targeted set (research, Match Lab, State A/B/C, Your View) | **282 passed, 21 skipped** (PostgreSQL) |
| `backend/test_backend_your_view` on a disposable PostgreSQL 16 cluster (since removed) | **22 passed** |
| Dependency isolation and API-Football guards | passed (the import check covers every new module; no API-Football reference) |
| Offline spike suite | **391 passed** |
| Full application regression | **deferred** to the CI run after CP9.2-C |

**Limitations:**
- A seal proves integrity, not truth or correctness.
- Revision decisions are outside the hash (set-once enforcement; the database trigger comes in CP9.2-C).
- The in-memory store is for offline tests only.
- The research-input builder takes typed facts; assembling them from the football store is CP9.4.
- The real provider adapter is CP9.5.

---

## 19. CP9.2-C detailed persistence proposal (for approval)

This updates §11 with the CP9.2-B decisions. Nothing here is implemented until approved.

**Migration head:** `app_0012` on this branch and on Phase 8 (`80e3144`, unchanged). The proposal is **`app_0013_match_research`**, re-verified against both lines immediately before implementation.

### 19.1 Tables (schema `match_research`)

**`runs`**
- **Identity:** `id uuid PK`; `user_id uuid NOT NULL → app.users`; `assistant text CHECK IN ('lucy')`; `origin text CHECK IN ('button','text','voice')`.
- **Fixture and timing:** `fixture_id bigint NOT NULL`; `kickoff_at timestamptz NOT NULL`; `as_of timestamptz NOT NULL CHECK (as_of < kickoff_at)`.
- **Baseline:** `baseline_state char(1) CHECK IN ('A','B','C')`; `baseline jsonb NOT NULL` (no odds).
- **Input:** `research_input jsonb NOT NULL` (market-free, verified by tests); `input_fingerprint char(64) NOT NULL`.
- **Versions and provider:** `methodology_version char(16)`; `policy_version char(16)`; `provider jsonb NOT NULL` (no credentials).
- **Status:** `status text CHECK IN ('running','succeeded','rejected','failed','cancelled')`; `outcome_kind text CHECK IN (the five kinds)`.
- **Sealed record:** `record jsonb`; `record_hash char(64)`.
- **Times:** `requested_at`, `completed_at`, `revealed_at timestamptz`; `created_at timestamptz DEFAULT now()` (the retention clock).
- **Checks:**
  - `(status = 'running') = (record IS NULL) = (record_hash IS NULL) = (completed_at IS NULL)`;
  - `outcome_kind = 'proposal_accepted'` implies `status = 'succeeded'`;
  - `revealed_at` is null unless `status = 'succeeded' AND outcome_kind = 'proposal_accepted' AND baseline_state = 'A'`.

**`revisions`**
- **Keys:** `id bigint identity PK`; `run_id uuid NOT NULL → runs`; `seq int` with `UNIQUE (run_id, seq)`.
- **Content:** `content jsonb NOT NULL` (the sealed revision fields); `previous_hash`, `revision_hash char(64) NOT NULL`; `revised_after_reveal boolean NOT NULL`; `created_at`.
- **Decision (set once):** `decision text CHECK IN ('approved','declined')`, `decided_by uuid → app.users`, `decided_at`.
- **Trigger checks:**
  - insert only for a succeeded run with an accepted proposal;
  - `seq` = previous + 1;
  - `previous_hash` = the run seal or the previous revision hash;
  - `decided_by` = the run's user.

**`usage_ledger`** (insert-only, unchanged from §11.2): counts and estimated costs; `run_id` optional.

**Evidence** stays inside the sealed JSONB (§11.2, D3b).

### 19.2 Constraints, triggers, indexes

**Guard triggers:**
- `running` to a terminal status once, with every finalisation column set together;
- terminal rows immutable except `revealed_at` (null to a value, once);
- revisions insert-only apart from the set-once decision;
- the ledger insert-only;
- no TRUNCATE;
- DELETE only for rows older than 13 months, whoever runs it.

**Indexes:**
- `runs (user_id, assistant, created_at DESC)`;
- `runs (user_id, assistant, fixture_id)`;
- `runs (created_at)`;
- a partial unique `runs (user_id, assistant, fixture_id) WHERE status = 'running'`;
- `revisions (run_id, seq)`;
- `usage_ledger (user_id, at)`, `(at)`, `(run_id)`.

### 19.3 Roles and access control (existing conventions)

- **Roles:** created outside migrations; grants conditional on the role existing. Everything is revoked from `PUBLIC`, `anon` and `authenticated`. Row-level security is enabled, with runtime-role policies; row ownership is enforced by the repository (every query keyed by `user_id` and `assistant`), the existing `app` pattern.
- **`diski9_app` (web):**
  - `SELECT` on runs and revisions;
  - `INSERT` on revisions (a user's own revision);
  - `UPDATE (decision, decided_by, decided_at)` on revisions;
  - `UPDATE (revealed_at)` on runs.
- **`diski9_research` (worker; created at deployment under the Phase 6 approvals):**
  - `INSERT` on runs, revisions (assistant-proposed) and the ledger;
  - `UPDATE` of the finalisation columns on runs (guarded);
  - `SELECT`;
  - no privileges in `app` beyond the CP9.4 read views.
- **No runtime role has DELETE.**

### 19.4 Repository

`diski9.backend.repositories.match_research` implements the CP9.2-B `Repository` protocol over PostgreSQL. `ResearchService` is unchanged. The sealed proposal is reloaded with the strict parser (round trip tested in CP9.2-B). The same lifecycle tests run against both the in-memory and the PostgreSQL repositories.

### 19.5 Retention and purge (testable, not scheduled)

- **Retention:** 13 months for runs, revisions and ledger rows.
- **Purge function:** `match_research.purge_expired()` is `SECURITY DEFINER`, owned by the migration owner, and executable by no runtime role. It returns the counts deleted.
- **Operator CLI:** `diski9 research-purge` defaults to a dry run (counts only); `--execute` is required to delete.
- **No scheduler or Phase 6 change.** Changing the period requires a migration.

### 19.6 Migration strategy

- **Upgrade:** creates the schema, tables, checks, guard functions and triggers, indexes, RLS and policies, conditional grants, and the purge function. No data or seed changes.
- **Downgrade:** refuses while any row exists; otherwise drops everything.
- **Tests on a disposable PostgreSQL cluster:**
  - fresh upgrade, downgrade, refused downgrade with data, repeat upgrade;
  - each trigger;
  - privileges per role, browser roles locked out;
  - purge with back-dated rows, and the retention guard;
  - ownership isolation, including a non-Lucy assistant path;
  - the repository round trip.

### 19.7 Decisions requested before CP9.2-C

| # | Decision | Recommendation |
|---|---|---|
| C1 | Migration `app_0013_match_research`, number re-verified at start | approve |
| C2 | Schema name `match_research` | approve (agreed in principle) |
| C3 | Store the market-free `research_input` JSONB (factual inputs only), so fingerprints verify | approve |
| C4 | Evidence inside the sealed JSONB; no normalised evidence tables | approve |
| C5 | Roles `diski9_app` and `diski9_research` as §19.3; ownership in the repository (existing pattern) | approve |
| C6 | Seal and retain failed and cancelled runs for 13 months like the others (diagnostics only) | approve |
| C7 | Purge: function plus operator CLI (dry run by default), unscheduled | approve |
| C8 | Downgrade refuses while data exists | approve |

**Estimate:** 4–6 h, plus the authoritative full GitHub CI run (about 75 minutes) at the end of CP9.2.

---

## 20. CP9.2-C implementation record

### 20.1 State A and State B methodology (owner clarification, 3 Dec 2026)

**State A: market-independent; incremental adjustments.**
- **Starting point:** the independent Diski 9 Goal Model, which has no explicit qualitative factors.
- **Question:** *What relevant information is missing from the statistical baseline, and what incremental impact should it have on the estimated goals?*
- **Caveat:** persistent factors (long-term injuries, earlier managerial changes, lasting tactical weaknesses) may already show indirectly in historical results. The existing baseline-incorporation and double-counting safeguards apply unchanged.

**State B: market-anchored; relative corrections.**
- **Starting point:** derived market-implied estimated goals.
- **Presumption:** public information is generally reflected in prices, possibly inaccurately, incompletely or excessively.
- **Question:** *Has the market appropriately priced the available information, or is there credible evidence that it has overcompensated or undercompensated for it?*
- **What a value means:** each non-zero value is a **relative correction** to the market's assessment, never the full standalone impact.

**Owner's illustration** (standalone impact of a leading striker's absence judged at −0.30):

| Case | Baseline | Correction | Revised |
|---|---:|---:|---:|
| State A, not in the model | 1.80 | −0.30 | 1.50 |
| State B, market undercompensated (priced −0.15) | 1.65 | −0.15 | 1.50 |
| State B, priced appropriately (−0.30) | 1.50 | 0.00 | 1.50 |
| State B, overcompensated (priced −0.45) | 1.35 | +0.15 | 1.50 |

These are illustrations. The assistant is never asked to reconstruct an unobservable pre-event market baseline.

**Contract additions** (no new category, limits unchanged, one framework):
- `Effect.market_assessment`: `undercompensated`, `overcompensated`, `appropriate` or `uncertain`.
- `Effect.market_rationale`.
- Zero reasons `market_priced_appropriately` and `market_incorporation_uncertain`.

**What the framework enforces structurally:**

| Rule | Code |
|---|---|
| Every non-zero State B effect states under- or overcompensation and a rationale | `market_assessment_missing`, `market_rationale_missing` |
| An `appropriate` or `uncertain` assessment means 0.00 | `market_assessment_requires_zero` |
| State A effects carry no market assessment | `market_assessment_in_state_a` |
| A State B correction may cite information the market already reflects, but it is **capped at the Small band**, like pre-capture information (D5) | — |
| Every existing governance, credibility, confidence, temporal, incorporation, double-counting and per-event rule applies to the **relative** value | — |
| Overcompensation claimed for information published only after the capture is **flagged** for review (timing alone does not establish direction) | — |

A consequence worth noting: an overcompensation correction necessarily concerns information the market had priced, so under the D5 caps it is limited to 0.25. Larger State B corrections are possible only for material information published after the capture, and they need full band evidence.

**What requires judgement (assistant and owner):**
- whether the market's pricing is in fact mis-sized, and by how much;
- whether the rationale is persuasive.

The framework cannot observe the market's event-specific assessment and forbids fabricating it: historical movements, pre-event goals, precise priced impacts, reactions and evidence of mispricing. The methodology text says so explicitly.

**Synthetic tests** (`tests/test_match_research_states.py`, 14 tests) cover all 14 requested cases. They demonstrate the enforced structure. They do **not** show that an assistant can identify real-world mispricing or produce an edge; that is CP9.5 live validation under a separate budget.

### 20.2 Market comparison after the seal (States A and B)

The sequence is:
1. baseline;
2. State A or B research (no raw prices, bookmakers, payouts or EV; State B receives only the derived estimated goals and their provenance);
3. validated adjustments;
4. deterministic recalculation;
5. **seal**;
6. reveal;
7. comparison;
8. EV (CP9.4).

**What changed:**
- `ResearchService.market_comparison_allowed` and `reveal_market` now accept States A and B, only for a sealed, accepted proposal, once, and not before the seal time.
- The database CHECK permits `revealed_at` only for `succeeded` + `proposal_accepted` + state A or B, at or after `completed_at`.
- State C, rejected, failed and cancelled runs are never compared.
- Post-reveal revisions are labelled `revised_after_reveal`, both in the hash chain and in a database-checked column, and never replace the original record.

The live comparison and EV tools remain CP9.4. No price feed was added.

### 20.3 Database (`app_0013_match_research`, decisions C1–C8)

**Migration head re-verified** before implementation: `app_0012` on Phase 9 and Phase 8 (`80e3144`); no branch contains `app_0013`. Phase 8 and `main` are unmodified.

- **Tables:** `runs`, `revisions` and `usage_ledger`, as in §19, plus the market-free `research_input` (C3), with evidence inside the sealed record (C4).
- **PostgreSQL enforces:**
  - status, outcome and state combinations;
  - terminal columns moving together;
  - **agreement between the relational columns and the sealed record** (run id, user, assistant, origin, fixture, status, outcome, fingerprint, versions, baseline state);
  - no proposal in rejected, failed or cancelled records, and no findings in failed or cancelled ones;
  - the reveal rule;
  - one running research per user, assistant and fixture (partial unique index);
  - running to terminal once, with only the finalisation columns changing;
  - immutable terminal content (only `revealed_at`, once);
  - revisions only on accepted runs, contiguous `seq`, `previous_hash` linked to the seal or previous revision, `UNIQUE (run_id, previous_hash)` (no forks), `revised_after_reveal` matching the run;
  - decisions once, by the run's owner;
  - an insert-only ledger;
  - no TRUNCATE;
  - retention-guarded DELETE.
- **Roles (C5):**
  - `diski9_app`: read runs and revisions; insert revisions; update decision columns; update `revealed_at`.
  - `diski9_research`: insert runs, revisions and ledger rows; update the finalisation columns; read.
  - Neither can delete or execute the purge or activity functions.
  - Browser roles (`anon`, `authenticated`) and `PUBLIC` have no access to the schema.
  - Roles and credentials stay outside migrations (the docker init script creates `diski9_research` locally; deployments follow docs/backend.md).
- **Row-level security** is enabled and effective (tested): both runtime roles see and change only rows of the user in the transaction setting `match_research.user_id`. With no setting they see nothing. The schema owner (migrations, maintenance, the `SECURITY DEFINER` purge) is not subject to it.

### 20.4 Identity, trust boundary and enforcement split

**Identity:**
- `PostgresResearchRepository(engine, user_id=..., db_role=None)` is bound to one authenticated user. The caller takes it from the server-side session principal (web) or the server-minted research session (worker), **never from a browser-supplied value**.
- Each transaction sets `match_research.user_id`. Deployments connect as a login member of the runtime role; `db_role` (`SET LOCAL ROLE`) is for tests and maintenance tools.

**Trust boundary:** PostgreSQL cannot verify the user setting. It trusts the process holding the role's credentials. RLS therefore protects against repository mistakes and cross-user mix-ups, not against a compromised application or worker. Privileged maintenance (the schema owner) bypasses RLS and can disable triggers, so maintenance credentials stay operator-only. Out-of-band tampering is still detected by seal and fingerprint verification (tested).

| Safeguard | PostgreSQL | Repository / service |
|---|---|---|
| Cross-user read or update | RLS | queries keyed by the bound user |
| Owner-only decision | trigger (`decided_by` = run owner) + RLS | `decide_revision` checks the principal |
| Lifecycle transitions and immutability | triggers + CHECKs | `_running`, `update` diff rules |
| Revision chain (seq, link, no fork, reveal label) | trigger + unique indexes | `propose_revision`, `verify` |
| Record and column agreement | CHECKs | record built from the same values |
| One running research | partial unique index | `running_for` check |
| Seal and fingerprint correctness | (not computable in SQL) | `verify` recomputes both |
| Analytical validity | — | validator (no clamping) |
| Retention and purge | guard triggers + definer function | operator command (dry run by default) |

### 20.5 Concurrency

`update` locks the run row (`FOR UPDATE`). Each change is conditional in SQL (`WHERE status = 'running'`, `revealed_at IS NULL`, `decision IS NULL`) and backed by triggers and unique indexes, in one transaction.

**Tested with threads:**
- three simultaneous starts give one run;
- completion versus cancellation gives exactly one terminal record;
- three simultaneous revisions give one revision, and the chain verifies;
- three reveals give one;
- approve versus decline gives one decision;
- a failing multi-part update (a decision plus an invalid new revision) rolls back entirely.

### 20.6 Retention and purge (C6, C7)

- **Retention** is 13 months, measured from a run's **latest activity**: the latest of creation, completion, reveal, revision creation or decision, and linked usage rows. A run, its revisions and its usage rows expire together, so a purge never breaks a retained chain. Unlinked usage rows expire 13 months after `at`.
- **Guard triggers** refuse deletion of anything still within retention, whoever deletes.
- **`match_research.purge_expired(p_execute)`** is `SECURITY DEFINER`; `EXECUTE` is revoked from `PUBLIC` and the runtime roles. It counts by default and deletes only with `p_execute`, atomically.
- **Operator command:** `diski9 research-purge` reports a dry run; `--execute` deletes; `--execute` is refused in production.
- **Tested:** boundaries, a retained chain, orphan usage rows, permissions, a dry run, an aborted (rolled-back) purge, and an executed purge.
- **Not active anywhere:** production activation remains conditional on provider content-retention terms, privacy assurances and legal requirements. **No scheduled purge and no production deletion.**

### 20.7 Migration validation (disposable PostgreSQL 16)

**Tested:**
- upgrade from `app_0012` with existing data;
- a fresh database to head;
- downgrade to base and to `app_0012` with no research data;
- **refused downgrade with research data**, which leaves everything intact;
- repeat upgrade;
- schema objects, grants, browser lockout, RLS, triggers, purge;
- the repository round trip with seal and fingerprint verification.

**Existing tests updated:**
- The head assertion in `test_backend_migrations` and `test_backend_upgrade_paths` is now `app_0013`.
- The CP7 `app_0012` migration test now upgrades explicitly to `app_0012`, as its assertions intend. No assertion was weakened.
- `tests/backend/conftest.py` resets the new schema and creates `diski9_research`.

**Not executed against production.**

### 20.8 Verification results (CP9.2 closure)

**Cumulative targeted tests at `776c40a`** (local disposable PostgreSQL 16, since removed):
- 442 passed, 0 skipped;
- security-related backend files: 120 passed, 1 skipped (needs a real Supabase auth schema; covered in CI);
- offline spike suite: 391 passed;
- ruff check and format: clean.

**Authoritative full GitHub CI, run #198** (https://github.com/Rebel1124/diski9/actions/runs/47178367784), commit `776c40a6305f8e443a13bd18e24ba8449208ec06`:
- Full scope, not documentation-only. Lint, formatting, the competition schema migration from an empty database, the real Supabase Auth server, browser tooling and the full test suite (PostgreSQL, real Supabase Auth, browser) all succeeded.
- 3,445 collected: 3,444 passed, 0 failed, 1 skipped, 0 errors, no pytest warnings summary.
- The one skip is `tests/test_cp2b1_fit_v11.py:72`, a pre-existing, hardware-dependent skip (the runner CPU has no AVX512F for the SkylakeX kernel).
- Test-step runtime 3,601.52 s (1:00:01); the job ran 18:50:47 to 19:51:49 UTC (about 61 minutes) against the 75-minute timeout, which is sufficient with about 14 minutes of headroom.
- PostgreSQL `ERROR` lines in the container log come from tests that deliberately check refusals and constraint violations; they are not test errors.

**Formal acceptance (owner, 3 Dec 2026, P9-CP92-FINAL-ACCEPT).** CP9.2-A, B and C are accepted on the results above, which were independently verified for the owner. The provisional acceptances are now final.

**Amendment (owner, 4 Dec 2026, P9-CP94A-WINDOW).** The State B baseline may carry a market observation window: `information_cutoff` is the oldest and the new optional `observation_window_end` the newest contributing retrieval observation. Validation adds the timing class `within` (inclusive endpoints), which is capped at Small like `before` and undated evidence. `incorporation_contrary_to_dates` applies before the oldest observation only. `market_assessment_contrary_to_timing` still needs evidence after the newest. The State B methodology explains the window; all states gain schedule-coverage and stored-statistics guidance. Backward compatible: legacy inputs, fingerprints, validation and sealed records are unchanged. Record: [`phase9_cp94a_football_tools.md`](phase9_cp94a_football_tools.md) §12–§13.
