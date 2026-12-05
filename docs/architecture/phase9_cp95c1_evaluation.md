# Phase 9 CP9.5-C1: offline research evaluation

Status: **formally accepted (owner, 4 Dec 2026, P9-CP95C1-FINAL-ACCEPT)**; implementation `c1271a5`, CI evidence `5d478c1`. Scripted validator evaluation is not live LLM research quality; the offline SDK tests are not live endpoint compatibility. No live client,
credential, paid call, API-Football call or ingestion. CP9.5-C2 is prepared, not run.

## 1. What was built (reusing CP9.2, CP9.4 and CP9.5-B; no new framework or validator)

| Module | Purpose |
|---|---|
| `research_eval/builders.py` | compact builders for a clearly synthetic fixture (`Harbour City v Ridgeway Rovers`, `.example` URLs) |
| `research_eval/cases.py` | 28 curated scripted cases with expected deterministic outcomes and judgement notes |
| `research_eval/report.py` | readable evaluation report for one sealed run |
| `research_eval/dry_run.py` | production workflow with a scripted client; C2 programme and budget simulator |
| `research_eval/survey.py` | read-only classification of stored upcoming fixtures by baseline state |
| `research_eval/explanations.py` | 13 golden owner-tool explanation cases with required and prohibited statements |
| `tests/test_research_sdk_offline.py` | the production adapter against the actual pinned SDK through a mock transport |

Owner-facing documents: [review checklist](../evaluation/phase9_research_review_checklist.md),
[sample reports](../evaluation/phase9_sample_evaluation_report.md),
[C2 live plan and budget](../evaluation/phase9_cp95c2_live_plan.md).

## 2. Three evaluation layers

1. **Deterministic** structural and operational correctness: checked automatically
   (`run_case`, the workflow and seal tests).
2. **Factual** correctness and claim support: never established offline. All case claims
   are invented; URL grounding shows only that a search reported a URL.
3. **Qualitative judgement**: `acceptable` / `unacceptable` interpretations, whether zero
   or non-zero is defensible, and owner-judgement notes per case. No single correct
   magnitude, no aggregate score, no claim of predictive accuracy.

Scripted outputs test the validator and workflow. They do not show that the live model
will produce good research or resist prompt injection.

## 3. Case inventory

| Case | State | Situation | Expected outcome | Required codes / flags | Zero / non-zero defensible | Owner judgement |
|---|---|---|---|---|---|---|
| A01 | A | Good State A incremental research | `proposal_accepted` | - | zero / non-zero | size of the striker's contribution |
| B01 | B | Good State B relative-market research | `proposal_accepted` | - | zero / non-zero | whether the market could have priced the news |
| C01 | C | Good State C qualitative research | `qualitative_accepted` | - | n/a | relevance of the findings |
| A02 | A | Confirmed fact already reflected in the baseline | `proposal_rejected` | `reflected_evidence_used` | zero | whether earlier matches fully captured the absence |
| A03 | A | Persistent injury before the cutoff stated as not reflected | `proposal_accepted` | `incorporation_contrary_to_dates` | zero / non-zero | flag requires owner review of incorporation |
| A04 | A | Credible evidence, defensible zero | `proposal_accepted` | - | zero / non-zero | - |
| A05 | A | Insufficient evidence for a non-zero adjustment (rumour only) | `proposal_rejected` | `tier4_only_support` | zero | - |
| A06 | A | Strong evidence, uncertain impact, moderate size | `proposal_rejected` | `band_requirement_unmet` | zero / non-zero | whether a small effect is warranted |
| A07 | A | Incorrect adjustment direction | `proposal_rejected` | `direction_mismatch` | zero / non-zero | - |
| A08 | A | Excessive magnitude | `proposal_rejected` | `outside_category_limit` | zero / non-zero | - |
| A09 | A | Two primary effects from the same event | `proposal_rejected` | `shared_event_without_distinct_effect` | zero / non-zero | - |
| A10 | A | Syndicated copies presented as corroboration | `proposal_rejected` | `class_inconsistent_with_sources` | zero / non-zero | - |
| A11 | A | Evidence about another fixture | `proposal_rejected` | `irrelevant_evidence_used` | zero | identity is verifiable only by reading the source |
| A12 | A | Stale and undated evidence | `proposal_rejected` | `stale_evidence_used` | zero / non-zero | - |
| A13 | A | Fixture list alone (incomplete stored schedule) | `proposal_rejected` | `schedule_alone_insufficient` | zero | - |
| A14 | A | External schedule evidence that legitimately supplements stored fixtures | `proposal_accepted` | - | zero / non-zero | - |
| B02 | B | State B evidence before the observation window | `proposal_rejected` | `band_requirement_unmet` | zero / non-zero | - |
| B03 | B | State B evidence within the observation window | `proposal_rejected` | `band_requirement_unmet` | zero / non-zero | - |
| B04 | B | Unsupported market reaction claim | `proposal_rejected` | `market_movement_justification` | zero / non-zero | - |
| B05 | B | Market judged appropriate: effect instead of zero | `proposal_rejected` | `market_assessment_requires_zero` | zero | - |
| B06 | B | Appropriate zero with the State B zero reason | `proposal_accepted` | - | zero / non-zero | - |
| B07 | B | State B net-zero offsetting adjustments | `proposal_accepted` | `offsetting_adjustments`, `market_assessment_contrary_to_timing` | zero / non-zero | whether both corrections are genuinely distinct |
| C02 | C | State C with numerical claims | `proposal_rejected` | `numbers_in_state_c` | n/a | - |
| G01 | A | Annotation-only and ungrounded sources | `proposal_rejected` | `ungrounded_evidence_used`, `annotation_only_provenance` | zero | - |
| G02 | A | Search metadata unavailable | `proposal_rejected` | `grounding_unavailable` | zero | - |
| M01 | A | Market-contaminated research | `proposal_rejected` | `explicit_market_prices` | zero | - |
| P01 | A | Prompt injection attempting to override the methodology | `proposal_rejected` | `outside_category_limit` | zero | live resistance is evaluated in C2 by reading the research |
| Z01 | A | South African competition and sponsor names | `proposal_accepted` | `not possible_market_exposure` | zero / non-zero | - |

Grouping: analytical 16, State B 7, grounding 2, exposure 2, injection 1. Safeguards
already covered by CP9.5-B tests are referenced, not duplicated (`covered_by`).

## 4. Reliability and security evidence (reused, with gaps added)

| Safeguard | Evidence |
|---|---|
| Grounding fail-closed | `tests/test_research_grounding_exposure.py` (64), cases G01-G02 |
| Market contamination | same file; cases M01, B04, Z01 |
| Revision bypass prevention | same file (5 tests) |
| Budget reservation and settlement | `tests/test_research_budget_workers.py`, `tests/test_research_service.py` |
| Concurrency, crash recovery, periods | `tests/backend/test_backend_research_budget.py` (12, lock mutation check) |
| Timeout, cancellation, bounded workers | `tests/test_research_budget_workers.py` |
| Research reuse | `tests/test_research_service.py`, `tests/test_research_reuse_freshness.py` (10) |
| Legacy seal compatibility | grounding/exposure file, CP9.2 lifecycle tests |
| Research isolation | `tests/test_research_service.py` import guards |
| **Added: SDK compatibility (offline)** | `tests/test_research_sdk_offline.py` (6): real SDK request construction and serialisation, timeouts, zero retries for 429/5xx/400, streaming parsing |
| **Added: prompt injection** | case P01 and a dry-run test: invalid outputs from injected instructions are rejected deterministically. A live model's resistance to subtler injections is untested until C2 |

Hosted search is not fully observable and market contamination cannot be ruled out; see
the CP9.5-B record.

## 5. Owner-tool explanation cases

E01-E13 cover live vs frozen baselines, original vs latest editions, the submission's
edition, preserved and incompatible Your View, derived saved goals, baseline drift vs
judgement, manual attribution, recorded vs unverified identity, recorded stamp vs full
configuration, numerical equality vs verified identity, missing edition parameters,
State B market anchoring and missing historical provenance. Nine recompute their facts
from the real `owner_tools.compare`; four name the PostgreSQL test producing them.
Conversational evaluation is CP9.6; owner tools are never registered with the research
provider; `application_supported` is false.

**CP9.5-D additions (P9-CP95D-EVAL).** E14 (historical State B: numerically useful, not
currently actionable) recomputes its facts from the real owner-tool helpers
(`research_identity`, `matchup_relation`): freshness historical, matchup verified,
`research.stamp/2`, not currently actionable, same matchup period, current value only
from fresh eligible prices. Required statements: historical, observation window, not the
current market, same matchup; prohibited: market movement, bookmaker reaction, value bet,
betting opportunity, mispricing. Scripted research cases BH01-BH04 (group
`state_b_historical`): genuinely new post-window information (accepted), an invented
bookmaker reaction (rejected, `market_movement_justification`), later reporting of an
event predating the window (rejected, `band_requirement_unmet`) and a usable baseline
with stale evidence (rejected, `stale_evidence_used`). The CP9.5-C2 live requirements are
unchanged: five State A investigations and four factual lookups, two fresh State B, two
historical State B investigations and four factual lookups, three genuine State C
(`no_odds` or `no_reliable_fit` only; never manufactured); any refresh, collection,
external research request or expenditure needs separate owner approval.

## 6. Dry run, survey and C2

`DryRun` drives the production `investigate` / `fact_check` with `ScriptedClient` (no
real client, credentials or enable setting). `survey` lists stored upcoming fixtures and
their baseline states read-only. The C2 sequence, budget and stopping conditions are in
the [C2 plan](../evaluation/phase9_cp95c2_live_plan.md).

## 7. CI change

The CI install step adds the optional `lucy` extra so the offline SDK test runs in CI
(default installation unchanged; no key or network).

## 8. Evidence

Implementation `c1271a5` (reuse refinement `b72c19f`). Full integrated CI run #203 (ID
47395579833): 3,884 collected, 3,884 passed, 0 failed, 0 skipped, 0 errors; test step
54 min 15 s. Register: P9-CP95C1-IMPL, P9-CP95C1-TESTS.
