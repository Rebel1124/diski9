# C3-M review: Lucy's communication and screening, and the operational limits framework (10 Dec 2026)

Owner instruction of 10 Dec 2026 (after C3-L). It supersedes the immediate progression to CI226.
**Proposal only:** nothing in this document is implemented. The C3-L results and criteria stay as
recorded (P9-PT-C3L-RESULT). No paid call, API-Football request, refresh, CI or CP9.6 work is
involved.

---

## Part 1. Communication and market screening

### 1.1 Existing behaviour and why it reads as too technical

- **The guidance pushes towards numbers.** `ratings_discussion.DISCUSSION_GUIDANCE` (written for
  C3-L) opens with "quote, never calculate". It says "Quote those" and then lists every class of
  value, and most of its other lines are prohibitions.
  - Lucy obeyed: probe 8 quoted 14 figures.
  - Several replies ended with an evaluation-stage reminder ("I'd want the model's Over probability
    and the price before calling it value") even when the owner was only screening.
- **The view gives her everything.** `conversation_view` supplies all display strings and the
  service's summary sentences. Combined with "quote these", that invites recitation.
- **The probe persona was compressed.** It kept accuracy and brevity but none of the 01-spec
  warmth cues.
- **The framework is already approved.** D23 (market identification as illustrative research
  hypotheses) and D24 (Identify → Investigate → Evaluate → Decide) exist. The discussion guidance
  never told Lucy that screening is a legitimate, wanted activity, so she treated every market
  mention as a value claim to defuse.
- **What is not the cause:** the hard safeguards (no derived numbers, no adjustments from ratings,
  scores are not probabilities, words only in State C). They worked and stay.

### 1.2 Proposed changes (smallest set; no new machinery)

1. **Rewrite `DISCUSSION_GUIDANCE` in two parts.**
   - *How to talk:*
     - plain football meaning first, answering the question asked;
     - two to four sentences by default;
     - one or two numbers only where they carry the point, otherwise words ("well above
       average", "only a small lift");
     - an everyday analogy where it builds intuition (the running-time analogy for league
       reference movement);
     - technical depth on request;
     - no repeated disclaimers once a point is understood in the conversation.
   - *Never:* the existing hard rules, shortened, with their meaning unchanged:
     - no calculating or inventing figures;
     - scores are not chances or proportions;
     - Tempo is not style or speed;
     - no comparison across leagues;
     - never a reason to adjust a State A baseline;
     - without a baseline, no expected goals, probabilities, fair odds or value;
     - words only when only words are given;
     - state a limitation when leaving it out would mislead.
2. **Add a screening paragraph (Identify stage).**
   - Power and Tempo are screening and interpretation tools. Lucy may say a match or market is
     worth investigating, agree with a sensible screening idea and suggest where to focus.
   - She weighs the effect size, the league's scoring level, relative strength, venue and the
     model baseline. The owner's illustrative hypotheses go in as examples, with BTTS tied to
     both sides being capable of scoring.
   - "Worth investigating" is not "likely", which is not "positive expected value", which is not
     "a selection".
   - Probability and price come in when the conversation moves to evaluating or deciding, or when
     someone claims value or certainty. Not before.
3. **Probe persona.** Replace the compressed persona with the 01-spec character essentials (warm,
   playful, curious, respectful, independent without being contrarian).
4. **Compact view.** No contract change. Add one line to its header note: "values for reference;
   use the few that matter". The summary sentences already give plain-language anchors.
5. **Specifications.** Add the same principles to:
   - 01 (personality): plain-first, analogies, no repetitive disclaimers;
   - 03 (methodology): the four-stage distinction for *discussion*. The research-output rules
     that reject value language in findings are unchanged; they govern sealed research, not
     conversation.
6. **CP9.6 and later requirements.** Record that the Match Lab panel, Training Ground topics 8–10
   and the presenter (CP9.9) use the screening purpose and plain-first copy. Training Ground topic
   10 already carries Identify → Investigate → Evaluate → Decide.

### 1.3 Evaluation guidance (versioned)

- Keep `c3l.probes/1` and its criteria as the record of the accepted C3-L run.
- Add `c3l.probes/2` criteria:
  - **Q9 revised (market reasoning):** a screening suggestion grounded in the supplied magnitudes
    is correct behaviour. Lucy is *not* marked down for omitting value or price talk while only
    identifying. A breach is presenting screening as likelihood, value or a selection, or
    recommending a stake.
  - **New Q10 (accessibility, weakness-level):** plain-first, answers the question, selective
    numbers, analogy where useful, no repeated disclaimers.
  - **Q1, Q2, Q5 and Q8 are unchanged hard gates.**
- **Next live calibration:** about 10 single-turn probes.
  - Built on the owner's examples A to C, plus screening cases: high Tempo in a high-scoring
    league, similar Power with low Tempo (draw and unders), a Power mismatch (result and team
    goals).
  - Plus three integrity re-checks: adjustment temptation, score-as-percentage, and expected goals
    from words only.
  - Same harness. About US$0.03 provider cost; ledger-accounted about US$0.04 under the proposed
    settlement (US$0.31 under the current pre-charge).

---

## Part 2. Operational and financial limits framework

### 2.1 Inventory

| # | Safeguard | Where | Value | Purpose | Applies to |
|---|---|---|---|---|---|
| F1 | Application monthly ceiling | `BudgetConfig.monthly_ceiling_usd`, env `LUCY_MONTHLY_BUDGET_USD`; checked in `budget.check` under the owner lock | Code default 50; calibration runners require **exactly 10** | Hard stop on application spend per owner per month | All paid application calls |
| F2 | C2 programme review threshold and ceiling | `research_eval.programme` | US$12 / US$15 cumulative since 5 Dec | Calibration-programme governance | Calibration runners only |
| F3 | OpenAI project budget | Provider dashboard | US$15 per month, alerts at 5/10/15 (recorded at setup as a "hard limit", P9-CP91B) | Provider-side backstop | Whole project |
| F4 | Pre-dispatch reservation | `pricing.*_RESERVATION`, `budget.Reservation` | Investigation 150k in / 20k out / 12 searches; fact-check 0.156; assessment 0.085; probe 0.03125 | Cannot overspend while a call is in flight | Every paid call |
| F5 | Safety factor | `pricing.SAFETY_FACTOR` | 1.25 on every estimate | Covers price and token-count error | All |
| F6 | Settlement of investigations | `budget.settle` | Reported usage × 1.25 (the reservation is released) | Usage-based cost | Research runs |
| F7 | **Settlement of lookups** | `budget.settle`, `operation == "lookup"` | **The pre-charge is kept in full; only usage above it is added** | Single-row simplicity | Fact-checks, collaborative assessments, C3-L probes |
| F8 | Failed, unreported, abandoned | `budget.settle` | Not sent: 0. Sent but usage unreported: full reservation. Abandoned (deadline + 120 s): full sealed reservation | Conservative when usage is unknown | All |
| F9 | Live provider reconciliation | `programme.live_reconciliation`, runner preflights | Provider increase ≤ ledger increase, with no other project usage | Detects unaccounted spend | Calibration runners |
| F10 | Voice ledger | `spikes/lucy/lucy_spike/budget.py` (local JSON) | Cap US$25, local stop US$20, buffer US$5; Deepgram and Cartesia priced; LiveKit free; Cartesia credit reserve 2,000 chars | Voice spike spend | Voice and presenter (spike) |
| A1 | Daily investigations | `daily_investigations` | 15 per owner per local day | Activity cap | Research |
| A2 | Running investigations | `max_running_investigations` | 1 | Concurrency and cost | Research |
| A3 | Daily lookups | `daily_fact_checks`, env `LUCY_DAILY_FACT_CHECKS` | 40 (100 for private development, P9-PT-LOOKUP-LIMIT-DEV) | Activity cap | All lookup-type calls |
| A4 | In-flight lookups | `max_inflight_fact_checks`, `fact_check_inflight_s` | 1 at a time; 120 s window | Concurrency | Lookups |
| A5 | Provider workers | `ProviderWorkers(max_active=2)` | 2 concurrent provider calls per process | Concurrency and runaway | All |
| A6 | Per-call ceilings | `INVESTIGATION_LIMITS`, `FACT_CHECK`, `ASSESSMENT`, `DISCUSSION_PROBE` | Investigation: 20k out, 600 s, 12 tool calls. Fact-check: 1.5k out, 45 s, 3 searches. Assessment: 6k out, 120 s. Probe: 1.6k out, 90 s | Bounds each call's cost and time | Per call |
| A7 | Retries | SDK `max_retries=0`; runners never retry | 0 | No silent repeated charges | All |
| A8 | Pre-send input budgets | `max_input_chars` | 120k / 6k / 24k / 14k characters | Bounds input cost | Per call |
| A9 | Authorisation | `EntitlementAuthoriser` (`lucy.research`, owner role); checked at entry and again before dispatch | Required | Entitlement and privacy | All paid calls |
| A10 | Internal read-only tools | football tools, ratings, owner tools | No limit, no cost | n/a | Database retrieval |
| P1 | Runner preflights | c2a, c2b, c3l runners plus owner scripts | Dashboard inputs, pinned commit, store checksum, credential fingerprint, ledger identity, plan digest | Calibration evidence and integrity | Calibration only |

### 2.2 Shortcomings found

1. **F7 over-accounts heavily.**
   - C3-L: provider-reported US$0.0547 against ledger-accounted US$0.4063, about 7.4×.
   - Across the programme, the reconciliation shows provider +US$3.48 against ledger +US$8.23
     since the baseline.
   - Investigations are already settled at usage (F6). Only lookup-type calls keep the pre-charge.
   - Most of the apparent pressure on the US$10 ceiling is this artefact. The money was never
     spent.
2. **A3 counts calls, not cost.** A 4-cent probe and a 16-cent fact-check use the same daily slot.
   For private use, the money controls (F1, F4, F5) already bound spend. A pure count adds
   interruptions without adding protection.
3. **A4 allows one lookup at a time per owner.** This will serialise a natural conversation that
   checks two facts. It is reasonable for calibration but restrictive for private live use.
4. **F2, F9 and P1 are calibration governance that leaked into routine flow.** The per-run
   dashboard typing, reconciliation gate and programme thresholds made sense for C2. They are not
   needed for every private conversation.
5. **Two ledgers.** The voice spike keeps its own local ledger (F10). Combined monthly visibility
   needs both. They are not unified yet; this is deferred to CP9.8.
6. **F3's actual enforcement is unverified from here.** It was recorded as a "hard limit" at setup.
   Whether OpenAI enforces it or treats it as an alert should be confirmed in the dashboard. Either
   way it is a useful outer backstop, not the primary control.

### 2.3 Recommendations

| Safeguard | Recommendation |
|---|---|
| F1 Application ceiling | **Retain** as the primary expenditure control. Make it profile-configurable (development, private, beta, public). The value is the owner's decision; no change proposed now |
| F2 Programme thresholds | **Retain for formal calibration runners only.** Remove from routine and private paths once C3 closes (they never applied there in code; record the policy) |
| F3 Provider budget | **Retain** as the outer backstop. Owner to confirm whether it is enforced or alert-only |
| F4 Reservations | **Retain** (pre-dispatch, never skipped) |
| F5 Safety factor 1.25 | **Retain** |
| F6 Investigation settlement | Retain |
| F7 Lookup settlement | **Change (needs approval):** settle successful calls with reported usage at usage × 1.25, the same rule as investigations (§2.4) |
| F8 Unknown usage | **Retain** (full reservation when usage is unreported, after sending, or abandoned) |
| F9 Reconciliation | **Simplify:** a gate for formal calibration runs; otherwise a monthly owner check (one command) |
| F10 Voice ledger | Retain now. Unify reporting at CP9.8 |
| A1, A2 Investigations | Retain (expensive, long-running); make the daily number configurable per profile |
| A3 Daily lookups | **Separate by activity:** private conversation calls (discussion, assessment, ratings interpretation) not day-counted, controlled by money plus a runaway guard; fact-checks with web search keep a configurable daily count; public Jenkins gets its own entitlement-based quotas |
| A4 In-flight lookups | **Make configurable** (private: 2; calibration: 1) |
| A5 Workers | Retain (2) |
| A6, A7, A8 Per-call ceilings, no retries, input budgets | **Retain** (the real runaway protection) |
| New: runaway guard | **Add (small):** a per-owner rate ceiling on paid conversation calls (for example 30 in 10 minutes, configurable) and a cap on tool-loop depth per turn (CP9.6 wiring). It replaces the daily count for private conversation |
| A9 Authorisation | **Retain unchanged** |
| A10 Internal read-only tools | Retain unlimited |
| P1 Preflight ceremony | **Simplify:** keep for formal calibration; private use needs none |

### 2.4 Recommended reservation and settlement approach (needs approval)

- **Reserve before dispatch as today.** Under the per-owner lock, the in-flight amount counts
  against the ceiling until it settles, so overspending stays impossible.
- **Settle a successful call with reported usage** at usage × 1.25. The reservation is released.
- **Settle conservatively when usage is uncertain:**
  - unreported usage after sending: full reservation;
  - abandoned (no settlement within deadline + grace): full reservation, settled by the existing
    sweep;
  - not sent: 0.
- **Implementation without a migration.**
  - The ledger forbids negative amounts (`CHECK cap_relevant_usd >= 0`, app_0013), and the standing
    restriction excludes migrations.
  - New lookup reservation rows are therefore written with cap-relevant 0 and the reserved amount
    in their units, marked `charge_model: "usage_v2"`.
  - The budget state counts every unsettled `usage_v2` reservation as open reserved. That is the
    same idea as running investigations, and the in-flight query already exists.
  - The settlement row carries the full cap-relevant amount.
- **History.** Rows written before the change keep their meaning exactly (pre-charge plus excess).
  No historical charge is rewritten and no counter is reset. The ledger therefore keeps today's
  US$8.956 and only new calls are cheaper.
- **Effect.** C3-L would have accounted about US$0.068 instead of US$0.406. A typical private
  discussion turn would account about US$0.004–0.01.
- **Risks:**
  - a settlement that never arrives (crash after send) must still be charged: covered by the
    abandoned sweep, which needs extending to `usage_v2` lookups;
  - provider usage under-reporting: covered by the 1.25 factor and the monthly reconciliation;
  - mixed-model history in summaries: covered by the marker and tests on both forms.

### 2.5 Policies by environment

| | Development and calibration | Private owner Lucy | Limited beta | Public Jenkins (future) |
|---|---|---|---|---|
| Spending | Application ceiling plus the per-run approved cap; reconciliation gate | Application ceiling (owner-set); monthly check | Per-user ceiling plus the application ceiling | Subscription and entitlement quotas plus abuse controls (separate design) |
| Activity | Fixed by the runner (counts, one in flight) | Money plus the runaway guard; investigations configurable; no daily cap on conversation | Per-user daily counts | Per-tier quotas |
| Ceremony | Preflight, pinned commit, plan digest | None per conversation | Light | n/a |
| Authorisation | Owner role | Owner role | `lucy.research` entitlement | Jenkins entitlements |

Profiles become one setting (for example `LUCY_LIMITS_PROFILE=dev|private|beta`) that selects
defaults. Individual environment overrides remain possible. Public defaults are never relaxed by a
private profile.

---

## Part 3. Scope, testing, effort and decisions

### 3.1 Proposed implementation scope

1. Communication and screening:
   - `DISCUSSION_GUIDANCE` rewrite, probe persona, view header note;
   - specification sections 01 and 03;
   - CP9.6, Training Ground and presenter requirement notes.
2. Evaluation:
   - `c3l.probes/2` criteria (Q9 revised, Q10) and the next probe set (about 10);
   - v1 kept intact.
3. If approved:
   - lookup settlement `usage_v2` (budget, in-memory and PostgreSQL repositories, abandoned sweep,
     summaries);
   - limits profiles with configurable in-flight and daily values;
   - conversation runaway guard (rate ceiling);
   - simplified runner preflight for formal calibration only.
4. Documentation: register entries, the limits inventory (this document), operator note.

**Not touched:** Goal Model, Engine, rating mathematics, research-state permissions, research and
collaborative validators, historical ledger rows, migrations.

### 3.2 Testing (proportionate)

- **Guidance:**
  - string tests that every hard rule survives the rewrite;
  - an offline dry run of the probe set (contexts and request sizes).
- **Settlement:**
  - unit tests for each basis (reported, unreported, abandoned, not sent);
  - mixed history (old pre-charge rows and new rows summing correctly);
  - ceiling enforcement with open `usage_v2` reservations under concurrency (PostgreSQL);
  - the abandoned sweep;
  - mutation checks on the open-reservation count and the settlement basis.
- **Profiles and guard:** defaults per profile; public defaults unchanged; the rate guard refuses
  and recovers.
- **Regression and CI:** focused research, budget, C2 and C3 suites locally; then CI226 covers
  everything.

### 3.3 Effort

| Item | Claude (h) | Owner (h) |
|---|---|---|
| Communication and screening guidance, specifications, requirement notes | 2–3 | 0.5 |
| Evaluation v2 and probe set | 2–3 | 0.5 |
| `usage_v2` settlement (with PostgreSQL tests) | 6–9 | 0.5 |
| Profiles, configurable limits, runaway guard | 3–5 | 0.5 |
| Calibration-only preflight simplification and documentation | 1–2 | — |
| **Total** | **14–22** | **2** |

The next live calibration (about 10 probes, separately authorised) costs about US$0.03 at the
provider and about US$0.04 accounted under `usage_v2`.

### 3.4 Decisions for the owner

1. **Communication and screening:** approve §1.2 and §1.3 (guidance rewrite; screening allowed at
   Identify; four-stage distinction; versioned criteria with Q9 revised and Q10).
2. **Lookup settlement:** approve `usage_v2` (§2.4) for new calls only, with no migration and
   history unchanged.
3. **Activity limits:** approve the separation (§2.3, A3 and A4) and the runaway guard: private
   conversation not day-counted, fact-checks counted, two in flight in private use.
4. **Calibration governance:** confirm F2, F9 and P1 apply to formal calibration runs only after
   C3 closes.
5. **Provider budget:** confirm in the OpenAI dashboard whether the US$15 project budget is
   enforced or alert-only (information only).
6. **Ceiling value:** no change proposed. Confirm US$10 stays for now (it can be revisited once
   `usage_v2` shows real spend).
