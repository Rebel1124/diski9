# Diski 9

Educational football analytics: a **Screener** and **The Match Lab** with transparent
model probabilities for Match Result, BTTS and Over/Under 2.5 (Engine 3.0, Goal
Model 1.0) and the **Diski 9 Weekly Challenge** functional prototype (nine picks in
three probability-balanced buckets, virtual credits only).

> We calculate the probabilities. You analyse the match. You make the call.

Source-of-truth specifications: *DISKI 9 Product Outline (Nov 2026)* and
*Statistical Screener Specification v1.2*.

## Status

* **Milestone 1** — project foundation and API-Football verification:
  [`docs/milestone1_api_football_verification.md`](docs/milestone1_api_football_verification.md)
* **Milestone 2** — SQLite schema (SQLAlchemy Core + Alembic), idempotent historical
  results ingestion, on-demand pre-match odds collection, median consensus odds:
  [`docs/milestone2_report.md`](docs/milestone2_report.md)
* **Milestone 3** — Statistical Screener engine (spec v1.2), approved home grounds,
  screener cache, odds monitoring trial: [`docs/milestone3_report.md`](docs/milestone3_report.md)
* **Milestone 4** — Plotly Dash Statistical Screener, official standings, implied
  probabilities, historical sanity check: [`docs/milestone4_report.md`](docs/milestone4_report.md)
* **Setup fix and Form Score scale (0–5):** [`docs/setup_fix_and_scale_change.md`](docs/setup_fix_and_scale_change.md)
* **Milestone 5** — simplified Screener, new Diski Form Score, current-season goals
  indicators, stale odds display: [`docs/milestone5_report.md`](docs/milestone5_report.md)
* **Milestone 5.1** — UI refinements, market-implied 1X2 summary, Form Score and
  market-implied goals research (offline; scripts in `scripts/research_*.py`, which
  need the dev dependencies numpy and scipy installed by `uv sync`):
  [`docs/milestone5_1_report.md`](docs/milestone5_1_report.md)
* **Milestone 5.2** — statistical model research and validation (offline; no
  production change): [`docs/milestone5_2_product_recommendations.md`](docs/milestone5_2_product_recommendations.md),
  with the [baseline and reproduction guide](docs/milestone5_2_baseline.md) and reports on the
  [Form Score](docs/milestone5_2_form_score_research.md),
  [goal models](docs/milestone5_2_goal_model_research.md) and
  [BTTS / Over-Under](docs/milestone5_2_goals_market_research.md)
* **Milestone 5.3** — Diski Form Score Model D (engine 2.1.0), BTTS / Over-Under shown as
  records, league baseline and market-implied probabilities:
  [`docs/milestone5_3_report.md`](docs/milestone5_3_report.md)
* **Engine 2.4.0** — Match Result Form Score from the last eight current-season matches
  (normalised for shorter windows), current-season league average, display-only venue
  context: [`docs/form_current_season.md`](docs/form_current_season.md)
* **Form Score retired from active use (13 Dec 2026, CP9.6 option D-1)** — the Diski Form
  Score, the league-average score, the venue score and the form difference are no longer
  shown in the Match Lab or given to Lucy ("Recent results" with streaks replaces them).
  The engine still calculates them as dormant legacy data (no engine version change).
* **Research: unified goal-distribution model** (estimated goals → 1X2, BTTS,
  Over/Under 2.5; research only, not in the app):
  [`docs/goal_distribution_research.md`](docs/goal_distribution_research.md), with
  [cross-league validation](docs/goal_model_crossleague_validation.md) (La Liga, Ligue 1,
  Bundesliga, Serie A, Champions League, Europa League)
* **Engine 3.0 and The Match Lab** — Goal Model 1.0 estimated goals and probabilities
  for eight domestic leagues, The Match Lab (baseline, context, checklist, your own
  adjustments), pre-kickoff forecast snapshots and monthly monitoring:
  [`docs/engine3_match_lab.md`](docs/engine3_match_lab.md); methodology:
  [`docs/methodology.md`](docs/methodology.md); UI refinement (filter card, market
  dropdown, interactive factors, consolidated adjustments):
  [`docs/ui_refinement_engine3.md`](docs/ui_refinement_engine3.md)
* **Model vs market edge and EV**:
  * Screener rankings by probability edge and by expected value
  * a full model vs market table for each match
  * The Match Lab's "Your value check" with an EV explainer
  * details: section 9 of [`docs/methodology.md`](docs/methodology.md)
* **Phase 5A: odds for all eight leagues (v3.2.0)**:
  * pre-match odds are collected for every Goal Model 1.0 league
  * what is available depends on provider coverage and quote freshness; the PSL
    and PSL 1st Division currently have no qualifying odds
  * `odds-coverage` reports availability per league and market
  * details: [`docs/odds_coverage_phase5a.md`](docs/odds_coverage_phase5a.md)

* **Weekly Challenge functional prototype (v4.0.0)**:
  * the Weekly Challenge, My Challenge and Leaderboards pages, integrated with the
    Match Lab, on the Phase 6A engines (strict 4/3/2 portfolios, 40/30/20/10
    virtual credits, exact eight-state payouts, `points-150-75-v2` scoring)
  * an accepted **prototype**: portfolios are kept in the browser session only;
    leaderboards use demonstration data; there are no accounts, no permanent
    portfolios and no automated settlement yet
  * release notes: [`docs/releases/v4.0.0.md`](docs/releases/v4.0.0.md); history:
    [`CHANGELOG.md`](CHANGELOG.md)

* **Competition backend and persistence (v4.1.0, development milestone)**:
  * PostgreSQL application database with migrations; Supabase Auth accounts,
    public usernames, server-side sessions and permissions:
    [`docs/backend.md`](docs/backend.md), [`docs/authentication.md`](docs/authentication.md)
  * persistent rounds with immutable published snapshots, saved drafts and Your
    View, confirmation, replacement, withdrawal and re-entry with immutable
    history, server-enforced deadlines and the most recent locked entry
  * a **development milestone**, run locally; not production-ready and not
    deployed publicly
  * release notes: [`docs/releases/v4.1.0.md`](docs/releases/v4.1.0.md)

* **Settlement, voids and corrections (v4.2.0, development milestone)**:
  * result evidence, settlement under the approved `settle/v1` policy, voids,
    round invalidation, audited corrections, finalisation and owner-only reopening
  * operator commands that verify the operator's password:
    [`docs/operator_settlement_cli.md`](docs/operator_settlement_cli.md)
  * the participant's own results on My Challenge
  * a **development milestone**, run locally; not production-ready and not
    deployed publicly
  * release notes: [`docs/releases/v4.2.0.md`](docs/releases/v4.2.0.md)

Not yet built (Phase 6C.5 onwards): live leaderboards and championship scoring,
administration and automated scheduling, and public deployment.

## Getting started on a new computer

Requirements: Python 3.12 (uv installs it if needed), [uv](https://docs.astral.sh/uv/),
git, and an API-Football Pro key.

### 1. Install

```bash
git clone https://github.com/Rebel1124/diski9.git
cd diski9
git checkout claude/gifted-newton-h6o5hk
uv sync
```

### 2. Add your API key

```bash
cp .env.example .env
```

Edit `.env` and set `DISKI9_API_FOOTBALL_KEY=<your key>`. The file is
git-ignored; never commit it. (In Claude Code Cloud the key is injected by the
network proxy instead, so leave it unset there.)

### 3. First-time setup (one command)

```bash
uv run diski9 setup --with-odds
```

This applies the migrations, then, in order:

1. competitions and seasons (the foreign-key parents of fixtures), bookmakers
2. teams and venues for every competition-season
3. fixtures and results for **2023–2026** in the EPL, Championship, PSL and
   PSL 1st Division, and **2025–2026** in La Liga, Ligue 1, Bundesliga and Serie A
4. venue classification and a check that every required season loaded
5. official standings, current odds (`--with-odds`)
6. the Screener cache, calculated **only** if step 4 passed

It takes about a minute and roughly 75 API requests. It is safe to re-run:
completed historical seasons are skipped (only the current season is
re-fetched), everything is upserted, and an interrupted setup resumes where it
stopped. `--force` re-fetches every season.

**Upgrading an existing installation to Engine 3.0:** run the same command,
`uv run diski9 setup --with-odds`. It applies the new migration (forecast
snapshots), skips the historical seasons you already have and backfills only the four
new leagues (about 45 requests).

### 4. Launch the Screener

```bash
uv run diski9 serve
```

Open http://127.0.0.1:8050. Options: `--port 8060`, `--tz Europe/London`
(the default display time zone is Africa/Johannesburg).

### 5. Routine refresh (after new matches)

```bash
uv run diski9 refresh-data --with-odds
```

Incremental: current-season fixtures, official standings, current odds and the
Screener cache (about 10 requests). It never repeats the historical backfill,
and it refuses with a clear message if `setup` has not completed. Without
`--with-odds`, consensus odds expire 24 hours after the last odds collection.

Restart `serve` (or wait up to 5 minutes) for the app to show refreshed data.

### Methodology (Engine 3.0, Goal Model 1.0)

* **Estimated goals** for each team come from this season's league goals scored and
  conceded, venue-normalised against the league's home and away scoring, with
  strength smoothing `k_s` = 12, goal tempo smoothing `k_t` = 96 and a previous-season
  league-average prior `m0` = 30 (fixed for the season, shared by all leagues).
* **Probabilities** for all seven outcomes come from two independent Poisson goal
  distributions, so the three markets always agree.
* **Context** (Form Score, recent records, head-to-head, league positions) is shown in
  The Match Lab and never changes the model. **Bookmaker odds** are a separate
  comparison and never a model input. **UEFA** competitions get no model probabilities.
* **Model vs market** (downstream, never a model input):
  * market probability removes the bookmaker margin proportionally
  * edge = model − market, in percentage points
  * EV = probability × consensus odds − 1
  * the Screener can rank by edge or EV (fresh prices only, model baseline)
  * The Match Lab's value check uses your adjusted probability
  * see section 9 of the methodology
* **Forecast snapshots** record the official pre-kickoff baseline (insert-only);
  `uv run diski9 model-report` evaluates them monthly against the league baseline.

Full details: [`docs/methodology.md`](docs/methodology.md),
[`docs/model_changelog.md`](docs/model_changelog.md) and
[`docs/engine3_match_lab.md`](docs/engine3_match_lab.md). Results from older engine
versions are never shown; rebuild them locally with `uv run diski9 screener-refresh`
(no API requests).

## Stack

Python 3.12 · uv · httpx · pydantic-settings · SQLite · SQLAlchemy Core · Alembic · Plotly Dash · pytest · ruff.

## Development

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

### Other commands

```bash
uv run diski9 screener-show --direction home_win     # ranked view in the terminal
uv run diski9 model-report                           # monthly Goal Model monitoring
uv run diski9 collect-odds                           # odds for all eight leagues (~14 requests)
uv run diski9 odds-coverage                          # odds availability per league (no API)
uv run diski9 consensus --competition 39             # consensus odds
uv run diski9 quality-report                         # data-quality report
uv run diski9 ingest-fixtures --seasons 2026         # low-level: one competition-season job
uv run python scripts/historical_sanity_check.py     # point-in-time integrity check
uv run python scripts/compare_methodologies.py       # old vs new ranking comparison
```

The database lives at `data/diski9.sqlite` (git-ignored; `DISKI9_DATABASE_URL`
overrides). Bookmaker metadata, venue exceptions and approved home grounds are
edited in `config/`.

### Verifying the API

```bash
uv run python scripts/verify_api_football.py --budget 40
```

Writes a sanitised summary (no account details) to
`docs/api_verification_summary.json`. Uses ~22 quota requests.

## Layout

```
src/diski9/
  config.py                 settings from DISKI9_* env vars / .env
  leagues.py                supported competitions and seasons
  cli.py                    `diski9` command (on-demand jobs)
  workflow.py               first-time setup and incremental refresh
  db/                       schema (SQLAlchemy Core), types, engine, migrations helper
  ingestion/                reference data, fixtures/results, classification, quality checks
  odds/                     odds collection (price episodes), consensus, monitoring trial
  screener/                 Form Score, benchmarks, BTTS/OU indicators, ranking, cache, sanity check
  app/                      Dash app: data service (read-only), views, layout/callbacks, assets/style.css
  api_football/
    client.py               HTTP client: envelope, pagination, retries, quota guard
    ratelimit.py            rate-limit header parsing and client-side pacing
    errors.py               exception hierarchy
    markets.py              verified bet-id / outcome mapping, quote extraction
migrations/                 Alembic migrations
config/                     bookmakers.csv, neutral_venue_exceptions.csv, approved_home_grounds.csv
monitoring/odds_trial/      raw odds captures from the monitoring trial
scripts/verify_api_football.py
tests/                      offline tests (httpx.MockTransport) + trimmed real fixtures
docs/                       verification report and summary JSON
```

## Ground rules

* API-Football `/predictions` is blocked in the client and must not be used.
* Historical bookmaker odds are **not** backfilled. Only current/upcoming
  pre-match odds are collected, from the point collection starts.
* Statistical indicators are descriptive. Probability edges and EV are clearly
  labelled downstream comparisons with the market (no staking advice, never a model
  input).
