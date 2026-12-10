# CP9.6 financial configuration and combined B/C: implementation report (10 Dec 2026)

**Status:** implemented locally and pushed with `[skip ci]`, for owner review. No integrated CI,
paid call, API-Football request, refresh or migration. CP9.6-D and E have not started.

## 1. Financial configuration (P9-CEILING-20)

| Item | Change |
|---|---|
| One authority | `match_research/budget.py`: `APPLICATION_CEILING_USD = 20`, `HISTORICAL_APPLICATION_CEILING_USD = 10`, `MONTHLY_REVIEW_POINT_USD = 16` |
| Fail-closed guard | `require_authorised_ceiling`, called by `runtime_from_env` before any client is built. It refuses an unset, unparsable, zero or negative, non-finite or above-US$20 `LUCY_MONTHLY_BUDGET_USD`, so the US$50 code default can never apply silently |
| Review point | `usage_summary` adds `review_point_usd` and `review_point_reached`. Informational only: `budget.check` still refuses only at the ceiling (tested) |
| Calibration programme | `programme.py` records the C2/C3 programme as closed. US$12/15 are kept for the historical runners and records only |
| Historical runners | c2a, c2b_run and c3l_run keep their US$10 pin, now read from the authority (`C2A_APPLICATION_CEILING_USD is HISTORICAL_APPLICATION_CEILING_USD`), so they reproduce their records and are not reused for future verification |
| Unchanged | `usage_v2` settlement, the 1.25 safety factor, reservations, atomic and idempotent settlement, unknown and abandoned handling, limits profiles, development daily limit 100, private conversation not day-counted, 2 private lookups in flight, runaway guard 30 in 10 minutes, estimate-based reconciliation, historical rows and counters |

**Deviation from plan §7.1 row 3, with reason.** The plan proposed pointing the historical
runners at the US$20 authority. They now read the historical US$10 from the same authority
instead. They are closed calibration tools, and keeping their exact pin preserves their records'
interpretation (owner: "preserving historical records and their original interpretation") while
leaving only one source for both values.

**Headroom:** US$20 − US$9.029403 = **US$10.970597** for December, assuming no spending since.
The runtime value takes effect only when the owner sets `LUCY_MONTHLY_BUDGET_USD=20` for the Lucy
runtime (CP9.6-D/F). Nothing in the owner's environment was changed.

## 2. Month-boundary review (owner item 7; C3 item 1)

**Method:** focused tests in memory and on PostgreSQL. A usage_v2 lookup is reserved at 23:58 SAST
on 31 January and settled or swept after 00:00 on 1 February.

| Question | Result | Evidence |
|---|---|---|
| Extra headroom in the earlier month? | **No.** The open reservation counts in full while it is open; a second reservation in January is refused | `test_open_reservation_creates_no_extra_headroom_in_the_earlier_month`, PG `test_no_extra_headroom_…` |
| Double charge? | **No.** One cap-relevant settlement row; a duplicate settlement returns False | `test_cross_month_settlement_is_charged_once…`, PG `test_settled_once…` |
| Expenditure disappearing? | **No.** The charge is in the settlement month (February); the ledger total across both months equals the one settlement | same tests |
| Either ceiling bypassed? | **No.** Enforcement counts unsettled reservations of any age in every month | `test_still_open_reservation_counts_against_the_next_month`, PG equivalent |
| Abandoned across the boundary | Swept once at the full reservation in February; late usage adds nothing (accepted conservative limitation) | `test_abandoned_cross_month_…`, PG equivalent |

**Gap found and corrected (reporting only, not enforcement).** The monthly usage summary counted
only reservations opened in the current month. A reservation opened in January and still open in
February was missing from February's "open reservations" and "headroom", which overstated headroom
by that amount for up to 300 s. Enforcement was already correct. `summarise` (in memory) and the
PostgreSQL `usage_summary` now include earlier-month unsettled usage_v2 reservations; their
cap-relevant amount is 0, so month totals are unchanged. The new tests fail without the fix and
pass with it.

**Retained as an accepted limitation:** a reservation is charged in its settlement month. This is
an attribution choice, not an enforcement gap.

## 3. Match Lab Power & Tempo (CP9.6-B)

New `app/power_tempo.py` builds the card. `app.with_power_tempo` places it directly after the
"Match analysis" card, ahead of the Weekly Challenge panel and the bookmaker card. `render_detail`
is unchanged, so the existing layout contracts and tests stand. The card reads in one transaction,
cached by fixture, payload identity and cutoff.

**Level 1 (default):**
- Two team cards in consistent home and away colours, showing Power and Tempo scores, the rank of
  N and the position words. Tempo influence is given in words from the service's magnitude band
  ("Slightly higher-scoring influence").
- "How they compare": a short football story from the service descriptors (State A only), with
  the fixed note "Descriptive only … already part of the estimated goals and don't change them".
- **League Power & Tempo** chart (Plotly): Power on y, Tempo on x, dashed reference lines at 50,
  dynamic ranges that always include 50 and every team, the two teams labelled and coloured, the
  others muted, and hover or tap for team, scores, ranks and influence.
- **Last five matches**: Power and Tempo line charts over each team's own last five matches, with
  hover or tap for date, opponent, venue, result, score and rank, and gaps for unrated points. On
  desktop both charts show; at phone width there is one chart with a Power/Tempo toggle. The
  caption says the dates differ.

**Level 2:** native `details` popovers for the card ("What are Power and Tempo?") and each team's
Tempo meaning, explaining what the figure is, what it is relative to, its size, and that it is
already included. Links lead to Training Ground topics. They work with click, tap and keyboard.

**Level 3 (collapsed):**
- league scoring environment;
- sortable league table (client-side toggle);
- scoring across leagues;
- technical details: raw ratings, team Tempo effects, mean and SD, Power and venue ratios, the
  expected-goals ratio with venue, the combined Tempo effect with its explanation, estimated goals
  quoted (not recalculated), the service's summary sentences verbatim, Power-score movement tables
  ("+0.8 (team +0.9, league 0.0)" plus the template text), and provenance (cutoff, Goal Model,
  rating id).

**States** (C3-A §6.2 wording):
- European competition;
- league below 20 matches (with the count);
- scores not yet available (with the number still to qualify);
- no Goal Model estimate (ratings without the matchup story);
- statistics updating (`ratings_inconsistent`);
- early season.

Ratings never block Match Lab: any failure shows "temporarily unavailable".

**The UI computes nothing.** Every number is a service display string or the payload's estimated
goals. Charts plot service fields; wording maps service categories.

## 4. Training Ground topics 8–10 (CP9.6-C)

`screener/example_league.py` runs the production Goal Model and ratings service on the Appendix A
Example League (the C3-B golden fixture). `app/challenge/training_pt.py` only formats.

- **Topic 8, Understanding Power:** 50 is average; score against rank against effect size; Power is
  not a win probability (Ashford stronger, yet Home 40.7% / Away 34.6%). "How Power is calculated":
  H, A and g; E_for and E_against; attack and defence with k = 12; S; raw Power = 100·S²; the score
  formula; ranks; the nested "Why the average is 50, and what the SD does"; the given-parameter
  note.
- **Topic 9, Understanding Tempo:** the scoring environment, not speed; a high score can mean a
  small effect (Glenmoor 67.5 ≈ +1.8%); two teams' effects multiply and almost cancel. "How Tempo
  is calculated": k = 96; T; raw Tempo = 100·T; team and combined effects; why the Tempo SD is
  small.
- **Topic 10, Using Power and Tempo together:**
  - the four-stage strip (Decide includes not betting);
  - a static league chart;
  - the four screening examples, as hypotheses;
  - the runner analogy, the C3 Barcelona example and Ashford's 4-1 at Fairhaven decomposition;
  - "A likely winner is not necessarily a good bet";
  - why Power and Tempo are not added again.
- **Complete worked example, Brookvale v Ashford:** fifteen expandable steps.
  1. the data (records table, all 40 results);
  2. H, A, g and the given k values;
  3. attack and defence for both teams;
  4. raw Power;
  5. raw Tempo;
  6. the league table of raw values with mean and SD;
  7. scores with substitution;
  8. ranks;
  9. the chart;
  10. the Power balance;
  11. venue;
  12. Tempo effects;
  13. estimated goals by the model formula;
  14. the Poisson table and market probabilities;
  15. interpretation and markets worth investigating.

  Links go to topics 6 and 7 rather than duplicating them.

Topics 1–7, their anchors and navigation are unchanged. Ten chips and ten cards.

## 5. How the simplicity principles were applied

- **Default card:** two scores, two ranks and position words per team, one influence phrase for
  Tempo, a single paragraph story, and two charts. There are no ratios, percentages, raw ratings,
  SDs or decomposition by default.
- **Tempo:** words first. Exact percentages are one tap away, with what they mean, what they are
  relative to and that they are already included.
- **History:** the decomposition is moved from the default tooltip into the technical table; the
  default tooltip is date, match, result, score and rank.
- **No repetition:** estimated goals and probabilities are not repeated in the card (they are
  already in Match Lab); estimated goals are quoted only in technical details.
- **Training Ground:** each topic opens with plain explanations; formulas are one level down; the
  full numerical walk-through is one more level down and labelled hypothetical.

**Typical-fan review (self-assessment):**
- The key figures are visible at a glance.
- The terms are explained in one tap.
- No unnecessary numbers appear by default.
- Technical detail is reachable.
- The story says what the match looks like.
- The wording on the chart is the one place where scores could still be over-read; the caption
  and help address it.

## 6. Material deviations from the approved wireframes

1. The card heading row carries one help icon instead of a separate definitions paragraph. Owner
   refinement 3.1: shared contextual help rather than repeated definitions.
2. The Tempo "−1.5% goals" lines became influence words, with the percentage in help. Owner
   refinement 3.2.
3. The matchup bullet list became one story paragraph; the service's sentences moved to technical
   details. Owner refinement 3.4.
4. The history hover shows score and rank; decomposition is in technical details. Owner refinement
   3.6.
5. No "Ask Lucy" or "Analyse Match" buttons and no dock yet. Owner: build these with the workspace.
6. The historical runners keep the US$10 pin (§1).
7. The Tempo help popovers use the existing viewport-clamped popover behaviour, because at 390 px
   a plain popover opened partly off-screen.

## 7. Testing

| Suite | Result |
|---|---|
| `tests/test_cp96_finance.py` (authority, guard, review point, month boundary in memory) | 20 passed |
| `tests/backend/test_backend_cp96_month_boundary.py` (PostgreSQL) | 3 passed |
| Affected finance, research and calibration suites (budget, C2a, C2b, C3-L, C3-M, research service, runtime authorisation, PG budget and settlement) | 503 passed |
| `tests/test_cp96_power_tempo_ui.py` (service parity, levels, states, wording, charts, placement, topics, worked-example reconciliation, SD only in expandable detail, static) | 18 passed |
| `tests/test_cp96_power_tempo_browser.py` (390, 768 and 1280 px: card, help by keyboard, history toggle on phone only, table sort, every section open, no sideways scroll; Training Ground ten cards, worked example fully open, no sideways scroll) | 1 passed |
| Existing app, Match Lab, Training Ground and ratings suites, including their browser journeys | see §7.1 |

Deliberate test updates:
- production-runtime tests now set `LUCY_MONTHLY_BUDGET_USD=20` (the new guard);
- the Training Ground tests count ten cards and chips (topics 1–7 keep their order);
- the §15.50 vocabulary safeguard ("standard deviation" and similar) now applies to topics 1–7,
  because the owner asked for the Power & Tempo SD in topics 8–10's expandable detail. A new test
  keeps it out of their default text.

Lint and format are clean.

### 7.1 Regression

Existing app, Match Lab, Training Ground, ratings and calibration suites (26 files, including
their Playwright journeys at three widths): **598 tests, all passing** after two corrections made
during the run:

1. The first placement put the card inside `render_detail`. That shifted positional layout
   contracts (14 failures in `test_app`, `test_match_lab`, `test_detail_layout` and
   `test_match_context`). The card is now inserted at page assembly instead, leaving
   `render_detail` byte-for-byte as before.
2. The Training Ground count and vocabulary updates described above.

Re-run of all affected files after the corrections: 118 passed. Import and isolation guards
(`test_football_tools_isolation`, `test_owner_tools_isolation`, `test_config_version_guard`):
65 passed. No integrated CI was run, as authorised; the consolidated run is CI227 at CP9.6-F.

## 8. Known limitations

- The full card can only be seen with a store holding Engine 3.1.0 estimates for a league with at
  least 10 teams rated. The local preview uses the C3-L scratch copy (data up to 17 Nov 2026). The
  owner's sealed Cycle B store is suitable read-only. No refresh was made.
- The movement tables in technical details show Power only (Tempo movement is in the history chart
  values); this keeps the section short.
- The cross-league section reads every domestic league's snapshot once per cutoff; it is cached,
  and a cold render takes about 1 s on the local store.
- The history and table toggles are client-side and hold no state across navigation, by design.

## 9. Revised estimates

| Item | Development (h) | Owner (h) |
|---|---|---|
| Calculation-transparency addition (inside C) | +4–5 | +0.5–1 |
| CP9.6 total (revised) | 68–101 | 11–17.5 |
| CP9.6 remaining after B/C (D 20–30, E 12–18, F 5–8) | 37–56 | 5–8 |
| Remaining Phase 9: CP9.6 remaining + 9.7 22–36 + 9.8 22–35 + 9.9 20–30 + 9.10 17–26 + Power & Tempo items 11–19 | **129–202** | |

---

## 10. Owner refinements before acceptance (10 Dec 2026)

| # | Request | Change |
|---|---|---|
| 1.1 | Tempo help as a model effect | `power_tempo.tempo_help_text`: "{Team}'s Tempo increases/reduces the model's estimated goals for both teams by approximately X%, compared with neutral Tempo, all else being equal. This is a very small / modest / noticeable effect and is already included in the estimated goals." Built from the service's effect, direction and magnitude band; the earlier observed-goals wording is removed |
| 1.2 | History legend | A small colour legend (home and away team names) beside "Last five matches", on desktop and phone; layouts unchanged |
| 1.3 | Tempo movements | Technical details now hold Power and Tempo movement tables behind one compact "Power movements / Tempo movements" switch (client-side). Same service fields: score, rank, change split into team rating and league movement, and the movement template text |
| 1.4 | Scatter axis direction | Axis titles "Power score (stronger →)" and "Tempo score (higher-scoring →)"; nothing else added |
| 2.1 | Standardisation precision | Topic 8: a common statistical scale does not make leagues comparable. Eligibility text now comes from the production constants: 20 eligible league matches (`goal_model.COMPETITION_MIN`), at least 2 matches per rated team (`TEAM_MIN`), every team rated and at least 10 rated teams (`ratings.SCORE_MIN_TEAMS`), matching `ratings.standardise`. Rules unchanged |
| 2.2 | Scatter interpretation | Topic 10: vertical separation is a difference in underlying scoring strength; venue and the rest of the model can change the actual matchup; high Tempo scores are screening signals to check against the effect size |
| 2.3 | Break-even | "1 ÷ 1.20 = 83.333...%: at exactly that chance you break even, and only a higher true chance gives a positive expected value"; the 80% example still loses 4 per 100 (computed) |
| 2.4 | Worked-example precision | Notes added: intermediate values shown to 4–6 decimal places and recomputing from them can differ in the last digit; the Poisson rows stop at 5 goals so they sum to just under 100%; Home, Draw and Away display 100.1% through rounding only. k = 12 and k = 96 are marked "(fixed parameter)" where used |

**Reconciliation test (2.4).** New `test_worked_example_intermediate_values_match_production_exactly`:
- for both teams, attack and defence (k = 12 and k = 96), strength and tempo equal the
  production `goal_model.estimate` and `ratings.league_ratings` values as identical floats;
- raw Power, raw Tempo and the Tempo effect match the service;
- λ equals the estimate and matchup values exactly;
- the combined multiplier equals T_home × T_away;
- probabilities equal `goal_model.markets(λ)`, with Home + Draw + Away = 1;
- the Poisson rows equal `poisson_pmf`;
- the displayed figures are the rounded production values.

This complements the existing tests: the C3-B golden tests in `tests/test_c3b_ratings.py` (league
rates, Ashford's parameters, the full table, the matchup, the history) and
`test_worked_example_reconciles_with_production`.

**Financial confirmation (3).** The US$10 pin lives only in `research_eval` (the closed calibration
runners). A new static test, `test_historical_us10_pin_cannot_reach_normal_operation`, proves that
no application, research-service, budget, tools, provider, backend or screener module imports
`research_eval`. Normal Lucy operation is governed only by the US$20 authority and the runtime
guard. The owner scripts for those runners set `LUCY_MONTHLY_BUDGET_USD=10` inline for their own
command only, which overrides any shell value, so they also stay reproducible.

**Integration confirmation (4).** The card is added in the real `/lab` Match Lab callback
(`app.update_detail` → `with_power_tempo`), not only the preview harness; the preview tool runs
the real app (`create_app`). New browser test
`test_real_match_lab_route_and_fixture_switch_without_stale_card` on the normal route:
- the analysis card, then the Power & Tempo card, then the bookmaker card, in that order;
- after in-app navigation to another fixture, the header and card show the new fixture (Kaizer
  Chiefs v Orlando Pirates, "20 eligible matches … (currently 12)") with no early-season text
  left over from the first;
- no page errors.

The view model is cached per fixture, payload identity and cutoff (unit test). Existing bookmaker
and layout suites pass.

**Tests:**
- New and affected files: 224 passed (CP9.6 UI, browser, finance, Training Ground, app, Match
  Lab, detail layout, match context, C3-B ratings).
- PostgreSQL month boundary: 3 passed.
- Lint and format are clean. No integrated CI.

**Remaining limitations:**
- At phone width the movement tables scroll sideways inside their box (five columns).
- The full card needs a store with Engine 3.1.0 estimates for a league with at least 10 rated
  teams.

## 11. Owner review follow-up: Home row click intermittently did not open the Match Lab

Found during owner local review. Clicking a fixture on Home sometimes did nothing. The
cause predates CP9.6: the same click re-rendered the research list (to move the highlight),
replacing the row components whose click opens the Match Lab, and Dash discarded the
navigation whenever the list response arrived first (about half of clicks in a reproduction;
identical on the pre-CP9.6 commit). Fix (`app.py`): a row/card click now only updates the
selection; the highlight moves via a small clientside callback. Tests:
`tests/test_home_row_navigation.py` (6 fresh clicks; fails without the fix, passes with it),
`test_page_and_selection_transitions` updated to the new contract, and the existing
selection-highlight browser test still passes. 301 passed across the Home, Match Lab, layout,
context, guidance, CP3A, R4 and CP9.6 suites. The local preview instructions now set `EV`
explicitly.

## 12. Owner review after local testing: simplification (commit f08e1b3)

Authorised immediate changes (owner sections 2 and 3), presentation only:

- **Removed from the Match Lab page:** both movement tables and the whole Technical details
  section. The ratings service, history decomposition, exact Tempo effects, provenance and
  their tests are unchanged and remain available to Lucy.
- **Tempo help:** "{Team}'s Tempo suggests a slightly/moderately/clearly higher/lower-scoring
  match environment. This is already reflected in the model's estimated goals." Neutral: "a
  typical scoring environment". Uses only the service's existing direction and magnitude
  bands; no percentages; no improvement or deterioration wording (tested).
- **Average goals per match** (replaces "League scoring environment" and "Scoring across
  leagues", merged into one section): "Based on actual league results this season", every
  domestic league with this league highlighted, home and away rates, a labelled 2.5 line and
  a note that these are completed-match averages, not the model's estimate, and that the 2.5
  line does not by itself make Over 2.5 likely.
- **Layout:** the scatter fills the space beside the history charts on desktop (unused space
  tested below 90 px); shorter on phones; team labels no longer clipped at the chart edge; the
  phone Power/Tempo switch resizes the newly shown chart. History hover: team, opponent, date,
  score and result, score and rank.
- **Freshness:** "results up to {date}" under the scatter.
- **Training Ground:** the Brookvale v Ashford worked example and the links to it removed;
  "the C3 Barcelona example" replaced by plain football language; the Ashford illustration
  no longer shows raw ratings or the team/league split. Example data and the exact
  reconciliation test (`test_worked_example_intermediate_values_match_production_exactly`)
  kept.

Tests: 205 passed (CP9.6 UI and browser, Training Ground, ratings, app, Match Lab, layout,
context, Home row navigation). Screenshots: `docs/screenshots/cp96_refine2/`.

Broader layout proposal (owner section 4, not implemented):
`cp96_matchlab_ia_proposal_20261210.md` with wireframes in `wireframes/`.

## 13. Four-stage Match Lab (owner approval of the layout proposal, 10 Dec 2026)

Implemented as an extension of CP9.6-B/C. Information architecture and presentation only:
no change to Goal Model 1.1, Engine 3.1.0, Power & Tempo methodology, probabilities,
adjustment limits (match context ±1.00, categories ±2.00, steps of 0.05, estimated goals
0–10), the breakdown arithmetic (starting point + context + categories + manual), State
A/B/C rules, market/edge/EV calculations (`diski9.odds.value.compare`), persistence
(per-match `lab-store`, account Your View), entitlement or financial controls.

**Structure.** One framework, `app/stages.py` (Identify · Understand the matchup;
Investigate · Research the football; Evaluate · Form your own view; Decide · Compare with
the market), used by the Match Lab tabs and Training Ground topic 10 (and later Lucy).
`render_detail` children: header, a sticky summary + tab bar, four stage panels, the
bookmaker reference.
- **Identify:** model estimate (estimated goals, probabilities, "How it's calculated"), the
  full Power & Tempo card (unchanged charts: labels, 50 lines, dynamic ranges, team colours,
  legends, hover, history, freshness), statistics time basis.
- **Investigate:** form, the goals market's record, league positions and head-to-head as
  visible cards (no section dropdowns); one double-counting note. Lucy's future home.
- **Evaluate:** the adjustment grid (all five categories and "Your estimated goals", home and
  away, − / + steppers and typed values; ⓘ for each category's factors and guidance) and
  Your View (estimated goals against the starting point, "How your estimate is built",
  every market with Model / Yours / Change (pp)).
- **Decide:** one table (Outcome · odds, Model, Yours, Market, Your edge, Your EV, Model EV
  when adjusted); one glossary popover per concept; conditional positive-EV wording ("only
  if your probability is right; not a recommendation"); "Making no selection is always a
  valid decision"; the bookmaker reference; the Weekly Challenge panel (unchanged, explicit
  choice only) shown with Decide.
- **Summary (all stages):** model (or market-implied) estimated goals, Your View estimated
  goals only once adjusted, and the selected market's probabilities labelled "Model
  probabilities" or "Your View probabilities".

**Behaviour.** All panels are rendered and switched in the browser, so inputs, stores and
callbacks are unaffected by tab changes. The stage is kept (session) across market changes
and restores; a newly opened match starts on Identify. Charts in a newly shown stage are
resized. Arrow/Home/End keys move between tabs (`role="tablist"`).

**Adjustments.** Sliders removed (owner decision A). The − / + buttons set the existing
boxes in the browser (`STEP_JS`, same limits and formatting), so every edit takes the
existing parsing, ordering gate (ML-01), persistence and reconciliation path. ML-01 for
steppers: the edited box is not written back when the server's text equals what the
browser sent (rapid steps cannot be undone by a late response); typed text the server
reformats or rejects is still written back. Rebuild detection now requires every
non-pattern input of `adjust`. "Clear Section B" was folded into Reset.

**Training Ground.** Topic 10 uses the shared stage names and meanings; the heading is now
"When a team improves but its score barely moves", and the example reads "moved by only
+0.2: a limited improvement".

**Tests.** New `tests/test_cp96_matchlab_stages.py` (structure, shared names, summary
labels, Power & Tempo in Identify, decision neutrality in States A and C, no Lucy UI yet,
demo store = worked example; browser at 390/768/1280: stage switching, two quick steps both
applied, Decide only shows the reference, market change keeps stage and Your View, charts
resized after a hidden stage, keyboard navigation, a new match on Identify with its own
view, the first match's Your View restored). `tests/demo_store.py` (Example League as a
fully rated league) for browser checks and screenshots. Layout-dependent tests across the
Match Lab suites rewritten to the new structure with the same values asserted; the ML-01
delayed-response browser test now uses steppers and Reset.

Screenshots: `docs/screenshots/cp96_stages/` (all four stages, 390/768/1280).

## 14. Final Match Lab and Training Ground UI refinements (owner review of e2ed6bb, 10 Dec 2026)

Presentation, navigation and accessibility only; one behavioural fix (rapid edits, below).
No change to Goal Model 1.1, Engine 3.1.0, Power & Tempo methodology, scoreline and market
arithmetic, adjustment categories, limits and increments, State A/B/C, persistence,
entitlements, Weekly Challenge or financial controls.

1. **Scoreline chances and market totals** (`scoreline.section`): one section inside the
   collapsed "How it's calculated" in Identify. The grid (larger cells, full column width) is
   on the left and the reconciliation (scores shown, other scores, model total) on the right
   at desktop widths; stacked below 900 px. Shared text consolidated (one baseline/independence
   note above, one most-likely/0.0%/rounding note below); colours, highlight, legend, other
   scores, provenance line and Training Ground link unchanged. Display fix: a floating-point
   residue (−1e-17) showed as "−0.0%"; now "0.0%" (display only).
2. **Investigate cards:** League positions and Head-to-head stretch to equal height side by
   side (grid `align-items: stretch`, footer pushed down; natural heights when stacked).
   Same structure in both: title, source line, table, context note. Head-to-head text
   condensed ("Last N meetings in the stored leagues"; "'Older': more than one season ago."
   only when an older meeting is shown); competition shown under each match line so rows read
   cleanly on phones; dates and older indicators kept.
3. **Matches used for recent form:** moved out of "Calculation and detail" into its own
   collapsed expander in the Recent form card (no nested expanders; both teams' lists and the
   eligibility rules unchanged). Every Match Lab expander now shares the Power & Tempo style:
   tinted panel, whole header clickable, circled +/− indicator, hover and keyboard focus
   states; native `<details>` keeps the accessible expanded/collapsed state and Enter/Space.
4. **Evaluate:** Your adjustments and Your View stretch to the same height side by side.
   Intro wording is the owner's: "Adjust only for information the model has not already
   captured. Judge each team separately and leave an adjustment at 0.00 when the evidence is
   unclear." (`lab.EVALUATE_INTRO`). The shared `FACTORS_NOTE` is unchanged because it is
   hash-pinned and used in Lucy's methodology prompts (CP9.2 D2).
5. **Stage navigation:** a secondary navigation bar headed "Analyse this match" with one
   icon per stage (target, search, sliders, scale), button styling with hover, focus and
   pressed states, and a teal active state (tinted fill, filled icon, underline). Short
   descriptions on desktop; icon + name and 56 px touch targets on phones. Free navigation,
   keyboard arrows, stage kept across markets, Identify for a new match: unchanged.
   **One-frame flash fixed:** the visible stage now follows the selected tab button (CSS
   `:has()`), which arrives in the same render as the panels; the page class remains as a
   fallback for browsers without `:has()`. A per-frame browser check confirms the new match
   only ever shows Identify (and fails against the previous rule).
6. **Training Ground:** nine topics in three levels, each with heading, icon, subtitle and
   accent (Foundation teal #2DD4BF, Intermediate blue #60A5FA, Advanced gold #F2B84B; topic
   numbers in the level colour). Three level shortcuts replace the ten topic chips. Topics
   stay individually expandable, collapsed by default; no locks, progression, tracking,
   quizzes or persistence. "Understanding Power" and "Understanding Tempo" combined as
   "Understanding Power & Tempo" with distinct Power and Tempo subsections (all approved
   content and the two calculation expanders kept; one shared key idea). Links: `#tg-power`
   (the combined topic) and `#tg-power-tempo` (now "Using Power & Tempo together") keep their
   anchors; `#tg-tempo` is now the Tempo subsection, and the page script opens the containing
   card and scrolls to it. All other anchors unchanged; every app link was checked against
   the topic anchors.
7. **Rapid edits (defect found and fixed).** The mobile screenshot was a capture taken
   mid-update, but a rapid multi-box probe found a real defect: a late response for an edit
   to one box wrote the stored text back into *other* boxes, overwriting edits still in
   flight (e.g. 3 × + and 1 × − on one category plus a context step ended as +0.05 and 0.00
   instead of +0.10 and +0.05; every display still agreed, so nothing looked inconsistent).
   Fix (`app._write_back`, generalising the stepper rule from §13): a box is written back
   only when the server's text differs from what the browser sent in that call (derived
   totals, reset, restore, reformatted or rejected entries). Edits Dash merges into one call
   are all applied in order (`triggered_edits`); a rebuild's call still applies only its one
   merged edit or reset. A restore (rebuild from an older store) or a reset still writes
   every box, as before. ML-01 ordering gate, revision checks and persistence unchanged.
   Verified at 390/768/1280 (boxes, Your View, breakdown and summary converge to 0.25 / 0.10
   / +0.05, 1.81–1.48); the browser check fails if the old write-back is restored.

**Tests.** `test_cp96_matchlab_stages.py` adds the combined scoreline section, Investigate
card structure and separate matches expander, navigation bar, write-back rules, and in the
browser: keyboard-opened expander, side-by-side/stacked scoreline, equal heights at desktop,
rapid multi-box convergence, and the per-frame no-flash check. Training Ground tests cover
nine topics in three levels, the combined topic's content, alias resolution and the
`#tg-tempo` deep link. Layout-dependent assertions updated without weakening values.
`test_a3_guidance_browser` had an intermittent timing race (found under parallel load,
about 1 in 6 runs): it checked whether the Home results row was visible before the list had
rendered and then clicked the phone card, which is hidden on desktop. It now waits for the
list first; 8/8 passes under parallel load afterwards. Test timing only; the same assertions.
Demo store: five earlier Brookvale v Ashford meetings and one Carrow v Glenmoor meeting
(previous seasons, never used by the model, form or ratings) so head-to-head has content.

Screenshots: `docs/screenshots/cp96_refine3/` (ml_* and tg_* at 390/768/1280).

## 15. Owner acceptance of CP9.6-B and CP9.6-C (10 Dec 2026)

**CP9.6-B and CP9.6-C are formally accepted by the owner.** Approved: the four-stage Match Lab,
the revised stage navigation, the scoreline layout, consistent expanders, aligned cards and the
three-level Training Ground; also the rapid-edit correction (§14 item 7) and the browser-test
synchronisation refinement.

- **Accepted implementation evidence:** commit `ce87b77` on `feature/phase-9-lucy`; 1,055
  targeted tests passing locally (lint and format clean), including browser checks at 390, 768
  and 1280 px.
- **Kept as regression protection:** the rapid multi-box convergence and per-frame no-flash
  browser checks, the `_write_back` / `triggered_edits` unit tests, and every existing
  mathematical and behavioural safeguard.
- **Integrated CI:** retained for CP9.6-F as agreed (not run for B/C).
- No further Match Lab or Training Ground visual refinements are required at this stage.
- Next: CP9.6-D authorised (Lucy workspace and text interaction); CP9.6-E, CP9.6-F, CP9.7 and
  later are not authorised.
