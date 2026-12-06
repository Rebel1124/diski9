# Phase 9 C2a preparation, runbook 2: isolated football evaluation store, controlled refresh and Goal Model 1.1 forecasts

**Status:** prepared for owner review. **Nothing in this runbook is authorised yet.** Each gate
below needs the owner's explicit approval. The API-Football refresh (gate F3) is explicitly
authorised **administrative data maintenance**. It is separate from Lucy and from all research
tooling, which can never request football data.

**Scope:**

- **Read only, never modified:** the original store `~/Desktop/diski9/data/diski9.sqlite`.
- **Created:** a new, clearly named evaluation store outside both Git worktrees,
  `~/Diski9-Phase9-eval/football/diski9-phase9-eval.sqlite`.
- **Refreshed:** English Premier League (competition 39), season 2026 only.

## Summary of the approach (assessed)

### Isolated evaluation copy: recommended

- **The original is protected.** The original store, its immutable forecast history and the main
  checkout are untouched. Recovery is a file copy.
- **The schema upgrade is contained.** The upgrade from `0004` to `0005` (fixture versions) and the
  refresh affect only the copy.
- **Proven route.** It is the same approach as the accepted 4 December refresh
  (`docs/evaluation/phase9_cp95c2_domestic_refresh.md`), now run on your Mac.

**Disadvantages, all acceptable for C2a:**

1. **Two stores diverge.**
   - The main app (Match Lab, Weekly Challenge) keeps reading the original, with stale Goal Model
     1.0 data.
   - Lucy's research reads the copy.
   - Research records carry their own sealed baseline stamp (`1.1|fixture|home|away`), so nothing
     is ambiguous. But Match Lab figures shown by the main app will not match Lucy's baselines.
2. **Fixture identity is shared and safe.**
   - Both stores use API-Football's fixture ids.
   - The application database (rounds, snapshots, submissions, Your View, research runs) refers to
     fixtures by those ids only, so no reference breaks.
   - The copy is a superset of the original: same fixtures, plus newer results and versions.
3. **Side effect on other competitions.** The Goal Model refresh supersedes cached rows of an older
   engine version in other competitions, inside the copy only. This was accepted on 4 December.
   Those rows were already ineligible.
4. **No automatic upkeep.** The copy is a static snapshot. Fixtures beyond the next matchday or
   two need another separately approved refresh.

### Key finding from the offline dry run: State A does not mean the data is fresh

The dry run used a copy of the stale cloud store, which has results only up to 8 November. Running
the Goal Model step **alone** still produced valid State A candidates with Goal Model 1.1
baselines.

The State A check confirms:

- model provenance;
- that no same-competition fixture changed after the calculation.

It does **not** check how recent the stored results are (P9-FRESHNESS-DISTINCTION). The results
refresh is therefore what makes the baseline credible. Step 9 checks freshness explicitly; the C2a
preflight cannot.

## Gates

| Gate | Steps | Changes anything? | API-Football requests |
|---|---|---|---|
| F1 | 0 to 3: setup and read-only checks of the original | No | 0 |
| F2 | 4 to 7: pristine backup, evaluation copy and local schema upgrade | New files only | 0 |
| F3 | 8: controlled refresh | Evaluation copy only | **expected 2, maximum 2** |
| F4 | 9 to 10: Goal Model 1.1 forecasts and verification | Evaluation copy only | 0 (blocked) |
| F5 | 11 to 12: seal the copy read-only, post-refresh backup, candidates | Permissions and a backup file | 0 |

Recovery is section R.

## How to use this runbook

- Use **one terminal**, from `~/Desktop/diski9-p9`. Run one block at a time and compare the output
  with **Expected**.
- **No comments inside command blocks** (macOS zsh).
- **Important:** your terminal currently exports `DISKI9_DATABASE_URL` pointing at the
  **original** store. Step 0 unsets it, and every command that writes passes the evaluation path
  explicitly. Step 0's guard function refuses to run if the path is wrong.
- **API-Football credential:** only step 8 loads the key, and only for the duration of that one
  command, inside a subshell. It is never exported in your terminal, never printed, and never
  present while Lucy's runner or any research command runs.

---

## 0. Terminal setup (repeat in every new terminal session)

```bash
cd ~/Desktop/diski9-p9 && git log --oneline -1 && git status --short
```

**Expected:** the final pushed Phase 9 commit, and an empty status.

```bash
unset DISKI9_DATABASE_URL DISKI9_APP_DATABASE_URL DISKI9_API_FOOTBALL_KEY DISKI9_API_FOOTBALL_BASE_URL DISKI9_API_FOOTBALL_REQUEST_BUDGET DISKI9_API_FOOTBALL_MAX_RETRIES OPENAI_API_KEY
```

```bash
export ORIG="$HOME/Desktop/diski9/data/diski9.sqlite" EVALDIR="$HOME/Diski9-Phase9-eval/football" && export EVAL="$EVALDIR/diski9-phase9-eval.sqlite" && mkdir -p "$EVALDIR/backups" "$EVALDIR/scripts" "$EVALDIR/reports" && chmod -R go-rwx "$HOME/Diski9-Phase9-eval" && echo "$ORIG" && echo "$EVAL"
```

Guard function: it refuses unless the target is the evaluation store, which must exist, must not be
the original and must be outside both Git worktrees.

```bash
evalguard() { [ -n "$EVAL" ] && [ -f "$EVAL" ] && [ "$(cd "$(dirname "$EVAL")" && pwd -P)/$(basename "$EVAL")" != "$(cd "$(dirname "$ORIG")" && pwd -P)/$(basename "$ORIG")" ] && case "$EVAL" in "$HOME/Desktop/diski9/"*|"$HOME/Desktop/diski9-p9/"*) false;; *) true;; esac && echo "TARGET OK: $EVAL" || { echo "REFUSED: evaluation target not verified"; return 1; }; }
```

(`evalguard` will report REFUSED until the evaluation copy exists in step 6.)

## 1. Write the three helper scripts (files only; nothing is run)

```bash
cat > "$EVALDIR/scripts/backup_store.py" <<'PY'
"""Consistent copy of a SQLite football store with the SQLite online backup API.
The source is opened read-only; the target must not exist. Usage: SRC DST"""
import os
import sqlite3
import sys

src, dst = sys.argv[1], sys.argv[2]
if os.path.exists(dst):
    sys.exit(f"REFUSED: {dst} already exists; nothing was done")
if not os.path.isfile(src):
    sys.exit(f"REFUSED: {src} is not a file; nothing was done")
s = sqlite3.connect(f"file:{src}?mode=ro", uri=True, timeout=5)
d = sqlite3.connect(dst)
s.backup(d)
d.execute("PRAGMA journal_mode=DELETE")
d.close()
s.close()
os.chmod(dst, 0o400)
print("BACKUP-CREATED", os.path.basename(dst))
PY
```

```bash
cat > "$EVALDIR/scripts/compare_stores.py" <<'PY'
"""Read-only comparison of two SQLite football stores: integrity of the second, then
every table's row count and content digest in both. Usage: ORIGINAL COPY"""
import hashlib
import sqlite3
import sys


def ro(path):
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)


def digests(con):
    out = {}
    for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table' "
                            "AND name NOT LIKE 'sqlite_%' ORDER BY name"):
        h = hashlib.sha256()
        n = 0
        for row in con.execute(f'SELECT * FROM "{t}" ORDER BY rowid'):
            h.update(repr(row).encode())
            n += 1
        out[t] = (n, h.hexdigest()[:16])
    return out


a, b = ro(sys.argv[1]), ro(sys.argv[2])
print("copy integrity_check:", b.execute("PRAGMA integrity_check").fetchone()[0])
print("copy foreign_key_check violations:", len(b.execute("PRAGMA foreign_key_check").fetchall()))
print("versions:", a.execute("SELECT version_num FROM alembic_version").fetchone()[0],
      b.execute("SELECT version_num FROM alembic_version").fetchone()[0])
da, db = digests(a), digests(b)
same = True
for t in sorted(set(da) | set(db)):
    flag = "same" if da.get(t) == db.get(t) else "DIFFERENT"
    same &= flag == "same"
    print(f"{t:28} original {da.get(t)}  copy {db.get(t)}  {flag}")
print("ALL-TABLES-IDENTICAL" if same else "TABLES-DIFFER")
PY
```

```bash
cat > "$EVALDIR/scripts/verify_eval.py" <<'PY'
"""Read-only report on the Phase 9 evaluation store, compared with the pristine backup
of the original. Usage: EVAL_STORE PRISTINE_BACKUP [COMPETITION_ID]"""
import sqlite3
import sys
from datetime import UTC, datetime, timedelta

ev, orig = sys.argv[1], sys.argv[2]
cid = int(sys.argv[3]) if len(sys.argv) > 3 else 39
DONE = ("FT", "AET", "PEN")


def ro(path):
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)


def ts(v):
    d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=UTC)


e, o = ro(ev), ro(orig)
now = datetime.now(UTC)
q = lambda c, s, *a: c.execute(s, a).fetchall()  # noqa: E731
print("now (UTC):", now.isoformat(timespec="seconds"))
print("integrity_check:", q(e, "PRAGMA integrity_check")[0][0])
print("store version:", q(e, "SELECT version_num FROM alembic_version")[0][0])
print("competition:", q(e, "SELECT id, name FROM competitions WHERE id = ?", cid))

fx = q(e, "SELECT id, kickoff_utc, status_short, home_team_id, away_team_id, updated_at "
          "FROM fixtures WHERE competition_id = ? AND season = (SELECT max(season) FROM "
          "fixtures WHERE competition_id = ?)", cid, cid)
done = sorted((ts(k), i) for i, k, s, *_ in fx if s in DONE)
print("\n== results (current season)")
print("fixtures:", len(fx), "| completed:", len(done),
      "| latest completed kickoff:", done[-1][0].isoformat() if done else None)
past_open = sorted((ts(k), i, s) for i, k, s, *_ in fx if s not in DONE and ts(k) < now)
print("kicked off but no final result recorded:", len(past_open))
for k, i, s in past_open[:15]:
    print("  ", i, k.isoformat(), s)
print("latest fixture update:", max((str(r[5]) for r in fx), default=None))
played = {}
for i, k, s, h, a, _ in fx:
    if s in DONE:
        played[h] = played.get(h, 0) + 1
        played[a] = played.get(a, 0) + 1
print("matches played per team (min/max):", min(played.values(), default=0),
      max(played.values(), default=0))

print("\n== upcoming (next 14 days, status NS/TBD)")
up = sorted((ts(k), i) for i, k, s, *_ in fx if s in ("NS", "TBD") and now < ts(k) <= now + timedelta(days=14))
print("count:", len(up))
for k, i in up[:12]:
    print("  ", i, k.isoformat())

print("\n== standings")
print(q(e, "SELECT max(retrieved_at), max(provider_updated_at), count(DISTINCT team_id) "
           "FROM standings_snapshots WHERE competition_id = ?", cid))

print("\n== active Goal Model baselines (screener cache, basis overall)")
for r in q(e, "SELECT engine_version, count(*), min(calculated_at), max(calculated_at), "
              "max(verified_at), max(cutoff) FROM screener_results s JOIN fixtures f ON "
              "f.id = s.fixture_id WHERE f.competition_id = ? AND s.basis = 'overall' AND "
              "s.superseded_at IS NULL GROUP BY 1", cid):
    print("  engine", r[0], "| rows", r[1], "| calculated", r[2], "to", r[3],
          "| verified", r[4], "| cutoff", r[5])

print("\n== official forecast snapshots (insert-only)")
for r in q(e, "SELECT goal_model_version, params_hash, count(*), max(created_at), "
              "max(data_cutoff) FROM forecast_snapshots WHERE competition_id = ? "
              "GROUP BY 1, 2 ORDER BY 1", cid):
    print("  Goal Model", r[0], "| params", r[1], "| n", r[2], "| latest", r[3], "| cutoff", r[4])

print("\n== immutable history preserved (against the pristine backup)")
old_fs = q(o, "SELECT id, fixture_id, created_at, goal_model_version, forecast_hash "
              "FROM forecast_snapshots ORDER BY id")
new_fs = {r[0]: r for r in q(e, "SELECT id, fixture_id, created_at, goal_model_version, "
                                "forecast_hash FROM forecast_snapshots")}
missing = [r[0] for r in old_fs if new_fs.get(r[0]) != r]
print("original forecast snapshots:", len(old_fs), "| missing or changed in copy:", len(missing))
old_ids = {r[0] for r in q(o, "SELECT id FROM fixtures")}
new_ids = {r[0] for r in q(e, "SELECT id FROM fixtures")}
print("original fixtures:", len(old_ids), "| absent from copy:", len(old_ids - new_ids),
      "| new in copy:", len(new_ids - old_ids))
old_done = {(i, a, b) for i, a, b in q(o, "SELECT id, ft_home, ft_away FROM fixtures WHERE "
                                          "status_short IN ('FT','AET','PEN')")}
new_done = {(i, a, b) for i, a, b in q(e, "SELECT id, ft_home, ft_away FROM fixtures WHERE "
                                          "status_short IN ('FT','AET','PEN')")}
print("original completed results:", len(old_done), "| changed or missing in copy:",
      len(old_done - new_done))

print("\n== administrative requests recorded in this store (latest 6)")
for r in q(e, "SELECT id, job, competition_id, season, status, requests, started_at "
              "FROM ingestion_runs ORDER BY id DESC LIMIT 6"):
    print("  ", r)
fv = q(e, "SELECT origin, count(*) FROM fixture_versions GROUP BY 1 ORDER BY 1")
print("\nfixture versions by origin:", fv)
PY
```

```bash
ls -l "$EVALDIR/scripts"
```

**Expected:** the three `.py` files. They use only Python's standard library and open the original
read-only.

## 2. Processes using the original store (read-only check; F1)

```bash
lsof "$ORIG" 2>/dev/null; ps aux | grep -E 'diski9 (serve|scheduler|jobs)|gunicorn|waitress' | grep -v grep
```

**Expected:** nothing listed. If the main Diski 9 app or scheduler is running, stop it normally
(Ctrl-C) so the original cannot change during the copy. The backup API gives a consistent snapshot
in any case; stopping the app also lets step 5 prove the original is unchanged.

## 3. Original store: fingerprint and state (read-only; F1)

```bash
shasum -a 256 "$ORIG" | tee "$EVALDIR/reports/original-sha256-before.txt" && stat -f '%z bytes, modified %Sm, inode %i' "$ORIG" | tee -a "$EVALDIR/reports/original-sha256-before.txt" && ls -l "$(dirname "$ORIG")" | grep diski9.sqlite
```

```bash
uv run python -I -c "import sqlite3,sys; c=sqlite3.connect('file:'+sys.argv[1]+'?mode=ro',uri=True); print('version', c.execute('select version_num from alembic_version').fetchone()[0]); print('integrity', c.execute('pragma integrity_check').fetchone()[0]); print('forecasts', c.execute('select goal_model_version, count(*) from forecast_snapshots group by 1').fetchall())" "$ORIG"
```

**Expected:**

- version `0004` and integrity `ok`;
- forecasts include `('1.0', …)`. Your earlier check counted 40 Premier League forecasts; this
  count covers all competitions.

**Stop and report.**

## 4. Pristine backup of the original (F2)

```bash
export TS="$(date -u +%Y%m%dT%H%M%SZ)" && export PRISTINE="$EVALDIR/backups/diski9-original-$TS.sqlite" && echo "$PRISTINE"
```

```bash
uv run python -I "$EVALDIR/scripts/backup_store.py" "$ORIG" "$PRISTINE" && ls -l "$EVALDIR/backups"
```

**Expected:** `BACKUP-CREATED diski9-original-<TS>.sqlite`, with mode `-r--------`. The copy uses
the rollback journal, so it is fully self-contained, with no `-wal` file.

## 5. Verify the backup against the original (read-only; F2)

```bash
uv run python -I "$EVALDIR/scripts/compare_stores.py" "$ORIG" "$PRISTINE" | tee "$EVALDIR/reports/pristine-compare.txt" | tail -25
```

**Expected:** `copy integrity_check: ok`, 0 foreign-key violations, versions `0004 0004`, every
table `same`, and `ALL-TABLES-IDENTICAL`.

```bash
shasum -a 256 "$ORIG" && cat "$EVALDIR/reports/original-sha256-before.txt"
```

**Expected:** the same checksum as step 3. The original is unchanged.

The two **files** will not be byte-identical: the backup is written page by page, in another
journal mode. Their content is what step 5's per-table digests compare. Record the backup's own
checksum:

```bash
shasum -a 256 "$PRISTINE" | tee "$EVALDIR/backups/diski9-original-$TS.sha256"
```

## 6. Create the evaluation copy (F2)

The evaluation copy is taken from the static pristine backup. It is not taken from the live
original.

```bash
cp "$PRISTINE" "$EVAL" && chmod 600 "$EVAL" && cmp "$PRISTINE" "$EVAL" && echo COPY-IDENTICAL && evalguard
```

**Expected:** `COPY-IDENTICAL`, then `TARGET OK: …/Diski9-Phase9-eval/football/diski9-phase9-eval.sqlite`.

## 7. Local schema upgrade of the evaluation copy only: 0004 to 0005 (F2)

- **Why it's needed:** current Phase 9 code reads `fixture_versions`, added by SQLite migration
  `0005`, for fixture identity in every research input.
- **Without it:** the C2a `candidates` and `preflight` commands fail.
- **What it does:** additive only. It adds one table and its triggers, plus one truthful
  initialisation row per existing fixture. No existing row changes.

```bash
evalguard && uv run diski9 --database-url "sqlite:///$EVAL" init-db 2>&1 | tee "$EVALDIR/reports/migrate-0005-$TS.log" | tail -3
```

**Expected:** `Running upgrade 0004 -> 0005, …`, then `Database at sqlite:///…/diski9-phase9-eval.sqlite migrated to head`.

**Check that the path in that line is the evaluation store.**

```bash
uv run python -I "$EVALDIR/scripts/verify_eval.py" "$EVAL" "$PRISTINE" 39 | tee "$EVALDIR/reports/verify-after-0005.txt"
```

**Expected:**

- `store version: 0005` and integrity `ok`;
- original forecast snapshots `| missing or changed in copy: 0`;
- `absent from copy: 0`, completed results `changed or missing in copy: 0`;
- fixture versions present for every fixture (origin `migration_unchanged` or
  `migration_changed`).

The results section shows how stale the copy is: the latest completed fixture is 8 November, and
many fixtures have kicked off with no result recorded.

**SQLite migrations are not transactional.** If this step fails part-way, use R1: discard the copy
and copy again from the pristine backup.

**Send `verify-after-0005.txt` to Claude and stop for review before F3.**

---

## 8. Controlled administrative refresh (F3; separately authorised; the only API-Football step)

### 8.1 What will be requested

| # | Command | Endpoint and parameters | Purpose | Expected | Maximum |
|---|---|---|---|---|---|
| 1 | `ingest-fixtures --competitions 39 --seasons 2026` | `GET /fixtures?league=39&season=2026` | Every Premier League 2026 fixture: results since 8 Nov, status changes (postponements), and kickoff updates for upcoming matches | 1 | 1 |
| 2 | `sync-standings --competitions 39 --season 2026` | `GET /standings?league=39&season=2026` | The current table, for consistent research facts | 1 | 1 |
| | `screener-refresh` (step 9) | none | Local calculation | 0 | 0 (blocked) |
| | **Total** | | | **2** | **2** |

- **Pagination:** neither endpoint pages for one league and season (the existing code issues a
  single request each; the 4 December refresh confirmed one page each).
- **No retries:** `DISKI9_API_FOOTBALL_MAX_RETRIES=0`.
- **Hard cap per command:** `DISKI9_API_FOOTBALL_REQUEST_BUDGET=1`. The client checks it before
  every send, and it counts retries, so each command can make at most one request.
- **Odds:** no odds endpoint is called. State A research is market-free, and odds are not needed.
- **Daily reserve:** the existing safeguard refuses to send when the provider reports fewer than
  500 requests left today. On a plan with a 100-request daily limit, a second request *within the
  same command* would be refused. Each command here makes only one.

### 8.2 Scope: why a Premier League-only refresh is sufficient

- **Goal Model 1.1** fits each league from its own results. The previous season's data (for
  promoted teams' priors) is already stored. Only the current Premier League season needs
  refreshing; the 4 December refresh used the same scope successfully.
- **Fitness and scheduling facts** come from stored fixtures of the research-visible competitions,
  meaning domestic leagues only (European competitions are switched off for research).
  - Every schedule fact carries the disclosure: *"Stored fixtures only: domestic cups, European and
    other competitions are not included…"*.
  - Refreshing European or cup data would not change what the research tools show.
  - Lucy's web research is where midweek European and cup fixtures are found and cited.
  - No cross-competition refresh is needed.
- **Standings:** optional for the Goal Model, but recommended (1 request).
  - Without it, research facts would show a November table beside December results.
  - If you prefer, skip 8.4 and the total becomes 1.
- **Other leagues and odds:** not needed and not requested.

### 8.3 Before running: owner checks (no requests)

- **API-Football dashboard (in your browser):** your plan, its daily limit and today's usage.
  Viewing the dashboard makes no API request.
- **Timing:** run this **after the current matchday's last match has finished**, so every fixture
  before the next matchday has a result.
  - At the time of writing, stored data puts the next matchday at 12–13 December.
  - Running Monday night or Tuesday (7–8 December) leaves time for review, with candidates on
    12–13 December. Kickoffs are confirmed by the refresh itself.
- **Key name:** confirm the key is in the main checkout's `.env` under the expected name. This
  prints only a count, never the value.

```bash
grep -c '^DISKI9_API_FOOTBALL_KEY=' "$HOME/Desktop/diski9/.env"
```

**Expected:** `1`. Anything else: **stop** and report. The name differs or the key is missing.

### 8.4 Run the two commands, one at a time

Each runs in a **subshell** `( … )`: the key and limits exist only for that one command and vanish
afterwards. `OPENAI_API_KEY` and the application database are unset inside it.

**Request 1 of 2: fixtures and results.**

```bash
evalguard && ( unset OPENAI_API_KEY DISKI9_APP_DATABASE_URL DISKI9_DATABASE_URL; export DISKI9_API_FOOTBALL_KEY="$(grep -E '^DISKI9_API_FOOTBALL_KEY=' "$HOME/Desktop/diski9/.env" | tail -n 1 | cut -d= -f2- | sed -E "s/^[\"']//; s/[\"']\$//")" DISKI9_API_FOOTBALL_REQUEST_BUDGET=1 DISKI9_API_FOOTBALL_MAX_RETRIES=0; uv run diski9 --database-url "sqlite:///$EVAL" ingest-fixtures --competitions 39 --seasons 2026 ) 2>&1 | tee "$EVALDIR/reports/refresh-fixtures-$TS.log" | tail -4
```

**Expected:** `39/2026: +0 ~N =M venues=…`, where N is the number of updated fixtures (results and
changes since 15 November), then `API requests: 1`.

**Request 2 of 2: standings** (skip if you decided against it):

```bash
evalguard && ( unset OPENAI_API_KEY DISKI9_APP_DATABASE_URL DISKI9_DATABASE_URL; export DISKI9_API_FOOTBALL_KEY="$(grep -E '^DISKI9_API_FOOTBALL_KEY=' "$HOME/Desktop/diski9/.env" | tail -n 1 | cut -d= -f2- | sed -E "s/^[\"']//; s/[\"']\$//")" DISKI9_API_FOOTBALL_REQUEST_BUDGET=1 DISKI9_API_FOOTBALL_MAX_RETRIES=0; uv run diski9 --database-url "sqlite:///$EVAL" sync-standings --competitions 39 --season 2026 ) 2>&1 | tee "$EVALDIR/reports/refresh-standings-$TS.log" | tail -3
```

**Expected:** `39/2026: new snapshot`.

```bash
env | grep -c '^DISKI9_API_FOOTBALL_KEY=' ; echo "(0 means the key is not in this terminal)"
```

**Expected:** `0`.

### 8.5 If a request fails or the allowance is reached

- **The command stops**, with an error such as a provider error, a timeout or
  `QuotaGuardError: request budget of 1 exhausted`.
  - Nothing is retried.
  - The command's database transaction is rolled back. Only a `failed` row is recorded in the
    copy's `ingestion_runs`.
- **Do not re-run.** Report the log to Claude. A further attempt needs a new, separate
  authorisation, with the count of requests already consumed stated.
- **If request 1 succeeded and request 2 failed:** the fixtures refresh is complete and usable.
  Standings can be retried later with separate approval, or skipped.
- **Request accounting:**
  - each log's `API requests:` line;
  - the `requests` column of the copy's `ingestion_runs` (shown by `verify_eval.py`);
  - your dashboard's usage counter.

  Report all three.

## 9. Goal Model 1.1 baselines and official forecasts (F4; local only; requests blocked)

This command makes no request. To guarantee that:

- the provider URL points at a closed local port;
- the request budget is 0;
- no key is present.

```bash
evalguard && ( unset OPENAI_API_KEY DISKI9_APP_DATABASE_URL DISKI9_DATABASE_URL DISKI9_API_FOOTBALL_KEY; export DISKI9_API_FOOTBALL_BASE_URL=http://127.0.0.1:9/ DISKI9_API_FOOTBALL_REQUEST_BUDGET=0 DISKI9_API_FOOTBALL_MAX_RETRIES=0; uv run diski9 --database-url "sqlite:///$EVAL" screener-refresh --competitions 39 --days 14 ) 2>&1 | tee "$EVALDIR/reports/goal-model-$TS.log" | tail -2
```

**Expected:** one line, `N fixtures: {'inserted': N, 'unchanged': 0, 'superseded': …, 'forecasts_recorded': N, 'retired_old_version': M}`.

- N is the number of upcoming Premier League fixtures in the next 14 days.
- M is the side effect on other competitions' cache rows described above.

**What it writes, in the copy only:**

- **Baseline cache rows:** the current engine with Goal Model 1.1 and its parameter hash, one per
  fixture. These are the baselines that research reads.
- **Official pre-kickoff forecast snapshots** (Goal Model 1.1): insert-only, and protected by the
  existing triggers against update and deletion.

**Order matters.** This step must come **after** step 8.

- Research treats a baseline as stale if any fixture of the same competition changes after it was
  calculated.
- Do not run `ingest-fixtures` again after this step. If another authorised refresh ever happens,
  repeat this step afterwards.

## 10. Verification (F4; read-only)

```bash
uv run python -I "$EVALDIR/scripts/verify_eval.py" "$EVAL" "$PRISTINE" 39 | tee "$EVALDIR/reports/verify-after-refresh.txt"
```

**What each item checks, with the expected result:**

| Item | Expected |
|---|---|
| **Current results** | `latest completed kickoff` is the most recent matchday (5–7 Dec). `kicked off but no final result recorded` is **0**, or only genuinely postponed or abandoned matches, which you can confirm in the listed ids. `matches played per team` is even, or explained by postponements. |
| **Upcoming fixtures** | The next 14 days list the coming matchday(s), status `NS`/`TBD`. |
| **Standings** | `retrieved_at` is today; 20 teams. |
| **Goal Model 1.1** | Active baselines with engine `3.1.0` (or the current engine), all calculated just now. Forecast snapshots show `Goal Model 1.1 | params d85a3cea30e6bc9d` (unless the parameters have since changed in code; the runner prints what it uses). `cutoff` equals the calculation time. |
| **Immutable history** | Original forecast snapshots `missing or changed in copy: 0`; the Goal Model 1.0 rows are still present. Original fixtures `absent from copy: 0`. Original completed results `changed or missing in copy: 0`. A non-zero value here means a correction by the provider: report it and do not proceed. |
| **Requests** | `ingestion_runs` shows the refresh rows with `requests` of 1 each. |

**Original still unchanged:**

```bash
shasum -a 256 "$ORIG" && cat "$EVALDIR/reports/original-sha256-before.txt"
```

**Send `verify-after-refresh.txt`, the three logs and both checksums to Claude. Stop for review
before F5.**

## 11. Seal the evaluation copy and keep a post-refresh backup (F5)

Convert the copy to a self-contained, read-only file, so nothing can change it by accident. Lucy's
runner opens it read-only (`mode=ro`) in any case.

```bash
evalguard && uv run python -I - "$EVAL" <<'PY'
import sqlite3, sys
c = sqlite3.connect(sys.argv[1])
print("checkpoint:", c.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone())
print("journal_mode:", c.execute("PRAGMA journal_mode=DELETE").fetchone()[0])
c.close()
PY
```

```bash
chmod 444 "$EVAL" && ls -l "$EVALDIR" && uv run python -I "$EVALDIR/scripts/backup_store.py" "$EVAL" "$EVALDIR/backups/diski9-phase9-eval-refreshed-$TS.sqlite" && shasum -a 256 "$EVAL" "$EVALDIR/backups/diski9-phase9-eval-refreshed-$TS.sqlite"
```

**Expected:**

- `journal_mode: delete`;
- the store at `-r--r--r--`, with no `-wal` or `-shm` files beside it;
- `BACKUP-CREATED …refreshed….sqlite`.

That post-refresh backup lets the copy be recovered **without** another API request.

## 12. Candidate State A fixtures (read-only; no request; F5)

This is the C2a runbook's step 6, pointed at the evaluation store. It needs no application
database or credential.

```bash
DISKI9_DATABASE_URL="sqlite:///$EVAL" uv run python -m diski9.research_eval.c2a candidates | tee "$EVALDIR/reports/candidates-$TS.json"
```

**Expected:** upcoming Premier League fixtures, each showing:

- `"state": "A"` and `"goal_model_version": "1.1"`;
- `model_params_hash`;
- the canonical stamp `1.1|<fixture>|<home goals>|<away goals>`;
- a future kickoff.

**Choosing the fixture (owner decision, made with Claude):**

- **Timing:** prefer a kickoff **at least 24 hours after** the planned preflight. That leaves time
  to review the preflight and approve the run before kickoff.
- **Avoid fixture changes:** avoid a fixture whose date is marked TBD or likely to move. Do not pick
  a fixture so far ahead that team news is not yet meaningful.
- **Identity:** confirm the home and away teams against the official Premier League fixture list.
  The stamp's fixture id is what the run will seal.
- **Re-checked at the run:** the C2a preflight and run both re-check State A and that kickoff has
  not passed. If the chosen fixture kicks off, or is rescheduled before the run, choose another
  candidate. Never re-run the refresh just to keep a fixture.

**For the C2a preflight and run**, set the store to the evaluation copy in that terminal. Lucy's
runner then reads it read-only, and its process isolation removes any API-Football key and points
the provider URL at a closed port.

```bash
export DISKI9_DATABASE_URL="sqlite:///$HOME/Diski9-Phase9-eval/football/diski9-phase9-eval.sqlite"
```

---

## R. Recovery

| Situation | Action | API requests |
|---|---|---|
| **R1.** Copy unusable before the refresh (failed migration, wrong command) | Delete the evaluation copy and its `-wal`/`-shm` files, then repeat steps 6–7 from the pristine backup. | 0 |
| **R2.** Copy unusable after the refresh | `chmod 600` the broken file and move it aside. Copy the post-refresh backup to `$EVAL` with `cp …/diski9-phase9-eval-refreshed-<TS>.sqlite "$EVAL" && chmod 444 "$EVAL"`. | 0 |
| **R3.** Refresh failed (8.5) | Stop and report. Nothing in the original is affected. A new attempt needs separate authorisation. | as consumed |
| **R4.** Original ever suspected changed | Compare its checksum with `original-sha256-before.txt`. The pristine backup holds a verified copy of every table; restoring the live original is a separate decision. | 0 |

R1 commands:

```bash
chmod 600 "$EVAL" 2>/dev/null; mv "$EVAL" "$EVAL.discarded-$(date -u +%Y%m%dT%H%M%SZ)" && rm -f "$EVAL-wal" "$EVAL-shm" && ls -l "$EVALDIR"
```

Then repeat step 6, with `cp` from the same `$PRISTINE`.

## Separation from Lucy's research runtime (unchanged policy)

- **Lucy cannot reach API-Football.** Lucy, the research service and the C2a runner hold no
  API-Football key and cannot reach the provider. The runner removes any `*API_FOOTBALL*KEY`
  variable and points the provider URL at `127.0.0.1:9`, and its preflight fails if that isolation
  is missing.
- **No silent refresh.** Research preflight and execution only *read* the store (`mode=ro`). They
  cannot refresh, migrate or calculate.
- **Owner-run maintenance only.** The refresh in step 8 is an owner-run administrative operation,
  in a subshell that exists only for that command, separately authorised and logged. It is never
  triggered by Lucy, by a research request or by any user-facing tool.

## Limitations

- **Stale data still passes State A.** State A does not prove data freshness (see the summary
  above). Step 10's results check is the control, and the C2a preflight cannot repeat it.
- **Static snapshot.** Baselines are valid until a same-competition fixture changes in the copy.
  Nothing changes it after step 11, so they stay valid, but they also age. Use them for the
  coming matchday(s) only.
- **Provider corrections.** API-Football can correct past results or kickoff times. A changed
  historical result would show in step 10 as `changed or missing in copy`, and would need review.
- **Schedule facts are domestic-only**, with the existing disclosure.
- **The main app keeps the original's stale data** until a separate decision about the original.
