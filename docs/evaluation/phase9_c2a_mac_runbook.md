# CP9.5-C2a: first live investigation on the owner's Mac (runbook)

This runbook takes you through **preflight only**, which makes no provider call and changes nothing.
The single live investigation (step 9) runs only after the owner has reviewed the preflight output
and approved it separately.

The runner is `python -m diski9.research_eval.c2a` (`src/diski9/research_eval/c2a.py`). It drives
the production research path with the accepted investigation settings:

- `gpt-6.2-sol`, Responses API, Standard tier, `store=false`, the model's default reasoning;
- strict structured output;
- 12 searches, 6,000 output tokens (reasoning included), 180 s, medium search context;
- no retries and no fallback.

None of these can be changed from the runner.

**Prerequisites (separately approved):**

- `docs/evaluation/phase9_c2a_appdb_migration_runbook.md`: the local application database backed up and migrated to `app_0014`;
- `docs/evaluation/phase9_c2a_football_eval_runbook.md`: the isolated football evaluation store, refreshed, with Goal Model 1.1 baselines.

Placeholders in angle brackets (`<...>`) are values you fill in. Nothing below prints your OpenAI
key or database password.

## 0. Make the code available on the Mac

The C2a runner is in local commits that have not been pushed (see the preparation report). Use one
of the following, once the owner has approved it.

**Option A: authorised push (recommended).**

- Claude pushes the existing local commits to `feature/phase-9-lucy` as a fast-forward.
- The newest commit message carries `[skip ci]`, so the push starts no CI run.
- On the Mac you then run step 1.

**Option B: Git bundle (no push).**

- Claude creates `c2a-prep.bundle`, containing the commits after `323704b`, and sends it to you.
- On the Mac, in your checkout:

```bash
git fetch <path-to>/c2a-prep.bundle feature/phase-9-lucy:feature/phase-9-lucy-c2a
```

```bash
git switch feature/phase-9-lucy-c2a
```

## 1. Repository, branch and working tree

```bash
cd <your Diski 9 checkout>
```

```bash
git fetch origin feature/phase-9-lucy
```

```bash
git switch feature/phase-9-lucy && git pull --ff-only
```

```bash
git log --oneline -1 && git status --short
```

**Expected:** the C2a preparation commit is at the top, and the status shows nothing (a clean
tree). If `git status` lists changes, stop and report them; do not discard anything.

## 2. Python environment (includes the OpenAI SDK; no request is made)

```bash
uv sync --extra server --extra lucy
```

## 3. Point the runner at your existing local data (read-only for the football store)

```bash
export DISKI9_DATABASE_URL="sqlite:///$HOME/Diski9-Phase9-eval/football/diski9-phase9-eval.sqlite"
```

```bash
export DISKI9_APP_DATABASE_URL="postgresql+psycopg://<user>:<password>@127.0.0.1:5432/<database>"
```

```bash
export DISKI9_APP_ENVIRONMENT=development
```

- **The football store** is the isolated evaluation copy from runbook 2, never the original
  `~/Desktop/diski9/data/diski9.sqlite`. The runner opens it read-only.
- **Load only the application database URL** from the main checkout's `.env`, as in runbook 1,
  step 0.
- **The application database** must be your normal local application database, which holds the
  research usage ledger. It must not be a `*_test` database or a test environment; the runner
  refuses both.
- **If PostgreSQL runs in Docker**, start it the usual way first (for example `docker compose up -d`).

## 4. Migration state (read-only check)

```bash
uv run diski9 app-db current
```

- **`app_0013` or `app_0014`:** fine. The research ledger exists, and nothing needs migrating.
- **Below `app_0013`: stop, run no migration and report it.** The safe path, for a separate decision
  with Claude:
  1. back up first with `pg_dump`;
  2. upgrade your **local** database only, with `uv run diski9 app-db upgrade --revision app_0013`
     (or to head, `app_0014`, which CI has tested);
  3. never upgrade a shared, staging, hosted or production database.

## 5. Choose the owner identity (read-only)

```bash
uv run python -m diski9.research_eval.c2a owners
```

Note **your** `user_id`. The investigation and its ledger rows belong to that user.

## 6. Candidate fixtures (read-only; no API-Football request)

```bash
uv run python -m diski9.research_eval.c2a candidates
```

This lists upcoming **State A Premier League** fixtures from your stored data. Each entry shows its
kickoff, the Goal Model 1.1 baseline estimated goals and its provenance stamp. No prices are shown.

**If the list is empty, stop.** Your stored data has no Goal Model 1.1 baselines.

**A non-empty list does not prove the data is fresh.** State A checks model provenance, not how
recent the results are. Freshness is verified in runbook 2, step 10.

## 7. Provider-side position (read from the OpenAI dashboard yourself)

In the OpenAI project `Diski9-Lucy`, note:

- **month-to-date spend**, which includes any feasibility-spike spend this month;
- **the project spend limit**, and whether **"Enforce a hard limit"** is switched on.

The runner records the figures you enter and checks that month-to-date spend plus the US$0.60
reservation fits within the limit. It cannot read the dashboard itself, so the figures are your
statement.

## 8. Preflight (no provider call, no database write)

First clear any provider settings in this terminal that could redirect requests or select
another organisation or project. The runner refuses if any of them is set.

```bash
unset OPENAI_BASE_URL OPENAI_ORG_ID OPENAI_PROJECT_ID
```

```bash
LUCY_RESEARCH_ENABLED=1 LUCY_MONTHLY_BUDGET_USD=<owner-approved ceiling, e.g. 10> \
uv run python -m diski9.research_eval.c2a preflight \
  --owner-user-id <user_id> --fixture-id <fixture_id> \
  --approved-reservation-usd 0.60 \
  --provider-month-to-date-usd <from step 7> --provider-limit-usd <from step 7> \
  --credentials-file ~/.config/diski9/lucy-spike.env
```

- **Credentials:** the named file is the **only** source. The runner reads only `OPENAI_API_KEY`
  from it, and the file must be `0600` and outside any Git worktree. An already-exported
  `OPENAI_API_KEY` is ignored, and a missing file or key is refused (there is no fallback). The key
  is never printed.
- **Fingerprint:** the preflight shows a short `credential_fingerprint` (`sha256:` plus 12
  characters). The run checks that the provider client holds the key with that same fingerprint,
  and records both in the report. The fingerprint confirms consistency only; it does not verify
  which project owns the key.
- **Ceiling:** `LUCY_MONTHLY_BUDGET_USD` must be set explicitly. The built-in US$50 default is
  never used by this runner.
- **Cumulative C2 programme budget:** the preflight also reports C2 programme spending since the
  fixed start (6 Dec 2026, 00:00 SAST), across months and across C2a and C2b. It refuses if that
  total plus the US$0.60 reservation would pass the **US$8 review threshold** or the **US$10
  programme ceiling**. The start date is fixed in the code and cannot be changed by a run option.
- **Output:** a JSON report with every check (`OK` or failed), the exact configuration and versions,
  the fixture and its baseline, your application ledger position and the C2 programme position. Exit code 0 means ready;
  2 means not ready.
- **Send the full preflight output to Claude.** It contains no key and no database password. Then
  **stop**.

## 9. The single live investigation (only after separate owner approval)

```bash
LUCY_RESEARCH_ENABLED=1 LUCY_MONTHLY_BUDGET_USD=<same ceiling> \
uv run python -m diski9.research_eval.c2a run \
  --owner-user-id <user_id> --fixture-id <fixture_id> \
  --confirm "<Home team> v <Away team>" \
  --approved-reservation-usd 0.60 \
  --provider-month-to-date-usd <same> --provider-limit-usd <same> \
  --credentials-file ~/.config/diski9/lucy-spike.env --out-dir c2a-output
```

What the run does:

- repeats every preflight check and refuses unless all pass;
- requires the exact `Home v Away` confirmation;
- makes **one** request, with no retry;
- refuses if the provider configuration or the client's credential fingerprint differs from the
  preflight;
- writes `c2a-output/c2a-fixture<id>.json` (with the complete sealed record) and `.md`. Both
  include the deterministic analytics: original and adjusted estimated goals, and probabilities and
  fair odds for home, draw, away, BTTS Yes/No and Over/Under 2.5. They also include the C2 programme
  position before and after the run;
- leaves `c2a-output/c2a-single-run.lock`, which blocks any further run from that directory, even
  if this one fails;
- applies nothing to Your View, selections or portfolios, and produces no market comparison.

**Send both report files to Claude for review, then stop.** Do not delete the lock file unless
another investigation is separately authorised.
