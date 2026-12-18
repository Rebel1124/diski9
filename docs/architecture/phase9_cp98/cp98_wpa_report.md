# CP9.8 WP-A: measurement integrity (implementation and offline validation report)

**Status:** implemented and tested offline, **not committed** (awaiting owner review). No paid call, provider change, push or CI. Gate L1 and CP9.8 remain OPEN.
**Base:** `f3fb907` (documentation commit on top of the evaluated baseline `02e41ba`).

## 1. What changed

| File | Change |
|---|---|
| `src/diski9/lucy/voice.py` | `TurnTimeline` with two explicit clock domains (`clock` monotonic for durations, `wall` for LiveKit correlation; `mark_wall` for external times; gaps never cross domains); null-reason codes; utterance-specific speech end (`_own_speech_end`, `note_speech_start`, `note_speech_end`, late `after_commit` speech end); follow-up attribution from the last addition's own speech end; combined-delivery attribution (one first audio, the rest `shared_with`); interruption closed by `playback_stopped` within a 5 s window; settled `heard` event after late playback reports; detector prediction attached per commit. |
| `src/diski9/lucy/voice_worker.py` | `llm_node` timeline monotonic + wall, LiveKit's `stopped_speaking_at` recorded as wall; speech start/end routed through the controller; `EndpointingProbe` fed by the guarded detector (probability, threshold, inference time; path derived by the SDK's own rule); start-up probe prediction discarded. |
| `src/diski9/lucy/voice_timeline.py` | Schema: new turn fields (attribution, endpointing, `null_reasons` as validated codes), `endpointing` event, `question` phase `heard` with `fixture`/`while_speaking`/`reports_pending`, browser `turn` link and `barge_not_stopped_s`; summary adds commit delay, engine time, after-commit lag, follow-up deferral, endpointing paths, null-reason counts, shared deliveries, late heard counts. |
| `src/diski9/app/lucy_static/lucy_talk.js` | Barge probe rewritten as a pure step on one browser clock: starts only when the owner is loud while Lucy is loud now (also if the owner was already speaking); stops at Lucy's silence, or is reported as `barge_not_stopped_s` (3 s bound); every browser measure carries the newest turn id the worker sent. |
| `tests/test_cp98wpa_measurement.py` (new, 28) | Controller, timeline, schema, summary, probe and Chromium tests. |
| `tests/test_cp98wpa_sdk.py` (new, 3) | Real pinned LiveKit AgentSession (offline harness). |
| `tests/test_cp98l1_corrections.py` | One assertion: `k in tl.marks` → `tl.has(k)` (the speech end is now a wall-clock mark by design). |

## 2. Root causes addressed

| Defect (18 Dec) | Cause | Now |
|---|---|---|
| RC2: 21–118 s commit delays (9 turns) | LiveKit commits on a mid-speech final; its metrics then carry no speech end; `_admit` fell back to the previous utterance's end | Fallback only if the owner is not speaking and the end follows the latest start; otherwise null `admitted_while_speaking`, and the utterance's own end later gives `speech_end_after_commit_s` |
| Follow-ups: null first audio | Monotonic controller timeline vs wall-clock speech end | Explicit domains; follow-up measured from its last addition's own end (`followup_deferral_s`); commit delay null `deferred_follow_up` |
| Combined delivery: one time stamped on all questions | `first_audio` marked for every question in the attempt | Only the lead question; others `shared_with` + null `shared_delivery` |
| Interruption measure always null | `playback_stopped` never marked; interrupt time (wall) put on a monotonic timeline | Interrupt recorded as wall; stop marked when playback ends within 5 s of an interruption over audio; otherwise null `playback_not_stopped` / `no_audio` |
| Terminal heard written before the report | Terminal event emitted at switch time | Terminal carries `reports_pending`; a `heard` event gives the settled count after reports (bounded 3 s) |
| Browser barge: 0 samples | Barge started only if the owner was silent before and Lucy "audible" (incl. silence tail); stop could be an unrelated later silence | See §1; bounded; linked by turn id |
| Why the detector committed early: unknown | Not instrumented | Probability, threshold, path (`min_delay`/`max_delay`/`no_prediction`/`failed`), prediction age per turn; `endpointing` events |

## 3. Before and after (reproductions)

- Turn-20 shape (offline controller, stale end 21.2/32.4/52.5/117.8 s): before, commit delay = stale value; after, null with `admitted_while_speaking`, lag 0.011 s recorded when the end arrives.
- **Real SDK:** a final transcript 0.8 s into 3 s of speech makes LiveKit 1.9.1 commit while the owner is speaking (the live pattern). After: null commit delay with reason, `speech_end_after_commit_s` ≈ 2.2 s, no measure taken from the earlier exchange (which was > 6 s earlier).
- A genuine 12 s delay is recorded as 12 s (no magnitude-based rejection).
- Combined delivery: lead question has first audio and attempt id; follow-up `shared_with` = lead.
- Browser: genuine barge 280 ms; owner already speaking 380 ms (previously never measured); speech in Lucy's silence tail: none; Lucy carrying on: `barge_not_stopped_s` 3.0.

## 4. Tests and results

- WP-A tests: 28 + 3 real-SDK, all pass.
- CI-equivalent full suite (no voice extras, 4 local PostgreSQL 16 shards, 386 files): **7,063 passed, 81 skipped, 0 failed**.
- Full-SDK environment (LiveKit Agents 1.9.1 + PostgreSQL), all CP9.7, CP9.8 and WP-A suites: **1,187 passed, 1 skipped (owner-Mac-only fixture), 0 failed**.
- First regression run found 3 failures, all from WP-A itself, all fixed: two tests build the detector without `__init__` (the probe lookup is now optional); one asserted the old storage of the speech end.
- `ruff check .` clean; `ruff format --check .` clean after formatting the changed files (whitespace only), followed by a 245-test rerun of the affected suites (all pass).

## 5. Mutation results

19 of 19 caught: stale fallback restored; end-before-start accepted; cross-domain subtraction; LiveKit end on the monotonic clock; first audio on every combined question; follow-up from the controller's latest end; late end not applied; follow-up delay reported as detection; settled heard removed; playback stop never marked; stop window removed; interrupt on the turn clock; path rule inverted; prediction not consumed; null reasons accept text; browser turn link accepts anything; JS barge pre-WP-A start rule; JS unbounded barge; summary drops commit delay. Sources verified restored by checksum.

## 6. Limitations (reported, not invented)

- The SDK does not expose the end-of-turn **trigger** (voice activity vs transcript) or the **delay it actually waited**; only probability, threshold and the derived path are recorded. The path is "latest prediction before the commit" (LiveKit cancels superseded evaluations).
- A non-lead question in a combined delivery has no first-audio time: LiveKit reports audio per speech handle, not per sentence.
- `playback_stopped` is the server's agent-state transition (frames stopped), not browser silence; the browser barge measure is the audible one.
- The browser probe analyses the echo-cancelled microphone; owner speech over Lucy may be attenuated, so barge samples can stay sparse. The turn link is the newest turn id the browser had received (an association, not proof).
- The 5 s interruption window and the 3 s browser bound are diagnostic choices.
- **Behaviour not changed (flag for WP-B):** at playback start `q.audible` is still set for every question in a combined delivery; it drives follow-up vs barge routing and notice wording, so changing it belongs to B2.

## 7. Deviations from the approved design

None in substance. Additions within scope: closing the never-marked interruption measure; a match (fixture id) and speech-state flag on question events; the browser `barge_not_stopped_s` code. One existing test assertion updated for the new storage (no behaviour change).

## 8. Readiness for WP-B

Ready. B1's gate can use the same signals (`user_speaking`, `note_speech_end`, the after-commit list), and `speech_end_after_commit_s` is exactly the hold a gate would have needed, so live and harness runs can calibrate the 0.3 s margin and 6 s bound against measured data.
