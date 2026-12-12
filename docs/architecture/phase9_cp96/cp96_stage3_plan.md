# CP9.6 Stage 3: conversational collaborative judgement, implementation plan

Status: **design agreed in principle by the owner (12 Dec 2026); implementation NOT
authorised.** It will be authorised separately after Stage 2 is accepted. Prepared alongside
the Stage 2 corrective work (report §25). Nothing here is implemented.

## 1. Starting point (what already exists)

| Capability | Where | Reused as is |
|---|---|---|
| Owner argument rounds and Lucy's independent assessment (one paid, tool-free C2b call, normalised, then the F3 validators) | `lucy/collaboration.py` `challenge` -> `_round`; `research_service.collab_assess.assess_once` | Yes |
| Classification, evidence, adjustment limits, double-counting and incremental-rationale rules | `match_research.scenario` / `judgement` (F3, F3-R) | Yes, unchanged |
| Formal revisions (rest on research evidence; active only when the owner approves) | `ResearchService.propose_revision` / `decide_revision` | Yes |
| Agreement with the discussed scenario (owner-only round; conditional agreement names every condition) | `CollaborationDesk.agree` -> `OwnerCollaboration.agree` | Yes, with the binding change in section 4 |
| Discussed view numbers: unconditional finals and probabilities, plus each conditional scenario separately, from sealed analytics (`calculation.preview` / scenario snapshot) | `CollaborationDesk.view` | Yes |
| Persistence of threads, rounds and agreements | `app_0014` (`PostgresJudgementRepository`), RLS and guard triggers | Yes |
| Match-context generation and stale-action refusal | Stage 1 (context seq, stale turn/chip/research refusals) | Extended to the new actions |

The conversation model has **no write tool**: it cannot record arguments, agreements or
approvals. Stage 3 keeps that.

## 2. Proposed design

### 2.1 Conversation-first flow (replaces the Discuss form)

1. The owner challenges, disagrees, adds a source, asks Lucy to reconsider or explores a
   "what if" in the ordinary chat (workspace or floating assistant; one shared thread).
2. Lucy answers conversationally as now. When the exchange amounts to a reassessable
   challenge, she calls a new **read-only drafting tool**, `draft_challenge`. It returns a
   structured draft for the server to check:
   - target effect or category, side;
   - the owner's position (direction, magnitude if stated);
   - classification (the existing `OWNER_KINDS`);
   - the owner's source, if given;
   - whether it is conditional ("if X is fit").

   The server validates the draft against the sealed research, as the form does today.
   Nothing is recorded.
3. The reply shows an **inline confirmation card** under Lucy's message:
   - what will be reassessed, in plain words, with the classification shown;
   - the paid-check cost ("about US$0.09 reserved");
   - **Ask Lucy to reassess** and **Not now**.

   It is a single-use token (section 4). Confirming runs the existing `challenge` path:
   argument round, then Lucy's independent assessment through the unchanged validators.
4. Lucy's assessment appears in the chat ("Agrees", "Partly agrees", "Agrees with
   conditions" or "Disagrees", with her reasoning). She keeps her independent judgement:
   the C2b request and its rules are unchanged.
5. If the assessment produces a **formal revision**, an inline **Approve / Decline** card
   appears (single-use token). If it changes the **discussed scenario**, an
   **I agree with this view** card appears; it names every condition when the view is
   conditional.

Removed:
- the standalone Discuss with Lucy form (category selector, argument box, classification
  selector, source field);
- the "Discuss further" chip, replaced by the owner's wording under Lucy's findings:
  "Want to challenge Lucy's findings or discuss an adjustment? Continue the conversation
  with her in the chat."

The three consequential actions stay distinct and explicit in the conversation:
- a **paid reassessment**: Lucy checks your argument independently;
- a **proposed revision**: a change to her research that you approve or decline;
- a **recorded agreement**: with the discussed view, naming every condition.

Kept: the backend paths, the rules and the stored threads, with no behaviour change.

### 2.2 Dynamic estimated goals and probabilities (Match Reference)

- The numbers come only from `CollaborationDesk.view`, which already provides:
  - the sealed research;
  - the discussed view (unconditional finals and probabilities);
  - each conditional scenario;
  - approved revisions (through the research summary).

  Nothing is calculated by the conversation model. The model sees the numbers through
  read-only tools, as now.
- Layout (progressive disclosure, no permanent extra columns). The Match Reference keeps:
  - Diski 9 model;
  - market-implied;
  - Lucy's research.

  When a discussed view differs from the research, the research column gains a compact
  toggle: Research | Discussed view | each "If …" scenario. The selected view fills the
  same column:
  - home and away estimated goals and their total;
  - 1X2;
  - BTTS;
  - Over/Under 2.5.

  A badge says **Proposed (not approved)**, **Conditional: if …**, or
  **Approved revision**.
- **Refresh without a page reload.** After each confirmed action (assessment finished,
  revision decided, agreement recorded), the existing reference refresh callback is
  triggered. The worker reply also carries a small `changed: ["discussion"]` hint, so the
  workspace and the floating assistant both redraw from the same server state.
- Displaying a scenario approves nothing, changes no sealed research and applies nothing
  to Your View (CP9.7).

### 2.2a Owner requirements for the dynamic Match Reference (12 Dec 2026)

- **Updates without a reload:** when a valid collaborative adjustment is recorded, the
  displayed values update automatically:
  - adjustments;
  - each team's estimated goals and the total;
  - 1X2, BTTS and Over/Under 2.5.
- **Original research stays available and unchanged.** The original research, the
  discussed view, conditional scenarios and approved revisions are always labelled
  distinctly.
- **Numbers come only from the deterministic Goal Model and collaboration pipeline,**
  never from the conversation model.
- **Pending or unconfirmed proposals never become active adjustments.**
- **No AI charge** for switching between stored views or recalculating probabilities
  (local calculation).
- **Consistent:** the findings and the numbers agree, in the workspace and the floating
  assistant alike, through the shared conversation and authoritative state.
- **Existing safeguards intact:** double-counting, unsupported-adjustment and
  category-limit protections are unchanged.
- **No automatic writes** to Your View, selections, bets or portfolios (CP9.7).

### 2.3 Lucy's guidance additions (no methodology change)

Stage 3 adds conversation rules, not methodology:
- offer `draft_challenge` only for a concrete challenge, never on a general question;
- never describe a draft as decided;
- say that confirming starts a separate paid check;
- keep disagreeing where her evidence supports it.

## 3. Owner decisions (agreed in principle, 12 Dec 2026)

- **D1:** explicit confirmation for each paid reassessment.
- **D2:** Lucy identifies the category herself through natural conversation; the owner
  corrects or challenges her interpretation conversationally.
- **D3:** information the owner provides is kept distinct from independently verified
  facts; optional paid verification needs its own explicit confirmation.
- **D4:** an original research / discussed view toggle within the Match Reference.
- **D5:** signed confirmation tokens without a migration, provided the existing database
  mechanisms demonstrably enforce atomic single-use execution (section 4.1).
- **D6:** correct the agreement gap, so that agreement always attaches to the exact state
  presented.

Unconfirmed cards may expire on restart, and nothing persists unconfirmed proposals.

The table below is the original proposal, for reference.

| # | Decision | Recommendation |
|---|---|---|
| D1 | Paid reassessment: per-challenge inline confirmation, or automatic within the session allowance | **Per-challenge confirmation** (consistent with research and existing paid actions) |
| D2 | Classification: drafted by Lucy and shown on the card (correct it by replying), or chosen by the owner on the card | **Drafted by Lucy, shown on the card**; a wrong classification is corrected in conversation and a new card replaces the old one |
| D3 | Owner-supplied sources: recorded as the owner's observation only, or optionally verified through the existing paid fact-check (`web_lookup`) | **Recorded as an observation by default**; a separate "Check this source" action uses the existing fact-check with its own confirmation |
| D4 | Discussed view presentation: toggle inside the research column (proposed), or a separate collapsible column | **Toggle inside the research column** |
| D5 | Confirmation tokens without a migration (section 4), accepting that unconfirmed cards expire on restart | **Accept** (safe failure: the owner simply asks again) |
| D6 | Fix now (Stage 3) that the current agreement action reads the latest thread state at click time rather than the state the owner saw (section 4) | **Fix in Stage 3** |

## 4. Confirmation safeguards (investigation and proposal)

**Existing authoritative records (investigated):**
- **Argument, assessment and agreement rounds.**
  - Per-thread unique idempotency keys: a key reused for other content raises
    `IdempotencyConflict`.
  - Optimistic concurrency on `expected_parent` (the hash of the last round): a
    concurrent or stale append raises `StaleParent`.
  - Owner-bound handles, and RLS with guard triggers in `app_0014`.
  - Match-bound because a thread belongs to one research run, and so to one fixture.
- **Revision decisions:** set once in the database
  (`UPDATE … WHERE decision IS NULL`) and owner-checked.
- **Paid operations:** the ledger reservation under the per-owner lock.

**Gap found:** `CollaborationDesk.agree` builds a fresh random idempotency key and uses
the thread's *current* last hash at click time. A double click can therefore record two
agreement rounds, and an agreement can attach to a state the owner did not see. The free
actions (agreement, revision decision) do not rely on the paid reservation. Their
protection must come from binding the click to the displayed state.

**Proposal (no migration):**
- **Server-issued confirmation token**, created when a card is rendered:
  - HMAC-signed with the existing session secret;
  - content: owner id, fixture id, context generation (Stage 1), run id, thread id,
    action, the exact displayed state (`expected_parent` hash or revision seq), an expiry
    of 10 minutes, and a random nonce.
- **On click, the server:**
  1. verifies the signature, owner and expiry;
  2. checks that the session's current match and generation equal the token's (a stale
     match is refused);
  3. uses the token's nonce as the **idempotency key** and its displayed hash as
     **expected_parent**. A duplicate click is then the same round: the idempotent retry
     returns it, and no second record is made. A changed thread is a `StaleParent`
     refusal with "this changed; here is the latest view";
  4. for revisions, checks the displayed seq is still undecided (database set-once).
- **A per-process single-use registry** of spent nonces prevents replay within a run. The
  database guarantees above make replay across restarts harmless.
- **Paid confirmations** (a reassessment) still reserve on the ledger first. The token
  binds the reservation to the confirmed draft.

If the owner wants confirmations to survive restarts or be auditable as records, a small
`confirmations` table would be needed. That is a migration and is **not** proposed unless
asked.

### 4.1 Demonstration that the existing database enforces single use (D5, D6)

The guarantees below are enforced by PostgreSQL in `app_0014` and `app_0013`, so they hold
across tabs, worker processes and restarts, not only in one process.

| Mechanism (existing) | Enforced by |
|---|---|
| At most one round can follow a given round | `UNIQUE (thread_id, previous_hash)` (`uq_judgement_rounds_parent`) and the guard trigger's `stale_parent` check |
| An idempotency key is used once per thread | `UNIQUE (thread_id, idempotency_key)`; the service returns the stored round for a true retry and raises `IdempotencyConflict` for different content |
| An agreement names the current snapshot | guard trigger: "an agreement names the current snapshot" |
| Owner and actor binding | RLS with `match_research.user_id` and `match_research.actor`, plus the guard triggers (owner-only kinds) |
| A frozen or superseded thread refuses rounds | guard trigger `anchor_superseded` |
| A revision decision happens once | `UPDATE … SET decision … WHERE decision IS NULL` (set once), `UNIQUE (run_id, seq)` |
| A paid call reserves once per turn or assessment | the ledger reservation under the per-owner advisory lock (C2a-RSC) |

How the token uses them (D5 and D6):
- **Bound** to owner, fixture, context generation, run, thread, action and the
  authoritative state shown (`expected_parent` = displayed last-round hash; the snapshot
  hash for an agreement; the revision seq for a decision). The token is signed, so any
  altered field fails verification.
- **Duplicate submission, concurrent clicks, multiple tabs, multiple workers.** Every
  copy carries the same displayed parent hash and the same nonce, used as the idempotency
  key. The database accepts exactly one round after that parent: the others fail the
  unique parent constraint and are refused (`stale_parent`), or are the same retry and
  return the existing round. Nothing is executed twice.
- **Paid actions cannot reserve twice.** The owner's argument round (bound to the
  displayed parent) is appended **before** the paid assessment is reserved, so only the
  submission that wins the parent can reach the ledger. Today `_round` reads the parent at
  click time: the same gap as D6, fixed by the same binding.
- **Free actions** (agreement, revision approval or decline) get the same protection: the
  agreement through the parent and snapshot constraints, and the revision decision through
  the set-once update. Neither relies on the paid reservation.
- **Stale, expired, altered or consumed tokens are rejected:**
  - expiry and signature are checked server-side;
  - a token whose match or generation differs from the session's current context is
    refused (Stage 1 mechanism);
  - a consumed token's parent hash is no longer the thread's last round, so it fails as
    `stale_parent`.

  A stale confirmation can therefore never apply to a newer recommendation; the owner is
  shown the latest view instead.

**Gap that remains without a migration:** none for execution safety. The only property not
provided is a durable record of *unconfirmed* proposals, which the owner has accepted.
Stage 3 tests will demonstrate each case against PostgreSQL with two engines (two
processes): duplicate, concurrent, multi-tab, stale, expired, altered, consumed,
different-match and paid-double-reserve.

## 4A. Owner refinements (12 Dec 2026, before authorisation)

### A. A natural conversational experience
- Lucy discusses, disagrees, explores "what if" ideas and challenges the owner's
  assumptions in ordinary replies. **No card is offered by default.**
- `draft_challenge` is offered only when both of these hold:
  - the owner has made a **concrete, reassessable argument**: a named effect or area, a
    direction and, where stated, a size or a new fact;
  - the intent is to have it reconsidered ("can you reassess…", "I think that should be
    −0.10", "factor this in").

  Exploratory questions, opinions without a concrete change, and requests for an
  explanation get a conversational answer. The guidance states this, and offline probes
  cover both kinds.
- **Cards are compact and in plain football language.** Example: "Ask Lucy to reconsider
  Manchester City's fitness adjustment? Now −0.05 xG; you suggest −0.15 xG (replacing
  hers). Paid check, about US$0.09." Classification and source are shown in one short
  line.
- **Replacement or incremental, never ambiguous.** Every draft carries exactly one of
  these semantics, mapped onto the existing scenario operations:
  - **replace** (`replace` / `override`): "instead of Lucy's −0.05, −0.15". The card
    shows both values and the net change (−0.10). The old value does not also remain.
  - **add** (`add`): a separate, new reason not already in the research. The card says
    "in addition to Lucy's adjustments". The existing F3 rules (incremental rationale,
    overlap and double-counting checks, category limits) still decide whether it is
    valid.

  A draft whose semantics Lucy cannot determine is never offered. She asks the owner
  which they mean.
- **Independence is unchanged.** Lucy's assessment is the existing C2b call and rules.
  The card only frames the question; it never states her answer in advance.

### B. Dynamic Match Reference (toggle approved)
- When a completed reassessment produces a **valid new unconditional discussed view**,
  the workspace and the floating assistant **select it automatically** and redraw the
  Match Reference, the adjustment headings and the recommendation summary from it, with
  no manual toggle and no reload. The toggle stays, so the **original research** is one
  click away at all times.
- **Never activated automatically:**
  - conditional scenarios (always "If …", chosen explicitly);
  - unconfirmed drafts;
  - an assessment that was rejected or did not complete.
- **Consistency:** everything on screen follows the selected view. When the original
  research is shown while a discussed view exists, a label says "Showing Lucy's original
  research (a discussed view exists)".
- **Numbers:** from `CollaborationDesk.view` (scenario snapshot and sealed analytics) and
  `calculation.preview` only. Switching views and recalculating are local, with **no AI
  charge**.

### C. Confirmation and execution safeguards
- **Single source of identity for a confirmation.** The server builds the token when the
  card is rendered. It is HMAC-signed and binds:
  - owner, fixture, context generation, run, thread and action;
  - the **displayed authoritative state** (`expected_parent` hash; snapshot hash for an
    agreement; revision seq for a decision);
  - the **originating Lucy reply seq**;
  - the **SHA-256 of the canonical draft**: category, side, effect target, semantics
    (replace or add), direction, magnitude, classification, source and conditions;
  - expiry and a nonce.

  The argument round is built **from the token's draft**, never from client fields.
  Changing any bound field fails the signature.
- **C1. An idempotent retry never pays twice.** The owner handle's append will report
  whether the round was **created** or **returned** (a small service change, no
  migration). The desk reserves and dispatches the paid assessment only when the argument
  was created by this request **and** it is still the thread's last round (unanswered).
  On a returned argument:
  - if it has been answered, the existing assessment is shown;
  - if it is unanswered, the outcome in C5 applies.

  Either way, nothing new is reserved.
- **C2. Concurrent duplicates across tabs and processes.** The same nonce means the same
  idempotency key: the database accepts one argument round, and every other request gets
  it back as `returned` and does not reserve (C1). Different tokens for the same displayed
  state compete for `UNIQUE (thread_id, previous_hash)`: one wins and the others fail with
  `stale_parent` **before** any reservation. So there is at most one reservation, one
  dispatch and one charge.
- **C3. A corrected draft invalidates the old one server-side.** A token is valid only
  while its originating Lucy reply is still the **latest Lucy reply in that match's
  thread**. That is checked against `match_research.conversation_turns` (unique per
  owner, match, week and seq), so it holds across processes, as does the spent-nonce
  check. A corrected draft necessarily arrives in a newer reply, which invalidates the old
  card whether or not it is still on screen.

  This also means any further message makes an older card stale; Lucy re-offers if
  still relevant. The owner accepted that unconfirmed cards may expire, so no new storage
  is needed.
- **C4. Exact draft binding:** see the token contents above. Tests alter each bound
  field and expect a signature failure.
- **C5. Argument recorded, but the reservation or assessment fails.**
  - The argument round stays: it is append-only and is the owner's statement.
  - The ledger records the outcome through the existing paths: reservation refused (no
    charge), or settled `not_sent`, `reported`, `unreported_reservation` or `abandoned`
    by the existing sweep.
  - The chat shows a plain notice: "Your point is recorded, but Lucy's reassessment
    didn't complete (reason). Nothing further happens unless you ask again." Where the
    settlement charged something, it says so.
  - There is no silent retry. Asking again produces a **new** card whose token binds the
    unanswered argument as its parent, so the retried assessment attaches to the same
    argument and never duplicates it.
- **C6. Concurrent approve and decline:** the set-once update
  (`WHERE decision IS NULL`) admits exactly one decision. The other click receives
  "already decided: approved/declined" and the screen shows the authoritative decision.
- **C7. A late assessment after a match change.** The job is keyed by owner and run, and
  its result is anchored to that run and thread. The browser applies a result only if its
  fixture and generation equal the current context (the Stage 1 guard). Otherwise the
  result is stored and appears on returning to that match, and This Week's Matches marks
  the match. It never updates the wrong screen.
- **Consumed versus retried.** These two cases are distinct and both safe:
  - an **idempotent retry** (the same token, for example a double click or network
    retry) returns the **existing result** (C1), and nothing is done twice;
  - a **consumed or stale** token whose request is not the same retry is **rejected**,
    because its parent is no longer the last round or its reply is no longer the latest,
    and the latest view is shown.
- **Tests (PostgreSQL, two engines standing in for two processes):** C1 to C7; duplicate
  and concurrent confirmations with a count of ledger reservations (expect at most 1);
  altered, expired and consumed tokens; a draft replaced and then the old card
  confirmed; approve racing decline; a late result after a match switch; the crash case
  between argument and reservation.
- **Migration:** none is needed for these guarantees. If any test shows a gap the
  existing constraints cannot close, it will be reported for approval before any
  migration.

### D. Separate actions

| Action | Paid | What it records | What it never does |
|---|---|---|---|
| Paid reassessment | Yes (confirmed) | Owner argument + Lucy's assessment rounds | Approve, agree or apply anything |
| Recorded discussed view | No | The thread's current unconditional snapshot (from rounds) | Change sealed research; become a revision |
| Conditional scenario | No | Shown as "If …" alongside the discussed view | Become active automatically |
| Owner agreement | No (confirmed) | An agreement round naming the exact snapshot (and conditions) | Approve a revision, or apply to Your View, selections or portfolios |
| Revision approve / decline | No (confirmed) | The set-once decision on a formal revision | Record agreement; apply to Your View |
| Apply to Your View | n/a | **CP9.7, not in Stage 3** | n/a |

The owner can explore and view the numerical implications of a valid discussed scenario
without approving any revision.

### F. Research presentation: validation details out of the default view (owner, 12 Dec 2026)
Recorded after the Stage 2 retest (C2). This changes presentation only: it does not
change the research methodology, validation, recovery, sealing or any safeguard.

- **Default view.** Keep:
  - the executive summary;
  - the coloured adjustment headings;
  - Lucy's valid football reasoning;
  - the Supporting evidence dropdown.

  Remove the per-adjustment automatic-check commentary and the note under the summary.
- **One collapsed "Research validation details" section** at the bottom of Lucy's
  findings, shown only when the sealed record has recovery repairs or exclusions. It
  lists:
  - the excluded evidence, with its reason;
  - withdrawn reasoning, quoted and marked "not used";
  - removed adjustments;
  - recalculated area totals.
- **Unchanged underneath:** validation, recovery records, excluded evidence, audit
  records, the sealed text and its integrity hash.
- **Separation.** Excluded evidence and withdrawn reasoning never appear among active
  supporting evidence, and are visually distinct inside the validation section.
- **Nothing withdrawn is presented as valid.** The executive summary and active
  explanations show only cleaned text. A test asserts that no withdrawn sentence and no
  excluded evidence id reaches the default view.
- **No invented reasoning.** If an adjustment's surviving evidence no longer supports
  it, the view must not hide this. Today recovery removes such an effect; if a sealed
  record ever kept an effect with no surviving evidence, the view shows a visible research
  integrity notice on that adjustment, not in the collapsed section.
- **Wording, from the retest:**
  - avoid "recovery" in the validation section, because in Lucy's reasoning it means
    rest between matches;
  - explain or avoid unexplained jargon such as "post-cutoff" in owner-facing text.
    This is a guidance and wording point, not a methodology change.
- **Every withdrawal is disclosed, including areas without an adjustment.** The
  retest's E1 inspection (report §25.12) found two gaps in today's per-adjustment
  disclosure:
  - withdrawn sentences in Match Context and Match Conditions & Motivation were not
    shown anywhere on screen, because those areas have no adjustment card;
  - six coverage citations of E1 were removed, and these are not shown either.

  The single section lists every repair by area, including coverage-only changes.
- **Uncited reliance on excluded evidence (finding, for owner decision).** Recovery
  withdraws sentences that *cite* an excluded item. Text that restates the item's
  content without citing it survives. In the retest record, two no-adjustment areas'
  remaining reasoning restates E1's content: the head-to-head unbeaten run, and "second
  versus seventh". These areas have no adjustment, so no number is affected. E1 was
  Diski 9's own supplied standings and results summary, excluded because it had no
  source (`invalid_evidence:missing_field`), not because its content was wrong.

  Detecting uncited reuse in general is not deterministic, so no automatic fix is
  claimed. Options for the owner, none adopted:
  - (a) in an area where a sentence was withdrawn, label the remaining reasoning
    "partly withdrawn" inside the validation section;
  - (b) in the default view, show the reasoning only of areas with an adjustment (today's
    behaviour), and keep the rest in the validation section;
  - (c) let Diski 9's own supplied input be cited without a web source. This is a
    validator and methodology change, which needs separate approval.
- **Effort:** about 0.5 day, including tests and screenshots, inside Stage 3 (no
  separate Stage 2 cycle). Option (c) is excluded from this estimate.

### G. Outstanding implementation clarifications (owner, 12 Dec 2026; retained)
These three points tighten the confirmation design in C. They need no migration and are
tested with the C1 to C7 PostgreSQL tests (two engines).

1. **Atomic validation of the latest reply when a confirmation is accepted.** The checks
   that the card's originating Lucy reply is still the latest reply in that match's
   thread, and that the nonce is unspent, run **in the same transaction as the argument
   append**, under the same per-owner lock. A reply saved between a separate check and
   the append cannot therefore slip through. If the reply is no longer the latest, the
   request is rejected and the latest view is shown. Test: a new Lucy reply committed
   concurrently with a confirmation; exactly one outcome, and never an append on the
   stale card.
2. **Safe, explicitly authorised reassessment of an unanswered argument.**
   - Only the owner's explicit confirmation of a new card triggers it; there is never an
     automatic or silent retry.
   - The card binds the **existing unanswered argument** as its target. **No new
     argument round is appended**: the argument is never duplicated.
   - At most one paid attempt per argument is in flight. The open reservation for that
     argument is checked and taken under the per-owner lock, so a concurrent second
     request is refused with "already in progress" and reserves nothing.
   - If the argument has been answered meanwhile, the existing assessment is shown and
     nothing is reserved.

   Tests: double confirmation of a retry card; a retry racing the original attempt;
   ledger reservations counted (at most 1 open per argument).
3. **Consistent operation ordering; only the winner reserves.** Every consequential
   action follows one fixed order:
   1. verify the token's signature, expiry and bindings (no database write);
   2. one transaction under the per-owner lock: latest-reply check, nonce spend, and the
      append or idempotent return (or the set-once decision);
   3. **only the request that created the round, or won the retry guard, reserves**;
   4. dispatch;
   5. settle.

   Losing, returned or stale requests stop before step 3. The lock order is the same in
   every path (per-owner advisory lock, then rows), so concurrent actions cannot
   deadlock. Test: N concurrent confirmations produce exactly one reservation and one
   dispatch.

Effort: up to about 0.25 day, within the estimate below (no change to the total range).

### E. Effort impact
These refinements add the following:

| Addition | Estimate |
|---|---|
| The created-or-returned append flag | about 0.25 day |
| Reply-seq invalidation | about 0.5 day |
| Replace-or-add card semantics and wording, plus probes | about 0.5 day |
| Automatic selection of the discussed view, with labels | about 0.25 day |
| The C1 to C7 PostgreSQL tests | about 0.5 day |
| Refinement F: research validation details section, tests, screenshots | about 0.5 day |
| **Total** | **about 2.5 days** |

The revised estimate to complete CP9.6 is **about 8.5 to 9.5 working days**, plus owner
review points. No migration is expected.

## 5. Implementation steps and tests (after approval)

1. `draft_challenge` read-only tool, server validation, and guidance additions.
   Offline tests:
   - drafts for each owner kind;
   - refusal of malformed drafts;
   - no write path from the conversation.
2. Inline cards and the confirmation token service. Tests:
   - single-use, duplicate click, replay, expiry;
   - a different owner, a different match or generation;
   - concurrent clicks against PostgreSQL;
   - the stale-parent path.
3. Wire the existing challenge, agree and decide paths through tokens, including the
   `agree` binding fix. Remove the Discuss form; add the instruction line.
4. Match Reference toggle and refresh on change; floating-assistant parity. Browser
   journey: challenge, confirm, assessment, discussed view shown without reload,
   conditional scenario labelled, agree, revision approve. Then a restart.
5. Regression (Lucy, CP9.5 judgement, C2b), lint, screenshots, docs. Then one integrated
   CI and a short live session: one challenge and one agreement, about US$0.10 to
   US$0.15.

## 6. Effort estimate (CP9.6 completion)

| Item | Estimate |
|---|---|
| Stage 2 closure: review, push, one CI, Mac sync, targeted live retest | done (12 Dec 2026) |
| Stage 3 steps 1 to 4 (offline) | 4 to 5 days |
| Stage 3 regression, screenshots, docs, CI | 1 day |
| Stage 3 live verification and close-out | 0.5 day |
| **Total to complete CP9.6** | **about 8.5 to 9.5 working days** with the section 4A refinements A to F (was 6 to 7), plus owner review points. With Stage 2 closure done, **about 8 to 9 working days remain** |
