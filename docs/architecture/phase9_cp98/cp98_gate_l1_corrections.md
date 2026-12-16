# CP9.8 Gate L1 corrections C1–C6: implementation report and revised readiness proposal

- **Date:** 16 December 2026
- **Prepared by:** Claude Code, for independent review and owner decision
- **Authority:** P9-CP98-L1-CORR-AUTH (owner): corrections C1–C6 with the owner's refinements; Talk guard 45 / Chat 30 on one count; programme maximum US$6.50.
- **Status:** implemented and tested **offline**; committed **locally**; **not pushed**; not reviewed; not live-validated. **Gate L1 remains INCOMPLETE and NOT ACCEPTED.**
- **Not done (not authorised):** no paid or provider call, no live or LiveKit connectivity test, no Gate L1 attempt, no integrated CI, no provider or subscription change, no further limit change, no historical ledger or conversation record touched, no migration, no Stage C/D/F, CP9.9 or CP9.10 work, no deployment or merge.

The diagnosis these corrections answer is in [`cp98_gate_l1_retry_diagnostic.md`](cp98_gate_l1_retry_diagnostic.md) (findings R1–R7).

## 1. Implementation summary

### C1 Match context and conversation continuity (R1)

**What changed:**
- A Talk room now has its own authenticated context channel. The page sends `lucy.context` over LiveKit RPC with `{kind: match | none | pending, fixture_id, seq}`.
- The worker accepts it only from the participant the signed handoff names, and only while that handoff is valid for Talk (`bridge.talk_allowed()`).
- The worker validates the fixture against the stored fixtures, exactly as a typed message's match is resolved. It then acknowledges with `{ok, state, fixture_id, seq}`. Module: `lucy/talk_context.py`.

**Before any spoken turn:**
- Talk does not start listening until the page's selected match (or "no match") is acknowledged. A failure is shown to the owner and Talk does not start.
- Every spoken turn takes an **immutable snapshot** of the context when it is admitted. It runs on exactly that match, or explicitly on none.
- Only `match` and `none` admit a turn. `unset` (nothing acknowledged) and `invalid` (the newest selection was refused) admit nothing: no reservation, no model call. The owner hears why once per context state and always sees it on screen. The bridge itself also refuses a spoken turn without an admitted snapshot (defence in depth).
- `pending` means a match is loading on the page. The turn waits up to 3 s for it to settle, then explains rather than guessing.

**Ordering:**
- An update whose sequence is not newer than the last accepted one is refused as stale. A late message never overwrites a newer selection.
- A malformed update changes nothing.
- An invalid newer selection is refused and **also stops the older match being used**. It is never silently kept.

**Match changes during a turn:**
- The turn keeps its snapshot. Its answer, tool results and saved exchange belong to the match it was asked about.
- Lucy's speech for it stops, as the Stop control does. The analysis still completes and is saved under the original match. The page already says "Lucy answered your question about X…".
- The handler now sets the session's match **inside the owner's turn lock**, so a turn in another room cannot change the match a running turn uses. This also tightens Chat.

**No match:**
- A no-match turn runs with no match: no match-bound tools, nothing saved to any match. It never falls back to an earlier match held in the session.
- Interruption notices go to the turn's own match.

**Renewal and reconnection:**
- After every successful renewal the page re-sends its context with a new sequence number. The worker's context lives with the room.
- A reconnection is a new room, so its context starts `unset` and the page establishes it before listening.

**Persistence and history:**
- Unchanged code paths: finalised exchanges are saved to the week's history for the match.
- The next turn loads the match thread's window under the existing ownership and retention rules.

**Read-only Gate L1 fixture check (new):** `live_session fixture-check --home Brentford --away Newcastle`.
- It opens the evaluation football store copy read-only and reports, for each matching upcoming fixture:
  - the research state;
  - whether the Power and Tempo tool is offered;
  - whether it returns values for both teams.
- It makes no provider or API-Football call and writes nothing.
- It has not been run on the Mac yet (step C in section 8).

### C2 Turn detection (R2)

**Early registration:**
- With Talk switched on, `worker.run` calls `voice_worker.prepare_worker(server)` **before** `AgentServer` starts.
- This imports the pinned local detector, which registers its runner, so LiveKit creates the inference process.
- It also sets `prewarm` as the job-process setup function, which loads Silero VAD once per process instead of on the event loop at Talk start.
- If the detector cannot be prepared, the worker refuses to start with Talk on.

**Talk start fails closed:**
- The runner must be registered and `LIVEKIT_REMOTE_EOT_URL` must be unset: no remote end-of-turn service, D8 stays local. The launcher already strips every `LIVEKIT_*` variable from the owner's shell.
- The job's inference executor must exist.
- One probe prediction on fixed synthetic text must succeed through the room's own detector.
- Otherwise Talk is "unavailable" with the reason `turn_detector` and Chat continues.

**During a session:**
- The detector is `GuardedTurnDetector`, the pinned `MultilingualModel` with a guard.
- A failed prediction is answered "not finished" (0.0). LiveKit then waits the maximum endpointing delay (3 s) instead of committing at a 0.5 s pause, the R2 fragmentation.
- The owner is told once on screen.
- Three failures in a row stop Talk (`turn_detector`). This prevents runaway paid turns.

**Preflight (`--voice`):** a self-check loads the real model from this machine's files (never downloading) and confirms it separates a complete question from an unfinished one.

### C3 Conversational frequency and back-channel handling (R3)

**One owner-level count:** lookup reservations of every channel and activity in the rolling 600 s.

**Two admission thresholds:**

| Reservation | Admitted while the aggregate count is below |
|---|---|
| A spoken Talk turn, and a fact-check made inside one | **45** |
| A Chat turn, a fact-check or an assessment | **30** |

Chat and Talk are therefore never separate allowances. The aggregate never passes 45, and Chat is refused once the aggregate reaches 30, however that count was reached.

**What counts:**

| Reservation | Counts? |
|---|---|
| Settled `not_sent`: definitively never dispatched, nothing charged | No |
| Unsettled | Yes |
| Settled reported (including a reported charge of zero) | Yes |
| Settled with unknown usage | Yes |
| Settled as abandoned | Yes |

Dispatched calls are never excluded because their cost happened to be zero.

**Where it lives:**
- `Reservation.channel` ("text" or "voice") is recorded in the reservation row only for voice. Text rows are byte-for-byte as before.
- An unknown channel fails closed.
- Profiles `dev`, `private` and `beta` carry `talk_runaway_max_calls: 45`. The code default remains historical (None means Talk uses the Chat threshold).
- `LUCY_TALK_RUNAWAY_MAX_CALLS` is a trusted server setting. The launcher strips `LUCY_*` from the owner's shell.

**Resume time:** a refusal carries `resume_at`, the moment the count next falls below the threshold that refused it. The reply JSON includes it.

**Spoken once:**
- The first refusal in a restriction period is spoken in minutes ("…in about 10 minutes"). It never gives a clock time, because of time zones.
- Later refusals before the resume time are shown on screen only, with the resume time in the owner's local time.
- Refusals reserve and charge nothing.

**Back-channel handling** (`lucy/utterance.py`): a deterministic classification against closed lists of whole utterances. There is no paid classifier and no length or question-mark rule.

| Class | Examples | While Lucy speaks or prepares | Otherwise |
|---|---|---|---|
| `ack` | "yeah", "mm-hmm", "right", "got it", "fair enough", simple repetitions | She carries on (no turn) | An ordinary turn (for example, an answer to her question) |
| `continue` | "go on", "carry on", "keep going" | She carries on | An ordinary turn: she continues from the history and its "interrupted here" record |
| `stop` | "stop", "wait", "hold on", "hang on", "one second" | She stops and listens; no paid turn | No paid turn |
| `turn` | everything else: anything with "?", "no", "yes", "I disagree", "which team?", "yeah but…", "yeah right" | Takes the turn | Takes the turn |

**How "she carries on" works:**
- LiveKit 1.9.1 already pauses Lucy's audio on voice activity and resumes it if the interruption proves false.
- The gate (`install_backchannel_gate`) answers LiveKit's end-of-turn hook with "not a turn" for an `ack` or `continue` utterance while a speech is current and not interrupted. This is exactly LiveKit's own path for an interruption below its minimum word count, so the paused speech resumes and nothing is lost.
- Voice activity alone **no longer supersedes** the running turn, because it may be only "yeah". The turn is superseded when the owner's words are admitted as a new turn, or when the transport cuts the reply off.
- If the gate cannot be installed (an SDK shape change), the controller still starts no paid turn for an acknowledgement that overlapped Lucy. A timeline event records whether the gate was installed.

### C4 Live transcription and progressive response (R4, R5)

**Captions:**
- `lucy_talk.js` renders LiveKit's existing `lk.transcription` streams. These are the Deepgram interim/final results and Lucy's text synchronised to playout, both already produced. There are no extra provider calls.
- **The owner's words:** one caption per segment, provisional (dimmed) while speaking, replaced in place with each interim, then final.
- **Lucy's words:** her stream is drawn chunk by chunk as LiveKit releases it in step with her audio.

**Final reply:**
- Lucy's final reply for a spoken turn (`lucy.reply`, channel `voice`, now with a `turn` number) is **held** until that turn's playback has finished or been cut off. The worker's state now carries `{turn, playback: done | interrupted}`.
- It is then drawn in the conversation from the saved history, with cards and structured details as before. That exchange's captions are removed, so nothing appears twice.
- A superseded reply is not held. A reply with nothing spoken is released once Lucy is quiet. There is a hard cap of 120 s.

**Interruption:**
- Lucy's caption keeps only what was heard, marked "interrupted".
- The conversation shows the saved reply with the existing "interrupted here" record: the heard-versus-generated policy, unchanged.
- The full generated answer is never put in the caption.

**Trust and lifetime:**
- Only the current room's agent identity and this browser's own identity are accepted. Anything else, or any stream after the room ended, is ignored.
- A late interim never reopens a final caption.
- Captions are cleared at End Talk.
- They live in page memory only: not stored, not logged, not sent anywhere.

**Notice line:** the Talk panel gained a notice line (context, frequency and detector notices) and a caption area. CSS only; no new dependencies.

### C5 Timing instrumentation (R6)

Server marks now come from the session's own events as well as message metrics:

| Mark | Source |
|---|---|
| Owner speech end | `user_state_changed` speaking→listening, wall clock |
| Commitment | the turn's start in `llm_node` |
| Model processing | `engine_start` → `engine_done` |
| First generated audio | `agent_state_changed` → speaking |
| Playback stopped | the transport's interrupted playback report |

Measures, each named for what it is:
- `commit_delay_server_s` (detection and commitment);
- `engine_s`;
- `first_substantive_release_proxy_s` (text released to synthesis: a proxy);
- `first_audio_server_s`;
- `playout_end_server_s`;
- `interruption_server_s`.

Browser-audible times stay the separately labelled `browser_*` probe. No server figure is presented as audible. Latency targets and exceptions are unchanged. The retry's figures remain confounded, not acceptance evidence.

### C6 Reconciliation presentation (R7)

**Cap and checks:**
- `reconcile` prints the session's own authorised cap from its record (US$2.50 for Gate L1), never the US$3.00 constant.
- It lists every failed check by name and kind:
  - **financial:** reservations settled; within the session cap; within the programme maximum;
  - **functional:** charged exchanges saved; Your View consistent;
  - **diagnostic:** timeline versus ledger, never failing.

**Verdict:**
- The final line keeps settlement apart from functional acceptance. For example: "FINANCIAL: SETTLED within every limit. FUNCTIONAL: CHECK FAILED (see above). Not reconciled."
- Charged-but-unsaved exchanges are still counted and reported with their amount.

**Records:** no historical record or ledger row is read differently or rewritten. A test re-reads the retry's figures and they reconcile financially but not functionally, as before.

### Programme maximum

`PROGRAMME_MAX_USD` is now US$6.50 (P9-CP98-L1-CORR-AUTH). Against the recorded spend of US$3.595470, US$2.904530 is left.
- A US$2.50 Gate L1 fits, if separately authorised and preflight passes.
- That would leave US$0.404530: **not** another full retry.
- Every other limit is unchanged (section 5).

## 2. Deviations from the approved approach

1. **Spoken "stop"/"wait" are handled locally with no paid turn.** The instruction required these commands to stay effective. They interrupt as before, and Lucy then listens rather than answering "stop". This saves a paid turn and needs no model.
2. **A match change during a turn stops Lucy's speech for that turn but not its analysis.** The authorisation required only correct association. Silencing an answer about the previous match seemed the least surprising. The answer is still saved to its match.
3. **Voice activity alone no longer cancels the running turn (C3).** This is needed so that "yeah" can be passed over. A real barge-in is still superseded, by the admitted utterance or by the transport's cut-off, but up to one endpointing delay later than before. In that interval a turn that was still thinking may make one more model call. That call is inside its reservation and settled as usual.
4. **The back-channel gate hooks LiveKit's end-of-turn method on the session's activity object.** That is not a public extension point.
   - It mirrors LiveKit's own min-words path.
   - It is pinned to 1.9.1 by a test that checks the hook's source.
   - It degrades safely if the shape changes.
   - LiveKit's public alternatives cannot do this: `min_words` would also suppress "stop" and "why?", and the adaptive detector is remote.
5. **`resolve_context` validation for Talk:** a stored fixture that cannot be resolved is refused (state `invalid`). Chat, by contrast, sends a match that is resolved later. Behaviour for a valid match is identical.

## 3. Test results and mutation evidence

All offline. The PostgreSQL tests used the disposable local test cluster. The configuration is the launcher's evaluation profile (`LUCY_LIMITS_PROFILE=dev` through `BudgetConfig.from_env`), not the permissive code default.

**New tests:**

| File | Tests | Covers |
|---|---|---|
| `tests/test_cp98l1_corrections.py` | 99 | C1–C6 (see below) |
| `tests/test_cp98l1_captions_browser.py` | 1 browser scenario | C1 and C4 in Chromium |
| `tests/test_cp98l1_simulation.py` | 5 | Revised Gate L1 simulations (section 6) |
| `tests/backend/test_backend_cp98l1_guard.py` | 4 | Guard on real PostgreSQL |

`tests/test_cp98l1_corrections.py` covers:
- **Context:** ordering, stale, malformed and invalid updates; pending and settled; immutability.
- **Real handler:** selected match, saving and history on the real handler; fixture-specific Power and Tempo through a spoken turn; explicit no-match; a match change mid-turn; no turn before the context is known; renewal.
- **Guard:**
  - the one-count, two-threshold boundaries;
  - never-dispatched reservations not counted, versus zero-cost dispatches still counted;
  - the resume time;
  - fact-checks inside spoken turns;
  - unknown channels;
  - the guard through the real engine (spoken once, then on screen);
  - Chat after heavy Talk;
  - the evaluation profile's daily limit.
- **Utterances and gate:** classification of 45 utterances; the stop command; overlap acknowledgements; "yeah" as an answer; the gate's behaviour, error safety, the SDK shape, and the pinned 1.9.1 source.
- **C2:**
  - registration before the server starts (subprocess);
  - the SDK's executor rule;
  - `worker.run` ordering;
  - remote end-of-turn refused;
  - detector health;
  - failed prediction answered "not finished";
  - the **real model** preflight self-check;
  - the **real model through LiveKit's own `InferenceProcExecutor`** (spawned process, as the worker creates it).
- **C5/C6:** timings, reconcile wording and cap.
- **Fixture check:** read-only, with no network.

The real-model detector test separated the following synthetic sentences without failure:

| Unfinished (all below the model's 0.011 English threshold, so LiveKit waits) | Complete (all above it) |
|---|---|
| "What do Power and Tempo say about Brentford against" | "…against Newcastle?" |
| "I think the thing about Newcastle is that" | "I disagree." |
| "So if we look at the" | "Tell me about the tempo rating for this match." |
| "Could you compare the two teams and" | "Why do you rate Newcastle higher?" |

The model files were fetched from the public model host into this container, as `download-files` did on the Mac in Stage B. This was not a provider call.

The browser scenario covers:
- context acknowledged before listening;
- owner caption provisional, then replaced in place, then final;
- a late interim ignored;
- Lucy's caption progressive;
- the reply held while she speaks, then drawn once, with captions removed;
- an interrupted caption keeping only the heard part, marked;
- superseded and quiet replies;
- the resume-time notice;
- foreign identity and segment-less streams ignored;
- match change, loading and refusal ordering;
- renewal re-confirmation;
- End clearing captions and ignoring late streams;
- nothing new in local or session storage;
- no caption text in console output.

The PostgreSQL guard tests cover:
- Talk admitted to 45 and Chat to 30 on one count, with the resume time;
- 40 `not_sent` reservations not counted while 29 zero-cost dispatches are;
- unsettled reservations counted;
- the window rolling on.

**Stage B tests updated for the deliberate changes:**
- The voice controller and worker harnesses now establish the match through the context channel. The old worker test set `session.active` by hand; it now proves C1 through the real validator.
- Two interruption tests now model a real barge-in: voice activity plus the transport's cut-off. A new test shows voice activity alone no longer cancels a turn.
- The browser test expects `lucy.context` before `lucy.set_mode`.
- The programme figures moved to the current position under US$6.50.

**Regression** (separate runs, not summed):

| Run | Result |
|---|---|
| Offline: every `test_cp9*`, `test_c3*`, `test_lucy*`, `test_research*` and `test_match_research*` file (90 files, including all browser tests) | **1,957 passed, 3 skipped, 0 failed** (9 min 57 s) |
| PostgreSQL: every backend file for research, Lucy, C3-M, CP9.x, budget, conversation and voice (40 files) | **355 passed, 1 failed**, then 9 of 9 passed after the fix |
| After formatting: the new and changed CP9.8 files | **293 passed** |

The three offline skips are the known environment-dependent ones:
- saved research rows only on the Mac;
- optional `livekit-api`;
- the owner's evaluation football copy.

The one PostgreSQL failure was an existing launcher test that looked for the old generic "CHECK:" line. It now expects the named check (C6, intended). Integrated CI was not run (not authorised).

In this container only the multilingual detector model was fetched. LiveKit's inference process also initialises the unused English-only runner and logs that its file is missing. The multilingual runner is unaffected, and Lucy uses only that one. The Mac downloaded both in Stage B.

**Mutation checks:** 17 targeted mutations of the most consequential safeguards, each run against its tests; **17 of 17 detected**.

| # | Mutation | Detected by |
|---|---|---|
| M1 | Spoken turn ignores the context match | selected-match/history test |
| M2 | Stale context accepted (`<=` → `<`) | ordering test |
| M3 | Invalid selection keeps the older match | ordering test |
| M4 | No-match falls back to the session's match | no-match test |
| M5 | Bridge runs a turn without an admitted context | bridge refusal test |
| M6 | Worker starts without registering the detector | `worker.run` ordering test |
| M7 | A failed prediction commits at once (1.0) | failed-prediction test |
| M8 | Chat admitted against the Talk threshold | two-threshold test |
| M9a | `not_sent` still counted (in memory) | never-dispatched test |
| M9b | `not_sent` still counted (PostgreSQL) | PostgreSQL never-dispatched test |
| M10 | Resume time off by one | resume-time test |
| M11 | Refusal spoken every time | spoken-once test |
| M12 | "Stop" passes over speech | command test |
| M13 | Captions accepted from any participant | browser test |
| M14 | Voice replies not held | browser test |
| M15 | Reconcile ignores functional failures | reconcile test |
| M16 | Interrupted caption replaced by the full reply | browser test |

**Static checks:** `ruff check` and `ruff format --check` clean on every changed file; `git diff --check` clean; a secret-pattern scan of the diff and new files found nothing.

## 4. Remaining limitations and risks

1. **Nothing here is live-validated.** Real recognition timing, LiveKit's synchronised captions, the pause-and-resume over "yeah", and real browser audio are verified only offline.
2. **Pause on acknowledgement.** After an acknowledgement over Lucy's speech, LiveKit resumes her audio after its false-interruption timeout (default 2 s), so there is a short hiccup. Tuning is Stage C.
3. **Gate fallback.** If the gate is not installed, an acknowledgement that LiveKit commits as a turn cuts Lucy off, and she does not resume. No paid turn is started, and her reply is on screen. Advanced recovery is Stage C.
4. **Daily limit (existing safeguard, unchanged; owner decision needed).**
   - The launcher's `dev` profile counts conversation turns in the daily lookup limit: 40 per day (Africa/Johannesburg), Chat and Talk together.
   - In a long Gate L1 session the 41st paid turn of the day is refused (`daily_limit`) before the 45-turn guard is reached.
   - The test card's 32 turns fit, provided no other paid conversation happens that day.
   - It is not changed, because that is not authorised. Options:
     - keep it (recommended for Gate L1: it is an additional cap on exposure); or
     - authorise a change.
5. **Power and Tempo for Brentford v Newcastle** on the Mac remain unverified until `fixture-check` passes there.
   - The tool needs a research state of A, B or C for the fixture, and values for both teams.
   - If the match has kicked off or left the resolver's window, the check reports no upcoming fixture.
6. **Talk refuses a match it cannot resolve.** Chat would accept it and treat it as facts-only.
7. **Deprecated detector (D8).** The pinned detector is deprecated by LiveKit. The guard and preflight check reduce, but do not remove, the debt.
8. **Proxy timings.** The first-substantive measure remains a release proxy. Browser timings remain approximate.
9. **Test-order debt** (P9-CP98-TESTORDER-DEBT) is unchanged. The new tests are order-independent.
10. **Recognition accuracy.** The 90% recognition-accuracy requirement remains outstanding.

## 5. Financial and security controls: unchanged

**Financial limits, all unchanged:**
- US$20 monthly ceiling and US$16 review point;
- US$3 general session maximum;
- US$0.30 turn reservation, 108,000 input / 2,400 output, 4 calls, 6 tools;
- approved voice prices and ×1.25;
- reservation before dispatch, atomic settlement, conservative unknown-usage charging, full overrun charging;
- connection-time recognition blocks and synthesis authorisation before dispatch;
- the open-voice-reservation limit;
- the in-flight limit;
- the daily limit (see 4.4);
- the session lock, month guard and foreign-process checks;
- the programme preflight, now against US$6.50.

**Authority and access, all unchanged:**
- owner authentication, entitlements and signed handoffs, with renewal re-checks;
- B1 claim and lease;
- B2 click-to-confirm;
- read-only portfolio;
- no user-initiated API-Football call and no automatic paid research.

**Data handling:**
- Finalised exchanges only are persisted. Interim transcription is ephemeral, in page memory.
- No raw audio, no browser storage, no transcript logging, no provider retention change.

**Threshold changes:** the only threshold changes are the owner-approved Talk guard (45 on the shared count) and the programme maximum. The timeline stays content-free: context events carry state codes only, never a fixture or words.

## 6. Revised Gate L1 simulations

**Setup:** the real stack (controller, bridge, handler, engine, `budget.check`, in-memory ledger) and a real `VoiceMeter` at the approved prices, on one controlled clock.
- Profile: the launcher's `dev` evaluation profile.
- Session ceiling: month-to-date + US$2.50.
- Usage: the Stage B planning figures per call.

| Run | Script | Paid turns | Refused | Peak in any 600 s | Charged (voice) | Saved |
|---|---|---|---|---|---|---|
| A | Gate L1 card: 22 prompts + 10 cut-ins, 12.0 min | 32 | none | 28 | US$0.876624 (0.345174) | 32/32 |
| A-fast | same, brisk, 8.3 min | 32 | none | 32 | US$0.830789 (0.299339) | 32/32 |
| A-fast, old shared 30 | same | 30 | `runaway_guard` × 2 | 30 | US$0.782427 | 30/30 |
| B | 40 natural utterances, 10.8 min: 24 questions, 4 short substantive, 6 acknowledgements over speech, 2 stop/wait, 4 barge-ins | 32 | none | 30 | US$0.837862 (0.324962) | 32/32 |
| C | abnormal: 70 utterances in 5.8 min | 40 | `daily_limit` × 30 | 40 | US$0.932832 | 40/40 |
| C′ | same, daily limit lifted for the check | 45 | `runaway_guard` × 25 | 45 | US$0.874926 | 45/45 |
| D before | retry replayed with R2 fragmentation (69 fragments), old shared 30 | 30 | `runaway_guard` × 35 | 30 | US$0.630698 | 30/30 |
| D after | the same 39 utterances whole, with the gate | 34 | none | 34 | US$0.684642 | 34/34 |

**How to read it:**
- Natural conversation is accommodated: no refusals, every exchange saved to the selected match, every charge far below the cap.
- In B, the 6 acknowledgements and 2 stop commands started no paid turn.
- Abnormal activity is still refused: in C by the existing daily limit first, in C′ by the 45 guard, with the refusal spoken once.
- Nothing ever passes the cap.
- A-fast shows why the Talk threshold matters: at a brisk pace the card itself crosses 30 in ten minutes.
- The figures are ledger-equivalent estimates from planning usage. Actual provider charges are typically lower (the retry was about US$0.30 actual against US$0.68 ledger).

## 7. Updated effort estimates (indicative, inclusive, not additive)

| Scope | Remaining |
|---|---|
| Review fixes, push, Mac update, fixture check and preflight | 1–3 h |
| CP9.8 (Gate L1 re-run and acceptance; Stages C, D and F) | 22–38 h |
| Phase 9 | 64–104 h |

This session's elapsed effort was not timed, so none is claimed.

## 8. Proposed Mac update, preflight and evaluation instructions

All only after independent review **and** the owner authorises the push. The exact commands, pinned to the reviewed commits, will accompany that authorisation. The procedure:

- **A. Guarded update:**
  - Fetch the branch.
  - Refuse unless the fetched head is the reviewed commit and descends from the Mac's checkout.
  - Fast-forward only.
  - Confirm `src/`, `pyproject.toml` and `uv.lock` are identical to the reviewed code commit.
  - There are no dependency changes: `uv.lock` and `pyproject.toml` are unchanged, so no `uv sync` is needed. Keep `--no-sync` and the `server` extra as before.
- **B. Offline confidence on the Mac:** the new offline tests (no network, no provider): `tests/test_cp98l1_corrections.py`, `tests/test_cp98l1_simulation.py`.
- **C. Read-only fixture check:** `uv run --no-sync python -m diski9.lucy.live_session fixture-check --home Brentford --away Newcastle`. It must print `READY`.
- **D. Preflight:** `… live_session preflight --voice --cap 2.50`. This now includes the local turn-detector self-check. Expected programme figures: US$3.595470 spent, US$2.904530 left, effective allowance US$2.50.
- **E. Gate L1:** only on separate owner authorisation.
  - Start with the same launcher (`start --voice --cap 2.50`).
  - Select Brentford v Newcastle **before** Start talking.
  - Watch for the context acknowledgement and live captions.
- **F. Reconcile** afterwards. The verdict line now separates financial from functional checks.

The test card's checks for this run, in addition to all agreed Gate L1 objectives:
- **Match and data:** the selected match is known; Power and Tempo are retrieved for both teams.
- **Continuity:** a follow-up relies on the previous answer.
- **Turn detection:** a sentence with a natural mid-sentence pause gives one turn.
- **Acknowledgements and commands:** "yeah" over Lucy lets her carry on; "stop" stops her; "why?" is answered.
- **Captions:** the owner's words appear progressively; Lucy's appear with her voice; an interrupted caption keeps only what was heard.
- **Guard and saving:** no `runaway_guard` refusal in natural use; reconcile shows the saved exchanges.

## 9. Commits

These are local and not pushed. The exact identifiers are in the report message, because this file cannot contain its own commit hash.

- Remote `feature/phase-9-lucy` is at `63c9610`: the diagnostic report and decision rows, pushed under P9-CP98-L1-CORR-AUTH. There was no CI (`[skip ci]`).
- The corrections are in one code commit, followed by this documentation commit.
