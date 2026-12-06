# CP9.5-C2 live evaluation plan (prepared in CP9.5-C1; NOT approved, NOT executed)

Nothing in this plan is authorised. The owner separately approves at the C2 gate the
evaluation budget, the fixtures and questions, and each batch. No request has been
prepared or sent, and no live client has been built.

**Precondition:** a successful full integrated CI run covering the CP9.5-B reuse
refinement and CP9.5-C1 (mandatory before C2).

## 1. Sequence (provisional)

| Batch | State A | State B | State C | Fact-checks | Owner review |
|---|---|---|---|---|---|
| 1 | 2 | 1 | 1 | 2 | Full checklist review before batch 2 |
| 2 | 2 | 2 | 1 | 3 | Review before batch 3 |
| 3 | 1 | 1 | 1 | 3 | Final review |
| **Total** | **5** | **4** | **3** | **8** | |

One request at a time (one running investigation per owner; one fact-check in flight).
No paid retry and no automatic replacement request: a failed, refused or stopped request
is reported, and any repeat is a new owner decision.

## 2. Fixture and question selection

* The owner approves real upcoming fixtures and the factual questions. Nothing is
  preselected by calling a provider.
* Candidate fixtures come from stored, authorised data only:
  `diski9.research_eval.survey.survey(store)` opens the football store read-only, lists
  research-visible upcoming fixtures and reports each one's baseline state as the
  existing builder (`prepare_research`) yields it now. It makes no provider, API-Football
  or network call, triggers no ingestion or recalculation and returns no prices.
* State A: a valid cached Goal Model estimate with matching provenance. State B: no
  usable model estimate but a reliable stored market fit. State C: neither. Baseline
  states are never manipulated (no forced fallback, no altered cache) to fill the
  allocation. If the stored data offers too few State B or State C fixtures in the
  window, the limitation is reported and the allocation is reduced or deferred.

## 3. Dry run before each batch

`diski9.research_eval.dry_run.DryRun` runs the production workflow with a scripted
client for each approved fixture and question (input preparation, reservation, worker,
parsing, grounding, exposure, validation, sealing, settlement, report). It builds no real
client, reads no credentials or enable setting and makes no paid call. It checks that
each fixture's input builds, its state is as expected and the report renders.

## 4. Budget proposal (not approved expenditure)

Implemented pricing (`research_providers/pricing.py`, `PRICING_VERSION e8d3a6d993aa451e`):
`gpt-6.2-sol` Standard tier input US$2.00 / 1M, cached input US$0.10 / 1M, output
US$10.00 / 1M, web search US$10.00 / 1,000 calls; every estimate x 1.25.

| Item | Investigation | Fact-check |
|---|---|---|
| Reserved units | 150k input, 6,000 output, 12 searches | 40k input, 1,500 output, 3 searches |
| Maximum reservation (cap-relevant) | **US$0.60** (US$0.48 list) | **US$0.15625** (US$0.125 list) |
| Expected cost (spike-observed range, buffered) | about US$0.14-0.32 | about US$0.09-0.10, but the pre-charge US$0.15625 is always cap-relevant |
| Charged when usage is reported | estimate x 1.25 in full (even above the reservation) | pre-charge, plus any excess above it |
| Charged when usage is missing after sending | full reservation | the pre-charge |
| Never sent | US$0 | the pre-charge stays (conservative) |

**Cumulative exposure (maximum reservations):** batch 1 US$2.7125, batch 2 US$3.46875,
batch 3 US$2.26875; total **US$8.45**.

**Simulated cap-relevant totals** (`dry_run.simulate_programme`, sequential, implemented
settlement rules):

| Scenario | Completed | Cap-relevant | Note |
|---|---|---|---|
| Low (spike lower range) | 20 of 20 | about US$2.98 | |
| High (spike upper range) | 20 of 20 | about US$5.08 | |
| Worst: every usage unreported | 17 of 20 | about US$7.98 | the stop refuses the last three batch 3 fact-checks |

**Proposed limits:** evaluation cap US$10.00, local stop US$8.00 (both proposed, not
approved). The US$50 monthly application ceiling is not the evaluation budget and is not
raised or relied on.

**Before every request** the operator (or a small C2 runner, if approved) reads
`usage_summary` and allows the request only if evaluation cap-relevant usage since the
evaluation started + open reservations + this request's reservation <= US$8.00
(`dry_run.allowance_allows`). Otherwise the programme stops and is reported; the budget
is never increased automatically to finish the cases.

**Existing month-to-date usage and open reservations** must be read from
`usage_summary` at the start of C2 (they are not known from this environment). Any
existing usage counts towards the application ceiling but not towards the evaluation
allowance, which is measured from the evaluation's own ledger rows.

**Missing usage and overruns:** unknown usage after sending is charged at the full
reservation; reported usage above a reservation is recorded in full and flagged
`exceeded_reservation`, and later requests are refused once the stop is reached.

**Provider-side limitations:** these are application estimates, not invoices; hosted
search can add input tokens beyond the application's control; local cancellation does
not stop provider-side processing or billing; the provider project's own spending limit
remains the external backstop. Reconcile against the provider's usage page after each
batch.

## 5. Stopping conditions

* Evaluation allowance would be exceeded (above).
* Any critical checklist finding (wrong fixture, invented source, market content used,
  unsupported number, integrity problem).
* Repeated provider failures or timeouts in a batch (more than one), or any unexpected
  charge basis.
* Any sign that a live request could have been retried or duplicated.

## 6. What C2 will and will not show

Live runs show how the actual model researches these fixtures and how the adapter
behaves against the live service (unverified until then). They do not establish
predictive accuracy; findings are judged per item with the checklist, and there is no
aggregate score.

## 7. CP9.5-E additions (planning only; C2 not approved or executed)

CP9.5-E changed the research instructions (new methodology versions; policy unchanged;
record [`phase9_cp95e_research_instructions.md`](../architecture/phase9_cp95e_research_instructions.md)).
C2 reviews will additionally inspect, per investigation:

* consulted sources and actual coverage of both teams: availability, expected or
  confirmed line-ups, key players, tactics and matchups, schedules, venue-specific
  weather, competition context (checklist section D);
* factual support, freshness, uncertainty and completeness;
* output truncation or `incomplete` responses, duration, searches used, input, cached and
  output tokens, and estimated cost (checklist C6-C13).

Research quality is recorded separately from validation outcomes and from predictive
accuracy. The larger instructions add roughly 2,000-2,900 input tokens per investigation; the
6,000-token output limit also covers reasoning, so truncation is a primary measurement.
If observed constraints warrant it, a specific resource change (searches, output tokens,
deadline) will be recommended with the observed costs and benefits; nothing changes
without explicit owner approval. First-request review, individual approval of the first
investigation, no replacement and no automatic retry rules are unchanged. The fresh State
B example builder now carries the CP9.5-D fields (`baseline_b_fresh_current`).

## 8. Measurement requirements (owner, 6 Dec 2026; planning only)

Every C2 investigation records the following. Each value is labelled by basis:
**provider-reported** (from the response's usage or status), **measured** (observed by
the application), **derived** (calculated from reported values), **estimated**
(application estimate, never an invoice) or **unavailable** (stated as such, never zero).

| Measurement | Basis and source |
|---|---|
| Input tokens; cached input tokens | provider-reported (`usage_telemetry.provider_reported`; also the sealed billable `usage`) |
| Total output tokens | provider-reported |
| Reasoning tokens | provider-reported where the response includes `output_tokens_details.reasoning_tokens`; otherwise unavailable |
| Non-reasoning output tokens | derived (output - reasoning) when both are reported and consistent; covers all non-reasoning output, not an exact visible-output count |
| Visible structured-output size | measured characters; token count estimated at four characters per token |
| Search calls used (against the limit of 12) | measured from the response and stream events |
| Provider completion status; incomplete-response reason | provider-reported (`completion`); a failed run also carries its sealed failure reason |
| Output truncation | derived from the incomplete reason (for example `max_output_tokens`) and from cut-off coverage text |
| Research duration | measured (application-observed request start and response or end times) |
| Estimated expenditure | estimated (application pricing at the recorded pricing version) |
| Mandatory investigation coverage (both teams' availability and line-ups, weather, key players) | reviewer judgement against consulted sources (checklist D1-D3, D8) |
| Both-team key-player profile quality and completeness | reviewer judgement (D4) |
| Tactical and individual matchup quality | reviewer judgement (D5) |
| Weather investigation quality | reviewer judgement (D3, D10) |
| Evidence quality and corroboration | reviewer judgement (A3-A7) and validator outcome |
| State A versus State B methodological consistency | reviewer judgement (B2, B3, B11); persistent confusion triggers reconsideration of research-specific category wording (option (b)) |
| Legitimate football research rejected by market-exposure safeguards | measured exposure categories and action, plus reviewer judgement of whether the rejected text was legitimate football analysis |

Usage telemetry (`InvestigationResult.telemetry`) is in memory only and is not sealed.

**Requirement (owner, 6 Dec 2026, P9-CP95E-ACCEPT).** The authorised evaluation runner
captures the available telemetry automatically into the evaluation report before the
investigation result is discarded; manual transcription is not the intended route. This
covers successful, incomplete and failed responses where metadata is available.

The report keeps provider-reported, measured, derived, estimated and unavailable values
distinct, and never reports a missing value as zero. Raw reasoning content is never
accessed, exposed or persisted.

C2 is now planned as C2a (independent research evaluation, against the CP9.5-F structured
research output) followed by C2b (collaborative judgement evaluation after research is
sealed). Both require separate approval. If the
existing limits materially constrain research quality (truncation, search exhaustion
before mandatory coverage), the report will recommend revised limits with:

- the estimated incremental expenditure;
- the reservation and budget-control changes required.

Nothing changes without explicit approval: no automatic increase, retry or additional
expenditure.

## 9. CP9.5-F1 structured findings (planning only)

C2a evaluates the CP9.5-F1 structured output: findings completeness for both teams, accuracy of
statistics against their cited sources (spot checks; an evidence reference is not verification),
fabricated-statistic rate, matchup usefulness, weather investigation quality, coverage honesty
(self-reported versus evidence-backed versus measured activity), the findings' share of output
and truncation. The F1 synthetic estimate is about 4,000-4,300 visible tokens for a complete
output (67-71% of the 6,000-token limit before reasoning;
[`phase9_cp95f1_effective_prompts.md`](phase9_cp95f1_effective_prompts.md)), so truncation is a
material risk to measure. Limits stay unchanged until C2a evidence supports a proposal (D12).

## 10. Resource-calibration gate (owner, 6 Dec 2026; P9-CP95F-C2A-CALIBRATION)

The first authorised C2a investigation is a calibration gate. Before the remaining authorised
sample, report: provider-reported input, output, reasoning and cached tokens where available;
measured search activity; visible structured output size; response status and any incomplete
reason; research completeness and quality; structured findings completeness; estimated buffered
expenditure; remaining reservation and budget capacity; and any evidence of truncation or
resource-constrained research quality. If the limits materially constrain quality, propose
revised limits, expected expenditure and reservation changes for explicit approval. No automatic
retry, limit increase, additional request or reduction of substantive research requirements.

