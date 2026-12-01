# Phase 8 — Goal Model Refinement, Match Lab Education & European Competitions

*Phase name provisional. Record started 27 Nov 2026.*

**Status:**
- CP0 discovery, the CP0 refinement, CP1 research and the supplementary Goal Model research are **formally accepted**.
- All seven CP1 decisions are **approved** (27 Nov 2026).
- CP1-7 Step A (quota-free account check) is **complete**. Step B is **revised (27 Nov 2026, §15.6)** to a single technical verification for European Match Analysis on **Monday 7 Dec 2026** (provisionally 08:00 SAST): planning allowance about 6 counted requests, **hard maximum 12**. Execution still needs separate owner approval.
- **Owner decisions OD-1 to OD-6 are approved with refinements (27 Nov 2026, §11).** The CP2–CP4 plan (§9) is reconciled with them.
- **CP2A is formally accepted by the owner (27 Nov 2026)** (§13, §13.1, closure refinement §13.2). Goal Model 1.1 is the accepted **application** model baseline. It is an application implementation only: nothing is deployed to a hosted environment.
- **CP2A and its closure refinement are fully accepted and closed (27 Nov 2026;** `87849bb`, CI run 172: 2,378 passed, 0 failed, 0 skipped).
- **CP2B is split (owner, 27 Nov 2026):** **CP2B.1**, the market-implied model on domestic data, is **formally accepted and closed by the owner (27 Nov 2026;** `7c7cf22`, CI run 173: 2,416 passed, 0 failed, 0 skipped; §14, §15.1). **CP2B.2**, European Match Analysis (analysis only), is **not authorised**: it follows the 7 Dec verification and a separate owner decision.
- **Revised MVP scope and final navigation decisions approved (27 Nov 2026, §15).** They supersede the Challenge Mode toggle (OD-4), the Match Lab fixture picker (Appendix C) and any European participation in the Weekly Challenge. **The CP3A plan is approved with refinements (27 Nov 2026, §15.8;** `phase8_cp3a_plan.md`). **CP3A-1 (routes and navigation) is formally accepted (27 Nov 2026;** `e7c2aae`, `951a33a`; §15.9). **CP3A-2 is formally accepted (27 Nov 2026;** `2bd1e4f`, `5d63f7a`; §15.11). **CP3A-3 is formally accepted (27 Nov 2026;** `4e08e71`, `1648381`; §15.12). **CP3A-4 is formally accepted (`57d6bc9`, `8af420f`, `fb1873d`; §15.13). CP3A-4B is implemented and awaiting review.** CP3A-5 onwards each need explicit owner authorisation.
- Phase 6 stays paused.

**How to read this record:**
- §1–§8, §10, §11 and §15 record **accepted decisions**. Where §11 refines an earlier section, §11 governs; where §15 refines §11 or earlier, **§15 governs**.
- §9, §12 and the appendices are the **approved plan structure**. Their implementation details remain subject to checkpoint review.
- Accepted research evidence is not rewritten here. The reporting qualifications and later decisions are recorded alongside it.

## 1. Governance

**Principles:** MVP first; simplicity; robustness; avoid overengineering; proportionate testing; controlled progression.

**Roles:** Claude does discovery, implementation, testing and documentation. ChatGPT reviews independently. The owner makes the final decisions.

**Approval types are separate:** implementation, provider access, protected-database execution and deployment are each approved on their own.

Where an approved requirement conflicts with the architecture or carries material risk, Claude explains it and proposes the simplest reliable resolution. Requirements are never changed silently.

## 2. Accepted research baseline

| Item | Reference |
|---|---|
| CP1 pre-registration | `e8f987f` — [`../research/phase8_cp1/preregistration.md`](../research/phase8_cp1/preregistration.md) |
| CP1 research | `535eff679f58318b43df5e42a6db78d443dfee32`; CI run 164 (2,331 passed) — [`../research/phase8_cp1/report.md`](../research/phase8_cp1/report.md) |
| Supplementary pre-registration | `3730a0d73a994220b904c1be20114172ef5d7b89` — [`../research/phase8_cp1/supplementary_preregistration.md`](../research/phase8_cp1/supplementary_preregistration.md) |
| Supplementary research | `7a39d313f1e1893374cb0bd6dcde1ca3f65889fa`; CI run 165 (2,339 passed, 0 failed) — [`../research/phase8_cp1/simplification_report.md`](../research/phase8_cp1/simplification_report.md) |

**Accepted reporting qualifications.** These are accepted reporting limitations, not outstanding research tasks:
1. Model B's BTTS and Over/Under results were significantly worse than Model A. The appropriate conclusion is that **Model B failed to establish non-inferiority**: its confidence intervals overlap the +0.003 tolerance margin. (The supplementary report's word "deterioration" should be read this way.)
2. Model C produced **60 impossible realised market outcomes across 48 distinct fixtures**.
3. Model B evaluated five common shrinkage values during selection. **Only the selected value of 12 was evaluated in confirmation**, so the findings do not establish that every common value would fail.
4. Model A's goals-market calibration remains imperfect: BTTS and Over/Under calibration slopes are about **0.63 and 0.76**.
5. The research is a **pre-registered re-analysis of previously examined seasons**, not an untouched holdout.

The domestic Goal Model research is **closed**. No further research, optimisation, tuning or calibration is authorised.

## 3. Approved CP1 decisions (27 Nov 2026)

| ID | Decision |
|---|---|
| **CP1-1 / CP1-2** | **Domestic Goal Model: Model A under C1-2-20**, final for the MVP. All eight domestic competitions. Current-season team and competition data only, with no previous-season fallback. Available when both teams have ≥ 2 eligible completed matches and the competition has ≥ 20. `k_s` 12, `k_t` 96. No cross-competition strength, Elo, alternative models or extra calibration. Shrinkage is not user-adjustable. A **limited-data warning** appears when the model is available and either team has < 5 eligible matches. The owner explicitly accepts the measured accuracy and coverage trade-offs: the model is a transparent, educational starting point, not an attempt to maximise accuracy, coverage or bookmaker-beating performance. |
| **CP1-3** | **Champions League**, subject to CP1-7 verification. Market-only. Shown in All Upcoming Fixtures and Match Lab. Qualifying rounds excluded. Excluded from the Weekly Challenge. Market-implied Estimated Goals when reliable inputs exist. Your View when a reliable starting point exists. Fixture research information otherwise. No independent Champions League model. |
| **CP1-4** | **Europa League**, under the same conditions as CP1-3, reusing the Champions League implementation. The Conference League is excluded. Independent European modelling is deferred until after the MVP, and only if justified by evidence and demand. |
| **CP1-5** | **NumPy and SciPy become production dependencies**, managed and locked through the existing `uv` process. Reuse the researched fit (`research/market_implied_xg.py`): no custom optimiser. Fit **on demand only**, never across every fixture to fill the Screener. Reuse results while the market inputs and methodology are unchanged. Reject invalid, non-converged, stale, insufficient-input and poor fits. Keep the fit-quality criteria and source labels. Local measurements (about 171 MiB on disk, about +50 MiB per worker, about 19 ms per fit) are preliminary, not hosted guarantees: validate at the hosted acceptance checkpoint. No infrastructure upgrade or extra spending. |
| **CP1-6** | **The Weekly Challenge no longer requires the independent model.** Its absence must not exclude an otherwise eligible fixture, and market-implied Estimated Goals must not become a requirement. All other eligibility, market-reliability, scheduling and 4-3-2 feasibility rules stay. The bound `eligible_competitions` is enforced in pool construction and publication, so European fixtures never enter a pool. Ship together with the C1-2-20 thresholds. Missing model values stay NULL and are never filled from market values. Model-dependent analysis is disabled appropriately. Frozen and live information stay distinct. Historical rounds, submissions, portfolios and results are preserved. A3 bands, portfolio structure, credits, settlement, scoring, corrections, leaderboards, championships and rewards are unchanged. |
| **CP1-7** | **Provider verification in two separately controlled steps.** Step A, a quota-free account check, is complete (§7). Step B allows **at most 25 chargeable requests**, counting pagination, retries and counted failures. It runs only after separate owner authorisation. No upgrade, extra spending, alternative provider or recurring refresh activation. Insufficient evidence is reported as a limitation, never as verified coverage. |

## 4. Match Lab: final functional requirements

| State | When | Starting point | Shown | Hidden or disabled |
|---|---|---|---|---|
| **A** | Independent model available | Diski 9 Estimated Goals (automatic) | Model probabilities, actual bookmaker probabilities, Your View, edge and EV where applicable, limited-data warning below 5 matches | — |
| **B** | Model unavailable; reliable market-implied fit | Market-implied Estimated Goals (automatic), clearly labelled | Your View; actual bookmaker consensus kept **distinct** from probabilities fitted through Estimated Goals | Edge and EV, including Your View edge and EV claims. Never presented as an independent prediction. |
| **C** | Neither available | None | Fixture and team information, observed statistics, market probabilities, and an explanation of why Estimated Goals are unavailable | Quantitative Your View adjustments. No manufactured predictions or fallback models. |

**General rules:**
- One starting point, chosen automatically.
- No starting-point selector and no side-by-side competing models in the MVP.
- Your View is retained, with **source-aware adjustment identity**. Adjustments reset only when the starting-point identity or context genuinely changes, and a reset is communicated clearly.
- Frozen Weekly Challenge context is preserved, and live and frozen research information stay distinct.
- Market-implied Estimated Goals are described as **estimates derived from bookmaker probabilities**, not shot-based expected goals or independent forecasts.

## 5. Match Lab: educational requirements

Education is a central product requirement. The approach is simple first, detail on demand.

**Product philosophy:** Diski 9 gives a transparent statistical starting point for football analysis and education. It does not make definitive predictions or try to beat bookmakers. It distinguishes a user's potential analytical insight from a demonstrated predictive advantage.

- **Observed statistics,** shown where available even when the model is unavailable:
  - eligible matches per team;
  - goals scored and conceded, and their averages;
  - goal-frequency distributions;
  - home and away splits;
  - competition averages;
  - clear sample-size limitations.
- **Model explanation:**
  - strength = which team is relatively stronger;
  - tempo = the expected overall goal environment;
  - shrinkage = how strongly observed results are trusted when samples are small;
  - why strength (12) reacts quickly and tempo (96) conservatively.
  - None of these is ever presented as an adjustable dial.
- **"How probabilities are calculated"** (expandable):
  - real inputs;
  - attack and defence;
  - strength, tempo and shrinkage;
  - Estimated Goals;
  - Poisson goal distributions;
  - the scoreline matrix;
  - worked 1X2, BTTS and Over/Under examples;
  - treatment of probability tails.
  - Every figure must reconcile with production. It reuses the production calculation functions, with no separate display maths.
- **Market-only fixtures:** explain how bookmaker probabilities are converted into Estimated Goals, and the limits of the fit.

## 6. Navigation and user experience (approved)

**Five primary tabs, top of the application, in this order:**
1. **Portfolio Build** (default landing page)
2. **Match Lab**
3. **My Challenge**
4. **Leaderboards**
5. **Learn**

There is no top-level Weekly Challenge parent tab. Only the selected tab's content is shown, and navigation is consistent across the application.

**Portfolio Build** merges the existing Screener and Portfolio Build. This is consolidation, not a reduction in functionality. *Refined by OD-4 (§11): a single toggle labelled **Challenge Mode** (OFF by default = All Upcoming Fixtures; ON = published eligible Weekly Challenge fixtures), the homepage introduction, a collapsed How to Play, and one **Minimum Market Probability** slider. There is no independent-model threshold slider.* It has two fixture universes:
- **Weekly Challenge:**
  - frozen eligible fixtures;
  - research and filters;
  - bucket filters;
  - selection, credits, validation and submission;
  - Match Lab in frozen context.
- **All Upcoming Fixtures:**
  - all supported domestic and European fixtures;
  - applicable Screener filters;
  - market and model analysis where available;
  - Match Lab;
  - no portfolio controls;
  - open to guests, to users outside a round, and to users who have already submitted.

All applicable filters and features are preserved, with overlapping controls consolidated rather than duplicated. Model-dependent filters must handle missing predictions without silently excluding market-only fixtures. Market probabilities come from the existing margin-adjusted consensus, with no per-fixture fitting. **Any removal or material change requires explicit owner approval.**

**Match Lab:**
- an independent tab, with direct fixture selection;
- opens from Portfolio Build, and returns there with context preserved (selections, filters, sorting, drafts and Your View);
- respects live and frozen contexts.

**My Challenge:** Current, History and Rewards. "Achievements" becomes **"Rewards" in the user interface only**, with no internal renaming. All Phase 7 behaviour is preserved, and Rewards means virtual recognition only.

**Leaderboards** stays a separate primary tab, not under My Challenge.

**Learn:** a lightweight, practical general-concepts tab that does not duplicate the fixture-specific maths in Match Lab. It is not a content management system.

**User experience:**
- compact pages and persistent primary navigation;
- compact secondary navigation;
- expandable detail and collapsible advanced filters;
- context preservation;
- desktop and mobile layouts;
- a clear distinction between independent and market-derived analysis;
- accessible unavailable-data states.
- It reuses the existing styling. This is not a visual redesign, and the owner reviews the layout before frontend implementation is authorised.

## 7. CP1-7 Step A: quota-free account verification (27 Nov 2026)

**Method:**
- Two calls to the API-Football `/status` endpoint through the session's credential-injecting proxy. No key appeared in any command, log or file.
- The output was filtered to the subscription and request fields only. Account identity fields were not displayed or stored.

**Quota-free confirmed:** the daily request counter read **85** before and after the second call, unchanged.

| Field | Value |
|---|---|
| Plan | **Pro**, active |
| Current subscription end | **14 Dec 2026, 13:11 UTC** |
| Daily allowance | **7,500** requests (header `X-Ratelimit-Requests-Limit`) |
| Used today at check time | 85 (7,415 remaining) |
| Per-minute rate limit | 300 (header `X-Ratelimit-Limit`) |

**Billing:** auto-renewal status and billing details are not exposed by `/status`. **The owner confirmed (27 Nov 2026):** USD 16/month, **no automatic renewal**, reverts to the Free plan on expiry, and a manual renewal extends the remaining period. A reminder is set for 12 Dec (§11, OD-5).

The Step B proposal is in Appendix B.

## 8. Weekly Challenge, frozen context and historical integrity

Restated from CP1-6 for implementers. The existing app schema already allows model fields to be NULL:
- `snapshot_fixtures.estimated_goals_*`;
- `snapshot_offers.model_prob`;
- `submissions.p_recover_model` and `expected_gross_model`;
- `submission_selections.model_prob`.

So **no app-database migration is expected** for CP1-6. Historical frozen rounds are never recomputed.

## 9. CP2–CP4 implementation plan

*Plan structure and estimates approved 27 Nov 2026 (OD-6), reconciled with OD-1 to OD-6. Implementation details remain subject to checkpoint review. Appendix A has the functionality mapping, and Appendix C the wireframes.*

### 9.1 Codebase findings that shape the plan

- **The current "Screener" is the Match Lab page.**
  - `/` is labelled "Match Lab". It has a universe toggle (Weekly Challenge / All upcoming) and opens Match Lab beneath the list.
  - The builder is a separate route, `/challenge`.
  - So the approved structure is a **re-arrangement**: merge the `/` list and `/challenge` into Portfolio Build, and lift the Match Lab panel onto its own route.
- **Model-absent fixtures crash the builder today.** Round snapshots skip them (`challenge/roundsheet.py:254`), which hides the problem. If they are let in, these would raise:
  - `integration.frozen_market_value` (`app/challenge/integration.py:99-103`);
  - `challenge/analysis.py:52-77,151-155`;
  - `app/challenge/service.py:204`: a `ChallengeInputError` that the `except` misses, so the build stepper crashes;
  - `pages.py:652-656,723-725,1261,1274,1717`;
  - `callbacks.py:262,755-758`.
  - CP1-6 therefore has to ship with these fixes.
- **The Screener's default ranking (kickoff) already keeps model-absent fixtures.** Probability, edge and EV ranks **drop them once the model threshold is above 0** (`screener/rank.py:72-90`, `app/data.py:380-388`). *Resolved by OD-4:* the model threshold slider is removed and replaced by a **Minimum Market Probability** slider on actual consensus, so model ranks only order fixtures. Model-absent fixtures go last and are never dropped.
- **The universe toggle already exists** (`universe` RadioItems, `app/app.py:387`). Challenge Mode is that control restyled as a switch, with the default changed to OFF. **The two-tab alternative is not needed.**
- **No app-database migration is expected** (§8). European competitions need registry entries (`leagues.py`), a stage allowlist, refresh inclusion and the existing UEFA path in `goal_model.fixture_estimate`. The football store already has `round_name`, so **no football-store migration is expected** either. CP2B verifies both.
- **Builder filter values are not stored** and reset on re-render. Context preservation needs them kept in the existing session store.
- **The existing `screener-root` stays mounted and is hidden by style.** That already preserves list state across routes, and the plan reuses the pattern.
- **Nine callbacks test `path == "/"`, and several outputs use `allow_duplicate`.** These are the main regression risk of the navigation change (Appendix A, risks).

### 9.2 Checkpoints

**CP2A: domestic model, Weekly Challenge eligibility and missing-model safety (backend plus the minimal builder fixes)**
- **Objective:** C1-2-20 in production and CP1-6, shipped together.
- **Prerequisites:** the plan and the Goal Model 1.1 name are approved (OD-6, OD-1). *CP2A was authorised on 27 Nov 2026 and is implemented (§13), awaiting final owner acceptance.*
- **Changes:**
  - **Goal Model** (`screener/goal_model.py`):
    - remove the prior and `m0` and every previous-season input;
    - the ≥ 2 / ≥ 20 gate and the < 5 warning flag;
    - the new version and parameter hash;
    - an engine version bump, so `screener_results` recomputes (rows are never deleted) and `forecast_snapshots` record under the new version.
  - **Weekly Challenge** (`challenge/roundsheet.py`):
    - drop the model requirement;
    - write NULL model fields;
    - enforce `eligible_competitions` in pool construction **and** at publication, with refusal on a mismatch.
  - **Missing-model safety:** fix every path listed in §9.1.
  - **OD-3 portfolio sources:**
    - Diski 9 figures per selection where a prediction exists;
    - per bucket when every selection in that bucket has one;
    - for the whole portfolio only with all nine;
    - otherwise "n of 9 (or n of 4/3/2) predictions unavailable";
    - Your View hierarchy tiers 1, 2 and 4 (adjusted → Diski 9 → market consensus), with a compact source summary.
    - Tier 3 (market-implied) arrives with CP2B.
    - Reuses `challenge/analysis.bucket_stats` and the existing evaluators.
  - **Unchanged:** A3, credits, settlement, scoring and championships.
- **Files:**
  - `screener/goal_model.py`, `engine.py`, `forecasts.py`;
  - `challenge/roundsheet.py`, `analysis.py`, `structured.py`;
  - `app/challenge/{integration,service,pages,callbacks}.py`;
  - `backend/services/rounds.py` (publication guard).
- **Tests (focused):**
  - gate boundaries (1/2 matches, 19/20 competition matches, warning at 4/5);
  - no previous-season leakage (changing the previous season changes nothing);
  - reconciliation with the accepted research reference (C1-2-20) to 1e-12;
  - a pool that admits a model-absent fixture with NULLs;
  - European fixtures refused at construction and at publication;
  - builder, review and submit with 0, some and 9 model-absent picks;
  - historical snapshot fixtures render unchanged.
  - Then the full suite.
- **Estimate: 15–20 h** (§9.3). **STOP:** ChatGPT review.

**CP2B: European competitions, market-implied Estimated Goals and source-aware identity**

> **Sequencing refinement (owner, 27 Nov 2026).** CP2B runs as two controlled steps, without expanding the Phase 8 scope:
> - **CP2B.1 - market-implied model (authorised; implemented, §14):** the dependencies, the production fit, on-demand fitting and reuse, source-aware Your View identity, the complete OD-3 hierarchy and the minimum Match Lab integration for States A/B/C, all on existing domestic data. No provider requests.
> - **CP2B.2 - European integration (not authorised):** the "European data" items below, conditional on satisfactory Step B evidence (3-9 Dec 2026, ≤ 25 counted attempts) and explicit owner authorisation.
>
> The combined CP2B estimate (15-21 h, §9.3) is kept for planning; actual effort is reported separately for CP2B.1 and CP2B.2.

- **Prerequisites:**
  - CP2A accepted;
  - **CP1-7 Step B results** (European parts, CP2B.2, are gated on verified coverage);
  - the dependency change, approved in principle by CP1-5; the `uv` lockfile is updated at CP2B.1.
- **Changes:**
  - **Dependencies:** promote `numpy` and `scipy` to runtime with `uv add` (lockfile updated).
  - **Market fit:** move the `research/market_implied_xg.py` fit into `screener/market_fit.py` unchanged:
    - CP1 input rule: fresh 1X2 plus a goals market, each ≥ 3 groups, ≤ 24 h;
    - reject non-converged, failed-identification, insufficient-input, stale and poor fits;
    - statuses good and approximate;
    - an in-process LRU cache keyed by (fixture, market-input fingerprint, fit version);
    - called **only** from Match Lab.
  - **Starting point:** `starting_point()` returns `{source: model|market|none, version, λh, λa, quality, reason}`.
  - **Your View stamp:** `"{source}:{version}|{fid}|{h:.2f}|{a:.2f}"`, with a "your adjustments were reset because…" flag. It is stored in the existing `your_view_adjustments.model_context` text, so no migration is needed.
  - **Frozen context (OD-2):** a market fit from the snapshot's frozen market probabilities, deterministic and never replaced by live odds. It is fitted on demand and cached by input fingerprint. State C fixtures stay Challenge-eligible.
  - **Your View tier 3** (market-implied) is added to the OD-3 hierarchy, and the Match Lab source label reads **"Diski 9 Goal Model"** or **"Market-implied Model"**.
  - **European data:**
    - registry entries for 2 and 3, marked market-only;
    - the stage allowlist: "League Stage - n", "Knockout Round Play-offs" / "Round of 32", "Round of 16", "Quarter-finals", "Semi-finals", "Final"; qualifying rounds and the August "Play-offs" are excluded; unknown labels refused;
    - the neutral-final rule;
    - ingestion through the existing functions;
    - a refresh step on the European cadence of Appendix B, with refresh still inactive.
- **Development data:** European fixtures and odds for local development are fetched only under the Step B authorisation or a separate one. Tests use recorded fixtures.
- **Tests:**
  - fit acceptance and rejection on recorded snapshots;
  - cache keying;
  - stamp transitions (no reset on unchanged data; reset plus notice on a source or baseline change);
  - stage classification, including unknown labels;
  - European fixtures listed with no model and never in pools;
  - an import and memory smoke test.
- **Estimate: 15–21 h** (§9.3). The European part (about 4–6 h of it) proceeds only after satisfactory Step B results. **STOP:** ChatGPT review.

**CP3A: navigation and the Portfolio Build consolidation**
- **Prerequisites:**
  - CP2A accepted;
  - the layout and mapping, approved in principle by OD-4 (Appendix A and C). The visual STOP still applies.
- **Changes:**
  - **Tabs:** five tabs from the existing `NAV`, with routes `/` Portfolio Build, `/lab` Match Lab, `/challenge/me` My Challenge, `/leaderboards`, `/learn`. `/challenge` redirects to `/`, so old links keep working.
  - **Portfolio Build:**
    - **Introduction:** the compact introduction (§11, OD-4), with the approved **football icon** to the left of the two headline lines (§13.2), then a collapsed **How to Play** (the existing `how_to_play` expander, extended with the markets, A3 bands and navigation) immediately above the fixtures.
    - **Challenge Mode** toggle (OFF by default).
    - **Shared filter bar:** league, market, team search, date range (a single day allowed), sort/rank, and **Minimum Market Probability** (actual consensus; frozen in Challenge Mode; default 0; kept in session).
    - **Advanced filters** are collapsed.
    - **Under the bar:**
      - **ON:** the existing builder card list with bucket filters, tracker and review.
      - **OFF:** the existing Screener table without portfolio controls.
    - Two existing renderers are reused, not one new unified list, which keeps the regression risk low.
  - **Match Lab:** the existing panel at `/lab`, with a fixture picker grouped by competition and date, and a "← Back to Portfolio Build" link.
  - **Context:** Portfolio Build stays mounted and hidden, as `screener-root` is today. The builder filters move into `ch-prefs` (session).
  - **Rewards:** "Achievements" becomes "Rewards" in user-facing strings only.
  - **Leaderboards:** unchanged content under its own tab.
  - **Learn:** route and tab only (content in CP3B).
- **Tests:**
  - update the route and label tests;
  - a navigation test (order, default, active state);
  - context preservation (filters, page, picks, Your View across Portfolio Build ↔ Match Lab);
  - guest access to All Upcoming;
  - the wildcard-output guard;
  - browser screenshots at 3 widths.
- **Estimate: 18–24 h** (§9.3). **STOP:** visual review by the owner.

**CP3B: Match Lab states and education**
- **Prerequisites:** CP2B and CP3A accepted.
- **Changes:**
  - **States A/B/C** with source labels and an availability strip;
  - the limited-data warning;
  - edge and EV hidden in state B, including Your View edge and EV;
  - Your View disabled in state C, with the reset notice;
  - observed statistics shown in every state where data exists;
  - **"How probabilities are calculated"** (inputs → attack and defence → strength, tempo and shrinkage → Estimated Goals → Poisson bars → scoreline matrix with the outside-range tail mass → worked 1X2, BTTS and O/U), built from the **production functions' intermediate values**, not separate maths;
  - the market-only explanation (consensus → fit → limits);
  - Learn content: about 5 short topics (getting started; bookmaker probabilities and margins; Estimated Goals; strength, tempo and shrinkage; goal distributions; the Weekly Challenge), reusing existing text.
- **Tests:**
  - reconciliation of displayed numbers against production values to the displayed precision;
  - a state-selection matrix;
  - gating of edge, EV and Your View;
  - screenshots of each state at 3 widths.
- **Estimate: 16–22 h. STOP:** visual review by the owner.

**CP4: integration, regression and Phase 8 acceptance**
- **Scope:**
  - local end-to-end on disposable data, extending `tools/e2e_p7`: a round with model-absent fixtures, a submission, settlement and Rewards; European fixtures in All Upcoming and Match Lab;
  - the full regression and browser journeys;
  - docs (methodology, model changelog, decisions, this record);
  - the hosted-acceptance mapping (§9.4);
  - the closure report.
- **Estimate: 8–12 h. STOP:** owner acceptance of Phase 8.

### 9.3 Effort (reassessed 27 Nov 2026 against OD-1 to OD-6)

| Checkpoint | Implementation | Testing | **Total** | Earlier |
|---|---|---|---|---|
| CP2A | 10–13 | 5–7 | **15–20** | 14–18 |
| CP2B (CP2B.1 + CP2B.2) | 9–13 (European 4–6) | 6–8 | **15–21** | 14–20 |
| CP3A | 12–16 | 6–8 | **18–24** | 20–26 |
| CP3B | 11–15 | 5–7 | **16–22** | 16–22 |
| CP4 | 3–4 (docs, closure) | 5–8 | **8–12** | 8–12 |
| **Total** | **45–61** | **27–38** | **72–99** | 72–98 |

**Why each changed:**
- **CP2A +1–2 h:** OD-3 adds per-bucket availability and the Your View hierarchy with a source summary.
- **CP2B +1 h:** Your View tier 3 and the frozen-fit cache.
- **CP3A −2 h:** single toggle, one slider, two reused renderers and no unified list.

**Why CP3A is not lower.** Reuse removes the rendering work, but this work remains:

| Work | Hours |
|---|---|
| Feeding the builder's fixture list from the shared filter bar instead of its own `{"t": "f-*"}` controls (`fixture_list`, `refresh_list` with in-place button updates, `ch-fxpage`) | 4–5 |
| Mounting the builder stage inside `/` instead of `ch-root` under `/challenge`, while keeping review, the stepper, modals and adoption working | 2–3 |
| Moving Match Lab to `/lab` (`update_detail`, `match_lab_panel`, `open_fixture`, `selected`, and 9 `path == "/"` checks; live versus frozen context in the URL) | 3–4 |
| The market slider and market-probability ranking, on live and frozen consensus | 2 |
| Introduction, How to Play, Rewards wording, Leaderboards and Learn routes | 1–2 |

**Testing (6–8 h):**
- update the route and label tests (5 files plus 2 tools);
- navigation, context-preservation and guest tests;
- the wildcard-output guard;
- browser journeys and screenshots at 3 widths.

**Not included:**
- **Owner review time:** four STOPs (CP2A, CP2B, CP3A visual, CP3B visual) plus CP4 acceptance; about 1–2 h each on the owner's side.
- **External dependencies:** the Step B window (3–9 Dec); the API-Football subscription (expires 14 Dec, no auto-renewal); ChatGPT review turnaround.

### 9.4 Hosted acceptance mapping (not activated in Phase 8)

| Requirement | Future checkpoint |
|---|---|
| numpy/scipy disk, memory per worker and fit latency on the KVM 2 host | Phase 6 F3 CP3 (install) and CP6 (soak) |
| European refresh cadence under the real scheduler and budget | Phase 6 resume (refresh configuration), then F5 |
| Screener cache recompute time under the new engine version | F3 CP3 / CP6 |
| Page timings of the merged Portfolio Build | IT-5 (CP3) |

### 9.5 Acceptance criteria (summary; each maps to tests in its checkpoint)

1. **Model:**
   - C1-2-20 exact (`k_s` 12, `k_t` 96, no `m0`);
   - gate ≥ 2 / ≥ 20 and warning < 5 at their boundaries;
   - zero previous-season influence;
   - production reconciles with the research reference to 1e-12;
   - displayed calculations reconcile with production.
2. **Market fit:**
   - only accepted statuses produce state B;
   - non-converged, stale, insufficient and poor fits are rejected with a reason;
   - fitted and actual probabilities are labelled distinctly;
   - no fitting in list views.
3. **European:**
   - identifiers 2 and 3, season 2026;
   - qualifying rounds absent everywhere;
   - unknown stages refused;
   - no independent European model;
   - zero European fixtures in any pool or publication (tested at both points);
   - coverage verified by Step B within 25 requests.
4. **Weekly Challenge:**
   - model-absent fixtures qualify when all other rules pass;
   - NULLs are preserved, never market-filled;
   - market rules, A3 and 4-3-2 are unchanged;
   - `eligible_competitions` is enforced;
   - historical rounds and submissions are byte-identical (fingerprints unchanged);
   - settlement, scoring, championships and Rewards are unchanged (existing suites green).
5. **Navigation and user experience:**
   - five tabs in the approved order;
   - `/` is Portfolio Build;
   - the Challenge Mode toggle defaults to OFF, and both universes are present;
   - the introduction and a collapsed How to Play sit above the fixtures;
   - one Minimum Market Probability slider (consensus; frozen in Challenge Mode; default 0; kept across Match Lab) and no model threshold slider;
   - market-only fixtures never receive model, edge or EV values;
   - every row of Appendix A is preserved or owner-approved;
   - market-only fixtures are not hidden by default filters;
   - guests and users outside a round can reach All Upcoming;
   - context is preserved across Portfolio Build ↔ Match Lab;
   - "Rewards" in the UI with internal names unchanged;
   - Leaderboards is a standalone tab;
   - layouts work at 390, 768 and 1280 px without horizontal scroll.
6. **Safety:**
   - full suite and CI green;
   - no unauthorised provider, protected-database, infrastructure or deployment action;
   - hosted items mapped (§9.4).

### 9.6 Owner decisions

OD-1 to OD-6 were **approved with refinements on 27 Nov 2026**; see §11. The remaining open points are listed in §12.4.

## 10. Deferred work and outstanding requirements (preserved)

Nothing here enters the MVP without explicit owner approval. The register in [`../product/future_enhancements.md`](../product/future_enhancements.md) ("Phase 8 deferred register") lists each item.

- **Modelling:**
  - independent European modelling, with a Champions League re-evaluation after 2026/27;
  - low-data, carry-over and cross-league models;
  - Dixon–Coles market fit;
  - additional European competitions;
  - midweek and European Weekly Challenge rounds.
- **Product:**
  - edge-based recognition;
  - user-versus-market analysis;
  - a public track record;
  - educational enhancements;
  - Personal Performance Analytics;
  - achievement threshold reassessment;
  - private mini-leagues.
- **Operations:**
  - ML-01 (required before private Beta);
  - A3 housekeeping;
  - egress reassessment after Phase 9;
  - account deletion and privacy gates;
  - the personal-MacBook administration move before Phase 11;
  - Official championship scheduling (Phase 10);
  - D-29 and D-36;
  - all remaining Phase 6 gates (F3 CP3–CP7, F4–F6, Stage G);
  - participant-dependent Beta and release requirements.
- **Roadmap:**
  - Phase 6 is paused;
  - Phase 7 is complete;
  - Phase 8 is in progress;
  - Phase 9 is Lucy and LiveKit;
  - the rest of Phase 6 follows;
  - Phase 10 is deployment and complete-MVP private Beta;
  - an extended private Beta and consolidation (about 1–3 months) follows;
  - Phase 11 is public launch and YouTube, with explicit owner approval;
  - commercialisation is off the roadmap.
- **Infrastructure carry-overs:**
  - 1 Dec 2026 maintenance check ([`phase6c6_implementation.md`](phase6c6_implementation.md), pause maintenance log);
  - Hostinger refund decision on 17 Dec 2026;
  - certificate expiry on 24 May 2027;
  - API-Football subscription end on 14 Dec 2026 (§7).

## 11. Final owner decisions OD-1 to OD-6 (approved 27 Nov 2026, with refinements)

**OD-1: Goal Model 1.1 (approved).**
- "Goal Model 1.1" is the name of C1-2-20: current season only, ≥ 2 matches per team, ≥ 20 per competition, `k_s` 12, `k_t` 96, the eight domestic competitions, and the limited-data warning below 5 matches.
- No further optimisation or research.
- **Goal Model 1.0 historical identities stay reproducible.** Existing `forecast_snapshots`, `screener_results` rows and round snapshots keep `Goal Model 1.0` and its parameter hash. 1.0 stays reconstructible from the frozen parameters (`m0` 30).

**OD-2: frozen market-implied fallback (approved).**
- When no independent prediction exists, the starting point is a market-implied fit from reliable consensus.
- Weekly Challenge fixtures use the **frozen snapshot** probabilities, never later live ones.
- States A/B/C are retained. **State C fixtures remain Challenge-eligible** when every other market and eligibility rule passes.
- Fitting is on demand, with identical inputs reused, and there is no bulk fitting in the Screener.

**OD-3: portfolio probability sources (approved with refinements).**
- **Market:** the actual frozen consensus for Challenge selections.
- **Diski 9:**
  - shown per selection where a prediction exists;
  - shown per bucket only when every selection in that bucket has one;
  - shown for the whole nine only with all nine;
  - when unavailable, the missing count is stated;
  - never mixed with market values.
  - *Example:* 4/4 Foundation and 2/2 Challenger available but 2/3 Balanced → the Foundation and Challenger estimates are shown; the Balanced and whole-portfolio Diski 9 estimates are unavailable.
- **Your View, per selection:**
  1. a valid user adjustment;
  2. the Diski 9 probability;
  3. the reliable market-implied probability;
  4. the actual consensus.
  - Adjusted selections, unadjusted starting points and market fallbacks are distinguished in a compact text summary. There are no new charts, selectors or manual configuration.
- Source-aware validation and frozen/live separation are kept. The market-only edge and EV restrictions are kept.

**OD-4: navigation, homepage and functionality (approved with refinements).**
- **Tabs:** Portfolio Build (default), Match Lab, My Challenge (Current, History, Rewards), Leaderboards, Learn. No Weekly Challenge parent.
- **Portfolio Build** has one toggle labelled **Challenge Mode**:
  - **OFF (default):** All Upcoming Fixtures.
  - **ON:** published eligible Weekly Challenge fixtures.
  - It reuses the existing table, cards, tracker and construction components.
  - Live and frozen data stay distinct, and drafts, filters and Match Lab context are preserved.
- **Homepage introduction,** recorded verbatim from the owner's instruction (no earlier copy of this text exists in the repository):
  > **Think you know football? Put your skills to the test!**
  > 9 picks. 100 virtual credits. One challenge.
  > *(brief introductory explanation)*
  > Free to play. No real money. Just football.
- **How to Play:** a **collapsed** expander immediately above the fixtures. It covers:
  - the three markets;
  - nine selections from distinct fixtures;
  - 4 Foundation, 3 Balanced and 2 Challenger;
  - the A3 bands (Foundation 60–90% inclusive, Balanced 40% to < 60%, Challenger 10% to < 40%);
  - 40/30/20/10 credits;
  - recovering 100 credits while aiming for a positive return;
  - championship points and Rewards;
  - navigation.
  - It uses the existing bucket colours, keeps the page short, and extends the existing `how_to_play` component.
- **Filters:**
  - shared league, market, team and date-range filters (a single date allowed);
  - bucket filters in Challenge Mode;
  - advanced filters collapsed;
  - **one Minimum Market Probability slider** in both modes. It defaults to no filtering, uses actual consensus (frozen in Challenge Mode, never fitted values), and keeps its value across Match Lab.
  - **No independent Diski 9 threshold slider in the MVP.** This supersedes the earlier two-filter proposal and removes the existing model threshold.
- **Ranking:** kickoff, market probability, Diski 9 probability, edge and EV. Market-only fixtures never get fabricated model, edge or EV values.
- **Match Lab:**
  - one automatic starting point, labelled **"Diski 9 Goal Model"** or **"Market-implied Model"** above Estimated Goals;
  - no side-by-side display or selector;
  - Your View only with a valid starting point;
  - state C keeps research information.
- **Learn:** lightweight general concepts, with no CMS, course structure or gamification.

**OD-5: provider verification (approved).**
- **Owner-confirmed:** API-Football Pro, **USD 16/month**, 7,500 requests a day, expiring **14 Dec 2026**, **no automatic renewal**.
  - On expiry the account reverts to the Free plan.
  - A manual renewal before expiry extends the remaining period.
  - The owner will consider a longer term in December, with a reminder on 12 Dec.
- **Step B is authorised for 3–9 Dec 2026 only:**
  - at most 25 counted attempts across both competitions, including retries, failures and pagination;
  - known identifiers and cached data are reused;
  - an initial assessment, then a second one about 24–48 h before the respective fixtures;
  - report by competition, fixture and market;
  - no claim of success on insufficient evidence;
  - stop at the cap;
  - no spending, upgrades or refresh activation.
- European integration remains conditional on satisfactory results and checkpoint acceptance. **CP2A does not depend on Step B.**
- Costs are recorded in [`../operations_f3_cost_log.md`](../operations_f3_cost_log.md) ("Recurring cost register").

**OD-6: plan and estimates (approved).** The structure CP2A → CP2B → CP3A → CP3B → CP4 is retained. The reassessed estimates are in §9.3.

**Other confirmations:**
- The employer-device reassessment happens before participant-dependent testing.
- The personal-Mac migration is mandatory within Phase 10, before wider MVP participation.
- Commercialisation stays deferred.
- No accepted research or closed Phase 6 and Phase 7 decision is reopened.

## 12. CP2A implementation readiness (pre-authorisation assessment; CP2A since authorised and implemented, §13)

### 12.1 Scope
1. **Goal Model 1.1** in `screener/goal_model.py`:
   - current-season rates only (remove `m0`, `LEAGUE_MIN` 30 and the previous-season paths);
   - a gate of ≥ 2 matches per team and ≥ 20 per competition (`EARLY_SEASON_MATCHES` stays 5 as the warning);
   - the new version string and parameter hash;
   - an `ENGINE_VERSION` bump.
   - The UEFA path is unchanged: market-only, no model.
2. **Cache and forecasts:** new `screener_results` rows supersede old ones, which are never deleted. `forecast_snapshots` records under 1.1. 1.0 rows are untouched.
3. **Weekly Challenge pool** (`challenge/roundsheet.py`):
   - remove the model requirement (line 254);
   - make `float(gm["probabilities"]…)` (line 283) None-safe;
   - write NULL `estimated_goals_*` and `model_prob`;
   - read `eligible_competitions` from the bound schedule, filter on it at construction and refuse at publication (`backend/services/rounds.py`).
4. **Missing-model safety and the OD-3 sources:**
   - `app/challenge/integration.py:99-103`;
   - `challenge/analysis.py:52-77,122-155`;
   - `challenge/structured.py:118-122` / `app/challenge/service.py:204`;
   - `app/challenge/pages.py:652-656,723-725,1261,1274,1717`;
   - `app/challenge/callbacks.py:262,755-758`;
   - plus the Your View tiers 1, 2 and 4 with a compact source summary.
5. **Out of scope:** the market fit, numpy/scipy, European data, navigation and Match Lab states (CP2B and CP3).

### 12.2 Acceptance criteria
- **Parameters:** exactly `k_s` 12 and `k_t` 96, with no `m0`. The fixture estimates equal the accepted research reference (`scripts/research_phase8_cp1.py`, C1-2-20) to 1e-12 on stored data.
- **Gate boundaries:** a team with 1 match → unavailable, 2 → available. A competition with 19 matches → unavailable, 20 → available. Warning at 4 matches, none at 5.
- **No leakage:** changing or deleting every previous-season match leaves every 1.1 estimate identical.
- **1.0 reproducibility:** stored 1.0 forecasts and snapshots are unchanged, and the 1.0 calculation is reproducible from its frozen parameters.
- **Weekly Challenge:**
  - a model-absent fixture with eligible market offers enters the pool with NULL model fields;
  - market-implied values are never written into model fields;
  - a fixture outside `eligible_competitions` (for example league 2) is excluded at construction and refused at publication;
  - the A3 buckets, 4-3-2 feasibility, D-28 thresholds, credits and settlement are unchanged.
- **Builder, review and submission** work with 0, some and all 9 picks model-absent:
  - per-bucket and whole-portfolio Diski 9 availability follows OD-3, including the worked example;
  - `p_recover_model` and `expected_gross_model` are NULL when they are unavailable;
  - no exception is raised.
- **Historical integrity:** existing snapshots, submissions and settled rounds render and settle identically (fingerprints and stored values unchanged).

### 12.3 Regression strategy
- **Focused new tests:** the model gate, leakage, reconciliation, the pool and publication guards, OD-3 availability, the Your View tiers, and builder, review and submit with missing models.
- **Existing suites run unchanged first:**
  - Goal Model and Screener: `test_goal_model.py`, `test_screener_engine.py`, `test_m53_screener.py`;
  - Challenge: `test_challenge_*`, `test_playtest_refinement.py`, `test_a3_guidance.py`;
  - settlement, scoring, championships and achievements.
  - Changes to expected values are allowed only where 1.1 legitimately changes a domestic estimate, and each is explained in the checkpoint report.
- **The full local suite (about 2,340 tests) and full CI**, not the documentation-only path.
- **PostgreSQL integration** runs on a disposable local cluster only, never a protected database.
- **No provider calls**: stored data and recorded fixtures only.
- **Estimate:** 15–20 h (implementation 10–13, testing 5–7).

### 12.4 Contradictions, blockers and open points

| # | Item | Status / proposal |
|---|---|---|
| 1 | **Hostinger cost basis.** USD 12.64 was the discounted first-month invoice. | **Resolved 27 Nov 2026:** the owner confirmed the renewal forecast of about USD 28.16 a month. That gives forecast infrastructure spend of about USD 53.16 and combined spend of about USD 69.16, recorded in the cost register. |
| 2 | **Threshold scope.** Do the $65 warning and $75 ceiling (F3-D3) cover infrastructure only, or the combined total? | **Resolved 27 Nov 2026:** infrastructure only, unchanged. API-Football is tracked separately as data-provider spend, with combined spend kept visible. No additional expenditure is authorised. |
| 3 | **API-Football expiry 14 Dec (no auto-renewal).** The Free plan has a much lower allowance and restricted seasons, which would block CP2B European development data and any manual refresh after 14 Dec. CP2A needs no provider data. | Owner reminder on 12 Dec. Step B finishes by 9 Dec. |
| 4 | Minimum Market Probability semantics | **Approved 27 Nov 2026 for CP3A, not implemented in CP2A.** Challenge Mode uses the accepted **frozen** consensus probabilities, with no new live freshness test and no refreshed values for a published round. *Original proposal:* All Upcoming shows a fixture when any outcome of the selected market meets the minimum; Challenge Mode filters outcomes, like the bucket filter. At a value above 0, fixtures without fresh consensus are hidden, and the slider says so. |
| 5 | Challenge Mode default OFF replaces today's default (Weekly Challenge when a round is playable) | Approved change; recorded |
| 6 | Removing the existing model threshold slider | Approved removal (OD-4); recorded |
| 7 | Your View tier 3 for frozen Challenge fixtures needs the CP2B fit | Between CP2A and CP2B, tier 4 (consensus) applies. Nothing is deployed in the interval. |
| 8 | Homepage text "previously approved": no earlier copy exists in the repository | Recorded verbatim from the OD-4 instruction (§11). The "brief introductory explanation" wording is to be drafted in CP3A and reviewed at its visual STOP. |

No blocker prevents CP2A once it is authorised.

## 13. CP2A implementation record (27 Nov 2026; formally accepted)

**Scope delivered:** §12.1 items 1–4. No market fitting, dependency, lockfile, European integration, navigation, homepage or slider change.

**Goal Model 1.1** (`src/diski9/screener/goal_model.py`):
- current-season competition rates only (`league_rates`);
- gate: both teams ≥ 2 (`TEAM_MIN`) and the competition ≥ 20 (`COMPETITION_MIN`), with reasons `team_matches_insufficient` and `competition_matches_insufficient`;
- the limited-data warning (`LIMITED_DATA_WARNING`) below 5 matches;
- `GOAL_MODEL_VERSION` "1.1" and its parameter hash `d85a3cea30e6bc9d`;
- `ENGINE_VERSION` 3.1.0, so `screener_results` recompute and supersede and `forecast_snapshots` record under 1.1.

**Goal Model 1.0 reproducibility:**
- the frozen parameters are kept as `PARAMS_1_0`, with an unchanged hash of `463105f660644ebf`, together with `league_rates_1_0`;
- stored 1.0 rows are never rewritten;
- the rounds keep `goal-model-1.0`.
- The Match Lab and methodology text no longer describe a previous-season prior.

**Weekly Challenge** (`challenge/roundsheet.py`, `backend/services/rounds.py`, `backend/jobs/prepare.py`, `cli.py`):
- **model requirement removed:** model-absent fixtures with eligible market offers enter the pool with model probability and Estimated Goals frozen as NULL;
- **`eligible_competitions` at construction:**
  - `build_live_snapshot(..., competitions)` from the CLI;
  - `restrict_competitions` after the scheduler's builder;
- **`eligible_competitions` at publication:** `_publication_problem` refuses foreign competitions, using the new `round_competitions` helper;
- no schema migration.

**Missing-model safety and OD-3** (`challenge/analysis.py`, `challenge/structured.py`, `app/challenge/{components,integration,pages,callbacks,persist}.py`):
- `ModelUnavailable`;
- per-bucket `unavailable` counts, with no partial or substituted products;
- `available()`;
- Diski 9 portfolio and analysis output only with all nine predictions;
- the Your View interim hierarchy (adjusted → Diski 9 → market consensus), with a compact source summary;
- the frozen view shows "No model" instead of an edge or EV;
- the tracker, analysis panel, review, submission and confirmed record are all None-safe;
- unavailable aggregates are stored as NULL.

**Evidence:**
- **Real stored data:** production equals the CP1 C1-2-20 reference on **9,164 domestic fixtures**, with a maximum absolute difference of **8.9e-16** and **0** availability mismatches. The script is a scratch reconciliation using temporary copies; no provider and no protected database were touched.
- **Tests:**
  - `tests/test_goal_model.py` (32): reconciliation; 1.0 replay; competition 19/20 and team 1/2 gates; warning 4/5; no previous-season input;
  - `tests/test_phase8_cp2a.py` (17): OD-3 worked example; 0, some and all missing; hierarchy; pool NULLs; competition limits at construction and publication; builder, analysis, review and submit; frozen view; fingerprints;
  - `tests/backend/test_backend_phase8_cp2a.py` (3, PostgreSQL): NULL storage, NULL submission aggregates, publication refusal.

**Legitimate expected-value changes in existing tests** (each follows from the approved methodology; no assertion was weakened):

| Change | Tests |
|---|---|
| **Version and parameter pins:** Goal Model 1.0 → 1.1, engine 3.0.0 → 3.1.0, `m0` → `competition_min` | `test_challenge_ui`, `test_challenge_engine`, `test_challenge_structured`, `test_championship_scoring`, `test_eight_league_odds`, `test_ui_polish`, `test_ui_edge_refine`, `test_market_value`, `test_form_benchmark`, `test_research_form_score`, `test_m53_screener`, `test_match_lab`, `test_detail_layout` |
| **1.0 tests kept as 1.0 reproducibility tests** (original values still asserted) | `test_goal_model` (research agreement, Villa v Forest worked example), `test_phase8_cp1_research::test_c0_reproduces_production_goal_model` |
| **Zero- or one-match teams are now unavailable, with a reason**, instead of falling back to league averages | `test_m53_screener::test_limited_and_missing_history_states`, `test_match_lab::test_early_season_extra_fixtures_flagged`, `test_app::test_limited_data_warnings` (now checks 1 match → unavailable and 2 matches → the warning) |
| **Unavailability reason renamed** (`league_prior_unavailable` → `competition_matches_insufficient`) | `test_screener_engine` |
| **Fixtures without a model may enter the pool** (model None if and only if Estimated Goals are None) | `test_challenge_ui::test_live_snapshot_reads_database_without_api` |
| **Test data:** the `EXTRA` fixtures' teams get two current-season matches via a shared `give_history` helper, so the value-ranking and frozen-ranking tests still rank modelled fixtures | `test_market_value` (`valued`), `test_match_universe` (`_conflict`) |
| **New rounds publish under `goal-model-1.1`**, so new frozen Your View stamps start with "1.1"; stored 1.0 rounds keep "1.0" | `backend/test_backend_your_view`, `backend/test_backend_refinements` |
| **The publication test double gains `eligible_competitions`** | `backend/test_backend_refinements::_problem` |

**Configuration guard:** `round_competitions` selects through the round's bound schedule join, as `round_config` does, which satisfies `test_config_version_guard`.

**Browser check:** `test_phase8_cp2a::test_browser_builder_with_missing_models` runs the demo builder journey (iPhone 13 viewport, 4 of 9 picks without a model) through the Diski 9 and Your View sources and on to review. It records no page errors and no horizontal overflow, and shows the expected notices.

**Not changed:**
- `tools/phase6c3_quant_regression.py` (a manual regression tool) will now report the new 1.1 parameter hash against its stored baseline. This is expected.
- The research weekly-pool collector runs from its own `research/weekly-pools` branch and is unaffected.

### 13.1 CP2A independent review: closure evidence (27 Nov 2026)

**Status (updated): CP2A formally accepted by the owner on 27 Nov 2026.** Implementation `270ed77` (CI run 168: 2,376 passed, 0 failed, 0 skipped); closure documentation `85092d1` (CI run 169, documentation-only path).

**1. Screener cache prerequisite** (`build_live_snapshot` skips a fixture whose Screener payload is missing, `challenge/roundsheet.py`):

*Coverage*
- A payload is produced for **every** fixture passed to `screener.cache.refresh`, whether or not the model is available. `compute_fixture` always returns a result, and `fixture_estimate` returns an "unavailable" block with a reason rather than nothing.
- **Evidence:**
  - the test-data fixtures `EXTRA` (0 matches) and `PROMOTED_FIX` (1 match) are cached with `available: false` (`test_m53_screener::test_limited_and_missing_history_states`, `test_match_lab::test_early_season_extra_fixtures_flagged`);
  - on a temporary copy of the local development store (as of 16 Nov), 243 of 243 upcoming fixtures received payloads.

*Normal paths cover the pool universe*
- **Scheduler:** every sweep, complete or partial, ends with `scheduler.prepare_screener` (`backend/jobs/refresh.py`, `_screener_step` and `run_refresh`). It refreshes `upcoming_fixture_ids(screener_competitions(), now, now + 21 days)`.
- **CLI:** `refresh-data` (`workflow._screener`) and `screener refresh` (`cli.cmd_screener_refresh`) do the same.
- `screener_competitions()` and `odds_competitions()` are the same eight leagues. The statuses match (`NS`/`TBD` = `UPCOMING_STATUSES`). The 21-day window covers the round window.

*Residual gap*
- A fixture can still be excluded for a missing payload alone, but only if the cache was not refreshed after the fixture was ingested. Examples: an operator runs `ingest` without `refresh-data`, or a fixture arrives after the sweep's Screener step.
- This prerequisite **existed before CP2A** (under Goal Model 1.0 such a fixture was also excluded). It is **not** a model-eligibility rule.
- It is currently **silent**: the snapshot diagnostics do not count it.

*Tests*
- CP2A tests distinguish "payload present, model unavailable" (admitted with NULLs).
- **No test covers "payload missing".**

*Proposed minimal correction (not implemented; awaiting approval)*
- Count `fixtures_without_screener_payload` in the snapshot diagnostics, surfaced in readiness, and add one test.
- No change to eligibility, architecture or provider calls.
- Not required for safety in the normal paths.

**2. Historical quantitative regression** (`tools/phase6c3_quant_regression.py`):
- The tool keeps no stored baseline: each comparison regenerates the baseline at its commit in a worktree.
- At the pre-CP2A commit `7a39d31` it reproduces the accepted A3 fingerprint **`88bcd717deca6c1c9b6bb7773126ac05ad109ca44291f9e700ac3467d047cec4`** (1,473,435 bytes), so the baseline stays reproducible, and nothing was overwritten.
- At `270ed77` the output differs in **exactly one line**: `"params"` changes from `463105f660644ebf` (1.0) to `d85a3cea30e6bc9d` (1.1). Every portfolio, probability, payout, scoring and Poisson-grid value is byte-identical, because the tool's Goal Model inputs are only the parameter hash and the pure `markets()` grid.
- *Proposed compatibility change: **not approved, deferred** (owner, 27 Nov 2026); see §13.2.*

**3. Regression evidence:**
- **CI run 168** (full path: PostgreSQL, real Supabase Auth, browser): **2,376 passed, 0 failed, 0 skipped**, in 29 min 48 s. This is the single complete run after the last fix.
- **Local runs combined several runs:**
  - non-backend: 1,510 passed and 3 failed in one full run; the 3 were test-expectation fixes, and their three files then passed 184 of 184;
  - backend (throwaway PostgreSQL), in a sequential run after all backend fixes: 806 passed, 0 failed, 57 skipped (real Supabase Auth only).
  - Total: 1,513 + 806 + 57 = 2,376, matching CI.
- **Timing-dependent tests:** two Auth tests failed once while two suites ran concurrently on one machine: `test_backend_auth_web::test_privacy_form_rejects_unknown_modes` and `test_acct_records_lock_snapshot`. They passed in isolation (42 of 42), in the sequential run and in CI.

### 13.2 CP2A formal acceptance and closure decisions (27 Nov 2026)

**Accepted by the owner:**
- the CP2A implementation (`270ed77`, CI run 168: 2,376 passed, 0 failed, 0 skipped, 1,787.75 s);
- the model reconciliation;
- historical integrity;
- the eligibility changes;
- the OD-3 probability sources;
- the regression evidence.

**Goal Model 1.1 is the accepted application model baseline.** It has **not** been deployed to production or any hosted environment: hosted deployment remains with Phase 6 and Phase 10.

**Closure refinement: missing Screener payload diagnostic (approved; implemented).**
- `build_live_snapshot` keeps its existing rule: a fixture with no Screener cache payload is excluded, and eligibility and publication are unchanged. It now **counts** such fixtures in the snapshot diagnostics as `fixtures_without_screener_payload`.
- That count is separate from `fixtures_without_model` (payload present, no independent prediction), and those fixtures stay eligible.
- **Visible to the operator:**
  - `round readiness` prints the with/without-model counts and, when the count is above zero, a warning line naming the offline `diski9 screener-refresh` remedy;
  - the JSON output carries it under `pool_diagnostics`;
  - the scheduler's readiness verdict line adds `no_payload=<n>`.
- No automatic refresh, retry, provider call, cache architecture, migration or dependency was added.
- *Validation note:* the first CI run of this refinement (run 170, `a2852f4`) failed 10 tests: 2,368 passed, 10 failed. In every case a readiness test double in `tests/test_prepare_week.py` lacked the `diagnostics` field that the real `PublicationReadiness` always carries. The double was corrected; production code is unchanged.
- *Validation note:* the next run (171, `05d3fef`) passed 2,377 and failed 1. The CP2A browser journey (`test_browser_builder_with_missing_models`) read the review notice after a fixed 400 ms pause, before the slower CI runner had rendered it. The test now waits for the expected review and source notices (up to 30 s); it passed 3 of 3 times locally. Test-only change; production code is unchanged.

**Historical quantitative regression tool: compatibility change deferred (not approved).** `tools/phase6c3_quant_regression.py` is unchanged.
- The accepted Goal Model 1.0 baseline remains reproducible at its original commit (fingerprint `88bcd717deca6c1c9b6bb7773126ac05ad109ca44291f9e700ac3467d047cec4`).
- Goal Model 1.1 **deliberately** has a different settings fingerprint (`d85a3cea30e6bc9d` against `463105f660644ebf`).
- All portfolio, probability, payout, scoring and Poisson-grid values were byte-identical apart from that fingerprint.
- The tool must **not** silently substitute the historical fingerprint for the active one.
- No historical baseline is overwritten or regenerated with Goal Model 1.1.
- A version-aware comparison may be considered separately if ever needed.

**CP3A homepage refinement (approved; record only, implemented in CP3A):**
- **What:** a single prominent **football-themed decorative icon** to the left of the two headline lines, "Think you know football?" and "Put your skills to the test!".
- **Look:** clean and modern, consistent with the Diski 9 identity, preferably in the existing teal accent. It should not look like a separate brand logo.
- **Layout:** responsive sizing and alignment on desktop and mobile.
- **How:** reuse the existing icon and SVG capabilities, with no animation, design framework or dependency.
- The owner approved the illustrative concept, not a final asset.
- All other homepage wording, layout, How to Play behaviour and Portfolio Build functionality is unchanged.

**Learn: future educational resources (recorded; not MVP commitments).**
- Downloadable PDF guides, worked examples, probability cheat sheets and research summaries.
- Embedded YouTube videos from the owner's Diski 9 channel, linked to topics.
- Recommended books, papers, websites and football-analytics resources.
- Content that grows with user feedback and the channel.
- **Relationship:** YouTube = discover, Learn = understand, Match Lab = apply, Weekly Challenge = practise.
- **Placement:**
  - core lightweight Learn content in CP3B, unchanged;
  - YouTube integration in Phase 11 and ongoing, subject to approval;
  - downloadable resources and recommended reading as future enhancements, timing to be decided.
- No CMS, resource management, PDF generation or video hosting is introduced.
- Register: [`../product/future_enhancements.md`](../product/future_enhancements.md).

**Next (superseded 27 Nov 2026):** CP2A was fully accepted and closed, CP2B was split, and CP2B.1 was authorised (§14). The European Step B verification stays bounded to 3–9 Dec 2026 (≤ 25 counted attempts) and is not brought forward.

## 14. CP2B.1 implementation record: market-implied model (27 Nov 2026; formally accepted by the owner, §15.1)

**Scope (authorised 27 Nov 2026):** the production market-implied model on existing domestic data, the NumPy/SciPy dependencies, on-demand fitting with bounded reuse, source-aware Your View identity, the complete OD-3 Your View hierarchy and the minimum Match Lab integration for States A/B/C. **Not in scope and not done:** CP2B.2 European integration, provider requests, refresh activation, migrations, protected databases, deployment, CP3A/CP3B/CP4.

### 14.1 What was built

- **Dependencies.** `numpy>=2.5.5,<3` and `scipy>=1.18.1,<2` moved from the `dev` group to runtime dependencies. `uv lock` changed only those entries: the locked versions stay **numpy 2.5.5** and **scipy 1.18.1**, and no other package moved. Both are imported **lazily** at the first fit, so application start-up does not load them.
- **`screener/market_fit.py` (new).** The smallest production adaptation:
  - calls the accepted prototype's `fit` **unchanged** (`research/market_implied_xg.py`; its docstring now notes the production reuse);
  - adds the R-3 input rule, rejection of non-converged fits (CP1 report §7), the quality bands and the identity and reuse layer;
  - displays fitted probabilities through the production Poisson function `goal_model.markets`.
  - **Live inputs** (`live_fit`): from the display consensus already loaded for the Match Lab, only markets that are `fresh` now, Challenge-eligible and priced by ≥ 3 independent groups.
  - **Frozen inputs** (`frozen_fit`): only from the round snapshot's outcomes. Each market must be complete, priced by ≥ 3 groups and observed no more than 24 h **before the snapshot time** (never judged against today). No live odds are ever used.
  - **Statuses:** `good` (≤ 2 pp), `approximate` (≤ 4 pp) or `rejected`, with a reason. The reasons are `no_odds`, `missing_1x2`, `missing_goals_market`, `insufficient_groups`, `stale`, `invalid_input`, `not_converged`, `not_identified`, `at_boundary`, `poor_fit`, `optimisation_failure` and `error`. A raised exception becomes `error` (State C), never a crash.
  - **Identity:** SHA-256 of a **methodology fingerprint** (fit version, bounds, start points, thresholds, markets, minimum groups and maximum age), the context (live or frozen), the fixture and the exact input probabilities at full float precision.
  - **Reuse:** an in-process LRU of 512 entries (a few hundred bytes each), thread-safe, holding rejected fits too. No persistence, background job or new infrastructure.
- **States A/B/C** (`app/lab.py`, `app/lab_context.py`):
  - **A, independent model available:** always used. No fit is attempted.
  - **B, a reliable fit:** attached as `r["_starting_point"]`. Model fields are never touched.
  - **C, neither:** shows the reason.
  - **Live context:** fits from the latest fresh consensus.
  - **Frozen context:** every round fixture opened from the Weekly Challenge uses only its snapshot. Frozen estimated goals give State A; otherwise the frozen fit gives State B, or State C. The live model is no longer shown in the frozen context for a fixture frozen without one.
- **Match Lab (minimum functional integration):**
  - "Starting point: Diski 9 Goal Model / Market-implied Model" above Estimated Goals;
  - State B tiles with fitted probabilities labelled as fitted, the good or approximate fit note, and the caveat that a fit shows representation, not predictive accuracy;
  - a separate **"Bookmaker consensus (actual)" / "Market-implied Model (fitted)"** table;
  - **no edge or EV**, including Your View's value check, for State B;
  - State C shows the reason, keeps the research information, and offers no adjustments.
  - Existing components and styles are reused, with five small CSS rules on existing tokens. No navigation, homepage, slider, icon or Learn work.
- **Source-aware Your View identity:**
  - **State A stamp unchanged:** `"<version>|<fixture>|<home>|<away>"`, so existing adjustments stay valid.
  - **State B stamp:** `"mi1.0:<12-hex input identity>|<fixture>|<home>|<away>"`. It never equals a State A stamp, the other context's stamp, or a stamp from different prices.
  - **Server side:** `your_view.frozen_context` and `_resolve` compute the frozen market stamp from the stored snapshot. The existing format check already accepts it, and it is stored in the existing `model_context` text, so **no migration**.
  - **Lazy loading:** `saved_round_fixtures` lets the account load fit only the matches with a saved Your View, never the pool.
  - **Guest adoption** uses the same live stamp.
- **Visible explanations (no silent reset).** When stored numbers no longer match, the Match Lab header says why:
  - the model has no prediction now;
  - the model now has one;
  - the bookmaker prices changed;
  - the Goal Model version changed;
  - the estimated goals changed;
  - no starting point exists.
  - The earlier numbers are never reinterpreted. Adjusting again starts from the current starting point.
  - Account copies keep the stored stamp under `_was` so that the explanation also appears for signed-in participants.
- **Complete OD-3 hierarchy** (`challenge/analysis.py`): Your View is valid adjustment → Diski 9 → **frozen market-implied** → actual frozen consensus.
  - The fitted probabilities travel as an explicit `implied` mapping (`pages.implied_for`), fitted only for **selected** model-absent picks.
  - The **Market** and **Diski 9** sources never use them, and Diski 9 keeps the CP2A availability rules.
  - **Source summary:** for example "Your View: 2 your adjustment · 5 Diski 9 · 1 market-implied · 1 market consensus". Unadjusted fallbacks are never shown as "You".
  - Portfolio mathematics, credits and submission rules are unchanged.
  - Market-only fixtures still get no edge or EV in the frozen view (`frozen_market_value` returns None).
  - Eligibility never depends on a fit: pool construction does not call `market_fit`.

### 14.2 Evidence

- **Reconciliation with the accepted CP1 fits** (`docs/research/phase8_cp1/market_fits.csv`, all 131 qualifying snapshots):
  - rates bit-identical (maximum difference **0**; tolerance 1e-9 goals);
  - 101 good and 29 approximate, as CP1;
  - the one CP1 non-converged fit is **rejected** (`not_converged`), as CP1 recommended;
  - fitted probabilities through `goal_model.markets` differ from the prototype grid by at most **7.4e-13** (tolerance 1e-9: grid truncation below 1e-12 plus floating-point differences between CPUs).
  - Synthetic round trips recover the generating rates to 1e-4.
- **Goal Model 1.1 unchanged:** no Goal Model file changed, and the existing reconciliation and version tests pass. The 9,164-fixture reconciliation was not repeated because independent model calculations are unchanged.
- **Focused tests:**
  - `tests/test_phase8_cp2b1.py`, 37 tests including one browser test:
    - reconciliation;
    - quality bands at 2 and 4 pp;
    - every gating branch;
    - exceptions;
    - live and frozen input rules (groups, freshness, an observation after the snapshot, incomplete markets);
    - historical snapshots unaffected by present age;
    - frozen fits unaffected by live odds and snapshots unchanged;
    - reuse, invalidation (input, context, fixture, methodology) and the cache bound;
    - no fitting from lists or pools;
    - eligibility without fits;
    - States A/B/C;
    - every adjustment transition;
    - the complete hierarchy with mixed sources.
  - `tests/backend/test_backend_phase8_cp2b1.py`, PostgreSQL: the server-side frozen market stamp, Your View save/read, State C refusal and the unchanged stored snapshot.
- **CP2A tests updated (legitimate behaviour extension):** the interim hierarchy counts now include `implied`, and the tracker and browser source notes assert the exact tier counts. With the demo snapshot, model-absent picks now show "market-implied" where a reliable frozen fit exists. No assertion was weakened.
- **Browser (desktop 1280 px):**
  - State B source label, the separate consensus and fitted table, no value check;
  - an adjustment to 2.50 from the market-implied start kept across B → A → B navigation;
  - State C reason, with no adjustments.
  - The CP2A mobile builder journey now checks the mixed-source Your View note.
  - Condition-based waits only.

### 14.3 Performance and dependencies (local; preliminary, not hosted guarantees)

| Measure | CP2B.1 (local) | CP1 research (§3, CP1-5) |
|---|---|---|
| Installed size: numpy, scipy and their bundled libraries | 179 MiB (numpy 34, numpy.libs 23, scipy 92, scipy.libs 30) | about 171 MiB |
| Application start-up | unchanged: `import diski9.app` loads neither library (about 0.55–0.68 s, 66 MiB peak RSS in both runs) | — |
| First fit in a process (includes the lazy imports) | 0.4–0.6 s, +51 MiB peak RSS per worker | about +50 MiB per worker |
| Warm new fit | 200 synthetic fits: median 20.7, p90 30.7, max 40.8 ms (CP1 snapshots: median 20.4, p90 26.3 ms) | about 19 ms |
| Reused fit (cache hit) | median about 17 µs, p99 78 µs | — |
| Cache memory | ≤ 512 entries of a few hundred bytes (about 0.5 KiB pickled) | — |

The +51 MiB applies once per worker that actually fits, against the existing VPS assumptions (Phase 6 F3). No infrastructure change, upgrade or spending is implied. Hosted validation stays with the hosted acceptance checkpoint (§9.4).

### 14.4 Limitations and deviations

- **Frozen context change:** a Weekly Challenge fixture frozen **without** independent estimated goals now opens in the frozen context (State B or C) instead of falling back to the live Match Lab. A fixture frozen **with** them now uses the frozen context even when the live model is currently unavailable. Both follow OD-2 (frozen inputs only).
- **State A stamps** keep their Phase 6C.3 format (version, fixture, rounded estimated goals). A Goal Model parameter change is always a new version (maintenance policy), and a version change already invalidates the stamp.
- **Fits are per process:** each worker has its own LRU, so a cold worker fits again on first use. That is deterministic and cheap.
- **List views** show no market-implied estimated goals, by design. This is recorded in the deferred register.
- The in-app methodology text and the broader Match Lab education stay for CP3B.

### 14.5 Effort

- **CP2B.1 actual:** about 1.5 h of active implementation and testing in this session, against the combined CP2B estimate of 15–21 h. The estimate is retained for planning.
- **CP2B.2 remaining estimate:** about 4–6 h of European work plus its tests, as planned, once authorised after Step B.

## 15. CP2B.1 acceptance, revised MVP scope and final navigation decisions (owner, 27 Nov 2026)

Agreed by the owner after review with ChatGPT; recorded with the updated Master Roadmap of 27 Nov 2026. **Where this section differs from earlier sections, it governs.**

### 15.1 CP2B.1 formally accepted and closed

- **Accepted:** the implementation, testing and CI evidence (`7c7cf22`, CI run 173: 2,416 passed, 0 failed, 0 skipped, 1,811.52 s). No further production change is authorised for CP2B.1.
- **Independent Goal Model adjustment identity: kept as it is** (decision on the closure question A1).
  - The State A stamp stays `"<version>|<fixture>|<home>|<away>"`. No new identity mechanism is introduced, so historical saved adjustments stay valid.
  - The frozen Weekly Challenge path compares the stamp **without** its version field (`app/challenge/integration.py`, `personal_probabilities`). This behaviour predates CP2B.1 (Phase 6B.1 and 6C.3) and is retained for compatibility. Frozen adjustments are stored under a round-specific key, and a round's frozen estimated goals and model version never change, so a frozen stamp cannot refer to another model version.
  - The live (All Upcoming) path compares the whole stamp, including the Goal Model version.
  - **Requirement (recorded in [`../methodology.md`](../methodology.md) §8 and [`../model_changelog.md`](../model_changelog.md)):** any change to Goal Model parameters or methodology must come with a **new Goal Model version**. That version change is what invalidates live adjustments made against the old model.
  - **The stricter market-implied identity is retained:** it covers the methodology fingerprint, the live or frozen context, the fixture and the exact input probabilities.
  - **Remaining limitations (transparent):**
    - a parameter change made **without** a version bump, whose rounded estimated goals do not change, would keep an existing live adjustment. Policy and the per-version hash tests prevent this; the code does not enforce it;
    - movements below 0.005 goals keep an adjustment by design, because adjustments are deltas on the **rounded** baseline and the result is identical.
- **Frozen market data completeness (closure question A2): confirmed complete, no defect.**
  - `build_live_snapshot` freezes every outcome of every Challenge-eligible market, including outcomes outside the A3 bands.
  - `snapshot_rows` stores all of them (`eligible`/`bucket` flags), and `load_snapshot` rebuilds them exactly.
  - Evidence: `tests/backend/test_backend_rounds.py` (stored offers equal snapshot outcomes, exact float round trip, ineligible outcomes kept) and the CP2B.1 PostgreSQL test, which fits from the reloaded snapshot.
  - The frozen fit never reads live data.

### 15.2 Domestic Weekly Challenge design confirmed (frozen snapshot architecture retained)

The owner considered dynamic pricing and submission-time analytical snapshots and **explicitly retained the existing frozen snapshot architecture.** Unchanged:
- the eight domestic competitions;
- the Friday–Tuesday half-open window [Fri 00:00 UTC, Tue 00:00 UTC);
- publication Friday 08:00 SAST;
- the common deadline 15 minutes before the earliest eligible kickoff;
- the A3 eligibility and probability bands;
- nine distinct fixtures (4 Foundation, 3 Balanced, 2 Challenger);
- 100 virtual credits and the accumulator allocations;
- submission, replacement, settlement, correction and void rules;
- the ten-valid-round championship;
- recovery-gated points and the leaderboard rules;
- the six badges and three profile levels (Beginner, Semi-Pro, Pro).

Frozen at publication: market odds, market probabilities, bucket classifications and independent model estimates. Weekly Challenge market-implied Estimated Goals come **only** from the frozen snapshot.

**No** dynamic repricing, dynamic bucket classification or submission-time pricing redesign. The seven-day window (Options B and C of the window research) and extended domestic midweek coverage are **closed** for the current scope.

### 15.3 European football: analysis only (replaces any European competitive role)

- **Champions League and Europa League main-stage fixtures are included for analysis only.** This is an intended MVP feature, subject to the technical verification of §15.6, and is delivered by CP2B.2.
- **European fixtures never take part in:** portfolio construction or submission, Weekly Challenge eligibility, championship points, leaderboards, badges or profile progression, competitive settlement or virtual-credit payouts. No European championship, schedule, rewards system or competitive portfolio architecture is built.
- **Filtering:** main stage only. Qualifying rounds and the Conference League stay excluded.
- **Display:** a dedicated, analysis-only European fixture list with the available market odds and probabilities.
- **Analysis:**
  - no independent Goal Model estimate;
  - Match Lab uses the **latest** market data;
  - market-implied Estimated Goals are calculated on demand where a reliable fit exists (State B), otherwise State C;
  - Your View is available from a reliable market-implied baseline;
  - **no** edge or EV from market-implied estimates;
  - no freezing of European market data.
- **European Bonus Challenges** are moved to the future enhancements register, with no committed date. They are reconsidered only if participant demand justifies the complexity.

### 15.4 Final navigation and UI decisions (supersede OD-4's Challenge Mode toggle and Appendix C's Match Lab picker)

- **Tabs (unchanged):** Portfolio Build, Match Lab, My Challenge, Leaderboards, Learn.
- **Portfolio Build** is the single primary entry point for fixture selection. **The Challenge Mode toggle is removed.**
  - It keeps the agreed homepage wording ("Think you know football? / Put your skills to the test! / 9 picks. 100 virtual credits. One challenge. / Free to play. No real money. Just football."), with one prominent football icon beside the two headline lines, in the existing visual language and without animation or new dependencies.
  - **Two-card homepage (approved direction):**
    - **Domestic Weekly Challenge (teal):** the championship, round and challenge status, and a **Build domestic portfolio** action that opens the domestic challenge fixture list (construction plus detailed analysis).
    - **European Match Analysis (gold):** identifies the Champions League and Europa League, with an **Analyse European matches** action that opens an analysis-only list inside Portfolio Build. It states clearly that European fixtures are not part of the Weekly Challenge.
    - **No non-functional European feature is exposed before CP2B.2 is accepted.**
  - Existing fixture-list components and all approved domestic functionality are kept: filters, market selection, probability filtering, bucket selection, tracking, review, submission, replacement, withdrawal and guest adoption.
- **Match Lab:**
  - detailed analysis of the fixture selected in Portfolio Build. **No competition or fixture selectors**, and no duplicate selection;
  - opened from the tab: it restores the last selected fixture if its context is still valid, otherwise shows an empty state pointing to Portfolio Build;
  - returning to Portfolio Build preserves the originating list, filters, selections, draft and valid adjustments.
- **Frozen / latest toggle ("Use latest available data")**, only for fixtures opened from a published Weekly Challenge with a valid frozen snapshot. It does not depend on whether an independent model exists.
  - **Off (default):**
    - frozen odds and probabilities;
    - the frozen independent model or a reliable frozen market-implied model;
    - the actual snapshot publication timestamp and a note that current prices and estimates may differ;
    - frozen Your View.
  - **On:**
    - latest market and analytical data with their timestamps;
    - clearly marked research only;
    - never changes the competitive portfolio, accepted odds, buckets or frozen baseline.
  - Frozen and latest Your View stay separate. Switching back restores the valid frozen adjustments, and nothing is silently transferred between baselines.
  - European and other non-challenge fixtures use latest data only, with no toggle and no frozen disclaimer.
  - **Inputs are never mixed:** when latest data is unavailable or stale, the latest view says so, falls back to State C or the stale-data display it already uses, and never substitutes frozen inputs.
- **Analytical states:**
  - A/B/C are retained and determined from the applicable frozen or latest context;
  - the source is shown above Estimated Goals;
  - all probability-source, Your View, edge and EV rules are unchanged;
  - European fixtures use States B and C only.
- **Snapshot transparency:**
  - unobtrusive frozen-snapshot messaging on the domestic fixture list and in the frozen Match Lab context, using stored timestamps and never hard-coded days. It explains that odds, probabilities and model estimates were fixed at publication for consistent competitive conditions;
  - latest-data views show their observation or calculation time and never imply real-time bookmaker prices.

### 15.5 International breaks and domestic research access

- **Data-driven opening rules are retained.** There is no international-break calendar, manual championship pause or extra schedule.
- **Confirmed from the implementation (window research, 27 Nov 2026):**
  - an insufficient pool cannot be published (publication guard; publication is operator-run);
  - the draft lapses (reported as `lapsed`) and is never assigned;
  - championship slots are taken only at publication (CH-02);
  - there are no streak badges;
  - preparation resumes automatically for the next week.
- **Gap (for CP3A):** with no new round, the challenge view can show the previous round's "Round locked" message. CP3A adds explicit messaging for the upcoming, unavailable, open, locked and settling states.
- **Domestic research access (decided, §15.8):** a compact **Research only** toggle inside the domestic card replaces the proposed secondary link. Research stays available all week.

### 15.6 European provider verification: revised protocol (not executed; needs separate approval)

- **When:** Monday **7 Dec 2026**, provisionally 08:00 SAST (06:00 UTC). It covers Champions League matchday 6 (8–9 Dec) and Europa League matchday 6 (10 Dec).
- **Scope:** technical verification for **European Match Analysis**. A3 bucket distribution, minimum competition counts and European portfolio feasibility are no longer assessed.
- **Requests:** planning allowance about **6 counted requests**; **hard maximum 12** counted attempts, including pagination, retries and failures:
  - `/status` before and after (quota-free);
  - 2 × `/fixtures` (league 2 and league 3, season 2026: matchday 6 kickoffs, statuses and stage labels; cached identifiers and stage list reused);
  - `/odds` for each competition, expected 2 pages each;
  - the rest as an allowance for an extra page or a retry;
  - use the smallest sufficient number.
- **Assessed with production code** (`fixture_consensus`, `challenge_eligible`, `screener.market_fit`):
  - main-stage coverage;
  - bookmaker and independent-group depth;
  - completeness across 1X2, BTTS and Over/Under 2.5;
  - freshness;
  - reliable-fit quality (good, approximate or rejected, with reasons);
  - pagination and counted consumption.
  - The report also gives a recommended future centralised refresh frequency.
- **Not planned:** a Friday capture, close-to-kickoff captures, a recurring schedule or subscription changes. CP3A and CP3B do not wait for this verification.
- **Supersedes** the request table and timing in Appendix B. Appendix B's isolation and safeguard rules still apply.

### 15.7 Revised Phase 8 sequence and estimates

1. CP2B.1 formal closure: **accepted** (§15.1).
2. **CP3A:** Portfolio Build, navigation and context management.
3. **CP3B:** Match Lab presentation, education and Learn.
4. European provider verification, 7 Dec (separately approved).
5. **CP2B.2:** European Match Analysis integration, subject to the verification.
6. **CP4:** final Phase 8 integration, regression and acceptance.

| Checkpoint | Agreed planning estimate | Reassessed against §15 | Why |
|---|---|---|---|
| CP3A | 14–20 h | **19–26 h** (§15.8) | The toggle removal saves time, but the frozen/latest toggle, Match Lab tab restore and empty state, two-card homepage, status messaging and research access add some (16–22 h); ML-01 as CP3A-4B adds 2–3 h; the Research only toggle adds about 1 h over the link it replaces. |
| CP3B | 14–20 h | **14–20 h** | The States A/B/C mechanics already exist from CP2B.1. |
| CP2B.2 | 6–9 h | **7–10 h** (corrected, §15.8) | The 6–9 h already covered the European data work and showing European fixtures in a list and in Match Lab. Only the gold card and separating them into their own analysis-only list (reusing the research list) are new, about +1 h. The earlier +2 h partly double-counted the list. |
| CP4 | 8–12 h | **8–12 h** | — |
| **Total remaining** | 42–61 h | **48–68 h** (§15.8) | Planning estimates, not commitments. |

**Master Roadmap (unchanged in sequence):** complete Phase 8 → Phase 9 (Lucy and LiveKit) → resume outstanding Phase 6 infrastructure and operations → Phase 10 (MVP deployment and initial private Beta) → extended private Beta and consolidation → Phase 11 (public launch and YouTube). Infrastructure acceptance gates, security requirements, protected-database restrictions, the personal-Mac migration, the operational backlog and deferred enhancements are all preserved. Commercialisation stays outside the committed roadmap.

### 15.8 CP3A plan approval and refinements (owner, 27 Nov 2026)

The owner approved the CP3A plan ([`phase8_cp3a_plan.md`](phase8_cp3a_plan.md)) and its five decisions, with these refinements.

- **D1: competitive selection controls.**
  - Hidden whenever Match Lab shows latest data, which is research only.
  - Switching back to frozen restores them and the valid frozen Your View.
  - The existing status and deadline restrictions still apply.
- **D2: domestic research access.**
  - The secondary text link is **rejected**. A compact **Research only** toggle sits inside the domestic card: the label, switch and information icon are adjacent and grouped on the left, never at the far right.
  - **OFF:** "Build domestic portfolio", the published challenge list, frozen data and competitive functionality.
  - **ON:** "Analyse domestic matches", the upcoming domestic research list, latest data and no competitive functionality.
  - Selections, filters, drafts and valid adjustments are preserved when switching. Research is available all week.
  - The default when no challenge is available is to be confirmed at CP3A-2. The recommendation is in plan §6.
  - It is a local control, not the old global Challenge Mode toggle.
- **D3: status wording.**

  | State | Message |
  |---|---|
  | Upcoming | "Next challenge expected to open at the scheduled date and time, subject to fixture availability." |
  | Unavailable | "No Weekly Challenge available this week. You can still research upcoming matches." |
  | Open | "Entries close at the displayed deadline." |
  | Locked | "Entries closed. Awaiting match results." |
  | Settling | "Results are being settled." |

  - Stored dates and times are used.
  - A reason is given only when verified.
  - No message implies that matches are already in progress after entries lock.
- **D4: ML-01 included** as the separate focused checkpoint **CP3A-4B**:
  - a regression test first;
  - the smallest sufficient correction;
  - historical compatibility preserved;
  - no broad refactor.
- **D5: the European card stays fully hidden** until CP2B.2 is accepted:
  - no "coming soon" and no dead button;
  - registry presence alone does not expose it;
  - no feature-flag framework.
- **Safeguards C1–C4:**
  - **C1:** the frozen/latest toggle's visibility depends on the valid **originating** snapshot, so it stays visible in latest mode;
  - **C2:** Match Lab restoration keeps the fixture, list, context, round and snapshot identity, and fails safely otherwise;
  - **C3:** guest **and** signed-in journeys are tested (browser and account persistence);
  - **C4:** Match Lab has no selectors, restores the last valid fixture or shows an empty state, and returning keeps the list, filters, page, selections, drafts and adjustments.
- **Tab names (owner, 27 Nov 2026):**
  - Learn is renamed **Training Ground** and Leaderboards **Leaderboard**, and the two swap positions. The order is now Portfolio Build, Match Lab, My Challenge, Training Ground, Leaderboard;
  - all functionality is kept: the approved Learn content and future enhancements, and the leaderboards, championship standings and history;
  - the routes `/learn` and `/leaderboards` and the internal identifiers are unchanged;
  - "Learn" and "Leaderboards" elsewhere in this record mean these tabs.
- **Checkpoints:** CP3A-1 routes and navigation; CP3A-2 homepage, domestic card, research access and status; CP3A-3 Match Lab navigation and state; CP3A-4 frozen/latest toggle and isolation; CP3A-4B ML-01; CP3A-5 integration, browser, full CI and docs. Each is reviewed and accepted separately.
- **CI frequency (owner, 27 Nov 2026):**
  - CP3A-1 to CP3A-4: focused local tests, regressions, lint, formatting and browser checks, committed with `[skip ci]`;
  - full CI at CP3A-4B and CP3A-5;
  - intermediate acceptance is not CP3A acceptance;
  - the workflow and assertions are unchanged.
- **Estimates (planning, not commitments):**

  | Checkpoint | Estimate | Note |
  |---|---|---|
  | CP3A | **19–26 h** | 16–22 h, plus ML-01 2–3 h, plus about 1 h for the Research only toggle over the link it replaces |
  | CP3B | 14–20 h | |
  | CP2B.2 | **7–10 h**, corrected from 8–11 h | See below |
  | CP4 | 8–12 h | |
  | **Total remaining Phase 8** | **48–68 h** | |

  **Why CP2B.2 is 7–10 h:**
  - the original 6–9 h (the European share of CP2B) already covered the registry entries, the stage allowlist, the neutral-final rule, ingestion and showing European fixtures in a list and in Match Lab;
  - §15.4 replaced "European fixtures in the shared list" with a separate analysis-only list and a gold card;
  - the list reuses the research list built in CP3A-2, filtered to competitions 2 and 3, so the new work is the card and the filtering, about +1 h;
  - the earlier +2 h partly counted the list twice;
  - nothing in CP2B.2 is also counted in CP3A or CP3B.

### 15.9 CP3A-1 acceptance and Research only defaults (owner, 27 Nov 2026)

- **CP3A-1 formally accepted:**
  - implementation `e7c2aae` and navigation naming `951a33a`, both independently verified by ChatGPT;
  - CI run 174 (successful: PostgreSQL, real Supabase Auth, browser tests, migration checks, lint and formatting) validates the **pre-CP3A-1 baseline**, not the new navigation;
  - the reported local testing and focused re-runs are accepted as proportionate evidence;
  - full cumulative CI remains deferred to CP3A-4B.
- **Outstanding items kept:**
  - direct Match Lab deep-link fixture restoration (CP3A-3);
  - Training Ground content (CP3B);
  - legacy acceptance script routes (CP3A-5);
  - signed-in participant browser acceptance (CP3A-5).
- **Estimates accepted:** CP3A 19–26 h (including ML-01), CP3B 14–20 h, CP2B.2 7–10 h, CP4 8–12 h; Phase 8 planning baseline 48–68 h before deducting completed work. The CP2B.2 correction is accepted.
- **Research only initial defaults** (no session choice yet):
  - OFF for an open, locked or settling challenge;
  - ON for an upcoming or unavailable one.
  - These are initial values, not continuous overrides. An explicit change is kept for the browser session, including Match Lab and back. There is no account-level preference or new persistence layer.
  - An unavailable challenge never exposes invalid competitive functionality to honour a preference.
  - Locked and settling challenges stay viewable with frozen data; entry restrictions are unchanged.
- **CP3A-2 authorised** (implemented; plan §10.3).

### 15.10 CP3A-2 closure refinements (owner, 27 Nov 2026)

- **Homepage, in this order:**
  1. "Think you know football?"
  2. "Put your skills to the test!"
  3. "Analyse upcoming football matches, compare probabilities and develop your own predictions. Put your skills into practice by participating in the Weekly Challenge."
  4. The Domestic Weekly Challenge card.
  5. "100 Credits. 9 Picks. 1 Challenge."
  - The old tagline and the "Free to play…" footnote are removed. The builder's "Virtual credits only · no real money" disclosure stays.
- **Card:**
  - full content width;
  - no technical round code and no separate deadline or expected-time fields, since the status sentence carries them;
  - championship name and progress, fixture window and status are kept.
  - With CP2B.2, two equal cards side by side on wide screens, stacked on mobile; no space is reserved now.
- **Main action, Research only OFF:**

  | Challenge | Button |
  |---|---|
  | Open | Build domestic portfolio |
  | Locked, settling | View domestic challenge |
  | Upcoming, unavailable | View challenge information |

  With Research only ON: "Analyse domestic matches". This is wording only; entry restrictions are unchanged.
- **Locked builder notice:** "Entries are closed for this Weekly Challenge. You can still view the published fixtures or switch to Research only to analyse upcoming matches." The demonstration invitation and button are removed here only; the demonstration round itself is unchanged.
- **How to play** is collapsed by default, with its content unchanged.
- **Technical checks:**
  - **A. Minimum Market Probability:** the research list's slider is still the pre-OD-4 *minimum model probability* threshold, disabled under kickoff ranking. The approved filter (consensus, independent of ranking, default 0, no model threshold; §11 OD-4, Appendix row 4) was approved for CP3A but never implemented. Replacing it changes the ranking filter (`screener/rank.py`), the edge and EV eligible-outcome rule (`best_edge`/`best_ev`) and the frozen challenge ordering, and the existing threshold semantics are pinned in 14 test files. This is beyond a narrow correction, so it is **reported for owner approval** rather than changed (proposal: CP3A-3, with the filters moving into Portfolio Build, about 2–3 h).
  - **B. Goal Model wording:** the "Goal Model 1.0" labels were outdated application wording, not historical data.
    - The research-list legend, column tooltip and footer now read the current version from the code (1.1).
    - The builder labels, which can describe a round frozen under an earlier version, and the glossary now say "the Diski 9 Goal Model".
    - The methodology changelog's historical 1.0 entry and the stored data are unchanged.
  - **C. Championship stream:** the card now reuses `championships.stream_of_round` (the round's own `development`, `beta` or `official` stream). With no round, it uses the weekend schedule's series. An official stream that has not started is simply not shown. Official challenges are not enabled.
  - **D. Schedule failure:** an unreadable schedule now gives "Challenge information is temporarily unavailable. You can still research upcoming matches." (Research only ON). "No Weekly Challenge available this week" appears only when the schedule was read and its publication time passed without a published round.

### 15.11 CP3A-2 acceptance and CP3A-3 (owner, 27 Nov 2026)

- **CP3A-2 formally accepted:**
  - implementation `2bd1e4f` and closure refinements `5d63f7a`;
  - accepted items: the final homepage design and wording, the full-width domestic card, the Research only defaults and session preference, the button wording, status and snapshot messaging, How to play collapsed, and the Goal Model wording, championship stream and schedule-failure corrections;
  - the final regression results (534 passed, 0 failed, 10 Auth-related skips) are accepted as proportionate evidence;
  - ChatGPT reviewed the commits and screenshots but did not run the tests;
  - full local testing and CI remain deferred to CP3A-4B;
  - the domestic homepage is final for the MVP: no further cosmetic redesign unless a functional or responsive issue requires it.
- **CP3A-3 authorised and implemented** (plan §10.4):
  - Portfolio Build as the single selection entry point, the simplified Match Lab, originating context, direct links and restoration;
  - the **Minimum Market Probability filter**, carried forward with owner approval and confirmed within the approved OD-4 decision;
  - read-only locked and settling access;
  - the footer model wording.
- **Estimates:**
  - the filter restores work counted in the original CP3A estimate but omitted from the rebuilt step list;
  - CP3A-3 5–7 h, CP3A 21–29 h, Phase 8 planning baseline 50–71 h, before deducting completed work. Planning estimates, not commitments.
- **CP3A-3 closure refinements (owner, 27 Nov 2026; plan §10.5):**
  - the snapshot-resolution race found in independent review is corrected: each Match Lab resolution uses one published round-view and snapshot pair (`ChallengeService.published_pair()`), with a round-identity check that fails safely;
  - the Match Lab market selector (1X2, BTTS, Over/Under 2.5) is approved as a product decision;
  - slider spacing and locked-card readability corrected;
  - carried to CP3A-4: All Upcoming Fixtures wording in the Match Lab, frozen versus latest timestamps, compact frozen-data source information for locked and settling analysis, and the frozen/latest toggle.

## Appendix B. CP1-7 Step B: controlled provider verification plan (**timing and request table superseded by §15.6**, 27 Nov 2026; safeguards still apply)

**Hard ceiling: 25 chargeable requests.** Every attempt counts toward it: pagination, retries and failed requests. `/status` is quota-free (§7) and is not counted, but is used as an independent check.

**Cached first:**
- The git-ignored research store `data/research_crossleague.sqlite` (built 16 Nov 2026, 67 requests) already holds the Champions League (`league=2`) and Europa League (`league=3`) for seasons 2022–2026.
- It includes 2026/27 stage labels: four qualifying rounds, including the August "Play-offs", and "League Stage - 1…8". Matchdays 5–8 were still not started when it was built (72 fixtures per competition).
- It holds **no** European odds.
- So **no `/leagues` discovery requests are needed**, because the identifiers, season and stage labels are known.

**Authorised window: 3–9 Dec 2026.** No chargeable request outside it, and none during documentation checkpoints.

**Window:**
- Champions League matchday 6 is 8–9 Dec 2026 (18 fixtures); Europa League matchday 6 is 10 Dec (18 fixtures).
- Pre-match odds are normally published only days before kickoff. **Planned execution within the authorised 3–9 Dec window:** first pass about 3–6 Dec, second pass about 24–48 h before each competition's fixtures.
- Both passes fall before the subscription end on 14 Dec.
- If the plan does not renew, or the window is missed, the next opportunity is matchday 7 (19–21 Jan 2027).

| # | Request | Purpose | Max requests |
|---|---|---|---|
| 0 | `/status` before (quota-free) | Record the counter baseline | 0 |
| 1–2 | `/fixtures?league=2&season=2026`, `/fixtures?league=3&season=2026` | Confirm the identifiers, season and current stage labels (league phase, no knockout labels yet), and that qualifying rounds are identifiable and excluded; refresh matchday 5 statuses | 2 |
| 3–12 | `/odds?league=2&season=2026` and `league=3`, all pages (first pass, ~5–7 days before matchday 6) | Main-stage odds coverage; 1X2 (bet 1), BTTS (bet 8) and Over/Under 2.5 (bet 5); independent bookmaker groups per fixture; `update` timestamps; pagination consistency (`paging.total`) | ≤ 10 (≤ 5 pages each; expected 2 each) |
| 13–18 | The same odds requests, second pass (~24–48 h before kickoff) | Freshness and depth close to kickoff, which is the state the consensus rule actually sees | ≤ 6 (≤ 3 pages each) |
| — | Reserve | Retries, or an unexpected extra page | 7 |
| — | `/status` after (quota-free) | Reconcile the counter against the local count | 0 |
| | **Total** | | **≤ 25** (expected about 10–12) |

**Execution safeguards:**
- **Hard stop:** a local counter refuses request 26. A rate-limit or error response does not trigger an automatic retry beyond the reserve.
- **Isolation:** raw responses are saved to a git-ignored directory and written only to a git-ignored research store. No protected database, no production football store and no scheduler are involved. Refresh stays disabled.
- **Analysis reuses production code:** `odds.consensus` for the ≥ 3 bookmaker-group and ≤ 24 h rules, `challenge_eligible`, and the CP1 market-fit prototype. No new methodology.

**Report:**
- coverage per fixture and market;
- group depth;
- freshness;
- the share of fixtures that would reach state B or state C;
- pagination behaviour;
- request counts before and after;
- any limitation, including "insufficient evidence" if odds are not yet published.

**Ongoing request consumption (reconciled estimate):**
- **Earlier estimates differed in scope:**
  - CP0: 9–12 per sweep, for **three** competitions including the Conference League.
  - CP0 refinement: 3–4, for the **Champions League alone**.
  - CP1: "+4–8", where the lower bound wrongly allowed only 2 per competition.
- **Consistent figure:** each competition costs 1 fixtures request plus 1–3 odds pages (10 fixtures per page; a league-phase matchday has 18), so **3–4 requests per competition per refresh, or 6–8 for both.**
- **Cadence:**
  - European fixtures are midweek, so they do **not** need to join every domestic sweep.
  - Proposed: refresh each European competition only when it has a fixture within the next 7 days, at most twice a day, plus one fixtures-only request after the matchday for statuses.
  - **Post-match results and status** (needed for display, statuses and the next stage's fixtures): 1 fixtures request per competition the morning after each matchday, plus 1 confirmation request the following day. That is about **4 a week** for both.
- **Total:** about 7 × 2 × 8 pre-match (≈ 112) + about 4 post-match ≈ **116 requests in a European week** at most, about 17 a day, or **0.2% of 7,500**.
  - Weeks without European fixtures cost 0.
- **Knockout rounds** (8 ties per leg) need 1 odds page each.
- **The existing domestic sweep** (about 22 requests each) is unchanged.
- **Hosted refresh stays inactive until Phase 6 resumes.** In development, European data is refreshed manually under the existing request budget and caps.

## Appendix A. Screener and Portfolio Build functionality mapping (approved in principle by OD-4)

Inventory taken from the code on 27 Nov 2026. "WC" means Challenge Mode ON and "AU" means Challenge Mode OFF (All Upcoming Fixtures).

| Existing functionality (location) | Proposed location in Portfolio Build | Universe | Change needed | Preserved? |
|---|---|---|---|---|
| Universe toggle `universe` (`app/app.py:387`) | **Challenge Mode** switch above the filter bar | Both | Relabelled; **default OFF (AU)** by OD-4 | Yes (relabelled) |
| Market `market` (402) and builder `f-market` | One market control in the shared bar | Both | Merge; one default (1X2) | Yes (consolidated) |
| Leagues `leagues` (416) and builder `f-league` | One multi-select in the shared bar | Both (AU adds European competitions) | Merge on competition id | Yes (consolidated) |
| Date range `dates` (434) and builder `f-date` (single day) | Date range in the shared bar; the WC default covers the round window | Both | The builder's single day becomes a range (a range can still be one day) | Yes (consolidated) |
| Rank by `direction`: kickoff, model probability, edge, EV (446) | "Sort / rank" in the shared bar | Both (edge and EV only where a model exists) | Label model-dependent ranks "(Diski 9 model)" | Yes |
| Minimum model probability `threshold` (464) | — | — | **Removed by owner decision OD-4.** Replaced by **Minimum Market Probability** (actual consensus; frozen in Challenge Mode; default 0) in the shared bar | **Owner-approved removal** |
| Sort headers (1081) | AU table headers | AU | — | Yes |
| Est. goals, model probability columns, Market / Edge / EV cell | AU table | AU | Market-only fixtures show "—" plus a "Market only" pill; no fitting in the list | Yes |
| Market probability ranking (CP1 requirement) | Rank by "Market probability (consensus)" | Both | **New option** from the existing margin-adjusted consensus; no fitting | Added |
| Pager (`prev`/`next`, `page`) and builder pager (`fxpg`) | One pager per renderer, unchanged | Both | — | Yes |
| Bucket filter `f-bucket` (A/B/C, A3) | WC filter row | WC | — | Yes |
| Team search `f-search` | Shared bar | Both | Extended to AU (cheap; it is a text filter) | Yes (extended) |
| "Available only" `f-avail` | WC filter row | WC | — | Yes |
| Fixture cards with outcome pick buttons (Mkt, D9, You) | WC list | WC | D9 shows "—" when the model is absent | Yes |
| Tracker (remove, clear, review), risk panel, save status | WC side or bottom panel | WC | — | Yes |
| Probability source (Market / Diski 9 / Your View) `T("source")` | WC tracker header | WC | OD-3 behaviour | Yes |
| Choose matches / Portfolio analysis view | WC | WC | — | Yes |
| Review, submit, replace, withdraw, confirmation modals | WC step 2 (Build / Review stepper kept) | WC | — | Yes |
| Guest-work adoption after sign-in | Unchanged | WC | — | Yes |
| Frozen status strip and frozen note | WC header | WC | — | Yes |
| "Your pick" marker in the WC table | WC cards (already shown as the selected state) | WC | — | Yes |
| Match Lab beneath the list (`selected` → `update_detail`) | **Match Lab tab** (`/lab?fixture=`), opened from any row or card | Both | Panel moved to its own route; context kept | Yes (moved) |
| Methodology section on `/` (`app/methodology.py:254`) | **Learn** tab | — | Moved | Yes (moved) |

**Cannot be preserved without extra complexity:** none identified. **Approved by OD-4:**
- the date range, which allows a single date;
- the WC cards and AU table both reused;
- removal of the model threshold.

**Main risks:**
- callbacks keyed to `path == "/"` (9 sites);
- outputs written by several callbacks (`lab-store`, `ch-session`, `selected`, `universe`, `ch-rendered`);
- the wildcard-output rule (`tests/test_callback_wildcard_outputs.py`);
- the performance comments in `refresh_list` and `refresh_buttons`.

**Mitigation:**
- keep both renderers and the existing stores;
- change routing in one place;
- run the existing tests first, then update the route and label tests;
- take browser journeys at 3 widths.

## Appendix C. Navigation and layout wireframes (structural; updated for OD-4)

**Desktop: Portfolio Build, Challenge Mode ON**
```
┌───────────────────────────────────────────────────────────────────────────┐
│ DISKI 9  [Portfolio Build] [Match Lab] [My Challenge] [Leaderboards] [Learn]   Account │
├───────────────────────────────────────────────────────────────────────────┤
│ Think you know football? Put your skills to the test!                      │
│ 9 picks. 100 virtual credits. One challenge.  (one-line explanation)       │
│ Free to play. No real money. Just football.                                │
│ ▸ How to Play (collapsed)                                                  │
│ Challenge Mode [●ON]   Round 48 · closes Fri 13:45 · frozen odds           │
│ Leagues [All▾] Market [1X2▾] Team [____] Dates [Sat–Sun] Sort [Kickoff▾]   │
│ Minimum Market Probability ──○──────── 0%           ▸ Advanced             │
│ Buckets [A Foundation][B Balanced][C Challenger]  ☐ Available only         │
├──────────────────────────────────────────────┬────────────────────────────┤
│ Fixture cards (10/page)                      │ Tracker A 2/4 B 1/3 C 0/2  │
│  Arsenal v Spurs  Sat 18:30  [1][X][2]        │ Source [Market|Diski 9|You]│
│   Mkt 52% · D9 49% · You —   Match Lab →      │ "D9: 2 of 9 unavailable"   │
│ ‹ 1 2 3 ›                                     │ [Clear]       [Review →]   │
└──────────────────────────────────────────────┴────────────────────────────┘
```

**Challenge Mode OFF (default):** the same introduction, How to Play and filter bar (no bucket row, no tracker), and the table at full width:
```
│ Kickoff | League | Home | Away | Est. goals | 1 | X | 2 | Market / Edge     │
│ Tue 21:00 | UCL | Inter | PSG | — [Market only] | — | — | — | Mkt 48/27/25 → │
```

**Match Lab**
```
│ ← Back to Portfolio Build    Fixture [ Search / choose ▾ grouped by competition, date ] │
│ Inter v PSG · UCL League Stage 6 · Tue 21:00                                │
│ Starting point: Market-implied Model   (or: Diski 9 Goal Model)            │
│ Estimated Goals 1.42 – 1.18                                                │
│ [Probabilities] [Your View] [Statistics] [How probabilities are calculated]│
```

**My Challenge** · `[Current] [History] [Rewards]`. **Leaderboards** · `[Weekly] [Championship]`. **Learn** · expandable topics.

**Mobile (390 px):**
- the tabs become a horizontally scrollable strip;
- the introduction shrinks to two lines;
- the filters collapse to "Filters (n) ▾", with the slider kept visible;
- in Challenge Mode, the tracker becomes a sticky bottom bar.

### 15.12 CP3A-3 acceptance and CP3A-4 (owner, 27 Nov 2026)

- **CP3A-3 formally accepted** after ChatGPT's independent review: implementation `4e08e71`, closure `1648381`.
- **Intermittent browser test** (`test_ui_edge_refine.py::test_browser_outcome_colours_section_d_and_sliders`): one failure in the closure regression run, three successful isolated reruns; suspected, unconfirmed CPU contention from concurrent screenshot jobs. Carried forward for explicit verification at CP3A-4B; screenshot jobs are not run alongside the regression suite.
- **CP3A-4 authorised and implemented** (plan §10.6): the "Use latest available data" toggle for challenge-origin matches, context and Your View isolation, competitive mutation protection, per-context source and time information, and the display-only published-pair correction.
- **CP3A-4 closure refinements (owner, 27 Nov 2026; plan §10.7):** the bookmaker reference follows the analytical context (frozen: snapshot values only, never latest prices); the supplementary latest-data statistics are disclosed in Section B of the frozen analysis; source information left-aligned. The stale-event investigation found the screenshot inconsistency to be a pre-response capture, confirmed that competitive selections and Your View cannot cross contexts, and found one minor defect (a toggle switch lost when a market change overlapped it), corrected with owner approval in `lab_want` with regression tests. The toggle also inherits the existing ML-01 race: the CP3A-4B ML-01 work must cover it, verify both recorded intermittent browser tests (investigating whether either is ML-01) and complete the full suite and CI, including real Supabase Auth coverage.

### 15.13 CP3A-4 acceptance and CP3A-4B (owner, 28 Nov 2026)

- **CP3A-4 formally accepted** after ChatGPT's independent review: `57d6bc9`, `8af420f`, `fb1873d`.
- **CP3A-4B authorised and implemented** (plan §10.8): ML-01 corrected at its causes (a rebuild's mount call no longer acts as an edit; Your View edits run one at a time; a moved slider is not written back; store revision marker; no persistence or architecture change), regression and delayed-response browser coverage, both intermittent browser tests investigated (the slider test's cause established and corrected; the CP2B.1 test's not conclusively established, its known mechanisms corrected), the full local suite and full CI including real Supabase Auth.
- **ML-01 backlog item (6C.5 Stage G, G-3): resolved in CP3A-4B.**
- **Cumulative local verification (CP3A-1 to CP3A-4B), one clean run:** disposable PostgreSQL 16, a real local Supabase Auth server (GoTrue v2.198.0, the CI version) on a disposable auth database, browser tooling required, the football API pointed at a closed port: **2513 collected, 2513 passed, 0 failed, 0 skipped, 0 errors** (38 min 11 s); lint and formatting clean; migrations upgrade, re-upgrade, check, downgrade to base and upgrade on a fresh disposable database.
- **Full GitHub CI (cumulative CP3A gate):** run #175, run ID 46098815977, job `checks` 140836319929, commit `1c68238`, conclusion **success** (32 min 50 s). Lint, formatting, competition-schema migrations from an empty database, a real Supabase Auth server (official image), PostgreSQL 17, pinned Playwright/Chromium and the full suite: **2513 passed, 0 failed, 0 skipped**, 2 warnings (31 min 23 s). The previously skipped real Supabase Auth tests ran. The 2 warnings are one `SyntaxWarning` (an unescaped `\/` in a browser-test JavaScript string, `tests/test_app.py`, added in CP3A-3): harmless; a one-line fix is proposed for CP3A-5.
- **Repeated runs with four CPUs saturated (corrected code):** slider test 10/10 (pre-fix code: 6 of 10 failed), CP2B.1 test 10/10, delayed-response test 5/5, Your View persistence journey 5/5.

### 15.14 CP3A-4B acceptance and CP3A-5 (owner, 28 Nov 2026)

- **CP3A-4B formally accepted** after ChatGPT's independent code review and verification of GitHub CI: implementation `1c68238819cdde16cc4b5750604481bcf13665c7`, documentation `d06efac`.
- **Accepted baseline:** CI run #175 (run ID 46098815977, job `checks` 140836319929), independently verified: **2513 passed, 0 failed, 0 skipped**, real Supabase Auth, PostgreSQL 17, pinned Playwright/Chromium. The full local suite (2513/2513, one clean run) and the saturated-CPU repetitions are Claude-reported.
- **ML-01 closed as resolved.** Not to be reopened without new evidence.
- **Residual uncertainty (accepted by the owner):** the precise cause of the second intermittent browser test (`test_phase8_cp2b1.py::test_browser_match_lab_states_and_adjustments`) is not conclusively established; both identified mechanisms are corrected and it passed 10/10 under load. Monitored during CP3A-5 final regression only; no indefinite investigation unless it recurs or new evidence identifies a defect.
- **Carried into CP3A-5:** the one-line correction of the `SyntaxWarning` (unescaped `\/` in a browser-test JavaScript string, `tests/test_app.py`), authorised without changing the regular expression's behaviour.
- **CP3A-5 authorised** (plan §10.9): final integration and acceptance of CP3A-1 to CP3A-4B, the legacy acceptance script routes, guest and signed-in browser journeys at 390, 768 and 1280 px on disposable PostgreSQL and a real local Supabase Auth server, the challenge lifecycle and research integration, responsive evidence, the full local suite and full CI. An integration checkpoint, not feature development.
- **Documentation correction:** `docs/product/future_enhancements.md` (the register cited in §10) was emptied by mistake in `d382aa4`; restored from `7c7cf22` with the items that commit intended to add, and ML-01 marked resolved.
- **CP3A-5 implemented** (plan §10.9): no application code changed. One permanent integrated acceptance test on real PostgreSQL and a real local Supabase Auth server (guest at 390, 768 and 1280 px; guest-to-account adoption; signed-in frozen/latest Your View, Match Lab selection, review, submission, My Challenge, withdrawal; a second device at 390 and 768 px; locked and unavailable rounds); legacy acceptance script routes; the warning fix; screenshots (`docs/screenshots/phase8_cp3a5/`).
- **Cumulative local verification (CP3A-1 to CP3A-5), one clean run** (Claude-reported): disposable PostgreSQL 16, real local Supabase Auth (GoTrue v2.198.0) on a disposable auth database, browser tooling required, the football API pointed at a closed port: **2514 collected, 2514 passed, 0 failed, 0 skipped, 0 errors, 0 warnings** (42 min 41 s); lint and formatting clean. +1 test against the CP3A-4B baseline (2513): the new integrated acceptance test. The `SyntaxWarning` no longer appears. Both previously intermittent browser tests (`test_ui_edge_refine.py::test_browser_outcome_colours_section_d_and_sliders`, `test_phase8_cp2b1.py::test_browser_match_lab_states_and_adjustments`) passed; no recurrence.
- **CI run #177 — failed (kept as history).** Run ID 46110855431, job `checks` 140873839797, commit `dddc5f4`: 1 failed, 2513 passed (test step 33 min 45 s); every other gate passed, the new CP3A-5 test and both previously intermittent tests passed, no `SyntaxWarning`. Failure: `tests/test_f2_backup_restore.py::test_restore_refuses_the_live_store_and_every_alias` (Phase 6 F2): the live store's `-wal`/`-shm` disappeared between the test's snapshots. **Root cause (test only):** the test opened its WAL consumer inline (`make_engine(...).connect().close()`) and never disposed of the engine; the garbage collector can free it at any moment, its last SQLite connection then closes and SQLite deletes `-wal`/`-shm`. The production restore refuses before any file operation. **Evidence:** a standalone probe shows the files present after the connection closes and deleted after `gc.collect()`; forcing a collection inside each refusal reproduces the exact CI assertion with the old test and passes with the corrected one. **Correction** (owner-authorised test maintenance, not a resumption of Phase 6): `26428ee` holds the engine for the whole test and disposes of it in `finally`; assertions unchanged. F2 tests: 95 passed.
- **CI run #178 — failed (kept as history).** Run ID 46127119195, job `checks` 140924071261, commit `26428ee`: 1 failed, 2513 passed (34 min 01 s); the corrected F2 test passed. Failure: `tests/test_phase8_cp3a1.py::test_browser_navigation_at_three_widths` timed out waiting for the pick total to survive the Match Lab round trip. **Root cause (test only):** after the demo pick the script waited a fixed 300 ms and for `networkidle` (which returns at once on a loaded page), so a slow runner recorded the total before the pick's response (`0/9`); the builder correctly showed `1/9` after the round trip, so the wait for `0/9` could never succeed. **Evidence:** 9 instrumented runs (27 width passes, with and without full CPU load) recorded `1/9`; with 800 ms delayed responses the old test recorded `0/9` and the builder showed `1/9` on return (the pick was never lost). **Correction** (owner-authorised): `e3d77f9` waits for the expected `1/9` before recording it; assertions unchanged. Verified by running the real test with 800 ms delayed responses (passes) and with a simulated lost pick (fails at the survival wait, so genuine loss is still detected); focused tests (CP3A-1, CP3A-2, CP3A-3, challenge state): 69 passed.
- **Future enhancements register reconciled** line by line against its last intact version (`7c7cf22`, 155 lines; now 170): every earlier line is present unchanged except the two ML-01 lines, deliberately struck through and marked resolved in CP3A-4B; additions are only the restoration note, European Bonus Challenges (a future enhancement, §15.3) and a "considered and closed for the current scope" list (dynamic pricing and submission-time snapshots, the seven-day window and extended midweek coverage, §15.2; listed as closed rather than deferred because §15.2 rejects them). Both release dependencies (Official championship scheduling; administration device migration) and every other deferred item are unchanged; nothing else was removed, changed or marked complete.
- **Outstanding UI correction for CP3B** (owner-approved deferral; plan §10.9.2): at 390 px the Your View value box can clip the last character of a signed value (`+0.30` shown as `+0.3`); presentation only (value, calculations and persistence verified correct).
- **CI run #179 — success (the CP3A-5 CI gate).** Run ID 46131672124, job `checks` 140937979204, commit `e3d77f9`: lint, formatting, competition-schema migrations from an empty database, a real Supabase Auth server (official image), PostgreSQL 17, pinned Playwright/Chromium and the full suite: **2514 passed, 0 failed, 0 skipped, no pytest warnings** (test step 33 min 34 s; job 34 min 59 s). Against the CP3A-4B baseline (2513 passed, 2 warnings): +1 test (the CP3A-5 integrated acceptance test) and the `SyntaxWarning` gone. The only warnings in the job log are Node.js deprecation notices from the runner's tooling, outside pytest. CI #177 and #178 remain on record as failed runs (above).
- **Status at implementation:** CP3A-5 implemented and verified; awaiting ChatGPT's independent review and owner acceptance. CP3B not started.

### 15.15 CP3A formally accepted and closed; CP3A-R reassessment authorised (owner, 28 Nov 2026)

- **CP3A-5 formally accepted** after ChatGPT's independent review; **CP3A is closed in its entirety** (CP3A-1 to CP3A-5 all formally accepted). Accepted checkpoints are not reopened without new evidence.
- **Accepted testing baseline:** CI run #179 (run ID 46131672124, job 140937979204), tested commit `e3d77f9`, documentation `6b8acb7`: **2514 passed, 0 failed, 0 skipped, 0 pytest warnings**, test step 33 min 34 s; independently verified by ChatGPT. Supersedes #175. CI #177 and #178 stay on record as failed runs with their causes and test-only corrections (§15.14).
- ML-01 remains closed as resolved. Previously accepted limitations and deferrals stay on record: the 390 px Your View clipping (CP3B), the unconfirmed cause of the CP2B.1 intermittent test, legacy scripts syntax-checked only, performance not re-measured, hosted infrastructure and Beta acceptance open.
- **CP3A-R authorised:** a coordinated, read-only product simplification and technical reassessment of twelve items (latest pricing, dynamic buckets, irrevocable submissions, rolling Friday–Sunday entry, removing the frozen/latest toggle, per-entry submission records, Goal Model 96/12 vs 90/18 sensitivity, removing Research only, an automatic weekday/weekend experience, a restricted fixture window, Friday–Sunday vs Friday–Monday coverage, a two-card homepage). Research, source inspection, historical analysis and isolated research scripts only; **no production change is authorised.**
- **Reopened for investigation (historical rejections preserved):** dynamic pricing, dynamic bucket classification and submission-time analytical snapshots were rejected on 27 Nov 2026 (§15.2, register P8-FROZEN). That decision stands until the owner decides otherwise; the proposals are **under investigation, not approved**. Findings: [`phase8_cp3ar_reassessment.md`](phase8_cp3ar_reassessment.md).
- **CP3A-R reassessment delivered (28 Nov 2026; under review, not accepted):** [`phase8_cp3ar_reassessment.md`](phase8_cp3ar_reassessment.md). In summary:
  - today's common deadline falls on Friday evening in every opened week;
  - recommended for Beta: a Saturday–Sunday universe with the frozen snapshot (Option S), irrevocable submissions, removal of the Research only and frozen/latest toggles, an automatic weekday/weekend experience, a rolling 7-day research list and a two-card homepage;
  - rolling Friday–Sunday entry with daily price editions (Option R) is feasible but deferred;
  - Goal Model 1.1 retained (the 18/90 configuration made 1X2 log loss worse by +0.0038). Decision register: reassessment §J.
- **Revised sequence:** CP3A-R reassessment → ChatGPT review and owner decisions → implement only approved CP3A-R items → CP3B → CP2B.2 → CP4 → Phase 9. A Phase 8 product scope freeze follows the agreed CP3A-R scope. Phase 6 remains paused.

### 15.16 CP3A-R owner decisions and CP3A-R.1 (owner, 28 Nov 2026)

- **ChatGPT reviewed the CP3A-R reassessment** (`539b4de`). The owner accepted its direction except the Beta recommendation: **flexible Friday–Sunday participation is a core MVP requirement.** Option S is not pursued.
- **Approved requirements** (register P8-CP3AR1; not yet authorised for implementation):
  - rolling Friday–Sunday entry over a Friday–Sunday universe (no Monday fixtures);
  - Friday 08:00 SAST opening (starting assumption) and the 15-minute buffer;
  - latest available eligible pricing and dynamic A3 buckets;
  - irrevocable single submissions with editable drafts;
  - immutable submission-time analytical records, **including Your View**;
  - no new per-entry operator refund or correction; existing round-level controls kept.
- **Goal Model 1.1 retained** (`k_s` 12, `k_t` 96). The 18/90 configuration is rejected and item 7 is closed.
- **UX directions approved:**
  - Research only and frozen/latest toggles removed;
  - automatic experience;
  - "Home" tab;
  - two-card homepage, side by side on desktop and stacked on small screens;
  - Training Ground, My Challenge and Leaderboard available all week;
  - European football research only.
  - Card wording, lifecycle messages and the research window still need design approval.
- **Privacy direction (reconfirmed):** current-round competitor selections and provisional competitive performance stay private until the round has completed settlement and results are published. Participants always see their own portfolio.
- **CP3A-R.1 authorised:** a tightly scoped architecture refinement covering:
  - Architecture R (immutable price editions) against L (latest pricing with immutable individual submissions);
  - pricing, freshness and confirmation methodology;
  - Sunday cutoff;
  - research window;
  - homepage matrix;
  - implementation plan.
  
  Research and documentation only. Findings: [`phase8_cp3ar1_refinement.md`](phase8_cp3ar1_refinement.md).
- **Sequence:** CP3A-R.1 → ChatGPT review → owner approval of architecture, methodology, scope and acceptance criteria → **MVP Weekly Challenge scope freeze** → CP3A-R implementation → CP3B → CP2B.2 → CP4 → Master Roadmap. Phase 6 remains paused.
- **CP3A-R.1 delivered** (under review, not accepted). Recommendations:
  - Architecture **R**, implemented as a snapshot ("edition") per successful weekend sweep;
  - a fixed Sunday 14:00 SAST entry close;
  - freshness of provider ≤ 24 h plus our observation ≤ 6 h;
  - 3-hourly weekend refresh;
  - a value-digest re-review;
  - `submission_views` for Your View records;
  - a rolling 7-day research list;
  - implementation R1–R5, 66–90 h active.
  
  Decision register: refinement §12.

### 15.17 CP3A-R.1 owner decisions and final technical clarifications (owner, 28 Nov 2026)

- **ChatGPT reviewed CP3A-R.1** (`09e403d`). The owner **approved D1 (Architecture R: immutable price editions), D6 (fixed Sunday 14:00 SAST deadline) and D7 (rolling 7-day research window without a date picker).** D2–D5 and D8–D14 are supported subject to the clarifications.
- **Final technical clarifications** (refinement §14, which governs):
  - **Refresh:** 3-hourly competitive refresh through the whole entry window, overnight included (Friday 06:15 to Sunday 12:15 SAST, 19 sweeps), stopping at Sunday 14:00. Peak rolling 24 h about 265 requests, within the unchanged caps.
  - **Confirmation:** validates against one immutable PostgreSQL edition. The writer and confirmation coordinate through the round row lock (`FOR NO KEY UPDATE` against `FOR SHARE`). Existing foreign keys are kept.
  - **Freshness:** genuine freshness from the oldest contributing observation and provider timestamps stored per offer, checked at the actual time.
  - **Review fingerprint:** a deterministic fingerprint over the participant's nine selections at display precision, including analytical identity and Your View.
  - **Your View:** carry-forward rules (±0.20 estimated goals; source or version change not applied); `submission_views` records.
  - **Universe:** edition 1 is the authoritative universe.
  - **Time reference:** `clock_timestamp()` at insert is the authoritative submission time, and settlement V3 is entry-level for v4.
  - **Transition:** dormant v4 code until a separately authorised immediate activation (A3 pattern). One additive migration in R2.
  - **Countdown:** included in R4 as optional.
- **Estimates:** CP3A-R implementation 72–99 h (was 66–90); remaining Phase 8 103–143 h (was 97–134).
- **Operational validation obligations** (not research checkpoints):
  - edition build time and storage (R2, R5);
  - multi-league weekend and Sunday odds coverage, PSL reliability, request use and actual Sunday feasibility (first supervised hosted weekend, separately authorised);
  - European coverage (CP2B.2, 7 Dec verification).
  
  The Goal Model proxy is not verified market feasibility.
- **Status:** awaiting ChatGPT's review and explicit owner authorisation to commence R1. On acceptance, the core Weekly Challenge requirements (register P8-SCOPE) are frozen for MVP. Phase 6 remains paused.


### 15.18 CP3A-R.1 accepted and closed; scope frozen; R1 Rolling Challenge Lifecycle (owner, 28 Nov 2026)

**Decisions recorded** (register P8-CP3AR1-CLOSE, P8-YV, P8-CD, P8-SCOPE, P8-R1)
- ChatGPT independently reviewed `d404b13` and refinement §14. The owner **formally accepted CP3A-R.1 and closed it**: Architecture R and its pricing methodology, the fixed Sunday 14:00 SAST deadline, the rolling seven-day research window and every remaining CP3A-R.1 register decision, with the qualifications below.
- **Your View (P8-YV) supersedes the §14.5 carry-forward table and the ±0.20 threshold.** Saved absolute personal estimated goals are preserved and never moved with the baseline; the latest baseline is shown separately with a notice; revise or reset are voluntary; provenance is frozen at confirmation. Implemented in R3, not R1. The estimate is unchanged for now: the simpler rule removes the threshold logic but adds provenance of the baseline at the last explicit revision; R3 will report a revised figure only if the technical work materially differs.
- **Countdown (P8-CD):** #79A8FF / #2DD4BF / #F2B84B, amber below two hours, browser-side minute updates; final visual acceptance in R4; not a release blocker.
- **Core MVP scope frozen (P8-SCOPE).** A product scope freeze only: it does not activate the new methodology in any hosted database. Discretionary enhancements go to the future enhancements register.
- **Implementation safeguards** (refinement §14.12) added to the R2, R3 and activation acceptance criteria: timestamps decide freshness; full-precision accepted values derived on the server; tests proving copied values match the authoritative edition; activation before the relevant draft is created, with no future-dated framework.

**R1 implementation** (no schema migration; dormant in hosted environments)
- **Selection by rules version.** New module `backend/services/rolling.py`: `ROLLING_RULES_VERSION = "rolling/v1"`, the reference schedule v4 rules (window Friday 00:00 to Monday 00:00 SAST; publication Friday 08:00 SAST; `publish_rule["entry_close"]` Sunday 14:00 SAST; 15-minute buffer), `entry_close()` (first close weekday and time at or after the window start), `closed_fixtures()`. Every other rules version (`settle/v1`: all historical rounds and schedule v1–v3) keeps its original behaviour. No hosted schedule row uses `rolling/v1`; tests create such rows on their own schedule codes in disposable databases only.
- **Publication** (`rounds._evaluate_publication`): a rolling round's `deadline_at` is the fixed entry close (validated inside the window and in the future; a missing or malformed rule refuses publication). Historical rounds keep earliest kickoff minus the buffer. The settlement cutoff of a rolling round is never earlier than `entry close + settle_cutoff_hours` (relevant only if every fixture kicked off more than 48 h before the close; historical rounds unchanged). Publication stays manual.
- **Entry close** reuses the existing checks unchanged: `_check_open` (`clock_timestamp()` after the locks) and the `submission_deadline_guard` trigger against `deadline_at`. `lock_round` runs at the close as today; its validity join is unchanged.
- **Fixture cutoff** (`entries._check_fixture_cutoffs`): at confirmation, after the locks, every selected fixture's kickoff in the round's snapshot must be later than `clock_timestamp()` + the schedule's `deadline_buffer_minutes` (15); otherwise `FixtureClosed` (code `fixture_closed`, listing the fixtures) and nothing is written. The draft is never altered. The database-level per-selection trigger belongs to R2.
- **One irrevocable final submission** (`entries.confirm_entry`, `withdraw_entry`): for rolling rounds any existing submission, or a `replace=True` request, raises `SubmissionFinal` (code `submission_final`); withdrawal is refused the same way. A retried request with the same idempotency key still returns the stored entry. Drafts remain editable before submission. Historical rounds keep replace, withdraw and re-entry.
- **Entry-level V3** (`settlement.compute`): for rolling rounds the V3 reference of each leg is that entry's `submissions.submitted_at`. The round-level verdict of a fixture is resolved at the earliest submission time among the entries that selected it; each entry with a later submission time is re-resolved at its own time (the rest of `resolve_fixture` does not depend on the reference). A leg whose verdict differs from the round-level verdict records `entry_rule` in its stored legs, and My Challenge shows "Void: the match started (or was moved) before your portfolio was submitted". Alerts from the per-entry resolutions are merged by fingerprint. Historical rounds: unchanged code path (round deadline), unchanged stored legs (no new key), so re-settlement writes nothing new.
- **Provisional privacy** (`leaderboards.weekly_board`): for a rolling round in the locked or settling phase without a published score set, the board contains only the viewer's own row (no position, no aggregate counts; guests and non-entrants see none), flagged `private_until_published`. Published (final or under-review) results and every historical board are unchanged. Reopening shows the last published results, as before.

**Known limitations (to be closed in R2 or later, as planned)**
- `submitted_at` is still `transaction_timestamp()` (the database trigger); the R2 trigger sets `clock_timestamp()` at insert for rolling rounds. The service check already uses `clock_timestamp()` after the locks, so the difference is bounded by the lock wait (`lock_timeout`), far inside the 15-minute buffer.
- Results are imported only after the lock (unchanged). Entry-level V3 therefore relies on provider schedule evidence (moved kickoffs), audited operator actual-kickoff corrections and any status recorded before a submission. Because the service refuses fixtures within 15 minutes of their snapshot kickoff, only a kickoff brought forward can reach V3 for a rolling entry, and that is caught by the schedule branch.
- Drafts can still be saved after the final submission (they have no effect on the immutable entry); the participant experience for rolling rounds is R4.
- No interface changes in R1 (R4).

**R1 tests** (disposable PostgreSQL 16 cluster, database `diski9_r1_test`; no protected database)

| Command | Result |
|---|---|
| `uv run pytest -q tests/test_phase8_r1_rolling.py tests/backend/test_backend_phase8_r1.py` | **27 passed** (8 pure, 19 PostgreSQL) |
| Focused regression of every module changed (23 files: entries, concurrency, rounds, locked entry, settlement, settlement ops and security, corrections, participant results, weekly results, scenarios, championship corrections, schedule display, resolution and binding, A3 activation, integrity, history, CP3A-5, settle rules and entry, plus the R1 files), `-p no:randomly` | **358 passed, 1 skipped** (`test_backend_phase8_cp3a5.py:569`, needs a real Supabase Auth server, as in the accepted baseline), 0 failed, 353 s |
| `tests/test_config_version_guard.py tests/test_ci_change_scope.py tests/test_prepare_week.py tests/test_refresh_slots.py` | 80 passed |
| `uv run ruff check src tests`; `uv run ruff format --check src tests` | clean |

- **Coverage:** SAST/UTC boundaries, Friday–Sunday membership and Monday exclusion, Friday 08:00 SAST publication target, Sunday 14:00 SAST close (every week of 2027), the cutoff boundary (exactly 15 minutes refused), rolling publication against the common deadline, fail-safe publication (bad rule, past close), binding through schedule resolution, editable drafts, fixture-cutoff refusal with nothing written, irrevocability (resubmission, replacement, withdrawal, edited draft), idempotent retry, four concurrent confirmations (exactly one stored), participant and round isolation, the close checked after a held round lock, lock at the close, historical replace and withdraw, entry-level V3 (early entry valid; later entry void only on matches started for it, with `V3-started` and `V3-rescheduled`; different times on the same fixture), historical round-level V3, settlement rerun idempotence, provisional privacy (own row, guests and non-entrants, historical board unchanged) and publication through finalisation.
- **No existing test was changed or weakened.** `tests/backend/settle_helpers.py` gained an optional `rules_version` argument (default `settle/v1`).
- **Not run (by the agreed strategy):** the full local suite and full CI (intermediate full CI after R2; full suite and CI at R5).
- **Not done:** no schema migration, no provider request, no protected or hosted database access, no hosted activation, no new dependency, no deployment.
- **Status:** R1 complete, awaiting ChatGPT's independent review and owner acceptance. R2 not started. Phase 6 remains paused.

### 15.19 R1 independent review and targeted refinements (owner, 28 Nov 2026)

ChatGPT reviewed `24d7adb` and found R1 satisfactory and within scope. The owner approved four targeted refinements before formal R1 acceptance. They are review fixes, not a new checkpoint.

**1. Settlement allowance 24 h for rolling-entry rounds (P8-SC24, owner-approved refinement of P8-SCOPE)**
- **Method:** cutoff = later of the latest fixture kickoff and the entry close (Sunday 14:00 SAST), plus 24 h (`rolling.settle_cutoff`). The 24 comes from the schedule's existing `settle_cutoff_hours`; publication refuses a rolling schedule with any other value (the future activation migration must set 24). Historical rounds: latest kickoff + 48 h, unchanged.
- **Interactions (checked in code):**
  - *Database constraints:* `deadline_at < settle_cutoff_at` holds by construction (cutoff ≥ close + 24 h). `settle_cutoff_at` is set once (app_0003/app_0006 trigger), so later editions cannot extend it; a test confirms an update is refused.
  - *Results polling:* unchanged. The reconciler imports results for locked and settling rounds until finalisation and runs a settlement at the first tick after the cutoff. Evidence recorded after the cutoff never changes the cutoff decisions; a late final result raises `late_notification`.
  - *Postponed, suspended, rescheduled:* the existing rules apply at the earlier cutoff. Not completed by the cutoff means void: `V1` if postponed or rescheduled past the cutoff, `V4` if abandoned or suspended, `V1-catch-all` if nothing recorded. A Sunday evening match now has until Monday evening, about a day less than before.
  - *Earliest finalisation:* max(cutoff, last material change) + the unchanged 24 h correction window. For a Sunday 17:30 SAST last kickoff: cutoff Monday 17:30, earliest finalisation Tuesday 17:30 SAST, a day earlier than under 48 h.
  - *Publication before the cutoff:* **not possible.** `finalise_round` refuses before the earliest finalisation, which can never precede cutoff + correction window, even when every fixture is resolved. Before then participants see only their own provisional row (rolling privacy).
  - *Championships and rewards:* run at finalisation (score set publication), so they simply happen a day earlier. No change to their logic.

**2. Entry-level settlement performance**
- **Assessment:** in `24d7adb` each rolling entry copied the whole round verdict dictionary and resolved each of its legs again for its own submission time. With unique timestamps the cache hardly ever hit (one entry per entry-leg pair), so cost and memory grew about 9 × entries.
- **Refinement (small, no new framework):** `resolve_fixture` compares the reference only through `t < reference` tests on four observation times. `settle.v3_breakpoints` lists those times, and a fixture's resolution is constant between them (`v3_class`). Rolling settlement now resolves a fixture once per class, and each entry gets a dictionary of only its nine legs. Round-level verdicts, alerts (merged by fingerprint), evidence precedence, corrections and the historical path are unchanged. A pure property test (300 random observation histories, operator corrections included) checks that every reference in a class gives an identical resolution.
- **Comparison** (pure functions, 20 fixtures, 4 observations each, unique submission times Friday 08:00 to Sunday 14:00; `tracemalloc` on, so absolute times are inflated):

| Entries | Historical | R1 (`24d7adb`) | Refined | Resolutions cached (R1 → refined) |
|---|---|---|---|---|
| 100 | 64 ms | 130 ms | 64 ms | 880 → 53 |
| 1,000 | 632 ms | 1,418 ms | 622 ms | 8,980 → 88 |
| 10,000 | 5.9 s, 0.4 MB | 16.4 s, 66 MB | 6.3 s, 0.1 MB | 89,980 → 100 |

  The refined rolling path matches the historical one; `settle_entry` dominates as before. Larger-scale acceptance remains in the existing operational roadmap.

**3. Submission time: an explicit R2 acceptance criterion** (refinement §14.12)
- R2 must show that the authoritative submission time is taken at the submission row insert after every lock; that the database enforces the entry close and each fixture cutoff against it; and that V3 uses it.
- Regression scenario: an earlier-than-scheduled actual kickoff between transaction start and submission insert is void for that entry. R1 is unchanged (no trigger, no migration).

**4. Malformed schedule configuration**
- `rolling.entry_close` already caught an unknown zone (`ZoneInfoNotFoundError` is a `KeyError`). It now names the error explicitly; an unknown, malformed or non-text time zone raises `RollingRuleError`, so publication refuses as for any other misconfigured rule. A test covers it.

**Tests** (disposable cluster `diski9_r1_test`)

| Command | Result |
|---|---|
| `uv run pytest -q tests/backend/test_backend_phase8_r1.py tests/test_phase8_r1_rolling.py` | **35 passed** (was 27; new: last kickoff before and after the close, historical 48 h, refusal of a 48 h rolling schedule, cutoff fixed at publication, finalisation boundary one second before and at the earliest time, 24 h cutoff boundaries for completed, suspended, rescheduled and late results, malformed time zones, V3-class equivalence) |
| Directly affected regressions, `-p no:randomly`: `test_settle_rules`, `test_settle_entry`, settlement, settlement ops, settlement security, corrections, participant results, weekly results, scenarios, championship corrections, rounds, schedule display, config binding, entries | **232 passed**, 0 failed, 0 skipped |
| `uv run ruff check src tests`; `uv run ruff format --check src tests` | clean |

- No existing assertion changed. The full local suite and full CI were not run (intermediate full CI after R2).
- The disposable PostgreSQL server stopped once between runs (container idle); it was restarted and every result above comes from completed runs after the restart.

**Boundaries:** no schema migration, provider request, protected or hosted database access, hosted activation, dependency, infrastructure change, deployment, merge, tag or release. R2 not started. Phase 6 remains paused.

### 15.20 R1 accepted and closed; R2 authorised (owner, 28 Nov 2026)

- ChatGPT independently reviewed `24d7adb` (R1) and `ede294b` (review refinements). The owner **formally accepted R1** (register P8-R1-ACCEPT): the rolling lifecycle, fixed entry close, fixture cutoff, irrevocable submissions, entry-level V3, provisional privacy, historical compatibility, the settlement performance refinement, the 24-hour rolling settlement allowance, malformed-schedule handling and the focused evidence. No further R1 refinements.
- The authoritative submission timestamp remains an explicit **R2 obligation** (refinement §14.12).
- **R2 Price Editions and Freshness authorised:** the single consolidated migration (development and execution against newly created disposable databases only), the edition lifecycle, consumer resolution, the competitive refresh schedule, freshness enforcement, atomic confirmation with database-level rolling checks, the review fingerprint, the R3 analytical-record foundation, and one intermediate full CI on the exact R2 commit. No hosted migration or activation, provider requests, cap changes, dependencies, infrastructure or CI changes, deployment, merge, tags or releases. Phase 6 remains paused.

### 15.21 R2 Price Editions and Freshness (implementation, 28 Nov 2026)

**Migration `app_0010`** (`migrations_app/versions/app_0010_price_editions.py`; the single consolidated R2 migration; executed only on newly created disposable test databases)
- `round_snapshots.edition` (existing snapshots become edition 1); `UNIQUE (round_id)` replaced by `UNIQUE (round_id, edition)`. Snapshot ids and every reference to them are unchanged.
- Edition guard (BEFORE INSERT on `round_snapshots`): edition 1 once, while the round is a draft (publication, unchanged); later editions only consecutive, for an open `rolling/v1` round, before its close by `clock_timestamp()`.
- `snapshot_rows_guard` replaced: edition 1 rows only while a draft (unchanged); later-edition rows only in the transaction that created that edition (`xmin` of the edition row), while the round is open and before its close; later-edition fixtures must belong to edition 1 (the published universe).
- `snapshot_offers.oldest_observation_at` (new) and the existing `provider_updated_at`: the oldest contributing observation and provider timestamps. Historical rows keep NULL; nothing is invented.
- `submission_deadline_guard` replaced: for `rolling/v1` rounds `submitted_at := clock_timestamp()` at insert (after every lock), which must be before the close, and the submission must use the round's current edition. Other rounds: unchanged (transaction timestamp, common deadline).
- New `rolling_selection_guard` (BEFORE INSERT on `submission_selections`, rolling rounds only): kickoff in the submission's own edition later than `submitted_at` + the schedule buffer, and every copied value (odds, market and model probability, bucket, groups) equal to the edition's eligible offer.
- New insert-only `submission_views` (R3 foundation; see the R2/R3 boundary below), with RLS and runtime grants like other history tables.
- **Downgrade** refuses with nothing changed while any rolling-entry data exists (a later edition, a `rolling/v1` round or a `submission_views` row); otherwise it restores the `app_0009` structures exactly. Evidence on other rounds' offers is dropped with its column (unused by their methodology and outside every fingerprint, so their snapshots still verify).
- **No activation:** the migration writes no schedule row.

**Editions** (`services/editions.py`, `services/snapshots.py`)
- `publish_edition`: the candidate is built outside any transaction. Publication then takes the round `FOR NO KEY UPDATE` (conflicting with confirmation's `FOR SHARE`), re-checks rules, status, close, source, round and configuration, candidate age and the universe, allocates `max(edition) + 1`, and inserts the edition, fixtures and offers in one short transaction (audited). Any failure writes nothing. An empty candidate is refused: the current edition stays and its prices age out by their own timestamps.
- `build_candidate`: `build_live_snapshot` from the football store with the round's own configuration, window and competitions, then `restrict_to_universe` (universe fixtures not yet started; offers whose oldest observation is already over 6 h are left out). Nothing is ever added.
- **Consumers.** Edition 1 (`CACHE.get`, `universe_id`): round identity and fingerprint, results polling and correction membership (`snapshot_id_of`), ops reports, Your View round context, history names. Current edition (`CACHE.current`, `rounds.current_snapshot`): builder (`persist.published`), draft validation, adoption (rolling), review, confirmation. The submission's own edition: lock-time validity and every copied value (settlement, scoring, history). The cache is keyed by (round, snapshot id); which edition is current is always read from the database. Edition 1 and the current edition are resolved by snapshot id order (ids follow edition order), which also works on older schemas.

**Freshness** (refinement §14.3, §14.12)
- The consensus layer now reports the **oldest** contributing observation and provider timestamps per market (`MarketConsensus.oldest_observation`, `oldest_provider_updated_at`). The builder carries them on each outcome, and editions store them per offer.
- `offer_problem`: missing evidence, observation over 6 h or provider update over 24 h (both inclusive), measured at the actual time. Edition creation time, as-of time and scheduled or attempted refresh times are never used.
- A partial sweep cannot freshen unrefreshed prices: each quote keeps its own last observation, and an unfetched fixture keeps its older timestamps.
- `availability` / `round_availability`: whether a valid 4-3-2 portfolio can still be built from usable offers (eligible, fresh, before cutoff). It reports `paused` otherwise and recovers with a fresh edition. Research is unaffected.
- Historical rounds: no new freshness rule is applied.

**Confirmation** (`services/entries.py`): READ COMMITTED. Round `FOR SHARE`, then entry `FOR UPDATE`, then the current edition, then the idempotency check, close and finality, version checks, server-side selection validation, fixture cutoff, freshness (`PriceExpired`) and review fingerprint (`ReviewChanged`, naming positions). Finally the atomic insert with `snapshot_id` = the current edition. All accepted values are copied from the edition at full precision. Client values are ignored (drafts keep only keys). The rolling request identity is the selections plus the review fingerprint, so a retry returns the stored submission after a later edition or the close; a reused key with another payload is refused. Confirmation never reads the football store.

**Review fingerprint** (`services/review.py`, `review/v1`): one canonical item per position: fixture, market, outcome, odds (2 dp), market probability (% to 1 dp), A3 bucket, model source and methodology identity (`goal_model`, the round's `model_version`), model probability (% to 1 dp) and a `view` slot. Items are hashed with SHA-256, and the fingerprint is SHA-256 of `review/v1` and the nine item digests. The client returns only the digests it accepted. Unchanged values, unrelated fixtures or offers and new edition numbers never require re-review.

**R2/R3 analytical boundary (P8-YV)**
- *Complete in R2:* the `submission_views` structure (personal vs fallback; baseline at creation or last explicit revision with identity; saved absolute estimated goals; latest baseline with identity; methodology; personal probability; fallback probability and source; database checks that a fallback never carries personal values); the fingerprint `view` slot; Your View round context pinned to edition 1, so a saved view never moves with later editions.
- *Dependent on R3:* revised Your View storage and editing (absolute estimates, baseline-changed notice, revise or reset), populating the `view` slot, and writing `submission_views` in the confirmation transaction. End-to-end Your View acceptance is not claimed.

**Competitive refresh** (`jobs/refresh.py`): for an open `rolling/v1` round, `competitive_slots` gives every 3 h from Friday 06:15 SAST, strictly before the close: 19 slots, the last Sunday 12:15 SAST, overnight included. Only slots since the manual publication are worked, and only for leagues with fixtures still to come in the universe. The planner lists exactly one `scheduler.prepare_edition` step per closed sweep. `jobs/edition_step.py` runs it from preparation, outside the refresh module's E.1b boundary (refresh never touches competition data), and it builds and writes the next edition or records the refusal. The existing reservation, class (`preparation`), caps (300 preparation, 450 per 24 h, 20 per tick), pacing, cooldown, continuation and partial-sweep closure apply unchanged. Historical rounds still stop at publication. Not active in any hosted environment (scheduler off by default; no rolling schedule row).

**Legitimate test changes** (requirements that changed; no assertion weakened)
- Head-revision assertions now follow `migrate.head()` (`app_0010`) in the migration, upgrade-path, A3 and concurrency tests. The A3 downgrade refusal keeps the literal `app_0009`: `app_0010` downgrades and then `app_0009` refuses, which is exactly what it asserts.
- `test_backend_a3_active.py`: its pre-`app_0009` round is written at repository level (as the code of that time did). Today's services target the head schema, because migrations run before new code is deployed.
- R1 test helper: rolling confirmations now review first and send the accepted item digests (the R2 requirement).

**Defects found and fixed during R2** (before any commit)
- The snapshot cache keyed only by snapshot id collided across the separate databases some tests use, since identity values repeat between databases (19 development-championship failures). It is now keyed by (round UUID, snapshot id).
- The edition step was first placed in `jobs/refresh.py`, crossing that module's tested E.1b boundary. It was moved to `jobs/edition_step.py`.

**R2 tests** (disposable PostgreSQL 16; databases `diski9_r1_test`, `diski9_r2_test` and the separate upgrade database)

| Command | Result |
|---|---|
| `uv run pytest -q tests/backend/test_backend_phase8_r2.py` | **34 passed** (editions, guards, atomicity, consumers, history, copied values and precision, database refusals, actual-clock submission time, 6 h / 24 h boundaries, missing and oldest evidence, no artificial freshness, pause and recovery, review fingerprint, edition/confirmation races both ways, concurrent writers and confirmations, idempotent retry after edition and close, lock wait across the fixture cutoff, the R1 kickoff-between-start-and-insert scenario, 19 competitive slots, caps, planner, historical refresh, store-built candidate, consensus oldest evidence, edition step job) |
| `uv run pytest -q tests/backend/test_backend_phase8_r2_migration.py` (with the migration, upgrade-path, A3, schedule-safeguard and runtime-role files) | **51 passed** (populated upgrade keeps snapshots and references, edition 1, nothing invented, no activation; safe downgrade restores `UNIQUE (round_id)`; refusal with rolling data) |
| R1 files: `test_backend_phase8_r1.py`, `test_phase8_r1_rolling.py` | 35 passed (unchanged assertions; helper reviews first) |
| Full local suite: `uv run pytest -q -p no:randomly --ignore=tests/test_a3_guidance_browser.py tests` | **2526 passed, 0 failed, 58 skipped** (35 min). Skips need a real Supabase Auth server, an interactive terminal or operator CLI infrastructure; CI provides these |
| `uv run ruff check src tests migrations_app`; `uv run ruff format --check` | clean |

**Performance and storage** (disposable database, synthetic 70-fixture round, 490 offers ≈ a full weekend; `perf.py` in the session scratchpad, not committed)
- `publish_edition`: median 73 ms, maximum 108 ms. This is the whole transaction, so the round lock is held about as long, and confirmations wait at most about 0.1 s during a write.
- Storage: about 102 KiB per 490-offer edition (tables plus indexes), about 2 MB for 19 weekend editions, about 100 MB a year.
- `review_portfolio`: median 4 ms. `confirm_entry` (whole transaction): median 81 ms, maximum 129 ms.
- Candidate build from the real football store could not be measured: the local store copy holds no current odds (0 offers). Build time stays an operational validation obligation (R5 and the first supervised hosted weekend).

**Deviations from the design**
- Editions use the existing set-once and history mechanisms. Edition 1 and the current edition are resolved by snapshot id order (equivalent to edition order) so reads also work on pre-`app_0010` schemas.
- Freshness evidence is excluded from snapshot fingerprints, so historical fingerprints are unchanged and a downgrade never invalidates stored snapshots.
- An empty candidate is refused rather than written as an empty edition.
- Development snapshots carry synthetic evidence (observed once at build time).

**Limitations**
- The R4 participant interface (review screen, pause message, draft flags) is not built. Services and data are ready.
- Hosted request use, Sunday coverage and real build time remain operational validation obligations.
- Adoption of a rolling-round guest draft re-validates against the current edition instead of matching a fingerprint.

### 15.22 R2 closure: CI resolution, review findings, fixture membership and new refinements (28 Nov 2026)

Owner instruction "R2 CI resolution, independent review findings and product refinements" (28 Nov 2026). R2 stays open pending independent review and explicit owner acceptance. R3 has not started and none of the R4 interface work has been done.

#### 15.22.1 CI run #180: kept as incomplete acceptance evidence

| Item | Value |
|---|---|
| Run / job | #180, run id 46157443605, job 141017120208, commit `3d4dc9b` |
| Passed steps | lint, formatting, migrations from empty, Supabase Auth start-up, browser tooling |
| Test step | 15:00:30 to 15:39:31 UTC; **cancelled** by `timeout-minutes: 40` with pytest at 97% (35 of 36 progress lines) |
| Observed failure | one `F` at progress line 31, column 56, so test number 2216 of 2586 (31 × 72 = 2232 tests, 86.3%, matching the `[ 86%]` marker; collection order is deterministic: file path order, no random ordering plugin) |
| Identification | `tests/test_phase8_cp2b1.py::test_reconciles_with_the_accepted_cp1_fits` (by position; the cancelled run printed no summary) |
| Comparison | run #179 (`e3d77f9`, accepted baseline): 2514 passed, test step 33.6 min |

**Root cause: reproduced and confirmed locally, not a hypothesis.** The test calls the CP2B.1 production market-implied fit (SciPy L-BFGS-B, `ftol 1e-15`, `gtol 1e-10`) on the 131 accepted CP1 snapshots and compares the results with the CP1 CSV at 1e-12 / 1e-9 tolerances. The result depends on the OpenBLAS kernel the CPU selects:

| OpenBLAS kernel (forced with `OPENBLAS_CORETYPE`) | Result | λ difference | probability / residual difference | Status counts |
|---|---|---|---|---|
| SkylakeX (AVX-512; this container's default) | passes | 0 | 7.4e-13 / 0 | 101 good, 29 approximate, 1 rejected |
| Haswell, Zen, Sandybridge, Nehalem, Prescott | **fails** | 6.8e-8 | 1.8e-8 / 1.8e-8 | **100** good, 29 approximate, **2** rejected |

The rates differ by about 1e-7 goals, far below the 0.005 display rounding. But for CP1 snapshot 53 (λ ≈ 2.10, residual 0.009, a clear good fit), L-BFGS-B's line search stops with `success = False` under the non-AVX-512 kernels. CP1 report §7 rejects every non-converged fit in production (`market_fit._run`), so on such a CPU this fixture would show **no market-implied estimate** (State C) instead of a good one.

- GitHub's `ubuntu-24.04` runners are a mix of AVX-512 Intel and AMD EPYC (Zen kernel) machines, so the test passes or fails depending on which runner a job gets.
- R2 did not cause it. The test, `market_fit.py` and the optimiser are unchanged since CP2B.1 (`7c7cf22`).
- It is not harmless. It is a pre-existing CP2B.1 defect: whether one fixture gets a State B estimate depends on the hosting CPU. It fails safe (no estimate; never a wrong one), and it does not affect scoring, settlement or eligibility.

**Proposed correction (needs owner approval; not implemented).** It touches the accepted CP2B.1 methodology rule and its acceptance test:
1. Decide convergence by the optimiser's own gradient criterion rather than only its `success` flag. A fit whose line search stops at machine precision with projected gradient ≤ 1e-8 counts as converged. CP1's one genuinely non-converged fit must stay rejected; the change is verified on all 131 CP1 snapshots under both kernels.
2. Set the reconciliation tolerances to a documented cross-CPU bound (rates 1e-6, residuals and probabilities 1e-6; observed 6.8e-8). Keep the **exact** status-count assertion.
3. Run the test under a non-AVX-512 kernel too (an `OPENBLAS_CORETYPE=Haswell` parametrisation), so CI covers both kernel families whatever runner it gets.

Estimate: 2–4 h with focused tests.

**Reporting changes (owner-approved, no change to coverage or pass/fail):**
- `timeout-minutes` 40 → 60, with the comment updated.
- pytest `-q -rs` → `-v -rfEs --durations=25`: every test is named as it finishes, so a failure is identifiable even in a cancelled job; failures, errors and skips are summarised; the slowest tests are listed.
- A pytest report header (`tests/conftest.py`) records the CPU model and SciPy's runtime OpenBLAS kernel, so each run shows which kernel family it used.

#### 15.22.2 Review finding 2.1: refresh recovery after missed slots

Behaviour of `refresh.plan_competitive` (unchanged code; now tested):
- It only ever works the **current** slot (the latest due slot since publication). Missed slots are neither replayed nor reconciled. Only the immediately previous slot is reconciled: a part-finished sweep is closed as partial, or a closed sweep without an edition gets its edition step.
- The current slot's league steps cover only leagues with universe fixtures still to kick off.
- After an outage of any length, resuming costs exactly **one sweep's requests**, within the unchanged caps: 450 per 24 h, 20 per tick at activation, and the 150 results reserve.

Stale pricing cannot become eligible because an edition was published:
- Freshness is judged at the actual time from the oldest contributing observation (≤ 6 h) and the provider timestamp (≤ 24 h) stored with each offer.
- An edition copies evidence timestamps; it never stamps them.
- The builder also leaves out offers already older than 6 h.

Test `test_missed_competitive_slots_resume_with_the_current_slot_only`:
- **Setup:** four slots due; a partial first slot; three missed.
- **Planner:** plans league steps for the current slot only, within the per-tick cap.
- **Stale evidence:** an edition carrying 7-hour-old evidence pauses the round, and so does a second such edition.
- **Recovery:** an edition with fresh evidence reopens it.

#### 15.22.3 Review finding 2.2: review fingerprint source identity (corrected)

**Finding confirmed.** The R2 item carried only `src: goal_model`, the model version and the Goal Model probability. The approved §14.4 of `phase8_cp3ar1_refinement.md` requires distinct baseline source and methodology identities, with estimated goals at 2 decimals.

**Correction.** `review.baseline` adds one `base` field to each item:

| Source | When | Identity in the item |
|---|---|---|
| `goal_model` | the edition froze an independent Goal Model estimate (outcome model probability or fixture estimated goals) | round `model_version`; estimated goals `["h.hh", "a.aa"]`; model probability (percent, 1 dp) |
| `market_implied` | no independent estimate, and a **reliable** market-implied fit of the edition's own market probabilities | `MarketFit.stamp_version` (`mi<FIT_VERSION>:<input_id[:12]>`, the existing Your View stamp identity); fitted estimated goals (2 dp); fitted probability of the outcome (percent, 1 dp) |
| `none` | neither (State C) | the market probability is the reference |

- The fit is the existing `market_fit.frozen_fit`, the same State B computation Match Lab and Your View use. No calculation is duplicated and no methodology is changed. Fits are cached per fixture within a review.
- A change of source, of methodology version or input identity, or a displayed change in estimated goals at 2 dp now requires re-review. Sub-display changes do not.
- The format stays `review/v1`. No rolling round exists outside disposable test databases, so no stored fingerprint has to stay comparable.
- The underlying provenance R3 needs (baseline source, methodology, original and latest baselines) has its columns in `submission_views` (`app_0010`). R3 fills those columns and the item's `view` slot. That is the only remaining R3 part of the fingerprint.

Test `test_review_baseline_identity_distinguishes_goal_model_market_implied_and_none` covers:
- the three sources with distinct identities;
- a source switch changing the digest;
- 2-dp versus sub-2-dp estimated-goals changes;
- a model version change.

#### 15.22.4 Review finding 2.3: Your View (R2 compatibility arrangement only)

The R2 Your View round context reads edition 1 (`your_view.py`, `ORDER BY id LIMIT 1`). **This is only an R2 compatibility arrangement**, kept so that the existing Your View storage works unchanged with editions. In R3:
- The participant's **absolute** personal estimated goals and their original analytical provenance (source, methodology identity, baseline at creation or last explicit revision) are preserved as saved.
- The latest compatible underlying model is shown **separately**, with a notice that it changed.
- There is no automatic rebasing, no automatic adjustment of saved personal estimates when the model changes, no ±0.20 estimated-goals threshold, and no retrospective change to any submitted portfolio. Submissions copy their values and are immutable.
- The participant may voluntarily revise or reset their estimates before submission.

#### 15.22.5 Fixture membership (owner decision P8-MEMBER: freeze membership, not eligibility)

**Assessment: R2 did not support it.** `build_live_snapshot` dropped any fixture without an eligible offer (`if not chosen: continue`). A Saturday fixture with two bookmaker groups at Friday publication was therefore outside edition 1. The universe rule (service `restrict_to_universe` and the `app_0010` guard) would then have refused it for the rest of the weekend.

**Correction (smallest safe adjustment; no migration, no new subsystem, no new snapshot architecture):**
- `build_live_snapshot(..., include_unpriced=False)`: when True, a scheduled upcoming fixture in the window and the competitions that has a Screener payload but no eligible offer is kept **as a fixture with no outcomes**. A new diagnostic, `fixtures_unpriced`, counts such fixtures in every build.
- Only rolling-entry rounds pass True: publication (`round publish`, through the new `rounds.round_follows_rolling_entry`, which reads the bound schedule's rules) and edition candidates (`editions.build_candidate`). Every other round is built exactly as before, and the offer fingerprint is unchanged.

Implications reviewed:

| Area | Effect |
|---|---|
| Edition 1 membership | Unpriced fixtures are `snapshot_fixtures` rows with no `snapshot_offers`. The existing schema and guards already allow this. |
| `app_0010` and guards | Unchanged. Later-edition offers must belong to an edition-1 fixture, so an unpriced member can be priced later; a non-member still cannot (existing test). |
| Later editions | `restrict_to_universe` keeps offers of universe fixtures that qualify at build time. A fixture whose offers no longer qualify is left out of that edition (unavailable) and may return. |
| Selection | Drafts and confirmation already refuse a fixture without an eligible offer on the current edition. Review flags `not_on_sheet` or `ineligible`; the 15-minute cutoff, Sunday close, copied values and A3 rules are unchanged. |
| Refresh planning | `competitive_leagues` reads edition-1 fixtures, so unpriced members' leagues are swept. |
| Opening feasibility | Computed from offers, so unpriced fixtures contribute nothing. The opening requirement is unchanged and is not relaxed. |
| Settlement cutoff | The latest kickoff includes universe members, so a late unpriced fixture moves the cutoff to its kickoff plus 24 h, consistent with "latest fixture kickoff". |
| Results polling | Requests only fixtures that entries selected (`relevant_fixtures`). Membership adds no provider requests. |
| Historical rounds | Unchanged (default False), as are the stored snapshots and fingerprints. |
| Current UI | Fixture lists skip fixtures without offers (no error). The unified research and competition list is R4. |

Tests:
- `test_universe_fixture_unpriced_at_publication_becomes_selectable_and_can_pause` (PostgreSQL) walks through the full lifecycle:
  - the fixture is a member of edition 1, and the settlement cutoff and league sweep include it;
  - a draft refuses it while it is unpriced;
  - a later edition prices it and the review becomes ready;
  - two bookmaker groups make it ineligible and confirmation is refused;
  - it recovers and is confirmed with copied values.
- `test_unpriced_fixtures_join_the_universe_only_when_asked`: the default build is unchanged; the opt-in adds members only, never market-filled.

#### 15.22.6 New product refinements recorded (owner, 28 Nov 2026)

- **P8-WEEK.** A fixed Monday–Sunday research window: Monday 00:00 SAST to the following Monday 00:00 SAST.
  - Monday to Thursday is for research and preparation. The challenge opens Friday 08:00 SAST, subject to publication, and closes Sunday 14:00 SAST.
  - Research continues after the close. The window resets each Monday, and started fixtures leave the upcoming list.
  - The calendar is fixed; information, prices and estimates are not frozen. There is no Monday snapshot.
  - One unified upcoming fixture list shows six automatic states: research, open, temporarily unavailable, already submitted, closed, and no challenge. Competitive fixtures become selectable automatically; research-only fixtures, including European ones, are clearly marked. The countdown is retained.
  - Replaces the rolling seven-day research window. The competitive weekend window (schedule v4, Friday 00:00 to Monday 00:00) is unchanged.
- **P8-YV-CONT (R3).** Your View research saved before Friday (for example Tuesday, on a Saturday fixture) carries into the competitive period without being redone, under the absolute-estimate and provenance safeguards.
- **P8-CRP (R4).** A compact circular Credit Recovery Probability indicator in the portfolio sidebar, next to the Foundation, Balanced and Challenger bucket probabilities.
  - It shows the probability of recovering at least 100 virtual credits, reusing the Portfolio Analyser's existing recovery calculation with market probabilities by default.
  - It updates live, shows a neutral placeholder until the portfolio is complete and valid, is clearly labelled, and reconciles with the Analyser.
  - It follows the Diski 9 theme and is responsive. It adds no new model, risk classes, duplicated logic or provider requests.

#### 15.22.7 Checkpoint allocation and estimates

The proposed allocation is appropriate and is adopted, subject to owner confirmation:
- **R2:** membership and later eligibility (done above).
- **R3:** absolute Your View, provenance, and research-to-competition continuity.
- **R4:** the Monday–Sunday window, unified list, automatic states, countdown and recovery tracker.
- **R5:** end-to-end lifecycle, recovery, calculation reconciliation and regression.

Incremental effort for the refinements:

| Item | Checkpoint | Hours |
|---|---|---|
| Your View continuity (fixture-keyed research carried into the round, with provenance) | R3 | +2–3 |
| Monday–Sunday window, unified list, six states | R4 | +4–6 |
| Credit Recovery Probability tracker | R4 | +2–3 |
| Lifecycle and reconciliation scenarios for both | R5 | +1–2 |
| **Total** | | **+9–14** |

Updated remaining Phase 8 estimates:

| Checkpoint | Hours |
|---|---|
| R3 | 14–20 |
| R4 | 17–25 |
| R5 | 9–12 |
| CP3B | 14–20 |
| CP2B.2 | 6–9 |
| CP4 | 11–15 |
| **Total** | **≈ 71–101** |

Separately, the CP2B.1 convergence correction (§15.22.1) is 2–4 h, if approved.

#### 15.22.8 Files changed (R2 closure)

- `.github/workflows/ci.yml` (timeout and reporting)
- `tests/conftest.py` (report header)
- `src/diski9/backend/services/review.py` (baseline identity)
- `src/diski9/backend/services/entries.py` (passes the edition)
- `src/diski9/challenge/roundsheet.py` (`include_unpriced`, `fixtures_unpriced`)
- `src/diski9/backend/services/rounds.py` (`round_follows_rolling_entry`)
- `src/diski9/backend/services/editions.py` and `src/diski9/cli.py` (rolling builds keep members)
- `tests/backend/rolling_helpers.py` (`transform`)
- `tests/backend/test_backend_phase8_r2.py` (+4 tests; one assertion added)
- `tests/test_phase8_r2_membership.py` (new)
- this record, the decision register and `phase8_cp3ar1_refinement.md`

Focused and affected regressions on a disposable PostgreSQL 16: 333 passed. The files were the R1, R2 and R2-migration tests, membership, CP2A, CP2B.1, CI scope, rounds, refresh, refresh budget, prepare, entries, drafts, scheduler and refinements.

#### 15.22.9 CI run #181: full suite on the final R2 commit

| Item | Value |
|---|---|
| Run / job | #181, run id 46164113945, job 141037734587, commit `4e3de12` |
| Conclusion | **success**: all steps passed (lint, formatting, migrations from empty, Supabase Auth, browser tooling, test suite) |
| Tests | **2590 collected, 2590 passed, 0 failed, 0 errors, 0 skipped** (the Supabase, browser, PTY and operator CLI tests all ran; `-rfEs` summary empty) |
| Duration | test step 16:16:17 to 16:51:19 UTC (35.0 min; pytest 2099.99 s); job 36.5 min, inside the 60-minute limit |
| Runner | `Intel(R) Xeon(R) 6975P-C`, SciPy OpenBLAS kernel **SkylakeX** (AVX-512), from the new report header |
| New R2-closure tests | baseline identity, missed-slot recovery, unpriced-member lifecycle and builder opt-in: all passed |
| Slowest | `test_cp3a_integrated_journeys` 123.5 s, `test_recent_authentication_boundary_at_confirmation` 68.3 s, `test_complete_ten_round_championship` 54.2 s |

**CP2B.1 reconciliation test.** It passed in #181, but #181 ran on an AVX-512 runner, where the test also passes locally. That is consistent with the confirmed cause (§15.22.1) and **does not resolve it**: on a non-AVX-512 runner the test would fail again (reproduced locally under the Haswell and Zen kernels). The correction in §15.22.1 still awaits owner approval. Until then a CI failure of exactly this test on a non-SkylakeX header is the known defect, not a regression.

The `ERROR` lines in the log are PostgreSQL server messages from negative tests (expected guard refusals), not test errors.

### 15.23 R2 accepted and closed; refinement allocation confirmed (owner, 28 Nov 2026)

- **R2 accepted and closed** at application commit `4e3de12`, with documentation follow-up `7746e4f`, after ChatGPT's independent inspection of the changes, source, tests and CI #181. Accepted scope: price editions, freshness checks, database integrity, review fingerprint source identity, missed-slot recovery and the Friday fixture-membership refinement (P8-MEMBER).
- **Documented limitation, carried into R5.** `build_live_snapshot` still leaves out a scheduled fixture whose **Screener payload is missing entirely** (`fixtures_without_screener_payload`). This is a data-preparation gap (no teams or model state cached), distinct from missing bookmaker coverage, which P8-MEMBER now handles. A missing-payload fixture cannot join the edition 1 universe, so it can never become selectable that weekend. R5 adds a focused verification of this behaviour. The snapshot builder is not redesigned now.
- **Allocation confirmed** (P8-ALLOC):
  - R3: absolute Your View persistence, provenance and research-to-competition continuity;
  - R4: fixed Monday–Sunday research window, unified fixture list, participant states, countdown and Credit Recovery Probability tracker;
  - R5: integrated weekly lifecycle, recovery, calculation reconciliation and regression tests.
- R3 starts only after the CP2B.1 convergence correction (§15.24) has been independently reviewed and accepted.

### 15.24 CP2B.1 convergence correction: investigation, stopped for an owner decision (28 Nov 2026)

The owner approved a bounded correction (§15.22.1, P8-CPU):
1. use the projected gradient to tell numerical line-search termination from genuine non-convergence;
2. keep every other safeguard;
3. keep rejecting CP1's genuinely non-convergent case;
4. reconcile all 131 snapshots under both kernel families with the accepted status counts;
5. assess versioning;
6. add tests;
7. document.

**Evidence: requirements 1 and 3 conflict.** No code has been changed.

| CP1 snapshot | Kernel | L-BFGS-B result | Projected gradient (central difference) | Objective | Max residual | Hessian eigenvalues |
|---|---|---|---|---|---|---|
| 53 (CP1: good, converged) | SkylakeX | success ("relative reduction of F ≤ factr·epsmch") | 1.0e-8 | 3.3785e-4 | 0.0090 | 0.388, 0.879 |
| 53 | Haswell / Zen | **ABNORMAL** line-search stop | 1.4e-8 | 3.3785e-4 (equal to 1e-16) | 0.0090 | 0.388, 0.879 |
| 55 (CP1: approximate, **not converged**) | both | ABNORMAL line-search stop | **1.9e-8** | 1.4128e-3 | 0.0212 | 0.507, 0.782 |
| the 129 fits that converge on both kernels | both | success | max 5.5e-8, median 7.4e-9 | | | |

Independent verification for both 53 and 55:
- a tight Nelder–Mead search from the five prototype starting points plus the solution reaches the same point (within 3.6e-8) and the same objective (within 5e-16);
- a restart of L-BFGS-B from the solution does not lower the objective;
- the Hessian is clearly positive definite.

**Snapshot 55 is therefore a proper, well-conditioned minimum.** Its "non-convergence" is the same numerical line-search termination as snapshot 53's under the non-AVX-512 kernels, not a genuine failure to converge.

Consequences:
- Any projected-gradient criterion that accepts 53 on every kernel (gradient 1.4e-8) also accepts 55 (1.9e-8). Ordinary converged fits reach 5.5e-8, so a sound tolerance sits at about 1e-6 (for example √ε-scaled).
- A threshold placed between 1.4e-8 and 1.9e-8 only to keep 55 rejected would be arbitrary and itself CPU-fragile. It is not proposed.
- CP1 report §7 rejected 55 purely on the optimiser's `success` flag ("1 optimiser non-convergence, still classified good or approximate on its residual"). It did not examine stationarity.

**Options for the owner:**

| Option | Behaviour | Status counts (all kernels) | Assessment |
|---|---|---|---|
| **A (recommended)** | Converged = L-BFGS-B success, **or** an ABNORMAL line-search stop with projected gradient ≤ 1e-6 and a positive-definite finite-difference Hessian. Every other safeguard is unchanged: input validation, identifiability, boundary, the poor/approximate/good residual bands and finite probabilities. Genuine failures (gradient above tolerance, non-PD Hessian, iteration limit, non-finite values) stay rejected. | 101 good, **30** approximate, **0** rejected | CPU-independent and numerically sound. It amends the accepted CP1 §7 outcome for snapshot 55 (approximate, residual 2.1 pp) with the evidence above. |
| B | Keep the success flag and add nothing. | 101 / 29 / 1 on AVX-512; 100 / 29 / 2 elsewhere | Today's defect: hosting-CPU dependent. |
| C | Pin one OpenBLAS kernel for the process (environment set before SciPy loads). | Fixed per pinned kernel | Environmental workaround that varies by architecture (for example ARM). Not recommended. |

**Versioning (requirement 5).**
- The convergence rule is not part of `market_fit.methodology_fingerprint()`. Option A changes fit outcomes, so it needs:
  - `FIT_VERSION` 1.0 → 1.1;
  - the two tolerances (gradient 1e-6, Hessian positive-definiteness) added to the fingerprint.
- Every `input_id`, cache key and stamp identity then changes (`mi1.1:…`), so no 1.0 result can be reused.
- Your View contexts stamped `mi1.0` stop matching their baseline, and the existing ML-01 context safeguards handle that as a methodology change. Nothing persisted in hosted environments depends on it (rolling entry is dormant). The R2 review fingerprint picks up the new identity automatically.

**Estimate once a decision is made:** Option A takes 2–3 h. That covers the implementation in `market_fit._run` (the prototype stays unchanged), parametrised SkylakeX/Haswell reconciliation tests with exact status counts and cross-CPU tolerances (1e-6), regression tests for genuine non-convergence (an iteration-limit case and a gradient above tolerance), and the version and identity tests.

### 15.25 CP2B.1 market-implied fit version 1.1: convergence correction (owner-approved Option A, 28 Nov 2026)

**Decision.**
- The owner approved Option A of §15.24 after independent review.
- The earlier requirement to keep rejecting CP1 snapshot 55 is **withdrawn**: it assumed genuine non-convergence, which the numerical evidence does not support.
- Mathematical correctness and consistency across environments take precedence over the previously accepted status counts.

**Root cause (recap, §15.22.1 and §15.24).**
- Whether SciPy's L-BFGS-B reports `success` at machine precision depends on the OpenBLAS kernel: AVX-512 (SkylakeX) or not (Haswell, Zen, …).
- Fit version 1.0 rejected every fit without `success` (CP1 report §7). As a result, CP1 snapshot 53's acceptance depended on the hosting CPU, and snapshot 55, which is a proper strict minimum, was rejected on every CPU.

**Correction (`src/diski9/screener/market_fit.py`; the CP1 research prototype and all historical research evidence are unchanged):**
- A fit is **converged** when L-BFGS-B reports success. All existing safeguards still apply.
- Otherwise it is **recovered** (`recovered_convergence`) only if **all** of the following hold:
  1. the termination is an **abnormal line-search stop**: SciPy status 2 with an `ABNORMAL` message;
  2. the termination evidence comes from replaying the prototype's own deterministic multi-start (same seven starts, bounds, `ftol` / `gtol` / `maxiter` and selection rule), and the replay reproduces the prototype's solution **exactly**;
  3. the point is interior: each rate lies at least 1e-3 inside the bounds 0.05–6.0, so the projected gradient equals the gradient;
  4. **projected gradient** max |∂f/∂λ| ≤ `GRADIENT_TOL` = 1e-6, by central differences with step `GRADIENT_STEP` = 1e-6 goals. The objective f is the prototype's summed KL divergence;
  5. the **Hessian** (central second differences, step `HESSIAN_STEP` = 1e-4, symmetrised) is finite and **positive definite**, with smallest eigenvalue ≥ `HESSIAN_MIN_EIGENVALUE` = 1e-6. CP1 fits have eigenvalues of 0.3–0.9.
- **Always rejected (`not_converged`):**
  - the iteration limit (status 1) and any other termination;
  - a replay that does not reproduce the solution;
  - a gradient above tolerance;
  - non-finite numerical evidence;
  - a Hessian that is not positive definite;
  - a point at or near a bound;
  - missing market evidence;
  - any exception.
- There are no fixture-specific exceptions.
- **Unchanged:** input validation (R-3), identifiability (SVD), boundary rejection, the 2 pp / 4 pp quality bands, the poor-fit rejection, finite-probability checks, the production Poisson function, freshness and the bookmaker-group rules.
- **Cost:** the replay and derivatives run only on the rare non-converged path (seven bounded L-BFGS-B starts plus 13 objective evaluations, about 50 ms) and are cached with the fit.

**Methodology versioning.**
- `FIT_VERSION` 1.0 → **1.1**. The recovery rule identifier and all four numerical parameters are now part of `methodology_fingerprint()`.
- As a result, every `input_id` and LRU cache key, and the Your View / Match Lab stamp (`mi1.1:<input_id[:12]>|…`), differ from 1.0, so no 1.0 result can be reused.
- The R2 review fingerprint picks up the new identity through `MarketFit.stamp_version`.

**ML-01 and provenance.**
- A Your View context saved against a 1.0 market-implied starting point never matches the 1.1 stamp, so its adjustments are not applied to the new baseline.
- `lab.adjustment_notice` gains one branch so that the notice names the actual cause ("the Market-implied Model's methodology version has changed") rather than changed bookmaker prices.
- Historical submitted portfolios are unaffected: submissions copy their values, and market-implied values are never written into snapshots or submissions. R3 records the methodology identity in `submission_views`.

**Revised acceptance evidence (131-snapshot CP1 research dataset only).** The approved counts are **101 good, 30 approximate, 0 rejected**. Snapshot 55 is approximate, with a residual of 2.12 pp. These counts apply to this dataset only; they are not a requirement that future fits qualify.

| Kernel (separate process, `OPENBLAS_CORETYPE` set before SciPy loads; active kernel read back from SciPy's OpenBLAS) | Counts | Worst rate / probability / residual difference from the CP1 CSV |
|---|---|---|
| SkylakeX (AVX-512) | 101 / 30 / 0 | 0 / 7.4e-13 / 0 |
| Haswell (non-AVX-512; Zen uses the same kernels) | 101 / 30 / 0 | 6.8e-8 / 1.8e-8 / 1.8e-8 |

The cross-CPU reconciliation tolerance is **1e-6**. It is documented in `test_phase8_cp2b1.py` and is 5000 times below the 0.005 display rounding. Same-process production-versus-prototype comparisons keep 1e-9.

**Tests:**
- `tests/test_cp2b1_fit_v11.py` (new, 16 tests):
  - reconciliation under both kernel families in subprocesses, verifying the active kernel and the exact counts. A kernel the CPU cannot run (no AVX2 or AVX-512) is skipped with a reason; none were skipped here.
  - snapshot 55 recovered, with gradient ≤ 1e-7 and Hessian eigenvalues in (0.3, 1.5).
  - nine negative cases kept rejected: iteration limit, other stop, success elsewhere, replay not reproduced, gradient 2e-6, Hessian not positive definite, NaN, boundary, no market.
  - identifiability and poor-fit safeguards still applied after recovery.
  - no exception escapes.
  - fingerprint, input identity and cache separation for each parameter and the version, plus the `mi1.1:` stamps.
  - the ML-01 1.0-context refusal and its notice.
- `tests/test_phase8_cp2b1.py`:
  - the reconciliation uses the revised counts and the 1e-6 cross-CPU tolerance (previously 1e-12 / 1e-9, which held only on the AVX-512 kernel);
  - version constants pinned (1.1 and the four parameters);
  - stamps follow `FIT_VERSION`.
- `tests/backend/test_backend_phase8_cp2b1.py`: the stamp prefix is `mi1.1:`.

**Focused verification:**

| Run | Result |
|---|---|
| CP2B.1 modules under `OPENBLAS_CORETYPE=Haswell` | 53 passed |
| Default AVX-512 kernel with disposable PostgreSQL 16: CP2B.1 (both files), CP2A, Match Lab (`test_match_lab`, `test_match_context`, `test_match_universe`), CP3A-4 / 4B (ML-01), Your View persistence, backend CP2B.1, CP3A-4 and Your View, R2 (review fingerprint) and R2 membership | 238 passed, 0 skipped |
| Lint and formatting | clean |

No full CI run was started; none is authorised.

**Remaining limitations:**
- The recovery relies on SciPy's L-BFGS-B status code and message convention (status 2, `ABNORMAL`). A future SciPy that changes them would fail safe (no recovery; State C), and the version pins and tests would detect it.
- The derivative checks use finite differences with fixed steps, which is adequate for the smooth KL objective on the interior of the bounds.
- In CI, the AVX-512 subprocess case runs only on AVX-512 runners and is skipped elsewhere; the non-AVX-512 case runs on any AVX2 machine.
- The Screener-payload limitation (§15.23) is unrelated and remains carried into R5.

#### 15.25.1 Refinement: a non-finite gradient component is never masked (independent review, 28 Nov 2026)

**Finding (ChatGPT review of `7989977`).** `market_fit.stationarity()` reduced the gradient with `max(abs(g[0]), abs(g[1]))`. Python's `max` keeps the first argument when a comparison with NaN is false, so `max(1.0, nan)` is `1.0`, and a NaN in the **second** component could pass as a finite gradient. A NaN in the first component already propagated, and the Hessian was already checked for finiteness.

**Fix.**
- Both gradient components are now checked with `math.isfinite` before the reduction. Any non-finite component makes the returned gradient NaN, which `recovered_convergence` rejects.
- No methodology change: this enforces the approved version 1.1 rule ("non-finite numerical evidence is rejected"). `FIT_VERSION` stays 1.1 and the fingerprint is unchanged.

**Test.** `test_non_finite_gradient_component_is_never_masked[0|1]` exercises the real `stationarity` calculation, not a mocked return value:
- The objective returns NaN only at the gradient probes along one axis, so the Hessian stays finite and positive definite.
- The test asserts a NaN gradient and a refused recovery, then confirms that the same real calculation with the true objective recovers.
- On the previous code the axis-1 case fails and the axis-0 case passes, which confirms the masking.

**Focused verification:**

| Run | Result |
|---|---|
| `test_cp2b1_fit_v11.py` + `test_phase8_cp2b1.py`, default SkylakeX kernel | 55 passed |
| the same files under `OPENBLAS_CORETYPE=Haswell` | 55 passed |
| `tests/backend/test_backend_phase8_cp2b1.py` (PostgreSQL) | 1 passed |
| lint and formatting | clean |

The CP1 reconciliation is unchanged at **101 good / 30 approximate / 0 rejected** under both kernel subprocesses and in-process, with the cross-CPU tolerance of 1e-6. No full CI was run (not authorised).

### 15.26 CP2B.1 fit 1.1 accepted and closed; R3 authorised (owner, 28 Nov 2026)

- **Accepted and closed.** The CP2B.1 Market-implied Model version 1.1 convergence correction is accepted at `7989977` and `6b44a4a`, after ChatGPT's independent review of the numerical safeguard, the regression tests and the documentation.
- **Reconciliation.** The revised 131-snapshot CP1 result of 101 good / 30 approximate / 0 rejected is accepted for that historical dataset only.
- **Testing.** The focused verification is sufficient; no additional full CI run is required.
- **R2** remains accepted and closed.
- **R3 authorised** under the approved rolling-entry scope:
  - absolute personal estimated goals, never rebased, with no threshold;
  - continuity from research into the competition;
  - provenance, with Market-implied identity 1.1;
  - atomic, immutable submission of views through the R2 foundation, with the review fingerprint covering personal values;
  - ML-01 safeguards kept for contexts that are genuinely incompatible.
- **Unchanged:** R4 and R5. The missing-Screener-payload verification stays in R5.

### 15.27 R3 Absolute Your View, continuity and analytical records (implementation, 28 Nov 2026; accepted §15.28)

Authorised in §15.26 (P8-YV, P8-YV-CONT, approved R3 row of `phase8_cp3ar1_refinement.md`). **No migration**: the `app_0010` `submission_views` table and the existing `your_view_adjustments` rows hold everything. R4 and R5 are not started.

#### 15.27.1 Design (smallest change on the R2 foundation)

**A saved Your View already defines an absolute estimate.**
- A stored state is a set of adjustments made against the baseline recorded in its stamp (`<methodology>|<fixture>|<home>|<away>`).
- `your_view.saved_goals(stamp, state)` turns that into the participant's absolute estimated goals at the time: baseline + match context + factors + manual, rounded to 2 dp and kept within 0–10 goals.
- This is exactly the Match Lab's `breakdown`, and a test keeps the two identical.
- The stored row, its stamp, adjustments and `updated_at` are therefore the original provenance. No new storage is needed.

**Status `preserved` (P8-YV).** In the live research context and in rolling-entry round contexts, a stored view whose stamp differs from the latest baseline is no longer `incompatible`. It is returned as `preserved`, with:
- its original stamp and adjustments;
- its absolute `saved_goals`;
- the latest baseline stamp, separately (`current_context`).

The view is never rebased, no threshold applies, and nothing is invalidated because prices, an edition, a Goal Model estimate or version, or a market-implied fit identity (including `mi1.0` → `mi1.1`) changed.

| Action | Effect |
|---|---|
| Save | The explicit revision: the new stamp plus state |
| Reset | Back to the latest baseline, unadjusted |
| `incompatible` | Only for a genuinely invalid stored context (unreadable stamp, another fixture) |
| Historical (`settle/v1`) round contexts | Identity rule unchanged: a different stamp is `incompatible` |

**Latest baseline for rolling rounds.**
- The round context resolves its baseline from the **current edition**: estimated goals, or that edition's market-implied fit.
- A universe fixture absent from the current edition keeps its published baseline.
- The row key stays edition 1 (the round's identity), so a view is never split across editions.
- A fixture with no baseline now can still be **read** (its absolute view is preserved with `current_context` None), but not adjusted.

**Research-to-competition continuity (P8-YV-CONT).**
- A rolling-entry round context with no round-specific row **carries** the participant's live research row for the fixture, with origin `research`. Its absolute goals are unchanged and its version is 0.
- Research done during the Monday–Sunday window is therefore not repeated after Friday publication or a new edition.
- A save in the round context creates the round's own row (origin `round`). The research row is never touched; context isolation is kept.
- Historical rounds never carry research.
- Research availability and competitive eligibility stay separate: carrying a view adds no fixture to the universe and makes nothing selectable.

**Review fingerprint `view` slot (R2 foundation completed).** `review.personal_views` and `review.view_record` resolve each position's view on the server, inside the caller's transaction:

| Kind | When | Reviewed slot (display precision) |
|---|---|---|
| `personal` | active or preserved | baseline source and methodology, saved goals at 2 dp, resulting probability at 1 dp |
| `fallback` | otherwise (OD-3 hierarchy) | Goal Model, else reliable market-implied, else market, with its probability |

- `review_portfolio` and the confirmation compute identical items.
- A Your View change between review and confirmation refuses with `ReviewChanged`, naming the position. Its message now says "Prices or analysis".
- The format stays `review/v1`; no rolling round exists outside disposable test databases.

**Atomic analytical record.**
- `confirm_entry` (rolling rounds only) inserts one `submission_views` row per position, in the same transaction as the submission and from the same resolution as the reviewed digests.
- Personal rows record:
  - `baseline_source` and `methodology` of the baseline the participant adjusted;
  - the original baseline goals;
  - `original_baseline_identity`: stamp, adjustment, `saved_at`, origin;
  - the saved absolute goals;
  - the latest baseline goals and `latest_baseline_identity` (stamp, changed flag);
  - `personal_prob`, the probability of the selected outcome from `goal_model.markets(saved goals)`.
- Fallback rows record the source and probability and are never recorded as a prediction. The table's CHECK constraints enforce this split.
- Rows are insert-only (`forbid_change` triggers), and settlement and scoring never read them.
- Later model, market or Your View changes cannot alter them; a failed confirmation writes nothing. Historical rounds write none.

**Live Match Lab (research) preservation (`lab.py`, `lab_persist.py`).**
- `lab.stored_adjustment` keeps the saved absolute estimate when a research fixture's starting point changes. It re-expresses the state against the new baseline (the manual adjustment absorbs the baseline difference), so the final estimated goals are exactly the saved ones; the earlier deltas are never re-applied to the new baseline.
- `lab.adjustment_notice` explains the change: earlier baseline, latest baseline, and the kept estimate, with Reset to start again. With no starting point now, it says the estimate is kept but cannot be adjusted here.
- Account loading stores a preserved view against its own original stamp.
- Frozen round keys keep their identity rule.
- Rendering and the ML-01 mount check both go through `stored_adjustment`, so the re-expression is deterministic and never registers as an edit. The ML-01 regression tests are unchanged and pass.

#### 15.27.2 Tests

**`tests/backend/test_backend_phase8_r3.py` (new, 12, PostgreSQL):**
- `saved_goals` equals the Match Lab `breakdown`, including clipping.
- **The owner's example:** baseline 1.80 / 1.20 is adjusted to 2.10 / 1.20; a new edition gives 2.15 / 1.20; the estimate stays 2.10 / 1.20, the latest baseline is shown separately, and reading changes nothing.
- A market-implied baseline change (new fit identity, `mi1.1:`) keeps the estimate.
- Tuesday research carries into the rolling round (origin research); a round revision creates the round's own row and leaves research untouched.
- Historical rounds neither carry research nor relax their identity rule.
- Voluntary revision (new stamp, new estimate) and reset.
- Missing baseline in the current edition: preserved and readable, but not adjustable. An invalid stored context (another fixture) is `incompatible` and never used.
- The submission records provenance (original baseline, adjustment, time, origin, saved goals, latest baseline and changed flag, personal probability) and the fallbacks, atomically; the review slots are personal versus fallback.
- A Your View change after review requires re-review (position named, nothing written); after re-review the record is the revised estimate against the latest baseline.
- Submitted views are immutable (UPDATE and DELETE refused) and unaffected by later Your View, model and price changes.
- Historical confirmations write no views.
- A carried research view is recorded with origin `research`.

**Superseded-behaviour tests updated to P8-YV:**
- `test_backend_your_view.py`: a different live baseline gives `preserved`, not `incompatible`; reading never rewrites; the version-conflict rules are unchanged.
- `test_phase8_cp2b1.py`: "adjustments never transfer between starting points" becomes "the research estimate is preserved across starting points". It asserts the absolute estimate is exact (model to market-implied and back, new fit inputs, a new Goal Model version or estimate, no starting point), keeps the frozen-key identity rule and fixture isolation, and checks that the notice is shown.
- `test_your_view_persistence.py`: the stamped estimate is kept on a moved baseline.
- `test_cp2b1_fit_v11.py`: a 1.0-stamped research view is preserved; a 1.0-stamped frozen round key is still not applied, with the methodology notice.

**Focused verification (disposable PostgreSQL 16, default kernel):**
- 461 passed and 1 skipped (real Supabase Auth, unavailable locally), plus 18 passed in `test_cp2b1_fit_v11.py` after its update.
- Coverage: R3; R2 and its migration; R1; R2 membership; Your View (backend and app persistence); CP2B.1 and fit 1.1; CP2A; CP3A-1, CP3A-3 and CP3A-4 / 4B (ML-01, including the delayed-response browser tests); CP3A-5 integrated journeys; Match Lab (lab, context, universe); entries, drafts, refinements (adoption), runtime role, upgrade paths; challenge UI; the playtest refinements.
- Lint and formatting are clean.

**Performance** (70-fixture rolling rounds, five personal views and four fallbacks, eight runs):

| Operation | R3 median / max | R2 median |
|---|---|---|
| `review_portfolio` | 14 ms / 18 ms | 4 ms |
| `confirm_entry` | 88 ms / 147 ms | 81 ms |

No full CI was run (not authorised).

#### 15.27.3 Limitations and items carried forward

- **Participant interface for rolling rounds is R4.** The Dash Weekly Challenge does not yet send review digests for rolling rounds, show the preserved estimate beside the latest baseline in the competition view, or present the carried research view there. R3 delivers the services, the live research preservation and the records that R4's unified list and states will use. The Weekly Challenge's browser-side personal probabilities (`integration.py`) keep the historical frozen identity rule, which is correct for historical rounds.
- **Precedence:** once a participant saves a competition-specific view for a fixture, later research edits for that fixture no longer flow into the round (round row before research row). This is simple and predictable, and is documented for R4 wording.
- **No baseline now:** a preserved absolute view is kept and recorded at submission, but cannot be adjusted until a baseline exists. Reset is always available.
- **Missing Screener payload:** unrelated to R3 and still carried into R5 (§15.23).

**Files changed:**
- `src/diski9/backend/services/your_view.py` (preserved, carry, current edition, `saved_goals`, `view_in`)
- `src/diski9/backend/services/review.py` (`baseline_parts`, `personal_views`, `view_record`, view slot)
- `src/diski9/backend/services/entries.py` (atomic `submission_views`, message)
- `src/diski9/app/lab.py` (preserved research estimate, notice, explicit stamp)
- `src/diski9/app/challenge/lab_persist.py` (preserved load)
- tests:
  - `tests/backend/test_backend_phase8_r3.py` (new);
  - `tests/backend/test_backend_your_view.py`;
  - `tests/test_phase8_cp2b1.py`;
  - `tests/test_your_view_persistence.py`;
  - `tests/test_cp2b1_fit_v11.py`
- this record and the decision register

#### 15.27.4 Review refinements (independent review of `44e91d5`, 28 Nov 2026)

ChatGPT's inspection raised four edge cases. I investigated each, demonstrated the defects on the `44e91d5` code, and corrected them with the smallest change: no migration and no storage redesign. The precedence rule, historical compatibility and the R4 interface deferral are unchanged.

**1. Saved personal opinion with zero effective adjustment: frontend defect, corrected.**
- **Scenario:** baseline 1.80 / 1.20, saved 2.10 / 1.20 (+0.30 home), latest baseline 2.10 / 1.20.
- **Backend: correct already.** It returns `preserved` with saved goals 2.10 / 1.20, the review slot is `personal`, and the submission records a personal row with the original provenance.
- **Match Lab: defect.** The re-expressed state was all zeros, so `has_adjustment` was False and `user_estimates` returned None. The "Adjusted by you" pill and the Your View probabilities disappeared.
- **Second issue:** an input that changed nothing (for example an unusable value) still saved the re-expressed state with the new stamp. That is a persistence write that replaced the original provenance without any revision.
- **Correction (`lab.py`, `app.py`):**
  - A re-expressed preserved view carries a `_kept` marker. `has_adjustment` treats it as a personal view, and `normalise_state` keeps the marker through the mount and restore paths, so ML-01 still sees no edit.
  - The Match Lab callback writes nothing when an input leaves the numbers unchanged.
  - An explicit edit or Reset removes the marker and is the revision. Reset still returns to the latest baseline.
- If the baseline moves again, the original stamp and adjustment are untouched, so the estimate stays 2.10 / 1.20.

**2. Limits and absolute consistency: defect at the clipping boundary, corrected.**
- **Defect:** re-expression added the baseline difference to the manual adjustment. When the original raw estimate was clipped (outside 0–10 goals), the re-expressed manual could exceed the server's ±19 limit. Example: 0.05 → 9.99 gave a manual of −19.94, so the participant's next save would be refused, although the displayed estimate was correct.
- **Correction:** the manual adjustment is now re-expressed from the saved **final** estimate (`final − new baseline − B − C`). The final value is already within 0–10 and on 2-decimal steps, so the estimate cannot change and the manual adjustment always stays within ±19.
- **Verification:** 30 baseline pairs × 5 states (context and category limits, ±10 manual with clipping above 10 and below 0, sub-cent edges). Displayed estimate = Your View probabilities = server `saved_goals` (the submitted value) in every case. The re-expressed numbers always pass the server's validation, and moving back to the earlier baseline keeps the same estimate.

**3. Context validation: frontend defect, corrected.**
- **Defect:** the Match Lab stamp parser accepted `nan`, `inf`, exponent and negative baselines, which the server rejects.
- **Correction:** the parser now uses `lab.STAMP_RE`, identical to the server's `_CONTEXT_RE` (a test asserts the patterns are equal).
- **Verification:**
  - Malformed, non-finite, negative, wrong-precision, oversized, extra-field and other-fixture stamps are rejected by both sides and never used.
  - Earlier methodology identities (`1.0`, `mi1.0:…`, `goal-model-0.9`) stay valid.

**4. Review and submission consistency: a narrow review race, corrected.**
- **Confirmation was already coherent.** Prices, views and records are read after the round lock in one transaction, and an edition writer waits for that lock.
- **Defect:** `review_portfolio` read the current edition for the selections and then resolved Your View with a separate "current edition" lookup. Under READ COMMITTED, an edition committed between the two could mix editions in one review. Confirmation would then refuse with `ReviewChanged`, so this failed safe, but the review itself was inconsistent.
- **Correction:** `personal_views(..., edition_id)` and `your_view.view_in(..., edition_id=)` pin the latest baseline to the edition of the reviewed or confirmed selections, in both review and confirmation.
- **Tests:**
  - Pinned resolution uses the reviewed edition, not a later one.
  - A Your View save committed during a confirmation (after its views were read) is not mixed into the record: the reviewed estimate is recorded.
  - An edition published during a confirmation waits; the submission's edition and the recorded latest baseline are the reviewed edition's, and the new edition lands afterwards.
  - `submission_views` rejects TRUNCATE, in addition to the existing UPDATE and DELETE checks.

**New tests:**
- `tests/test_phase8_r3_edges.py`, 46 tests:
  - zero-effective preserved view (display, probabilities, notice, no write, a second baseline move, server agreement);
  - no-op inputs write nothing, while Reset and edits revise;
  - 30 limit and clipping cases;
  - stamp parity and invalid stamps never used.
- `tests/backend/test_backend_phase8_r3.py`, +5:
  - zero-effective view through review and submission;
  - edition pinning;
  - concurrent Your View edit;
  - concurrent edition;
  - TRUNCATE refusal.
- **Proof against the original code:** zero-effective `has_adjustment` = False and estimate None; clipped re-expression manual −19.94 refused by the server; `nan` stamp parsed.

**Focused verification (disposable PostgreSQL 16):**

| Run | Result |
|---|---|
| R3 backend + edges | 63 passed |
| Affected regressions: R3, R2, R1, Your View, app persistence, entries, refinements, runtime role, CP2B.1 and fit 1.1, CP2A, CP3A-1 / 3 / 4 / 4B (ML-01, including the browser tests), CP3A-5, Match Lab, challenge UI, playtest, `test_app` | 504 passed, 1 skipped (real Supabase Auth) |
| Lint and formatting | clean |

No full CI was run (not authorised).

**Files:**
- `src/diski9/app/lab.py`
- `src/diski9/app/app.py`
- `src/diski9/backend/services/your_view.py`
- `src/diski9/backend/services/review.py`
- `src/diski9/backend/services/entries.py`
- `tests/test_phase8_r3_edges.py` (new)
- `tests/backend/test_backend_phase8_r3.py`
- this record

### 15.28 R3 accepted and closed; R4 planning requested (owner, 28 Nov 2026)

- **Accepted and closed.** R3 is accepted at `44e91d5` and `0443b94`, after ChatGPT's independent review of the production changes and regression tests in `0443b94`.
- **Review defects.** All four are satisfactorily addressed:
  - a zero effective adjustment remains a personal view;
  - unchanged inputs do not overwrite provenance;
  - adjustment limits never alter a saved absolute estimate;
  - review and confirmation use one consistent price edition.
- **Testing.** The focused regression result of 504 passed and 1 skipped (real Supabase Auth) is accepted. No additional full CI run is required at this stage; the latest full CI remains run 181.
- **R1, R2 and CP2B.1 fit 1.1** remain accepted and closed.
- **Next: R4, participant-facing rolling-entry integration.** The owner has asked for the implementation sequence, sub-checkpoints, acceptance criteria and effort estimate for review before any R4 coding. R4 coding has not started.
- **Unchanged:** R5 (including the missing-Screener-payload verification), CP3B, CP2B.2 and CP4. No full CI, hosted activation, protected-database change, live provider request, deployment, merge, tag or release is authorised.

### 15.29 R4 sequence and decisions approved; R4-A and R4-B authorised (owner, 28 Nov 2026)

**Sequence and stops**
- R4-A: state resolver and fixture list model.
- R4-B: unified list, Home and countdown. R4-A and R4-B may be implemented together, in separate logical commits.
- **Stop** after R4-B for independent review and owner visual acceptance.
- R4-C: Match Lab, builder, review and confirmation.
- **Stop** after R4-C for independent review and owner functional acceptance.
- R4-D: recovery tracker, focused verification and documentation.
- **Stop** for final R4 acceptance.
- Estimate: **18–26 h** accepted.

**Decisions**
1. **Frozen/latest toggle** retired for rolling rounds: participants automatically see the appropriate latest prices and probabilities. Historical rounds keep their original frozen analytical context; submitted portfolios stay immutable.
2. **One interface for v3 and v4, not one rule set.** The state resolver respects each round's bound rules, schedule, deadline, analytical context and eligibility. v3 rounds keep their common deadline, frozen snapshot, Your View identity rules and submission behaviour. v4 rounds use rolling editions, the fixed Sunday deadline, the per-fixture cutoff and R3 continuity. Rolling rules are never applied retrospectively.
3. **Credit Recovery Probability tracker** always uses market probabilities, labelled, and equals the Analyser's market-based P(≥ 100 credits) exactly. Switching the Analyser to Your View does not change it. Circular, recycling-inspired, dark theme, responsive. No new calculation, risk classes or source selector.
4. **Review stops** as above (one additional stop after R4-C).

**Clarifications**
1. During the competition, eligible competitive selections use the latest published edition; research-only fixtures keep the latest research information. Research is never restricted to the competitive universe.
2. A countdown reaching Friday's scheduled opening never implies publication: the client refreshes the state once and the display follows the actual round state. The backend enforces the Sunday close independently of the countdown.
3. Temporary unavailability, stale prices or changing eligibility never silently remove, replace or discard draft selections or saved Your View estimates. Affected selections are explained; the participant may revise, or continue when eligibility returns. Confirmation safeguards stay mandatory.
4. The Monday–Sunday research window is separate from the competitive round lifecycle: a new research week never alters an earlier submitted portfolio or its settlement.
5. The complete approved R4 scope and all R1–R3 safeguards, including the R3 edge-case corrections, are preserved.

**Authorised:** R4-A and R4-B, focused local tests on disposable databases. **Not authorised:** full CI, migration, hosted activation, protected-database changes, live provider requests, deployment, merging, tagging or releasing. R4-C starts only after explicit acceptance of R4-B.


### 15.30 R4-A and R4-B: participation states, research week, Home, countdown and one list (implementation, 28 Nov 2026; accepted §15.33)

Authorised in §15.29. **No migration**, no new table or column, no provider request. R4-C and R4-D are not started.

#### 15.30.1 R4-A: one state resolver and the list model

- **Research week** (`home.research_week`): Monday 00:00 SAST to the following Monday 00:00 SAST, end exclusive; `in_research_week` keeps only fixtures that have not kicked off. A fixed calendar week, not a rolling seven days and not a snapshot. Separate from the round lifecycle: a round whose fixture window ended before this week began is a previous round and never sets this week's state.
- **State resolver** (`home.challenge_status`, the existing function extended; no second state module). States: preparation, scheduled (publication day; also "awaiting publication" after the scheduled time, because publication is manual), open, submitted, temporarily unavailable (stale prices / too few eligible selections), closed, no challenge, and the technical "temporarily unavailable".
  - Each round's own rules: a historical (`settle/v1`) round uses its frozen snapshot and common deadline and never consults edition availability; a rolling (`rolling/v1`) round uses `editions.round_availability` of its latest edition.
  - Pause reason: `editions.Availability.feasible_if_fresh` (computed only when paused, by the same feasibility rule with the freshness check skipped) gives `pause_reason` `stale` or `insufficient`. Display only; no rule depends on it.
  - Display only: the backend enforces the close; the resolver reports closed at the deadline.
- **List model** (`pages.fixture_list`, `pages.research_only`, `pages.list_context`):
  - challenge fixtures with offers keep their outcome buttons (eligibility unchanged);
  - a rolling round's universe fixture without offers in the latest edition: "Not currently eligible" (historical rounds unchanged);
  - this week's fixtures outside the universe, from the latest research data: "Research only", Match Lab link (`ctx=research`), never selectable;
  - the challenge's fixtures first (their usual order, so the builder's pages are unchanged), then research-only fixtures by kickoff; started fixtures leave the list unless they hold one of the participant's selections; outcome filters (market, bucket, available, probability) show offers only; team, league and date filters apply to all.

#### 15.30.2 R4-B: Home, one list, countdown

- **No toggle or selector.** The Research only toggle, the hidden universe selector and the research list's date picker are removed. The research list shows this week (today to Sunday; started fixtures removed).
- **Which list** (`home.builder_list_shown`, written to the `pb-mode` store): the challenge list (with research-only fixtures) while a challenge is open, paused or submitted - a draft is never hidden by a pause; otherwise the research list. The demonstration round (reachable from Home's "Try the demonstration round" when no challenge is open) is played in the builder.
- **Home**: two cards, always both - Learn & Research (Monday–Thursday; "N matches to analyse this week", Analyse matches, Training Ground) and Apply & Compete (Friday–Sunday; status line, countdown, fixture window, the state's action). Side by side from 768 px; on phones Apply & Compete first Friday–Sunday. Actions follow §8; never a disabled button. The navigation tab "Portfolio Build" is renamed **Home** (route `/` unchanged).
- **Countdown**: the server supplies `{kind, target, server time}` once; a clientside callback (`dcc.Interval`, 60 s) updates the text with the server-clock offset; no server or provider request. Blue before opening, teal while open, amber below two hours. At zero the browser triggers **one** Home refresh (`pb-refresh`), which re-reads the round; the shown state is the actual one (a scheduled opening never implies publication).
- **Home refresh on change**: Home re-renders when the participant's submission, draft or demonstration status changes (a signature), not on every pick.

#### 15.30.3 Tests (focused)

- `tests/test_phase8_r4ab.py` (new, 31): research week boundaries; the state matrix; historical versus rolling rules; previous-week rounds; countdown wording and tones (Python and the JavaScript function in node, including the single refresh and clock skew); Home cards and actions in every state; phone order; layout mode; route, demo and refresh callbacks; the unified list; pause reasons; a browser journey at 390, 768 and 1280 px (two cards, no toggle, no idle server requests, the demonstration round from Home).
- `tests/backend/test_backend_phase8_r4ab.py` (new, 4, PostgreSQL): a rolling round open → stale (seven-hour-old edition) → recovered; too few eligible selections; a historical round never uses edition availability; Home and the "Not currently eligible" card for a real round.
- `tests/backend/test_backend_phase8_r4ab_browser.py` (new, PostgreSQL + browser): preparation, open, closing soon, stale, closed and no challenge at three widths, with screenshots.
- Updated for the removed toggle, selectors, date picker and the Home tab: CP3A-1, CP3A-2 (Research only tests replaced), CP3A-3, CP3A-4B, CP3A-5 (adapted; needs a real Supabase Auth server, not run here), CP2A, challenge UI, challenge state, playtest, Your View persistence, match universe, A3 guidance, app.
- Test data: the shared `data` and `valued` fixtures now use a Monday clock (T0 + 20 h): T0 is a Sunday, whose fixed week has no upcoming fixtures left.

#### 15.30.4 Limitations and items carried forward

1. **Drafts across editions (R4-C).** A rolling round's new edition with a changed price still takes that selection out of the draft with a listed note (`state.migrate_draft`, unchanged). Clarification 3 (no silent removal; continue when eligibility returns) is implemented with the builder, review and confirmation in R4-C. R4-B only guarantees the draft stays visible while paused.
2. **Frozen/latest toggle, frozen-snapshot notice and the builder's status strip (R4-C).** Decision 1 (latest edition, toggle retired for rolling rounds) is applied with the Match Lab and builder in R4-C. Until then the builder beneath Home still shows its own strip ("Round open", frozen note) during a pause; Home's card shows the actual state.
3. **Per-fixture cutoff in the list (R4-C).** Fixtures past their 15-minute cutoff are not yet labelled in the builder; the backend refuses them (R1/R2).
4. **"Awaiting publication" wording** on the publication day after the scheduled time is new wording within the §8 matrix; for visual acceptance.
5. Research-only cards show no probabilities (the Match Lab has them).
6. `results_payload`'s frozen Weekly Challenge table path is no longer reachable from the interface; kept (tested) and listed for R5 clean-up.
7. The CP3A-5 integrated journey is adapted but not executed here (it needs a real Supabase Auth server); R5 rewrites it as the simulated weekend.
8. `test_a3_guidance_browser::test_browser_challenge_guidance_terms_and_underdog_warning` failed once in one of two long focused runs and passed in the other and in three separate runs; recorded as intermittent (cause not captured).

### 15.31 R4-A/R4-B review refinements (owner and independent review, 28 Nov 2026; accepted §15.33)

Focused refinements; no new stage, no migration, no provider request. R4-C not started.

**Approved decisions recorded**
- **Countdown colour (supersedes the two-hour transition of P8-CD only):** blue before the scheduled opening; **amber whenever the challenge is open**, whatever time remains. No teal countdown, no colour change at two hours. Browser-side execution, the single refresh at expiry and the manual publication safeguards are unchanged.
- **Countdown icon:** a static outlined clock from the existing icon library (`ic-clock`, drawn in `currentColor`), left of the text, blue or amber with it; no animation. The browser updates only the text span.
- **Typography:** the Apply & Compete status sentence and the countdown are larger and bolder (countdown responsive, 17–22 px, one line at every width); card day labels and headings larger; the Home introduction larger with responsive sizes.
- **Wording:** "Next challenge scheduled to open Friday at 08:00 SAST." and "Open until Sunday at 14:00 SAST — N matches available." (times from the schedule and round, never hard-coded).
- **Cards:** equal width side by side from 768 px with equal height; the actions sit at the bottom of both cards so headings and actions align; natural heights and the state-dependent order on phones. Simple CSS (flex column, `margin-top: auto`), no layout mechanism.
- **One How to play:** a single permanent expander directly beneath the two cards, collapsed, in every Home state (`pages.home_rules`: the published round's rules, else the schedule's; never the demonstration round's). Removed from the Apply & Compete actions, the builder and the builder's unavailable page. The research list's probability methodology section follows it.
- **Learn & Research:** "Research available throughout the week." The count is the number of **distinct** upcoming fixtures available for analysis this research week: the research data and the published challenge's own fixtures, each once, independent of list filters (`pages.week_fixture_count`).
- **Additions approved:** "Try the demonstration round" (practice only: never competitive results, championships or achievements) and the awaiting-publication wording.

**Findings and changes**
1. **Research-only cards show probabilities** from the research table's own display values (`ScreenerData.row`: the cached Goal Model 1X2 probabilities, "D9", and the fresh market consensus, "Mkt"). No model fitting and no provider request. A missing source is said, never substituted. Market-implied Estimated Goals are not shown on these cards because they need a fit; the Match Lab shows them, following the approved hierarchy. Still never selectable.
2. **Responsive:** the research table's horizontal scroll stays inside `.table-wrap` (`overflow-x: auto`; the page never scrolls sideways at 390, 768 or 1280 px; phones use the research cards). The three Match Result outcomes sit on one row on phones (≤ 600 px).
3. **Mobile navigation footprint** (account row plus a two-column tab grid, about 170 px tall at 390 px) is recorded as a future usability consideration; not redesigned.
4. **Previous weekend's round (corrected):** a round now belongs to the research week its fixture window **starts** in. Before, a historical window ending on Monday or Tuesday (still locked or settling) set the new week's state to "Entries closed". Now this week's schedule decides.
5. **Edition consistency (finding; R4-C):** Home's availability count (`editions.round_availability`, its own read of the current edition) and the list (the backend's cached published snapshot) are separate reads, so during a concurrent edition publication they can briefly describe adjacent editions. Display only; confirmation is unaffected (R2/R3 pin one edition). R4-C will compute Home's availability from the same snapshot the list uses (the existing `editions.availability` on that snapshot); no new service or locking.
6. **Intermittent A3 browser test:** the failure was not captured. Since R4-B, the first pick in the builder re-rendered all of Home (the draft flag was part of Home's signature), adding a server round-trip and a DOM replacement above the list while the test's next pick was in flight. This is the only R4 change in that journey's path, and the only plausible cause found. Home's signature now holds only the submission and demonstration mode. A small callback (`home_action_label`) updates only the Build / Continue wording, so a pick never re-renders Home. No assertion, wait or retry was changed.

**Screenshots** (synthetic data in a disposable database, labelled on each image): scheduled opening (the next Friday 08:00 SAST), open with more than two hours left (closing the next Sunday 14:00 SAST), approaching the deadline (95 minutes), paused, entries closed, no challenge; at 390, 768 and 1280 px.

### 15.32 R4-A/R4-B final presentation refinements (owner, 28 Nov 2026; accepted §15.33)

Presentation only; no change to states, schedules, business logic, historical rounds or the R4-C items. No migration, dependency, service or provider request.

1. **Introduction:** no width limit; it spans the content width, aligned with the cards, and wraps naturally (same wording, typography and left alignment).
2. **Informational cards.** Neither card holds a button or link any more.
   - **Learn & Research:** the distinct weekly count, "Research available throughout the week." and "Explore matches in the Match Lab and develop your skills in the Training Ground."
   - **Apply & Compete:** day label, heading, status badge, credits / picks / challenge line, championship, status sentence, countdown and fixture dates.
   - **Layout:** the bottom-aligned action rows, the flex column and its spacer are removed. Heights follow the content; side by side the grid keeps equal widths and heights; phones keep natural heights and the state-dependent order.
3. **Access verified before removal** (every former destination stays reachable in every applicable state):

| Removed | Still reached by |
|---|---|
| Analyse matches (scrolled to the list) | The research list shows directly below Home whenever no challenge accepts entries; while one is open, research-only fixtures are in the challenge list below |
| Training Ground link | The Training Ground tab |
| Build / Continue your portfolio (scrolled to the builder) | The builder, with any existing draft, shows directly below Home whenever the challenge is open, paused or submitted |
| View my portfolio, My Challenge (submitted, closed) | The My Challenge tab |
| View leaderboard (too few eligible) | The Leaderboard tab |
| Try the demonstration round (card) | The **only** Home route, so it moved, as instructed, inside the single How to play expander (same `pb-demo` action and reducer; offered only in preparation, scheduled and no challenge), with a note that it is practice only and never counts toward results, championships or achievements |

   The scroll-to-list callbacks and the Build / Continue label callback are removed with their buttons.
4. **Countdown colour (supersedes the blue scheduled-opening colour of §15.31 / P8-R4AB-REFINE):** amber (#F2B84B) in every countdown state - scheduled to open, open, approaching the deadline. The outlined clock always takes the text colour. Calculations, minute updates, the single refresh at zero and the server-side safeguards are unchanged. Headings and status badges keep their colours.

**Tests:** the card tests now assert no buttons or links in either card in any state; the demonstration action appears inside How to play only when no challenge is open; the introduction spans the content width; amber countdown and clock in every state at 390, 768 and 1280 px; no page-level horizontal overflow. The browser journeys that entered the demonstration round open How to play first.

### 15.33 R4-A and R4-B accepted and closed; R4-C authorised (owner, 28 Nov 2026)

- **Accepted and closed** at `682529e` (code) and `4bef6f4` (record), after the independent review. The focused regression (655 passed, 1 skipped: real Supabase Auth) is accepted.
- **Approved:** the final presentation refinements, including removal of the additional redundant card links ("View my portfolio", "View leaderboard", "My Challenge"), whose destinations are the navigation tabs.
- **Homepage presentation is final:** no further redesign in R4-C.
- **R4-C authorised** under the approved R4 plan (§15.29), with particular attention to:
  - draft selections and saved absolute Your View estimates preserved across price and edition changes;
  - the latest published competitive edition used consistently across Home, the fixture list, the Match Lab, portfolio analysis and submission review;
  - Home's availability counts and status reconciled with the builder;
  - frozen-price wording, technical round identifiers and the frozen/latest toggle removed for rolling rounds, historical rounds unchanged;
  - individual fixture cutoffs, the fixed Sunday 14:00 SAST deadline and the Friday–Sunday window applied correctly;
  - research access throughout the Monday–Sunday week, including research-only fixtures;
  - temporarily unavailable selections never silently disappearing from a draft;
  - all submission, freshness, eligibility, provenance and historical integrity safeguards preserved.
- **Authorised:** focused testing on disposable databases. **Not authorised:** full CI, live provider requests, protected-database access, hosted deployment, merge or release. Stop after R4-C; R4-D and R5 need further approval.

### 15.34 R4-C: one edition, kept drafts, cutoffs, review and confirmation for rolling rounds (implementation, 28 Nov 2026; refined §15.35; accepted §15.36)

Authorised in §15.33. **No migration**, no new table, column, dependency or provider request. Homepage presentation unchanged. Every change applies to rolling-entry (`rolling/v1`) rounds only; historical (`settle/v1`) rounds keep their frozen snapshot, common deadline, wording, identity rules and draft behaviour. R4-D and R5 are not started.

#### 15.34.1 One shared view of a rolling round (`app/challenge/rolling_ui.py`, new)

- **One read.** Home, the fixture list, the builder strip and tracker, the Match Lab panel and the review all derive from the backend's cached `(round view, latest edition)` pair, with the services' own rules: `editions.availability` on that edition, `rolling.closed_fixtures` with the round's bound schedule buffer, and edition 1 as the published universe. The buffer and edition 1 are immutable per round and cached (`persist.Backend.round_extras`).
- **Home reconciles with the builder** (§15.31 finding 5 closed): `home.rolling_availability` now computes from the same snapshot the list shows, never a second read of the current edition. Home's "N matches available" equals the builder strip's "Matches available N".
- **Open until the fixed close.** `persist.Backend.availability` no longer applies the historical snapshot's common deadline (first kickoff minus buffer) to rolling rounds: they are open until the round's Sunday close, locked after it or once the round is locked. (Before, the builder showed "locked" from the first fixture's cutoff; found by the R4-C tests.)
- `problem(key)` gives why a draft selection cannot be confirmed now, in the review service's order: `closed` (past its cutoff), `unavailable` (not offered or not eligible in the latest edition), `stale` (price evidence too old).

#### 15.34.2 Drafts across editions (clarification 3)

- **Nothing is removed.** For rolling rounds `state.migrate_draft` keeps every selection; `state.edition_notes` lists a changed price ("price updated (odds a → b)"), a temporary unavailability or a passed cutoff, with `kept`. Only the latest note per selection is shown. For signed-in participants `persist.hydrate` produces the same notes when the page meets a new edition, and keeps the label of a held selection.
- **Server: held selections.** `drafts.save_draft` (rolling rounds) accepts an **already saved** selection that is temporarily unavailable in the current edition: it stays in the draft, keeps its match and takes no part in the bucket rules. A new selection is never accepted this way, and confirmation still refuses it (`validate_selections` without `keep`). This supersedes R2's refusal of the whole save (one R2 test updated, see 15.34.6).
- **Builder.** A "Needs attention" box in the tracker lists each selection that cannot be submitted now (Closed / Temporarily unavailable / Price updating), explains it and offers Remove. Picking another outcome on a held match asks to replace it; a held selection keeps its place among the nine; a match past its cutoff cannot be picked.
- **Paused rounds:** a ribbon with the same message as Home (prices being updated, or too few eligible matches); the draft stays editable.

#### 15.34.3 Fixture list and cutoffs

- Each selectable rolling fixture shows "Selections close {day time}" (kickoff minus the bound buffer).
- A fixture past its cutoff becomes a "Closed" card (never selectable); after kickoff it leaves the list unless it holds a selection.
- Universe fixtures the latest edition no longer prices are listed from edition 1 as "Not currently eligible" (membership frozen at publication, eligibility not). Research-only fixtures are unchanged.

#### 15.34.4 Wording, identifiers and the frozen/latest toggle (decision 1)

- **Builder:** the rolling status line shows Status, Closes, Prices updated and Matches available; no round code, no "Frozen". The snapshot notice is replaced by: prices are the latest published update; each prediction is accepted at the price shown when submitting; a submitted portfolio never changes. Legend: "the latest reference odds; the odds when you submit set your payout".
- **Match Lab:** a rolling round's fixture uses the latest edition (a universe fixture the latest edition dropped keeps its published baseline, as the server's round context does). The "Use latest available data" switch is hidden; links from an earlier edition stay valid (same round, fixture in the universe; historical rounds still need the same snapshot). Context line "Weekly Challenge · Prices updated …", no round code; frozen notes replaced. The challenge panel says "Not currently eligible" or "Closed" for such universe fixtures.
- **My Challenge and confirmation:** "This weekend · {window}" instead of the round code; Closes and Prices updated instead of Published/Frozen; "None: a submitted portfolio is final"; no withdraw button (R1 irrevocability). History, leaderboards and past-round cards keep round names.

#### 15.34.5 Your View continuity, review and confirmation

- **Saved absolute estimates kept** (P8-YV, P8-YV-CONT). For rolling rounds the builder's Your View probabilities come from each fixture's stored state applied to the baseline its **own** stamp records (`integration.rolling_personal`), so a new edition or baseline never changes or discards it; the round's own view first, otherwise the participant's research view (carried, as the server does). Account loading (`lab_persist._load_rolling_round`) resolves every round and carried research view the server returns (`your_view.saved_live_fixtures`, read-only, no fitting) and stores each against the stamp it was made against. The Match Lab applies R3 preservation to rolling round keys (`_preserve`); frozen keys of historical rounds keep the identity rule.
- **Review (signed-in, rolling):** the page calls `review.review_portfolio` and shows the reviewed odds and market probability, a **Basis** column (Your View {p}% for a personal prediction; Diski 9 / Market-implied / Market for the fallback, never called a prediction), every problem (blocking submission), "Closes …" instead of the round code, "Submit final portfolio", and the final-submission footer. The reviewed digests are sent with the confirmation (`reviewed` store → `persist.confirm(reviewed=...)` → `entries.confirm_entry`); the idempotency key includes them, so a re-review is a new request.
- **A change in between** (`ReviewChanged`, `PriceExpired`, `FixtureClosed`): nothing is written; the message names the affected matches ("Affected: … Nothing was submitted.") and the review is shown again with the latest values; the next Submit sends the new digests. All R2/R3 safeguards (locks, freshness at the actual time, fixture cutoff, copied values, `submission_views`, immutability) are unchanged and enforced by the services.

#### 15.34.6 Tests (focused; disposable PostgreSQL 16)

- `tests/backend/test_backend_phase8_r4c.py` (new, 12): Home and builder read one edition (Home never reads the edition separately); historical builder unchanged; account draft kept across an edition with a changed price and a dropped match (notes, label, held selection saved, a new unoffered pick refused, held never confirmable); guest draft kept and explained; cutoff labelled and enforced; held match replaced, not duplicated, and keeps its place; review digests and a changed price refused with the match named, then confirmed; problems listed and submission blocked when prices are stale; saved absolute Your View kept (and the historical rule unchanged; research carried); Match Lab follows the latest edition with an older link; Match Lab wording, rolling versus historical.
- `tests/backend/test_backend_phase8_r4c_browser.py` (new, signed-in participant with the fake auth provider; three open tabs at 390, 768 and 1280 px while Python publishes editions 2–4): rolling strip and cutoff labels, a Closed match; notes and Needs attention after edition 2; the draft complete again after edition 3; review with nine Basis values, no withdraw, "Submit final portfolio"; edition 4 then Submit: refused with the match named, then confirmed; no page-level horizontal overflow.
- **Focused regression** (46 files: the R4-A/B list plus R4-C, entries, refinements, runtime role, drafts): **724 passed, 1 skipped** (real Supabase Auth), 15 min; the Match Lab wording test added afterwards: 1 passed. `ruff check` and `ruff format --check` clean on the changed files. No full CI (not authorised).
- **Legitimate test changes** (requirements that changed; no assertion weakened elsewhere):
  - `test_backend_phase8_r2.py::test_consumers_read_the_right_edition`: saving a draft with a selection the current edition omits is now accepted with the selection held (clarification 3); the review still reports `not_on_sheet` and the draft cannot be confirmed.
  - `test_app_persistence.PinnedBackend` returned edition 1; the real backend has returned the latest edition since R2. It now matches the real backend (historical rounds: identical). The test-only gap was hidden while Home read availability separately.
  - `test_backend_phase8_r4ab.py`: its fake backend returns the latest edition and the round extras, like the real one.
  - `test_phase8_cp3a4.py`: passes the new `reviewed` state argument to the `reduce` callback.

#### 15.34.7 Limitations and items carried forward

1. **A returning selection whose bucket changed** can leave a draft of nine that no longer fits 4/3/2; the tracker says so and the participant removes or replaces a pick. A save that would still be invalid is refused as before (reload offered).
2. **A new pick that becomes unavailable between click and save** (an edition in between) is refused with the reload option, not held: only already saved selections are held.
3. **Open pages** meet a new edition on the next action or page load (backend cache a few seconds); there is no push.
4. **Guests** see the rolling review without the Basis column (no server review) and cannot submit (unchanged).
5. **Match Lab in the browser journey:** the synthetic fixtures have no football-store analysis, so the rolling Match Lab is verified without a browser (resolution and wording tests).
6. **Unchanged and carried:** R4-D tracker; R5 (missing Screener payload, initial universe limitation, CP3A-5 rewrite, unreachable frozen `results_payload` and Screener challenge-universe paths); the Weekly Challenge view of the Screener remains historical-only and unreachable from the interface.

### 15.35 R4-C refinement and verification (owner and independent review, 29 Nov 2026; accepted §15.36)

Narrow checkpoint before formal R4-C acceptance. No migration, dependency, provider request or new infrastructure. Historical rounds unchanged. R4-D and R5 not started.

**Accepted limitations (owner):** action-based price refreshes on open pages, refusal of a newly unavailable selection between click and save, guest submission restrictions. **Carried into R5:** the Match Lab browser journey (integrated verification).

#### 15.35.1 Mobile fixture card (item 1)

- **Cause:** the card's meta row (league, kickoff, and R4-C's "Selections close …") did not wrap, so at 390 px the three items squeezed the league and date into narrow columns.
- **Correction (CSS only):** the meta row wraps; each item stays on one line; at ≤ 600 px the cutoff takes its own line beneath league and kickoff. The Match Lab link keeps its place. Desktop and tablet unchanged.
- **Verified in the browser** at 390, 768 and 1280 px: each item on one line, league and kickoff on the same row, cutoff on its own line only at 390 px.

#### 15.35.2 Research and competitive counts (item 2)

- **Meanings:**
  - Learn & Research "N matches to analyse this week": distinct upcoming fixtures in this research week (Monday 00:00 to Monday 00:00 SAST, started fixtures excluded), from the research data **and** the published challenge's own fixtures.
  - Apply & Compete "N matches available": fixtures with at least one usable offer in the latest edition (eligible, fresh, before their 15-minute cutoff).
- **Relationship:** the competitive window (Friday 00:00 to Monday 00:00) ends with the research week, so every competitive fixture is researchable. With consistent data the research count is always at least the competitive count.
- **The 13 versus 19 in the R4-C screenshots was synthetic:** the development helper spread 20 fixtures two hours apart from the test's clock (early Sunday), so several kicked off after Monday 00:00. Those were competitive but outside this research week.
- **One genuine gap, corrected:** a published fixture that a later edition no longer prices is still listed ("Not currently eligible") and opens in the Match Lab, but was not counted for research unless the research data also held it. `pages.week_fixture_count` now includes the round's published universe (edition 1).
- **Verified** on a representative weekend (20 fixtures Friday 13:00 to Sunday 12:30 SAST, two research-only weekend fixtures, one past and one next-week fixture):
  - research count 22 on Friday; competitive fixtures a subset of it;
  - on Saturday both drop consistently: started fixtures leave research, and fixtures past their cutoff leave competition first;
  - a dropped published fixture is still counted.
- **Browser evidence** on the approved window: 21 for research (20 competitive plus one research-only) and 20 for competition.

#### 15.35.3 Fixed weekly windows (item 3)

- **The Saturday 28 November to Tuesday 1 December window in the R4-C screenshots came only from the development test helper,** which creates its round with a window around its synthetic kickoffs.
- **Real scheduled rounds** take their window from the schedule's `window_rule` (`rounds.weekly_window`) and their close from `publish_rule.entry_close` (R1).
- **Verified:**
  - schedule v4 resolves ISO week 49 of 2026 to Friday 4 December 00:00 to Monday 7 December 00:00 SAST, closing Sunday 6 December 14:00 SAST;
  - the research week of that Friday is Monday 30 November 00:00 to Monday 7 December 00:00. The endpoint is excluded (Sunday 23:59:59 is in; Monday 00:00 starts the next week), and the competitive window ends at the same instant;
  - the fixture cutoff is kickoff minus 15 minutes exactly (open at 14:44:59 for a 15:00 kickoff, closed at 14:45:00);
  - end to end on the services, a rolling round on next weekend's real window is published with the Sunday 14:00 close; a fixture at the exclusive window end is refused at publication; Home shows "Fri – Sun"; the rolling view uses the 15-minute cutoff.
- **Representative screenshots** use this weekend's real window: Friday 27 to Sunday 29 November, "Closes today at 14:00 SAST".

#### 15.35.4 Edition consistency (item 4)

- **Genuine issue, corrected.** `rolling_ui.context(service, snap)` returned None when the caller's edition was not the backend's current one, or when the round's extras could not be read. Callers then took historical paths. The most serious was draft migration: a rolling draft migrated against an edition while a newer one had just been published would have **removed** changed picks. The confirmation was never affected; the services enforce everything.
- **Correction (smallest):**
  - the context now uses the caller's edition as given;
  - it identifies the round by its code from the backend's own records (`Backend.view_for`, remembered on every successful read), so a newer edition, a cache expiry or a failed read in between cannot make a rolling round look historical;
  - if the extras cannot be read, it falls back to the edition itself as the universe and the rolling 15-minute constant (display only).
  - It returns None only for non-rolling rounds.
- **Verified:**
  - an older edition stays rolling;
  - migration while the backend holds a newer edition keeps every pick, with kept notes;
  - an extras failure and a failed published read both stay rolling;
  - historical rounds never take the rolling path, even from the remembered record.
- **The test fails on the earlier code.**

#### 15.35.5 Incremental draft repair (item 5)

- **Genuine trap, corrected.** A saved selection that returns in another bucket (the latest market price decides) left nine picks with one bucket over-full.
  - Every later save was refused as a whole, including removing an unrelated pick, so only removals from the over-full bucket worked, and each refusal showed "not saved".
  - `drafts.validate_selections` (rolling drafts, `keep`) now also keeps an already saved selection whose latest bucket no longer fits (bucket full, completion impossible), rather than refusing the save. It is unchanged and never reclassified by us; confirmation still refuses an invalid portfolio.
- **Verified end to end:**
  - a Foundation pick becomes unavailable, then returns in Balanced; it stays in the draft and the tracker shows "B 4/3";
  - step 1 removes an unrelated Challenger pick (saved);
  - step 2 removes another Balanced pick (saved);
  - step 3 adds a Foundation and a Challenger pick (saved), so the portfolio is complete, the review is ready and the confirmation is accepted.
- **The test fails on the earlier code** ("Some selections are not valid for this round" at step 1).

#### 15.35.6 Owner-approved amber branding (item 6)

Exactly four changes, reusing the existing amber (`--warn`, #F2B84B) through a brand alias (`--brand`, `--brand-dim`):

1. **Hero icon:** the outlined shield from the existing icon set (`ic-shield`) replaces the football, in amber, same size and position.
2. **Tagline:** "Put your skills to the test!" in amber.
3. **Navbar brand:** "Diski 9" in amber.
4. **Active navigation item:** amber text on a translucent amber background, on every page, including the phone grid, whose active border is amber too.

**Unchanged and verified in the browser:** the white heading, the blue Learn & Research card, the teal Apply & Compete card, the stepper, primary buttons, countdown (already amber, P8-R4AB-FINAL) and inactive tabs (one colour, never amber). The teal accent token is not replaced.

#### 15.35.7 Tests

- **New** `tests/backend/test_backend_phase8_r4c_refine.py` (6):
  - windows, deadline and cutoff;
  - a rolling round on the approved window end to end;
  - counts on consistent data;
  - edition consistency;
  - historical rounds never taking the rolling path;
  - incremental draft repair.
- **New** `tests/backend/test_backend_phase8_r4c_brand_browser.py`:
  - a representative rolling round on the approved window;
  - Home at 390, 768 and 1280 px;
  - the active tab on all five pages;
  - functional colours.
- **Updated** `test_backend_phase8_r4c_browser.py`: mobile card meta assertions and fixture card screenshots.
- **Updated** `test_backend_phase8_r4c.py`: its pinned backend records each round as the real one does.
- Focused regression: see 15.35.8.

#### 15.35.8 Results and remaining limitations

- Focused regression (49 files: the R4-C list plus the refinement, branding and CP3A-2 files), disposable PostgreSQL: **732 passed, 1 skipped** (real Supabase Auth), 17 min. `ruff check` and `ruff format --check` clean on the changed files. No full CI (not authorised).
- **Remaining:**
  - the rolling-cutoff fallback (15 minutes) applies only to display when a round's extras cannot be read;
  - all R4-C limitations accepted above; the Match Lab browser journey moves to R5.

### 15.36 R4-C accepted and closed; R4-D authorised (owner, 29 Nov 2026)

- **Accepted and closed** at `60aa87f` + `9fdf647` (implementation) and `840da38` + `9dc5287` (refinement), after independent review. Included:
  - the mobile fixture card;
  - the research and competitive counts;
  - the weekly window verification;
  - the edition consistency correction;
  - incremental draft repair;
  - the amber branding.
- **Limitations accepted:** those of §15.34.7 and §15.35.8.
- **Design baseline:** the amber branding (#F2B84B) is the product design baseline. The shield, tagline, navbar brand and active navigation styling are preserved, alongside the unchanged teal and blue functional accents.
- **R4-D authorised:** the Credit Recovery Probability tracker. It sits in the portfolio sidebar and is compact, circular and recycling-inspired. It shows P(recovering at least 100 virtual credits) from the existing Portfolio Analyser calculation.
- **Probability basis (supersedes R4 decision 3, §15.29):** Market by default, and it **responds to the existing Market / Diski 9 / Your View selector**, rather than always showing Market.
- **Further requirements:**
  - it updates with predictions, basis and edition;
  - it shows a neutral incomplete state until the portfolio is complete and valid;
  - unavailable estimates and invalid portfolios are handled as the Analyser does;
  - no new risk classes, thresholds or colour scheme;
  - responsive at 390, 768 and 1280 px;
  - exact reconciliation with the Analyser;
  - no new engine, dependency, migration, provider request or unnecessary callback.
- **Carried forward to R5 (not started):** all outstanding R5 verification items, including the integrated Match Lab browser journey.
- **Not authorised:** full CI, protected databases, hosted deployment, merge, tag, release.

### 15.37 R4-D: Credit Recovery Probability tracker (implementation, 29 Nov 2026; accepted §15.38)

Authorised in §15.36. No migration, dependency, provider request, new callback or calculation engine. Amber branding, teal functional accents and bucket colours unchanged. R5 not started.

#### 15.37.1 Design (smallest change)

- **Where:** the portfolio sidebar's existing summary block beneath the bucket rows (where "Get 100+ back" was plain text) becomes the tracker. There is no second copy elsewhere; the phone mini bar is unchanged.
- **Gauge:** a compact circular gauge (76 px) next to:
  - "Credit recovery", with the Lucide **recycle** icon added to the existing icon set;
  - "Get 100+ back · {basis} estimate";
  - the expected gross, kept from the earlier summary.
- **Drawing:** a CSS conic ring filled to the probability in the existing teal accent on the existing surface colour. No thresholds, risk classes or new colours.
- **Number:** `analysis.evaluate_with(portfolio, probability_for(basis, …))`, the very evaluation the Portfolio Analyser renders, computed in `pages.tracker_view` as before. The component only formats it (`pct(p_recover, 1)`, the Analyser's own formatting). There is no new calculation.
- **Basis:** the existing Market / Diski 9 / Your View selector, Market by default. This supersedes R4 decision 3 (always Market).
- **Updates:** the existing tracker callback refreshes it on every change of predictions, basis or Your View, and the page meets a new price edition on its next action or load (the accepted R4-C behaviour). No new callback.
- **Neutral state, never 0%:** a grey ring with "—" in two cases:
  - until the nine predictions form a complete, valid 4/3/2 portfolio, where it says what is needed;
  - when the Diski 9 basis is chosen and some pick has no independent Diski 9 estimate. This is the Analyser's rule; it gives the same message and suggests Market or Your View.

#### 15.37.2 Tests (focused; disposable PostgreSQL 16)

- **`tests/backend/test_backend_phase8_r4d.py` (new, 4):**
  - **Exact reconciliation:** for Market, Diski 9 and Your View, the gauge text equals `pct(Analyser p_recover, 1)`, its fill equals `p_recover`, and the Analyser panel shows the same figure. An **independent enumeration of all 2^9 prediction outcomes** gives the same P(gross ≥ 100) to 1e-12, using the same stakes, odds and payout rounding with the configured 100.00-credit target. The basis changes the figure, and Market is the default.
  - **Neutral states:** 0, 1 and 8 picks, and nine picks that are not a valid 4/3/2 (five Foundation), never show 0%.
  - **Unavailable Diski 9 estimate:** neutral with the Analyser's rule; Market and Your View still shown.
  - **Rolling edition change:** the tracker follows the latest edition and equals the Analyser on it.
- **`tests/backend/test_backend_phase8_r4d_browser.py` (new):** a representative rolling round on the approved window, a complete portfolio in the tab, at 390, 768 and 1280 px:
  - Market by default, then Diski 9 and Your View, each equal to the Analyser's figure on the same page;
  - removing a pick gives the neutral state;
  - the 76 px gauge, the value inside the ring's hole, no page-level overflow.
- Focused regression (52 files: the R4-C refinement list plus R4-D, its browser test and the Stage E UI file), disposable PostgreSQL: **759 passed, 1 skipped** (real Supabase Auth), 17 min. `ruff check` and `ruff format --check` clean on the changed files; the icon stylesheet regenerated from `icons.py` (its sync test passes). No full CI (not authorised).

#### 15.37.3 Limitations and items carried forward

1. **New price editions** reach an open page on its next action or load (accepted in R4-C).
2. **The tracker is shown for the builder's draft only:** the review page keeps its existing estimate cards (same figures).
3. **Carried into R5 (not started):** the integrated Match Lab browser journey, the missing Screener payload, the initial universe limitation, the CP3A-5 rewrite as a simulated weekend, and the unreachable frozen `results_payload` and Screener challenge paths.


### 15.38 R4-D accepted; R4 closed; R5 authorised (owner, 29 Nov 2026)

- **R4-D accepted** at `bdb2887` (tracker and tests) and `dfa279d` (record), with its documented limitations (§15.37.3), after independent review of the implementation, tests, documentation and screenshots.
- **R4 checkpoint closed:** R4-A, R4-B (§15.33), R4-C with its refinement (§15.36) and R4-D are all accepted.
- **Design baseline:** the teal Credit Recovery tracker (76 px gauge) joins the amber branding as the product design baseline. No further cosmetic changes are required. It continues to follow the existing Market / Diski 9 / Your View selector, Market by default.
- **R5 authorised** (integrated verification and consolidation; not new features):
  1. a simulated weekly lifecycle replacing the CP3A-5 journey (Monday–Thursday research, Friday publication, weekend editions, construction, review, final submission, Sunday close, settlement, finalisation) on representative, internally consistent synthetic data and the approved windows;
  2. the integrated Match Lab browser journey (research-to-competition continuity, saved absolute Your View, latest prices, voluntary revision, navigation, draft preservation, immutable submissions, mobile);
  3. fixture universe and availability: the missing Screener payload and initial universe limitations; unpriced at publication, unavailable then recovered, payload arriving later, a fixture outside the universe appearing later. Membership stays frozen; eligibility and prices do not. No universe expansion or new architecture without approval;
  4. integrated portfolio verification (editions, bucket changes, repair, cutoffs, review fingerprint changes, confirmation safeguards, immutability), the tracker consistent with the Analyser throughout, populated values up to 100.0% fitting inside the ring at the supported widths, and no misleading recovery estimate for a portfolio that is no longer valid for submission;
  5. removing only demonstrably unreachable frozen-price paths (`results_payload`, the Screener challenge view), preserving historical behaviour; no broad refactoring;
  6. focused tests on the disposable database; full CI only after the focused results are reviewed.
- **Not authorised:** full CI, protected databases, live provider requests, hosted deployment, merge, tag, release; CP3B, CP2B2, CP4 and later checkpoints.

### 15.39 R5: integrated verification and consolidation (implementation, 29 Nov 2026; refined §15.40; accepted §15.41)

Authorised in §15.38. No migration, dependency, provider request or new callback. Design baseline (amber branding, teal tracker) unchanged. Not started: CP3B, CP2B2, CP4.

#### 15.39.1 Genuine issues found and corrected

1. **A published fixture could be listed twice** (defect, R4-C). When a later edition stopped pricing a published (universe) fixture, the list showed it as "Not currently eligible" **and** again as "Research only", because the research rows excluded only the latest edition's fixtures.
   - *Correction:* `pages.research_only` also excludes the published universe (`list_context` passes it for rolling rounds).
   - A universe fixture past its cutoff is now listed as **Closed** until kick-off, where it was previously relabelled "Research only"; it keeps its Match Lab link.
   - *Evidence:* `test_universe_membership_is_frozen_and_eligibility_is_not` fails on the earlier code (2 cards instead of 1) and passes now.
2. **The tracker could show an estimate for a draft that cannot be submitted** (requirement 4). A rolling draft whose nine picks form a valid 4/3/2 but include a pick past its cutoff, a pick with its price updating, or a temporarily unavailable pick showed a recovery figure.
   - *Correction:* `pages.tracker_view` shows the neutral state with "Not submittable now: N of your predictions need attention…", using the same per-selection rules as the review (`rolling_ui.Rolling.problems`). It returns to the Analyser's figure once the picks are usable again.
   - The Portfolio Analyser keeps its analysis of the same picks; the review still blocks submission.
   - Historical rounds are unchanged.
3. **Missing Screener payload at publication** (limitation carried from §15.23).
   - *Correction (the existing P8-MEMBER rule, applied to the cache gap):* for rolling-entry rounds only (`include_unpriced=True`), `build_live_snapshot` keeps a scheduled fixture with no Screener payload as a universe member **without outcomes**. Team names come from the football store; it has no model and no estimated goals.
   - It is never priced while its payload is missing. A later edition prices it normally once the cache holds its payload, with the model and estimated goals from that payload.
   - It is still counted in `fixtures_without_screener_payload`, and the operator warning is unchanged.
   - Historical rounds still leave it out (default False). The offer fingerprint is unaffected.
   - Until it is cached, its Match Lab shows the existing "no analysis" state.
   - **Approved by the owner (§15.40, P8-R5-PAYLOAD).**

#### 15.39.2 Fixture universe and availability (verified)

| Situation | Behaviour |
|---|---|
| No qualifying prices at publication | Member without offers, "Not currently eligible", never selectable; priced by a later edition, then selectable (R2 test; R5 list test). |
| Unavailable, then recovers | Still a challenge match (shown once); a held pick stays in the draft under Needs attention and the tracker is neutral; selectable again on recovery. |
| No Screener payload at publication, payload later | Member without offers; the later candidate prices it exactly as a build that always had the payload (`test_missing_payload_joins_rolling_universe_then_prices`). |
| Outside the published universe, appears later | Never admitted by a later edition (`restrict_to_universe`, and the database guard from R2); listed once as Research only; a pick is refused. |

#### 15.39.3 Consolidation: unreachable frozen-price paths removed

Each removed path was shown to have no interface caller: `results_payload` is called only by the research list callback, which never passes `challenge`, and `data_context` is called only with `"all"`.

- **Removed:**
  - `results_payload(challenge=…)` and its frozen branch;
  - the "Your pick" marker in `value_lines`;
  - in `challenge/integration.py`: `challenge_cells`, `challenge_cell`, `frozen_universe`, `frozen_order`, `frozen_row`, `challenge_rank`, `frozen_market_value`, `frozen_probabilities`, `SNAPSHOT_MARKET`, `FROZEN_MISSING`, `FROZEN_NO_MODEL`;
  - the frozen branch of `data_context`.
- **Their dedicated tests removed:**
  - `test_match_universe.py`: the challenge-view tests;
  - `test_challenge_ui.py`: `test_screener_challenge_view_matches_builder_pool`;
  - `test_phase8_cp3a3.py`: frozen ordering;
  - `test_phase8_cp3a4.py`: the frozen research-list line;
  - `test_phase8_cp2a.py`: the frozen market-value view;
  - one trailing assertion in `test_phase8_cp2b1.py`.
- **Kept (still reachable for historical rounds):**
  - the builder's frozen note and wording;
  - the Match Lab's frozen payloads and the frozen/latest toggle for historical rounds;
  - settlement, corrections, leaderboards, achievements and every stored snapshot.

#### 15.39.4 Integrated verification (new tests; disposable PostgreSQL 16)

- **`tests/backend/test_backend_phase8_r5_week.py` (2): the simulated week, replacing CP3A-5 as the integrated verification.**
  - **Calendar (ISO week 49 of 2026, representative fixtures from Friday 21:00 to Sunday 17:30):**
    - research is available Monday–Thursday and covers every competitive fixture;
    - Friday–Monday window and Sunday 14:00 close;
    - 19 refresh sweeps, all before the close;
    - 15-minute cutoffs, with matches after the close;
    - settlement cutoff = latest kick-off + 24 h; finalisation no earlier than 24 h after that.
  - **Lifecycle on the real services, in compressed time:**
    - a Tuesday research Your View, carried unchanged into the round at Friday publication;
    - one member unpriced at publication, and one match already inside its cutoff (Closed, refused);
    - a Saturday edition prices the member and moves a price;
    - construction includes the newly priced match; the tracker equals the Analyser (Market and Diski 9);
    - review; a later edition moves a reviewed price, so confirmation is refused with the match named and nothing written; re-review, then final submission (withdrawal refused);
    - a further edition leaves the submission unchanged;
    - the close: a draft-only participant's save is refused, and the round locks with one entry;
    - synthetic results with declared receipt times; settlement at the cutoff. Every verdict follows the declared score, and the gross equals an independent payout calculation from the submitted odds;
    - provisional privacy (own row only; guests none); finalisation refused one second early and accepted at the earliest time; the final board is visible.
- **`tests/backend/test_backend_phase8_r5.py` (4):**
  - the tracker is never shown for a draft that cannot be submitted (price updating, unavailable, closed), and returns reconciled with the Analyser when the picks are usable again;
  - historical rounds' tracker unchanged;
  - universe and availability (§15.39.2);
  - the portfolio across editions: price moves within a bucket; review refused after a change, then confirmed; copied values equal the edition at full precision; a later edition never changes the submission. The tracker is reconciled with the Analyser at every step.
- **`tests/backend/test_backend_phase8_r5_lab_browser.py` (new, real browser): the integrated Match Lab journey (carried from R4-C).** A signed-in participant (fake auth provider), at 1280 px then 768 and 390 px:
  - Tuesday research: an absolute estimate (model + 0.40);
  - the same match from the competition list shows the **same absolute estimated goals**, "Prices updated", and no frozen/latest switch;
  - a voluntary revision; back to the builder with all nine picks kept; the research view untouched;
  - a new edition keeps the saved estimate and updates the price time;
  - review (Your View basis on that position) and final submission; the submitted view records the revised estimate;
  - a later revision is still allowed in the Match Lab, and the submitted views never change;
  - tablets and phones show the same estimates in both contexts, with no overflow.
- **`tests/backend/test_backend_phase8_r4d_browser.py` (refined):** at 390, 768 and 1280 px, the populated percentage and the widest formatted value (**100.0%**) fit inside the ring's hole. The earlier check measured the neutral "—".
- **`tests/test_phase8_r2_membership.py` (+1):** the missing-payload member (above).
- **Focused regression** (55 files: the R4-D list plus the R5 files and every edited test file), disposable PostgreSQL: **753 passed, 1 skipped** (real Supabase Auth, CP3A-5), 19 min. The count is lower than R4-D's 759 because the dedicated tests of the removed frozen paths were removed (§15.39.3). `ruff check` and `ruff format --check` are clean on the changed files. No full CI (not authorised).
- `tests/backend/test_backend_phase8_cp3a5.py` is retained unchanged as the historical-round journey for CI, which has a real Supabase Auth server; it is still skipped here. A note in its docstring points to its replacement.

#### 15.39.5 Limitations and items for review

1. **Compressed time.** The simulated week runs in seconds on the real database clock. Settlement and finalisation use the development-only time override, and results use declared receipt times. The calendar is verified separately on the real week-49 rules.
2. **Sign-in.** The browser journeys use the fake auth provider. Real Supabase Auth is exercised only by CP3A-5 and the auth suites in CI.
3. **Missing-payload members** (§15.39.1 item 3) have no team model until the cache is refreshed; the existing operator warning and remedy apply. This awaits owner confirmation.
4. **After final submission, Your View stays editable** in the competition context (the R3 behaviour: research continues). The submission and its recorded views are immutable.
5. **For a draft that cannot be submitted**, the Analyser still shows its analysis of the picks while the tracker is neutral and the review blocks submission.
6. **New editions** reach an open page on its next action or load (accepted in R4-C).
7. **Not exercised in the simulated week:** achievements and rewards. They are unchanged and covered by their own suites.

### 15.40 R5 review refinement (owner and independent review, 29 Nov 2026; accepted §15.41)

A narrow refinement of R5: no migration, dependency, provider request, new infrastructure or feature. Not started: CP3B, CP2B2, CP4.

#### 15.40.1 Decision recorded: missing Screener payload (approved, P8-R5-PAYLOAD)

The owner approved the §15.39.1 item 3 behaviour:
- A known scheduled fixture without a Screener payload is included in a rolling round's initial competitive universe, consistent with freezing membership, not prices or eligibility.
- It stays unselectable until the required data and qualifying offers are available.
- Every existing safeguard is preserved: competition scope, fixture window, freshness, market completeness, eligibility and kickoff.
- Fixtures outside the initial published universe stay excluded from competition.
- Historical rounds are unchanged.

The approved behaviour is exactly the implementation already in place:
- the builder applies the same window, competition, status and started-fixture filters before a fixture is considered;
- such a fixture has no outcomes until a later build can price it from qualifying offers;
- `restrict_to_universe` and the R2 database guard admit nothing outside edition 1.

#### 15.40.2 A. Match Lab browser fixture dates

- **Cause: solely the synthetic test setup.** Production scheduling was not changed.
  - `rolling_helpers.publish_rolling` builds its own window (first kick-off − 1 day to after the last), and its default 20 fixtures run two hours apart from two hours after now. On a Sunday morning this reaches Monday and Tuesday.
  - The test's controlled analysis also copied a stored template fixture's kick-off (Monday 05:55) into the Match Lab header.
- **Correction (test only):**
  - The journey now uses the representative round of the approved schedule v4 window. `representative_snapshot` and `publish_representative` were split out of `representative_round` so the data can be prepared before publication. That window is this weekend's (or next weekend's, when fewer than three hours remain) Friday 00:00 – Monday 00:00 SAST window, with the Sunday 14:00 close.
  - The Match Lab analysis carries each round match's own names and kick-off.
- **Assertions:**
  - the window starts on Friday at 00:00, ends on Monday at 00:00 and closes on Sunday at 14:00 SAST, three days long;
  - every fixture lies inside it;
  - the Match Lab shows the round match's own names and its exact kick-off (local SAST string) in both the research and the competition context.
- In the supplied screenshots the researched match kicks off on **Sunday 29 November at 07:39 SAST**, inside the window that closes that day at 14:00. Each run places the synthetic kick-offs relative to its own start time, so an earlier run showed 07:35.

#### 15.40.3 B. Research-to-competition chronology

- **Match Lab browser journey: fully chronological on the real clock.**
  - The server starts with **no published round**. The participant researches the match in the live Match Lab and saves an absolute estimate; the Home page has no builder yet.
  - The test then checks that the database holds one live Your View row (no snapshot) and **no round** with that code.
  - It then publishes the round (Friday) and asserts that the research row's `updated_at` is earlier than the round's `published_at`.
  - The competition context shows the same absolute estimate.
- **Simulated week: research saved before the round exists**, using the existing `publish_rolling(transform=…)` hook, which runs on the prepared data before the round is created.
  - Inside it, the test asserts that no round has that code yet and saves the research Your View.
  - After publication it asserts `updated_at < published_at` and the unchanged carried estimate.
- No clock framework was introduced.
- *Limitation:* the days between Tuesday and Friday are not simulated; the transition is real (before and after publication) but seconds apart.

#### 15.40.4 C. Tracker: closed selections and unreadable availability

- **Deterministic closed-selection check.** `test_tracker_never_estimates_a_draft_that_cannot_be_submitted` always includes the first match (open at publication, cutoff in 25 minutes) by exchanging a same-bucket pick, and asserts the portfolio stays a valid 4/3/2.
  - When that pick passes its cutoff, the tracker necessarily shows no estimate and says "Not submittable now: 1 of your predictions needs attention", with "Closed" under Needs attention.
- **Unreadable availability (smallest correction, `pages._rolling_view`).** The tracker shows no recovery estimate, with a short explanation (`AVAILABILITY_UNKNOWN`) and no error, when:
  - reading the rolling view raises; or
  - the backend's latest read failed (it records `error`) and either the round is rolling (its availability may be out of date) or the round's record was never read, so it cannot be told apart from a rolling round.
  - Needs attention uses the same guarded read.
  - A historical round whose record is known keeps its estimate.
  - The review and confirmation services still enforce every rule.
  - Test: `test_no_estimate_when_rolling_availability_cannot_be_read`, covering three failure modes and the historical case.

#### 15.40.5 D. Provisional leaderboard privacy: existing evidence

Covered by `tests/backend/test_backend_phase8_r1.py` (in the focused list), so not duplicated. Its `private` fixture settles a development rolling round with **three submitted participants**, before finalisation:
- `test_provisional_board_shows_only_my_own_row`: an entrant sees exactly one row (their own), with no position and no others' settled or pending counts;
- `test_guests_and_non_entrants_see_no_provisional_rows`: guests and non-entrants see no rows;
- `test_published_results_become_visible_through_finalisation`: all three rows become visible to entrants and guests after finalisation;
- `test_historical_provisional_board_is_unchanged`: the historical round's provisional board is unchanged.

#### 15.40.6 E. What each verification establishes

| Verification | What it establishes | Where |
|---|---|---|
| Representative calendar | The approved rules for ISO week 49 of 2026 on representative synthetic kick-offs: research Monday–Monday; the Friday–Monday window; the Sunday 14:00 close; 19 sweeps before the close; 15-minute cutoffs; settlement cutoff and earliest finalisation. Pure functions; no database. | `test_backend_phase8_r5_week.py::test_representative_week_calendar`, `test_backend_phase8_r4c_refine.py` |
| Compressed-time lifecycle (service level) | The real services on the disposable database, from research to finalisation, in seconds: a short close and declared result receipt times, with settlement and finalisation through the development-only time override. It is not the real wall clock over days, and its window is the test helper's synthetic one. | `test_backend_phase8_r5_week.py::test_simulated_week_from_research_to_finalisation` |
| Chronological research-to-competition transition | Research saved before the round exists, then publication, then the same absolute estimate in the competition context, proven by database timestamps (research `updated_at` < round `published_at`) and by the absence of the round beforehand. | The Match Lab browser journey (real clock, browser) and the simulated week (service level) |
| Browser verification | Real Chromium against the real application and the disposable database, at 1280, 768 and 390 px, on synthetic data (approved window, controlled analysis), signing in with the **test authentication provider**. Real Supabase Auth runs only in CI (CP3A-5 and the auth suites). | `test_backend_phase8_r5_lab_browser.py`, `test_backend_phase8_r4d_browser.py`, `test_backend_phase8_r4c_browser.py` |

The historical CP3A-5 journey is retained for CI unchanged, and all historical behaviour is preserved.

#### 15.40.7 Results

- Focused regression (the same 55 files as §15.39), disposable PostgreSQL: **754 passed, 1 skipped** (real Supabase Auth, CP3A-5), 18 min 45 s. This is one more than §15.39 because of the new unreadable-availability test.
- `ruff check` and `ruff format --check` clean on the changed files.
- No full CI (not authorised).
- **Accepted limitations (owner):** compressed-time simulation; test authentication; post-submission Your View editing; edition pick-up on the next action or load; portfolio analysis remaining available while the tracker is neutral; separate achievements and rewards coverage.

### 15.41 R5 accepted; R1–R5 rolling competition redesign closed subject to CI (owner, 29 Nov 2026)

- **R5 accepted** at `e021446` (implementation) and `d8de9c2` (refinement), with documentation `ed0db72` and `ef02478`, after independent review of the implementation, refinement, documentation and screenshots. All five review observations (§15.40) are addressed.
- **Accepted limitations:**
  - compressed-time simulation;
  - test authentication in the browser journeys;
  - post-submission Your View editing;
  - edition pick-up on the next action or load;
  - portfolio analysis remaining available while the tracker is neutral;
  - separate achievements and rewards coverage;
  - the days between research and publication not simulated (§15.40.3).
- **Confirmed:** the missing Screener payload behaviour (P8-R5-PAYLOAD, §15.40.1).
- **Design baseline unchanged:** amber branding and the teal Credit Recovery tracker.
- **R1–R5 rolling competition redesign: formally closed, subject to a successful integrated CI regression.** All approved decisions and documented limitations of R1–R5 are preserved.
- **One full CI regression authorised** on the current `feature/phase-6c6-operations` head, using the existing configuration: the 60-minute timeout and the report header and durations diagnostics. The suite is not reduced, assertions are not weakened, and no new skips are added. Results are reported for review before anything further.
- **Next checkpoint after the regression is accepted:** CP3B (Training Ground).
- **Not authorised:** CP3B and later development; live provider requests; protected databases; hosted deployment; production migration; merge, tag, release.

### 15.42 Integrated CI run 182: three failures and approved corrections (29 Nov 2026; accepted §15.43)

**CI run 182** (run ID 46227554226, manual dispatch, so the full suite ran) tested `b585344`, the branch head: R5 code `d8de9c2` plus the closure record.
- **Result:** the `checks` job failed with **3 failed, 2,716 passed, 0 skipped, 0 errors**. The test step took 39 min 31 s; the whole run about 41 min.
- **Passed:** lint, formatting, the migration check, the real Supabase Auth server and browser set-up.
- **Runner:** Intel Xeon 6975P-C, SciPy OpenBLAS SkylakeX. The market-implied fit reconciliation passed under both kernel families.
- **R5:** all 10 tests passed, including both browser journeys and the simulated week.
- **None of the three failures is an R5 regression.** The last full run (#181) predates R4, so this was the first full run of the R4 code.

| Failure | Cause | Origin | Approved correction |
|---|---|---|---|
| `test_backend_schedule_display.py::test_no_page_hard_codes_a_publication_weekday` | Home's card labels "Monday–Thursday" / "Friday–Sunday" and a comment named weekdays in app code (`challenge/home.py`). | R4-A/B | The labels are derived from the approved rolling window rule (`rolling.ROLLING_WINDOW_RULE` with the existing `WEEKDAYS`): the competition days run from the window's start day to the day before its exclusive end, and the research-only days from Monday to the day before the start. The comment is reworded, and `compete_first` uses the same start day. The wording is unchanged under the current schedule. The test is untouched, with no exceptions. |
| `test_backend_phase8_cp3a5.py::test_cp3a_integrated_journeys` | Step 5 passed the internal round UUID to the browser script (not JSON-serialisable; the link takes the round code). Steps 1–4 (guest, guest to account with real Supabase Auth, signed-in, other device, withdrawal) passed. | R4-A/B update | The locked round's **code** (`ssnap.round_id`). An inspection of the last two steps found one similarly obvious issue in the same call: it opened the Match Lab for a match of the *main* round, not the locked short round, so the page would show the "challenge no longer available" message. It now uses the locked round's own first match. The final step (no round, research only) passes the main round's code and match deliberately, to check the safe message for an old challenge link; it is unchanged. No assertion was changed. |
| `test_backend_participant_results.py::test_result_cards_keep_a_refund_distinct_from_a_recovery` | The test-user factory (`pg_helpers.make_user`) picks a random 8-digit anonymous alias. With the users the full suite now creates (including the 10,000-user performance datasets) in one long-lived database, a repeat became plausible, and the unique constraint refused it. | 6C.1 (intermittent) | As in production account set-up, a bounded number (5) of fresh aliases is tried, each inside a savepoint. Only `profiles_anonymous_alias_key` violations are retried; any other integrity error fails at once, and the fifth collision is raised. Production alias generation, database constraints and dataset sizes are unchanged. |

**New tests:**
- `tests/backend/test_backend_pg_helpers_alias.py` (3, deterministic):
  - two forced collisions are followed by a fresh alias, and the user is created;
  - an always-taken alias fails with that constraint after exactly 5 attempts;
  - a repeated username is not retried (one attempt; its own constraint).
- `test_backend_schedule_display.py::test_home_day_ranges_come_from_the_approved_window_rule`: the derived labels read "Monday–Thursday" / "Friday–Sunday", and phones put Apply & Compete first on Friday to Sunday only.

**Focused verification (disposable PostgreSQL 16):** 59 files: the 55-file R5 list plus `test_backend_schedule_display.py`, `test_backend_pg_helpers_alias.py`, `test_backend_participant_results.py` and the branding browser test. **779 passed, 1 skipped** (CP3A-5: real Supabase Auth), 20 min 41 s. `ruff check` and `ruff format --check` are clean on every changed file. No full CI run (not authorised).

**Remaining limitations:**
- CP3A-5's steps 5 and 6 still need a real Supabase Auth server, so they stay unverified until the next full CI run.
- The R1–R5 integrated closure remains conditional on that run.

### 15.43 CI run 182 corrections accepted; one full CI regression authorised (owner, 29 Nov 2026)

- **Accepted:** the three CI run 182 corrections at `f44da58` (code and tests) and `8f3aef7` (record), including the extra CP3A-5 correction (the locked round's own match), after independent review of the implementation, focused regression and documentation.
- **R1–R5 integrated closure** remains conditional on a successful full CI regression.
- **One full CI regression authorised** on the current branch head, including this record, with the existing configuration: 60-minute timeout and the report header and durations diagnostics.
  - Expected **2,723 tests** (2,719 + the 4 new ones).
  - No reduction, weakened assertion or new skip.
  - The report must confirm: the three earlier failures pass; the four new tests pass; the complete CP3A-5 journey (including its final two steps) passes with real Supabase Auth; all ten R5 tests pass; the market-implied reconciliation passes; and historical and rolling coverage is present.
- **Not authorised:** CP3B and later; protected databases; live provider requests; hosted deployment; production migration; merge, tag, release. CP3B follows integrated acceptance.

### 15.44 Integrated CI run 183: the CP3A-5 calendar dependency and its correction (29 Nov 2026; accepted §15.45)

**CI run 183** (run ID 46238940439, manual dispatch, full suite) tested `8718430`.
- **Result:** the `checks` job failed with **1 failed, 2,722 passed, 0 skipped, 0 errors** (the expected 2,723). The test step took 40 min 18 s; the whole run about 42 min.
- **Runner:** Intel Xeon 6975P-C, SkylakeX.
- **Warnings:** only GitHub's notice that actions are being moved from Node 20 to Node 24.

**Confirmed passing:**
- the weekday test and the participant-results test from run 182;
- all four new tests (three alias tests, the Home day-range test);
- all ten R5 tests (both browser journeys and the simulated week);
- the market-implied fit reconciliation under both kernel families (SkylakeX and Haswell);
- historical and rolling coverage;
- CP3A-5 steps 1–5 with real Supabase Auth, including step 5 (the locked round), which was previously unverified.

**Failure:** CP3A-5 step 6 (no challenge, research only) waited 20 s for a research-list row and none was shown.

**Root cause: a calendar dependency in the test data; the product behaved as approved.**
- R4's research list shows only this research week's upcoming matches, from now to Monday 00:00 SAST (P8-WEEK).
- CP3A-5's controlled football store places its upcoming matches a day or more after the stack starts.
- The run began on Sunday 29 November at 07:40 UTC, when the week had less than a day left, so the list was correctly empty.
- Reproduced locally with the test's own data: 0 upcoming matches in the week at the run's time, 14 on a Wednesday.
- The step had not run since R4: run 182 stopped at step 5.

**Correction (test only; approved scope):** immediately before the final journey, CP3A-5 prepares one more upcoming match in its own football store (`add_research_fixture`).
- The match is fixture 9300, between teams with history, so it has an independent model.
- **Kick-off** comes from `research_kickoff(now)`: halfway to the end of the current research week. That leaves at least 2.5 minutes, because with less than 5 minutes left the test first waits (at most 5 min 5 s) for Monday 00:00 and uses the new week, at noon on Monday.
  - The match is therefore upcoming and inside the research week for the whole journey on any day and time, including late Sunday and the Sunday-to-Monday boundary.
  - There is no remaining time window in which it fails.
- **Kick-off timing is separate from the odds and analysis times:**
  - the existing odds and their observation times are untouched;
  - the new match's Screener analysis is calculated at that moment (`cache.refresh` at now).
- **Unchanged:**
  - the shared football-store builder (`_football`) and every earlier journey;
  - all browser assertions (opening a research match from the list, the safe message for an old challenge link);
  - production code;
  - no clock framework and no shared infrastructure was added.

**Verification:** `tests/backend/test_backend_phase8_cp3a5_research.py` (10 tests; no browser or auth server needed).
- **Timing** at seven representative times: Wednesday 10:00, Saturday 22:00, Sunday 09:40 (as in run 183), Sunday 23:00, Sunday 23:55 (exactly the guard), Sunday 23:58:30, and Monday 00:00:30.
  - At each, the match is inside the research week and upcoming at the start and the end of a 2-minute journey, with at least 30 s to spare.
  - The research week does not change during the journey.
  - The test only waits in the week's final minutes, never for more than 5 min 5 s.
- **Store consistency** at Wednesday, late Sunday and the final minutes:
  - the match appears in the research list's own query, with the chosen kick-off and an independent model;
  - its Match Lab detail resolves, and the analysis is calculated at that moment;
  - an existing match's odds and freshness status are unchanged.
- **Related files:** every test file that imports from the CP3A-5 module (the R4-A/B, R4-C and R5 browser tests), plus CP3A-5 itself and the new file, on disposable PostgreSQL 16: **13 passed, 1 skipped** (CP3A-5: real Supabase Auth).
- `ruff check` and `ruff format --check` are clean.

**Remaining limitations:**
- CP3A-5's step 6 is still unverified with real Supabase Auth until the next full CI run (not yet authorised).
- In the week's last five minutes the run takes up to about five minutes longer.
- The next run is expected to execute 2,733 tests (2,723 + 10).
- The R1–R5 integrated closure remains conditional on a successful full regression.

### 15.45 CP3A-5 calendar correction accepted; one full CI regression authorised (owner, 29 Nov 2026)

- **Accepted:** the CP3A-5 calendar correction at `3e677d4` and its documentation at `654ff94`, with their documented limitations. The owner considers it proportionate: production behaviour and existing assertions are preserved, and no unnecessary complexity is added.
- **One full CI regression authorised:** manually started on the latest branch head, with the existing configuration and 60-minute timeout.
  - Expected: **2,733 passed, 0 failed, 0 skipped, 0 errors**.
  - The report must confirm:
    - all six CP3A-5 steps pass with real Supabase Auth;
    - the ten calendar and data-consistency tests pass;
    - the earlier corrected failures remain resolved;
    - the ten R5 tests pass;
    - the market-implied reconciliation passes under both maths backends;
    - historical and rolling behaviour, settlement, corrections, leaderboards, achievements, rewards, migrations and security pass.
- **The R1–R5 integrated regression gate** closes only after independent review and formal acceptance of that run.
- **Not authorised:** CP3B and later; protected databases; live provider requests; hosted deployment; production migration; merge, tag, release.

### 15.46 CI run 184 accepted; R1–R5 integrated regression gate and rolling competition redesign closed (owner, 29 Nov 2026)

**CI run 184** (run ID `46244132708`, manual dispatch, full suite) tested commit `f7daf8de2d05dac5d175f1fdfdbd227adfcecbd9` on `feature/phase-6c6-operations`.
- **Result:** the `checks` job succeeded with **2,733 passed, 0 failed, 0 skipped, 0 errors**. The test step took 39 min 48 s; the whole run about 41.5 min, within the 60-minute limit.
- **Runner:** Intel Xeon 6975P-C, SciPy OpenBLAS SkylakeX.
- **Warnings:** only GitHub's notice that actions are being moved from Node 20 to Node 24.

**Verified in that run:**
- **CP3A-5:** all six journeys passed with a real Supabase Auth server (119.8 s): guest; guest to account; signed in; other device; the locked round; and no challenge (research only).
- **The ten calendar and data-consistency tests** passed: seven timing cases from midweek to the Monday boundary, and three store-consistency cases.
- **The ten R5 tests** passed.
- **The earlier accepted corrections** passed: the weekday test, the participant-results test, the three alias tests and the Home day-range test.
- **The market-implied fit reconciliation** passed under both maths backends (SkylakeX-AVX512F and Haswell-AVX2).
- **Historical and rolling-round regression** passed, including R1–R4. By test-file name: settlement 147, corrections 47, leaderboards 5, achievements and badges 71, championships 159, authentication 137, migrations 19, security 8, privacy 4.

**Closed by the owner:** the R1–R5 integrated regression gate and the **rolling competition redesign** (Phase 8 R1–R5, with the R4-C, R5 and CI run 182/183 corrections), at `f7daf8d`.

**Accepted limitations (carried):**
- compressed-time lifecycle simulation;
- test authentication in the browser journeys (real Supabase Auth in CP3A-5 and the auth suites);
- Your View stays editable after submission (submissions immutable);
- new editions reach an open page on its next action or load;
- the Portfolio Analyser remains available while the tracker is neutral;
- achievements and rewards covered by their own suites;
- the research-to-publication days are not simulated;
- CP3A-5's final step may wait up to about five minutes in the research week's last minutes.

**What this closure is, and is not:**

| Level | Status |
|---|---|
| **Engineering acceptance** (code, tests, local disposable PostgreSQL, CI with real Supabase Auth and browsers) | **Accepted** at `f7daf8d`. |
| **Hosted operational acceptance** | **Not done.** Belongs to the paused Phase 6 and to Phase 10. |
| **Production readiness** | **Not established.** Requires the operational dependencies below and the Phase 10 private Beta acceptance. |

**Remaining operational dependencies (each needs its own authorisation):**
1. **The schedule v4 activation migration.** The rolling rules are dormant reference values until a separately authorised activation (the A3 pattern). It must set the 24-hour settlement allowance and the 15-minute buffer, and it must activate before the first rolling draft is created.
2. **Hosted deployment and operations** (Phase 6 resumption, Phase 10):
   - the hosted database and the `diski9_app` runtime role;
   - hosted Supabase Auth;
   - the scheduler with the 19 competitive refresh sweeps and edition builds;
   - backups and restore drills;
   - monitoring and alerting.
3. **Live provider verification** within the approved request budgets, including CP1-7 step B and CP2B.2 European coverage.
4. **A Screener cache refresh in the hosted schedule**, so that matches are cached before Friday publication. Missing payloads are tolerated (P8-R5-PAYLOAD), but they leave a match without analysis until it is cached.
5. **The GitHub Actions move from Node 20 to Node 24** (a housekeeping notice, not a test issue).
6. **Hosted European research refresh** (added by CP2B.2, owner-deferred 29 Nov 2026, §15.62): the European fixtures-and-odds refresh cadence (Appendix B: each competition only with a fixture in the next 7 days, at most twice a day, plus post-matchday statuses; about 116 requests in a European week) belongs to the Phase 6 resumption or Phase 10 operational checkpoint. It **requires an active API-Football subscription** (the current plan ends 14 Dec 2026 without auto-renewal); without one, accepted European research would show only stale data and then nothing. Hosted operational acceptance must include it.

**Next:** CP3B planning (read-only investigation) is authorised; CP3B implementation is not. CP2B.2, CP4, Phase 9, live provider requests, protected databases, hosted deployment, production migrations, merge, tag and release remain unauthorised.

### 15.47 CP3B approval and CP3B-0 diversification research (owner, 29 Nov 2026; implementation for review)

**CP3B approved as the planning baseline (P8-CP3B):**

| Checkpoint | Scope | Estimate | Status |
|---|---|---:|---|
| CP3B-0 | Diversification research | 9–13 h | **Authorised; implemented below; awaiting review** |
| CP3B-1 | Training Ground | 8–11 h | Not authorised |
| CP3B-2 | Match Lab education | 6–8 h | Not authorised |
| CP3B-3 | Integrated verification and acceptance | 3–4 h | Not authorised |
| **Total** | | **26–36 h** | Each checkpoint needs separate review and acceptance |

**Approved CP3B design decisions:**
- **Examples and layout.** Fixed illustrative examples. A single Training Ground page with expandable topic cards and direct-link anchors. Progressive disclosure, plain football language and optional mathematical detail.
- **Seven topics, in order:**
  1. How Diski 9 works.
  2. Why diversify?
  3. Understanding odds and probabilities.
  4. Combining predictions.
  5. Understanding credit recovery.
  6. Understanding Estimated Goals.
  7. From goals to match probabilities.
- **"Why diversify?" narrative.** Why diversify; what happens over a year; the trade-off; what if you saved instead.
- **Match Lab.** A 0–5 scoreline matrix with an explicit outside-the-grid probability that reconciles to the production market totals (never renormalised or silently discarded).
- **Carried fix.** The 390 px Your View clipping fix stays in scope.
- **Unchanged.** The proposed exclusions and deferrals. Reuse of production calculations, components and patterns.
- **Correction recorded.** The illustrative 15% Challenger pick is **valid under A3** (10% to under 40%) and is a high-risk underdog. The 20–40% range was Broad-60.

**CP3B-0 scope (as approved):**
- **Research question.** Probability-based segmentation of nine predictions against a traditional nine-fold, after controlling for pricing, exposure, estimation error and dependence.
- **Portfolios.** A (nine-fold 100), B (A3 40/30/20/10), C (nine-fold 10, 90 kept), B2 (4/3/2/1, 90 kept), D (no exposure).
- **Savings benchmarks.** E (100 a week) and F (5,000 upfront), at a hypothetical 10% effective annual rate (52-week conversion, 50-week horizon).
- **Exact analysis.** 512-state enumeration at fair odds and uniform per-selection disadvantages of 2/5/10%.
- **Sensitivity.** A one-factor Gaussian copula with latent correlations 0.05/0.10/0.20; estimation error with reference odds held fixed.
- **Annual Monte Carlo.** 5,000 credits, 50 weeks, 100,000 histories, common random numbers, fixed seed.
- **Historical work.** A feasibility memo only; the estimated-odds replay was excluded.
- **Deferred.** The 260- and 1,000-week horizons. No starting-balance sensitivity.

**CP3B-0 implementation (research only; no production code changed):**

| File | Content |
|---|---|
| `tools/research/cp3b0/diversification.py` | Reproducible script (NumPy only, about 45 s, seed 20261129): exact enumeration, copula by quadrature, payout rounding, production cross-checks, savings, Monte Carlo, validation, SVG charts |
| `docs/research/cp3b0/results.json` | Structured results |
| `docs/research/cp3b0/chart1…chart4*.svg` | Weekly recovery; balance over 50 weeks (median, 25–75 and 10–90 bands); year-end distribution (explicit overflow bin); predicting against saving |
| `docs/research/portfolio_diversification.md` | Report: findings, attribution, sensitivity, validation, limitations, suggested Training Ground takeaways |
| `docs/research/cp3b0/historical_feasibility.md` | Feasibility memo: a historical validation is not supported (no observed historical odds) |
| `tests/test_research_cp3b0.py` | 40 focused validation tests (about 1 s) |

**Headline findings** (illustrative portfolio, independent outcomes; full detail in the report):
- **Frequency.**
  - Payouts: B pays in 43.6% of weeks, A in 0.15%.
  - Recovery at fair odds: B in 21.8 weeks a year on average, A in 0.08.
- **Swings.** At fair odds and equal exposure the expected result is unchanged (zero). The weekly standard deviation is 318 for B against 2,548 for A. The median year ends at 4,499 for B and 0 for A.
- **Pricing.** At 5%, A's expected net is −36.98 a week and B's is −17.35. This gap is a **pricing effect** from compounding (1 − d)^k, not diversification.
- **Annual results at 5%.**
  - B: median 3,794, mean 4,134, 14.8% of years above 5,000.
  - C: median 4,500, mean 4,818. B2: median 4,879, mean 4,913.
  - Savings: weekly 5,231.48, lump sum 5,479.88. Both are above every prediction strategy's median at every pricing level.
- **Exposure.** Scaling stakes changes magnitudes, not probabilities. B2 finished on the same side of 5,000 as B in every simulated year.
- **Inconclusive.**
  - Positive latent dependence reverses the A–B expected-value ranking (uncalibrated assumption); B's frequency advantages persist.
  - Estimation errors move the nine-fold's expectation about twice as much as B's.
- **Historical validation.** Not feasible with the current inventory.

**Validation:**
- **Exact results.** The enumeration matches the closed form within 4.3e-14. It agrees with production `structured.evaluate_groups`, `analysis.correct_count_analysis` (on a production-validated A3 portfolio, all 512 states identical), Phase 6A.1 `risk_structure.evaluate` and production payout rounding.
- **Monte Carlo.** 277 diagnostics, none beyond 3 standard errors (largest |z| 2.57). Rare events were checked against exact binomial values. Fixed seeds reproduce the results.
- **Tests and lint.** The focused tests pass (40); ruff check and format are clean.

**Limitations and notes:**
- **Odds floor.** At d = 10%, a 90% pick would have odds of 1.00, below the production minimum of 1.01 (a stylised case).
- **Small stakes.** B2's small stakes may be impractical under real minimum stakes (documented only).
- **Research abstraction.** The annual balance does not reflect the competition's 100 fresh credits a week.

**Possible content decision for CP3B-1 (owner):** how plainly the lesson states that keeping or saving credits ended ahead of the typical prediction year in the research.

**Next:** CP3B-0 stops for independent review, discussion of the findings and formal acceptance. CP3B-1, CP3B-2 and CP3B-3 remain unauthorised. No full CI regression is authorised. CP2B.2, CP4, Phase 9, live provider requests, protected databases, hosted deployment, production migrations, merge, tag and release remain unauthorised.

### 15.48 CP3B-0 review refinements and owner content decision (owner and independent review, 29 Nov 2026; awaiting formal acceptance)

**Review outcome.** The independent review of `cfaaaee` confirmed:
- the research is isolated from production application logic;
- it broadly follows the approved methodology.

The owner is comfortable with the approach, the findings, the savings methodology, the validation approach and the deferral of the longer horizons. Six minor points were addressed with documentation, terminology and chart-annotation refinements only. There are no new scenarios, allocations, horizons or rate sensitivities, and the results are unchanged.

**Refinements (all in `docs/research/portfolio_diversification.md` unless stated):**
1. **Payout against full recovery.** §1 item 1 has a new table, §13 Part 1 prominent wording and §3 the existing table and Chart 1. Exact figures for B, illustrative portfolio:

   | | Fair odds | 5% disadvantage |
   |---|---:|---:|
   | Any payout | 0.436193; 21.81 expected weeks of 50 | 0.436193; **21.81** |
   | Full recovery | 0.436193; 21.81 | 0.156609; **7.83** |
   | Simulated mean (any / recovery) | 21.81 / 21.81 | 21.81 / 7.82 |

   So at 5%, about 22 weeks bring some payout but only about 8 a full recovery.
2. **Dependence.** §1 item 7 and §8.2 now state that the reversal of the expected-return ranking is conditional on the assumed dependence structure and on reference odds fixed at independence-based prices. It does not establish that correlated accumulators generally outperform diversified structures; jointly fair pricing could produce a different relationship.
3. **Exposure scaling and rounding.** §6.3 now separates two things:
   - Exact proportionality before rounding.
   - Settlement rounding effects. For example, 98.28 for B against 9.83 for B2. These could change classifications at boundaries.
   Observed: identical weekly recovery probabilities for the illustrative portfolio; the same side of 5,000 in all 100,000 years; 99.997% agreement with varying portfolios. No further investigation was needed.
4. **Drawdown terminology.** The §5.2 table now has separate rows for the simulated peak-to-trough drawdown and the largest possible cumulative loss relative to the start (50 × weekly exposure). A definitions note follows the table. C's 500 is described as its typical drawdown in the 50-week set-up, not as a general maximum possible drawdown. §1 item 5 and §6.4 wording were aligned.
5. **Chart 2.** The A and C panels now explain that 92.5% of simulated years had no winning nine-fold, so every percentile band lies on one declining line; the other years appear in Chart 3. A caption with the same explanation was added under Chart 2 in the report. `tools/research/cp3b0/diversification.py` was changed for the annotation only, and the regenerated `results.json` differs only in its runtime field.
6. **Owner content decision (P8-CP3B0-CONTENT).** The savings findings are to be communicated plainly in Training Ground, not downplayed. Keeping the original credits, or saving them under the hypothetical 10% assumption, produced better outcomes than the median prediction year for every strategy examined.
   - **Approved messages:**
     - More frequent payouts do not guarantee profitability.
     - Diversification changes the distribution of outcomes.
     - Total exposure matters.
     - Saving is a meaningful alternative to exposing money to uncertain outcomes.
     - Diski 9 allows users to enjoy football analysis and competition without risking real money.
   - **Preferred design.** A simple median year-end comparison across all seven scenarios, with the fuller distributions through progressive disclosure. The research charts are retained. Report §13 now carries the median table and the messages.
   - **Status.** This is an educational design decision for CP3B-1, not authorisation to implement it.

**Validation:** the focused research tests pass (40) and ruff is clean. No full CI regression was run.

**Next:** stop for formal CP3B-0 acceptance. CP3B-1, CP3B-2, CP3B-3 and all other restricted areas remain unauthorised.

### 15.49 CP3B-0 extension: edge and savings combinations (owner, 29 Nov 2026; implementation for review)

**Authorised.** A narrow research extension before CP3B-0 closes. It covers a hypothetical genuine pricing advantage (expected value +5% per selection) and two mixed prediction-and-saving strategies. Production logic, allocations, configuration, Match Lab and Training Ground are unchanged. There are no new dependencies or migrations, no protected data and no provider requests.

**Estimate given:** about 3–4 h incremental. No change to the research architecture was needed:
- one extra pricing level (d = −0.05, odds 1.05 / p);
- two extra strategies with a `saved` component;
- a savings-interest path;
- one chart.

**Scope implemented:**
- **Pricing levels.** −5%, 0 and +5% EV per selection for the educational comparison. The earlier 2% and 10% levels are retained.
- **G.** Diski 9 at 50 (20/15/10/5) plus 50 saved a week.
- **H.** Diski 9 at 10 (4/3/2/1) plus 90 saved a week.
- **Savings for G and H.** End-of-week contributions at the hypothetical 10% rate, calculated separately from predictions. Prediction returns are kept, never reinvested.
- **Terms.** Estimated probability, assumed true probability, margin-adjusted market probability, break-even probability, probability edge and EV, checked against production (`odds.value`, the education glossary). Production EV matches the research formula. Production edge is measured against the margin-adjusted market probability, so the research's edge over break-even is reported separately. A worked example shows a positive production edge with negative EV.
- **Perceived against genuine edge.** The existing estimation-error cases were re-run with the +5% odds.
- **Chart 5** (`chart5_edge_and_saving.svg`).
- **Report §14** of `docs/research/portfolio_diversification.md`.
- **Ten new or extended tests**, giving 50 in all.

**Headline findings** (illustrative portfolio, independent outcomes):
- **Compounding.** A +5% EV compounds as (1.05)^k: the nine-fold returns 1.551 per credit, against 1.216 for the 4-fold.
- **Positive EV and losing years.** At +5%:
  - A has expected year-end 7,757 but median 0, and loses in 92.5% of years.
  - B has expected year-end 6,046 and median 5,233, and still loses in **41.1%** of years.
  - Positive EV does not guarantee realised profit. The ranking by EV is the opposite of the ranking by the chance of finishing ahead.
- **H.** H = B2 + 208.33 interest in every simulated year. It finished ahead in 85% of years even at −5%, but its expected result is below saving everything (E, 5,231) except in the hypothetical +5% case.
- **Beating full saving.** B, G and H have an identical chance of beating E at each level (12.1%, 25.8% and 50.3%). It is the same event scaled by exposure.
- **Perceived edge.** If the true probabilities are 3 points below the estimates, a perceived +5% becomes a genuine EV of +1.3% to −16% per pick. B's expected net per week becomes −6.63 and it finishes ahead in 25% of years.

**Validation:**
- **Exact results.** Closed forms agree within 5.7e-14. The production cross-checks agree at −5%, 0 and +5% for all six strategies.
- **Savings.** The account values match the 50-digit calculations.
- **Identity.** H − B2 equals the interest in every year.
- **Monte Carlo.** 465 diagnostics, none beyond 3 standard errors (largest |z| 2.57).
- **Earlier results.** Reproduced unchanged.
- **Tests and lint.** 50 focused tests pass; ruff is clean. No full CI regression was run.

**Limitations:**
- The advantage is hypothetical, uniform and known; nothing shows it is achievable.
- The market probability is not modelled in the scenario.
- G and H are fixed splits.
- The savings rate is a hypothetical constant.

**Next:** stop for independent review and formal CP3B-0 acceptance. CP3B-1 and all later checkpoints remain unauthorised.

### 15.50 CP3B-0 accepted and closed; three levels of educational material; CP3B-1 planning authorised (owner, 29 Nov 2026)

**Final documentation clarifications** (`docs/research/portfolio_diversification.md`; results unchanged):
1. **The saving conclusion is qualified.** It holds with fair odds or a pricing disadvantage: §1 item 6, §11, §13 and §14.9. Under the hypothetical genuine +5% EV, the medians compare as follows:
   - B (5,233.28), G (5,232.30) and H (5,231.69) exceed keeping (5,000) and weekly saving (5,231.48), by under 2 credits for the latter.
   - All three stay below the lump sum (5,479.88).
   - A and C stay below all three benchmarks.
2. **Proportional scaling and rounding.** The identical chance of B, G and H beating weekly saving is exact only under exact scaling; settlement rounding could change boundary cases. The observed values were identical to the reported precision: 0.12062, 0.25843 and 0.50281 (§14.5).
3. **Analytical expected against simulated mean.** The two are now labelled consistently (§5.1 convention, §5.2, §6.4, §8 and the §14.4 table with both columns, §14.5 and §14.6). Example: B at +5% has an analytical expected 6,046 and a simulated mean of 6,051 ± 10. A at +5% has 7,757 against 7,831 ± 89, where rare nine-folds dominate.

**CP3B-0 formally accepted and closed (P8-CP3B0-ACCEPT).**
- **Commits:** `cfaaaee` (implementation), `1d8e1dd` (review refinements), `c2b5f30` (edge and savings extension) and this closure.
- **Carried:** all documented assumptions, methodological limitations, historical data limitations and approved conclusions.
- **The quantitative research is complete.** There are no further scenarios, allocations, horizons, rate sensitivities or optimisation.

**Owner decision: Training Ground simplicity (P8-CP3B-LEVELS).** The research is sophisticated; the product must feel simple. Training Ground priorities are simplicity, accessibility, ease of understanding, progressive learning and engagement. Assume a football fan with limited statistics knowledge. Include something only if it materially improves a typical user's understanding. Simplicity takes precedence over comprehensiveness.

**Three levels of educational material:**

| Level | Scope | Status |
|---|---|---|
| **1. Training Ground** (app) | How Diski 9 works; why predictions are grouped; probability and odds; combining predictions; payout against recovery and profit; estimate accuracy; Estimated Goals and Match Lab; developing and critically assessing your own view | CP3B-1 (planning authorised) |
| **2. Future YouTube channel** | Detailed diversification research, annual Monte Carlo, alternative portfolios, positive and negative EV scenarios, estimation uncertainty, dependence, exposure, savings and mixed savings, opportunity cost, detailed probability modelling | Future opportunity only; **no content creation or implementation authorised** |
| **3. Internal research** | The complete CP3B-0 report, script, results, charts, tests and assumptions | Retained in full; never simplified because Training Ground shows less |

**Approved educational direction for Training Ground:**
- **Diversification.** A simple comparison of A (nine-fold) and B (40/30/20/10), using the same nine picks and 100 credits. Use a few statistics and simple visuals. Separate any payout from recovery. Never imply that diversification guarantees profit, creates EV or removes uncertainty. C, B2, G and H are not required.
- **Edge and EV.** Introduce edge intuitively, and EV once probability and odds are understood. Production definitions are unchanged. Cover:
  - what the market thinks and what you think;
  - why a difference from the market does not automatically overcome the margin;
  - why accuracy matters.
  Link to Match Lab and Your View without implying that an estimate proves an advantage. Distinguish a hypothetical genuine EV from an estimated or perceived edge.
- **Saving.** Keep the responsible-decision message concise. Include a savings comparison only if it is simple, with the hypothetical 10% rate stated, illustrative money distinguished from credits, and credits described as having no value and earning no interest. Otherwise keep it for YouTube.

**CP3B-1:** read-only planning and investigation authorised; implementation not authorised. CP3B-2, CP3B-3, CP2B.2, CP4, Phase 9 and all other restricted areas remain unauthorised. No full CI regression.

### 15.51 CP3B-1 Training Ground (implementation for review, 29 Nov 2026)

**Approved decisions (owner):**
- **Topic order:** How Diski 9 works; odds and probabilities; combining predictions; why diversify; credit recovery; Estimated Goals; goals to match probabilities.
- **Edge and EV** come at the end of topic 7. Production definitions are unchanged, and the 1.90 example is used.
- **No numerical savings comparison** in Training Ground; only the short responsible-decision message. Savings detail is kept for Level 2 / 3.
- **The Portfolio Build methodology expander** is unchanged, for review in CP3B-2.
- **Number and word limits** are guidelines only.

**Implementation:**

| File | Change |
|---|---|
| `src/diski9/app/challenge/training.py` (new) | Seven topic cards on one page. Worked numbers come from production code: `structured.evaluate_groups` (A against B, settlement rounding), `odds.implied.normalise` (market probability), `odds.value.edge_pp` / `expected_value`, and `methodology.worked_example` (the Goal Model). |
| `src/diski9/app/challenge/pages.py` | `learn_page()` renders the Training Ground. The How to play expander gains "New to Diski 9? Start with the Training Ground" (`/learn#tg-how-it-works`). |
| `src/diski9/app/assets/diski9.js` | About 20 lines that open the card a `#tg-…` link points to (direct loads, chip links, client-side navigation). |
| `src/diski9/app/assets/style.css` | Training Ground styles: chips, cards, amber key-idea lines, CSS bars, responsive rules. Existing tokens and the bucket and recovery-gauge styles are reused. |
| `tests/test_phase8_cp3b1.py` (new) | Seven focused tests, including a browser test at three widths. |

No Plotly, no new callbacks, data access, dependencies or migrations.

**Content safeguards:**
- **Independence** is stated where chances are multiplied.
- **The 5% price disadvantage** is described as hypothetical, per pick.
- **Break-even and margin-adjusted market probability** are distinguished; neither is called the true chance.
- **Payout, recovery and positive return** are separated.
- **No claim** that diversification guarantees profit or creates EV.
- **Topic 7** has the 15% against 12% example behind "More detail", and the main text says "a view, not proof".
- **No research-only material:** no savings figures, no 5,000-credit research balance, and none of the C/B2/G/H portfolios, Monte Carlo or advanced statistics (enforced by a test).

**Numbers reconciled:**

| Figure | Training Ground (production engine) | Accepted research |
|---|---|---|
| B: any payout | 0.436193 | `p_any_payout` 0.436193 |
| B: full recovery | 0.156609 | `p_recover_exposed` 0.156609 |
| Payouts | 98.28 / 207.85 / 481.33 | identical |
| A: nine-fold payout | 40,968.72 | identical |
| A: nine-fold frequency | about 1 week in 650 | identical |
| Market probability at 1.90 / 1.90 | 50% | — |
| Break-even at 1.90 | 52.6% | — |
| Your view 52% | edge +2.0 pp, EV −1.2% | — |
| Your view 55% | edge +5.0 pp, EV +4.5% | — |
| 15% pick at odds 7.00, really 12% | EV +5.0% at the estimate, −16.0% actual | — |

**Home entry point:** the How to play expander only. The Learn & Research card stays informational without links, preserving the accepted P8-R4AB-FINAL decision; adding a link there broke its accepted test, so the link was not kept. The Training Ground tab remains in the navigation.

**Validation:**
- `tests/test_phase8_cp3b1.py` (7) passes.
- With the related suites (`test_phase8_cp3a1`, `test_phase8_cp3a2`, `test_phase8_r4ab`, `test_challenge_ui`, `test_a3_guidance`, `test_research_cp3b0`), everything passes after the Home-card correction.
- Browser at 390 / 768 / 1280 px:
  - seven collapsed cards with visible takeaways;
  - a chip link opens its card;
  - a direct `/learn#tg-probabilities` load opens it;
  - Home How to play lands on topic 1, opened;
  - no horizontal overflow and no page errors.
- Ruff check and format are clean. No full CI regression was run.

**Limitations:**
- The anchor-opening relies on the small client-side script; without JavaScript the anchors still scroll but the card stays closed.
- A same-page change to a different anchor opens the new card without closing others, which is intended.
- The worked numbers use a fixed illustrative example, not live fixtures.

**Next:** stop for independent review, owner testing and formal acceptance. CP3B-2 and CP3B-3 remain unauthorised.

### 15.52 CP3B-1 review refinements (owner and independent review, 29 Nov 2026; awaiting formal acceptance)

**Review outcome.** The review of `36fa2a8` confirmed:
- the approved architecture is followed;
- production calculations are reused;
- the scope is appropriate.

The owner accepted keeping the Home cards informational (P8-R4AB-FINAL). Only educational wording changed. Layout, topics, navigation, anchors, branding and the Home entry point are unchanged.

**Refinements (`src/diski9/app/challenge/training.py`):**
1. **Topic 4 (Why diversify?):**
   - New takeaway: "In our example, splitting brought more frequent returns and smaller swings - but no guaranteed profit."
   - The bars now use percentages, from the production engine:

     | | A: one nine-fold | B: Diski 9 split |
     |---|---:|---:|
     | Any payout | 0.15% | 43.6% |
     | Full recovery | 0.15% | 15.7% |

   - "About 1 week in 650" is kept as a supporting sentence.
   - Independent outcomes and the hypothetical 5% per-pick disadvantage are stated.
   - More detail now lists the nine example probabilities by group, and qualifies the fair-price and disadvantage conclusions by the example's assumptions.
   - The nine-fold is described as what it *would* pay (40,968.72). B keeps a smaller 10-credit nine-fold (it would pay 4,096.87), so it reduces exposure to that rare outcome rather than eliminating it.
2. **Topic 5 (Understanding credit recovery):**
   - Partial recovery: 98.28 back, a loss of 1.72.
   - Break-even: exactly 100 back. This is a conceptual illustration; a test confirms that 100 is not an attainable outcome of the example.
   - Positive return: 207.85 back, a gain of 107.85.
   - Full credit recovery means at least 100 back, so it includes break-even and a positive return.
   - The gauge, the Portfolio Build link and the responsible-decision message are kept.
3. **Topic 7 (EV):**
   - EV is "the average gain or loss you would expect per credit if your probability estimate were correct" (same production formula and numbers).
   - pp is explained as percentage points.
   - New key idea: "Your probability is an estimate, not proof. A positive estimated EV does not establish a genuine advantage, and even a genuine advantage cannot guarantee a positive result."
   - The long-shot detail now explains that the same probability error has a bigger EV effect at higher odds. At 7.00, 15% really 12% moves EV from +5.0% to −16.0%. At 1.24, 85% really 82% moves it from +5.0% to only +1.3%.
4. **Topic 2:** distinguishes the break-even probability (1 ÷ odds), the margin-adjusted market estimate and the unknown true probability. New takeaway: "A price shows a break-even chance; remove the margin for the market's estimate."
5. **Topic 3:** independence is stated before multiplying, with a note that real matches are not always independent. The takeaway and key idea say "with independent picks, each extra *uncertain* pick…".

**Validation:**
- `tests/test_phase8_cp3b1.py` has 9 tests (2 added: topic 4 percentages and the nine probabilities; topic 5 examples). The wording safeguards were updated, and the browser test also checks overflow with every More detail open.
- Related suites (CP3B-1, CP3A-1, CP3A-2, R4-AB, challenge UI, A3 guidance, CP3B-0 research):
  - 172 passed;
  - the initial CP3B-1 run before the Home-card correction was 169 passed and 1 failed;
  - after the correction: 170 passed;
  - now: 172 with the 2 added tests.
- Ruff check and format are clean. No full CI regression was run.

**Next:** stop for independent review, owner testing and formal CP3B-1 acceptance. CP3B-2 and CP3B-3 remain unauthorised.

### 15.53 CP3B-1 accepted and closed; CP3B-2 planning authorised (owner, 29 Nov 2026)

**CP3B-1 Training Ground formally accepted and closed (P8-CP3B1-ACCEPT).**
- **Commits:** `36fa2a8` (implementation) and `7ea179f` (review refinements), following an independent review with no material outstanding concerns.
- **Validation accepted:**
  - 9 focused tests (`tests/test_phase8_cp3b1.py`);
  - 172 tests in the related suites;
  - clean lint.
- **Kept as accepted:** the design, branding and educational content. That includes the seven topics in the approved order, the collapsed cards with takeaways, the anchors, the How to play entry point and Home cards that stay informational (P8-R4AB-FINAL).

**Next:** read-only CP3B-2 (Match Lab education) planning is authorised; implementation is not. CP3B-3, CP2B.2, CP4, Phase 9 and all other restricted areas remain unauthorised. No full CI regression.

### 15.54 CP3B-2 Match Lab education (implementation for review, 29 Nov 2026)

**Approved decisions (owner):**
1. **Methodology expander.** Keep the Portfolio Build "How Diski 9 Calculates Probabilities" expander (formulas, parameters, market-value information, changelog) and add a short introductory link to Training Ground topics 6 and 7.
2. **Model matches only.** The scoreline grid appears only for matches with an independent Diski 9 model. The market-implied explanations and behaviour are unchanged.
3. **Model baseline only.** The grid always shows the Diski 9 model baseline, labelled as such. There is no grid that updates with Your View and no new callbacks.
4. **Fixed 0–5 grid.** All other scores are shown separately; nothing is truncated or renormalised.

**Implementation:**

| File | Change |
|---|---|
| `src/diski9/app/scoreline.py` (new) | Presentation only. Cells are P(home i) × P(away j) from `goal_model.poisson_pmf`. The other-scores share is 1 − the grid sum. Market rows show the grid part, the other-scores part (production total − grid part) and the production total (`goal_model.markets`). Includes the most likely displayed score and the HTML section. |
| `src/diski9/app/lab.py` | Grid inserted inside "How it's calculated" (model only) as steps 5 and 6. "Learn more" link in the model's "About estimated goals" popover. Training Ground links in the model/market/edge/EV glossary. EV explainer opens with the approved sentence; the example, caution, glossary definitions and formulas are unchanged. |
| `src/diski9/app/methodology.py` | Introductory links to topics 6 and 7; reference content unchanged. |
| `src/diski9/app/assets/style.css` | Grid styles (subtle result shading, amber most-likely outline, legend, compact mobile cells). The Your View ± value boxes widened from 76 to 84 px with tighter padding, so signed values such as +0.30 are not clipped at 390 px. |
| `tests/test_phase8_cp3b2.py` (new) | 24 tests. |

There are no model, calculation, edge or EV definition changes, no new dependencies, data access or callbacks.

**Mathematical validation** (independent of the production formulas):
- **Cells:** match an independent Poisson implementation, to 1e-12.
- **Totals:** grid + other scores = 1. The other-scores share equals the separately summed tail of an 80 × 80 joint grid.
- **Classification:**
  - each cell belongs to exactly one outcome per market;
  - the grid part per outcome matches an independent classification;
  - the other-scores part per outcome matches the independently summed tail for that outcome, and is never negative;
  - other-scores parts add up to the overall other-scores share within each market;
  - mutually exclusive outcomes add up to 1.
- **Production agreement:** totals equal `goal_model.markets`, and the Match Lab's own displayed probabilities equal it.
- **Fixture checks:** six goal pairs, including 0 goals and 4.5 against 4.5.
- **Example:** at 1.93 against 0.96, the grid holds 98.54% and other scores 1.46%. Home win is 58.61% + 1.42% = 60.03%; draw 21.73% + 0.00%; away 18.19% + 0.05%; under 2.5 is entirely within the grid.

**Browser checks (390 / 768 / 1280 px):**
- the grid has 36 cells, one highlighted, and fits within the width at every size (cells 12 px or more);
- after a Your View change (home goals 3.00), the Match Lab outputs change while the grid is identical and still labelled "Diski 9 model baseline";
- "+0.30" fits every Your View ± box;
- the Match Lab link opens Training Ground topic 7, and the methodology expander link opens topic 6;
- no page-level horizontal scrolling and no page errors.

**Related suites:** 22 files covering the Match Lab, Your View, CP3A, CP3B-1 and UI.
- First run: 515 passed and 1 failed.
- The failure was a CP3B-1 regression: `test_ui_polish` forbids any `max-width: 860px` rule, and the CP3B-1 `.tg-page` rule used one. It was not caught at CP3B-1 because that suite was not among the related suites then. Corrected here to `54rem` (864 px, no visual change); the suite then passes.
- Ruff is clean. No full CI regression was run.

**Limitations:**
- The grid reflects the model baseline, not Your View, by design.
- It is not shown for market-implied matches.
- The 0–5 cell view relies on the separate other-scores line for higher-scoring matches.

**Next:** stop for independent review, owner testing and formal acceptance. CP3B-3 remains unauthorised.

### 15.55 CP3B-2 review refinements (owner and independent review, 29 Nov 2026; awaiting formal acceptance)

**Review outcome.** The review of `5f2279e` confirmed:
- the approved architecture is followed;
- production calculations are reused;
- the scope is appropriate.

The design, layout, colours, grid size and model-baseline approach are kept.

**Refinements:**
1. **CSS regression assertion made specific** (`tests/test_ui_polish.py`).
   - **Original intent confirmed** from the history: commit `6a4acf8` removed `max-width: 860px` from `.methodology-body` ("Methodology section uses the card width"). The test's blanket `"max-width: 860px" not in css` was a proxy for "the methodology expander is not capped".
   - **New assertion:** every CSS rule whose selector names `methodology` (`.methodology`, `.methodology-body` and their descendants) must contain no `max-width`. The existing `.methodology-body { padding: 4px 18px 14px; }` check is kept.
   - **Protection is stronger, not weaker:** any methodology cap now fails, not only 860px. A scratch check showed it fails both for a re-added 860px cap and for a capped methodology rule inside a media query.
   - **Unaffected:** the paragraph line length (`.meth-block p { max-width: 78ch }`) and other pages' widths. The Training Ground keeps `54rem`.
2. **Your View probability reporting error corrected.** The CP3B-2 completion message said 88.6%. The production values for the illustrated fixture with home goals 3.00 against 0.51 (`goal_model.markets`) are:

   | Outcome | Probability |
   |---|---:|
   | Home win | 86.59% |
   | Draw | 9.64% |
   | Away win | 3.77% |

   This matches the screenshot (86.6 / 9.6 / 3.8). The model baseline at 1.97 against 0.51 is 72.27 / 19.15 / 8.58. The error was in the chat report only; this record never contained it, and no calculation changed.
3. **Independent market classification.** `tests/test_phase8_cp3b2.py` defines its own reference conditions (for example `h − a > 0`, `min(h, a) ≥ 1`, `h + a > 2.5`), separate from `scoreline.OUTCOMES`. These are used for the grid-part and tail-part checks and the one-outcome-per-market check. A further test asserts that the implementation classifies every cell exactly as the reference does. Production reconciliation, probability-mass checks and tolerances are unchanged.
4. **Rounding copy** (`src/diski9/app/scoreline.py`):
   - "Displayed percentages may not add up exactly due to rounding." now appears beneath the market table. For example, Over 2.5 shows 43.4% + 1.5% = 45.0% from unrounded values; nothing is adjusted.
   - The zero sentence now reads "A displayed 0.0% may represent a very small probability rather than an impossible outcome."

**Validation:**
- `tests/test_phase8_cp3b2.py`: 24 passed (updated wording and independent reference).
- `tests/test_ui_polish.py`, together with `tests/test_phase8_cp3b1.py`: 46 passed across the three files.
- Browser checks at three widths are included in the CP3B-2 file. Ruff is clean.
- The full 516-test related suite was not rerun, as agreed; broader regression belongs to CP3B-3, subject to authorisation.

**Next:** stop for independent review, owner testing and formal CP3B-2 acceptance. CP3B-3 remains unauthorised.

### 15.56 CP3B-2 accepted and closed; CP3B-3 planning authorised (owner, 29 Nov 2026)

**CP3B-2 Match Lab education formally accepted and closed (P8-CP3B2-ACCEPT).**
- **Commits:** `5f2279e` (implementation) and `cc52565` (review refinements), following an independent review.
- **Accepted:**
  - the model-baseline scoreline grid and market reconciliation table;
  - the Training Ground links;
  - the aligned EV wording;
  - the 390 px Your View clipping fix;
  - the methodology-specific CSS regression assertion;
  - the independent mathematical validation;
  - the rounding and zero-probability explanations.
- **Validation accepted:**
  - 24 focused tests;
  - 46 tests in the combined affected suites;
  - clean lint.
- **Limitations carried:**
  - the grid shows the model baseline only (not Your View);
  - no grid for market-implied matches;
  - higher-scoring results rely on the separate other-scores line.

**Outstanding for CP3B-3:** the broader 22-file related-suite regression, last run at `5f2279e` (515 passed, 1 failed; the failure since fixed and its suite rerun individually).

**Next:** read-only CP3B-3 planning is authorised; execution is not. CP2B.2, CP4, Phase 9 and all other restricted areas remain unauthorised. No full CI regression.

### 15.57 CP3B-3 integrated verification (29 Nov 2026; evidence for owner review; CP3B not yet closed)

**Authorised (owner).** The six essential checks; the five optional checks skipped; one full integrated CI regression after the local checks. No features, calculation changes, dependencies, callbacks, migrations or infrastructure changes.

**1–2. Local regression** (code at `c1b0372`; this record adds documentation only).
- **Command:** `pytest tests --ignore=tests/backend` (the full top-level suite; it contains all 22 related-suite files, so one run covers both checks).
- **Result:** 1,808 collected; **1,807 passed, 1 error, 0 failed, 0 skipped**, no warnings (13 min 26 s).
- **The one error was caused by the run, not by the code.** The run used `-p no:logging` to reduce log output, which disables pytest's logging plugin and with it the `caplog` fixture that `test_f2_wsgi_health.py::test_readyz_corrupt_store_is_not_ready_without_details` needs. Rerunning that file under the normal configuration gave 20 of 20 passed. No code or test was changed.
- **Related suites:** within the same run, the 22 related files (516 tests) all passed. This closes the regression outstanding since CP3B-2 (previously 515 passed and 1 failed).
- **Research:** the 50 tests passed.
- **Lint:** ruff check and format are clean across the whole repository.

**3. Integrated browser walkthrough** (390 / 768 / 1280 px; a temporary script, not committed). The journey: Home → How to play → Training Ground topic 1 (opened) → chip → topic 7 (opened) → "Try your own view in the Match Lab" → Match Lab empty state → a match → "How it's calculated" → the grid titled "5. Scoreline chances - Diski 9 model baseline" (36 cells, fits the width) → the grid's link → topic 7 (opened) → browser back → the same match (`/lab?fixture=9001&ctx=research`) → Portfolio Build methodology link → topic 6 (opened) → back → Home.
- No page-level horizontal overflow at any of the 8 measured steps, at every width.
- No page errors.
- **Observation:** cards opened earlier in a session stay open when the user returns to the Training Ground. This is intended and harmless.

**4. Consistency audit (documentation only):**

| Training Ground figure | Source | Check |
|---|---|---|
| Topic 4: 0.15% / 43.6% any payout; 0.15% / 15.7% full recovery; 98.28; 40,968.72; 4,096.87 | Production `structured.evaluate_groups`; research `results.json` (`exact.illustrative.0.05`) | `test_phase8_cp3b1` (to 1e-12) |
| Topic 5: 98.28 (−1.72); 207.85 (+107.85); 16% gauge; 100 not an attainable outcome | Same | `test_phase8_cp3b1` |
| Topic 2: 1.90 / 52.6% break-even / 105.3% / 50% market | `odds.implied.normalise` | `test_phase8_cp3b1` |
| Topic 3: 75 / 56.2 / 42.2 / 31.6 / 7.5% | 0.75^k (independence) | `test_phase8_cp3b1` |
| Topic 7: edge +2.0 / +5.0 pp; EV −1.2% / +4.5%; 15% → 12% EV +5.0% → −16.0%; 85% → 82% EV +5.0% → +1.3% | `odds.value.edge_pp` / `expected_value` | `test_phase8_cp3b1` |
| Topic 7 worked example 60.0 / 21.7 / 18.2%, etc. | `methodology.worked_example` → `goal_model.markets` | live |
| Match Lab grid and reconciliation | `goal_model.poisson_pmf` / `markets` | `test_phase8_cp3b2` (independent reference, to 1e-12) |

The research `results.json` and script are unchanged since `c2b5f30` (SHA-256 of `results.json`: `084f4df2…0694a64`). No simulation was rerun.

**5. Basic accessibility** (all three widths):

| Check | Result |
|---|---|
| Training Ground cards | Native `<details>`: Enter opens, Space closes |
| Match Lab expander ("All markets") | Opens with Enter |
| Tab order | Chips 1–7, then card headings 1–7 |
| Topic nav | `aria-label` "Training Ground topics"; chips have names like "1 How Diski 9 works" |
| Visible focus | Card headings show the browser focus outline. Chips show focus with an amber border and text colour (`.tg-chip:focus`), no outline: visible, and noted as a **minor** observation. |
| Gauge | `role=img` with the label "16% chance of getting 100 or more back" |
| Bars | Each bar has its value as adjacent text, e.g. "43.6%" |
| Grid headings | 6 column and 6 row headings with `scope` |
| Smallest text | Training Ground 12.5 px; grid 12 px at 390 px, 12.5 px otherwise |

**No material accessibility issue was found.**

**6. Consolidated documented limitations (carried):**
- **CP3B-0:** assumed probabilities; uniform illustrative pricing; stylised uncalibrated dependence; annual balance as a research abstraction; no historical validation (feasibility memo); B2/G/H small stakes are theoretical.
- **CP3B-1:** opening a card from a link relies on a small script (without JavaScript the anchor still scrolls); fixed illustrative examples rather than live fixtures; earlier-opened cards stay open within a session.
- **CP3B-2:** the grid shows the model baseline only (not Your View); no grid for market-implied matches; the other-scores line covers higher scores; rounded displays may not add up exactly.
- **CP3B-3:** chip focus is shown by colour and border rather than an outline (minor); browsers verified in Chromium only.
- **Earlier phases:** R1–R5 limitations unchanged (§15.46).
- **Level 2 / 3 material:** the full research is retained in `docs/research/` for possible future YouTube content (§15.50).

**Full integrated CI:** run on the commit carrying this record (code identical to `c1b0372`). Expected **2,816** = 2,733 (run 184) + 50 + 9 + 24. The result is recorded in a follow-up documentation-only commit.

**Full integrated CI result: run 186 failed (2 of 2,816). Stopped for owner decision; no changes made.**
- **The run:** run ID 46270747345, `workflow_dispatch` (always the full suite), commit `d91d9a0` (code identical to `c1b0372`), job `checks` 141370875259.
- **Steps that passed:** lint, formatting, competition-schema migration from an empty database, the real Supabase Auth server (official image), PostgreSQL 17 and the pinned Playwright / Chromium set-up.
- **Test step:** 38 min 01 s. **2,814 passed, 2 failed, 0 skipped, 0 errors.**
- **The count reconciles:** 2,816 = 2,733 (run 184) + 50 + 9 + 24.
- **Failed tests:** `tests/backend/test_backend_phase8_r4ab_browser.py::test_home_states_in_the_browser_at_three_widths` and `tests/backend/test_backend_phase8_r4c_browser.py::test_rolling_participant_journey_at_three_widths`. Both raise `PublicationRefused: The submission deadline for these fixtures has already passed.` from `rounds.py:627`, while the test is still setting up its rolling round, before any page is checked.

**Preliminary cause: a calendar dependency in the test set-up (R4-C helpers), not a CP3B defect.**
- **What the tests do:** they choose a close of "the next Sunday 14:00 SAST at least 3 hours away". When run after this Sunday's 14:00 SAST, that is next Sunday.
- **What the service does:** `publish_rolling` builds the round window from the current time (this weekend). The service resolves the rolling entry close as the first Sunday 14:00 at or after the window start (`rolling.entry_close`), which is today's close, already passed. Publication is therefore correctly refused.
- **Why it ran in this window:** CI ran at 14:05–14:43 UTC (16:05–16:43 SAST), after the Sunday close. CI run 184 ran on Sunday morning (10:45 SAST) and passed.
- **Not related to CP3B:** CP3B changed no backend code, schema or these tests (`git diff f7daf8d d91d9a0 -- src/diski9/backend tests/backend migrations_app src/diski9/challenge` is empty).
- **Reproduced locally:** at Sunday 16:50 SAST on the disposable PostgreSQL, the R4-C test fails with the same error at `d91d9a0`.
- **Expected window:** it should fail whenever the suite runs between Sunday 14:00 SAST and the end of that round window, and pass otherwise. This is the same family as the CI run 183 CP3A-5 calendar dependency.

**Proposed resolution (needs owner authorisation, then one further CI run):** a test-only correction in the shared helper or the two tests, so that the chosen close always falls inside the round's own window, following the service's rule. For example, during the late-Sunday period, build the development snapshot and round for the next weekend's window, or choose a close later in the current window when enough time remains. No product change, no weakened assertions and no skips.

**Alternative (not recommended on its own):** re-run CI outside the late-Sunday window. That would very likely pass but leaves the dependency in place.

**Status:** CP3B-3 local checks complete; the full CI gate is not met. CP3B-3 and CP3B remain open pending the owner's decision.

### 15.58 CP3B-3 calendar correction: synthetic rolling-round set-up (owner-authorised, 29 Nov 2026; test-only; CP3B not yet closed)

**Authorisation:** a narrow, test-only correction to the two CI run 186 failures, focused validation and one further full CI run (owner, 29 Nov 2026). No production, CI-configuration, window or deadline change.

**Confirmed root cause** (checked against the code, not only the CI symptom):
- **The production rule:** `rounds._evaluate_publication` resolves the rolling close as `rolling.entry_close(publish_rule, window_start)`, the first weekly close at or after the round's window start. It then refuses the round if that close is outside the window or already past.
- **The test set-up:** `rolling_helpers.publish_rolling` built the round window from the development snapshot: from 1 day before the first kickoff to 1 day after the last (about now − 21 h to now + 67 h). The R4-AB and R4-C browser tests asked for an absolute close of "the next Sunday 14:00 SAST at least 3 hours away", which can be up to 7 days ahead. Nothing kept the window consistent with that close.
- **The §15.57 preliminary explanation was right, but incomplete.** Simulating the old set-up every 5 minutes across a week with the production `entry_close` shows the tests could only publish from Thursday evening (R4-AB about 19:00, R4-C about 21:50 SAST) to Sunday 14:00 SAST:

| Start time (SAST) | Old set-up result |
|---|---|
| Sunday 14:00 to Monday morning | Refused: today's close has already passed (the CI run 186 failure) |
| Monday morning to Thursday evening | Refused: the next Sunday close is outside the 67-hour window |
| Thursday evening to Sunday 11:00 | Published with the intended close |
| Sunday 11:00 to 14:00 | Published, but silently with today's close instead of the intended one |

- **Why it was not seen earlier:** every full CI run since these tests were written (28–29 Nov) started on a Saturday or a Sunday morning SAST.

**Other consumers inspected:** every other user of `publish_rolling` (R2, R2 migration, R3, R4-AB, R4-C, R4-D, R5 and R5 week) passes a relative `close_in` of 4 seconds to 2 days. The schedule's weekday and time are copied from that close, and the close always lies inside the synthetic window, so those tests are calendar-independent. The R4-C brand browser test (`representative_snapshot`, the CP3A-5 / CI run 183 correction) already derives its window and close from the production rule. `test_backend_phase8_r1.py` has its own separate helper with relative closes of up to 2 days.

**The correction (test-only, `tests/backend/`):**
1. **`rolling_helpers.weekend_close(now, gap)`:** the production close, found with production `weekly_window` and `entry_close` exactly as CP3A-5's `representative_snapshot` does it. That is this weekend's Sunday 14:00 SAST if at least `gap` remains, otherwise next weekend's.
2. **`rolling_helpers.round_window(window, close)`:** the synthetic window kept consistent with the close under the production rule. It starts just after the previous weekly close (1 µs later, because `entry_close` moves on only when the close is before the start) and ends no earlier than the close. It is a no-op whenever the close already lies in the synthetic window, which is every relative `close_in`.
3. **`publish_rolling`:**
   - accepts an absolute `close_at` and uses `round_window`;
   - asserts that the published `deadline_at` equals the intended close, so a silent mismatch like the old Sunday 11:00–14:00 case now fails loudly.
4. **`close_rule`:** factored out of `rolling_schedule`. It now converts the close to UTC before copying its weekday and time; the old code labelled any zone as UTC. This flaw was found and fixed during this correction and is covered by the new test.
5. **R4-AB browser test:** `close = weekend_close(now, 3 h)`, passed as `close_at`. The "more than two hours left" open state and its status assertion are unchanged.
6. **R4-C browser test:** `close = weekend_close(now, 10 min)`, where 10 minutes is the first kickoff, which must stay inside its 15-minute cutoff.
   - Under the production rule, a window holding that fixture cannot start after an earlier Sunday close. So the close is the first Sunday 14:00 after the kickoff.
   - This means the minimum time left falls from 3 hours to 10 minutes. That only matters between Sunday 11:00 and 13:50, where the old set-up was already effectively using today's close.
   - The journey takes about 71 s locally. The unused `SAST` constant was removed.

**Unchanged:** production code, the Sunday 14:00 SAST close, the Friday 00:00 to Monday 00:00 SAST production window, CI configuration, and every browser journey and assertion. No skips, retries, waits or clock framework.

**New regression tests:** `tests/backend/test_backend_phase8_cp3b3_calendar.py`, 4 tests, about 13 s, no database. They run every 10 minutes across three weeks (21 Dec 2026 to 11 Jan 2027, including the month end, the year end and ISO week 53), plus 16 named instants: a weekday; Thursday evening; Friday 00:00 and 08:00; Saturday; Sunday morning; just under 3 hours left; 10 minutes left; 13:59:59, 14:00:00 and 14:00:01; 16:05 (the run 186 time); 23:59:59; Monday 00:00 and 00:00:01; and Sunday afternoon at a month end. For each one they check:
- the close is a Sunday 14:00 SAST at least `gap` away;
- the test schedule's rule and the production rule both resolve exactly that close from the window start;
- the close is within the window;
- every fixture is inside the window and has not yet kicked off.

They also check that the Sunday boundary selects this week's or next week's close as expected, and that relative closes leave the synthetic window unchanged. The test fails if either the 1 µs edge or the UTC conversion is reverted.

**Focused validation:**
- **Both browser tests on the real clock:** passed at Sunday 17:08 SAST, after the close, in the same window in which CI run 186 failed (R4-AB 78 s, R4-C 71 s).
- **All helper consumers plus the new tests:** see below.
- **Lint and formatting:** clean.
- **Every `rolling_helpers` consumer plus the new tests, on disposable PostgreSQL:** R2, R2 migration, R3, R4-AB, R4-AB browser, R4-C, R4-C browser, R4-C brand browser, R4-D, R5, R5 week, R5 Match Lab browser and the CP3B-3 calendar file. **92 passed, 0 failed, 0 skipped** (6 min 10 s), Sunday about 17:10–17:16 SAST. This is 88 existing tests plus the 4 new ones.

**R4-C 10-minute allowance (owner clarification):**
- **Journey time:** it took 45.7 s in CI run 184 and about 71 s locally. Its own existing 300 s timeout (`proc.communicate(timeout=300)`) would fail the test long before a 10-minute close could be crossed. Even the worst case therefore has a margin of about 13 times the CI journey time.
- **When the close can be crossed:** 10 minutes left is reached only if the test starts between Sunday 13:50 and about 13:53 SAST. Outside that, at least about 7 minutes more remain, and usually hours or days.
- **Publication timing:** publication happens immediately after the close is chosen, within milliseconds. The first kickoff at 10 minutes is unchanged from the original design.
- **Boundary coverage:** every calendar-test instant checks that the time left is at least 10 minutes. The named instants 13:50:00 (today's close) and 13:59:59 (next week's close) cover the switch.

**Expected full CI count:** 2,820 = 2,816 (run 186) + 4 new calendar tests. Target: 0 failed, 0 skipped, 0 errors.

**Remaining limitations:**
- The browser tests' "time left" now depends on when CI starts: from 10 minutes to about 7 days for R4-C, and from 3 hours to about 7 days for R4-AB. The browser runs themselves are only verified on the real clock at the time they run; the deterministic calendar tests cover the set-up logic at every other time.
- The test schedule keeps its close in UTC, which is exact for SAST (no daylight saving).

**Full integrated CI result: run 187 passed.**
- **The run:** run ID 46278231999, `workflow_dispatch` (always the full suite), commit `c208990` (the exact corrected commit), job `checks` 141394254299. CI configuration unchanged.
- **When it ran:** Sunday 15:24–16:06 UTC (17:24–18:06 SAST), after the Sunday close. This is the period in which run 186 failed.
- **Steps that passed:** lint, formatting, competition-schema migration from an empty database, the real Supabase Auth server, PostgreSQL 17 and the pinned Playwright / Chromium set-up.
- **Test step:** 40 min 21 s. **2,820 collected: 2,820 passed, 0 failed, 0 skipped, 0 errors.**
- **The count reconciles:** 2,820 = 2,816 + 4 new calendar tests.
- **The tests that failed in run 186:** both passed. The R4-AB home-states test took 53.8 s and the R4-C journey 47.7 s. All 4 calendar tests passed.

**Status:** the full CI gate for CP3B-3 is met. CP3B-3 and CP3B remain open pending formal owner acceptance.

### 15.59 CP3B formally accepted and closed (owner, 29 Nov 2026)

**Accepted (owner, after ChatGPT's independent review of the GitHub evidence):**
- CP3B-0 quantitative research (closed earlier, §15.50)
- CP3B-1 Training Ground (§15.53)
- CP3B-2 Match Lab education (§15.56)
- CP3B-3 integrated verification and acceptance (§15.57)
- the calendar-dependent test correction `c208990` (§15.58)
- the full CI evidence `0a191b7`: run 187 (ID 46278231999) with **2,820 passed, 0 failed, 0 skipped, 0 errors**, test step 40 min 21 s

**CP3B-3 and CP3B are formally closed.**

**Commits:**
| Part | Commits |
|---|---|
| CP3B-0 | `cfaaaee`, `1d8e1dd`, `c2b5f30`; closure `8a8bf6d` |
| CP3B-1 | `36fa2a8`, `7ea179f`; closure `f5e2058` |
| CP3B-2 | `5f2279e`, `cc52565`; closure `c1b0372` |
| CP3B-3 | `d91d9a0`, `949e8ec`, `c208990`, `0a191b7` |

**Accepted limitations (carried forward, unchanged):**
- **CP3B-0 research:**
  - the probabilities are assumed;
  - pricing is uniform and illustrative;
  - the dependence model is stylised and uncalibrated;
  - the annual balance is a research abstraction;
  - there is no historical validation;
  - the small B2/G/H stakes are theoretical.
- **CP3B-1 Training Ground:**
  - opening a card from a link relies on a small script;
  - the examples are fixed and illustrative;
  - cards opened earlier stay open within a session.
- **CP3B-2 Match Lab:**
  - the grid shows the model baseline only;
  - there is no grid for market-implied matches;
  - the other-scores line covers higher scores;
  - rounded figures may not add up exactly.
- **CP3B-3 verification:**
  - chip focus is shown by colour and border rather than an outline;
  - browsers were verified in Chromium only;
  - the R4-C browser test can have as little as 10 minutes before the close (only when CI starts between Sunday 13:50 and about 13:53 SAST);
  - the test schedule's close is stored in UTC (exact for SAST).

**Retained, not reopened:**
- the full research report, results, charts and feasibility memo in `docs/research/` (Level 3), as source material for possible future YouTube content (Level 2, not authorised; P8-CP3B-LEVELS);
- the accepted educational decisions (seven topics, simplicity over comprehensiveness, savings comparison omitted);
- the gold brand theme;
- every future enhancement record.

**Next:**
- **Authorised:** read-only investigation and a proposal for football-themed page and navigation icons.
- **Not authorised:** icon implementation, further CI runs, CP2B.2, CP4, Phase 9, protected databases, live provider requests, hosted deployment, production migrations, merge, tag and release.

### 15.60 Page and navigation icons (owner-approved after CP3B closure, 29 Nov 2026; awaiting review and formal acceptance)

A small aesthetic refinement: one football-themed icon for each of the five main pages, beside the navigation label and the page title. It uses the existing icon system only (`icons.py` → generated `assets/icons.css`, Lucide-style outline masks in `currentColor`). No new dependencies, external assets, callbacks, logic, models, data or calculations.

**Icons:**
| Page | Icon | Source |
|---|---|---|
| Home | `shield` | Existing; the same shield as the Home hero |
| Match Lab | `tactics` (board with X, O and an arrow) | New |
| My Challenge | `goal-net` (goal frame and net) | New |
| Training Ground | `cone` (training cone) | New |
| Leaderboard | `trophy` | Existing |

The new drawings use the 24 px grid and 2 px round strokes of the existing set.

**Presentation (as approved):**
- **Navigation:** 16 px icons with a 6 px gap before the label. They take the link's own colour: muted grey `rgb(139, 152, 165)` when inactive and amber `rgb(242, 184, 75)` when active.
- **Page headings:** 26 px amber icons before the white title, through `components.page_header(page_icon=…)`.
- **Home:** the navigation shield only. The hero shield and heading are unchanged, and the builder's "Weekly Challenge" heading has no icon.
- **Accessibility:** icons are decorative (`aria-hidden="true"`); the text labels and titles are what screen readers read.
- **Unchanged:** Training Ground topic colours, cards and content; navigation labels, destinations and active states.

**Changes:**
- `icons.py`: 3 new icons; `icons.css` regenerated.
- `challenge/callbacks.py`: a `NAV_ICON` table keyed by destination. `NAV` itself is unchanged.
- `components.py`: `page_header` takes an optional `page_icon`. Match Lab (`app.py`), My Challenge and Leaderboard (`pages.py`, `leaderboards_ui.py`) and Training Ground (`training.py`) pass theirs.
- `style.css`: 12 lines (icon size, gap and colour; flex alignment; the responsive rule).

**Deviation from the approved proposal (owner decision during implementation):** navigation icons are hidden from **481 to 1023 px**, not 481 to 900 px.
- **Why:** in the running app, signed-out visitors' Sign in / Create account buttons are wider than the signed-in menu, which the static mock-up didn't capture. With icons shown from 901 px, signed-out navigation wrapped from 49 to 100 px between 901 and about 975 px.
- **Decision:** the owner chose 1023 px, which keeps today's navigation height at every width with some margin for longer usernames.
- **Unaffected:** page-heading icons show at every width.

**Tests:**
- **Approved amendment** to `test_playtest_refinement.py::test_navigation_and_page_headings_are_consistent`:
  - the heading pattern now accepts the title after exactly one icon element, and the component, class and exact-title assertions are kept;
  - the four headings are checked against their own icon (`tactics`, `goal-net`, `trophy`, `cone`) with `aria-hidden="true"`;
  - the "Weekly Challenge" heading is asserted to have no icon.
  - A mutation check confirmed the test fails if Match Lab is given the wrong icon.
- **New `tests/test_page_icons.py` (3 tests):**
  - the destination-to-icon map, and that `icons.css` matches the generated output;
  - labels, destinations and the single active link are unchanged, and every navigation icon is decorative;
  - the CSS sizes, colours and responsive rule.

**Validation:**
- **Focused tests:** the original 200 (including the amended one) plus the 3 new icon tests: **203 passed, 0 failed, 0 skipped**.
- **Lint and formatting:** clean.
- **Live browser check:** the real app on disposable PostgreSQL with the test sign-in provider. 5 pages × 10 widths (390, 480, 481, 768, 900, 901, 980, 1023, 1024, 1280), signed out and signed in: 100 page states. It ran against the new code and against the pre-change commit `3c6d065` as a baseline.
  - **Navigation height:** identical to the baseline in all 100 states, e.g. signed out 168 / 78 / 100 / 49 px, signed in 170 / 80 / 51 px.
  - **Labels, destinations, rows and active link:** unchanged.
  - **Overflow, clipping and page errors:** none.
  - **Visibility:** navigation icons show at ≤480 and ≥1024 px and are hidden at 481–1023 px. Heading icons show at every width.
  - **Sizes and colours:** navigation icons 16 × 16 px, inactive grey and active amber, matching their link text. Heading icons 26 × 26 px in amber.
  - **Vertical alignment:** icon centre within 0.6 px of the label centre in the navigation, and within 0.9 px of the title centre in headings.
  - **Home:** no heading icon, and the hero shield is present.
- **Screenshots:** `docs/screenshots/phase8_icons/`:
  - `headings_1280.png`: all five pages, signed in;
  - `nav_desktop_1280.png`: signed out and signed in;
  - `nav_tablet_768.png`: no navigation icons, heading icon shown;
  - `nav_mobile_390.png`: 2-column grid, signed out and signed in.

**Limitations:**
- The tablet range (481–1023 px) shows no navigation icons, by design.
- Browsers were verified in Chromium only.
- A full CI regression was not run (owner decision); it will be part of the CP4 regression.

**Status:** implemented and verified; awaiting independent review and formal owner acceptance. CP2B.2, CP4, Phase 9 and further CI runs remain unauthorised.

### 15.61 Page and navigation icons accepted and closed (owner, 29 Nov 2026)

**Accepted (owner, after independent review of `2cff872`):**
- the five icons;
- amber page-heading icons;
- the existing active and inactive navigation colours;
- the revised 481–1023 px navigation breakpoint;
- the heading-consistency test amendment;
- 203 passing focused tests and 100 browser page-state checks;
- the documented limitations (§15.60).

**The icon refinement is formally closed.**

**Longest-username check (owner request at acceptance):**
- **Coverage before:** the §15.60 check signed in as a 9-character username, so it did not include the longest permitted one.
- **The limit:** 3–24 characters from letters, digits, spaces, `.`, `_` and `-` (`app_0001` CHECK).
- **Narrow check:** the running app, signed in as `WWWWWWWWWWWWWWWWWWWWWWWW` (24 of the widest character), at 480, 481, 1023, 1024 and 1280 px across all five pages, against the pre-icon commit `3c6d065`.
- **Result:**
  - navigation height identical to the baseline at every width (170 / 80 / 102 / 102 / 51 px);
  - rows unchanged; no overflow, clipping or page errors;
  - navigation icons hidden at 481 and 1023 px and shown at 480, 1024 and 1280 px.
- **Pre-existing behaviour, not caused by the icons:** at 1023–1024 px a 24-character wide username already wraps the navigation to two rows without icons (102 px in the baseline too); the icons add nothing.

**Next:** no further icon work. The icon changes will be covered by the CP4 integrated regression. CP2B.2, CP4, Phase 9 and all other restricted areas remain unauthorised.

### 15.62 CP2B.2 European research coverage: pre-validation implementation (owner-authorised, 29 Nov 2026; awaiting review; CP2B.2 stays open)

**Authorised:** implementation and validation on synthetic and recorded data only, plus two owner-approved corrections of pre-existing defects. No live provider request, protected database, production migration, hosted refresh or CI run.

**Approved scope (owner, 29 Nov 2026), as implemented:**
- **Home:** European matches appear as research-only rows in the existing unified list, labelled **UCL** / **UEL**, and count in the Learn & Research total. No European card, no third Home card; layout, navigation, branding and the two informational cards are unchanged. *(This reconciles §15.4's gold card with the later P8-WEEK and P8-R4AB-FINAL decisions.)*
- **Registry (P8-EURO-REG):** `leagues.EUROPEAN_COMPETITIONS` (2 Champions League, 3 Europa League), **outside** the domestic `COMPETITIONS`. Every competitive path (pools, editions, publication, weekend refresh sweeps, setup) reads only the domestic registry, so the domestic behaviour is unchanged by construction.
- **Main stage only:** exact provider names, "League Stage - 1…8", "Round of 32" (knockout play-offs), "Round of 16", "Quarter-finals", "Semi-finals", "Final". Qualifying rounds, the August "Play-offs", unknown names and the Conference League are excluded. The list was checked against every stage name recorded for 2025/26 and 2026/27.
- **Per-competition visibility control (P8-EURO-VIS):** `research_enabled` on each European entry, **both `False`** until the owner accepts a competition (a reviewed one-line change each). It is checked twice: when choosing fixtures for the research cache (`cache.research_fixture_ids`) and when the research list and Match Lab load their data (`app.data._research_gate`). Ingested or cached data alone therefore never makes a competition visible, and the two competitions are independent. No interface, migration, flag service or infrastructure.
- **Match Lab:** the existing States B and C unchanged: no independent model (`goal_model.UEFA_COMPETITIONS`), the existing market probabilities, source labels, availability explanations, freshness, completeness and fit-quality rules, Your View only from a reliable market-implied starting point, no edge or EV, latest data only (never frozen). Existing European team statistics and small-sample explanations are kept (European matches are outside every statistical window, so they show the existing "no matches yet" explanations).
- **Neutral-venue finals:** a European "Final" is stored as `neutral` / `european_final` (`ingestion.fixtures.refresh_venue_classification`); an explicit fixture override still wins. **Effect:** the stored venue designation only. European matches are never in statistical windows or the Goal Model, and the market-implied fit has no venue term, so no modelling logic changes.
- **Wording (approved):** "Diski 9 model probabilities are not available for European competitions." (no "yet"); the methodology limitation and the expander sentence now say Diski 9 shows no model probabilities for UEFA competitions and that the Match Lab may show market-implied estimated goals instead.

**Weekly Challenge exclusion (three layers, each tested; regardless of how attractive or eligible the odds are):**
1. the pool builder reads the domestic registry only: with both competitions accepted for research, fully eligible fresh European prices in the window, and even when a caller names leagues 2 and 3, no European fixture or offer reaches a snapshot (`tests/test_phase8_cp2b2.py`);
2. the bound schedule's `eligible_competitions` (domestic only): rolling-round and development-round publication with a Champions League fixture is refused (`tests/backend/test_backend_phase8_cp2b2.py`, `test_backend_phase8_cp2a.py`);
3. later layers: a draft naming a European fixture is refused (`not_on_sheet`) and a price edition adding one is refused (outside the published universe).

**Pre-existing defects found by the new browser test (owner-approved corrections, 29 Nov 2026):**

| | Defect 1: signed-in State C Match Lab failure | Defect 2: 18 px overflow at 390 px in State B |
|---|---|---|
| Symptom | A signed-in participant opening a research match with no Goal Model estimate and no reliable market-implied fit: the Match Lab never loaded (`KeyError: 'estimated_goals'`). Guests unaffected. | The State B comparison table ("Bookmaker consensus (actual)" / "Market-implied Model (fitted)") was 18 px wider than a 390 px screen. |
| Pre-existing | Reproduced on `8e6e0bc` with a **domestic** match (no model, no prices); the code path predates CP2B.2. | Identical 18 px on a **domestic** State B match (fixture 9100); the table dates from CP2B.1. |
| Cause | `lab_context.service_context` built a saved-view context from `lab.model_context`, which needs a baseline; State C has none. | `table.grid th { white-space: nowrap }` kept the long row labels on one line. |
| Correction | `service_context` returns no context for a live match without a starting point (4 lines). Both callers (`lab_persist.load` / `save`) already treat that as nothing to load or save. No refactor. | One rule: `@media (max-width: 480px) { table.fitted-cmp tbody th { white-space: normal; } }`. |
| Evidence | New regression tests (domestic and European) **failed before** the correction with the original `KeyError` and pass after. They also prove the Your View store is not touched at all, so saved views cannot be loaded, overwritten or deleted, and the tab's copy is unchanged; State A and B contexts and stamps are unchanged. The signed-in browser run: the State C match loads with its explanation, no Your View, and no database row for it; the earlier State B row is intact. | Measured in the running app, before / after: 390 px 18 → **0** px for both the European (7101) and domestic (9100) State B match; labels wrap to two lines on phones only. 481, 768 and 1280 px: 0 px, labels unchanged on one line. The overflow assertion is unchanged. |

**7 December preparation (offline, no requests):** `research/european_validation.py`:
- `seed_reference` copies the competition and season rows for leagues 2 and 3 from the recorded research store into a disposable football store, refusing anything that is not "UEFA Champions League" / "UEFA Europa League" for season 2026. Verified against `data/research_crossleague.sqlite` into a throwaway database: (2, "UEFA Champions League"), (3, "UEFA Europa League"), season 2026 each.
- `evaluate` and `report_markdown` measure one competition's matchday against the owner's thresholds with the production definitions unchanged: coverage, fresh Match Result consensus (display consensus, 24-hour rule, eligible independent groups), State B by `market_fit.live_fit` (good and approximate separately), State C reasons, fresh-market completeness, independent groups, bookmakers, observation age, excluded stages visible, Weekly Challenge pathway.
- The hard request cap is the existing `ApiFootballClient(request_budget=12)` guard, which refuses any attempt beyond the maximum (pages, retries and failures included) before sending; the quota-free `/status` checks use a separate client. No new cap code.

**Finding (provider risk):** the recorded season rows (16 Nov 2026) carry `coverage_odds = false` for both European competitions. Nothing in the application depends on the flag (only the coverage report reads it), and it is not conclusive (the PSL is also false yet has odds), but it signals that European odds may be unavailable on the current plan.

**Owner acceptance thresholds (proposed MVP criteria, per competition, matchday 6):** 100% of expected main-stage fixtures; at least 80% with usable, fresh Match Result probabilities; at least 50% State B; zero qualifying or unknown-stage fixtures shown; zero European fixtures in any Weekly Challenge pathway. Production definitions are never relaxed. The decision to enable either competition remains the owner's.

**Hosted refresh:** deferred to the Phase 6 or Phase 10 operational checkpoint and added to the §15.46 dependency list (item 6), including the active API-Football subscription requirement.

**Verification (29 Nov 2026, local, disposable databases):**
- New tests: `tests/test_phase8_cp2b2.py` 20, `tests/backend/test_backend_phase8_cp2b2.py` 2, `tests/backend/test_backend_phase8_cp2b2_browser.py` 3 (guest and signed in at 390 / 768 / 1280 px, plus "switched off"): all pass.
- Whole non-database suite (`tests/`, excluding `tests/backend`): **1,831 passed, 0 failed**. The earlier failure of `test_config_version_guard` (the new validation module called the pool builder without a configuration) is resolved: `evaluate` now takes the configuration explicitly; no test changed.
- PostgreSQL and browser suites (all `test_backend_phase8_*`, refresh, Your View and persistence): **213 passed, 1 skipped, 1 failed**. Skipped: `test_backend_phase8_cp3a5` signed-in journey (needs a real Supabase Auth server, as before). Failed: `test_backend_phase8_r4ab_browser::test_home_states_in_the_browser_at_three_widths`, the "open" state at 390 px expects a research-only match in the list count ("Matches 1–10 of 20" had none). **Pre-existing and unrelated:** it fails identically on `8e6e0bc` (before CP2B.2) at the same time; preliminary cause: calendar-dependent (the test's controlled research matches fall outside the Monday–Sunday research week late on Sunday); not changed, reported to the owner.
- Lint and formatting clean.

**Screenshots:** `docs/screenshots/phase8_cp2b2/` (Home, list, State B, State C at 390 / 768 / 1280 px, signed out and signed in, and the signed-in Your View at 1280 px), synthetic data in disposable databases, labelled as such.

**Early live validation: assessment for the owner (requested 29 Nov 2026; no request made, none authorised):**
- **Feasibility:** yes. Matchday 6 (Champions League 8–9 Dec, Europa League 10 Dec) is already inside the provider's stated 1–14-day pre-match odds window, with updates about every three hours. Nothing in the procedure depends on the date; it can run as soon as the pre-validation work is accepted and the requests are authorised, well before the 14 Dec subscription end. Earlier odds may have fewer bookmakers than nearer kickoff, so an early shortfall is not a provider failure: 7 Dec remains the fallback (a second exercise with its own budget and approval).
- **Requests:** the plan stands: `/status` before and after (quota-free, separate client); counted `/fixtures` for leagues 2 and 3; `/odds` for each, expected 1–2 pages each; **about 6 counted, hard maximum 12** (pages, retries and failures included; enforced by `request_budget=12`). If either competition returns no or very sparse odds, an optional `/leagues?id=2&season=2026` and `id=3` (2 counted, within the 12) would refresh the provider's current coverage flags and distinguish "not covered on this plan" from "not yet published". This is offered for the owner's decision, not assumed.
- **Real fixtures outside the active research week:** the Match Lab opens any cached upcoming match by its link, whatever the week, so States B and C are checked on the real data **at the real time**, with true freshness. Only the Home research list and its count are limited to the Monday–Sunday research week (P8-WEEK). For those, the disposable app can be started with the existing `ScreenerData(clock=...)` test mechanism pinned inside the matchday's week, to check rows, UCL / UEL labels and the count only. Freshness is then evaluated at that pinned time, so the captured prices correctly show as older than 24 hours. That evidence is about presence and labels, never about freshness or State B. No production rule, research-week rule or permanent date override changes.
- **Enabling in the disposable environment:** the acceptance switch is turned on only inside the throwaway launcher process (as the tests do), never in committed code; the real switch changes only after the owner's decision.
- **Coverage flags:** they gate nothing in the application or the procedure. If the provider genuinely has no European odds on the plan, `/odds` returns no results (1 page each, fewer requests), the report shows 0% coverage of usable prices, and the outcome is insufficient evidence for the owner, not an automatic rejection.
- **Outcomes:** both competitions meet every threshold and the real-data application check succeeds, so the owner may accept and close CP2B.2 early; one passes, so each is reported separately for the owner's decision; insufficient coverage, so 7 Dec stays the fallback.

**Limitations:**
- Synthetic and recorded data only; real European odds coverage is unknown until the live validation.
- Browsers verified in Chromium only.
- No full CI regression (owner decision); CP2B.2 joins the CP4 integrated regression.
- Hosted European refresh deferred (dependency 6).

**Status:** implemented and verified for independent review. **CP2B.2 stays open** pending the separately authorised live provider validation and formal owner acceptance. CP4, Phase 9 and all other restricted areas remain unauthorised.

### 15.63 CP2B.2 follow-up: R4-A/B calendar correction, browser-test wait, research-window confirmation (owner-authorised, 29 Nov 2026; CP2B.2 stays open)

**R4-A/B browser failure: root cause (confirmed, test-only):**
- `test_backend_phase8_r4ab_browser::test_home_states_in_the_browser_at_three_widths` builds its analysis store with `base = now − 20 h`, so its only research-only match (EPL_FIX, `base + 1 day`) kicks off at **now + 4 h**.
- The research list shows only matches before next Monday 00:00 SAST (P8-WEEK, `home.in_research_week`). From Sunday 20:00 SAST, now + 4 h is next week, so the "open" state had no research-only row and the count lacked "research only".
- The test therefore failed **every Sunday from 20:00:00 to 23:59:59 SAST, and only then** (checked with the production function at boundary instants), identically on `8e6e0bc` and `5deb28f`. CI run 187 ran Sunday 17:24–18:06 SAST, before the window. The production behaviour is correct.

**Correction (owner-approved, test-only):** the test's set-up adds one research match with the existing CP3A-5 helpers: `research_kickoff(now)` (halfway to the week's end, at least 2.5 minutes ahead; in the week's last 5 minutes it waits for Monday 00:00) and `add_research_fixture`. No new calendar helper, clock framework or production change. All assertions and journeys are unchanged. No exact count is asserted, and the added match (id 9300) is outside the round universe and distinct from EPL_FIX, so there is no duplicate row.

**CP2B.2 browser test (owner-approved):** the last-five-minutes skip committed in `5deb28f` is replaced by the same CP3A-5 wait-for-Monday handling. No skip remains.

**Focused verification (29 Nov 2026, disposable databases):**
- R4-A/B browser test **inside the failure window**: Sunday 20:31, 20:32 and 20:33 SAST, **3 of 3 passed** (it failed at 20:05–20:12 SAST before the correction).
- CP2B.2 browser tests (3), the CP3A-5 research-week tests (10, deterministic boundary scenarios including Sunday late, the last minutes and the Monday boundary) and the research-week calendar tests (3): **16 passed, 1 skipped**. Skipped: `test_backend_phase8_cp3a5::test_cp3a_integrated_journeys`, which needs a real Supabase Auth server.
- Lint and formatting clean. Both European `research_enabled` switches remain `False`.

**CP3A-5 reporting clarification:** the CP3A-5 signed-in journey (its file's only test) is **skipped locally** for want of a real Supabase Auth server and runs in CI, which starts one. It was not executed locally in §15.62 or here and stays part of the CP4 full CI regression. The CP3A-5 research-week tests run and pass locally.

**Fixed weekly research window (owner-confirmed, 29 Nov 2026):**
- Monday 00:00 to Monday 00:00 SAST; a fixed calendar week, not rolling. Started matches leave the list, the week shrinks, Sunday shows only what remains, Monday starts the next week, and next week's matches never appear early. Implemented in `app/challenge/home.py` (`research_week`, `in_research_week`), `app/challenge/pages.py` (`research_only`, `week_fixture_count`) and `app/app.py` (`research_dates`). Tested in `tests/test_phase8_r4ab.py` and `tests/test_match_universe.py`.
- **No minimum fixture count for research (owner-accepted):** in an international break, whatever few eligible matches exist stay available for research. The Weekly Challenge publication safeguards (pool size, bucket feasibility, freshness) are separate. No international-break detection and no research count threshold. The empty state stays "No upcoming matches this week yet".
- European matches follow the same window, subject to their switch and the main-stage list. They appear without weekly action once accepted, ingested and cached; ingestion awaits the hosted European refresh (dependency 6).
- Matches stay visible without prices (empty values with explanations). States A, B and C follow the approved rules. Displayed odds are computed when the page loads from the stored odds; refreshing the stored data is the hosted scheduler's job (inactive until Phase 6 / 10) or a manual development refresh.

**Proposed CP4 integrated scenarios (recorded; CP4 not authorised):** reusing the R5 simulated-week test (`tests/backend/test_backend_phase8_r5_week.py`) where practical:
1. one match moving from State C to State B as sufficient fresh prices arrive;
2. a European match crossing the Sunday → Monday research-week boundary with its switch enabled.

**Provider validation: review points, explained before any change (none made):**
1. **Coverage by identity:** `evaluate` currently counts stored matchday-6 fixtures against the constant 18, so an unexpected extra fixture could offset a missing one. The recorded store holds exactly 18 distinct matchday-6 identities per competition (Champions League 8–9 Dec, Europa League 10 Dec, all not started). Proposed: coverage = expected identities found ÷ 18, with missing and unexpected identities (and changed kick-offs) listed separately; an unexpected fixture never counts.
2. **Excluded-stage check:** `research_visible` is `False` for every European stage while a switch is off, so with both off the check passes trivially. Proposed: the validation enables the competition only inside the throwaway process before the stage check, and `evaluate` refuses to report the stage check unless that competition is enabled.
3. **`challenge_eligible`:** `DisplayedMarket.challenge_eligible` = a **fresh** display consensus (quotes in effect, observed by us within 24 h, provider update within 24 h, eligible non-exchange bookmakers, complete markets) **and** at least **3 independent bookmaker groups** (`ConsensusRules.min_bookmakers`; no competition override). It is the production consensus-reliability rule, and the same one the market-implied fit requires. It imposes no Weekly Challenge-specific requirement: no bucket, probability range, competition eligibility, publication or edition freshness rule. The name is historical. Proposed: keep it as the "usable, fresh Match Result" measure (consistent with State B) and also report the display-level count (fresh with at least 1 group) for information only.

**Status:** CP2B.2 stays open pending the separately authorised live validation and formal owner acceptance. CP4 and Phase 9 remain unauthorised.

### 15.64 Calendar corrections accepted; validation module refinements (owner, 29 Nov 2026; CP2B.2 stays open)

**Accepted (owner, after independent review of `4e45120`):** both test-only calendar corrections (R4-A/B research match through the CP3A-5 helpers; the CP2B.2 browser test's wait for Monday instead of a skip) and their documented limitations (§15.63).

**Validation module refinements (owner-approved; `research/european_validation.py`; no production change):**
- **A. Coverage by identity.**
  - `expected_fixtures(source, competition)` reads the expected matchday-6 identities and recorded kick-offs from the recorded research store and refuses anything but exactly 18 distinct identities. Another matchday's fixture is never counted.
  - `evaluate(..., expected, config=...)` reports coverage as expected identities found ÷ 18, and lists missing expected fixtures, unexpected fixtures (stored on the matchday, not expected) and found fixtures with a changed kick-off separately.
  - A changed kick-off keeps a valid identity (found, not missing).
  - An unexpected fixture never counts: coverage, reliable fresh Match Result and State B are all measured over expected identities only.
- **B. Excluded-stage check.**
  - It runs only when the competition is enabled in the running process: the disposable validation process enables it; committed code never does.
  - Otherwise the report shows "not run (competition not enabled)" and the threshold is not met, so it can never pass merely because the competition is off.
  - Both committed `research_enabled` switches remain `False`.
- **C. Market-data quality.**
  - `challenge_eligible` (unchanged, not renamed) stays the measure of reliable fresh Match Result consensus: fresh and at least 3 independent groups.
  - The display-level fresh consensus (at least 1 group) is reported for information only.
- **Thresholds unchanged:**
  - 100% expected fixture coverage;
  - at least 80% reliable fresh Match Result consensus;
  - at least 50% State B;
  - zero excluded-stage fixtures visible;
  - zero European fixtures in any Weekly Challenge pathway.

**Focused verification (29 Nov 2026):** `tests/test_phase8_cp2b2.py`, **24 passed**, including:
- all five stored matchday fixtures expected: reliable fresh 2 of 5, display-level 3 of 5 (the two-group fixture is display-only), State B 1 of 5;
- **an unexpected fixture no longer compensates:** four stored plus one missing expected fixture, with a stored unexpected fixture that is fresh with three groups. This previously counted 5 of 5; it now gives coverage 4 of 5, the gap and the stranger listed, and the stranger adds to neither the reliable nor the display-level count nor State B;
- a changed kick-off is found and listed, not missing;
- the excluded-stage check with the competition off is not run and fails the threshold; enabled in-process, both stored excluded-stage fixtures (third qualifying round, an unknown name) are examined and none is visible; a deliberately broken gate is caught;
- the recorded-store reader refuses 17 identities, ignores another matchday and accepts exactly 18.

With `tests/test_config_version_guard.py`: **39 passed, 0 failed, 0 skipped**. Lint and formatting clean.

**Unchanged for the live validation (not authorised):** about 6 counted requests, hard maximum 12, no `/leagues` requests, 7 Dec fallback.

### 15.65 Late Sunday domestic fixtures: read-only investigation (owner request, 29 Nov 2026)

**Question:** are late Sunday matches (for example La Liga at 22:00 SAST) excluded by kick-off time, and do they settle correctly? **Finding: the architecture already accommodates them. No change is required.**

- **Latest eligible Sunday kick-off (rolling entry, schedule v4, `rolling.ROLLING_WINDOW_RULE`):**
  - The window is Friday 00:00 to Monday 00:00 SAST, end exclusive, and the pool builder applies `start <= kickoff < end`.
  - Any kick-off up to Sunday 23:59:59 SAST is inside it, so 22:00 and 22:05 are eligible, subject to the usual price rules.
  - Tested: `tests/test_phase8_r1_rolling.py::test_friday_to_sunday_membership_excludes_monday_fixtures` asserts Sunday 23:59 SAST is included and Monday 00:00 excluded.
  - The historical schedule (rows v1–v3, `settle/v1`, window Friday 00:00 to Tuesday 00:00 UTC) also includes it.
- **No Sunday 20:00 restriction exists** anywhere in production code or configuration. The only 20:00 effect was the R4-A/B browser test's data set-up (§15.63), now corrected.
- **Research:** a Sunday 22:00 match is in that week's research list until kick-off (research week to Monday 00:00 SAST).
- **Selection:** unchanged. It must be submitted by the fixed entry close, Sunday 14:00 SAST, and each fixture's own cutoff (kick-off − 15 min) is later. The deadline and the cutoff are untouched.
- **Round association:** by fixture identity in the published universe, never by finishing time. A match finishing after Monday 00:00 stays in its round.
- **Settlement timing:**
  - The settlement cutoff is fixed at publication as the later of the latest kick-off and the entry close, plus 24 hours (`rolling.settle_cutoff`). A Sunday 22:00 match moves it to **Monday 22:00 SAST** automatically.
  - Tested: `test_settlement_cutoff_is_the_later_of_latest_kickoff_and_close_plus_24_hours`, `test_backend_phase8_r1::test_rolling_cutoff_when_the_last_kickoff_is_after_the_close`.
  - Finalisation is no earlier than max(cutoff, last material change) + the 24-hour correction window (S-02, `settlement.earliest_finalisation`), so Tuesday 22:00 SAST at the earliest in that case.
- **Delayed, suspended and unresolved matches:** they stay `pending` until the cutoff; the existing void rules (status at the cutoff decides) apply only after it (`challenge/settle.py`). Nothing is forced at Monday 00:00 or 02:00.
- **Result collection:**
  - While a round is locked or settling, the reconciler imports results every `results_refresh` (60 minutes) with no time-of-day restriction, settles on new evidence, and makes a full re-check before finalisation (`backend/jobs/reconciler.py`).
  - A match ending around Sunday 23:55 SAST is picked up within about an hour of the provider's final status.
  - It requires the hosted scheduler with provider calls enabled, an existing operational dependency (§15.46).
- **Leaderboards and championship:** updated from official results at finalisation, so a late match only delays finalisation by hours within the existing rules.

**Recommendation:**
- Keep the Monday-to-Monday research week, the Sunday 14:00 close and the fixture cutoff unchanged.
- No 22:05 extension is needed (no 20:00 limit exists).
- A Monday 02:00 buffer is not needed (the cutoff is already 24 hours after the latest kick-off) and must not become a deadline.
- For CP4 (not authorised), consider one deterministic check with an explicit Sunday 22:05 SAST kick-off: inside the window, in the pool, settlement cutoff Monday 22:05. This extends `tests/test_phase8_r1_rolling.py` or the R5 simulated week.

### 15.66 CP2B.2 early live provider validation (owner-authorised, 29 Nov 2026; CP2B.2 stays open)

**Recorded first:**
- **Owner acceptance (29 Nov 2026):** the three validation-module refinements and their verification (§15.64), and the late-Sunday findings (§15.65), with no production change to the research window, eligibility window, deadline, fixture cutoffs, settlement cutoffs, result collection, finalisation, correction windows, leaderboards or championship progression.
- **No Monday 02:00 buffer.** The Sunday 22:05 deterministic check stays a CP4 candidate.

**Pre-request checks (all passed):**
- The recorded store holds exactly 18 distinct matchday-6 identities per competition: Champions League kick-offs 8–9 Dec, Europa League 10 Dec.
- Disposable, isolated store: a copy of the git-ignored development football store in the session scratchpad, with the European competition and season rows copied from the recorded store and verified ("UEFA Champions League", "UEFA Europa League", season 2026).
- No PostgreSQL or protected database involved.
- Both committed `research_enabled` switches `False`.
- Counted client `ApiFootballClient(request_budget=12)`; the two quota-free `/status` checks used a separate client.
- Quota: Pro plan, active until 14 Dec 2026, 7,500 a day, 4 used before the run.

**Requests (29 Nov 2026, 18:51:17–18:51:20 UTC):**
- `/status` before.
- `/fixtures` league 2 (234 results) and league 3 (224).
- `/odds` league 2 pages 1–2 (10 + 8 items) and league 3 pages 1–2 (10 + 8).
- `/status` after.
- **Counted: 6** (hard maximum 12; no retries, failures or extra pages); quota-free: 2. No `/leagues` or other requests.
- The provider's own counter read 4 before and after; it lags the requests by minutes, and the client's own count (6) is authoritative.
- Raw responses and the disposable store stay outside the repository (session scratchpad) and are not committed.

**Provenance:**
- Fixtures and odds were written with the production ingestion functions (`apply_season_fixtures`, `reconcile_pages`) into the disposable store.
- The research cache was refreshed there.
- `research/european_validation.evaluate` ran at 18:52 UTC with both competitions enabled **only inside that process** for the excluded-stage check.

**Results, matchday 6 (production definitions, thresholds unchanged):**

| Measure | Champions League | Europa League |
|---|---|---|
| Expected identities (recorded) | 18 | 18 |
| Expected identities found (needs 100%) | 18/18 (100%) | 18/18 (100%) |
| Missing / unexpected / changed kick-off | none / none / none | none / none / none |
| Reliable fresh Match Result, ≥ 3 groups (needs 80%) | **0/18 (0%)** | **0/18 (0%)** |
| Display-level fresh Match Result, ≥ 1 group (information) | 0/18 (0%) | 0/18 (0%) |
| State B, good / approximate (needs 50%) | **0/18 (0%)**: 0 / 0 | **0/18 (0%)**: 0 / 0 |
| State C reasons | no_odds 18 | no_odds 18 |
| Fresh markets per fixture (of 3) | 0 for all 18 | 0 for all 18 |
| Independent groups, bookmakers, observation age | none (no prices) | none (no prices) |
| Excluded stages visible (competition enabled in-process) | 0 of 90 examined | 0 of 80 examined |
| In a Weekly Challenge pool | 0 | 0 |
| **Meets all thresholds** | **no** | **no** |

**Why the market measures are zero:**
- **Matchday-6 odds are not yet published.** The provider's `/odds` for both competitions returned only the last pre-match odds of the **already played matchday 5** (Champions League 24–25 Nov, 18 fixtures; Europa League 26 Nov, 18 fixtures; provider update times 24–26 Nov, up to about two hours before kick-off).
- `reconcile_pages` correctly skipped them as kicked off. None of the 36 matchday-6 identities had odds, about 9 days (Champions League) and 11 days (Europa League) before kick-off.
- This is the "not yet available this far ahead" case, **not** a provider coverage failure.

**Supporting evidence of provider coverage (offline, captured matchday-5 data; informative only, not acceptance evidence):**
- On that last pre-match snapshot, every one of the 18 fixtures in each competition had at least 3 independent bookmaker groups for Match Result, BTTS and Over/Under 2.5.
- Match Result median: 10 groups. BTTS and Over/Under 2.5 median: 7. Eligible bookmakers: 8–10 per fixture.
- This answers the earlier coverage-flag concern (§15.62): European odds are covered on the current plan.

**Real-data application check (disposable app, guest; both competitions enabled in that process only):**
- **Match Lab at the real time** (real captured data, existing freshness rules), Feyenoord v Viking (UCL, fixture 1635744) and 1899 Hoffenheim v Anderlecht (UEL, fixture 1636214) at 390 and 1280 px:
  - labelled UCL / UEL;
  - "Diski 9 model probabilities are not available for European competitions.";
  - State C "Market-implied estimate unavailable: No bookmaker prices are available for this match.";
  - no Your View, no edge or EV, research-only wording;
  - no horizontal overflow, no page errors.
- **Not demonstrable with this data:** State B, good or approximate fit labels, and Your View from a reliable starting point; no matchday-6 prices exist yet. The synthetic evidence of §15.62 stands for those.
- **Home with the existing pinned-clock mechanism** (`ScreenerData(clock=...)`, Tue 8 Dec 10:00 SAST, inside matchday 6's research week; *simulated, membership and labels only; the captured prices are not fresh at that time and none exist for matchday 6*):
  - Learn & Research "113 matches to analyse this week": 18 UCL + 18 UEL + 77 domestic rows;
  - the research table, "Showing 1–10 of 113 fixtures", with the UCL rows first by kick-off ("No model", "No odds").
  - The first capture was empty because the table had not finished loading (about 7 seconds on this larger real store); after waiting for it, the rows rendered with no callback error. A harness timing issue, not a defect (cause: the harness disabled the five-minute reuse; see §15.67).

**Screenshots:** `docs/screenshots/phase8_cp2b2_live/` (8, each labelled "REAL PROVIDER DATA" or "SIMULATED CLOCK"):
- Match Lab for both fixtures at 390 / 1280 px;
- Home and the research list with the pinned clock at 390 / 1280 px.

**Outcome:**
- **Neither competition meets the market thresholds yet.** Coverage, excluded-stage and Weekly Challenge checks pass for both.
- The shortfall is the observed absence of matchday-6 odds about 9–11 days before kick-off, not a demonstrated provider limitation. Matchday 5 shows full depth for both competitions.
- No defect found.
- **Recommendation:** keep both switches off. Run the 7 Dec fallback (Monday, 1–3 days before kick-off), subject to separate approval and its own request budget (about 6 counted, hard maximum 12, from a fresh copy of the disposable store), then report each competition separately.
- The validation is not repeated automatically.

**Unchanged dependencies:**
- the hosted European refresh, which requires an active API-Football subscription (current plan ends 14 Dec 2026) (§15.46 item 6);
- the CP3A-5 signed-in journey in CP4's full CI;
- Chromium only.

### 15.67 CP4 revised sequencing approved; CP4A integration work (owner, 29 Nov 2026; CP2B.2 stays open)

**Owner decisions (29 Nov 2026):**
- **Early validation findings accepted.** Both European switches stay off; CP2B.2 stays open until the 7 Dec validation; all acceptance thresholds are retained.
- **Revised CP4 sequencing approved**, so that work need not wait a week for matchday-6 odds:
  - **CP4A** (now, before 7 Dec): independent integration work on synthetic data, tests, evidence and documentation only. STOP for review.
  - **Intermediate full CI after CP4A**, separately authorised, not started automatically. Purpose: catch regressions from the icons, CP2B.2 and CP4A early, including the CP3A-5 signed-in journey (real Supabase Auth) and the earlier calendar-related CI findings.
  - **CP4B** (from 7 Dec): the European live validation, subject to separate approval, with unchanged thresholds and a hard maximum of 12 counted requests; real-data State B evidence if prices exist; the owner's per-competition decision. Any enablement, production correction or associated test amendment needs separate approval.
  - **CP4C:** the final integrated full CI after CP4B, then the closure report and Phase 8 acceptance.
- **No separate `tools/e2e_p7` journey.** The R5 simulated week (`tests/backend/test_backend_phase8_r5_week.py`) is the integrated journey; extra scenarios only if the evidence map shows a genuine gap.
- **Loading time is an observation, not a defect.** No performance infrastructure and no optimisation without approval; the hosted checks stay F3 obligations (§9.4).
- Both `research_enabled` switches stay `False` throughout CP4A.

**Estimates (accepted plan):**

| Part | Hours |
|---|---|
| CP4A | 7–10 |
| CP4B | 2–3, plus 2–4 if fixes are needed |
| CP4C | 3–5 |
| CP4 overall | 12–18 (up to 22 with fixes) |

**CP4A scenarios** (`tests/test_phase8_cp4a.py`, 8 tests, plus 1 PostgreSQL test below; synthetic data; switches turned on inside the test process only; no production change):
1. **Research week across Sunday → Monday** (`test_research_week_across_the_sunday_to_monday_boundary`, run with the switches off and enabled in the test).
   - It checks three surfaces: the research list (every page, as the page requests it), Home's research rows and the weekly count.
   - The data service is the production one, with its five-minute reuse; the snapshot is loaded on Sunday afternoon and kept.
   - Verified:
     - outgoing-week matches are visible before kick-off;
     - each leaves **at its kick-off**, not at midnight, even from the snapshot loaded before it (a Sunday 19:00 European match and a 21:00 domestic one);
     - incoming-week matches never appear in the outgoing week, including one at exactly Monday 00:00 (it kicks off then and is never upcoming);
     - at **Monday 00:00 SAST** the list, rows, count and week label reset to the incoming week, with or without a reload;
     - an excluded European stage never appears;
     - with the switches off, no European match appears at any point.
   - `test_european_week_boundary_matches_the_calendar_rule` checks the list against `in_research_week` at seven instants.
2. **No minimum and the empty state** (`test_a_thin_or_empty_week_has_no_minimum_and_keeps_its_empty_state`):
   - a single remaining unpriced match is listed alone ("1 match to analyse this week");
   - with none left, Home reads "No upcoming matches this week yet" and the list shows its empty state;
   - a later week with a match lists it.
3. **State C → B** for a domestic match without a Goal Model and a European match:
   - State C before prices: the production reason, no Your View, no saved-view context.
   - Fresh prices then arrive (three independent groups, complete markets). Within the five-minute reuse the page still shows State C; once it lapses, State B appears: market-implied, good or approximate, no edge or EV, Your View available, a `LiveContext` stamp.
   - State C never fits; the first State B view fits once.
   - The European match still has no independent model and never enters a pool once priced.
4. **Sunday 22:05 SAST kick-off** (Sunday 6 Dec 2026, ISO week 49):
   - Inside the Friday–Monday window.
   - Fixture cutoff 21:50, after the 14:00 close.
   - Settlement cutoff through the publication rule (`rounds.settle_cutoff`): **Monday 22:05**.
   - Earliest finalisation through `settlement.earliest_finalisation`: **Tuesday 22:05** when settled at or before the cutoff; later after a later correction.
   - A priced 22:05 match is in the live pool; a Monday 00:00 match is not.
   - No Monday 02:00 buffer exists.
   - The PostgreSQL lifecycle for matches after the close (settlement, correction window, finalisation) remains the R5 simulated week.

A mutation check (the kick-off rule disabled in a throwaway plugin) made all four week tests fail, as intended.

**Coverage review (existing tests reused; added only where a gap existed):**

| Area | Existing coverage | Added in CP4A |
|---|---|---|
| Research window, started matches removed | `test_phase8_r4ab.py` (unit), `backend/test_backend_phase8_cp3a5_research.py` (late Sunday and boundary) | The integrated boundary across all three surfaces, European included (gap: never checked end to end) |
| International break (no minimum) | None explicit | One-match week |
| Empty state | Only the non-empty Home line was tested | Home's empty line and the list's empty state |
| Missing prices | `test_match_universe.py::test_all_upcoming_includes_fixtures_without_odds`; CP2B.2 State C | Unpriced matches in the boundary and thin-week tests |
| Excluded stages | `test_phase8_cp2b2.py` (allowlist, cache, gate, validation safeguard) | Excluded stage at the week boundary |
| State C → B | Static States B and C (CP2B.1, CP2B.2) | The transition for one match through the reused snapshot |
| Late Sunday | R1 rules, R5 week; §15.65 findings | Literal 22:05 dates, publication rule, pool membership |

**Research table loading time (observation; no change):**
- Environment:
  - this cloud container, 4 vCPU;
  - SQLite, a fresh disposable copy of the development football store (8,888 fixtures, 5,586 odds quotes);
  - the Werkzeug threaded server;
  - headless Chromium at 1280 px, guest;
  - 29 Nov 2026, about 19:20 UTC.
- Server side (no browser), three cold loads each:
  - snapshot cold load 0.23–0.36 s;
  - research list from the loaded snapshot: median 1.5 ms (3 rows, real clock), 3.2 ms (77, pinned, switches off), 4.3 ms (113, pinned, both enabled in the process).
- Browser, from navigation to the list's page label, four visits each:

| Configuration | First visit | Later visits | Callbacks | Slowest callback |
|---|---|---|---|---|
| Production reuse (300 s), real clock, 3 matches | 0.87 s | 0.57–0.58 s | 19–21 | 209 ms first, ≤ 21 ms later |
| Production reuse, pinned clock, 77 matches | 0.79 s | 0.59–0.61 s | 16–19 | 206 ms first, ≤ 19 ms later |
| Production reuse, pinned clock, 113 matches | 0.86 s | 0.58–0.60 s | 17–19 | 184 ms first, ≤ 17 ms later |
| **No reuse (0 s)**, pinned clock, 113 matches | 9.2 s | 7.6–9.4 s | 20–21 | 6.5–8.3 s |

- **Explanation of the earlier ~7 s (§15.66):** the CP2B.2 real-data harness built the data service with `ttl_seconds=0`. Each of about 20 page callbacks then reloaded the whole snapshot concurrently on SQLite. The production factory uses 300 s (`build_app`), where a first visit takes under 1 s.
- This is local evidence only. Hosted page timings (PostgreSQL, the KVM host, workers) remain F3 CP3/CP6 obligations (§9.4). No optimisation is proposed.

**Evidence map:** [`phase8_acceptance_evidence.md`](phase8_acceptance_evidence.md). Every §9.5 criterion is mapped to its tests or evidence, with criteria replaced by later decisions marked.

| Status | Items |
|---|---|
| Open | the CP2B.2 live gate and real-data State B; the CP3A-5 signed-in journey (CI only); full CI (the last full run, 187, predates the icons, CP2B.2 and CP4A) |
| Gap | "Rewards" wording (below) |

No additional end-to-end scenario is needed: the R5 week and CP4A cover the integrated paths.

**Findings, and owner decisions on them (29 Nov 2026):**
1. **"Rewards" wording: applied (approved).**
   - The approved plan (§9.2 CP3A; §9.5 criterion 5) renames "Achievements" to "Rewards" in user-facing text only, and it had not been done.
   - Now applied to user-facing strings only:
     - the My Challenge segment label "Rewards";
     - "Bucket rewards" and "Market rewards";
     - "Rewards unavailable" and "Your rewards are temporarily unavailable…";
     - "Sign in to see your rewards.";
     - "Rewards need the competition database.";
     - "Rewards are private…";
     - the demonstration note "…championships or rewards."
   - Unchanged: internal names, classes, functions, the segment value `achievements`, CSS classes, database tables, identifiers and achievement logic, and the backend's internal error text (never shown; the interface shows its own message).
   - `tests/test_achievements_ui.py` expectations are updated, with a guard that the rendered views show no "achievement" wording and that the segment labels are Current / History / Rewards.
2. **Research list empty state: corrected (approved).**
   - The empty-state text referred to a date-range control that no longer exists.
   - A genuinely empty research week (no upcoming fixture at all in the week, whatever the filters) now says "No upcoming fixtures are available for research this week. Please check back later." (`app.EMPTY_WEEK`).
   - When filters remove every fixture, the separate filtered message remains, without the date-range advice: "No fixtures match these filters. Try a lower Minimum Market Probability."
   - "Select at least one league to see fixtures." is unchanged.
   - No change to eligibility, filtering or the calendar: the check reuses the list's own data with no league or minimum filter.
   - Tests: `test_app.py::test_league_and_date_filters` (both messages) and the CP4A thin-week test.
3. **R5 calendar-dependent test: corrected (approved, test only).**
   - `tests/backend/test_backend_phase8_r5.py::test_universe_membership_is_frozen_and_eligibility_is_not` placed its research-only match at the second fixture's kick-off + 5 min (about now + 3 h 05 min). That is next week every Sunday from about 20:55 SAST, so the list correctly omitted it and the test failed.
   - The kick-off now comes from the existing CP3A-5 `research_kickoff` helper, waiting for Monday in the week's last minutes, as in the R4-A/B correction (§15.63).
   - No new helper, no assertion change, no skip, no production change.
   - Verified inside the affected window: 5/5 passed at 21:45 SAST on Sunday 29 Nov. The helper's own fixed-time scenarios (late Sunday, the guard edge, the last minutes, the Monday boundary) are `tests/backend/test_backend_phase8_cp3a5_research.py`.
4. **Intermittent browser timeout: no change (owner).**
   - `tests/test_phase8_cp3a1.py::test_browser_navigation_at_three_widths` failed once in the first full local root run: a 30 s wait for the demonstration pick counter to read "1/9" timed out (the step the CI run 178 correction addressed).
   - It passed when rerun alone (48 s); see also the regression rerun below.
   - Kept as a specific observation for the intermediate full CI run. If it recurs, the cause is investigated and reported before any correction: no timeout increase, weakened assertion or repeated CI reruns.
5. **Loading time: accepted as satisfactory (owner).** The earlier ~7 s came from disabling the existing data reuse in the harness. No optimisation or new infrastructure; hosted acceptance stays within F3.

**Late Sunday through the real services** (added in response to the owner's verification question; `tests/backend/test_backend_phase8_cp4a.py`, 1 test, real PostgreSQL, compressed time as in the R5 week):
- A rolling round is published with every match after the close and the last kicking off 8 h 05 min after it (the Sunday 14:00 → 22:05 gap).
- Publication stores the settlement cutoff as latest kick-off + 24 h ("Monday 22:05").
- An entry holding the late match is locked at the close.
- With every other result recorded, settlement three hours after the late kick-off leaves the late legs **pending** (not void, not complete).
- The late result, received two hours after kick-off ("Monday 00:05"), settles at the cutoff, and every verdict follows the score.
- Finalisation is refused one second before the earliest finalisation (cutoff + correction window) and allowed at it.
- The literal Sunday 6 Dec dates, the window and pool membership remain in `tests/test_phase8_cp4a.py`.

**What the CP4A scenarios exercise:**
- **State C → B** uses the production pathways after a price refresh:
  - the odds writer (`odds.collect.reconcile_pages`, the apply step of the production odds refresh);
  - the production data service (`ScreenerData`, with its real five-minute reuse, reloading from the stored odds);
  - the production state resolution and rendering (`lab_context.resolve` → `lab.starting_point` / `market_fit` → `lab.render_detail`, `lab_context.service_context` for Your View).
  - The provider fetch and the hosted scheduler are not exercised (no provider request; the scheduler is inactive until Phase 6 / 10).
- **Late Sunday:** actual pool eligibility (`build_live_snapshot` on a priced 22:05 match, Monday 00:00 excluded) and actual settlement behaviour through the services (above), as well as the cutoff calculation.

**Focused local regression** (disposable PostgreSQL on port 55432, 4 vCPU; no CI):

| Run | Time (UTC, 29 Nov 2026) | Scope | Result |
|---|---|---|---|
| First | 19:19–19:42 | Phase 8 PostgreSQL tests | 151 passed, 1 failed (the R5 calendar-dependent test, finding 3), 1 skipped |
| First | 19:19–19:42 | Full root suite | 1,842 passed, 1 failed (the CP3A-1 browser timeout, finding 4) |
| Isolated rerun | 19:43 | `test_phase8_cp3a1.py::test_browser_navigation_at_three_widths` | passed (48 s) |
| Isolated rerun | 19:43 | The R5 test, before correction | failed again (deterministic in the window) |
| After the corrections | 19:45 | `test_backend_phase8_r5.py` (21:45 SAST) | 5 passed |
| Rerun after the corrections | 19:50–19:59 (21:50–21:59 SAST, inside the late-Sunday window) | Phase 8 PostgreSQL tests plus `test_backend_achievements.py` | **162 passed, 0 failed, 1 skipped** |
| Rerun after the corrections | 19:59–20:12 | Full root suite | **1,843 passed, 0 failed** (including the CP3A-1 browser test, the 8 CP4A tests, `test_app.py` and `test_achievements_ui.py`) |

- The skipped test is the CP3A-5 signed-in journey (`tests/backend/test_backend_phase8_cp3a5.py::test_cp3a_integrated_journeys`). It needs a real Supabase Auth server and was not executed locally; it runs in CI.
- The first full run was **not** entirely green: one calendar-dependent failure (corrected) and one intermittent browser timeout (not reproduced, unchanged, watched in the intermediate CI).
- No full CI run has taken place.

**Unchanged:**
- both switches `False`;
- no provider request, full CI, protected database, enablement, CP4B or CP4C execution, hosting change, merge, tag or release;
- all acceptance obligations, operational dependencies (hosted European refresh and API-Football subscription to 14 Dec, hosted hourly results collection, IPv6 verification before invited Beta, Hostinger refund decision by 17 Dec), future enhancements and known limitations as recorded.

### 15.68 CP4A formally accepted; intermediate full CI authorised (owner, 29 Nov 2026)

**Accepted (owner, after independent review of `11f3369e668fb09272269358d96ffe8393910aa0`):** the CP4A implementation and local verification findings (§15.67). This covers:
- the 9 CP4A tests: 8 root test items in `tests/test_phase8_cp4a.py` (7 functions, one run with the switches off and enabled in the test) and 1 PostgreSQL test in `tests/backend/test_backend_phase8_cp4a.py`;
- the approved corrections: "Rewards" interface wording, the empty research-week message, and the R5 calendar-dependent test (test only);
- the loading-time observation;
- the evidence map (`phase8_acceptance_evidence.md`).

**Gates that remain separate (not covered by this acceptance):**
1. **Intermediate full CI** (authorised now): the first full run including the icons, CP2B.2 and CP4A, with the CP3A-5 signed-in journey (real Supabase Auth) and the CP3A-1 browser test (intermittent timeout observed locally) as specific observations. The result is recorded separately.
2. **CP2B.2 live European gate:** the 7 Dec validation (CP4B), separately approved; both switches stay `False`.
3. **CP4C:** the final integrated CI, the closure report and **final Phase 8 acceptance**.

**Expected intermediate CI count: 2,861** (collected locally at `11f3369`, all files):

| Source | Tests |
|---|---|
| Run 187 (`c208990`) | 2,820 |
| Page and navigation icons (`tests/test_page_icons.py`) | +3 |
| CP2B.2: `tests/test_phase8_cp2b2.py` | +24 |
| CP2B.2: `tests/backend/test_backend_phase8_cp2b2.py` | +2 |
| CP2B.2: `tests/backend/test_backend_phase8_cp2b2_browser.py` | +3 |
| CP4A: `tests/test_phase8_cp4a.py` (8 root items) | +8 |
| CP4A: `tests/backend/test_backend_phase8_cp4a.py` | +1 |
| **Total** | **2,861** |

The other test files changed since run 187 (`test_app.py`, `test_achievements_ui.py`, `test_playtest_refinement.py`, `test_backend_phase8_r5.py`, `test_backend_phase8_r4ab_browser.py`) keep their test counts.

**Unchanged:** no provider request, CP4B, CP4C, Phase 9, protected database, hosting change, merge, tag or release.

### 15.69 Intermediate CI run 188 failed (calendar-dependent test set-up); approved test-only corrections (owner, 30 Nov 2026)

**CI run 188 (retained as failed evidence):**
- Run ID `46319005218`, `workflow_dispatch`, unchanged workflow.
- Tested commit `c8fa31791664832541a79d6917d3bbaf904b44f8` (documentation only on top of the accepted CP4A code `11f3369`).
- Test step 22:40:47–23:25:27 UTC on 29 Nov, i.e. **00:40–01:25 SAST on Monday 30 Nov**; pytest reported 2,677.82 s (44 min 38 s).
- Expected and collected: **2,861**.
- Result: **2,850 passed, 10 failed, 1 skipped.**
- Other steps passed: lint, formatting, migration from an empty database, the real Supabase Auth server and the Playwright / Chromium set-up.
- No pytest warnings section. GitHub reported its Node.js 20 deprecation notice for the checkout, setup-node and setup-uv actions; the browser scripts printed Node deprecation notices.
- **The skip** (`tests/test_cp2b1_fit_v11.py::test_cp1_reconciliation_under_both_kernel_families[SkylakeX-AVX512F]`) is the existing hardware condition since R3: the runner's CPU had no AVX-512F. The `[Haswell-AVX2]` variant passed. Run 187's runner had AVX-512, hence 0 skips there.
- **The 10 failures:**

| Test | Symptom | Cause |
|---|---|---|
| `test_backend_phase8_cp3a2.py::test_card_status_from_a_real_round` | Home state `none` instead of `open` | A (reproduced locally) |
| `test_backend_phase8_r4ab.py::test_rolling_round_open_then_stale_then_recovered` | `none` instead of `open` | A (attributed: same mechanism; not run before the correction) |
| `test_backend_phase8_r4ab.py::test_rolling_round_with_too_few_eligible_selections` | `none` instead of `insufficient` | A (attributed: same mechanism; not run before the correction) |
| `test_backend_phase8_r4ab.py::test_historical_round_never_uses_edition_availability` | `none` instead of `open` | A (reproduced locally) |
| `test_backend_phase8_r4c.py::test_home_and_builder_read_one_edition` | `none` instead of `open` | A (reproduced locally) |
| `test_backend_phase8_r4ab_browser.py::test_home_states_in_the_browser_at_three_widths` | "Upcoming" instead of "Open" | A (attributed: same mechanism; not run before the correction) |
| `test_backend_phase8_r4c_browser.py::test_rolling_participant_journey_at_three_widths` | builder never visible | A (reproduced locally) |
| `test_backend_phase8_cp3a5.py::test_cp3a_integrated_journeys` (signed-in journey) | timed out scrolling to `#ch-root .ch-page` (the builder, shown only with an open round) | A, **inferred** (needs real Supabase Auth; not runnable locally) |
| `test_backend_phase8_cp2b2_browser.py::test_european_research_rows_and_match_lab[guest]` | no UCL row on the research list's first page | B (reproduced locally) |
| `…[signed_in]` | same | B (reproduced locally) |

**Evidence classification (clarified at owner acceptance, §15.70):** of the 10 failures:
- **6 were reproduced directly** before the correction: 4 for cause A (CP3A-2 card status, R4-A/B historical round, R4-C Home and builder, R4-C browser journey) and both cause-B European browser tests.
- **3 are attributed to cause A** by the same mechanism (the two other R4-A/B service tests and the R4-A/B browser test). They were not run before the correction.
- **1 is inferred** (the CP3A-5 signed-in journey; it needs real Supabase Auth).
- All 9 runnable tests pass after the correction (local, Monday).

**Root causes (test set-up only; production behaviour correct):**
- **A: Monday research-week rollover.**
  - Home treats a round as this week's only if its window starts at or after Monday 00:00 SAST of the current research week (P8-WEEK; `home.challenge_status`).
  - The shared helpers (`svc_helpers.publish_dev`, `rolling_helpers.publish_rolling`) used `dev_snapshot`'s window, which starts **a day before the first kick-off**. On a Monday that is the previous research week, so Home correctly found no current round.
  - Failure window: Monday 00:00 SAST until about 21:00–23:00 SAST, depending on each test's offset. Runs 184 and 187 ran on Sunday, so this was the first full Monday run since P8-WEEK.
- **B: European browser timing and pagination.**
  - The CP2B.2 browser test placed its European matches with `research_kickoff`: halfway to the week's end, a few hours away on a Sunday but Thursday on a Monday.
  - The shared store's 16 domestic matches (from now + 1 day) then filled the first page (earliest first, 10 per page), and the test reads page 1 only.

**Approved corrections (owner, 30 Nov 2026; test only):**
- **A:** `svc_helpers.this_week(window, now)` starts a synthetic window no earlier than `home.research_week(now)[0]`, reusing the production calendar function. It is used by `publish_dev` and, after `round_window`, by `publish_rolling`.
  - Every fixture still kicks off after "now" and inside the window, and the rolling close resolved by the production rule is unchanged.
  - The earlier Sunday-close corrections (`round_window`, `weekend_close`, §15.58) are untouched; `round_window` itself is unchanged, so its "no-op for relative closes" check still holds.
- **B:** `european_kickoffs(now)` in the CP2B.2 browser test:
  - keeps `research_kickoff` (including its wait in the week's last minutes);
  - caps the Champions League kick-off at 12 hours ahead, so it sorts before the store's first match and is on page 1 through normal production sorting;
  - places the Europa League match up to 30 minutes later but never past the week's end. The previous fixed +30 min could cross Monday 00:00 between about Sunday 23:00 and 23:55 SAST. This is the same approved requirement (European matches inside the current week).
- No production code, pagination, sorting, eligibility, visibility or assertion change; no skips. Both switches stay `False`.

**Consumers checked:**
- `publish_dev` is used by 26 test modules and `publish_rolling` / `round_window` by 15; all run in the local backend suite below.
- No test intentionally depends on a previous-week synthetic window. Tests that need specific windows build them explicitly:
  - `weekly_window` in R4-C refinements and branding;
  - fixed dates in the R5 week and calendar tests;
  - `settle_helpers` (now − 1 day) for settlement only, never Home state.
- Publication constraints hold: every fixture inside `[start, end)` and after now; the rolling close inside `(start, end]` and resolved by the production rule. Locking, settlement and finalisation in the R5 week and CP4A PostgreSQL tests pass.

**Calendar reliability audit (targeted; existing utilities reused):**
- **New deterministic checks in `tests/backend/test_backend_phase8_cp3b3_calendar.py`** (no database; the existing sweep of every 10 minutes across three weeks spanning a month, a year and an ISO week-53 boundary, plus the named instants including Sunday 13:59:59 / 14:00 / 23:59:59 and Monday 00:00 / 00:00:01):
  1. `test_synthetic_windows_start_in_the_current_research_week`: hourly, every offset and close the consumers use (`publish_dev` 40 s to 3 h; `publish_rolling` 10 min to 3 h with relative closes from 4 s to 2 days; the two browser tests' weekend closes). The window starts in the current research week and no later than the first kick-off, every fixture is inside, and the rolling close is the intended one inside the window.
  2. `test_the_monday_window_was_last_week_before_the_correction`: at Monday 00:41 SAST (run 188) the uncorrected window began on Sunday; corrected, at Monday 00:00; unchanged on a Wednesday.
  3. `test_european_browser_matches_are_in_the_week_and_on_the_first_page`: every 10 minutes. Both matches are upcoming 30 s beyond a 2-minute journey, inside the research week, and before the store's first match.
- A mutation check (correction removed) made checks 1 and 2 fail.
- **Areas reviewed, no further issue found:**

| Area | Finding |
|---|---|
| Weekday assumptions | Home-state browser tests pin the schedule target (R4-A/B); R4-C refinements and branding use the production `weekly_window` |
| Sunday close | `weekend_close` / `round_window` sweep (§15.58) still passes |
| Late-Sunday research timing | `research_kickoff` and its sweep (`test_backend_phase8_cp3a5_research.py`, §15.44); European timing now swept too |
| Monday rollover | corrected (A); swept |
| Synthetic window starts | corrected (A); swept |
| Ordering and pagination | the R4-A/B browser test passed locally on Monday with its research match on Thursday; the R5 test raises the page size to 100; root tests use fixed clocks; CP2B.2 corrected (B) |
| Journey time | `research_kickoff` keeps ≥ 30 s after a 2-minute journey; the European kick-offs likewise; the R4-C browser test's 10-minute close gap covers its ~45 s journey |

  No further correction is proposed.

**Local verification** (disposable PostgreSQL on port 55432; Monday 30 Nov, inside failure window A; no CI):

| Run | Time (UTC) | Result |
|---|---|---|
| Before correction: CP3A-2, R4-A/B (historical), R4-C (2 tests), CP2B.2 browser | 23:26–23:31 | failed as in CI (A and B reproduced) |
| After correction: the 10 CI-failing tests plus the CP2B.2 switched-off test | 23:33–23:37 (01:33–01:37 SAST, Monday) | **10 passed, 1 skipped** (the CP3A-5 signed-in journey: needs real Supabase Auth) |
| `test_backend_phase8_cp3b3_calendar.py` (4 existing + 3 new checks) | — | **7 passed**; with the correction removed, the 2 window checks fail |
| Full backend suite (every consumer of the modified helpers) | 23:39–00:11 (01:39–02:11 SAST) | **963 passed, 0 failed, 58 skipped** |
| Phase 8 root tests (`test_phase8_*.py`, including the 8 CP4A root items) plus `test_app.py`, `test_achievements_ui.py`, `test_goal_model.py`, `test_match_universe.py` | 00:11–00:16 | **400 passed, 0 failed** |

- All 58 backend skips need a real Supabase Auth server or schema (S-07 remediation 26, operator CLI 18, Supabase local 10, Stage E admin 2, Supabase database 1, the CP3A-5 journey 1); CI runs them.
- The CP4A PostgreSQL test passed in the backend suite; all 9 CP4A tests pass.
- **Outstanding until CI:** the CP3A-5 signed-in journey (cause A inferred) and the Supabase-dependent tests.

**Expected next full CI count: 2,864** (2,861 + 3 calendar checks; collected locally). The intermediate CI gate stays open until a full run passes; that run needs separate authorisation.

### 15.70 CI run 188 corrections formally accepted; intermediate CI rerun authorised (owner, 30 Nov 2026)

**Accepted (owner, after independent review of `b1093bae7eaf53e82a9b40469e99435167295eb5`):**
- the two test-only corrections (`svc_helpers.this_week` in `publish_dev` / `publish_rolling`; `european_kickoffs` in the CP2B.2 browser test);
- the additional Europa League week-end boundary correction;
- the targeted calendar reliability audit (3 deterministic sweep checks; no further issue);
- the local verification (§15.69).

**Clarification recorded:** of run 188's 10 failures, 6 were reproduced directly, 3 are attributed to cause A by the same mechanism, and 1 (CP3A-5 signed-in journey) is inferred (§15.69).

**Authorised:** one new intermediate full CI run, with the existing unchanged workflow (PostgreSQL, real Supabase Auth, browser tests), on the commit carrying this record. That commit is documentation only; the code under test is identical to `b1093ba`.
- **Expected count: 2,864.**
- **Specific observations:** the 10 tests that failed in run 188, the CP3A-5 signed-in journey, the 7 calendar checks, the 9 CP4A tests, the CP3A-1 browser test, the European safeguards and browser journeys, and the settlement, correction, leaderboard, championship, authentication and security regressions.
- **Skips:** the existing AVX-512 hardware skip is acceptable if the AVX2 variant passes; no other skip is accepted.
- **If the run fails:** the cause is investigated and reported before any change or further run.

**Unchanged:** both switches `False`; no CP4B, CP4C, Phase 9 branch or design, provider request, protected database, hosting change, merge, tag or release.

### 15.71 CI run 189: one CP3A-5 failure (test navigation weaknesses); approved test-only corrections (owner, 30 Nov 2026)

**Run 189** (the rerun authorised in §15.70, workflow unchanged, 30 Nov 2026 01:35–02:18 UTC, Monday 03:35–04:18 SAST): **2,863 passed, 1 failed, 0 skipped** in 2,493.6 s (41 min 34 s). The AVX-512 hardware skip did not occur on this runner.
- Run 188's nine reproduced or attributed calendar failures all passed (the §15.69 corrections worked).
- **The single failure:** `test_backend_phase8_cp3a5.py::test_cp3a_integrated_journeys` (signed-in journey, real Supabase Auth). `locator.click: Timeout 30000ms exceeded` waiting for `.ch-lab-link:visible[href*="fixture=9008851002&"]` in the test helper `openLabFor`.
- **Run 188's failure point now passes.** Run 188's CP3A-5 failure (scrolling to the builder, `#ch-root .ch-page`; cause A, inferred) did not recur: run 189's journey got past the builder and the Match Lab adoption steps before failing later. Every local run below also passes that point.

**Investigation (owner-authorised local reproduction, record of 30 Nov 2026).**
- **Local real Supabase Auth:** the official source tag `v2.198.0`, commit `387e91f37e00b64b9060352988066bbb685f6e45` ("release 2.198.0"). That is the release CI runs from its `supabase/gotrue:v2.198.0` image. The binary was built locally (Go 1.27.4) and is not CI's image binary; it embeds the same module version (`github.com/supabase/auth v0.0.0-20261116151446-387e91f37e00`). It runs through the existing `tools/local_auth/local_auth.py`.
- **Safeguards:** the disposable PostgreSQL cluster (port 55432) and a separate disposable database, `diski9_auth_local`; localhost only; throwaway keys and credentials; a local mail sink; no external request, download or installation; no protected database. The processes were stopped after each session.
- **Natural reproduction:** the unchanged test failed **3/3** at the same step on Monday morning. Nothing was constructed. On Monday the Home list holds **34 matches over 4 pages** (20 challenge fixtures plus 14 research rows). On Sunday, before the research week turns over, it holds 2 pages, which is why the journey passed on earlier runs.
- **Minimal instrumentation** (temporary, not committed) showed the helper's page search after the Match Lab visit: page 1 → next → 2 of 4 → 3 → 4, then the click timed out with the fixture on page 1.

**Three test weaknesses (no product defect).**
1. **Back to Home wait matched the wrong element.** All four waits after `#lab-back` used `.ch-lab-link:visible`. The Match Lab's own back link carries that class too (`ch-lab-link lab-back`), so a wait could finish while the Match Lab was still shown, and the page search then began before Home rendered.
2. **Page search could not reach page 1.** `openLabFor` tried up to three page flips (next, then previous). With three or more pages, and the list already past page 1, it never returned to page 1.
3. **`pickIn` had the same defect** (found during the local investigation, not in CI). After the journey's deliberate move to page 2 (the persistence check), `pickIn(KEYS[3])` needs page 1 and could not reach it.

A fourth, related assumption surfaced during verification: the persistence assertion hard-coded the total, `"Page 2 of 2"`. Monday's list reads `"Page 2 of 4"`, the same calendar cause.

**Confirmed product behaviour (unchanged):**
- The Home page number (`ch-fxpage`) persists across Home ↔ Match Lab by design.
- The Match Lab market selection never writes Home filters.

**Approved corrections (owner, 30 Nov 2026; `tests/backend/test_backend_phase8_cp3a5.py` only):**
- `homeReady`, used for all four Back to Home waits. It waits until the Match Lab is hidden and the challenge list with its pager is visible, then for callbacks to settle (`idle`).
- One shared page search, `findOnPages` (with `flip` and `pageLabel`), used by `openLabFor` and `pickIn`:
  - it goes back to page 1, then forward through every page once;
  - after each click it waits for the pager label to change and the list to settle;
  - when the target is on no page it stops with an explicit error naming the target and every page searched.
- The persistence assertion now requires `Page 2 of N` with N ≥ 2 before the Match Lab visit, the identical label after it, and a selection count of exactly `3/9`. Only the fixed total of 2 was removed.
- No timeout, retry count, other assertion or product code changed. The R5 browser test is unchanged.

**Verification.**

| Check | When (UTC; SAST = +2) | Result |
|---|---|---|
| Deterministic, the module's real `COMMON` JavaScript in Chromium against a pager with a delayed re-render: 2–5 pages, every start page and every target page, both the Match Lab link path and the pick path | 30 Nov | **54/54 found**. Missing target: an explicit error, e.g. "fixture 999999 is on none of the pages searched: Page 1 of 4; …; Page 4 of 4", in ≤ 3.7 s. `homeReady` waits for Home. |
| Investigation only, a **temporary copy** (deleted, never committed) with only the persistence total loosened | 03:37 | Whole test passed, 186.4 s. Evidence that nothing else failed; **not** the final verification. |
| **Committed test**, real local Auth, three consecutive runs (Monday, the 4-page week) | 03:47–03:57 | **3/3 passed**: 185.4 s, 190.9 s and 191.2 s (call phase). `openLabFor` for `9008851002`, `pickIn` for `KEYS[3..8]`, the persistence assertion, review, submission, other device, withdrawal, locked round and research. |
| Complete CP3A-5 file (1 test) | 03:57–04:01 | 1 passed, 201.2 s |
| CP3A-5 research tests and calendar tests | 04:01 | 17 passed, 19.8 s |

**Before the persistence fix:** one run of the corrected helpers with the original `"Page 2 of 2"` assertion (03:37 UTC) passed both earlier failing steps, then failed only on that assertion (`"Page 2 of 4"`). That failure was reported, and the fix applied, before the final runs.

**Limitations:**
- The 2- and 3-page cases were exercised only deterministically, against the real helper code; the live runs had 4 pages.
- The page labels are not printed when the test passes. The 4-page state of the final runs follows from the same Monday data as the 03:37 run, which showed "Page 2 of 4".
- The local Auth binary is built from source rather than taken from CI's image.

**CI count:** no test added or removed. **Expected next full CI count: 2,864** (run 189's 2,863 + 1), plus the AVX-512 hardware skip on runners without that instruction set.

**Unchanged:**
- Both switches stay `False`, with no production change.
- No CI run, CP4B, CP4C, Phase 9 branch or design, provider request, protected database, hosting change, merge, tag or release.
- STOP for independent review; the next intermediate full CI run needs separate authorisation.

### 15.72 CI run 189 corrections formally accepted; intermediate CI rerun authorised (owner, 30 Nov 2026)

**Accepted (owner, after independent review of `6d0559e26f978ad58b0587a36513db9dbd0940f6`):**
- the four corrected Back to Home waits (`homeReady`);
- the shared deterministic page search (`findOnPages`), with page-change synchronisation and missing-target termination;
- the revised page-persistence assertion (page 2 of N ≥ 2, identical label after the Match Lab visit);
- the preserved selection-count (`3/9`) and other journey assertions;
- the local real Supabase Auth verification and the documentation and evidence updates (§15.71).

The owner is satisfied that the changes address the test weaknesses without changing production behaviour or weakening the acceptance criteria.

**Authorised:** one new intermediate full CI run, with the existing unchanged workflow, on the commit carrying this record. That commit is documentation only; the code under test is identical to `6d0559e`.
- **Expected collection: 2,864 tests.**
- **Acceptable outcomes:** 2,864 passed, 0 failed, 0 skipped; or 2,863 passed, 0 failed, 1 skipped, only if that skip is the existing AVX-512 hardware skip and its AVX2 variant passes. The hardware skip is counted within the 2,864, not in addition to it.
- No other skip, failure or error is acceptable.
- **If the run fails:** the cause is investigated and reported before any change or further run.

**Unchanged:**
- Both switches stay `False`.
- No CP4B, CP4C, Phase 9 branch, design or implementation, provider request, protected database, hosting change, merge, tag or release.
- The intermediate CI gate stays open until the results are independently reviewed and formally accepted.

### 15.73 Intermediate CI run 190 passed; intermediate CI gate closed and accepted (owner, 30 Nov 2026)

**Run 190** (run ID `46351129511`, the rerun authorised in §15.72):
- **Tested commit:** `9862884f53bdd4ab5cbe91fef006ddb7565fecf4`. It is documentation only; the code under test is identical to `6d0559e`.
- **Workflow:** unchanged `ci.yml`, started manually.
- **Timing:** 04:06–04:49 UTC. The test step took 41 min 38 s; pytest reported 2,495.70 s.

**Results: 2,864 collected, 2,864 passed, 0 failed, 0 skipped, 0 errors.**
- The AVX-512 hardware skip did not occur: both the AVX-512 and AVX2 variants ran and passed.
- **Passed:**
  - lint, formatting and the migration checks;
  - the real Supabase Auth integration (official image) and the Playwright/Chromium browser tests;
  - the complete CP3A-5 signed-in journey;
  - all 10 tests that failed in run 188;
  - the 7 calendar checks and the 9 CP4A tests;
  - CP3A-1 browser navigation;
  - the European safeguards and browser journeys (29 CP2B.2 tests);
  - settlement, corrections, leaderboards, championships, R5, and the authentication and security regressions.
- **Warnings (non-blocking):**
  - a GitHub Actions notice that its Node.js 20 actions ran on Node.js 24;
  - Node `punycode` and `url.parse()` deprecation messages.
- The PostgreSQL `ERROR:` lines in the log come from tests that deliberately trigger refusals and constraint violations; every test outcome is PASSED.

**Historical evidence preserved:**
- Run 188: 2,850 passed, 10 failed, 1 hardware skip (§15.69).
- Run 189: 2,863 passed, 1 failed, 0 skipped (§15.71).

Both failed because of calendar-dependent test set-up or test navigation weaknesses, corrected test-only, with no production change.

**Accepted (owner, after independent verification of the workflow, the full job log, the tested commit and the documentation-only changes since `6d0559e`):** CI run 190. **The Phase 8 intermediate CI gate is CLOSED and ACCEPTED as of 30 November 2026.**

**Still open:**
- the CP2B.2 European live gate (CP4B, 7 Dec 2026, separate approval);
- CP4C, the final integrated CI and formal Phase 8 closure.

**Unchanged:**
- Both switches stay `False`.
- No additional CI, CP4B, CP4C, Phase 9 branch or design, provider request, protected database work, hosting change, merge, tag or release.
- The Master Roadmap and the consolidated handover are to be updated separately.
- Phase 9 (Lucy) is targeted for Thursday 3 December 2026, subject to explicit approval.

### 15.74 CP5 Championship Milestones: CP5.0 research and CP5.1 design accepted (owner, 1 Dec 2026)

**Scope (owner, 1 Dec 2026).** Phase 8 CP5 adds personal Championship Milestones, derived from authoritative championship points. Existing scoring, rankings, credits, rewards, achievements and competition rules are unchanged. Lucy remains exclusively a research assistant and never competes.

**Sequence:**
1. CP5.0 research;
2. CP5.1 design;
3. CP5.2 calculation;
4. CP5.3 UI;
5. CP5.4 integration and acceptance;
6. intermediate full CI and owner acceptance;
7. the Phase 9 branch, from the verified baseline, subject to approval.

CP4B (7 Dec) and CP4C are unchanged.

**CP5.0 research (accepted).**
- Report: `docs/research/championship_milestones.md`. Script: `tools/research/cp5_0/milestones.py`. Results: `docs/research/cp5_0/results.json`. Tests: `tests/test_research_cp5_0.py` (13).
- Simulated, not observed. Production `classify_round`, `score_round` and `aggregate_championship` are used throughout.
- 50 configurations plus a conservative reference portfolio; 43 of 43 cross-checks pass.
- Clarifications accepted:
  - the reconciliation of CP3B-0's 15.6609% (a single portfolio; a Foundation-only win pays 98.28 at a 5% disadvantage) with CP5.0's 28.6% average;
  - the conservative reference scenario;
  - the pricing terminology;
  - the treatment of incomplete championships and of competitive versus attempted rounds;
  - the five-participant finding, recorded as a Phase 6 F5 operational consideration in `future_enhancements.md` (a provisional preference for 10–15 invited participants; not an acceptance requirement; no rule change).
- **Research history:** the research recommended four milestones (150 / 300 / 500 / 750), briefly approved with other names. The owner then adopted three football-themed milestones at 200 / 400 / 600, and finally lowered them to 150 / 300 / 500 with the same names, to make them more attainable for occasional participants and those joining midway.

**Final milestones (owner):**

| Milestone | Points (inclusive) | Name |
|---|---|---|
| I | 150 | Terrace Thinker |
| II | 300 | Stadium Strategist |
| III | 500 | Touchline Tactician |

**Rationale:** three milestones, easier to understand, football-themed, a progression from accessible to challenging to exceptional, and a cleaner track on mobile. The final, lower thresholds make them more attainable for occasional and midway participants.

**Simulated reach, 5% disadvantage, full / mixed participation:**

| Field | ≥ 150 | ≥ 300 | ≥ 500 |
|---|---|---|---|
| 10 | 86.6% / 72.0% | 60.2% / 41.0% | 30.9% / 17.3% |
| 100 | 82.1% / 60.3% | 38.1% / 22.4% | 4.9% / 2.9% |

Higher milestones become harder as the field grows; prospective recalibration after Beta is anticipated.

**CP5.1 design (accepted, revised to three milestones).** Design note: `docs/architecture/phase8_cp5_design.md`.
- **Calculation:** one pure module, `challenge/milestones.py`, with versioned definitions (numerals, thresholds and names). Version 1 takes effect from `date.min`.
- **Version selection:** by the immutable `app.championships.start_date`. Future versions apply prospectively; corrections recalculate with the championship's own definition.
- **No new storage:** no database fields, migrations, tables, jobs, dependencies or separate engine.
- **UI:**
  - a compact strip in My Challenge → Current's championship card, using the existing award icon, numerals I–III, brand amber and a 0–500 track (markers at 150, 300 and 500; visually capped; points never altered);
  - markers distinguished by fill and check mark, not colour alone;
  - no component before a championship starts;
  - the final milestone for a completed championship;
  - the "last published" note while under review;
  - the milestone beside each championship in History.
- **Out of scope:** no Leaderboard, Home or Rewards display, notifications or new navigation.

**Cumulative leaderboard (decision).** The app already offers only Weekly and Championship leaderboards; no removal is required.
- Retained: weekly and ten-round championship leaderboards, previous championship standings, personal lifetime statistics, History's "All championships" view, and lifetime Rewards and Achievements.
- No overall cumulative competitive leaderboard is required for the MVP.
- One explanatory sentence is added to "How points work".

**Unchanged:**
- Both European `research_enabled` switches stay `False`.
- No eligibility, scoring or lifecycle rule changes.
- No push or full CI until the owner reviews CP5.2 and CP5.3.

### 15.75 CP5.2 and CP5.3 implemented: milestone calculation and My Challenge UI (1 Dec 2026)

**Final definition (owner, superseding 200 / 400 / 600):**
- I 150 Terrace Thinker; II 300 Stadium Strategist; III 500 Touchline Tactician (inclusive).
- Starting title **Armchair Analyst** for 0–149 points: a default display title, not a milestone or achievement, shown muted.

**CP5.2: calculation (`src/diski9/challenge/milestones.py`).**
- Pure and deterministic: no database, cache or dependency.
- `Definition` holds the version, `effective_from`, the milestones (numerals, thresholds, names) and the starting title.
- `DEFINITIONS` contains v1 from `date.min`. `definition_for(start_date)` picks the latest definition effective on or before the championship's immutable `start_date`. Empty, unordered or duplicate-date definitions are refused, as are non-increasing thresholds and a blank title.
- `progress(points, start_date)` returns the highest milestone reached, the next one, the points remaining, the display title, and track points visually capped at the top threshold (the points themselves are never altered).
- **Tests:** `tests/test_milestones.py`, 44 cases:
  - 0, ±1 around 150, 300 and 500, points between thresholds, 1,500 (the maximum);
  - the cap, display titles, markers;
  - v1 coverage, prospective v2 selection on and after its date;
  - historical preservation after a correction, refusal of invalid definitions, input validation, determinism.

**CP5.3: UI.**
- **History data:** `challenge_history.ChampionshipStanding` gains `start_date`, with `c.start_date` added to the existing `_standings` query. No other query change.
- **Components** (`components.milestone_strip`, `components.milestone_chip`):
  - The strip shows the title (gold award and numeral when a milestone is reached; muted for Armchair Analyst), then "Next: … at N · M points to go", or "All three milestones reached", or, for a completed championship, "Final milestone for this championship" / "No milestone in this championship".
  - A 0–500 track with markers at 30%, 60% and 100%. Reached markers are filled and checked. A text label is provided for screen readers.
  - Under review, "Based on the last published standings."
- **Current card** (`pages.current_championship_card`): the strip appears below the existing "Your championship" box, from the published standing. Points are not repeated. There is no component before a championship exists.
- **History** (`history_ui.summary`): each ranked championship line gains its own display title. Lines without a ranked round, or without a start date, are unchanged.
- **How points work** (`leaderboards_ui.rules`): "Championship milestones are personal achievements shown in My Challenge. They do not award additional points or affect rankings."
- **CSS:** about 20 `.ms-*` rules using existing tokens only.
- **Unchanged:** the existing award and check icons; no new colours, animations, navigation, callbacks, tables, migrations or jobs.
- **Tests:** `tests/test_cp5_milestones_ui.py`, 18 tests. They cover every state (upcoming, zero, below, exact thresholds, between, all reached and capped, completed, under review), proportional markers, the non-colour indicator, the card without duplicated points, History titles, and the rules sentence.
- **Screenshots** (`docs/architecture/cp5_design/`): real components rendered from read-service objects with the app's assets.

  | Width | States | Horizontal overflow |
  |---|---|---|
  | 1280 px | all 8 states plus History | none |
  | 768 px | 3 states plus History | none |
  | 390 px | 4 states plus History | none |

**Focused verification (local):**
- `test_milestones`, `test_cp5_milestones_ui`, `test_stage_e_ui` and `test_achievements_ui`: 101 passed.
- `test_research_cp5_0`: 13 passed.
- Lint and formatting clean.

**Finding: pre-existing calendar-dependent tests (not caused by CP5; not changed).** Several PostgreSQL suites hard-code championship names such as "Championship Nov-26". Names derive from the real SAST publication date (CH-03), so since 1 Dec 2026 new championships are named "Dec-26".
- **Run locally on 1 Dec, 37 failures:**
  - `test_backend_stage_e_history` (5): the same 5 fail on the committed baseline without the CP5.3 changes;
  - `test_backend_championship_backfill` (2), `_capacity` (6), `_corrections` (9), `_edges` (1), `_repair` (3);
  - `test_backend_championships` (6), `test_backend_dev_championship` (5).
- Each fails on an assertion such as `'Championship Dec-26' == 'Championship Nov-26 (2)'`.
- CI 190 passed on 30 Nov, before the month changed. **The next full CI would fail on these** unless the tests derive the expected name from the publication date. This is a test-only correction requiring separate owner authorisation; nothing has been changed.

**Expected next full-CI collection:** 2,864 + 13 (CP5.0 research) + 44 (CP5.2) + 18 (CP5.3) = **2,939**.

### 15.76 Calendar-dependent championship-name tests corrected (test only; owner-authorised, 1 Dec 2026)

**Original failures (found during CP5.3; §15.75).** 37 PostgreSQL tests failed locally on 1 Dec 2026:
- `test_backend_stage_e_history` (5);
- `test_backend_championship_backfill` (2), `_capacity` (6), `_corrections` (9), `_edges` (1), `_repair` (3);
- `test_backend_championships` (6), `test_backend_dev_championship` (5).

Each failed on an assertion such as `'Championship Dec-26' == 'Championship Nov-26 (2)'`. The same failures occur on the baseline without CP5. CI 190 (30 Nov) passed because it ran in November.

**Root cause (common to all; test-only).** Championship names are `Championship MMM-YY` from the SAST date of the first associated round's publication (CH-03).
- These suites build rounds through `champ_helpers.build`, or the development runner, without a publication time, so rounds are published "now".
- They assert names written for November. From 00:00 SAST on 1 Dec, the same rounds name "Dec-26".
- Production naming is correct: `base_name` gives "Dec-26" for a December publication. No production defect.
- In `_edges`, only R1 and R4 had controlled times. R6, which tests the same-month suffix "Nov-26 (2)", was published "now".

**Search for the same assumption.** Fixed names elsewhere are tied to controlled dates and are **kept unchanged**:
- the unit tests (`test_championship_lifecycle`, `test_championship_corrections`, `test_stage_e_ui`, `test_cp5_milestones_ui`), which use explicit datetimes or hand-built objects;
- `test_backend_weekly_results`, `test_backend_championship_repair` "(99)" and `test_backend_upgrade_paths`, which insert championships with fixed start dates and names;
- `test_backend_f2_integration`, which expects `NotFound` for a beta "Nov-26" that never exists, so it is month-independent.

No other affected tests were found.

**Correction (tests only):**
- **`tests/backend/champ_helpers.py`:**
  - `NOV_26`, a controlled publication instant (20 Nov 2026 10:00 SAST), and `published_in_november(n)`, which gives one instant per round, a minute apart, preserving order;
  - `expected_base_name(day)` and `sast_day(at)`: an independent formatter with its own month list and `ZoneInfo("Africa/Johannesburg")`. It never calls the production function it verifies.
- **The six `build`-based suites:** pass `published=published_in_november(len(plan))`. The existing fixed names ("Championship Nov-26", "… (2)") stay valid, and every assertion is unchanged. `make_settlement_round` already supports a past `published_at` "e.g. to test SAST".
- **`_edges`:** every publication is controlled. R1 to R3 are on 31 Oct (Oct-26); R4 is at 00:30 SAST on 1 Nov (Nov-26), as before; R5 onwards are from 2 Nov, so R6 names "Nov-26 (2)" deterministically.
- **`test_backend_dev_championship`:** the production runner publishes with the real clock, so its preset expectations are now (status, counted) in championship order. The expected names are derived from each championship's stored, immutable `start_date` with the independent formatter, after asserting that `start_date` is the SAST day of its first round's stored publication. There is no second live-clock reading, so there is no midnight or month-boundary race.
- **No change to:** production code, assertions (none weakened), retries, skips or timeouts.

**Deterministic rollover verification:**
- `test_championship_lifecycle` now also checks production naming at 30 Nov 21:59:59 UTC (Nov-26), 30 Nov 22:00 UTC (Dec-26) and 31 Dec 21:59:59 UTC (Dec-26). Existing checks cover 31 Dec 22:00 UTC (Jan-27, the year change) and the 31 Oct / 1 Nov SAST boundary.
- New `tests/backend/test_champ_name_helpers.py` (5 tests, pure): the independent helper agrees with production at the November→December and December→January SAST boundaries, and the controlled instants always name "Nov-26" in order.

**Rerun (local, disposable PostgreSQL, 1 Dec 2026):** 119 passed in 517.6 s, covering:
- the 8 affected suites;
- `test_backend_f2_integration`, `test_backend_weekly_results` and `test_backend_upgrade_paths`;
- `test_champ_name_helpers`.

`test_championship_lifecycle` plus the helper tests: 19 passed.

**CI count effect:** +5 tests (the new helper file; the lifecycle additions are assertions within an existing test).

### 15.77 CP5.4 integrated verification complete locally (1 Dec 2026; CP5 not yet closed)

**PostgreSQL integration (`tests/backend/test_backend_cp5_milestones.py`, 12 tests, real services, disposable database).**

The setup is two development championships of two counted rounds:
- **A** (published 20 Nov): u0 and u1 share first place in R1; R2 is a practice round that u0 wins; u0 and u5 (who joins midway) win R3. Result: u0 300, u1 150, u5 150.
- **B** (published 25 Nov): u2 wins R4; u0 enters and scores 0.

Verified:
- **A. Authoritative standings and corrections:**
  - Titles come from published standings and agree between the real Current card (`pages.current_championship_card` over `championship_board`) and History (`history_ui.summary` over `my_statistics`).
  - A completed-championship correction moves u0 from 300 to 150 (Stadium Strategist → Terrace Thinker), and a second correction moves him back. Championship A stays completed (D-30a).
  - A reopened round keeps the last published title ("(last published)", "Based on the last published standings.") until re-finalisation, after which u2 falls below 150 to Armchair Analyst.
- **B. Lifecycle:**
  - The new championship starts at Armchair Analyst, and A's title does not carry forward; History keeps both.
  - The midway joiner is judged against the same thresholds.
  - A completed championship shows its final title with no target.
  - A stream with no championship shows no component.
  - The won practice round adds nothing (A stays at 300).
- **C. Versioning:** start dates are read from storage (20 Nov and 25 Nov). With a controlled test definition effective 23 Nov, A keeps v1 and B uses the test definition. The live `DEFINITIONS` list is unchanged (one entry).
- **D. Isolation and privacy:**
  - Development championships never reach beta.
  - Guests get nothing.
  - u1 sees only u1's points (150, never u0's 300).
  - The public leaderboard row and table carry no milestone fields or titles.

**Browser** (`tools/cp5_milestones_preview/serve.py` plus `check.js`; real components and app assets; automated checks):

| Width | Marker centres (share of track) | Horizontal overflow |
|---|---|---|
| 390 px | 0.301, 0.599, 0.997 | none |
| 768 px | 0.301, 0.600, 0.999 | none |
| 1280 px | 0.301, 0.600, 0.999 | none |

At every width:
- the markers sit at 150, 300 and 500 (target 0.30, 0.60, 1.00);
- check marks appear only on reached markers, and the track has a text label;
- Armchair Analyst is muted with an empty track;
- 300 fills 60%;
- 640 points fills a capped track ("500 of 500") while "640 pts" is shown unaltered;
- the completed and review texts are present.

Screenshots are in `docs/architecture/cp5_design/` (§15.75).

**Regression (local):**

| Suite | Result |
|---|---|
| Whole non-database suite (`tests/` excluding `tests/backend`) | **1,918 passed**, 0 failed (596 s) |
| Related PostgreSQL suites: achievements, participant results, CP4A, R5, R5 week, results, Stage E admin and history, CP5 milestones, app persistence | **102 passed, 2 skipped** (the two existing Stage E admin tests that need a local Supabase Auth server; CI runs them) |
| Calendar-affected and related championship suites (§15.76) | 119 passed |

**Process note:** during regression a local baseline comparison briefly replaced the working tree with an older revision while two test runs were in progress. The tree was restored to HEAD (verified: no difference from HEAD apart from the two new uncommitted files), the affected runs were discarded, and both were rerun from scratch. The results above are from the reruns.

**Expected next full-CI collection: 2,956** (collected locally), reconciled from CI 190's 2,864:

| Addition | Tests |
|---|---|
| CP5.0 research | +13 |
| CP5.2 calculation | +44 |
| CP5.3 UI | +18 |
| §15.76 calendar helper checks | +5 |
| CP5.4 integration | +12 |
| **Total** | **+92** |

The AVX-512 hardware skip remains possible on runners without that instruction set.

**Status:**
- CP5.4 local verification is **complete**.
- CP5 engineering acceptance is **not closed**; it awaits independent review, the intermediate full CI and owner acceptance.
- Both European `research_enabled` switches stay `False`.
- No scoring, eligibility, lifecycle, leaderboard, rewards or schema change.

**§15.77 addendum (1 Dec 2026, after independent review):**
- **Genuine midway joiner:** u5 now has no entry in A's first counted round. R1 stays competitive with five entries; u5 enters from R3 (one round played, 150, Terrace Thinker) under the same definition and thresholds as u1.
- **Official isolation:** an official championship row is inserted with the existing pattern from `test_backend_weekly_results` (a draft round in a practice role), because the official series is processed only once started (D-38). No participant's development titles reach official or beta views, and the official championship never appears in development views.
- **Results:** `test_backend_cp5_milestones` 12 passed; `test_milestones`, `test_cp5_milestones_ui` and `test_stage_e_ui` 84 passed; `test_backend_stage_e_history` and `test_backend_weekly_results` 31 passed.
- **Expected full-CI collection unchanged: 2,956.**

### 15.78 Leaderboard final decision and CP5.4 refinements accepted; consolidated full CI authorised (owner, 1 Dec 2026)

**Leaderboard (owner decision, after independent review).** The existing Leaderboard is accepted without modification.
- **Inspection evidence** (screenshots of the real app on a disposable database seeded by the development-championship runner, guest view, 1280 and 390 px):
  - two views only, Weekly and Championship;
  - a stream selector (Beta; Development only when development rounds are enabled; Official only once the official series starts);
  - a Weekly selector listing individual rounds;
  - a Championship selector listing individual championships (current and previous).
- No overall, cumulative, all-time or cross-championship competitive ranking is reachable, and the services provide none (weekly board per round, championship board per championship).
- **Final MVP decision:**
  - Retained: the Weekly Leaderboard; the current and historical Championship Leaderboards; personal lifetime statistics and the "All championships" filter in My Challenge → History (the viewer's own figures, never ranked against others or summed across championships); historical standings; Championship Milestones; Rewards and Achievements.
  - No overall competitive leaderboard will be introduced: each championship is a fresh competitive opportunity, like a new football season.
- **Nothing was removed:** an overall competitive leaderboard never existed. No production or UI change (register P8-CP5-LB-FINAL).

**CP5.4 refinements accepted** after independent review of `aefa434`:
- the genuine midway joiner;
- development, beta and official isolation, with the official check at read-service level as a documented limitation.

**Consolidated intermediate full CI authorised.**
- Branch `feature/phase-6c6-operations`; existing workflow unchanged.
- **Expected collection: 2,956.** The commit carrying this record is documentation only; executable code is identical to `aefa434`.
- CP5 stays open until the CI results are reviewed and accepted. No CP4B, CP4C or Phase 9; both switches stay `False`.

### 15.79 CI run 191 failed at formatting (documentation code block); correction; replacement CI (1 Dec 2026)

**CI 191** (ID `46614301340`, commit `a41386bf60cdf03b798f49d14fcce3ea4f22be7a`, 09:13–09:14 UTC): **failure at the Formatting step.**
- Lint (`ruff check .`) passed. `ruff format --check .` reported 1 file would be reformatted, 561 already formatted.
- Migrations, Supabase Auth, browser set-up and the test suite were skipped, so **no tests ran in CI 191**.

**Root cause:** ruff 0.17.5 also formats Python code blocks inside Markdown files.
- The illustrative sketch in `docs/architecture/phase8_cp5_design.md` (§2, added in `ff1c54c`, edited in `877bcfb`) used a compressed one-line style that ruff would rewrite.
- Local checks had been run on changed files only, never repository-wide as CI runs them.

**Correction (owner-authorised; documentation only):** ruff's formatting applied to that code block alone.
- Content and architecture are unchanged: the same classes, fields, definition and functions.
- No executable file changed, so the code under test is identical to `aefa434`. No formatting exclusion was introduced.
- Repository-wide `ruff check .`: All checks passed. `ruff format --check .`: 562 files already formatted.

**Replacement full CI:** on the correction commit; expected collection 2,956. CI 191 is not rerun.

**Process lesson:** before any CI run, execute the workflow's own repository-wide commands (`ruff check .` and `ruff format --check .`). These cover Python code blocks in Markdown as well as Python files.

### 15.80 CI run 192: one calendar-dependent CP3A-5 assertion; test-only correction (owner-authorised, 1 Dec 2026)

**CI 192** (ID `46619506497`, commit `65caf20bf9853fa52064a7114ee111a7692f835e`, 09:44–10:27 UTC; test suite 2,488 s): **2,956 collected, 2,955 passed, 1 failed, 0 skipped, 0 errors.**
- Lint, formatting, migrations, real Supabase Auth, Playwright/Chromium and age set-up all succeeded.
- **All 87 CP5 tests passed** (13 research, 44 calculation, 18 UI, 12 integration), as did the §15.76 calendar correction and every championship suite.
- CI 191 (§15.79) and CI 192 are kept as historical evidence.

**The failure:** `test_backend_phase8_cp3a5.py::test_cp3a_integrated_journeys`, final "no published round" step:
`assert un["researchShown"] and un["builderHidden"] and un["state"] == "No challenge"`. Actual: state "Upcoming", status "Next challenge scheduled to open Friday at 08:00 SAST."

**Root cause (test-only).** With no published round, the Home card follows the competition week's phase (P8-WEEK) under the active weekend schedule: window Friday 00:00 to Tuesday 00:00 UTC, publication Friday 08:00 SAST.
- From the week's start (Tuesday 00:00 UTC) until the publication day: **Upcoming** (preparation).
- On the publication day: **Upcoming** (scheduled; after 08:00 "has not been published yet", as publication is manual).
- From Saturday 00:00 SAST until the week ends: **No challenge**.

The assertion, added on 28 Nov, had only run in CI on Saturdays, Sundays and early Mondays (CI 188–190). CI 192 ran on a Tuesday. No product defect.

**Correction (tests only; Option A):**
- **`test_backend_phase8_cp3a5.py`:**
  - `no_round_home(now, window_rule, publish_rule)` derives the expected state, the exact message and the next phase boundary independently (own weekday list and time zones; never the production Home-state function).
  - `observe_no_round_home(engine)` reads the active weekend schedule's rules once and takes one database-time observation, the clock the Home card uses. If that observation is within 5 minutes of a phase boundary (publication-day start, the target, publication-day end, week end), it first waits past it, as the existing `research_kickoff` guard does. The page therefore always renders in the observed phase.
  - The step now asserts state **and** message against that expectation. All other assertions are unchanged: research shown, builder hidden, no browser errors, research rows and Match Lab, and the historical challenge link's safe message.
- **`test_backend_phase8_cp3a5_research.py`:** 10 deterministic boundary cases, each cross-checked against the production week target (`prepare.week_at`):
  - Tuesday (CI 192);
  - Thursday 23:59:59 and Friday 00:00 SAST (preparation → scheduled);
  - Friday 07:59:59 and 08:00 SAST (scheduled → awaiting);
  - Friday 23:59:59 and Saturday 00:00 SAST (→ No challenge);
  - Monday morning (CI 190);
  - the week's last instant and Tuesday 00:00 UTC (the rollover → preparation).
- The production state matrix either side of Friday 08:00 is already covered by `test_phase8_r4ab.py`.
- No production change, retry, skip or weakened assertion.

**Note on the rollover:** the competition week rolls over at **Tuesday 00:00 UTC** (Tuesday 02:00 SAST), not Monday. On Friday after 08:00 the card stays "Upcoming" (awaiting publication); "No challenge" begins at Saturday 00:00 SAST.

**Local verification (Tuesday 10:41 UTC, real local Supabase Auth v2.198.0, disposable databases):**
- The CP3A-5 journey **passed on the Upcoming path** (164.8 s).
- Together with the CP3A-5 research tests, the calendar checks and `test_phase8_r4ab`: **64 passed.**
- The Auth processes were stopped afterwards.

**Expected full-CI collection: 2,966** (2,956 + 10 boundary cases).

### 15.81 CI run 193 accepted; Phase 8 CP5 (Championship Milestones) formally closed (owner, 1 Dec 2026)

**Accepted consolidated CI (owner, after independent verification of the workflow, test log and commit):**
- **Run:** CI 193, ID `46629712079`.
- **Tested commit:** `43ad88689941d6db7d6059f6687e4409c3836bf3`. CI 193 tested exactly this commit; the documentation-only closure commit that carries this record was **not** tested by CI 193.
- **Results:** 2,966 collected, **2,966 passed**, 0 failed, 0 skipped, 0 errors. Test step 47 min 25 s (2,845 s); job 10:45–11:33 UTC.
- **Steps passed:** lint, formatting, migration from an empty database, real Supabase Auth (official image), pinned Playwright/Chromium, age, and the integrated suite (PostgreSQL, real Auth, browser tests). Both the AVX-512 and AVX2 variants ran.
- **Included:**
  - all 87 CP5 tests;
  - the §15.76 calendar correction and every championship suite;
  - the §15.80 test-only correction of the weekday-sensitive CP3A-5 assertion and its 10 boundary checks;
  - all historical regression suites.
- **Historical evidence preserved:** CI 191 (§15.79: formatting failure, no tests ran) and CI 192 (§15.80: 2,955 of 2,956 passed).

**Competition calendar behaviour (as implemented and verified).** With no published round, Home shows:
- **Upcoming** before publication, including on Friday after 08:00 SAST while publication is pending ("has not been published yet");
- **No challenge** from Saturday 00:00 SAST;
- a new **competition week from Tuesday 00:00 UTC** (Tuesday 02:00 SAST).

Deterministic boundary tests cover each transition; CI 193 exercised the Tuesday "Upcoming" path, and earlier runs the weekend "No challenge" path.

**CP5 closure: CP5.0 to CP5.4 formally closed.** Final milestone structure:

| Points | Display title | Status |
|---|---|---|
| 0–149 | Armchair Analyst | Default starting title, muted; not a milestone |
| 150–299 | Terrace Thinker | Milestone I |
| 300–499 | Stadium Strategist | Milestone II |
| 500+ | Touchline Tactician | Milestone III |

All previously approved rules are preserved:
- inclusive thresholds per championship, resetting with each championship;
- titles derived from authoritative published standings, with official corrections recalculated using each championship's own definition;
- prospective versioning by the immutable `championships.start_date` (v1 from `date.min`), so historical recognition is never rewritten;
- private presentation (My Challenge → Current and History only);
- no additional points, credits, prizes, rankings or competitive advantage, and never a measure of profitability or skill;
- no new tables, migrations, jobs or dependencies.

**Leaderboard (final owner decision, P8-CP5-LB-FINAL):**
- Retained: the Weekly and Championship Leaderboards, including historical individual championship leaderboards.
- An overall cumulative competitive leaderboard is not part of the MVP. Nothing was removed, because such a ranking never existed.
- Personal lifetime statistics and History's "All championships" filter remain; Rewards and Achievements are unchanged. No further Leaderboard UI change is authorised.

**Remaining Phase 8 gates:**
- **CP4B:** European live validation (7 Dec 2026; separate approval; both switches stay `False` until accepted).
- **CP4C:** final integrated CI and formal Phase 8 closure.

The Phase 9 (Lucy) branch and preparation need separate authorisation.

### 15.82 CP6.0 accepted: Achievement Notifications and Celebrations (owner, 1 Dec 2026)

**Scope.** One consolidated, private celebration when a signed-in participant has newly earned:
- **A.** positive championship points in a published competitive round (points, gross virtual credits returned, weekly rank, round);
- **B.** reward badges (existing names, icons and colours);
- **C.** a level promotion (Semi-Pro, Pro; never Beginner);
- **D.** a championship milestone (I Terrace Thinker 150, II Stadium Strategist 300, III Touchline Tactician 500; Armchair Analyst never celebrated).

No competition rule changes: scoring, ranking, credits, settlement, rewards, levels, milestone thresholds, championship boundaries, scheduling, eligibility, providers and the European switches are untouched.

**Architecture (accepted).**
- Achievements stay calculated by the existing services from authoritative published results. No achievement ledger, no duplicate calculation.
- One small acknowledgement table, `app.celebration_acks` (migration `app_0011`), per participant and stream: a justified addition for reliable acknowledgement across refreshes, sessions and devices (browser storage was rejected: per device, repeats or loses celebrations).
- One service (`backend/services/celebrations.py`), one reusable card (CP6.2), CSS-only confetti, no new dependency.
- Not in scope: email, push, inbox or notification centre, event bus, background jobs, polling.

**Owner decisions (CP6.0).**
1. A level or milestone acknowledged, retracted by a correction and regained is not celebrated again. Badges: per-round semantics (refinement C below).
2. Several unseen rounds: the latest qualifying round in full, earlier ones summarised.
3. One brief confetti animation per card (about 30 CSS pieces, about 1.5 s), whatever it contains.
4. Shown across eligible pages: a compact floating desktop card and a mobile bottom panel, never obstructing research, navigation, Portfolio Build, review or entry confirmation.
5. Existing accounts: silent baseline, no back-fill; results published between release and an existing account's next visit may be absorbed silently (no genuine invited Beta participants yet).
6. `app_0011` and the table approved, subject to the refinements.

**Technical refinements (required).**
- **A. Monotonic, concurrent acknowledgement:** never reduces stored values; merges, never overwrites; concurrent acknowledgements from several devices cannot lose state or acknowledge unseen achievements; safe concurrent baseline initialisation.
- **B. Refresh and dismissal:** an unacknowledged card may reappear after a refresh; after acknowledgement it never repeats on any refresh, session or device. Dismissing the card or following its My Challenge link acknowledges what was presented; achievements arriving while it is open stay pending.
- **C. Badge corrections:** celebrate genuinely new badges without repeating a corrected historical one (resolved in §15.83).
- **D. Under review and corrections:** no premature celebration through aggregates (badge counts, level, milestones); consistent authoritative data; nothing invalid is acknowledged or presented; unchanged republication never re-celebrates; acknowledgement never overrides results.
- **E. Baseline:** established before a new participant can earn a first result, without relying on a page visit.
- **F. Privacy and lifecycle:** account deletion and retention, grants, constraints, foreign keys and downgrade reviewed; server-side principal and stream isolation; browser-supplied identity or values never authoritative; development data only where the server allows.

**Final UI requirements (owner-approved; implemented in CP6.2; supersede the CP6.0 visual proposal with full-width badge rows and quantities).**
- **Philosophy:** like unlocking an achievement in a game; *a bold celebratory header with compact supporting information*.
- **Header:** a large, prominent, centred gold star (not a trophy); a centred, significantly larger, bold, gold "Congratulations!"; a centred subheading (for example "Championship Points Earned") and a centred round caption beneath it; existing Diski 9 gold theme; the CSS-only confetti; exciting without excessive animation or clutter.
- **Supporting information:** minimal whitespace, padding, margins and section spacing; the three metrics (Credits returned, Weekly rank, Points earned) compact, centred and horizontal where width permits; concise centred earlier-round summary; no unnecessary separators; clear hierarchy and readability.
- **Badges:** no quantities (they stay on Rewards); each newly earned type once, as a compact coloured chip with the existing icon and name, existing colours; chips centred side by side, wrapping on small screens; centred "New badges earned" heading; minimal padding. Presentation only: the backend still detects and acknowledges every badge, quantities included.
- **Other types:** the same philosophy, context-appropriate headings and existing emblems; several types in one compact card with a single confetti animation; never consecutive pop-ups.
- **Actions and accessibility:** "View in My Challenge" and "Dismiss"; adequate touch targets; readability; `prefers-reduced-motion`; a polite announcement; no unnecessary focus stealing; keyboard dismissal; no unnecessary mobile scrolling with several types; never obstructing critical workflows; compact floating desktop card and mobile bottom panel; no sound, no animation dependency.

**Checkpoints:** CP6.0 (accepted), CP6.1 backend detection, acknowledgement and persistence, CP6.2 celebration UI and owner visual review, CP6.3 integrated regression, documentation, full CI and formal acceptance (a new integrated CI run).

### 15.83 CP6.1 implementation: detection, acknowledgement and persistence (1 Dec 2026; awaiting review and owner acceptance)

**Migration `app_0011` (`migrations_app/versions/app_0011_celebration_acks.py`).** `app.celebration_acks`:

| Column | Meaning |
|---|---|
| `user_id`, `stream` | Primary key; `user_id` references `app.users` `ON DELETE CASCADE`; `stream` in development, beta, official |
| `baseline_pending` | Set only on rows written by the migration for existing accounts |
| `points_rounds uuid[]` | Rounds whose points celebration was acknowledged |
| `badges jsonb` | `{round_id: [badge, ...]}` acknowledged per round (object, checked) |
| `level` | Highest level acknowledged (Beginner, Semi-Pro, Pro, checked) |
| `milestones jsonb` | `{championship_id: n}`: milestones acknowledged (object, checked) |
| `updated_at` | Last change |

- The migration writes a pending row for every non-deleted existing account in each of the three streams. Accounts created later have no row.
- Row-level security with the `runtime_access` policy, like every table. The runtime role has SELECT, INSERT and UPDATE only: a new **merge-only** table kind (`schema.MERGE_ONLY`) with no DELETE or TRUNCATE, so the application can never remove an acknowledgement.
- Downgrade drops the table (only acknowledgement state is lost). Re-upgrading baselines every existing account again, so a downgrade never causes historical celebrations.

**Service (`backend/services/celebrations.py`).** `pending(engine, viewer, stream, include_development)` and `acknowledge(engine, viewer, token, stream, include_development)`, plus pure rules (`new_since`, `presented_and_valid`, `baseline`, `merge`). Facts come from one REPEATABLE READ snapshot, reusing:
- `achievements._rounds` (eligible rounds and their badges: latest published score set, competitive, entry ranked, from the settlement it was built from) and `achievements.level_for`;
- `leaderboards._round_championship` and the round's latest score set (points, gross, rank, as `my_round_result` shows them);
- `milestones.progress` over the championship's current published standings and its `start_date`;
- `leaderboards._review` (championship under review) and `rounds.status = 'settling'` (reopened round).

**Detection semantics.**
- **A. Points:** an eligible round not acknowledged for points, not under review, counted toward a championship (`role = 'counted'`), with positive championship points. Practice, void, refunded, not-counted, pending-assignment and zero-point rounds never qualify; a round corrected from zero to positive before acknowledgement qualifies.
- **B. Badges:** (round, badge) pairs not acknowledged for that round, from rounds not under review. Badge eligibility is exactly Phase 7's (competitive, entry ranked; independent of championship membership, assignment and points, D-2): a zero-point or not-counted round still celebrates its badges. Every award is kept (quantities); `Celebration.badge_types` gives each type once for the CP6.2 chips.
- **C. Level:** the level calculated **without rounds under review**, above the highest acknowledged level. Beginner is never celebrated.
- **D. Milestones:** milestones reached in a championship not under review, above the highest acknowledged for it. Armchair Analyst (none reached) never qualifies.
- **Consolidation:** one `Celebration` per stream: rounds newest first (the first in full; the rest for the summary), badges, level, milestones, and its `acknowledgement` (exactly what it presents).

**Acknowledgement semantics.** `acknowledge` receives the card's echoed token, validated strictly (stream, UUIDs, badge codes, level, milestone counts). In one transaction, under a row lock (`INSERT … ON CONFLICT DO NOTHING`, then `SELECT … FOR UPDATE`), it records only the part of what was presented that is still new and valid now (the lower of shown and current), merged with the stored state by union and maximum.
- Nothing presented is acknowledged once it has been retracted or put under review; anything not presented stays pending. (As first committed, an edited token could add an achievement that became available after presentation; corrected by the signed presentation token, §15.84.)
- Presentation (`pending`) records nothing; a card can reappear after a refresh until it is acknowledged.

**Refinements resolved.**
- **A (monotonic, concurrent):** union and maximum under a row lock; concurrent first acknowledgements are serialised by the primary key and lock; the runtime role cannot delete. Tested with two simultaneous devices acknowledging different halves (both kept) and two simultaneous first acknowledgements.
- **B (refresh and dismissal):** presentation and acknowledgement are separate calls; tested for refresh before acknowledgement, no repetition afterwards in a new session or principal, and achievements arriving while an older card is open.
- **C (badge corrections):** confirmed: the highest-acknowledged-count rule would miss the scenario (three Foundation Fundi acknowledged, one retracted, a new one in a later round returns the count to three). Resolved without a ledger or schema change beyond the approved table: the existing per-round badge results (`achievements.RoundBadges`) identify each badge by its round, so acknowledgements are stored per round. A restored badge in an acknowledged round is not new; a badge in another round is. Badges newly awarded by a correction in an acknowledged round, never previously celebrated, are celebrated once.
- **D (under review):** rounds under review contribute no points, badges or level progression; a championship under review contributes no milestone; everything is held until republication and nothing is acknowledged meanwhile. Detection and acknowledgement each use one snapshot; unchanged republication is not re-celebrated (round already acknowledged; levels and milestones by maximum).
- **E (baseline):** no lifecycle integration was needed. Existing accounts get a pending row from the migration, replaced silently at the first evaluation (concurrent evaluations serialise on the row lock). A new account has no row, an empty acknowledgement, and cannot have earned anything before it existed, so no page visit is assumed.
- **F (privacy and lifecycle):** `ON DELETE CASCADE` with `app.users`, like every participant-owned table. Hard account deletion is not available yet (D-36, retention policy before launch; `username_history` blocks it); the table joins the D-36 inventory as participant data (no new personal data: identifiers and acknowledgement flags only). Soft-deleted accounts cannot sign in, so their rows are never read. The viewer always comes from the server-built principal; development requires the server's own setting (`NotFound` otherwise).

**Decisions taken without explicit owner guidance (for review).**
- A merge-only table kind (no DELETE for the runtime role).
- A round awaiting championship assignment (`pending`) is held until counted.
- A badge newly awarded by a correction in an already acknowledged round is celebrated once (never before celebrated).
- Migration baseline rows for all three streams; deleted accounts excluded.

**Tests.** `tests/test_celebrations.py` (28, pure rules); `tests/backend/test_backend_cp6_celebrations.py` (17, PostgreSQL story through the real settlement, finalisation, reopening and correction services, plus the migration). Migration-head assertions updated to `app_0011` (`test_backend_migrations.py`, `test_backend_upgrade_paths.py`; in `test_backend_phase8_r2_migration.py` two upgrades now assert the head revision) with a new merge-only privilege check. The app_0010 downgrade-refusal test is unchanged and still passes: downgrading to app_0009 first removes app_0011, then app_0010 refuses, so the database stays at app_0010 with its rolling data intact. No celebration UI is implemented (CP6.2).

### 15.84 CP6.1 review findings and resolution (1 Dec 2026; awaiting review and owner acceptance)

The independent review of `02198fb` (kept unchanged; this follow-up is a separate commit) raised three findings.

**1. Acknowledgement token authenticity (confirmed and corrected).**
- **Confirmed:** the token was plain JSON, validated for structure only. With a card for R0 open and R1 newly available, adding R1 to the token acknowledged R1, because the intersection with current achievements accepts anything current. Demonstrated by `test_an_edited_presentation_token_is_refused` (unit) and `test_an_edited_token_cannot_acknowledge_an_achievement_that_was_not_presented` (PostgreSQL).
- **Resolution (existing infrastructure only):** `pending` returns a **signed presentation token**: the presented acknowledgement plus `sig = auth.crypto.derive(DISKI9_APP_SECRET_KEY, "celebration-presentation", canonical JSON of {participant, stream, exact presented achievements})`, the same keyed HMAC helper and application secret as the CSRF tokens. `acknowledge` recomputes the digest over the canonical form and compares in constant time; any edit, another participant's or stream's token, or a missing signature is refused (`ValidationFailed`) and nothing is recorded. A genuine token is still intersected with the current state, so a retraction or review while the card was open is still not acknowledged.
- **No new state:** no table, session entry, token store or framework. Both service calls now take `secret` (CP6.2 passes `AuthSettings.secret()`). A token never expires: replaying a genuine token acknowledges only what it presented, which is the intended semantics.
- **Limitation:** rotating `DISKI9_APP_SECRET_KEY` invalidates tokens of cards open at that moment; their acknowledgement is refused and the card reappears with a fresh token (no loss, no repetition after acknowledgement).

**2. Badge eligibility (report wording corrected; behaviour unchanged).** The completion report listed "not counted toward a championship, awaiting championship assignment, zero points" as never qualifying; that applies to the **points** section only. Confirmed in code and now tested:
- badges and levels come from `achievements._rounds` and `level_for` unchanged: competitive latest publication, entry ranked, independent of championship membership, assignment and points (Phase 7 D-2);
- only the points section requires positive championship points in a round counted toward a championship;
- practice, void and refunded (all-void) entries stay excluded by the existing rules.
- Tests: `test_badges_and_levels_do_not_depend_on_points_or_championship_assignment` (unit: a round with no points section still celebrates every badge and the resulting promotion) and `test_badges_do_not_depend_on_championship_assignment_or_points` (PostgreSQL: a final round awaiting championship assignment celebrates its badges with no points section; once the earlier round is final it is counted and its points are celebrated). With the synthetic test offers every badge implies a won bucket and therefore a recovery, so the zero-point case is covered by the unit test (shown: a Foundation-only win returns 110 points at rank 6).

**3. Migration and regression evidence.**
- **Existing privileges unchanged:** a disposable database's privilege matrix (`diski9_app`, `anon`, `authenticated` × SELECT, INSERT, UPDATE, DELETE, TRUNCATE, plus row-level security) on every `app` table at `app_0010` and after `app_0011`: 45 → 46 tables, the only new one `celebration_acks`, **no difference on any existing table**. `celebration_acks`: SELECT, INSERT, UPDATE for `diski9_app`; no DELETE or TRUNCATE; nothing for the browser roles. `MERGE_ONLY` contains only the new table, so `schema.PROJECTION` for existing tables is unchanged.
- **Backup and recovery:** the competition-database backup is a whole-database `pg_dump --format=custom --no-owner` (`docs/operations_hosting.md`; recorded by `backup record --kind postgres`), with no table filter, so the table is included automatically. Verified on disposable databases: the dump lists the table, its data, primary key, foreign key, row-level security and policy; `pg_restore` into an empty database restored the row intact.
- **Regression totals corrected:** the CP6.1 run collected **265** tests (262 passed, 2 failed, 1 skipped), not 264. The 2 failures were the head-revision assertions in `test_backend_phase8_r2_migration.py`, updated in `02198fb`.
- **Migration suites after the update:** `test_backend_migrations.py`, `test_backend_upgrade_paths.py`, `test_backend_phase8_r2_migration.py`, `test_backend_a3_active.py`, `test_backend_supabase_db.py` and `test_backend_f2_backup.py`, with the CP6 unit tests: **76 passed, 1 skipped** (the existing check needing a real Supabase auth schema).

**Follow-up tests:** `tests/test_celebrations.py` 36 (28 + 8), `tests/backend/test_backend_cp6_celebrations.py` 19 (17 + 2), all passing.

### 15.85 CP6.1 formally accepted (owner, 1 Dec 2026)

Following independent GitHub review of `67c88189d8214ab948627fac1648b39488e27085`, the owner accepted CP6.1: the signed presentation token over existing HMAC infrastructure; participant, stream and presented-achievement binding; authoritative revalidation before acknowledgement; per-round badge acknowledgement; monotonic acknowledgement and concurrency safeguards; the migration, privilege, backup and recovery evidence; the corrected badge-eligibility documentation; and the reported focused results and limitations. No further CP6.1 refinement is required. Both CP6.1 commits (`02198fb`, `67c8818`) are preserved. CI 193 remains the accepted full CI baseline until CP6.3.

### 15.86 CP6.2 implementation: celebration card and application integration (1 Dec 2026; awaiting owner visual acceptance)

**Architecture.** Presentation and wiring only; no backend, migration or dependency change.
- `app/challenge/celebration_ui.py` (new): the card (`card`), the announcement, placement rules (`eligible`, `stream_for`), the page-session logic (`present`, `acknowledge`) and three callbacks (`register`). It renders the CP6.1 `Celebration` as returned and never calculates anything.
- `app/app.py`: the shell gains `cel-root` (the card container), `cel-state` (a **memory** store: the page session's check flag and the signed token) and `cel-live` (a polite live region).
- `app/challenge/callbacks.py`: registers the celebration callbacks.
- `assets/style.css`: the `.cel-*` rules and a `.sr-only` utility (existing tokens; the gold is `--lv-pro`). `assets/diski9.js`: Escape dismisses an open card.

**Presentation and timing.**
- **Where:** Home outside Portfolio Build (the primary place), then My Challenge, Leaderboard or Training Ground as the fallback. **Never** on Portfolio Build (Home's `builder` list mode, which includes its review and confirmation), the Match Lab or unknown pages. On an excluded page the card is not read (it stays pending); a card already open is hidden there (never removed, never acknowledged) and shows again on an eligible page.
- **When:** read once per page session (`pending`, one call) on the first eligible page; Home waits until its list mode is known, so it never flashes over Portfolio Build. No polling, no repeated queries.
- **Stream:** the participant's current competition stream, as the Current championship card chooses it without a current round: `development` where the server shows development rounds, otherwise `beta`. One stream per card; acknowledgement uses the same stream and the token is bound to it.
- **Layout:** desktop, a 340 px floating card top right below the navigation; mobile (≤ 720 px), a bottom panel 8 px from the edges (max 72 vh, scrolls internally if ever needed).

**Visual design (P8-CP6-UI).** A 76 px filled gold star (60 px on mobile; pure CSS, a clipped gradient with a soft glow, a brief pop-in); "Congratulations!" centred, 30 px (26 px mobile), 800 weight, gold; the subheading for the first applicable type (Championship Points Earned, Championship Milestone Reached, Level Promotion, New Badges Earned) and the round caption, centred. Supporting information is compact: the three metrics (Credits returned, Weekly rank with `=` for a shared rank, Points earned) side by side; "Also +N points from K earlier rounds"; new badge types once each as compact coloured chips with the existing icon and colour (no quantities); the existing level emblem; the milestone with the existing award icon, championship and authoritative points. Further types follow as small uppercase section headings in a fixed order (points, badges, level, milestones). Actions: "View in My Challenge" (gold) and "Dismiss", 40 px high; a close button (32 px).

**Confetti and accessibility.** One animation per card: 30 CSS pieces, 1.5 s, inside the card, `pointer-events: none`, `aria-hidden`; under `prefers-reduced-motion` the confetti is not displayed and the card, star and note do not animate. The card is a non-modal dialog (`role="dialog"`, `aria-modal="false"`, labelled by its heading); a polite live region announces a one-line summary; focus is never moved; Escape and both buttons dismiss. No sound, no dependency.

**Acknowledgement.**
- Dismiss, the close button, Escape and View in My Challenge all call `celebrations.acknowledge` with the signed token exactly as issued (held in the page's memory store); the application secret comes from `AuthSettings.secret()` on the server only. View in My Challenge navigates after the acknowledgement.
- Displaying acknowledges nothing; a refresh before acknowledgement shows the card again (a new page session); after a successful acknowledgement nothing repeats on reload, in a new session or on another device. Achievements newly available but not in the token stay pending (CP6.1).
- A failed acknowledgement is never reported as success: the card closes for this page session and a short note says it could not be saved and will appear again (the polite region says the same).
- The participant always comes from the server-side principal. Sign-out, sign-in and account change are full page loads, so the memory store (and any token) is discarded; a token is bound to its participant in any case.
- Any failure while checking shows no card and never affects the rest of the page.

**Decisions taken without explicit owner guidance (for review).**
1. **Match Lab excluded** from the fallback pages (research must not be obstructed); fallback = My Challenge, Leaderboard, Training Ground.
2. **Home during an open challenge is Portfolio Build** (the challenge list is Home's content while entries are accepted), so the card does not show on Home then; it shows on the fallback pages. Between results publication and the next opening (normally Tuesday to Friday), Home shows it.
3. **Stream rule** as the Current championship card (development where shown, otherwise beta); Official will follow the official scheduling work.
4. **A close (×) button** in addition to Dismiss (same acknowledgement), and Escape.
5. **Failure handling:** the card closes for the page session with an honest note rather than staying open for retries.
6. **Gold primary action** ("View in My Challenge") to match the celebration theme; the star is CSS (no new icon).

**Tests.**
- `tests/test_cp6_celebration_ui.py` (27): every card type and combination, shared rank, several unseen rounds, chips once without quantities, accessibility attributes, styles (pointer events, reduced motion, mobile placement) and Escape; placement rules; once-per-page-session presentation, excluded pages leaving it pending, the fallback, guests, nothing qualifying, a failing check, Dismiss acknowledging the echoed token, an honest failed acknowledgement, no token.
- `tests/backend/test_backend_cp6_celebration_browser.py` (1 journey, Chromium): the real app over a disposable database seeded through the real services (synthetic results; `tests/backend/cp6_browser_helpers.py`), real onboarded accounts and real application sessions (mock identity provider). Guests and an account with nothing new see no card; all four types at 1280, 768 and 390 px (no horizontal overflow, inside the viewport, below the navigation on desktop, at the bottom on mobile, confetti `pointer-events: none`); points and badges, badge-only, level and milestone cards; reduced motion (no confetti, no animation); navigation usable while open; refresh before acknowledgement, Dismiss, no repeat after reload or on another device; Match Lab first then Leaderboard, View in My Challenge navigating and acknowledging; Escape; focus not stolen; account change isolation. No page errors.
- **Measured card height** with all four types (three rounds, six badge types, a promotion, two milestones): 602 px at 1280 and 768, 559 px at 390 × 844 (fits without scrolling).

**Screenshots (actual implemented UI, synthetic results)** in `docs/architecture/cp6_design/`: `cp6_home_desktop_all_four_1280.png`, `cp6_home_mobile_points_badges_390.png`, `cp6_card_points_badges_1280.png`, `cp6_card_badge_only_1280.png`, `cp6_card_level_1280.png`, `cp6_card_milestone_1280.png`, `cp6_card_all_four_1280.png`, `cp6_all_four_768.png`, `cp6_all_four_390.png`.

**Regression.** The full non-backend test suite plus the CP6, achievements, CP5 milestones, F2 integration and authentication web suites: **1,981 passed** (0 failed, 0 skipped). Repository-wide `ruff check .` and `ruff format --check .` pass.

**Limitations.** Portfolio Build suppression (Home's builder mode) is verified by the placement rule and its unit tests, not in the browser journey (the journey has no open challenge). A failed acknowledgement is verified at the integration level (unit), not in the browser.

### 15.87 CP6.2 visual approval and single-milestone refinement (owner, 1 Dec 2026; awaiting final CP6.2 acceptance)

**Owner visual approval.** The owner approved the CP6.2 design: the large gold star and glow, the prominent "Congratulations!", the compact supporting information, the badge chips without quantities, desktop and mobile positioning, the buttons and dismissal controls, and the consolidated presentation. All six implementation decisions disclosed in §15.86 are accepted.

**Refinement: one milestone displayed.** When several milestones are pending, the card shows one: the **highest newly reached milestone**; on equal levels, the **most recent championship**. The service already lists only new milestones, in authoritative championship order (`ORDER BY c.ordinal`, oldest first), and each entry is the highest milestone newly reached in that championship, so a previously acknowledged milestone is never displayed. `celebration_ui.shown_milestone` picks the last entry of the highest level. Applied to the milestone-only and consolidated cards; the announcement names only the displayed milestone.
- **Presentation only:** no query, service, threshold, standings, reward or persistence change. The signed token still contains every pending milestone, so one acknowledgement records all of them and the suppressed ones are never celebrated later (verified in the browser: one milestone row shown, Dismiss, reload, no card; the stored acknowledgement holds both championships' milestones).
- **Nothing else changed.** All-four card height is now 560 px at 1280 and 768, 518 px at 390.
- **Tests:** `test_cp6_celebration_ui.py` 31 (4 new: a single milestone, different levels across championships, equal levels choose the most recent, the announcement; the consolidated test asserts one milestone row); the browser journey adds the milestone-only acknowledgement check. CP6 focused run: **87 passed** (31 UI, 1 browser journey, 19 PostgreSQL, 36 unit).
- **Updated screenshots:** `cp6_card_milestone_1280.png`, `cp6_card_all_four_1280.png`, `cp6_home_desktop_all_four_1280.png`, `cp6_all_four_768.png`, `cp6_all_four_390.png`.

**CP6.3 preparation (owner):** include a real signed-in browser check of celebration suppression during an open Portfolio Build workflow (review and confirmation where practical).

