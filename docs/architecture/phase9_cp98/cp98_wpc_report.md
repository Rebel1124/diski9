# CP9.8 WP-C: paid-confirmation wording and card lifecycle (implementation and targeted validation report)

**Status:** implemented and validated with **targeted** offline tests, **not committed** (awaiting owner review). Under the revised testing strategy, comprehensive integrated validation (full CI-equivalent and full-SDK suites, full GitHub CI, which needs separate authority) is deferred to WP-F. No paid call, push or CI. Gate L1 and CP9.8 remain OPEN. Verbal confirmation is not implemented (Stage D).
**Base:** `72b94dd` (WP-B `2e8b117` and its acceptance).

## 1. Summary

- **Wording.** The shared rule no longer says a formal reassessment "starts automatically after this reply, with no card". It now says the check is separate and paid, that how it starts depends on the mode, and that Lucy never says a paid check has started, is running or has finished unless the application has shown it.
  - **Chat** keeps the authorised behaviour, stated in the Chat layer: a drafted reassessment starts automatically after the reply.
  - **Talk** states the truth. The check never starts from speech; the owner confirms on screen, and until then nothing has started or been charged. Lucy says this in her own words (the example in the instructions is illustrative, not scripted). Spoken agreement ("yes", "go on", "do it") is not that confirmation.
  - The spoken notice after a confirm-on-screen result now reads: "I can run that as a paid check if you confirm it on screen."
- **Card lifecycle.** A confirmation card is checked against the newest Lucy-side turn. Explicitly **informational** notices no longer count as that turn, so they don't make a card stale on their own. Every other row still does. The display (`latest_reply_seq` → `current_state`) and the confirmation (`guard`, under the thread's writer lock, in memory and in PostgreSQL) use the same rule.

## 2. Files changed

| File | Change |
|---|---|
| `src/diski9/lucy/assistant.py` | shared rule (3) made mode-neutral and truthful; Chat layer: automatic start; Talk layer: on-screen confirmation, no claims, spoken agreement is not confirmation |
| `src/diski9/lucy/history.py` | `INFO_MARK`, `counts_as_reply()`; `_latest` (display and in-memory guard) ignores informational notices only |
| `src/diski9/backend/repositories/conversations.py` | the same rule in SQL (`checked @> ["notice:informational"]`), used by both `latest_reply_seq` and `guard` |
| `src/diski9/lucy/voice.py` | `CONFIRM_ON_SCREEN` wording; interrupted, not-spoken and delivery-unknown notices, and the merged audit notice, are written with `INFO_MARK`; the corrected notice is not |
| `tests/test_cp98wpc_cards.py` (new, 25) | classification, lifecycle (display and transaction), safeguards, wording, voice marks |
| `tests/backend/test_backend_cp98_wpc_cards.py` (new, 6) | PostgreSQL display query and guard |
| `tests/test_cp98wpb_conversation.py` | the merged audit notice's expected marks now include `INFO_MARK` (an intended change) |

## 3. Before and after

| After the card was created | Before | After |
|---|---|---|
| "Lucy was interrupted" / "not spoken" / "delivery unknown" notice | card stale; confirmation refused (the 18 Dec card) | still actionable; the confirmation runs (one paid check, reserved and settled) |
| WP-B merged audit notice | stale | still actionable |
| A newer reply, a refusal, a failure, a correction notice, a withdrawal, any unmarked notice | stale | stale (unchanged) |
| An informational notice after a newer reply | stale | stale (no revival) |

## 4. Informational notice classification

- **Explicit, written at creation, never inferred from wording.** The mark is `notice:informational` in the row's `checked` marks.
- **Marked informational:** interrupted, not spoken, delivery unknown (controller `_record`), and the WP-B merged audit notice.
- **Not marked, so still invalidating:** the corrected notice; the correction withdrawal (`voice:corrected`); refusals and failures; recorded reassessment requests; unsaved-exchange and recovery notices; every notice written before WP-C. A notice with the same wording but no mark still invalidates (this is tested).
- **Not stored as conversation rows (unaffected):** "cut short", "still working" and "confirm on screen" are spoken or screen-only.

## 5. WP-B merged audit notices

- The audit notice itself is informational.
- A merge that changes the question produces the combined question's own reply, which is a newer substantive reply, so the card becomes stale through the existing rule (tested).
- A merged fragment's own actionable result was already withheld (WP-B).

## 6. Transactional and concurrency safeguards (unchanged; tested with informational notices present)

- **Signature, owner and expiry:** an altered or expired token is refused.
- **Screen and match:** a stale screen or another match gives `context_changed`.
- **Single use and replay:** four concurrent confirmations give exactly one `challenge_started` and three `challenge_returned`; a replay is returned; there is one reservation and one settlement.
- **Unavailable authority:** refused.
- **Guard:** the newest-turn check and the action run under the conversation writer lock (in memory and PostgreSQL advisory lock).
- **Boundaries:**
  - Your View cards cannot use this path (`invalid`); Your View stays click-only.
  - No portfolio writes and no API-Football calls are added.
  - The voice path cannot confirm or start a paid action (no `confirm_card`/`run_action` in `voice`, `voice_worker` or `worker`).
  - A spoken card is never started by the server.

## 7. Targeted validation

**Scope:**
- the card and confirmation suites (CP9.6 S3 and refine, CP9.7 S6c card, K2 closure and verification, K5, K6 readiness, spoken confirm);
- the suites that read the assistant instructions (CP9.6 ADE and enhancements, S3 correct, CP9.7 Stage 4D and stored market, CP9.8 capacity, K3, K4);
- the voice controller, WP-A and WP-B suites;
- the PostgreSQL conversation, card, owner view, K2 voice and WP-B merged suites;
- the existing browser conversation journey (CP9.6 S3).

**Result (recorded as run):** the initial targeted run covered 567 tests: 566 passed and 1 failed. The failure was the intended mark change in a WP-B expectation. After updating it, only the affected files were re-run (83 passed). The 567-test scope was **not** re-run as a whole.

**New tests:** 25 offline and 6 PostgreSQL.

**Why the scope is sufficient:**
- WP-C changes one shared rule, the newest Lucy-side turn.
- That rule is used by exactly three callers: card display, the confirmation guard, and the findings and Your View reply reference.
- It also changes the instruction text and voice notice marks.

All of these consumers' suites were included. No broader regression was needed. Lint and format are clean.

## 8. Mutations: 10 of 10 caught (11 of 11 with the §12 verification)

1. Every notice treated as informational.
2. Transactional revalidation removed (in memory).
3. The rule applied to the display only: the guard keeps the old rule, so a card shown actionable would be refused.
4. A context-invalid card executes.
5. Single use weakened.
6. PostgreSQL: every notice informational.
7. PostgreSQL: guard revalidation removed.
8. The correction notice marked informational.
9. The shared rule again says paid checks start automatically.
10. Talk may treat spoken agreement as confirmation.

## 9. Limitations

- Lucy's wording is an instruction to the model; whether she follows it is a live behaviour to observe (no paid testing here).
- Notices written before WP-C have no mark and keep invalidating cards (conservative).
- Comprehensive integrated validation is deferred to WP-F.

## 10. Deviations

None. Verbal confirmation is not implemented, financial and authorisation policy is unchanged, and the Chat behaviour is unchanged.

## 11. Readiness for WP-D

Ready, subject to your review. WP-D (personality and communication) changes instruction text and must keep the WP-C Talk and Chat paid-check rules; the wording tests will catch a regression.

## 12. Final verification: the merge interval (owner review, 18 Dec 2026)

**Question:** can a materially relevant merge leave an obsolete card executable between the merge and the combined question's reply?

**Already covered by existing safeguards:**
- A fragment whose analysis is still running when it is merged is superseded. Its card, scenario and Your View result are never offered (worker `stale = superseded()`, K2 withhold incl. `merged`).
- A merge never changes the discussion state, research run, revisions or Your View. Those change only through confirmations, which keep their parent, snapshot and scope-digest checks under the writer lock.
- Cards from earlier questions: an unchanged proposal stays actionable. The merged audit notice is informational, as approved.

**Gap found and corrected (introduced by WP-C):**
- When a fragment's reply had already been **published with an actionable result** (completed but unheard, WP-B Decision 3) and was then merged, its card belonged to the obsolete question. Because the audit notice is now informational, the card stayed confirmable until the combined reply was saved.
- **Narrow correction:** the existing C4 withdrawal path. `_merge` calls `_withdraw_published(head, snap, notice=MERGE_WITHDRAWN)`. This records an invalidating notice (`voice:corrected`, "You added to your question, so the suggestion with Lucy's earlier reply no longer applies.") **before the combined question is dispatched**, because `_admit` waits for it. The card then becomes stale in the display and the guard, and a Your View proposal from that reply is refused on Apply by the existing correction check.
- The merged audit notice itself stays informational.
- **Tests:** a merged fragment that published a card gets the withdrawal before the combined dispatch; a merged fragment with nothing actionable writes nothing invalidating.
- **Mutation:** removing the withdrawal is caught.
- **Affected suites re-run:** WP-C cards (offline and PostgreSQL), WP-B conversation and real-SDK, K2 closure, verification and controller, voice controller: 202 passed. Lint and format are clean.

**Mutation total for WP-C:** 11 of 11 caught.
