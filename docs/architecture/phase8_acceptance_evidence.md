# Phase 8 acceptance evidence map (CP4A, 29 Nov 2026)

Each Phase 8 acceptance criterion (record §9.5) mapped to the tests and evidence that
cover it, with criteria that later owner decisions replaced shown with the decision that
replaced them. Status as at commit after `88173f5` (CP4A), updated for the intermediate CI acceptance of 30 Nov 2026 (run 190, §15.73). Test paths are under `tests/`.

**Status key:**
- **Covered:** existing tests and accepted evidence.
- **Open:** a gate not yet passed.
- **Gap:** an approved item without matching implementation or evidence, reported for an owner decision.
- **Replaced:** a later owner decision changed the criterion; its current form is what is covered.

## 1. Model (Goal Model 1.1)

| Criterion | Evidence | Status |
|---|---|---|
| C1-2-20 exact (`k_s` 12, `k_t` 96, no `m0`) | `test_goal_model.py::test_parameters_frozen_and_versioned`, `::test_shrinkage_weights` | Covered |
| Gates ≥ 2 / ≥ 20 and warning < 5 at their boundaries | `test_goal_model.py::test_competition_gate_boundary`, `::test_team_gate_boundary`, `::test_limited_data_warning_boundary` | Covered |
| Zero previous-season influence | `test_goal_model.py::test_no_previous_season_input`, `::test_league_rates_current_season_only` | Covered |
| Production reconciles with the research reference to 1e-12 | `test_goal_model.py::test_exact_agreement_with_accepted_research_reference`; `test_phase8_cp1_research.py` | Covered |
| Displayed calculations reconcile with production | `test_phase8_cp3a3.py`, `test_phase8_cp3b1.py`, `test_phase8_cp3b2.py` (1e-12 reconciliations) | Covered |

## 2. Market fit (State B)

| Criterion | Evidence | Status |
|---|---|---|
| Only accepted statuses produce State B | `test_phase8_cp2b1.py::test_gating_of_every_prototype_outcome`, `::test_state_b_live_starting_point_and_no_edge` | Covered |
| Non-converged, stale, insufficient and poor fits rejected with a reason | `test_phase8_cp2b1.py::test_live_input_rule`, `::test_failed_fit_shows_state_c`; `test_phase8_cp2b2.py::test_state_c_with_the_production_reasons` | Covered |
| Fitted and actual probabilities labelled distinctly | `test_phase8_cp2b1.py::test_state_b_live_starting_point_and_no_edge` | Covered |
| No fitting in list views | `test_phase8_cp2b1.py::test_no_fitting_from_listing_fixtures_or_building_pools` | Covered |
| A match moves C → B as fresh prices arrive (CP4A) | `test_phase8_cp4a.py::test_domestic_match_moves_from_state_c_to_state_b`, `::test_european_match_moves_from_state_c_to_state_b` | Covered (synthetic) |

## 3. European (CP2B.2)

| Criterion | Evidence | Status |
|---|---|---|
| Identifiers 2 and 3, season 2026; separate registry, off until accepted | `test_phase8_cp2b2.py::test_european_registry_is_separate_and_off_until_accepted` | Covered |
| Qualifying rounds absent everywhere; unknown stages refused | `test_phase8_cp2b2.py::test_main_stage_allowlist_is_exact`, `::test_cache_scope_follows_acceptance_and_stage`, `::test_cached_data_alone_never_makes_a_competition_visible`; `test_phase8_cp4a.py` (`INC_QUAL` never listed) | Covered |
| No independent European model | `test_goal_model.py::test_uefa_never_modelled`; `test_phase8_cp2b2.py::test_state_b_from_fresh_european_prices` | Covered |
| Zero European fixtures in any pool or publication (both points) | `test_phase8_cp2b2.py::test_european_fixtures_never_enter_a_challenge_pool`; `backend/test_backend_phase8_cp2b2.py` (publication, drafts, editions); `test_phase8_cp4a.py::test_european_match_moves_from_state_c_to_state_b` (still no pool entry once priced) | Covered |
| Research-week boundary for European matches (CP4A) | `test_phase8_cp4a.py::test_research_week_across_the_sunday_to_monday_boundary[enabled-in-test]`, `::test_european_week_boundary_matches_the_calendar_rule` | Covered (synthetic) |
| ~~Coverage verified by Step B within 25 requests~~ → per-competition live thresholds: 100% coverage, ≥ 80% reliable fresh Match Result, ≥ 50% State B, 0 excluded, 0 Weekly Challenge (P8-CP2B2-VAL, §15.62–§15.66) | Accelerated CP4B validation 4 Dec 23:10 UTC (P8-CP4B-EARLY, accepted P8-CP4B-ACCEPT): Champions League and Europa League each 18/18 coverage, 18/18 reliable fresh Match Result, State B 18/18 (13+5 / 15+3 good+approximate), 0 rejected, 8-9 independent groups, 0 excluded stages visible (90 / 80 examined), 0 Weekly Challenge; 6 of 12 counted requests. Early validation 29 Nov (§15.66) preserved | Covered (both enabled for research, P8-CP4C-ENABLE) |
| Real-data State B, fit labels and Your View | CP4R browser evidence on the real CP4B store (`eb03930`, `docs/architecture/phase8_cp4r_baseline_freshness.md`): fresh State B (controlled replay at the stored observation time) and naturally historical State B at actual time (5 Dec 03:10 UTC), fit labels, fit-specific prices, both timestamps, Your View, 3 widths; `test_phase8_cp4r.py`, `test_phase8_cp2b2.py::test_stale_prices_keep_a_historical_state_b` | Covered |

## 4. Weekly Challenge

| Criterion | Evidence | Status |
|---|---|---|
| Model-absent fixtures qualify when all other rules pass | `test_phase8_cp2a.py::test_pool_admits_model_absent_fixtures_with_null_model`, `::test_builder_review_and_submission_with_missing_models` | Covered |
| NULLs preserved, never market-filled | `test_phase8_cp2a.py::test_model_probability_never_substituted`, `::test_zero_some_all_missing` | Covered |
| Market rules, A3 and 4-3-2 unchanged | A3 suites (`test_a3_*`, `tools/a3_v1_settlement_regression.py`); `backend/test_backend_phase8_r5.py`; R5 week | Covered |
| `eligible_competitions` enforced | `test_phase8_cp2a.py::test_pool_construction_limited_to_eligible_competitions`, `::test_publication_refuses_competitions_outside_the_schedule`; `backend/test_backend_phase8_cp2a.py` | Covered |
| Historical rounds and submissions byte-identical | `test_phase8_cp2a.py::test_historical_snapshot_fingerprints_unchanged`; `backend/test_backend_phase8_cp2a.py` | Covered |
| Settlement, scoring, championships and achievements unchanged | Existing Phase 6/7 suites (full CI run 187, 2,820 passed); R5 simulated week (settlement, privacy, correction window, finalisation) | Covered; reconfirmed by the CP4 CI runs |
| Late Sunday kick-off (22:05) in the window and pool; cutoff Monday 22:05; finalisation ≥ Tuesday 22:05 (CP4A) | `test_phase8_cp4a.py::test_sunday_2205_kickoff_cutoffs_and_finalisation`, `::test_sunday_2205_kickoff_is_in_the_pool`; the same match through the real services (publication, lock, pending leg, settlement, finalisation): `backend/test_backend_phase8_cp4a.py::test_late_sunday_match_settles_and_finalises_on_the_rolling_rules`; R5 week | Covered |

## 5. Navigation and user experience

| Criterion | Evidence | Status |
|---|---|---|
| Five tabs in the approved order | `test_phase8_cp3a1.py::test_five_tabs_in_the_approved_order` (current: Home, Match Lab, My Challenge, Training Ground, Leaderboard; P8-NAV, P8-ICONS) | Covered (replaced labels) |
| ~~`/` is Portfolio Build~~ → `/` is Home with one list (P8-WEEK, R4) | `test_phase8_r4ab.py`; `backend/test_backend_phase8_r4ab*.py` | Replaced; covered |
| ~~Challenge Mode toggle, both universes~~ → one list, no toggle (P8-NAV, R4) | `test_phase8_r4ab.py::test_home_always_shows_both_cards_and_no_toggle` | Replaced; covered |
| Introduction and collapsed How to Play above the fixtures | `test_phase8_r4ab.py::test_one_how_to_play_beneath_the_cards_in_every_state` (current placement, P8-R4AB-FINAL) | Replaced; covered |
| One Minimum Market Probability filter; no model threshold slider | `test_phase8_cp3a3.py::test_market_minimum_boundaries_and_missing_data`, `::test_builder_minimum_filters_outcomes_on_frozen_consensus_only` | Covered |
| Market-only fixtures never receive model, edge or EV values | `test_phase8_cp2b1.py` (no edge), `test_phase8_r3_edges.py`, `test_phase8_cp2b2.py::test_research_rows_labels_and_weekly_count` | Covered |
| Market-only and unpriced fixtures not hidden by default filters | `test_match_universe.py::test_all_upcoming_includes_fixtures_without_odds`; `test_phase8_cp4a.py` (unpriced matches listed) | Covered |
| Guests and users outside a round can reach research | `test_phase8_cp3a1.py::test_router_shows_each_page`; guest browser journeys (CP2B.2, R4) | Covered |
| Context preserved across the list ↔ Match Lab | `test_phase8_cp3a3.py::test_market_change_keeps_fixture_context_and_your_view`, `::test_match_lab_restores_the_last_valid_match` | Covered |
| "Rewards" in the UI with internal names unchanged | Applied in CP4A (owner-approved, §15.67): `test_achievements_ui.py::test_tabs_offer_achievements_as_a_third_segment` (labels Current / History / Rewards; value `achievements` unchanged), `::test_every_card_and_the_every_category_rule_and_wording` (no user-facing "achievement") | Covered (was a gap until CP4A) |
| Leaderboards is a standalone tab | `test_phase8_cp3a1.py::test_five_tabs_in_the_approved_order` | Covered |
| Layouts at 390, 768 and 1280 px without horizontal scroll | Browser tests at 3 widths: `test_phase8_cp3a1.py`, `test_phase8_cp3a3.py`, `backend/test_backend_phase8_cp2b2_browser.py`, `backend/test_backend_phase8_r4*_browser.py`, `backend/test_backend_phase8_r5_lab_browser.py` | Covered |
| Research week: fixed Monday–Monday SAST; started matches removed at kick-off; no early incoming week; reset at Monday 00:00; no minimum count; empty state (P8-WEEK, §15.63) | `test_phase8_r4ab.py`; `backend/test_backend_phase8_cp3a5_research.py`; `test_phase8_cp4a.py` (boundary, calendar rule, thin or empty week); empty-week message `test_app.py::test_league_and_date_filters` (§15.67) | Covered |
| Signed-in journey (real Supabase Auth) | `backend/test_backend_phase8_cp3a5.py::test_cp3a_integrated_journeys`: failed in CI run 189 on test navigation weaknesses; corrected (test only) and passed 3/3 locally with the real Supabase Auth v2.198.0 build on Monday's 4-page list (§15.71); passed in CI run 190 with the real Supabase Auth image (§15.73) | Covered (intermediate CI accepted); final CI (CP4C) still to confirm |

## 5a. Championship Milestones (CP5)

| Criterion | Evidence | Status |
|---|---|---|
| Thresholds 150 / 300 / 500 inclusive, Armchair Analyst below 150, versioned by `start_date` | `test_milestones.py` (44) | Covered |
| Current card and History presentation, every state, accessible markers | `test_cp5_milestones_ui.py` (18); browser checks and screenshots at 390 / 768 / 1280 px (§15.75, §15.77) | Covered |
| Points from published standings; corrections up and down (including completed championships); review keeps the last published title; lifecycle; midway joiner; practice excluded; isolation and privacy | `backend/test_backend_cp5_milestones.py` (12) | Covered (CI 193) |
| Simulated attainment (not observed) | `docs/research/championship_milestones.md`; `test_research_cp5_0.py` (13) | Covered |
| Calendar-independent championship-name tests | §15.76; `backend/test_champ_name_helpers.py` (5) | Covered (CI 193) |
| CP5 engineering acceptance | CI 191 (`46614301340`): formatting failure, no tests ran (§15.79). CI 192 (`46619506497`): 2,955 of 2,956 passed; 1 weekday-sensitive CP3A-5 assertion corrected test-only (§15.80). **CI 193** (`46629712079`, tested commit `43ad886`): **2,966 of 2,966 passed**, including all 87 CP5 tests and the 10 week-phase boundary checks (§15.81) | **Closed and accepted** (owner, 1 Dec 2026) |

## 5b. Achievement Notifications and Celebrations (CP6)

| Criterion | Evidence | Status |
|---|---|---|
| Detection rules (A points, B badges per round, C level, D milestones), under-review holds including aggregates, monotonic merge, presented-and-valid acknowledgement, baseline, token validation | `test_celebrations.py` (36) | Covered (CP6.1, local) |
| Real services: new and existing-account baseline, zero-point, practice and refund exclusions, consolidation of unseen rounds, refresh, acknowledgement across sessions, later arrivals stay pending, corrections before and after acknowledgement, unchanged republication, reopened rounds, promotion, concurrent devices and first evaluations, stream isolation, privacy, account lifecycle, migration upgrade and downgrade | `backend/test_backend_cp6_celebrations.py` (19) | Covered (CP6.1, local) |
| Runtime privileges: merge-only table (no DELETE or TRUNCATE), row-level security; no change to any existing table's privileges | `backend/test_backend_migrations.py`, `backend/test_backend_supabase_db.py`; before/after privilege matrix (§15.84) | Covered (CP6.1, local) |
| Signed presentation tokens: an edited, foreign, cross-stream or unsigned token is refused; a later achievement cannot be acknowledged from an earlier card | Both CP6 test files (§15.84) | Covered (CP6.1 review, local) |
| Badge and level eligibility independent of championship assignment and points | Both CP6 test files (§15.84) | Covered (CP6.1 review, local) |
| Backup and restore include the table | Whole-database `pg_dump`; disposable dump and restore (§15.84) | Covered (CP6.1 review, local) |
| CP6.1 acceptance | Owner, 1 Dec 2026, after independent review of `67c8818` (§15.85) | **Accepted** |
| Celebration card: every type and combination, chips once without quantities, shared rank, unseen rounds, accessibility, placement rules, once per page session, honest failure | `test_cp6_celebration_ui.py` (27) | Covered (CP6.2, local) |
| Real browser journey at 390 / 768 / 1280 px: Home and fallback, excluded Match Lab, refresh, Dismiss, View in My Challenge, Escape, reload and other device, account change, guests, reduced motion, no overflow | `backend/test_backend_cp6_celebration_browser.py` (§15.86) | Covered (CP6.2, local) |
| Owner visual review | Screenshots in `docs/architecture/cp6_design/` (§15.86); design approved by the owner, single-milestone refinement (§15.87) | **CP6.2 accepted** (owner, 1 Dec 2026; §15.88) |
| One milestone displayed (highest new, most recent on ties); every milestone in the token acknowledged; no later celebration of a suppressed milestone | `test_cp6_celebration_ui.py` (31); browser journey (§15.87) | Covered (CP6.2, local) |
| Suppression during an open Portfolio Build workflow in a real browser (build, review, confirmation; hidden then shown again; nothing acknowledged) | `backend/test_backend_cp6_celebration_browser.py::test_celebration_never_interrupts_an_open_portfolio_build` (§15.89) | Covered (CP6.3, local) |
| CP6 engineering acceptance | Integrated coverage reconciled (§15.89). **CI 194** (`46710574790`, tested commit `d62bece`): **3,054 of 3,054 passed**, 0 failed, 0 skipped, 0 errors, including both CP6 browser tests (§15.90) | **Closed and accepted** (owner, 2 Dec 2026) |

## 5c. Computer Opponents and Portfolio Sharing (CP7)

| Criterion | Evidence | Status |
|---|---|---|
| CP7.0 research and design | `docs/architecture/phase8_cp7_design.md` at `584994d`; `docs/research/computer_opponents.md`; `test_research_cp7_0.py` (28) | **Accepted and closed** (owner, 2 Dec 2026; §15.94) |
| CP7.1 backend: registry, engine, provisioning, runner, timing, retries, audit, reconciler step, CLI | `test_cp7_opponents.py` (54); `backend/test_backend_cp7_opponents.py` (20) (§15.95, §15.96) | **Accepted and closed** (owner, 2 Dec 2026; §15.97) |
| CP7.2 identification and counts: Computer label from the identity, approved names, separate counts on Weekly and Championship boards | `backend/test_backend_cp7_portfolios.py`; `test_cp7_portfolios_ui.py`; browser journey (§15.98) | **Accepted** (owner, 2 Dec 2026; §15.101) |
| CP7.2 portfolio access: signed-in active viewers; immutable deadline on the database clock; fixture cutoffs and status do not disclose; draft and postponed hidden; eligibility and consent read per request; suspended and deleted never shown; forged, foreign and cross-stream references; Development isolation; results only from the published score set; reopening | `backend/test_backend_cp7_portfolios.py` (§15.98) | **Accepted** (owner, 2 Dec 2026; §15.101) |
| CP7.2 consent: `app_0012` (off by default, downgrade, privileges); opt-in and revocation audited; Account switch with CSRF | `backend/test_backend_cp7_portfolios.py`; `backend/test_backend_auth_web.py`; migration head tests (§15.98) | **Accepted** (owner, 2 Dec 2026; §15.101) |
| CP7.2 visual review (desktop and mobile) | Screenshots in `docs/architecture/cp7_design/` from `backend/test_backend_cp7_portfolio_browser.py` (§15.98) | **Accepted** (owner, 2 Dec 2026; §15.101) |
| CP7.3 integrated verification | Verification matrix §15.102; `backend/test_backend_cp7_integration.py` (CLI authentication and execution, scheduler tick, computer-only and mixed lifecycles, published void round, callback authorisation) plus the reused CP7.1 and CP7.2 evidence; 207 focused tests passed locally | **Accepted** (owner, 2 Dec 2026; §15.103) |
| CP7.3 full CI | CI 195 (`46831692819`, `9cd1e61`): cancelled at the 60-minute limit, no failures. Limit raised to 75 minutes (owner-approved). **CI 196** (`46841124933`, tested commit `171bb38`): **3,218 of 3,218 passed**, 0 failed, 0 skipped, 0 errors; test step 53 min 28 s, job 54.8 min (§15.102) | **Accepted** (owner, 2 Dec 2026; §15.103) |
| **CP7 closure** | All CP7 acceptance criteria satisfied (§15.103): CP7.0 design, CP7.1 backend, CP7.2 leaderboards and sharing, CP7.3 integrated verification; accepted baseline CI 196 | **Closed** (owner, 2 Dec 2026) |

## 6. Safety

| Criterion | Evidence | Status |
|---|---|---|
| Full suite and CI green | **Final integrated CI: run 205** (ID 47474934992, tested commit `f6316b4`): 3,244 collected, 3,243 passed, 1 skipped (AVX512F hardware variant; the Haswell variant passed), 0 failed, 0 errors, 58 min 34 s (P8-CI205; owner acceptance pending). Previously accepted intermediate CI: run 196 (ID 46841124933, tested commit `171bb38`): 3,218 collected and passed, 0 failed, 0 skipped, 0 errors, after CP7 (§15.103). Preserved: run 195 (ID 46831692819, commit `9cd1e61`) cancelled at the 60-minute job limit with 3,190 passed and 0 failed, leading to the owner-approved 75-minute limit. Earlier accepted intermediate CI: run 194 (ID 46710574790, tested commit `d62bece`): 3,054 collected and passed, 0 failed, 0 skipped, 0 errors, after CP6 (§15.90). Earlier accepted intermediate CI: run 193 (ID 46629712079, commit `43ad886`): 2,966 collected and passed, after CP5 (§15.81). Earlier accepted intermediate CI: run 190 (ID 46351129511, commit `9862884`): 2,864 collected and passed, 0 failed, 0 skipped, 0 errors (§15.73). Failed historical evidence preserved: run 188 (2,850 passed, 10 failed, 1 hardware skip; §15.69) and run 189 (2,863 passed, 1 failed; §15.71), both corrected test-only | Intermediate CI gate **closed and accepted** (30 Nov 2026). **Open:** final CI and Phase 8 closure (CP4C, after CP4B) |
| Option 1B refinement (P8-OPT1B, owner-approved after CI 205) | Migration 0005 `fixture_versions` (triggers; truthful initialisation verified on two disposable real-data copies); matchup identity verification; retention with disclosure; pre-change prices not actionable; `tests/test_phase8_option1b.py` (24) and the amended CP4R tests; synthetic browser lifecycle at 390/768/1280 (`phase8_option1b_fixture_versions.md`). CI 205 remains the evidence for the earlier baseline | Implemented; **CI 206** (`529a264`): 3,268 collected, 3,267 passed, 1 hardware skip, 0 failed, 0 errors (P8-CI206); accepted by the owner (corrected baseline at the time), superseded as closing baseline by CI 207 |
| Identity correction (P8-IDENT, owner decisions 1-4) | Shared matchup marker for State A and State B Your View context stamps; saved views of another or unverifiable matchup kept but never applied (session, account, rolling rounds, portfolio, review); stale cached forecasts left out; editions record markers; `tests/test_phase8_identity.py`, `tests/backend/test_backend_phase8_identity.py`; mutation checks; synthetic browser lifecycle at 390/768/1280 (`phase8_identity_architecture.md`) | Implemented; **CI 207** (`8be1399`): 3,315 collected, 3,315 passed, 0 skipped, 0 failed, 0 errors (P8-CI207); **accepted, Phase 8 closed (P8-CLOSE)** |
| No unauthorised provider, protected-database, infrastructure or deployment action | Records §15.62–§15.67: only the authorised 6 counted requests (§15.66); disposable stores only | Covered |
| Hosted items mapped (§9.4) | §9.4; page timings now include the CP4A local observation (§15.67) | Covered (hosted checks remain F3 obligations) |

## Findings and their resolution (owner, 29 Nov 2026; §15.67)

1. **"Rewards" wording:** applied to user-facing strings only (the gap above is closed).
2. **Research list empty state:** a genuinely empty week now says "No upcoming fixtures are available for research this week. Please check back later." Filtered-out results keep their own message, without the obsolete date-range advice.
3. **R5 calendar-dependent test:** corrected (test only) with the existing CP3A-5 `research_kickoff` helper; verified inside the late-Sunday window.
4. **Intermittent browser timeout** (`test_phase8_cp3a1.py::test_browser_navigation_at_three_widths`): one failure in the first full local root run, passed when rerun alone; no change; a specific observation for the intermediate full CI run.

## Phase 8 closure (P8-CLOSE, 5 Dec 2026)

Closing baseline: **CI 207** (run ID 47527770350, commit `8be1399`), 3,315 passed. CI 205
(`f6316b4`) and CI 206 (`529a264`) remain valid historical evidence for the earlier
baselines. Accepted scope and preserved obligations: register rows P8-CLOSE, P8-CI207,
P8-IDENT and INTEGRITY-REVIEW-1-SCOPE.
