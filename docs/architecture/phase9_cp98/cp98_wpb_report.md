# CP9.8 WP-B: conversational mechanics (implementation and offline validation report)

**Status:** implemented and tested offline, **not committed** (awaiting owner review). No paid call, provider change, push or CI. Gate L1 and CP9.8 remain OPEN. Offline results are not evidence that the live targets are met.
**Base:** `ee173d5` (WP-A `1d35779` and its acceptance row).

## 1. Summary

WP-B adds a consolidating layer in front of the existing utterance router, so every established meaning (correction, change of intention, acknowledgement, Stop, Wait, Resume, barge-in after audio) is unchanged:

- **B1, the speech-state gate.** A turn LiveKit commits *while it still reports the owner speaking* is held. It is unpaid: nothing is reserved or dispatched. Further finals are consolidated into it, and cumulative or duplicate transcripts are removed. It is released once LiveKit reports the owner quiet for 0.3 s, and the margin restarts if they resume.
  - Past 6 s it is never released while the owner is still speaking; it waits for a pause.
  - At a hard ceiling of 20 s it is set aside with an on-screen notice: not dispatched, not lost silently.
  - A clean question (committed after the owner stopped) is never held.
- **B2, bounded supersession.** An addition that arrives before any of the answer's reply is, or may be, audible replaces the question with one combined question. This happens at most twice per chain; after that, the existing K2 follow-up applies.
  - Calls already sent are settled at reported usage, and nothing further is dispatched for the superseded question.
  - The fragment's rows stay stored for audit and are left out of the working conversation through an append-only audit notice.
- **Audible attribution, by state:**

| State | Meaning |
|---|---|
| Delivery onset | LiveKit reports the delivery started (attempt-level) |
| Question audible | The first item playing is that question's reply sentence, a sentence of it was heard, or one was partly heard |
| Uncertain | Its reply text was queued behind audio already playing; per-sentence timing is not available from the SDK |
| Partly heard | A reply sentence was cut part-way |
| Heard, unheard, superseded | As recorded in the playback reports and terminal outcomes |

Uncertainty counts as started, so a merge is never decided on an invented attribution.

- **Match switching** is idempotent. The page sends the target match with `pending`. There is exactly one stop per genuine change, at its first sign; none for a redraw, and none for the change's own acknowledgement. A question held for the old match is dropped unpaid, with a notice.
- **Paused idle:** 120 s after Stop, Talk ends. Recognition stops, voice reservations settle, and the page shows Talk switched off with a reason. Nothing reconnects automatically, and the conversation is kept.
- **Oversized typed or spoken text** over 2,000 characters is refused explicitly (`message_too_long`) instead of being silently cut.

## 2. Files changed

| File | Change |
|---|---|
| `src/diski9/lucy/voice.py` | `absorb()`, `Pending`, gate (`_gate_needed/_await_gate/_gate_run/_gate_release/_gate_abandon/_gate_drop`), `_route`, `_merge`, `_audio_started`, audibility attribution, merged audit notice, paused idle, gate timeline fields |
| `src/diski9/lucy/sessions.py` | `MERGED_MARK`/`MERGED_LOOKUP`; `Thread.add` hides a merged fragment's owner row and the engine's own next row (live and on reload); other notices untouched |
| `src/diski9/lucy/talk_context.py` | `target` on `pending`; `stop_needed()` (once per transition) |
| `src/diski9/lucy/voice_worker.py` | context RPC uses `stop_needed`; a held question counts as live speech for the stop |
| `src/diski9/lucy/worker.py` | explicit refusal instead of truncation (one character over the limit kept) |
| `src/diski9/lucy/voice_config.py` | `paused_idle` wording |
| `src/diski9/lucy/voice_timeline.py` | `gate` and `merge` events; new admission outcomes, question kind `merged`, outcome `merged`, supersede cause `merge`, pause `expired`; summary counts |
| `src/diski9/app/lucy_static/lucy_talk.js` | `pending` carries the target match |
| Tests (new) | `test_cp98wpb_conversation.py` (46), `test_cp98wpb_sdk.py` (6, real SDK), `tests/backend/test_backend_cp98_wpb_merged.py` (1, PostgreSQL) |
| Tests (updated) | 12 K2 follow-up tests run past the merge bound (`MAX_MERGES = 0`, behaviour unchanged there); the K2 real-SDK follow-up test inverted to the merge, plus a past-bound variant; WP-A tests (gate bypassed for the measurement layer; real-SDK expectations after the gate); the typed parse test (2,001, refused) |

## 3. Before and after (real pinned SDK unless stated)

| Pattern (18 Dec) | Before | After |
|---|---|---|
| Premature final mid-question (chains [5,6], [11,12], [22,23], [25,26], [27,28]) | two paid turns, combined delivery | held; 2 commits consolidated; **1 dispatch after the owner's own speech end**; 1 audible answer |
| Chain 7 cumulative commits | 3 extra paid turns | **Mechanism reproduced:** while the owner keeps speaking, LiveKit keeps the user turn open and each commit carries the whole transcript so far. Now consolidated as cumulative: 1 question, no duplication |
| Hesitation after a clean commit, before audio (chains [1,2], [13,14]) | answer to the fragment, then a follow-up | 1 combined question, 1 audible answer; the first call dispatched and charged (2 calls) |
| Speech beyond the bound | (n/a) | no dispatch while speaking; `hold → extended → released` |
| Clean question | unchanged | not held; no gate events |
| Addition after audio | barge-in | barge-in (unchanged) |

## 4. B1 gate and timeout behaviour

- **Margin:** 0.3 s after LiveKit reports listening. It restarts on resumed speech (`user_quiet_since` resets on each speaking-to-listening transition).
- **Bound:** 6 s. If the owner is still speaking, the held question is **not** dispatched (`extended` event). It waits for a pause.
- **Ceiling:** 20 s. If the owner is still speaking then, the question is set aside: nothing is reserved or charged, and the notice "I couldn't find a pause to answer that…" is shown on screen. This avoids premature dispatch, indefinite waiting and silent loss.
- **Bounded accumulation:** the first part is up to 2,000 characters; at most 3 additions of 600 characters together; the whole is at most 2,000. Overflow gives the existing spoken and shown notice, and is never truncated.
- **Safe exits:**
  - Stale timers end quietly.
  - Talk end or disconnect drops the held question, unpaid.
  - A match change drops it, unpaid, with a notice.
  - A held question bound to one match never absorbs words said under another.
  - Stop keeps the question, under K2 semantics: it is analysed on release and not spoken.
  - Acknowledgements and repeats start nothing; a presence check gets "I'm here".
- **Context binding:** a held question uses the snapshot taken at its first commit.
- **Instrumentation** (content-free): `gate` events (hold, consolidated with action, extended, released with outcome, `held_s`, commits, parts, chars; abandoned; dropped with reason) and turn fields `gate_hold_s`, `gate_commits`, `gate_outcome`. The summary reports the distribution of `gate_hold_s`.
- **Endpointing thresholds:** unchanged.

## 5. B2 supersession and recovery

- **When:**
  - An ordinary, merged or corrected question with no reply sentence audible, uncertain or partly heard.
  - The same match.
  - Fewer than 2 merges in the chain.
  - The addition consolidates within the limits.
- **What:**
  - The question is marked merged and superseded, so the engine dispatches nothing more for it. A call already sent finishes and is **settled at reported usage**: in the real-stack test, the fragment's call has charge basis `reported`, 60 output tokens and a non-zero charge.
  - Its actionable result is withheld.
  - A combined question is admitted as an ordinary reserved turn.
  - A pending follow-up moves to the combined question.
- **Three counts kept apart:** paid turns (`lookup` reservations), dispatched model calls (model calls), and audible responses (speaker segments). For example, the hesitation pattern has 2 turns, 2 calls and 1 audible answer.
- **Unchanged:**
  - Corrections and changes of intention keep their own paths (`corrected_by_owner`, `superseded_by_owner`).
  - A duplicate final starts nothing.
  - After the bound, the K2 follow-up applies.
  - After audio, barge-in applies.

## 6. Transcript consolidation and deduplication

`absorb()` compares words, ignoring case, punctuation and spacing:

| Action | When |
|---|---|
| `cumulative` | the new text extends everything held, or the last part; it replaces, never duplicates |
| `duplicate` | it adds nothing, or is a tail already held |
| `added` | otherwise |
| `overflow` | over the limits; nothing is kept and the owner is told |

Verified on the chain 7 shape (offline and real SDK), on repeated identical finals, and on additions.

## 7. Audible attribution and persistence

- Attribution is as in §1. Merges are blocked by own, uncertain or partial audio. The tests cover the lead acknowledgement, queued replies, and a partly heard cut.
- **Persistence:** the fragment's exchange is stored (owner row with its lookup id, plus the engine's reply or "moved on" notice). An append-only audit notice (`voice:merged`, `voice:merged_lookup:<id>`) takes it out of:
  - the model's history;
  - recall;
  - the transcript, wherever history is read (live thread and reload, including PostgreSQL).
- Only the engine's own row after the fragment goes; interleaved notices (heard marks, corrections) are kept.
- A merged question's unheard reply is never recorded as heard, and no interruption notice is written for it.
- The combined question and its delivered answer are saved once.

## 8. Match switching and notices

- One stop per genuine transition: a pending for another or unknown match, or a different match or "none" acknowledged without a pending.
- None for a redraw, and none on the acknowledgement.
- Late messages are rejected by `seq` (unchanged). Admissions wait while a match is loading (unchanged).
- The answer being prepared still completes and is saved to its own match (unchanged).
- **Notices:**
  - Merged fragments add no "moved on" or interruption notice to the conversation.
  - Every reply bubble still gets at most one notice (K2 `recorded`).
  - No material notice is suppressed.
- **Orb:** a held question is not "working", so the orb stays **listening** while the owner is mid-question. On 18 Dec it changed 8 times in 10 s.

## 9. Paused idle lifecycle and settlement

- Expiry runs only when paused by **Stop**, after 120 s with no analysis running.
- Wait and ordinary conversation keep the normal 600 s.
- Resume cancels the countdown, and a repeated Stop does not restart it.
- On expiry:
  - `stop_listening` settles the open recognition block and releases the block reserved ahead;
  - the page receives `paused`, reason `paused_idle`, with a message;
  - nothing reconnects.
- History is kept in the session, so restarting Talk continues the conversation.

## 10. WP-A measurement regressions

- All WP-A tests pass. The measurement layer still produces honest nulls when a turn is admitted while speaking (tested with the gate bypassed). After the gate, admissions occur after the owner's own speech end, so measures come from that utterance (real SDK).
- Clock domains, follow-up and combined-delivery attribution, interruption stop, terminal heard ordering and endpointing instrumentation are all unchanged.

## 11. Tests and mutation

- **New tests:** 46 controller, persistence, match, idle, typed, schema, orb and browser tests; 6 real-SDK reproductions; 1 PostgreSQL test. **Updated:** 12 K2 tests run past the merge bound; 1 real-SDK test inverted, plus a past-bound variant; 5 WP-A tests; 1 parse test.
- **CI-equivalent suite** (no voice extras, 4 PostgreSQL 16 shards, 389 files): **7,113 passed, 82 skipped, 0 failed** (WP-A baseline 7,063 / 81).
- **Full-SDK suites** (LiveKit Agents 1.9.1 + PostgreSQL; all CP9.6F worker, CP9.7, CP9.8, WP-A, WP-B and CP9.8 backend tests): **1,302 passed, 2 skipped (owner-Mac fixture; optional `livekit-api`), 0 failed**.
- `ruff check .` and `ruff format --check .` are clean.
- **Mutations: 26 of 27 caught. The one survivor is equivalent:** Resume's extra reset of the countdown. Expiry requires the Stop pause, and re-entering Stop always restarts the countdown, so the reset has no observable effect.
- B2-7 (hiding interleaved notices) survived the first run; a test for interleaved rows was added, and it is now caught.

## 12. Limitations and risks

- **Live calibration:** 0.3 s, 6 s and 20 s are initial values. The gate's benefit depends on LiveKit reporting "speaking" during the owner's pauses: VAD silence below its threshold. A pause long enough for LiveKit to report "listening" and commit is handled by B2 recovery, at the cost of one extra dispatched call.
- **Not proven offline:** the 53% → ≤15% target for additions before audio, and the latency and interruption targets. They need the live check.
- A late final arriving after release becomes a B2 merge: an extra dispatched call, still one audible answer.
- **Transient flash:** until the audit notice is saved (just after the fragment's turn ends), the page may briefly show the fragment's exchange. It disappears on the next redraw.
- **Card staleness (WP-C, unchanged):** the merged audit notice is a Lucy-side row under the existing newest-reply rule. In practice the combined question's reply already supersedes earlier cards, but this should be considered in WP-C.

## 13. Deviations and decisions for the owner

1. **The 20 s hard ceiling and its outcome** (set aside with an on-screen notice, no dispatch) is the new bounded timeout. It needs your confirmation.
2. **"Relevant audible delivery"** is interpreted as the reply sentences: an acknowledgement playing does not block a merge. Uncertain attribution does block it.
3. **A completed but unheard answer** can still be superseded by a merge. It is charged and kept for audit, and never treated as said.
4. **Follow-up questions** (past the bound) are not themselves merged.
5. **The gate applies only to commits while LiveKit reports speech.** My first version also held clean commits within 0.3 s of quiet; the real-SDK tests caught this before review and it was corrected, so clean questions keep their latency.

## 14. Readiness for WP-C

Ready, subject to your review. WP-C's card lifecycle should treat the merged audit notice as purely informational, alongside the other informational notices.

## 15. Final verification before acceptance (owner review, 18 Dec 2026)

**Decision 1 (ceiling): two narrow corrections.**
- **Gap 1, now fixed.** The 20 s ceiling was counted from the first held commit, so a long spoken argument whose words kept being recognised could have been set aside. It now counts from the last commit that added content (added, cumulative or replaced). It therefore applies only to an unresolved premature admission that has stopped progressing, such as the owner never pausing or voice activity stuck. It is not a limit on a long question.
- **Gap 2, now fixed.** After a question was set aside, the rest of that same utterance (committed by LiveKit while or after the owner stopped) could have been admitted as an incomplete paid question. It is now dropped. A `gate` event with phase `residual` and an admission outcome `residual_dropped` record it, and the owner already has the notice. Suppression ends when the owner next starts speaking (a new utterance), with a 120 s safety bound.
- **Confirmed at hard expiry:**
  - nothing is dispatched or charged;
  - the notice is on screen;
  - nothing is truncated (the held text was never sent);
  - the held question is cleared, so a stale timer finds nothing to release;
  - a later commit of the same utterance cannot resurrect it.
- **New tests:** a 1.2 s progressing argument with a 0.3 s ceiling is answered whole, once; the residual tail is never charged; a fresh utterance afterwards is answered.
- **Mutations:** 3 of 3 caught (ceiling counted from the first hold; residual admitted; residual never cleared).

**Equivalent mutation (Resume not clearing `paused_at`): confirmed equivalent.**
- Only `_pause_now` sets the pause, and entering Stop from any other state always restarts the countdown.
- Expiry is evaluated on each `tick()`, requires the Stop pause, and has no scheduled callback, so no stale callback can arrive.
- New tests: Resume 0.1 s before expiry, then a tick past the old expiry; three Stop/Resume cycles; End then restart. A resumed or restarted session is never ended by an old countdown.

**Mutation total:** 29 of 30 caught, plus 1 equivalent (the paused-countdown reset above).

**Validation:** targeted suites (WP-B controller and real-SDK, WP-A measurement, voice controller, K2 controller, timeline schema): 187 passed, 0 failed. Lint and format are clean.
