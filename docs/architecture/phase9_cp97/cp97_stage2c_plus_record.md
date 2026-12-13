# CP9.7 Stage 2c+: durable approval records, shared proposal state and transactional integrity

*13 Dec 2026. Local implementation and targeted validation. Authorised by P9-CP97-2CPLUS-AUTH; implemented as P9-CP97-2CPLUS-IMPL; **formally accepted and closed by the owner (P9-CP97-2CPLUS-ACCEPT, §12)**. Production application remains disabled. Stage 2d and live behavioural acceptance are not complete.*

**Authorities:**
- Stage 1 design and addendum: B.1–B.7, K-1 to K-12, T-1 to T-7.
- Stage 2c record §§6 and 11.
- Decisions P9-CP97-2C-D1, -D2 and -D3.
- The owner's Stage 2c+ instruction §§1–29, plus the migration-execution authorisation (this session) for the disposable cluster only.

## 1. What changed

| Area | Files | Summary |
|---|---|---|
| Migration (source only) | `migrations_app/versions/app_0016_your_view_applications.py` | The `your_view_applications` table (B.1) and the `your_view_proposals` table (D-1). Also: the canonical-hash function, guard triggers, RLS policies and grants, a redefined `purge_expired`, and a downgrade that refuses while records exist. |
| Recorder and shared book | `backend/repositories/your_view_approvals.py` (new) | `PostgresApprovalRecorder`, `SharedProposalBook`, the canonical record and its hash, and the run-row lock `lock_run`. |
| In-transaction reads | `backend/repositories/ambient.py` (new); `match_research.py` and `judgement.py` (`_tx`) | `ambient.using(conn)` makes the research and judgement repositories read through the application's own transaction. It refuses another owner, another database, or a role-switching repository. |
| Transactional apply | `backend/services/your_view_apply.py` | One transaction: pointer lock, Your View lock, run lock, re-check, preview, `write_in`, `xmin` check, record insert, proposal consumption. |
| Desk | `app/lucy_proposal_desk.py` | Shared-book verdicts, in-transaction source re-check, authenticated replay with correspondence checks, a concise `repeated` outcome, and fail-closed availability. |
| Production wiring | `app/lucy_your_view.py` | Applying is enabled only by the explicit `DISKI9_LUCY_YOUR_VIEW_APPLY=1` **and** the presence of the `app_0016` schema. It is off by default, and the flag is not set anywhere. |
| Card | `app/lucy_your_view_ui.py` | The `repeated` outcome links to the Match Lab. No version numbers are shown. |

Unchanged:
- The Stage 2c proposal interface, analytics, eligibility rules and presentation.
- The Lucy tool registry, which has no write tool.
- The Goal Model, market fit, Model Signal, Power and Tempo, and Stage 2a/2b.
- Selections, portfolios, editions and submissions.
- Budget, reservation and settlement.

## 2. Durable approval record (K-1, B.1)

`match_research.your_view_applications` follows B.1. The columns are:
- `user_id` and `fixture_id`, with `context_kind` always `live`;
- the source: `source_kind` (research, revision or judgement), `run_id` (a foreign key without cascade), `revision_seq`, `thread_id` (a foreign key) and `source_hash`;
- the acknowledgements: `superseded_original_acknowledged` and `exceptional_acknowledged`;
- `slots` (below), plus `version_before` and `version_after`, with `version_after > version_before`;
- the baseline: `baseline_state`, `baseline_stamp` and `baseline_params` (the State A parameter hash);
- `preview_hash`, the `nonce` (UNIQUE, 32 hex characters) and `outcome` (always `applied`);
- `created_at` (database clock) and `record_hash`.

`slots` holds three things:
- `selected`: a list of `{category, side, before, after}`;
- `section_d`: the preserved manual home and away values;
- `section_d_unchanged: true`.

The record holds numbers and identifiers only: no conversation, notes or research content. It establishes what was authorised and written, independently of later edits.

**Integrity, enforced by PostgreSQL:**
- `BEFORE INSERT` sets `created_at` from the database clock.
- It requires the transaction's trusted owner (`match_research.user_id`).
- It checks that the run is that owner's and is sealed.
- It checks the source identity: the run's `record_hash`, an *approved* revision's `revision_hash`, or a thread of that run.
- It recomputes `record_hash` with `your_view_application_canonical()`. The application computes the same canonical text.
- UPDATE is refused. DELETE is refused unless the run is past retention. TRUNCATE is refused. These apply even to the schema owner.

**Isolation:**
- RLS `user_id = match_research.current_user_id()`.
- `diski9_app` has SELECT and INSERT only.
- Browser roles and `diski9_research` have nothing.
- No other privilege changes.

## 3. Shared proposal state (D-1, T-2)

`match_research.your_view_proposals` holds one row per owner, match and `live` context. The row carries the current `nonce`, a `generation`, a `status` (open, cancelled or consumed) and `expires_at`.

**Lifecycle:**
- **Issue** (a new proposal, or a changed selection or acknowledgement): an upsert replaces the nonce, raises the generation and opens the row. The database sets `expires_at = now() + 600 s`. Concurrent issues serialise on the row, so the last commit is current.
- **Cancel:** set `cancelled` only while the row is open with that nonce.
- **Apply:** `check` locks the row `FOR UPDATE` and requires the same nonce, `open` status and an expiry still in the future. `consume` sets `consumed` in the same transaction as the write.
- **Guards:** a nonce's expiry cannot be extended. A cancelled or consumed nonce cannot reopen. A new nonce must raise the generation. Owner and match are fixed.
- **Restart:** the state is in the database, so nothing can be resurrected.
- **Cleanup:** `purge_expired` (the existing maintenance purge; no new service) deletes pointers that expired more than a day ago. A deleted pointer means "no current proposal", so cleanup can never restore eligibility.
- **Separation:** this is mutable, short-lived state. It is distinct from the immutable application history in §2, and successful receipts never depend on it.

Unrelated replies and proposals for other matches do not touch the row. The explicit-original-research exception is unchanged, and there is no "newest reply" rule.

## 4. Transaction boundaries and locking (B.2, as implemented)

`your_view_apply.apply` runs in one READ COMMITTED transaction. The steps, in lock order:
1. Set the trusted identity, then `require_active` (user row `FOR SHARE`).
2. Proposal pointer `FOR UPDATE` and its verdict (D-1).
3. Your View row `FOR UPDATE`. Then check preserved or incompatible, the version and the state hash.
4. **Run row `FOR NO KEY UPDATE`** (`lock_run`). Then the source re-check *through this transaction* (`ambient.using`): the verified run, its revisions, the discussion thread and snapshot, and the baseline compatibility.
5. Rebuild the preview from the locked state, and compare its hash and slots.
6. `write_in` (the existing writer), then the `xmin` check (the Stage 2c first-save correction).
7. Insert the record, consume the proposal, commit.

**Deviation from the B.2 wording, and why.** B.2 proposed `FOR SHARE` on the run row. Investigation showed this would not protect anything:
- The database's revision guard (`revisions_guard`) also takes `FOR SHARE`, and two `FOR SHARE` locks do not conflict.
- `FOR NO KEY UPDATE` conflicts with every source writer: revision insert and decision (`FOR SHARE` in the guard), discussion threads and rounds (`FOR NO KEY UPDATE` in their guards), and run updates.
- `diski9_app` already holds the `UPDATE (revealed_at)` column privilege that this lock needs, so no privilege change was required.

A mutation test pins the choice: with `FOR SHARE`, a revision decision written with plain SQL as the web role does not wait, and the test fails.

**Ordering guarantee:**
- A source writer that committed before the application's run lock is seen by the re-check, which then refuses as stale.
- A writer that arrives afterwards waits for the application and is ordered after it.
- Both orders are tested (§8).

## 5. Baseline consistency across stores (T-1, K-3, K-4)

The live baseline (the State A stamp and parameter hash, or the State B fit identity) comes from the football data store. That store is outside this PostgreSQL transaction, and no lock here protects it.

The accepted mechanism is the immutable identity:
- The desk re-resolves the live stamp before the transaction and refuses if it differs from the approval.
- The re-check compares the research's recorded identity with that stamp.
- The write stores the stamp as the Your View `model_context`, and the application record stores `baseline_stamp` and `baseline_params`.

If the data moves after validation, the saved view keeps the stamp it was computed against. The existing R3 rule then shows it as preserved, with no silent rebasing. A test covers this. Frozen editions and historical contexts are still refused (live context only).

## 6. Idempotency and receipt replay (B.3, §14)

**Replay comes first, before the expiry check.** It requires all of the following:
- the authenticated owner;
- a token whose HMAC and owner verify;
- the owner's own record by nonce (RLS plus an explicit owner filter);
- a record whose `fixture_id` and `preview_hash` equal this token's binding.

It returns the original record. It never infers success from the current values. The card says "These changes were already applied to Your View. Open the Match Lab to see your current view.", with no version numbers.

**Duplicates:**
- A concurrent duplicate waits on the pointer row, finds it consumed and returns the receipt.
- An early, non-locking verdict also tries replay first.

**Other outcomes:**
- **Expired and unused:** `expired`, nothing written.
- **Another owner's token:** `invalid`; existence is never disclosed.
- **Same values typed by the owner:** the version has changed, so the result is `stale`, not a receipt.
- **No-op proposals:** no token, no pointer, no record.

## 7. Retention and erasure (T-5)

- Applications belong to their run's 13-month unit. They do not extend it: `run_last_activity` is unchanged, and a test shows the run expires despite a fresh application.
- `purge_expired` deletes applications **before** runs (no cascades), plus stale pointers. Its result gains `applications` and `proposals` counts.
- Deletion within retention is refused.
- Applications are part of the CP9.10 account-erasure unit. There is no indefinite history.
- Sealed research is not rewritten.

## 8. Validation (actual)

**Database safety.**
- Every PostgreSQL run went through a guard wrapper. It required the exact disposable URL and confirmed over a live connection that the database was `diski9_2c_test`, the port 5544, the data directory `/tmp/pg2c/data` and the socket `/tmp/pg2c`, and refused otherwise.
- The harness's own upgrade/downgrade test (`fresh_url`) creates and drops a temporary `diski9_upgrade_test` database on the same disposable cluster.
- Nothing else was touched.

| Suite | Result |
|---|---|
| `tests/backend/test_backend_cp97_stage2c_plus.py` (new; real runs, revisions, threads, recorder, shared book and run lock; separate engines as workers) | **33 passed** |
| Stage 2c PostgreSQL apply tests | **22 passed** (23 with the closure test, §12) |
| Stage 2c browser tests (390, 768 and 1280 px) | **2 passed** |
| Affected PostgreSQL suites: migrations, upgrade paths, match research, judgement, conversations, Your View, Lucy owner tools, research authorisation, research budget | **166 passed**; **223** in the combined run, 0 failed |
| Repetition: the Stage 2c+ and apply suites 10 times | 10 of 10 runs, 55 of 55 each |
| Offline: Stage 2c (34, including 3 new), Lucy core, UI and research guard, Stage 3, judgement, worker, finance, history | **158 passed** |
| `ruff check`, `ruff format --check`, `git diff --check` | Clean |

**Mutation checks** (each mutation was reverted afterwards):

| Mutation | Result |
|---|---|
| Remove the in-transaction proposal check | Fails the "apply waits for a cancellation" test |
| Weaken the run lock to `FOR SHARE` | Fails the database-revision-contract test |
| Remove the `xmin` first-save check | Fails the identical-first-save test |

**Material concurrency evidence and the ordering each test demonstrates.** "Paused" means the transaction is held at the run lock while waits are confirmed through `pg_locks`.

| Test | Ordering shown |
|---|---|
| Superseded in worker A, presented to A or B | Shared pointer: superseded everywhere; B's proposal applies through A |
| Restarted worker | A brand-new engine and desk: the old nonce is still superseded; the current one applies |
| Cancellation across workers | Cancelled in B, refused in A; reopening is refused by the database |
| Concurrent proposal generation (barrier) | Generation 2; exactly one current; the other refused |
| Invalidation during apply (paused) | The cancellation waits on the pointer row, then finds it consumed |
| Apply during cancellation (held pointer) | The apply waits, then refuses as cancelled; nothing written |
| Duplicate approval on two workers (barrier) | One `applied`, one `repeated`; one record; version 1 |
| Revision decision during apply (paused) | The decision waits; order is apply, then revision |
| Revision held first, apply queued behind | The re-check sees the approved revision; stale; nothing written |
| Revision via plain SQL as the web role (paused) | Waits on the application's run lock (the database contract itself) |
| Discussion thread insert during apply (paused) | Waits; order is apply, then thread |
| Baseline moves during apply | The applied stamp is recorded; the view is later preserved, not rebased |
| Stage 2c: concurrent first saves, identical-first-save `xmin`, manual edit during apply, 4-thread duplicate | Still pass |

**Deliberate changes to existing test expectations:**
1. `test_backend_migrations.py` and `test_backend_upgrade_paths.py`: the head is now `app_0016`.
2. `test_backend_match_research.py`: the table and RLS inventory includes the two new tables.
3. Stage 2c apply tests:
   - the test recorder returns the fixture and preview hash (needed by replay correspondence);
   - desks use the real `SharedProposalBook`, with an explicit no-op source lock because these tests use in-memory runs; the real lock is covered in the new suite;
   - a duplicate's outcome is now `repeated`;
   - a placeholder nonce now follows the nonce format;
   - direct `apply` calls pass `nonce`, `proposals` and `recheck(conn)`.
4. Stage 2c browser test: the shared book, plus the same no-op lock for the in-memory demo research.
5. Offline presentation test: a rendering-only "shared" book stub, so the Apply button shows. It is never used to apply.

**Found and fixed during validation:**
- **The downgrade drop order (a real migration defect).** The canonical-hash function depends on the table's row type, so it is now dropped first.
- **A test-adapter RLS gap.** The suite connects as the schema owner, which bypasses RLS, so `runs_for_fixture` returned other users' runs. The new insert guard caught it ("the source belongs to the owner"). The adapter now filters by owner; production reads are RLS-scoped.
- **Early refusals reported the wrong reason.** They said "superseded" for cancelled or expired proposals. The shared book now returns the exact verdict.

Not run:
- the 637-test Stage 2c regression;
- unrelated Stage 2a and 2b suites;
- the full offline suite;
- integrated CI;
- any live or paid call.

## 9. Migration and activation status

**Migration status.**
- The `app_0016` source exists.
- It was executed only on the disposable `/tmp/pg2c` cluster, through the test harness: upgrade, downgrade, and downgrade refused while records exist. This was authorised by the owner in this session.
- It has **not** been applied to the development database, Supabase, staging or production.

**Production application: disabled.** `app.py` builds the previews-only desk unless both of the following hold:
- `DISKI9_LUCY_YOUR_VIEW_APPLY=1` is set (it is set nowhere);
- the `app_0016` tables exist.

Activation prerequisites, all outstanding:
1. Owner acceptance of Stage 2c+.
2. Separately authorised migration execution on the target database.
3. Stage 2d authenticated browser validation: successful application, Match Lab reload, stale-tab conflict.
4. An owner-authorised flag change.

## 10. Limitations and items for owner attention

1. **Running-reassessment signal.** "A reassessment is running" is held in the process running it (`JudgementDesk._jobs`). Another worker cannot see an in-flight reassessment until its round is written. Rounds that are actually written are fully serialised by the run lock: a round committed first is seen, and one committed later is ordered after the application. **Proposed:** accept this as-is. Lucy's assessment of a committed snapshot is what the discussed source binds to.
2. **The B.2 lock wording is superseded** by `FOR NO KEY UPDATE` (§4). This needs acknowledgement in the acceptance.
3. **The D-1 table lives in `app_0016`**, not a separate migration. This follows the Stage 2c record's "pending state in the `app_0016` design" option. There is no scope expansion beyond `app_0016`.
4. **External baseline:** protected by immutable identity, not by locks (§5).
5. **Outstanding:**
   - Stage 2d: authenticated browser validation and the Workstream A regression;
   - live Lucy proposal-tool behaviour, collaborative flexibility, conviction and argument recognition;
   - the targeted original research run;
   - Workstream B and the final integrated CI.

## 11. Effort and estimates

**Stage 2c+ actual:** about 6 h, at the top of the 4–6 h allocation (including D-1).

| Remaining (unchanged allocations) | Hours |
|---|---|
| 2d | 1–3 |
| 3a | 6–10 |
| 3b | 4–7 |
| 4 | 5–9 |
| **CP9.7** | **16–29** |
| CP9.8 / CP9.9 / CP9.10 | 22–36 / 22–34 / 18–28 |
| **Phase 9** | **78–127** |

## 12. Owner decisions, closure confirmations and acceptance (P9-CP97-2CPLUS-ACCEPT)

*13 Dec 2026. Owner instruction "CP9.7 Stage 2c+ - Owner decisions, final confirmations and closure".*

**12.1 Stronger research run lock: approved.** The application takes `FOR NO KEY UPDATE` on the research run row instead of B.2's `FOR SHARE`. Reason for departing from the B.2 wording: the database's `revisions_guard` also takes `FOR SHARE`, and two share locks never block each other, so B.2's lock would not have stopped a revision being decided during an application. `FOR NO KEY UPDATE` conflicts with every revision writer (`FOR UPDATE`, and the guard's `FOR SHARE`) and every discussion writer (`FOR NO KEY UPDATE`). It needs no privilege change. The lock and its tests are retained: `test_a_revision_decision_waits_for_an_application_holding_the_run`, `test_the_run_lock_conflicts_with_the_database_revision_contract_itself` (catches a `FOR SHARE` mutation), `test_an_application_rechecks_after_a_revision_decision_that_held_the_run`, `test_a_discussion_write_waits_for_an_application_holding_the_run`.

**12.2 In-flight reassessment limitation: accepted.** The "reassessment running" signal (`JudgementDesk._jobs`) is visible only in the worker executing it. The owner approving an earlier proposal while a reassessment runs in another worker is an accepted limitation: the application saves exactly what was approved, and no later reassessment modifies it. No further table, distributed lock, background service or orchestration is added for it at this stage.

| Owner safeguard | Kind | Evidence |
|---|---|---|
| 1. A completed reassessment never overwrites a saved Your View | Deterministic | The only Your View writers are the Match Lab save (`lab_persist`), the adoption service and this application path (`write_in` callers); the judgement repository, worker and Lucy's tool registry have none, and Lucy has no Your View write tool. Test: `test_a_reassessment_never_changes_the_saved_view_and_needs_a_new_approval` (saved view unchanged after a new assessment). |
| 2. A materially changed assessment invalidates outstanding proposals | Deterministic | The approval binds the source identity (including the discussion snapshot hash) and the discussion hash; the in-transaction re-check refuses any difference (`stale_source`), nothing is written and the proposal is retired. Same test (stale, nothing saved, `is_current` false). |
| 3. A reconsidered position needs a new preview and approval | Deterministic | Same test: only a new proposal and its own approval save the newer values. |
| 4. Lucy distinguishes the saved view from the latest assessment | Deterministic data; conversational behaviour | The proposal card shows the saved value as *before* and the assessment as *after* (asserted in the same test); `my_your_view` is a separate read-only tool. Whether Lucy's wording keeps them apart is conversational and **requires live validation** (Stage 4). |
| 5. A known pending reassessment refuses proposing and applying | Deterministic where visible | `judgement_source` refuses `discussion_running` and `discussion_pending` (offline `test_discussed_view_must_be_current_unconditional_and_endorsed`); the re-check repeats it inside the transaction, so an earlier approval is refused while the worker's running signal is set (same PostgreSQL test). |
| 6. A persisted reassessment is ordered against applying | Deterministic | The discussion writers take the run row lock; `test_a_discussion_write_waits_for_an_application_holding_the_run` proves the wait, and a round committed first is read by the in-transaction re-check (safeguard 2). |

**CP9.10 follow-up (required).** Review the worker-local reassessment signal before any wider access to Lucy or an equivalent Jenkins capability: whether a shared in-flight marker is needed once more than one owner, worker pool or public user can reach collaborative assessments.

**12.3 External baseline compatibility: confirmed.** The live football baseline is outside the application database and is **not** transactionally locked.

| Case | Behaviour | Evidence |
|---|---|---|
| Baseline changes before final compatibility validation | Stale; nothing written | The desk re-resolves the live stamp and parameter hash before the transaction and compares them with the approval; `test_source_baseline_and_view_changes_after_preview_refuse` |
| Changes after final validation, before commit | Saved with the exact approved values and the validated stamp | The write uses the baseline captured at validation; the record stores `baseline_stamp`/`baseline_params`. `test_a_baseline_change_during_the_application_is_ordered_after_it` (stamp), `test_apply_writes_your_view_and_its_record_together_with_full_provenance` (exact values) |
| Changes after saving | Existing R3 preserved or incompatible behaviour | Same baseline-moving test (status preserved or incompatible); applying onto a preserved or incompatible view is refused (`test_preserved_and_incompatible_views_are_refused`) |
| No rebasing, translation or recalculation | Refused instead | `check_baseline` refuses any other starting point (`test_incompatible_baselines_are_refused`, offline `test_state_b_compatibility_follows_the_fit_identity_only`) |
| A new starting point | Needs an eligible source, a new preview and approval | The research's recorded identity must equal the live baseline; otherwise no proposal is offered |

The existing baseline-moving concurrency test adequately establishes the in-flight case; no further test was needed.

**12.4 Closure validation (targeted only).** Inspection found one narrow gap: no end-to-end test applied a collaborative-assessment proposal. Added `test_a_reassessment_never_changes_the_saved_view_and_needs_a_new_approval` (apply suite). Results on the disposable cluster, behind the same fail-closed guard: the new test passed; the apply and Stage 2c+ suites together **56 passed** (23 + 33). `ruff check`, `ruff format --check` and `git diff --check` clean. No full offline or PostgreSQL regression, integrated CI, live evaluation or paid call was run. No implementation change was needed.

**12.5 Acceptance.** CP9.7 Stage 2c+ is formally accepted and closed, covering: durable shared proposal state and insert-only approval records; transactional application, rollback and receipt replay; the stronger run lock; the accepted reassessment limitation and its CP9.10 follow-up; the external baseline guarantees above; and the disposable-only migration execution. Production applying remains disabled (§9). **Not complete:** Stage 2d authenticated browser validation and the Workstream A regression; live behavioural acceptance (Stage 2a behaviour and the Lucy proposal tool's conversation); the targeted research run; Workstream B; integrated CI.

**Effort.** Closure about 0.5 h. Remaining unchanged: CP9.7 16–29 h (2d 1–3, 3a 6–10, 3b 4–7, 4 5–9); Phase 9 78–127 h.

