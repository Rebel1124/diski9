# CP9.7 Stage 2d: edition parameter provenance and consolidated Workstream A validation

*13 Dec 2026. Local implementation and validation. Authorised by P9-CP97-2D-AUTH; implemented as P9-CP97-2D-IMPL; **formally accepted and closed by the owner (P9-CP97-2D-ACCEPT, §13), together with offline Workstream A**. Workstream A is complete for offline implementation and deterministic integration validation; live Lucy behavioural acceptance and CP9.7 final acceptance are not complete. Production Lucy Your View application remains disabled.*

**Authorities:** Stage 1 design (D.7) and addendum C.2 (K-7, P9-CP97-EDITION-PARAMS); Stage 2a record §8.4 (deferred PostgreSQL and browser coverage); Stage 2c record and decision D-3 (authenticated reload and stale-tab validation); Stage 2c+ record §12; the owner's Stage 2d instruction §§1–28.

## 1. What changed

| Area | Change |
|---|---|
| Edition provenance (K-7) | `RoundSnapshot.model_params` (outside the fingerprint) records, per independently modelled fixture, the `params_hash` of the Screener payload the live builder actually used. `edition_params_hash()` applies the accepted rule; `store_snapshot` writes the result to the existing nullable `round_snapshots.params_hash` at INSERT and an internal diagnostic to `feasibility.diagnostics.params_hash_provenance`. No migration. |
| Correction (Stage 2c defect) | `lucy.registry._validate` gains a strict array case (`_array_ok`). Without it every `propose_your_view` call through the turn engine was refused (§6). |
| Comments | `owner_tools.compare.model_configuration` docstring and the `adapters.editions` comment no longer say the field is never written. |
| Tests | 6 new files (§7). No existing test or expectation was changed. |

Files: `src/diski9/challenge/roundsheet.py`, `src/diski9/backend/services/snapshots.py`, `src/diski9/lucy/registry.py`, `src/diski9/owner_tools/compare.py`, `src/diski9/owner_tools/adapters.py`; tests listed in §7.

## 2. Edition parameter provenance (K-7)

**Source.** `build_live_snapshot` reads each fixture's cached Screener payload. For a fixture whose `goal_model.available` is true (State A, an independent Goal Model estimate) it records `goal_model.params_hash` from that payload, exactly as stored. State B (market-implied) fixtures have no available Goal Model and are never recorded. The current configured constant `gm.params_hash()` is never consulted.

**Rule** (`edition_params_hash`), over fixtures that contributed offers to the stored edition and were independently modelled:

| Situation | `params_hash` | Diagnostic `status` |
|---|---|---|
| One verified value (16 lowercase hex) | that value | `recorded` (+ fixture count) |
| Any such fixture missing or malformed | null | `missing` (+ count) |
| Two or more values | null | `conflict` (+ value count) |
| None such (all State B or no model) | null | `not_applicable` |
| Edition without recorded payload provenance (demonstration, reloaded) | null | `missing` / `not_recorded` |
| Mixed State A and State B | the State A value | `recorded` |

Contributing fixtures are recomputed from the edition actually stored, so `restrict_competitions` / `restrict_to_universe` (which carry the dictionary through `dataclasses.replace`) cannot let a dropped fixture's parameters count.

**Worked examples** (tests):
- Real payloads (offline store): fixtures 9001 and 9002 modelled, only 9001 priced → `d85a3cea30e6bc9d`, 1 fixture; 9002 does not count.
- Payloads rewritten to the Goal Model 1.0 parameters → the edition records the 1.0 hash, not the configured 1.1 hash.
- One payload's hash removed → null, `missing`.
- Synthetic: uniform `1111…` → recorded; one `2222…` → null, `conflict` (2 values); `{}` → null, `not_applicable`; three State A fixtures `2222…` with the rest State B → `2222…`.

**Distinctions preserved.** Goal Model version (`round_snapshots.model_version`, unchanged), parameter identity (`params_hash`), Screener engine version (cache rows), edition identity (fingerprint, edition number) and frozen fixture/market values are unchanged and separate. The Goal Model version-bump rule for formula changes is unchanged.

## 3. Historical editions and contracts

- Only newly stored editions receive a value; there is no UPDATE path and none was added. A previously published edition keeps its null, fingerprint and stored row exactly (PostgreSQL test compares the whole row before and after five later editions).
- The fingerprint excludes the field: the same candidate with and without provenance has the same fingerprint, offers, model version and load/verify round-trip.
- No migration, backfill, payload rewrite, recalculation or market substitution; the publication contract and guard triggers are unchanged.
- Compatibility: `owner_tools.compare.model_configuration` now reports `verified_same_parameters` / `verified_different_parameters` for new editions against recorded State A research; historical editions stay `edition_parameters_not_recorded`; State B stays `not_applicable`.
- Probabilities, selections, stakes, portfolio calculations and settlement read none of this field.

## 4. Authenticated Your View application (D-3)

**Environment** (`test_backend_cp97_stage2d_browser.py`):
- Disposable PostgreSQL (`/tmp/pg2c`, `diski9_2c_test`) behind the fail-closed guard (database, port, data directory and socket verified before every run); migrations including `app_0016` applied by the existing harness to that database only.
- A synthetic account signs up and onboards through Diski 9's own sign-in pages, session cookies and CSRF (`AuthRuntime`) with the existing in-memory test identity provider (`FakeProvider`): no Supabase, no network, no real credentials. Every browser request runs as that session's principal (`current_principal`). The account is made owner through the existing privileged functions.
- `DISKI9_LUCY_YOUR_VIEW_APPLY=1` is set only in the pytest process (`monkeypatch`, removed after the test); `create_app` then builds the **production** desk: `PostgresApprovalRecorder`, `SharedProposalBook`, `lock_run` (asserted).
- Research: the offline demonstration investigation (scripted transport) stored in PostgreSQL for that account; Lucy's conversation is a scripted offline model that calls `propose_your_view` as a live model would.

**Journey, all in one authenticated browser context:**
1. Match Lab open on the existing saved Your View (version 1) — kept as the stale tab.
2. In Lucy's workspace the owner types "Apply your research to my view, just the squad and fitness areas."; Lucy's tool prepares the card; the deterministic preview shows (no "xG", no versions).
3. Two rows unticked (rebuilt on the server): one row ticked. Database checked at this point: version unchanged, no approval record.
4. Apply → receipt "Your View is updated … Open in Match Lab".
5. Database: version 2; squad home −0.15 (the ticked row); squad away +0.10 and fitness home −0.05 kept (unticked); tactics away +0.12 kept (untouched); Section D `{home 0.03, away 0}` kept; exactly one approval record (run, research source, selected slot, versions 1→2, the validated baseline stamp); the shared proposal `consumed`.
6. Duplicate of the same approval through the authenticated service path → `repeated`, the original receipt; no new version or record.
7. Stale tab saves its old version → "Your View for this match was changed in another tab or on another device, so this change is not saved"; database unchanged, still one record.
8. Reload of that tab and a fresh visit both show the approved view.
9. No research job was started and no research or reassessment usage was added; the only new usage rows are the chat turn's own reservation and settlement from the offline scripted model.

**State A, B and C** (`test_backend_cp97_stage2d_states.py`, production desk on PostgreSQL with real sealed runs): State B (`B_fresh`) applies with exact preview values, untouched values and Section D preserved, a record with `baseline_state = B`, the fit identity stamp and no parameter hash; a moved market is refused (stale, nothing written). State C is refused as words only with no record. State A without recorded Goal Model identity is refused (`unverified_legacy`). State B Match Lab presentation (Probability Difference and Estimated EV as a subjective comparison, not an independent edge) is unchanged from Stage 2b and covered by its suites; exhaustive refusal coverage stays in the Stage 2c/2c+ suites.

**Explicit approval and no unintended writes:** proposing, previewing and selecting wrote nothing (asserted mid-journey); conversational agreement and cancellation writing nothing remain covered by the existing Stage 2a guard-14 and Stage 2c dismissal tests; only Apply wrote, and the record exists only for that application. Lucy's registry still has no Your View write tool.

## 5. Stage 2a on PostgreSQL and the reuse notice

**Discussion history and guard** (`test_backend_cp97_stage2d_history.py`): rounds written and read back through the production judgement repositories on the web role; history derived exactly as `JudgementDesk.view` does; drafts through the production validator. Covered: first substantive argument allowed; history values read back (−0.05 → −0.10, as offline); an unlabelled repeat and a "clarification" with no substantive reason refused; a labelled new consideration allowed; a legitimate unresolved settlement allowed; settlements without rationale or value refused; a second settlement after one Lucy assessed without moving refused; a fully agreed effect refuses a settlement and an unlabelled repeat but reopens for new evidence, a new consideration or a magnitude argument; two new points on the same area and team share one history and the second is eligible only when stated as a new consideration. Every refusal leaves the judgement rounds and the usage ledger unchanged (refused before any reservation or dispatch); the thread's hashes and the sealed research are unchanged.

This is structural evidence. It is not evidence of semantic novelty detection or of Lucy's live behaviour (accepted limitations: structure not novelty; drift within Small not blocked; shared history per area and team).

**Research reuse notice** (browser, same authenticated journey): with the research instructions changed (methodology identity patched in the test process only), the research panel shows the approved note verbatim; the earlier sealed research remains available and discussable (`research_instructions = earlier`, same run id, record hash unchanged); no research job or usage was started; the existing explicit fresh-research control is unchanged.

## 6. Defect found and corrected

**Stage 2c: `propose_your_view` could never prepare a card in a real conversation.** The registry's strict argument check had no case for `array`; the tool's required `areas` argument is an array, so every call through the turn engine (web process and worker) returned `invalid_arguments` ("invalid value for areas"). Stage 2c's tests called `LucyService.propose_your_view` directly, bypassing the registry; the Stage 2d authenticated journey is the first test that drives the tool through a turn. Production impact: none (the application path is disabled and the live session has not used the tool), but live acceptance would have failed.

Correction (narrow, within Workstream A): `_array_ok` accepts only an array of strings from the item enum, without repeats and within `maxItems`; all other rules unchanged. `tests/test_cp97_stage2d_registry.py` (13 tests) fails 4 cases without the correction and passes with it, and confirms invalid arrays and the other argument rules are still refused.

## 7. Validation (actual)

**New tests:**

| File | Kind | Result |
|---|---|---|
| `tests/test_cp97_stage2d_edition_params.py` | offline (rule, real payloads, compatibility) | 9 passed |
| `tests/test_cp97_stage2d_registry.py` | offline | 13 passed |
| `tests/backend/test_backend_cp97_stage2d_editions.py` | PostgreSQL | 2 passed |
| `tests/backend/test_backend_cp97_stage2d_history.py` | PostgreSQL | 5 passed |
| `tests/backend/test_backend_cp97_stage2d_states.py` | PostgreSQL | 3 passed |
| `tests/backend/test_backend_cp97_stage2d_browser.py` | PostgreSQL + authenticated browser | 1 passed |

**Consolidated Workstream A regression:** see §8.

**Not run:** the full offline suite, the full PostgreSQL suite, integrated CI, any live or paid call.

## 8. Consolidated Workstream A regression

Composition, chosen from the dependency structure (Lucy, research, judgement, Your View, editions and their consumers); suites unrelated to Workstream A (settlement, championships, leaderboards, scheduler, ops, accounts) were excluded.

| Set | Files | Result | Time |
|---|---|---|---|
| Offline: Stage 2a/2b/2c/2d; Lucy core, UI, research, judgement, worker, finance, history, S3 and enhancement suites; Model Signal, Power and Tempo UI and Match Lab stages; CP9.5 D/E/F1–F4 and identity boundary; all match-research suites; research reuse, service, budget workers, grounding; owner-tools isolation; Phase 8 identity, R2 membership, Option 1B, CP2B.2; configuration guard; Goal Model | 50 | **1,426 passed**, 0 failed, 0 skipped | 4 min 8 s |
| PostgreSQL (disposable cluster, guarded): Stage 2c+, Your View apply and browser, the four Stage 2d files, migrations, upgrade paths, match research, judgement, conversations, Your View, Lucy owner tools, owner tools, research authorisation and budget, CP9.6 S3, CP9.5-D, C3-M settlement, Phase 8 R2 editions and migration, rounds, identity, R3, prepare, R4-C, runtime role, R5 Match Lab browser | 29 | **422 passed**, 0 failed, 0 skipped | 3 min 31 s |

No failures, no new skips, no existing expectation changed. The overlapping Stage 2c+ ten-run stress validation was not repeated (its evidence stands).

## 9. Disposable environment and activation

- Every PostgreSQL run went through the guard; the harness migrated only `diski9_2c_test` (and its own temporary `diski9_upgrade_test` on the same cluster for the upgrade-path tests).
- The activation flag existed only inside the pytest process during the browser test; it was never written to any environment file or configuration. The test server is shut down in `finally`; the disposable cluster is stopped after validation.
- Production remains disabled. Activation prerequisites outstanding: owner acceptance of Stage 2d; a separately authorised `app_0016` migration on the real database; owner authorisation of the flag.

## 10. Limitations and outstanding

- Accepted and unchanged: the worker-local in-flight reassessment signal (CP9.10 review); the external baseline protected by the stamp, not locked; structural (not semantic) repeat guard; drift within Small; shared per-area history.
- Duplicate application was exercised through the authenticated service path (`apply_your_view`), not by a second browser click (the button is removed after applying); the concurrent duplicate is covered on PostgreSQL in Stage 2c+.
- Responsive widths were not repeated (no interface change in Stage 2d; Stage 2b/2c coverage stands).
- Outstanding for CP9.7: live collaborative flexibility, conviction, recognition of new arguments within a shared history, resistance to repeated pressure and drift, distinguishing the saved view from the latest assessment in conversation, live use of the proposal tool, the targeted research run, Workstream B, the final integrated CI and final acceptance.

## 11. Match Lab summary ribbon refinement (owner, 13 Dec 2026)

Presentation only, in `src/diski9/app/assets/style.css` (ribbon rules `.lab-summary` / `.sum-*` only; no Python, palette or other component changed):
- Headings, values, outcome labels and probabilities use the primary foreground (`--text`) instead of teal, with the hierarchy kept by size, weight and a lower opacity for headings and labels. Model, Your View and probability sections now share one style.
- The teal *Adjusted by you* pill and its meaning are unchanged; it sits at the right on desktop and tablet and stays hidden on phones, as before.
- Sections share the ribbon width (flex items with their own minimum content width; the probabilities get twice the share), the outcomes are spaced as their own items, and sections wrap on narrower screens (on phones the probabilities take a full row).

Validation: before/after renders at 1280, 768 and 390 px for Match Result, BTTS and Over/Under 2.5, unadjusted and adjusted (State A, live guest Match Lab on offline demo data), plus State B (market-implied) and State C (not available) through the same `summary_content`. Every character and number is identical before and after; ribbon heights are unchanged; no page or ribbon overflow and no clipping; no page errors. `test_cp96_matchlab_stages.py`, `test_your_view_persistence.py` and `test_cp97_stage2b.py`: 44 passed. The Workstream A regression was not repeated (CSS only).

## 12. Effort

- Stage 2d actual: about **2.5 h active** (edition provenance 0.5 h; Stage 2a PostgreSQL 0.3 h; State A/B/C 0.2 h; authenticated journey including the registry defect 1.0 h; regression and documentation 0.5 h), plus about 8 min of unattended test execution. Within the 1–3 h allocation.

| Remaining (allocations unchanged) | Hours |
|---|---|
| 3a | 6–10 |
| 3b | 4–7 |
| 4 | 5–9 |
| **CP9.7** | **15–26** |
| CP9.8 / CP9.9 / CP9.10 | 22–36 / 22–34 / 18–28 |
| **Phase 9** | **77–124** |

The 1–3 h removed is Stage 2d's own allocation; no later allocation was reduced.

## 13. Owner acceptance (P9-CP97-2D-ACCEPT)

*13 Dec 2026.* The owner formally accepted Stage 2d and offline Workstream A, including:
- edition parameter provenance and the historical edition and fingerprint guarantees (§§2–3);
- the authenticated application, durable records, receipt replay, reload and stale-tab evidence (§4);
- the Stage 2a PostgreSQL and reuse-notice validation (§5);
- the registry array correction (§6);
- the consolidated regression: 1,426 offline and 422 PostgreSQL passed, 0 failed, 0 skipped (§8);
- the ribbon refinement: 44 targeted tests, 1280/768/390 px, no errors, clipping or overflow (§11). The two-row tablet layout and existing phone behaviour were approved.

The CSS-only refinement needed no further consolidated regression or CI.

**Workstream A status:** complete for offline implementation and deterministic integration validation.

**Not complete:** live collaborative flexibility and conviction; resistance to repeated pressure and drift; recognition of genuinely new considerations; distinguishing the saved view from the latest assessment in conversation; live use of the proposal tool; the targeted original research run; Stage 3a; Stage 3b with the Workstream B regression; the final integrated CI; formal CP9.7 acceptance.

**Accepted limitations carried forward:**
- worker-local in-flight reassessment visibility (CP9.10 review before wider access);
- external baseline protected by validated stamps, not transactional locks;
- structural-only repeated-argument safeguards;
- scripted offline tests do not establish model behaviour.

**Effort:** the ribbon refinement and closure took about 0.5 h, so Stage 2d is about 3 h in total, at the top of its allocation. Remaining (unchanged):

| Stage or checkpoint | Hours |
|---|---|
| 3a | 6–10 |
| 3b | 4–7 |
| 4 | 5–9 |
| **CP9.7 remaining** | **15–26** |
| CP9.8 | 22–36 |
| CP9.9 | 22–34 |
| CP9.10 | 18–28 |
| **Phase 9 remaining** | **77–124** |

**CI strategy:**
- Stage 3a: targeted validation.
- Stage 3b: targeted validation plus the Workstream B regression.
- Stage 4: one consolidated integrated CI run, subject to authorisation.
