# Phase 9 CP9.4-B: Deterministic analytics, post-seal market comparison and EV

**Status (4 Dec 2026): FORMALLY ACCEPTED (P9-CP94B-FINAL-ACCEPT).** Implementation `f047f37`; security refinement (trusted execution context) `bc100cb`. The full integrated CI after CP9.4-C is mandatory and must cover CP9.4-A and CP9.4-B. CP9.4-C is planned only.

- Parent records: [`phase9_cp94a_football_tools.md`](phase9_cp94a_football_tools.md), [`phase9_cp92_research_framework_design.md`](phase9_cp92_research_framework_design.md), [`phase9_lucy_design.md`](phase9_lucy_design.md) §9 (D-4).
- Register: [`../product/phase9_decisions.md`](../product/phase9_decisions.md).
- Code: `src/diski9/football_tools/analytics.py`. `research_input.prepare_research` returns the validator context for a lifecycle start.

## 1. Principle and reuse

Lucy, and later Jenkins, never calculate numbers themselves. Every value comes from the existing functions:

| Value | Function |
|---|---|
| Starting and adjusted goals, preview probabilities | `match_research.calculation.preview` and `finals` (Match Lab arithmetic, pinned to `lab.breakdown`) |
| Probabilities | `screener.goal_model.markets` |
| Displayed consensus (fresh, stale or unavailable) | `odds.display.display_consensus` |
| Break-even (raw 1/odds), market probability (margin-adjusted), overround | `odds.implied` |
| Edge, EV, positivity and display text | `odds.value`: `compare`, `edge_pp`, `expected_value`, `positive_edge`/`positive_ev`, `edge_text`/`ev_text` |

**Definitions:**
- **Probability edge** (percentage points) is measured against the margin-adjusted market probability.
- **Expected value** is probability × consensus decimal odds − 1.

**Unchanged:** the categories, limits, increments, rounding and display precision. There is no new formula, no parallel engine and no fair-odds helper (D-B8; deferred to CP9.7-A).

## 2. Probabilities and rounding

The scenario reports three probability sets:

| Set | Meaning |
|---|---|
| `stored_baseline` | The sealed baseline's own probabilities. State A: the Goal Model's. State B: those fitted with the **unrounded** market-implied goals. |
| `starting_from_rounded_goals` | `goal_model.markets` of the starting goals rounded to 0.01 (the Match Lab convention, `lab.baseline_rounded`) |
| `adjusted` | `Preview.probabilities` from the final goals |

**Finding:** the rounding to 0.01 does move the probabilities slightly.
- On the synthetic golden fixtures: up to about 0.09 pp (State A) and 0.20 pp (State B, Over/Under 2.5).
- It is reported as `rounding_effect_pp` and never attributed to the qualitative research.
- No shared calculation function was changed.

**Match Lab parity.** In State A, the model row uses the stored probabilities, as Match Lab's model column does. When the view is unadjusted, the adjusted row equals the model row, as in Match Lab.

## 3. State rules (D-B1: P9-D4 / P9-D4-R1 in Lucy's analytics)

**State A:**
- Each outcome has a `model` cell (stored probabilities) and an `adjusted` cell. Each cell gives probability, edge, EV, display text and positivity.

**State B (market-anchored):**
- No `model` cell, and no independent edge or EV anywhere. The tests walk every output structure to confirm this.
- An adjusted difference and EV are given only when the final estimated goals differ from the starting goals (`Preview.unadjusted`). This applies on every basis and every market.
- Offsetting adjustments that net to zero unlock nothing.
- The adjusted cell reports `total_difference_pp` (not "edge") and `ev`.
- Every response carries the market-anchored note and the fit quality.

**Attribution (State B)** uses unrounded values and sums exactly to the total:

| Part | Calculation |
|---|---|
| Baseline vs market (labelled by basis; §4) | stored − market |
| `rounding_of_starting_goals` | starting − stored |
| `qualitative_adjustments` | adjusted − starting |
| `total` | adjusted − market |

**State C:** the analytics refuse (`no_numerical_baseline`).

**Lucy vs Match Lab (accepted, temporary).** Match Lab still shows no State B edge or EV (`NO_EDGE_NOTE`) until CP9.7-A. Lucy follows the approved D-4 rule now. Match Lab is unchanged.

## 4. Comparison bases and labels (D-B3)

| Basis | Market data | Baseline-vs-market label |
|---|---|---|
| `current` | `display_consensus(now)` | `baseline_vs_current_market`. This may combine the fit residual, market movement, changed composition and reconstruction limits; it is never called pure movement. |
| `research_time` | `display_consensus(run.context.as_of)`, reconstructed from stored price records (no look-ahead) | `fitting_residual` only when the reconstructed consensus **reproduces the original fit's inputs exactly**: `market_fit.live_fit` at the research time gives the same fit identity (methodology, context, fixture and every input probability) as the sealed stamp. Otherwise `baseline_vs_reconstructed_research_time_market`. |

**What is preserved:**
- The sealed baseline and proposal never change on either basis.
- No other snapshot is ever substituted.

**Recorded with every comparison:**
- research reference time, market reference time and comparison time;
- per market:
  - the contributing retrieval observation window (our retrievals);
  - provider update times, labelled as provider feed times;
  - eligibility and freshness;
  - the reconstruction note for `research_time`.

**Reconstruction limits.** Historical comparisons are reconstructed on demand from stored records, using today's bookmaker eligibility and affiliation data. They:
- are not the market the research saw (it saw no prices);
- can change if the stored records or metadata change;
- are never presented as current prices or current opportunities.

## 5. Eligibility and actionable value (D-B4)

Each market reports:
- `status`: `fresh`, `stale` or `unavailable`, with a reason;
- `challenge_eligible`;
- `eligible_for_current_value`, which is true only on the `current` basis with fresh, eligible consensus prices;
- `eligibility_reason`.

Each outcome reports `price_valid`, `break_even_probability` and `market_probability`, and the market reports `complete_outcome_set`. EV needs only a valid price; market probability and edge need the complete outcome set (existing rules). Nothing missing is invented.

**Actionable value is separate from mathematical EV:**
- `actionable_positive_ev` is true only when the market is eligible for current value, the EV is positive (existing rounding rule) and the price is valid.
- `eligible_positive_ev` lists those outcomes, naming the probability view (`adjusted`, or `model` for an unadjusted State A view).

**Stale and historical prices:**
- Stale prices are shown for indicative calculation, labelled "indicative only", and never shortlisted.
- Historical comparisons are labelled "historical reference only" and never shortlisted.

**After kickoff:** the `current` basis is unavailable.

**Untouched:** consensus, freshness thresholds and fitting.

## 6. Reveal and security (D-B2, D-B7)

**Checks, in order, before any market information is read for release:**
1. the request: basis, markets, and a caller kind of `conversation` or `post_seal_workflow` (never the original research execution);
2. trusted principal and ownership: the repository is RLS-bound to the principal, and `run.user_id` is checked again (others' runs are `not_found`);
3. not State C;
4. sealed and actionable;
5. `verify()` passes: seal, input fingerprint and revision chain;
6. no research run in progress for the same fixture by the same user;
7. the fixture is research-visible;
8. for `current`, not kicked off.

**Market data and the reveal:**
- Market data is then read from the read-only football store.
- If no market in the request has prices, the result is `unavailable` and **nothing is revealed**.
- Otherwise the one-time `reveal_market` is recorded **before** anything is returned.
- If the reveal cannot be recorded, the result is refused with no data.
- A concurrent request that loses the race re-reads the run and returns the single recorded `revealed_at`. The SQL guard (`WHERE revealed_at IS NULL`) and the trigger ensure there is only one.
- Stale or indicative prices are a reveal too.

**Writes:**
- The only app-database write is `revealed_at` through the existing lifecycle repository.
- The repository and service are injected, so `football_tools` never imports the backend.
- No SQL text, no privileged access, no browser-supplied identity.

**Database roles (D-B7 as amended and approved, 4 Dec 2026).**
- The research worker uses its existing restricted `diski9_research` role and never holds `diski9_app` credentials.
- The trusted application service performs authorised post-seal comparisons with the injected, owner-scoped `diski9_app` repository.
- The service fails closed if the reveal cannot be recorded.
- No new grants, roles, migrations or privileged access.

The accepted `app_0013` grants give `UPDATE (revealed_at)` to `diski9_app` (the web role), not to `diski9_research`.
- The service is role-agnostic and fails closed.
- With a repository on `diski9_research` the reveal is refused by the database and no prices are released (tested).
- The comparison must therefore run with a `diski9_app` repository, as the existing CP9.2 reveal tests already do.
- No grant was changed.

**Execution context (security refinement `bc100cb`).**
- `ResearchAnalytics` requires an immutable `ExecutionContext`, supplied by the trusted server or worker process. It has no default and rejects missing, unknown or invalid values.

| Context | `run_scenario` | `market_comparison` and reveal |
|---|---|---|
| `conversation` | permitted | refused (`context_not_permitted`) |
| `post_seal_workflow` | permitted | permitted, subject to every safeguard |
| `original_research` | service construction refused | service construction refused |

- No method accepts a caller or context argument, so model output cannot select or elevate the context.
- The context cannot be replaced after construction, and permission is re-checked on every call.
- A legitimate conversational request for a comparison is routed by the application through its trusted post-seal workflow.
- The same-fixture in-progress refusal remains as an additional safeguard.

**Isolation boundary (mandatory for CP9.5 and CP9.6).**
- The original research execution must never have the post-seal tools.
- A sealed run must not become a route to market information during a new original research.
- **Enforced in CP9.4-B:**
  - the caller kind;
  - refusal while a research run is in progress for the same fixture.
- **Required in CP9.6:** the research worker receives no analytics tools.
- **Never model-callable:** the pure helpers (`scenario`, `market_rows`) are internal building blocks and not conversational tools.

## 7. Revisions (D-B6)

- The original proposal and each **approved** revision are analysed separately, labelled with `seq`, `decision` and `revised_after_reveal`.
- Pending and declined revisions are excluded.
- The original is never overwritten or merged, and the revision chain still verifies.

## 8. Persistence (D-B5)

Comparisons are computed on demand. Only `revealed_at` is persisted. There is no comparison history table, migration or snapshot.

## 9. Integration boundaries

- No automatic application to Match Lab, Your View or portfolios.
- Editions, frozen data and saved goals are unchanged.
- The live versus frozen Weekly Challenge baseline question remains with CP9.4-C and CP9.7.
- No API-Football calls, ingestion, refresh, paid calls, UI or production changes.

## 10. Tests

| File | Tests | Coverage |
|---|---|---|
| `tests/test_football_tools_analytics.py` | 30 | Golden State A/B, all seven outcomes, edge and EV definitions, Match Lab `market_value` parity, rounding measured and not attributed, State B model suppression in every structure, exact attribution, unadjusted and offsetting proposals on both bases, fit reproduction and changed-eligibility labelling, stale and historical never actionable, kickoff, no-market-data without reveal, invalid requests without reveal, reveal-before-return, repeated and racing reveals, ownership, State C, rejected, failed and cancelled runs, tampering, active-research isolation, revisions, legacy (no-window) records |
| `tests/test_football_tools_isolation.py` | +3 | Analytics import isolation, not conversational, runtime no provider call and store unchanged |
| `tests/backend/test_backend_football_analytics.py` | 4 (PostgreSQL) | Web-role reveal once with the seal unchanged, fail-closed under the research role, RLS, concurrent reveal |

**Results:**
- PostgreSQL research and analytics: 47 passed (disposable PostgreSQL 16, since removed);
- affected regressions (CP9.2, CP9.4-A, odds, market fit, Match Lab, Your View): 637 passed;
- offline spike suite: 391 passed;
- lint and formatting: clean.

There was no full CI run, as agreed (targeted testing; the next full integrated CI follows CP9.4-C).

## 11. Future integration acceptance requirements (CP9.5 and CP9.6)

These are recorded here and are not CP9.4-B scope:

1. Original structured research receives no analytics, market comparison or private owner tools.
2. Execution contexts are constructed by trusted server-side orchestration.
3. Model-generated tool arguments cannot select or elevate execution privileges.
4. Research-worker credentials remain separate from application credentials.
5. Tool registration and dispatch preserve the isolation boundary, including access to previously revealed runs on different fixtures.

## 12. Security refinement and formal acceptance

**Refinement tests:**
- service construction refused under original research;
- missing and invalid contexts refused;
- conversation refused comparison and reveal on both bases;
- the post-seal workflow permitted;
- the context immutable;
- no override parameters;
- a revealed run on another fixture unreachable from original research;
- permission re-checked on every call.

**Results:**
- analytics and isolation: 60 passed;
- PostgreSQL research persistence and analytics: 47 passed (disposable PostgreSQL 16, since removed);
- CP9.2 lifecycle and football tools: 283 passed;
- lint and formatting: clean.

**Formal acceptance (owner, 4 Dec 2026, P9-CP94B-FINAL-ACCEPT).** Implementation `f047f37` and refinement `bc100cb` are accepted, together with the D-B7 amendment.
