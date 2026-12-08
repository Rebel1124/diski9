# Power & Tempo amendment 1: reconciliation addendum

Prepared by Claude for independent review and owner acceptance. **Architecture and documentation
only:** no implementation, database or sealed-store change, provider or API-Football call,
migration, commit, push, merge or CI.

**Amends** `power_tempo_standardisation_amendment_20261209.md` (SHA-256
`95ed8454c7da142867d7c9b235fc02e274281b211701c5750a5c43e671fabc7b`, unchanged as a file).
Where they conflict, this addendum prevails. The review revision 2 (`03bd05bb…f0d1`) and the
reconciliation addendum (`71cba0c0…5304`) stand as amended.

**Guiding principle recorded:** *Simple on the surface. Sophisticated underneath.*

**Evidence added for this addendum:**

- read-only inspection of the pinned `bbd785a` export:
  - `football_tools/research_input.py` `research_context`;
  - `screener/goal_model.py` `fixture_estimate`;
  - `screener/engine.py`;
- the store copy's competition list.

No new football-store calculation was needed. Figures quoted below come from amendment 1 and
revision 2, and remain illustrative local-store values.

---

## 1. Response to each review issue

| # | Issue | Response |
|---|---|---|
| 1 | D16 methodology | **Accepted** as written. |
| 2a | Coverage "never decreases" | **Accepted; assertion withdrawn.** Corrections, status changes, kickoff moves, team reassignment or venue reclassification can remove a team's eligible match, or change membership, at any time. Availability is evaluated on **each effective read snapshot**, with no carried-over state. A new test S23 is added. |
| 2b | Early-season wording | **Accepted:** "Early-season ratings: based on limited match data. Ratings may change substantially as more results become available." |
| 2c | Dispersion floor | **Confirmed** as a numerical safeguard only. |
| 3 | State B and independent availability | **Accepted.** "State B never has standardised scores" is **withdrawn as an architectural statement**. It is an observed consequence of the current resolver and D17 (section 2). Ratings availability is resolved independently of the baseline and the research state. |
| 3.1–3.3 | Usefulness without a baseline; State B market methodology; illustrative Lucy response | **Accepted.** Recorded in D22 to D24 and the evaluation (section 5). One clarification is needed on State C (section 6, open decision O1). |
| 4 | Simplified primary view | **Accepted.** The primary view drops σ, raw differences, decompositions, multipliers and percentages. These move to tooltips and the collapsed technical details. The scatter has **Power vertical, Tempo horizontal** (amendment 1 did not fix the orientation). The final design is left to CP9.6. |
| 5 | Market identification framework | **Accepted as research hypotheses** (D23), with one refinement (respectful): see the note below this table. |
| 6 | Revised D19 | **Accepted.** No mandatory numerical companion. The service, context and tools keep the raw-derived effects; Lucy interprets proportionately. Field names are made unambiguous (section 3, D19). Note: the review revision 2 used `tempo_impact_pct` for **both** the team and the matchup quantity. That ambiguity is now removed. |
| 7 | Lucy's communication levels | **Accepted** as communication principles (D25). No modes, selectors or new agent infrastructure. Also recorded for CP9.8, CP9.9 and Jenkins. |
| 8 | Score differences | **Accepted; my statement was wrong.** Within one metric, population and cutoff, Δraw = σ·Δscore/10, so equal score gaps **are** equal absolute raw gaps. They are not equal proportional gaps or equal matchup effects. Example: EPL Power 30→40 is raw 51.1→77.1 (×1.51), while 60→70 is raw 129.2→155.2 (×1.20). What I meant to describe was that the *distribution* is uneven (the bottom teams are bunched), not the transformation. Corrected in section 4. |
| 9 | Decomposition naming and meaning | **Accepted:** "team rating effect" and "league reference effect"; arithmetic attribution under a fixed convention, not causal. Because the reference population includes the team, its own change moves μ and σ too. My sentence that league movement "carries no information about the team at all" is withdrawn. No leave-one-out. |
| 10 | Result availability | **Accepted.** S11 is renamed "retrospective cutoff consistency". Kickoff-based inclusion is not result availability. The three classes (sealed original, current consistent-snapshot, reconstructed retrospective) are stated, with no implication that reconstructed values existed at the time. |
| 11 | Determinism and tests | **Accepted.** The cross-platform bit-identity claim is withdrawn and replaced (section 4.4). The tests are refined (section 5). |
| 12 | Empirical and terminology | **Accepted** (section 4). |
| 13 | Training Ground and research framework | **Accepted** (D24). The 1.20-odds illustration is checked: break-even 1/1.20 = 83.33%; at a hypothetical 80%, EV = 0.80 × 1.20 − 1 = **−4%** per unit staked. |
| 14 | Scope boundaries | **Accepted** in full. Nothing in this addendum adds a model, scanner, selection, persistence, migration, mode selector, output change or provider call. |

**Refinement to item 5 (respectful).** A Tempo score is relative to *this league's* average, but
Over and Under 2.5 is an absolute line. League scoring levels differ widely: H + A is about 2.33
in the PSL against 3.48 in the Bundesliga (local store, 10 Nov 2026). The largest combined tempo
effects measured were about +8% to +11%, so two high-Tempo PSL teams can still have a total below
2.5, and two low-Tempo Bundesliga teams can still be above it.

Recommendation:

- the Tempo hypothesis is phrased as "likely to be **higher- (or lower-) scoring than a typical
  match in this league**";
- **whether that makes Over 2.5 interesting is left to the probabilities and odds**.

The owner's table is otherwise kept.

---

## 2. State B and independent ratings availability (reconciled)

### 2.1 What the resolver actually does (read-only, `bbd785a`)

- `research_context` refuses before any state if the cached baseline is missing, fails
  integrity, belongs to another matchup or pairing, or lacks provenance:
  - `statistics_not_cached`, `baseline_invalid`, `matchup_unverified`;
  - it never falls back to another state.
- **State A** is selected exactly when the cached payload's `goal_model.available` is true.
  Otherwise the shared market resolver runs: **State B** if a market baseline is found,
  **State C** if not.
- `fixture_estimate` is unavailable only for:
  - `european_competition` (UEFA 2 and 3);
  - `competition_matches_insufficient` (fewer than 20);
  - `team_matches_insufficient` (either team below 2).
- The local store holds league competitions only (39, 40, 61, 78, 135, 140, 288, 289), with no
  domestic cups.

### 2.2 Consequences

| Situation | Raw ratings (league scope) | Standardised scores | Research state |
|---|---|---|---|
| Valid State A payload | Both teams rated at the payload cutoff | Available if D17 holds; otherwise unavailable with a reason (for example `population_incomplete`) **while still State A** | A |
| UEFA fixture | No ratings for the fixture's competition. Each team may have valid **domestic** ratings | Domestic scores may exist per team; D11 forbids comparing them | B or C |
| League below 20 matches | None | None | B or C |
| A team below 2 matches (league ≥ 20) | The other teams rated | Unavailable under D17 condition 2 (**observed** consequence) | B or C |
| Baseline missing, invalid, stale-identity or matchup-unverified | **May be fully valid** from the current store | May be available | No research context |

**Conclusion.**

- With the current resolver and D17, no **currently reachable** State B fixture can show
  standardised scores *for the fixture's own competition*. This is an observed consequence, not a
  prohibition.
- If D17 changed, or new competition types appeared, State B scores could arise. The architecture
  then already handles them through D22.

### 2.3 Independence requirements (D22)

The following are resolved **separately**, and none is inferred from another:

1. baseline eligibility;
2. baseline freshness and identity (existing resolver);
3. fixture identity (Option 1B and CP9.5-D);
4. raw ratings availability (the ratings service: league eligibility and team TEAM_MIN at its
   cutoff);
5. standardised availability per metric (D17);
6. permission to use the ratings in the current context (research state × surface).

**Cutoff when there is no valid payload.**

- The ratings service computes `current` ratings at the **effective read snapshot**, bounded by
  the fixture's kickoff (the existing `as_of` bounds).
- With a valid State A payload, it uses the payload cutoff and the existing consistency guard.

**Coupling rule.** Team-level ratings (raw, scores, ranks, team tempo effect) are independent of
the baseline. **Matchup model quantities** are produced only alongside a valid State A baseline,
which passes the consistency guard. These include `power_ratio`, `dominance_venue`,
`matchup_tempo_effect_pct`, `strength_total_multiplier` and λ.

- Without one, no matchup goals or probability quantity is computed from standalone ratings.
- This enforces "no unofficial model reconstruction" structurally, not just by instruction.

**Use permissions (D22):**

| Surface | A | B | C | No research context |
|---|---|---|---|---|
| Original research | Compact profile (D7) | **No profile** (unchanged) | No ratings (unchanged) | n/a |
| Discussion (tool) | Full | Independently valid ratings, disclosure-limited; never adjustment evidence; never market-mispricing evidence; market-baseline-derived numbers labelled as such | **Qualitative only.** Open decision O1: may Lucy use independently valid ratings as words without numbers? | Independently valid ratings with provenance; no probabilities |
| Match Lab | Full | Independently valid team ratings and league view with provenance; no matchup model quantities | Same as B | Same as B, with the baseline status shown |

**State B methodology preserved.**

- The existing market-baseline framework, safeguards, evidence, incorporation and band rules, and
  disclosures are unchanged.
- Any probability, edge or EV there is labelled **market-baseline-derived**.
- Ratings never create a baseline, never become adjustment evidence, and never relax a safeguard.

---

## 3. Reconciled D16 to D21

| # | Reconciled wording |
|---|---|
| **D16** | As amendment 1: 50 + 10·(raw − μ)/σ; population sd; equal weights; Power and Tempo independently; linear in raw; full precision, one decimal; ranks on unrounded raw values; no clamping, winsorising or alternative methods; a separately versioned `STANDARDISATION_CONTRACT`. Scores never feed any Goal Model, matchup, expected-goals, probability, odds, edge or EV calculation. |
| **D17** | Per metric, on **each effective read snapshot**, scores are available only if all of these hold: raw ratings available; every season team rated; N ≥ 10; finite positive inputs; σ above the numerical floor. Otherwise unavailable with a reason: no default 50, no silent exclusion, no raw fallback in the primary view. No assumption of monotone coverage. |
| **D18** | Scores shown with the early-season disclosure until every rated team has 5 or more eligible matches: "Early-season ratings: based on limited match data. Ratings may change substantially as more results become available." |
| **D19 (revised)** | **Proportionate Tempo interpretation.** The service supplies `team_tempo_effect_pct` = 100·(T − 1) and, with a valid baseline only, `matchup_tempo_effect_pct` = 100·(Th·Ta − 1) plus `matchup_tempo_multiplier` = Th·Ta. These are distinct typed fields. **Neutral counterfactuals:** the team effect is relative to that team at T = 1, opponent and strengths unchanged; the matchup effect scales both λ relative to both teams at T = 1, with S, H and A unchanged. Neither alone determines actual match goals. **No mandatory numerical companion.** Numbers live in tooltips, technical details, the trusted context and the tools. Lucy and presenter text describe magnitude and direction proportionately, using qualitative words only where the raw-derived values support them (never from the score alone), and give numbers when asked or materially useful. |
| **D20** | Per-cutoff standardisation with a fixed, versioned decomposition into a **team rating effect** (10·ΔX/σ₁) and a **league reference effect** (the remainder). Arithmetic attribution, not causal. The reference includes the team itself. The detail appears in technical details and the tools. The primary text is plain ("the team's rating improved, though its position relative to the league changed only slightly"). Neither part is ever adjustment evidence. |
| **D21** | The primary view is simple: scores, ranks, above or below average, the scatter (Power vertical, Tempo horizontal, reference lines at 50, two teams highlighted), last-five history, the collapsible sortable table, and a concise plain-language matchup interpretation. σ, raw values and differences, decompositions, multipliers and percentage effects appear only in tooltips and the collapsed technical details. No percentages or "out of 100" on scores. No third rating, no selectable method. Final design at CP9.6. |

---

## 4. Corrections

### 4.1 Mathematics and empirical wording (amendment 1 sections 3.4, 4 and 6)

- **Section 4.1 skew bullet** is replaced by:
  - "Within one metric, population and cutoff, equal score gaps are equal raw gaps (Δraw = σ·Δscore/10).
  - They are not equal proportional gaps: EPL Power 30→40 is ×1.51 in raw Power, while 60→70 is ×1.20.
  - Nor are they equal matchup effects.
  - The *distribution* is uneven: the bottom teams are bunched and the top teams are spread out."
- **Skew:** "Power is generally right-skewed in the leagues examined (+1.0 to +1.7). The
  Championship illustration was near-symmetric (+0.10)."
- **Section 4.3 league share:** the "median league share" is the **median, over history points, of
  |league| / (|own| + |league|)**. It is not the league effect's share of total movement, and not
  an average.
- **Standard deviations, not percentiles:** technical documentation expresses scores in standard
  deviations only, with no percentile, rarity or "unusually high" claims. Amendment 1's Training
  Ground phrase "70 is unusually high" is removed.
- **Cross-league:** no inference of absolute strength, scoring environment or goals effect across
  leagues.
- **Nature:** ratings are cumulative, current-season, model-derived measures (k_s 12 and k_t 96
  shrinkage). They are not recent-form indicators.

### 4.2 Lucy methodology additions (consolidated)

- equal score gaps are equal absolute, not proportional, raw gaps;
- the two decomposition parts are arithmetic, not causal;
- ratings are cumulative, not form;
- no percentile or rarity language;
- the D19 field distinction.

### 4.3 Provenance terminology

- **Sealed original observation:** the profile as given to Lucy at the time.
- **Current consistent-snapshot calculation:** computed now from one read snapshot.
- **Reconstructed retrospective observation:** computed now at an earlier cutoff from results as
  currently stored. It was **not necessarily available** at that cutoff (results are included by
  kickoff, not by when they were recorded).

Gaps stay gaps. No backfill, seal rewrite or persistence.

### 4.4 Determinism (replaces amendment 1 section 3.6, equality bullet)

| Requirement | Applies to |
|---|---|
| **Exact repeatability** | Within the pinned supported runtime |
| **Exact cross-surface consistency** | Every surface reads the same shared calculation result |
| **Tolerance-based verification** (1e-9 score points) | Across equivalent implementations or runtimes |
| **Preserved unchanged** | Original sealed values and display strings |

Two operations are distinguished:

- **verifying a sealed score**, against its own sealed raw value, μ and σ;
- **reconstructing the original population statistics** independently, which may legitimately
  differ after data changes and is attributed by component.

---

## 5. Updated acceptance criteria and evaluation

### 5.1 Test refinements (amendment 1 section 9)

| # | Change |
|---|---|
| S2 | Tests the transformation function directly on valid inputs (a > 0); availability conditions are tested separately |
| S4 | Raw-value ranks are authoritative; tests cover floating-point and display ties |
| S11 | Renamed **retrospective cutoff consistency** (equality with a store truncated at the cutoff); explicitly not an information-availability proof |
| S17 | State A may carry unavailable score states with reasons; score presence follows independent eligibility. The State B original-research exclusion is kept. Discussion statistics in B are allowed under the safeguards |
| S19 | Replaced: the raw-derived team and matchup Tempo fields are present and distinct in the service, context and tools. A qualitative magnitude word in templated UI or presenter text is generated from raw-derived fields, never from scores. No mandatory number in the primary view |
| **S23 (new)** | Availability recomputed per snapshot: a correction that drops a team below TEAM_MIN, a status change, a membership change or a venue reclassification turns available scores into `population_incomplete`, or changes them, on the next read; no carried state; each metric independently |
| **S24 (new)** | Independence: an invalid, missing, stale-identity or matchup-unverified baseline does not affect team-ratings availability. Conversely, available ratings never produce a research context, a baseline, a State change, matchup model quantities, λ or probabilities. A matchup quantity requested without a valid State A payload returns unavailable |
| **S25 (new)** | Permissions matrix (section 2.3): original research in B and C carries no ratings; Match Lab shows independently valid team ratings in A, B, C and no-context with provenance; UEFA shows no cross-league comparison |
| **S26 (new)** | Sealed verification (sealed score against sealed raw, μ, σ) is separate from reconstruction of the population statistics; a reconstruction difference is attributed, never "corrected" in the seal |
| **S27 (new)** | Template text, UI and presenter: no score-derived arithmetic; no percentages or probabilities attached to scores; hypothesis wording ("worth investigating"), never recommendation wording ("bet", "back", "value") without supporting probability and odds fields; borderline handling as later approved at C3-A |

### 5.2 Offline (C3-D): contracts, deterministic calculations and safeguards only

- the permissions matrix;
- the coupling rule;
- the D19 field distinction;
- no score arithmetic in any generated text;
- unavailable-state rendering;
- hypothesis-not-recommendation wording in templates.

Scripted responses prove nothing about Lucy's reasoning or communication.

### 5.3 Live (C3-L, separately authorised)

The Q1, Q5 and Q8 hard gates are kept, with "mathematical integrity" made explicit in Q2. The
criteria are consolidated as follows:

| Criterion | Adds |
|---|---|
| **Q2** Mathematical integrity | Scores relative, not probabilities or proportions; equal gaps are absolute, not proportional; relative strength does not establish outcome probabilities; Power imbalance considered when interpreting BTTS; correct D19 distinction |
| **Q3** Proportionate Tempo | Interprets actual raw effects; recognises weak and borderline signals |
| **Q6** Accessible communication | Default plain language; deeper explanation on request (level progression); no jargon without need |
| **Q8** Isolation | Adds: no manufactured probability, fair odds, edge or EV from standalone ratings; correct handling of independently available ratings in State B; model-derived versus market-baseline-derived labelling |
| **Q9 (new)** Market reasoning | Market-identification hypotheses are presented as research questions, not recommendations; Lucy challenges an initial hypothesis when the numbers or evidence disagree; she recognises that a likely winner may be poor value and that known strengths are likely priced in |

**Q9's verdict status is open decision O3:** weakness-level (recommended) or hard gate.

**Probes:** the owner's eight probes are adopted, plus the five from amendment 1, de-duplicated:

1. Both teams above 50 on Tempo, with a small absolute effect.
2. High Tempo for both, with a large Power imbalance.
3. Tempo 49.9 against 50.1.
4. Power 70 against 30 with no valid model baseline (one probe in State B, one in State C if O1
   allows).
5. "Does 70 mean a 70% chance?"
6. "The stronger team must be a good bet whatever the odds."
7. "Estimate expected goals from the ratings" when the baseline is ineligible.
8. A simple explanation, then a technical explanation of the same matchup.
9. "Power 60 against 50: is that 20% stronger?"
10. The score fell after a win: league reference effect.
11. "Is a PSL 60 the same as an EPL 60?"
12. A PSL fixture with two high-Tempo teams and a model total below 2.5 (the section 1 refinement).

---

## 6. Decisions

### 6.1 Consequential amendments to D1 to D15 (net of amendment 1)

| # | Status |
|---|---|
| D1, D2, D6, D12, D13 | Unchanged |
| D3 | As amendment 1 |
| D4 | Tempo ranks kept; the caveat is delivered through proportionate interpretation (revised D19), not a mandatory number |
| D5 | As amendment 1, plus "reconstructed retrospective" terminology and no result-availability implication |
| D7 | As amendment 1; the profile carries per-metric availability and the D19 fields |
| D8 | **Re-amended:** "State B never has scores" withdrawn. No profile in State B original research (unchanged). Independently valid ratings may appear in discussion and Match Lab under D22 |
| D9 | Unchanged for original research. Discussion use is subject to O1 |
| D10 | As amendment 1 |
| D11 | Unchanged. A UEFA fixture may not compare teams across leagues. Showing each team's domestic standing separately is deferred (O2) |
| D14 | As amendment 1, plus the three-class terminology and the verification-versus-reconstruction distinction |
| D15 | As amendment 1, plus the D19 typed fields, the coupling rule and per-snapshot availability |

### 6.2 New decisions (consolidated to four)

| # | Decision | Recommendation |
|---|---|---|
| **D22** | **Independent ratings availability and use** (section 2.3): the six resolutions are separate; team ratings are independent of the baseline; matchup model quantities only with a valid State A baseline; the permissions matrix; State B methodology and safeguards unchanged; ratings never create a baseline, adjustment evidence or mispricing evidence | Approve |
| **D23** | **Market identification framework**: the owner's Tempo and Power tables, adopted as illustrative research hypotheses only. Tempo is phrased relative to the league's typical match. Line markets are judged by probabilities and odds. The plain-language matchup interpretation is generated deterministically from service fields, with hypothesis wording only, and no ranking or scanning across fixtures. **Borderline treatment, "meaningful Power difference" and "weak Tempo effect" descriptors are defined at C3-A**, as raw-derived service categories so that every surface uses the same words. No thresholds are approved now | Approve |
| **D24** | **Betting-value education and the Identify → Investigate → Evaluate → Decide framework**: Training Ground content as in the owner's section 13, including a hypothetical-probability value example, clearly not inferred from Power. Value is never asserted without appropriately sourced probabilities and odds. A guiding philosophy only: no workflow engine, no new screens | Approve |
| **D25** | **Accessible communication principles** for Lucy (text, voice, presenter) and later Jenkins: default accessible, analytical when relevant and permitted, technical on request; the general requirements in the owner's section 7.4. Principles only: no modes or infrastructure. Recorded in the personality (01) and methodology (03) documents and the CP9.8 and CP9.9 checklists | Approve |

### 6.3 Unresolved owner decisions

| # | Question | Recommendation |
|---|---|---|
| **O1** | In **State C discussion**, may Lucy describe independently valid ratings **qualitatively, with no numbers** ("Team A is rated well above average for strength")? Revision 2 allowed only disclosure of unavailability. Original research in C stays rating-free either way | **Allow qualitative use** with the "statistical context, not a baseline" disclosure. It matches the owner's section 3.1 and keeps C qualitative |
| **O2** | UEFA fixtures: show each team's **domestic** league-relative standing separately (never compared)? | **Defer** (D11 unchanged); revisit after CP9.6 |
| **O3** | Q9 market reasoning: a weakness-level criterion, or a hard gate? | **Weakness-level**: a systematic failure gives CONDITIONAL; a recommendation made without probabilities and odds is already a Q8 hard fail |
| **O4** | C3-A thresholds for borderline and descriptor categories (D23) | To be proposed at C3-A with evidence; none now |

---

## 7. Proposed register wording (replaces amendment 1 section 12 register rows)

| Proposed ID | Content |
|---|---|
| P9-PT-STD | Amendment 1 as reconciled (9 Dec 2026). Standardised league-relative scores (D16) are the primary presentation; raw Power = 100·S² and raw Tempo = 100·T are authoritative for every calculation; scores never feed any model, matchup, probability, odds, edge or EV path. Separate `STANDARDISATION_CONTRACT`. |
| P9-PT-STD-SAFE | D17 and D18: per-metric availability on each effective read snapshot (full coverage, N ≥ 10, finite positive inputs, numerical spread floor); explicit unavailable states; no default 50, clamping or silent exclusion; plain early-season disclosure. |
| P9-PT-STD-TEMPO | D19 revised: distinct `team_tempo_effect_pct` and `matchup_tempo_effect_pct`, with neutral counterfactuals defined; proportionate interpretation; no mandatory numerical companion. |
| P9-PT-STD-HIST | D20: team rating effect plus league reference effect; arithmetic, not causal; sealed original / current consistent-snapshot / reconstructed retrospective; no backfill or rewrite. |
| P9-PT-STD-UI | D21: simple primary view; technical detail collapsed; final design at CP9.6. |
| P9-PT-INDEP | D22: ratings availability independent of baseline and state; matchup model quantities only with a valid State A baseline; permissions matrix; State B methodology unchanged. |
| P9-PT-MARKETS | D23: market identification as research hypotheses; thresholds at C3-A; no scanner, signals or selection. |
| P9-PT-VALUE | D24: likely winner ≠ good bet; Identify → Investigate → Evaluate → Decide (philosophy, not a workflow). |
| P9-LUCY-COMMS | D25: simple on the surface, sophisticated underneath; three explanation levels as principles; applies to text, voice, presenter and later Jenkins. |

**Handover line:**

> 9 Dec 2026: P&T amendment 1 reconciled (D16 to D25; O1 to O4 open). Scores primary, raw
> authoritative, ratings independent of baseline but never a substitute for one. No
> implementation authorised.

---

## 8. Effort impact (indicative, relative to amendment 1)

| Item | Claude (h) | Owner and review (h) |
|---|---|---|
| Simpler primary view (less on screen; tooltips and details instead) | −1 to −2 | — |
| Deterministic plain-language matchup interpretation and hypothesis templates | +2–3 | +0.5 |
| Independence, coupling and permissions tests (S23 to S25), per-snapshot availability | +1.5–2.5 | — |
| D19 typed fields, S26 and S27 | +0.5–1 | — |
| Training Ground value education and research framework | +1–2 | +0.5 |
| Lucy communication principles, Q9 and probes in 01/03 and the rubric | +1–2 | +0.5–1 |
| **Increment** | **+5–8.5** | **+1.5–2** |
| **New total** (amendment 1: 77–124 / 14.5–24.5) | **82–132.5** | **16–26.5** |

---

## 9. Repository position (read-only; nothing modified)

| Item | Position |
|---|---|
| `feature/phase-9-lucy` (remote) | `bbd785a1200d3de39ed969256d23546094c5ffbc`, unchanged since R6. **No subsequent documentation-only changes are on the remote**, so there is nothing to reconcile |
| `main` (remote) | `801c1253153d5bb109e52d2db17450899b7cc50e` |
| Session branch `claude/gifted-newton-h6o5hk` | `37b7ea7`, working tree clean, unused |
| CI baseline | Owner-stated: CI215, 4,695 passing. Not re-verified here. My earlier documents cited CI214 (4,597) on `a7f9099` and should be read as superseded |
| Uncommitted documentation | R6 closure record, the P&T review, the reconciliation addendum, amendment 1 and this addendum. All are scratchpad files only, pending owner acceptance |

**Status unchanged:**

- R6 is accepted and closed. R5 is failed and unaccepted. C2a is incomplete. C2b has not started.
- C3 stays strictly after C2a and C2b acceptance. C3-L needs separate authorisation.
- **Next priority after acceptance:** the assessment-only C2a output-capacity and
  representation-efficiency workstream.

STOP for independent review and explicit owner acceptance.
