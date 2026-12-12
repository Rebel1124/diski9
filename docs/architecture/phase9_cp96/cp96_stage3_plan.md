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
| Stage 2 closure: review, push, one CI, Mac sync, targeted live retest | 0.5 day (owner time about 45 min) |
| Stage 3 steps 1 to 4 (offline) | 4 to 5 days |
| Stage 3 regression, screenshots, docs, CI | 1 day |
| Stage 3 live verification and close-out | 0.5 day |
| **Total to complete CP9.6** | **about 6 to 7 working days**, plus owner review points |
