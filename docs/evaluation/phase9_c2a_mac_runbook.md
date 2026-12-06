# CP9.5-C2a: first live investigation on the owner's Mac (runbook)

This runbook covers the **preflight**, which makes no provider call and changes nothing.

- **The live investigation (step 9)** runs only after the owner has reviewed the preflight output
  and approved the run separately.
- **Bindings to the reviewed preflight:** `run` is tied to the preflight you review. It requires
  three values from that preflight: the credential fingerprint (R4), the authoritative ledger
  identity (R5) and the canonical baseline stamp. It also refuses unless research transactions
  actually run as `diski9_research` (R6). These were implemented at `89cb7dc` and await owner
  acceptance.

The runner is `python -m diski9.research_eval.c2a` (`src/diski9/research_eval/c2a.py`). It drives
the production research path with the accepted investigation settings, none of which the runner can
change:

- `gpt-6.2-sol`, Responses API, Standard tier, `store=false`, the model's default reasoning;
- strict structured output;
- 12 searches, 6,000 output tokens (reasoning included), 180 s, medium search context;
- no retries and no fallback.

**Prerequisites, each separately approved and completed:**

- `docs/evaluation/phase9_c2a_appdb_migration_runbook.md`: the isolated evaluation database
  `diski9_phase9`, restored from the verified backup of `diski9` and migrated to `app_0014`, with
  the `diski9_research` role in place, the Phase 9 connection file
  `~/.config/diski9/phase9-appdb.env`, and the authoritative ledger identity recorded (its
  step 13). The original `diski9` stays at `app_0006` and is untouched.
- `docs/evaluation/phase9_c2a_football_eval_runbook.md`: the isolated football evaluation store,
  refreshed, with Goal Model 1.1 baselines, sealed read-only and verified.

Placeholders in angle brackets (`<...>`) are values you fill in. Nothing below prints your OpenAI
key or database password. **No comments inside command blocks** (zsh).

## 0. Repository position

- **The code is on the remote.** The runner, its refinements (P9-CP95C2A-REFINE-ACCEPT) and the
  bindings R4, R5, R6 and the baseline stamp (implemented at `89cb7dc`, formally accepted as
  P9-CP95C2A-BIND-ACCEPT) were pushed to `feature/phase-9-lucy` on 6 Dec 2026, together with these
  runbooks. Use the current remote head of that branch.
- **Not yet run:** the integrated suite (expected collection 4,546). No CI workflow ran, since every
  commit carries `[skip ci]`.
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

**Expected:** the current remote head of `feature/phase-9-lucy`, which includes `89cb7dc` (check with
`git merge-base --is-ancestor 89cb7dc HEAD && echo BINDINGS-PRESENT`). Also branch
`feature/phase-9-lucy` and an empty status.

```bash
if [ -e .env ] || [ -L .env ]; then echo "STOP: a .env exists in the Phase 9 worktree (not printed, not changed)"; else echo "NO .env IN THE PHASE 9 WORKTREE"; fi
```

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
set -a && . "$HOME/.config/diski9/phase9-appdb.env" && set +a
```

- **The football store** is the sealed evaluation copy from runbook 2, never the original
  `~/Desktop/diski9/data/diski9.sqlite`. The runner opens it read-only.
- **Only the Phase 9 connection file** is loaded. It names `diski9_phase9`, never the original.
  No API-Football key is loaded.
- **The runner refuses** a `*_test` database or a test environment. It also refuses any ledger
  whose identity differs from the reviewed one.

## 3. Migration state and ledger identity (read-only)

```bash
uv run diski9 app-db current
```

**Expected:** `current app_0014; head app_0014`.

```bash
cat "$HOME/Diski9-Phase9-eval/appdb/post/ledger-identity.txt"
```

**Expected:** `pg:<cluster id>/diski9_phase9`.

The preflight (step 8) reads the identity independently, inside a research transaction. It must
print exactly this value under `values_for_run`. If the two differ, **stop**: you are pointing at
another database, and the cumulative programme position would not be the authoritative one.

## 4. Owner identity (read-only)

```bash
uv run python -m diski9.research_eval.c2a owners
```

Note **your** `user_id`.

## 5. Freshness and fixture eligibility (read-only; no API-Football request)

Run **runbook 2, step 13**, in this session. It checks four things:

- the sealed store is unchanged;
- `pre_run_check.py` exits `0` (or `3`, with every listed match confirmed) for the chosen fixture's
  two teams;
- the **manual comparison with the official Premier League results and fixture list** (latest
  completed match of each team present, the fixture's teams and kickoff confirmed);
- the fixture is still State A, with a future kickoff.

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
| `research role: transactions run as diski9_research (no owner or superuser fallback)` | `OK`. Otherwise the preflight is not ready (R6), and the ledger is not read. |
| `ledger: authoritative identity read from the research transaction` | `OK`, with `pg:<cluster id>/diski9_phase9` |
| `research_database_role` | `diski9_research` |
| `values_for_run` | three values to copy **exactly** into `run`: `--expected-credential-fingerprint` (`sha256:` plus 12 hex characters), `--expected-ledger-identity` (equal to runbook 1, step 13) and `--expected-baseline-stamp` (`1.1\|<fixture>\|<home>\|<away>`) |
| `fixture` | your chosen fixture: State A, Goal Model 1.1, the expected stamp, kickoff in the future |
| `c2_programme_before` | cumulative US$0.00, with the fixed programme start |

**Send the full preflight output to Claude.** It contains no key and no password. Then **stop**.

## 9. The single live investigation (only after separate owner approval)

### Bindings to the reviewed preflight (R4, R5, R6 and the baseline stamp)

`run` refuses unless every one of these holds. Missing or malformed values refuse **before
anything is loaded**. Every other failure refuses **before any provider request**, and nothing is
sent.

| Binding | Checked against | When |
|---|---|---|
| `--expected-credential-fingerprint` | the credential the in-run preflight resolved; then the provider client's own key | before the client is built; again immediately before the request (pre-send guard) |
| `--expected-ledger-identity` | the identity read inside a research transaction (cluster identifier and database name, not the URL) | in the in-run preflight; again immediately before the investigation |
| `--expected-baseline-stamp` | the in-run preflight's fixture stamp; a freshly read baseline (state A, the same Goal Model version and parameter hash, kickoff still in the future); the fixture and estimated goals in the outgoing request | before the client is built; immediately before the investigation; pre-send |
| Research role | every research transaction runs as `diski9_research`, not a superuser, with its ledger privileges and the owner's row-level-security setting | in the in-run preflight; again immediately before the investigation |

**What the baseline binding guarantees (exactly as implemented):**

- **The stamp's contents.** The canonical stamp is `Goal Model version | fixture id | home
  estimated goals | away estimated goals`, with the goals to two decimals. A `research.stamp/2`
  matchup marker is appended where the identity history starts late.
- **Guaranteed: numerical consistency with the reviewed preflight.** The run refuses unless all of
  these match the reviewed values:
  - the fixture identity;
  - the Goal Model version;
  - both estimated goals, to two decimals (and any matchup marker);
  - State A.
  These are checked at three points: the in-run preflight, a fresh read just before the
  investigation, and the outgoing request.
- **Guaranteed within the run:** the parameter hash and Goal Model version read immediately before
  the investigation must equal those of the in-run preflight.
- **Not guaranteed by the binding: forecast-record identity.**
  - A recalculation that produces the **same** rounded goals under the same model version gives an
    **identical stamp**, and passes. That covers, for example, recalculated cache rows, a
    different calculation time or cutoff, or changed inputs that round to the same goals.
  - The parameter hash is not part of the expected values, so it is not compared with the
    **reviewed** preflight. It is compared only within the run.
  - So a recalculation does not necessarily cause a refusal.
- **How forecast-record identity is covered in C2a, procedurally:**
  - The store is sealed read-only after the refresh.
  - Runbook 2, step 13 requires `STORE-UNCHANGED-SINCE-SEALING`, a checksum of the whole store, in
    the same session as the preflight and the run. An unchanged store cannot hold a recalculated
    baseline.
  - The run report records the in-run preflight's fixture facts (stamp, Goal Model version,
    parameter hash). Compare them with the reviewed preflight saved in
    `~/Diski9-Phase9-eval/preflight-reviewed.json`.
- **This is a recorded limitation, not a silent claim** (P9-CP95C2A-BIND-ACCEPT). Binding the
  parameter hash or cache-row identity to the reviewed preflight would be a further runner change,
  for separate decision.
- **A changed baseline is never substituted.** If the stamp differs, the run refuses, and a new
  owner-reviewed preflight is needed.

**What the fingerprint proves:** it shows the credential is consistent between the reviewed
preflight and the run. It does not independently prove which OpenAI project owns the key.

### Command

Copy the three values from the reviewed preflight's `values_for_run`:

```bash
LUCY_RESEARCH_ENABLED=1 LUCY_MONTHLY_BUDGET_USD=10 \
uv run python -m diski9.research_eval.c2a run \
  --owner-user-id <user_id> --fixture-id <fixture_id> \
  --confirm "<Home team> v <Away team>" \
  --approved-reservation-usd 0.60 \
  --provider-month-to-date-usd <same> --provider-limit-usd <same> \
  --credentials-file ~/.config/diski9/lucy-spike.env \
  --expected-credential-fingerprint <sha256:…> \
  --expected-ledger-identity <pg:…/diski9_phase9> \
  --expected-baseline-stamp "<1.1|fixture|home|away>" \
  --out-dir c2a-output
```

**What the run does:**

- repeats every preflight check, and refuses unless all pass;
- requires the exact `Home v Away` confirmation;
- makes **one** request, with no retry;
- refuses on any binding mismatch above, before a request;
- writes `c2a-output/c2a-fixture<id>.json`, including the complete sealed record, and `.md`. Both
  carry:
  - the deterministic analytics: original and adjusted estimated goals, and probabilities and fair
    odds for home, draw, away, BTTS Yes/No and Over/Under 2.5;
  - the C2 programme position before and after;
  - a `bindings` section: the expected, in-run and client fingerprints; the ledger identity
    before and after; the expected and sealed baseline stamp; the effective research role;
- leaves `c2a-output/c2a-single-run.lock`, which blocks a second run from that directory;
- applies nothing to Your View, selections or portfolios, and produces no market comparison.

**Send both report files to Claude for review, then stop.** Do not delete the lock file unless
another investigation is separately authorised.
