# Phase 9 CP9.4-A: Internal football data access and research input preparation

**Status (4 Dec 2026): FORMALLY ACCEPTED (P9-CP94A-FINAL-ACCEPT).** Implementation `c65f578` (full CI #199: 3,517 passed), State A refinement `4916c83`, State B observation window and schedule coverage `c47ca58`. The next full integrated CI after CP9.4-C must include all CP9.4-A refinements. CP9.4-B is planned only; CP9.4-C not started.

- Parent records: [`phase9_lucy_design.md`](phase9_lucy_design.md) §7 (amended), [`phase9_cp92_research_framework_design.md`](phase9_cp92_research_framework_design.md) (accepted research framework).
- Register: [`../product/phase9_decisions.md`](../product/phase9_decisions.md).
- Package: `src/diski9/football_tools/` (personality-neutral, D-A2).

## 1. Scope

**In scope:**
- reliable, bounded, read-only access to the stored football data, for conversational football questions and for structured single-match research;
- the market-free CP9.2 research input for one fixture, built with the accepted projection, contracts and fingerprint.

**Not in scope:**
- market comparison and EV (CP9.4-B);
- portfolio and Your View tools (CP9.4-C);
- web research (CP9.5);
- live LLM or voice integration, UI, Jenkins-specific work;
- migrations, app-database access, new ingestion, production changes.

## 2. Decisions (owner, 4 Dec 2026)

| Id | Decision | Implementation |
|---|---|---|
| D-A1 | Lazy loading of the API-Football client (option 1) | `diski9/api_football/__init__.py` resolves its public names on first use (PEP 562). `diski9.api_football.markets` (pure enums) imports without the client, `httpx`, the rate limiter or the provider settings. Public imports, identity, `isinstance` and monkeypatching are unchanged. |
| D-A2 | Personality-neutral package `diski9.football_tools` | One package, one envelope, shared contracts, for Lucy and later Jenkins. |
| D-A3 | Exclude European fixtures while the switches are off; label incomplete schedule coverage | The research-visibility gate everywhere; machine-readable coverage in every answer and in the research input (§6). |
| D-A4 | Research as of now; bounded historical facts; no replay engine, backtesting or table reconstruction | Historical answers are labelled "as currently recorded" (§7). |
| D-A5 | Small curated alias list; fuzzy or ambiguous matches need confirmation | `resolve.ALIASES`; `ambiguous` status with candidates; never a silent first pick. |
| D-A6 | Cached Engine 3.0 payload for State A; valid / stale / invalid / unavailable; existing Match Lab rules; one shared State A/B/C implementation | `screener/starting_point.py` (§5). |
| D-A7 | Full integrated CI after CP9.4-A, and again after CP9.4-C | Recorded at closure. |
| D-A8 | Amend the architecture and register | This record, Lucy design §7 note, register rows. |

## 3. Architecture

```
diski9.football_tools
├── envelope.py        ToolResult: status, data, reason, coverage, freshness, notes; internal provenance
├── store.py           FootballStore (SQLite mode=ro + query_only), visibility gate, coverage, freshness
├── resolve.py         resolve_team, resolve_fixture (aliases, confirmation, context)
├── facts.py           team_matches, head_to_head, standings, fixture_facts, store_coverage
└── research_input.py  research_context (controlled internal service, not conversational)

reuses (provider-free):
  screener.starting_point   State A/B/C selection, shared with the Match Lab
  screener.engine.ENGINE_VERSION, screener_results (the cache the Match Lab reads)
  screener.market_fit.live_fit, odds.display.display_consensus, odds.consensus.load_bookmakers
  match_research.projection / contracts / sealing (unchanged, plus the optional coverage field)
  leagues.research_visible, db.schema
```

**Provider-free reuse path (D-A8).** This amends Lucy design §7.1. The tools do not reuse `app.data.ScreenerData.detail` or `app.lab.starting_point`, because:
- `app/data.py` imports `ingestion.reference`, which imports the provider client;
- `app.lab` imports Dash.

Instead the tools reuse the provider-free functions those modules are built on:
- the screener cache rows;
- `market_fit.live_fit` over `display_consensus`;
- the State A/B/C selection, moved verbatim into `screener/starting_point.py` and re-exported unchanged by `app.lab` and `app.lab_context`.

Two queries are copied rather than imported, because their modules import the provider client. Parity tests keep each copy identical to its original:

| Copied query | Original |
|---|---|
| `store.latest_standings` | `ingestion.reference.latest_standings` |
| the status constants | `ingestion.classify` |

## 4. Tool contracts

**Envelope.**
- Status is one of five values: `ok`, `unavailable`, `ambiguous`, `not_found`, `refused`.
- **Staleness is not a status.** It is reported in `freshness` metadata and as a baseline `condition`, so a stale but usable answer is `ok` and says it is stale.
- Any non-`ok` result carries a `reason` code and a message.
- `model_view()` is the form an assistant sees. It never contains the internal `provenance`.

| Tool | Parameters (bounded) | Returns |
|---|---|---|
| `resolve_team` | `query` | `ok` (match: id, name, code, alias), `ambiguous` (several, or fuzzy needing confirmation), `not_found` |
| `resolve_fixture` | `query`, `context_fixture_id?` | one upcoming research-visible fixture within 60 days; `ambiguous` if several fixtures or a fuzzy team |
| `team_matches` | `team_id`, `direction` previous/upcoming, `limit` 1–20, `days` 1–400, `competition_id?`, `venue?`, `as_of?` | played matches, unplayed fixtures in the same period (postponed, result not recorded), derived summary and form, rest days from stored fixtures |
| `head_to_head` | `team_a`, `team_b`, `limit` 1–10, `as_of?` | stored finished meetings and a derived summary; `unavailable` when none are stored |
| `standings` | `competition_id`, `season?`, `team_id?`, `as_of?` | latest official snapshot retrieved at or before `as_of`, with its retrieval time |
| `fixture_facts` | `fixture_id` | kickoff, status, venue and classification; both teams' stored 14-day schedules and rest days |
| `store_coverage` | — | per competition: seasons, latest result, latest result recorded, latest ingestion, standings retrieval time |
| `research_context` (internal) | `fixture_id` | state, baseline condition, live baseline source, market-free research input, fingerprint |

**Other rules:**
- **Visibility.** Every fixture-bearing path applies `leagues.research_visible`: resolution, facts, schedules, head-to-head, standings and research. A team that plays only in a hidden competition cannot be resolved.
- **Typed parameters.** Integers are required where identifiers are expected. No SQL text is ever accepted.

## 5. State A/B/C baseline (D-A6)

**Selection.** `screener.starting_point` is the single authoritative implementation, used by both the Match Lab and the tools.

**Inputs, the same ones the Match Lab uses:**
- **Cached Engine payload:** the active row of the current `ENGINE_VERSION`. State A when its Goal Model prediction is available.
- **Market fit:** otherwise `market_fit.live_fit` over the latest display consensus. State B when the fit is reliable; the existing freshness and three-group rules apply unchanged.
- **Neither:** State C.

**Conditions:**

| Condition | When | Result |
|---|---|---|
| `valid` | State A or B under the rules above | research context |
| `stale` | State A, and a fixture row of the **same competition** changed after this fixture's statistics were last verified. This is competition-specific and intentionally narrower than the Match Lab's app-wide banner (P9-CP94A-REFINE); there is no elapsed-time threshold | research context, usable and actionable as in the Match Lab, with a disclosure note and `statistics_condition: stale` in the input coverage |
| `invalid` | only a cached row of an earlier engine version (the Match Lab hides such fixtures); a payload failing integrity checks; a State B fit with no capture time | `unavailable`, `baseline_invalid`, no research context |
| `unavailable` | no numerical baseline (State C) | research context, qualitative only; factual statistics stay available |

**Never triggered by a request:** a refresh, a recalculation or an ingestion. A missing cache row returns `statistics_not_cached`.

**State B capture time.** The latest verified observation (`latest_observation`) of the markets the fit used. `display_consensus` sets `snapshot_at` to the request time for fresh markets, so that field is not used.

**State C reason text.** The Goal Model's reason plus a neutral sentence ("No reliable market-implied baseline is available."). The Match Lab's market message names bookmakers and prices, which original research never sees.

**Live research baseline.** Research always uses the live research baseline and labels it `live_research_baseline`. A published Weekly Challenge edition keeps its own frozen baseline. Whether a Lucy proposal must match that published baseline is recorded for CP9.4-C and CP9.7. Editions, frozen data, saved goals and Your View are unchanged.

## 6. Coverage, freshness and schedules (D-A3)

**Coverage block in every answer:**
- competitions searched and seasons stored;
- `not_included`: domestic cups, European competitions, international matches, friendlies, competitions not ingested;
- `not_stored`: players, squads, injuries, suspensions, line-ups, scorers, shot xG;
- `complete_schedule: false`;
- `absence_of_records_is_not_evidence: true`;
- `historical_basis: as_currently_recorded`.

**Freshness block.** Source-data times only, never the time of the request:
- latest result kickoff and the time it was recorded;
- latest fixture update;
- latest completed fixture ingestion;
- standings retrieval and provider-update times.

**Rest days and congestion.**
- Rest is labelled `basis: stored_fixtures_only` and `confirmed_actual_rest: false`.
- Missing competitions can only make the real schedule busier and rest shorter.
- "No stored matches" returns `unavailable` with a message that this does not mean none were played.

**Research input refinement (narrow, backward compatible).**
- `build_research_input` gains an optional `coverage` mapping, placed at `stored_data.coverage` only when given.
- Inputs built without it, and their fingerprints, are unchanged, and `INPUT_VERSION` is unchanged.
- The market-free check covers the coverage block too.
- The tools always supply it. It includes:
  - `schedule_scope: stored_fixtures_only`;
  - `rest_and_congestion: stored_fixtures_only_real_schedule_may_be_busier`;
  - `statistics_condition`;
  - `baseline_kind: live_research_baseline`.
- The CP9.2 methodology text is unchanged.

## 7. Historical limitations (D-A4)

**What is reconstructable as known at an earlier time:**
- standings, via the snapshots retrieved before that time;
- the existing projection rule that drops schedule entries first recorded after the research time.

**What is not.** Fixture rows are overwritten in place, so:
- the history of rescheduled kickoffs, status changes and corrected scores is lost;
- `result_recorded_at` and `first_seen_at` do not restore earlier values.

**Consequences:**
- Historical answers are labelled "as currently recorded, not a reconstruction".
- There is no replay engine, backtesting or table reconstruction.

## 8. Isolation and read-only enforcement

| Safeguard | Enforced by | Test |
|---|---|---|
| Read-only store | SQLite `mode=ro` URI plus `PRAGMA query_only`; writes fail even with `query_only` switched off; the file is never created or migrated | `test_every_connection_is_read_only_in_sqlite`, `test_the_store_never_creates_or_migrates_a_file`; store digest unchanged after every tool runs |
| No provider client on the import path | lazy package init; only `diski9.api_football.markets` is imported | subprocess import tests (package, enums, readers, every tool executed) |
| No provider call, refresh or ingestion at runtime | no code path; patched `ApiFootballClient.get`, `httpx` send, `socket.connect`, `cache.refresh`, `forecasts.record` all refuse | `test_tools_make_no_provider_call_refresh_or_ingestion`: zero calls, `ingestion_runs` and `screener_results` counts unchanged |
| No write path in source | AST scan: allowlisted SQLAlchemy imports only, no table insert/update/delete, no forbidden imports | `test_package_source_has_no_provider_ingestion_or_write_path` |
| Provider compatibility | public names, identity, star import, monkeypatching | `test_public_provider_imports_are_unchanged`, `test_star_import_and_monkeypatching_still_work`; ingestion still loads the client |

## 9. Tests

**Files:**
- `tests/football_tools_store.py`: a deterministic synthetic store built with the real migrations, fixture ingestion, odds reconciliation and cache refresh.
- `tests/test_football_tools.py`.
- `tests/test_football_tools_isolation.py`.

**Coverage:**
- golden State A, B and C fixtures;
- parity with the Match Lab path (`ScreenerData` → `lab_context` → `lab.starting_point`), cached payloads, standings and status constants;
- resolution, including ambiguous, fuzzy, alias, code and contextual references, and hidden competitions;
- the switch rule;
- facts, coverage, rest days, the 14-day schedules and entries first recorded after the research time;
- stale, invalid, uncached and corrupt baselines;
- the market-free check, fingerprint reproducibility, and the backward-compatible coverage field;
- the isolation guards in §8.

## 10. Dependencies for CP9.4-B and CP9.4-C

- **CP9.4-B** reuses `FootballStore`, the lazy provider package and `odds.value` (now provider-free on import) for the post-seal comparison and EV, and the sealed run's fingerprint.
- **CP9.4-C** needs the app database (owner-scoped principal, RLS). It must also settle the live research baseline versus published edition baseline question (§5).

## 11. Verification results

**Targeted, before the push (local):**
- new football tools tests: 72 passed;
- the full non-PostgreSQL suite: 2,360 passed and 1 failed. The failure is `test_gunicorn_serves_the_wsgi_entry_point`, because the optional `server` extra (Gunicorn) is not installed locally. CI installs it and the test passed in run #199;
- the 10 PostgreSQL backend files that touch the changed modules: 178 passed (disposable PostgreSQL 16, since removed);
- offline spike suite: 391 passed;
- ruff check and format: clean (685 files).

**Full integrated CI, run #199** (https://github.com/Rebel1124/diski9/actions/runs/47255496314), commit `c65f5781dc289e32d7b451ab9595a7f97bb65476`:
- Full scope: lint, formatting, the competition schema migration, the real Supabase Auth server and the test suite (PostgreSQL, real Supabase Auth, browser) all succeeded.
- 3,517 collected: 3,517 passed, 0 failed, 0 skipped, 0 errors, no pytest warnings summary.
- The hardware-dependent AVX512F test was not skipped on this run, because the runner CPU supported it.
- Test-step runtime 3,199.06 s (53:19). The job ran 02:57:14 to 03:52:01 UTC (about 55 minutes) against the 75-minute timeout, which remains appropriate.

## 12. Refinement before closure (owner, 4 Dec 2026, P9-CP94A-REFINE)

**State A freshness: an intentional difference from the Match Lab.**
- **Structured research:** staleness is assessed per fixture and per competition. A change in one competition never makes another competition's baseline stale.
- **Match Lab:** the app-wide banner, which compares all displayed competitions with the oldest verified row, is unchanged.
- **Both:** no elapsed-time threshold. Stale State A baselines stay usable and actionable.

**Stored statistics guidance in the methodology.** The guidance text (`methodology.stored_statistics_guidance`) is personality-neutral and appears for all three states. When `statistics_condition` is `stale`, the research must:
- disclose that newer stored fixture information may not be reflected;
- not present those figures as current;
- keep them distinct from independently verified recent information;
- consider whether newer information is already reflected, to avoid double counting.

It also states that staleness alone:
- never justifies an adjustment;
- is not a reason to withhold an otherwise valid assessment.

And it says never to request or initiate a refresh or ingestion.

**Wording by state:**
- **A:** names the Goal Model baseline and the form and goal figures.
- **B:** names only the form and goal figures, and says explicitly that the market-implied baseline is not covered.
- **C:** names the form and goal figures.

**Versioning and validation:**
- The methodology version is a digest of the text, so new runs carry a new version. Sealed records keep their own version and fingerprint.
- No new caps or validation outcomes.

**Tool notes.** `research_context` adds a per-state disclosure note whenever the statistics are stale, in States A, B and C. The State B note says the market-implied baseline is unaffected.

**State B market freshness.** The existing eligibility rules are retained unchanged: 24-hour freshness, three independent groups, a fresh 1X2 market plus a goals market, and the existing fallback.

**State B capture reference: decision pending.** Moving `information_cutoff` to the oldest contributing observation would change how three CP9.2 validation rules classify evidence published inside the observation window:
- the Small cap for pre-capture evidence;
- the `incorporation_contrary_to_dates` flag;
- the `market_assessment_contrary_to_timing` flag.

Under the current rules, window evidence would count as post-capture and lose its Small cap, which the owner ruled out. Retaining both timestamps safely therefore needs a CP9.2 contract, validation and methodology change. That change was proposed to the owner and later approved and implemented (§13).

**Tests added:**
- competition-specific staleness;
- stale statistics disclosed in States A, B and C, with a valid market baseline staying valid;
- no refresh is triggered;
- the methodology guidance in every state;
- methodology versioning.

**Results:**
- football tools: 77 passed;
- affected CP9.2, odds, market-fit and Match Lab regressions: 527 passed;
- offline spike suite: 391 passed;
- lint and formatting: clean.

As agreed, there was no additional full CI run for this refinement; the next one is due after CP9.4-C.

## 13. State B market observation window (owner-approved, 4 Dec 2026, P9-CP94A-WINDOW)

This is a narrow, backward-compatible change to the CP9.2 contract, projection, validation and methodology.

**Contract (`Baseline`).**
- New optional field `observation_window_end`, for State B only.
- With the field set:
  - `information_cutoff` (shown as `captured_at`) is the **oldest** of our own retrieval observations that contributed to the accepted fit;
  - `observation_window_end` is the **newest**.
- The window covers only the markets the fit used and, within them, only the contributing bookmaker groups: `MarketConsensus.oldest_observation` and `latest_observation` per market. Markets the fit did not use are excluded.
- Provider update timestamps are never used. A price retrieved after an announcement may carry an earlier provider update time.
- Invalid windows are rejected, never corrected:
  - the end precedes the start;
  - the oldest observation is missing;
  - a timestamp is not timezone-aware;
  - a window is given for State A or C;
  - either observation is later than the research time (rejected by the projection).
- In the tools, a missing observation time makes the baseline `invalid`.

**Research view.** State B gains `observation_window`: `{start, end, basis: "our_retrieval_observations", note}`. The note states that neither timestamp proves incorporation. No prices, bookmakers, residuals or provider times are added.

**Timing classes** (`validation.timing_class`):

| Class | When |
|---|---|
| `before` | earlier than the oldest observation |
| `within` | from the oldest to the newest, **both endpoints included** |
| `after` | later than the newest |
| `unknown` | undated |

Legacy inputs (no window) and degenerate windows (oldest equal to newest) keep the single-timestamp rule: earlier is `before`; at or after is `after`. State A is untouched.

**Validation rules:**

| Rule | Behaviour with a window |
|---|---|
| Small cap (0.25) | `before`, `within` (new reason "State B evidence published within the market observation window") and undated evidence |
| `incorporation_contrary_to_dates` | `before` only |
| `market_assessment_contrary_to_timing` | still requires all cited evidence to be `after` the newest observation |

**What is preserved:**
- **No limit relaxed:** every evidence time keeps the same maximum it had when the newest observation was the single capture time (tested).
- **Relative-market rules unchanged:**
  - a non-zero value needs an undercompensated or overcompensated assessment and a rationale;
  - "appropriate" or "uncertain" requires 0.00.
- **Policy version:** `policy.TIMING_CLASSES` and `SMALL_CAPPED_TIMING_B` are part of `POLICY_VERSION`. A run's sealed `policy_version` therefore identifies its validation behaviour.

**Methodology.**
- **State B:** a new observation-window passage covering:
  - retrieval versus provider times;
  - no incorporation, price movement or market impact inferred from timestamps;
  - the four timing classes and the Small cap;
  - timing and incorporation uncertainty kept distinct from uncertainty about the overall relative assessment;
  - zero (with `market_incorporation_uncertain`) when no defensible assessment exists;
  - a later reference never allowing a larger adjustment.
- **All states:** the shared band sentence now names within-window evidence, and a schedule-coverage passage was added:
  - stored fixtures only;
  - a missing fixture is not proof of no match, extra rest or no congestion;
  - rest between stored fixtures is not confirmed actual rest;
  - missing fixtures are not to be reconstructed.

**Compatibility:**
- **Legacy fingerprints:** inputs without the window keep their canonical form and fingerprints. Values computed with the pre-CP9.4-A code (`5b9cc36`) are pinned in a test for States A, B and C.
- **Legacy validation:** behaviour without the window is unchanged.
- **Sealed records:**
  - include `observation_window_end` only when it is present, so legacy records keep their shape and still verify;
  - repository rows stored before the field load unchanged;
  - no record was rewritten or resealed.
- **New runs:** new State B runs carry the new input shape, methodology version and policy version.
- **Untouched:** market eligibility, consensus, market fitting, shared odds code, migrations and Match Lab.

**Tests:**
- `tests/test_match_research_window.py` (31):
  - timing classes and every boundary;
  - degenerate and legacy windows;
  - the Small cap, including a rejected 0.30 within the window;
  - after-window evidence;
  - undated evidence;
  - no relaxation;
  - the zero requirements;
  - both warnings;
  - invalid windows;
  - observations later than the research time;
  - the market-free view;
  - pinned legacy fingerprints and validation;
  - sealing and verification with and without a window;
  - repository loading;
  - the policy version;
  - the methodology passages.
- Football tools (5 new):
  - a window spanning several markets with different times;
  - exclusion of a market that did not contribute;
  - missing observation times;
  - a degenerate single-retrieval window;
  - market-information isolation.

**Results:**
- football tools: 68 passed (82 with the isolation suite);
- CP9.2, odds, market-fit and Match Lab regressions: 604 passed;
- PostgreSQL research persistence: 43 passed (disposable PostgreSQL 16, since removed);
- offline spike suite: 391 passed;
- lint and formatting: clean.

There was no extra full CI run; the next one is due after CP9.4-C.

**Formal acceptance (owner, 4 Dec 2026, P9-CP94A-FINAL-ACCEPT).** CP9.4-A is accepted in its entirety, covering §1–§13 and the test evidence above. Carried forward to CP9.5 evaluation:
- treatment of stale statistical information;
- interpretation of incomplete fixture and schedule coverage;
- State B relative-market reasoning;
- distinguishing observation timing from actual market incorporation;
- avoiding unsupported claims about market reactions and event-specific mispricing.
