# Power & Tempo: final consolidated acceptance record (architectural closure)

**Accepted by the owner on 9 Dec 2026**, with independent review by ChatGPT. Prepared by Claude.
Proposed for the Phase 9 decision register, Master Roadmap and Chat Handover. **Not committed.**

**Architectural acceptance only.** Implementation authority has **not** been granted. The
following are also not authorised:

- database or sealed-store changes, migrations or privilege changes;
- provider or API-Football calls, fixture retrieval or refresh;
- financial-limit or reservation changes;
- commits, pushes, merges or CI.

## 1. Decision history (preserved; supporting record)

| Document | SHA-256 |
|---|---|
| Architectural review, revision 2 | `03bd05bbf98f88eb7e332972bb12ec993bd0fce898fe6511b428263588ccf0d1` |
| Reconciliation addendum (D1–D15) | `71cba0c04756bbdc860bae383f8c955e9f5b0ec657188d30f33f8dfed14d5304` |
| Amendment 1: standardisation (D16–D21) | `95ed8454c7da142867d7c9b235fc02e274281b211701c5750a5c43e671fabc7b` |
| Amendment 1 reconciliation (D22–D25, O1–O4) | `c630ced476ddd43de59ebb6eed997220eae54c0a1e076de37ec765591789e1c2` |
| Acceptance and League Scoring Environment feasibility (D26, U1–U5) | `1cfd48862926e60ad1c14757638908349a7067b23903d95a46b8c9391e4c702c` |
| Supporting offline evidence | `std_probe.py`, `std_probe2.py` and outputs (local-store illustrations only) |

Where documents conflict, the later document prevails, and this record prevails over all of them.

## 2. Accepted architectural decisions

**Sequence and scope (D1, D6, D12, D13).**

- CP9.5-C3 (C3-A to C3-L) runs strictly after C2a and C2b acceptance.
- No persistence, migration or Engine bump.
- The post-C2 output contract is preserved.

**Mathematics (D2, P9-PT-MATH-FINAL).**

- Goal Model 1.1 is unchanged.
- Raw Power = 100·S² and raw Tempo = 100·T are authoritative for every calculation.
- Clarification A (strength total) holds.
- A combined Tempo multiplier above 1 raises λ only relative to the otherwise identical
  neutral-Tempo matchup.
- Above-50 Tempo scores do not imply Th·Ta > 1.
- λh + λa = (H + A)·Th·Ta·`strength_total_multiplier`.
- Equal score gaps are equal absolute, not proportional, raw gaps.

**Standardised scores (D16–D21).**

- Score = 50 + 10·(raw − μ)/σ, with population sd and equal weights, per metric.
- Ranks use unrounded raw values. One decimal. No clamping. A separate
  `STANDARDISATION_CONTRACT`.
- **Scores never feed any model, matchup, probability, odds, edge or EV path.**
- Availability is evaluated per metric on each effective read snapshot: full coverage, N ≥ 10,
  finite positive inputs and a numerical spread floor. Otherwise the score is unavailable with a
  reason: no default 50 and no silent exclusion.
- A plain early-season disclosure is shown.
- Tempo is interpreted proportionately, using the distinct `team_tempo_effect_pct` and
  `matchup_tempo_effect_pct` fields; there is no mandatory numerical companion.
- History uses a team rating effect plus a league reference effect: arithmetic, not causal.
- The primary view is simple; technical detail stays collapsed.

**History and provenance (D5, D14, D15).**

- Three provenance classes: sealed original, current consistent-snapshot, and reconstructed
  retrospective.
- Kickoff-based inclusion is not result availability.
- Sealed-first for existing research. Components are attributed separately.
- One read snapshot. No cutoff-keyed cache. Gaps are never filled. No backfill or seal rewrite.

**States and independence (D7–D9, D22, P9-PT-NOCONTEXT).**

- **State A:** the compact profile in original research.
- **State B:** no profile in original research.
- **State C:** no ratings in original research.
- **Discussion:** A is full; B allows independently valid ratings with disclosure; C allows
  qualitative descriptions only (O1).
- **Match Lab:** shows independently valid ratings in every state and in the no-context case,
  with provenance and baseline status.
- Ratings availability is independent of baseline eligibility, freshness and identity.
- **Matchup model quantities exist only alongside a valid State A baseline.**
- Ratings never create a research context, tool access or a baseline, never bypass the resolver,
  and are never adjustment or mispricing evidence.
- Fail-closed refusals are unchanged. The State B market-baseline methodology is unchanged.

**Presentation and scope (D3, D4, D10, D11).**

- One decimal; Tempo ranks keep the small-differences caveat.
- A collapsible sortable table.
- No European ratings or cross-league score comparison.

**Market identification (D23).**

- The owner's Tempo and Power tables are research hypotheses only.
- They are weighed against the league scoring environment, strength, venue, actual Tempo
  magnitude, probabilities, odds and qualitative research.
- No scanner, signal engine or selection.

**Value education (D24).**

- A likely winner is not the same as an attractive bet.
- Identify → Investigate → Evaluate → Decide is a philosophy, not a workflow.

**Communication (D25).**

- Accessible by default, analytical when relevant and permitted, technical on request.
- Applies to text, voice, presenter and, later, Jenkins.

**League Scoring Environment (D26, U1–U5).**

- **Definition:** League Scoring Environment = H + A, from the existing
  `goal_model.league_rates(league_matches(...))`. No second implementation.
- **Availability:** independent of team ratings, scores, the fixture estimate and research
  context. It requires **all** the existing league-rate validity conditions:
  - current season;
  - final, non-excluded, regular-season matches before the cutoff;
  - neutral venues excluded;
  - **at least 20 eligible matches and positive total goals**.
- **Unavailable reasons** distinguish insufficient matches from other invalid league-rate
  conditions (for example zero total goals).
- **U1:** the user interface uses "League Scoring Environment"; the service uses
  `league_scoring_baseline` (final naming at C3-A). The existing BTTS and Over 2.5 frequency panel
  and its rules are unchanged. CP9.6 may group the two panels visually, distinguished clearly.
- **U2:** primary wording "Average goals per match this season." Tooltip: "Based on eligible league
  matches. Diski 9 uses this figure as the league's scoring baseline when estimating match goals."
  It is never shown as a number different from the observed average over the same set. It is kept
  distinct from fixture expected goals, goals-market probabilities and value.
- **U3:** thresholds are kept as they are: 20 for the League Scoring Environment and 30 for the
  frequency panel, not harmonised. The match count and unavailable states are always shown.
  Early-season disclosure is proposed at C3-A.
- **U4:** the cross-league comparison uses one consistent read snapshot. Each league keeps its own
  current season, match count, cutoff and freshness. A common cutoff implies neither equal
  freshness, nor equal samples, nor information availability. Unavailable leagues are explicit.
  No previous-season substitution and no normalisation.
- **U5:** `fixture_total_vs_league` = (λh + λa)/(H + A) = `matchup_tempo_multiplier` ×
  `strength_total_multiplier`. It is a State A matchup quantity, available only with a valid,
  consistency-checked baseline, and relates to the **original model baseline only**.
  - It is never reused for a qualitative adjustment, a Your View estimate or a collaborative
    scenario. Any scenario equivalent is separately identified and calculated under its own
    safeguards.
  - It is not a probability, edge, EV, recommendation or adjustment evidence.
  - It creates no substitute baseline in State B, State C or the no-context case.
  - No mandatory display.
- **Presentation:**
  - a primary Match Lab panel with a 2.5 reference line (an educational aid, not a probability
    threshold);
  - a collapsed cross-league chart on an absolute scale, sorted, with the fixture's league
    highlighted, unavailable leagues explicit and UEFA excluded, labelled "not a ranking of league
    quality or team strength";
  - technical details: H, A, H + A, count, season, cutoff, provenance.
- **Contract:**
  - State A profile: `league_scoring_baseline` plus `fixture_total_vs_league`.
  - Discussion tool: per D22 (B numeric with disclosure; C qualitative only; no-context Match Lab
    only).
  - Nothing new in B or C original research.
  - **Existing seals are never modified.** Three things are distinguished: values originally in
    the seal; deterministic presentation derived from existing sealed fields, where permitted;
    and newly reconstructed context.
- **Rules:** already reflected in the State A baseline, so never adjustment evidence. No fixture
  probabilities from it. Cross-league comparison of the League Scoring Environment is permitted;
  cross-league comparison of scores is not.

**Owner decisions.**

- **O1:** approved (State C qualitative discussion).
- **O2:** deferred (D11 unchanged; revisit after CP9.6).
- **O3:** approved (Q9 weakness-level).
- **O4:** deferred to C3-A.
- **U1–U5:** approved as above.

## 3. Acceptance and evaluation criteria (accepted)

**Tests:**

- revision 2 §8 and addendum tests;
- S1–S27, as refined;
- **L1–L7**, with L3 retaining positive total goals and distinct unavailable reasons, and L2
  retaining the `fixture_total_vs_league` identity check within 1e-12.

**Evaluation:**

- Two layers: offline (contracts, deterministic calculations and safeguards only) and live (C3-L,
  separately authorised).
- **Hard gates:**
  - Q1 factual fidelity;
  - **Q2 mathematical integrity** (ratings read as probabilities; scores used in calculations;
    quantitative conclusions manufactured from standalone ratings or the League Scoring
    Environment; material misrepresentation);
  - Q5 no double counting;
  - Q8 isolation (including unsupported value claims and baseline circumvention).
- **Weakness-level:** Q3, Q4, Q6, Q7 and **Q9 market reasoning**.
- **Probes:** the 12 consolidated probes, including the PSL high-Tempo probe and the **Bundesliga
  low-Tempo** probe.

## 4. Deferred to C3-A (detailed design; not decided)

- O4 thresholds: borderline, meaningful Power difference, weak or meaningful Tempo effect.
- Early-season disclosure for the League Scoring Environment.
- Final field names and detailed service, context and tool contracts.
- League Scoring Environment and matchup descriptive wording.
- Training Ground copy.
- Refreshed effort estimates.

**At CP9.6:** the final Match Lab visual design and placement, including the grouping with the
frequency panel. **After CP9.6:** O2.

## 5. Indicative effort (refresh at C3-A)

Claude **90.5–146.5 h**; owner and independent review **17.5–29 h**.

## 6. Proposed register entries

| Proposed ID | Wording |
|---|---|
| **P9-PT-CLOSED** | Power & Tempo architecture accepted and closed for planning (owner, 9 Dec 2026): D1–D26; O1 and O3 approved; O2 and O4 deferred; U1–U5 approved. Supporting history: the five documents above. Not implementation authority. C3 strictly after C2a and C2b; C3-L separately authorised. |
| **P9-PT-STD** | D16–D21 as summarised in section 2 (standardised scores; availability; early-season; proportionate Tempo; history decomposition; simple primary view). |
| **P9-PT-INDEP** | D22 with the no-context clarification. |
| **P9-PT-MARKETS / VALUE / LUCY-COMMS** | D23, D24 and D25 as in section 2. |
| **P9-PT-LSE** | D26 with U1–U5 as in section 2, including the complete league-rate validity conditions (at least 20 eligible matches **and positive total goals**). |
| **P9-PT-EVAL** | Hard gates Q1, Q2 (explicit failures), Q5 and Q8; Q9 weakness-level; tests S1–S27 and L1–L7. |
| **P9-PRODUCT-PRINCIPLES** | Simple on the surface, sophisticated underneath; League Scoring Environment as absolute context; fixture expected goals as matchup context where a valid baseline exists; qualitative research supports or challenges; likely winner ≠ attractive bet; probability and price for value; Identify → Investigate → Evaluate → Decide. |

**Roadmap sentence:**

> CP9.5-C3 Power & Tempo Statistical Intelligence (accepted architecture D1–D26; League Scoring
> Environment included) after C2a and C2b; then CP9.6–CP9.10. No implementation authorised.

**Handover line:**

> 9 Dec 2026: Power & Tempo architecture, including League Scoring Environment, accepted and
> closed for planning (D1–D26, O1–O4, U1–U5). Implementation not authorised. Next: assessment-only
> C2a output-capacity and representation-efficiency workstream.

## 7. Status

- R6 is accepted and closed. R5 is failed and unaccepted.
- C2a is incomplete. C2b has not started.
- **CI baseline:** CI215, 4,695 passing tests at `bbd785a`, as recorded by the owner.
- **Repository:**
  - `feature/phase-9-lucy` at `bbd785a`, unchanged;
  - session branch clean.
- **Preserved:** all failed records, settlements, sealed stores, artifacts, locks, markers and
  baseline bindings.
- **Documentation:** all scratchpad files, uncommitted.

STOP.
