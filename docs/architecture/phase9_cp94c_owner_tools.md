# Phase 9 CP9.4-C: read-only owner, Weekly Challenge, portfolio and Your View tools

Status: **formally accepted (owner, 4 Dec 2026, P9-CP94C-FINAL-ACCEPT; CP9.4 overall P9-CP94-FINAL-ACCEPT).** Final CI baseline: run #201 (ID 47297408143) on `5a53906`, 3,653 passed, 0 failed, 0 skipped, 0 errors. Historical evidence: run #200 on `081f887`, 3,642 passed.
(owner authorisation 4 Dec 2026, P9-CP94C-PLAN-ACCEPT, decisions D-C1 to D-C8).
Starting point: HEAD `d9d2101` (CP9.4-B formally accepted), migration head `app_0013`.

> **Amended (CP9.5-F2, 6 Dec 2026, P9-CP95F-F2-IMPL; local, awaiting review).** A seventh read-only operation, `research_summary(run_id)`, returns the `research.summary/1` of one of the owner's sealed runs under the same entitlement, contexts, read-only binding and ownership rules as `compare_with_research`. Record: [`phase9_cp95f_design.md`](phase9_cp95f_design.md) section 24.

Package: `src/diski9/owner_tools/` (`tools.py`, `adapters.py`, `compare.py`).
Tests: `tests/backend/test_backend_owner_tools.py` (PostgreSQL),
`tests/test_owner_tools_isolation.py` (imports, source rules, pure comparison).

## 1. Purpose and scope

Six typed, bounded, personality-neutral tools that let an assistant read the trusted
principal's **own** Weekly Challenge data and compare it with sealed research. They return
the CP9.4-A `ToolResult` envelope (`ok`, `unavailable`, `ambiguous`, `not_found`,
`refused`; internal provenance excluded from `model_view`).

| Tool | Returns | Reuses |
|---|---|---|
| `challenge_overview(round_code=None)` | Round identity, versions, original and latest edition, the owner's draft and entry state | `rounds.current_round` / `get_round`, `drafts.get_draft`, `entries.get_entry`, adapters |
| `edition_fixtures(round_code=None, edition=None, fixture_id=None)` | A published edition's frozen fixtures, frozen starting point (State A/B/none with its Your View stamp) and frozen reference prices; at most 60 fixtures, truncation disclosed | `snapshots.CACHE.by_id` (fingerprint-checked), `your_view.frozen_context` |
| `my_selections(round_code=None)` | Draft (draft context, editability, the edition it was saved against), entry state and bounded history, the current confirmed submission at **its own** frozen edition with copied odds and probabilities, and any recorded Your View per position | `get_draft`, `get_entry`, adapters (`current_submission`, `submission_views`) |
| `my_portfolio_review(round_code=None)` | The existing review of the draft against the latest edition, and the analytics recorded with the current submission | `review.review_portfolio`, adapters |
| `my_your_view(fixture_id, view_context="round"\|"live", round_code=None)` | Status, stored and current baseline identity, stored relative adjustments (Match Context, the four factors, manual), derived absolute goals | `your_view.get_your_view`, `saved_goals` |
| `compare_with_research(run_id, round_code=None, edition_basis=None)` | A sealed run (original and approved revisions) side by side with the owner's live view and, for a round, the edition baseline and the owner's round view | CP9.4-B `run_scenario`, `get_your_view`, `frozen_context`, adapters |

Not in scope (unchanged): creating, editing, submitting or deleting anything; applying
proposals; changing Your View, selections, editions, snapshots or submissions; other users'
shared portfolios; what-if portfolio calculations; ingestion, refreshes, API-Football or any
provider; grants, roles, migrations; UI; production.

## 2. Security architecture (D-C1, D-C2, D-C3; CP9.4-B section 6)

* **Separate package (D-C1).** `owner_tools` may import backend services;
  `football_tools` stays backend-free and provider-free (tested: importing it loads no
  `diski9.backend`, `diski9.owner_tools` or `httpx`).
* **Trusted execution context.** `OwnerTools(engine, principal, *, context, store=None,
  include_development=False, research_db_role=None)`. The CP9.4-B `ExecutionContext` is
  mandatory (no default) and fixed at construction; only `conversation` and
  `post_seal_workflow` may construct the tools. `original_research` (or any other value)
  raises `OwnerToolsRefused`, whatever the fixture, round, run or reveal history. All
  attributes are frozen; the context and entitlement are re-checked on every call.
* **Trusted principal and entitlements (D-C3).** A server-built `Principal` only (a bare
  user id is refused). It must hold the `lucy.research` feature (`require_feature`) and the
  existing `PERSIST_OWN_ANALYSIS` capability (`authorize`). No new entitlement.
* **No model-supplied identity, context or SQL.** The model-callable parameters are exactly
  `round_code`, `edition`, `fixture_id`, `view_context`, `run_id`, `edition_basis` (tested),
  each validated and bounded (round codes by pattern, editions 1–1000 or
  `original`/`latest`, positive fixture ids, UUID run ids). `view_context` selects the Your
  View analysis context (`round` or `live`); it is not an execution context.
* **Owner isolation (D-C2).** App-table RLS is permissive for `diski9_app`, so private
  isolation is the application layer's: the existing owner-filtered services, and narrow
  adapters that apply the same rules. Research runs are read through the CP9.2 repository,
  whose RLS is per user, and the owner check is repeated. Other users' runs return
  `run_not_found`; their drafts, entries, submissions and views are simply not visible.
  **CP9.10 review item:** the permissive app-table RLS architecture must be reviewed before
  public deployment (recorded as P9-CP910-RLS-REVIEW; no policy change now).
* **Development rounds** follow the deployment's existing visibility rule
  (`include_development`, as `app.challenge.persist.Backend`); hidden rounds are
  `round_not_found`. Unpublished (`draft`) rounds are never shown.

### 2.1 Database-level read-only enforcement

The engine passed in is bound to `engine.execution_options(postgresql_readonly=True)`.
psycopg then opens **every** transaction on every connection these tools use as
`READ ONLY` - the adapters' own queries, every reused service (`get_draft`, `get_entry`,
`review_portfolio`, `get_your_view`, rounds and snapshots) and the CP9.2 research repository
(its `transaction()` included). PostgreSQL refuses any write with
`ReadOnlySqlTransaction`. The option is per checkout, so the shared pool's application
connections are unaffected (tested). The reused readers also issue
`SET TRANSACTION READ ONLY` themselves. No shared service was changed.

Additional safeguards (not substitutes): every SQL statement the six tools send in both
permitted contexts is recorded and asserted to be a read on a read-only connection (no
`INSERT`/`UPDATE`/`DELETE`/DDL, no row locks); row counts, versions and timestamps of drafts,
Your View, entries, entry events, submissions, `submission_views`, editions, research runs
(including `revealed_at`) and revisions are unchanged; source rules forbid `transaction()`,
raw SQL text, write helpers and row locks in the package.

### 2.2 No reveal, no market comparison, no provider

`compare_with_research` uses the CP9.4-B `run_scenario` only (no prices). No owner tool calls
`market_comparison` or `reveal_market`; a reveal attempted over the tools' engine is refused
by the database (tested). `httpx` is loaded only through the existing Supabase Auth backend
dependency (`diski9.backend.auth.provider` is the only importer, tested with an import hook);
the API-Football client, ingestion, jobs, Dash/app and CLI are never loaded, and any HTTP
send during the PostgreSQL tests fails them.

## 3. Narrow adapters (`adapters.py`)

* `round_by_code` - published rounds only; development rounds per deployment visibility.
* `editions` - the round's editions in order (public), bounded to 50 with the latest always
  kept, read-only (unlike `services.editions.editions`, which opens a read-write
  transaction).
* `current_submission(conn, user_id, round_id)` - the owner's **current** confirmed
  submission with its frozen edition, joined through the owner's entry (entry user, round
  and current pointer; submission entry, round and user; snapshot of the same round).
* `submission_views(conn, user_id, round_id)` - **the first reader of
  `app.submission_views` (D-C7)**: the rows of that same owner-derived submission, joined
  back through submission and entry to the owner. It takes **no submission identifier**;
  possession of an id never establishes authorisation (tested). Nothing is written to the
  table, its records or the submission writers.

Every adapter executes `select()` statements only (tested by AST).

## 4. Live and frozen baselines (D-C5)

Two contexts are kept apart and never merged, translated, rebased or applied:

| | `live_research` | `challenge_edition` |
|---|---|---|
| Baseline | The sealed run's own baseline (live research baseline at the research reference time) | The selected edition's frozen starting point: the Goal Model goals frozen with it (State A), its frozen market-implied fit (State B) or none (State C) |
| Owner view | The live Your View for the fixture | The round Your View (its stored stamp and relative adjustments) |
| Proposals | Original and approved revisions (D-C8) | The same proposals, compared on the edition's terms |

**Your View.** Stored values are relative adjustments plus the stamp of the baseline they
were made against. Absolute goals are **derived** with the existing `saved_goals` (the Match
Lab arithmetic) and labelled `derived: true, persisted: false`. Statuses `active`,
`preserved`, `incompatible` and `none` are reported as the service resolves them; an
incompatible view's numbers are withheld (as the service withholds them) and it never enters
a comparison; a preserved view stays on its original baseline. The live stamp is the Match
Lab's model-context stamp computed from the CP9.4-A live baseline (`GOAL_MODEL_VERSION|…` for
State A, the fit stamp for State B); with no live baseline (State C now), the stored live row
is read under the service's own preservation rule (shown `preserved`, never rebased).

**Side-by-side report** (per side, as 2-decimal values, each with its own identity):
frozen edition start; owner's saved baseline; owner's derived saved goals; research start;
research adjusted; baseline drift (research start − edition start); owner baseline vs
edition (reported on its own, never attributed to judgement); total difference (research
adjusted − owner saved goals); and a decomposition that sums exactly:

* with an edition: `baseline_drift` + `edition_vs_owner_saved_baseline` +
  `comparable_adjustments` + `owner_manual_adjustment` + `rounding_and_limits`;
* without one (live): `baseline_difference` + the same last three parts.

`comparable_adjustments` covers the five comparable categories (Match Context and the four
factors). The owner's **manual** adjustment has no research counterpart: it is shown
separately (`comparable: false`) and enters only as `owner_manual_adjustment`; it is never
mapped into a research category. `rounding_and_limits` is the residual from the Match Lab's
per-step rounding and the 0–10 clip, so nothing is hidden.

**State labelling.** State B (or any market-implied stamp) is labelled market-anchored with
the CP9.4-B wording. State C research is qualitative only: no numerical comparison is
produced; the owner's views and the edition baseline are still described.

## 5. Compatibility is not application (owner section 5)

Each comparison reports:

* `baseline_matches_edition` - **conservative** (State A baseline identity refinement,
  P9-CP94C-IDENTITY): `true` only for a verified identity match, `false` only for a verified
  identity mismatch, `null` whenever identity cannot be verified or a baseline is unavailable;
* `baseline_match_status` - `verified_match`, `verified_mismatch`,
  `unverified_numerically_equal`, `unverified_numerically_different` or `unknown`;
* `starting_goals_equal` - descriptive only: whether the rounded starting goals agree, or
  `null` unless both starting points exist; it never establishes identity;
* `owner_baseline_matches_edition` - the owner's recorded Your View stamp against the
  edition's stamp (both recorded or computed from recorded data; unchanged);
* `reviewable` - a meaningful side-by-side exists (an owner view or an edition baseline);
* `application_supported` - **always false** in CP9.4-C, with the note that a matching
  baseline is a compatibility check, not permission to apply anything.

**Research baseline identity.** State B runs seal their market-implied fit stamp
(`identity: recorded`); its fit identity covers the exact input probabilities and the live or
frozen context, so a live research fit never artificially matches a frozen edition fit.
Sealed State A runs record **no Goal Model version** (the sealed fields hold the baseline
goals and probabilities, the input fingerprint, `methodology_version` - a hash of the
methodology text - and `policy_version`; the screener engine version is internal tool
provenance only). They are therefore reported as `identity: unverified`, `stamp: null`,
`goal_model_version_at_research: null` with
`goal_model_version_unavailable_reason: not_recorded_in_sealed_run`. A stamp built with the
current Goal Model version is kept only as `descriptive_stamp`, with
`descriptive_stamp_goal_model_version` and a note that it is not the run's recorded identity;
it is never used to establish identity. The historical version is not inferred from stored
probabilities, rounded goals, timestamps, `methodology_version`, `policy_version` or the
current constant. A Goal Model upgrade therefore cannot give an older run a new identity or a
positive match with a newer edition that happens to have equal rounded goals (tested with a
simulated upgrade to 1.2). The side-by-side numerical review is identical whatever the
identity status. Sealed records, fingerprints and provenance are unchanged.

Application eligibility, editability, edition compatibility, verified model-version
provenance and explicit owner approval are CP9.7; recording the Goal Model version for new
State A runs is a CP9.5 planning investigation (P9-CP95-GMV-PROVENANCE).

## 6. Edition identity and historical integrity (owner section 6)

Every edition reference carries `edition`, `snapshot_id`, `as_of`, `fingerprint`, `context`,
`is_original`, `is_latest` and `latest_edition`. Contexts:

* `original_published_edition` (edition 1);
* `latest_edition` (the edition the builder, review and confirmation use now);
* `requested_edition` (an explicit historical edition);
* `draft_context` (the draft, with the edition whose fingerprint it was saved against, and
  `reviewed_against: latest_edition`);
* `submission_frozen_edition` (the edition frozen with the confirmed submission).

Defaults, always returned with the resolved identity:

* `edition_fixtures(edition=None)` → the latest edition (edition 1 for a round with one);
* `compare_with_research(edition_basis=None)` → the submission's frozen edition when the
  owner has an active confirmed submission, otherwise the latest edition;
  `edition_basis: "submission"` without one is `unavailable` (`no_active_submission`), never
  a substitute;
* `my_your_view` (round) reports the baseline edition the service compares with (latest for
  rolling rounds, the published edition otherwise).

A submission on an older edition is never shown against the latest edition;
`newer_edition_available` is reported instead. Withdrawn entries have no active submission
(`active: false`, `submission: null`, history shows the withdrawal). Recorded figures
(`p_recover_*`, `expected_gross_*`, `max_gross`, `inputs_hash`, config, calculation, model
and rules versions) are labelled `recorded_at_submission` and never recalculated (D-C6). Where
no Your View was recorded at submission (historical rules, or a fixture not selected), the
tools say so (`recorded: false` with the reason) and never reconstruct it from current views.

## 7. Worked examples

These come from the PostgreSQL tests; see the CP9.4-C report for a captured run.

* **State A, live and frozen.** Edition 1 froze 1.40/1.05; the owner's round view adds home
  Squad −0.10 and manual +0.05 (derived 1.35/1.05, active); the sealed research baseline is
  1.32/0.94 with home Squad −0.15 (1.17/0.94). Home: drift −0.08; owner baseline vs edition
  0.00; total −0.18 = drift −0.08 + 0.00 + comparable −0.05 + manual −0.05 + rounding 0.00.
  Squad: owner −0.10, research −0.15, difference −0.05; manual: owner 0.05, research none, not
  comparable. `baseline_matches_edition: null`, `baseline_match_status:
  unverified_numerically_different`, `starting_goals_equal: false`,
  `application_supported: false`.
* **Equal goals, non-editable (unverified).** The edition froze the same rounded goals as the
  research baseline and the owner's rolling submission is final: drift 0,
  `starting_goals_equal: true`, but `baseline_matches_edition: null` with
  `unverified_numerically_equal` (State A identity is not sealed), and
  `application_supported: false`.
* **Simulated Goal Model upgrade.** Run sealed under 1.1, edition frozen under 1.2 with equal
  rounded goals: `goal_model_version_at_research: null`, `descriptive_stamp` labelled with
  1.2, `baseline_matches_edition: null`, numbers unchanged, sealed record unchanged.
* **Rolling submission on an older edition.** Confirmed on edition 3, edition 4 published
  afterwards: the submission, its recorded view and the default comparison all use edition 3
  (`is_latest: false`, `latest_edition: 4`); `edition_basis: "latest"` and `"original"`
  select 4 and 1 explicitly.
* **State B.** Edition and research baselines are both market-implied with different fit
  identities: labelled market-anchored, `baseline_matches_edition: false`
  (`verified_mismatch`, two recorded identities), decomposition sums
  exactly.
* **State C.** Qualitative research: no comparisons; the edition has no frozen baseline
  (`source: none`).

## 8. Tests

* PostgreSQL (`test_backend_owner_tools.py`, 22 after the identity refinement): construction (missing, invalid and
  `original_research` contexts; missing feature; missing capability; bare user id; frozen
  attributes); parameter surface; per-call re-checks; original research across fixtures after
  a reveal on another run; overview and original/latest/historical edition selection with
  frozen stamps for States A/B/C and price labels; development visibility; submission on an
  older edition with recorded provenance and recorded analytics equal to the stored row;
  `submission_views` ownership (other user sees nothing; no id parameter); withdrawn entry and
  missing provenance without reconstruction; locked round and non-editable draft; Your View
  active/preserved/incompatible/none and derived goals equal to `saved_goals`; live view
  including no live baseline; State A live and frozen comparison with exact decomposition and
  unchanged records; matching stamp in a final submission; submission vs latest vs original
  basis and `no_active_submission`; State B market-anchored; State C qualitative only;
  original and approved revisions only (pending and declined excluded); other users' runs and
  invalid requests; database refusal of writes through the tools' engine (a reused writer, a
  raw statement and the CP9.4-B reveal); all six tools in both contexts issue only reads on
  read-only connections and change nothing.
* Offline (`test_owner_tools_isolation.py`, 23 after the identity refinement): import isolation with the precise `httpx`
  importer; `football_tools` stays backend-free; source rules; adapters execute only
  `select()`; personality-neutral text; the worked example; owner baseline offset; matching
  stamp without permission; clipping and rounding in the residual; market-anchored labels;
  unusable and preserved views.

## 9. Decisions and deviations

* D-C1–D-C8 implemented as approved.
* `my_your_view`'s analysis-context parameter is named `view_context` (not `context`) so it
  cannot be mistaken for an execution-context override.
* In rolling rounds the Your View service resolves a fixture with no current baseline (so a
  preserved view stays readable); the tool reports it with `current_baseline_stamp: null`
  rather than refusing. Historical rounds refuse (`no_frozen_baseline`).
* State C comparisons still describe the round context (edition baseline `none`, the owner's
  view) with an empty comparison list.

## 10. Dependencies and deferrals

* **CP9.5:** evaluate how assistants explain frozen vs live baselines, preserved views,
  derived goals and stale data; the CP9.4-A/B carry-forwards remain.
* **CP9.6:** register and dispatch these tools for conversations only; the research worker
  receives no owner, analytics or market tools; execution contexts come from trusted
  orchestration; worker and application credentials stay separate; isolation holds after
  reveals on other fixtures.
* **CP9.7:** application or translation of proposals, the proposal card, round editability
  and edition compatibility rules, explicit owner approval, and the D-4 Match Lab work.
* **CP9.10:** security review of the permissive app-table RLS architecture before public
  deployment (P9-CP910-RLS-REVIEW).
* Deferred: what-if portfolio analytics with current views or prices; other users' shared
  portfolios; portfolio history beyond entry events.
