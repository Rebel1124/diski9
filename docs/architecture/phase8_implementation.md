

### 15.88 CP6.2 formally accepted (owner, 1 Dec 2026)

Following independent GitHub review of `e549a993e7bd12262e94298a75d612b6c969ca44` and the updated screenshots, the owner accepted CP6.2. The celebration card's visual design is final: the single-milestone presentation (highest newly reached, authoritative championship recency on ties), consistent announcements, acknowledgement of every pending milestone through the unchanged signed token, the desktop and mobile layouts, and every previously approved presentation, placement and acknowledgement decision, with the reported 87 focused tests. No further visual or functional enhancement is requested.

### 15.89 CP6.3 final verification (1 Dec 2026; awaiting independent review and owner acceptance)

**Open Portfolio Build in a real browser (the CP6.2 limitation, resolved).** `test_celebration_never_interrupts_an_open_portfolio_build` extends the existing browser journey (same disposable database, accounts and sessions): after the first journey, an open development round is published through the real services, so Home becomes Portfolio Build. Two further synthetic accounts with genuinely pending celebrations:
- **`pbuild`:** Home in Portfolio Build shows no card; nine selections are made, Review & Submit opens, the entry is confirmed ("You're in! Your entry has been confirmed.") and the modal closed, with no card at any step; on the Leaderboard the pending card appears (so suppression acknowledged nothing); Dismiss; after reload, no card.
- **`pbuild2`:** a card shown on the Leaderboard is hidden on entering Portfolio Build, shown again on My Challenge, and still pending after a reload (hiding never acknowledges).

**Integrated CP6 coverage (CP6.0–CP6.2, no duplicate tests added).**

| Requirement | Evidence |
|---|---|
| Four types (points, badges, level, milestones) | `test_celebrations.py`, `test_backend_cp6_celebrations.py`, `test_cp6_celebration_ui.py`, browser journey |
| Consolidated card | UI tests; browser (all four types, three widths) |
| Signed token authenticity, participant and stream binding | unit and PostgreSQL (edited, foreign, cross-stream, unsigned tokens refused; §15.84) |
| Participant and stream isolation | PostgreSQL (streams, privacy); browser (account change) |
| Per-round badge acknowledgement (4C) | unit and PostgreSQL |
| Monotonic and concurrent acknowledgement | unit (merge); PostgreSQL (two devices, simultaneous first evaluation and acknowledgement) |
| Corrections, retractions, under review (including aggregates) | PostgreSQL (before and after acknowledgement, reopened round, unchanged republication) |
| Existing-account baseline, new-account behaviour | PostgreSQL; migration test |
| Badge eligibility independent of points and assignment | unit and PostgreSQL (§15.84) |
| Single milestone | UI tests; browser (one row, all acknowledged, no later card; §15.87) |
| Dismiss, close, Escape, View in My Challenge | browser (Dismiss, Escape, View); UI (close shares the acknowledgement callback) |
| Refresh before and after acknowledgement; other device | browser |
| Failed acknowledgement | integration (UI test, honest note, no false success) |
| Guests; account change | browser |
| Responsive placement, reduced motion, no overflow, navigation usable | browser at 390 / 768 / 1280 |
| Portfolio Build, review and confirmation suppression | browser (this section) |
| Migration, privileges, backup and restore | `test_backend_migrations.py`, `test_backend_upgrade_paths.py`, `test_backend_supabase_db.py`; privilege matrix and dump/restore (§15.84) |

**Limitations (all accepted MVP limitations; no unresolved defect).**
- Existing accounts: results published between release and an account's next visit are absorbed silently (CP6.0 decision 5).
- Hard account deletion awaits the D-36 workflow; the table cascades with the account.
- Rotating the application secret invalidates open cards' tokens; they reappear with a fresh token.
- Tokens do not expire; a replay acknowledges only what it presented.
- The PostgreSQL zero-point badge case is covered by the unit test (synthetic offers make every badge a recovery).
- The failed-acknowledgement path is verified at integration level, not in the browser.
- During an open challenge Home is Portfolio Build, so the card appears on the fallback pages (accepted decision 2).

**Pre-CI verification.** The full non-backend suite plus the CP6, migrations, upgrade paths, R2 migration, Supabase privileges, achievements and CP5 milestones suites: **1,985 passed**; both CP6 browser tests passed (journey and open Portfolio Build). Repository-wide `ruff check .` and `ruff format --check .` pass.

**Expected full-suite count.** CI 193 collected 2,966. CP6 adds 36 (`test_celebrations.py`) + 19 (`test_backend_cp6_celebrations.py`) + 31 (`test_cp6_celebration_ui.py`) + 2 (`test_backend_cp6_celebration_browser.py`) = 88; the CP6.1 migration-head and privilege changes edit existing tests. **Expected: 3,054**, matching local collection.

### 15.90 CP6.3 accepted; CP6 formally closed; CI 194 the accepted baseline; CP7 proposed (owner, 2 Dec 2026)

**Acceptance.** After independent review of `d62bece` (against `e549a99`), the new Portfolio Build browser test and the CI 194 execution logs, the owner accepted CP6.3 and **closed CP6 (Achievement Notifications and Celebrations) in its entirety** (CP6.0 to CP6.3).

**Accepted full-CI baseline: CI run 194**, ID `46710574790`, manually dispatched, tested commit `d62bece3844c7b4bb75a65c02aba7842db9dd755`: **3,054 collected, 3,054 passed, 0 failed, 0 skipped, 0 errors** (expected 3,054 = CI 193's 2,966 + 88 CP6 tests); test suite 51 min 19 s. All steps passed: lint, formatting, migration from an empty database, real Supabase Auth, Playwright and Chromium, and the test suite including both CP6 browser tests. Only infrastructure notices (GitHub's Node 20 deprecation, a Node `punycode` deprecation, the initdb trust notice). This closure commit is documentation-only and was not tested by CI 194.

**Preserved.** Every CP6 decision (§15.82 to §15.89): the architecture and `app_0011`; refinements A to F; per-round badge acknowledgement; signed presentation tokens; the final card design (single milestone); placement, stream and acknowledgement behaviour; and the accepted MVP limitations listed in §15.89. No competition rule changed.

**Next proposed priority: CP7, Computer Opponents and Strategy Benchmarking (proposed; not approved).** Recorded pending CP7.0 discussion and explicit approval. Preliminary direction only:
- about 20 permanent computer-controlled participants with distinctive names, personalities and prediction strategies;
- genuine eligible nine-pick portfolios submitted before the deadlines (never assigned results), through the existing validation, settlement, scoring and championship infrastructure where practical;
- clearly identified on the Leaderboard; the owner's preference is one shared Leaderboard with human participants, possibly after Beta;
- ~~explore reducing the number of computer opponents as human participation grows~~ (superseded 2 Dec 2026, §15.91: opponents are permanent; participation is operator-configurable; no reduction mechanism);
- explore showing computer opponents' selections after entries close, including history, and the same for human participants subject to privacy and consent safeguards;
- no LLM calls or extra AI cost; Lucy stays a research assistant, never a participant.

Open questions for CP7.0: competition qualification and the minimum participant requirement, championship points, rewards, privacy, historical integrity, selection strategies, participation consistency and effort. Proposed checkpoints: CP7.0 research, feasibility and product design; CP7.1 opponents and portfolio generation; CP7.2 Leaderboard integration and portfolio visibility; CP7.3 integrated verification and acceptance.

**Revised sequence:** CP6 closed, then CP7 discussion and assessment, the agreed CP7 scope subject to feasibility and approval, then Phase 9 (Lucy). CP4B (European live validation, 7 Dec 2026) stays a separately authorised checkpoint; CP4C stays the final Phase 8 acceptance gate and incorporates any approved CP7 work.

### 15.91 CP7.0 research, feasibility and design: Computer Opponents (2 Dec 2026; awaiting review and owner acceptance)

**Authorisation and scope.** CP7.0 only: repository inspection, offline research and design. No production code, migration, dependency, provider request, protected database or infrastructure change. Design: `docs/architecture/phase8_cp7_design.md`. Research: `docs/research/computer_opponents.md`, `tools/research/cp7_0/opponents.py`, `docs/research/cp7_0/results.json`, `tests/test_research_cp7_0.py` (27 tests).

**Approved product decisions recorded (design §0).** The 20 approved identities in five families; shared Weekly and Championship leaderboards with clear identification; opponents count towards the five-entry minimum; bot-only rounds and championships allowed; the same scoring, badge, level, milestone and A3 rules; genuine entries settled on real results; one common entry point; immutable portfolios; no bypassing validation; never counted for F5 human acceptance; stream isolation; post-close portfolio visibility (humans opt-in, revocable); no LLM or AI cost; Lucy never competes. **Participation (owner clarification):** simplicity first; option B (collective toggle) preferred, A acceptable, C only if negligible; **no reduction as human participation grows** (supersedes §15.90's proposal text).

**Findings and recommendations (summary).**
- **Engine:** one pure weighted-random engine (bounded features, `exp(Σβf)`, slot-by-slot draws among completable outcomes using the production rule); `opponents-v1` weight table; SHA-256 seeds per stream, round, opponent and strategy version; no retries.
- **Research:**
  - no historical pre-entry odds exist, so selection was measured on the real 17 Nov 2026 weekend pool and results on simulated scores;
  - 10,000 of 10,000 portfolios valid; 0 mismatches against `selection_blocks`; no identical portfolios; mean overlap 0.019; families clearly distinct;
  - simulated median weekly return 0 for all, recovery 28–43%; no dominant strategy under market truth; Analysts ahead under model truth.
- **Architecture:** generalise the F1 development-participant pattern: a `computer` identity (no Supabase account, cannot sign in), `computer_principal`, entries through the ordinary draft, review and confirmation services, deterministic idempotency keys, audit provenance; one new reconciler step plus a CLI; no celebration special handling.
- **Timing:** T = max(publication + 60 min, Friday 10:00 SAST); catch-up to min(T + 24 h, entry close); then skip and report.
- **Participation: option B** through configuration (`DISKI9_OPPONENTS_STREAMS`) with a data-derived championship-boundary rule: no schema, no UI. C deferred.
- **Schema:** none for CP7.1; one small migration in CP7.2 (`profiles.portfolio_sharing`).
- **Portfolio visibility:** a separate server-side service with opaque per-round references; signed-in participants recommended; from published results for the MVP.
- **Estimate:** about 31–38 hours plus owner reviews (CP7.1 14–17, CP7.2 13.5–16.5, CP7.3 3–4).

**Open owner questions:** design §11 (portfolio access by guests, pre-results visibility, streams, timing constants, chip label, option B, points distribution, starting weights).


### 15.92 CP7.0 owner design decisions and refined design (2 Dec 2026; awaiting independent review and formal acceptance)

**Decisions (owner, after review with ChatGPT).**
- **Access and visibility:** portfolio access for signed-in viewers only, immediately after the **entire** round closes to entries (and during play, after results and in history).
- **Streams:** Beta now; Official only with its separately authorised activation; Development in development environments.
- **Timing:** submission at Friday 10:00 SAST, with late-publication and bounded catch-up.
- **Identification:** a "Computer" label with a small robot icon.
- **Participation: option A.** All 20 are permanently active, with no toggle, membership or management configuration. Those features are recorded as optional future enhancements only.
- **Points:** opponents may occupy every points-paying position.
- **Weights:** `opponents-v1` accepted as the initial weights, subject to independent verification.
- **Names:** the South African names, with unchanged strategies in the same order.

**Superseded:**
- the working names;
- option B and the championship-boundary rule (its weakness: a failed first entry could be read as exclusion);
- portfolios only from published results.

The initial design and research (`850008d`) are preserved. Design §12 lists what was superseded.

**Repository verification (design §1).**
- **Identity, sign-in and the principal:**
  - a `computer` identity fits `user_identities` (provider pattern, `UNIQUE (provider, subject)`);
  - the only sign-in provider is `supabase`, so opponents cannot sign in;
  - `computer_principal` follows the F1 `participant_principal` refusal pattern;
  - the Computer label comes from the identity, not the name.
- **Names:** the `profiles.username` CHECK and D-05 rules **reject "Rusk & Research", "Pap & Points" and "Sho't Left Sindi"** (`&`, `'`), confirmed with `usernames.validate`. Recommended (owner decision, design §3.2): rule-compliant stored usernames, with the approved names displayed from the code registry through the single name resolver `accounts.leaderboard_names`. This needs no schema change.
- **Streams and entries:**
  - Official is code-gated (`AUTOMATABLE_STREAMS`);
  - `confirm_entry` already enforces the deadline (`clock_timestamp`), fixture cutoffs, the edition and digests after the locks, one irrevocable submission and idempotency mismatch;
  - provenance goes through `record_audit`.
- **Schema:** **no change for CP7.1**, unless option 2 of design §3.2 is chosen. CP7.2 adds `app_0012` (`profiles.portfolio_sharing`).

**Clarifications.**
- **Completability:** a conditional guarantee by induction (a draw is made only among completable outcomes), distinguished from the empirical 10,000 of 10,000. Infeasible or stale pools give a typed result or a refusal. The production validator stays authoritative.
- **Neutral benchmark (Howzit Hendrik):** fixture-uniform, then outcome-uniform within the fixture. Market frequencies follow availability (1X2 44%, OU 29%, BTTS 27% on the research pool).
- **Missing model:** neutral constants, never market values. The research prototype's market fallback was never exercised (all 413 outcomes had model values), and a research test now pins that coverage.
- **Shared scorelines:** one simulated scoreline per fixture per week and scenario, settled with `outcome_wins` for every market.
- **Timing:** T = max(N, P + 60 min), with N = 10:00 SAST on the window-start date, and E = min(T + 24 h, C). No attempt if T ≥ C. Values are recomputed every tick, so no state is stored.
- **Retries:** a fixed seed and the pool fingerprint F. An unchanged F reproduces the identical portfolio; a changed F (a stale snapshot) legitimately regenerates. There is no attempt counter, seed override or "regenerate" command. Opponents use separate transactions and each attempt is audited. Everything is locally testable without F3.

**Post-closure discovery.** A signed-in, unranked "Confirmed portfolios" list in the Weekly Leaderboard panel between close and publication:
- it shows eligible portfolios only (computer opponents and humans who share);
- it has no ranks, points or returns, and non-sharers are not named;
- the existing private provisional board is unchanged;
- portfolios reuse the confirmed-entry card, and settlement detail appears only after publication.

**Revised estimate:** about **35–44 hours, including owner reviews** (CP7.1 13.5–17.5, CP7.2 17.5–21.5, CP7.3 4–5). **Open owner decision:** design §3.2, how to display names containing `&` and `'`.

### 15.93 CP7.0 final design clarifications (2 Dec 2026; awaiting independent review and formal CP7.0 acceptance)

ChatGPT reviewed `b7a8fd5..57b4056`, including the refined design, the research engine, the tests and the evidence. The owner then decided the following.

**Decisions.**
- **Names, option 1 approved:**
  - stored usernames "Rusk and Research", "Pap and Points" and "Shot Left Sindi", displayed as "Rusk & Research", "Pap & Points" and "Sho't Left Sindi";
  - the other 17 names unchanged;
  - display through the opponent registry and `accounts.leaderboard_names`;
  - stored and display skeletons reserved;
  - a conflict with an existing human is reported, never repaired.
- **`opponents-v1` accepted;** no further calibration or simulation. The missing-model correction (neutral constants) is retained for production.
- **Recovery ranges stated separately:** about 28–43% under market truth and about 24–38% under model truth. Both are simulated, not observed.

**A. Visibility and reopened rounds: no gap.**
- `rounds.deadline_at` is set once, by the `app.set_once` trigger at head.
- `app.submission_deadline_guard` refuses any submission unless the round is `open` and before the deadline. `_check_open` repeats this under the lock.
- Status leaves `open` only through `lock_round`, which is refused before the deadline. `reopen_round` is `final → settling`, for settlement corrections only. No service postpones, suspends or re-opens a published round for entry.
- The visibility predicate is keyed only on database `now ≥ deadline` (published, not draft or postponed), so revealed portfolios can never be copied into that round.
- No new state, table or migration. CP7.2 tests pin the boundary and the guards.

**B. Deterministic generation.**
- **Inputs:** every weight and eligibility input (probabilities, odds, market, league, kickoff, bucket bands) comes from the immutable edition (HISTORY tables). Its existing `RoundSnapshot.fingerprint` is recomputed on load.
- **F** = SHA-256(`snapshot_id`, that fingerprint, sorted open fixture ids, strategy version).
- **Canonical candidate order:** sorted by outcome key.
- **Draw:** one PCG64 `random()` per slot over cumulative weights.
- **Behaviour:** the same version, S and F reproduce the identical portfolio. Regeneration happens only for unconfirmed opponents when F changes.
- No new persistence: F lives in the audit row.

**C. Attempt audit.**
- `confirm_entry` owns its transaction. The runner writes a `computer_entry.intent` record (committed before the attempt; no intent means no attempt) and a `computer_entry.outcome` record (committed after commit or rollback) through `record_audit` into the insert-only `audit_log`.
- Successful submissions are committed independently.
- Failure handling writes only audit.
- An audit failure becomes a failed step in the existing tick report and alert.
- A missing outcome is treated as transient, which is safe because a retry reproduces the identical portfolio.
- No attempt-tracking table.

**Efficiency and checkpoints.**
- Approved:
  - production `selection_blocks` directly, subject to runtime;
  - reuse of existing components and of the F1 runner;
  - combined screenshot reviews;
  - no duplicated documentation.
- CP7.1, CP7.2 and CP7.3 stay the checkpoints. Internal work packages need no separate approval unless a material decision arises. CP7.3 keeps the integrated verification and full-CI gate.

**Estimate unchanged:** about 35–44 hours, including owner reviews.

**Open decisions:** none.

### 15.94 CP7.0 formally accepted and closed; CP7.1 authorised (owner, 2 Dec 2026)

**Review and acceptance.**
- ChatGPT independently reviewed `57b4056..584994d` and confirmed the final refinement touched only the four documented files.
- The owner accepted the final design, the research evidence, `opponents-v1` and every product decision. **CP7.0 is closed for research and design.**
- The accepted design is `docs/architecture/phase8_cp7_design.md` at `584994d`.
- The research and refinement commits (`850008d`, `57b4056`, `584994d`) are preserved.

**CP7.1 is authorised in full:** the computer-opponent backend, following the accepted design. Suggested internal work packages, which are not acceptance gates:
- 7.1A identities and registry;
- 7.1B the shared engine;
- 7.1C automated entry;
- 7.1D timing, scheduling, retries and audit;
- 7.1E lifecycle and integrity verification.

**Boundaries:**
- no migration;
- no participation configuration;
- no CP7.2 (portfolio visibility) or CP7.3;
- no full CI until CP7.3.

### 15.95 CP7.1 computer opponents backend (2 Dec 2026; awaiting independent review and owner acceptance)

Implemented according to the accepted design (`phase8_cp7_design.md` at `584994d`). No migration, no dependency, no participation configuration, and no CP7.2 (visibility) work.

**7.1A: identities and registry.**
- **Registry:** `src/diski9/challenge/opponents.py` holds the 20 opponents (`opp01`–`opp20`) with:
  - the approved display names, families, factual strategies and personalities (kept separate);
  - the stored usernames ("Rusk and Research", "Pap and Points", "Shot Left Sindi"; the other 17 as approved);
  - fixed aliases `Anonymous 910000NN`;
  - the research key for the evidence mapping.
- **Mapping correction:** the CP7.0 mapping tables had The Wall's key as `wall`; the research code and evidence use `the_wall`. Both tables are corrected.
- **Provisioning:** `services/computer_opponents.ensure_opponents` is idempotent, serialised by an advisory lock and audited (`computer_opponents.created`). Each opponent gets one `computer` identity (subject = key), a profile, and no email, role, terms acceptance, entitlement or session.
- **Conflicts:** if a human already holds a reserved name, the conflict is reported and that opponent skipped. The human account is never modified.
- **Reserved names:** `usernames.computer_skeletons()` reserves 22 skeletons (all display names with `&`/`'` removed, plus the stored forms), so `Rusk Research`, `st0ep sitter sam`, `Sho-t Left Sindi` and similar are refused.
- **Principal:** `computer_principal` accepts only an active account whose single identity is a registered `computer` identity. It refuses humans and stray computer identities, and has no HTTP route.
- **No sign-in:** the only sign-in provider is `supabase`.

**7.1B: the shared engine.**
- One pure `build()` with the `opponents-v1` weights, which a test proves identical to the research table and order.
- Each slot is drawn among the outcomes the **production `selection_blocks`** leaves open.
- Candidates are sorted canonically by outcome key; each slot uses one `Generator(PCG64(seed)).random()` over the cumulative weights.
- The seed is SHA-256(stream, round code, key, version); names never matter.
- Missing model probabilities use neutral constants (model 0.5, edge/EV/relative 0), never market values.
- An empty or infeasible pool returns `reason="infeasible"`.
- **Pool fingerprint:** `pool_fingerprint` = SHA-256(`snapshot_id`, the existing `RoundSnapshot.fingerprint`, the version and the **actual eligible outcome set**). The eligible set comes from `editions.usable_outcomes`, the same eligibility, fixture-cutoff and **price-freshness** rule a human faces.
- **Runtime:** a 20-opponent pass on the real 413-outcome pool takes about **1.1 s** using `selection_blocks` directly, so no optimisation was needed.

**7.1C: automated entry.**
- `enter_round` enters each opponent without a confirmed entry, each in its own service transactions, through `drafts.save_draft`, `review.review_portfolio` (rolling rounds) and `entries.confirm_entry`, with `replace=False` and the key `cpu:<round_id>:<key>`.
- Every validation, deadline, cutoff, freshness, lock, digest and irrevocability check is the human path's.
- An opponent with an entry is skipped before anything else.
- Submissions record `submitted_at` and `snapshot_id`. Submission views use the market fallback.

**7.1D: timing, scheduling, retries and audit.**
- **Timing:** `entry_window`: T = max(10:00 SAST on the window-start date, publication + 60 min); E = min(T + 24 h, close); no attempt if T ≥ close. Recomputed from the round row each time.
- **Reconciler:** a `computer_entries` step (job `scheduler.computer_entries`) in the existing tick, for open rounds in configured automatable streams with an opponent missing.
- **Stream gates:** Official is refused by the same code gate as the scheduler; a runner limited to other streams refuses as well.
- **CLI:** `diski9 opponents ensure|enter|status` (operator, `RUN_JOBS`). `--at` decides the window only and is accepted only for development rounds outside production.
- **Retries:**
  - an unchanged fingerprint rebuilds the identical portfolio;
  - `stale`, `transient` and unrecorded outcomes are retried;
  - `unexpected` and `infeasible` are held until the fingerprint changes;
  - there is no attempt counter, seed override or regenerate command.
- **Audit:** a committed `computer_entry.intent` record comes before each attempt (no intent, no attempt), and a separate `computer_entry.outcome` record follows it. They are correlated by attempt id and the intent's audit id.
- **Failure reporting:** audit or entry failures mark the step `retryable_failure` in `job_runs`, which feeds the existing operations alerts. One opponent's failure never stops the others.

**7.1E: verification.**
- `tests/test_cp7_opponents.py` (54, no database):
  - registry, names, usernames, aliases and weights;
  - reserved look-alikes;
  - all 20 strategies valid on the real pool;
  - the fixed-input regression pin;
  - canonical order, seeds and fingerprint;
  - missing model;
  - empty and infeasible pools;
  - varying preferences and runtime;
  - the timing cases, including the half-open boundaries, late and too-late publication, and status;
  - the retry policy;
  - failure flags;
  - CLI parsing.
- `tests/backend/test_backend_cp7_opponents.py` (18, PostgreSQL):
  - provisioning;
  - a name conflict;
  - the principal;
  - all 20 entered with a human, including counts and audit correlation;
  - reruns and two concurrent runners (one submission each, unchanged);
  - the window and the development-only override;
  - Official and stream refusal;
  - isolated failure;
  - held-until-new-edition;
  - stale then reproduced;
  - transient then reproduced;
  - an eligible-set fingerprint change (freshness);
  - interruption after intent;
  - outcome-audit failure (the entry stands);
  - intent-audit failure (no attempt);
  - the reconciler step's `job_runs` failure;
  - the reconciler decision table;
  - an isolated-database lifecycle: a bot-only competitive round; a mixed round with a missed opponent and refunds (`entry-all-void`); a two-round championship with opponents and the human; achievements (development stream only, Beta empty); the next round entered by the opponent that missed; reopening for settlement keeping every entry and accepting none.
- **F5:** `participation_counts` and `human_entry_user_ids` exclude computer identities, so F5 human-participation evidence uses them.

**Verification results (local, disposable cluster; no full CI, which stays the CP7.3 gate).**
- **Focused:** 54 unit tests and 18 PostgreSQL tests pass. The CP7.0 research tests still pass (28). The PostgreSQL module passed seven times in a row, and the corrected lifecycle test five more times on its own.
- **Wider regression:**
  - the full non-database suite: **2,067 passed**;
  - 24 PostgreSQL modules covering accounts, auth, integrity, operations, preparation, refresh, S-07, schedule safeguards, the scheduler and its locking, Stage E admin, the F2 rehearsal, entries, drafts, R2, R4-C, the F1 runner, achievements, CP6 celebrations, the operator CLI, settlement ops, weekly results and concurrency: **486 passed, 46 skipped, 1 failed**.
  - The skips need a real Supabase Auth server, which this container does not have; CI runs them.
- **The one failure was a test defect, found and corrected:**
  - the lifecycle test asserted that the human always appears in the championship standings;
  - `entry-all-void` refunds whichever entry shares the fewest matches, which depends on the random round's portfolios, so it sometimes refunds the human, who then legitimately has no counted result;
  - the assertion now states the actual rule (every user with a ranked result appears) and pins exactly one refund;
  - no production code changed for this.
- **Lint:** repository-wide lint and formatting pass.

### 15.96 CP7.1 independent review refinements (2 Dec 2026; accepted in §15.97)

ChatGPT independently reviewed `8039094`. The owner accepted the architecture and the 1.1 s runtime, and asked for four targeted points.

**1. Catch-up window enforcement: a gap, now closed.**
- *Finding:* `enter_round` checked the computer window once, before the pass. Each confirmation was then bounded only by the human entry deadline (`confirm_entry`), which can be later than the computer catch-up deadline E. A runner started just before E could keep submitting after E.
- *Resolution:* `_window_closed(ctx)` re-applies the existing `window_reason` rule, using the database clock (`clock_timestamp()`):
  - before each opponent is attempted: result `closed`, with nothing written;
  - immediately before each `confirm_entry`, after the intent record: outcome `closed`, audited, with no entry.
- The development override is kept as a fixed offset from the database clock, so elapsed time still counts. No new scheduler, timing state or migration.
- The remaining interval is the few milliseconds between the final check and the confirmation transaction; the human deadline is enforced inside that transaction as before.
- *Tests:*
  - a runner started 2 s before E and delayed 3 s after its first confirmation submits exactly one opponent; the other 19 are `closed`, with no audit rows; a human can still enter afterwards;
  - when the window closes between intent and confirmation, the outcome is `closed`, audited, with no entry.
- Both tests fail against `8039094` and pass with the fix.

**2. F5 human participation evidence: available, not yet used.**
- No F5 participation evidence or reporting code exists. The F5 criterion (`phase6c6_stage_f_design.md`: a competitive round of at least five entries completes and a championship progresses) is documentation only. With opponents active, it would be met by computer entries alone.
- `participation_counts` and `human_entry_user_ids` are therefore available for future integration only.
- The mandatory requirement is recorded in `phase6c6_implementation.md` §13.16: F5 counts human entries only, needs at least five valid **human** entries, and reports human and computer counts separately; computer opponents never satisfy a human threshold.
- The same section flags, for the owner when Phase 6 resumes, that F4's planned practice-round week would now be competitive in Beta.
- No F5 reporting was built and Phase 6 was not resumed.

**3. Lifecycle assertion strengthened (scoped to the championship).**
- The championship holding rounds 1 and 2 is identified, and its latest version is checked to contain exactly those rounds.
- Its standings must **equal** the set of users with a ranked result in those rounds: every ranked participant appears, and nobody else does. A participant whose only entry was refunded, and the human when refunded, must be absent.
- A second assumption of the same kind was found while running it: the achievements check used opp01, whose round-2 entry was sometimes the refunded one (refunded entries are not badge-eligible). The check now uses an opponent ranked in both rounds, and verifies that a refunded opponent has exactly one eligible round.
- No production scoring or refund rule changed.

**4. Outstanding CP7.3 integrated verification** (recorded here; these are not CP7.1 checkpoints):
- real operator CLI authentication and execution of `diski9 opponents ensure|enter|status`;
- integrated scheduler execution (`jobs tick` with the `computer_entries` step) on the existing scheduler infrastructure and a disposable database;
- real Supabase Auth regression coverage (the tests skipped locally);
- full CI;
- a combined computer and human competition lifecycle.

### 15.97 CP7.1 formally accepted and closed; CP7.2 authorised (owner, 2 Dec 2026)

**Review and acceptance.**
- ChatGPT independently inspected `c380869` and confirmed that the catch-up window safeguards, the F5 documentation and the strengthened lifecycle tests resolve the review points.
- The owner accepted the disclosed residual interval between the computer window check and the confirmation transaction as an **MVP operational limitation**; the competition entry deadline remains independently enforced inside the confirmation transaction.
- **CP7.1 is formally accepted and closed.** The implementation and refinement commits (`8039094`, `c380869`) are preserved. No further CP7.1 refinement is required.
- The outstanding CP7.3 integrated verification (§15.96 point 4, plus the bot-only lifecycle and settlement, corrections, refunds, history and privacy verification) is retained.

**Phase 6 notes (no Phase 6 work resumed):**
- The F4 decision is deferred until Phase 6 resumes. The current preference is to keep F4 a supervised practice exercise without prematurely starting the genuine Beta championship. No computer participation toggle is to be introduced for F4.
- When F5 is implemented, its five valid human entries must be **genuine invited Beta participants**, never computer opponents, development participants or synthetic test accounts (recorded in `phase6c6_implementation.md` §13.16).

**CP7.2 is authorised in full** (leaderboard identification, portfolio access and human sharing), following the accepted design at `584994d` and the CP7.1 backend. Suggested internal work packages, which are not acceptance gates: A identification and counts; B secure read-only portfolio access; C human sharing controls (the approved `app_0012` consent migration only); D post-closure portfolio discovery; E portfolio detail and history; F personality and strategy presentation; G privacy, security and UI verification. One combined visual review at the end. No full CI (CP7.3).

### 15.98 CP7.2 leaderboard identification, portfolio access and human sharing (2 Dec 2026; accepted in §15.101)

Implemented against the accepted design (`phase8_cp7_design.md` §7–§9 at `584994d`) and the CP7.1 backend. Work packages A–G, one combined visual review, no full CI (CP7.3).

**A. Identification and counts.**
- `accounts.leaderboard_identities` extends the central name resolution. Computer opponents are identified from the server-side identity (`user_identities.provider = 'computer'`), never from a username. They are shown with their approved display names ("Rusk & Research", "Pap & Points", "Sho't Left Sindi"), and anonymity rules for humans are unchanged.
- Weekly and Championship rows carry a boolean `computer`. The opponent key is not exposed in public payloads, because it is an identity subject, which the existing F2 privacy test forbids.
- Counts: Weekly "N entries · H participants · C computer"; Championship "N ranked participants · H human · C computer". One mixed table, with no change to ranking, ties or scoring.
- The compact "Computer" label with a robot icon (Lucide "bot", added to the bundled icon set) appears on Weekly rows, the podium, Championship rows, the confirmed list and the portfolio card.

**B. Portfolio access service (`services/portfolios.py`).** Every request applies every rule (§7.2):
- a signed-in, onboarded viewer whose database status is `active`;
- a published round, not draft or postponed, in the requested stream, with Development only where development is shown;
- closure keyed only on the immutable deadline compared with the database clock (`clock_timestamp()`), never on status or fixture cutoffs;
- eligibility read at request time: a computer opponent, an active human with sharing currently on, or the viewer;
- references are a keyed digest of round and entry, resolved only within that round, and are not authorisation;
- refusals for ineligible and unknown references are identical.

**C. Consent (`app_0012`).**
- Adds `profiles.portfolio_sharing boolean NOT NULL DEFAULT false` and `portfolio_sharing_changed_at`. No other schema change.
- Existing table privileges and RLS cover the new columns. Downgrade drops both columns, so nobody shares.
- `accounts.set_portfolio_sharing` is audited (`account.portfolio_sharing_changed`). A "Portfolio sharing" switch was added to the existing Account page (CSRF-protected POST `/account/portfolio-sharing`).
- Revocation also hides past portfolios, because consent is read per request.

**D. Discovery.** After the deadline and before a published score set (and for a round declared void), the Weekly panel shows the unranked "Confirmed portfolios" list:
- alphabetical, eligible portfolios only, with the Computer label and counts ("· N not shared");
- no position, return, point or settlement field (the record type has none);
- guests see "Sign in to view confirmed portfolios";
- before the lock job runs, the confirmed (now immutable) current submission is used.

After publication, eligible names in the ranked board become links. Historical rounds work the same way through the existing round selector.

**E. Portfolio detail.** A read-only card in the existing confirmed-entry layout shows:
- the nine stored selections with buckets, locked reference odds and 40/30/20/10;
- published results only from the latest published score set: rank, return and points from `round_scores`, and per-prediction verdicts from the entry settlement and verdicts of that publication's settlement run;
- during a reopened review, the last published values, labelled "no longer definitive".

Never shown: Your View, model or personal probabilities, analytics, emails, or user or entry IDs.

**F. Personality and strategy.** Strategy, personality (in quotation marks) and group are kept separate, followed by the fixed statement "Computer opponents follow fixed selection rules and have no extra information."

**G. Verification (local, disposable PostgreSQL).**
- `test_cp7_portfolios_ui.py` (33 cases from 10 tests): parametrised eligibility matrix, references, label, links, counts, cards.
- `backend/test_backend_cp7_portfolios.py` (16):
  - before, at and after the deadline; the lock job not run; a fixture cutoff that is not closure; draft and postponed rounds;
  - guests, suspended and non-onboarded viewers; suspended and deleted owners; anonymity; revocation including history;
  - forged, foreign-round, other-secret and cross-stream references; Development isolation;
  - no results before publication; exactly-published values; reopening (visible, under review, no new entry);
  - leaderboard links and counts; championship identification;
  - `app_0012` upgrade, downgrade and privileges.
- `backend/test_backend_auth_web.py` (+2): sharing switch default, opt-in, revoke, CSRF.
- `backend/test_backend_cp7_portfolio_browser.py` (1): real Chromium journey at 1280 and 390 px, with screenshots.
- Two existing field allowlists (`test_backend_weekly_results.py`, `test_backend_f2_integration.py`) were extended deliberately for the new row fields; their no-identifier checks are unchanged. Migration head tests moved to `app_0012`.

**Regression (local).**
- One combined run of 26 test modules gave 500 passed and 1 skipped (it needs a real Supabase auth schema; available in CI). It covered CP7.0–CP7.2, leaderboards, history, championships and corrections, CP5 and CP6, accounts, auth web, migrations and upgrade paths, the scheduler, entries, the app and UI tests.
- The one failure was in the new publication test, and it was investigated, not rerun:
  - the reopening preview and confirmation plan at the database clock, and the synthetic results were observed up to two seconds after the deadline;
  - a preview inside that horizon could see an observation still "in the future" that had arrived by the confirmation, so the token correctly differed;
  - the test now takes the preview only once every observation lies in the past. No production change. It then passed 4 of 4 times, and the CP7.2 module passed (49).
- Browser journey: passed.
- `ruff check` and `ruff format --check`: clean.

**Visual review:** `docs/architecture/cp7_design/cp72_*.png`, using synthetic development data ("Synthetic" usernames, "Dev Home/Away" fixtures, synthetic results).

**Limitations:**
- The confirmed list and the published board resolve a portfolio reference by recomputing digests over the round's entries: linear in entries, fine at MVP scale.
- Non-rolling (legacy) rounds show the confirmed list rather than links on their provisional board.

**CP7.3 remains outstanding** (§15.96 point 4, §15.97): real operator CLI, an integrated scheduler tick, real Supabase Auth regression, combined and bot-only lifecycles, settlement, corrections, refunds, history and privacy verification, full CI, and independent review.

### 15.99 CP7.2 independent review refinements (2 Dec 2026; accepted in §15.101)

ChatGPT independently inspected `4cbe1e0`. The implementation and visual direction were accepted, with targeted refinements requested. `4cbe1e0` is preserved.

1. **Count wording.** One helper (`portfolio_ui.counts_text`) now produces the counts everywhere, with singular and plural forms, and never calls humans "participants" (computer opponents are participants too):
   - Weekly: "23 entries · 3 humans · 20 computers";
   - Championship: "23 ranked participants · 3 humans · 20 computers";
   - Confirmed portfolios: the Weekly form plus "· 1 not shared".
2. **Mobile Confirmed portfolios.**
   - Wider screens keep the three-column list.
   - At the existing 640 px card breakpoint, the list sits behind a collapsed native expander (the existing `details.more` pattern), headed "Show N confirmed portfolios", where N is the number of portfolios the viewer may open. The heading, explanatory text and counts stay visible.
   - The two lists use distinct element IDs (the mobile links prefix the reference with `m:`, stripped on the server, which still performs every check).
   - No search, filters, pages or client state.
3. **Portfolio navigation.** Automatic scrolling was not implemented in `4cbe1e0`; it is now added.
   - A `MutationObserver` in `diski9.js` (the Training Ground pattern) brings the portfolio into view when its wrapper (`lb-pf-result`) appears.
   - The wrapper appears only after an explicit selection; the slot is empty when a leaderboard loads, so nothing scrolls on load.
   - Smooth scrolling is used, or an instant jump under `prefers-reduced-motion`, with an 80 px scroll margin below the sticky header.
   - A new selection replaces the card; it never adds another.
4. **Refund wording (verified against production rules).**
   - In the current scoring (`scoring.score_round`, `competition.score_status`), the published status `void_refunded` arises only from the all-nine-void basis (D-33). A void round is the separate `round_void` status.
   - The card no longer asserts a reason from the status. It reads "Refunded · 100 credits returned · not ranked", and adds "all nine predictions were void" only when the published verdicts of all nine predictions show it.
   - No settlement, refund or scoring change.
5. **Void-round presentation.** For a round officially declared void (a published void score set), the list's text now reads "This round was officially declared void: every entry was refunded and there are no positions or points. Confirmed portfolios are listed alphabetically." The "Results are not published yet" text is kept only for rounds awaiting publication, including a provisional void. Visibility rules are unchanged.
6. **Name spelling.** "Sho't Left Sindi" is kept with the straight apostrophe, as in the accepted registry.
7. **Historical strategy versioning.** Recorded as a requirement for any future strategy version in `docs/product/future_enhancements.md`. Nothing implemented.
8. **Privacy clarification (confirmed).**
   - Consent is read on every request, so after revocation every later portfolio request is refused, including historical ones and those from leaderboard links. This is covered by `test_revoking_consent_hides_the_portfolio_immediately` and the history part of `test_results_appear_only_from_the_published_score_set`.
   - A card already rendered in a browser stays visible until it is refreshed or replaced. This is accepted as an MVP limitation; no polling or real-time invalidation.

**Tests.**
- `test_cp7_portfolios_ui.py`: 36 cases, including count plurals, the expander and unique IDs, the declared-void text, refund wording in both cases, and mobile link resolution.
- Browser journey: passed, including no scroll on load, scroll into view at 1280 and 390 px and from the mobile list, reduced motion, a second selection replacing the first, desktop list versus mobile expander, and the expander collapsed with the count "Show 22 confirmed portfolios".
- Targeted regression of 10 modules: 180 passed.
- `ruff check` and `ruff format --check`: clean.
- Screenshots regenerated in `docs/architecture/cp7_design/` (new: `cp72_confirmed_mobile_open_390.png`, `cp72_human_portfolio_mobile_390.png`).

**CP7.3 outstanding:** unchanged (§15.98).

### 15.100 CP7.2 final visual consistency refinements (2 Dec 2026; accepted in §15.101)

ChatGPT reviewed `f8714c1` and its screenshots and accepted the eight refinements. `4cbe1e0` and `f8714c1` are preserved.

1. **Selected participant highlighting.**
   - *Finding:* in `f8714c1` the gold name was only the hover and keyboard-focus style. A clicked button keeps focus, so it looked selected, but nothing tracked the displayed portfolio.
   - *Now:* the portfolio callback also sets the name links' class. Only the name whose portfolio is displayed carries `selected` (gold), on both its desktop and mobile links.
   - Selecting another name moves the highlight. A refused request selects nothing (`portfolio_ui.detail_and_shown`).
   - Changing the round re-renders the board and the empty portfolio slot, which clears the selection. There is no other way to clear a displayed portfolio.
   - Hover now thickens the underline instead of turning gold. No new stores or client state.
2. **You badge.** "You" is now a compact teal badge after the name, matching the Computer label's size, shape and placement. It appears on Weekly rows, Championship rows, the Confirmed portfolios list on desktop and mobile, and podium cards. The teal highlighting of the viewer's own row and the card's "your portfolio" heading are unchanged.
3. **Mobile expander wording.** The summary holds both phrases, "Show N confirmed portfolios" (with a dynamic count) and "Hide confirmed portfolios". CSS on the native `details[open]` state shows one of them; no callbacks or client state.
4. **CP7.3 verification (added):** a PostgreSQL scenario for a **published void round** (the declared-void Confirmed portfolios text and the "Round void" portfolio result). This joins the outstanding items in §15.96 point 4 and §15.98, all of which are preserved.

**Tests.**
- `test_cp7_portfolios_ui.py`: 38 cases, including badge order, link classes (selected on desktop and mobile, nothing selected without a displayed card), a refusal selecting nothing, and the open and closed summary phrases.
- `test_stage_e_ui.py`: the row-name expectation was updated from the old "You · " prefix to the badge.
- Browser journey: passed. Nothing is selected on load; the highlight follows the first and then the second selection, and is cleared by a round change; it shows in the desktop and mobile lists; the badge follows the name on the mobile board and in the list; the summary reads "Hide confirmed portfolios" when open.
- Targeted regression: 112 UI and app tests, plus 55 PostgreSQL tests (F2 integration, weekly results, history, CP7.2), all passed.
- `ruff check` and `ruff format --check`: clean.
- New screenshots: `cp72_weekly_selected_desktop_1280.png`, `cp72_confirmed_selected_desktop_1280.png`, `cp72_confirmed_mobile_selected_390.png`; the others were regenerated.

### 15.101 CP7.2 formally accepted and closed; CP7.3 authorised (owner, 2 Dec 2026)

**Review and acceptance.**
- ChatGPT independently reviewed `247c987` and its screenshots.
- The owner accepted CP7.2, including all visual refinements. No further cosmetic change is required. **CP7.2 is formally accepted and closed.**
- The implementation commits `4cbe1e0`, `f8714c1` and `247c987` are preserved.

**Accepted MVP limitations:**
- there is no separate close button for a displayed portfolio (changing the round clears it);
- after sharing consent is revoked, a portfolio already rendered in a browser stays visible until it is refreshed or replaced (every later request is refused);
- the published void-round PostgreSQL verification is carried forward to CP7.3.

**CP7.3 is authorised in full:** integrated verification of the computer-opponent lifecycle, mixed and computer-only competition, settlement and history (including the published void round), privacy, security and stream isolation, integrated regression, and one complete CI run against the exact committed revision.
- Satisfactory existing coverage is reused; focused tests are added for genuine gaps.
- No new features, migrations or dependencies.

**Addendum to §15.101: final CP7.2 visual refinement (owner, 2 Dec 2026).**
- The teal YOU badge now carries the existing person outline icon (`user`), at the Computer label's icon size, spacing and alignment.
- It follows the signed-in participant's name on the Weekly board, the Championship board, podium cards and both Confirmed portfolios lists.
- *Finding:* the earlier desktop Confirmed portfolios screenshot came from the "Viewer Synthetic" account, which has no entry. Thandi Synthetic was selected (gold) but correctly had no YOU badge: the badge marks the signed-in participant, not the selected portfolio. It was not a rendering inconsistency.
- New desktop screenshots signed in as Thandi: `cp72_weekly_you_desktop_1280.png`, `cp72_championship_you_desktop_1280.png`, `cp72_confirmed_you_desktop_1280.png`.
- No backend, privacy, selection or competition logic changed. Focused tests: the CP7.2 unit and UI tests (61) and the browser journey passed.

**Supplementary acceptance (owner, 2 Dec 2026).** The final YOU badge refinement (`bd2cbda`: the person icon in the teal badge, plus desktop screenshots signed in as the participant) is accepted. No further visual change is required. The CP7.2 closure record `e20b35e` stands. **CP7.3 is authorised to resume.**

### 15.102 CP7.3 integrated verification (2 Dec 2026; accepted in §15.103)

The CP7.1 and CP7.2 evidence was reviewed first and is reused where satisfactory. One focused module, `tests/backend/test_backend_cp7_integration.py`, covers the genuine gaps. Disposable databases, development rounds, synthetic results and relative times only. No migration, dependency or feature.

**Verification matrix.**

| Requirement | Evidence (existing reused; **new** in bold) |
|---|---|
| **A. Computer opponent lifecycle** | |
| Provisioning and identity classification; no sign-in, sessions, email or roles; reserved names | `test_backend_cp7_opponents.py::test_provisioning_is_idempotent_and_accounts_cannot_sign_in`, `::test_a_reserved_name_conflict_is_reported_and_the_human_is_untouched`; `test_cp7_opponents.py` (usernames, reserved skeletons) |
| All 20 approved personalities, names and strategies | `test_cp7_opponents.py` (registry, names, weights equal to the research); `test_cp7_portfolios_ui.py::test_every_approved_computer_name_and_text_is_registered`; **CLI `status` lists every approved name** |
| Deterministic selection; valid A3 portfolios | `test_cp7_opponents.py` (all 20 valid on the real 413-outcome pool, pinned digests, canonical order, seeds, fingerprint, missing model, infeasible pool); `test_backend_cp7_opponents.py::test_runner_enters_all_twenty_through_the_ordinary_services` (9 distinct fixtures each) |
| Scheduling, late publication and catch-up | `test_cp7_opponents.py` (timing table, `window_reason`); `test_backend_cp7_opponents.py::test_the_window_is_enforced...`, the two catch-up boundary tests, `::test_the_reconciler_decides_when_computer_entries_are_due`; **`test_the_scheduler_tick_runs_the_computer_entries_step`** (a real `jobs tick`: one succeeded `scheduler.computer_entries` job run, 20 entries, not repeated, Official refused by configuration) |
| Retries, idempotency and audit evidence | `test_backend_cp7_opponents.py` (held until the pool changes, stale regenerates, transient reproduces, fingerprint follows the eligible set, reruns and concurrent runners, intent and outcome correlation); **the CLI test: a rerun reports "20 already in", and every manual attempt is attributed to the authenticated operator** |
| Failure isolation and interrupted attempt recovery | `test_backend_cp7_opponents.py::test_one_failure_never_stops_the_others`, `::test_an_interruption_after_the_intent_is_retried_identically`, outcome-audit and intent-audit failure tests, `::test_the_reconciler_step_reports_failures_through_job_runs` |
| Operator command line (real authentication path) | **`test_the_operator_cli_authenticates_and_runs_ensure_enter_and_status`**: the real parser, `settlement_cli.run` and its guard, and `authenticate_operator` (mock provider password check, database roles). A wrong password and a participant without the capability are refused (exit 3, nothing changed). `ensure`, `enter --at` and `status` succeed |
| **B. Mixed competition** | |
| Identical rules; rankings, points, shared positions | **`test_computer_only_mixed_and_void_rounds_through_publication`**: a human whose portfolio equals opp05's gets the same rank and points; the human's row is marked shared; computer opponents hold points-paying (top-10) places; Weekly counts are 21 entries and 20 computers. Also `test_backend_cp7_opponents.py::test_bot_only_and_mixed_rounds_through_settlement_and_championship` |
| Championship progression and late joiners | **Same test:** the late joiner enters only the second championship's first round, and its standing is exactly that round's points with 1 round played. CP5 `test_backend_cp5_milestones.py::test_a_midway_joiner_uses_the_same_thresholds` |
| **C. Computer-only competition** | **Same test:** two bot-only rounds, each competitive (deadline designation `championship`) with `participation_counts` humans = 0, complete a championship with 20 ranked computers and a champion. The competitive minimum is met while human (F5) evidence stays at zero (§13.16 of `phase6c6_implementation.md`) |
| **D. Settlement and history** | |
| Normal settlement, corrections, reopening, refunds | `test_backend_cp7_opponents.py` lifecycle (entry-all-void refund, reopening keeps 20 entries and refuses entry); `test_backend_cp7_portfolios.py::test_results_appear_only_from_the_published_score_set` (reopening: last published values under review; no late entry) |
| **Published void round (carried forward from CP7.2)** | **Same CP7.3 test:** the `round-invalid-majority` scenario publishes a void score set (every row `round_void`); the Weekly board has no rows; the Confirmed portfolios list shows the declared-void text (not "not published"), 20 computer portfolios; a portfolio shows "Round void" with no rank |
| Historical integrity, locked odds, published results | `test_backend_cp7_portfolios.py` (stored locked odds by position, per-position verdicts equal to the published settlement legs, history after revocation); browser journey (historical round) |
| Badges, levels and milestones | `test_backend_cp7_opponents.py` lifecycle (achievements for an opponent ranked in both rounds; refunded entry not eligible; Beta isolation); **CP7.3 test: milestones from a computer-only championship's published standings** |
| **E. Privacy, security, isolation** | |
| No disclosure before the entire entry window closes | `test_backend_cp7_portfolios.py` (before, at and after the deadline; fixture cutoff; draft and postponed; immutable deadline) |
| Consent, revocation and anonymity | `test_backend_cp7_portfolios.py`; `test_backend_auth_web.py` (switch and CSRF) |
| Direct reference and callback authorisation | `test_backend_cp7_portfolios.py` (forged, foreign-round, other-secret, cross-stream references); **`test_the_portfolio_callback_path_is_authorised_on_the_server`** (the callback's own path: guest refused, forged desktop and mobile IDs refused, cross-stream refused, only a displayed card selected) |
| No private analytics or Your View | `test_backend_cp7_portfolios.py` (no identity subject, no model fields); `test_backend_f2_integration.py` (payload allowlists); CP7.3 callback test |
| Development, Beta and Official isolation; Official automation disabled | `test_backend_cp7_opponents.py::test_official_rounds_and_unconfigured_streams_are_refused`; **CP7.3 tick test (configuration refuses `official`)**; `test_backend_cp7_portfolios.py` (Development hidden unless shown) |
| No computer sessions or impersonation | `test_backend_cp7_opponents.py` (no sessions or identities beyond `computer`; `computer_principal` refuses humans and stray identities); the only sign-in provider is `supabase` |
| Computer opponents cannot satisfy the F5 real-human requirement | `participation_counts` and `human_entry_user_ids` separate humans from computers (`test_backend_cp7_opponents.py::test_runner_enters_all_twenty...`, lifecycle `(1, 19)`); **CP7.3: bot-only competitive rounds report humans = 0 although they qualify as competitive; the tick test reports `(0, 20)`**; the requirement itself is recorded in `phase6c6_implementation.md` §13.16 (F5 counts genuine invited Beta humans only) |
| Browser coverage | `test_backend_cp7_portfolio_browser.py` (real Chromium at 1280 and 390 px, signed in as a viewer, as the sharing participant and as a guest: labels, counts, links, confirmed list, cards, selection, YOU badge, expander, scrolling, reduced motion, account switch, no overflow) |
| **F. Integrated regression** | `ruff check` and `ruff format --check` (all files); migration head and upgrade-path tests (`app_0012`); one complete CI run against the committed revision (below) |

**Defect found and fixed.**
- Manual `opponents enter` runs did not record the operator on the attempts: the operator was passed only to provisioning. Each attempt's intent now records `requested_by` (the authenticated operator) when the run is manual.
- Scheduler runs remain attributed through `job_run_id`. The audit actor stays the computer account the runner acted for.
- No schema or behaviour change.
- The CLI's `status` count line now reads "N humans, M computers", matching CP7.2's wording.

**Local verification.**
- The focused CP7 and related batch of 10 modules gave **207 passed**: CP7.0 research, CP7.1 unit and PostgreSQL, CP7.2 unit and PostgreSQL, the new CP7.3 module (4 tests), the scheduler, settlement operations, migrations and upgrade paths.
- The CP7.2 browser journey passed at `bd2cbda`.
- `ruff check` and `ruff format --check`: clean.

**Time handling.** Every CP7.3 test derives its dates from the database clock (rounds opened relative to `now`, waits with `wait_until` on the database clock, previews taken only after every synthetic observation lies in the past); nothing depends on the calendar date or weekday.

**Limitation (unchanged).** The tick and lifecycle tests satisfy the computer timing rule with the runner's window check (the scheduler has no time override). The rule itself is covered by the CP7.1 timing and boundary tests.

**CI 195 (`46831692819`, tested commit `9cd1e61`): cancelled by the job time limit, no test failure.**
- The `checks` job has `timeout-minutes: 60`. The run started at 07:19:24 UTC and was cancelled at 08:19:39 UTC.
- At cancellation pytest had executed 3,191 of 3,218 collected tests: **3,190 passed, 0 failed, 0 errors, 1 skipped**. The skip is the known hardware-dependent `test_cp2b1_fit_v11.py::...[SkylakeX-AVX512F]` on an AMD EPYC runner, as in CI 188.
- The 27 tests not reached (the end of `test_ui_edge_refine.py`, `test_ui_polish.py` and `test_your_view_persistence.py`) all passed locally: 43 tests across those three files.
- *Cause:* the CP7 test files add about 8.4 minutes. Browser journey 172 s, CP7.3 integration 155 s, CP7.2 PostgreSQL 86 s, CP7.1 PostgreSQL 82 s. The test phase took 58.7 minutes, against about 55 minutes for the whole of CI 194 (3,054 tests), which leaves no margin within 60.
- *Proposed fix (needs owner approval as a CI configuration change):* raise `timeout-minutes` from 60 to 75, as the limit was raised from 40 to 60 before (see the comment in `ci.yml`). Then run one complete CI again against the same code. No test is skipped or weakened.

**CI timeout raised from 60 to 75 minutes (owner-approved, 2 Dec 2026).** The reason is recorded in `ci.yml` beside the setting: the evidence from CI 195 above. No test was removed, skipped, weakened or shortened, and no other CI or infrastructure change was made. One complete CI run follows against the CP7.3 code with this change.

**CI 196 (`46841124933`, tested commit `171bb38`): passed.**
- `171bb38` is the CP7.3 code of `9cd1e61` plus only the approved 75-minute time limit and its documented reason.
- **3,218 collected, 3,218 passed, 0 failed, 0 errors, 0 skipped.** The hardware-dependent kernel test ran on this run's Intel Xeon runner.
- Test step 53 min 28 s (pytest 3,208 s); job 54.8 min (08:25:27–09:20:14 UTC).
- Lint, formatting and the clean schema migration passed.
- No pytest warnings. The only warnings are Node.js deprecation notices (`punycode`, `url.parse`) from the CI setup tooling.
- Slowest tests: the CP3A integrated journeys (134 s); the CP7.3 computer-only, mixed and void lifecycle (122 s); the CP6 browser journey (97 s); the CP7.2 portfolio browser journey (92 s setup plus 78 s).
- **CI 196 is the new accepted full-CI baseline candidate**, subject to owner acceptance; CI 194 is the previous one.

### 15.103 CP7.3 formally accepted; CP7 closed in its entirety; CI 196 the accepted baseline (owner, 2 Dec 2026)

**Acceptance.**
- The owner independently reviewed CI 196, its raw test logs and the associated commits.
- **CP7.3 is formally accepted, and CP7 (Computer Opponents and Portfolio Sharing) is closed in its entirety.**

**Accepted full-CI baseline: CI 196** (`46841124933`, tested commit `171bb38`).
- 3,218 collected and passed; 0 failed, 0 skipped, 0 errors.
- Test step 53 min 28 s; job 54.8 min.
- It supersedes CI 194 (`46710574790`, `d62bece`, 3,054 passed) as the accepted baseline. CI 194 remains preserved as earlier accepted evidence.

**Preserved evidence:**
- CI 195 (`46831692819`, `9cd1e61`): cancelled at the 60-minute job limit with 3,190 passed, 0 failed and 1 hardware skip;
- the owner-approved CI time limit increase from 60 to 75 minutes (`171bb38`; reason recorded in `ci.yml`);
- every earlier CP7 commit and acceptance record:
  - CP7.0: `850008d`, `57b4056`, `584994d`, `65be7f4`;
  - CP7.1: `8039094`, `c380869`, `8403b71`;
  - CP7.2: `4cbe1e0`, `f8714c1`, `247c987`, `e20b35e`, `bd2cbda`, `c5a754e`;
  - CP7.3: `9cd1e61`, `3bb695f`, `171bb38`, `ce2d33e`.

**CP7 acceptance criteria: all satisfied.** No mandatory CP7 engineering work remains.
- **Design:** CP7.0 accepted (`584994d`).
- **Backend:** CP7.1 accepted (registry, engine, provisioning, runner, timing, retries, audit, reconciler step, CLI).
- **Leaderboards and sharing:** CP7.2 accepted (identification and counts, portfolio access service, `app_0012` consent, confirmed list, portfolio card, sharing switch, visual refinements).
- **Integrated verification:** CP7.3 accepted (matrix §15.102, both production fixes, CI 196).

**Accepted limitations (unchanged):**
- the residual interval between the computer window check and confirmation (CP7.1);
- no separate close button for a displayed portfolio;
- a portfolio already rendered stays visible until refreshed or replaced after consent revocation;
- the tick and lifecycle tests satisfy the computer timing rule through the runner's window check (the rule itself is covered by the CP7.1 timing tests);
- CI duration is now about 55 of the 75 minutes allowed.

**Deferred enhancements and future operational requirements (preserved):**
- historical strategy attribution for any future strategy version (`future_enhancements.md`);
- the optional participation controls listed as not required in the CP7 design §0.2;
- the F5 real-human participation reporting requirement and the F4 decision (`phase6c6_implementation.md` §13.16), deferred to Phase 6;
- real hosted Supabase Auth and production operations checks, which remain Phase 6 (F3 and onwards) obligations.

**Remaining Phase 8 work:**
- CP4B, the European live validation (planned for 7 Dec 2026, separately authorised; both European research switches stay disabled until then);
- CP4C, the final Phase 8 integrated acceptance gate, incorporating CP7.
- Phase 9 (Lucy) and Phase 6 resumption each require separate approval.

