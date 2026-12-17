# CP9.8 K2 closure addendum (C1–C4): record

- **Date:** 17 December 2026
- **Authority:** "CP9.8 — K2 Clarification Resolution, C1–C4 Authorisation and K3 Continuation"
- **Status:** C1–C4 implemented and verified offline. **K2 is accepted as an offline development checkpoint** (decision row P9-CP98-K2-ACCEPTED). Gate L1 and CP9.8 remain OPEN and NOT ACCEPTED. Nothing is pushed. No paid activity.

## C1 — Material corrections and revised assumptions

**Classification** (`utterance.classify` → `correction`; deterministic closed lists, no model call). After optional lead words ("actually", "no", "sorry", "oh", "wait", "lucy", "okay"), the utterance must either:
- open with one of: "I meant", "what I meant", "sorry I meant", "correction", "let me correct that", "assume", "let's assume", "suppose", "make that", "that should be", "it should be", "I should have said"; **or**
- be nothing but a contrast: "Leeds, not Newcastle." / "the away team rather than the home team" / "not the home side, the away side".

**Never a correction:**
- additive wording: also, and, both, compare, scenario, as well, too, "how would", "what would";
- any question mark;
- the contrast form inside a longer opinion ("I think Newcastle, not Leeds, will win");
- "I mean, …"; "actually" or "instead" alone.

**Ambiguity:** anything ambiguous stays an addition, which preserves the original question.

**Evidence:** 7 correction and 9 non-correction examples in `test_cp98k2_closure`.

**Handling** (`VoiceController._correct`), when a question is owed:

| Situation | What happens |
|---|---|
| Before any of the answer is audible, operation still running | That question only is superseded: no further dispatch, its actionable result withheld, what it used settles. Outcome `corrected_by_owner`. |
| Before any of the answer is audible, operation complete | Not discarded: its saved record and published reply stay. It is **never spoken**. A notice marks it: "Lucy didn't read this reply out: you corrected the question, so it is based on the earlier assumption." Outcome `corrected_by_owner`. |
| After audible delivery | The existing barge-in: the heard part is recorded, the outcome is `answered_partial`, and only what was heard counts as heard. |

**The corrected turn (every case):**
- One ordinary combined turn, of kind `corrected`. Its text is the **original question + the correction, in the owner's own words**, so the revised answer sees the full assumption.
- It has its own reservation and every existing guard (context, ownership, frequency, budget, approvals).
- Lucy first says "Got it, I'll take that into account." (K3 may restyle this).
- It never changes the active fixture, sealed research, Your View or the portfolio. It is an ordinary conversation turn.

**Pending additions** already accepted move to the corrected question (`followup: kept`) and are answered after it, within the existing bounds (one pending, 3 additions, 600 characters).

**Repeated corrections** combine, and are bounded at 600 characters of correction text per question. Beyond that, Lucy says she hasn't taken it and asks for the question again in one go. Nothing is kept, no turn starts.

**Refusal or failure of the corrected turn:**
- A refusal is said, followed by "So I haven't answered the corrected question yet."
- A failure is said once, with no retry.
- The outdated answer is never spoken as a fallback.

**After a match switch** the old question is already `match_switched`, so a correction is an ordinary turn on the new match; nothing from the old one is combined.

**Cost** (stated plainly; not free):
- The original operation settles what it used.
- The corrected turn has its own reservation and settlement.
- No duplicate reservation for either, and completed work is never re-run. Shown on the real engine and ledger (`test_c1_and_c4_settle_once_on_the_real_engine`: 2 reservations and 2 settlements, the outdated text never spoken, no card).

## C2 — Explicit stream closure

Every delegation in `respond` to the delivery stream uses `contextlib.aclosing`, so closing the outer reply stream closes the attempt immediately. It does not wait for garbage collection.

**Evidence:**
- `test_a_stream_closed_between_chunks_closes_its_attempt_at_once`, run with the collector disabled, inverts the gap test. The attempt closes at once, and its delivery outcome is recorded once.
- Cancellation, shutdown and the real-SDK suite are unchanged (22 real-SDK tests pass).

## C3 — Expiry and deliberate resumption

**Three separate clocks:**
1. **Preparation.** Until the first legitimate delivery, the 90 s deadline runs from admission, as before. The engine's own execution limits are untouched; a stalled operation is not extended.
2. **Active delivery.** A streaming answer never expires mid-stream.
3. **Retention for deliberate resumption.** 90 s from the end of the **last legitimate delivery**.

**What counts as a legitimate delivery:** an attempt that voiced at least one sentence of *this answer's reply text*, confirmed played by LiveKit's report (or offline completion), from that answer's **newest** attempt. *(Corrected in the K2/K3 targeted verification: an earlier version said "reply or notice sentence". The code has always counted reply sentences only. A fixed notice, an acknowledgement, a presence line, Lucy's opening filler and a progress message are not part of the answer and never refresh the window; the preparation deadline is never extended by them. Evidence: `test_cp98k2_verification`.)*

**What never refreshes the window:**
- acknowledgements;
- presence replies;
- fixed notices;
- empty, cut-before-audio or refused attempts;
- a stale report of an older attempt;
- background or ignored speech;
- "go on" after expiry.

**What stays as it was:**
- Expiry never ends Stop or Wait and never revives an answer.
- Its operation still settles.
- The bounds stay at 2 automatic recoveries and 4 attempts.

**"Go on" with nothing valid owed** releases the pause and starts **no analysis**. It speaks one truthful line:

| Situation | Line |
|---|---|
| An answer expired since the last turn | "That one's timed out, but we can come back to it if you'd like." |
| Otherwise | "I've got nothing pending. What shall we look at next?" |

It never says "expired" when nothing expired, and never says "in the chat". K3 may restyle both lines.

## C4 — Actionable results of obsolete questions

**Before publication:** `TextBridge.on_voice(..., withhold=)` is checked at the publication point.
- **Withheld:** if the question has ended `match_switched`, `expired`, `stopped` (released after Stop by new engagement), `superseded_by_owner`, `corrected_by_owner` or `ended`, the reply text is published and saved as usual, but its card, scenario, Your View proposal and confirm-on-screen flag are removed (`"withheld": true`).
- **Kept:** Stop and Wait retention, and deliberate resumption, keep a valid card.

**Why this is enough:** the web process registers a card only when it receives one (`LucyService.accept_card`), so a withheld card is never registered.

**After publication:** the existing authoritative server-side mechanisms apply. No new architecture or migration.
- A card is stale once a newer Lucy reply exists in that match (`cards.current_state`). A correction or replacement always produces one.
- Tokens expire after 10 minutes.
- Confirmation re-checks everything under the conversation guard.
- Spoken reassessments are never started without a click (B2).
- An independent proposal for another match stays valid. Nothing already applied is changed or withdrawn, and no action is ever applied automatically.

**Evidence:** `test_actionable_results_are_kept_only_while_their_question_is_valid` (Stop keeps the card; match switch, expiry, new engagement after Stop and End Talk withhold it; never duplicated), the resumption case, and the post-publication staleness test.

## Tests and mutations

**New and updated tests:**
- `test_cp98k2_closure`: 36 tests.
- `test_cp98k2_clarifications`: 11, with the gap tests inverted.
- 1 real-SDK correction test.
- 1 older test updated: its "I meant only the second one" is now correctly a correction, so the test uses a genuine addition.

**Results:**

| Run | Result |
|---|---|
| Controller, clarification and closure suites | 145 passed |
| Real-SDK harness (run alone) | 22 passed |
| PostgreSQL K2 voice tests | 2 passed |

**Mutations (7 of 7 caught):**
- correction class disabled;
- the outdated answer still owed;
- streams not closed (`aclosing` replaced with `nullcontext`);
- the window never refreshed;
- stale reports refreshing it;
- "go on" with nothing owed starting a paid turn;
- obsolete actionable results published.

## Limitations

1. **Deterministic classification is not general understanding.** Corrections phrased outside the lists ("he's out, by the way") stay additions, so the original answer is still spoken first. Live evaluation will show how often this happens.
2. **"Go on" with nothing pending never asks Lucy to elaborate on a finished answer**; it gets the fixed line. The owner can ask "tell me more" instead. This is to be judged live.
3. **A card already registered for another match** after a switch stays valid by design: an independent proposal, requiring a click, re-checked on confirm.
4. **All evidence is offline.**

## Commit inventory (local, unpushed)

`713048e`, `14cd77f`, `78c9537`, `dd942ab`, `ab10548`, `1f9b814`, `8e124f4`, `05c213e`, `1d8a39c` (closure), then the acceptance-record commit (K3 report section 3 gives the final list).
