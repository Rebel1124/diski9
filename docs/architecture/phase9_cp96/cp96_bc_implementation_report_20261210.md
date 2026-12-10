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
