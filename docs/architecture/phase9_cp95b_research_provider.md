# Phase 9 CP9.5-B: production research provider, budget and safeguards

Status: **formally accepted (owner, 4 Dec 2026, P9-CP95B-ACCEPT-UNCONDITIONAL; CI run #203 on `c1271a5` covered the refinement)**. Historical: conditionally accepted (P9-CP95B-FINAL-ACCEPT); full integrated CI for the refined implementation (`b72c19f`) outstanding until the end of CP9.5-C1. Originally (authorised 4 Dec 2026,
P9-CP95B-PLAN-ACCEPT). Starting point `428c5b4`; migration head `app_0013` unchanged (no
migration, table, grant or service added). CP9.5-C and every live or paid evaluation remain
unauthorised. No provider, API-Football or network call was made during development or tests.

## 1. Modules

| Module | Responsibility |
|---|---|
| `match_research/grounding.py` | URL normalisation, consulted/annotated/none bases, metadata status, sealed grounding record |
| `match_research/exposure.py` | M0-M6 market-exposure matrix (proposals and fact-check answers) |
| `match_research/budget.py` | budget config, periods (Africa/Johannesburg), reservation checks, conservative settlement |
| `match_research/validation.py` | grounding, observed timing and exposure applied during validation |
| `match_research/lifecycle.py` | optional sealed metadata, `start_reserved`, settlement-aware finalisation, abandonment sealing, revision safeguards, record-shape verification, in-memory budget mirror, `summarise` |
| `backend/repositories/match_research.py` | per-owner advisory lock; atomic reserve/insert, finalise/settle, fact-check reserve/settle, reconciliation, usage summary |
| `research_providers/openai_responses.py` | OpenAI Responses transport (ported from the spike; no fallback re-send, no retries) |
| `research_providers/workers.py` | bounded provider workers: overall deadline, cancellation, non-blocking stream closure |
| `research_providers/pricing.py` | versioned price table, 1.25 safety factor, reservations |
| `research_service/` | trusted workflows: `investigate`, `fact_check`, `reuse_candidate`, settings and `TrustedOwner` |

## 2. Grounding (D-5-4)

* Consulted = URL reported by the hosted search tool in *this* call
  (`web_search_call.action.sources[].url`, or the page of `open_page` / `find_in_page`).
  Annotated = only in `url_citation` annotations. Otherwise none.
* Only consulted sources count for credibility tiers, independent lines, evidence classes
  and adjustment support. An item with only annotated sources is kept as weaker-provenance
  context (flag `annotation_only_provenance`) and cannot support a number
  (`ungrounded_evidence_used`). An item with no grounded source is excluded
  (`ungrounded_source`).
* Metadata status `reported` / `partial` / `unavailable` / `no_searches`; `completeness`
  is always `not_guaranteed`. `unavailable` and `no_searches` fail closed
  (`grounding_unavailable`, `proposal_rejected`), even for an all-zero proposal.
* Production entry points pass `require_grounding=True`: an absent provider field becomes
  `Grounding.unavailable()`. Legacy and fake-provider paths are unchanged.
* Normalisation: http/https alike; lower-case host without `www.`; default ports dropped; no
  user information; fragment dropped; `utm_*`, `gclid`, `fbclid` removed; trailing `/`
  dropped except at the root; path case and other query parameters kept. Malformed URLs,
  other schemes, whitespace or control characters never match. Exact key matching only.
* Sealed `grounding` record: complete normalised consulted and annotated lists (never
  truncated; metadata above 2,000 URLs is treated as unavailable), per-source bases,
  `claim_support: not_verified`, `source_retrieval_times: not_provided_by_provider`.
* URL grounding does not establish that a page supports the claim or that it is true.

## 3. Retrieval timing (D-5-5)

* New `timing` keys (new runs only): `provider_request_started_at` (immediately before
  sending), `provider_response_received_at`, or `provider_ended_at` for failures, timeouts
  and cancellation. Application-observed and authoritative for the call only.
* Publication after the observed response receipt is `implausible_date` (excluded);
  publication after the research cutoff stays excluded; publication and event dates remain
  separate attributes.
* Model-reported `retrieved_at` is diagnostic only when observed timing exists: conflicts
  are flags (`model_retrieved_at_inconsistent`, `model_retrieved_at_outside_request_window`)
  and never exclude evidence. Without observed timing (legacy) the CP9.2 rule is unchanged.
* No market incorporation or exact source retrieval is inferred. The State B observation
  window contract is unchanged.

## 4. Market exposure (D-5-6)

| Category | State A | State B | State C | Fact-check |
|---|---|---|---|---|
| M0 sponsor/competition names (exact: Betway Premiership, Hollywoodbets Super League) | no effect | no effect | no effect | not refused |
| M1 suspicious phrase outside reasoning | flag | flag (relative vocabulary permitted) | flag | flag |
| M1b suspicious phrase in non-zero reasoning | numbers withheld | numbers withheld | n/a | n/a |
| M2 betting domain among consulted URLs | numbers withheld | numbers withheld | flag | flag, source dropped |
| M3 betting domain cited | item excluded + M2 action | same | item excluded, flag | source dropped |
| M4 explicit prices or payouts | numbers withheld | numbers withheld | rejected | answer withheld |
| M5 EV, edge, value bet, mispricing | numbers withheld | numbers withheld | rejected | answer withheld |
| M6 odds or market movement | numbers withheld | numbers withheld | rejected | answer withheld |

Withholding uses the existing `proposal_rejected` outcome; uncontaminated factual findings
are kept, evidence carrying market content is excluded (`market_content`), numbers survive
only as the non-actionable diagnostic. Only the sponsor name itself is neutralised; domains
are never exempted. The sealed `market_exposure` record is written for production runs and
whenever anything was detected. **Residual risk:** unlisted betting or tipster domains,
paraphrased prices, pages the provider does not report and prior model knowledge can escape
detection; independence is intended and checked, never guaranteed.

## 5. Revisions

Revisions are validated with the original call's sealed grounding and observed timing.
They can never cite evidence the original excluded (`revision_revives_excluded_evidence`);
on grounded runs they must reuse the original evidence unchanged
(`revision_evidence_changed`); their text is exposure-checked. Rejected or contaminated runs
are not actionable, so they can be neither revised, compared with the market, analysed nor
offered for reuse. Revision hash chains and legacy revisions are unchanged.

## 6. Budget (D-5B-1 to D-5B-3, D-5B-7)

* **Lock discipline:** every reservation, finalisation-with-settlement, fact-check
  reservation and settlement, and reconciliation runs in one transaction that first takes
  `pg_advisory_xact_lock(hashtextextended('diski9.match_research.budget:<owner>', 0))`,
  then row locks. Under READ COMMITTED each later statement sees all earlier commits.
* **Investigation:** the `running` row is the reservation (`provider.reserved_usd`
  US$0.60, `reserved_estimated_usd`, `reserved_units`, `safety_factor`, `pricing_version`,
  sealed). Checks: one running investigation per owner (any fixture: the database index is
  per fixture), 15 per day counting every request (failed and abandoned included),
  month-to-date cap-relevant usage + open reservations + this reservation within US$50.
  No provider call happens before the committed reservation.
* **Finalisation:** `UPDATE ... WHERE status = 'running'` plus one settlement row, one
  transaction; a duplicate or late finaliser rolls back with its settlement.
* **Settlement:** reported usage x 1.25 in full (flag `exceeded_reservation` above the
  reservation; later requests are refused once the ceiling is exhausted); unknown usage
  after sending and abandoned runs at the full reservation; never sent: US$0.
* **Fact-check:** pre-charge row (US$0.15625) with a unique `lookup_id`; settlement at most
  once, only when the reservation exists, under the lock; cap-relevant only above the
  pre-charge; one in flight (120 s window), 40 per day.
* **Abandonment:** `running` 300 s after `requested_at` (180 s deadline + 120 s grace); a
  live process always finalises at its deadline, so active requests are not reconciled.
  Finalised `failed` / `research_failed`, reason `abandoned`, full reservation, no provider
  call; reconciled automatically by the next reservation and by `reconcile_abandoned`.
* **Periods:** Africa/Johannesburg day and month by ledger `at` (application clock). Open
  reservations count in every period until settled; a settlement is dated when it happens.
* **`usage_summary`:** settled estimated provider usage; buffered cap-relevant usage; open
  investigation reservations; fact-check pre-charges; unreported usage charged at
  reservation; abandoned requests; usage exceeding reservation; not-sent requests;
  committed, headroom, alerts (US$25, US$40). Estimates, not invoices; no hard provider
  billing ceiling is guaranteed.
* **Scope:** per authenticated owner (RLS); app-wide limits need a separate review.

## 7. Provider, deadline and workers (D-5-3, D-5B-6, D-5B-8)

* Investigation: `gpt-6.2-sol`, Standard tier, default reasoning, 12 searches, 6,000 output
  tokens, 180 s, `store=false`, streaming. Fact-check: low reasoning, 3 searches, 1,500
  tokens, 45 s, `store=false`. `max_retries=0` on client and request; strict JSON schema;
  `include` search sources; blocked domains; a rejected `blocked_domains` fails the request
  (no re-send). Pre-send input budget (120,000 / 6,000 characters) refuses before any
  reservation. Hosted search context adds input tokens beyond direct control; the 150k
  reservation allowance is not a provider token ceiling. Verified offline against the
  pinned SDK's signatures (`openai==3.62.2`, `openai.Timeout`).
* Workers: each call in its own thread; the caller polls every 50 ms for the overall
  deadline and cancellation (independent of events); on stop a separate closer thread
  closes the stream so a blocked close never blocks the caller; a slot is released only
  when the worker and closer threads have both finished; capacity 2; `ProviderBusy` before
  any reservation. Workers never touch the database. Late results are discarded. Python
  threads cannot be killed: per-operation HTTP timeouts (connect 10 s, read = deadline,
  write 30 s, pool 10 s) bound a stuck worker. Local cancellation does not stop
  provider-side processing or billing.
* `lucy` extra: `openai==3.62.2` (spike pin), imported only by `build_client`; default
  installs and CI do not install it.

## 8. Reuse (D-5-9)

Finding: the canonical research input contains a top-level `as_of`, so the canonical
fingerprint always differs between runs at different times. The fingerprint and sealed
contract are unchanged; reuse compares a separate **reuse-equivalence digest** (the full
canonical input minus only `as_of`). Eligibility needs every check: owner and assistant;
fixture and unchanged kickoff; current eligibility (input buildable, pre-match); baseline
state; sealed provenance (State A version, parameter hash, stamp; legacy State A
ineligible; State B fit stamp, cutoff, window end); equal reuse digest; current methodology
and policy versions; accepted sealed outcome; usable production grounding; integrity;
completed at most 6 hours ago. Candidates carry their flags, exclusions, exposure record,
grounding status and qualifications, are marked `option_only`, and never replace an
explicit fresh request (`investigate` never consults reuse).

**Refinement (`b72c19f`, P9-CP95B-REUSE-REFINE).** Eligibility also re-validates the sealed
proposal with the existing validator: original context, cutoff, exclusions, State B
window, sealed grounding and provider timing, with evidence age measured at the reuse time
(`validate(..., freshness_at=now)`). A run whose evidence has gone stale is refused
(`revalidation_failed`, with the triggering codes) but remains valid historical research.

## 9. Worker separation (F)

`investigate` / `fact_check` take a `TrustedOwner` (server-established). Input preparation
uses the read-only football store only; the provider receives only the methodology, input,
schema and web search; validation and sealing are pure; settlement is in the finalisation
transaction (research role). Import guards prove `research_service` and
`research_providers` never import analytics, owner tools, odds or API-Football. Post-seal
analytics and the reveal remain separate (application role). CP9.6 dispatch,
authentication and credentials are not implemented. Paid research is disabled unless
`LUCY_RESEARCH_ENABLED` and a configured key are both present.

## 10. Compatibility

Legacy records, hashes, revisions, CP9.5-A provenance, research input fingerprints,
methodology distinctions, calculations, observation windows, owner tools, the read-only
store and reveal restrictions are unchanged; `application_supported` stays false. New
optional fields are digest-covered; verification now also reports missing or unknown
top-level fields, unknown timing fields and malformed optional metadata (legacy records
pass). `POLICY_VERSION` and methodology versions change for new runs only.

## 11. Evidence

Implementation commit `def6bff`. Targeted tests: 64 + 25 + 34 offline and 12 PostgreSQL
(all new); full offline suite 2,622 passed locally; PostgreSQL regressions 128; spike 391.
Full integrated CI run #202 (ID 47376175902) on `def6bff`: success, 3,818 passed, 0 failed,
0 errors, 1 hardware skip (SkylakeX/AVX512F kernel, runner CPU), test step 61 min 48 s.
Register rows P9-CP95B-IMPL and P9-CP95B-CI.
