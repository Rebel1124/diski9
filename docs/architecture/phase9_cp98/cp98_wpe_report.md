# CP9.8 WP-E: recognition context and interface state (implementation and targeted validation report)

**Status:** implemented, owner-verified points addressed (§12) and validated with **targeted, simulated** offline tests; accepted offline by the owner subject to that verification (19 Dec 2026). Committed locally (implementation and acceptance commits separate). Nothing here measures real microphone recognition accuracy (target 90%); that needs the separately authorised recognition-only test (§8). No paid call, no provider setting change, no push and no CI. Comprehensive integrated validation is deferred to WP-F. Gate L1 and CP9.8 remain OPEN.
**Base:** `9584d22` (WP-D `86fd48c` and its acceptance).

## 1. Scope confirmation

The approved WP-E (correction plan, record §5): **dynamic keyterms** (teams, leagues, Power and Tempo, portfolio terms; no API-Football), **orb and caption accuracy** (preserving the captions) and **microphone-test preparation**. Major visual work is CP9.9.

- **Scope ambiguity, resolved by the approved plan:** `keyterms.py` still said "dynamic prioritised keyterms are Stage D". The later approved correction plan placed them in WP-E, so they are implemented here and the old note is updated.
- **Not in WP-E:** verbal confirmation, background announcements, reconnect, frequency review (the remaining Stage D work); WP-F integrated validation.

## 2. Implementation

**Recognition context (`keyterms.keyterms_for`, `voice_worker.KeytermUpdater`, `match_keyterms`)**
- **Priority:** first the selected match's home team, away team and competition (from the stored fixture); then 11 analytical and portfolio terms (Power, Tempo, Power edge, estimated goals, Foundation, Balanced, Challenger, The Diski 9, nine-fold, accumulator, reassessment); then the accepted `football-v2` base (98 terms).
- **Bounded at Deepgram's 100.** Base entries make room only from an explicit `DISPLACEABLE` list (players, a venue, clubs least likely to come up). The accepted competitions and analytical terms are never displaced. No duplicates; deterministic.
- **Sources** are the app's stored data only. There is no API-Football call, and **no private profile value**: the profile's favourite teams are never sent to the recognition provider. Stored names containing control characters are rejected, never cleaned up.
- **Session start** uses the prioritised list with no match. On each accepted match change, the new list is computed off the event loop and applied by `stt.update_options(keyterm=…)` **only when recognition is settled** (owner quiet for 1.5 s, no held question, no interim awaiting its final; §12), because changing keyterms reconnects the recogniser's stream. A waiting list is re-tried on every controller tick; the newest selection wins (tickets).
- A failed update keeps the previous list.
- Timeline `keyterms` events carry counts only (pending, applied or failed; count; dynamic count), never the terms.

**Interface state (`voice.py` `_derive`, `lucy_talk.js`, `style.css`)**

| State | Before | After |
|---|---|---|
| Holding an unfinished question (WP-B gate) | plain "listening"; the orb could alternate with "Hearing you" | detail `holding`, orb "Still listening" (steady, takes precedence over caption-driven "Hearing you"); one transition in, then thinking |
| Talk stopped by idle or paused-idle expiry | orb "Talk unavailable" while the message said Talk had switched off | orb "Talk off" (`off`); other stops (not authorised, superseded, and so on) keep "unavailable" |
| Stop during a hold | n/a | paused (Stop takes precedence) |
| Merged fragment's reply (WP-B) | the page redrew it until the audit notice landed (the brief "flash") | marked `merged`; the page skips that redraw; **a refusal is always shown**; the audit rows are unchanged |

- Reduced motion already disables every orb animation (`.lucy-orb[data-state]`).
- **Unchanged:** listening, thinking, checking, preparing, speaking, interrupted, muted, disconnected, captions (attribution, provisional and final, interrupted marking), heard attribution, match binding, stale-event rejection, Stop, Wait, Resume, End, paused idle.
- **Awaiting on-screen confirmation:** the card (WP-C) remains the authoritative presentation, and Lucy says so in Talk. No separate orb state was added, because a notice line could outlive a card that became stale. Recorded as a limitation.

## 3. Files changed

| File | Change |
|---|---|
| `src/diski9/lucy/keyterms.py` | `keyterms_for`, `ANALYTICAL_KEYTERMS`, `DISPLACEABLE`, `LIMIT` |
| `src/diski9/lucy/voice_config.py` | session starts with the prioritised list |
| `src/diski9/lucy/voice_worker.py` | `KeytermUpdater` (settled-recognition rule, tickets, close), `wire_keyterms`, `match_keyterms`; context RPC wiring; tick re-try; explicit stop on an unrecoverable provider failure (§12) |
| `src/diski9/lucy/voice.py` | `holding` detail; `on_quiet` (called after the speaking flag is updated, §12); `merged` passed to the bridge |
| `src/diski9/lucy/worker.py` | `merged` flag on voice replies |
| `src/diski9/lucy/voice_timeline.py` | `keyterms` event (pending, applied, failed, stale, cancelled); `holding` detail; reasons `recognition_failed`, `session_failed` |
| `src/diski9/lucy/voice_config.py` (messages) | owner wording for the two failure stops |
| `src/diski9/app/lucy_static/lucy_talk.js` | holding and off orb states; idle reason; merged-reply redraw skipped; `ui` test hook |
| `src/diski9/app/assets/style.css` | holding and off orb styles |
| `tests/test_cp98wpe_recognition.py` (new, 35) | list, sources, updater, wiring, states, merged flag, Chromium, real SDK |
| `tests/test_cp98b_session_privacy.py` | the configuration test pins the WP-E list (was the 98-term base) |
| `docs/evaluation/cp98_microphone_recognition_test.md` (new) | recognition-only test procedure (not authorised to run) |

## 4. Preservation of WP-A to WP-D

All CP9.8 suites were re-run (below), including WP-A measurement, WP-B gate, merge and persistence (offline, real-SDK and PostgreSQL), WP-C cards, and WP-D personality and speech. The merged-redraw change touches only page drawing; audit persistence and heard-only recall are unchanged. No analytical, personality or financial code changed.

## 5. Targeted validation

- **Scope and justification:** WP-E touches shared components (the voice controller, the worker bridge, the Talk page script and the recognition configuration), so the scope was **every CP9.8 suite** (offline, real-SDK, browser and PostgreSQL), the CP9.6F worker tests, and all keyterm tests. That is 928 tests. It is not the full CI-equivalent suite.
- **Initial run (as recorded):** 925 passed, 1 skipped (owner-Mac-only fixture), 2 failed:
  1. The provider-configuration test pinned the old 98-term count. This is an intended change: it now pins the WP-E list exactly (at most 100; `mip_opt_out` still mandatory).
  2. The static timeline-schema scan treats any `_emit(...)` as an event name and read my helper `_emit("pending")` as one. I renamed the helper rather than weaken the scan.
- **Affected files re-run:** 95 passed. The 928-test scope was **not** re-run as a whole.
- Lint and format are clean.

## 6. Mutations: 10 of 10 caught

1. The selected match not prioritised.
2. Accepted terms displaced.
3. Keyterms applied while the owner speaks.
4. Control characters accepted.
5. The holding state not derived.
6. The merged reply not marked.
7. The page redrawing merged replies.
8. An idle stop shown as unavailable.
9. A failed update replacing the list (re-run after the rename: caught).
10. A merged refusal hidden.

## 7. Offline versus live

| Validated offline (simulated or structural) | Needs real microphone or provider |
|---|---|
| The list's content, priority, bounds, sources and privacy | Whether recognition actually reaches 90% with the intended microphone |
| Deferred application while speaking (simulated speech state) | Whether a mid-session keyterm update (stream reconnect) is inaudible in practice |
| Steady "holding" state (controller and real-SDK harness: exactly once, then thinking) | How the states read to the owner and a viewer |
| Merged replies not redrawn; refusals shown (Chromium) | Caption quality with real recognition |
| "Talk off" for idle expiry (Chromium) | Interruption latency and the 2 s targets (unchanged, open) |

## 8. Live recognition test preparation

See `docs/evaluation/cp98_microphone_recognition_test.md`.

- **Owner decision needed before it can run.** The accepted Test 4 harness lives in the isolated spike, which knows only `football-v2`. **Option A (recommended, about 1 hour):** a spike option that reads the WP-E list exported from production. **Option B:** a production recognition-only mode (larger; not recommended). Neither is implemented.
- **Cost estimate:** about 15 minutes, about US$0.09 cash on Deepgram, at most about US$0.15 on the ledger. No OpenAI or Cartesia use.
- **Prerequisites:** fresh Deepgram reading; the integrated candidate (WP-F); the spike environment on the Mac.

## 9. Limitations

- The `DISPLACEABLE` order is a judgement. If the live test shows a weak category, the priorities can be adjusted.
- No dedicated "awaiting confirmation" state (see §2).
- The merged-reply flash is resolved for fragments merged *before* their reply was published. A fragment whose reply was already published (WP-B Decision 3) was legitimately shown, and disappears on the redraw that follows its audit notice.

## 10. Deviations

None from the approved scope. Dynamic keyterms are implemented in WP-E per the approved plan, superseding the code's older "Stage D" note.

## 11. Readiness for the remaining Stage D work

Option A was approved (19 Dec 2026) and is prepared separately (spike harness; `docs/evaluation/cp98_microphone_recognition_test.md`). The verbal-confirmation and remaining Stage D design is in `cp98_stage_d_design.md` (proposal only; not implemented).

## 12. Final verification (owner-requested, 19 Dec 2026)

### 12.1 Recognition-context updates during conversation

Checked against the installed Deepgram plugin (livekit-plugins-deepgram with livekit-agents 1.9.1). `update_options(keyterm=…)` sets a reconnect event; the stream's loop then **cancels its send and receive tasks and closes the socket without asking Deepgram to finalise**. Audio not yet read from the stream's input channel (an unbounded queue) is sent on the new connection, so speech that begins during the reconnect is delayed, not discarded. But a result still owed by the old connection (the final for words already sent) is lost.

**Gaps found and corrected (narrow):**

| # | Gap | Correction |
|---|---|---|
| 1 | "Owner quiet" (LiveKit's voice activity) arrives **before** the recogniser's final: an update at that moment would close the connection with the final in flight, silently losing the end of the question. | Apply only when recognition is **settled**: owner quiet for `KEYTERM_SETTLE_S` (1.5 s), no question held by the gate, and no interim result awaiting its final (bounded at 10 s, so a lost final cannot block updates for ever). Re-tried on every controller tick. |
| 2 | Two quick match changes: the lookups run off the event loop, so the older one could finish last and overwrite the newer list. | Each request takes a **ticket** before its lookup; a result whose ticket is not the latest is dropped (`stale` event). The newest selection always wins. |
| 3 | The controller called `on_quiet` **before** updating its own speaking flag, so the hook saw the owner still speaking. | `on_quiet` is now called after the flag is updated. Found by the new tests. |
| 4 | Nothing closed the updater at End. | `close()` at shutdown: a pending list is cancelled and nothing further is applied. |
| 5 | If recognition cannot be restored (repeated connection failure), LiveKit closes its session; the controller went on showing "Listening" with nothing listening. Pre-existing, but a reconnect is exactly how it could happen. | On a session close **with an error**, Talk stops explicitly: "Talk stopped because speech recognition stopped working, so Lucy can't hear you just now. Chat still works." (`recognition_failed`), or a general voice-service message for other providers (`session_failed`). An ordinary close (End, shutdown) is left to its own path. |

**Confirmed (with evidence):**

| Requirement | Evidence |
|---|---|
| A new utterance during a reconnect | Audio is queued by the SDK and sent on the new connection (plugin code). The settle rule makes a reconnect during speech impossible from our side; one starting 1.5 s into silence can only delay recognition of the next words. |
| Rapid consecutive match changes; stale updates | Ticket test: the older result arriving late is dropped. |
| A held or unfinished question | Never reconnected while held (`busy` rule; test). |
| An incomplete question dispatched as a paid turn | The updater only touches the recogniser; it has no path to commit, hold or dispatch. Real-SDK test: a mid-question match change leaves exactly one dispatch with the full question text, and the update is applied only after the final plus the settle period. |
| A failed or incomplete update | A raised error keeps the previous list (`failed`). A connection that cannot be re-established ends in the explicit stop above. |
| Stop, Wait, Resume | They change what Lucy says, not what is heard; a pending list follows the same rule either side of them (test). |
| End and disconnection | End closes the updater (test). A page disconnect keeps the room for the reconnect grace; an update then reconnects a recogniser that is receiving no audio. |
| Match-context acknowledgement and conversational safeguards | Unchanged: the update runs after `talk_ctx.update` and does not alter the acknowledgement, stop or binding logic. |

**Limitation (not established offline):** that a reconnect is inaudible and loses nothing in practice. The plugin closes the old connection without finalising, so any result Deepgram still owed is lost by design; the settle rule makes that window empty in normal conversation but cannot prove it for every microphone and network. The live microphone test should include a match change mid-session and check the following utterance.

### 12.2 Merged-fragment display and confirmation cards (WP-C preserved)

- **Where the action is removed:** in the server, not the page. `merged` is a withholding outcome (`WITHHOLD_OUTCOMES`), so a fragment reply that completes in the interval before the combined reply is published **without** card, scenario, Your View or confirm flag, and with `superseded` set. New test: the fragment's analysis completes after the merge with a signed card; its published message carries no actionable field.
- **A card already published** (the fragment's reply completed before the owner went on): the WP-C `MERGE_WITHDRAWN` invalidating notice is recorded before the combined question is dispatched (WP-C tests, unchanged and re-run). It is never confirmable in the interval.
- **The page filter** skips only voice replies carrying `merged: true`. Notices never carry it, so the withdrawal (invalidating) notice and the merged audit (informational) notice are always drawn. Refusals, including financial ones, are always drawn (Chromium test, extended).
- **Unchanged:** audit rows (the merged exchange is still persisted), the informational classification of the merged audit notice, heard-content attribution (merges happen only before any audio), and transactional validation (the confirm endpoint revalidates the card server-side; the page filter plays no part).
- **Accepted limitation:** a fragment shown before it was superseded disappears on the next redraw; its action is already invalidated by then.

### 12.3 Tests after the corrections

- **WP-E file:** 35 passed (12 new: settle, speech resuming, held question, interim, stale ticket, close, Stop and Resume, wiring, real-SDK mid-question update, real-SDK failure stop (two providers), ordinary close, interval card withholding; and extended browser checks).
- **Targeted scope re-run in full** (justified: the controller's speech-state handler changed): every CP9.8 suite, the CP9.6F worker tests and the CP9.8 PostgreSQL suites, in four shards on the local clusters. **939 passed, 1 skipped (owner-Mac-only), 0 failed.**
- **After that run**, one test was strengthened (mutation V13 below) and a reason list was re-wrapped for line length (no semantic change). The affected files were re-run: 87 passed. The 939-test scope was not re-run again.
- **Mutations: 12 of 13 caught, 1 equivalent.** Applied while a question is held; with an interim outstanding; without the settle period; a stale lookup accepted; a final not settling; quiet told before the speaking flag updates; a recognition failure ignored; the wrong failure reason; an ordinary close stopping Talk; a merged card not withheld; notices filtered as merged; an unsettled interim never expiring (survived first: the test applied the list before the interim arrived; test corrected, then caught). **Equivalent:** removing the `closed` check from `try_apply` (after `close()` nothing can become pending, because `want()` refuses and `close()` clears the list; the check is kept as a defensive guard).
- Lint and format clean.
