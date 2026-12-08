# Power & Tempo: final acceptance record and League Scoring Environment feasibility

Prepared by Claude for independent review and owner acceptance. **Architecture and documentation
only.**

**No implementation authority.** Nothing here authorises:

- database or sealed-store changes, migrations or privilege changes;
- provider or API-Football calls, or fixture refresh;
- financial changes;
- commits, pushes, merges or CI.

**Decision history (preserved, unchanged as files):**

| Document | SHA-256 |
|---|---|
| Architectural review, revision 2 | `03bd05bbf98f88eb7e332972bb12ec993bd0fce898fe6511b428263588ccf0d1` |
| Reconciliation addendum | `71cba0c04756bbdc860bae383f8c955e9f5b0ec657188d30f33f8dfed14d5304` |
| Amendment 1 (standardisation) | `95ed8454c7da142867d7c9b235fc02e274281b211701c5750a5c43e671fabc7b` |
| Amendment 1 reconciliation addendum | `c630ced476ddd43de59ebb6eed997220eae54c0a1e076de37ec765591789e1c2` |

**Evidence added for this response:** read-only inspection of the pinned `bbd785a` export only:

- `screener/goal_model.py` (`LeagueRates`, `league_rates`, `league_frequencies`,
  `fixture_estimate`);
- `screener/engine.py` (`MatchStore` loading, `league_matches`, `league_baseline`,
  `LEAGUE_BASELINE_MIN`);
- the `league_baseline` references in `app/views.py` and `app/lab.py`.

No football-store calculation was run.

---

## 1. Acceptance and the O1 to O4 resolutions

**Accepted** for roadmap and architectural inclusion: D1 to D25, as reconciled.

| # | Resolution recorded |
|---|---|
| **O1** | **Approved.** In an otherwise authorised State C discussion, Lucy may describe independently valid ratings **qualitatively**, with the disclosure that they are contextual statistics, not a probability baseline. The following are all unchanged: no numbers in State C discussion; no ratings profile in State C original research; no manufactured expected goals, probabilities, fair odds, edge or EV; no adjustment evidence; no relaxation of eligibility, authorisation or provenance. |
| **O2** | **Deferred.** D11 is unchanged. There is no domestic-rating presentation for European fixtures. Revisit after CP9.6. |
| **O3** | **Approved:** Q9 is weakness-level. The Q1, Q5 and Q8 hard gates are kept. **Q2 hard failures** are now explicit: interpreting ratings as outcome probabilities; using standardised scores in model calculations; manufacturing quantitative conclusions from standalone ratings or from the league scoring baseline; materially misrepresenting how ratings relate to match outcomes. Unsupported value claims, baseline circumvention and double counting remain hard failures under their existing gates. A missed market, or an overly simple but correct reading, is a weakness. |
| **O4** | **Deferred to C3-A:** proportionate, evidence-supported thresholds for borderline ratings, a meaningful Power difference, and a weak or meaningful Tempo effect. Few categories. **None approved now.** |

---

## 2. Final mathematical and no-context clarifications (confirmed)

**Tempo framework.**

- The owner's four-row table is retained as research hypotheses.
- Lucy weighs:
  - the league scoring environment;
  - relative strength;
  - venue;
  - actual Tempo magnitude, where available and permitted;
  - probabilities;
  - odds;
  - qualitative research.

**Tempo mathematics (confirmed exact).**

1. A higher combined multiplier raises both expected goals **relative to the otherwise identical
   neutral-Tempo matchup** (same S, H and A). It does not by itself make the fixture higher-scoring
   than a typical league match.
2. Above-average Tempo scores do not guarantee that Th·Ta > 1. Measured league-mean raw Tempo was
   99.93 to 99.97, just below the neutral 100. So a team scoring slightly above 50 can have T < 1.
3. **Exact identity relating the fixture to the league:** λh + λa = (H + A) × (Th·Ta) ×
   `strength_total_multiplier`. So "higher-scoring than a typical match in this league" depends on
   **both** Tempo and strength balance (addendum clarification A). This is offered in section 3.4
   as one optional derived field.

**No-context case (D22 wording amended).** Where the baseline is missing, invalid, stale-identity
or matchup-unverified:

- Independently valid ratings, and the league scoring environment, **may be displayed in Match
  Lab** with provenance and a baseline-status disclosure.
- Their availability **does not**:
  - create or authorise a Lucy research context;
  - bypass `research_context` or the shared market resolver;
  - enable otherwise unauthorised research or discussion-tool access;
  - manufacture a substitute probability baseline;
  - relax fixture identity, eligibility or freshness.
- The existing fail-closed refusals (`statistics_not_cached`, `baseline_invalid`,
  `matchup_unverified`) are unchanged.
- The State B market-baseline methodology is unchanged.

---

## 3. League Scoring Environment (LSE): feasibility and proposed treatment

### 3.1 Feasibility: yes, by straightforward reuse

**Authoritative source.** `goal_model.league_rates(store.league_matches(competition, season,
cutoff))` returns `LeagueRates(home = H, away = A, current_matches, …)`.

- It is the exact calculation the Goal Model 1.1 baseline uses.
- It is already planned inside the shared service (revision 2 §4.1, `league: {H, A, matches}`).
- It is already present in every State A cached payload as `goal_model.league`.
- **No new methodology** is needed: LSE = **H + A**, a single derived field.

**Eligibility, confirmed in source:**

| Rule | Detail |
|---|---|
| Current season only | No shrinkage (Goal Model 1.1) |
| Match set | Final matches with no statistics exclusion, regular season only; play-off, awarded, abandoned and postponed matches excluded; kickoff before the cutoff; **neutral venues excluded** (`league_matches`) |
| Minimum | **COMPETITION_MIN = 20** eligible matches, and total goals above 0. Otherwise `None` |
| UEFA | Not a domestic league. Excluded from LSE, consistent with D11 and the scope of "supported domestic leagues" |

**Independence.**

- LSE depends only on the league's own eligible matches. It is available whenever the league has
  20 or more eligible matches.
- That holds even when a team is unrated, scores are unavailable (D17), the fixture's Goal Model
  estimate is unavailable (`team_matches_insufficient`), or there is no research context.

### 3.2 Two substantive points the owner should know

**(a) H + A *is* the season's average goals per eligible match.**

- Under Goal Model 1.1, H = home goals / n and A = away goals / n over the eligible matches. So
  H + A is numerically the observed mean goals per match over that set. It is "expected" only in
  its role as the model's league benchmark.
- Presenting "baseline expected goals" and "actual goals per match" as different numbers would
  therefore be misleading when they are computed over the same set.
- **Real differences from a naive "goals per game" figure:**
  - neutral venues are excluded;
  - play-offs, awarded and abandoned matches are excluded;
  - current season only;
  - before the cutoff.
- **Recommended wording:** "Average goals per match this season (eligible league matches). The
  Goal Model uses this as the league's scoring baseline."
- The distinctions the owner requires stay strict between three different things:
  - the LSE (a league average);
  - fixture expected goals (λh + λa, specific to the teams);
  - goals-market probabilities.

**(b) Terminology collision.**

- Match Lab **already shows a "League baseline"**: `engine.league_baseline`, the current-season
  **BTTS and Over 2.5 frequencies**.
  - It appears only from **30** eligible matches (`LEAGUE_BASELINE_MIN`).
  - It is labelled "historical context, not a probability".
  - The payload also carries `goal_model.league_baseline` (`league_frequencies`: home, draw, away,
    BTTS, Over).
- To avoid confusion, the new quantity must **not** be called "league baseline". Proposed names:
  - **"League Scoring Environment"** in the UI;
  - **`league_scoring_baseline`** = H + A in the service.
- At CP9.6, the two panels must be clearly distinguished, or placed side by side. No new
  historical metric is added.
- The existing frequency panel stays as it is: it is already in production and is not new scope.

### 3.3 Proposed architectural treatment

| Area | Treatment |
|---|---|
| **Service** | Within the shared ratings service, with no new module. (1) `LeagueRatings.league` adds `scoring_baseline = H + A`, at full precision with a display string. Availability is reported separately from ratings and scores (reason `competition_matches_insufficient` with the count). (2) A new read function `league_scoring_environments(cutoff)` returns, for each competition in the existing eligible domestic pool (UEFA excluded): competition, current season and label, n, H, A, H + A, availability and reason, and the per-competition `freshness_block`. **Unavailable leagues are listed explicitly**, never omitted or set to 0. Previous seasons are never substituted. The H and A calculation is reused unchanged. |
| **Consistency** | All leagues for one response are read in **one read transaction** (addendum C), with one effective calculation digest per league. A shared cutoff is shown, with each league's own match count and freshness. **A common cutoff does not imply equal freshness or historical information availability**, and the panel says so in technical details. No cutoff-keyed cache (R5). |
| **Sealed-first** | A State A sealed profile already carries H and A (revision 2 §4.2). It adds only `league_scoring_baseline` (raw plus display), so for an existing run the fixture's LSE comes **from the seal**. The cross-league chart, if shown beside an existing run, is labelled `current` (or `reconstructed` at the seal cutoff, on request). It never replaces sealed context. No seal rewrite and no backfill. |
| **Match Lab (primary)** | An LSE panel next to the scatter: "Bundesliga: 3.48 average goals per match this season", a single horizontal bar against a reference line at **2.5**, and one plain sentence (for example, "a relatively high-scoring league: keep this in mind for goals markets, even when both teams have below-average Tempo"). Season, match count and availability are shown. An early-season disclosure is proposed for C3-A (O4-style; no threshold now). |
| **Match Lab (collapsed)** | Cross-league bar chart on a common absolute scale, sorted highest to lowest, with the fixture's league highlighted, a 2.5 reference line, the season and cutoff, and unavailable leagues listed with their reason. Caption: "Scoring environment only: not a ranking of league quality or team strength." |
| **Technical details** | H, A, H + A, eligible matches, season, cutoff, methodology line, provenance, availability. |
| **Coupling (D22)** | LSE is league-level and independent of the fixture's baseline. It never creates a research context or baseline, and never produces fixture probabilities. The 2.5 line is an educational reference only. |

### 3.4 Lucy and context contract (minimum amendment)

**Original research, State A.** One added field: `league_scoring_baseline` (raw plus display).

- H, A and the league match count are already in the planned profile, so nothing else is
  duplicated.
- The cross-league comparison is **not** added to original research (compact context, D7).

**Optional, recommended: `fixture_total_vs_league`** = (λh + λa)/(H + A) =
`matchup_tempo_multiplier` × `strength_total_multiplier`.

- It is a State A matchup quantity (coupled under D22), and the service supplies it.
- It lets Lucy say accurately whether the model expects this fixture to be higher- or
  lower-scoring than a typical league match, without deriving anything.
- It adds one field and no new method. The owner may decline it (U5).

**Discussion tool (`team_ratings`).**

- It adds the fixture league's LSE and, on request, the cross-league list.
- Permissions follow D22:
  - **A:** full;
  - **B:** league-level numbers with disclosure, never adjustment or mispricing evidence;
  - **C:** qualitative only ("a relatively low-scoring league"), consistent with O1;
  - **no context:** Match Lab only.
- State B and C original research gain no LSE field (consistent with D8 and D9).

**Methodology (03).**

- LSE is already reflected in the State A baseline (H and A enter λ), so it is never adjustment
  evidence.
- Distinguish LSE, fixture expected goals and market probabilities.
- A league average above or below 2.5 does not establish a fixture's Over or Under probability, or
  its value.
- Cross-league comparison of LSE is permitted; cross-league comparison of standardised scores is
  not.
- The owner's three examples are adopted as illustrative style, not prescribed text.

**Formatter.** Kind `goals_per_match`, to two decimals ("3.48").

### 3.5 Training Ground

- A simple comparative bar chart (the illustrative PSL 2.33 against Bundesliga 3.48, labelled as
  local-store illustrations, or live values at CP9.6).
- The five educational points in the owner's section 4.7.
- No formulas in the primary content.

### 3.6 Tests and evaluation (added to the existing suites; no new workstream)

**Offline tests:**

| # | Check |
|---|---|
| L1 | H and A come from `goal_model.league_rates` on `league_matches`. A static and golden test confirms no second implementation |
| L2 | `league_scoring_baseline` = H + A exactly; `fixture_total_vs_league` (if adopted) equals its identity within 1e-12 |
| L3 | Availability: 19 eligible matches gives unavailable, 20 gives available; zero goals gives unavailable; neutral, play-off and excluded matches are not counted; independent of team ratings, scores, fixture estimate and research context |
| L4 | Cross-league: every eligible domestic competition is listed; unavailable ones carry a reason, never 0 or omission; UEFA is excluded; one read transaction; each league's own season; no previous-season substitution |
| L5 | Match Lab, the service and the permitted Lucy context return identical values for the same snapshot; sealed-first for existing runs; seals unchanged |
| L6 | No standardised score appears in any cross-league structure; no fixture probability or recommendation is derived from LSE; the 2.5 line carries no probability label (string tests); there is no "league baseline" label collision |
| L7 | Permissions matrix: B and C original research contain no LSE field; C discussion is qualitative only; no context is Match Lab only |

**Live (Q9).** Weakness-level. A Q2 or Q8 breach stays a hard failure. Probe 12 (PSL, two
high-Tempo teams) is kept, plus a **Bundesliga two-low-Tempo** probe.

Offline tests verify contracts only. Live evaluation stays under C3-L, separately authorised.

---

## 4. Proposed consolidated register entries

| Proposed ID | Wording |
|---|---|
| **P9-PT-ACCEPT-FINAL** | Power & Tempo architecture accepted (owner, 9 Dec 2026) for roadmap and architectural inclusion: D1 to D25 as reconciled; O1 approved (State C qualitative discussion), O2 deferred (D11 unchanged; revisit after CP9.6), O3 approved (Q9 weakness-level; explicit Q2 hard failures), O4 deferred to C3-A (thresholds). Not implementation authority. |
| **P9-PT-MATH-FINAL** | A combined Tempo multiplier above 1 raises λ relative to the otherwise identical neutral-Tempo matchup only. Above-50 Tempo scores do not imply Th·Ta > 1. λh + λa = (H + A)·Th·Ta·`strength_total_multiplier`. Equal score gaps are equal absolute, not proportional, raw gaps. |
| **P9-PT-NOCONTEXT** | D22 amended: without a valid research context, independently valid ratings and league scoring context may appear in Match Lab with provenance and baseline status, but never create or authorise research, tool access or a baseline, never bypass the resolver and never relax safeguards. Fail-closed refusals unchanged. |
| **P9-PT-LSE (D26)** | **Approved in principle; pending acceptance of this feasibility record.** League Scoring Environment = H + A from the existing `goal_model.league_rates` (current season, eligible non-neutral regular-season matches, at least 20). Shown in Match Lab as a primary panel with a 2.5 reference line, plus a collapsed cross-league comparison (absolute, sorted, unavailable leagues explicit, UEFA excluded). Named distinctly from the existing "League baseline" frequency panel. Independent availability; one read snapshot; sealed-first. Already reflected in the State A baseline, so never adjustment evidence. No fixture probabilities from it. Cross-league LSE comparison permitted, cross-league score comparison not. Minimum contract change: `league_scoring_baseline` in the State A profile; optional `fixture_total_vs_league`. |
| **P9-PRODUCT-PRINCIPLES** | Simple on the surface, sophisticated underneath. Power and Tempo identify interesting matches and markets; LSE gives absolute scoring context. Likely winner ≠ attractive bet; known strengths may already be priced. Identify → Investigate → Evaluate → Decide is a philosophy, not a workflow. Lucy defaults to accessible language, adds analysis where relevant, technical detail on request. Applies to text, voice, presenter and later Jenkins. |

**Remaining C3-A design decisions:**

- O4 thresholds;
- the LSE descriptive wording and early-season disclosure;
- whether to adopt `fixture_total_vs_league` (U5);
- the final field names;
- the Training Ground copy.

**At CP9.6:** the visual design and placement, including how the LSE panel relates to the existing
League baseline panel.

---

## 5. Effort (indicative)

| LSE item | Claude (h) | Owner and review (h) |
|---|---|---|
| Service: derived field, cross-league read function, availability, single snapshot | +2–3 | — |
| Match Lab: LSE panel, collapsed cross-league chart, states, three-width screenshots | +3–5 | +0.5–1 |
| Context, tool, methodology and formatter (incl. optional field) | +1–2 | +0.5 |
| Training Ground illustration | +1–1.5 | +0.5 |
| Tests L1 to L7 and Q9 probe | +1.5–2.5 | +0–0.5 |
| **LSE increment** | **+8.5–14** | **+1.5–2.5** |
| **Revised P&T total** (from 82–132.5 / 16–26.5) | **90.5–146.5** | **17.5–29** |

To be refreshed at C3-A.

---

## 6. Substantive unresolved issues (for owner acceptance)

| # | Issue | Recommendation |
|---|---|---|
| U1 | Terminology collision with the existing "League baseline" (BTTS and Over 2.5 frequencies, shown from 30 matches) | Use "League Scoring Environment" and `league_scoring_baseline`; distinguish clearly at CP9.6 |
| U2 | H + A equals the observed average goals per eligible match | Use the honest "average goals per match … used by the model as its baseline" wording; keep the strict distinction from fixture expected goals and probabilities |
| U3 | LSE appears from 20 matches, while the existing frequency panel waits for 30 | Show the match count always; an early-season disclosure to be proposed at C3-A (no threshold now) |
| U4 | Cross-league seasons are at different stages | Each league's own current season and match count are shown; unavailable leagues explicit; no previous-season substitution |
| U5 | Optional `fixture_total_vs_league` | Adopt: one exact, coupled State A field that prevents Lucy from deriving it |

None changes Goal Model 1.1, the Engine, persistence, migrations, the output contract or any
safeguard.

---

## 7. Status and repository position

**Status:**

- R6 is accepted and closed.
- R5 is failed and unaccepted.
- C2a is incomplete. C2b has not started.
- P&T D1 to D25 are accepted (with O1 to O4 as above).
- LSE is approved in principle, pending acceptance of this record.
- **P&T implementation is not authorised.**
- C3 runs strictly after C2a and C2b acceptance. C3-L needs separate live authorisation.

**Repository (read-only):**

| Item | Position |
|---|---|
| `feature/phase-9-lucy` | `bbd785a`, unchanged |
| `main` | `801c125` |
| Session branch | `37b7ea7`, clean |

- **CI baseline:** CI215 with 4,695 passing tests at `bbd785a`, as recorded by the owner. My
  earlier CI214 references are superseded.
- **Preserved:** all failed records, settlements, sealed stores, artifacts, locks, markers and
  baseline bindings.

**Proposed documentation.** These are all scratchpad files, uncommitted, pending separate
authorisation to modify the repository:

- the R6 closure record;
- the P&T review, the reconciliation addendum, amendment 1 and its reconciliation;
- this acceptance record.

**Next priority:** the assessment-only C2a output-capacity and provider-facing
representation-efficiency workstream, on separate instructions.

STOP for independent review and explicit owner acceptance of the League Scoring Environment
enhancement.
