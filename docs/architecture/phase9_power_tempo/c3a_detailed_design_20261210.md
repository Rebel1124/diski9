# CP9.5-C3-A Power & Tempo: detailed design

**Status: accepted by the owner on 10 Dec 2026, with the refinements recorded in §0.1 and §15.**
Prepared by Claude under the owner's C3-A authorisation (design and documentation only). C3-B is
authorised separately (§0.1).

**Not authorised by this document:** production code, migrations, UI changes, provider or
API-Football calls, paid calls, fixture or store refresh, financial changes, or changes to any
sealed or historical record.

**Starting point.** The accepted architecture (P9-PT-CLOSED: D1–D26, O1–O4, U1–U5) is the
authority. The final acceptance record (`67ae13ae…f70`) prevails over the earlier documents in
this directory. This design **adds detail; it does not reopen any accepted decision.** No material
issue requiring a change to the architecture was found (§14.1 lists the points examined).

**Evidence used (offline, read-only, no network):**

- source inspection at `dd9cc23`:
  - `screener/goal_model.py` (Goal Model 1.1) and `screener/engine.py` (`MatchStore`,
    `league_matches`, `league_baseline`, `ENGINE_VERSION` 3.1.0);
  - `football_tools/` (registry, envelope, `research_input`, `analytics` execution contexts);
  - `match_research/projection.py` (`INPUT_VERSION = "match_research.input/1"`) and
    `contracts.py` (`BASELINE_INCORPORATES`);
  - `owner_tools/tools.py`;
- a **fictional ten-team league** computed with the production Goal Model functions (§3,
  Appendix A; fully reproducible);
- threshold evidence: **5,243 point-in-time fixtures** across the eight stored leagues, seasons
  2023–2025, computed with the production functions on the local read-only store copy (§4.4).
  These figures are illustrative and come from the local store, not the Mac's sealed store.

---

## 0.1 Owner acceptance (10 Dec 2026)

The owner accepted this design and decisions P1–P6 with these refinements, all incorporated below:

- **P1:** approved. Relative strength is always worded as a **"Power edge"** or a **"model-derived
  Power advantage"**, never a bare "edge", so it cannot be confused with a betting edge or positive
  expected value. Tempo effect categories apply to the **absolute magnitude** of the effect, with
  its direction preserved. A high Tempo score or rank must never exaggerate the actual effect on
  estimated goals.
- **P2:** the League Scoring Environment descriptive bands are **removed**. The actual average goals
  per match is shown beside the 2.5 reference point, with wording that never implies average goals
  alone establish Over or Under 2.5 probabilities. One early-season flag (until every team has five
  eligible league matches) is **informational only** and never restricts otherwise eligible data.
- **P3:** approved. C3-D is merged into C3-C. C3-B is accepted on focused local tests and a concise
  report. One integrated CI runs at C3-C; no further CI runs without a genuine material issue.
- **P4:** **probes only**, with a maximum of **US$0.50**, subject to separate paid-execution
  authorisation. The optional investigation is removed. The purpose is to confirm Lucy's
  interpretation of trusted ratings, not to recalibrate research or collaborative judgement.
- **P5:** approved. The Match Lab panel is the first CP9.6 increment after the relevant C3 gates;
  detail such as the history decomposition sits in tooltips or expandable explanations.
- **P6:** noted. No financial limit changes. The operating budget is reviewed before CP9.6 live use.

**Principles reaffirmed:**

- raw ratings and league-relative scores stay distinct;
- every accepted formula, eligibility rule, reconstruction rule, version, replay guarantee,
  read-only boundary and research-state permission is retained;
- reconstructed history is labelled retrospective and never implied to have been available in real
  time;
- ratings never modify the Goal Model, justify an estimated-goals adjustment, establish betting
  value or create a synthetic baseline;
- the market-identification and educational framework stays research context only.

**C3-B authorised** (10 Dec 2026): the deterministic ratings service with focused local tests. Not
authorised: C3-C, the CP9.6 UI, paid calls, API-Football requests and migrations. No integrated CI
at C3-B.

---

## 0.2 Owner addition: Training Ground topics 8–10 (10 Dec 2026, CP9.6 deliverable)

The owner added an explicit **CP9.6 deliverable** alongside the Match Lab Power & Tempo panel:
three new Training Ground topics. This is an initial structure, to be refined at CP9.6 detailed
planning. Ideally the topics are built with the Match Lab enhancements so that both ship together.
**This does not authorise CP9.6 implementation.**

| Topic | Content |
|---|---|
| **8. Understanding Power** | What Power measures; raw ratings and league-relative scores; the league average of 50; league rankings ("rating rank"); relative scoring dominance; venue effects; Power is not win probability or betting value |
| **9. Understanding Tempo** | What Tempo measures; the scoring environment; league-relative position against the absolute effect on estimated goals; combined matchup Tempo; Tempo is not physical playing speed or tactical style |
| **10. Bringing Power and Tempo together** | Reading the league scatter plot (Power vertical, Tempo horizontal); comparing teams; matchup combinations; historical rating movements, including why league-relative scores can move against raw ratings; the Identify → Investigate → Evaluate → Decide framework |

**Topic 10 includes:**

- simple, clearly labelled hypothetical worked examples covering:
  - evenly matched teams;
  - large Power differences;
  - higher-scoring environments;
  - lower-scoring environments;
- an example of why a strong team, or an interesting scoring environment, does not automatically
  represent positive expected value;
- the framework applied: Power and Tempo help **identify** hypotheses, which are then
  **evaluated** with estimated goals, probabilities, market odds and expected value.

**Principles:**

- Simple, concise and accessible, with practical examples and small visualisations.
- Hypothetical examples are clearly identified.
- The same terminology, methodology, thresholds and descriptions as the ratings service: the
  copy, descriptors and display strings come from the C3 service and the shared copy, never
  restated by hand.
- Power and Tempo are presented as descriptive, model-derived metrics. They are not standalone
  betting signals and not independent evidence for extra estimated-goals adjustments.
- Mathematical detail is kept to a minimum; advanced methodology is reserved for the owner's
  YouTube content.
- The existing seven Training Ground topics and their navigation are preserved; topics 8–10 are
  appended.
- Consistency is kept across Training Ground, Match Lab, Lucy and the future Jenkins experience.

The draft copy in §11 is source material for these topics. The Appendix A league can supply
worked examples, labelled hypothetical.

---

## 0.3 Owner addition: communication, screening purpose and voice accounting (10 Dec 2026, C3-M)

Applies to CP9.6 and later surfaces (decisions P9-C3M-COMMS, P9-C3M-LIMITS):

- **Match Lab panel (CP9.6):** plain-first copy; the summary sentence leads, figures sit behind
  it; screening wording ("worth a closer look for goals") is allowed, recommendation wording is
  not; the four stages (worth investigating, likely, positive expected value, selection) are kept
  distinct.
- **Training Ground topics 8–10:** written for newcomers with everyday analogies (the running-time
  analogy for league reference movement); topic 10 teaches screening at Identify and the hand-off
  to Evaluate and Decide.
- **Presenter (CP9.9) and voice (CP9.8):** the version 2 shared guidance
  (`ratings_discussion.DISCUSSION_GUIDANCE`) and `conversation_view` are used unchanged.
- **Voice and presenter accounting (CP9.6/CP9.8):** the OpenAI application ledger covers only
  OpenAI calls made through the application. Deepgram (speech to text), Cartesia (text to speech)
  and LiveKit (transport) are tracked today only by the spike's local ledger
  (`spikes/lucy/lucy_spike/budget.py`) and must not be described as covered by the application
  ledger. Before regular voice use: per-provider session monitoring, a combined monthly view, and
  provider-specific limits; a natural voice turn may make several underlying paid calls, so the
  runaway guard (initially 30 paid calls in 10 minutes) is reviewed during CP9.6 workspace and
  voice integration.
- **Lucy workspace wiring (CP9.6):** ordinary conversation and collaborative discussion are
  lookups of activity `conversation`; fact-checks with web search are `fact_check`; internal
  read-only ratings and data tools make no paid call and use no allowance. The deployment
  selects the limits profile by trusted server configuration (`LUCY_LIMITS_PROFILE`).

## 0.4 Closure (10 Dec 2026)

C3 is formally closed (P9-PT-C3-CLOSED; `c3_closure_record_20261210.md`). Future copy refinement:
describe Power as "underlying scoring strength according to our model" (Training Ground, Match
Lab, presenter, next guidance revision). CP9.6 requirements are §0.2 and §0.3, plus the CP9.6
list in the closure record.

## 0. Summary

| Topic | Design |
|---|---|
| What it is | A descriptive, interpretive layer derived from Goal Model 1.1. **It is not a new predictive model** and changes no estimated goals or probabilities. |
| Calculation | Raw Power = 100·S², raw Tempo = 100·T (unchanged, authoritative for every calculation). League-relative scores = 50 + 10·(raw − μ)/σ per metric and competition-season (presentation only). |
| Ownership | One pure module, `diski9.screener.ratings`, is the only place ratings, scores, ranks, matchup quantities, descriptors and display strings are produced. Match Lab, Lucy, presenter and (later) Jenkins only read its results. |
| Storage | **None.** Computed on read from one consistent read snapshot. No cache table, no migration, no Engine bump. The research seal is the only contemporaneous record. |
| Lucy | The State A original-research input gains a compact sealed `statistical_profile` at `match_research.input/2`. A read-only, personality-neutral `team_ratings` football tool serves discussion, presenter and Jenkins. Lucy quotes and never calculates. |
| History | The team's cumulative season ratings after each of its last five league matches, each standardised against its own date's league, with an exact split into a **team rating effect** and a **league reference effect**. Free of look-ahead by construction. |
| O4 thresholds | Approved (P1): four small descriptor families with borderline flags, versioned in `diski9.ratings.descriptors/1` (§4.4). |
| Match Lab | Data and presentation contracts specified (§6); **implemented in CP9.6**, not in C3. |
| Checkpoints | C3-B service → C3-C contracts, tool, methodology and offline evaluation (C3-D merged in) with **one** integrated CI → C3-L discussion probes only (≤ US$0.50, separately authorised) → CP9.6 Match Lab panel. |
| Effort | Claude **75–116 h** in total (previously 90.5–146.5 h), of which C3 is 40–62 h; includes Training Ground topics 8–10 (§0.2). Owner and review **10–17 h**. |
| Decisions | P1–P6 accepted by the owner with refinements (§0.1, §15). |

---

## 1. Purpose and boundaries

Power & Tempo re-expresses information **already inside** the Goal Model so that a person, or Lucy,
can see at a glance:

- how strong a team is, relative to its league (**Power**);
- whether its matches tend to produce more or fewer goals than the league's typical match
  (**Tempo**);
- how two teams' strengths and scoring environments combine in a fixture.

**Binding boundaries (unchanged):**

1. Goal Model 1.1, λ, probabilities, fair odds, edge and EV are untouched. Scores never enter any
   of them (structural test S10).
2. Tempo is a **goals-based scoring environment**. It is never physical speed, pressing intensity,
   possession speed or tactical style.
3. Ratings are already reflected in the State A baseline. They never justify an estimated-goals
   adjustment and are never evidence of mispricing (Q5, Q8).
4. Quantitative model interpretation (ratings) stays distinct from independently sourced
   qualitative research (news, injuries, tactics).
5. Within-league only. No UEFA ratings, and no comparison of scores across leagues. The League
   Scoring Environment may be compared across leagues (D26).

---

## 2. Rating methodology

### 2.1 Source data

All inputs come from the football store (SQLite), read inside **one read transaction** per
response (addendum C):

| Input | Source | Notes |
|---|---|---|
| Eligible league matches | `fixtures` (final; `stats_exclusion_reason IS NULL`; same competition and season; `kickoff_utc` < cutoff) | Play-off, awarded, abandoned, cancelled and postponed fixtures excluded, as today |
| League rates H, A | `goal_model.league_rates(store.league_matches(...))` | Neutral venues excluded (unchanged). No second implementation (L1) |
| Team records | `MatchStore.team_window(team, cutoff, None, ∞, competition_id, season)` → `TeamRecord.of` | Neutral-venue matches are included in team records (unchanged) |
| Season team list (population denominator) | `MatchStore.season_teams[(competition, season)]` | Schedule information only, never results |
| State A baseline | Cached Engine 3.1.0 payload (`screener_results`), `goal_model` block and `cutoff` | Used only for matchup quantities and the consistency guard |

### 2.2 Raw ratings (unchanged)

For each team, with Goal Model 1.1 functions used verbatim (`factors`, `strength_tempo`):

```
g      = (H + A) / 2
E_for  = n_home·H + n_away·A          E_ag = n_home·A + n_away·H          (venue-normalised)
a(k)   = (goals scored   + k·g) / (E_for + k·g)
d(k)   = (goals conceded + k·g) / (E_ag  + k·g)
S      = sqrt(a(12) / d(12))          T = sqrt(a(96) · d(96))
raw Power = 100·S²                    raw Tempo = 100·T
team_tempo_effect_pct = 100·(T − 1)
```

- 100 is the model's neutral benchmark (a = d = 1, also the no-data rating). It is not the league
  mean.
- `a = S·T` and `d = T/S` are only the idealised single-k relationship. They are never presented
  as how Diski 9 calculates (k_s 12 and k_t 96 differ).

### 2.3 League-relative scores (unchanged, D16)

Per metric X, over the population 𝒫 (N teams) at the cutoff:

```
μ = fsum(X) / N                              (teams ordered by team_id before any reduction)
σ = sqrt(fsum((X − μ)²) / N)                 (population sd, two-pass)
score = 50 + 10·((X − μ) / σ)
```

- 50 is the league average; 60 and 40 are one standard deviation above and below.
- Not percentages, probabilities, percentiles or bounded ratings.
- No clamping, winsorising or rescaling. With N ≤ 26, every score lies in [0, 100] by
  Samuelson's inequality (S5).
- Equal score gaps are equal **absolute** raw gaps (Δraw = σ·Δscore/10), not equal proportional
  gaps or equal matchup effects.

### 2.4 Reference population and eligibility

| Level | Rule | Unavailable reason |
|---|---|---|
| Competition | Domestic league in the existing eligible pool; UEFA 2 and 3 excluded | `european_competition` |
| League rates | ≥ 20 eligible matches **and** total goals > 0 | `competition_matches_insufficient` (with count) / `competition_goals_zero` |
| Team (raw rating) | On the season team list, with ≥ 2 eligible matches | `team_matches_insufficient` (with count) |
| Scores, per metric, on **each read snapshot** (D17) | Raw ratings available; **every** season team rated (N = M); N ≥ 10; all raw values finite and positive; σ > 1e-9·max(1, \|μ\|) | `population_incomplete` / `population_too_small` / `invalid_inputs` / `insufficient_spread` |

- **No default 50, no silent exclusion, no raw fallback in the primary view.** A team with an
  invalid value is named in diagnostics and is never dropped from the population.
- Availability is recomputed on every read. Coverage is **not** assumed to be monotone (S23).
- The two metrics are independent: one can be unavailable while the other is shown.

### 2.5 Rankings and ties

- Rankings use **unrounded raw values** (standardisation is strictly increasing, so the order is
  identical to the order of scores; S4).
- Descending, standard competition ranking ("1224"). A tie requires exact equality of the raw
  double. Display order within a tie: team name (case-folded), then `team_id`.
- Display: "3rd of 20"; a tie shows "=3rd of 20".
- The label is always **"rating rank"**, never "position", "table" or "standings".
- **Primary view:** ranks are shown only when scores are available (one population object for
  both).
- **Tool and technical details:** ranks over the rated teams are always returned, labelled
  `rank_population: "rated_teams"` with N of M.

### 2.6 Early season and minimum samples

| Threshold | Value | Source |
|---|---|---|
| League rates | 20 eligible matches | Goal Model 1.1 `COMPETITION_MIN` (unchanged) |
| Team rating | 2 eligible matches | `TEAM_MIN` (unchanged) |
| Team early-season flag | played < 5 | `EARLY_SEASON_MATCHES` (unchanged) |
| Scores | N = M and N ≥ 10 | D17 |
| **League early-season flag** (one rule for the whole section) | any season-list team has < 5 eligible matches | P2, approved |

- The flag is **informational only**: it adds wording and never withholds, suppresses or restricts
  otherwise eligible data. The separately agreed eligibility and standardisation rules (§2.4) are
  unchanged.
- While the league early-season flag is set, scores, ranks and the League Scoring Environment show
  the accepted wording (D18): "Early-season ratings: based on limited match data. Ratings may
  change substantially as more results become available."
- Measured duration: the flag lasted the first 50 matches (EPL 2025, 20 teams), 45 (Bundesliga,
  18) and 40 (PSL, 16). At these sample sizes the season-average goals figure has stabilised to
  a median error of about 0.11–0.23 goals (§4.4).

### 2.7 Missing, incomplete or unavailable data

Each level is resolved separately (D22), so a missing piece never hides an available one.

| Situation | Team ratings | Scores | Matchup quantities | League Scoring Environment |
|---|---|---|---|---|
| Valid State A payload, consistency guard passes | Yes | Per D17 | Yes | Yes |
| State A payload, guard fails (data changed after verification) | Yes (fresh) | Per D17 | **`ratings_inconsistent`** ("statistics updating") | Yes |
| No valid payload (State B, State C or no research context) | If eligible | Per D17 | **Never** (`matchup_requires_state_a_baseline`) | If ≥ 20 matches |
| A team below 2 matches | That team not rated, listed | `population_incomplete` | n/a | If ≥ 20 matches |
| League below 20 matches, or zero goals | None | None | None | Unavailable, with reason |
| UEFA fixture | None for the competition | None | None | Excluded from the cross-league list |

Gaps are never filled, interpolated, imputed or substituted from a previous season.

### 2.8 Promoted and relegated teams; league and season boundaries

- **Current season only** (Goal Model 1.1). A season is the `fixtures.season` key, so split-year
  seasons (August to May) and calendar-year seasons are handled identically.
- **Promoted teams** need no special case. They are rated after 2 eligible matches. Shrinkage pulls
  their early ratings towards the neutral 100, not towards a "promoted-team average", so a
  promoted side can look closer to average early on. Lucy states this limitation when it matters.
- **Relegated teams** simply do not appear in the new season's list. Nothing carries over between
  seasons or divisions.
- **No cross-season history.** History stops at the season start, so a team with three matches
  this season shows three points.
- **Each competition-season is its own population.** Leagues, seasons and cutoffs are never
  pooled.
- **Limitation:** a league with a mid-season split (championship and relegation phases) would need
  a reviewed population rule and a contract bump. None of the eight stored leagues has one.

### 2.9 Precision, rounding and presentation

Full IEEE-754 doubles throughout. Rounding happens **only** in the single formatter
`ratings.display(value, kind)`, contract `diski9.ratings.display/1`.

**Rounding rule:** half-up on the shortest decimal representation (`Decimal(repr(x))`), so that
2.925 displays as "2.93".

| Kind | Format | Example |
|---|---|---|
| `score` | 1 dp, no unit; never followed by "%" or "out of 100" | 67.6 |
| `score_change` | signed, 1 dp | +0.2 / −0.5 |
| `raw_power`, `raw_tempo` | 1 dp (technical details only) | 157.0 / 101.4 |
| `tempo_effect_pct` | signed, 1 dp, "%" | +1.4% |
| `ratio` | 2 dp, "×" | 1.26× |
| `multiplier` | 3 dp | 0.999 |
| `goals_per_match` | 2 dp | 2.93 |
| `rank` | ordinal "of N", "=" for ties | =3rd of 20 |
| population μ, σ | Power 1 dp; Tempo 2 dp (technical details only) | 103.6 / 30.3; 99.96 / 1.05 |
| λ, probabilities | the existing estimated-goals and probability formatters (reused, not duplicated) | 1.51 / 40.7% |

Two further rules:

- **Decomposition parts** are rounded independently. Where the parts do not add up exactly to the
  displayed change, the tooltip says "parts may not add exactly because of rounding".
- **Sealed profiles store the raw values and their display strings**, so a later formatter change
  can never alter what Lucy was shown.

### 2.10 Identity, model version, source snapshot and cutoff

Every result carries a `provenance` block:

| Field | Content |
|---|---|
| `class` | `current` (now, consistent snapshot) / `reconstructed` (now, at an earlier cutoff) / `sealed` (read from a seal; never computed) |
| `cutoff` | Calculation cutoff. For a fixture: the cached payload's cutoff (`min(as_of, kickoff)`); for history: the observation cutoff (§2.11) |
| `goal_model_version`, `params_hash` | `"1.1"`, `goal_model.params_hash()` |
| `ratings_contract` | `diski9.ratings/1` (raw definitions, population, ranking, reasons) |
| `standardisation_contract` | `diski9.ratings.std/1` (formula, sd, weights, availability, procedure, decomposition convention) |
| `descriptor_contract` | `diski9.ratings.descriptors/1` (the O4 categories and template wording, §4.4) |
| `display_contract` | `diski9.ratings.display/1` |
| `calculation_digest` | SHA-256 over the **effective inputs only**: each eligible match before the cutoff (fixture id, kickoff, home, away, FT scores, venue classification, eligibility as evaluated) and the ranking population as evaluated (season list, each team's eligible count, rated or not) |
| `source_digest` | SHA-256 over every competition-season fixture as read, including unplayed ones (**diagnostics only**; never evidence of drift) |
| `rating_id` | `ptr1:` + the first 32 hex characters of SHA-256 over canonical JSON {`calculation_digest`, `goal_model_version`, `params_hash`, `ratings_contract`, `standardisation_contract`, `cutoff`} |

Comparisons attribute each difference to a component (addendum B and amendment 1 §5.3): data
drift, model or parameters, ratings contract, standardisation contract, league-relative change
only, descriptor change, or formatter change only. Several components are listed together, and no
single cause is asserted.

### 2.11 Historical calculation, reproducibility and look-ahead

**Observation (D5).** The rating "after match X" is computed at cutoff = X's kickoff + 1 µs.

- It includes every eligible league match that kicked off no later than X, including
  simultaneous kick-offs, and none after.
- It uses the league rates, the population, μ and σ **at that cutoff**.
- So no later match can influence a historical point (S11, retrospective cutoff consistency).

**History window.** The team's last five eligible league matches this season. The point before
the oldest of the five is also computed, so that the oldest point has a change value. Points where
the league or team was not yet rated are gaps.

**What history is, and is not:**

- It is a **cumulative season rating observed after each match**. It is not a rating computed
  from those five matches only, and not a form indicator.
- It is **reconstructed from results as currently stored**. It is not necessarily what Diski 9
  showed at the time:
  - inclusion is by kickoff, not by when a result was recorded;
  - later score corrections change reconstructions;
  - points are computed under the current model and contracts.
- Labels say "reconstructed", never "historical rating", "frozen" or "immutable" (S18).

**Reproducibility:**

- exact repeatability within the pinned runtime;
- exact cross-surface consistency, because every surface reads the same service result;
- 1e-9 score-point tolerance when re-verifying a sealed score from its sealed raw value, μ and σ
  across implementations;
- the 1e-12 consistency guard on payload quantities (§5.4).

---

## 3. Worked numerical example

A **fictional** league, "Example League": ten teams, eight rounds, 40 matches. It was generated
deterministically and computed with the production Goal Model 1.1 functions. All match results
are in Appendix A, so C3-B can reproduce the figures exactly as a golden fixture. Cutoff: after
round 8.

### 3.1 League rates and League Scoring Environment

- 40 eligible matches; 68 home goals, 49 away goals.
- H = 68/40 = **1.700**; A = 49/40 = **1.225**.
- League Scoring Environment = H + A = **2.925**, displayed "2.93 average goals per match this
  season", shown beside the 2.5 reference point. There is no descriptive band (P2).

### 3.2 From model parameters to raw ratings (Ashford)

Ashford: 8 played (4 home, 4 away), 21 scored, 7 conceded.

```
g = (1.700 + 1.225)/2 = 1.4625
E_for = 4·1.700 + 4·1.225 = 11.7            E_ag = 4·1.225 + 4·1.700 = 11.7
k_s = 12: k·g = 17.55
  a_s = (21 + 17.55)/(11.7 + 17.55) = 38.55/29.25 = 1.317949
  d_s = ( 7 + 17.55)/(11.7 + 17.55) = 24.55/29.25 = 0.839316
k_t = 96: k·g = 140.4
  a_t = (21 + 140.4)/(11.7 + 140.4) = 161.4/152.1 = 1.061144
  d_t = ( 7 + 140.4)/(11.7 + 140.4) = 147.4/152.1 = 0.969099
S = sqrt(1.317949/0.839316) = 1.253102        raw Power = 100·S² = 157.0265
T = sqrt(1.061144·0.969099) = 1.014078        raw Tempo = 100·T  = 101.4078
team_tempo_effect_pct = +1.41%
```

### 3.3 Standardisation, scores and ranks (all ten teams)

Population: N = M = 10 (every team rated), so scores are available.

- Power: μ = 103.6039, σ = 30.2989.
- Tempo: μ = 99.9618, σ = 1.0485.
- Ashford's Power score = 50 + 10·(157.0265 − 103.6039)/30.2989 = **67.6**.
- Ashford's Tempo score = 50 + 10·(101.4078 − 99.9618)/1.0485 = **63.8**.

| Team | Raw Power | **Power score** (rank) | Raw Tempo | **Tempo score** (rank) | Team tempo effect |
|---|---|---|---|---|---|
| Ashford | 157.0 | **67.6** (1st) | 101.4 | **63.8** (2nd) | +1.4% |
| Glenmoor | 132.7 | **59.6** (2nd) | 101.8 | **67.5** (1st) | +1.8% |
| Dunmere | 131.3 | **59.1** (3rd) | 100.2 | **51.9** (5th) | +0.2% |
| Brookvale | 124.3 | **56.8** (4th) | 98.5 | **36.4** (10th) | −1.5% |
| Carrow | 115.1 | **53.8** (5th) | 99.5 | **45.9** (6th) | −0.5% |
| Elmstead | 81.0 | **42.5** (6th) | 99.5 | **45.8** (7th) | −0.5% |
| Harwick | 79.1 | **41.9** (7th) | 100.5 | **55.1** (3rd) | +0.5% |
| Kestrel | 74.6 | **40.4** (8th) | 98.8 | **39.4** (8th) | −1.2% |
| Lowmoor | 71.6 | **39.4** (9th) | 100.5 | **55.0** (4th) | +0.5% |
| Fairhaven | 69.3 | **38.7** (10th) | 98.8 | **39.2** (9th) | −1.2% |

**What the example shows:**

- **Tempo amplification.** Glenmoor's league-leading Tempo score of 67.5 corresponds to only
  about +1.8% more goals than a neutral tempo. Brookvale's league-lowest 36.4 corresponds to
  about −1.5%. This is why a Tempo position word is never used without its raw effect (§4.4).
- **The mean is not 100.** Mean raw Power is 103.6, so an average team (score 50) does not have
  raw Power 100.
- **Display ties.** Elmstead and Carrow both show raw Tempo 99.5 but rank 7th and 6th: ranks use
  unrounded values (99.5202 against 99.5311).

### 3.4 Matchup quantities (State A): Brookvale (home) v Ashford (away), round 9

| Quantity | Formula | Value | Display |
|---|---|---|---|
| `power_ratio` | P_h/P_a | 0.79184 | 0.79× (Ashford's Power edge 1.26×) |
| `venue_ratio` | H/A | 1.38776 | 1.39× |
| `dominance_venue` | (H/A)·P_h/P_a = λh/λa | 1.09889 | 1.10× |
| `matchup_tempo_multiplier` | T_h·T_a | 0.99928 | 0.999 |
| `matchup_tempo_effect_pct` | 100·(T_h·T_a − 1) | −0.07% | −0.1% |
| `strength_total_multiplier` | (H·r + A/r)/(H + A), r = S_h/S_a | 0.98782 | 0.988 |
| `strength_total_minimum_ratio` | √(A/H) | 0.84887 | — |
| λ home / away / total | quoted from the payload | 1.5117 / 1.3756 / 2.8873 | 1.51 / 1.38 / 2.89 |
| `fixture_total_vs_league` | (λh + λa)/(H + A) | 0.98711 | 0.99× |
| Identity check (U5, L2) | `matchup_tempo_multiplier` × `strength_total_multiplier` | 0.98711 | equal within 1e-12 |
| Probabilities (existing) | Poisson grid | Home 40.7%, Draw 24.8%, Away 34.6%; BTTS 58.3%; Over 2.5 55.1% | — |

**Reading it:**

- Ashford are the stronger side before venue (power-difference descriptor: clear Power edge, borderline,
  because 1.26 is within 3% of the 1.25 boundary).
- The league's home advantage (H/A 1.39) more than offsets that Power edge, so the model slightly
  favours Brookvale at home.
- Tempo is effectively neutral.
- A moderate away-strength advantage sits inside the band where the strength part of total goals is
  slightly below 1 (r = 0.89, within (A/H, 1) = (0.72, 1); clarification A). So the fixture's
  model total is typical for this league (0.99×).

### 3.5 History with decomposition (reconstructed)

Ashford's last five matches. The league had only 15 matches after round 3, so rounds 1–3 are
gaps and the oldest rated point has no change value.

| After | Result | Power score (rank) | Δ = team rating effect + league reference effect | Tempo score (rank) | Δ = team + league |
|---|---|---|---|---|---|
| R4 v Glenmoor (H) | 2–2 | 65.6 (1st) · early season | — | 58.9 (3rd) | — |
| R5 at Fairhaven | 4–1 W | 65.8 (2nd) | +0.2 = +5.5 − 5.3 | 63.7 (2nd) | +4.8 = +4.7 + 0.1 |
| R6 v Elmstead (H) | 2–1 W | 65.3 (2nd) | −0.5 = +0.5 − 1.0 | 64.8 (2nd) | +1.1 = +3.1 − 2.0 |
| R7 at Dunmere | 4–1 W | 67.8 (1st) | +2.5 = +4.1 − 1.6 | 69.0 (1st) | +4.2 = +5.6 − 1.4 |
| R8 v Carrow (H) | 1–0 W | 67.6 (1st) | −0.1 = +1.0 − 1.1 | 63.8 (2nd) | −5.2 = −5.9 + 0.6 (rounding) |

**The comparability problem, made concrete:**

- **Ashford after R5:** raw Power rose 13.5 points (127.6 → 141.1) after a 4–1 away win. Yet its
  score rose only 0.2 and its rank fell from 1st to 2nd. The Power spread widened from σ 17.0 to
  24.6 as shrinkage faded with more data. That pulls above-average teams' scores towards 50 (league
  reference effect −5.3).
- **Kestrel after R5:** lost 3–0; raw Power fell (75.7 → 69.8), but its **score rose** from 35.0
  to 36.8 (team rating effect −2.4, league reference effect +4.2) while its **rank fell** from 9th
  to 10th.
- **Ashford after R8:** won 1–0, raw Power rose, yet the score dipped 0.1. The team rating effect
  was +1.0; the league reference effect was −1.1.

§3.6 states how this is shown without misleading anyone.

### 3.6 Representing movements honestly (historical comparability)

A change in a score has up to four sources:

1. the team's **own rating** changed (team rating effect, 10·ΔX/σ₁);
2. the **league reference** moved: other teams' results, the team's own effect on μ and σ, and the
   systematic widening of the spread as the season matures;
3. **stored data changed** at an unchanged cutoff (a correction): visible only through digest
   comparison against a seal;
4. the **methodology** changed (model or contract versions): visible through identity
   components.

Within one displayed history, (3) and (4) cannot occur, because all points are computed now under
the same versions. (1) and (2) are separated exactly (D20; arithmetic attribution, not causal).

**Presentation rules:**

- "Rating" means the raw model quantity; "score" means the league-relative position. Wording never
  mixes them.
- **Primary text** comes from fixed, deterministic templates (descriptor contract), chosen by the
  signs and sizes of the two parts. A part below 0.5 score points counts as "little":

  | Case | Template (example) |
  |---|---|
  | Both parts small | "Little change." |
  | Same direction | "Rating improved and its league-relative score rose." |
  | Rating up, score down | "Rating improved, but the rest of the league moved, so its league-relative score dipped." |
  | Rating down, score up | "Rating fell, but its league-relative score rose because the league moved." |
  | Mainly league movement | "Mostly league movement: the team's own rating barely changed." |

- **Tooltip:** score change, both parts, raw change and, for Tempo, the change in team tempo
  effect.
- **Early season:** a one-line note while the league early-season flag was set at a point: "Early
  in the season teams are close together; as results accumulate the league spreads out, which can
  pull scores towards 50 even when a rating rises."
- **Rank and score** may move in opposite directions. When they do, the tooltip says so.
- **Lucy** uses the decomposition fields and the template category. She never calls league
  movement a change in the team, and never treats either part as adjustment evidence (Q4, Q5).

---

## 4. Descriptors, interpretation templates and O4 thresholds

### 4.1 Why deterministic descriptors

Every surface (Match Lab, Lucy, presenter, Jenkins) must use the **same words for the same
numbers**. So the service returns, beside each quantity:

- a category;
- a `borderline` flag;
- for matchups, short template sentences.

Lucy may rephrase naturally but must stay within the category. Words are generated from
**raw-derived quantities** wherever magnitude is described (D19); scores only ever describe league
position.

### 4.2 Interpretation templates (matchup panel and tool)

The service composes up to three sentences, in this order, from the descriptors. They describe
and never recommend (S27):

1. **Strength:** "{Team} has a {clear|strong} model-derived Power edge before venue" / "Evenly matched on
   Power". Then, when venue changes the picture: "With home advantage, the model expects {Team} to
   score {dominance_venue}× as many goals as {Opponent}".
2. **Scoring environment:** "The combined Tempo effect is {negligible|modest|notable}
   ({+x.x%} goals for both teams compared with neutral Tempo)".
3. **Fixture against league:** "The model expects a {typical|higher-scoring|lower-scoring} match
   for this league ({0.99×} the league average of {2.93})". When the strength part drives it:
   "mainly because of the strength imbalance, not Tempo".

Hypothesis framing (D23) is reserved for Lucy and the Training Ground, for example "worth
investigating whether…". Templates never use "bet", "back", "value" or "edge over the market".

### 4.3 Borderline handling

A value within a margin of a category boundary keeps its category and sets `borderline: true`.
Templates then hedge ("close to evenly matched", "on the border of typical and higher-scoring").

| Quantity | Margin |
|---|---|
| Score position | ±1.0 score point |
| Power difference R | ±3% relative |
| Tempo effect | ±0.25 percentage points |
| `fixture_total_vs_league` | ±0.005 |

### 4.4 O4 thresholds and evidence (P1, approved)

Evidence: 5,243 fixtures and 10,486 team observations at point-in-time cutoffs (fixture kickoff),
2023–2025 across all eight stored leagues; score positions at 612 weekly league snapshots with
full coverage (about 12,000 team-observations). The script and output are kept locally with this design; they are not in the
repository.

| Descriptor | Input (raw-derived unless stated) | Categories | Share of observations | Supporting evidence |
|---|---|---|---|---|
| **Score position** (Power, Tempo) | score (position only) | well below < 40 · below 40–45 · around average 45–55 · above 55–60 · well above ≥ 60 | Power: 40.6% around, 32.2% above or below, 27.2% well; Tempo: 38.0 / 29.4 / 32.7% | Symmetric half-sd bands; simple to explain |
| **Power difference** | R = max(P_h/P_a, P_a/P_h), before venue | evenly matched < 1.25 · clear Power edge 1.25–2.0 · strong Power edge ≥ 2.0 | 45.0 / 45.8 / 9.2% | Median R 1.29, 90th percentile 1.96. The model favourite's median win probability is 0.44 / 0.49 / 0.66 by band (venue included) |
| **Tempo effect** (team and matchup) | \|`team_tempo_effect_pct`\| or \|`matchup_tempo_effect_pct`\| | negligible < 2% · modest 2–5% · notable ≥ 5%, applied to the **absolute** effect; direction kept ("modest increase", "notable decrease") | Matchup 50.9 / 37.3 / 11.8%; team 64.7 / 31.0 / 4.3% | Realised goals relative to the League Scoring Environment: notable+ **1.15**, notable− **0.94**; modest and negligible 1.00–1.04, **not monotone**. So only "notable" deserves emphasis, which supports proportionate wording |
| **Fixture total against league** | `fixture_total_vs_league` | lower-scoring < 0.95 · typical 0.95–1.05 · higher-scoring > 1.05 | 5.0 / 74.7 / 20.3% | Realised goals relative to the League Scoring Environment: **0.92 / 1.00 / 1.11**. Asymmetric because imbalance raises totals more often than it lowers them |
| **League Scoring Environment** | H + A (goals per match) | **No descriptive band** (P2): the number is shown beside the 2.5 reference point | Season-end values 2023–25: PSL 2.02–2.03, 1st Division 2.14–2.28, Serie A 2.43, Championship 2.45–2.68, La Liga 2.69, EPL 2.75–3.28, Ligue 1 2.83, Bundesliga 3.24 | The 2.5 line is educational only; average goals alone never establish Over or Under 2.5 probabilities |
| **Similar** (comparing two teams) | Power: \|Δscore\| < 5; Tempo: \|Δ team effect\| < 1.0 pp | "similar Power" / "similar Tempo" | — | Half an sd; the Tempo comparison uses goals, not scores |
| **Movement** (history) | each part of the change | "little" when below 0.5 score points | — | Below display significance for a one-decimal reading |

**Binding wording rule for strength:** relative strength is always a "Power edge" or a
"model-derived Power advantage", never a bare "edge" (which could be read as a betting edge or
positive expected value). A string test enforces it.

**Binding rule for Tempo:** a Tempo **position** word ("above the league average") is never
displayed or spoken without the Tempo **effect** category in the same sentence. Example: "Tempo is
the highest in the league, but its effect on goals is negligible (about +1.8%)."

---

## 5. Architecture, contracts and data integrity

### 5.1 Ownership and responsibilities

| Component | Responsibility | Never does |
|---|---|---|
| `diski9.screener.ratings` (new, pure) | Read snapshot → league ratings, scores, ranks, availability, League Scoring Environment, matchup quantities, history and decomposition, descriptors, templates, display strings, provenance and digests | Write anything; import Dash, providers, API-Football or `research_providers`; modify `goal_model` |
| `goal_model` (unchanged) | `league_rates`, `factors`, `strength_tempo`, `estimate`, `markets` | Receive a score |
| `football_tools.team_ratings` (new conversational tool) | Typed, bounded, read-only envelope over the service; permission gating by research state and context | Calculate; reach analytics, markets or EV |
| `football_tools.research_input` | Builds `statistical_profile` (State A only) for `match_research.input/2` | Add it in State B or C |
| Match Lab (CP9.6) | Renders the view model from the service | Compute or round anything itself |
| Lucy, presenter, Jenkins | Quote service fields and descriptors | Derive numbers (Q1) |

### 5.2 Service interface (proposed names)

```
RATINGS_CONTRACT          = "diski9.ratings/1"
STANDARDISATION_CONTRACT  = "diski9.ratings.std/1"
DESCRIPTOR_CONTRACT       = "diski9.ratings.descriptors/1"
DISPLAY_CONTRACT          = "diski9.ratings.display/1"

read_snapshot(conn, competition_id, season, *, fixture_id=None) -> RatingsSnapshot   # one read transaction
league_ratings(snap, cutoff, provenance) -> LeagueRatings
matchup(snap, league: LeagueRatings, fixture_id) -> Matchup                          # State A payload + guard only
team_history(snap, team_id, before, n=5) -> TeamHistory
league_scoring_environments(conn, cutoff) -> LeagueScoringEnvironments              # one read transaction, all leagues
display(value, kind) -> str
```

### 5.3 Data contracts (field names)

**`TeamRating`**

- Identity and record: `team_id`, `team_name`, `played`, `home_played`, `away_played`,
  `early_season`.
- Model factors: `attack_strength_k_s`, `defence_strength_k_s`, `attack_tempo_k_t`,
  `defence_tempo_k_t` (same names as the payload), `strength`, `tempo`.
- Ratings: `raw_power`, `raw_tempo`, `team_tempo_effect_pct`.
- Scores and ranks: `power_score`, `tempo_score` (null when unavailable), `power_rank`,
  `tempo_rank`.
- Presentation: `display{…}`, `descriptors{power_position, tempo_position, tempo_effect}`, each
  `{category, borderline}`.

**`LeagueRatings`**

- Identity: `competition_id`, `competition`, `season`, `season_label`, `cutoff`, `provenance{…}`
  (§2.10).
- `league_rates{available, reason, matches, home_goals, away_goals, home_rate, away_rate,
  league_scoring_baseline, display}`.
- `ratings_available`, `ratings_reason`, `league_early_season`.
- `population{members_m, rated_n, rank_population}`.
- `standardisation{power|tempo: {available, reason, n, m, mean, sd, display}}`.
- `teams[TeamRating]` (ordered by `team_id`); `not_rated[{team_id, team_name, played, reason}]`.

**`Matchup`** (State A only)

- Status and teams: `available`, `reason`, `home_team_id`, `away_team_id`.
- Strength: `power_ratio`, `power_ratio_pct`, `venue_ratio`, `dominance_venue`,
  `dominance_venue_pct`.
- Tempo: `matchup_tempo_multiplier`, `matchup_tempo_effect_pct`.
- Totals: `strength_total_multiplier`, `strength_total_minimum_ratio`, `lambda_home`,
  `lambda_away`, `lambda_total` (quoted from the payload), `fixture_total_vs_league`.
- Guard: `consistency{checks, max_abs_error}`.
- Presentation: `display{…}`, `descriptors{power_difference{category, favoured, borderline},
  matchup_tempo_effect{…}, fixture_total{…}}`, `summary_sentences[…]`.

**`TeamHistory`**

- `team_id`, `competition_id`, `season`, `provenance{class: "reconstructed", …}`.
- `points[…]`, oldest first. Each point has:
  - match: `fixture_id`, `kickoff`, `opponent_id`, `opponent`, `venue`, `score`, `result`;
  - `status` (`rated` | `team_not_yet_rated` | `league_not_yet_rated` | `scores_unavailable`),
    `cutoff`;
  - ratings: `raw_power`, `raw_tempo`, `team_tempo_effect_pct`, `power_score`, `tempo_score`,
    `power_rank`, `tempo_rank`, `rated_n`, `league_early_season`;
  - `change{raw_power, raw_tempo, power_score, tempo_score, power_team_effect,
    power_league_effect, tempo_team_effect, tempo_league_effect, power_rank, tempo_rank}` (null
    without a previous rated point);
  - `display{…}`, `movement_template{power, tempo}`.

**`LeagueScoringEnvironments`**

- `cutoff`, `provenance`.
- `entries[{competition_id, competition, season, season_label, available, reason, matches,
  home_rate, away_rate, league_scoring_baseline, league_early_season, freshness}]`,
  sorted highest first, with unavailable leagues listed with their reason.
- UEFA is excluded, with a note.

**Unavailable reason codes (complete list):**

- league and team: `european_competition`, `competition_matches_insufficient`,
  `competition_goals_zero`, `team_matches_insufficient`, `team_not_in_season`;
- scores: `population_incomplete`, `population_too_small`, `invalid_inputs`,
  `insufficient_spread`;
- matchup: `matchup_requires_state_a_baseline`, `ratings_inconsistent`;
- tool: `as_of_in_future`, `after_kickoff_not_permitted`, `numbers_not_permitted` (State C
  discussion).

### 5.4 Consistency guard and read snapshot

- **One read transaction** loads the competition-season fixtures (all statuses), the season list,
  team names and the cached payload with its `verified_at`.
- With a valid State A payload, the fresh calculation must match the payload within 1e-12 on all
  of the following, or the matchup is `ratings_inconsistent` and **no mixed values are shown**:
  - H, A and the match count;
  - both teams' S, T and four factors;
  - λh and λa;
  - `dominance_venue` = λh/λa;
  - `matchup_tempo_multiplier` = √(λh·λa/(H·A));
  - the identity `fixture_total_vs_league` = multiplier × strength total multiplier;
  - the cutoff.
- Team-level ratings are still shown.

### 5.5 Storage and caching

- **None** (D6). The measured cost is negligible: the 5,243-fixture evidence run, including
  loading the whole store, took 0.9 s of CPU.
- One fixture view needs at most one league calculation plus twelve history cutoffs (six per team).
  Budget: < 50 ms server time on a 24-team league, including the read and digests (S22).
- **No cutoff-keyed or time-keyed cache.** Venue reclassification changes inputs without a version
  row. Any future memo must be keyed by the calculation digest recomputed from a fresh read.
- The cached Engine payload is not a ratings cache, and its invalidation is unchanged.

### 5.6 Read-only access and entitlements

- **Football store:** read-only, as now (`FootballStore` opens SQLite read-only; Match Lab's
  existing read path). There are no writes.
- **A-API static import test** extended to `ratings` and `team_ratings`: no API-Football client,
  ingestion, scheduler or provider import.
- **Match Lab:** ratings inherit the existing Match Lab access rules unchanged. They are public
  football statistics derived from stored results. **No new entitlement.**
- **Lucy:** `team_ratings` is a conversational football tool (personality-neutral, as are the
  CP9.4-A tools), used in the trusted `conversation` and `post_seal_workflow` contexts. Lucy access
  stays behind the existing `lucy.research` feature. **Original research** receives only the sealed
  profile, never the tool.
- **Jenkins (future):** reuses the same tool and contracts under its own future entitlement layer.
  There is no separate methodology.

### 5.7 Versioning, compatibility and migrations

| Item | Change |
|---|---|
| Goal Model 1.1, `params_hash`, Engine 3.1.0 | **None** |
| Research input | `match_research.input/1` → **`/2`**, adding an optional State A `statistical_profile` (§7.1). `/1` inputs, fingerprints and seals are unchanged, and reuse never crosses versions |
| Research output (findings `/2`), collaborative policies, replay policies | **None**. C3 adds no output field (D12; S21 no-diff test) |
| Methodology and policy identifiers | New State A methodology version (ratings guidance). The policy version changes, and replay maps the previous policy to its ruleset, as at calibration. B and C methodology text is unchanged wherever possible |
| Historical records, seals, calibration evidence | Untouched. Runs sealed before `/2` show "not recorded at the time", never a back-filled value |
| Migrations | **None** |

### 5.8 Dependencies between C3 and CP9.6

- CP9.6's Match Lab panel consumes the C3-B view model and the C3-C shared copy (tooltips,
  descriptions and Training Ground text, one module).
- CP9.6's Lucy workspace wiring consumes the C3-C `team_ratings` tool.
- CP9.6 owns the final visual design, placement and grouping with the existing "League baseline"
  frequency panel (U1).
- CP9.7–CP9.10 reuse the same service: frozen-cutoff reconstruction, spoken wording, presenter
  (sealed profile first) and cross-surface consistency.
- C3 does not depend on CP9.6.

---

## 6. Match Lab: data and presentation contract (implemented in CP9.6)

C3 delivers the **view model**; CP9.6 renders it. The UI computes nothing.

### 6.1 Panels (primary view; simple by default, D21)

| Panel | Content | Source fields |
|---|---|---|
| **Team comparison** | For both teams: "Power 67.6 · 1st of 10", "Tempo 63.8 · 2nd of 10"; position words; subtitle "League-relative scores: 50 = league average" | `power_score`, `tempo_score`, ranks, `descriptors` |
| **What the ratings mean** | Two short descriptions (§6.3); tooltip with the Tempo effect | shared copy |
| **Matchup interpretation** (State A only) | The 1–3 template sentences (§4.2); λ and probabilities remain in their existing panels | `summary_sentences` |
| **League scatter** | Power on the **y-axis**, Tempo on the **x-axis**, both scores; reference lines at 50; dynamic axes that always include 50 and every point; the two teams highlighted, the others muted; short-name labels for the two teams; tooltip with team, scores, ranks and Tempo effect; caption "Tempo differences can look larger than their effect on goals." No quadrant labels in V1 | `teams[]` |
| **Last five matches** | Two small line charts (Power score, Tempo score), one line per team, x-axis = each team's own last five matches (oldest → latest, opponent and date in the tooltip); reference line at 50; gaps for unrated points; the movement template in the tooltip; caption "Scores are relative to the league at each date (reconstructed)" | `TeamHistory` |
| **League Scoring Environment** | "Bundesliga: 3.48 average goals per match this season", one horizontal bar with an educational 2.5 reference line, match count and season; the fixed note "Average goals alone don't set the chance of over or under 2.5 goals in a particular match." | `league_rates` |
| **Rating table** (collapsed, D10) | Team, Power score, Tempo score, Matches; sortable; headed "rating rank"; not-rated teams listed separately | `teams[]`, `not_rated[]` |
| **Cross-league scoring** (collapsed) | Absolute, sorted bars, fixture league highlighted, 2.5 line, unavailable leagues with their reasons; caption "Scoring environment only: not a ranking of league quality or team strength" | `LeagueScoringEnvironments` |
| **Technical details** (collapsed) | Raw Power and Tempo, team and matchup Tempo effects, multipliers, ratios, H, A, H + A, N of M, μ and σ, model version, provenance class, cutoff, method line | all raw fields |

### 6.2 States and messages

| State | Shown |
|---|---|
| A, consistent | Everything |
| A, `ratings_inconsistent` | Team ratings, scatter and history; matchup sentences replaced by "Statistics updating: matchup figures will reappear after the next recalculation." |
| B, C or no research context | Team ratings, scatter, history and League Scoring Environment with provenance and baseline status; **no matchup sentences**: "Matchup figures need the Diski 9 Goal Model estimate for this fixture, which isn't available ({reason})." |
| Early season | The D18 disclosure, once, at the top of the section |
| Scores unavailable | The reason text and no numbers, for example "League-relative scores appear once every team has played at least twice ({k} still to qualify)." |
| League below 20 matches | "Power and Tempo appear once this league has 20 eligible matches this season (currently {n})." |
| UEFA | "Power and Tempo are within-league ratings, so they aren't shown for European competitions." |

### 6.3 Descriptions (proposed shared copy)

- **Power:** "How strongly a team outscores its opponents this season, compared with the rest of
  its league. 50 is the league average; every 10 points is one standard deviation."
- **Tempo:** "Whether a team's matches tend to produce more or fewer goals than a typical match in
  its league, counting goals scored and conceded. It describes a scoring environment, not playing
  speed or style, and its effect on goals is usually small."
- **Footnote:** "Scores are league-relative positions, not percentages or chances, and can't be
  compared between leagues."

---

## 7. Lucy integration

### 7.1 Original research (State A only): `statistical_profile` at `match_research.input/2`

The profile holds the following. Each quantity has its raw value plus display string; descriptors
are included.

- **League:** competition, season, matches, H, A, `league_scoring_baseline`,
  `league_early_season`, N of M, μ and σ per metric with availability and reasons.
- **Both teams:** `raw_power`, `raw_tempo`, `team_tempo_effect_pct`, `power_score`,
  `tempo_score`, ranks, played, `early_season`.
- **Matchup:** `power_ratio`(`_pct`), `dominance_venue`(`_pct`), `matchup_tempo_multiplier`,
  `matchup_tempo_effect_pct`, `strength_total_multiplier`, `strength_total_minimum_ratio`,
  `fixture_total_vs_league`, with descriptors and summary sentences.
- **Fixed note:** "This profile re-expresses the baseline's own inputs. It is already reflected in
  the estimated goals and is not evidence for an adjustment. Scores are league-relative positions
  (50 = league average), not probabilities or proportions. Tempo describes a scoring environment,
  not playing speed or style."

Further rules:

- **Sealed but not shown to the model:** the contracts, `rating_id` and digests.
- **Excluded:** history (D7, tool only) and the cross-league list.
- **Cost:** about +450–700 input tokens (about US$0.001–0.002 per run at the pinned price × 1.25).
  No output change.

### 7.2 Read-only tool: `team_ratings`

- **Arguments:** `{fixture_id}` or `{competition_id, season, team_id?}`; `include: [league,
  matchup, history, scoring_environments]`; `as_of` (never after now; for a fixture, never after
  kickoff unless post-match analysis is explicitly requested).
- **Returns:** the standard envelope with the §5.3 contracts, provenance and freshness.
- **Existing research run:** the **sealed profile first**. A recomputation is added only on
  request, labelled `reconstructed`, with a component-attributed difference note.

**Permissions (D22, O1):**

| Context | A | B | C | No research context |
|---|---|---|---|---|
| Original research | Profile only | Nothing | Nothing | n/a |
| Discussion | Full | Team and league numbers with the "statistical context, not the baseline; not evidence of mispricing" disclosure; no matchup quantities | **Qualitative words only** (`numbers_not_permitted`): descriptors without numbers | Not available to Lucy; Match Lab only |

### 7.3 What Lucy can do with it

- give a team's current Power and Tempo, with ranks and league position words;
- compare two teams, using the similar and difference descriptors;
- explain how strengths and the scoring environment combine, using the matchup fields and
  templates;
- discuss recent movement, using the history decomposition and templates;
- say what it means for analysis: a summary of what the model already sees, a prompt for questions
  such as "what changed?", and never an adjustment;
- name what is unavailable, with the reason code's plain message;
- state the limitations (§7.5).

### 7.4 Interpretation examples (Example League; numbers quoted from service fields)

| Combination | Fields (selected) | Lucy might say (accessible default) | Must not say |
|---|---|---|---|
| **High Power v low Power** (Ashford v Fairhaven, illustrative) | Power 67.6 v 38.7; R 2.27 strong Power edge; dominance 3.15×; Tempo +0.2% negligible; total 1.16× higher-scoring; BTTS 51.5%, Over 2.5 65.7% | "Ashford are the league's strongest side and Fairhaven its weakest, a strong model-derived Power advantage. The model expects Ashford to score about three times as many goals at home. The total looks higher than usual for this league, but that comes from the mismatch, not from either side's Tempo. And because Fairhaven are expected to score little, both teams scoring is less likely than in a typical match here." | "Power 67.6 v 38.7 means Ashford are 75% better." "A 67.6 means a 67.6% chance." "Ashford must be a good bet." |
| **Clear Power edge offset by venue** (Brookvale v Ashford) | R 1.26 clear (borderline); dominance 1.10×; Tempo −0.1%; total 0.99× typical | "Ashford are stronger, but only just past even, and Brookvale's home advantage tips the model slightly towards Brookvale. Expect a fairly typical-scoring match for this league." | "Ashford should be favourites because they're top on Power." |
| **High Tempo v high Tempo** (Ashford v Glenmoor, illustrative) | Tempo 63.8 and 67.5 (two highest); matchup +3.2% modest; total 1.05× (borderline higher); R 1.18 even | "These are the two highest-Tempo sides, but that adds only about 3% to each team's expected goals, so the model sees a match right on the border between typical and higher-scoring for this league." | "Two very high-tempo teams, so a goal-fest." "They play fast and press hard." |
| **High Tempo v low Tempo** (Glenmoor v Brookvale, illustrative) | Tempo 67.5 v 36.4; team effects +1.8% and −1.5%; matchup +0.3% negligible | "Their Tempo scores sit at opposite ends of the league, but in goals the effects are small and roughly cancel. The scoring environment is about neutral." | "Glenmoor's fast style will overwhelm Brookvale's slow one." |
| **Imbalance, not Tempo, drives totals** (Dunmere v Kestrel) | R 1.76 clear; dominance 2.44×; Tempo −1.0% negligible; total 1.08× higher-scoring | "The model expects slightly more goals than a typical match here, but because Dunmere are much stronger, not because of Tempo." | "High-tempo fixture." |
| **Two high-Tempo teams in a low-scoring league** (PSL probe; arithmetic illustration: League Scoring Environment 2.33, matchup +6%, balanced strength) | total ≈ 2.33 × 1.06 ≈ 2.47 | "Both sides lift the scoring above what's normal for the PSL, but the PSL is a low-scoring league, so the model total is still just under 2.5. Whether Over 2.5 is interesting depends on the probability and the price." | "High Tempo means Over 2.5." |
| **Two low-Tempo teams in a high-scoring league** (Bundesliga probe; League Scoring Environment 3.48, matchup −6%) | total ≈ 3.27 | "Lower-scoring than a typical Bundesliga match, yet still well above 2.5 goals on the model's numbers." | "Low Tempo means Under 2.5." |
| **Score rose after a defeat** (Kestrel, R5) | team rating effect −2.4, league reference effect +4.2 | "Kestrel's own rating actually fell after that 3–0 defeat. Its league-relative score ticked up only because the league spread out. That isn't a sign of improvement." | "Kestrel are improving." |
| **State B or C, or no baseline** | ratings without a matchup | B: "Power puts them well above average, but that's statistical context, not the baseline, and it says nothing about whether the market is wrong." C: the words only, no numbers. | Any expected goals, probability or edge derived from ratings |

### 7.5 Limitations Lucy must be able to state

- Ratings summarise this season's league goals only. They know nothing about injuries, transfers,
  managers, schedule strength or tactics.
- They are shrunk heavily (Tempo especially), so early-season and promoted-side values sit close to
  neutral.
- Scores are relative to this league now. They can move without the team playing, and cannot be
  compared across leagues.
- Tempo is about goals, not style or speed. Tempo effects are usually a few percent at most.
- Reconstructed history uses results as stored now and may change after corrections.
- Ratings are already in the model's numbers, so they never justify adjusting them.

### 7.6 Double counting and the quantitative and qualitative boundary

**Structural:**

- The profile is a trusted application input with no evidence id. It cannot be cited as a premise
  or evidence source in findings or collaborative judgement.
- Any derived statistic quoting it carries application-model provenance and is `already_reflected`.
- An effect or scenario whose only support is a rating level, rank, score or movement (team or
  league part) is rejected wherever the existing validators can see it (C3-C mutation tests).
  Otherwise it is a live Q5 hard gate.

**Methodology:**

- a movement may only prompt a search for a football cause;
- that cause must then meet the existing evidence, materiality, incorporation and band rules.

### 7.7 Presenter, voice and Jenkins reuse

- Presenter (CP9.9) and voice (CP9.8) use the same fields, descriptors and copy, with the sealed
  profile first for existing runs.
- Numbers are spoken simply ("Power about 68, well above average"; "Tempo a touch above average,
  worth about one percent more goals").
- Jenkins reuses `team_ratings` and the shared copy. Only persona wording differs, and that lives
  in persona documents, never in the data contracts.

---

## 8. Testing and acceptance

Deterministic and offline wherever possible. The accepted test sets are retained: revision 2 §8,
addendum, S1–S27, L1–L7 and Q1–Q9. They are allocated as follows, with the C3-A additions marked
"new".

| Checkpoint | Tests |
|---|---|
| **C3-B** | Equivalence with `goal_model` (exact) and the payload (1e-12); neutral benchmark; S1–S14; S22 performance; S23 per-snapshot availability; S24 independence; L1–L4; D5 point-in-time and history edge cases (fewer than five, leading gaps, postponed, correction, season boundary, neutral venue); D20 decomposition. **New:** the Appendix A golden league reproduces §3 exactly; descriptor boundaries and borderline margins at each threshold; formatter half-up rule and every display kind; rank ties "=3rd"; digest and `rating_id` stability; invalidation at an unchanged cutoff (score correction, status, kickoff move, venue reclassification, team reassignment) |
| **C3-C** | S15–S21, S25–S27, L5–L7; `/1` golden inputs and fingerprints unchanged; `/2` State A carries the profile; B and C carry no rating numbers (property test); output-schema no-diff; reuse never crosses versions; sealed-first and attribution; tool permissions matrix including `numbers_not_permitted`; string tests (no "%" after a score, no "historical", "frozen" or "immutable" rating, no recommendation words in templates, no "league baseline" label collision); validator mutation tests for rating-only adjustments; offline scripted-fake cases (contracts and safeguards only) |
| **CP9.6** | S20 UI states at three widths; scatter axes include 50 and every point, Power vertical; history gaps; tooltips equal the shared copy; collapsed defaults |
| **CP9.10** | Cross-surface identity (Match Lab = tool = presenter for the same snapshot) |

**Mutation tests (each must fail a test):**

- sample sd;
- log Power;
- clamping;
- winsorising;
- rounding before ranking;
- scores used in `power_ratio` or the Tempo multiplier;
- unrated team included, or a team dropped;
- pooled leagues;
- 50 returned when σ = 0;
- swapped decomposition convention;
- the previous cutoff's μ and σ used;
- `k_s` used for Tempo;
- no venue normalisation;
- later matches included;
- history leaked into original research;
- a Tempo position word emitted without its effect category (**new**);
- descriptor computed from scores for Tempo magnitude (**new**).

**Acceptance per checkpoint:**

- **C3-B:** all C3-B tests and ruff green locally. The owner reviews a short generated report: the
  Appendix A league reproduced, plus one real league table from the local store.
- **C3-C:** all C3-C tests plus the full regression, in **one integrated CI**. No regressions in
  the research, C2a, C2b, Match Lab or Weekly Challenge suites.
- **C3-L:** §9.
- **CP9.6:** CP9.6 criteria plus S20 and the owner's visual review.

---

## 9. Live validation (C3-L; separate authorisation; not authorised now)

**Why some live check is still needed.** Offline tests prove contracts and safeguards. They cannot
show that Lucy actually:

- reads scores proportionately (Q3);
- avoids treating ratings as probabilities (Q2);
- keeps them out of adjustments (Q5);
- explains clearly (Q6).

Q1, Q2, Q5 and Q8 are hard gates that only live behaviour can evidence. **We do not repeat C2-style
calibration.**

**Scope (P4, approved): discussion probes only.** The purpose is to confirm Lucy's interpretation of trusted, application-provided ratings, not to recalibrate her research or collaborative judgement. No further synthetic calibration cycles.

| Item | Content | Estimated cost |
|---|---|---|
| Discussion probes | The 12 consolidated probes plus the Bundesliga low-Tempo probe (13 text turns), against the current store and the existing sealed runs, through the existing text harness. Scored Q1–Q9 | about US$0.15–0.40 |
| **Maximum** (subject to separate paid-execution authorisation) | | **US$0.50** |

**Expected benefit:** direct evidence on the four hard gates before Lucy uses ratings with the
owner on air.

**No API-Football requests** are needed, and no fixture refresh.

---

## 10. Development plan and estimates

### 10.1 Checkpoint sequence

| Checkpoint | Scope and deliverables | Depends on | Acceptance | Claude (h) | Owner and review (h) |
|---|---|---|---|---|---|
| **C3-A** | This design | — | Accepted 10 Dec 2026 | 4–6 (done) | 2–3 |
| **C3-B Shared ratings service** | `diski9.screener.ratings`: read snapshot, raw ratings, scores, ranks, availability, League Scoring Environment and cross-league list, matchup quantities and guard, history and decomposition, descriptors and templates, formatter, provenance and digests; C3-B tests and mutations | C3-A | Local green; owner report review (no CI) | 16–24 | 1–2 |
| **C3-C Lucy contracts, tool and offline evaluation** (C3-D merged in) | `match_research.input/2` profile; `team_ratings` tool and permissions; sealed-first and attribution; methodology (01/02/03) and policy version; shared copy module (descriptions, tooltips, Training Ground text); validator hooks; offline scripted-fake cases; **one integrated CI** | C3-B | CI green; owner review | 18–28 | 2–3 |
| **C3-L Live check** | §9 | C3-C; separate authorisation | Q1, Q2, Q5, Q8 pass; Q3, Q4, Q6, Q7, Q9 without systematic weakness | 2–4 | 1–2 |
| **CP9.6-PT Match Lab panel** (first CP9.6 increment, decision P5) | §6 panels, states, three widths, browser tests, screenshots | C3-C (C3-L not required) | S20 plus visual review | 14–20 | 2–3 |
| **CP9.6 Training Ground topics 8–10** (owner addition, §0.2; built alongside the panel) | Understanding Power; Understanding Tempo; Bringing Power and Tempo together (worked examples, scatter reading, history movements, Identify → Investigate → Evaluate → Decide, "strong team is not positive EV" example); small visualisations; tests and screenshots at three widths; existing seven topics unchanged | C3-C (shared copy and service); CP9.6 planning | CP9.6 criteria plus owner review of the copy | 8–12 | 2–3 |
| CP9.6 Lucy workspace tool wiring | `team_ratings` in Lucy's workspace, with trusted `numbers_permitted` | CP9.6 | CP9.6 | 2–3 | 0 |
| CP9.7–CP9.10 Power & Tempo items | Frozen-cutoff reconstruction; spoken wording; presenter reuse; cross-surface consistency | as planned | as planned | 11–19 | 0–1 |
| **Total** | | | | **75–116** | **10–17** |

C3 alone (C3-A to C3-L) is **40–62 h** for Claude.

### 10.2 Simplifications adopted (versus the 90.5–146.5 h architecture estimate)

1. **C3-D merged into C3-C.** Offline scripted-fake cases are contract tests and naturally sit
   with the contracts. This removes one checkpoint and one review cycle.
2. **One integrated CI for C3.** C3-B is pure and isolated, so local tests suffice until C3-C.
3. **One descriptor and template layer** serves Match Lab, Lucy, presenter and Jenkins. No
   per-surface wording.
4. **No storage or caching work.** Computation is cheap.
5. **Golden fixture reuse.** Appendix A doubles as the C3-B golden test and the Training Ground
   illustration.
6. **A small C3-L** (discussion probes only) instead of calibration-style cycles.
7. **Market identification stays a set of research hypotheses** (D23). There is no scanner or
   selection logic to build.

### 10.3 Roadmap implications

- CP9.6 gains the Match Lab panel (14–20 h), **Training Ground topics 8–10 (8–12 h, owner
  addition §0.2, ideally delivered together with the panel)** and the Lucy workspace wiring
  (2–3 h). It can start right after C3-C.
- CP9.7–CP9.10 each gain small, already-planned items.
- **Budget note (information only; no change requested):**
  - the application ledger stands at US$8.549787 against the US$10 application ceiling, a
    headroom of **US$1.45**;
  - C3-L as proposed fits;
  - genuine Lucy use in CP9.6 onwards will need the owner to review the limits in due course.

---

## 11. Training Ground copy (draft, shared module, rendered in CP9.6)

> **Power and Tempo.** Power shows how strongly a team outscores its opponents this season,
> compared with the rest of its league. Tempo shows whether its matches tend to have more or fewer
> goals than a typical match in that league; it is about goals, not speed or style. Both are shown
> as league-relative scores: 50 is this league's average, and every 10 points is one standard
> deviation. They are not percentages or chances, and a 60 in one league is not the same as a 60
> in another. A score can change even when a team hasn't played, because the rest of the league
> moved. Tempo scores can look very different even when the effect on goals is small, so we always
> show that effect alongside.
>
> **League Scoring Environment.** The average goals per match in this league this season, counting
> eligible league matches. Diski 9 uses it as the league's scoring baseline when estimating match
> goals. It is not a prediction for any one match, and on its own it does not set the chance of
> over or under 2.5 goals.
>
> **One-sided matches.** A heavily one-sided match can produce a high chance of over 2.5 goals but
> a relatively low chance of both teams scoring, because the weaker side is expected to score
> little. It is not automatic: a moderate imbalance can even slightly lower expected total goals,
> and tempo matters too.
>
> **A likely winner is not the same as a good bet.** At odds of 1.20 you need to win more than
> 83.3% of the time to break even. If the true chance were 80%, every 100 staked would lose about 4
> on average. Power and Tempo help you **identify** matches worth a closer look; you then
> **investigate**, **evaluate** probabilities against prices, and **decide**.

---

## 12. Field-name summary (proposed final names)

- `league_scoring_baseline` (service) / "League Scoring Environment" (UI) (U1).
- `raw_power`, `raw_tempo`, `power_score`, `tempo_score`, `power_rank`, `tempo_rank`.
- `team_tempo_effect_pct`, `matchup_tempo_effect_pct`, `matchup_tempo_multiplier` (D19).
- `power_ratio`, `power_ratio_pct`, `venue_ratio`, `dominance_venue`, `dominance_venue_pct`.
- `strength_total_multiplier`, `strength_total_minimum_ratio`, `fixture_total_vs_league` (U5).
- `league_early_season`, `early_season`.
- `power_team_effect`, `power_league_effect`, `tempo_team_effect`, `tempo_league_effect`.
- `rating_id`, `calculation_digest`, `source_digest`.
- `statistical_profile` (research input `/2`); `team_ratings` (tool).

---

## 13. Compatibility statement

- Nothing in this design changes Goal Model 1.1, estimated goals, probabilities, the Engine
  version, the research output contract, collaborative judgement, recovery, replay policies,
  sealed records, calibration results or any financial or operational limit.
- The only contract change is the State A research input `/1` → `/2`, which is additive and
  versioned.

---

## 14. Risks, issues examined and open items

### 14.1 Points examined for material issues (none requires an architecture change)

| Point | Finding |
|---|---|
| Early-season spread widening makes scores of above-average teams drift towards 50 while ratings rise (§3.5) | A genuine comparability effect, not an error. Handled by the decomposition, templates and early-season note |
| Rank and score can move in opposite directions | Shown in the tooltip; Lucy explains it |
| Tempo position words could overstate effects | Binding rule: position words always carry the effect category (§4.4) |
| The "modest" Tempo band is not monotone in realised goals | Wording stays proportionate; only "notable" is emphasised |
| `fixture_total_vs_league` categories are asymmetric | Expected (imbalance mostly raises totals); stated in the evidence |
| The season team list is schedule information as currently stored | Accepted in revision 2; noted as a limitation for retrospective points |
| Promoted sides shrink towards neutral | Disclosed limitation (§2.8) |
| A C3-L investigation would need a fresh fixture | Investigation removed (P4); probes need no refresh |

### 14.2 Risks

| Risk | Mitigation |
|---|---|
| Double counting | Structural exclusion from evidence; validator mutations; Q5 hard gate |
| Lucy derives numbers | Raw values plus display strings plus descriptors supplied; Q1 hard gate |
| Misleading history | Decomposition, templates, "reconstructed" labels |
| UI clutter | Simple primary view; technical detail collapsed; final design at CP9.6 |
| Stale or mixed values | One read transaction; consistency guard; no cutoff-keyed cache |

---

## 15. Decisions (accepted by the owner, 10 Dec 2026)

| # | Decision | Outcome |
|---|---|---|
| **P1** | O4 thresholds and descriptor families (§4.3–4.4) | **Approved**, with "Power edge" or "model-derived Power advantage" wording, Tempo categories on absolute magnitude with direction kept |
| **P2** | League Scoring Environment wording; one league early-season flag | **Approved as revised:** no descriptive bands; number plus the 2.5 reference point; flag informational only |
| **P3** | Checkpoint consolidation | **Approved:** C3-D merged into C3-C; C3-B on local tests plus a report; one integrated CI at C3-C |
| **P4** | C3-L scope and cap | **Approved as revised:** discussion probes only, maximum US$0.50, paid execution authorised separately |
| **P5** | Match Lab panel as the first CP9.6 increment | **Approved** |
| **P6** | Budget headroom | **Noted;** no limit changes; budget reviewed before CP9.6 live use |

Field names, contracts, formatter, provenance, reason codes, copy drafts and the test allocation are
accepted as part of the design. **C3-B is authorised; C3-C and later steps are not.**

---

## Appendix A. Example League (fictional; golden fixture for C3-B)

Competition 999, season 2026. All matches are final, eligible and played at the home side's
ground (`venue_classification` "home_ground"; only "neutral" changes any calculation). Each round kicks off together, on Saturdays from 8 Aug 2026
14:00 UTC at weekly intervals. Generated deterministically (linear congruential generator, seed
20261221) with a home and away balance; the generator itself is not part of the design, only the
results below.

| Round | Results |
|---|---|
| 1 | Ashford 4–0 Lowmoor; Kestrel 1–1 Brookvale; Carrow 0–1 Harwick; Glenmoor 1–0 Dunmere; Elmstead 1–0 Fairhaven |
| 2 | Kestrel 0–2 Ashford; Lowmoor 3–2 Harwick; Brookvale 5–2 Glenmoor; Fairhaven 1–3 Carrow; Dunmere 3–1 Elmstead |
| 3 | Harwick 2–2 Ashford; Glenmoor 3–0 Kestrel; Lowmoor 1–2 Fairhaven; Elmstead 1–1 Brookvale; Carrow 2–2 Dunmere |
| 4 | Ashford 2–2 Glenmoor; Harwick 1–1 Fairhaven; Elmstead 1–0 Kestrel; Dunmere 3–0 Lowmoor; Brookvale 2–0 Carrow |
| 5 | Fairhaven 1–4 Ashford; Glenmoor 3–1 Elmstead; Harwick 0–5 Dunmere; Carrow 3–0 Kestrel; Lowmoor 1–0 Brookvale |
| 6 | Ashford 2–1 Elmstead; Fairhaven 0–0 Dunmere; Carrow 2–2 Glenmoor; Brookvale 1–0 Harwick; Kestrel 2–1 Lowmoor |
| 7 | Dunmere 1–4 Ashford; Elmstead 0–3 Carrow; Fairhaven 0–2 Brookvale; Lowmoor 0–2 Glenmoor; Harwick 3–0 Kestrel |
| 8 | Ashford 1–0 Carrow; Dunmere 2–0 Brookvale; Lowmoor 2–2 Elmstead; Kestrel 3–0 Fairhaven; Glenmoor 4–0 Harwick |
| 9 (upcoming) | Brookvale v Ashford; Carrow v Lowmoor; Dunmere v Kestrel; Harwick v Elmstead; Fairhaven v Glenmoor |

**Reference values after round 8** (full precision, for the golden test):

- H = 1.7, A = 1.225.
- Power μ = 103.603889, σ = 30.298872; Tempo μ = 99.961763, σ = 1.048459.
- Ashford: S = 1.253102, T = 1.014078, raw Power 157.0265, raw Tempo 101.4078.
- Brookvale v Ashford: `dominance_venue` 1.0988855598965759, `matchup_tempo_multiplier`
  0.9992759194597263, `strength_total_multiplier` 0.9878230618282708, `fixture_total_vs_league`
  0.9871077983719674.

**Other round-9 matchups:**

| Fixture | R (descriptor) | dominance_venue | Tempo effect | Total against league |
|---|---|---|---|---|
| Carrow v Lowmoor | 1.61 (clear) | 2.23× | +0.0% | 1.067× (higher) |
| Dunmere v Kestrel | 1.76 (clear) | 2.44× | −1.0% | 1.076× (higher) |
| Harwick v Elmstead | 1.02 (even) | 1.36× | +0.0% | 0.998× (typical) |
| Fairhaven v Glenmoor | 1.92 to Glenmoor (clear) | 0.72× | +0.6% | 1.006× (typical) |
