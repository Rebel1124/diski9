# CP9.8 K2 clarification gate — findings and proposed corrections (K3 not started)

- **Date:** 17 December 2026
- **Responds to:** "CP9.8 — K2 Independent Review, Targeted Clarifications and K3 Implementation Authorisation", section 2
- **Outcome:** **Stopped at the gate (section 2.5).** Question 2.1 needs a material behavioural correction to K2 (proposal C1). Two smaller corrections (C2, C3) and one decision (C4) are also proposed.
- **Not done:**
  - no runtime code changed;
  - K3 not started;
  - K2 offline acceptance not recorded (it waits for these to be resolved).
- **Status:** Gate L1 and CP9.8 remain OPEN and NOT ACCEPTED.

**Evidence base.** `tests/test_cp98k2_clarifications.py`: 11 offline tests on the real `TextBridge` over the scripted engine. Tests named `…_current_gap` characterise behaviour a proposal would change.

**Commits.** Seven local commits confirmed, all unpushed: `713048e`, `14cd77f`, `78c9537`, `dd942ab`, `ab10548`, `1f9b814`, `8e124f4`.

---

## 2.1 Additional questions versus material corrections

| Case | Current handling | Adequate? |
|---|---|---|
| **Additional independent question.** Example A: "And how do their Power and Tempo ratings compare?" | An addition: the original answer, then one combined follow-up turn | **Yes** [C] |
| **Explicit change of intention**: "Actually, forget that. Let's talk about my portfolio." | The original is superseded (no further dispatch, no card); the new question is answered | **Yes** [C] |
| **Material correction / revised assumption.** Example B: "Actually, assume he's unavailable for this discussion." | Treated as an **addition**. The original answer, built on "striker available", is spoken first and unqualified; then the follow-up | **No** [C] (`test_a_material_correction_is_treated_as_an_addition_current_gap`) |
| **Corrected team, player or number**: "No, I meant Leeds, not Newcastle."; "Sorry, that should be 0.1, not 0.05." | The same: the original is spoken first, unqualified | **No** [C] |

**Why:** the closed lists recognise only explicit change-of-intention openings. A correction is neither a change of subject nor an independent question, so it falls into "addition".

### Proposal C1 (material, for review)

**What counts as a correction.** A deterministic closed-list class, `correction` (no paid classifier). After optional lead words ("actually", "no", "sorry", "oh", "wait", "lucy"), the utterance either:
- opens with one of: "I meant", "I mean", "what I meant", "correction", "let me correct that", "assume", "let's assume", "suppose", "make that", "that should be", "it should be", "I should have said"; **or**
- has the contrast form "<A>, not <B>" (as in "Leeds, not Newcastle" or "0.1, not 0.05").

"Actually" or "instead" alone remain additions. Anything not on the list remains an addition: ambiguity preserves, as now.

**Before any of the answer is audible:**
- **Original operation still running:** it is superseded. Further dispatch stops and no card is offered. Its reservation settles on reported usage, as every superseded turn does now. Nothing is spent on finishing an answer to a corrected question.
- **Original operation already complete:** it is not discarded. It is not spoken. It stays saved and shown, with an "unspoken" record.
- **New turn:** one combined ordinary turn, with its own reservation, frequency guard, context check and approvals. Its text is the original question plus the correction, in the owner's own words. The words are joined because a superseded original may not be in the saved history.
- **Speech:** a short fixed acknowledgement (K3 wording, for example "Got it, I'll take that into account."), then the new answer.
- **Outcome code:** the original ends with a new terminal outcome, `corrected_by_owner`.

**After the answer is audible:** unchanged. A correction is then a barge-in: the old answer is recorded as partly heard, and the correction is answered, with the history giving the context.

**Cost:** at most one additional analytical turn, the one the corrected question genuinely needs. There is no duplicate reservation for the same question, and completed work is never re-run.

**Tests to add:**
- Examples B, team and number corrections become `corrected_by_owner` plus one combined turn;
- "actually" alone is still an addition;
- a correction after audio is a barge-in;
- the operation-complete case keeps its saved reply;
- mutations for the list and for the not-spoken rule.

**Estimate:** 2–3 h, inside K3's window if approved.

## 2.2 Expiry and retention of partly delivered and paused answers

**Current semantics** [C]:
- **Which answers expire:** every non-terminal answer (owed, partly delivered, paused by Stop or Wait, or completed and awaiting "go on") ends `expired` 90 s after it was **admitted**, unless a vehicle is streaming it at that moment.
- **What expiry does not touch:**
  - It never changes the pause: Wait or Stop remains in force, and conversational admission is not re-enabled (tested).
  - An expired answer is never revived; "go on" afterwards speaks nothing (tested).
- **What expiry still does:**
  - Its operation still settles and is published once (tested).
  - What was heard is recorded once ("interrupted here" for a partly heard answer; tested).

**Evidence:**
- `test_a_partly_delivered_answer_paused_by_stop_expires_and_never_revives`
- `…_paused_by_wait_expires_and_wait_persists`
- `test_a_completed_operation_awaiting_resumption_expires_but_still_settled`

**Two issues found**, proposed for correction:

- **C2 (defect, D-K2-1; robustness, small).**
  - **The problem:** if LiveKit closes the reply stream with `aclose` while it is suspended at a yield, rather than cancelling it, our code does not close the inner delivery stream. The attempt stays "open" until asyncio's async-generator finaliser closes it after garbage collection (`test_a_stream_closed_between_chunks_closes_its_attempt_only_via_gc_current_gap`). CPython normally does this at once, through reference counting, but that is not guaranteed. While the attempt is open it blocks expiry, recovery and state publication for that answer.
  - **How likely:** low. LiveKit usually cancels the task while it awaits our stream, which closes it properly; all K2 real-SDK runs closed properly.
  - **Fix:** close the inner stream explicitly (`contextlib.aclosing`) at each delegation in `respond`. There is no other behavioural effect. Estimate: under 1 h.
- **C3 (semantics, small).**
  - **The problem:** expiry runs from **admission**. A long answer stopped late (say at 70 s) leaves the owner only 20 s to say "go on", and after expiry "go on" meets silence.
  - **Proposal:**
    - measure the 90 s from the later of admission and the end of the last delivery attempt, so a paused answer always keeps 90 s for deliberate resumption;
    - when "go on" finds nothing valid owed, Lucy says one short truthful line. Example: "That one's timed out, so I won't read it now; ask me again if you'd like it." It says "it's in our chat" only when the reply was actually published.
  - Wait or Stop still persists, nothing is revived, and no paid turn starts. Estimate: about 1 h.

## 2.3 Follow-up and delivery ordering

**Confirmed** [C]:
- **No obsolete follow-up speech.**
  - A follow-up's speech is never delivered after Stop, Wait, a match switch, an explicit replacement, expiry or End Talk. A paused or terminal question is not deliverable, and a pending follow-up is dropped on a match switch, replacement, expiry, barge-in, End Talk or re-engagement after Stop.
  - A dispatched follow-up that is paused is kept for "go on".
- **No dispatch once invalid.**
  - A follow-up not yet dispatched never starts after Stop arrives before the original is released (`test_a_follow_up_is_never_dispatched_once_stop_arrives_before_the_original_is_released`). It stays pending for a deliberate "go on".
  - It never starts after a match switch: it is dropped, and the start also re-checks that the context still matches.
  - It never starts after lost authorisation: the bridge refuses.
- **Every accepted addition has an attributable outcome.** The follow-up is either admitted (it then has its own terminal outcome) or dropped with a reason code: `match_switch`, `change_of_intention`, `barge_in`, `talk_off`, `expired`, `stopped` or `context_changed` (`test_every_dropped_follow_up_is_attributable`). An overflowed addition is not accepted; it is said and shown.
- **Settlement:** a dispatched operation always settles once, whatever happens to its speech.

**Approval cards: not fully confirmed. Decision C4.**
- **Withheld:** the engine withholds cards, scenarios and Your View proposals only for **superseded** turns, which means explicit replacement, barge-in and End Talk.
- **Still offered:** after **Stop, Wait, a match switch or expiry**, a dispatched operation (the original or the follow-up) still completes, and its actionable result appears on screen. It is attached to its own match and needs an explicit click; nothing is acted on automatically.
- **Where this comes from:** the earlier accepted design ("cancelling speech is not cancelling work"; C1, saved to its own match).
- **Options:**

| Option | What happens |
|---|---|
| (a) Keep as is | Stop and Wait retain the answer, so its card is not obsolete |
| (b) **Recommended** | Keep for Stop/Wait (the answer can still be resumed). For a question that ended `match_switched`, `expired` or `stopped` before its result was published, publish the reply text (saved, unspoken record) **without** its actionable card, scenario or proposal, using a check at the bridge's publication point. The owner can ask again for a fresh proposal. Needs a check that the handler does not persist anything the card would later need. Estimate: 1–2 h. |

## 2.4 Financial and diagnostic qualifications

**The "3 × the answer" figure** applies only to the tested **automatic-recovery** path: the original attempt plus 2 `say` recoveries. It is not a universal bound.

**The worst case per question** [C]:
- **Attempts:** at most **`MAX_ATTEMPTS` = 4 full voicings of its answer**. Every vehicle counts, including deliberate "go on" resumptions and acknowledgement vehicles (`test_worst_case_synthesis_per_question_is_bounded_by_the_attempt_limit`). After the fourth the question ends `delivery_exhausted`.
- **Plus fixed notices:**
  - a presence prefix (about 15–45 characters) per presence check;
  - the 45 s delay notice, once;
  - an overflow notice per overflowing utterance;
  - the refusal or failure notice, once.
- **What makes notices more frequent:** only owner utterances. Nothing automatic repeats them.

**Authoritative limits.** Above all of this sit the synthesis gate, which reserves before any character is sent, and the session synthesis bound: today `VoiceLimits.session_tts_chars` = 20,000, with 50,000 approved for K6 and not implemented. Then the session cap and the monthly ceiling. No delivery path bypasses `authorised_text`.

**Identifier provenance** [C, by code]:

| Identifier | Where it comes from |
|---|---|
| Handle ids in `binding`, `attempt`, `speech` | Read only from SDK `SpeechHandle` objects: received in `speech_created` (`voice_binding.SpeechBinder.on_created`), returned by `session.say` (`bind_say`) or read from the SDK context (`sdk_compat`). Never from text. |
| `admission.segment` | The `id` of the user `ChatMessage` LiveKit creates for the committed turn (`_last_user_message`); generated by `utils.shortuuid("item_")`; the transcript is its content, never its id. |
| Question and attempt numbers | Controller integers |

The trusted-shape check (`speech_`/`item_` + 12 hex) is a second line of defence, as the review says, not proof of provenance.

**Unambiguity within the session.**
- **One controller:** a Talk session is one room with one controller, kept across renewal and reconnection within the grace period.
- **Counters:** question numbers come from `gen` and attempt numbers from `_aid`, both increasing, never reused, in one timeline file per session (`test_question_and_attempt_ids_are_unique_and_increasing_in_a_session`).
- **One exception:** the offline-only compatibility report path uses attempt id −1, and it never runs with a transport.

---

## Requested decisions

1. **C1 (corrections):** approve the closed-list `correction` handling as described, or adjust it.
2. **C2 (aclosing):** approve the robustness fix.
3. **C3 (expiry measure and the "go on" with nothing owed line):** approve, or keep expiry from admission.
4. **C4 (actionable results after match switch / expiry / stop-release):** option (a) or (b), with (b) recommended.

**If approved, these fit inside K3.** C1–C3 come to about 4–5 h, and C4(b) 1–2 h. K3 then proceeds as authorised, its estimate rising to 12–17 h, and K2 offline acceptance would be recorded once these corrections are reviewed. K3 work itself (personality, profile, numbers, history, schema, preview plan) has not started.
