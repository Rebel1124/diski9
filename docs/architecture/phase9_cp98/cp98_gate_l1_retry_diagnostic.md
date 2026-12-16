# CP9.8 Gate L1 retry: diagnostic report and correction proposal

- **Date:** 16 December 2026
- **Prepared by:** Claude Code, for independent review and owner decision
- **Session:** `session-20261216T104202Z` (code `f731f4d`, Mac at `4c78e90`); two Talk rooms, 10:44:04–10:51:37 and 10:51:41–10:52:04 UTC.
- **Status:** **Gate L1 INCOMPLETE and NOT ACCEPTED** (owner). Diagnosis only: no code changed, no paid call, no live test, no migration.

**Sources:**
- the launcher output and reconciliation the owner supplied;
- offline code inspection;
- offline reproduction with scratch scripts;
- the earlier spike client (`spikes/lucy/client/app.js`).

**Labels:**
- **[C]** confirmed (evidence or reproduction);
- **[P]** probable;
- **[U]** uncertain.

## 1. Root causes

| # | Finding | Kind | Evidence |
|---|---|---|---|
| R1 | **Spoken turns never carried the selected match.** `TextBridge.on_voice` calls `handler.on_text(metadata, text, …)` without `fixture_id`. Typed messages send the page's match with every message; the Talk room is never told which match is selected. | **Implementation defect (Stage B)** [C] | All 30 turns logged `"fixture": null, "history": 0`. Reproduced offline: `on_text` received only `owner_marks, sink, superseded`. |
| R2 | **The turn detector never ran, so every short pause ended the owner's turn.** LiveKit starts the turn detector's inference process only if the detector is registered *before the worker starts* (`livekit/agents/worker.py:654`). The spike imported it at module load; Stage B imports it lazily inside the Talk job. Every prediction failed with "no inference executor". LiveKit then commits the turn after the minimum endpointing delay (0.5 s). | **Implementation defect (Stage B)** [C] | ~45 "Error predicting end of turn … no inference executor" in the log. Reproduced offline: no runner registered when the worker module loads; two registered only after the Talk-path import. |
| R3 | **The message-frequency guard tripped:** the existing `runaway_guard`, 30 paid conversation lookups per owner per rolling 600 s (profile `dev`). R2 fragmented natural speech into many short turns. 30 lookups were reserved in 5 min 10 s; the next 9 utterances were refused, and each refusal was spoken. | **Consequence of R2 + calibration gap** [C] | turn_results: completed 25, failed 5 (superseded), refused 9 (`runaway_guard`). The Gate L1 simulations ran with `BudgetConfig()`, whose guard is **off** by default (`runaway_max_calls=None`), so they never exercised it. |
| R4 | **No live captions of the owner or Lucy.** LiveKit already publishes the owner's interim and final transcriptions and Lucy's audio-synchronised text on `lk.transcription` (Deepgram interim results are on by default; `text_output` is on and synchronised). The Stage B page subscribes only to `lucy.reply` and `lucy.voice`. The spike rendered `lk.transcription` per segment. | **Missing capability (omitted in Stage B's page)** [C] | `lucy_talk.js` text-stream handlers; spike `app.js:97–113`. |
| R5 | **Lucy's text appeared late.** The on-screen reply is the final `lucy.reply` message, sent when the turn completes. On reply-only turns, speech streams from the first sentence, so part was heard before any text appeared. | **Missing capability (same as R4)** [C] | Design: `TextBridge.on_voice` publishes once at the end. |
| R6 | **Most turns had no server timings** (7 of 9 `turn` events all null). The speech-end and first-audio marks come from LiveKit message metrics, which were missing for fragmentary and superseded turns. | **Instrumentation gap** [P] | Timeline `turn` events. |
| R7 | **Reconcile wording:** the final CHECK line lists "the session cap was passed" among possible reasons, but only the unsaved-exchange check failed (US$0.68 ≤ US$2.50). The cap display shows 3.00 (recorded defect). | **Minor defect** [C] | Reconcile output. |

**Consequences of R1:**
- With no match, the Power and Tempo tool could not run for the fixture.
- No exchange could be saved (`persist` is a no-op without a fixture), so reconcile reported 30 charged-but-unsaved exchanges.
- Each turn ran with **no conversation history** (`history: 0`), so Lucy could not follow the conversation.
- R2 compounded this: fragments such as half-questions.

**Uncertainties:**
- [U] Lucy's actual words: reply text is not kept, by design.
- [U] Whether Power and Tempo data for this fixture is in the Mac store: not readable here. CP9.7 discussed it in Chat for the same match.
- [U] How much latency comes from the LiveKit **Brazil** region.

## 2. Session reconciliation

### Ledger (ledger-equivalent: reported usage × 1.25)

| Item | US$ |
|---|---|
| Conversation (30 lookups: 26 sent, 4 superseded before dispatch at US$0) | 0.311629 |
| Voice: 5 recognition blocks + 5 synthesis allowances, all settled | 0.369285 |
| **Session total** | **0.680914** (≤ US$2.50 Gate L1 allowance) |
| Programme after | 3.595470 of 5.5675 → **1.972030 left** |
| Month to date | about 13.479490 → **6.520510 left**; US$16 review point not reached |

**Settlement:** no open reservations, no overruns, voice reserved = settled = timeline (`matches_ledger: true`). Unspent allowance does not carry over.

**Voice usage:**
- Recognition time charged: 461 s, connection-time basis, about 7.7 min.
- Characters synthesised: 3,363, including 9 spoken refusal notices.

### Actual provider cash (estimates; owner numbers not yet supplied)

| Provider | Estimate |
|---|---|
| OpenAI | about US$0.25 (the conversation charge ÷ 1.25) |
| Deepgram | about US$0.05 from prepaid credit (about 7.7 min at about US$0.0062/min). Both Talk rooms opened their own recognition streams, so **reconcile every `/listen` entry between 10:44 and 10:53 UTC, not only the newest.** |
| Cartesia | 3,363 characters from plan credits; no cash |
| LiveKit | Ship included minutes; no cash |

### Turns

| Item | Count |
|---|---|
| Owner utterances reaching the engine | 39 (30 reserved + 9 refused) |
| Completed | 25 |
| Superseded | 5 |
| Refused by the guard | 9 |
| Interrupt events | 9 |
| Turns marked interrupted | 1 |
| Stop presses | 15 |
| Mute | 0 |
| Renewals | 0 (sessions under 10 min) |
| Exchanges saved | 0 (R1) |

**Shutdown:** both rooms ended cleanly (`process exiting reason=ended`); worker drained; `STOPPED (owner_stop)`; ports released; every voice reservation settled.

**LiveKit Ship:** connectivity restored. Room created and worker dispatched at 10:44:06.

## 3. Power and Tempo failure

1. **Match context reaching the engine:** no, not on any spoken turn (R1).
2. **Tools available to Talk:** yes; the same engine, tool set and limits as Chat.
3. **Tools invoked:** once, `resolve_fixture:ok` (Lucy looked the match up by name). Otherwise no tool ran, because without an active fixture the match-bound tools have nothing to work on.
4. **Data, cut-off or tool errors:** none in the log. Data availability is not the cause [P]: the same match had Power and Tempo in CP9.7 Chat.
5. **Classification:** a **context-propagation** failure in the Talk path, not data, tool execution or model interpretation. Missing history made it worse.
6. **Chat:** unaffected. Typed messages carry the match (CP9.7 accepted).
7. **Regression?** No: a Talk integration defect, not a change to accepted Chat behaviour.

## 4. Message-frequency guard (`runaway_guard`)

**How it works:**

| Question | Answer |
|---|---|
| Thresholds | 30 paid lookup reservations per owner per rolling 600 s (`dev`, `private` and `beta` profiles alike). Its job is to stop runaway loops, not to limit owners. |
| Shared between Chat and Talk? | Yes. It counts every lookup reservation in the owner's ledger. |
| Superseded or duplicate utterances | Count if they were reserved, including the 4 superseded before dispatch at US$0. Identical repeats within 3 s, or the same recognition segment, are dropped before reserving. |
| Refused utterances | Do **not** count and do not extend the restriction. It lifts as the oldest reservation leaves the 10-minute window. |
| Recognition fragments | Each fragment is a separate message (R2). Short acknowledgements ("yeah", "okay") also become paid turns once recognised. |

**Why the warning repeated:** every new fragment was refused with a **spoken** notice (synthesis cost; 9 times). Nothing told the owner when conversation could resume.

**Proposal** (§6, C3). Fix R2 first: correct turn-taking restores natural segmentation (about 20–35 turns in a 12–15 min conversation). Then:
- **(a)** Don't count reservations superseded before dispatch (cost US$0) towards the guard.
- **(b)** Speak the refusal **once** per restriction period. After that, show a visual notice with **when Lucy can continue** (from the ledger: the oldest reservation in the window + 600 s).
- **(c)** Ignore very short non-question utterances (≤ 2 words, such as "yeah", "right") in Talk unless Lucy is silent and idle. This prevents paid back-channel turns.
- **Threshold:** set a conversation-turn guard of **45 per 10 minutes for spoken turns**, keeping 30 for Chat. Justification: a fast natural exchange takes about 12–15 s (3–5 s speaking + 1.5–3 s response + 5–8 s Lucy). That is at most about 40–50 exchanges in 10 minutes, and the Gate L1 card's 32 turns over about 13 minutes peak near 25–30 in any 10-minute window.
- **Unchanged:** the financial ceiling and per-turn reservation, so spending exposure is unchanged. 45 turns × US$0.30 still cannot pass the session ceiling.
- **Owner decision:** keep 30 shared (relying on (a)–(c)), or adopt 45 for Talk.

## 5. Live transcription and Lucy's text

| Question | Answer |
|---|---|
| Implemented but failed? | No: the browser never subscribed. Not deferred by decision either; the Stage B report says captions go to the room and aren't stored, but the page didn't render them (an omission). |
| How the spike did it | One element per `lk.transcription` segment. Interim updates replace the text in place; `lk.transcription_final` turns it from provisional to final. Lucy's segment fills in as LiveKit releases it in step with the audio. |
| Available without extra provider calls? | Yes: Deepgram interim results and LiveKit's synchronised agent transcription are already produced and published. |
| Affected by the recognition lifecycle change? | No. Captions flow only while the stream is open, and that is exactly when the owner is listened to. |
| Architecture | Unchanged: the same shared engine, the same final reply publication. |

**Privacy:** captions travel only to the owner's room. The page holds them in memory and never writes them to storage, logs, the timeline or the database. Only final utterances and replies are kept, under D5. No new provider retention.

## 6. Proposed corrections

| ID | Correction | Kind | Before the next Gate L1? |
|---|---|---|---|
| **C1** | Talk uses the page's selected match. The page sends `lucy.context {fixture_id}` over RPC when Talk starts and whenever the match changes. The worker validates it as for typed messages and passes it to `on_text`, falling back to the session's active match. | Defect (R1) | **Yes** |
| **C2** | Register the turn detector at worker start when Talk is enabled, preload the VAD at process warm-up, and add a start-up check that the inference executor exists. Start-up **refuses** if Talk is on without it. | Defect (R2) | **Yes** |
| **C3** | Guard (a)–(c) above, plus the Talk threshold decision. | Calibration (R3) | **Yes** (a, b); (c) and the threshold if approved |
| **C4** | Live captions: the page renders `lk.transcription`. The owner's interim text is provisional and replaced in place; the final keeps its place in sequence. Lucy's synchronised text streams as she speaks. When the turn completes, it is replaced by the final reply with its detail. On interruption the caption stops where speech stopped (heard text), and the existing "interrupted here" notice and heard-versus-generated history are unchanged. Stale segments from a superseded turn are dropped. | Missing capability (R4, R5) | **Yes**: an owner acceptance requirement |
| C5 | Timings: also mark speech end and first audio from session events when message metrics are missing. | Instrumentation (R6) | Yes (small) |
| C6 | Reconcile: show the session's own cap; name the specific failed check. | Minor defect (R7) | Yes (small) |
| — | Dynamic keyterms, the production-microphone 90 % recognition test, research by voice, verbal confirmation (D4) | Planned Stage D | No |
| — | LiveKit region and latency optimisation | Stage C (after valid Gate L1 timings) | No |

No architectural redesign. Every correction stays inside the shared engine, the existing reservation and settlement controls, the B1 claim, the owner checks and the privacy rules.

## 7. Offline reproduction and regression tests

**Reproductions** (scratch, recorded here):
- (1) the worker module registers no inference runner at start;
- (2) a spoken turn reaches `on_text` without `fixture_id`.

**Required tests:**
- **C1:** a spoken turn after `lucy.context` reaches the engine with that fixture; changing the match updates it; an invalid or foreign fixture is refused as for typed messages; exchanges are saved and history is loaded for spoken turns.
- **C2:** the worker's start path registers `lk_end_of_utterance_*` when Talk is enabled; the launcher's build check fails without it; Chat-only start doesn't need the voice packages.
- **C3:** the guard ignores US$0 never-sent reservations; one spoken refusal per restriction, then visual only, with the resume time; back-channel filtering; the threshold.
- **C4:** a browser test with synthetic `lk.transcription` streams (interim → final; Lucy's segment; supersession; interruption), with no duplicates or stale text and nothing written to storage.
- **Simulation:** rerun the Gate L1 simulation **with the `dev` profile's runaway guard**, plus a 40-utterance natural-pace script.
- **Regression:** targeted Lucy, CP9.x and research files on PostgreSQL; integrated CI before Stage F.

## 8. Chat and the shared engine

- Chat is unaffected by R1–R3.
- C1 adds an optional context channel that Chat doesn't use.
- C3(a) and C3(b) improve Chat too: US$0 superseded reservations stop counting, and the notice is clearer.
- A Talk-specific threshold leaves Chat at 30.

## 9. Financial, security, privacy and latency implications

- **Financial:** unchanged. Ceiling, reservations, settlement, connection-time recognition and the session cap all stay. C3(b) reduces spoken-notice synthesis. A higher Talk guard doesn't raise any spending limit.
- **Security:** `lucy.context` accepts a fixture id from the authenticated owner's own room only, checked as for typed messages. No new privileges.
- **Privacy:** captions are ephemeral in the page; nothing new is stored or logged.
- **Latency:** C2 adds the turn detector's normal end-of-turn wait (better segmentation, slightly later commits on unfinished sentences, as intended in Stage A). Preloading removes about 0.2 s of start-up blocking.

## 10. Gate L1 measurements available (confounded by R1/R2; not acceptance evidence)

| Measure | Type | Result |
|---|---|---|
| First audio (speech end → first audio) | Server | n=2, median 3.70 s, max 4.16 s |
| First substantive release | Proxy | n=2, median 3.12 s |
| Playout end | Server | n=2, median 6.18 s |
| End of speech → Lucy audible | **Browser (approx.)** | n=16, median **7.22 s**, p90 11.43 s, max 11.82 s |
| Owner barge-in → Lucy silent | **Browser (approx.)** | n=2, median 1.74 s, max 2.08 s |
| Engine time per turn | Server | 1.5–6.6 s for 13–244 output tokens |

- **Targets unchanged:** first audio ≈2 s (open exception); interruption 0.5 s.
- The browser medians include fragment turns, refusals and supersession, so they are **not** representative.
- **Recognition accuracy:** not measured; the 90 % threshold remains outstanding.
- **Owner-reported:** Talk connected and Lucy spoke; no live captions; text appeared late; Power and Tempo unavailable; repeated frequency warnings.

## 11. Gate L1 objectives

| Status | Objectives |
|---|---|
| **Met** | LiveKit connectivity on Ship; Talk start and End; voice metering, settlement, ledger and timeline reconciliation; clean shutdown; single-session behaviour (two sequential Talk rooms) |
| **Partly** | Interruptions (9 events, 2 browser samples, recovery confounded); Stop (pressed, not assessed); latency (few valid samples) |
| **Not tested** | Power and Tempo; portfolio; disagreement; spoken reassessment card; mute and unmute; renewal beyond 10 min; conversation continuity; live captions; recognition accuracy; the experience checklist |

## 12. Revised readiness and acceptance requirements for the next Gate L1

**Prerequisites:** C1–C6 implemented and tested offline, reviewed, pushed, and the Mac updated to a pinned commit.

**Preflight additionally checks:**
- the turn-detector executor (C2);
- the build check covers Talk context.

**Acceptance adds:**
- live captions of the owner (interim → final) and Lucy (synchronised);
- spoken turns carry the selected match;
- exchanges are saved and history is used;
- no guard refusal during a natural conversation.

**Unchanged:** the latency targets and exceptions, the 90 % recognition threshold (outstanding unless separately measured), and the 22-prompt card.

## 13. Expenditure for the next evaluation

- **Expected:** about US$1.5–2.2 for a 12–15 min natural conversation (25–35 turns; the simulation was US$1.52–1.90; this session cost US$0.68 for 8 min with very short replies).
- **Programme:** **US$1.972030 left, so a US$2.50 cap no longer fits.** Preflight will refuse it. Owner decision:
  - (a) run with a US$1.95 cap: covers about 30 natural turns, but is tight for 40; or
  - (b) raise the programme maximum by at least **US$0.53**, to US$6.0975, for a US$2.50 cap. Rounding to US$6.50 leaves one further retry at about US$0.9.
- **Month:** US$13.48 + US$2.50 = US$15.98, just under the US$16 review point. Fine either way.

## 14. Effort (indicative)

| Work | Hours |
|---|---|
| C1 | 1–2 |
| C2 | 1–2 |
| C3 | 2–3 |
| C4 | 4–6 |
| C5 + C6 | 1–2 |
| Tests, simulation and report | 2–3 |
| **Total before the next Gate L1** | **11–18** |
| **CP9.8 remaining** | **30–48** (Gate L1 retry 2–3, C 7–11, D 6–10, F 5–8) |
| **Phase 9 remaining** | **72–116** |
