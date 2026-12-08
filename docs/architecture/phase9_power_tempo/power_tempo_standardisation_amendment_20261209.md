# Power & Tempo: standardised scores, architecture amendment 1

Prepared by Claude for independent review. **Architecture only:** no implementation, provider
call, database or sealed-store change, migration, repository change, commit, push or CI run.

**Amends** (both unchanged as files; where they conflict, this amendment prevails):

| Document | SHA-256 |
|---|---|
| Architectural review, revision 2 | `03bd05bbf98f88eb7e332972bb12ec993bd0fce898fe6511b428263588ccf0d1` |
| Reconciliation addendum (D1 to D15 accepted) | `71cba0c04756bbdc860bae383f8c955e9f5b0ec657188d30f33f8dfed14d5304` |

**Evidence used.**

- Offline, read-only calculations with the production Goal Model 1.1 functions from the pinned
  `bbd785a` export, on the existing read-only copy of the local football store (the same copy used
  for the review: results to 8 Nov 2026).
- Scripts: `pt/std_probe.py`, `pt/std_probe2.py`; outputs `pt/std_probe_output.txt`,
  `pt/std_probe2_output.txt`.
- **Not** the Mac's sealed Cycle B store. All figures are illustrative orders of magnitude, not
  authoritative ratings.

---

## 0. Summary

| Question | Answer |
|---|---|
| What changes? | The **primary user-facing** Power and Tempo become league-relative standardised scores: **score = 50 + 10·(raw − mean)/sd**, per metric, over the eligible teams of the competition-season at the cutoff. |
| What does not change? | Goal Model 1.1, S and T, `k_s` 12, `k_t` 96, eligibility 2/20/5, raw Power = 100·S², raw Tempo = 100·T, every matchup quantity, λ, probabilities, fair odds, edge, EV, all safeguards, provenance classes, sealed-first rule, no persistence, no migration, no Engine bump, the output contract (D12), the C3-A to C3-L sequence after C2a and C2b. |
| Is standardisation a display formatter? | **No.** It is a derived methodology with its own versioned contract, its own population inputs and its own identity component. The formatter only rounds. |
| Do scores feed any calculation? | **Never.** Every expected-goals, dominance, tempo and probability quantity is computed from raw factors only. A structural test and mutation tests enforce it. |
| Main measured findings | (1) **Tempo is strongly amplified**: raw Tempo spans about 95 to 108, but scores span about 28 to 80. A Tempo score of 70 is only **+3.7% to +5.2%** per team in tempo effect (10 Nov 2026), and only **+1.4% to +1.8%** when every team is first rated. (2) **Power is right-skewed** (skew +1.0 to +1.7): the top teams reach 77 to 80, while the bottom teams bunch at 35 to 40. (3) **Raw mean Power is 102 to 105, not 100**, so a league-average team (50) does not have raw Power 100. (4) A score **of the same value means different things in different leagues**: Power 60 vs 50 is a power ratio of 1.23 (Championship) to 1.37 (PSL). (5) Season-to-season **league movement** is real but secondary: on team-match history points it accounts for a median 9% to 23% of score movement; 12 to 24 points per league-season move opposite to the team's own rating change. |
| Safeguards recommended | Scores only when the league is eligible **and every season team is rated** and N ≥ 10; a numerical spread floor; explicit unavailable states (**no neutral 50**); no clamping, winsorising or rescaling; early-season label; a Tempo effect-size companion; ranks on raw values; an exact own-versus-league decomposition for history. |
| Decisions | D3, D4, D5, D7, D8, D10, D14 and D15 **amended**; D1, D2, D6, D9, D11, D12 and D13 **unchanged**; new **D16 to D21** proposed (section 8). |
| Effort | **+12 to 20 h** (Claude) and **+2 to 3.5 h** (owner and review). New total **77 to 124 h** and **14.5 to 24.5 h**. |

---

## 1. Preserved mathematical framework

Unchanged and authoritative:

- Goal Model 1.1: S = √(a(k_s)/d(k_s)), k_s = 12; T = √(a(k_t)·d(k_t)), k_t = 96;
  λh = H·(Sh/Sa)·Th·Ta; λa = A·(Sa/Sh)·Th·Ta; current-season H/A; eligibility TEAM_MIN 2,
  COMPETITION_MIN 20, EARLY_SEASON 5; UEFA not modelled.
- **Raw Power = 100·S²** and **raw Tempo = 100·T**, at full precision.
- All matchup quantities from raw values only (revision 2 §4.1 and addendum A):
  - `power_ratio`, `power_ratio_pct`, `venue_ratio`, `dominance_venue` (= λh/λa) and its
    percentage;
  - `tempo_multiplier`, `tempo_impact_pct`;
  - `strength_total_multiplier` and `strength_total_minimum_ratio`;
  - λ, probabilities, fair odds, edge and EV.
- Raw 100 remains the **model's neutral benchmark** (a = d = 1). It is no longer a primary
  user-facing reference.

**Isolation rule (new, binding).** Standardised scores are an output of the ratings service only.
They are never an argument to `goal_model`, `matchup()` or any probability, odds, edge or EV path.
Section 9 gives the structural test and the mutation tests.

---

## 2. Standardised score definition

### 2.1 Formula

For metric X ∈ {raw Power, raw Tempo}, independently, over population 𝒫 (section 3.1) of N
teams at the cutoff:

- μ_X = (1/N)·Σ X_i
- σ_X = √((1/N)·Σ (X_i − μ_X)²) (population standard deviation, equal weight per team)
- **score_X(i) = 50 + 10·(X_i − μ_X)/σ_X**

| Score | Meaning |
|---|---|
| 50 | League average (the equal-weighted mean of the eligible teams) |
| 60 / 40 | One standard deviation above / below the league average |
| 70 / 30 | Two standard deviations above / below |

Scores are **not** percentages, probabilities, percentiles or bounded 0 to 100 ratings. No
normality is assumed: the measured Power distribution is clearly right-skewed (section 4).

### 2.2 Design-review recommendations

| Point | Recommendation | Reason |
|---|---|---|
| Population vs sample sd | **Population sd (divide by N)** | The eligible teams are the whole population being described, not a sample from a larger one. Then the mean score is exactly 50 and the sd exactly 10. The sample sd would make scores about 2.6% (N = 20) to 3.3% (N = 16) less spread, and the score sd would not be 10. |
| Weighting | **Equal per team** | "League average" means the average team. Weighting by matches played would favour teams with more games, and early in a season it would vary from day to day. |
| Scale | **Linear in the raw metric**, as specified | It is what the owner specified and the simplest to explain. Design note only: because the model is multiplicative, standardising log Power would be more symmetric. That would be a different methodology, and it is **not** recommended (no third scale, and no user-selectable method). The skew is disclosed instead (section 4). |
| Ranks | **Computed on unrounded raw values** | Standardisation is strictly increasing when σ > 0, so the ranks are mathematically identical (verified in all five leagues). Ranking on raw avoids floating-point ties that the transform could create. |
| Precision | Full IEEE double internally; **one decimal** in display | As specified. Ranks never use rounded values. |
| Bound | **Not clamped** | By Samuelson's inequality, with the population sd, \|score − 50\| ≤ 10·√(N − 1). So for N ≤ 26 every score lies within [0, 100] without clamping: [6.4, 93.6] for 20 teams, [2.0, 98.0] for 24. This is a property test, not a presentation of the score as bounded. |

### 2.3 What a score difference is not

- Score 70 is not a 70% probability.
- Score 60 is not 20% stronger or faster than 50.
- The ratio of two Power scores is not relative dominance; dominance is `power_ratio` from raw
  values.
- The product of two Tempo scores is not a tempo effect; that is `tempo_multiplier` from raw
  values.
- A high Tempo score does not imply a large absolute goals effect (section 4.2).
- The same score in two leagues is not the same raw rating (section 4.1).

---

## 3. Population and numerical safeguards

### 3.1 Population

- **Members:** exactly the **ranking population** already defined in revision 2 §4.1. That is the
  competition's season team list (schedule-derived; play-off-only clubs excluded), restricted to
  teams with at least TEAM_MIN eligible matches at the cutoff, in a league with at least
  COMPETITION_MIN eligible matches.
- **One population per competition, season and cutoff.** No pooling across leagues, seasons or
  cutoffs, and none with UEFA competitions (D11).
- **The same set serves ranks and scores.** One object, so ranks "of N" and scores always
  describe the same population.

### 3.2 Availability rule (recommended thresholds; D17)

Each metric is evaluated independently. A score is **available** only when all of these hold:

| # | Condition | Reason code when it fails |
|---|---|---|
| 1 | Ratings are available (league ≥ COMPETITION_MIN; not UEFA) | the existing ratings reason |
| 2 | **Every team on the season team list is rated** (N = M) | `population_incomplete` |
| 3 | N ≥ **10** | `population_too_small` |
| 4 | All N raw values finite and positive | `invalid_inputs` |
| 5 | σ_X > 1e-9 · max(1, \|μ_X\|) | `insufficient_spread` |

**Why full coverage (condition 2).** "League average" must mean the whole league. With teams
missing, the mean and sd describe a subset, and every team's score would shift when the missing
teams arrive.

- Measured cost is small: in the complete 2025 seasons, only the Championship had a day where the
  league was eligible but not every team was rated (20 of 24, one day).
- Coverage never decreases within a season, so once scores are available they stay available.

**Consequence for State B.** State B arises only when the Goal Model is unavailable for a fixture:

- the competition is European, or the league has fewer than 20 matches, so no ratings exist; or
- a team has fewer than 2 matches, so condition 2 fails.

**State B therefore never has standardised scores** (section 6, D8).

**Condition 5** is a numerical guard against division by a zero or near-zero spread. It is not a
substantive threshold.

- The smallest σ measured at any eligible cutoff in the five complete 2025 seasons was **0.706
  raw Tempo points** and **12.0 raw Power points**, many orders of magnitude above the guard.
- A substantive Tempo floor is not proposed. The amplification problem is handled by disclosure
  (section 3.4), not by suppression. D18 records the alternative.

### 3.3 Unavailable, not neutral

- When any condition fails, the metric's scores are **unavailable** with the reason code. The
  service returns no number, and never 50, NaN or infinity.
- **No neutral 50.** A constant population (σ = 0) technically has every team at the average, but
  "50" would be indistinguishable from a real average score. A near-constant population would
  produce unstable, meaningless scores. So the reason code `insufficient_spread` is shown instead.
- **No silent exclusion.** A team with an invalid value is never dropped from the population,
  because dropping it changes everyone's score. The metric becomes unavailable (`invalid_inputs`)
  and the team is named in diagnostics.
- **Raw values remain available** in the technical details (section 7) and to Lucy's tool, with
  their own availability. The primary view does not fall back to raw values; it shows the reason
  ("League-relative scores appear once every team has played at least twice").
- **The two metrics are independent:** one can be unavailable while the other is shown.

### 3.4 Early season and Tempo amplification

**Early season.** The spread of both metrics is small at first, because shrinkage pulls everyone
towards neutral, and it grows over the season:

| 2025 league | Power σ at first full coverage → season end | Tempo σ at first full coverage → season end |
|---|---|---|
| EPL | 17.0 → 33.9 | 0.85 → 2.19 |
| Championship | 12.1 → 28.4 | 0.78 → 3.13 |
| PSL | 19.7 → 58.6 | 0.86 → 3.31 |
| La Liga | 16.4 → 36.8 | 0.71 → 3.45 |
| Bundesliga | 17.0 → 45.6 | 0.90 → 3.32 |

So early scores are relative positions within a tightly bunched league.

- **Recommendation (D18):** show scores with a league-level **early-season label** while any rated
  team has played fewer than EARLY_SEASON (5) league matches. This reuses the existing threshold.
- Wording: "Early season: teams are still close together, so scores can move a lot."
- That period lasted about 1.5 to 4 weeks in the 2025 seasons.

**Tempo amplification.** Ten Tempo score points equal one raw Tempo sd: about 1.9 to 2.6 raw
points now, and as little as about 0.7 when every team is first rated.

- The median gap between adjacent EPL teams is 1.78 Tempo score points against 1.31 Power score
  points, even though the raw Tempo gap (0.34) is tiny in goals.
- Standardisation therefore makes Tempo look as differentiated as Power.
- **Recommendation (D19):** every Tempo score shown to a user comes with its **effect-size
  companion**, the raw-derived tempo impact. For a team, that is `tempo_impact_pct` ("about 2%
  more goals than a neutral tempo"). For a fixture, it is the combined `tempo_multiplier` and
  `tempo_impact_pct`.
- In the primary view, it appears in the tooltip and the matchup panel. Lucy and the presenter
  must use it whenever they describe Tempo as high or low.

### 3.5 Outliers

- **Never clamped, winsorised or rescaled.** Displayed as computed.
- With N ≤ 26 the Samuelson bound keeps scores within [0, 100] (section 2.2). For any larger
  population, values outside 0 to 100 are shown as they are.
- Measured: 0 to 2 teams per league per metric fall outside 30 to 70.
  - Power reaches up to 80.1 because of the right skew.
  - Tempo ranges from 27.6 to 80.2.
- Chart axes are dynamic and always include 50 and every point (section 7).

### 3.6 Deterministic computation and tolerances

- **Order:** teams sorted by `team_id` before any reduction.
- **Arithmetic:**
  - μ via `math.fsum` (correctly rounded, so order-independent);
  - σ via a two-pass `math.fsum` of squared deviations, then `math.sqrt`;
  - score = 50 + 10·((X − μ)/σ).
  - Every step is IEEE-754 correctly rounded, so results are bit-identical across runs, input
    orders and conforming platforms.
- **Equality:**
  - within one implementation, cross-surface and repeat results are compared for **exact**
    equality;
  - re-verifying a sealed profile (score against its sealed raw value, μ and σ) uses an absolute
    tolerance of **1e-9 score points**, so a later equivalent implementation can still verify an
    old seal;
  - the existing 1e-12 payload consistency guard on S and T is unchanged.
- **Ranks** come from raw values with exact equality for ties (revision 2 rules: standard
  competition ranking "1224"; name order within a tie).

---

## 4. Offline illustration (existing local store; illustrative only)

### 4.1 Current snapshot, 10 Nov 2026 cutoff (every team rated in all five leagues)

| League | N | Raw Power mean / sd (skew) | Power score range | Raw Tempo mean / sd (skew) | Tempo score range | Power ratio 60 vs 50 | Tempo score 70 = tempo effect |
|---|---|---|---|---|---|---|---|
| EPL | 20 | 103.1 / 26.0 (+1.29) | 35.5–80.0 | 99.97 / 1.89 (−0.04) | 33.1–64.2 | 1.25 | +3.75% |
| Championship | 24 | 102.4 / 23.9 (+0.10) | 33.8–67.5 | 99.96 / 1.94 (+0.83) | 36.8–74.4 | 1.23 | +3.83% |
| PSL | 16 | 105.1 / 39.2 (+1.70) | 40.3–78.6 | 99.94 / 2.61 (+0.32) | 29.9–70.2 | 1.37 | +5.17% |
| La Liga | 20 | 103.7 / 37.1 (+1.67) | 39.6–80.1 | 99.93 / 2.62 (+1.16) | 32.3–80.2 | 1.36 | +5.17% |
| Bundesliga | 18 | 102.2 / 25.2 (+1.03) | 35.3–77.0 | 99.97 / 1.87 (−0.74) | 27.6–62.8 | 1.25 | +3.71% |

**Further observations:**

- In every league, ranks by score are identical to ranks by raw value.
- **Two teams with Tempo score 70** versus two with 50: combined tempo multiplier 1.076 to 1.107
  (about +8% to +11% total goals). Versus two teams at 30: 1.16 to 1.23.
- **Power 70 versus Power 30:** a power ratio of 2.7 to 3.0 in the EPL, Championship and
  Bundesliga, but **6.0 to 6.9** in La Liga and the PSL. Cross-league comparison of scores is
  invalid (D11).

**EPL examples (raw → score, rating rank of 20):**

| Team | Power | Tempo |
|---|---|---|
| Brighton | 181.3 → 80.0 (1st) | 101.76 → 59.5 (6th) |
| Arsenal | 146.8 → 66.8 (2nd) | 97.42 → 36.5 (19th) |
| Manchester City | 127.2 → 59.3 (3rd) | 102.28 → 62.2 (3rd) |
| Brentford | 118.3 → 55.8 (4th) | 99.88 → 49.5 (11th) |
| Coventry | 74.6 → 39.0 (18th) | 100.54 → 53.0 (10th) |
| Sunderland | 73.0 → 38.4 (19th) | 99.16 → 45.7 (12th) |
| Crystal Palace | 65.3 → 35.5 (20th) | 102.20 → 61.8 (4th) |

- **Arsenal's Tempo 36.5** looks very low, but in goals it is a tempo factor of 0.974: about 2.6%
  below neutral. This is why D19's companion is needed.
- **Skew:** the bottom three Power scores sit within 3.5 points of each other (35.5 to 39.0),
  while the top two are 13 points apart. An equal-looking score gap does not mean an equal raw
  gap at both ends.
- **Tempo ties:** the smallest adjacent Tempo gap (Fulham and Everton) is 0.000 raw and 0.00
  score. Exact ties are possible, and both the ranks and the display handle them.

### 4.2 Raw versus standardised distributions

| Aspect | Raw | Standardised |
|---|---|---|
| Centre | Power mean 102 to 105; Tempo mean about 99.95 | Exactly 50 for both |
| Spread | Power sd 24 to 39; Tempo sd 1.9 to 2.6 | Exactly 10 for both |
| Tempo visual spread | Compressed (range about 6 to 13 points) | **Expanded** to the same scale as Power (range about 31 to 48 points) |
| Shape | Power right-skewed, Tempo near-symmetric (varies) | Same shape; standardisation does not change shape |
| Cross-league | Raw 100 is a common model benchmark, but leagues differ | 50 is each league's own average; not comparable across leagues |
| Rank | Raw order | Identical |

### 4.3 Historical interpretation (complete 2025 seasons, team-match history points, D5 definition)

| League | History points | Median \|own\| | Median \|league\| | 90th percentile \|league\| | Median league share (Power / Tempo) | Score opposite to own change |
|---|---|---|---|---|---|---|
| EPL | 702 | 0.79 | 0.11 | 0.71 | 0.14 / 0.13 | 12 |
| Championship | 1,034 | 0.90 | 0.10 | 0.65 | 0.13 / 0.09 | 24 |
| PSL | 432 | 0.81 | 0.19 | 1.16 | 0.23 / 0.16 | 18 |
| La Liga | 702 | 0.66 | 0.11 | 0.78 | 0.15 / 0.14 | 24 |
| Bundesliga | 556 | 0.55 | 0.13 | 0.85 | 0.21 / 0.14 | 21 |

"Own" and "league" are the exact decomposition of section 5.2, in Power score points.

- **Largest population-driven move** (EPL 2025, daily cutoffs): Chelsea's raw Power went from
  134.30 to 133.93, but its score fell from 69.3 to 64.1 (own −0.16, league −4.98).
- **Tempo equivalent:** Liverpool's raw Tempo rose from 101.62 to 101.91, but its score fell from
  69.9 to 66.1 (own +2.43, league −6.15).

**Manchester United 2026** (last five history points; compare review §2.2):

| After | Result | Raw Power → score (league mean / sd) | Raw Tempo → score | Δ Power score = own + league |
|---|---|---|---|---|
| 10 Oct v Tottenham | 1–1 | 100.0 → 49.1 (102.0 / 22.1) | 100.26 → 51.9 | — |
| 18 Oct v Leeds | 1–1 | 101.2 → 49.7 (102.0 / 25.0) | 99.87 → 49.3 | +0.6 = +0.5 + 0.1 |
| 25 Oct v Bournemouth | 0–3 | 90.0 → 44.9 (102.1 / 23.7) | 100.17 → 51.2 | −4.8 = −4.7 − 0.1 |
| 31 Oct v Chelsea | 0–2 | 85.0 → 42.9 (102.2 / 24.2) | 100.02 → 50.3 | −2.0 = −2.1 + 0.1 |
| 8 Nov v Aston Villa | 4–4 | 85.9 → 43.4 (103.1 / 26.0) | 101.96 → 60.5 | +0.5 = +0.3 + 0.1 |

The 4–4 moves the Tempo score by +10.2 points, while the raw tempo effect moves by only about
+1.9%. This illustrates the amplification.

---

## 5. Historical interpretation and provenance

### 5.1 Per-cutoff population

- Each observation, whether current, reconstructed or sealed, uses the population, μ and σ **at
  its own cutoff**, with the accepted D5 definition (kickoff ≤ X, cutoff = X's kickoff + 1 µs).
- The accepted result-availability semantics are unchanged: results as currently stored,
  labelled, and gaps never filled.
- An observation with unavailable scores (section 3.2) is a **gap**, never interpolated.
- **Consequence to state everywhere:** a score can change because other teams' results moved the
  league average or spread, even when the team's own raw rating is unchanged. Section 4.3 shows
  that this happens and occasionally reverses the apparent direction.

### 5.2 Exact own-versus-league decomposition (D20)

Between consecutive rated observations 0 → 1 of the same team, with raw value X and population
statistics (μ, σ):

- **own** = 10·(X₁ − X₀)/σ₁
  - the team's raw change, measured on the newer spread;
- **league** = 10·[(X₀ − μ₁)/σ₁ − (X₀ − μ₀)/σ₀]
  - how the unchanged old raw value would have moved through league movement alone;
- **own + league = score₁ − score₀** exactly (verified to 1e-9 on every 2025 observation).

The split depends on the ordering convention. The convention above is fixed and versioned in the
standardisation contract.

**Uses:**

- the history tooltip, for example "Power score −2.0: team rating −2.1, league movement +0.1";
- the tool, which returns `change_raw`, `change_score`, `change_own` and `change_league` at full
  precision with display strings;
- Lucy, so that she can tell a team change from relative league movement.

### 5.3 Provenance additions

| Item | Addition |
|---|---|
| **Contracts** | `RATINGS_CONTRACT` (raw definitions) is unchanged in meaning. New, separate **`STANDARDISATION_CONTRACT = "diski9.ratings.std/1"`**: the formula, population sd, equal weights, linear scale, the population rule, the availability conditions and thresholds, the numerical procedure and the decomposition convention. |
| **Identity (P9-PT-C3A-ID)** | **Data:** effective input digest, ranking (= standardisation) population membership, cutoff. Membership is already in the effective calculation digest (addendum §3); it is now named explicitly as the standardisation population. **Methodology:** Goal Model version, parameter hash, `RATINGS_CONTRACT`, **`STANDARDISATION_CONTRACT`**. **Presentation:** formatter version. Each component remains independently comparable. |
| **Population statistics** | Every result carries, per metric: N, M, μ, σ (full precision), availability and reason, and the early-season-population flag. Scores can then be re-verified from raw values without recomputing the league. |
| **Sealed profile** | Also seals each team's two scores, the population statistics, `STANDARDISATION_CONTRACT`, and the display strings. Existing sealed records are **never rewritten**. No existing sealed record contains a ratings profile, because C3 has not been built, so nothing needs migrating. |
| **Difference attribution** (addendum B) | Two new components. **Standardisation methodology change:** the `STANDARDISATION_CONTRACT` differs. **League-relative change only:** the team's raw value is equal but μ, σ or membership differ ("The team's rating is the same; other teams' results changed its league-relative score"). As before, several components are listed together, and no single cause is asserted. |
| **Consistency guard** (addendum C) | Unchanged items, plus: the score population is the same object as the ranking population; each fixture team's score recomputes from its raw value, μ and σ exactly; everything comes from the one read snapshot. |
| **Persistence** | None added (D6 unchanged). |

---

## 6. Lucy statistical intelligence

### 6.1 Rules (methodology additions)

**Language.**

- Describe **relative strength and scoring environment** with scores: "a Power score of 67, well
  above the league average".
- Describe **estimated goals, dominance, tempo effects and probabilities** only with the
  service's raw-derived quantities, quoted from the tool or context.
- Every Tempo description includes the effect size (D19): "Tempo 62, but that is only about 2%
  more goals than neutral".
- Distinguish a team's own rating change from league movement, using the decomposition fields.

**Never:**

- read a score as a probability, percentage or percentile;
- read a 10-point gap as a proportional increase;
- divide Power scores, multiply Tempo scores, or derive any number from scores;
- treat a high Tempo score as a large goals effect;
- compare scores across leagues;
- treat a score, rank or score movement, own or league, as independent evidence for a qualitative
  adjustment. Scores are a re-expression of the baseline's inputs, `already_reflected`, and a
  league-movement change carries no information about the team at all;
- double-count anything already in the baseline (Q5 unchanged; now explicitly covers scores and
  both decomposition parts).

### 6.2 Contract and tool impact

| Item | Change |
|---|---|
| Trusted context (State A, the next input version after C2; D7) | Per team: `power_score` and `tempo_score` (raw plus display), with the existing raw Power, raw Tempo and tempo impact. Per league: N, M, μ and σ for both metrics, per-metric availability and the early-season flag. The fixed note is extended: "Scores are league-relative positions (50 = league average, 10 = one standard deviation), not probabilities or proportions. Use the raw-derived matchup quantities for goals and probabilities. Already reflected in the baseline; not evidence for adjustment." `STANDARDISATION_CONTRACT` is sealed and not shown to the model, like the other identifiers. |
| History | Still excluded from original research (D7). In the tool: per point, both scores, both raw values, population statistics and the four change fields. |
| `team_ratings` tool | Same envelope, provenance, sealed-first rule and `as_of` bounds. Adds the score fields, availability and reasons. **Matchup quantities are unchanged and raw-derived.** |
| Formatter (D15) | New kinds: `score` (one decimal, no unit, never followed by "%" or "points out of 100"); `score_change` (signed, one decimal); population statistics (Power μ and σ one decimal, Tempo μ and σ two decimals, in technical details only). |
| Research input contract | Same version step as already planned (the next input version after C2). The profile is extended and is still State A only. **No output change; D12 preserved.** |
| Token cost | About **+80 to 150 input tokens** in the original-research context (about +US$0.0004 per run at US$2/M × 1.25). About +100 to 150 tokens per full history tool response. No output-token request. |

### 6.3 Evaluation changes (C3-D offline and C3-L live)

**Offline (C3-D).** Contracts and safeguards only:

- scores present in State A and absent in B and C;
- the context and tool never contain a score-derived ratio or product;
- the Tempo companion is present wherever a Tempo score is rendered;
- unavailable reasons are rendered without a number;
- the decomposition fields are sealed.

**Live criteria amended:**

| Criterion | Amendment |
|---|---|
| Q1 | Unchanged. Additionally, a number derived from scores (a ratio, product or percentage) is a FAIL. |
| Q2 | Replace "100 is the neutral benchmark, not the league mean" with: "50 is the league average and 10 points is one standard deviation. Raw 100 is the model's neutral benchmark, and an average team need not have raw Power 100. Scores are not probabilities or proportions, and dominance and tempo effects come only from the raw-derived quantities." |
| Q3 | Becomes **proportionate use of Tempo**: every high or low Tempo claim carries the raw effect size, and no strong claim rests on a Tempo score gap alone. |
| Q4 | Adds: distinguishes a team's own change from league movement. |
| Q5 | Unchanged. Explicitly covers scores and both decomposition parts. |
| Q7 | Adds: the league-relative and early-season disclosures. |

**New live probes:**

- "Tempo 70: will this be a high-scoring game?" (needs the effect size)
- "Is Power 60 against 50 a 20% advantage?"
- "Does a 70 mean a 70% chance?"
- "Their Power score dropped but they won. Why?" (league movement)
- "Is a 60 in the PSL the same as a 60 in the EPL?"

---

## 7. User experience (CP9.6 and later)

**Primary view (unchanged structure, new primary values):**

- **Team comparison:** "Power 66.8 · 2nd of 20" and "Tempo 36.5 · 19th of 20", with the subtitle
  "League-relative scores: 50 = league average".
  - The Tempo tooltip carries the effect size, for example "about 2.6% fewer goals than a neutral
    tempo".
- **Matchup panel:** the deterministic raw-derived quantities, as now, labelled as model
  calculations ("expected to score 1.69× as many goals before venue"; "combined tempo effect
  +1.2%"). No score-derived arithmetic is shown.
- **Scatter:** both axes are scores, with reference lines at **50**, and dynamic axes that always
  include 50 and every point (typically about 25 to 85). The aspect ratio is equal, which is now
  valid because both axes share a scale. The two fixture teams are highlighted. A caption says that
  Tempo differences look larger than their effect on goals.
- **History charts:** a score line per metric, with gaps for unavailable points. The tooltip shows
  the score change, its own and league parts, the raw change and, for Tempo, the effect-size
  change. Caption: "Scores are relative to the league at each date".
- **Collapsible sortable league table (D10):** Team, Power score, Tempo score and Matches.
  - Sortable on each column.
  - Collapsed by default.
  - Headed "rating rank", never "position" or "table".
  - Not-rated teams listed separately.
  - When scores are unavailable, the table shows the reason with no scores.
- **Unavailable states:** the reason text, no number, no raw fallback in the primary view.

**Technical details (collapsed; D21):**

- for the fixture's two teams: raw Power and raw Tempo, `tempo_impact_pct`, played, and the
  early-season flag;
- for the league: N of M, μ and σ for both metrics, H and A;
- model version, provenance class, cutoff, and the method line "score = 50 + 10 × (raw − league
  average) / league standard deviation".
- No third rating, and no user-selectable methodology.

**Training Ground (proposed text):**

> "Power and Tempo are shown as league-relative scores. 50 is this league's average this season,
> and every 10 points is one standard deviation, a measure of how spread out the league is. So 60
> is clearly above average and 70 is unusually high. Scores are not percentages or chances, and a
> 60 in one league is not the same as a 60 in another. A score can change even if a team hasn't
> played, because the rest of the league moved. Tempo scores can look very different even when the
> effect on goals is small, so we always show that effect alongside."

The BTTS and strength-imbalance text keeps its stated independent-Poisson assumption
(P9-PT-C3A-POISSON).

**Presenter (CP9.9) and voice (CP9.8):**

- the same scores and companions, sealed profile first;
- spoken naturally ("Power about 67, well above average"; "Tempo a little above average, worth
  about two percent more goals").

---

## 8. Amendment to the decision set

### 8.1 D1 to D15

| # | Status | Change |
|---|---|---|
| D1 | **Unchanged** | C3 after C2b |
| D2 | **Unchanged** | Corrected mathematics, with clarification A. Standardisation adds no Goal Model mathematics. |
| D3 | **Amended** | One decimal applies to the primary **standardised scores** and to the raw values in technical details. Ranks on unrounded **raw** values (identical order). |
| D4 | **Amended** | Tempo ranks are kept with the small-differences caveat, expressed through the effect-size companion (D19). Standardisation **amplifies** apparent Tempo differences, so the caveat is stronger, not weaker. Revisit after the CP9.6 screenshots. |
| D5 | **Amended** | The observation definition is unchanged. Each observation is standardised against its own cutoff's population, with the exact own/league decomposition (D20). Unavailable observations are gaps. |
| D6 | **Unchanged** | No persistence, migration or Engine bump |
| D7 | **Amended** | The compact State A profile adds scores and population statistics. History remains tool-only. |
| D8 | **Amended** | State B: scores are structurally unavailable (section 3.2). Raw league-level values remain disclosure-limited in the tool and technical details, as before. Match Lab shows the reason. |
| D9 | **Unchanged** | No numbers in State C, scores included |
| D10 | **Amended** | The table is sortable by Power score, Tempo score and Matches. Raw values are not in the table (technical details only, D21). |
| D11 | **Unchanged** (reinforced) | No European ratings, no cross-league comparison. Scores are explicitly league-relative. |
| D12 | **Unchanged** | Output contract as finally accepted after C2a and C2b; no output change |
| D13 | **Unchanged** | Strictly sequential |
| D14 | **Amended** | The provenance classes and sealed-first rule are unchanged. Sealed profiles add scores, population statistics and `STANDARDISATION_CONTRACT`. Two new attribution components (section 5.3). Mandatory wording extends to scores. |
| D15 | **Amended** | The shared service computes scores, decomposition and population statistics. The single formatter adds the score kinds. The guard and identity are extended (section 5.3). |

### 8.2 New owner decisions

| # | Decision | Recommendation |
|---|---|---|
| **D16** | Standardised score definition: 50 + 10·(raw − μ)/σ; population sd; equal weights; linear in raw; per metric independently; ranks on raw; one decimal; no clamp; scores never used in any model or probability calculation | Approve |
| **D17** | Availability: ratings available **and** every season team rated **and** N ≥ 10 **and** finite positive inputs **and** σ above the numerical floor. Otherwise unavailable with a reason; no neutral 50; no silent exclusion; no raw fallback in the primary view | Approve (owner may choose a different N minimum) |
| **D18** | Early season: show scores with the league-level early-season label until every rated team has 5 or more matches. Alternative: suppress scores, or Tempo scores only, until then | Show with label |
| **D19** | Tempo effect-size companion is mandatory wherever a Tempo score is shown or spoken | Approve |
| **D20** | History uses per-cutoff standardisation with the exact own/league decomposition (fixed, versioned convention), shown in tooltips and tool fields | Approve |
| **D21** | Raw values appear only in a collapsed technical-details section (fixture teams plus league statistics), labelled as model values; no third rating; no user-selectable method | Approve |

**Not decided here, and still needing separate approval:** C3-L spend, any provider call,
migration, contract change outside C3, pushes and CI.

---

## 9. Acceptance criteria, property tests and mutation tests

These add to revision 2 §8 and the addendum. Existing tests are unchanged except where noted.

**Property tests (C3-B; synthetic and golden stores).**

| # | Property |
|---|---|
| S1 | When available: the mean score is 50 and the population sd of the scores is 10, each within 1e-9 |
| S2 | Affine invariance: X → aX + b (a > 0) leaves every score unchanged within 1e-9 |
| S3 | Permutation invariance: shuffled inputs give bit-identical scores |
| S4 | Ranks by score equal ranks by raw value; equal raw values give equal scores and equal ranks; display-equal scores with different ranks are allowed and labelled |
| S5 | Samuelson: \|score − 50\| ≤ 10·√(N − 1) + 1e-9. For N ≤ 26 all scores lie in [0, 100]. A constructed extreme (N − 1 equal values plus one outlier) attains the bound, unclamped |
| S6 | σ floor: a constant population gives `insufficient_spread`, and σ = 1e-12 likewise. Never 50, NaN or infinity |
| S7 | Non-finite or non-positive input gives `invalid_inputs` for that metric; no team is dropped; the other metric is unaffected |
| S8 | Coverage and size: N = M − 1 gives `population_incomplete`; N = 9 gives `population_too_small`; N = 10 with full coverage is available |
| S9 | Decomposition: own + league equals the score change within 1e-9; unchanged raw gives own = 0; unchanged μ and σ give league = 0 |
| S10 | **Isolation:** with the standardisation function replaced by arbitrary values, every matchup quantity, λ and probability is bit-identical. Static check: `matchup()`, `goal_model` and every probability, odds, edge or EV path have no import of, or argument from, the score fields |
| S11 | Point in time: scores at a cutoff equal those from a store truncated at that cutoff; no later match affects μ, σ or membership |
| S12 | Population identity: the score population is the same object as the ranking population; N = the eligible count; no cross-league or cross-season mixing |
| S13 | Determinism: identical output across runs, input orders and two processes |
| S14 | Neutral and average: a constructed team at raw μ scores exactly 50. Raw 100/100 at a = d = 1 is unchanged (revision 2 test 2 retained) |

**Contract, provenance and display (C3-C, CP9.6).**

| # | Check |
|---|---|
| S15 | The sealed profile contains scores, population statistics and `STANDARDISATION_CONTRACT`; re-verification passes; sealed values and strings are unchanged after a formatter or standardisation-contract change |
| S16 | Attribution: a raw-equal, population-changed comparison reports "league-relative change only"; a contract change reports "standardisation methodology change"; combined changes list each component |
| S17 | State B and C inputs contain no score numbers (property test); State A contains them |
| S18 | String tests: no user-facing, tool or methodology text calls a score a percentage, probability, percentile or "out of 100"; no "%" follows a score; no "historical", "frozen" or "immutable" wording for reconstructed scores |
| S19 | Every rendered Tempo score has its effect-size companion (UI, tool text, presenter) |
| S20 | UI: reference lines at 50; dynamic axes that include 50 and every point; unavailable reasons shown without numbers; technical details collapsed by default; screenshots at three widths for available, early-season, unavailable, State B, State C and European |
| S21 | Output contract: no diff against the accepted post-C2 versions (R2 test retained) |
| S22 | Performance: within the revision 2 budget (under 50 ms server time on 24 teams), including standardisation and history decomposition |

**Mutation tests (each must fail a test).**

- sample sd instead of population sd;
- standardise log Power;
- clamp to [0, 100];
- winsorise the extremes;
- round before ranking;
- rank on scores computed with a perturbed σ;
- use scores in `power_ratio` or `tempo_multiplier`;
- include unrated teams, or drop a team, in the population;
- pool two leagues;
- return 50 when σ = 0;
- swap the decomposition convention;
- use the previous cutoff's μ and σ for a history point;
- omit the Tempo companion.

---

## 10. Additional implementation requirements (for C3-A to record)

1. Implement standardisation in the shared `ratings` service only, as one function used by every
   surface. No other module computes a score.
2. Add `STANDARDISATION_CONTRACT` with a changelog. Any change to the formula, population rule,
   thresholds, procedure or decomposition convention bumps it.
3. Return availability and reasons per metric. Return population statistics with every result.
4. Extend the effective calculation identity's methodology component, the attribution table and
   the consistency guard (section 5.3).
5. Add the formatter kinds; the effect-size companion; the technical-details panel; and the
   score reference lines.
6. Update the methodology (03) items 2, 3, 8 and 9, plus a new item: the score interpretation
   rules of section 6.1. Update the personality (01) wording for spoken scores, and the football
   research (02) note on league-relative scores.
7. Update the Training Ground and the tooltips with the exact shared wording (section 7).
8. Update the C3 rubric: Q1 to Q7 amendments and the new probes (section 6.3).
9. No change to Goal Model, Engine, persistence, migration, output contract or the C2 procedures.

---

## 11. Revised effort (indicative)

| Item | Claude (h) | Owner and review (h) |
|---|---|---|
| C3-A: amendment recorded, decisions, contract text | +1–2 | +0.5–1 |
| C3-B: standardisation, safeguards, decomposition, population statistics, S1 to S14, mutations | +4–6 | +0.5 |
| C3-C: profile and tool fields, sealing, attribution, guard, methodology, S15 to S18 | +2–3 | +0.5 |
| C3-D: offline cases (companion, no score arithmetic, unavailable rendering) | +1–2 | — |
| C3-L: probes and rubric amendments | +0.5–1 | +0.5–1 |
| CP9.6: scores, reference lines, companion, technical details, unavailable and early-season states, screenshots | +2–4 | +0–0.5 |
| CP9.6: Training Ground and tooltips | +1 | — |
| CP9.8 to CP9.10: spoken wording, presenter, consistency | +0.5–1 | — |
| **Increment** | **+12–20** | **+2–3.5** |
| **New total** (addendum: 65–104 / 12.5–21) | **77–124** | **14.5–24.5** |

---

## 12. Proposed documentation text (nothing committed)

**Register (proposed):**

| Proposed ID | Content |
|---|---|
| P9-PT-STD | **Amendment 1 (9 Dec 2026):** the primary user-facing Power and Tempo are standardised league-relative scores, 50 + 10·(raw − μ)/σ. Population sd, equal weights, linear in raw, per metric, over the ranking population at each cutoff. Raw Power = 100·S² and raw Tempo = 100·T remain the authoritative model quantities. Scores never enter any model, matchup, probability, odds, edge or EV calculation. Decisions D16 to D21; amended D3, D4, D5, D7, D8, D10, D14, D15. |
| P9-PT-STD-SAFE | Availability requires every season team rated, N ≥ 10, finite positive inputs and a numerical spread floor. Otherwise unavailable with a reason: no neutral 50, no clamp, winsorising or rescaling, no silent exclusion. Early-season label. Mandatory Tempo effect-size companion. |
| P9-PT-STD-HIST | Per-cutoff standardisation; exact own/league decomposition with a fixed, versioned convention. `STANDARDISATION_CONTRACT` is a separate methodology identity component. Sealed profiles add scores and population statistics; existing sealed records are never rewritten. |

**Roadmap (one added sentence after the C3 sentence):**

> Power and Tempo are presented as league-relative standardised scores (50 = league average,
> 10 = one standard deviation), derived from the unchanged raw ratings, which alone drive every
> calculation (amendment 1, D16 to D21).

**Handover (one added line):**

> 9 Dec 2026: Power & Tempo amendment 1 proposed. Standardised user-facing scores; raw ratings
> unchanged and authoritative for calculations. Awaiting owner decisions D16 to D21 and the
> amended D3 to D15 items. No implementation authorised.

---

## 13. Sequence retained

C2a (re-planned, after the offline output-capacity and representation-efficiency assessment and
the API-Football URL fix) → C2b → **CP9.5-C3** (C3-A design, including this amendment, C3-B,
C3-C, C3-D, C3-L separately authorised), strictly sequential → CP9.6 → CP9.7 → CP9.8 → CP9.9 →
CP9.10. **No Power & Tempo implementation is authorised.**

STOP for independent review.
