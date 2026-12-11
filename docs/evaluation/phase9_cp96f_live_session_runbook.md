# CP9.6-F: controlled live Lucy session on the owner's Mac (runbook)

**Status: prepared, not authorised.** Two separate owner approvals are needed, in order:

1. applying `app_0015` to the evaluation database `diski9_phase9` (steps 3 to 5);
2. the paid live session itself (steps 8 to 11), with a **US$3.00 session ceiling**.

Nothing here touches the main database `diski9`, any production service or API-Football.
Voice stays off: no microphone, speech-to-text or text-to-speech is started or permitted.
Placeholders in angle brackets are yours to fill in. Nothing below prints a key or
password. No comments inside command blocks (zsh).

## What the live session is for

Offline tests already cover isolation, row-level security, the weekly boundary and
cleanup, settlement logic, state restrictions, the interface and persistence (see the
implementation report, §3). The live session checks only what offline tests cannot:

| Genuinely live | Already verified offline (spot-check only) |
|---|---|
| LiveKit end to end: token, worker dispatch, text both ways, no tracks | Owner and match isolation; week boundary; cleanup scope |
| The real model's tool choice and football answers | Reservation and settlement rules; overrun flagging |
| Real research output passing validation and sealing | Conditional scenarios kept separate; revision only on approval |
| Real assessment of a challenge (classification, bands) | Interface layout at three widths |
| Actual cost against the estimates; latency | Weekly history restart recovery |

## 0. Before you start

- The CP9.6-F integrated CI is green and you have approved the branch head (the report
  gives the commit).
- `~/Desktop/diski9-p9` (Phase 9 worktree), the evaluation database `diski9_phase9`
  (created in the C2a runbooks, currently `app_0014`), `~/.config/diski9/phase9-appdb.env`
  and `~/.config/diski9/lucy-spike.env` already exist from earlier steps.
- Your account in `diski9_phase9` is the owner with Lucy research access (as in C2a).
- Docker Desktop is running (the database container `diski9-postgres-1`).

## 1. Repository at the approved head

```bash
APPROVED_HEAD="<the approved 40-character commit id>"
```

```bash
cd ~/Desktop/diski9-p9 && [ "$(git rev-parse --abbrev-ref HEAD)" = "feature/phase-9-lucy" ] && [ -z "$(git status --porcelain)" ] && git fetch origin feature/phase-9-lucy && [ "$(git rev-parse FETCH_HEAD)" = "$APPROVED_HEAD" ] && git merge --ff-only FETCH_HEAD && [ "$(git rev-parse HEAD)" = "$APPROVED_HEAD" ] && echo "SYNC-OK $(git log --oneline -1)" || echo "SYNC-REFUSED"
```

## 2. Install (adds the LiveKit text runtime; no voice plugins)

```bash
cd ~/Desktop/diski9-p9 && uv sync --extra server --extra lucy --extra lucy-live --frozen && uv run python -c "import livekit.agents, livekit.api, openai; print('PACKAGES-OK')"
```

## 3. Backup of the evaluation database (approval 1 begins here)

```bash
TS=$(date -u +%Y%m%dT%H%M%SZ); B="$HOME/Diski9-Phase9-eval/appdb/backups"; mkdir -p "$B" && D="$B/diski9_phase9-app_0014-$TS.dump" && [ ! -e "$D" ] && docker exec diski9-postgres-1 pg_dump -U diski9 -d diski9_phase9 -Fc > "$D" && chmod 400 "$D" && shasum -a 256 "$D" > "$D.sha256" && echo "BACKUP-OK $D" || echo "BACKUP-FAILED"
```

## 4. Migration preflight (read-only)

```bash
cd ~/Desktop/diski9-p9 && (set -a && . "$HOME/.config/diski9/phase9-appdb.env" && set +a && uv run python -c 'import os; from sqlalchemy.engine import make_url; assert make_url(os.environ["DISKI9_APP_DATABASE_URL"]).database == "diski9_phase9"; print("TARGET diski9_phase9")' && uv run diski9 app-db current)
```

**Expected:** `TARGET diski9_phase9`, then `current app_0014; head app_0015`. Anything else: stop.

## 5. Apply `app_0015` (evaluation database only)

```bash
cd ~/Desktop/diski9-p9 && (set -a && . "$HOME/.config/diski9/phase9-appdb.env" && set +a && uv run diski9 app-db upgrade --revision app_0015 && uv run diski9 app-db check)
```

**Expected:** `"up_to_date": true` and `schema_revision` `app_0015`. It adds one table
(`match_research.conversation_turns`), two functions, a trigger, one row-level security
policy and grants for `diski9_app`; nothing existing changes.

**Rollback if ever needed:** `uv run diski9 app-db downgrade --revision app_0014` (only the
weekly conversation turns are removed), or restore the step 3 backup.

## 6. Football data for the session (a copy; no refresh)

```bash
mkdir -p "$HOME/Diski9-Phase9-eval/lucy-live" && cp "$HOME/Desktop/diski9/data/diski9.sqlite" "$HOME/Diski9-Phase9-eval/lucy-live/football.sqlite" && echo COPY-OK
```

Use this only if the main store already holds this week's fixtures; no refresh or
API-Football request is part of this session. Lucy opens the copy read-only.

## 7. Preflight (no provider call, no LiveKit connection, nothing written)

```bash
cd ~/Desktop/diski9-p9 && uv run python -m diski9.lucy.live_session preflight
```

**Expected:** every line `OK`, ending with the month to date and the **session ceiling**
(month to date + US$3.00, never above US$20). It checks: the credentials (only
`OPENAI_API_KEY`, `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` are used; voice
keys are never passed), the sign-in settings, `diski9_phase9` at `app_0015`, one owner
with Lucy access, the packages and the football copy. Record the month-to-date figure and
the OpenAI dashboard's month-to-date spend before step 8.

## 8. Start (approval 2: the paid session begins)

```bash
cd ~/Desktop/diski9-p9 && uv run python -m diski9.lucy.live_session start
```

**Wait for `READY` before opening the browser.** The launcher first runs an offline build
check of the Lucy runtime in the exact session environment (read-only database, no
provider call), then starts the web app and the text worker with one shared session
secret and prints `Starting; waiting up to 60 s for readiness…`. It prints
`READY. Open http://127.0.0.1:8050/lucy and sign in.` only when all four hold: the web
app is healthy, the Lucy runtime itself initialised in the web process (owner-only,
production, research enabled), the worker is registered with LiveKit, and a worker job
process initialised. Do not open the browser before `READY`.

It stops both services (and their child processes) and exits non-zero, recording
`failed_start` in this session's own record, if: readiness is not reached within 60 s;
any worker initialisation error occurs before `READY` (the first one fails the start);
or either service exits unexpectedly. After `READY` the session is stopped (exit 1,
`stop_reason` recorded) at the third worker initialisation error, or if either service
exits unexpectedly. Ctrl-C after `READY` is the normal stop: both
services end, ports 8050 and 8081 are released, `stopped_at` is recorded and the exit
code is 0. Stopping never clears or settles reservations; step 10 remains authoritative.
Worker output is saved beside the record as `session-<time>-worker.log`. If `start`
fails, do not retry: keep the output and stop for review. `start` refuses to run while
port 8050 or 8081 is in use.

The session uses the `dev` limits profile, the application default (one fact-check in
flight; conversation lookups count towards the daily activity limits). `private` would
allow two in flight and not count conversation lookups; the runaway guard and every
financial ceiling are identical in both. This choice is for this acceptance session only and does not
decide the hosted private owner configuration (P9-C3M-LIMITS).

**Text-only check (before step 9):** the browser must not ask for the microphone; in the
LiveKit dashboard the room shows two participants and **no tracks**; the page loads
`/lucy/static/lucy_live.js`. If any audio track or microphone prompt appears: stop (Ctrl-C).

## 9. The ten-step journey (stop at any refusal you did not expect)

| # | Do | Check | Expected | Max reserved |
|---|---|---|---|---|
| 1 | Pick a State A match; ask four questions: favourite, ratings, recent form/head-to-head, table | Tools chosen sensibly; numbers only where allowed; SAST times | ~US$0.08 | US$0.36 |
| 2 | Switch match, 2 questions; reload the browser; Ctrl-C and `start` again; 1 question on the first match | Each match keeps its own thread; "Earlier this week" lists both | ~US$0.06 | US$0.27 |
| 3 | Analyse Match (confirm US$0.78), then Analyse again | Progress with elapsed time and Stop; findings; the second offers reuse, free | ~US$0.14–0.28 | US$0.78 |
| 4 | Two follow-up questions about the findings | Lucy names the anchor (original research), the why and the evidence dates | ~US$0.05 | US$0.18 |
| 5 | Discuss with Lucy, twice: (a) a point about the research evidence, (b) new information with a source ("New information") | US$0.09 shown first; (a) may offer a revision: decline once, then repeat and approve; (b) stays in the discussion or is conditional | ~US$0.06 | US$0.17 |
| 6 | Agree (conditionally if conditions are listed); Ctrl-C, `start`, reload | Agreement recorded once and still shown | US$0 | US$0 |
| 7 | Compare the findings, Match Reference and Lucy's answer | Same anchor and numbers everywhere | US$0 | US$0 |
| 8 | Ask about your selections and your portfolio review | Your own data only, read-only | ~US$0.05 | US$0.18 |
| 9 | If a State B and a State C match exist: one question each | B: market-anchored wording; C: words only. If none exist, note it and skip | ~US$0.03 | US$0.18 |
| 10 | Ctrl-C, then reconcile (step 10 below) | Every reservation settled once; total within US$3 | US$0 | US$0 |
| | **Total** | | **~US$0.50–0.80** | **≤ US$2.12** (US$3 hard stop) |

The session ceiling stops any reservation that would pass month-to-date + US$3.00.

## 10. Financial and privacy reconciliation

```bash
cd ~/Desktop/diski9-p9 && uv run python -m diski9.lucy.live_session reconcile
```

**Expected:** `RECONCILED`: no unsettled lookups, the session's charged total at or below
US$3.00, overruns (if any) listed and recorded in full (never capped), research runs by
status, and the number of stored conversation turns (text only). Then compare the OpenAI
dashboard's month-to-date spend with your figure from step 7: the difference should be
close to the reconciled total (the application's figure includes the 1.25 safety factor,
so it is normally a little higher).

## 11. After the session

- Keep `~/Diski9-Phase9-eval/lucy-live/session-*.json` and the reconcile output for the
  review. They hold no keys, no conversation text and no research content.
- Weekly cleanup differs by environment:
  - **Linux deployment (production host):** the systemd timer
    `deploy/systemd/diski9-lucy-purge.timer` runs `diski9 lucy-purge-conversations` daily
    at 00:15 SAST. It must be enabled and verified at deployment
    (`docs/operations_hosting.md`, install step 4); this is a deployment requirement,
    not part of this session.
  - **Mac evaluation environment:** there is no systemd and nothing to install. The
    application deletes expired turns itself the first time a Lucy session enters a new
    research week, and you can run `uv run diski9 lucy-purge-conversations` at any time
    (idempotent; it prints the number deleted). No launchd job is needed.
  - In both, access to a previous week ends at Monday 00:00 SAST regardless of whether
    cleanup has run; cleanup only frees the storage.
