# CP9.5-C2a: first live investigation on the owner's Mac (runbook)

This runbook covers the **preflight**, which makes no provider call and changes nothing.

- **The live investigation (step 9)** runs only after the owner has reviewed the preflight output
  and approved the run separately.
- **Fingerprint safeguard:** the run should not go ahead until the cross-execution check in step 9
  is in place (refinement R4, proposed and not yet implemented).

The runner is `python -m diski9.research_eval.c2a` (`src/diski9/research_eval/c2a.py`). It drives
the production research path with the accepted investigation settings, none of which the runner can
change:

- `gpt-6.2-sol`, Responses API, Standard tier, `store=false`, the model's default reasoning;
- strict structured output;
- 12 searches, 6,000 output tokens (reasoning included), 180 s, medium search context;
- no retries and no fallback.

**Prerequisites, each separately approved and completed:**

- `docs/evaluation/phase9_c2a_appdb_migration_runbook.md`: the local application database backed
  up and migrated to `app_0014`, with the `diski9_research` role in place, and the authoritative
  ledger identity recorded (its step 13).
- `docs/evaluation/phase9_c2a_football_eval_runbook.md`: the isolated football evaluation store,
  refreshed, with Goal Model 1.1 baselines, sealed read-only and verified.

Placeholders in angle brackets (`<...>`) are values you fill in. Nothing below prints your OpenAI
key or database password. **No comments inside command blocks** (zsh).

## 0. Repository position

- **The code is already on the remote.** The runner and its accepted refinements were pushed at
  **`831afc7`** on `feature/phase-9-lucy` (P9-CP95C2A-REFINE-ACCEPT). No CI workflow ran, since
  every commit carries `[skip ci]`.
- **Execution environment:** your existing Phase 9 worktree, `~/Desktop/diski9-p9`. The main
  checkout is not used.
- **Superseded:** earlier versions of this runbook offered an "authorised push" or a Git bundle,
  for when the runner existed only in unpushed commits. Both options are obsolete and have been
  removed.

## 1. Repository, branch, working tree and environment

```bash
set -o pipefail && cd ~/Desktop/diski9-p9 && git status --short
```

**Expected:** empty. If anything is listed, stop. Do not discard anything.

```bash
git fetch origin feature/phase-9-lucy && git merge --ff-only origin/feature/phase-9-lucy && git log --oneline -1 && git rev-parse --abbrev-ref HEAD && git status --short
```

**Expected:** `831afc7 …` (or a later, separately approved commit), branch `feature/phase-9-lucy`,
and an empty status.

```bash
uv sync --extra server --extra lucy --frozen
```

## 2. Point the runner at the evaluation data

```bash
unset OPENAI_API_KEY OPENAI_BASE_URL OPENAI_ORG_ID OPENAI_PROJECT_ID DISKI9_API_FOOTBALL_KEY
```

```bash
export DISKI9_DATABASE_URL="sqlite:///$HOME/Diski9-Phase9-eval/football/diski9-phase9-eval.sqlite"
```

```bash
export DISKI9_APP_DATABASE_URL="$(grep -E '^DISKI9_APP_DATABASE_URL=' "$HOME/Desktop/diski9/.env" | tail -n 1 | cut -d= -f2- | sed -E "s/^[\"']//; s/[\"']\$//")" && export DISKI9_APP_ENVIRONMENT=development
```

- **The football store** is the sealed evaluation copy from runbook 2, never the original
  `~/Desktop/diski9/data/diski9.sqlite`. The runner opens it read-only.
- **Only the application database URL** is loaded from the main checkout's `.env`. No API-Football
  key is loaded.
- **The application database** is the one migrated in runbook 1. The runner refuses a `*_test`
  database or a test environment.

## 3. Migration state and ledger identity (read-only)

```bash
uv run diski9 app-db current
```

**Expected:** `current app_0014; head app_0014`.

```bash
uv run python -c "import os; from sqlalchemy import create_engine, text; e=create_engine(os.environ['DISKI9_APP_DATABASE_URL']); c=e.connect(); print(c.execute(text(\"SELECT system_identifier || ' / ' || current_database() FROM pg_control_system()\")).scalar()); c.close()"
```

**Expected:** exactly the ledger identity recorded in runbook 1, step 13. If it differs, **stop**:
you are pointing at another database, and the cumulative programme position would not be the
authoritative one (D1).

## 4. Owner identity (read-only)

```bash
uv run python -m diski9.research_eval.c2a owners
```

Note **your** `user_id`.

## 5. Freshness and fixture eligibility (read-only; no API-Football request)

Run **runbook 2, step 13**, in this session. It checks that the sealed store is unchanged, that
underlying results remain adequate for the chosen fixture's teams, and that the fixture is still
State A with a future kickoff.

```bash
uv run python -m diski9.research_eval.c2a candidates
```

- **If the list is empty, stop.**
- **A State A listing proves calculation freshness and provenance, not current results.** Data
  freshness comes only from runbook 2, steps 10 and 13 (P9-FRESHNESS-DISTINCTION).

## 6. Choose the fixture (owner, with Claude)

Use the criteria in runbook 2, step 12. Note the `fixture_id`, the exact `Home v Away` names and the
stamp.

## 7. Provider-side position (read from the OpenAI dashboard yourself)

In the OpenAI project `Diski9-Lucy`, note **whatever the dashboard actually shows**:

- month-to-date spend, which includes any spike spending this month;
- any configured project budget or spending limit, and what the dashboard says happens when it is
  reached.

**Do not assume a particular control exists.** In particular, do not assume a setting named
"Enforce a hard limit", or that a configured budget guarantees a hard cutoff. Record the exact
wording you see. Claude will review it with you during preflight.

**Four different things, kept separate:**

| What | Where it lives | What it does |
|---|---|---|
| Application-side refusal thresholds | The runner and research service | Refuse locally: the explicit US$10 ceiling, the cumulative US$8 review threshold and the US$10 programme ceiling |
| Programme authorisation | The owner | Which investigations may run at all (currently: none until separately approved) |
| Reservation | The research ledger | US$0.60 reserved per investigation; **not** a guaranteed maximum charge |
| Actual provider billing | OpenAI | Whatever OpenAI charges, and whatever controls the dashboard actually offers |

The runner records the figures you enter. It checks that month-to-date spend plus the reservation
fits within the limit you state. It **cannot** read or verify the dashboard.

## 8. Preflight (no provider call, no database write)

```bash
unset OPENAI_BASE_URL OPENAI_ORG_ID OPENAI_PROJECT_ID
```

```bash
LUCY_RESEARCH_ENABLED=1 LUCY_MONTHLY_BUDGET_USD=10 \
uv run python -m diski9.research_eval.c2a preflight \
  --owner-user-id <user_id> --fixture-id <fixture_id> \
  --approved-reservation-usd 0.60 \
  --provider-month-to-date-usd <from step 7> --provider-limit-usd <from step 7> \
  --credentials-file ~/.config/diski9/lucy-spike.env | tee "$HOME/Diski9-Phase9-eval/preflight-reviewed.json"
```

- **Credentials:** the named file is the **only** source. It must be `0600` and outside any Git
  worktree. An exported key is ignored, and a missing file or key is refused.
- **Ceiling:** `LUCY_MONTHLY_BUDGET_USD=10` is the explicit C2 ceiling. The US$50 default is never
  used implicitly.
- **Cumulative programme:** refuses if C2 spending since 6 Dec 2026 00:00 SAST, plus US$0.60, would
  pass US$8 or US$10.
- **Exit code:** 0 means ready; 2 means not ready.

**Check in the output:**

| Field | Required value |
|---|---|
| every check | `OK` |
| `research_database_role` | **`diski9_research`**. If it says `connecting user (local owner)`, **stop**: the least-privilege role is missing (D2). |
| `credential_fingerprint` | `sha256:` plus 12 characters. **Write it down.** It is the fingerprint the run must match (step 9). |
| `fixture` | your chosen fixture: State A, Goal Model 1.1, the expected stamp, kickoff in the future |
| `c2_programme_before` | cumulative US$0.00, with the fixed programme start |

**Send the full preflight output to Claude.** It contains no key and no password. Then **stop**.

## 9. The single live investigation (only after separate owner approval)

### Cross-execution fingerprint: current status

**Requirement (P9-CP95C2A-REFINE-ACCEPT):** the credential fingerprint from the **preflight you
reviewed** must match the credential used for the investigation **before** the request is sent.

**What the runner enforces today:** `run` builds a **new** preflight within the same process. It
requires the provider client's own key to match **that** preflight's fingerprint, and the provider
configuration to equal the accepted setting.

**The gap:** nothing ties that new in-run preflight to the reviewed preflight from step 8. If the
credentials file changed between the two invocations, the run would use the new key consistently,
and nothing would compare it with what you reviewed. Comparing the two report files after the run
is too late, because the request would already have been sent.

**Proposed refinement R4** (small and contained; not implemented, awaiting approval):

- `run` gains a required `--expected-credential-fingerprint sha256:<12 hex>`, copied from the
  reviewed preflight.
- The run refuses **before** building the provider client if the in-run preflight's fingerprint
  differs.
- It refuses again **before** the request if the client's key fingerprint differs. Both values are
  recorded in the report.
- Optionally, `--expected-baseline-stamp` binds the reviewed fixture baseline in the same way.
- **Proposed R5:** `--expected-ledger-identity` binds the authoritative ledger (D1).
- Each comes with offline tests (matching, mismatched and missing values).

**Recommendation:** do not run step 9 until R4 is approved, implemented and reviewed.

### Command (shown for review; the R4 option applies once implemented)

```bash
LUCY_RESEARCH_ENABLED=1 LUCY_MONTHLY_BUDGET_USD=10 \
uv run python -m diski9.research_eval.c2a run \
  --owner-user-id <user_id> --fixture-id <fixture_id> \
  --confirm "<Home team> v <Away team>" \
  --approved-reservation-usd 0.60 \
  --provider-month-to-date-usd <same> --provider-limit-usd <same> \
  --credentials-file ~/.config/diski9/lucy-spike.env --out-dir c2a-output
```

**What the run does:**

- repeats every preflight check, and refuses unless all pass;
- requires the exact `Home v Away` confirmation;
- makes **one** request, with no retry;
- refuses if the provider configuration or the client's credential fingerprint differs from its
  in-run preflight (and, with R4, from the reviewed preflight);
- writes `c2a-output/c2a-fixture<id>.json`, including the complete sealed record, and `.md`. Both
  carry:
  - the deterministic analytics: original and adjusted estimated goals, and probabilities and fair
    odds for home, draw, away, BTTS Yes/No and Over/Under 2.5;
  - the C2 programme position before and after;
  - the fingerprints;
- leaves `c2a-output/c2a-single-run.lock`, which blocks a second run from that directory;
- applies nothing to Your View, selections or portfolios, and produces no market comparison.

**Send both report files to Claude for review, then stop.** Do not delete the lock file unless
another investigation is separately authorised.
