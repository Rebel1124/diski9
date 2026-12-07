# CP9.5-C2a: first live investigation on the owner's Mac (runbook)

This runbook covers the **preflight**, which makes no provider call and changes nothing.

- **The live investigation (step 9)** runs only after the owner has reviewed the preflight output
  and approved the run separately.
- **Bindings to the reviewed preflight:** `run` is tied to the preflight you review. It requires
  four values from that preflight: the credential fingerprint (R4), the authoritative ledger
  identity (R5), the canonical baseline stamp and the **baseline fingerprint** of the exact
  forecast record you reviewed. It also refuses unless research transactions actually run as
  `diski9_research` (R6). R4 to R6 and the stamp were implemented at `89cb7dc` and accepted
  (P9-CP95C2A-BIND-ACCEPT). The baseline fingerprint was implemented at `18818f8`
  (P9-CP95C2A-BASELINE-RECORD) and formally accepted (P9-CP95C2A-BASELINE-RECORD-ACCEPT).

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
- **The forecast-record binding** (`18818f8`) and the G2 runbook corrections were formally
  accepted and pushed to `feature/phase-9-lucy` with a documentation-only acceptance commit
  (6 Dec 2026). Use the approved remote head reported after that push.
- **Three separate approvals:** accepting the implementation is not approval to execute G2, and
  neither is approval of the live investigation. Each needs its own explicit owner approval.
- **Integrated suite:** accepted. CI run 214 (run ID 47659190404, attempt 1) on commit
  `a7f90996c44a35ddd75c7dd9425bef9df223c9e4`: 4,597 collected, 4,597 passed, no failures, errors
  or skips (P9-CP95C2A-CI214-ACCEPT). Every later commit is documentation only and carries
  `[skip ci]`.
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

**Exact approved HEAD.** Type the full 40-character commit identifier the owner approved for this
session (from the review, never from the remote):

```bash
APPROVED_HEAD="<the approved 40-character commit id>"
```

The sync refuses unless:

- the branch is `feature/phase-9-lucy` and the tree is clean;
- the identifier is well formed;
- the fetched remote head is exactly the approved commit;
- it is a fast-forward of the current head.

It then checks the resulting HEAD and a clean tree. This is the same block as runbook 2, step 0.

```bash
cd ~/Desktop/diski9-p9 && [ "$(git rev-parse --abbrev-ref HEAD)" = "feature/phase-9-lucy" ] && [ -z "$(git status --porcelain)" ] && case "$APPROVED_HEAD" in *[^0-9a-f]*|'') false;; *) [ ${#APPROVED_HEAD} -eq 40 ];; esac && git fetch origin feature/phase-9-lucy && [ "$(git rev-parse FETCH_HEAD)" = "$APPROVED_HEAD" ] && git merge-base --is-ancestor HEAD FETCH_HEAD && git merge --ff-only FETCH_HEAD && [ "$(git rev-parse HEAD)" = "$APPROVED_HEAD" ] && [ -z "$(git status --porcelain)" ] && echo "SYNC-OK $(git log --oneline -1)" || echo "SYNC-REFUSED: wrong branch, unclean tree, malformed approved id, or the remote head is not exactly the approved commit"
```

**Expected:** `SYNC-OK <approved commit> ...`. On `SYNC-REFUSED`, stop and report. Do not merge,
reset or check out anything else.

```bash
git merge-base --is-ancestor 18818f8 HEAD && echo BINDINGS-PRESENT && git diff --quiet 831afc7 HEAD -- uv.lock pyproject.toml && echo LOCK-UNCHANGED || echo "STOP: bindings missing, or the dependency lock or project file changed"
```

**Expected:** `BINDINGS-PRESENT`, then `LOCK-UNCHANGED`.

```bash
if [ -e .env ] || [ -L .env ]; then echo "STOP: a .env exists in the Phase 9 worktree (not printed, not changed)"; else echo "NO .env IN THE PHASE 9 WORKTREE"; fi
```

```bash
uv sync --extra server --extra lucy --frozen && uv run python -c "import sys, sqlalchemy, psycopg, openai; print(sys.version.split()[0], sqlalchemy.__version__, psycopg.__version__, openai.__version__)"
```

**Expected:** `3.12.16 2.1.8 3.3.9 3.62.2`. Anything else: stop and report.

## 2. Point the runner at the evaluation data

```bash
unset OPENAI_API_KEY OPENAI_BASE_URL OPENAI_ORG_ID OPENAI_PROJECT_ID DISKI9_API_FOOTBALL_KEY
```

The football store is the **final store selected in runbook 2, step 12b**, never a fixed path.
Define runbook 2's step 0 definitions (`cycle_load`, `pristine_ok`, `sealed_ok`, `final_load`;
they only read) and set `EVALDIR`, then load it:

```bash
export ORIG="$HOME/Desktop/diski9/data/diski9.sqlite" EVALDIR="$HOME/Diski9-Phase9-eval/football"
```

```bash
final_load
```

**Expected:** `FINAL STORE OK: cycle <A or B> | .../cycle-<A or B>/diski9-phase9-eval.sqlite | <seal
checksum>`. It sets `DISKI9_DATABASE_URL` only after verifying the selected store is its sealed
store. On `REFUSED`, stop: no store is set.

```bash
set -a && . "$HOME/.config/diski9/phase9-appdb.env" && set +a
```

- **The football store** is the selected, sealed evaluation copy from runbook 2 (Cycle A or B), never the original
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

Use the criteria in runbook 2, step 12. Note the `fixture_id`, the exact `Home v Away` names, the
stamp and the baseline fingerprint.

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

> **Interactive macOS zsh (R4 observation).** History expansion rewrites an unquoted `!` in an
> interactive shell (`zsh: event not found`), including inside a `case` pattern such as
> `*[!0-9.]*`. Owner-run commands use the equivalent `*[^0-9.]*` instead (approved correction,
> 7 Dec 2026).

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
| every check | `OK` (25 checks since the CP9.5-C2a runtime safeguard correction; 24 before) |
| `authorisation: active account with effective lucy.research entitlement and owner role` | `OK`, detail `ok`. Resolved from the application database by the authoritative account resolver (`accounts.account`): the account exists, `status` is `active` (so not deleted), `lucy.research` is an effective grant (not revoked, already valid, not expired) and the account has the `owner` role. Any other detail (`entitlement_absent`, `owner_role_absent`, `account_suspended`, `account_deleted`, `account_not_found`, `resolution_error:<type>`) means not ready. |
| `research_authorisation` (facts) | `{"ok": true, "reason": "ok", "account_status": "active", "entitled": true, "role_ok": true}` (no identifiers, names or email) |
| `research role: transactions run as diski9_research (no owner or superuser fallback)` | `OK`. Otherwise the preflight is not ready (R6), and the ledger is not read. |
| `ledger: authoritative identity read from the research transaction` | `OK`, with `pg:<cluster id>/diski9_phase9` |
| `research_database_role` | `diski9_research` |
| `fixture: baseline bound to one verified forecast record (fingerprint)` | `OK`, with `bfp1:` and 64 hex characters |
| `values_for_run` | four values to copy **exactly** into `run`: `--expected-credential-fingerprint` (`sha256:` plus 12 hex characters), `--expected-ledger-identity` (equal to runbook 1, step 13), `--expected-baseline-stamp` (`1.1\|<fixture>\|<home>\|<away>`) and `--expected-baseline-fingerprint` (`bfp1:` plus 64 hex characters) |
| `fixture` | your chosen fixture: State A, Goal Model 1.1, the expected stamp, kickoff in the future, `baseline_fingerprint`, and `forecast_record`: the record id, content hash, calculation time, data cutoff, Goal Model version, parameter hash and the estimated goals at stored precision. Review these. |
| `c2_programme_before` | cumulative US$0.00, with the fixed programme start |

**Send the full preflight output to Claude.** It contains no key and no password. Then **stop**.

## 9. The single live investigation (only after separate owner approval)

### Bindings to the reviewed preflight (R4, R5, R6, the baseline stamp and the baseline fingerprint)

`run` refuses unless every one of these holds. Missing or malformed values refuse **before
anything is loaded**. Every other failure refuses **before any provider request**, and nothing is
sent.

| Binding | Checked against | When |
|---|---|---|
| `--expected-credential-fingerprint` | the credential the in-run preflight resolved; then the provider client's own key | before the client is built; again immediately before the request (pre-send guard) |
| `--expected-ledger-identity` | the identity read inside a research transaction (cluster identifier and database name, not the URL) | in the in-run preflight; again immediately before the investigation |
| `--expected-baseline-stamp` | the in-run preflight's fixture stamp; a freshly read baseline (state A, the same Goal Model version and parameter hash, kickoff still in the future); the fixture and estimated goals in the outgoing request | before the client is built; immediately before the investigation; pre-send |
| `--expected-baseline-fingerprint` | the fingerprint of the exact forecast record: in the in-run preflight; recomputed from a fresh, re-verified read; and, in the pre-send guard, recomputed again, with the baseline actually in the request checked against that record | before the client is built; immediately before the investigation; pre-send |
| Research role | every research transaction runs as `diski9_research`, not a superuser, with its ledger privileges and the owner's row-level-security setting | in the in-run preflight; again immediately before the investigation |
| Runtime authorisation (CP9.5-C2a runtime safeguard correction) | an active account with the effective `lucy.research` entitlement and the `owner` role, resolved afresh from the application database each time (short read-only transaction), and a repository bound to the same owner | in the in-run preflight (A); before the run lock, run row and reservation (B); at the research service entry (D); in the worker before dispatch (C1); last step of the pre-send guard (C2) |

**Runtime authorisation outcomes.** A refusal at A, B or D happens before any lock (A, B), run
row or reservation: nothing is spent. A refusal at C1 or C2 happens after the reservation but
before the request is committed for dispatch: the run is sealed `failed` with reason
`not_authorised` and settled `not_sent` at US$0 (no provider expenditure). After the last check
(C2) there remains a short, unbounded-by-guarantee window before the request leaves; an
entitlement change after dispatch commitment does not cancel a request already dispatched.

**Dispatch commitment (R-1 correction).** The provider commits to dispatch through the execution
handle, atomically with the caller's deadline or cancellation: a run stopped first is never
dispatched (and is settled `not_sent`); a run committed first is settled as possibly sent (the
full reservation when no usage is reported). The report's `telemetry.dispatch` separates
`dispatch_committed` (the settlement basis) from `provider_call_started` and `provider_responded`
(observed evidence).

**Runtime construction (trust-boundary refinement).** The runner builds its runtime only through
the production builder with the authoritative database-backed authoriser for `lucy.research`
and the owner role, and a PostgreSQL research repository bound to the owner (its row-level-security
owner setting follows that binding). A missing or substituted authoriser, another feature or an
unbound or mismatched repository is refused before any lock, row or reservation
(`authorisation: <reason>`); none of these is an expected outcome on the Mac. The synthetic
authoriser exists only for offline tests and dry runs.

**Operational safeguards for the single calibration run (owner decisions, CP9.5-C2a runtime
safeguard correction):**

- **One run only (G4).** The C2 programme threshold and ceiling are checked by the runtime
  preflight, not inside the reservation transaction. Accepted for exactly one owner-operated
  calibration with no concurrent or subsequent paid investigation; reassessment is mandatory before
  multi-run C2.
- **Open runs (G5).** The post-run check (R6) must find no open (`running`) investigation; if one
  exists, stop all paid activity until it is reconciled. Never start a new investigation to trigger
  reconciliation.
- **One fixed output directory (G6).** Use the single approved `--out-dir`; its run lock stays. No
  alternate directory and no sequential second run as a workaround.

**What the baseline binding guarantees (exactly as implemented, P9-CP95C2A-BASELINE-RECORD):**

- **The forecast record.** The State A baseline comes from one row of the football store's
  `screener_results` table: the active Goal Model calculation for the fixture. Rows are append-only:
  a changed result supersedes the row and inserts a new one, so the row id names one calculation.
  Only `verified_at` (a re-verification of identical content) and `superseded_at` ever change.
- **Verified on every read.** The run refuses unless:
  - there is exactly one active record;
  - its stored content hash equals the hash inside the content **and** a recomputation from the
    content;
  - the content names this fixture;
  - its request and data-cutoff times agree with the row;
  - the Goal Model version and parameter hash are present and current;
  - the estimate is complete.
- **The research baseline must derive from that record:** the same version and parameter hash,
  two-place goals rounded from the stored values, the same probabilities and the same information
  cutoff.
- **The fingerprint** (`c2a.baseline-binding/1`) is `bfp1:` plus the SHA-256 of the canonical
  material:
  - the record id, basis and engine version;
  - the content hash;
  - the request time, data cutoff and calculation time;
  - the Goal Model version and parameter hash;
  - both estimated goals at stored precision;
  - the research stamp.

  A different record, content, parameter hash or stored-precision goal gives a different
  fingerprint, even when the rounded goals and the stamp are identical. `verified_at` is excluded.
- **Enforced at three points, before any request:**
  - the in-run preflight must show the reviewed fingerprint;
  - a fresh, re-verified read immediately before the investigation must produce it again;
  - the pre-send guard re-reads and re-verifies the record, requires the reviewed fingerprint, and
    checks the baseline **actually in the outgoing request** against that record (goals,
    probabilities in the research input's canonical form, information cutoff) and the request's own
    input fingerprint.
- **The existing checks are kept:** the stamp (fixture, Goal Model version, two-place goals, State
  A), the in-run parameter hash and the sealed store checksum (runbook 2, step 13).
- **On any change, missing value or inconsistency, the run refuses before a request.** It never
  recalculates, refreshes, substitutes or rebases a forecast. A legitimately changed forecast needs
  a new preflight and your explicit approval.
- **A refusal at the pre-send guard** happens after the reservation and run record were created.
  The reservation is released unsent (charged US$0, `charge_basis: not_sent`), a failed sealed
  record remains, and the single-run lock is consumed. Another attempt needs separate owner
  authorisation.

**Remaining limitations (recorded):**

- **The store, not a signature.** The record is identified and verified inside the football store.
  Someone with write access who rewrote a row's content *and* its stored content hash consistently
  would change the fingerprint (content hash and stored-precision goals are in it), so the run would
  refuse. They could not make a different forecast pass, but nothing outside the store attests to
  the record. The sealed store checksum (runbook 2, step 13) remains the procedural control for the
  whole store.
- **The binding covers State A only.** C2a uses State A. State B and C fixtures are refused by the
  preflight.
- **Data freshness is a separate property.** A bound, verified forecast can still rest on stale
  results (P9-FRESHNESS-DISTINCTION). The manual official comparison in runbook 2, step 13 still
  applies.

**What the fingerprint proves:** it shows the credential is consistent between the reviewed
preflight and the run. It does not independently prove which OpenAI project owns the key.

### Command

Copy the four values from the reviewed preflight's `values_for_run`:

```bash
LUCY_RESEARCH_ENABLED=1 LUCY_MONTHLY_BUDGET_USD=10 \
uv run python -m diski9.research_eval.c2a run \
  --owner-user-id <user_id> --fixture-id <fixture_id> \
  --confirm "<Home team> v <Away team>" \
  --approved-reservation-usd 0.60 \
  --provider-month-to-date-usd <same> --provider-limit-usd <same> \
  --credentials-file ~/.config/diski9/lucy-spike.env \
  --expected-credential-fingerprint <sha256:...> \
  --expected-ledger-identity <pg:.../diski9_phase9> \
  --expected-baseline-stamp "<1.1|fixture|home|away>" \
  --expected-baseline-fingerprint <bfp1:...> \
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
    before and after; the expected and sealed baseline stamp; the baseline fingerprint
    expected, in the in-run preflight, before the investigation and after the run, the forecast
    record and the sealed parameter hash; the effective research role;
- leaves `c2a-output/c2a-single-run.lock`, which blocks a second run from that directory;
- applies nothing to Your View, selections or portfolios, and produces no market comparison.

**Send both report files to Claude for review, then stop.** Do not delete the lock file unless
another investigation is separately authorised.
