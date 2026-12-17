# CP9.8 K6 readiness: C4 ordering, the US$10.00 preview allowance and the feature-branch push

**17 Dec 2026.** Offline only, with **zero paid activity**: no provider, model or LiveKit call. The preview has **not** started. Gate L1 and CP9.8 remain **OPEN and NOT ACCEPTED**.

## 1. K6 offline acceptance

Recorded as **P9-CP98-K6-ACCEPTED** after the readiness verification at `16b98c2`. Personality quality, live behaviour, voice and latency remain unaccepted.

## 2. C4 ordering and failure evidence

**What was wrong before this readiness work:**
- **Failed saves were hidden.** The withdrawal notice was saved "best effort": a failed save was logged, reported as success, and the corrected question ran anyway.
- **Unlocked Your View check.** Apply checked for a correction without the conversation writer lock. A correction saved between that check and the application could therefore be followed by the obsolete proposal being applied: a real post-acknowledgement gap.

**Corrected** (existing mechanisms only; no migration; no new approval architecture):

| # | Required outcome | How it now holds | Evidence |
|---|---|---|---|
| 1 | An Apply that completes first is preserved | Your View Apply holds the match thread's writer lock (the lock every conversation write takes) across its correction check and application. Reassessment confirmations already held it (`guard`). A correction notice waits. | Your View and reassessment tests: the correction blocks until the click completes; the outcome stands and is never re-labelled |
| 2 | A correction recorded first refuses the obsolete proposal | The newest-reply rule (cards) and the correction check under the lock (Your View) | tests (in memory and PostgreSQL) |
| 3 | No acknowledgement before the invalidation holds | The withdrawal is shown on the page only after it is saved in the shared history; the spoken "Got it, I'll take that into account" acknowledges the correction, never a withdrawal | test: nothing shown when not saved |
| 4 | A failed save does not proceed as though withdrawn | The corrected question is **not sent**: nothing is reserved or charged | tests: failed save, and a raised exception |
| 5 | A truthful, bounded failure outcome | Said once, no retry: "I couldn't record your correction just now, so my earlier suggestion may still show as available. Please don't use it, and say your correction again in a moment." The reply is marked refused, `withdrawal_failed`. | tests |
| 6 | Independently valid proposals are unaffected | Only the corrected reply in the same match is withdrawn | earlier E tests |
| 7 | Applied decisions are never reversed | Settled cards keep their outcome | earlier F tests and the ordering tests |

**Other evidence:**
- **PostgreSQL:** with the writer lock held, an append of a correction notice from another connection waits until it is released. A notice already recorded is visible to the check made under the lock.
- **Unavailable lock:** if the writer lock can't be taken, Apply refuses (`unavailable`).

**Mutations, 6 of 6 caught:**
- the corrected question proceeding after a failed withdrawal;
- an unsaved withdrawal claimed as saved;
- a withdrawal shown before it holds;
- Apply without the lock;
- a lock failure failing open;
- a PostgreSQL hold that takes no lock.

**The remaining interval** is only the ordering boundary between two concurrent owner actions: a click whose confirmation takes the lock before the correction is saved completes first and stands. **No post-acknowledgement gap remains.**

**Known scope limit:** withdrawal applies to **spoken** corrections. A typed correction in Chat still relies on the newest-reply rule when its reply is saved. While a typed correction is being answered, the earlier card can still be clicked. This is unchanged CP9.7 behaviour, and the preview plan says not to click any card.

## 3. Narrow corrections

The authoritative withdrawal (`worker.record_notice(required=True)` and the bridge), the controller's refusal when the withdrawal fails, and `hold()` on both conversation stores used by `apply_your_view`.

## 4. Token reservation limitation (recorded as P9-CP98-CAPACITY-RESIDUAL)

- The 27,000-token figure is an admission assumption, not an enforced request size.
- The 108,000-token reservation is not a hard cumulative bound.
- The approximately 117,000-token pathological case is arithmetic, not a proven maximum.
- Usage is charged in full and flagged, so ceilings can be passed at settlement in an exceptional case.
- ×1.25 is not a provider cash guarantee.
- **Owner confirmation is needed before execution.**
- **K4/K7 obligations before representative Talk:**
  - conservative pre-dispatch sizing;
  - bounded recall (read-only `earlier_discussion`, never assuming the arithmetic headroom is one payload) and bounded tool results;
  - admission enforcement;
  - tests on realistic and pathological multi-call sequences, keeping an estimate distinct from a guaranteed bound.

## 5–6. US$10.00 preview allowance and programme capacity

The allowance is a maximum for this preview, not a target, and it guarantees no particular number of turns. Planning uses the last reported position: **US$10.784278** of the programme left and **US$14.400258** of December left, so US$10.00 fits both. A fresh preflight must confirm this.

| Preview spend | Programme left | US$6.00 Talk still fits? |
|---|---|---|
| Expected, about US$2.25 (about 40 turns) | about US$8.53 | Yes |
| Conservative, about US$3.70 | about US$7.08 | Yes |
| US$4.784278 | US$6.00 | Exactly |
| Whole allowance, US$10.00 | US$0.784278 | **No** |

**Spending more than US$4.784278 leaves too little programme capacity for the later US$6.00 representative Talk allowance.** You have accepted this trade-off; capacity is reassessed after the preview. No ceiling is raised and the Talk allowance is not reduced automatically.

## 7. Fresh paid analytical work boundary

**Scope:** ordinary metered Chat turns and read-only internal tools.
- **Research** and **Your View** need your click.
- A **reassessment** can start only from a typed concrete request (accepted R5). The plan says how to avoid it.
- **A fact-check can start on Lucy's own initiative.** The tool is offered whenever a fact-check provider is configured, and no existing setting removes it.

**Options for your decision** (plan §3a):
- **A.** A launcher-only `--no-fact-check` option: a small change, about 1–2 hours, needing authority.
- **B.** Allow her own bounded fact-checks.
- **C.** Treat any fact-check as a stop condition.

## 8. Tested commit and final targeted regression

- **Commit:** `16b98c2`; the worktree was frozen, with HEAD and a clean status confirmed before and after the run.
- **Scope:** 115 files: every CP9.6, CP9.7 and CP9.8 test, the CP9.x backend suites, the conversation and budget suites, finance corrections and the app tests.
- **Results:**
  - **1,893 passed, 3 skipped, 0 failed** across four isolated PostgreSQL 16 instances;
  - **real-SDK suites, run alone: 22 of 22**;
  - **ruff:** check and format clean.
- **Coverage:** C4 invalidation and concurrency, Your View safeguards, launcher and preflight, programme, month and session accounting, the explicit allowance, Chat-only restrictions, profile loading, historical reconciliation, open-reservation refusal.
- **This is a targeted regression, not integrated CI.** Integrated CI is still required before representative live Talk acceptance.

## 9–10. Commits and push

- **Remote baseline:** `15aee2c`. The remote had not diverged.
- **Local commits since the baseline:**
  - `713048e`, `14cd77f`, `78c9537`
  - `dd942ab`, `ab10548`
  - `1f9b814`, `8e124f4`
  - `05c213e`, `1d8a39c`, `9d788d4`
  - `31b8a26`, `86bfdde`, `95afe23`, `293627c`
  - `16b98c2`
  - this report's commit
- **Pre-push checks:**
  - no secrets, credentials, profile contents, transcripts or ledger data in the 67 changed files;
  - migration head `app_0016`;
  - no dependency, provider, model, workflow or deployment change;
  - the only workflow (`ci.yml`, a `checks` job with no deploy) is skipped by `[skip ci]` in the head commit;
  - nothing deploys from this branch.
- **Push outcome:** in the closing message; no force-push and no merge.

## 11–13. Mac update, profile, provider checks and commands

See `docs/evaluation/cp98_personality_preview_plan.md`:
- §4: update (fast-forward only), confirm the commit, `profile-init`, edit, `profile-check`, `preflight --cap 10.00`, `start --cap 10.00` (only when authorised), Ctrl-C, `reconcile`;
- §5: provider checklist;
- §6–7: stop conditions and reconciliation.

No dependency changed since `15aee2c`, so the Mac needs no `uv sync`.

## 14. Remaining blockers and owner decisions

1. **Provider checks** (plan §5), especially whether the OpenAI project budget is enforced and has at least US$10 of headroom.
2. **Fact-check option:** A, B or C.
3. **Confirm the residual token-reservation risk** (§4).
4. **Mac update and a passing preflight with `--cap 10.00`.**
5. **Separate execution authority** for the preview.

## 15. Effort estimates

The preview readiness work adds no material change to the K6 report's figures, so they stand: 22–35 h before the representative live evaluation (plus 2–6 h refinement contingency), 57–98 h for the rest of CP9.8, 104–175 h for the rest of Phase 9. Option A adds 1–2 h. These are planning estimates only.
