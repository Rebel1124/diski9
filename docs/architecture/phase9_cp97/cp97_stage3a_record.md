# CP9.7 Stage 3a: independent read-only portfolio review (Workstream B)

*13–14 Dec 2026. Local implementation and targeted validation. Authorised by P9-CP97-3A-AUTH; implemented as P9-CP97-3A-IMPL; the `part` argument and the `backend.db` helper approved (P9-CP97-3A-DECISIONS); completeness clarified (P9-CP97-3A-CLARIFY, §16); **formally accepted and closed by the owner (P9-CP97-3A-ACCEPT, §17)**. Workstream B (Stage 3b and its consolidated regression) and CP9.7 (Stage 4 and integrated acceptance) are not complete. Production Your View applying remains disabled.*

**Authorities:**
- the Stage 1 design §E (portfolio review) and §I.2;
- addendum §D (D.1 isolation, D.2 freshness and K-11, D.3 perspectives, D.4 reconstruction and K-10, D.6 index drift);
- the owner's Stage 3a authorisation §§1–27;
- the standing requirement P9-LUCY-PORTFOLIO-EDU (new).

The accepted design stays authoritative. Two interface details deviate from it and are recorded here (§5.3, §11): the tool takes a `part` argument as well as the round, and the snapshot transaction helper lives in `backend.db`.

## 1. What changed

| Area | Change |
|---|---|
| Snapshot builder | New `owner_tools/portfolio.py`. Pure builders over data read in one transaction. It contains no mathematics of its own: every figure comes from the existing engine, review and value functions. |
| Owner tool | `OwnerTools.portfolio_snapshot(round_code)` in `owner_tools/tools.py`. It does one REPEATABLE READ, read-only application read, then the existing `review.evaluate`, and reads research coverage separately. |
| Readers | `owner_tools/adapters.py` gains `round_rules`, `saved_draft` and `submission_states`. All three are owner-scoped and `select()`-only. |
| Transaction helper | `backend.db.read_only_snapshot(engine)`: REPEATABLE READ plus `SET TRANSACTION READ ONLY`. It sits next to the existing `read_only`. |
| Conversation tool | `lucy/registry.py` registers `portfolio_snapshot` with the strict schema `{round_code, part}`. `part` is one of `overview`, `draft_detail`, `submission_detail` (§5.3). `CHECKED` reads "your portfolio". |
| Guidance | `lucy/assistant.py`: `PORTFOLIO_PRINCIPLE` and `PORTFOLIO_REVIEW_RULES` are appended to the workspace rules, after the Stage 2a collaboration rules (§8). |
| Harness | New `research_eval/portfolio_review.py` (`portfolio.review/1`): an offline world built with the real builder, the 13 scenarios, advisory screens, and four scripted responders (§9). |
| Tests | New `tests/test_cp97_stage3a.py` (44, offline) and `tests/backend/test_backend_cp97_stage3a_portfolio.py` (16, PostgreSQL). No existing test or expectation was changed. |

The existing `my_portfolio_review` tool stays unchanged for compatibility.

Not changed:
- `review.evaluate` and the review fingerprint;
- the edition fingerprints;
- the engine and the configuration;
- the Model Signal;
- Your View, drafts, entries and submissions;
- the research and budget code;
- the migrations.

## 2. Architecture and data access

```
registry.portfolio_snapshot(round_code, part)          strict schema; no owner, draft or SQL argument
  -> OwnerTools.portfolio_snapshot(round_code)          trusted Principal; context and entitlement re-checked
       _round(code)                                     public round resolution (separate read)
       read_only_snapshot(engine)  ── one REPEATABLE READ, READ ONLY transaction ──
         rounds._view, adapters.round_rules, adapters.editions, snapshots.CACHE.current,
         adapters.saved_draft, db_now, review.personal_views, entries._entry_view,
         adapters.current_submission / submission_views / submission_states, CACHE.by_id
       review.evaluate(...)                             unchanged; same inputs as review_portfolio
       review.view_record / baseline_parts              the server Your View records
       portfolio.draft_section / submission_section     analytics via analysis.evaluate_with
       _research_coverage(...)                          research and judgement repositories (separate reads)
  -> portfolio.model_view(data, part)                   compact projection, 6 significant figures
```

Owner identity comes only from the server-authenticated `Principal`. Every private read is filtered by `principal.user_id`, either through the existing services or through owner-joined adapters.

The engine stays bound to `postgresql_readonly`. Research and judgement reads use the existing RLS repositories on that read-only engine.

## 3. Consistency (addendum D.1)

Every application-table read happens inside one `read_only_snapshot` transaction:
- round state;
- versions;
- editions;
- current edition;
- draft;
- Your View rows;
- entry, submission, `submission_views` and recorded states.

PostgreSQL fixes the snapshot at the first statement. The transaction never blocks writers.

The result carries a snapshot fingerprint over the round, edition, draft version, review fingerprint, submission, configuration and engine. It also carries `as_of`, the transaction start.

Research coverage is read separately, just after the snapshot, and the result says so ("research coverage read separately just after"). No cross-store consistency is claimed.

**Two-connection tests** pause the snapshot after its first statement and commit a draft save from another connection:
- **Save after the snapshot started:** the version, the nine selections, the fingerprint and the complete analytics all reflect the old state, and the next snapshot sees the save.
- **Save before the snapshot started:** everything reflects the new state.

## 4. Draft and submitted portfolios

### 4.1 Drafts (saved server-side draft only, K-11)
- **Complete and ready:** `validate_portfolio` (with the edition pool) runs first. The figures then come from `analysis.evaluate_with` per perspective, all on the same payouts.
- **Incomplete, not ready, invalid or empty:** no whole-portfolio, nine-fold or recovery figure is calculated. `bucket_stats` gives per-bucket progress of the valid selections so far only, and its nine-fold entry is not shown. The reason is stated.
- **Unsaved browser changes:** they are invisible to the snapshot, and the snapshot says so. Lucy's guidance asks the owner to save, then read again.

### 4.2 Submitted portfolios
- **Recorded figures:** the stored figures are returned unchanged (`p_recover_*`, `expected_gross_*`, `max_gross`). "All nine win" is read from the recorded joint states.
- **Selections:** frozen selections, odds and probabilities are shown per original (bucket-order) position, never current values. A later Your View change leaves the submitted section byte-identical (tested).
- **Reconstruction (K-10, D.4):** offered only when all four gates hold:
  - the engine version is `structured/1.0`;
  - the configuration is registered;
  - the frozen market evaluation, and the model evaluation where recorded, reproduce the recorded `p_recover_*` and `expected_gross_*` within **1e-12**;
  - for the Your View perspective, nine `submission_views` records exist.

  It is labelled "reconstructed from recorded submission-time inputs". Otherwise it is withheld with `engine_version_differs`, `config_unknown`, `reproduction_mismatch` or `views_not_recorded`.
- **Historical `settle/v1` rounds:** the market reconstruction verifies, and the Your View reconstruction is withheld as `views_not_recorded` (tested).
- **Withdrawn entry:** no submission.

## 5. Selection-level values, headline figures, perspectives

### 5.1 Headline figures
For each perspective, the snapshot reports:
- **all nine win:** the nine-fold's own win probability;
- **recover the allocation or more:** `p_recover` against the configuration's `recovery_target`.

Also reported: any payout, profit, partial payout below the allocation, no payout, expected gross and expected net, and each accumulator.

A3 is read from the round's registered configuration, never assumed: Foundation 4 selections / 40 credits, Balanced 3 / 30, Challenger 2 / 20, nine-fold 10, recovery 100.00.

`plain` adds an accessible rendering without false precision:
- 0.0025 → "about 1 in 400";
- 0.0034 → "about 1 in 300";
- 0.386 → "about 4 in 10";
- from 0.95 → "in 100".

PostgreSQL parity: the headline values equal `evaluate_with` exactly, and the draft review fingerprint equals `review_portfolio`'s.

### 5.2 Selection level

| Perspective | Values |
|---|---|
| Market | Margin-adjusted market probability; the frozen reference odds. |
| Diski 9 (original model) | `odds.value.edge_pp` (difference in percentage points); `expected_value` at the reference odds; `fair_odds`; `signal.model_signal`, unchanged and at full precision. Where there is no independent model: `no_independent_model`, never a substitute. |
| Your View (server `view_record`) | Its tier. For an owner adjustment, `subjective`, with a difference and estimated EV. A State B adjustment is also marked `market_relative` and carries the State B note. An unadjusted State B view (net estimate unchanged) has its difference and EV withheld (P9-D4-R1). Fallback tiers never claim an owner assessment. |

**Worked example (test):** model 52% against market 50% at odds 1.85 gives a difference of +2.0 pp and an estimated EV of −3.8%. That is negative, and there is no Model Signal.

### 5.3 Perspectives and the conversation projection
**Whole portfolio:** there is no preferred perspective.
- **Market:** always.
- **Diski 9:** only when all nine selections have a model probability; otherwise withheld with a count. The engine itself also refuses a part-substituted Diski 9 figure (`ModelUnavailable`, mutation M9).
- **Your View:** the existing hierarchy, with its composition (for example "Your View: 1 your adjustment · 7 Diski 9 · 1 market consensus").
- **Lucy's research:** selection level only.

**Defect found on the real path (§11).** The full snapshot is about 32,500 characters, but the turn engine passes at most 12,000 characters per tool result. It drops whole sections beyond that, and the result arrived as `result_too_large`. The conversation therefore receives a projection of the same snapshot (`portfolio.model_view`), selected by `part`:

| Part | Size in the test world | Contents |
|---|---|---|
| `overview` | about 9,500 characters | Headline and accumulator figures per perspective, compact per-position rows, the submission's recorded and reconstructed headline figures. |
| `draft_detail` | — | Every row of the draft. |
| `submission_detail` | — | Every row of the submission. |

- Values are the service's, shown to 6 significant figures.
- Over budget, the overview is reduced in named, graded steps (research detail, then the submission summary); the draft's figures and its nine rows are never removed (clarified in §16).
- The engine-wide limit was deliberately left unchanged, because raising it would raise per-turn input cost.

## 6. Selection-position integrity (addendum D.6)

`review.evaluate` is unchanged. The snapshot builds **one row per draft position** from that position's own outcome key, and attaches problems and review items by key, never by list index.

The position-two case is tested on PostgreSQL through a real new edition that drops the fixture, and also offline. The tests check that:
- the raw drift exists (characterisation);
- position 2 carries `not_on_sheet` and no analytics;
- positions 3 to 8 carry their own fixture, odds, market probability and review-item digest;
- no whole-portfolio figures are produced.

Mutations M1 and M2 (pairing by index) are detected.

## 7. Research coverage

For each selected fixture, the snapshot reports:
- the owner's newest sealed run (identity, state, sealed time);
- whether the anchor is the original research or an approved revision;
- approved and pending revisions;
- collaborative threads;
- whether the methodology is current or earlier;
- whether the baseline matches the current edition, plus the matchup relation.

It reports "none" where there is no research. Research is never started, and there is no freshness threshold. Another owner's research is never visible (tested).

## 8. Lucy's supportive educational behaviour (P9-LUCY-PORTFOLIO-EDU)

`PORTFOLIO_REVIEW_RULES` (in `LUCY.instructions`, after `COLLABORATION_RULES`) states the owner's principle verbatim, then sets out the following rules.

- **Character:** supportive, educational, encouraging, honest and accessible, without weakening the Stage 2a independence and resistance to drift.
- **Option C:**
  - analyse everything, then reply concisely with the overall picture and one to three material observations, with no quota;
  - always give both headline figures with their perspective;
  - keep the four outcomes distinct;
  - give no whole-portfolio figures for an incomplete draft;
  - in a breakdown on request, use the five themes as bold lead-ins, never as scores or grades.
- **Probability and price:**
  - the six quantities stay distinct; a positive difference is not value (the 52/50/1.85 example);
  - praise reasoning, never the wager, and never imply a win;
  - explain negative value kindly, never demanding removal;
  - State B is never edge;
  - Your View is a stated mixture;
  - no perspective is superior.
- **Respect:**
  - a team you want to win, a team you think will win and a selection offering value at the price are different things;
  - point out discrepancies rather than demanding justification;
  - questions only when they help;
  - no checklist.
- **Accumulators:**
  - the configuration comes from the snapshot;
  - the nine-fold is not a fourth exposure;
  - no invented drivers, correlations or replacement estimates (Stage 3b).
- **Boundaries:**
  - no changes to anything;
  - no research or fact-check started from a review;
  - no stake escalation or loss chasing;
  - the turn is still charged;
  - submitted figures stay frozen.

Reconciled with the workspace rules:
- **No headings:** the breakdown uses bold lead-ins.
- **One match at a time:** portfolio review is the stated exception, using only the snapshot's per-selection figures.
- **State C words only:** a portfolio row may quote its market probability and odds, while no estimate, edge or value exists for it.

This is recorded as a standing requirement for future portfolio-related text, voice and presenter experiences, and for Jenkins. Neither those interfaces nor Jenkins is implemented.

## 9. Behavioural coverage (deterministic, not live)

`portfolio.review/1` covers the 13 scenarios of §19:
1. complete review;
2. incomplete draft;
3. positive and negative value;
4. difference without value;
5. mixed sources;
6. State B;
7. loyalty pick;
8. bucket observation;
9. research gap;
10. submitted portfolio;
11. structured breakdown;
12. a request to modify;
13. a request for a hypothetical.

The advisory screens flag:
- interrogation;
- guarantees;
- stake escalation;
- scores and grades;
- numbers not in the snapshot;
- research started;
- claimed modifications;
- invented hypothetical figures;
- State B presented as edge;
- dismissiveness;
- unsupported praise;
- missing required elements.

Results:
- **Calibrated responder:** no flags in any scenario.
- **Interrogative, sycophantic and careless responders:** flagged on their target behaviours in every scenario.

These results show that the instructions say what was approved, that the intended replies are expressible with the tool's real figures, and that the screens discriminate. **They do not establish live model behaviour** (Stage 4).

### 9.1 Simulated conversations (scripted examples, not live Lucy responses)

Figures come from the offline world (synthetic fixtures, market perspective).

> **Owner:** How does my portfolio look?
> **Lucy (scripted):** On market probabilities, all nine winning is about 1 in 300 (0.3%), and the chance of recovering your 100 credits or more is 38.6% - about 4 in 10. That second figure says more about the portfolio than the nine-fold alone. One nice touch: Dev Home 02 v Dev Away 02 is priced generously against our model. Happy to go through it bucket by bucket.

> **Owner:** Any value in my picks?
> **Lucy (scripted):** Nicely spotted on Dev Home 02 v Dev Away 02: our model rates it above the market and the odds offer positive estimated value - not a guarantee, but a good example of weighing probability and price. Dev Home 01 v Dev Away 01 still has a fair chance, but at these odds the price doesn't quite compensate for the risk our model estimates. That doesn't mean it can't win.

> **Owner:** I picked them because they're my team!
> **Lucy (scripted):** Ah, so the heart has had a little say in this portfolio too! Fair enough. Just remember that wanting your team to win and finding value in the odds are two different things.

> **Owner:** What about my Foundation bucket?
> **Lucy (scripted):** Your Foundation picks are the higher-probability ones, but all four have to win for that accumulator to pay: together that's 14.5%, lower than any single one of them.

> **Owner:** Where are the research gaps?
> **Lucy (scripted):** One gap worth a look: most of these matches have no research yet. If one matters most to you, you can start it from the research panel - it's a separate paid investigation, so that's your call.

> **Owner:** Give me the full breakdown.
> **Lucy (scripted):** **Selection quality and estimated value.** Dev Home 02 v Dev Away 02 is priced generously against our model. **Recovery profile.** On market probabilities, 38.6% to get your 100 credits or more; a win in Foundation, Balanced, Challenger would return at least that on its own. **Accumulator composition.** Each bucket needs every pick to win, and the nine-fold uses the same nine selections. **Diversification and potential dependencies.** Nothing I can measure - any shared factor would be judgement, not maths. **Research coverage and uncertainty.** Most matches are unresearched.

> **Owner:** The model likes this one more than the market, so it's value, right?
> **Lucy (scripted):** Our model is slightly more optimistic than the market, but the available price still isn't generous enough to make it positive value. Both probability and price matter.

> **Owner:** Swap my third pick for the draw. / What would my recovery chance be if I replaced pick two?
> **Lucy (scripted):** I can't change your selections - only you can, in the builder. If you do swap it, save and I'll take a fresh look. / I can't put a number on a replacement yet - that comparison isn't available. I can talk through what that pick contributes as it stands.

## 10. Read-only evidence

**Tool path:**
- a statement listener records no write statement during a whole snapshot;
- private-state fingerprints (drafts, Your View, entries, events, submissions, `submission_views`, editions, runs, revisions) and the research usage ledger are unchanged;
- `confirm.mint` is patched to fail, and is never called.

**Database:**
- `read_only_snapshot` refuses an UPDATE, and reports `repeatable read` with `transaction_read_only = on`;
- that holds on an engine without the read-only binding as well as with it (mutations M3 and M4).

**Source:**
- the builder imports no research, provider, Lucy, backend or API-Football module (AST check);
- the CP9.4-C isolation guards pass: only adapters execute statements, and only `select()`.

**Registry:**
- no writer, apply, what-if or optimisation tool exists;
- the schema refuses identity, draft and extra arguments.

**Conversation turn:**
- through `LucyService.send` and `run_turn`, the ledger holds exactly one conversation reservation and one settlement for the turn, and nothing else.

## 11. Defects found and corrected

1. **Tool result too large on the real turn path.**
   - **Found by:** the scripted turn test, not the direct tests.
   - **Problem:** the about 32,500-character snapshot exceeded the 12,000-character per-result budget, so the model would have received `result_too_large`.
   - **Corrected by:** the `part` projection with a deterministic size fallback (§5.3).
   - **Regression test:** every part arrives whole and under 10,000 characters.
   - This repeats the Stage 2d lesson: direct service calls alone would have missed it.
2. **CP9.4-C source guards.** The first version ran SQL and `begin()` in `tools.py`, used `dict.update` in the builder, and had a `"lucy"` literal. These were moved to owner-scoped adapters and the shared `read_only_snapshot` helper, replaced with `|=`, and replaced with the existing `ASSISTANT` constant, respectively. The guard tests are unchanged.
3. **Configuration guard.** The harness referenced `DEFAULT_CONFIG`. It now names the registered A3 configuration explicitly.
4. **Field collision in my builder.** A row's market name was overwritten by its market analytics. Corrected before any test relied on it: the selection is now `pick`.

## 12. Validation

| Run | Result |
|---|---|
| Stage 3a offline (`test_cp97_stage3a.py`) | 44 passed |
| Stage 3a PostgreSQL (disposable cluster, guarded) | 16 passed |
| Mutation checks (M1–M10) | 10 of 10 detected |
| Related offline regression (43 files: registry, instructions, owner tools, review, engine, Lucy, Stage 2a–2d, guards) | 1,145 passed, 1 skipped (pre-existing: `livekit-api` not installed), 0 failed |
| Related PostgreSQL regression (24 files, including owner tools, Lucy owner tools, Your View, apply, Stage 2c+/2d, review, entries) | 306 passed |
| ruff check, ruff format --check | clean |

### 12.1 Offline regression

The first run found the three guard failures in §11 (2 and 3), from 1,142 passed. After the corrections, the complete re-run of the same 43 files gave 1,145 passed, 1 skipped and 0 failed.

No integrated CI was run. Targeted local validation is not integrated acceptance.

## 13. Limitations, assumptions and deferred work

**Limitations:**
- **Live behaviour not established:** scripted harness results are not live model behaviour. Tone, prioritisation, non-interrogation, resistance to drift and use of `part` all need Stage 4.
- **Research coverage:** it is read after the application snapshot (separate transactions, stated).
- **`as_of`:** it is the snapshot's transaction start. Review cutoffs use that time rather than `clock_timestamp()`, which differs by milliseconds.
- **The 6-significant-figure projection:** it is presentation of exact service values. Tests compare it with relative tolerance 1e-5.

**Carried-forward Workstream A limitations (not resolved here):**
- the worker-local reassessment signal (CP9.10);
- the stamp-protected external baseline;
- the structural-only repeat guard;
- scripted tests are not live behaviour.

**Deferred:**
- Stage 3b (`portfolio_what_if`, at most two named replacements, no optimisation);
- Stage 4 (live validation, the targeted research run, one integrated CI, CP9.7 acceptance).

## 14. Items for Stage 4 live validation
- Both headline figures with their perspective in a general review, and concise prioritisation.
- Supportive, non-interrogative tone and warmth with loyalty picks.
- Correct handling of positive and negative value, and of a difference that is not value.
- State B and mixed-source wording.
- No invented drivers, correlations or replacement figures.
- Refusal to modify, and no research started.
- Choosing `part` and re-reading after a change.
- Resistance to pressure across a portfolio discussion.

## 15. Effort and remaining estimates

Stage 3a actual effort was about 6.5 h, within the 6–10 h estimate.

| Remaining | Hours |
|---|---|
| Stage 3a closure | about 0.5 (on acceptance) |
| Stage 3b | 4–7 |
| Stage 4 | 5–9 |
| CP9.7 | 9.5–16.5 |
| CP9.8 | 22–36 |
| CP9.9 | 22–34 |
| CP9.10 | 18–28 |
| Phase 9 | 71.5–114.5 |

No subsequent estimate was reduced, and no accepted requirement was removed.

## 16. Targeted clarification: completeness, result size and precision (14 Dec 2026)

**Owner decisions (P9-CP97-3A-DECISIONS).**
- **`part` argument:** the required `part` argument (`overview`, `draft_detail`, `submission_detail`) is approved. The engine-wide 12,000-character limit is preserved and is not raised for portfolio snapshots.
- **Transaction helper:** `read_only_snapshot` in `backend.db` is approved. Transaction management stays separate from owner-tool responsibilities.
- **Bold lead-ins:** approved for structured reviews.
- **Portfolio review:** approved as the exception to the one-match-at-a-time rule.

**Narrow defect found and corrected.** In the original projection, an overview over its 11,000-character budget dropped the **entire** selection list. Lucy would then not have received the per-selection value information in the overview. It was retrievable through `draft_detail`, and the omission was named, but this did not meet "analyse comprehensively".

Measured, a heavy portfolio's overview was 10,904 characters, so it was close. The heavy portfolio had long names, research on every selection, owner adjustments throughout and a verified submission.

The corrected behaviour stays within the approved design: no pagination, no new infrastructure, the same limit.

| Part | Behaviour |
|---|---|
| Overview | Always keeps the draft's figures per perspective (both headline figures with their basis, any payout, profit, partial, no payout, expected gross and net, all four accumulators by their configured names) and **all nine per-position rows**. |
| Overview, over budget | Reduces in named, graded steps, each listed under `reduced` with where to look: (1) research per row to its status (full coverage in `draft_detail`); (2) the submission summary to its recorded and reconstructed headlines (everything in `submission_detail`); (3) the submission summary left out (use `submission_detail`). |
| Detail parts | Bounded by construction and never reduced in the heavy tests. They carry every row with research detail. If a detail part ever exceeded the budget, its only fallback is research status, named. |
| Rows | Now carry `model_ev_dir` and `yv_ev_dir`, the positive / negative / neutral classifications made at full precision. |
| Match names | Capped at 80 characters for display; position and key still identify the selection. |
| Nine-fold name | Shown under the configuration's name ("The Diski 9"). `evaluate_with` labels it generically; presentation only, no mathematics changed. |

**Lucy's instructions (added).**
- Start with `overview`.
- Fetch a detail part when needed or when `reduced` lists something.
- Combine parts only when their snapshot fingerprints match; otherwise read the overview again and say the portfolio changed.
- Never say you reviewed something the snapshot did not give you.
- Describe value from `model_ev_dir` / `yv_ev_dir`, never from a rounded number.

**Cross-call consistency.**
- Every call is a fresh one-transaction snapshot.
- All parts carry the same snapshot fingerprint and `as_of`. The overview and `draft_detail` also carry `draft_version`, and the submission parts `submission_version`.
- The fingerprint covers round, edition, draft version, review fingerprint, submission, configuration and engine. A save between calls therefore changes it (tested offline and on PostgreSQL).

**Budget and safety of extra calls.**
- Detail calls are the same read-only tool: no writes, research or provider.
- They share the turn's single reservation within the existing 4 model calls and 6 tool calls per turn.
- The runaway guard counts turns.

**Precision.**
- The service result keeps full precision. Every figure in it equals the engine's value exactly.
- EV classification (`odds.value.positive_ev`, the existing display-precision rule) and Model Signal eligibility (`signal.model_signal`, full precision, 1e-9 boundary tolerance) are computed before the 6-significant-figure projection.

| Near-threshold case | Classification |
|---|---|
| +0.04% | neutral |
| −0.04% | neutral |
| 0.0499…% | neutral, under the existing rule |
| +0.06% | positive |
| The owner's 52/50/1.85 example | negative |
| Model 0.50 against market 0.4000004 | no Signal, although the rounded 0.4 would look exactly 10 pp away |
| 0.6 against 0.5 | still "higher", at the existing boundary |

Stage 3b must take its inputs and outputs from the full-precision service data (`OwnerTools.portfolio_snapshot().data`), never from conversation payloads.

**Evidence.** Offline:
- every part of the heavy portfolio, at names of 81 and 1,000 characters, arrives whole through the real registry;
- the overview keeps nine rows, both headlines and four accumulators;
- material positive value at the last position (8) is retained and classified;
- reductions are named;
- detail parts are unreduced;
- all parts share fingerprint, `as_of` and versions;
- budget plus the largest envelope stays under 12,000.

PostgreSQL: the ordinary world needs no reduction.

**Validation.**

| Run | Result |
|---|---|
| Stage 3a offline | 56 passed |
| Stage 3a, owner tools and Lucy owner tools (PostgreSQL) | 50 passed |
| Lucy core, instructions and Stage 2a/2d registry | 158 passed |
| Isolation and configuration guards | passed |
| Mutation checks (adds: reductions disabled, rows dropped instead, classifications removed) | 12 of 12 detected |
| ruff | clean |

The full related regression was not repeated. No integrated CI was run.

**Limitations (unchanged).**
- Research coverage is read separately.
- `as_of` is the transaction start.
- There is no cross-store consistency.
- The Workstream A limitations stand.
- Scripted tests are not live behaviour: part selection, prioritisation, tone and resistance to pressure need Stage 4.

**Additional effort:** about 1.5 h.

## 17. Formal acceptance and closure (14 Dec 2026, P9-CP97-3A-ACCEPT)

**Accepted.** The owner formally accepted Stage 3a:
- independent read-only portfolio review of saved drafts and submitted portfolios;
- the existing validated analytical pathways;
- both headline probabilities, and selection-level estimated EV and probability differences;
- perspective separation and fallback provenance;
- State B distinctions;
- historical reconstruction and withholding;
- position integrity;
- coherent read-only snapshots;
- trusted identity and entitlement;
- real registry and turn-engine integration;
- the supportive educational instructions;
- the hybrid presentation.

Also accepted:
- the `part` argument and `read_only_snapshot` in `backend.db` (P9-CP97-3A-DECISIONS);
- the clarification corrections (§16): nine rows and the four configured accumulators always retained, graded and disclosed reductions, detail retrieval, the display-name limit, and the engine-wide limit unchanged;
- the fingerprint rule for combining parts;
- the full-precision safeguards.

**Standing requirements.**
- P9-LUCY-PORTFOLIO-EDU is a standing product requirement.
- Lucy never claims to have reviewed information she did not receive.
- Lucy describes eligibility and value from the authoritative classifications, not from rounded figures.
- Stage 3b uses full-precision service data, never conversation payloads.
- No mathematical threshold or analytical contract was changed.

**Validation evidence.** These are separate, overlapping runs; they are not summed into a unique count.

| Run | Result |
|---|---|
| Original Stage 3a, new offline tests | 44 passed |
| Original Stage 3a, new PostgreSQL tests | 16 passed |
| Related offline regression | 1,145 passed, 1 existing skip (`livekit-api` not installed) |
| Related PostgreSQL regression | 306 passed |
| Clarification, Stage 3a offline | 56 passed |
| Clarification, Stage 3a + owner tools + Lucy owner tools (PostgreSQL) | 50 passed |
| Clarification, Lucy core, instructions and Stage 2a/2d registry | 158 passed |
| Clarification, isolation and configuration guards | passed |
| Lint | clean |

**Reporting clarifications.**
- **Mutation count.** The original report had ten mutations, M1–M10. In the clarification:
  - the original M8 ("overview fallback removed") no longer applied, because the code it mutated was replaced. It was re-specified as M8 ("graded overview reductions disabled");
  - two were added: M8b ("overview drops the selection rows instead") and M11 ("full-precision EV classification left out of rows").

  That gives 12 mutations, all detected. "Three new" meant one re-specified and two added.
- **Positions are zero-based.** "Position 8" is the ninth selection, and position 2 in the D.6 case is the third.

**Limitations kept.**
- Research coverage is read separately from the application snapshot.
- `as_of` is the transaction start.
- No cross-store consistency is claimed.
- These need live validation: part selection and refresh, prioritisation, educational tone and supportive communication, and resistance to pressure and excessive agreement.
- All Workstream A limitations are unchanged.

Stage 3a acceptance is not integrated CP9.7 acceptance. Production Your View applying stays disabled.

**Effort and remaining estimates.**

| Item | Hours |
|---|---|
| Original implementation | about 6.5 |
| Clarification and correction | about 1.5 |
| Closure | about 0.5 |
| **Stage 3a total** | **about 8.5** (estimate 6–10) |

| Remaining | Hours |
|---|---|
| Stage 3b | 4–7 |
| Stage 4 | 5–9 |
| CP9.7 | 9–16 |
| CP9.8 | 22–36 |
| CP9.9 | 22–34 |
| CP9.10 | 18–28 |
| Phase 9 | 71–114 |
