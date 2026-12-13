# CP9.7 Stage 2b: the State B rule in the Match Lab (CP9.7-A)

*13 Dec 2026. Local implementation and targeted offline validation. Authorised by P9-CP97-2B-AUTH; status P9-CP97-2B-IMPL; owner-approved presentation refinements P9-CP97-2B-REFINE (section 7). **Formally accepted by the owner (P9-CP97-2B-ACCEPT, section 8).***

Authorities: P9-D4, P9-D4-R1, P9-CP91A-ACCEPT (3), P9-CP94B-PLAN-ACCEPT (D-B1, D-B8), design §9.1–9.4 and §12.1, Stage 1 report D.6 and the addendum, P8-EURO.

## 1. What changed

| Item | Where | Notes |
|---|---|---|
| Shared scenario helper | `football_tools/analytics.py` `scenario_probabilities` | One definition of "unadjusted" and of the probabilities. `analytics.scenario` (Lucy) now uses it and asserts that it agrees with `calculation.preview`. |
| Fair odds | `football_tools/analytics.py` `fair_odds`, `_value_cells` | 1 / probability, shown to 2 dp, none at 0 or when missing: the existing convention of `scenario._markets` and C2a. Delivers D-B8 for Lucy as well. |
| State B Decide | `app/lab.py` `state_b_scenario`, `state_b_basis`, `state_b_rows`, `state_b_decide`, `state_b_help` (`state_b_attribution` was removed by the refinement, section 7) | `lab_outputs` routes State B here; State A still uses `decide_view` unchanged. |
| Notes | `app/lab.py` | New `STATE_B_VALUE_NOTE` (the design §9.1 text), `STATE_B_UNADJUSTED_NOTE` and, after the refinement, `PRESERVED_VIEW_NOTE`. `NO_EDGE_NOTE` is reworded to "no Diski 9 Model Edge or Model EV …", which remains true in State B. |
| Glossary | `app/education.py` | `market_implied`, `probability_difference` |
| Training Ground | `app/challenge/training.py` | One short paragraph in topic 10's "more" section |
| Portfolio label | `challenge/analysis.py` `PERSONAL_SOURCE_NOTE`, used in `app/challenge/pages.py` | One sentence next to the existing Your View source summary. Tier labels, hierarchy and mathematics unchanged. |
| European | No code | European State B uses the same path. P8-EURO amended by P8-EURO-D4. |

**No second calculation engine.** The Match Lab does not reimplement anything:
- it builds Lucy's scenario dictionary from its own breakdown (rounding to 0.01, manual Section D, 0–10 clipping) with the shared helper;
- it then calls Lucy's `market_rows("B", …)`;
- probabilities come from `goal_model.markets`, and differences, EV and display from `odds.value`.

A parity test shows the rows are identical, cell by cell at full precision, to Lucy's own path (`calculation.preview` → `analytics.scenario` → `market_rows`) for the same baseline, adjustments and odds.

## 2. The contract as implemented

- **Unadjusted** means the final estimated goals equal the rounded starting goals for both teams, after the Match Lab's existing rounding and clipping. All-zero, offsetting, rounded-away and clipped-away changes therefore show no difference, EV or fair odds, so the fit residual alone never unlocks values.
- **Your View Probability Difference** = Your View probability − the actual margin-adjusted market probability, in pp.
- **Your View Estimated EV** = Your View probability × the consensus reference odds − 1. It is never calculated at fair odds and is withheld where there is no valid price.
- **Split by subtraction** follows Lucy's existing treatment of the starting-point rounding, so three subtraction parts are shown:
  - fit residual (fitted starting probability − market), labelled "Start" (starting point vs market) when the displayed prices are not exactly the fit's inputs, for example a historical starting point;
  - rounding of the starting goals;
  - your adjustments (Your View − the probability of the rounded starting goals).

  These reconcile with the total at full precision. After the owner-approved refinement (section 7) the split is not shown on the Match Lab card; it stays in the analytics (`market_rows`), in Lucy's tools and in the tests.
- **Fit quality:** the existing `FIT_NOTE` (good or approximate) is shown beside the market-implied estimated goals in Identify. After the final refinement (section 8) it is no longer repeated on the value card.
- **No model column** and no Model Edge or Model EV. Only the note saying there are none refers to them.
- **Context:** the odds view is the one the Match Lab already uses for the context, either latest odds or the frozen edition's odds. The fitted probabilities and stamp come from the context's starting point. Nothing mixes contexts, and the stored identity is untouched.
- **Preserved (kept) view:** superseded by the owner decision in section 7: the saved view is compared with the current market of its context, with a short disclosure, and no split is invented for it.

## 3. Mathematical evidence

**Worked example** (design §9.1, its own inputs: market 46.7%, odds 2.05, Your View 53.8%):

| Measure | Value |
|---|---|
| Difference | `edge_pp(0.538, 0.467)` = +7.1 pp |
| EV | `expected_value(0.538, 2.05)` = 0.1029, displayed +10.3% (the existing `ev_text` one-decimal convention; +10.29% at full precision) |
| Fair odds | 1.86 |

**Fixture example** (Phase 8 State B fixture, live context, good fit, Squad & Availability home +0.20):

| Item | Value |
|---|---|
| Starting goals | fitted 1.5488–1.1507, rounded 1.55–1.15 |
| Final goals | 1.75–1.15 |
| Home: Your View | 51.42% |
| Home: market | 46.50% |
| Home: difference | +4.926 pp |
| Home: EV at 2.05 | +5.4% |
| Home: fair odds | 1.94 |
| Split (pp) | fit 0.0008 + rounding 0.0468 + yours 4.8789 = total 4.9264 |
| Attribution basis | fit residual: the displayed consensus is exactly the fit's inputs |

## 4. Deliberate changes to existing tests

| File | Previous expectation | New expectation | Authority |
|---|---|---|---|
| `test_phase8_cp2b1.py::test_state_b_live_starting_point_and_no_edge` | State B: never a difference or EV ("no edge" only) | Unadjusted: the unadjusted note and no EV. Adjusted: the value note and Your EV, with no model column. | P9-D4, P9-D4-R1 |
| `test_phase8_cp2b1.py` browser journey | Comment: no edge or EV | Comment clarified: unadjusted at that point. Assertion unchanged. | P9-D4-R1 |
| `test_phase8_cp2b2.py` (two European and historical State B tests) | "No edge or EV from market-implied values" | Unadjusted: no value and the unadjusted note shown. The adjusted European value check is in `test_cp97_stage2b`. | P9-D4, P8-EURO-D4 |
| `test_phase8_cp4a.py::_assert_state_b` | "Never an edge or EV" | Unadjusted: no value and the unadjusted note shown | P9-D4-R1 |
| `test_a3_guidance.py::test_glossary_holds_the_approved_definitions` | The glossary keys are exactly the five approved entries | The five approved entries plus `market_implied` and `probability_difference`. The approved wording of the five stays pinned word for word. | P9-D4 terminology (§9.3), Stage 2b authorisation §19 |

No other assertion was weakened or removed.

## 5. Validation

See the Stage 2b implementation report for the executed counts. Summary:
- new `tests/test_cp97_stage2b.py` (18 tests);
- the three Phase 8 files;
- the affected suites (every test file importing the Match Lab, analytics, education, Training Ground, challenge pages or analysis, plus the CP9.7 files and two browser files);
- browser screenshots at 390, 768 and 1280 px, with no page errors and no horizontal overflow, for:
  - adjusted State B;
  - unadjusted State B;
  - adjusted European State B;
  - State A regression;
  - the Training Ground topic.

Not run:
- integrated CI (not authorised);
- the full offline suite (CI-efficiency strategy);
- PostgreSQL suites (no persistence change).

## 6. Limitations and owner items

- **Preserved view:** decided by the owner (section 7).
- **EV display:** the worked example's +10.29% displays as +10.3%, the existing convention, which was kept rather than changed.
- **Practical limit of State B:** fits move with prices (P9-CP97-STATEB-OBS), so a saved State B view often becomes preserved.
- **Outstanding coverage:**
  - Workstream A local regression after Stage 2d;
  - the Stage 4 integrated CI;
  - the Stage 2a live behavioural items, unchanged.

## 7. Owner-approved presentation refinements (P9-CP97-2B-REFINE)

The owner reviewed the implementation and screenshots and approved the analytics, then asked for a simpler card. These are presentation changes only; the methodology, the calculations and their tests are unchanged.

| Refinement | Implementation |
|---|---|
| Positive EV in the verdict sentence uses the table's green | `state_b_decide` no longer gives the verdict's `<strong>` an outcome identity class (`out-home` etc., blue for Home). It takes the existing `.val-pos-text strong` rule, `#56d364`, the same value as `.val-pos` in the table. No new colour. |
| Your View probabilities in the ordinary foreground | One scoped rule, `.decide-table.sb-value td.strong { color: var(--text); }`, after the existing `.decide-table td.strong` (accent) rule. Weight (650), alignment and formatting unchanged. Only the State B table carries `sb-value`, so State A's Decide table, links and every other component are untouched. |
| Colour carries meaning | Yours, Market and Fair odds: foreground. Difference and EV: the existing `val-pos` / `val-neg` / `val-zero` classes. Supporting text: muted. Links: teal. |
| "How the difference splits" removed | The `html.Details` section, its table, paragraph and control are gone (`state_b_attribution`, `_pp_cell`, `ATTRIBUTION_NOTE_TEXT`, `PRESERVED_ATTRIBUTION_NOTE` removed). Nothing replaces it. |
| Split kept underneath | `state_b_rows` still returns Lucy's `market_rows` output with `attribution_pp` (fit residual or starting point vs market, rounding, your adjustments, total), reconciling at full precision; the parity and reconciliation tests are unchanged. |
| "may differ" | The fitted-comparison note now says the two rows *may* differ. |
| Training Ground | Topic 10: "The gap is your **probability difference** …, measured in percentage points (pp)"; the example table header is "Difference (pp)"; "A positive probability difference does not automatically beat the margin." The examples and results are unchanged; Model Edge terminology elsewhere (methodology page, Decide for State A, the "edge and EV" link) is kept. |

**Preserved view (owner decision).** A saved Your View from an earlier starting point of the same fixture and matchup (Phase 8 R3) keeps its saved estimated goals: `stored_adjustment` re-expresses it against the new baseline only so that its final goals are exactly the saved ones, and the stored state is never rewritten. The card compares those saved probabilities with the margin-adjusted market probabilities and reference odds of the context as shown now, and adds `PRESERVED_VIEW_NOTE`: "Your saved view is based on an earlier starting point. The comparison uses the current market probabilities and odds." The note appears only for a preserved view, never for an active one.

Safeguards kept:
- an incompatible view (another fixture, matchup or unverifiable stamp) is never applied or re-expressed (P8-IDENT);
- frozen round keys never carry a view across starting points, and a frozen edition is compared only with its own frozen odds; only the rolling latest edition (`_preserve`) and live research preserve, as before;
- no new persistence, rebasing or application pathway.

**Attribution for a preserved view.** The Match Lab re-expresses a preserved view by putting the baseline move into the manual adjustment, so a subtraction split cannot separate the owner's judgement from the move in the starting point. For a preserved view `state_b_rows` therefore sets each `attribution_pp` to `None` and `attribution_withheld = "preserved_view"`; the total difference, EV and fair odds stay. Lucy's own path is unaffected: `my_your_view` reports a preserved view's stored adjustments against their original baseline, and its status note now adds: "Its adjustments are relative to that original baseline: a later move in the baseline is a market or model change, not part of the owner's judgement." (tool output only; no prompt, policy or methodology hash changes).

**Limitation.** A preserved view whose saved goals happen to equal the new rounded starting goals is unadjusted under P9-D4-R1, so the card withholds values (no disclosure, since nothing is compared).

**Deliberate test changes (refinement).**

| File | Previous expectation | New expectation |
|---|---|---|
| `test_cp97_stage2b.py` | The adjusted card shows the split; a preserved view shows the split note | No split, no replacement component, the split kept in the analytics; the preserved-view disclosure and comparison; colour classes; computed colours in a browser test |
| `test_phase8_cp3b1.py` (topic 10 phrase list) | "A positive edge does not automatically beat the margin" | "A positive probability difference does not automatically beat the margin" |

**Validation (refinement, targeted).**
- `test_cp97_stage2b.py`: 23 tests, all passing, including a browser test at 390, 768 and 1280 px that reads computed colours: Yours, Market and Fair odds equal `--text`; positive cells and the verdict `rgb(86, 211, 100)`; negative cells `rgb(212, 122, 117)`; links `--accent`; State A's Decide-table markup still resolves to `--accent`; no split element; no page errors or horizontal overflow, with and without a preserved view.
- Directly affected files (`test_cp97_stage2b`, `test_phase8_cp2b1`, `cp2b2`, `cp4a`, `cp3b1`, `test_a3_guidance`, `test_match_lab`, `test_football_tools_analytics`, `test_owner_tools_isolation`, `test_cp96_matchlab_stages`): 231 passed. After formatting: the stage 2b, cp3b1 and owner-tools files 66 passed; `test_cp96_power_tempo_ui` and `test_challenge_ui` 60 passed.
- `ruff check`, `ruff format --check` and `git diff --check`: clean.
- The 1,758-test Stage 2b regression was not rerun: no analytical dependency changed.

## 8. Final refinement and formal acceptance (P9-CP97-2B-ACCEPT)

**Final presentation refinement (owner, 13 Dec 2026).** The "Good fit / Approximate fit: these estimated goals reproduce …" sentence is removed from the State B "Your view against the market" card in every State B presentation: adjusted, unadjusted, market-unavailable, preserved and European. The card does not show the estimated goals, so a sentence about them sent the user elsewhere. Nothing replaces it. **Principle recorded:** explanatory text on a card should relate directly to the information displayed in that card.

Kept unchanged:
- the market fit, its quality classification (good / approximate) and the eligibility thresholds (a poor or unavailable fit still gives no market-implied starting point, with its existing explanation);
- `FIT_NOTE` beside the market-implied estimated goals in Identify, including the approximate-fit warning "treat them as a rough starting point", and `FIT_CAVEAT`;
- the fit quality in the starting point that Lucy's tools read;
- the bookmaker consensus and fitted probabilities table and its "may differ" note;
- all calculations and mathematical tests.

**Validation (final refinement, targeted).**
- `test_cp97_stage2b.py`: 24 passed. The new test checks that the card has no fit sentence for adjusted, unadjusted, preserved and market-unavailable views (and the European test for European fixtures); that the fitted-vs-actual table remains; and that Identify still shows the good and approximate notes. The browser test (390, 768, 1280 px, computed colours, no overflow or page errors) also asserts that no fit sentence is rendered.
- `test_phase8_cp2b1`, `cp2b2`, `cp4a`, `cp3b2`, `test_match_lab`, `test_football_tools_analytics`: 165 passed.
- One assertion updated: the adjusted-card phrase list in `test_cp97_stage2b.py` no longer expects `FIT_NOTE["good"]` on the card.
- `ruff check`, `ruff format --check`, `git diff --check`: clean.

**Formal acceptance.** The owner formally accepts CP9.7 Stage 2b, including the accepted refinements: semantic-green verdict EV; Your View probabilities in the standard foreground with weight and alignment kept; green and red only for positive and negative values; teal links; the attribution section removed from the card with the calculations kept; preserved-view comparison with the current market and a conditional disclosure; frozen-edition and incompatible-view restrictions; Training Ground terminology; State A unchanged; State C qualitative; European State B included. The edge case where preserved goals equal the new starting goals is accepted under the existing unadjusted rule.

**Effort.** About 10.5 h in total (implementation about 7.5 h, refinements about 2.5 h, final refinement and closure about 0.5 h), within the 8–14 h allocation.

**Outstanding (unchanged):** Stage 2a live behavioural acceptance, PostgreSQL validation of the Stage 2a history and guard, browser validation of the Stage 2a reuse note, the targeted research run, the Workstream A regression after Stage 2d, and the Stage 4 integrated CI.
