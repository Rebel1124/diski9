# CP9.5-C2 preparation (read-only; live execution NOT approved)

Prepared 4 Dec 2026 (P9-CP95C2-PREP). No live client was built, no request was sent, no
credential was requested and nothing was spent. No API-Football call, ingestion, refresh
or change to stored data.

## 1. Stored fixture survey (blocker)

`research_eval.survey` was run read-only (SQLite `mode=ro`) against the only local
football store in this environment, `/home/user/diski9/data/diski9.sqlite` (the default
`database_url` of the main checkout; not a protected or production database).

| Result | Count |
|---|---|
| Research-visible upcoming fixtures (4 Dec 2026 21:45 to 31 Jan 2027 SAST) | 619 |
| State A | **0** |
| State B | **0** |
| State C | **0** |
| `statistics_not_cached` (no cached Engine estimate) | 548 |
| `baseline_invalid` (cached estimate refused) | 71 |

Competitions: Championship, Premier League, Serie A, La Liga, Bundesliga, Ligue 1,
Premier Soccer League, 1st Division (the disabled European competitions do not appear).

**Why nothing is eligible.**

* Every current cached estimate was calculated by Engine 3.0.0 with **Goal Model 1.0**
  (parameter hash `463105f660644ebf`), last on 16 Nov 2026. The current code is Goal Model
  **1.1** (`d85a3cea30e6bc9d`), so the CP9.5-A provenance check correctly refuses them
  (`baseline_invalid`); there is no fallback to State B or C by design.
* The other 548 fixtures have no cached estimate, so no baseline state can be
  determined for them (the builder stops at `statistics_not_cached`).
* The store is stale: the latest final result is from 8 Nov 2026 and the latest stored
  odds were retrieved on 17 Nov 2026. Even after a recalculation, State A evidence
  windows and any State B market fit would rest on data weeks old (stored quotes are far
  beyond the 24-hour quote age, so a genuine State B baseline is unlikely).

No baseline was manufactured, suppressed or reclassified. The 17 Premier League and
Premier Soccer League fixtures with Goal Model 1.0 caches (5-6 Dec, e.g. 1557500 Chelsea v
Liverpool, Sat 5 Dec 14:30 SAST; 1600387 Orlando Pirates v Stellenbosch, Sat 5 Dec 15:30)
are listed only to show what the store holds; none is currently eligible.

**Owner decision needed (any one):** (a) supply or authorise a current, authorised football
store (for example one refreshed by the normal Phase 8 pipeline after the CP4B validation
on 7 Dec) copied read-only into the evaluation environment; (b) authorise recalculating
the screener cache under Goal Model 1.1 in a disposable copy of the store (local
computation only, no API-Football calls; stale data limitations remain); or (c) defer C2
until fresh stored data exists. Recommended: (a) or (c).

## 2. Batch 1 proposal (provisional, pending fixtures)

Two State A, one State B, one State C, two fact-checks. Selection criteria once a
current store exists: A1 a well-covered fixture with a valid Goal Model 1.1 baseline and
likely credible team news; A2 a fixture where incremental information, persistent
absences, tactics, scheduling or double counting can be evaluated; B a genuine eligible
market-implied baseline; C a genuine qualitative-only fixture. First State A
investigation: the best-covered eligible Premier League or Premier Soccer League fixture
in the survey, approved by the owner.

**Fact-check question types (owner selects the actual questions):** (1) readily
verifiable: "Which club currently leads the [competition] table and by how many points?"
or "Who is the current head coach of [club]?"; (2) uncertain or conflicting: "Is
[player] expected to be available for [fixture]?" or "Is the claim that [club] has
[specific recent run] correct?" No current fact is assumed here.

## 3. Execution environment (proposed)

* **Code path:** the production `research_service.investigate` / `fact_check` with the
  production `OpenAIResponsesProvider` (not the spike transport), accepted settings:
  investigation `gpt-6.2-sol`, Standard tier, default reasoning, 12 searches, 6,000
  output tokens, 180 s, no retries, `store=false`; fact-check low reasoning, 3 searches,
  1,500 tokens, 45 s, no retries, `store=false`.
* **Football data:** the approved current store, opened read-only (`FootballStore`).
* **Research database:** a disposable local PostgreSQL 16 cluster in this container,
  migrated to `app_0013` with the runtime roles created (as in tests), holding one
  evaluation user. Not a protected or production database. Reservation, settlement,
  sealing and verification run through the production `PostgresResearchRepository` as
  `diski9_research` (`SET LOCAL ROLE`), so all budget rows are evaluation rows.
* **Owner identity:** `TrustedOwner(<evaluation user id>, established_by="research_session")`
  constructed by the operator; never from model output. No CP9.6 authentication,
  dispatch or production roles.
* **Isolation:** the research steps use only the research role and the read-only store;
  application-role (`diski9_app`) access is never used by research. Post-seal market
  comparison is not proposed for Batch 1; if wanted later, it runs separately after
  sealing through `ResearchAnalytics` in the `post_seal_workflow` context and never
  feeds back into the sealed record. `application_supported` stays false.
* **Retention:** each sealed record (JSON) and its evaluation report (Markdown) is
  exported after the run, with the ledger rows, for owner review; on approval they are
  committed under `docs/evaluation/c2/`. The disposable cluster is kept until the owner
  has reviewed the batch, then removed.

## 4. Credentials

* At execution time only, the owner adds an OpenAI key as an environment network secret
  for `api.openai.com` (the environment's secure form; the proxy injects it). The key is
  never pasted into chat, printed, copied, logged, committed or stored in the database;
  the SDK receives a dummy placeholder value.
* `LUCY_RESEARCH_ENABLED=1` is set only for the approved request's process.
* The environment's existing API-Football secret is never used; the research path makes
  no API-Football call.

## 5. Budget

* Pricing version `e8d3a6d993aa451e` (x 1.25). Reservations: **US$0.60** per investigation
  (US$0.48 list), **US$0.15625** per fact-check (US$0.125 list). Reservations are not
  guaranteed maximum provider costs (hosted search can add input tokens).
* **Application usage in the evaluation context:** none (the evaluation database does
  not exist yet; it starts empty). This says nothing about the provider account's own
  month-to-date billing: the owner checks the OpenAI project's usage page and its monthly
  budget/limit manually before approving.
* **Enforcement:** the evaluation runtime sets `BudgetConfig(monthly_ceiling_usd=10.00)`,
  so the existing atomic reservation check refuses anything beyond US$10 in the evaluation
  database (independent of the US$50 runtime ceiling, which is not used). Before every
  request the operator reads `usage_summary` and proceeds only if cumulative settled
  evaluation usage + open evaluation reservations + the next reservation <= **US$8.00**
  (`dry_run.allowance_allows`). Reported: settled estimated usage, buffered cap-relevant
  usage, open reservations, unreported usage charged at reservation, overruns
  (`exceeded_reservation`), remaining allowance.
* **First request:** one State A investigation, reservation US$0.60; expected about
  US$0.14-0.32 buffered (spike range). Requested approval: up to US$0.60 cap-relevant for
  that single request.
* **Stops:** allowance reached; any critical review finding; more than one provider
  failure or timeout in a batch; any unexpected charge basis or sign of a duplicate
  request. No automatic retry, replacement, fallback provider or budget increase.

## 6. First-investigation report

`research_eval.report.render` on the sealed record, plus: seal verification result,
the complete list of source URLs (for manual checking), application-observed duration,
search count, input/cached/output tokens, estimated provider cost, buffered cap-relevant
cost and the remaining evaluation allowance. Grounding is shown as provider-reported
only, never as verification that a source supports a claim. After that single
investigation the operator STOPs for owner review.
