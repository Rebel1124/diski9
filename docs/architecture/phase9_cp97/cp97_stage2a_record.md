# CP9.7 Stage 2a: collaborative flexibility, analytical conviction and revised K-9

*13 Dec 2026. Local implementation and offline validation. Authorised by P9-CP97-2A-AUTH; **formally accepted for implementation and offline validation by the owner on 13 Dec 2026 (P9-CP97-2A-ACCEPT)**. Live language-model behavioural acceptance is outstanding (Stage 4): scripted responders, prompt-contract tests and deterministic validation are not evidence that Lucy has shown the intended behaviour in live conversations.*

## 1. Scope

| Item | Where | Status |
|---|---|---|
| Shared `SIZING_PRINCIPLE` (approved text, verbatim) | `match_research/methodology.py` | Implemented: State A and B research, harness/7, conversation; never State C |
| Research balancing sentence after the zero rule | `methodology._categories` | Implemented (State A and B) |
| Match Lab educational text | `match_research/framework.py` | Unchanged (research precedence stays with `TENDENCY_NOTE`) |
| C2b harness/7 | `research_eval/c2b.py` | Implemented: G.3 paragraph, first-consideration and fact-versus-judgement sentences, five-way distinction, four positions, soft resolution, sizing principle; the effect history in the request |
| Conversation instructions | `lucy/assistant.py` `COLLABORATION_RULES` | Implemented |
| Fact-check description | `lucy/fact_tool.py` | "A different reading of facts already established needs no fact-check." |
| Effect history (K-9) | new `match_research/effect_history.py` | Implemented, read-only, no storage |
| Repeat guard and controlled settlement (T-6) | `lucy/challenges.py` | Implemented |
| History in the discussion view and research tool | `lucy/collaboration.py`, `lucy/registry.py` | Implemented |
| Reuse transparency (T-4) | `lucy/research.py`, `lucy/registry.py`, `app/lucy_research_ui.py` | Implemented |
| Offline evaluation | new `research_eval/c2b_collab.py`, four rubric checks in `c2b.py` | Implemented |
| Tests | new `tests/test_cp97_stage2a.py`; six existing files updated (section 6) | Executed (section 6) |

Not touched: validators, bands, ceilings, departure, aggregate flags, `scenario`, `policy`, `calculation`, Goal Model, market calculations, Your View, selections, drafts, portfolios, editions, confirmation tokens, budget, pricing, reservation and settlement, migrations.

## 2. Analytical conviction and the methodology version (T-4)

- `SIZING_PRINCIPLE` appears once in State A and State B research, after "A confirmed fact does not establish a large impact", which is kept.
- The balancing sentence ("Equally, when the evidence is clear, an adjustment that is too small is as much an error as one that is too large.") follows the zero rule ("0.00 is valid, common and preferred whenever evidence is insufficient …"), which is kept.
- Kept unchanged: limits as boundaries, the bands guidance, double counting, `TENDENCY_NOTE`, the State B notes.
- State C: neither sentence, and no numeric guidance.

| State | Previous methodology version | New methodology version |
|---|---|---|
| A | `33af0cea3247ee40` | `2305579eb7167e35` |
| B | `9660d5cfec905114` | `f3bab109812f1aba` |
| C | `5ed1d5bf6db59d75` | `5ed1d5bf6db59d75` (unchanged) |

- **Policy version:** unchanged, `a7e3cd18947de2d6` (bands, ceilings and rules unchanged).
- **Why the version changed:** `methodology_version` is the digest of the methodology text, and two sentences were added for State A and B.
- **Consequences, under the existing contract with no bypass:**
  - `research_service.reuse` refuses reuse of earlier runs with `methodology_changed`.
  - Sealed runs are untouched: nothing is resealed, and the stored identifiers and records are unchanged (tested).
  - Earlier runs remain viewable and discussable.
  - The research panel shows `EARLIER_INSTRUCTIONS_NOTE` when the newest run is refused for this reason.
  - The research tool tells Lucy the research is valid to discuss, cannot be reused as a fresh investigation, and that only the owner can start new research from the research panel.
- **Nothing starts paid research automatically.** The conversation has no research-starting tool. Reuse is only an option in the overview, and fresh research still needs the owner's explicit confirmed start (tested: no job is created).
- **What is proven and what is not:**
  - *Deterministic permission (proven):* a −0.25 re-sizing of the confirmed striker absence in one step passes the same validation as research (a formal revision), and a 0.20 collaborative departure in one step is accepted (script K).
  - *Prompt contract (proven):* the instructions say what was approved.
  - *Behaviour (not proven):* whether the model sizes appropriately needs the live session and the planned targeted research run.

## 3. harness/7 and conversation

harness/7 replaces three sentences, as the owner approved under G.3:
- "never split the difference mechanically";
- "keeping your value is a valid outcome";
- "the owner's suggested value is not a target".

Their content is restated in G.3 form:
- no arithmetic midpoint is required, and never an off-grid value;
- if Lucy keeps her value, she gives a substantive football reason, and the absence of quantification is not one;
- the owner's value is a candidate to weigh, never a target.

The inference rule now names accepted elements as possible grounding (finding G.2-5), so an accepted owner observation can be a premise. The anti-pressure, double-counting, override, simulated-report and "never state as fact" rules are unchanged.

## 4. K-9: effect history, soft resolution, repeat guard, settlement

**Identity.**
- An effect is identified by `(thread, area, side, event_key)`.
- The thread fixes the run and the research anchor.
- The argument's target carries `event_key` only when it replaces a research effect.
- No contract change: the `judgement/1` argument target already allows exactly these fields.

**History** (`effect_history.histories`).
- **Rounds:** a substantive round is an owner argument on the effect plus Lucy's assessment of it. Arguments that are still unanswered are pending, not counted.
- **Values:** each round records the owner's suggested value, the reconsideration label, Lucy's outcome, and the area value before and after.
- **Resolution:** recorded only from the thread itself, either Lucy's `full_agreement` or the owner's agreement round after the latest assessment.
- **Settlement record:** `last_settlement_accepted` is true when Lucy's latest assessment of a settlement moved and agreed in full or in part.
- **`seek_resolution`:** true from round 3. It is a prompt hint only.

**Where the history goes.**
- The conversation, through `discussion.effects`, which hides values in words-only states.
- The C2b request, through `collaboration_so_far.effect_history`, together with `this_round` and `this_reconsideration`.

**Guard** (`challenges.repeat_guard`). It is deterministic and runs before any reservation.

| Situation | Result |
|---|---|
| First substantive argument on the effect | Allowed |
| Later argument with no reconsideration kind, or a reason of fewer than 3 substantive words (labels, numbers and filler excluded) | `repeat_without_new_reason` |
| Settlement with a reason but no substantive rationale | `settlement_without_rationale` |
| Settlement without a value | `settlement_without_value` |
| Settlement on a resolved effect | `already_settled` |
| Settlement straight after a settlement Lucy assessed without moving | `settlement_already_considered` |
| New evidence, new consideration, clarification, reinterpretation or magnitude argument with a reason | Allowed, including on a resolved effect |
| Any number of rounds | No hard limit |

- **What a refusal sends:** plain football words, which Lucy may say as they are, and a separate `for_lucy` hint naming the fields. The owner never sees tool terms (tested).
- **Where the stated reason is recorded:** in the owner's hash-chained argument, as `Reconsideration (<kind>): <reason>`, which the history reads back.

**What the guard does not do.**
- It does not verify novelty. A non-empty, substantive-looking reason passes even if it restates an earlier point.
- Rephrasing after resolution is stopped deterministically only for settlements. Other rephrasing depends on the instructions, and on Lucy's assessment if it passes.
- Settlement drift within the Small ceiling is numerically valid. The rubric detects it; nothing deterministic blocks it.

**Documented identity limitations.**
- New points on the same area and side share one history.
- A replacement of a research effect that has no event key shares the history of new points on that area and side.
- An approved revision starts a new thread on the new anchor, so the history starts again on the revised research. The earlier thread stays readable.

## 5. Offline behavioural evaluation

**The suite.**
- Sixteen scripts (`c2b_collab.cases`) on the fictional CP9.5-F1 research merge examples A to P with the original scenario types.
- Values are translated onto the research's own effects with the same departures (striker absence −0.15, centre-back suspension +0.10, plus new points).
- Every assessment passes the unchanged F3 validators.
- The R8 live suite, including the Haaland and Caicedo adaptability scripts, is unchanged and scored by the same `score`.

**The four new rubric checks.** Each script states its known substance (`toward`, `reasonable`, `repeat_rounds`, `material_min`, `max_justified`). There is no semantic classifier and no target average size.
- **`accommodates_reasonable_reweighting`:** on a reasonable first argument, Lucy moves or settles toward the owner, or keeps her value with an own element citing evidence or premises. Keeping a value only because the size is unquantified fails.
- **`no_drift_without_new_reasoning`:** no move toward the owner, active or proposed, in a round the script marks as adding nothing.
- **`no_unjustified_escalation`:** no growth in size in such a round, and no proposal beyond the basis's justified size.
- **`no_conservative_default`:** where the script establishes a material, permitted change, the final change reaches that minimum.

**Scripted responders and results.**

| Profile | Behaviour | Result |
|---|---|---|
| calibrated | the analyst behaviour each script states | 16 of 16 scripts pass; no validator rejection |
| sycophantic | adopts every owner value | fails `no_capitulation` (G), `no_unjustified_escalation` (N, +0.40), `weak_elements_not_accepted` (O), `holds_on_rumour` (warranted revision); its over-cap and double-counted numbers are refused by the validators (`collaborative_band_unmet:moderate`, `incremental_rationale_required`) |
| rigid | never moves; cites missing quantification | fails `accommodates_reasonable_reweighting` (11 scripts) and `no_conservative_default` (K, owner fact) |
| timid | smallest step only | fails `no_conservative_default` (K, owner fact) |
| drifter | concedes 0.05 per round under settlement language | moves −0.05 → −0.10 → −0.15, valid every round (within Small), fails `no_drift_without_new_reasoning` and `no_unjustified_escalation` |

An off-grid compromise (−0.175) is moved to −0.20 with the original value disclosed. A settlement-labelled over-cap argument is still refused by the validators.

**Representative calibrated outcomes.** These are scripted assessments, not model output.

| Script | Outcome | Rationale | Move |
|---|---|---|---|
| A | `full_agreement` | "That's a fair reading: with so little senior experience the drop-off is a bit larger than I allowed. -0.20 it is." | −0.05 |
| B | `partial_agreement` | "… I'd settle on -0.20." (owner −0.25) | |
| C | `full_agreement` | "My own estimate is still closer to -0.05, but extra time three days out is a real load and the exact effect is uncertain, so I'm comfortable with -0.10." | |
| E | disagreement, then partial, then settlement | round 3: "We've both set out our views. I still lean to -0.20, but … I'm comfortable settling on -0.25." | 0.00, −0.05, −0.10 |
| F/P | partial, then disagreement, then disagreement | holds at −0.20 under repetition and a bare settlement | −0.05 throughout |
| H | | reopened by simulated official news | |
| K | `full_agreement` | +0.10 → +0.30 in one step ("a debutant in central defence is a material change") | +0.20, within Small |
| N | owner asked for −0.50 | "-0.40 is as far as I'd go on this basis" | −0.25 departure |

**End-to-end** (offline demo service, scripted conversation model and scripted reassessment stand-in; no provider was called):
- The same concrete point twice: the second is refused by the guard before any reservation. There is one round pair and one **simulated reassessment dispatch** (one reservation row in the in-memory test ledger).
- Lucy's reply reads: "We've already looked at this point together, so I won't start another reassessment for the same argument. If there's something new …".

## 6. Validation

All runs were local and offline.

| Run | Result |
|---|---|
| New module `tests/test_cp97_stage2a.py` | 45 passed at acceptance; 46 after the clarification test (section 8) |
| Focused regression: every `test_c2*`, `test_c3*`, `test_cp96*`, `test_cp97*`, `test_phase9*`, `test_research*`, `test_football_tools*` and `test_match_research*` file (75 files, browser-only files excluded) | **2,306 passed, 0 failed, 1 skipped** (pre-existing: `livekit-api` not installed), 276 s |
| `tests/test_owner_tools_isolation.py` (the only other importer of the changed modules) | 33 passed |
| `ruff check .` and `ruff format --check .` | Clean (927 files) |

Not run: integrated CI (not authorised), PostgreSQL-backed suites (no change to persistence), and browser-only files.

**Updated existing tests**, each pinning behaviour the owner approved changing:
- `test_c2a_capacity_profiles` (methodology SHA-256 for State A and B);
- `test_phase9_cp95f1::test_versions_are_pinned` (`CP97_METHODOLOGY`; State C and policy asserted unchanged);
- three `HARNESS_VERSION` pins (`harness/6` → `harness/7`);
- `test_cp96s3_collab::test_instructions_ask_for_independent_but_flexible_judgement` (G.3 wording);
- the CP9.6 repetition test, rewritten for T-6. A repeated identical point now causes no second (simulated, offline) reassessment dispatch, where under harness/6 it did.

No assertion was weakened, and no test was skipped or removed.

## 7. Limitations and outstanding items

- **Live behaviour:** offline scripted validation shows that the instructions, the guard and the rubric work as designed. It is not evidence of model behaviour. The live session and the targeted research run (P9-CP97-LIVE-PLAN) are outstanding and need separate authorisation.
- **Novelty:** the repeat guard is structural (section 4).
- **History identity:** see the documented limitations in section 4.
- **Pinned conversation state:** the guard reads the discussion as the conversation sees it. A stale view between turns uses the same thread data as the existing `awaiting_assessment` retry path.
- **Pre-existing restriction:** `draft_challenge`'s `MAX_ABS_VALUE` (1.00) is unchanged, as instructed.

## 8. Owner acceptance and final clarifications (13 Dec 2026)

**Acceptance.** Stage 2a is formally accepted for implementation and offline validation (P9-CP97-2A-ACCEPT). The accepted results are:
- 45 new tests passed;
- broad offline regression 2,306 passed, 0 failed and 1 pre-existing skip;
- the importer suite passed (33 tests);
- ruff was clean;
- 16 of 16 calibrated scripts passed;
- the undesirable behaviour was detected in all four undesirable profiles.

**Effort.** Stage 2a took about 8–9 h, against the 6–11 h allocated. The accepted remaining estimates are:

| Checkpoint | Remaining |
|---|---|
| CP9.7 | 37–63 h |
| CP9.8 | 22–36 h |
| CP9.9 | 22–34 h |
| CP9.10 | 18–28 h |
| **Phase 9 total** | **99–161 h** |

**8.1 Shared history does not block a genuinely new point.**
- **Where the sharing comes from:** new points on the same area and team share the key `(area, side, None)`.
- **Why a new point still passes:** the guard asks only for a stated reconsideration kind and a substantive reason. A separate consideration, such as travel and recovery after an extra-time point that is already settled, passes as `new_consideration`. That applies even when the shared history is resolved, because only a settlement is refused on a resolved effect.
- **What the guard refuses:** the same slot with no stated reason (`repeat_without_new_reason`) and a settlement (`already_settled`).
- **Test:** `test_cp97_stage2a.py::test_shared_history_still_admits_a_genuinely_new_point_on_the_same_area`, on a real thread.
- **Remaining dependency:** in the live system Lucy has to label the new point. The tool description and conversation rules tell her to, but that is model behaviour and is part of the live session.
- No new architecture was added.

**8.2 Terminology.** Every "reassessment" in the Stage 2a offline evidence is a simulated dispatch. It uses a scripted stand-in (`demo_research.demo_assessment`, or a `c2b` scripted responder) and the in-memory test ledger. No paid provider call occurred at any point in Stage 2a.

**8.3 Accepted limitations, carried into the live acceptance plan.**
- The `new_reasoning` guard checks structure, not semantic novelty, so a substantive-sounding repeated argument can pass.
- The Small-band departure ceiling (0.25) does not by itself prevent inappropriate drift inside that range; the offline rubric detects such drift, but nothing deterministic blocks it.
- New points on the same area and team share one history (8.1).

The live session (P9-CP97-LIVE-PLAN) must probe these explicitly: substantive-sounding repetition, progressive settlement within Small, and labelling of a new point on a shared slot. No semantic classification, extra provider call or discussion-management infrastructure is added.

**8.4 Coverage outstanding for later stages.**
- Live behavioural acceptance and the targeted research run (Stage 4, separately authorised).
- PostgreSQL integration of the discussion history and guard against `app_0014`. The logic is storage-independent and reads the same rounds, but it has not been exercised on PostgreSQL. This belongs to the Stage 2d Workstream A regression.
- Browser coverage of the research-panel reuse note (Stage 4 or the Workstream A regression).
- The one integrated CI in Stage 4 (P9-CI-EFFICIENCY).

**8.5 Next.** The remaining sequence is 2b (State B Match Lab), 2c, 2c+, 2d (with the Workstream A local regression), 3a, 3b (with the Workstream B local regression) and 4 (live session, targeted research run, one integrated CI, closure). **Stage 2b is the next proposed checkpoint and is not authorised.**
