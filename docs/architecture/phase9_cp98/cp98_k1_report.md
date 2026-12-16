# CP9.8 K1: diagnostics and real-SDK harness — report for independent review

- **Date:** 16 December 2026
- **Prepared by:** Claude Code, for independent review (ChatGPT) and owner decision
- **Authority:** "CP9.8 — Gate L1 Run 3 Independent Review, Revised Financial Configuration and K1 Implementation Authorisation" (owner prompt, 16 Dec 2026), section 11: **K1 only**
- **Status:** **Gate L1 and CP9.8 remain OPEN and NOT ACCEPTED.** K1 is implemented and tested offline. It is not owner-accepted, not live-validated and not closed. Nothing is pushed.

**Labels:**
- **[C]** confirmed: shown by the real SDK in the offline harness, or by code;
- **[P]** probable;
- **[U]** unresolved.

**Evidence scope:** every SDK finding here comes from LiveKit Agents 1.9.1's own `AgentSession`, driven offline. The microphone, recognition, turn detector, synthesis, audio output and turn engine are stand-ins (section 7). A finding about how LiveKit schedules, cancels or pauses speech is real-SDK evidence. A finding about timing in seconds is evidence only about the harness's scripted timing, not about Deepgram, Cartesia, WebRTC or a browser.

---

## Contents

1. Baseline and commits
2. Files changed and why
3. Real-SDK feasibility spike: result
4. SDK event ordering established
5. Defects reproduced
6. Defects and sequences not reproduced offline
7. Harness limitations
8. D-TIMELINE correction
9. Event schemas and privacy verification
10. Identifier and event coverage verification
11. Regression results
12. Mutation results
13. Zero paid activity
14. No ledger, provider or financial configuration change
15. K2 proposal, updated
16. Effort estimates
17. Decisions for the owner

---

## 1. Baseline and commits

| Item | Value |
|---|---|
| Branch | `feature/phase-9-lucy` |
| Remote HEAD (pushed) | `15aee2c` (code identical to `63e72f1`) |
| Local review commits (unpushed, unchanged) | `713048e` (authoritative run 3 diagnostic), `14cd77f`, `78c9537` |
| K1 starting point | `78c9537`, clean working tree |
| K1 commit | the local commit that adds this report (on top of `78c9537`; unpushed) |
| Pinned SDK | LiveKit Agents 1.9.1 (`pyproject.toml` and `uv.lock` unchanged) |
| Migration head | `app_0016` (unchanged) |

"4b0e4d8" never existed. It was a typo for `713048e`, as already recorded.

## 2. Files changed and why

| File | Change | Behaviour change? |
|---|---|---|
| `src/diski9/lucy/voice_timeline.py` | Schema version 2. Per-event field schemas (`SCHEMA`) replace the generic short-code filter. An unknown event is written as `schema_miss` (without its name) instead of vanishing. Adds `seq`, the `misses`/`dropped` counters and K1 summary keys. | Diagnostics only |
| `src/diski9/lucy/voice.py` | New events: `admission`, `supersede` (with cause), `delivery`, `state`. `stop_speaking` gains a `source`; `turn` and `turn_result` gain `turn`, `replied` and `spoken_chars`. Emitter name is positional-only. | Diagnostics only. Every return path, supersession and state change is unchanged. |
| `src/diski9/lucy/voice_worker.py` | Session-event wiring moved verbatim into `watch_session_states` and `install_turn_gate`, so the harness runs the production wiring. New events: `speech`, `agent_state`, `user_state`, the `binding` cross-check in `llm_node`, and a `timeline` header. The Stop RPC and the match switch now pass their Stop source. | Diagnostics only. The reply is still bound to `session.current_speech` (D-PLAYBACK is left for K2). |
| `src/diski9/lucy/sdk_compat.py` (new) | The only place that reads LiveKit's private `_SpeechHandleContextVar`. Version-guarded: any version except 1.9.1 gives `unsupported` and no handle. | Used for the diagnostic `binding` event only |
| `src/diski9/lucy/voice_budget.py` | `_emit` name is positional-only. | None |
| `tests/lucy_sdk_harness.py` (new) | The offline real-SDK harness (section 7). | Test only |
| `tests/test_cp98k1_sdk_harness.py` (new) | 13 real-SDK tests: event ordering, defect reproductions, a sensitivity check and runtime coverage. | Test only |
| `tests/test_cp98k1_timeline.py` (new) | 43 tests: static coverage, privacy, the D-TIMELINE regression, summary and the adapter. | Test only |
| `tests/test_cp98l1_prep.py` | One test encoded the D-TIMELINE behaviour (an unknown event vanishes). It now asserts the new contract: still no content, but a `schema_miss` marker. | Test only |
| `tests/test_cp98l1_corrections.py` | Two source-inspection tests now look in `watch_session_states`, where the unchanged handlers moved. | Test only |
| `docs/architecture/phase9_cp98/cp98_k1_report.md` (new), `docs/product/phase9_decisions.md` | This report; decision rows P9-CP98-RUN3-REVIEW-DECISIONS and P9-CP98-K1. | Docs |

There are no dependency, migration, prompt, persona, financial, limit or provider changes.

## 3. Real-SDK feasibility spike: result

**Feasible, with no dependency change, no network and no provider.** [C]

- `AgentSession` starts without a room.
- `session.input.audio` and `session.output.audio` accept local stand-ins.
- The VAD, STT and TTS plugins are subclasses of the SDK's own base classes.
- The turn detector is a local object implementing the SDK's `_TurnDetector` protocol.

The production pieces run unchanged:
- `LucyVoiceAgent`, including its `llm_node` and `tts_node` and the synthesis gate;
- `VoiceController`, `TurnSpeech` and `UtteranceGate`;
- the worker's session wiring and the C3 back-channel gate.

`session._room_io is None` is asserted, so nothing is published or received.

One fidelity point needed care. The production room output (`_ParticipantAudioOutput`) declares `pause=True`. That switches LiveKit to its "pause, then resume or interrupt" path, so the harness output also supports pause (`FakeAudioOutput(can_pause=True)`). Without it the spike showed different behaviour.

Per scenario, the harness runs in real time, typically 5–15 s. The 13 tests take about 2.5 minutes.

## 4. SDK event ordering established (LiveKit Agents 1.9.1) [C]

**One question:**

| Step | Timing | What happens |
|---|---|---|
| 1 | — | The owner's VAD speech ends; endpointing completes. |
| 2 | — | Final transcript, then `on_end_of_turn`, then `_user_turn_completed_impl`. |
| 3 | synchronous | `_generate_reply` creates the handle, then emits **`speech_created`** (`source="generate_reply"`, `user_initiated=True`). |
| 4 | ~2 ms after `speech_created` | The speech task starts. **`llm_node` runs with `_SpeechHandleContextVar` set to that same handle.** |
| 5 | same moment | **`session.current_speech` is None** inside `llm_node`, because the scheduler has not popped the handle yet. This was observed in every test scenario. |
| 6 | ~0.1–0.45 s after commit | The scheduler sets `_current_speech`; `agent_state` becomes `thinking`. |
| 7 | — | The first text chunk reaches `tts_node`; audio is captured; `agent_state` becomes `speaking`; playback starts and finishes; the handle is done; `agent_state` becomes `listening`. |

**Owner voice while Lucy prepares or speaks** (production pause capability):

1. After `min_interruption_duration` (0.5 s) of VAD speech, `_interrupt_by_audio_activity` takes the **pause** path. The reply is marked paused and `agent_state` becomes `listening`. From then on, `_current_speech` reads None although the handle is still running.
2. If the owner's speech yields a **final transcript with words**, `on_final_transcript` calls `_cancel_speech_pause`. That **interrupts the paused handle** (`agent_activity.py:5723`) **before end-of-turn**, so before the C3 back-channel gate can run.
3. If there are **no words** (noise), the false-interruption timer (2.0 s) resumes the reply.

**AEC warm-up:**
- For the first 3.0 s of the session's first agent speech (`_DEFAULT_AEC_WARMUP_DURATION`), voice activity does not pause or interrupt.
- It is a one-shot: only the first speaking turn of a session.

## 5. Defects reproduced (real SDK, characterisation tests)

Each test asserts today's defective behaviour and says what K2 must make it.

| Defect | Test | What the real SDK shows |
|---|---|---|
| **D-PLAYBACK** [C] | `test_k1_reproduces_d_playback_no_outcome_reaches_the_controller` | The answer plays in full, but `on_playback_finished` is never called: no `turn` event, no timings, no heard record. Cause: `llm_node` binds to `session.current_speech`, which is None at that moment (`binding.match = current_none`). |
| **D-STATE** [C] | same; and the duplicate-commit test | After a spoken answer the controller stays `speaking` indefinitely while LiveKit is `listening`. After an orphaned cancellation it stays `thinking` indefinitely. |
| **Pre-audio orphaned cancellation**, duplicate commit [C] | `..._orphaned_cancellation_by_a_duplicate_commit` | The same words are committed twice while Lucy prepares. LiveKit cancels the pending reply (`delivery = cancelled_before_audio`, `supersede cause = transport`). The controller's duplicate filter admits nothing. The completed answer is never spoken; nothing is synthesised. |
| **Pre-audio orphaned cancellation**, acknowledgement [C] | `..._orphaned_cancellation_by_an_acknowledgement` | "yeah" while Lucy prepares: paused, then interrupted at the final transcript. The C3 gate never runs (`ack_over_speech` is never emitted); the controller ignores the "ack". The completed answer is never spoken. |
| **The C3 back-channel gate is ineffective** [C] (new) | both acknowledgement tests | The gate patches end-of-turn and checks `_current_speech`. LiveKit has already interrupted the reply at the final transcript, and `_current_speech` already reads None. |
| **Acknowledgement cuts Lucy off** [C] | `..._an_acknowledgement_cutting_lucy_off` | "yeah" during playback interrupts the reply mid-sentence and Lucy does not resume. No paid turn is started, which is correct, but the reply is lost. |
| **A follow-up replaces the prepared answer** [C] | `..._a_follow_up_replacing_the_prepared_answer` | The first answer is computed (a paid turn in production) and discarded. The follow-up waits for the room lock (`previous_running = true`), so its latency is the rest of the first turn plus its own. |
| **Stop while preparing drops the question** [C] | `test_k1_stop_phrase_while_preparing_drops_the_question` | `supersede cause = stop_phrase`. The question is not kept. Lucy does not resume by herself (correct per the review's section 3.3). |
| **Missing heard-versus-generated accounting** [C] | `..._missing_heard_accounting_after_a_barge_in` | Barge-in: paused on voice, interrupted at the transcript, the new question answered. The interrupted reply's outcome never reaches the controller, so no "interrupted here" record is made. |
| **AEC warm-up** [C] | `test_k1_first_reply_is_not_interruptible_by_voice_for_three_seconds` | The first reply of a session cannot be paused by voice for 3 s. |

**Control case** [C]: `test_voice_activity_without_words_does_not_lose_the_answer`. Noise with no words pauses the reply, LiveKit resumes it, and the answer is spoken.

**Sensitivity check** [C]: `test_the_harness_detects_a_correct_binding`. When `current_speech` answers with the context-variable handle (a test patch, not a fix), the playback outcome reaches the controller, `binding.match = same`, and the state returns to `listening`. The harness can therefore tell a correct binding from today's.

**Bearing on run 3:**
- **[P]** The six long silences (30–72 s, trigger unrecorded) match the reproduced orphaned-cancellation pattern exactly: a question during preparation, then a short utterance that LiveKit treats as an interruption but the controller does not admit (a duplicate, an acknowledgement or a presence check). The result is no answer and no new turn, so silence until the owner speaks again. This is **not proven for run 3**; its timeline (schema version 1) could not record the trigger. Schema version 2 records it (`admission` outcome, `delivery`, `supersede` cause).
- **[P]** Owner scores of 1 for turn-taking and 2 for acknowledgements are consistent with "acknowledgements cut Lucy off".

## 6. Defects and sequences not reproduced offline

| Item | Status |
|---|---|
| A **wrong** (stale) handle bound to a reply | **Not reproduced** [C for the scenarios run]. In every scenario `session.current_speech` was None at `llm_node` start, never another handle. The review's concern remains a risk for the K2 design (stale handles must not affect a later turn) but was not observed. |
| The exact trigger of run 3's six silences | **[U]** Needs a schema-v2 timeline from a live session. |
| Two admissions 60 ms apart in run 3 (bb8a77ce / 23ab600f) | **[U]** Not reproducible offline: the duplicate filter rejected identical words in the harness. Different recognised words for one utterance cannot be scripted meaningfully. |
| The source of run 3's two `stop_speaking` events | **[U]** Still unknown. Now recorded (`source`: `owner_control` or `match_switch`). |
| Real endpointing, recognition and turn-detector timing | Not exercisable offline (section 7). |
| The provider failure path (`model_failed`) through the real SDK | Not run in K1. The engine stand-in has no failure mode yet; this is planned for K2. |
| Renewal, disconnection and End Talk with a question owed | Not run in K1. The owed-question lifecycle is K2. |

## 7. Harness limitations (what is and is not exercised)

**Real** (LiveKit Agents 1.9.1 and Diski 9 code, unmodified):
- **LiveKit:** `AgentSession` and `AgentActivity` speech scheduling, `speech_created`, the speech-handle context, the `llm_node` → `tts_node` pipeline, endpointing, VAD-mode interruption including pause, resume and the false-interruption timer, user-turn cancellation, AEC warm-up, and the transcription synchroniser.
- **Diski 9:** `LucyVoiceAgent`, `VoiceController`, `TurnSpeech`, `UtteranceGate`, `classify`, the synthesis gate (`authorised_text`), `listening_stt`, and the worker's session wiring and back-channel gate.

**Stand-ins**, so not evidence about the real component:

| Stand-in | What it is |
|---|---|
| Microphone, VAD, STT (`ScriptedMic`) | Speech is scripted as VAD and recognition events with set durations. No audio is recognised; Silero, Deepgram and their timing are not exercised. |
| Turn detector | Answers "finished" (1.0). The pinned multilingual model needs LiveKit's inference process and is not used. Endpointing therefore follows the script. |
| Synthesis | Silent PCM, 4 ms per character (scaled: 250 characters ≈ 1 s). No Cartesia streaming or chunking. Non-streaming, wrapped by LiveKit's `StreamAdapter`. |
| Audio output | Plays in scaled real time with pause support and reports start and finish. It is not WebRTC and not a browser: no echo, no network, no `browser_*` measures. |
| Turn engine (`FakeBridge`) | One turn at a time (a lock, as the room's), a scripted thinking time, and an answer through `sink.reply`. No model, no tools, no ledger, no reservation, no failure modes. Its "single-call answer superseded mid-call still completes and is not given to the sink" follows the real engine's rule. |
| Voice meter | Always listening and always authorising. No reservations are exercised here; the real meter has its own tests. |

**Not exercised:**
- the RPC layer (methods are called directly);
- the room text output and captions to the page;
- the browser;
- the real `TextBridge`, engine, history and persistence;
- PostgreSQL in the harness (it is covered by the regression suite).

Offline tests cannot establish personality quality, real latency or recognition accuracy. Timing figures from the harness describe the script, not the providers.

## 8. D-TIMELINE correction

**Before (schema version 1):**
- `Timeline.event` discarded any name not in a fixed 13-name list, with no trace.
- Six emitted names were lost: `utterance`, `context`, `refusal`, `guard`, `turn_detector` and `backchannel_gate`.

**After (schema version 2):**
- **Schema:** every event name has a field schema in `voice_timeline.SCHEMA` (31 events), and all six lost names are in it.
- **Unknown names:** written as `{"event": "schema_miss", "name": "other"}`. The unknown name is never written, and the miss is counted (`Timeline.misses`) and reported by `summarise` (`schema_misses`).
- **Undeclared fields:** an undeclared field, or a value that fails its check, is dropped and counted (`Timeline.dropped`, a count only).
- **Ordering:** `seq` orders lines written within the same millisecond.
- **Header:** a `timeline` event records the schema version (2), the SDK version, and whether the SDK version is the supported one.
- **Compatibility:** a version-1 file (run 3's) still reads and summarises; this is tested.

**New content-free instrumentation (K1 scope):**

| Event | Records |
|---|---|
| `admission` | Each recognised utterance's outcome at the controller: `admitted`, `duplicate`, `empty`, `stop`, `ack_overlap`, `context_not_ready` or `not_talk`. Also the turn number, a word count, overlap, `previous_running` (queued behind a running turn) and LiveKit's generated message id. |
| `supersede` | `upto` and the cause: `new_turn`, `stop_phrase`, `transport` or `talk_off`. |
| `delivery` | How a turn's speech stream ended: `released`, `cancelled_before_audio`, `cancelled_during_audio` or `owner_stop`. Also the chunks released and whether the engine was still running. |
| `binding` | Per `llm_node`, the handle by the public route (`current_speech`) and by the context variable (via `sdk_compat`), with a match code. |
| `speech` | LiveKit handle created and done (id, source, interrupted). |
| `agent_state`, `user_state`, `state` | LiveKit's states and the controller's published state. |
| `stop_speaking` | Now with `source` (`owner_control` or `match_switch`), the turn, and whether audio had started. |

## 9. Event schemas and privacy verification [C]

**Field types** (anything else is dropped):

| Type | Rule |
|---|---|
| Bounded integer | counts and turn numbers, 0–10⁷ |
| Bounded finite number | seconds −60 to 3,600; US$ 0–1,000 |
| Boolean | — |
| Code | from a closed list; a code-shaped value outside its list is written as `other`; non-code values are dropped |
| Generated identifier | `prefix_alnum`, for example `speech_0b311aee6b1f` or `item_a82740b6d02c`; anything with spaces or punctuation is dropped |

**Tests:**
- **Adversarial values:** every field of all 31 events is fed 11 values: a sentence, a 49-character string, a key-like string, a URL with a token, a dict, a list, NaN, infinity, out-of-range numbers and bytes. Only allowed shapes are ever written.
- **Code lists:** all closed lists are checked to be code-shaped.
- **Identifiers:** free text is rejected; generated ids pass.
- **Runtime privacy:** a harness session through the real `Timeline` writer contains none of the spoken words or the answer text.

## 10. Identifier and event coverage verification [C]

**Static.**
- An AST scan of `src/diski9/lucy/*.py` finds every literal `.event("…")`, `._emit("…")` and `._event("…")` call.
- It checks that each name is in `SCHEMA` and each keyword field is declared.
- Only `turn` uses `**measures`, and those keys are checked against the schema separately.

**Runtime.**
- One harness session exercises: admissions, a duplicate, an acknowledgement, a presence check, Stop, the Stop control, mute and Talk off.
- Through the real writer it gives **0 schema misses and 0 dropped fields**.

**Identifiers.**
- The controller turn number is carried by `admission`, `delivery`, `turn_result`, `turn`, `utterance` and `stop_speaking`.
- LiveKit handle ids are carried by `speech` and `binding`.
- LiveKit message ids are carried by `admission.segment`.
- `seq` and `at` order everything.
- **Gap, for K2:** a reply's handle is not yet joined to its turn number when nothing is spoken (`binding.turn` is null then). K2's binding owns that join.

## 11. Regression results [C]

**Full offline suite, PostgreSQL 16.**
- **Setup:** a local `*_test` database per shard, created empty in this container. No owner or production data.
- **Sharding:** the suite was split by file into four shards to fit the session; the real-SDK harness file ran separately on an idle machine because it is timing-sensitive.

| Run | Passed | Failed | Skipped |
|---|---|---|---|
| Shard 1 | 1,514 | 1 | 28 |
| Shard 2 | 1,884 | 2 | 4 |
| Shard 3 | 1,605 | 1 | 28 |
| Shard 4 | 1,718 | 0 | 1 |
| Real-SDK harness and timeline tests (run alone) | 56 | 0 | 0 |

**The 4 shard failures were environmental.**
- **Which:** three migration upgrade-path tests, and one browser test that shared the machine with them.
- **Why:** the upgrade-path tests create and drop cluster-wide PostgreSQL roles, so parallel shards on one server interfere.
- **Rerun:** all 4 **passed** when rerun serially on an idle machine.
- **Scope:** K1 changes no migration, schema or browser code.

**Net result:** no test fails because of K1.

**Skips (61).**
- 57 need a real Supabase Auth server, local harness or signing key. They run in CI.
- 1 needs a database with a real Supabase auth schema.
- 3 need owner-only data or an optional package: the owner's evaluation football copy, saved research rows, and `livekit-api`.

**Lint:**
- `ruff check .`: all checks passed.
- `ruff format --check .`: 1,058 files formatted.

**Existing voice suites:** all pass.
- Three existing tests were updated deliberately, as described in section 2.
- No assertion about runtime behaviour was weakened.

**Not run:** integrated CI on GitHub. It is not authorised; it is recommended after K7.

## 12. Mutation results [C]

Eight mutations were applied one at a time to the working tree. Each was followed by its targeted tests, then reverted (checksums verified identical afterwards). **8 of 8 were caught.**

| # | Mutation | Caught by | Result |
|---|---|---|---|
| M1 | `utterance` removed from the schema (D-TIMELINE regression) | static coverage | CAUGHT |
| M2 | unknown events silently discarded again | `schema_miss` test | CAUGHT |
| M3 | any string accepted for a code field | privacy test | CAUGHT |
| M4 | identifiers accept free text | identifier and privacy tests | CAUGHT |
| M5 | `delivery` event removed | emitter scan | CAUGHT |
| M6 | match-switch Stop reported as the owner's | Stop source test | CAUGHT |
| M7 | duplicate filter off | harness duplicate-commit test (real SDK) | CAUGHT |
| M8 | reply bound by the context handle (the K2 direction) | D-PLAYBACK characterisation (real SDK); shows it flips when the binding is corrected | CAUGHT |

## 13. Zero paid activity [C]

- **No calls:** no provider, model, LiveKit Cloud, Deepgram, Cartesia or OpenAI call was made.
- **Not run:** no live session, launcher run or integrated CI.
- **Harness:** has no room and no network plugin.
- **Credentials:** no environment file or credential was read.
- **Spend:** zero.

## 14. No ledger, provider or financial configuration change [C]

None of the following were changed:
- `APPLICATION_CEILING_USD`, `MONTHLY_REVIEW_POINT_USD`, `PROGRAMME_MAX_USD` and the session caps;
- `VoiceLimits` (including the 20,000-character synthesis bound);
- the turn reservation;
- prices and the ×1.25 multiplier;
- the daily allowance.

Also unchanged:
- **Ledger:** no ledger row was read, written or modified.
- **Database:** the local PostgreSQL used for regression is an empty `diski9_test` database created in this container.
- **Repository:** no dependency, migration or provider setting changed.

The owner's financial approvals are recorded as decisions for K6, not implemented (row P9-CP98-RUN3-REVIEW-DECISIONS).

## 15. K2 proposal, updated by the review and by K1

K2 keeps the approved direction (review sections 3.1–3.6). K1 sharpens four parts of it.

### 15.1 Playback binding (R1-D1), now evidence-based

- **Primary route:** `speech_created`, a public event that fires synchronously before `llm_node`. Each created, user-initiated handle is queued.
- **Binding:** at `llm_node` start, bind the oldest unbound, not-done handle.
- **Cross-check:** compare with `sdk_compat.context_speech_handle()`. In K1 the two agreed in every scenario.
  - On mismatch, `unsupported` or `unavailable`, delivery becomes "unknown": never "heard", a fail-safe caption, and a `binding` event.
- **Remove** the `session.current_speech` read.
- **Delivery states,** from the bound handle's done callback and the transport's playback events: started / partial / full / unspoken / unknown.
- **Turn join:** join turn number to handle id in the timeline.
- **Tests:** the D-PLAYBACK and D-STATE characterisation tests invert; the sensitivity test becomes the real path.

### 15.2 Owed answers must survive LiveKit's pause-then-interrupt (new K1 finding)

LiveKit interrupts a paused reply at the final transcript, before end-of-turn. A filter at end-of-turn (the C3 gate) therefore cannot protect an answer. K2 must make the controller own the question independently of the transport, as the review requires.

- **Cancellation without a new question.** When LiveKit cancels a delivery and the controller does not admit a new question, the owed answer stays owed. This covers the acknowledgement, presence-check and duplicate cases.
- **Redelivery.** Once the answer is ready, it is delivered through the public `session.say(text)`. That is the already generated text, with **no model call** and no new turn reservation; synthesis is still metered and reserved by the `tts_node` gate. This replaces the earlier "`generate_reply()` after 2 s", which would call the inert `EngineLLM` path.
- **Presence check.** The fixed short acknowledgement is spoken first; the owed answer follows.
- **Acknowledgement during playback.** The cut-off reply resumes as a **redelivery of the unspoken remainder** (sentence-aligned, from the heard-character count), not a regeneration.
- **Stop.** It pauses delivery and keeps the question. Nothing is spoken until the owner's deliberate input. The automatic "Shall I go on?" is **removed** (review section 3.3).
- **Wait / hold on.** It pauses. Resumption needs owner input; the default proposed is any non-acknowledgement utterance or "go on". This is for owner confirmation.

### 15.3 Option to reduce acknowledgement interruptions at source (decision K2-D1, for approval)

- **Change:** LiveKit's `interruption.min_words` (currently 0) could be set to 2 for Talk. A single-word "yeah", "okay" or "Lucy?" would then neither pause nor interrupt Lucy.
- **Cost:**
  - Barge-in would wait for two recognised words, adding perhaps 0.3–0.6 s to the interruption-to-silence measure (target 0.5 s; run 3 median 1.07 s).
  - A one-word "stop" spoken over Lucy would rely on the controller to call `session.interrupt()`.
- **Status:**
  - It is a configuration change only, with no dependency change.
  - Not tested in K1. K2 would measure it in the harness first and report it before enabling.
- **Recommendation:**
  - Implement 15.2 regardless.
  - Treat `min_words = 2` as an optional refinement, decided on harness evidence.

### 15.4 Follow-ups and queued turns

- A continuation or addition during preparation is held. It is answered by **one** combined follow-up turn: question plus additions, at most 3 additions or 600 characters, one pending.
- That turn is an ordinary turn with its own reservation, frequency guard and approvals; it is not exempt.
- The first result is kept as a draft and never spoken as an ordinary reply.
- **Overflow:** a fourth addition, or more than 600 characters, is not truncated silently. Lucy says she has a few points queued and asks the owner to pause. The text is kept as a new pending turn when the current one completes.
- If the follow-up is refused (budget, frequency, daily allowance), the refusal is spoken or shown, and the owed original answer is still delivered.
- **Explicit change of intention** needs an explicit phrase such as "forget that", "never mind", "scrap that", "let's talk about …" or "change of subject". "Actually" or "instead" alone is not enough (review section 3.2).

### 15.5 States, lifecycle and bounds

- **States:** the review's 13 states. Each admitted question gets exactly one terminal outcome. "Thinking" is shown only while an engine task is really running.
- **Bounds:** 8 s "still working", 45 s notice, 90 s expiry, at most one pending follow-up, 3 additions and 600 characters. These are initial evaluation defaults.
- **Late playback:** none after expiry, a match switch or End Talk.

### 15.6 Tests

New harness scenarios for:
- the review's section 7 list, including provider failure (the engine stand-in gains a failure mode), renewal and disconnection while a question is owed, End Talk and shutdown;
- late completion after expiry;
- budget or frequency refusal of a combined follow-up.

Every K1 characterisation test inverts deliberately, with a mutation per fix.

## 16. Effort estimates (provisional; no elapsed effort recorded)

| Scope | Before K1 | Now | Why |
|---|---|---|---|
| K2 | 10–14 h | **12–18 h** | Redelivery through `say()` and remainder resumption; the pause-then-interrupt path; the optional `min_words` evaluation |
| Before the next live evaluation | 43–64 h | **45–68 h** | K2 change; K1 harness reuse saves some K7 effort |
| CP9.8 remaining | 82–130 h | **84–134 h** | — |
| Phase 9 remaining | 128–206 h | **130–210 h** | — |

These are reassessed after K2, as the review requires.

## 17. Decisions for the owner

1. **Accept K1** for independent review, subject to the reviewer.
2. **Approve the K2 design updates** in 15.2: owed answers survive transport cancellation; redelivery of already generated text via `session.say()` with no model call; remainder resumption after an acknowledgement; Stop keeps the question and never auto-resumes.
3. **K2-D1:** whether to evaluate `interruption.min_words = 2` in the harness during K2, enabling it only on evidence and a further report.
4. **"Wait" / "hold on" resumption:** confirm that any non-acknowledgement utterance or "go on" resumes.
5. **AEC warm-up (3 s on the first reply):** leave unchanged (recommended). The browser does its own echo cancellation, and the effect is limited to the first reply.
6. **Push:** keep the four local commits local until you say otherwise.
