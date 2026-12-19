# CP9.8 Stage D: verbal paid-action confirmation and background completion (design proposal)

**Status:** design review only (owner authority, 19 Dec 2026). **Nothing here is implemented.** The protocol wording, the decisions in §13 and the implementation itself need owner approval. No paid call, no push, no CI. Gate L1 and CP9.8 remain OPEN.
**Base:** WP-E accepted (`f39f2b9`, `0f4df7d`); Option A prepared (`3ca1f8b`, `f5010f5`).

## 1. Scope and boundaries

- **In scope (P9-CP98-D4):** confirming by voice exactly the two paid actions already approved for verbal confirmation:
  1. **starting full match research**;
  2. **starting an existing bounded paid collaborative reassessment** (the B2 spoken-request card).

  Also in scope: the spoken handling of their start, progress, completion, failure, refusal, expiry and withdrawal; and the remaining Stage D items (§11).
- **Unchanged and out of scope:**
  - **Click-only:** accepting Lucy's reassessed assessment, and applying Your View.
  - **Prohibited:** portfolio, selection and stake changes; submissions; user-initiated API-Football calls.
  - **No new kinds of action**, no new financial ceiling or allowance, no model or reasoning change.
  - **No authority for the model.** The language model never confirms, and never decides that something was confirmed.
  - Fact-checks keep the approved bounded autonomous rule (P9-CP98-EVAL-DECISIONS); they are not part of this.
- **Not duplicated:** dynamic recognition vocabulary (done in WP-E). Adding "confirm", "research" and "reassessment" to the keyterms is a one-line change inside the existing builder (§9).

## 2. What already exists and is reused

| Existing (implemented, accepted) | Where | Reused for |
|---|---|---|
| Signed confirmation tokens: owner, match, action, run, thread, parent hash, originating reply, draft hash, expiry (10 min), nonce; the `sp` mark for spoken reassessment requests | `lucy/confirm.py` | The reassessment's identity. Research gets a new token action (§5.2) |
| `LucyService.confirm_card`: verify, then the screen-bound context check (`is_current(bound)`), the conversation guard with the newest-reply rule (writer lock), atomic argument recording, the single-use ledger identifier derived from the nonce, the in-flight lock and the reservation before dispatch | `lucy/service.py` | **The only execution path for a verbal reassessment confirmation** |
| `ResearchDesk.start(confirmed=True)`: allowance check, a per-owner-and-match job lock, the research reservation (`investigate`) | `lucy/research.py`, `research_service/investigate.py` | **The only execution path for a verbal research start**, behind a new offer check (§5.2) |
| WP-C card lifecycle: invalidating notices (`CORRECTED_MARK`, `MERGE_WITHDRAWN`), informational notices, `counts_as_reply`, the obsolete-result withholding (`WITHHOLD_OUTCOMES`) | `voice.py`, `history.py`, `worker.py` | Staleness of a pending verbal offer is the same rule as the card's |
| The WP-B speech-state gate, transcript consolidation (`absorb`), the residual suppression, match binding (`TalkContext`), Stop/Wait/Resume/End, idle expiry | `voice.py`, `talk_context.py` | Only a released, consolidated final utterance can confirm |
| The C4 rule: actionable results are withheld when the question became obsolete | `worker.py` | Unchanged |
| Deterministic speech (`speech.py`: currency, figures) and controller-spoken lines (acknowledgements, notices) metered by the synthesis allowance | `speech.py`, `voice.py`, `voice_budget.py` | Read-backs and announcements (§7, §8) |
| Owner-only data channel (`STATE_TOPIC`, destination = the owner's identity); the Talk handoff (signed metadata bound to owner, room and mode); renewal; single-owner Talk claim | `voice_worker.py`, `exclusive.py` | The relay of a confirmation to the owner's authenticated page (§5.3) |

## 3. Proposed owner-facing protocol (for approval)

**Principle:** an explicit, **action-specific** command spoken as a **whole utterance**, against **one** pending offer that the application (not the model) has **read back** with its match, its maximum cost and the fact that it has not started. Ordinary agreement never matches. A generic phrase ("yes", "confirm") is rejected because it cannot say *which* paid action is meant and is easily produced by conversation or background speech.

### 3.1 The offer read-back (deterministic; spoken and shown)

Spoken by the controller from the authoritative offer, never by the model:

- **Reassessment** (when the B2 card is drawn; replaces the current "confirm it on screen" line):
  > "That would be a paid reassessment of Leeds v Fulham, up to 9 US cents (8.5 reserved) from your allowance. It hasn't started. To start it, say 'confirm reassessment', or tap Confirm. To leave it, just carry on."
- **Research** (when the owner asks for it; §5.2):
  > "Full research on Leeds v Fulham reserves up to 78 US cents (about 35 cents is typical) and takes a few minutes. It hasn't started. To start it, say 'confirm research', or tap Start research. To leave it, just carry on."

The figures come from the action's reservation (`assessment_reserved_usd()`, `research.reserved_usd()`), shaped by `speech.py`. The screen shows the same card with the same figure.

### 3.2 Accepted confirmations (whole utterance, after normalisation)

The grammar is `[Lucy,] [yes|okay|ok,] [please] <verb> [the] <object> [please]`:
- **verb:** `confirm` or `start`;
- **object:** `research` (also `the research`, `full research`) **or** `reassessment` (also `the reassessment`, `reassess`).

The object must match the pending offer's action. Examples that **start** the action:
- "Confirm research."
- "Lucy, confirm reassessment."
- "Yes, start the research please."
- "OK, confirm the reassessment."

### 3.3 Refused or ignored (no action; most simply go to Lucy as conversation)

| Utterance | Why | What happens |
|---|---|---|
| "Yes." / "Yeah." / "Go on." / "Carry on." / "Do it." / "Sure." / "I agree." / "Fair enough." / "That sounds interesting." / "Love you, Lucy." | Not action-specific | Ordinary conversation. Lucy's rules (WP-C) already forbid saying a paid check started. If an offer is pending, the controller adds once: "To start it, say 'confirm research'." |
| "Don't start the research." / "No, not the research." / "Never mind the reassessment." | Negation | Ordinary conversation. "Cancel research" or "no research" dismisses the offer (free; §3.5) |
| "If I said confirm research, what would it cost?" / "Should I confirm the reassessment?" / "Would you start the research?" | Conditional, hypothetical or a question | Ordinary conversation |
| "She told me to confirm research." / "Confirm research and the reassessment." / "Confirm research for Arsenal." | Not the whole-utterance grammar (quoted, compound or extra content) | Ordinary conversation; nothing is started. A named match that differs is never re-targeted |
| "Confirm reassessment" while only a research offer is pending (or the reverse) | Object mismatch | Deterministic: "There's no reassessment waiting to start. The research offer is still on screen." |
| "Confirm research" while nothing is pending, the offer expired, or it was withdrawn | No eligible offer | Deterministic: "That offer has expired" / "isn't available any more" / "There's nothing waiting to start." Nothing is sent to the model |
| "Confirm the…" (cut off) / interrupted mid-phrase / an interim transcript | Incomplete or not final | Only released finals are considered; an incomplete phrase does not match the grammar |

### 3.4 Ambiguity and clarification

If the utterance is close to the grammar but not exact (for example, a single substituted word with a recognition confidence below threshold, or an object the matcher cannot attribute with certainty), nothing starts and the controller asks once, deterministically: "Did you want me to start the research? If so, say 'confirm research'." **A clarification never confirms by itself:** only an exact grammar match afterwards does. There is no automatic retry and no second clarification for the same offer.

### 3.5 Declining and expiry

- **Decline:** carry on talking (the offer stays on screen until it expires), tap Not now, or say "cancel research" or "cancel reassessment" (whole utterance; dismisses the card, free).
- **Expiry:** the card's existing 10-minute token expiry, plus a **voice window**: verbal confirmation is accepted only within 3 minutes of the read-back (proposed; §13 D3). Expiry is silent unless the owner later tries to confirm.
- **Other invalidations:** a match change, a newer reply (the newest-reply rule), a withdrawal or correction notice, Talk off or End.

### 3.6 After a confirmation (authoritative state only)

| Authoritative outcome (from the service) | Lucy says (deterministic) |
|---|---|
| `challenge_started` / research `started` | "Started. I'll tell you when it's done." |
| `challenge_returned` / research `already_running` | "That's already running." |
| `stale` / `context_changed` | "That offer isn't current any more, so nothing was started." |
| `insufficient_allowance` | "There isn't enough allowance left for that, so it didn't start." |
| `busy` / research `provider_busy` | "I couldn't start it just now. Nothing was charged. You can try again on screen." |
| relay failure or timeout (§5.3) | "I couldn't confirm that from here, so nothing was started. You can tap the button instead." |

The model is told the outcome only through the conversation record. It may discuss it, but cannot alter or anticipate it (existing WP-C rule 3).

## 4. Deterministic validation boundaries

| Step | Who decides | Deterministic? |
|---|---|---|
| Recognition | Deepgram (final transcripts only) | No; mitigated by the grammar and the read-back |
| Utterance boundary | WP-B gate and consolidation (released, final, consolidated) | Yes |
| **Is this a confirmation?** | `verbal.match(utterance, pending)`: normalisation, whole-utterance grammar, negation, conditional, question and compound rejection, object-to-action match | **Yes** (pure function, no model) |
| Which offer | the controller's pending-offer registry (one per action kind; the newest only) | Yes |
| Is the offer still valid? | the controller (voice window, match binding, Talk state), then the **service** (token, owner, expiry, screen context, conversation guard, newest reply) | Yes |
| Execution | `LucyService.confirm_card` / `research_start_offer` (the click path) | Yes |
| What Lucy says | deterministic templates from the service outcome | Yes |
| The model | sees the exchange afterwards; never consulted for authorisation | n/a |

A matching confirmation utterance is **not dispatched to the model**. That avoids a paid turn, and stops the model from improvising a confirmation.

## 5. State and authorisation flow

### 5.1 Reassessment (the B2 card)

1. A spoken request leads the engine to draft a challenge. The worker mints the `sp` token (unchanged), the card is published, and the web service stores it (`accept_card`; never auto-started, unchanged).
2. **New:** the controller registers a **pending offer** `{kind: reassessment, nonce, fixture_id, reply_seq, cost, read_back_at}` from the published card. It is only registered when the reply was delivered, not withheld, not merged and not superseded. It then speaks the read-back (§3.1).
3. The owner says "confirm reassessment". The gate releases the final utterance; `verbal.match` succeeds; the controller checks the voice window, the match binding and that Talk is on. The utterance is **consumed** (not dispatched) and the timeline records `verbal phase=matched`.
4. **Relay (§5.3):** the controller sends `{type: "verbal_confirm", nonce, kind}` to the owner's page only. The page finds the card with that nonce on the current screen and calls the **same** service method as the click, `confirm_card(token, bound)`, marking `via=voice` for audit.
5. The service outcome returns to the page and then to the worker (RPC `lucy.verbal_result`, nonce plus outcome code only). The controller speaks the outcome (§3.6), and the card redraws from authoritative state.
6. **Single use:** the nonce's ledger identifier (durable) plus `card_state` and the conversation guard. A click and a voice confirmation racing each other both enter `confirm_card`; the guard serialises them and the loser receives `challenge_returned`. Exactly one reservation is made.

### 5.2 Research (new offer token; nothing durable added)

1. The owner asks for full research in Talk ("research this match", "run the full research"). Deterministic detection of a research request is **not** proposed, because it would overlap ordinary conversation. Instead:
   - the model may answer that research is available;
   - the **controller** registers a research offer only when the owner says the action-specific request phrase "start research" or "full research" as a whole utterance;
   - or the owner presses Analyse on the research panel, which already shows the confirm dialog.
2. **New token action `research`** (`confirm.ACTIONS`), minted by the web service. It binds the owner, the match, the expiry, a nonce, and the **research state it was offered on**: the latest sealed run id (or none), and that nothing is running.
3. The read-back (§3.1), then "confirm research".
4. Relay as in §5.1 to a new `LucyService.research_start_offer(token, bound)`:
   - verify the token;
   - check the screen context;
   - check the state binding (a newer sealed run, or a running job, means `stale` or `already_running`);
   - set `card_state[n]` atomically under the session lock;
   - call `desk.start(owner, fid, confirmed=True, exclusive=True)`. `exclusive` is the existing database-level refusal when any research row is running.
5. **Single use without a migration:**
   - the pending offer is held only on the server (the client never supplies a research token for voice);
   - consumption is recorded under the session lock;
   - the state binding makes a replay after completion stale;
   - `exclusive` makes a replay during a run refuse.

   The one residual case is a restart of the web process within the token's lifetime after a *failed* run: the pending offer is lost with the process, so there is nothing to replay. A durable consumption table is an option (§13 D5), not a need.

### 5.3 Why the confirmation is relayed through the owner's page

The click path's authoritative checks need the owner's authenticated web session and the **screen-bound context** (`bound`: the match and generation actually displayed). Calling the service from the worker would need a new server-to-server credential and would bypass the screen check. Relaying through the owner's page:
- keeps **one** execution path;
- proves the owner's authenticated page is present and showing that match;
- shows the card transition the owner would see after a click.

If the page is disconnected, or does not answer within 5 s, the confirmation **fails closed** (§3.6). The relay message carries only the nonce and the kind; the page only ever confirms a card it already holds for the current screen.

## 6. Transactional and financial integrity (each requirement)

| Requirement | How it is preserved |
|---|---|
| Authenticated owner identity | Owner-only data channel (handoff-bound room), then the owner's signed-in web session; `confirm.verify(user_id=…)` |
| Current Talk session and room authority | Talk on, the claim not superseded (existing tick), `bridge.talk_allowed()` (renewal) checked before relaying |
| Current match context | Pending offer bound to `fixture_id`; `TalkContext` change clears it (as WP-B drops held questions); service `is_current(bound)` |
| Exact pending action identity | Nonce. One registry slot per kind, newest only |
| Proposal and discussion-state validity | The token's parent hash and draft hash; the newest-reply guard; research state binding |
| Expiry | Token expiry (10 min) and the voice window (3 min, proposed) |
| Effective grants | `require_talk` and entitlements at session start; the service's `_owner()` per call |
| Financial reservations | Unchanged: assessment reservation in `start_assessment`; research reservation in `investigate`; both before any dispatch |
| Monthly, programme, session and daily limits | Unchanged ledger checks; `insufficient_allowance` reported |
| Single-use execution and idempotency | Reassessment: nonce-derived ledger identifier (durable), `card_state`, guard. Research: `card_state` under lock, state binding, `exclusive` |
| Replay protection | Server-held offers only; consumed once; stale after state change |
| Concurrent confirmation | Guard serialisation (reassessment); session lock and desk job lock and `exclusive` (research) |
| Accurate settlement | Unchanged settlement paths |
| Explicit failure and refusal | Deterministic outcome lines (§3.6) and the card state on screen |
| Click and voice on the same action | Both use the same service call; the second gets `returned` or `already_running` |
| Obsolete, withdrawn, superseded or expired proposal | Rejected by the controller registry and again by the service; a matching phrase alone never revives it |

**No new ceilings, allowances or prices.**

## 7. Speech-recognition and conversational failure cases

| Case | Handling |
|---|---|
| Interim vs final | Only released finals from the WP-B gate; interims are never matched |
| Duplicate finals | Consolidation absorbs them; a second match on a consumed nonce gives "That's already running", with no second relay |
| Partial or interrupted phrase | Does not match the whole-utterance grammar |
| Misrecognition | The grammar is narrow and action-specific, with low-confidence near-misses handled by clarification only (§3.4); the read-back states the action and cost first |
| Negation, conditional, hypothetical, quoted | Rejected by rule (§3.3) |
| Acknowledgements and agreement | Never match; at most one reminder of the phrase per offer |
| Multiple or recently superseded actions | One slot per kind, newest only; superseded cards are cleared when the newest-reply rule moves on |
| Match change | Offer cleared at the first sign of the change (`stop_needed`) |
| Stop, Wait, Resume | Stop and Wait pause Lucy's speech. A confirmation spoken while paused is still a released utterance and is honoured (it is explicit); the outcome line waits for Resume if Lucy is paused (§8) |
| End, Talk off, idle expiry | Registry cleared; nothing relayed afterwards |
| Recognition reconnect (WP-E) | Updates only when settled; no effect on the registry |
| Session renewal, room takeover, disconnection | Renewal re-checks authority before relaying. Takeover stops Talk and clears the registry. A disconnected page means the relay fails closed |
| Stale events | Relay results carry the nonce; a result for a nonce no longer pending is logged and ignored |
| Withdrawal racing confirmation | The withdrawal notice is appended under the same writer lock: the guard sees a newer reply, so the result is `stale` |
| Capacity gone after display | The service's reservation decides: `insufficient_allowance` |

## 8. Background completion and spoken notification

### 8.1 What exists today

- **Reassessment:** `_post_result` (web process) appends Lucy's assessment, or the reason it didn't complete, as a conversation turn, with follow-up cards (accept stays click-only). Talk shows it in the transcript on the next redraw, but **nothing is spoken**.
- **Research:** the panel polls `research_progress` (running, then completed, failed, cancelled, budget, rejected). Nothing in Talk refers to it, and Lucy is instructed that only the panel starts research.
- **The rule already in force:** Lucy never says a paid check started, is running or finished unless the application shows it (WP-C rule 3).

### 8.2 Proposed

- **Source of truth:** only authoritative outcomes:
  - the reassessment result turn's status code;
  - `research_progress` terminal states.

  The page, which already polls or redraws them, sends `lucy.announce {kind, nonce, outcome}` (codes only) to the worker.
- **Lines (deterministic):**
  - "The research on Leeds v Fulham is finished. It's on screen."
  - "Your reassessment is done. My updated view is on screen; accepting it is up to you."
  - "The research didn't finish, so nothing was saved. The unused reservation is returned."
  - "That reassessment couldn't run: there wasn't enough allowance."
- **Delivery rules:**
  - spoken only when the owner is not speaking, Lucy is not speaking, no question is held and Talk is not paused;
  - otherwise queued, and delivered at the next such moment after Resume;
  - never interrupts; one per action (deduplicated by nonce); at most one announcement per 30 s (more are combined);
  - discarded if Talk ends (the result is on screen anyway).
- **Match changed in the meantime:** the line names the match ("the research on Leeds v Fulham…") and says it is on that match's screen. It never surfaces that match's content in the current match's conversation.
- **Ongoing work:** "Started. I'll tell you when it's done" at the start. No periodic progress speech; the screen shows progress.
- **Reconnect:** queued announcements survive a page reconnect within the grace period (worker memory). After Talk is restarted they are not replayed; the screen holds the result.
- **Cost:** each line is about 60–120 characters of synthesis within the existing allowance and reservation. If the synthesis allowance is exhausted, a visual notice replaces it (D6).
- **Captions and conversation:** announcements are notices (informational, `INFO_MARK`), so they never make a card stale and never count as Lucy's reply.

### 8.3 Relation to verbal confirmation

Announcements are the second half of the same flow: the confirmation starts the action, and the announcement reports its authoritative end. They share the nonce, the registry and the delivery queue. They can also be built and accepted independently, since they help click-started actions too.

## 9. Production files and database

| File | Change (proposed) |
|---|---|
| `lucy/verbal.py` (new) | Normalisation, grammar, rejection rules and the matcher; pure functions |
| `lucy/voice.py` | Pending-offer registry; interception of a matched utterance before dispatch; read-back and outcome lines; announcement queue and delivery rules; clearing on match change, Stop/End and expiry |
| `lucy/confirm.py` | Token action `research` with the state binding |
| `lucy/service.py` | `research_start_offer`; `via` audit mark on `confirm_card`; `mint_research_offer` |
| `lucy/research.py` | `start(..., exclusive=True)` passed through to `investigate` (existing parameter) |
| `lucy/worker.py`, `voice_worker.py` | Register offers from published cards; RPCs `lucy.verbal_result` and `lucy.announce`; the relay message |
| `lucy/assistant.py` (TALK_LAYER) | Reworded: "the owner confirms by saying the confirmation phrase Lucy reads out, or on screen; you never start or confirm anything" (prompt size +1 line) |
| `lucy/keyterms.py` | `confirm`, `research`, `reassessment` already present or added to `ANALYTICAL_KEYTERMS` (a vocabulary-version change, noted for Option A) |
| `lucy/voice_timeline.py` | Events `verbal` (phase: offered, matched, rejected with a reason code, relayed, outcome code) and `announce`. Codes only, never words |
| `app/lucy_static/lucy_talk.js`, `app/lucy_ui.py` | Relay handler (nonce to the card on the current screen, then the existing confirm callback with `via=voice`); outcome back to the worker; announcement forwarding from existing polls |
| **Database** | **No migration proposed.** The reassessment's single use is already durable; research single use as in §5.2. A durable consumption table would need migration `app_0017` (D5, not recommended now) |

## 10. Tests

- **Offline unit tests:**
  - the grammar: a table of about 150 accepted, refused and ambiguous utterances, including recognition variants (numerals, punctuation, case, fillers, "re-assessment");
  - the registry: newest only; clearing on match change, Stop/End, expiry and window;
  - outcome lines;
  - announcement scheduling (speaking, holding, paused, deduplication, rate);
  - the research token's state binding.
- **Service and PostgreSQL:**
  - `confirm_card` via voice is identical to a click (same outcomes for every state);
  - click and voice racing for the same nonce: exactly one reservation and one ledger row;
  - withdrawal racing a confirmation gives `stale`;
  - research: a replay after completion is stale; during a run it refuses (`exclusive`); allowance exhausted after display gives `insufficient_allowance`.
- **Real-SDK harness:**
  - a spoken "confirm research" (with fake recogniser finals, including duplicates and an interim-only phrase) leads to no model dispatch and one relay;
  - "yes" with an offer pending gives an ordinary turn and no relay;
  - a confirmation spoken during a held question is never treated as a confirmation until released;
  - an announcement during owner speech is delivered after quiet;
  - match change clears the offer.
- **Chromium:**
  - the relay finds only a card on the current screen;
  - a stale screen gives no confirm;
  - a disconnect gives a timeout and the outcome "couldn't confirm".
- **Mutations (about 20):**
  - remove negation rejection, whole-utterance anchoring, object-to-action match, voice window, match binding, single use, relay screen check, `exclusive`, state binding, announcement quiet check or deduplication;
  - dispatch a matched utterance to the model;
  - speak "started" before the outcome.
- **Scope (revised strategy):** the CP9.8 suites (shared controller, worker and page), PostgreSQL for the service races. The full CI-equivalent suite stays with WP-F.

## 11. Remaining Stage D scope and dependencies

| Item | Status | Dependency | Proposed effort |
|---|---|---|---|
| D1 verbal confirmation: reassessment | Design above | WP-C cards, WP-B gate | 8–11 h |
| D1 verbal confirmation: research (offer token, request phrase, service path) | Design above | D1 reassessment (shared registry and relay) | 5–7 h |
| Background completion announcements | Design above | Relay and registry (shared); usable for click-started actions too | 5–7 h |
| Reconnect behaviour of the above (registry and queue across a page reconnect) | In the above | — | (included) |
| Frequency review (Chat 30, Talk 45 per 600 s) | Needs live data; review after the targeted Talk check, no code expected | Live evidence | 0.5–1 h |
| Dynamic keyterms | **Done in WP-E** | — | — |
| Microphone recognition test | Prepared (Option A); paid run separately authorised | WP-F candidate | (live) |
| Tests, mutations, report | — | — | included above, plus 2–3 h report |
| **Total (implementation, targeted validation, report)** | | | **20–29 h** (earlier plan: 10–16 h; it did not cover a research offer token, a page relay, or announcements in this detail) |

**Recommended sequence:**
1. `verbal.py` and the grammar tests (no wiring), for owner review of the accepted and refused table.
2. The reassessment path (registry, read-back, relay, outcomes).
3. Announcements.
4. The research path.
5. Targeted validation.
6. WP-F.

Steps 2 and 3 could be accepted separately.

## 12. Live acceptance (later, separately authorised)

Folded into the planned targeted Talk check and final rehearsal (no separate paid session):
- one spoken reassessment confirmation and one spoken research start;
- at least three refused affirmatives ("yes", "go on", "do it") with an offer pending;
- one negated phrase;
- one confirmation during Lucy's speech (barge-in);
- one match change with an offer pending;
- one completion announcement while the owner is speaking, and one while paused.

Reconcile the reassessment (US$0.085 reserved) and the research (US$0.775 reserved, about US$0.35 typical) within the existing Talk allowance.

## 13. Decisions requiring owner approval

| # | Decision | Recommendation |
|---|---|---|
| D1 | The protocol: action-specific phrases "confirm research" and "confirm reassessment" (verb confirm or start; optional "Lucy", "yes" or "please"); no generic "yes" or "confirm" | Approve |
| D2 | Read-back before every verbal confirmation (both actions); research needs a spoken request or Analyse first | Approve |
| D3 | Voice window of 3 minutes from the read-back (the token's 10 minutes still applies on screen) | Approve, or choose 2–5 minutes |
| D4 | Relay through the owner's page (fails closed if the page is disconnected) rather than a new server-to-server credential | Approve |
| D5 | No migration: research single use by server-held offer, session lock, state binding and `exclusive`; a durable consumption table only if required | Approve (no migration) |
| D6 | Background announcements as in §8 (deterministic lines; quiet-only; one per action; 30 s spacing; match named if changed) | Approve |
| D7 | The TALK_LAYER wording change (§9) | Approve the principle; exact text with the implementation |
| D8 | Sequence and separate acceptance of the reassessment path, announcements and the research path | Approve |
| D9 | Implementation authority (offline, targeted validation, local commits) | Owner's call |
