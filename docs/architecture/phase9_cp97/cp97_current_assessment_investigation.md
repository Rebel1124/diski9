# CP9.7: one current Lucy assessment, single reassessment card and the four-perspective Match Reference

*Investigation and design only (owner request, 15 Dec 2026). Nothing has been implemented. No contract, migration, paid call, live session or CI has been made or run. The S6C implementation stays as committed at `28f3d3e`. This document is uncommitted, for review.*

## 1. Current architecture (from the repository)

### 1.1 Lucy's research and its formal revisions

- **Sealed research.** A research run's sealed record (`match_research.runs.record`, `record_hash`) is immutable.
- **Current position.** `ResearchService.current_proposal` (`match_research/lifecycle.py:986`) returns the latest *approved* revision, otherwise the original.
- **Proposing a revision.** `propose_revision` (`lifecycle.py:911`) runs the **independent research validator** in `findings_mode="revision"`. It then applies `_revision_guard` (`lifecycle.py:173`):
  - no revived excluded evidence;
  - for grounded runs, the evidence must be unchanged.
- **The chain.** Revisions are hash-chained (`previous_hash` → `revision_hash`). Each revision is decided once, as approved or declined (`decide_revision`).
- **Where revisions come from in conversation.** `JudgementDesk._offer_revision` (`lucy/collaboration.py:373`) proposes one only when an assessment operation rests on **Lucy's own `verified_fact` elements citing sealed research evidence**. These never become revisions:
  - owner observations;
  - credible but unverified reports;
  - inferences;
  - subjective judgements;
  - conditional adjustments.
- **Latent defect D1.** `_offer_revision` builds each revision from the **original** sealed proposal (`raw = copy.deepcopy(run.record["proposal"])`), not from the thread's anchor. On a thread anchored on revision 1, a second revision would:
  - silently drop revision 1's other changes;
  - index `research_ref` (an index into the *anchor's* effects) against the original's effects.
  
  This has not occurred live; only one revision exists.

### 1.2 Collaborative judgement

- **Scenario layers** (`match_research/scenario.py`):
  - the **anchor**: the original sealed research, or one approved revision fixed when the thread opens;
  - plus the **collaborative layer**: active adjustments from Lucy's assessments.
- **Every round is replayed and sealed**, with the snapshot hash and analytics bound into the round hash (F4).
- **Hard safeguards** apply to the complete scenario every round:
  - category limits (Match Context 1.00, others 2.00);
  - the 0.05 step;
  - goals between 0 and 10, rejected rather than clipped;
  - per-event and per-team totals within 2.00 across research plus collaboration (double counting).
- **Collaborative bands (D4)** are measured on the *cumulative* collaborative component against the anchor. The ceiling depends on the accepted basis:
  - Small: any accepted element;
  - Moderate: a verified fact or credible observation;
  - Substantial / Exceptional: verified fact with usable research evidence.
  
  Speculation and uncertainty give no allowance. Market-only bases are rejected.
- **Replacement, not accumulation.** An adjustment supersedes its slot, and stacking on an active unconditional adjustment is refused (tests: `test_c2b_consolidated.py`). The K-9 history and repeat guard (`effect_history.py`) are read from the thread.
- **Conditions.** Conditional adjustments live only in condition scenarios. The discussed view's active result is `snapshot["unconditional"]`.
- **Agreement** is an owner round `{kind: agreement, snapshot_hash, conditional, condition_ids}`. A conditional position can only be agreed conditionally (F3).
- **Approving a revision supersedes the thread.** `scenario.status` returns `anchor_superseded`. `JudgementDesk.thread()` then opens a **fresh** thread on the new anchor. `carry_forward` exists (`scenario.py:1800`, `backend/services/collaboration.py:496`), is owner-initiated and is not used by the Lucy desk, so the collaborative layer is left behind.

### 1.3 What the owner sees today

- **The S6C single card:**
  - A, when a revision was offered: Accept approves it;
  - B, otherwise: Accept records agreement.
- **The Research panel** keeps approve, decline and agree.
- **Match Reference** (`app/lucy_reference.py`) has three columns:
  - Diski 9 model;
  - Market-implied;
  - Lucy's view, with a toggle (`app/lucy_views.py`) between:
    - **Lucy's research** (original or latest approved revision);
    - **Discussed view** ("proposed, not approved");
    - **If …** conditional scenarios;
    - **Your scenario** (the owner's unsaved what-if, R4).
- **Your View in the Lucy tab is not displayed.** It exists only as:
  - (a) the Stage 2c proposal cards (`lucy_your_view_ui.card`): explicit request → server preview → Apply, under the `DISKI9_LUCY_YOUR_VIEW_APPLY` flag;
  - (b) the note "a proposal only, not applied to Your View";
  - (c) `selection_value` (`owner_tools/tools.py:1228`), which reports market, Diski 9 and Your View figures in conversation.
  
  The owner's recollection is therefore partly right: Your View is used and applied from the Lucy tab, but it is never shown as a perspective there.
- **Your View storage** (`backend/services/your_view.py`) has these states:
  - `none`;
  - `active` (stamp equals the live context);
  - `preserved` (an absolute opinion kept against an earlier baseline);
  - `incompatible` (invalid).
- **Existing calculation to reuse:**
  - `lab.user_estimates` / `lab.adjusted_probabilities` (Match Lab Evaluate);
  - `lucy_proposal.finals` + `analytics.scenario_probabilities` (Stage 2c preview).

### 1.4 Can the card's three figures be rebuilt after a restart?

Yes, without new storage. The S6C in-memory `assessment_numbers` is unnecessary:
- `effect_history.histories(thread)` (K-9) already derives, per round and from persisted thread rounds, the **value before**, the **owner's suggested value** (sealed in the argument round's `suggested_value`) and the **value after**.

## 2. Gap analysis against the revised vision

| Vision | Today | Gap |
|---|---|---|
| One current Lucy position | Two: research (original or approved revision) and discussed view (anchor + layer), shown as separate options | Needs a single derived "current assessment" |
| Subjective judgement can change Lucy's position after acceptance | Only as the "discussed view (not approved)"; agreement changes no position | Acceptance must promote the accepted snapshot to current |
| Evidence and subjective changes treated alike for the owner | Two mechanisms (revision vs agreement), chosen by the evidence basis | One acceptance, provenance kept inside |
| Disagreement (no change) → no card | An agreement card is offered whenever the discussion is active and not agreed, even when nothing changed | The card needs a "changed" condition (before ≠ after) |
| Conditional stays conditional | Already true (unconditional part only; conditional agreement) | Keep |
| No drift through repeated acceptances | Bands measured against the anchor; replacement not accumulation. **But approving a revision resets the anchor** (new thread, bands start again) | Acceptance must not move the anchor |
| Figures after a restart | In memory (S6C) | Use K-9 history |
| Your View visible beside Lucy | Not displayed in the Lucy tab | Fourth perspective |
| Revision chain correctness | D1 (revision built from the original) | Fix, or stop conversation revisions |

## 3. Options

### A. Presentation only
- **Change:** relabel the discussed view as Lucy's assessment; keep both mechanisms.
- **Cost and drawbacks:** smallest change, but still two write paths and two positions. "Not approved" becomes ambiguous, and D1 and the anchor-reset drift remain. **Not coherent.**

### B. Derived current assessment, one acceptance (recommended)
- **One acceptance write:** the existing agreement round on the snapshot Lucy produced, presented as "accepted reassessment". No new round kind, so no contract change.
- **Lucy's current assessment** is *derived*, never stored: the thread anchor plus the **unconditional** layer of the latest accepted snapshot, with its sealed analytics.
- **Conversation reassessments stop proposing formal revisions.**
  - Evidence-based changes stay in the collaborative layer.
  - There they already keep their `verified_fact` classification, evidence links and the higher bands they earn.
  - Formal revisions stay available for research-level corrections, and every approved revision stays valid.
- **Smallest safe change:** no migration, no new table. It removes D1's path rather than patching it.

### C. Atomic revision plus carry-forward
- **What Accept would do:** approve the revision, carry the remaining layer forward onto it and record acceptance, all in one transaction. The repositories' ambient transaction makes this possible.
- **Why not:**
  - **Drift:** it keeps the anchor reset on every evidence change, so cumulative bands restart. That is the drift the owner wants closed.
  - **Owner initiation:** carry-forward is defined as owner-initiated and re-validating, and would become implicit.
  - **D1:** must be fixed first.
  - **Size:** about twice the size of B.

### D. A stored "current assessment" pointer or table
- Needs a migration and duplicates what the rounds already determine. Not needed.

## 4. Recommendation: B

**Why B:**
- **One position:** Lucy has one current position, always reproducible from sealed records.
- **No drift:** acceptance never moves the anchor. Every reassessment is bounded cumulatively against the original (or approved-revision) research by the unchanged bands, limits and double-counting rules.
- **Honest labels:** a subjective judgement keeps its classification and is never presented as a verified fact. The card and Match Reference name the basis ("judgement", "credible report", "verified fact").
- **Validator respected:** subjective judgements do not bypass the research validator. They never enter the research record at all; they are validated by the collaborative policy, which is designed for them.
- **No migration**, and S6C is largely reused.

## 5. User experience

| Case | Lucy | Card | After Accept |
|---|---|---|---|
| **Full agreement** (+0.10 → owner 0.00 → Lucy 0.00) | Explains why she now agrees | "Accept Lucy's reassessment?" Newcastle — Squad & Availability. Before +0.10 · You suggested 0.00 · Lucy now 0.00. **Accept reassessment** / **Not now** | Lucy's current assessment 0.00. Sealed research unchanged; Your View unchanged |
| **Partial** (+0.10 → owner 0.00 → Lucy +0.05) | Explains the compromise | Same card, "Lucy now +0.05" | Current +0.05 |
| **Disagreement** (stays +0.10) | Explains and keeps her position | **No card** (before = after) | Nothing to accept; the owner may still set their own value in Your View |
| **Conditional** ("if X doesn't start, −0.10") | Explains the condition | No card if the unconditional value is unchanged. If it also changed, the card accepts the unconditional change and lists the condition as "stays conditional" | "If …" scenario stays selectable, never current |
| **Repeated reassessment** | Each new assessment replaces the slot; bands are measured against the anchor in total | A new card supersedes the older one (marked "Out of date") | Current = latest accepted |
| **Not now** | — | Writes nothing | The reassessment stays available as "Lucy's latest reassessment (not yet accepted)". The Research panel offers **Accept** later |
| **Stale** (newer reply or snapshot) | — | "Out of date. Nothing was done here." | — |
| **Superseded** (a revision approved in the Research panel, or new research) | — | The card goes stale; the discussion is frozen | The current assessment re-derives on the new anchor. The earlier accepted layer is shown as history and can be carried forward explicitly |
| **Declined** | No longer a concept for reassessments. "Not now" covers it, and declining a formal revision stays in the Research panel | — | — |

**Card wording.**
- One card, always the same title and buttons, as owner-approved in S6C.
- The cost line: "Accepting updates Lucy's current assessment. Her original sealed research stays available. Your View is not changed."
- A basis line: "Basis: your observation, judged by Lucy (not a verified fact)" / "Basis: verified research evidence".

## 6. Implications

- **Contracts:**
  - `judgement/1` and `research_revision`: unchanged.
  - The agreement round is read as "acceptance". This is a recorded interpretation, not a schema change.
  - Existing agreement rounds already were explicit owner endorsements of a snapshot, so their historical reading is consistent.
- **Classifications:** unchanged. The element kind, standing and premises remain the provenance. The UI and Lucy's words must carry the basis.
- **Bands, limits and steps:**
  - unchanged: category limits, per-event and per-team totals, 0.05 steps;
  - no new drift vector: acceptance does not re-anchor, and the slot-replacement and stacking refusal stay.
- **Original and revision access:** unchanged. The original is always viewable; approved revisions remain anchors.
- **Research reuse and methodology:**
  - A new research run is a new anchor, and the layer does not carry (as today).
  - Reuse must report "current assessment = original + N accepted reassessments" for the reused run.
- **Resolution across workers and sessions:** derived from the database on every read (same as `JudgementDesk.view`); no process state.
- **Match Reference:** the default Lucy column becomes "Lucy's assessment" (current). The toggle keeps:
  - "Original research";
  - "Latest reassessment (not yet accepted)", only when one exists;
  - "If …";
  - "Your scenario".
- **Lucy's tools and instructions:**
  - The `research_summary` result gains `current_assessment` (values, accepted rounds, basis).
  - Instruction wording changes from "approve a revision / agree" to "accept my reassessment".
  - The capacity effect needs measuring; it is expected to be small.
- **Value and probability source:** `selection_value` and portfolio tools use market, Diski 9 and Your View, never Lucy's research. Unchanged.
- **Your View (K-2):** retained.
  - The proposal source "research" resolves to the **current accepted assessment**, recorded as `source_kind` judgement with thread and snapshot hash, or research/revision when no layer has been accepted.
  - "discussed" remains the explicit K-2 option for the latest *unaccepted* reassessment, labelled as such in the preview.
  - Provenance is exact via `source_hash` (the snapshot hash). The S6V check (revision or judgement) already accepts both. No migration (`source_kind` research/revision/judgement suffices).
- **Portfolio review and coverage:** unchanged ("researched" stays a property of the run).
- **Authorisation, concurrency, idempotency, staleness:** the existing agreement path is reused, with its token, writer guard, `expected_parent` and idempotency key. A card is stale when its snapshot is no longer current.
- **Retention and deletion:** unchanged (the rounds already exist).
- **Voice and presenter:** one verb ("accept Lucy's reassessment") suits voice better than two.
- **Existing records:**
  - S6C's approved revision 1 (1557519) remains the anchor.
  - Agreements recorded earlier count as acceptances of their snapshots.
  - Applications keep their recorded source.
  - **No migration or rewrite.**

## 7. Migrations and compatibility

- **None required.**
- **Compatibility handling:**
  - (1) the derived resolver must tolerate threads without acceptance (current = anchor);
  - (2) superseded threads with an accepted layer are shown as history;
  - (3) the S6C `assessment_numbers` in-memory map is removed in favour of K-9.

## 8. Defence in depth: explicit owner filters (narrow; not the CP9.10 workstream)

**What the repository confirms:**
- **Policies:** row-level security policies are created **only `TO diski9_app` and `diski9_research`** (`app_0013`), with `ENABLE`, not `FORCE`.
- **Deployment login:** a login user `IN ROLE diski9_app` (`docs/backend.md` §8). The research worker runs as `diski9_research`.
- **Not confirmable from the repository:** which user the Mac evaluation app connects as. That is in the uncommitted env file, which was not opened. If it is the container's `diski9` superuser, row-level security does not apply there at all. Explicit filters would then be the only owner scoping on these reads, which makes them more valuable.

**Proposed owner predicates** (add `AND user_id = :u`; row-level security unchanged):

| File:line | Query |
|---|---|
| `match_research.py:486` | `researched_fixtures` |
| `match_research.py:498` | `runs_for_fixture` |
| `match_research.py:533` | `_load` run by id (and its `FOR UPDATE` form) |
| `match_research.py:413`, `:437` | ledger lookups by `lookup_id` |
| `judgement.py:195` | `_load` thread by id |
| `your_view_approvals.py:299` | run lock by id |

`revisions` and `judgement_rounds` have no `user_id` column. They are read only after their owner-checked parent, so no change is needed there. The UPDATEs by id follow an owner-checked locked load.

**Test:** under a superuser engine, another owner's run and thread are invisible. (The S6C test's `_OwnRuns` workaround then becomes unnecessary.)

## 9. Implementation and validation plan (after approval)

1. **Owner filters (§8)** and their tests.
2. **Current-assessment resolver** (`lucy/collaboration.py` view):
   - anchor plus the latest accepted unconditional snapshot;
   - the latest unaccepted reassessment;
   - the per-effect history (K-9).
3. **Stop conversation revision offers** (`_assess` no longer calls `_offer_revision`; D1 then cannot be reached; mark it in code).
4. **Card (`cards.py`):**
   - one `accept` presentation over the existing agreement action;
   - issued only when the unconditional target value changed;
   - figures from K-9;
   - the basis line;
   - remove `assessment_numbers`.
5. **Views:**
   - `lucy_views` / `lucy_reference`: Lucy's assessment as the default;
   - the "latest reassessment" option;
   - the **Your View column** from `your_view.get` plus `lab.user_estimates` / `adjusted_probabilities` (no new engine).
6. **Your View column states:**

   | State | What the column shows |
   |---|---|
   | none | "No saved view: equals the model" (shows the model figures, muted) |
   | active | the figures |
   | preserved | the saved absolute goals, with "saved against an earlier baseline" |
   | incompatible | "Your saved view no longer applies" |
   | equal to Lucy or the model | a "matches Lucy" or "matches the model" tag |

   Four columns at 390 px need a compact layout (two-by-two or a horizontal scroll inside the card; to be designed and screenshot).
7. **Refresh:** the reference reloads after:
   - an accepted reassessment (card callback);
   - a successful Apply (existing `lucy_your_view` outcome);
   - returning from the Match Lab (page load reads the saved view; a version store input for same-session changes).
8. **Your View proposals:** "research" → current assessment; "discussed" → latest unaccepted (K-2); preview labels.
9. **Lucy's instructions and tool result wording**; capacity re-measured.
10. **Documents and register:**
    - the interpretation of agreement as acceptance;
    - the end of conversation revisions;
    - D1;
    - the K-2 labels.

**Validation:**
- unit and service tests for the three scenarios plus conditional, repeated, stale, superseded and Not now;
- a drift property test: repeated accept loops can never exceed the bands or limits against the anchor;
- PostgreSQL end to end for both bases (evidence and judgement) → accept → current → preview → Apply, with provenance;
- restart reconstruction of the figures;
- owner-filter tests;
- browser tests: the card, and the four-perspective reference at 390, 768 and 1280 px across the Your View states;
- an S6C replay;
- deliberate breakages, including:
  - acceptance moving the anchor;
  - a conditional value becoming current;
  - a card with no change;
  - acceptance writing Your View;
  - a wrong source on apply;
  - an owner filter removed.

## 10. Effort (forward estimates)

| Part | Hours |
|---|---|
| Implementation (steps 1–10) | 11–15 |
| Testing (unit, service, PostgreSQL, browser, breakages, regression) | 7–9 |
| Owner acceptance: offline review and screenshots | 1–1.5 |
| Owner acceptance: optional short live rehearsal (separately authorised) | ~0.5 h owner time, about US$0.20–0.40 |
| **Total** | **about 20–26 h**, then integrated CI on authorisation (~75 min) |

## 11. Retained from S6C

- The card title, buttons, layout, CSS fix and "Not now" behaviour.
- Single-card minting and the stale logic.
- The PostgreSQL pathway harness and screenshots harness.
- The S6V source check (already accepts revision or judgement).
- The tests, adapted.

**Replaced:** the A/B split wording and `assessment_numbers`.

## 12. Risks, limitations and decisions needed

1. **Decision:** stop conversation revision offers (recommended), or Option C.
2. **Decision:** read existing agreement rounds as acceptances (recommended), or add a new round kind (migration).
3. **Decision:** keep "latest unaccepted reassessment" as an explicit K-2 Your View source, or limit applications to the current accepted assessment.
4. **Decision:** the four-column phone layout.
5. **Risk:** Lucy's baseline is the research's sealed baseline, while Your View, the model and the market are live. The reference must say so, as it partly does today.
6. **Risk:** evidence-based corrections no longer produce a formal research revision from conversation. Their provenance sits in sealed judgement rounds instead. Research-level revisions remain possible.
7. **Limitation:** a new research run starts a new anchor and the accepted layer does not carry (as today).
8. **Blocker (none for design):** confirm the Mac app's database login user for §8 with a read-only check.
