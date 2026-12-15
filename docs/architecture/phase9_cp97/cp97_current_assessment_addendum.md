# CP9.7 current assessment: design addendum (questions A–E)

*Design only (15 Dec 2026). Option B is approved in principle. Nothing has been implemented, committed or migrated. S6C stays at `28f3d3e`. This document is uncommitted, for owner review.*

Agreed vocabulary:
- **Original research:** sealed, immutable.
- **Lucy's assessment:** derived; the original research or an approved revision (the *anchor*), plus the unconditional values of her latest **accepted** snapshot.
- **Your View:** the owner's own, saved assessment.

## A. Acceptance scope

**What the code does today.** An agreement is valid only for the thread's **current** snapshot. Replay rejects any other (`scenario.py:1377`, `agreement_not_current_snapshot`), and a snapshot holds every active adjustment. So accepting the latest snapshot **would** promote an earlier change the owner left at "Not now". Example: a Squad & Availability change marked Not now, then a Fitness & Scheduling change accepted, would carry the squad change with it.

**Resolution (no contract change).**
- **Scope:** acceptance is defined as the full **unconditional difference** between Lucy's current accepted values and the snapshot being accepted, per category and side, computed deterministically from the stored snapshots.
- **Disclosure:** the card lists **every** slot in that difference.
  - The reassessed point comes first: before · you suggested · Lucy now.
  - Each earlier unaccepted change follows under "Also included": accepted value → new value, with its basis.
- **Binding:** the card token binds the snapshot hash and a digest of that scope. Any change makes the card stale.
- **Eligibility:** a card appears only when the difference is not empty.
  - A reassessment that returns a slot to its accepted value drops that slot from the scope.
  - If nothing else differs, there is no card.
  - "Before" is always the **current accepted** value, never the previous provisional one.
- **Accepting only part:** to accept Fitness without Squad, the owner chooses Not now and asks Lucy to reconsider the squad point. Per-change acceptance would need an agreement contract extension (an optional `scope` field; contract version 2; replay support; no migration). That is decision D-1.

**Historical and conditional agreements (safe interpretation).**
- Replay forces `conditional: true` whenever the layer holds conditional adjustments (`scenario.py:1385–1416`).
- A snapshot's `unconditional` values are computed **without** any conditional adjustment.
- So every agreement, conditional or not, is read as acceptance of **that snapshot's unconditional values only**. Conditional scenarios never become current, before or after. This covers historical rounds as well.
- Agreements on superseded or out-of-date threads are history, not current.
- The read-only check below counts the historical agreement rounds, with the conditional ones separately, so the owner can confirm the scale before cutover.

**Undo.** `agreement_withdrawn` already exists in the contract and replay, so a withdrawal would return Lucy's assessment to the previous accepted snapshot. Proposed as deferred (decision D-5).

## B. One analytical position everywhere

Every consumer below will read the same resolver: the current accepted assessment, plus the original research and the latest unaccepted reassessment, each labelled.

| Consumer | Today | Change |
|---|---|---|
| Research tool for Lucy (`registry._research_view`) | `estimated_goals` and `probabilities_1x2` are the **anchor's**; discussion changes are labelled "not research and not applied anywhere" | Report her **current assessment** figures; separate original and unaccepted blocks; reworded note |
| Conversation context (`worker.py:102`, `desk.view`) | Discussion view | The same resolver |
| `explore_scenario` (`owner_scenario.compute`) | Starts from the anchor's factors | Starts from the current assessment's values; the reproduce-exactly self-check is kept |
| Match Reference | Anchor by default | Current assessment by default; other views labelled |
| Your View proposal "research" | Original or revision | The current assessment (§C) |
| Price assessment | `selection_value` perspectives: market, Diski 9, Your View | When **explicitly asked**, adds a "Lucy's assessment" perspective: probability, fair odds and estimated EV from the sealed snapshot analytics (the same `scenario_probabilities` / `fair_odds`); provenance "research sealed ⟨date⟩ + N accepted reassessments; baseline as of research". **Not** a portfolio basis; portfolio mathematics unchanged |

Instructions will state the single position. A deterministic tool-parity test will check that every surface reports identical numbers for the same match.

## C. Applying the owner's own judgement to Your View

**Today: not supported in the Lucy tab.**
- Stage 2c proposal sources are Lucy's only (`research`, `original`, `discussed`).
- `your_view_applications` requires a Lucy source: run, revision or thread, enforced by trigger (`app_0016`).
- R4 "Your scenario" calculates the owner's number but is never applied.
- Without this, the owner must use the Match Lab.

**Option C1 (recommended; no migration).**
- **Proposal:** a new proposal source, `your own value`, built by the **same proposal core**:
  - live baseline and stamp checks;
  - deterministic preview;
  - nonce, generation and expiry in `your_view_proposals`, which is source-agnostic;
  - the expected Your View version.
- **Apply:** goes through the **existing Your View save path** (the Match Lab's own save with optimistic versioning), in one transaction with consuming the proposal.
- **Not recorded in `your_view_applications`**: that table records adoptions of Lucy's positions. Your View itself carries no attribution (D-41), exactly as for a Match Lab edit.
- **Provenance:** the saved conversation turns and card record the request and the Apply.
- **Wording:** the card reads "Your own value — not Lucy's assessment".
- **Lucy:** prepares it only on an explicit owner request and never offers it unprompted.

**Option C2.** Migration `app_0017`: a `source_kind = 'owner'` with no run or thread and a request hash, giving an application audit row for owner-sourced writes too. Needs migration authorisation (decision D-3).

**K-2 is unchanged:**
- "Lucy's assessment" (the current accepted one) is the default source when the owner refers to "Lucy's view".
- "Lucy's latest reassessment (not yet accepted)" is chosen only when the owner names it explicitly. The preview labels it.
- Source resolution never falls back to it.

## D. Revision correctness and drift

**D1 path.**
- Proposals are built by `_offer_revision` (`collaboration.py:373`, the defect) and by `ResearchDesk.propose_revision` (`lucy/research.py:417`).
- `ResearchDesk.propose_revision` has **no application caller**: the Research panel only approves or declines. It also takes a complete proposal, with no base merge, so it is not exposed to D1.
- Removing `_offer_revision` (deleted, not just unused) makes D1 unreachable. A test will assert that no conversation path creates a revision.

**Pending revisions created before the cutover** (proposed by Lucy in conversation).
- Approving one later would change the anchor, supersede the thread and drop the accepted layer from her current assessment. That is the silent discard to be avoided.
- **Proposal (decision D-4):** after cutover these show as "superseded by Lucy's current assessment" and can be declined but not approved. The read-only check below counts them.
- **The alternative:** approve and **explicitly** carry forward the accepted layer through the existing validated `carry_forward`, which re-checks everything against the new anchor. This needs a two-step confirmation and is larger.

**New research run.**
- A new research run gives a new anchor. Carry-forward is limited to the same run, so accepted reassessments stay in history and are not carried.
- The UI will say: "Lucy's assessment now starts from the new research (⟨date⟩). Your earlier accepted reassessments are kept in history."

**Cumulative limits and double counting.**
- Within a thread, bands are measured cumulatively against the anchor; adjustments replace their slot and stacking is refused.
- Acceptance never moves the anchor.
- After the change, only an explicit research-level revision approval or new research changes the anchor, so no conversational path can reset the bands.
- Carry-forward re-validates the bands and the per-event double-counting totals against the new anchor.
- S6C's approved revision 1 (Newcastle +0.10 → +0.05) remains the anchor for 1557519. Lucy's derived assessment there is +0.05, consistent with the accepted live result.

**Tests:**
- an accept-loop property test: no sequence of reassess/accept can exceed the bands or limits against the anchor;
- anchor-change tests: history kept, nothing silently dropped, carry-forward explicit only.

## E. Security

**Read-only owner check** (`s6_checks/ca_role_check.sh`). It reads the evaluation database URL from the Phase 9 env file without printing it, runs inside a read-only transaction, refuses any database other than `diski9_phase9`, and prints errors by class only. It prints:
- current/session user, superuser, BYPASSRLS, membership of `diski9_app` / `diski9_research`, ownership of the runs table, FORCE RLS;
- **whether RLS applies** to the application's connection;
- counts of historical agreement / conditional / withdrawn / carry-forward rounds, and pending / approved / declined revisions.

Its SQL was tested against the disposable cluster. If the Mac app connects as a superuser or the table owner, RLS does not apply there. That finding goes to CP9.10 (least privilege), not into this work.

**Owner predicates** (seven, as in the investigation):
- They will be tested under a superuser engine, where the filters alone isolate owners, and under `SET LOCAL ROLE diski9_app` / `diski9_research`, where RLS and the filters both apply. The ledger reads are tested as `diski9_research`, which holds the ledger grant.
- RLS and the CP9.10 requirements are unchanged.

## Decisions still required

| # | Decision | Recommendation |
|---|---|---|
| D-1 | Multi-change acceptance | Disclose all changes in one card (no contract change); per-change scope later if needed |
| D-2 | Historical conditional agreements | Uniform: unconditional values only (confirm counts with the check) |
| D-3 | Owner's own value into Your View | C1 (no migration) |
| D-4 | Pending conversation revisions after cutover | Decline-only, shown as superseded |
| D-5 | Undo of an acceptance (existing withdrawal round) | Defer |
| D-6 | Lucy price perspective in `selection_value` | Only on explicit request |

## Scope added since the investigation

1. Scope-difference acceptance with full disclosure, and a multi-line card.
2. Consistency across the research tool, conversation context, scenario, Match Reference and proposals, plus a parity test.
3. The Lucy price perspective (D-6).
4. The C1 owner-source proposal.
5. Retiring pending conversation revisions and anchor-change messaging.
6. The role check and dual-role filter tests.

## Dependencies

- The owner runs `ca_role_check.sh` (read-only, free) before implementation.
- The disposable PostgreSQL cluster and Playwright (both available).
- No provider calls, live sessions, migrations or dependency changes (C1 path).

## Risks

- **Prompt capacity:** the research tool result grows (current, original and unaccepted blocks). The pinned 4,000-token headroom must hold; it will be measured, and the blocks trimmed if needed.
- **Card complexity:** multi-change cards must stay readable at 390 px.
- **Ambiguity:** "Lucy's assessment" versus the unaccepted reassessment is mitigated by explicit labels and a never-implicit rule, with tests.
- **Rework:** S6C tests asserting the A/B variants will be rewritten.

## Revised forward effort

| Part | Hours |
|---|---|
| Implementation (investigation plan + additions above) | 21–28 |
| Testing (unit, service, PostgreSQL dual-role, browser at 3 widths, parity, drift property, breakages, S6-R regression, capacity) | 11–14 |
| Owner acceptance, offline (review, screenshots, role check) | 1.5–2 |
| Optional live rehearsal (separately authorised) | ~0.5 h owner time, about US$0.20–0.40 |
| **Total** | **about 34–44 h** |

Integrated CI (~75 min) on authorisation afterwards.

## Reused unchanged

- the agreement round, its replay rules and its token, idempotency and staleness checks;
- K-9 effect history (the card's figures);
- the sealed snapshot analytics (Lucy's probabilities);
- `carry_forward` with its re-validation;
- the Stage 2c proposal core and desk (nonce, expiry, preview, Apply);
- the Your View save path and states;
- Match Lab calculations (`lab.user_estimates`, `adjusted_probabilities`, `scenario_probabilities`);
- the S6C card, styling, stale logic and test harnesses;
- the S6V source check.

## Owner's read-only check (15 Dec 2026): results and reconciliation

**Security.** The evaluation application connects as `diski9`, which is a superuser with BYPASSRLS, owns `match_research.runs`, and is not a member of any runtime role. Row-level security is enabled but not forced, so **no RLS policy applies to the evaluation application**.
- **Owner scoping:** on the evaluation database it rests entirely on application predicates. The single-owner database limits the practical exposure.
- **Database triggers** (for example the Your View application guard) still fire for this role.
- **CP9.10 finding:** deployments must log in as a member of `diski9_app`, with the research worker as `diski9_research`, as `docs/backend.md` §8 requires.
- **For this work:** the seven explicit owner filters are more valuable, and the superuser test mode mirrors the evaluation reality.

**D-2.** There are no agreement rounds, so there is nothing historical to interpret and no ambiguity. The derived assessment starts from each anchor with no accepted layer.

**D-4.** There are no pending revisions. The single approved revision (fixture 1557519, revision 1, proposed by Lucy, 02:44 UTC) stays the anchor, so Lucy's assessment there is Newcastle +0.05. The server-side decline-only rule is still implemented, so legacy-style pending revisions can never be approved in future.

**Readiness.** No blocker. Implementation is ready on authorisation. The forward estimate narrows slightly to about 33–42 h, because no historical-record treatment is needed.
