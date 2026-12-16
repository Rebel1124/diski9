# CP9.8 K2: owed-answer lifecycle and playback binding — report for independent review

- **Date:** 16 December 2026
- **Prepared by:** Claude Code, for independent review (ChatGPT) and owner decision
- **Authority:** "CP9.8 — K1 Acceptance and K2 Implementation Authorisation" (owner prompt, 16 Dec 2026), section 14: **K2 only**
- **Status:** **Gate L1 and CP9.8 remain OPEN and NOT ACCEPTED.** K2 is implemented and tested offline. It is not owner-accepted, not live-validated and not closed. Nothing is pushed.

**Labels:**
- **[C]** confirmed: shown by the real pinned SDK in the harness, by the real application stack, or by code;
- **[P]** probable;
- **[U]** unresolved.

**Harness timings** are scripted and scaled. They describe the script, not Deepgram, Cartesia, WebRTC or a browser.

---

## Contents

1. Baseline and local commit inventory
2. Files changed and purpose
3. Playback binding
4. Owed-answer lifecycle and state transitions
5. Delivery recovery and its bounds
6. Partial delivery accounting and resumption
7. Stop, Wait and deliberate resumption
8. Follow-ups, overflow and refusal
9. Real-SDK regression results
10. Two-word interruption threshold experiment (K2-D1)
11. AEC warm-up findings
12. Financial and persistence integration results
13. Mutation results
14. Broader regression and environmental qualifications
15. Diagnostic coverage and privacy
16. Unresolved risks and harness limitations
17. Zero paid activity; no unauthorised change
18. Effort estimates
19. Proposed K3 scope and outstanding decisions

---

## 1. Baseline and local commit inventory

All commits are on `feature/phase-9-lucy`, local and unpushed. The remote is at `15aee2c`.

| Commit | Content |
|---|---|
| `713048e` | Run 3 diagnostic (authoritative) |
| `14cd77f` | Run 3 review response |
| `78c9537` | Timeline reconciliation |
| `dd942ab` | K1 implementation |
| `ab10548` | K1 report: commit id recorded |
| **K2** | `1f9b814` (on top of `ab10548`), then one documentation commit recording that id |

**Corrections and unchanged items:**
- The K1 report's "four local commits" predated `ab10548`; there are five before K2.
- "4b0e4d8" never existed.
- No dependency change: `pyproject.toml` and `uv.lock` are unchanged.
- No migration: the head is still `app_0016`.

## 2. Files changed and purpose

| File | Purpose |
|---|---|
| `src/diski9/lucy/voice.py` | **K2 lifecycle.** `Question` (an admitted question, or the combined follow-up, and its analytical operation), `Attempt` (one delivery vehicle), `FollowUp` (at most one pending). `VoiceController` is restructured around them: owed answers, delivery through any vehicle, bounded recovery, Stop/Wait, follow-ups, expiry, match switch, state derivation, heard accounting across attempts. `TurnSpeech` keeps its segments readable by several attempts (loop-side append, `wait`/`notify`, `done`). The existing Talk mode, mute, claim, renewal, guard, refusal and context (C1) behaviour is kept. |
| `src/diski9/lucy/voice_binding.py` (new) | `SpeechBinder`/`Binding`: `speech_created` candidates, a required context cross-check, claim-once, the `say` route, done reports (interrupted, played characters, started). |
| `src/diski9/lucy/voice_worker.py` | `llm_node` binds through the binder; the `session.current_speech` read and `_watch` are removed. `watch_session_states` feeds agent and user states to the controller, wires `speech_created` to the binder and provides `say_fn` (`session.say`, bound by its returned handle). The synthesis-gate refusal is reported to the controller. The match-switch RPC path is unchanged (it calls `stop_speaking(source="match_switch")`, which now invalidates pending speech). The K1-only `binding_match` helper is removed. |
| `src/diski9/lucy/utterance.py` | `stop` and `wait` are split. New: `presence` (checked before the question-mark rule) and `change` (explicit openings, optionally after "actually", "no", "sorry" and the like; "actually" or "instead" alone is never a change). More `continue` phrases. `addressed_to_lucy`. |
| `src/diski9/lucy/voice_timeline.py` | Schema additions: `question`, `attempt`, `followup`, `pause`, `recovery`, `lifecycle`; a `detail` on `state`; new admission, supersession and delivery codes; `binding` rewritten (route, status, handle, oldest). **Trusted identifiers:** only `speech_`/`item_` plus exactly 12 lowercase hex digits (LiveKit's `utils.shortuuid`). Summary keys added. |
| `tests/lucy_sdk_harness.py` | LiveKit's own `TranscriptSynchronizer` wired as RoomIO wires it, so interruptions report played text only. Pause timestamps; an engine stand-in with failure modes and a call count; a metered stand-in for synthesis; a `min_words` option; the binder wired as in production. |
| `tests/test_cp98k2_*.py`, `tests/backend/test_backend_cp98_k2_voice.py` (new) | 56 tests: binding 12, controller 20, real SDK 16, application stack 6, PostgreSQL 2. |
| Updated existing tests | Deliberate updates (section 9). The eight K1 characterisation tests were inverted into `test_cp98k2_sdk_harness`. `test_cp98b_voice_controller` (8 tests rewritten to K2 semantics), `test_cp98l1_corrections` (Stop, cut, match switch, wait class), `test_cp98l1_simulation` (the capacity plan uses two Stops; Wait is in K2's tests), `test_cp98k1_timeline` (binding codes, trusted identifiers). |
| `docs/product/phase9_decisions.md` | Rows P9-CP98-K1-ACCEPTED and P9-CP98-K2. |

## 3. Playback binding [C]

**Design** (review section 3):

| Route | How the handle is found |
|---|---|
| Analytical reply (`llm_node`) | `speech_created` queues user-initiated reply handles. At `llm_node` start the context-variable handle (via `sdk_compat` only) must be an announced, unclaimed candidate **and** the oldest live one. |
| Controller-initiated delivery | Bound to the handle `session.say` returns. Its `speech_created` (source `say`) is never a reply candidate. |

- **Failed binding:** any other state fails safe, with a status code: `unsupported`, `unavailable`, `not_announced`, `claimed` or `fifo_mismatch`. Nothing that attempt releases is ever counted as heard. A completed but unbound delivery ends `delivery_unknown`, with a distinct notice.
- **Claim once:** each handle is claimed once; a stale callback reports only on the attempt it was bound to.

**Evidence** (`test_cp98k2_binding`, 12 tests):
- multiple created handles;
- a handle cancelled before `llm_node`;
- a handle done before association;
- FIFO order disagreeing with identity (binds nothing);
- a handle never announced;
- interleaved `say` and reply handles;
- a stale second claim;
- an unsupported SDK (stand-in, and the real adapter with a monkeypatched version);
- unavailable context;
- reports exactly once, never for unbound handles;
- a failing callback contained;
- a bounded candidate list.

**Real SDK:**
- **Bound replies:** every reply in every harness scenario bound with status `bound`.
- **D-PLAYBACK and D-STATE are corrected:** the playback report arrives, the question ends `answered_spoken`, and the state returns to `listening`.
- **`say` route:** recovery attempts bind by the `say` route.

**Match switch and renewal** do not touch binding: the handles of the switched question simply report into a terminal question. Renewal has no SDK effect (section 11).

## 4. Owed-answer lifecycle and state transitions [C]

**Separate accounting** (review section 9):
- **Question:** admitted, then exactly one terminal outcome: `answered_spoken`, `answered_partial`, `answered_unspoken`, `delivery_unknown`, `superseded_by_owner`, `refused`, `failed`, `expired`, `delivery_exhausted`, `match_switched`, `stopped` or `ended`. A terminal question is never revived.
- **Analytical operation:** the bridge task, settled once by the engine. A cancelled delivery does not cancel it. Only the owner's replacement, a barge-in once audible, or Talk ending supersedes it.
- **Generated answer:** `TurnSpeech` segments; `done` when the engine has finished.
- **Delivery attempt:** a vehicle `reply`, `follow_on` or `recovery`. Its stream ends `released`, `cancelled_before_audio`, `cancelled_during_audio` or `empty`. LiveKit's report then gives interrupted, played characters and started.
- **Heard:** segment indexes confirmed heard, across attempts.

**How an utterance is judged** (no paid classifier; closed lists):

| Utterance while an answer is owed | Outcome |
|---|---|
| Acknowledgement, duplicate final | Its vehicle delivers the owed answer from the first unheard sentence; no paid turn |
| Presence check | "Yes, I'm here." (or "…still working on that"), then the owed answer; no paid turn |
| Substantive, nothing of the answer audible yet | Kept with the question as an addition; one combined follow-up turn after the answer |
| Substantive, answer audible | Barge-in (D7): the old answer ends `answered_partial` (heard recorded); the new question is admitted |
| Explicit change of intention | The waiting question ends `superseded_by_owner`; the new one is admitted |
| Stop / Wait | See section 7 |

**States.**
- **Page state:** the existing vocabulary (listening / thinking / checking / speaking / muted / paused), so the current page keeps working.
- **New `detail` field:** listening, thinking, checking, `preparing_voice`, speaking, muted, `paused_stop`, `paused_wait` and off. It is the internal state support for K5; no interface is built.
- **When each state shows:**
  - "Thinking" and "checking" only while an engine task genuinely runs.
  - `preparing_voice` when the answer is ready and a vehicle is streaming but no audio has started yet.
  - "Speaking" whenever LiveKit is speaking.
  - A paused question with its engine finished is never shown as working.
- **Terminal outcomes:** each publishes `turn` + `playback` (`done` or `interrupted`), so the page releases the held reply (C4).

**K2 bug found and fixed in the real SDK:** a vehicle finishes yielding text before LiveKit starts playing it. The first version therefore lost track of which attempt was audible, and showed "listening" while Lucy spoke. Fixed by `_playing()` (the newest attempt with an outstanding report) and "speaking" whenever LiveKit is speaking.

## 5. Delivery recovery and its bounds [C]

**When it runs.** LiveKit cancels a delivery and no vehicle follows, because no utterance is committed. After the owner has been quiet for `RECOVERY_QUIET_S` = 3.0 s (the maximum endpointing delay), the controller redelivers through `session.say`.

**What it does and doesn't do:**
- It sends the already validated text from the first unheard sentence.
- No model call, no reservation for a new analytical turn, no generated reply.

**Bounds (proposed defaults):**

| Bound | Value |
|---|---|
| Automatic recoveries per question (`MAX_AUTO_RECOVERIES`) | 2 |
| Delivery attempts per question, every vehicle counted (`MAX_ATTEMPTS`) | 4 |

**On exhaustion:**
- The question ends `delivery_exhausted`.
- An on-screen notice reads "Lucy couldn't get her answer across by voice. It's shown above."
- What was heard is recorded once.

**What takes precedence:**
- Stop, Wait, a match switch, expiry and End Talk all take precedence: recovery is cancelled and never starts while paused.
- A refused synthesis ends the question; it is never recovered (section 12).

**Evidence:**
- **Real SDK:** three successive cuts end in exactly two `say` recoveries, then `delivery_exhausted`; two analytical calls in all (warm-up + question).
- **Controller and application stack:** synthesis is bounded at (1 + 2) × the answer.

## 6. Partial-delivery accounting and resumption [C]

**Heard evidence.** LiveKit's report for an interrupted handle carries its synchronised transcript (`TranscriptSynchronizer`, the same component RoomIO uses). The released segments of that attempt are walked in order. Only sentences fully covered by the played text count as heard; the sentence cut part-way does not.

**Resumption starts at the first sentence not confirmed heard**, so repetition is favoured over omission and no labelled number or conclusion is skipped.

**Real SDK example:**

| Step | Result |
|---|---|
| A 23-sentence reply is cut at about 2.1 s | The synchroniser confirms 8 sentences |
| "yeah" | Resumes at sentence 9 |
| Outcome | All 23 heard across two attempts; one analytical call; no notice |

**Not regenerated.** The text is never regenerated or reinterpreted to resume. Filler acknowledgements ("Let me pull up your portfolio") are not repeated on redelivery; notices are.

**Recorded once per question, at its terminal outcome:**
- **Heard mark:** the contiguous heard prefix in reply characters, whole sentences only.
- **Wording:** "interrupted here" if any of the answer was playing; otherwise "wasn't spoken".
- **Unconfirmed delivery:** its own notice. It is never represented as heard.

## 7. Stop, Wait and deliberate resumption [C]

| | Stop (phrase or on-screen control) | Wait / Hold on |
|---|---|---|
| Speech | Ends now (the control also calls `session.interrupt()`) | Ends now |
| Owed answer | Kept; its operation finishes and settles; never spoken automatically | Kept, the same |
| "Go on", "carry on", "continue" (and the closed equivalents) | Resumes the kept answer | Resumes the kept answer |
| Acknowledgement, noise, transport callback | Nothing | Nothing |
| Presence check | Short reply; still paused | Short reply; still paused |
| A new substantive utterance | Re-engagement: the kept answer is **not** played; it ends `stopped` (on screen, heard recorded); the new question is admitted normally | Admitted **only if it names Lucy**; then as for Stop |
| Any other speech | — | Ignored: no paid turn, no resumption (`admission: ignored_while_paused`) |

No "Shall I go on?" prompt is spoken.

**Expiry.** At 90 s an owed answer not yet audible ends `expired`; an on-screen notice says so. It never revives. Its operation still settles; that is tested with a late completion after expiry.

**Match switch.** Owed questions end `match_switched`, and the pending follow-up is dropped with a notice. Each operation still completes and is saved to its own match.

**End Talk, disconnection and shutdown.** Every owed question ends `ended`, and recovery is cancelled.

**Observed consequence (owner decision 19.3).** Under the approved Wait rule, Lucy stays in Wait until she hears "go on" or her name. Simulation B, which carried straight on after "Wait.", had 16 later questions ignored, which is correct by the rule. The state shows `paused_wait` with an on-screen instruction, but an owner who forgets would find Lucy unresponsive.

## 8. Follow-ups, overflow and refusal [C]

- **Additions.** A substantive utterance before any of the answer is audible becomes an addition. There is at most **one** pending follow-up, with at most **3** additions and **600** characters.
- **When it runs.** The follow-up is admitted once the original answer has been fully released, or has settled. It is an ordinary analytical turn: its own reservation, frequency guard, C1 context check and approvals. Its analysis can overlap the original's playback; its answer is spoken after the original.
- **Overflow** (a fourth addition, or one that would pass 600 characters, including a single long one):
  - Nothing is kept and nothing is truncated.
  - Lucy says: "I've already got a few points from you to come back to, so I haven't taken that one. Please say it again once I've answered."
  - The same notice is shown on screen.
  - There is no secondary queue and no unexpected paid turn.
- **Refusal** (budget, frequency guard, daily allowance):
  - The original answer is still delivered.
  - Then the refusal is spoken, followed by "So I haven't covered your last point in my earlier answer."
- **Explicit change of intention.** The waiting question and any pending follow-up are superseded; the new question runs.
- **Dropped follow-ups.** A follow-up whose question expired, was switched away from, stopped, ended or superseded is dropped with an on-screen "please ask it again". It never starts a turn on its own.
- **Fewer paid turns.** Run 3's queued follow-ups each discarded a computed answer. Now two follow-ups during preparation give two analytical turns in all, and both answers are spoken (`test_rapid_follow_ups_combine_into_one_follow_up_turn`).

## 9. Real-SDK regression results [C]

**Real-SDK tests:** 21 pass (`test_cp98k2_sdk_harness` 16; `test_cp98k1_sdk_harness` 5 kept).

**The eight K1 characterisation tests were inverted deliberately.** Their defects are corrected, and the mutations (section 13) show each would be caught again:

| K1 characterisation | K2 test |
|---|---|
| D-PLAYBACK and D-STATE | `test_playback_is_bound_and_reported_and_state_returns_to_listening` |
| Orphan by duplicate commit | `test_a_duplicate_commit_still_delivers_the_answer_once` |
| Orphan by acknowledgement | `test_an_acknowledgement_while_preparing_never_loses_the_answer` |
| Acknowledgement cuts Lucy off | `test_an_acknowledgement_during_playback_resumes_the_rest` |
| A follow-up replaces the answer | `test_a_follow_up_before_audio_is_answered_after_the_original` |
| Stop drops the question | `test_stop_while_preparing_keeps_the_question_and_go_on_delivers_it` |
| Missing heard accounting | `test_a_barge_in_records_what_was_heard_once` |
| Binding sensitivity check | Replaced by real binding in every test |

**Not inverted (retained behaviour):**
- the SDK event order;
- the noise control case;
- the AEC warm-up;
- runtime timeline coverage. It now passes with all K2 events: 0 schema misses, 0 dropped fields, no conversation words.

**New real-SDK scenarios:**
- a presence check while preparing;
- an explicit change of intention;
- the Stop control during AEC warm-up;
- Wait ignoring an aside;
- provider failure spoken once with no retry;
- match switch;
- End Talk;
- bounded `say` recovery;
- AEC characterisation.

**Updated existing tests** (old semantics replaced by approved K2 semantics):

| Test(s) | Change |
|---|---|
| `test_cp98b_voice_controller` (8) | A transport cut keeps the question; a pre-audio clarification is a follow-up; an explicit change supersedes; "actually" alone does not; a barge-in after audio records the heard part; a superseded reply offers no card, but a transport cut alone still offers the owed answer's card once; rapid follow-ups combine |
| `test_cp98l1_corrections` | Stop keeps the answer, with two new tests: "go on" delivers it with no new call, and a new question releases it unplayed; a cut alone no longer supersedes; a match switch records on its own match; the wait class |
| `test_cp98l1_simulation` | Card B's two stops are now "Stop." and "Stop talking." |

No safety assertion was weakened: card suppression on supersession, one lock, no stale speech, and the match-switch saving rules are all still asserted.

## 10. Two-word interruption threshold experiment (K2-D1) [C for the harness; not live evidence]

**Setup.** Real SDK, harness only. Each utterance was tested in two contexts: **preparing** (said 1 s into a 3 s preparation) and **playing** (said 1 s into audible playback, after the warm-up). The question then had 7 s to settle. Runtime setting unchanged (`min_words` = 0).

| Utterance | min_words 0, preparing | min_words 0, playing | min_words 2, preparing | min_words 2, playing |
|---|---|---|---|---|
| Yeah / Okay / Exactly / Right | ack: answer delivered | cut at 0.56 s, then resumed (answered) | never reaches Lucy: answer delivered | not paused or cut: Lucy carries on |
| **No** | addition: follow-up turn | barge-in: new turn, old answer partly heard | **lost**: never reaches Lucy | **lost**: Lucy carries on |
| **Stop** | **Stop: paused** | **cut, Stop: paused** | **ignored: answer spoken** | **ignored: Lucy carries on** |
| **Lucy** | presence reply + answer | cut, presence reply, resumed | ignored | ignored |
| **Wait** | Wait: paused | cut, Wait: paused | **ignored** | **ignored** |
| Hang on | Wait: paused | cut, Wait: paused | Wait: paused | cut at 0.56 s, Wait: paused |
| I disagree | addition | barge-in | addition | barge-in (0.56 s) |
| A substantive follow-up | addition | barge-in | addition | barge-in (0.61 s) |
| Noise (no words) | answer kept | paused, resumed, not cut | answer kept | not paused |

**What it shows:**
- With K2 and the current setting, no acknowledgement loses an answer, and every one-word command works.
- `min_words` = 2 would remove the brief cut-and-resume after "yeah". But it would also stop "Stop", "Wait", "No" and "Lucy" from ever reaching the controller while Lucy is preparing or speaking:
  - LiveKit drops a turn that is too short while a speech is current;
  - "No" (a disagreement) would be lost entirely.
- Two-word and longer utterances behave the same under both settings.
- **Responsiveness** (scripted): the voice pause comes 0.56–0.61 s after the utterance starts in both settings. Under `min_words` = 2 a one-word barge-in never pauses at all. These are harness times, not live acoustic or browser latency.

**Recommendation: do not enable `min_words = 2`.** Keep the current setting. K2's owed-answer handling already prevents the losses, and the explicit one-word Stop and Wait stay effective.

**Possible later refinement (not proposed now):** a closed-list exemption, so a short acknowledgement during playback neither cuts nor needs resumption. It would need LiveKit turn hooks and its own review.

## 11. AEC warm-up findings [C for the SDK behaviour]

Unchanged, as approved.

**When it applies:**
- **Session start:** LiveKit ignores voice interruptions for the first 3.0 s of the session's first spoken reply. It is a one-shot timer (`_DEFAULT_AEC_WARMUP_DURATION`).
- **Chat→Talk transition** (`set_mode("chat")`, then `"talk"`): it is not reapplied. The same `AgentSession` continues, and the remaining warm-up stays 0.
- **Renewal** (`lucy.renew`): it is not reapplied. Renewal changes only the handoff, with no SDK call.
- **Reconnection:** **it is reapplied.** LiveKit's `_on_room_io_participant_linked` re-arms it to 3.0 s when the participant links again. This was verified by calling that SDK method in the harness; there is no real room there.

**The on-screen Stop is effective during the warm-up.** The Stop control (`stop_speaking` + `session.interrupt()`) stops the first reply within 0.3 s (harness) while voice interruptions are suppressed.

**Limitation for live evaluation:** after a reconnection, the first 3 s of Lucy's next reply cannot be interrupted by voice. The Stop control still works.

## 12. Financial and persistence integration results [C]

**Application stack** (`test_cp98k2_integration`, 6 tests): `VoiceController` + `TextBridge` + `TextHandler` + the turn engine + `budget` reservations and settlement (in-memory repository) + the real `VoiceMeter` at approved prices. The transport is the worker's synthesis gate (`authorised_text`).

| Check | Result |
|---|---|
| Redelivery after a cut | **1 model call, 1 lookup reservation and 1 settlement**; the exchange saved once (owner + Lucy); one published reply, so no duplicate card or action. The resumed text was covered by the meter before it was sent (`tts_sent` equals the characters voiced). Every synthesis reservation settled once. |
| Duplicate final | No second exchange, call or reservation |
| Refused synthesis | The gate held (≤ the session bound). The question ends `delivery_exhausted`; nothing counted as heard; **no automatic recovery attempted**; no second call; the notice recorded once. |
| Recovery bound | Two `say` recoveries, then exhausted; 1 call; synthesis ≤ 3 × the answer |
| Combined follow-up | An ordinary turn: 2 calls, 2 reservations, 2 settlements, both answers in order |
| Follow-up refused by the Talk frequency guard | The original is delivered, then the guard's notice and "not covered"; no second call or reservation |

**PostgreSQL 16** (`tests/backend/test_backend_cp98_k2_voice`, 2 tests): the real `VoiceMeter` over `PostgresResearchRepository`, as the research worker role.

| Check | Result |
|---|---|
| Redelivered speech | Reserved and settled **exactly once** per reservation. The settled Cartesia characters equal the characters voiced across both attempts. No lookup rows; one analytical operation. |
| A ceiling that covers one block | Synthesis stopped at it (≤ 1,200 characters); the question ends `delivery_exhausted` with nothing heard; every reservation settled; no recovery; one operation |

**New safeguard found while writing these tests (implemented).** LiveKit's transcript is not gated by the voice meter, so it can report text the gate refused as "played". The worker's `refused()` now tells the controller (`on_synthesis_refused`); that attempt counts nothing as heard, and the answer ends without recovery. Without this, a refused redelivery could have been counted as heard, or retried.

**What the application stack cannot show.** It uses a scripted model, so it shows the accounting, not provider cash. Provider reconciliation remains outstanding.

## 13. Mutation results [C]

**Method.** Twelve mutations, each reintroducing a K1 defect or removing a K2 safeguard. Each was applied to the working tree, its targeted tests run, then restored (checksum verified). **12 of 12 are caught.**

| # | Mutation | Caught by | Result |
|---|---|---|---|
| M1 | Reply not bound (D-PLAYBACK back) | real-SDK binding test | CAUGHT |
| M2 | Acknowledgement/duplicate no longer deliver the owed answer (orphan back) | controller "own vehicle" test | CAUGHT *(after strengthening; see below)* |
| M3 | FIFO order alone establishes identity | binding test | CAUGHT |
| M4 | Refused synthesis counted as heard | controller and application-stack refusal tests | CAUGHT |
| M5 | Automatic recovery unbounded | recovery bound test | CAUGHT |
| M6 | Delivery ignores Stop/Wait (both guards removed) | Stop control mid-stream test | CAUGHT *(see below)* |
| M7 | A part-heard sentence counted as heard (omission) | heard-accounting test | CAUGHT |
| M8 | Wait admits asides as paid turns | Wait test | CAUGHT |
| M9 | Follow-up additions unbounded | overflow test | CAUGHT |
| M10 | An expired answer is still spoken | late completion after expiry | CAUGHT |
| M11 | Untrusted identifiers accepted | identifier tests | CAUGHT |
| M12 | A transport cut supersedes the question again | controller tests | CAUGHT |

**M2 survived the first run.** The answer still arrived, a few seconds late, through the automatic `say` recovery, and the tests did not check which path delivered it. The tests now require delivery by the utterance's own vehicle, with no recovery event: the real-SDK duplicate and acknowledgement tests, plus a new offline controller test with no recovery available. The rerun caught it.

**M6 is an equivalent mutant on its own.** Stop is guarded twice: `_deliverable` checks the pause, and `_pause_now` closes the active attempt. Either guard alone stops speech, so removing one is undetectable by behaviour. The mutation removes both, and a new test (the Stop control halts a stream mid-answer, before LiveKit cuts it) catches it. The redundancy is deliberate defence in depth.

**K1's eight mutations** still apply to the code they targeted, and the K1 timeline mutations are covered by the updated timeline tests (M11 here is the K2 strengthening of K1's M4).

## 14. Broader regression and environmental qualifications

**Full offline suite, PostgreSQL 16.**

**Isolation, as the review asked.** The suite was split by file into four shards, each against its own PostgreSQL **instance**: four separate clusters on ports 5432–5435. Separate databases on one server are not enough, because the upgrade-path tests create and drop cluster-wide roles. The timing-sensitive real-SDK files ran afterwards, alone, on an idle machine.

| Run | Passed | Failed | Skipped |
|---|---|---|---|
| Shard 1 (port 5432; includes the PostgreSQL K2 test) | 1,680 | 0 | 1 |
| Shard 2 (5433) | 1,803 | 0 | 28 |
| Shard 3 (5434) | 1,596 | 0 | 4 |
| Shard 4 (5435) | 1,696 | 0 | 28 |
| Real-SDK harness (K2 16 + K1 5), run alone | 21 | 0 | 0 |
| **Total** | **6,796** | **0** | **61** |

**Environmental qualification, stated plainly.** The first attempt at shards 2–4 errored before running any tests, because the three new instances were created with the SQL_ASCII encoding (the driver then returns bytes). They were recreated as UTF-8, like the main instance, and the three shards were rerun in full. There are no failures, and no test needed a serial rerun this time. This is still a sharded local run, not an integrated CI run.

**Skips (61).**
- 57 need a real Supabase Auth server, local harness or signing key. They run in CI.
- 1 needs a real Supabase auth schema.
- 3 need owner-only data or an optional package.

**Lint:**
- `ruff check .`: all checks passed.
- `ruff format --check .`: 1,065 files formatted.

**Not run:** integrated CI (not authorised; recommended after K7).

## 15. Diagnostic coverage and privacy [C]

- **Static coverage:** every literal `event(…)` and `_emit(…)` in `diski9.lucy` is in the schema with declared fields, including the binder's `binding`. The scan now requires the K2 events too.
- **Runtime coverage:** a real-SDK session with admissions, a duplicate, an acknowledgement, a presence check, Stop, the Stop control, mute and Talk off. Written through the real `Timeline`, it has **0 schema misses and 0 dropped fields**, and the file contains none of the spoken words or answer text.
- **Stable identifiers:**
  - the controller's question/turn number (`question`, `admission`, `delivery`, `turn_result`, `turn`, `followup`, `recovery`, `lifecycle`);
  - the attempt number (`attempt`, `delivery`);
  - LiveKit handle ids (`binding`, `attempt`, `speech`);
  - LiveKit item ids (`admission.segment`).
  - These join question → analytical turn → delivery attempt → SDK handle without content.
- **Closed-list reason codes** for:
  - preservation: admission `ack`, `duplicate`, `presence`;
  - cancellation: delivery `cancelled_*`;
  - replacement: supersede `change_of_intention`, `barge_in`;
  - redelivery: attempt vehicle `follow_on`, `recovery`;
  - recovery exhaustion: recovery `exhausted`, outcome `delivery_exhausted`;
  - explicit resumption: pause `resume`;
  - pause and Stop: pause `start` with kind;
  - refusal: outcome `refused`, `lifecycle` `synthesis_refused`;
  - expiry: outcome `expired`;
  - match switching: outcome `match_switched`, `stop_speaking` source;
  - provider failure: outcome `failed`;
  - shutdown: outcome `ended`.
- **Trusted identifiers:** an identifier is accepted only in LiveKit's generator shape (`speech_`/`item_` + exactly 12 lowercase hex digits). The controller's own ids are integers. Adversarial tests reject a sentence, a word-like suffix ("speech_newcastlewin"), wrong length, upper case and other prefixes; the mutation M11 confirms they would catch a loosened pattern.
- **Not logged:** conversation text, interim transcripts, profile content, audio and credentials.

## 16. Unresolved risks and harness limitations

1. **[U] Live behaviour.** All evidence is offline. The real recognition, turn detector, synthesis, WebRTC, browser and model are stand-ins in the harness (as listed in K1 section 7). That is the case even though the harness now uses LiveKit's real `TranscriptSynchronizer`; the synchroniser's pacing is scaled to the harness speech rate. Heard counts in live use depend on Cartesia timing and the browser.
2. **[P] A brief cut-and-resume after "yeah" during playback** (about 0.5 s pause, then a repeated sentence). It is correct and lossless, but may sound slightly unnatural. The owner should judge it live; the closed-list exemption in section 10 is the follow-up option.
3. **[C] Wait persistence** (section 7; owner decision 19.3).
4. **[P] Endpointing and recovery timing.** Recovery waits 3 s of quiet. If the owner's utterance commits later than that, a recovery may start and then be cut by the new turn. That costs one recovery from the bound, never an extra model call.
5. **[U] C3 back-channel gate.** It is still installed and harmless, but K1 showed it never fires. K2 does not depend on it; removing it is a later clean-up.
6. **[C] Integrated CI** was not run (not authorised; recommended after K7).
7. **Not exercised:** the unified panel (K5) and the browser's use of `detail`. The page still uses `state` and `turn`/`playback` as before.
8. **Run 3 open items unchanged:** the six silences' trigger, the 60 ms pair, the two Stop events' source. The schema-v2 timeline would now record each.

## 17. Zero paid activity; no unauthorised change [C]

- **No calls:** no provider, model, LiveKit Cloud, Deepgram, Cartesia or OpenAI call; no live session, launcher run or integrated CI; no credentials read.
- **`min_words`:** the harness experiment changed the setting only inside the harness `build()`. The runtime still uses LiveKit's default (0).
- **AEC warm-up** unchanged.
- **Finance and limits:** no financial limit, ledger record, price, reservation size, model, reasoning effort, provider, region, dependency or migration change. The K6 configuration is not implemented.
- **No K3–K7 work:** no persona, prompt, memory, interface or orb work. The only user-facing words added are the K2 fixed phrases, listed in section 19, item 2.
- **Local databases only:** the PostgreSQL instances used are local test instances in this container, holding no owner data.

## 18. Effort estimates (provisional; reassessed after K2 as required; no elapsed effort recorded)

| Scope | Before K2 | Now | Why |
|---|---|---|---|
| Before the next live evaluation | 45–68 h | **36–56 h** | K2 is done. K3–K5 unchanged; K7 benefits from the harness, the integration stack and the K2 timeline. |
| CP9.8 remaining | 84–134 h | **72–118 h** | — |
| Phase 9 remaining | 130–210 h | **118–194 h** | — |

**Remaining work:**

| Checkpoint | Scope | Hours |
|---|---|---|
| K3 | Personality and communication | 8–12 |
| K4 | Memory | 6–9 |
| K5 | Interface and orb | 8–12 |
| K6 | Financial configuration | 2–3 |
| K7 | Verification and latency | 4–6, plus integrated CI and the live preview |

## 19. Proposed K3 scope and outstanding decisions

**K3 (as approved in the review, sections 4.1–4.6):**
- Restore Lucy Personality v1.0 in full for Chat and Talk, with a behavioural mapping before any shortening.
- A mode-specific communication layer ("text workspace" only in Chat).
- The private local owner profile: restrictive permissions, schema, identity binding, excluded from logs; provider prompts do include it.
- Natural answer shaping by request type.
- Context-sensitive spoken numbers with a referent for every material number, and a lint for unlabelled numbers.
- Talk history 24 messages / 16,000 characters, with a demonstrated worst-case cumulative token bound inside 108,000.
- `selection_value` schema clarity.
- Tests:
  - prompt assembly and order;
  - profile isolation (no logs or diagnostics);
  - token bound;
  - number referents;
  - no regression of collaborative-judgement safeguards.
- **Paid text preview:** a separately authorised, short text-only check of personality quality, proposed after K3 and before K4/K5. Only live use can judge personality.

**Decisions for the owner:**
1. **Accept K2** as an offline checkpoint, subject to review.
2. **Accept the K2 fixed wordings**, or adjust them. They are spoken by Lucy, so they touch personality (K3 may restyle them):
   - "Yes, I'm here." / "…I'm still working on that." / "…What would you like to talk about?"
   - "This one's taking a little longer. I'm still on it." (spoken once at 45 s)
   - the overflow sentence;
   - "So I haven't covered your last point in my earlier answer."
3. **Wait persistence.** Keep the strict rule, where Wait lasts until "go on" or Lucy's name. Or let it lapse after a set quiet period, for example 2 minutes, with nothing retained. Recommendation: keep the rule, and make the on-screen instruction prominent in K5.
4. **K2-D1:** keep `min_words` = 0 (recommended); do not enable 2.
5. **Recovery bounds:** accept 2 automatic recoveries and 4 attempts per question as initial evaluation defaults.
6. **AEC after reconnection:** accept the 3 s non-interruptible window, with the Stop control effective.
7. **Push:** keep all seven local commits (`713048e`, `14cd77f`, `78c9537`, `dd942ab`, `ab10548`, `1f9b814` and the documentation commit after it) local until you say otherwise.
