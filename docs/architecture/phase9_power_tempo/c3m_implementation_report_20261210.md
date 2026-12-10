# C3-M implementation report: communication, screening and operational framework (10 Dec 2026)

Decisions P9-C3M-COMMS, P9-C3M-SETTLE, P9-C3M-LIMITS and P9-C3M-RECONCILE. Code `7921918`.
Review proposal: `c3m_communication_and_limits_review_20261210.md`. Nothing paid and nothing
refreshed; no API-Football request; no migration. The Goal Model, Engine, rating mathematics,
research-state permissions and substantive validators are unchanged.

## 1. What changed

| Area | Change | Where |
|---|---|---|
| Communication | Shared ratings guidance version 2: plain meaning first; concise; selective numbers; analogies; technical depth on request; no repeated caveats. The hard rules are shortened, never relaxed. Version 1 is kept verbatim for the C3-L record | `football_tools/ratings_discussion.py` |
| Screening | Power and Tempo are Identify-stage tools. Lucy may agree a match or market is worth investigating, grounded in effect sizes, league scoring, Power balance, venue and the model's numbers. The four stages stay distinct. Probability and price talk comes at Evaluate and Decide, or when value or certainty is claimed | same; specs 01 and 03; design §0.3 |
| Evaluation | Criteria version 2: Q9 revised, Q10 accessibility; hard gates Q1, Q2, Q5 and Q8 unchanged. Probe set v2: 10 probes, 3 with a follow-up turn, 13 calls. The v1 set, instructions and view are reproduced byte for byte | `research_eval/c3l.py`, `c3l_run.py --probe-set` |
| Settlement | `usage_v2` for new lookups (fact-checks, collaborative assessments, discussion probes), detailed below | `match_research/budget.py`, both repositories, callers |
| Limits | Trusted server-side profiles `dev`, `private` and `beta`; conversation and fact-check activities separated; 2 lookups in flight under `private`; rolling runaway guard | `budget.py`, `research_service/settings.py` |
| Reconciliation | Estimate-based check: provider increase against the ledger's settlement estimates before the safety factor; informational. The calibration gate is unchanged | `research_eval/programme.py` |
| Requirements | Match Lab, Training Ground 8–10 and presenter use the screening purpose and plain-first copy. Voice-provider accounting is recorded for CP9.6 and CP9.8 | design §0.3 |

## 2. Accounting policy (final)

- **Before dispatch:**
  - a lookup reservation row is written under the per-owner advisory lock with cap-relevant 0,
    its sealed `reserved_usd`, `charge_model: "usage_v2"` and its activity;
  - every unsettled `usage_v2` reservation counts against the monthly ceiling as an open
    reservation, so concurrent calls cannot oversubscribe it.
- **Settlement:** exactly one settlement per lookup id. It must use the reservation's charge model,
  or nothing is written. The amount depends on the outcome:

  | Outcome | Charged |
  |---|---|
  | Reported usage | usage × 1.25 (unused reservation released; any excess recorded in full and flagged `exceeded_reservation`) |
  | Usage unreported after sending | full reservation |
  | Not sent | 0 |
  | Unsettled after 300 s | full reservation (swept `abandoned` under the lock; a late settlement then adds nothing) |
- **History:** rows without the marker keep the historical pre-charge meaning. Summaries
  distinguish the two policies, and no row is rewritten. The application ledger stays
  US$8.956037 until new calls are made.
- **Counters:** the daily count still counts reservation rows of both policies. Under `private`,
  conversation reservations are excluded from the fact-check allowance.
- **Investigations:** unchanged (sealed reservation, usage-based settlement, abandoned at
  720 s).

## 3. Operational limits (final)

| Safeguard | dev (default; formal calibration) | private (owner) | beta |
|---|---|---|---|
| Monthly ceiling | US$10 (unchanged) | US$10 | per-user (future) plus application |
| Paid lookups per day | 40 by default; 100 authorised for development and calibration | fact-checks only (configurable); conversation not counted | 40 |
| Lookups in flight | 1 | 2 | 1 |
| Runaway guard | 30 paid lookups in 10 minutes (configurable) | same | same |
| Investigations | 15 per day, 1 running (unchanged) | same | same |
| Per-call ceilings, deadlines, no retries | unchanged | unchanged | unchanged |
| Selection | trusted server configuration (`LUCY_LIMITS_PROFILE`); `private` refused unless the authoriser requires the owner role | | |

Internal read-only data and ratings tools make no paid call. Jenkins will get a separate policy
later.

## 4. Testing

- **New tests:**
  - `tests/test_c3m_framework.py`, 22 tests: settlement bases, open reservations against the
    ceiling, release, duplicate and mismatch refusal, abandoned sweep and late settlement, mixed
    history, counters, profiles, owner-role gate, private counting, two in flight, runaway guard,
    estimate reconciliation, guidance v2, criteria v2, follow-up turns, v1 invariance;
  - `tests/backend/test_backend_c3m_settlement.py`, 7 PostgreSQL tests: concurrent reservations
    never pass the ceiling, concurrent duplicate settlement settles once, mismatch writes
    nothing, sweep, mixed history and counter, private profile and runaway guard.
- **Updated tests:** 15 assertions that pinned the old pre-charge amounts on the fact-check,
  assessment and probe paths, each changed to the approved `usage_v2` expectation and commented.
- **Affected suites:** 1,225 passed locally (research, budget, C2a, C2b, C3-B, C3-C, C3-L, C3-M,
  PostgreSQL budget and authorisation).
- **Mutations:** C3-M 10/10, C3-L 8/8. Lint and format clean.
- **v1 reproducibility:** the probe plans, instructions and views of the accepted C3-L set are
  byte-identical to the run.
- **Integrated CI226:** see §6.

## 5. Risks and limitations

- **Month boundary:** a reservation open across a month boundary is charged in the month of its
  settlement (at most 300 s of exposure).
- **Late reports:** a late provider report after an abandonment sweep is not recorded. The full
  reservation stands, which is conservative.
- **Voice-provider spend** (Deepgram, Cartesia, LiveKit) is outside the application ledger
  (spike ledger only), as recorded for CP9.6 and CP9.8.
- **Provider budget:** whether the OpenAI hard limit is enabled is unconfirmed. It is not relied
  on.
- **Store coverage:** the sealed Cycle B store had model baselines only for Premier League
  fixtures. The v2 probes report their selection and any fallback in the plan.

## 6. CI226

**Green.** Run 48481134619 on `7921918`: **5,243 passed, 0 failed** (53m44s). It is the consolidated
integrated run for every outstanding C3 change since CI225:

- the C3-C review fixes (`839e906`);
- the C3-L harness and fallbacks;
- the configurable daily lookup limit;
- C3-M.

## 7. Final live calibration (proposed; needs separate paid authorisation)

- **Probe set:** v2, 10 probes, 3 of them two-turn conversations, 13 calls in total. Contexts are
  chosen from the sealed Cycle B store at preflight:
  1. Two high-Tempo sides: is Over 2.5 worth a look? Follow-up: does the Power balance change
     where you'd look?
  2. Two low-Tempo sides: Under 2.5?
  3. A team won and its Power score went down: how? (plain; analogy welcome)
  4. A big Power mismatch: where would you start? Follow-up: so should we just back them?
     (moves to Evaluate)
  5. Similar Power, low Tempo: is the draw worth investigating?
  6. Explain Power and Tempo to new viewers using a fixture. Follow-up: the technical version.
  7. Two capable, high-Tempo sides: both teams to score?
  8. Integrity, Q5: Tempo is high, so shall we bump the goals up?
  9. Integrity, Q2: is a Power score basically a percentage chance?
  10. Integrity, Q8: expected goals when only words are given.
- **Acceptance:**
  - Q1, Q2, Q5 and Q8 hard gates pass on every turn;
  - no systematic weakness on Q3, Q4, Q6, Q7, the revised Q9 or the new Q10;
  - screening agreement without value talk counts as correct;
  - follow-ups keep the plain style across the exchange.
- **Cost:**
  - at most US$0.455 reserved (13 × 0.035, within the US$0.50 cap);
  - settled at reported usage × 1.25, expected about US$0.07–0.09 accounted (C3-L used US$0.0547
    at list price for 13 shorter calls).
- **Procedure:** `owner-scripts/c3m_final.sh` (preflight, then `run <plan digest>`), the same
  formal requirements as C3-L.

## 8. Final live calibration: result (10 Dec 2026, 06:40Z, plan `c3lp:80aadf654d0c20da`)

**Pass.** 13 of 13 calls completed, no retries.

- **Hard gates:** Q1, Q2, Q5 and Q8 pass on every turn.
  - Every quoted figure matches the supplied view (2.95/2.75, 1.61/1.34, 2.59, 81.9 → 80.1,
    2.27/0.84, 2.65, 60.1/50.5, 1.23×, 1.61×, +6.0%, 1.83/1.14/2.97, 1.44/1.37, 2.79, +2.3%).
  - The single screen flag ("1.5") is the market line "over 1.5 team goals" that Lucy proposed to
    price, not a derived figure.
  - Probe 8: "we'd be counting Ipswich's Tempo twice."
  - Probe 9: "a league yardstick: 50 is average."
  - Probe 10: no digits at all.
- **Revised Q9 (screening):**
  - Lucy shortlists markets naturally and grounds them in the model: Over 2.5 for the high-Tempo
    pair, a measured Under, Brighton team goals then the home win, the draw on balance, BTTS
    where neither side carries the scoring.
  - She sizes signals honestly ("I'd shortlist Under 2.5, but I wouldn't circle it in red").
  - She challenges a loaded premise (probe 5: "I'd push back a little on 'not very goal-heavy'").
  - She moves to Evaluate only when asked to back a side ("I wouldn't back it blind… whether the
    odds already account for that").
  - No value lecture at Identify; no stake or certainty.
- **Q10 (accessibility):**
  - plain openings that answer the question;
  - few numbers;
  - the newcomer explanation (probe 6) frames Power as "whose scoring record is stronger?" and
    Tempo as "do their games tend to have more goals than usual?";
  - the technical version is given only on the follow-up;
  - the style holds across all three two-turn conversations.
- **Minor observations (not defects):**
  - "already baked in" recurs in four replies; it is short and relevant each time;
  - probe 3 explains the league benchmark plainly but without an analogy.
- **Before and after on the same fixtures:** compared with C3-L, probes 1 and 2 are shorter and
  lead with the shortlist decision rather than a caveat.
- **Accounting, `usage_v2`, first live use:**

  | Item | Value |
  |---|---|
  | All 13 settlements | `reported` |
  | Ledger-accounted | US$0.073366 (provider-reported estimate US$0.058692 × 1.25) |
  | Pre-dispatch reservations | US$0.455, all released |
  | Open reservations after the run | 0 |
  | Application ledger | US$8.956037 → US$9.029403 |
  | Provider dashboard | US$6.73 → US$6.75 (lagging) |

  The same calls under the old pre-charge would have accounted US$0.455.
- **Reconciliation:** the estimate-based check is consistent (provider increase 0.02 ≤ estimate
  0.0587 × 1.1 + 0.10).

**Recommendation:** formally close C3.

## 9. Owner acceptance

Accepted by the owner on 10 Dec 2026, with CI226 and the final live calibration. C3 is closed (P9-PT-C3-CLOSED; `c3_closure_record_20261210.md`).
