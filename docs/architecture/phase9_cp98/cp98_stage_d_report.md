# CP9.8 Stage D: verbal paid-action confirmation and background announcements (implementation report)

**Status:**
- **Done:** implemented, refined (E1–E6) and verified locally with **targeted, simulated offline tests**; accepted offline by the owner (20 Dec 2026) subject to the refinements and verification in §18. Committed locally (implementation and acceptance separately).
- **Not done:** not pushed; no CI; no paid call.
- **Not established offline:** live recognition of the phrases, whether read-backs are heard, announcement timing with real audio, and real spending.
- Gate L1 and CP9.8 remain OPEN.

**Base:** `f5010f5` (Option A, on WP-E `f39f2b9`/`0f4df7d`). **Design:** `cp98_stage_d_design.md` (proposal, uncommitted). **Live procedure:** `docs/evaluation/cp98_stage_d_live_tests.md`.

## 1. Decision register D1–D9 and final disposition

| # | Proposed (design §13) | Owner direction (19 Dec) | Final disposition (implemented) |
|---|---|---|---|
| D1 | Action-specific phrases, with verb "confirm" or "start" | Only "confirm research" and "confirm reassessment", plus enumerated "Lucy", "yes" and "please" variations. "Start …" never authorises | **Implemented as refined.** "Start research" is a **request** (it leads to a read-back), never a confirmation; "start reassessment" is refused deterministically |
| D2 | Read-back before every verbal confirmation; research needs a spoken request first | Application-generated read-back covering the action, match, reservation versus expected charge, not started, exact phrase and on-screen option | **Implemented.** Reassessment: the read-back replaces the old "confirm it on screen" line, spoken after the reply. Research: spoken after "start research". Both come from authoritative data, never the model |
| D3 | 3-minute window | Approved: starts only on **delivered** read-back; never extends the offer; repeated read-backs do not create new windows | **Implemented exactly.** "Delivered" means LiveKit reported the read-back sentence played to its end on a bound handle, not refused by the synthesis allowance. Interrupted, unknown or refused means no window |
| D4 | Relay through the owner's page | Approved; the server validates everything; stale, duplicate and old-room relays fail | **Implemented with a signed grant** (owner, offer nonce, offer version, Talk room; 20 s) that the web process verifies, plus a check that the room is the owner's newest Talk room. The page only forwards |
| D5 | No migration | Approved in principle, with demonstrated guarantees | **Implemented without a migration:** durable single use of a research offer through a claim marker in the conversation history (writer lock, one transaction). Restart, replay and races were demonstrated (service and PostgreSQL tests) |
| D6 | Background announcements | Approved with the listed behaviours; 30 s spacing | **Implemented.** Status questions are answered by Lucy from the stored conversation (the result turn is saved at completion) and the research tools; no new mechanism (§6) |
| D7 | Talk instruction wording | Approved in principle | **Implemented:** one paragraph reworded, +214 characters (about 55 tokens per Talk call) |
| D8 | Sequence, with separate acceptance of parts | Owner's sequence given | **Followed in order.** Everything is in one uncommitted change set, so the parts can still be accepted separately at review |
| D9 | Implementation authority | Granted (local, uncommitted) | Used; nothing committed |

**Further implementation decisions for owner confirmation (no new authority assumed):**

| # | Decision | Why | Note |
|---|---|---|---|
| E1 | "Cancel research" / "cancel reassessment" (enumerated prefixes only) ends **spoken** eligibility. The card stays on screen | In the design (§3.5); it only narrows authority | It does not dismiss the card |
| E2 | Near-misses of 8 words or fewer get a fixed line instead of the model. Examples: "confirm the research", "don't confirm research", "Confirm.", "start reassessment", or a questioned phrase. Longer sentences go to Lucy as ordinary conversation, and nothing starts | Fails closed without swallowing real analytical questions | The 8-word threshold is a judgement |
| E3 | Research request phrases: "start research", "start full research" (enumerated prefixes) | A clear request distinct from confirmation | Starts nothing; offering costs nothing |
| E4 | A research offer writes an informational notice ("Full research offer for X v Y: not started…") that anchors its card. Confirming writes "Full research confirmed by voice." or "…on screen." | Visible audit; the durable claim | Informational: never makes a reassessment card stale |
| E5 | An offer made in the previous research week is refused as stale | The claim is per research week | Edge case only |
| E6 | Announcements also cover click-started research and reassessments, while Talk is on | The same authoritative outcomes | Spoken only in Talk |

## 2. Final verbal confirmation protocol (implemented)

- **Normalisation:**
  - Unicode NFKC, then lower case;
  - "re-assessment" or "re assessment" read as "reassessment";
  - tokens are letters, digits and apostrophes, so punctuation and spacing are ignored;
  - a question mark or quotation marks are recorded and only ever **refuse**. The grammar itself contains no question words, so punctuation is never relied on to recognise a statement.
- **Accepted (whole utterance only):** `[prefix] confirm research|reassessment [suffix]`.
  - Prefix: none, "lucy", "yes", "please", "yes lucy", "lucy please", "yes please", or "yes lucy please".
  - Suffix: none, "please" or "lucy"; "please" at most once.
  - Examples: "Lucy, confirm research." "Please confirm research." "Yes, confirm reassessment." "Yes, Lucy, confirm research please." "Confirm reassessment, please."
- **Never authorising:**
  - ordinary agreement (yes, yeah, go on, carry on, do it, go ahead, I agree);
  - "start research" or "start reassessment";
  - negations, conditionals and questions;
  - quoted or hypothetical phrases, compound requests, partial phrases, "confirm" alone, any extra word ("okay confirm research", "confirm the research").

  The tests cover 80+ phrases.
- **No fuzzy, substring or model interpretation.** A matched utterance is never sent to the model.
- **Ambiguity fails closed.** It gets a fixed line ("I haven't started anything. To start it, say exactly 'confirm research', or use the button on screen.") or goes to Lucy as ordinary conversation, where nothing can start.
- **Residual limitation:** deterministic matching applies to the **transcript**. It cannot guarantee the recogniser transcribed what the owner actually said. Mitigations:
  - the phrase is narrow and action-specific, and follows a read-back that names the action, match and cost;
  - the outcome is said back, and the card shows it.

  Deepgram's word confidence is not available on this path and is not used.

## 3. Exact offer binding and read-back eligibility

- **Offer identity:** the signed card's nonce plus its **version** (a digest of the exact token). Beyond that it binds:
  - the owner and match (token);
  - the action type;
  - the reservation (the card's configuration);
  - expiry (the token's, converted to the controller clock);
  - the research state (for research: the newest sealed run id);
  - the discussion state (reassessment: parent and draft hashes, checked by the service).
- **One pending offer per kind.** A newer offer of the same kind **replaces** the older one, whose spoken confirmation then fails.
- **Speech-start snapshot.** When the owner starts speaking, the controller records which offer of each kind exists. A confirmation must name the offer that existed then and is still current. A confirmation that began before an offer existed, or before it was replaced, fails ("changed"): it never authorises the newer offer.
- **Eligibility.** Spoken eligibility requires:
  - the read-back delivered (§1 D3);
  - within 3 minutes of delivery, capped by the offer's expiry;
  - the same match as the current Talk context;
  - Talk on and the Talk handoff valid.

  A repeated read-back never reopens or extends the window (at most two read-back attempts per offer).
- **Ended by:**
  - a match change (any accepted context update);
  - a withdrawal or correction;
  - a newer Lucy reply on the match (the newest-reply rule, mirrored);
  - Stop or End or Talk off (all offers);
  - cancellation;
  - expiry.
- **Only complete, released utterances are judged.**
  - An utterance LiveKit commits while the owner is still speaking is held by the WP-B gate and judged only once released, as the consolidated whole.
  - A phrase inside a longer utterance is not a confirmation.
  - Duplicate and cumulative finals are absorbed first; a repeat after a relay says "already confirming" or "already confirmed", never a second relay.
  - Interim transcripts never reach this path.

## 4. Authenticated relay and transactional integration

1. **Worker:**
   - matches the phrase and checks eligibility;
   - mints the **grant**, signed with the Lucy session secret: owner, nonce, version, Talk room, kind, 20 s expiry;
   - sends `{channel: "verbal", n, g, k}`. That carries no words: only the nonce, the grant and the kind.
2. **Page** (`lucy_talk.js`):
   - drops the relay if it came from an older room, or is malformed;
   - otherwise hands `{n, g}` to the Dash callback with the screen binding it shows (`lucy-ctx-cur`).

   The page never decides validity.
3. **Web process** (`LucyService.confirm_verbal`):
   - verifies the grant: signature, owner and freshness;
   - checks that the grant's room is the owner's **newest issued Talk room** (an older room after takeover or expiry is refused; after a web restart no room is known, so it fails closed);
   - finds the offer **in its own card store**, by nonce, as a research offer or a *spoken* reassessment card only;
   - checks the token's version against the grant;
   - then calls **the same `confirm_card`** as a click (`via="voice"`).

   `confirm_card` refuses any other action on the spoken route. These are two independent filters, each tested by mutation.
4. **Outcome:** the outcome code goes back to the worker (RPC `lucy.verbal_result`, accepted only for an offer that worker relayed; duplicates and stale reports are ignored). The worker says the **authoritative** line.
   - **No answer within 6 s:** "I couldn't get an answer back from the screen, so I can't tell you whether it started. Please check the card on screen." It never claims an outcome; a late answer is still said.

**Unchanged and reused:**
- the owner and effective-grant checks;
- screen-bound context;
- the conversation guard (writer lock, newest reply);
- atomic argument recording;
- the nonce-derived single-use ledger identifier;
- reservations before dispatch;
- settlement;
- the refusal messages.

**Click and voice at once:** both enter `confirm_card`; exactly one reservation results (race tests).

## 5. Signed research offer

- **The offer:**
  - created by the worker when the owner says "start research": a token with `act: research`, owner, match, the newest sealed run id, the anchor notice's seq, a 10-minute expiry and a nonce;
  - pre-checked (a running row means "already running"; a short allowance means "can't cover");
  - shown as a card ("Run full research on X v Y?", "Reserves US$0.78 … usually lower", Confirm research / Not now);
  - read back.

  Creating an offer reserves nothing.
- **Confirmation** (click or voice; `_confirm_research`), in order:
  1. screen check;
  2. the in-memory single-use check;
  3. an offer from the previous research week is refused;
  4. the **state binding** (the same newest sealed run, nothing running);
  5. the allowance pre-check;
  6. the **durable claim** `claim_once` (conversation history, the thread's writer lock, one transaction: at most once across tabs, processes, restarts and replays; PostgreSQL race test, 6 connections);
  7. the existing `ResearchDesk.start` with the **existing exclusive database gate** (`exclusive=True`: refused if any research row is running in any process).

  The research panel's own start is unchanged.
- **Ephemeral versus durable state:** spoken eligibility is ephemeral (it ends on restart or disconnect). Execution and settlement depend on the durable claim, the ledger reservation and the database gate.

## 6. Background notification

- **Source:** authoritative outcomes recorded by the web process:
  - the reassessment result turn (completed, rejected, failed, refused);
  - the research job's terminal outcome (completed, rejected, failed, cancelled, budget, provider busy, not eligible, already running).

  The page polls every 2 s while Talk is on and forwards **codes and the match label** (RPC `lucy.announce`). The first poll only takes the current position: older outcomes are not announced.
- **Delivery:** deterministic lines naming the match, for example "The research on Leeds United v Fulham is finished. It's on screen." They are spoken only when:
  - the owner is not speaking and has been quiet for 3 s;
  - Lucy is not speaking;
  - no question is held;
  - Talk is not paused (Stop or Wait), and Talk is on.
- **Queue rules:**
  - deduplicated by event id;
  - at least **30 s** between announcements;
  - up to 3 combined, the rest summarised ("N more finished; they're on screen"), never silently dropped;
  - an undelivered line is offered once more;
  - nothing after Talk ends;
  - a relay from an old room is dropped.
- **No delays elsewhere:** screen updates, settlement and the availability of results are not delayed (they are separate). The card state is drawn on the next redraw; the conversation shows the result turn immediately.
- **No extra model call.** If the synthesis allowance refuses a line, it counts as not delivered; the screen holds the outcome.
- **Status questions:** answered by Lucy from the stored result turn and the research tools, without waiting for the announcement interval.

## 7. Files changed

| File | Change |
|---|---|
| `lucy/verbal.py` (new) | Grammar; `OfferBook`; grant mint and verify; read-back, refusal and outcome lines; `Announcements` |
| `lucy/voice.py` | Interception before dispatch (direct and gate release); speech-start snapshot; reassessment read-back as the reply's final notice; delivery detection on bound reports; relay, timeout, outcome; research request; controller lines; announcements; ends offers on withdrawal, newer reply, match change and Talk off |
| `lucy/worker.py` | `offer_info`, `research_offer`, `verbal_grant`, `send_verbal`; `TextHandler.research_offer_token` |
| `lucy/voice_worker.py` | RPCs `lucy.verbal_result`, `lucy.announce` (Talk handoff required); `on_context` on accepted match changes |
| `lucy/service.py` | `confirm_card(..., via)`, research branch and voice guard; `confirm_verbal`; `_confirm_research`; completion events; research card state |
| `lucy/confirm.py`, `lucy/cards.py` | `research` token action; card wording, outcomes, notices |
| `lucy/history.py`, `backend/repositories/conversations.py` | `claim_once` (in-memory and PostgreSQL) |
| `lucy/research.py` | `start(..., exclusive, on_done)`; the exclusive refusal reported as "already running" |
| `lucy/sessions.py`, `lucy/web.py` | `talk_room` (newest issued Talk room); action events |
| `lucy/voice_timeline.py` | Events `verbal`, `line`, `announce`; reason codes; notice code `verbal_readback` |
| `lucy/assistant.py` | TALK_LAYER paid-checks paragraph (D7) |
| `app/lucy_static/lucy_talk.js`, `app/lucy_ui.py` | Relay (stale-room drop, validation), callbacks for the relay and announcements; card states |
| Tests | `test_cp98d_verbal.py` (127), `test_cp98d_integration.py` (9), `backend/test_backend_cp98d_claim.py` (3); `test_cp98wpc_cards.py` wording assertion updated (intended) |

**Architecture:** no new service, table, migration, provider, credential or model call. One new signed artefact (the grant) uses the existing session secret. The Chat path is unchanged; the shared instruction rules are unchanged.

## 8. Financial and privacy safeguards

- **Financial:**
  - no new ceilings, reservations, allowances or prices;
  - reservations are confirmed from configuration: research **US$0.775** (`research.reserved_usd()`), reassessment **US$0.085** (`assessment_reserved_usd()`). The "about US$0.35 typical" research figure is an estimate (Run 3: US$0.3468);
  - read-backs and announcements go through the existing synthesis gate and allowance;
  - a recognised phrase avoids a model turn.
- **Talk instructions:** +214 characters (about 55 tokens, roughly US$0.0001 per Talk call at uncached rates; an estimate).
- **Privacy:**
  - timeline events carry codes only (free text is dropped by the schema);
  - the relay carries no words;
  - nothing new is stored except the two informational notices (offer and confirmation);
  - no profile values; no browser storage.

## 9. Targeted tests (as run)

- **New Stage D tests** (final run, three consecutive full runs): 136 passed each time (127 + 9). PostgreSQL claim tests: 3 passed.
- **Scope of the targeted regression,** justified by shared components (controller, service, worker, page, conversation stores, research desk): 73 files:
  - every CP9.8 suite;
  - CP9.6F worker;
  - CP9.6 S1, S2 and S3 (cards, collaboration, corrections, refinement);
  - CP9.6D UI, CP9.6E research, CP9.6F history;
  - the CP9.8 PostgreSQL suites and the PostgreSQL history suites.

  It was run in 4 shards on the local clusters. It is not the full CI-equivalent suite.
- **Initial run: 1,243 passed, 1 skipped (owner-Mac-only), 2 failed.** Both failures were in `test_cp98b_session_privacy.py`: the Talk session endpoint raised on a test session object without a lock. Fixed by making the room record tolerant; production sessions always have the lock.
- **One intended expectation change before that run:** `test_cp98wpc_cards.py` asserts the new Talk wording (same principles).
- **Changes after the initial run:**
  - the room-record fix;
  - the voice guard in `confirm_card`;
  - the voice lookup narrowed to spoken cards;
  - strengthened and added tests;
  - a floating-point comparison made tolerant.
- **Affected files re-run: 263 passed.** The 73-file scope was **not** re-run as a whole.
- Lint and format clean.

## 10. Mutation results

33 mutations: **32 caught, 1 equivalent.**

**First pass (31 mutations):** 28 caught, 3 survived:
- **D6 (equivalent):** the window check in `check()`. `expire()` runs first with the identical condition; the check stays as a defensive guard.
- **D26:** the restart test passed on state binding alone. The test was strengthened to hold the research state unchanged, so only the durable claim protects; then caught.
- **D25 (voice reaching click-only actions):** the test passed for an unrelated staleness reason. While strengthening it, the strengthened test **failed without any mutation**, so the first "caught" result for D25 is not valid evidence. That exposed a real gap: the voice lookup matched a *typed* reassessment card by nonce (only the new guard then stopped it).
  - The lookup was narrowed to spoken cards.
  - A kind-mismatch test was added.
  - D25 was re-run and verified caught by the intended test.
  - New D32 (guard removed) and D33 (lookup filter removed): caught.

**Covered (each caught):**

| Area | Mutations caught |
|---|---|
| Grammar | "start" accepted; extra words; question; quotes |
| Read-back | read-back not required; window extended by a repeated read-back |
| Offer binding | speech-start binding; other match |
| Grant | signature unchecked |
| Announcements | deduplication; spacing; spoken over the owner; spoken while paused |
| Delivery and dispatch | delivery without a bound report; phrase sent to the model; judged mid-speech |
| Session state | expired handoff; duplicate outcome; Talk off; match change; withdrawal |
| Server checks | room unchecked; version unchecked; click-only by voice; typed cards; voice guard |
| Research execution | durable claim; research state binding; allowance pre-check; exclusive gate |
| Page | relays malformed offers; relays from a stale room |

## 11. WP-A to WP-E regression evidence

The 73-file scope includes every WP-A to WP-E suite: measurement, gate and merge, cards and withdrawal, personality and speech, recognition and interface, and the real-SDK and PostgreSQL suites.

**Changes in accepted areas:**
- **WP-C:** the Talk instruction paragraph (D7). Its wording test was updated as an intended change.
- **WP-E:** the controller's speech-state handler order is unchanged. Stage D takes a snapshot at speech start (additive).

No other accepted behaviour changed.

## 12. Remaining live acceptance requirements

See `docs/evaluation/cp98_stage_d_live_tests.md`. Requirements:
- the phrases are recognised with the intended microphone;
- read-backs are heard and understood (playback completion is evidence that audio played, not that every word was heard or understood);
- ordinary agreement starts nothing in real conversation;
- outcome and announcement wording and timing are accurate;
- captions are correct;
- spending reconciles.

## 13. Provider and financial prerequisites (before live authority)

- **Fresh readings:** ledger (programme, month), OpenAI usage, Deepgram balance, Cartesia allowance (reset 3 Jan), LiveKit plan.
- **Estimated addition to the targeted Talk check:** about US$0.6–0.9 cash, peak open reservations under US$1.5. That is one research run (US$0.775 reserved), one reassessment (US$0.085) and about 10 turns. It is within the US$10.00 Talk allowance; no new authority is requested.
- Spike spending (microphone test) is a separate reconciliation line.

## 14. Development estimates (reconciled)

| Item | Earlier estimate | Status |
|---|---|---|
| Dynamic keyterms | Stage D 2–3 h (earlier plans) | **Done in WP-E**; not counted again |
| Microphone harness | 1 h (Option A) | **Done** (Option A) |
| Verbal confirmation, reassessment path | 8–11 h | **Done** (implementation and targeted validation) |
| Signed research offer and path | 5–7 h | **Done** |
| Page relay | (within the above) | **Done** |
| Background announcements | 5–7 h | **Done** |
| Report and targeted validation | 2–3 h | **Done** |
| **Stage D total (the 20–29 h estimate)** | 20–29 h | **All items in the estimate implemented**; no items added outside it (elapsed effort is not tracked in comparable hours) |
| Frequency review (Chat 30, Talk 45 per 600 s) | 0.5–1 h | Remains; needs live data |
| Fixes from owner review or live findings | — | Contingency 2–4 h |
| **Remaining CP9.8 development** | | **About 3–5 h**, plus review |
| **WP-F** (full CI-equivalent and full-SDK suites, integrated candidate, GitHub CI after authority) | 5–8 h | Not started |
| Live sessions (targeted Talk check, microphone test, final rehearsal) | owner time | Not authorised |

## 15. Limitations and deviations

- **Limitations:**
  - **Transcription:** the residual limitation in §2, and no confidence scores.
  - **Delivery:** read-back delivery is LiveKit's playback report: audio played, not proof of being heard.
  - **Web restart:** after a web restart, spoken confirmation is refused until Talk is restarted (the newest room is held in memory). It fails closed; on-screen confirmation still works.
  - **Event loss:** completion events are held in memory. A web restart loses pending announcements; the screen holds the outcomes.
  - **Research panel:** the panel's own progress view refreshes on its next draw; the conversation card and notices update immediately.
  - **Week boundary:** offers from a previous research week are refused (E5).
  - **Two speech-start edge cases:** a confirmation whose speech began before a replacement offer existed fails, even if the owner meant the new one (fail closed). Likewise, an utterance without a LiveKit speech-start event uses the previous snapshot.
- **Deviations:**
  - **D1** refined as directed.
  - **E1–E6** are implementation decisions listed for confirmation.
  - **Status questions** use the existing stored record (no new mechanism).

## 16. Outstanding Stage D requirements

- The frequency review, with live data.
- Live validation of everything above.
- Owner decisions on E1–E6.

Nothing else from the approved Stage D scope is outstanding.

## 17. Readiness for WP-F

Ready once the owner has reviewed and accepted this change set and decided E1–E6. Recommended order:
1. Owner review, then fixes.
2. A local commit (implementation, then acceptance).
3. WP-F: full CI-equivalent, full-SDK and PostgreSQL suites on the integrated candidate, then GitHub CI on authority.
4. The targeted Talk check with the Stage D scenarios.
5. The microphone test.
6. The final rehearsal.

## 18. Owner acceptance refinements and final verification (20 Dec 2026)

### 18.1 Final dispositions E1–E6

| # | Owner decision | Implemented |
|---|---|---|
| E1 | Approved with refinement: cancellation withdraws the exact pending, unexecuted offer (voice **and** screen), resolved by authoritative transactional state | A spoken "cancel research/reassessment" is relayed like a confirmation. The signed grant now carries the action, so the server decides between confirm and cancel. The web process **claims the offer as cancelled** with the same durable once-only marker a confirmation takes (one transaction under the thread's writer lock). Whichever comes first wins, and the other learns exactly what happened. The card shows "Cancelled. Nothing was started."; a later click or confirmation says it was cancelled; after a restart the durable claim still refuses it. If confirmation had already won: "That had already been confirmed, so it wasn't cancelled." Only the exact offer present when the owner began speaking is affected; the other kind's offer is untouched. No new mechanism cancels a running action; Stop and Wait are unchanged; "I'll confirm it on screen" changes nothing |
| E2 | Approved; distinct wording | Near-miss reminder: "Nothing has started yet. To start it, say exactly '…', or use the button on screen." Negation: "Okay, I'll leave it. Nothing has started." (no invitation to confirm). "On screen": "Okay, it's on screen whenever you're ready." Cancellation: E1. Ordinary agreement and longer sentences: Lucy as conversation (nothing can start) |
| E3 | Approved; natural requests where clear | Only the two fixed phrases were supported before. **Smallest safe integration:** a deterministic request recogniser. It needs an action verb closely followed by "research" ("do some research", "run your full research", "undertake your full research", "carry out the research"), at most 16 words, and no question about existing research ("what does your research say"), hypothetical, negation, "did you do any…" or confirmation word. It leads only to the validated offer and the application's read-back. A request naming another match ("…for Brentford versus Newcastle" while Leeds v Fulham is on screen) is clarified, not offered. Ambiguous or longer wording goes to Lucy, whose instructions say she never starts anything. No model tool and no second execution path were added |
| E4 | Approved | The offer, confirmation and cancellation notes are informational (`notice:informational`): they never make a card stale. Validity is decided by the durable claim, the research state binding and the existing WP-C rules (tested: a research offer's notes leave a reassessment card actionable) |
| E5 | Approved | Unchanged: an offer issued before the current research week's start is refused (tested both sides of the boundary within the offer's 10-minute life) |
| E6 | Approved | Unchanged: completion events come from the authoritative outcome whatever the confirmation route, deduplicated by event id (one per outcome, not per component) |

**Change to an accepted path (WP-C), recorded.** A *spoken* reassessment card (B2 `sp` mark) is now claimed durably by its confirmation, by click or voice, before the existing guard. That is what lets a cancellation and a confirmation resolve atomically. The accepted WP-C outcome codes are unchanged: a confirmation that loses the race still reports "already recorded". Typed cards are unchanged. A consequence: a spoken card whose first confirmation was refused (stale or short of allowance) cannot be confirmed again; the owner asks again for a new card.

### 18.2 Durable single-use marker (verification)

- **What it is:** a conversation-history row carrying `lucy:research_offer:<nonce>` or `lucy:offer:<nonce>` (and `lucy:offer_cancelled` for a cancellation). It is written by `claim_once` in one transaction under the thread's advisory writer lock, the same lock the WP-C guard takes.
- **Retention:** conversation rows are **insert-only for the web role** (no UPDATE, DELETE or TRUNCATE grants, `app_0015`). The only cleanup, `purge_expired_conversations()`, deletes rows **older than the current research week**, and offers from earlier weeks are refused (E5). So no permitted process removes a marker while its offer can still execute. Trimming the model's context never deletes rows.
- **Failure boundaries:**
  - **Crash after the claim, before research starts:** nothing is reserved or charged. The offer is consumed, a replay is refused, and the owner asks for a new offer. A start that raises is now caught: "couldn't be started; nothing was charged" (a fix from this verification; test).
  - **Crash or response loss after research starts:** the research row and reservation are durable. The existing abandoned-reservation settlement applies (unchanged), the claim refuses a replay, and the exclusive database gate refuses a second run while one is running.
  - **Duplicate after a page refresh or Talk restart:** the claim refuses it (tests with in-memory state cleared).
  - **Replay after cleanup:** impossible within the offer's life (above).
  - **Voice and screen at once:** exactly one start (race tests, service and PostgreSQL).
  - **Cancel and confirm at once:** exactly one consistent outcome pair (race test).
- **Reassessment:** the nonce-derived ledger identifier stays the durable single use of the paid call. The new claim adds the cancellation boundary.
- **No migration was needed.**

### 18.3 Session-lock tolerance (verification and correction)

- The tolerance added earlier was in **production** code (`web.py`): `with getattr(s, "lock", None) or nullcontext()` around recording `s.talk_room`. It guarded only the *recording* of the newest Talk room, not any authorisation, and production `Session` always has its lock. So it was not a bypass, but it was unnecessarily permissive in principle.
- **Corrected:** production is strict again (`with s.lock:`). A session without its lock now fails the Talk start (closed). The test stand-in in `test_cp98b_session_privacy.py` was given a real lock instead.
- **Authority is unchanged:** the room check in `confirm_verbal` reads `talk_room` under the session lock. An older room, or no recorded room (after a restart), is refused. Takeover and expiry safeguards are untouched. Affected file re-run: 13 passed.

### 18.4 Late confirmation outcomes (verification)

- **Never succeeded:** the server says so; the outcome line is said.
- **Succeeded but the answer arrived late:** after the 6 s timeout Lucy says she can't tell whether it started (never "nothing started"). The late authoritative answer is still accepted once and said; a duplicate report is ignored.
- **Unknown:** a repeat of the phrase meanwhile neither relays again nor claims an outcome: "I'm still waiting to hear whether that one started… Please check the card on screen." This is a fix from this verification: it previously said "already confirmed".
- **No second execution:** another confirmation of the same offer meets the card state, the durable claim and the ledger identifier.
- **The successful outcome stays discoverable:** card state, the conversation note and the completion announcement.
- **No automatic retry.** Settlement is unchanged.

### 18.5 Tests for the acceptance step

- **Stage D files:** 159 + 9 passed. PostgreSQL claim tests: 4 passed.
- **Refinement-affected files** (Stage D, WP-C cards, CP9.6 S3 suites, session privacy, controller, WP-E recognition, PostgreSQL cards and conversations): **371 passed.**
- **Refinement mutations: 11 of 11 caught:**
  - cancel claims nothing;
  - a spoken card is not claimed on confirmation;
  - "already confirmed" is reported as "cancelled";
  - the grant's action is ignored;
  - a previous-week offer is accepted;
  - the cancelled state is ignored;
  - the natural request rule is removed;
  - an other-match request is offered;
  - a negation is treated as a near-miss;
  - a timeout is reported as confirmed;
  - cancel works without the speech-start binding.

  Together with §10: 44 Stage D mutations, 43 caught, 1 equivalent.
- **Not re-run:** the complete 73-file scope (deferred to WP-F, as directed).
- **Evidence recorded as reported:** Stage D 136 passed on three consecutive runs; PostgreSQL 3 passed; the initial 73-file run 1,243 passed, 1 skipped, 2 failed; the affected re-run 263 passed; mutations 32 of 33 caught with 1 equivalent. The invalid first D25 result and its valid re-verification, and the genuine defects found, are retained in §10 and §15.
