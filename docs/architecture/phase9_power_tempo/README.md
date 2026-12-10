# CP9.5-C3 Power & Tempo: accepted architecture (closed for planning only)

**Status (owner, 9 Dec 2026, with independent review by ChatGPT):** the Power & Tempo
architecture, decisions **D1 to D26** including the League Scoring Environment, is **accepted and
closed for architectural planning only**.

- **No implementation is authorised.** C3 (C3-A to C3-L) runs strictly after C2a and C2b
  acceptance, each step separately authorised. C3-L live testing needs its own authorisation.
- No persistence, migration, Engine bump, model change, retuning, provider or API-Football call,
  or financial change is authorised by this record.
- The architectural review is not reopened.

Decision-register rows: P9-PT-CLOSED, P9-PT-STD, P9-PT-INDEP, P9-PT-MARKETS, P9-PT-VALUE,
P9-PT-LUCY-COMMS, P9-PT-LSE, P9-PT-EVAL and P9-PRODUCT-PRINCIPLES in the
[Phase 9 decision register](../../product/phase9_decisions.md), with the earlier P9-PT-ACCEPT,
P9-PT-C3A-ID and P9-PT-C3A-POISSON reconciled there.

## C3-A detailed design (10 Dec 2026)

[CP9.5-C3-A detailed design](c3a_detailed_design_20261210.md) — **accepted by the owner on
10 Dec 2026** with the refinements in its §0.1 (design and documentation only). It adds detail to the
accepted architecture without reopening it: data contracts and field names, the O4 descriptor
thresholds with evidence, worked examples, the Match Lab view-model contract (implemented in
CP9.6), Lucy integration, tests, live-validation scope and refreshed estimates. Owner decisions
P1–P6 are recorded in its §15. C3-B is authorised; C3-C and later steps need separate authorisation.

**C3-B (10 Dec 2026):** the ratings service is **accepted** (C3-C authorised) —
[implementation and acceptance report](c3b_implementation_report_20261210.md).

**C3-C (10 Dec 2026):** research input `/2` with the sealed State A profile, the read-only
`team_ratings` tool, sealed-first owner access and the double-counting safeguards are delivered for
owner acceptance — [implementation and acceptance report](c3c_implementation_report_20261210.md).

**Roadmap addition (owner, 10 Dec 2026):** CP9.6 delivers Training Ground topics 8–10 (Understanding
Power; Understanding Tempo; Bringing Power and Tempo together) alongside the Match Lab Power &
Tempo panel, ideally together. The existing seven topics are preserved. See design §0.2 and
P9-PT-TG-TOPICS. Not CP9.6 implementation authority.

## Authoritative records (byte-for-byte copies)

The files in this directory are verbatim copies of the owner-reviewed records. Their SHA-256
digests were recomputed in the development environment on 8 Dec 2026 and match the recorded
values. Status lines inside them ("Not committed", "Proposed", "pending") describe the time each
was written and are superseded by this index and the final acceptance record.

| Record | SHA-256 |
|---|---|
| [Final consolidated acceptance record](power_tempo_final_acceptance_record_20261209.md) (**authoritative**) | `67ae13aebdb57c294d6a1dec450dc34a48ddd0a1a0e29218009fef757e032f70` |
| [Architectural review, revision 2](power_tempo_architectural_review_20261208.md) | `03bd05bbf98f88eb7e332972bb12ec993bd0fce898fe6511b428263588ccf0d1` |
| [Reconciliation addendum (D1 to D15)](power_tempo_reconciliation_addendum_20261208.md) | `71cba0c04756bbdc860bae383f8c955e9f5b0ec657188d30f33f8dfed14d5304` |
| [Amendment 1: standardisation (D16 to D21)](power_tempo_standardisation_amendment_20261209.md) | `95ed8454c7da142867d7c9b235fc02e274281b211701c5750a5c43e671fabc7b` |
| [Amendment 1 reconciliation (D22 to D25, O1 to O4)](power_tempo_amendment1_reconciliation_20261209.md) | `c630ced476ddd43de59ebb6eed997220eae54c0a1e076de37ec765591789e1c2` |
| [Acceptance and League Scoring Environment feasibility (D26, U1 to U5)](power_tempo_acceptance_and_lse_20261209.md) | `1cfd48862926e60ad1c14757638908349a7067b23903d95a46b8c9391e4c702c` |

**Precedence.** Where documents conflict, the later document prevails, and the final acceptance
record prevails over all of them. Superseded proposals in earlier documents are history, not
current requirements. The supporting offline probes (`std_probe.py`, `std_probe2.py` and their
outputs) were local-store illustrations only and are not part of the repository.

## Architectural anchors (summary; the final record is authoritative)

- **Mathematics.** Goal Model 1.1 is unchanged. Raw Power = 100·S² with S = sqrt(a_s / d_s);
  raw Tempo = 100·T with T = sqrt(a_t · d_t). Strength shrinkage 12 and Tempo shrinkage 96, so
  simplified attack and defence identities are not exact production identities. Raw factors
  alone drive every matchup calculation.
- **Standardised presentation scores.** Score = 50 + 10·(raw − μ)/σ, population standard
  deviation, independent equal-weight competition-season populations per metric. 50 is the
  league average; 60 and 40 are one standard deviation above and below. Not percentages,
  probabilities, percentiles or bounded ratings; no clipping, rescaling or normality
  assumption. **Scores never feed any model, matchup, probability, odds, edge or EV path.** No
  cross-league score comparison; no UEFA ratings initially.
- **Availability and history.** Per-metric availability with explicit unavailable reasons (no
  default 50, no silent exclusion); early-season disclosure; history is cumulative season
  observations decomposed arithmetically into team rating and league reference effects, not
  recent form or point-in-time reconstruction; sealed-first; no backfill or seal rewriting.
- **States A/B/C.** A: compact sealed profile and valid baseline matchup mathematics. B:
  independently valid ratings may be discussed with disclosure, never as adjustment or
  mispricing evidence. C: qualitative discussion only. Match Lab statistics create no research
  authorisation bypass.
- **League Scoring Environment (D26).** H + A from the existing league rates; current-season
  eligible domestic league matches; at least 20 matches and positive total goals; the separate
  frequency panel minimum of 30 is unchanged; independent availability; cross-league absolute
  chart, not a league quality ranking; no previous-season substitution; the optional State A
  `fixture_total_vs_league` ratio relates to the original baseline only and is never reused for
  adjusted scenarios.
- **Communication and value.** Simple by default, analytical when relevant, technical on
  request; no automatic betting recommendation from Power or Tempo alone; a likely winner is not
  necessarily a good bet; Identify → Investigate → Evaluate → Decide.
- **Testing and evaluation.** S1 to S27, L1 to L7, Q1 to Q9. Hard live gates Q1, Q2, Q5 and Q8;
  weakness-level Q3, Q4, Q6, Q7 and Q9. Material mathematical errors, unsupported
  recommendations and authorisation violations are hard failures.
- **Deferred.** To C3-A: O4 thresholds, field names, early-season wording, identity details,
  educational content and refreshed effort estimates. To CP9.6: the final visual design. After
  CP9.6: O2 (UEFA domestic standing).

**CP9.6 planning note (P9-OPS-LIMITS-REVIEW):** review Lucy's operational limits (private owner, development and calibration, future public Jenkins) before regular live use.

- C3-L live discussion probes: [c3l_live_probes_report_20261210.md](c3l_live_probes_report_20261210.md) (passed, 10 Dec 2026)
- C3-M communication, screening and limits review (proposal): [c3m_communication_and_limits_review_20261210.md](c3m_communication_and_limits_review_20261210.md)
- C3-M implementation and final calibration: [c3m_implementation_report_20261210.md](c3m_implementation_report_20261210.md)
- **C3 formal closure (10 Dec 2026): [c3_closure_record_20261210.md](c3_closure_record_20261210.md)**
