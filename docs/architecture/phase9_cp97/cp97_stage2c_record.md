# CP9.7 Stage 2c: Lucy Your View integration (CP9.7-B)

*13 Dec 2026. Local implementation and targeted offline validation. Authorised by P9-CP97-2C-AUTH; implemented as P9-CP97-2C-IMPL; closure refinements P9-CP97-2C-REFINE; decisions P9-CP97-2C-D1, -D2 and -D3; **formally accepted by the owner as P9-CP97-2C-ACCEPT** within its implementation boundary (section 11). The production application path remains disabled until Stage 2c+ is implemented, validated and accepted.*

Authorities:
- Stage 1 design D.1–D.5 and I.1;
- addendum B.1–B.7 and C.1;
- K-1 to K-5;
- T-1, T-2, T-3 and T-5;
- P9-D8, P9-D9 and P9-CP94C-PLAN-ACCEPT D-C5;
- the owner's Stage 2c instruction §§1–35.

## 1. What changed

| Item | Where | What it does |
|---|---|---|
| Proposal core | `app/lucy_proposal.py` (new) | Pure (no I/O). It covers: source resolution rules, State A/B compatibility, replacement, the deterministic preview, the T-3 flag, the preview hash and the confirmation binding. It reads and writes nothing. |
| Desk | `app/lucy_proposal_desk.py` (new) | Builds the card from stored records. It keeps the current proposal per owner and match (T-2) and runs the apply sequence. |
| Transactional apply | `backend/services/your_view_apply.py` (new) | One read-write transaction. It takes the row lock, checks the version and state identity, re-checks source and baseline after the lock, rebuilds the preview, writes with the existing `write_in`, then calls the approval recorder in the same transaction. Without a recorder it refuses before any transaction (`ApplyUnavailable`). |
| Confirmation | `lucy/confirm.py` | New action `your_view`, carrying a proposal binding (`x`). Other actions' tokens keep their exact canonical form. The Stage 3 `confirm_card` path refuses `your_view` tokens. |
| Placement note | — | The proposal core and desk live in `app/`, not `lucy/`. The existing CP9.6 guard forbids the Lucy package from importing any Your View writer, and the desk needs the transactional writer. The guard test is unchanged. The Lucy package holds only the read-only tool definition and its collector. |
| Lucy tool | `lucy/view_proposal.py` (new), `lucy/registry.py`, `lucy/engine.py`, `lucy/worker.py`, `lucy/service.py` | `propose_your_view` is read-only. It is offered only with a match in context, research, numbers permitted and the desk configured. The model names `source` (`research` / `original` / `discussed`), optional `areas` and an optional `side`; **never numbers**. The web process builds the card after the reply is saved. This uses the same pattern as R4 scenarios on both the in-process and the LiveKit worker paths. |
| Live baseline | `app/lucy_your_view.py` (new) | Resolves the fixture's **live** Match Lab context exactly as the Match Lab does (`lab_context.resolve(..., "research")`, `lab.model_context`, `lab.baseline_rounded`). It also gives the State A parameter hash of the payload that produced the estimate, and the market comparisons "as of" the latest odds (`odds.value.compare`). Frozen contexts are never used. |
| Card | `app/lucy_your_view_ui.py` (new), `app/lucy_ui.py`, `assets/style.css` | Sections in order: what Lucy proposes changing (tick boxes); what stays as it is (with the overlap warning); the effect (goals, Match Result probabilities, fair odds); more detail (BTTS, O/U 2.5, the market comparison and the State B note); acknowledgements; then Apply or Not now. Two callbacks: one rebuilds the preview on any tick change, one applies or dismisses. |
| App wiring | `app/app.py` | Attaches a desk **without a recorder**: proposals and previews work, applying does not. |
| Session | `lucy/sessions.py` | Adds `your_view_cards` (in memory, like the Stage 3 cards). |

No change was made to:
- research, revisions, judgement threads or sealed records;
- the Goal Model, market fit, Model Signal or Power and Tempo;
- selections, portfolios, editions or submissions;
- budget or usage;
- migrations or grants;
- Stage 2a prompts, hashes or the reassessment harness.

## 2. Source eligibility (K-2)

| Source (`source`) | Resolves to | Eligible when | Refused when |
|---|---|---|---|
| `research` | The latest **approved** revision, else the original | The run is sealed and verified (`ResearchService.verify` finds no problems), actionable, and in State A or B | Unverified, not actionable, State C. Pending and declined revisions are never chosen. |
| `original` | The original sealed proposal, named explicitly | As above. A newer approved revision requires the **superseded-original acknowledgement** (bound and shown as a banner). The original is never silently replaced by the revision. | As above |
| `discussed` | The active thread's current snapshot `values` | The thread verifies and is `active` on the current anchor. The current snapshot is the one Lucy's **latest assessment** produced, with no owner argument waiting and no reassessment running. The snapshot is not conditional and nothing in it is pending reassessment. | `anchor_superseded`, `out_of_date`, waiting, running, not endorsed by Lucy, conditional, pending, no discussion |

The source identity (kind, origin, run, revision seq, thread, record, revision or snapshot hash) and the current discussion snapshot hash are bound in the approval. Every value comes from the stored records. The model only names the source.

## 3. Compatibility (K-3, K-4; no rebasing)

- **State A:**
  - the sealed run must carry the recorded Goal Model identity (version and parameter hash, CP9.5-A);
  - its stamp must equal the live stamp exactly (fixture, rounded goals and matchup marker);
  - its parameter hash must equal the hash in the payload that produced the live estimate.

  Otherwise it is refused as `unverified_legacy`, `baseline_changed` or `parameters_changed`. Numerically equal goals never establish compatibility.
- **State B:** the sealed fit stamp (`mi<fit version>:<input id>|…`, the fit-input identity) must equal the live fit stamp. A change to reference odds or to a market outside the fit leaves the stamp, and so compatibility, unchanged. Otherwise it is refused as `market_moved`, in football language. The research stays readable and discussable, Match Lab manual entry is offered, and fresh research is optional and never started.
- **State C, or no live baseline:** refused (`words_only` / `no_live_baseline`).
- **Context:** only the live research context is ever read or written. Frozen editions and historical rounds have no path here.
- **Saved view:** `preserved` and `incompatible` views are refused, and the owner is sent to the Match Lab to revise or reset.

## 4. Replacement and preview

- **Replacement.** For each ticked (area, team) slot, the source value **replaces** the saved value; it is never added. Unticked slots and Section D are kept exactly, including off-grid values such as 0.12.
- **Zero values.** A source value of 0.00 is offered only for an area the owner named. An absent adjustment never clears a saved one.
- **Only genuine changes are offered (P9-CP97-2C-REFINE 1.3).** A row whose source value equals the saved value is not offered. The comparison uses the authoritative `Decimal` values, never their display. Examples: 0.00 → 0.00 and +0.10 → +0.10 are omitted; +0.10 → 0.00 and −0.05 → −0.15 are offered. A non-zero value that stays unchanged is still disclosed under "Stays as it is". Every source value is still checked against the grid and the limits first. When nothing genuinely changes, the existing no-op handling applies: no rows, no Apply button and no approval is minted.
- **No silent fixing.** Replaced values must be on the 0.05 grid and within the category limits. The resulting final goals must be within 0–10. The saved view's own validation (`clean_state`) applies. Anything outside these is refused, never clipped.
- **Preview.** It shows goals, the Match Result, BTTS and O/U 2.5 probabilities, and fair odds before and after. It uses the Match Lab's `breakdown` arithmetic, `analytics.scenario_probabilities` and `analytics.fair_odds`. A test pins the "after" figures to `lab.breakdown` and `lab.adjusted_probabilities` for the resulting state, so there is no second engine.
- **Preview hash (T-1).** It binds the stamp, the parameter hash, the resulting saved state, its goals, its probabilities and its fair odds. Market comparisons are shown "as of" the latest prices and are not bound. If a positive estimated EV turns negative (or the reverse) between preview and apply, the receipt says so.
- **T-3.** Per team, the absolute net of the five Section B and C values of the **resulting** view must be strictly above 1.00 to trigger (exactly 1.00 does not). Section D is excluded. The acknowledgement is bound in the approval and overrides nothing.

**Worked example** (tested on PostgreSQL):

| | Value |
|---|---|
| Saved Fitness & Scheduling (home) | −0.05 |
| Proposed | −0.15 |
| Net change | −0.10 |
| Saved after Apply | **−0.15** |
| Tactics (away), off-grid | 0.12, kept exactly |
| Section D (home) | 0.03, kept exactly |

## 5. Approval, invalidation and concurrency

**Approval token** (`your_view`, existing HMAC and 600 s expiry). It binds:
- the owner, the fixture and the live stamp;
- the parameter hash;
- the version and state identity;
- the source identity and hash;
- the discussion snapshot;
- the ticked slots and their values;
- the acknowledgements;
- the preview hash;
- a nonce.

The browser returns only the card's position; the server holds the token and rebuilds everything else.

**Genuine invalidation (T-2).** `ProposalBook` keeps the one proposal that may still be applied, per owner and match.
- A changed selection, a changed acknowledgement or a new proposal issues a new approval and supersedes the old one.
- Applying, or a stale refusal, retires it.
- A changed source, discussion, baseline or saved view is refused at apply by the bound identities.
- Unrelated conversation and other matches' proposals leave a valid proposal alone.
- There is no newest-reply rule.

**Apply order** (after the token, expiry and current-proposal checks, and a live baseline re-resolved from current data):
1. `require_active`;
2. live context only;
3. `FOR UPDATE` on the saved row;
4. refuse a preserved or incompatible view;
5. the version and state identity must match;
6. re-check the source and discussion identity and the baseline compatibility, after the lock;
7. rebuild the preview and compare its hash and slots;
8. the existing `write_in(expected_version)`, then a check that the row was written by **this** transaction (`xmin` = the current transaction id);
9. `recorder.record` in the same transaction;
10. commit.

**Measured on PostgreSQL** (disposable local cluster, real rows and locks):
- **Concurrent applies of one approval (4 threads):** exactly one write. The others received the earlier receipt (test recorder) or were refused as superseded.
- **Manual Match Lab save during an apply:** serialised by the row lock. The apply won and the manual save got the existing `VersionConflict`; nothing was overwritten silently.
- **Concurrent first saves, no row yet:** the row lock holds nothing. `ON CONFLICT DO NOTHING` made exactly one win; the other lost with a version conflict.
- **A first save with the same numbers that commits after the lock found no row:** under READ COMMITTED, `write_in` sees that row and writes nothing. Before the fix, the apply then reported and recorded an application it had not made: the intermittent failure found in affected-suite run 2. The step-8 `xmin` check now refuses it, and the desk returns the earlier application's receipt (B.3). A deterministic test covers this; disabling the check makes it fail; 30 of 30 repetitions of the concurrency tests passed.
- **Source, baseline or saved-view change between preview and apply:** refused, and nothing was written.
- **Approval-record insert failure:** the Your View write rolled back.
- **Duplicate or interrupted request:** the receipt lookup runs first (B.2 step 1) and returns the original receipt by nonce, with no second write. This is exercised with the test recorder only (section 6).
- **Tampered, foreign-owner or expired approval:** refused, and nothing was written.

## 6. Stage 2c+ boundary and obligations

**Production has no approval recorder**, so `apply` refuses before any transaction and the card says applying is not switched on yet. Proposals and previews are available. No in-memory receipt, log or token stands in for the durable record. The recorder in tests is a test double that lives in the test files.

**Stage 2c+ must deliver:**
1. **`app_0016`** and `match_research.your_view_applications` (B.1, T-5): insert-only, owner RLS, unique nonce, canonical record hash, retention with the run, and erasure coverage.
2. **A recorder** implementing `ApprovalRecorder.receipt` / `.record`, with the insert in the **same transaction** as the Your View write.
3. **Durable idempotency and receipts.** The receipt is looked up by nonce before expiry, is never inferred from equal values, and is shown apart from the current view.
4. **Source re-check inside the apply transaction.** In Stage 2c the research and judgement records are re-read through the research repository's own read transaction, after the Your View row lock and before the write; they are not in the same transaction. Because the approval table lives in `match_research` on the same database, Stage 2c+ should move those reads into the apply transaction and take `FOR SHARE` on the run row, as B.2 step 5 intends.
5. **Cross-process supersession (decision D-1, section 9).** Only then can the recorder be configured and the application path enabled.

## 7. User experience

- The card leads with what changes, what stays, the effect, then the decision, and says plainly **"Nothing is saved until you apply it."**
- Ticking or unticking a row rebuilds the preview on the server; it is never approval. Numbers are edited only in the Match Lab, not on the card.
- Ordinary numbers and descriptions use the standard foreground colour, with proposed values in bold. Teal is kept for checkboxes, links and interaction indicators. Green and red appear only for estimated EV in the market comparison, and amber only for acknowledgements. A change in estimated goals is never coloured as good or bad.
- Adjustment changes read "change −0.15 goals", matching Diski 9's estimated-goals terminology. The receipt says "Your View is updated. Open the Match Lab to see it." with the Open in Match Lab link; versions are kept internally only (P9-CP97-2C-REFINE 1.1, 1.2).
- No hashes, codes, database terms or token details are shown. Refusals are explained in football terms.

## 8. Validation (actual)

| Suite | Result |
|---|---|
| `tests/test_cp97_stage2c.py` (offline: core, sources, compatibility, T-1/T-3, token, tool, collector, service wiring, card) | **26 passed** |
| `tests/backend/test_backend_cp97_your_view_apply.py` (PostgreSQL: replacement, refusals, approval integrity, concurrency) | **22 passed** (21, plus the post-lock identical-first-save case added in section 5) |
| `tests/backend/test_backend_cp97_your_view_browser.py` (390, 768 and 1280 px: real journey with untick and Apply on PostgreSQL, plus card gallery) | **2 passed**; no page errors, no horizontal overflow, cards and tables fit |
| Affected suites: 34 files (all CP9.6 Lucy, research, judgement, worker, finance and Stage 3 suites; Stage 2a and 2b; Match Lab; Your View and Lucy owner-tools backends; the three Stage 2c files) | **637 passed, 1 skipped** (`livekit-api` not installed here), in 356 s |
| Concurrency tests repeated | 30 of 30 runs passed |
| `ruff check`, `ruff format --check`, `git diff --check` | Clean |

**Failures found and fixed during validation.** Affected run 1 gave 732 passed, 2 failed, 1 skipped; it used a slightly different file set, so the counts are not comparable.
1. `test_cp96e_research.py::test_no_your_view_selection_or_portfolio_writes`: a genuine boundary violation. The desk, then in `lucy/`, imported the Your View writer. Fix: the proposal core and desk moved to `app/`, and the tool became `lucy/view_proposal.py`. The guard test is unchanged.
2. `test_concurrent_applies_of_one_approval_write_once` returned "stale/conflict" for a duplicate that lost the first-insert race. Fix: on refusal the desk looks up the receipt by nonce (B.3).

Run 2 (a separate set of 636 tests) then hit the same test intermittently, with two "first" applications reported. This was a genuine defect: an apply that wrote nothing reported itself as applied (section 5). Fix: the `xmin` check, a deterministic test and a mutation check.

No existing test expectation was changed.

Not run:
- integrated CI;
- the full offline suite;
- paid or live model behaviour.

The tool guidance has been checked offline only; no real model has used it.

## 9. Limitations and owner decisions

- **D-1: cross-process supersession.**
  - `ProposalBook` lives in the web process, like the Lucy sessions, but production runs two gunicorn workers.
  - Without a shared record, a superseded approval could be presented to another worker.
  - Proposal: make the "current proposal per owner and match" pointer durable in Stage 2c+ (one small table, or a pending state in the `app_0016` design), with an estimated +1–2 h.
  - The application path stays disabled until then.
  - **Approved, +1–2 h in Stage 2c+ (P9-CP97-2C-D1, section 11).**
- **D-2: conditional discussed views.** A discussed view with any conditional adjustment is refused as a whole; I did not apply only its unconditional part. **Approved (P9-CP97-2C-D2, section 11).**
- **D-3: Match Lab refresh.** After an apply, opening the Match Lab loads the saved view from the server (the existing load path, version included). A Match Lab tab that was already open keeps its older version, so its next save meets the existing version-conflict message and reload (ML-01). The browser journey here runs as a guest demo, so the in-page Match Lab reload was not exercised; the database state was checked directly. **Approved; authenticated browser validation moves to the Stage 2d Workstream A regression (P9-CP97-2C-D3, section 11).**
- **Market comparisons** show Match Result, BTTS and O/U 2.5 wherever prices exist. They are as of the latest odds and are not saved.

## 10. Effort and estimates

**Stage 2c actual:** about 10 h, within the 10–16 h allocation.

**Correction to the earlier figure.** The CP9.7 remaining figure I reported at Stage 2b closure (27–47 h) was a 2 h arithmetic slip. Summing the accepted allocations for 2c, 2c+, 2d, 3a, 3b and 4 gives **29–49 h**, so the Phase 9 total was **91–147 h**.

| Remaining after Stage 2c | Hours |
|---|---|
| 2c+ | 3–4 (+1–2 if D-1 is approved) |
| 2d | 1–3 |
| 3a | 6–10 |
| 3b | 4–7 |
| 4 | 5–9 |
| **CP9.7 total** | **19–33** (20–35 with D-1) |
| **Phase 9 total** | **81–131** |

## 11. Closure: refinements, decisions and acceptance (13 Dec 2026)

### 11.1 Interface refinements (P9-CP97-2C-REFINE)

Presentation and offer rules only. Calculations, data contracts, source eligibility, replacement semantics and numerical safeguards are unchanged.

| # | Refinement | Implementation |
|---|---|---|
| 1.1 | "xG" becomes "goals" in the change labels | `lucy_your_view_ui._rows`: "change −0.15 goals" |
| 1.2 | No version information on the receipt | `lucy_your_view_ui._result` no longer shows "Saved as Your View version N (was M)". The confirmation and the Open in Match Lab link stay. `version_before` and `version_after` stay in the receipt for concurrency, provenance, diagnostics and the Stage 2c+ approval record |
| 1.3 | Unchanged rows are not offered | `lucy_proposal.build` drops rows whose `Decimal` change is zero, after all source values have passed the grid and limit checks. Unchanged non-zero values are disclosed under "Stays as it is". All-unchanged proposals use the existing no-op path (no rows section, no Apply, no approval) |
| 1.4 | Adjustment colours | **Cause:** Dash 4's own checklist style colours a whole option `var(--Dash-Fill-Interactive-Strong)` (teal) on `:hover` and `:focus-within`. After a click the checkbox keeps focus, so the row stayed teal. **Fix:** rules scoped to `.lucy-cc-yv` keep the standard foreground, add a neutral hover tint and a visible `:focus-visible` ring on the checkbox. No global CSS changed. A mutation that removes the override reproduces the teal (rgb(45, 212, 191)) in the browser test |

### 11.2 Decisions

- **D-1, approved (P9-CP97-2C-D1).** Stage 2c+ adds durable, shared proposal state (+1–2 h). It must use the existing PostgreSQL infrastructure: no Redis or other new service. It is separate from the insert-only durable application record. Required behaviour:
  - all web workers agree on the one proposal currently eligible for approval;
  - a superseded proposal cannot stay valid in another worker;
  - changing the selected rows or the acknowledgements invalidates the earlier approval;
  - cancelling invalidates the approval;
  - a worker restart never resurrects a superseded approval;
  - concurrent proposal creation behaves deterministically;
  - invalidation and application cannot race so that an obsolete approval succeeds (the apply transaction checks the current pointer under lock);
  - owner and fixture isolation are preserved;
  - unrelated replies do not invalidate a valid proposal;
  - successful historical receipts remain retrievable through the authenticated replay path.

  The accepted proposal identity (nonce), 600 s expiry and confirmation contracts are reused. Stage 2c+ records the lifecycle, expiry, cleanup, retention and concurrency behaviour. **Not implemented in Stage 2c.**
- **D-2, approved (P9-CP97-2C-D2).**
  - A collaborative assessment containing any unresolved conditional adjustment is ineligible as a whole. Conditional elements are never removed silently.
  - Lucy may still discuss conditional scenarios, explain them, calculate hypothetical probabilities, reconsider, and help resolve them into an eligible unconditional assessment.
  - The owner may choose another eligible source instead. All eligibility and integrity safeguards are unchanged.
- **D-3, approved (P9-CP97-2C-D3).**
  - The existing reload and optimistic version-conflict approach stands. After an authorised apply, the Match Lab shows the authoritative Your View when it is next opened or refreshed.
  - An already-open tab never silently overwrites it: a stale save follows the existing version-conflict and reload path.
  - There is no real-time cross-tab synchronisation, WebSocket or automatic merge.
  - **Outstanding:** authenticated browser validation of persistence and stale-tab behaviour is mandatory in the Stage 2d Workstream A regression. The guest demo here does not establish it.

### 11.3 Mandatory Stage 2c+ transaction requirements (not implemented in Stage 2c)

These carry forward Stage 1, K-1, T-1, T-2 and T-5, plus the Stage 2c findings.

1. The operational apply must be transactionally consistent across:
   - the authoritative current proposal identity (D-1);
   - source eligibility and integrity;
   - baseline compatibility;
   - the current Your View version and state;
   - the deterministic preview;
   - the required acknowledgements;
   - the Your View write;
   - the durable approval record.
2. Move the research and judgement eligibility re-check **inside** the apply transaction. Verify that the locking (for example `FOR SHARE` on the run, revision and thread rows), isolation and concurrency mechanisms actually protect every dependency. A read inside the transaction is not enough if a concurrent change could still invalidate it before commit.
3. The Your View write and the durable approval record commit together or roll back together.
4. Preserve the first-save correction (section 5, the `xmin` check).
5. A duplicate approval returns the authoritative original receipt by nonce. Success is never inferred from matching current values.
6. The production application path stays disabled until Stage 2c+ is implemented, validated and accepted.

### 11.4 Targeted validation of the refinements (actual)

| Suite | Result |
|---|---|
| `tests/test_cp97_stage2c.py`: 5 new tests covering "goals" wording, no versions on the receipt, unchanged rows omitted, a genuine zero replacement kept, unchanged values disclosed, all-unchanged as no-op, selection and preview binding, a no-op card with no rows or Apply, and scoped CSS | **31 passed** |
| `tests/backend/test_backend_cp97_your_view_apply.py` (PostgreSQL) | **22 passed**. One expectation was updated because of refinement 1.3: a named area no longer offers 0.00 → 0.00 |
| `tests/backend/test_backend_cp97_your_view_browser.py` at 390, 768 and 1280 px. New assertions: no "xG"; no unchanged row; a focused row and a hovered row keep the foreground colour; proposed values are bold; keyboard focus ring visible; receipt without versions | **2 passed**. CSS mutation reproduces the teal and fails the test |
| Lucy research guard, Lucy UI, Stage 3, Stage 2b | 83 passed |
| `ruff check`, `ruff format --check`, `git diff --check` | Clean |

The 637-test affected regression was not rerun. The change is confined to the Stage 2c proposal module and card, and the suites that depend on them were rerun above. No integrated CI was run (CI strategy unchanged: targeted validation per stage; consolidated Workstream A regression at Stage 2d; Workstream B at Stage 3b; one full integrated CI at Stage 4 with owner authorisation).

### 11.5 Formal acceptance (P9-CP97-2C-ACCEPT)

**Accepted:**
- read-only proposal generation;
- eligible source resolution;
- selected-slot replacement;
- the deterministic preview;
- owner selection and acknowledgement;
- the controlled offline application path;
- the implemented concurrency safeguards;
- the accepted interface refinements.

**Not established:**
- production-ready persistent application;
- multi-worker durable proposal invalidation;
- durable approval record persistence;
- final transactional approval integrity;
- authenticated browser acceptance of Match Lab refresh;
- live Lucy conversational behaviour.

The last item joins the previously outstanding live acceptance requirements (live calibration of the CP9.6 and Stage 2a behaviour), which remain open under their own stages.

### 11.6 Effort and reconciliation

**Closure refinements:** about 1.5 h. **Stage 2c total:** about 12 h of the 10–16 h allocation.

The remaining allocations are unchanged, with nothing silently reduced:

| Stage | Hours |
|---|---|
| 2c+ | 3–4, +1–2 for D-1, so **4–6** |
| 2d | 1–3 |
| 3a | 6–10 |
| 3b | 4–7 |
| 4 | 5–9 |
| **CP9.7 total** | **20–35** |
| CP9.8 | 22–36 |
| CP9.9 | 22–34 |
| CP9.10 | 18–28 |
| **Phase 9 total** | **82–133** |
