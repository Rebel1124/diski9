# CP9.5-C3-B Power & Tempo ratings service: implementation and acceptance report

**Status: accepted by the owner on 10 Dec 2026** (including the §4A corrections in `f3212e9`); C3-C authorised. Built under the owner's C3-B authorisation
(P9-PT-C3B-AUTH), to the accepted C3-A design (`c3a_detailed_design_20261210.md`, with §0.1
refinements).

**Not done, as instructed:**

- no C3-C (research input `/2`, `team_ratings` tool, methodology);
- no CP9.6 UI;
- no migration;
- no paid or provider call, and no API-Football request;
- no integrated CI (the commit is `[skip ci]`).

## 1. Delivered

| Item | Where |
|---|---|
| Ratings service (pure, read-only, no storage) | `src/diski9/screener/ratings.py` |
| Focused tests (78) | `tests/test_c3b_ratings.py` |

What the service provides (design §5.2–5.3):

- **Read and league ratings:**
  - `read_snapshot` (one competition-season read);
  - `RatingsSnapshot.from_matches` (golden and test fixtures);
  - `league_ratings`: raw ratings (Goal Model functions verbatim), scores, ranks, per-metric
    availability with reason codes, the League Scoring Environment, the informational early-season
    flag, provenance, digests and `rating_id`.
- **Matchups:** `matchup` returns State A quantities only, behind the full 1e-12 consistency
  guard. Without a valid payload it returns `matchup_requires_state_a_baseline`.
- **History:** `team_history` gives reconstructed last-five histories at kickoff + 1 µs, each
  against its own date's league, with the exact team and league decomposition and movement
  templates.
- **Cross-league:** `league_scoring_environments` gives an absolute list, sorted, with unavailable
  leagues listed and UEFA excluded.
- **Descriptors (P1) and wording:**
  - descriptors: position, Power edge, Tempo effect on absolute magnitude with direction,
    fixture total, borderline, similar and movement;
  - templated sentences with "model-derived Power edge" wording;
  - the Tempo position word is always paired with its effect;
  - the single formatter `display`.

## 2. Test results (local)

| Check | Result |
|---|---|
| `tests/test_c3b_ratings.py` | **79 passed** (after the self-review fixes in §4A) |
| Neighbouring suites (Goal Model, screener engine and calc, M5.3 screener, football tools incl. isolation and analytics) plus C3-B | **310 passed** |
| Repository-wide `ruff check` and `ruff format --check` | Clean |

**Coverage:**

- **Golden Example League (Appendix A)** reproduced exactly:
  - H, A and the League Scoring Environment;
  - Ashford's parameters through to its ratings;
  - the full ten-team table (raw values, scores, ranks, effects);
  - μ and σ;
  - Brookvale v Ashford (all quantities within 1e-12, descriptors and the four summary sentences);
  - the round-9 descriptors;
  - Ashford's and Kestrel's histories, including "rating fell, score rose" and the rank moving
    against the score.
- **Mathematics:**
  - exact equivalence with `goal_model.strength_tempo`;
  - the neutral 100 benchmark;
  - S1–S14 (mean 50 and sd 10, affine and permutation invariance, ties "1224" and "=2nd",
    Samuelson bound unclamped at N = 40, σ floor, invalid inputs, coverage, N ≥ 10, a team at μ
    scores 50);
  - decomposition exact to 1e-9 for every history point.
- **Point in time and history:**
  - S11 retrospective cutoff consistency: later matches and later corrections change nothing at an
    earlier cutoff (calculation digest unchanged; source digest changes);
  - simultaneous kick-offs included;
  - leading gaps never interpolated;
  - fewer than five points;
  - other seasons and competitions ignored.
- **Eligibility and missing data:**
  - 19 against 20 matches; zero goals; TEAM_MIN;
  - `population_incomplete` (S23);
  - the early-season flag is informational only;
  - UEFA;
  - neutral venues excluded from H and A but included in team records;
  - `team_not_in_season`.
- **Coupling and guard:**
  - S24: no payload means no matchup, while team ratings are still available;
  - mixed values are rejected (λ, a factor, the match count, the cutoff);
  - L2 identities;
  - S10: scores never feed matchup quantities, and a static import isolation check.
- **Invalidation at an unchanged cutoff:** score correction, status change, venue reclassification
  and kickoff move each change the calculation digest and `rating_id`.
- **Wording and string rules:**
  - no bare "edge";
  - no recommendation words;
  - no "historical/frozen/immutable rating" or "league baseline";
  - no "%" after a score;
  - the formatter's half-up rule and no "-0.0".
- **Performance:** S22 on a 24-team league (generous 0.5 s bound for CI hosts).

**Mutation checks: 15 of 15 caught.** Each mutation was applied temporarily, then the code was
restored and verified identical.

- sample sd;
- clamping;
- rounding before ranking;
- 50 at σ = 0;
- dropped coverage rule;
- previous cutoff's μ and σ;
- swapped decomposition convention;
- k_s used for Tempo;
- later matches included;
- scores in `power_ratio`;
- Tempo text without its effect;
- signed instead of absolute Tempo category;
- bare "edge" wording;
- guard disabled;
- a Tempo effect descriptor computed from the score. This one initially survived; a test was added.

## 3. Read-only checks on real data (local store copy; no network, no writes)

- **EPL 2026, cutoff 10 Nov 2026:** the service reproduces the architecture-stage figures
  independently:
  - Brighton Power 80.0 (1st of 20);
  - Arsenal 66.8, with Tempo 36.5 (a modest decrease, −2.6%);
  - Manchester City 59.3 and 62.2.
- **Read plus league plus two histories:** 33.6 ms, within the 50 ms design budget.
- **Consistency guard against the real Engine function:**
  - 524 sampled fixtures across all eight leagues, 2025 and 2026 seasons, each at its own kickoff
    cutoff, using `goal_model.fixture_estimate` on the full store as the payload;
  - **471 passed** with a worst absolute difference of **8.9e-16**;
  - the other 53 had no State A estimate (early season) and were correctly
    `matchup_requires_state_a_baseline`;
  - this also confirms that the per-league snapshot gives exactly the full-store results.
- **League Scoring Environment list:** Bundesliga 3.48 down to the 1st Division 2.09, all eight
  leagues available.

## 4. Implementation notes (no design change)

1. **Cached payload.** The service takes the cached State A payload as an argument. The C3-C caller
   reads it in the same read transaction as `read_snapshot` (design §5.4), so the service stays free
   of cache-table knowledge.
2. **Cross-league list.** `league_scoring_environments` takes the snapshots for the eligible
   domestic pool; selecting the pool is C3-C wiring.
3. **Sign character.** Display signs use ASCII "+" and "-", matching the existing engine
   formatter. The UI may typeset a true minus.
4. **Ranks without scores.** When scores are unavailable, ranks over the rated teams are still
   returned for the tool and technical details. Their display strings are suppressed with the
   scores in the primary view, as in the design.

## 4A. Self-review fixes (10 Dec 2026, before owner acceptance)

A line-by-line review found no mathematical defect. Four small robustness and wording fixes were
made:

1. **Guard cutoff comparison.** The guard compared the payload cutoff to the calculation cutoff as
   text, so the same instant written differently (for example in SAST) would have been wrongly
   flagged as inconsistent. It now compares instants; an unreadable cutoff is still
   `ratings_inconsistent`. A test was added.
2. **Venue sentence.** "With home advantage, …" now reads "With venue taken into account, …". It
   stays correct in the rare league where away sides score more.
3. **Tempo wording.** "a modest increase on goals" now reads "a modest increase in goals"; "a
   negligible effect on goals" is unchanged.
4. **Rank changes documented.** New minus old, so a positive value means the team moved down the
   rating ranks. This matters for C3-C and UI wording.

After the fixes: 79 tests pass, 15 of 15 mutations are caught, and the real-data guard still passes
471 of 471 within 8.9e-16.

## 5. Outstanding issues

**None material.**

- The local store has no cached Engine 3.1.0 payloads, so the guard was validated against the
  Engine's own `fixture_estimate`. C3-C's integrated CI and the Mac store will exercise real cached
  payloads.
- The S22 test uses a 0.5 s bound for CI robustness. The measured real-league time is 34 ms.

## 6. Estimates

C3-B came in at the lower end of its 16–24 h estimate. The totals are unchanged:

| Scope | Claude (h) | Owner and review (h) |
|---|---|---|
| Remaining C3: C3-C, plus C3-L (probes, separately authorised) | 20–32 | 3–5 |
| C3 overall | 40–62 | — |
| Overall Power & Tempo | **70–109** | **9–16** |

**Next:** owner C3-B review. C3-C starts only on explicit authorisation.
