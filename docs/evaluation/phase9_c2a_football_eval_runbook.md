# Phase 9 C2a preparation, runbook 2: isolated football evaluation store, controlled refresh and Goal Model 1.1 forecasts

**Status:** revised after owner review.

- **Approach accepted.** Scope approved in principle: one fixtures-and-results request plus one
  standings request, at most two in total (D4). Timing approved in principle (D5).
- **Not authorised yet:** execution. Each gate needs explicit approval, and the API-Football
  requests need their own authorisation.
- **What the refresh is:** explicitly authorised **administrative data maintenance**. It is separate
  from Lucy and from all research tooling, which can never request football data.

**Scope:**

- **Read only, never modified:** the original store `~/Desktop/diski9/data/diski9.sqlite`.
- **Created:** the evaluation store, at exactly `~/Diski9-Phase9-eval/football/diski9-phase9-eval.sqlite`,
  outside both Git worktrees.
- **Refreshed:** English Premier League (competition 39), season 2026 only.

## Summary of the approach

### Why an isolated copy

- The original store, its immutable forecast history and the main checkout are untouched, and
  recovery is a file copy.
- **Disadvantages:**
  - The main app keeps the original's stale Goal Model 1.0 data, so its Match Lab figures will not
    match Lucy's baselines. Research records carry their own sealed stamp, so nothing is ambiguous.
  - The copy is a static snapshot.
  - The Goal Model step supersedes older-engine cache rows of other competitions, in the copy only
    (accepted on 4 December).
- **Compatibility:** fixture identity is API-Football's id in both stores and in the application
  database. The copy is a superset of the original, so no stored application reference breaks.

### Three different properties of a baseline (P9-FRESHNESS-DISTINCTION)

| Property | Question it answers | Checked by |
|---|---|---|
| **Underlying data freshness** | Are the stored results complete and recent? Every match that has kicked off has a final result, or is a genuine postponement. | **Only by step 10 of this runbook**, repeated in step 13 before the live run |
| **Calculation freshness** | Has any fixture of the same competition changed in the store since the estimate was calculated? | The State A check (`statistics_stale`), automatically |
| **Provenance and validity** | Which model, parameters and fixture produced the estimate, and is the canonical stamp valid? Which exact forecast record is it? | The State A check, automatically (Goal Model 1.1, parameter hash, stamp), and the C2a baseline fingerprint of the verified forecast record (P9-CP95C2A-BASELINE-RECORD) |

**Dry-run finding:** on a store with results only up to 8 November, running the Goal Model step
**alone** produced valid State A candidates. The calculation was fresh and the provenance valid,
yet the underlying data was a month stale.

- **For this evaluation:** the manual freshness checks (steps 10 and 13) are the control.
- **For production:** the research runtime must not treat valid State A provenance as evidence of
  current data. This is recorded as a mandatory Phase 9 requirement, P9-FRESHNESS-RUNTIME, to be
  resolved before Phase 9 closure. It is not implemented now.

### European competitions: correction

The previous version of this runbook said European competitions were switched off for research.
**That was wrong.**

- **The accepted position:** under the Phase 8 decision (P8-EURO) and CP4C, the Champions League
  (2) and Europa League (3) main stages are **enabled for research**, as `research_enabled=True` in
  the Phase 9 code. Weekly Challenge exclusions are retained.
- **Effect on the schedule tools:** they include stored, research-visible European main-stage
  fixtures as well as domestic leagues. If European fixtures were stored, rest-day facts for Premier
  League teams would include them.
- **What is actually stored:** the stale cloud store holds **no** Champions League or Europa League
  fixtures, and your Mac store very likely holds none either (step 3 checks). Stored schedule facts
  therefore miss European matches entirely.
  - Rest days are labelled "upper bounds" and "stored fixtures only", so the facts remain honest.
  - Lucy's web research finds and cites midweek European and cup fixtures.
- **Scheduling-tool note: corrected** (P9-CP95C2A-SCHEDNOTE, implemented at `89cb7dc` and accepted).
  - **Before:** the note said European competitions are not included.
  - **Now:** it describes stored research-visible fixtures (domestic leagues and accepted European
    main stages, where stored) and the limits of incomplete coverage, with rest days as upper
    bounds.
  - **Unchanged:** eligibility and the calculations.
- **Sufficiency:** the Premier League-only refresh **remains sufficient** for the first State A
  calibration investigation.
  - The Goal Model uses only Premier League results.
  - European scheduling is a qualitative input that Lucy researches and cites.
  - Adding European data would mean new competitions, reference data and more requests. That is not
    proposed and **would need separate approval**.
- **Fixture selection:** if you prefer, choose a fixture in which European midweek congestion is
  less central. This is an owner preference, not a requirement.

## Gates

| Gate | Steps | Changes anything? | API-Football requests |
|---|---|---|---|
| F1 | 0 to 3: setup and read-only checks of the original | No | 0 |
| F2 | 4 to 7: pristine backup, evaluation copy, local schema upgrade | New files only | 0 |
| F3 | 8: controlled refresh (separately authorised) | Evaluation copy only | **expected 2, maximum 2** |
| F4 | 9 to 10: Goal Model 1.1 forecasts, verification | Evaluation copy only | 0 (blocked) |
| F5 | 11 to 12: seal the copy read-only, post-refresh backup, candidates | Permissions and a backup | 0 |
| — | 13: freshness and eligibility re-check immediately before the live run | No | 0 |

Recovery is section R. **Never run several gates in one sitting without review.**

## Conventions and safeguards

- **One terminal**, from `~/Desktop/diski9-p9`. **No comments inside command blocks** (zsh).
- **Failure handling:** `set -o pipefail` (step 0) makes `command | tee … | tail` fail when the
  command fails. Blocks that change something end with `&& echo STEP-OK || echo STEP-FAILED`.
  Continue only after `STEP-OK`.
- **The original's path is exported in your terminal:** `DISKI9_DATABASE_URL` currently points at
  the **original**. Step 0 unsets it, and every command that writes passes the evaluation path
  explicitly.
- **Target guard:** `guard.py` (step 1) protects every write and recovery command. It refuses unless:
  - the target is exactly the evaluation path;
  - its fully resolved path is that same text (no symbolic link anywhere in it);
  - it lies outside both Git worktrees;
  - it is not the original, compared by resolved path and by device and inode, which also catches
    hard links.

  It also enforces three modes:
  - `new` refuses if anything exists at the target or beside it, so an evaluation store is never
    overwritten;
  - `existing` requires a regular, singly linked file;
  - `retire`, for recovery only, requires `--recovery-approved`, and renames rather than deletes.

  An offline test of 13 cases (symbolic link to the original, hard link, symlinked parent
  directory, wrong path, overwrite, a stale `-wal` file, retire with and without approval) behaved
  as specified.
- **API-Football credential:** loaded only in step 8, inside a one-command subshell. It is never
  exported, printed, or present while Lucy's runner or any research command runs.

---

## F1 — setup and read-only checks

### 0. Terminal setup (repeat in every new terminal session)

```bash
set -o pipefail && set -o | grep -i pipefail
```

**Expected:** `pipefail on`.

```bash
cd ~/Desktop/diski9-p9 && git log --oneline -1 && git status --short
```

**Expected:** `831afc7 …` (or later), and an empty status.

```bash
unset DISKI9_DATABASE_URL DISKI9_APP_DATABASE_URL DISKI9_API_FOOTBALL_KEY DISKI9_API_FOOTBALL_BASE_URL DISKI9_API_FOOTBALL_REQUEST_BUDGET DISKI9_API_FOOTBALL_MAX_RETRIES OPENAI_API_KEY
```

```bash
export ORIG="$HOME/Desktop/diski9/data/diski9.sqlite" EVALDIR="$HOME/Diski9-Phase9-eval/football" && export EVAL="$EVALDIR/diski9-phase9-eval.sqlite" && mkdir -p "$EVALDIR/backups" "$EVALDIR/scripts" "$EVALDIR/reports" && chmod -R go-rwx "$HOME/Diski9-Phase9-eval" && echo "$ORIG" && echo "$EVAL"
```

### 1. Write the six helper scripts (files only; nothing is run)

```bash
cat > "$EVALDIR/scripts/guard.py" <<'PY'
"""Target guard for the Phase 9 football evaluation store (read-only checks, except
``retire``). Usage: guard.py new|existing|retire EVAL ORIG [--recovery-approved]

* every mode: EVAL must be exactly ~/Diski9-Phase9-eval/football/diski9-phase9-eval.sqlite,
  its fully resolved path must equal that text (no symbolic link anywhere in the path),
  it must lie outside both Git worktrees and must not resolve to the original;
* new: nothing may exist at EVAL (not even a dangling link) or beside it (-wal, -shm,
  -journal), so an existing evaluation store is never overwritten;
* existing: EVAL is a regular file with one link and is not the original's file (device
  and inode differ);
* retire (recovery only, needs --recovery-approved): the existing checks, then EVAL and
  its side files are renamed aside with a timestamp. Nothing is deleted."""
import os
import sys
import time

HOME = os.path.expanduser("~")
EXPECTED = os.path.join(HOME, "Diski9-Phase9-eval", "football", "diski9-phase9-eval.sqlite")
WORKTREES = [os.path.join(HOME, "Desktop", "diski9"), os.path.join(HOME, "Desktop", "diski9-p9")]
SIDES = ("-wal", "-shm", "-journal")


def refuse(msg):
    print(f"REFUSED: {msg}")
    sys.exit(3)


if len(sys.argv) < 4 or sys.argv[1] not in ("new", "existing", "retire"):
    refuse("usage: guard.py new|existing|retire EVAL ORIG [--recovery-approved]")
mode, ev, orig = sys.argv[1], sys.argv[2], sys.argv[3]
if ev != EXPECTED:
    refuse(f"the target is not exactly {EXPECTED}")
real = os.path.realpath(ev)
if real != EXPECTED:
    refuse(f"the target path resolves elsewhere ({real}); symbolic links are not accepted")
for wt in WORKTREES:
    wt_real = os.path.realpath(wt)
    if real == wt_real or real.startswith(wt_real + os.sep):
        refuse("the target is inside a Git worktree")
if not os.path.isfile(orig):
    refuse("the original store was not found, so its identity cannot be compared")
orig_real = os.path.realpath(orig)
if real == orig_real:
    refuse("the target resolves to the original store")
o = os.stat(orig_real)

if mode == "new":
    if os.path.lexists(ev):
        refuse("an evaluation store already exists; it is never overwritten (recovery: retire it first)")
    for s in SIDES:
        if os.path.lexists(ev + s):
            refuse(f"{os.path.basename(ev + s)} exists beside the target")
    print(f"TARGET OK (new): {ev}")
    sys.exit(0)

if os.path.islink(ev) or not os.path.isfile(ev):
    refuse("the evaluation store does not exist as a regular file")
st = os.lstat(ev)
if (st.st_dev, st.st_ino) == (o.st_dev, o.st_ino):
    refuse("the target is the same file as the original store")
if st.st_nlink != 1:
    refuse(f"the target has {st.st_nlink} hard links; expected exactly 1")
if mode == "existing":
    print(f"TARGET OK (existing): {ev}")
    sys.exit(0)

if "--recovery-approved" not in sys.argv[4:]:
    refuse("retiring the evaluation store needs explicit recovery approval (--recovery-approved)")
stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
for path in (ev, *(ev + s for s in SIDES)):
    if os.path.lexists(path):
        dest = f"{path}.retired-{stamp}"
        os.rename(path, dest)
        print("retired", os.path.basename(path), "->", os.path.basename(dest))
print(f"TARGET RETIRED: {ev}")
PY
```

```bash
cat > "$EVALDIR/scripts/backup_store.py" <<'PY'
"""Consistent copy of a SQLite football store with the SQLite online backup API.
The source is opened read-only; the target must not exist. Usage: SRC DST"""
import os
import sqlite3
import sys

src, dst = sys.argv[1], sys.argv[2]
if os.path.lexists(dst):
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
every table's row count and content digest in both. Usage: ORIGINAL COPY
Exits 1 unless every table is identical."""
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
integrity = b.execute("PRAGMA integrity_check").fetchone()[0]
fk = len(b.execute("PRAGMA foreign_key_check").fetchall())
print("copy integrity_check:", integrity)
print("copy foreign_key_check violations:", fk)
print("versions:", a.execute("SELECT version_num FROM alembic_version").fetchone()[0],
      b.execute("SELECT version_num FROM alembic_version").fetchone()[0])
da, db = digests(a), digests(b)
same = integrity == "ok" and fk == 0
for t in sorted(set(da) | set(db)):
    flag = "same" if da.get(t) == db.get(t) else "DIFFERENT"
    same &= flag == "same"
    print(f"{t:28} original {da.get(t)}  copy {db.get(t)}  {flag}")
print("ALL-TABLES-IDENTICAL" if same else "TABLES-DIFFER")
sys.exit(0 if same else 1)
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
names = dict(q(e, "SELECT id, name FROM teams"))
past_open = sorted((ts(k), i, s, h, a) for i, k, s, h, a, _ in fx if s not in DONE and ts(k) < now)
print("kicked off but no final result recorded:", len(past_open))
for k, i, s, h, a in past_open:  # complete list, never truncated
    print("  ", i, k.isoformat(), s, names.get(h, h), "v", names.get(a, a))
print("latest fixture update:", max((str(r[5]) for r in fx), default=None))
played = {}
for i, k, s, h, a, _ in fx:
    if s in DONE:
        played[h] = played.get(h, 0) + 1
        played[a] = played.get(a, 0) + 1
print("matches played per team (min/max):", min(played.values(), default=0),
      max(played.values(), default=0))

print("\n== upcoming (next 14 days, status NS/TBD)")
up = sorted((ts(k), i, h, a) for i, k, s, h, a, _ in fx if s in ("NS", "TBD") and now < ts(k) <= now + timedelta(days=14))
print("count:", len(up))
for k, i, h, a in up[:12]:
    print("  ", i, k.isoformat(), names.get(h, h), "v", names.get(a, a))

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
cat > "$EVALDIR/scripts/pre_run_check.py" <<'PY'
"""Read-only pre-run freshness check for one fixture. Lists EVERY stored fixture of
either selected team (all stored competitions) that has kicked off without a final
result (no truncation), and checks the selected fixture is still unplayed with a future
kickoff. Exit 0: no gaps. Exit 3: the only gaps are postponed, cancelled or abandoned
matches (confirm each manually). Exit 1: any other gap, or the fixture is not eligible.
Usage: pre_run_check.py EVAL_STORE FIXTURE_ID"""
import sqlite3
import sys
from datetime import UTC, datetime

DONE = ("FT", "AET", "PEN")
NOT_PLAYED = ("PST", "CANC", "ABD", "AWD", "WO")


def ts(v):
    d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=UTC)


ev, fid = sys.argv[1], int(sys.argv[2])
c = sqlite3.connect(f"file:{ev}?mode=ro", uri=True)
now = datetime.now(UTC)
SEL = ("SELECT f.id, f.kickoff_utc, f.status_short, f.competition_id, f.home_team_id, "
       "f.away_team_id, h.name, a.name, f.ft_home, f.ft_away FROM fixtures f "
       "JOIN teams h ON h.id = f.home_team_id JOIN teams a ON a.id = f.away_team_id ")
fx = c.execute(SEL + "WHERE f.id = ?", (fid,)).fetchone()
if fx is None:
    print("NOT ELIGIBLE: the fixture is not in the store")
    sys.exit(1)
print("now (UTC):", now.isoformat(timespec="seconds"))
print("selected:", fx[0], fx[6], "v", fx[7], "| kickoff", ts(fx[1]).isoformat(), "| status", fx[2])
eligible = fx[2] in ("NS", "TBD") and ts(fx[1]) > now
teams = (fx[4], fx[5])
rows = c.execute(SEL + "WHERE (f.home_team_id IN (?, ?) OR f.away_team_id IN (?, ?)) AND f.id <> ? "
                 "ORDER BY f.kickoff_utc", (*teams, *teams, fid)).fetchall()
for team_id, name in ((fx[4], fx[6]), (fx[5], fx[7])):
    played = [r for r in rows if team_id in (r[4], r[5]) and r[2] in DONE]
    last = played[-1] if played else None
    print(f"latest completed for {name}:",
          f"{ts(last[1]).isoformat()} {last[6]} {last[8]}-{last[9]} {last[7]} (competition {last[3]})"
          if last else "none")
gaps = [r for r in rows if ts(r[1]) < now and r[2] not in DONE]
print("unresolved matches involving either selected team (complete list):", len(gaps))
for r in gaps:
    kind = "postponed/cancelled/abandoned - confirm" if r[2] in NOT_PLAYED else "MISSING RESULT"
    print("  ", r[0], ts(r[1]).isoformat(), r[2], r[6], "v", r[7], f"(competition {r[3]})", "-", kind)
hard = [r for r in gaps if r[2] not in NOT_PLAYED]
if not eligible:
    print("RESULT: NOT ELIGIBLE (the selected fixture is not unplayed with a future kickoff)")
    sys.exit(1)
if hard:
    print("RESULT: STOP - missing results for a selected team; the baseline is materially stale")
    sys.exit(1)
if gaps:
    print("RESULT: CONFIRM MANUALLY - only postponed, cancelled or abandoned matches")
    sys.exit(3)
print("RESULT: OK - no unresolved match involves either selected team")
sys.exit(0)
PY
```

```bash
cat > "$EVALDIR/scripts/allowance.py" <<'PY'
"""Local guard for the owner-authorised API-Football allowance: in total, one
``fixtures`` request and one ``standings`` request. A slot is claimed exclusively BEFORE
its command runs and is never released, so an unsuccessful, interrupted or uncertain
request still counts. There is no reset: a further request needs a new owner
authorisation. Usage: allowance.py DIR status | claim SLOT | record SLOT succeeded|failed"""
import os
import sys
import time

SLOTS = ("fixtures", "standings")
d, action = sys.argv[1], sys.argv[2]
os.makedirs(d, mode=0o700, exist_ok=True)


def path(slot):
    return os.path.join(d, f"{slot}.claimed")


def stamp():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


if action == "status":
    for s in SLOTS:
        p = path(s)
        print(f"{s}:", open(p).read().strip().replace("\n", " | ") if os.path.exists(p) else "unused")
    sys.exit(0)
slot = sys.argv[3] if len(sys.argv) > 3 else None
if slot not in SLOTS:
    print("REFUSED: the slot must be fixtures or standings")
    sys.exit(2)
if action == "claim":
    try:
        fd = os.open(path(slot), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o400)
    except FileExistsError:
        print(f"REFUSED: the {slot} request was already attempted; its allowance is used "
              "(no reset without a new owner authorisation)")
        sys.exit(3)
    os.write(fd, f"attempted {stamp()} (counted from the claim)\n".encode())
    os.close(fd)
    print(f"CLAIMED {slot}: counted as one request from now")
    sys.exit(0)
if action == "record" and len(sys.argv) > 4 and sys.argv[4] in ("succeeded", "failed"):
    p = path(slot)
    if not os.path.exists(p):
        print("REFUSED: nothing was claimed for this slot")
        sys.exit(2)
    os.chmod(p, 0o600)
    with open(p, "a") as f:
        f.write(f"outcome {sys.argv[4]} {stamp()}\n")
    os.chmod(p, 0o400)
    print(f"RECORDED {slot}: {sys.argv[4]} (still counted)")
    sys.exit(0)
print("REFUSED: usage: allowance.py DIR status | claim SLOT | record SLOT succeeded|failed")
sys.exit(2)
PY
```

```bash
ls -l "$EVALDIR/scripts" && uv run python -I "$EVALDIR/scripts/guard.py" new "$EVAL" "$ORIG" && uv run python -I "$EVALDIR/scripts/allowance.py" "$EVALDIR/allowance" status
```

**Expected:**

- the six `.py` files;
- then `TARGET OK (new): …`, because nothing exists yet at the evaluation path;
- then `fixtures: unused` and `standings: unused`.

### 2. Processes using the original store (read-only)

```bash
lsof "$ORIG" 2>/dev/null; ps aux | grep -E 'diski9 (serve|scheduler|jobs)|gunicorn|waitress' | grep -v grep
```

**Expected:** nothing listed. If the main app or scheduler is running, stop it normally first.

### 3. Original store: fingerprint and state (read-only)

```bash
shasum -a 256 "$ORIG" | tee "$EVALDIR/reports/original-sha256-before.txt" && stat -f '%z bytes, modified %Sm, inode %i' "$ORIG" | tee -a "$EVALDIR/reports/original-sha256-before.txt"
```

```bash
uv run python -I -c "import sqlite3,sys; c=sqlite3.connect('file:'+sys.argv[1]+'?mode=ro',uri=True); print('version', c.execute('select version_num from alembic_version').fetchone()[0]); print('integrity', c.execute('pragma integrity_check').fetchone()[0]); print('forecasts by Goal Model', c.execute('select goal_model_version, count(*) from forecast_snapshots group by 1').fetchall()); print('stored European fixtures (UCL 2, UEL 3)', c.execute('select competition_id, count(*) from fixtures where competition_id in (2,3) group by 1').fetchall())" "$ORIG"
```

**Expected:**

- version `0004` and integrity `ok`;
- forecasts include Goal Model `1.0`;
- stored European fixtures `[]`, meaning none stored. If any are listed, report the counts; this
  changes nothing in the refresh scope.

**End of F1: send the outputs and stop.**

---

## F2 — pristine backup, evaluation copy, local schema upgrade (separate approval)

### 4. Pristine backup of the original

```bash
export TS="$(date -u +%Y%m%dT%H%M%SZ)" && export PRISTINE="$EVALDIR/backups/diski9-original-$TS.sqlite" && echo "$PRISTINE"
```

```bash
uv run python -I "$EVALDIR/scripts/backup_store.py" "$ORIG" "$PRISTINE" && ls -l "$EVALDIR/backups" && echo STEP-OK || echo STEP-FAILED
```

**Expected:** `BACKUP-CREATED diski9-original-<TS>.sqlite`, with mode `-r--------`, then `STEP-OK`.

### 5. Verify the backup against the original (read-only)

```bash
uv run python -I "$EVALDIR/scripts/compare_stores.py" "$ORIG" "$PRISTINE" | tee "$EVALDIR/reports/pristine-compare.txt" | tail -25 && echo STEP-OK || echo STEP-FAILED
```

**Expected:** integrity `ok`, 0 foreign-key violations, versions `0004 0004`, every table `same`,
`ALL-TABLES-IDENTICAL`, then `STEP-OK`.

```bash
shasum -a 256 "$ORIG" && head -1 "$EVALDIR/reports/original-sha256-before.txt" && (cd "$EVALDIR/backups" && shasum -a 256 "diski9-original-$TS.sqlite" | tee "diski9-original-$TS.sha256")
```

**Expected:** the first two checksums are identical (the original is unchanged). The third is the
backup's own checksum, kept for recovery.

### 6. Create the evaluation copy (guarded; never overwrites)

```bash
uv run python -I "$EVALDIR/scripts/guard.py" new "$EVAL" "$ORIG" && (cd "$EVALDIR/backups" && shasum -a 256 -c "diski9-original-$TS.sha256") && cp "$PRISTINE" "$EVAL" && chmod 600 "$EVAL" && cmp "$PRISTINE" "$EVAL" && uv run python -I "$EVALDIR/scripts/guard.py" existing "$EVAL" "$ORIG" && echo STEP-OK || echo STEP-FAILED
```

**Expected:** `TARGET OK (new)`, then the pristine backup's checksum `OK`, then
`TARGET OK (existing)`, then `STEP-OK`.

**The `.sha256` file:** step 5 writes it with the backup's absolute path. If `shasum -c` reports
that the file cannot be found, run step 5's last command again from inside
`"$EVALDIR/backups"` so the file holds a relative name.

### 7. Local schema upgrade of the evaluation copy only: 0004 to 0005

- **Why it's needed:** current Phase 9 code reads `fixture_versions` for fixture identity in every
  research input. Without it, `candidates` and `preflight` fail.
- **What it does:** additive only. It adds one table and its triggers, plus one truthful
  initialisation row per existing fixture.

```bash
uv run python -I "$EVALDIR/scripts/guard.py" existing "$EVAL" "$ORIG" && uv run diski9 --database-url "sqlite:///$EVAL" init-db 2>&1 | tee "$EVALDIR/reports/migrate-0005-$TS.log" | tail -2 && echo STEP-OK || echo STEP-FAILED
```

**Expected:** `Running upgrade 0004 -> 0005 …`, then `Database at sqlite:///…/Diski9-Phase9-eval/football/diski9-phase9-eval.sqlite migrated to head`,
then `STEP-OK`.

```bash
uv run python -I "$EVALDIR/scripts/verify_eval.py" "$EVAL" "$PRISTINE" 39 | tee "$EVALDIR/reports/verify-after-0005.txt" && echo STEP-OK || echo STEP-FAILED
```

**Expected:**

- `store version: 0005` and integrity `ok`;
- original forecast snapshots `missing or changed in copy: 0`;
- `absent from copy: 0`, and completed results `changed or missing in copy: 0`;
- fixture versions present for every fixture.

The results section shows how stale the copy is.

**SQLite migrations are not transactional.** If this step fails part-way, use R1.

**End of F2: send `verify-after-0005.txt` and stop.**

---

## F3 — controlled administrative refresh (separately authorised; the only API-Football step)

### 8.1 Requests (scope approved in principle, D4)

| # | Command | Endpoint | Purpose | Expected | Maximum |
|---|---|---|---|---|---|
| 1 | `ingest-fixtures --competitions 39 --seasons 2026` | `GET /fixtures?league=39&season=2026` | Results since mid-November, postponements and status changes, kickoff updates | 1 | 1 |
| 2 | `sync-standings --competitions 39 --season 2026` | `GET /standings?league=39&season=2026` | The current table, for consistent research facts | 1 | 1 |
| | `screener-refresh` (step 9) | none | Local calculation | 0 | 0 |
| | **Total** | | | **2** | **2** |

- **No pagination:** each command issues a single request.
- **No retries:** `DISKI9_API_FOOTBALL_MAX_RETRIES=0`.
- **Per-command cap:** `DISKI9_API_FOOTBALL_REQUEST_BUDGET=1`, checked before every send and
  counting retries.
- **Nothing else:** no odds, no other competition, no other endpoint.
- **Daily reserve:** the existing safeguard also refuses when the provider reports fewer than 500
  requests left today. It applies only within a command, and each command makes one request.

### 8.2 Before running: owner checks (no requests)

- **API-Football dashboard (browser):** your plan, daily limit and today's usage.
- **Match completion (D5):** confirm on the official Premier League results that **every match of
  the current matchday has finished**, including any Monday match. Do not rely on the provisional
  7–8 December date.
- **Key name** (prints only a count):

```bash
grep -c '^DISKI9_API_FOOTBALL_KEY=' "$HOME/Desktop/diski9/.env"
```

**Expected:** `1`. Otherwise **stop**.

### 8.3 Local allowance guard (prevents accidental repetition)

The authorisation covers **one fixtures request and one standings request in total**, across all
sessions.

- **Claimed first:** each slot is claimed by `allowance.py` **before** its command runs, using an
  exclusive file in `"$EVALDIR/allowance"`.
- **Never released:** a failed, interrupted (Ctrl-C, closed terminal, power loss) or uncertain
  attempt therefore still counts.
- **Repetition refused:** running either block a second time refuses before anything is sent.
- **No reset:** there is no reset command. A further request needs a new owner authorisation, and
  the claim files are kept as the record.

```bash
uv run python -I "$EVALDIR/scripts/allowance.py" "$EVALDIR/allowance" status
```

**Expected:** `fixtures: unused`, `standings: unused`.

### 8.4 Request 1 of 2: fixtures and results

This block does the following, in order:

1. checks the target;
2. claims the `fixtures` slot (refusing if already used);
3. runs the one command in a subshell;
4. records the outcome. A success marker is written **only** if the command succeeded **and**
   logged exactly one request.

```bash
uv run python -I "$EVALDIR/scripts/guard.py" existing "$EVAL" "$ORIG" && uv run python -I "$EVALDIR/scripts/allowance.py" "$EVALDIR/allowance" claim fixtures && { ( unset OPENAI_API_KEY DISKI9_APP_DATABASE_URL DISKI9_DATABASE_URL; export DISKI9_API_FOOTBALL_KEY="$(grep -E '^DISKI9_API_FOOTBALL_KEY=' "$HOME/Desktop/diski9/.env" | tail -n 1 | cut -d= -f2- | sed -E "s/^[\"']//; s/[\"']\$//")" DISKI9_API_FOOTBALL_REQUEST_BUDGET=1 DISKI9_API_FOOTBALL_MAX_RETRIES=0; uv run diski9 --database-url "sqlite:///$EVAL" ingest-fixtures --competitions 39 --seasons 2026 ) 2>&1 | tee "$EVALDIR/reports/refresh-fixtures-$TS.log" | tail -4 && grep -q '^API requests: 1$' "$EVALDIR/reports/refresh-fixtures-$TS.log" && touch "$EVALDIR/reports/request1-ok-$TS" && uv run python -I "$EVALDIR/scripts/allowance.py" "$EVALDIR/allowance" record fixtures succeeded && echo REQUEST-1-OK || { uv run python -I "$EVALDIR/scripts/allowance.py" "$EVALDIR/allowance" record fixtures failed; echo "REQUEST-1-FAILED (counted as used)"; }; }
```

**Expected:**

- `TARGET OK (existing)` and `CLAIMED fixtures`;
- `39/2026: +0 ~N =M venues=…` and `API requests: 1`;
- `RECORDED fixtures: succeeded`, then `REQUEST-1-OK`.

**If it prints `REFUSED: the fixtures request was already attempted`,** nothing was sent; stop.

**On `REQUEST-1-FAILED`: stop.** The slot stays used. Report the log (8.6).

### 8.5 Request 2 of 2: standings (only after a successful request 1)

```bash
[ -f "$EVALDIR/reports/request1-ok-$TS" ] && uv run python -I "$EVALDIR/scripts/guard.py" existing "$EVAL" "$ORIG" && uv run python -I "$EVALDIR/scripts/allowance.py" "$EVALDIR/allowance" claim standings && { ( unset OPENAI_API_KEY DISKI9_APP_DATABASE_URL DISKI9_DATABASE_URL; export DISKI9_API_FOOTBALL_KEY="$(grep -E '^DISKI9_API_FOOTBALL_KEY=' "$HOME/Desktop/diski9/.env" | tail -n 1 | cut -d= -f2- | sed -E "s/^[\"']//; s/[\"']\$//")" DISKI9_API_FOOTBALL_REQUEST_BUDGET=1 DISKI9_API_FOOTBALL_MAX_RETRIES=0; uv run diski9 --database-url "sqlite:///$EVAL" sync-standings --competitions 39 --season 2026 ) 2>&1 | tee "$EVALDIR/reports/refresh-standings-$TS.log" | tail -3 && uv run python -I "$EVALDIR/scripts/allowance.py" "$EVALDIR/allowance" record standings succeeded && echo REQUEST-2-OK || { uv run python -I "$EVALDIR/scripts/allowance.py" "$EVALDIR/allowance" record standings failed; echo "REQUEST-2-FAILED (counted as used)"; }; } || echo "REFUSED before any request (request 1 marker missing, target or allowance)"
```

**Expected:** `CLAIMED standings`, `39/2026: new snapshot`, `RECORDED standings: succeeded`, then
`REQUEST-2-OK`.

```bash
uv run python -I "$EVALDIR/scripts/allowance.py" "$EVALDIR/allowance" status && env | grep -c '^DISKI9_API_FOOTBALL_KEY=' ; echo "(0 means the key is not in this terminal)"
```

**Expected:** both slots show `attempted … | outcome succeeded`, then `0`.

### 8.6 If a request fails or the allowance is reached

- **The command stops**, with a provider error, a timeout or `QuotaGuardError`.
  - Nothing is retried.
  - Its database transaction is rolled back. Only a `failed` row is recorded in the copy's
    `ingestion_runs`.
- **Do not re-run.** The allowance guard refuses anyway. Report the log.
  - A failed or uncertain attempt counts as consumed.
  - Any further attempt needs a new authorisation that states the requests already consumed, and a
    new, separately named allowance directory. The existing claims are never deleted.
- **Request 1 succeeded but request 2 failed:** the results refresh is usable. Standings can be
  retried later only with separate approval.
- **Report the request count from three sources:**
  - each log's `API requests:` line;
  - `ingestion_runs.requests` (step 10);
  - your dashboard counter.

## F4 — Goal Model 1.1 baselines and verification

### 9. Goal Model 1.1 baselines and official forecasts (local; requests blocked)

```bash
[ -f "$EVALDIR/reports/request1-ok-$TS" ] && uv run python -I "$EVALDIR/scripts/guard.py" existing "$EVAL" "$ORIG" && ( unset OPENAI_API_KEY DISKI9_APP_DATABASE_URL DISKI9_DATABASE_URL DISKI9_API_FOOTBALL_KEY; export DISKI9_API_FOOTBALL_BASE_URL=http://127.0.0.1:9/ DISKI9_API_FOOTBALL_REQUEST_BUDGET=0 DISKI9_API_FOOTBALL_MAX_RETRIES=0; uv run diski9 --database-url "sqlite:///$EVAL" screener-refresh --competitions 39 --days 14 ) 2>&1 | tee "$EVALDIR/reports/goal-model-$TS.log" | tail -2 && echo STEP-OK || echo STEP-FAILED
```

**Expected:** `N fixtures: {'inserted': N, 'unchanged': 0, …, 'forecasts_recorded': N, 'retired_old_version': M}`,
then `STEP-OK`.

**What it writes, in the copy only:**

- Goal Model 1.1 baseline cache rows, which research reads;
- insert-only official forecast snapshots.

**Order matters.** This step must come after the results refresh. Never run `ingest-fixtures`
again afterwards: any later change to a Premier League fixture in the copy makes these baselines
stale.

### 10. Verification: underlying data freshness, calculation and history (read-only)

```bash
uv run python -I "$EVALDIR/scripts/verify_eval.py" "$EVAL" "$PRISTINE" 39 | tee "$EVALDIR/reports/verify-after-refresh.txt" && echo STEP-OK || echo STEP-FAILED
```

| Item | Expected |
|---|---|
| **Underlying data freshness** | `latest completed kickoff` is the most recent matchday. `kicked off but no final result recorded` is **0**, or only genuinely postponed or abandoned matches, which you confirm by fixture id against the official results. `matches played per team` is even, or explained by postponements. |
| **Upcoming fixtures** | The coming matchday(s), with status `NS`/`TBD`. |
| **Standings** | `retrieved_at` is today; 20 teams. |
| **Calculation freshness and provenance** | Active baselines all calculated just now. Forecast snapshots show `Goal Model 1.1 | params …` (expected `d85a3cea30e6bc9d` unless the code's parameters have changed). `cutoff` equals the calculation time. |
| **Immutable history** | Original forecast snapshots `missing or changed: 0`; the 1.0 rows are still present. Original fixtures `absent: 0`. Original completed results `changed or missing: 0`. A non-zero value means a provider correction: report it and do not proceed. |
| **Requests** | The newest `ingestion_runs` rows show `requests` of 1 each. |

```bash
shasum -a 256 "$ORIG" && head -1 "$EVALDIR/reports/original-sha256-before.txt"
```

**Expected:** identical. **End of F4: send the report, logs and checksums, then stop.**

## F5 — seal, backup and candidates

### 11. Seal the evaluation copy read-only and keep a post-refresh backup

```bash
uv run python -I "$EVALDIR/scripts/guard.py" existing "$EVAL" "$ORIG" && uv run python -I - "$EVAL" <<'PY'
import sqlite3, sys
c = sqlite3.connect(sys.argv[1])
print("checkpoint:", c.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone())
print("journal_mode:", c.execute("PRAGMA journal_mode=DELETE").fetchone()[0])
c.close()
PY
```

```bash
chmod 444 "$EVAL" && ls -l "$EVALDIR" && uv run python -I "$EVALDIR/scripts/backup_store.py" "$EVAL" "$EVALDIR/backups/diski9-phase9-eval-refreshed-$TS.sqlite" && shasum -a 256 "$EVAL" | tee "$EVALDIR/reports/sealed-sha256.txt" && (cd "$EVALDIR/backups" && shasum -a 256 "diski9-phase9-eval-refreshed-$TS.sqlite" | tee "diski9-phase9-eval-refreshed-$TS.sha256") && echo STEP-OK || echo STEP-FAILED
```

**Expected:**

- `journal_mode: delete`;
- the store at `-r--r--r--`, with no `-wal` or `-shm` files;
- `BACKUP-CREATED`, then `STEP-OK`.

The post-refresh backup allows recovery without further requests.

### 12. Candidate State A fixtures (read-only; no request)

```bash
DISKI9_DATABASE_URL="sqlite:///$EVAL" uv run python -m diski9.research_eval.c2a candidates | tee "$EVALDIR/reports/candidates-$TS.json"
```

**Expected:** upcoming Premier League fixtures, each with `"state": "A"`,
`"goal_model_version": "1.1"`, `model_params_hash`, the canonical stamp, a future kickoff and a
`baseline_fingerprint` (`bfp1:…`) with its `forecast_record`. A candidate whose
`baseline_fingerprint` is `null` has a `baseline_binding_problem` and cannot be used.

**State A here means calculation freshness and provenance only.** Data freshness comes from
step 10.

**Choosing the fixture (owner, with Claude):**

- a kickoff at least 24 hours after the planned preflight;
- not marked TBD or likely to move;
- teams confirmed against the official fixture list;
- optionally, one in which European congestion is less central (see above).

## 13. Immediately before the live run: freshness and eligibility re-check (read-only)

Run this in the same session as the C2a preflight and run, right before them.

```bash
uv run python -I "$EVALDIR/scripts/guard.py" existing "$EVAL" "$ORIG" && [ "$(shasum -a 256 "$EVAL" | cut -d' ' -f1)" = "$(cut -d' ' -f1 "$EVALDIR/reports/sealed-sha256.txt")" ] && echo STORE-UNCHANGED-SINCE-SEALING && uv run python -I "$EVALDIR/scripts/verify_eval.py" "$EVAL" "$PRISTINE" 39 | sed -n '1,25p'
```

Complete check of the chosen fixture's two teams. It covers every stored competition and prints
every unresolved match, never truncated. Replace `<fixture_id>`:

```bash
uv run python -I "$EVALDIR/scripts/pre_run_check.py" "$EVAL" <fixture_id> | tee "$EVALDIR/reports/pre-run-check.txt"; echo "exit status: $?"
```

**Reading the result (exit status of the script itself):**

| Exit | Meaning |
|---|---|
| `0` | `RESULT: OK`. No unresolved match involves either team. |
| `3` | `RESULT: CONFIRM MANUALLY`. Only postponed, cancelled or abandoned matches. Confirm each listed id against the official results before going on. |
| `1` | `RESULT: STOP`. A selected team has a missing result, or the fixture is not unplayed with a future kickoff. **Do not proceed.** A new refresh needs separate approval. |

With `pipefail` on, `$?` after `tee` is the script's own status.

```bash
DISKI9_DATABASE_URL="sqlite:///$EVAL" uv run python -m diski9.research_eval.c2a candidates | grep -E '"fixture_id"|"home_team"|"away_team"|"kickoff"|"state"|"stamp"'
```

Proceed only if all of these hold:

1. **The store is unchanged since sealing:** `STORE-UNCHANGED-SINCE-SEALING` is printed. This is
   the whole-store procedural control. The C2a runner separately binds the run to the exact
   forecast record you reviewed (its baseline fingerprint), so a recalculated forecast is refused
   even if it rounds to the same goals.
2. **`pre_run_check.py` exited `0`**, or `3` with every listed match confirmed as genuinely
   postponed, cancelled or abandoned.
3. **Manual comparison with the official Premier League results and fixture list** (owner;
   mandatory).
   - **Why:** the script can only list fixtures that are in the store. A match missing from the
     store entirely cannot appear among its unresolved fixtures.
   - **For each selected team,** the official site's latest completed match (date, opponent,
     score) must equal the script's `latest completed for …` line.
   - **No completed match is missing from the store.** No completed Premier League match of either
     team since the refresh may be absent.
   - **The selected fixture** must appear on the official fixture list with the same teams, date
     and kickoff time.
   - **If anything differs or is missing:** stop. No API-Football request is made to resolve it,
     and a new refresh needs separate approval.
   - **Scope:** this is a manual evaluation safeguard for C2a, not a production feature
     (P9-FRESHNESS-RUNTIME remains open).
   - The script evaluates the complete set of the two teams' stored fixtures.
   - The general `verify_eval.py` report is context only. It is not the basis for this decision.
4. **The chosen fixture is still listed** as State A, with the same stamp and the same baseline
   fingerprint as in the reviewed preflight.
5. **Kickoff is still in the future**, with enough time for the run. The C2a preflight and run
   re-check State A and kickoff.

**What never happens to stale data:** no silent refresh, and no API-Football request.

---

## R. Recovery (every action guarded; nothing deleted)

| Situation | Action | API requests |
|---|---|---|
| **R1.** Copy unusable before the refresh | Retire it (approved recovery), then repeat step 6 from the pristine backup. | 0 |
| **R2.** Copy unusable after the refresh | Retire it, then restore the post-refresh backup (commands below). | 0 |
| **R3.** Refresh failed | Stop and report (8.6). A new attempt needs separate authorisation. | as consumed |
| **R4.** Original suspected changed | Compare its checksum with `original-sha256-before.txt`. Every table of the original is held in the pristine backup. Restoring the live original is a separate decision. | 0 |

**Retire the evaluation store** (explicit recovery approval, given by typing the flag).

- **The guard runs first,** before any permission change, rename or other filesystem action.
  `guard.py retire` performs the checks (exact path, no symbolic link, not the original by path,
  device and inode, a single link) and only then renames the file aside.
- **No permission change is needed:** a rename needs only the folder's permission.
- **Effect:** a symbolic or hard link to the original can never cause the original to be touched.

```bash
uv run python -I "$EVALDIR/scripts/guard.py" retire "$EVAL" "$ORIG" --recovery-approved && ls -l "$EVALDIR"
```

**R2: restore the post-refresh backup into the now-free path.** The order is:

1. the guard (`new`: never overwrites);
2. the backup's recorded checksum;
3. SQLite's integrity check of the backup;
4. the copy, and a byte comparison.

```bash
uv run python -I "$EVALDIR/scripts/guard.py" new "$EVAL" "$ORIG" && (cd "$EVALDIR/backups" && shasum -a 256 -c "diski9-phase9-eval-refreshed-$TS.sha256") && uv run python -I -c "import sqlite3,sys; c=sqlite3.connect('file:'+sys.argv[1]+'?mode=ro',uri=True); r=c.execute('pragma integrity_check').fetchone()[0]; print('backup integrity_check:', r); sys.exit(0 if r=='ok' else 1)" "$EVALDIR/backups/diski9-phase9-eval-refreshed-$TS.sqlite" && cp "$EVALDIR/backups/diski9-phase9-eval-refreshed-$TS.sqlite" "$EVAL" && cmp "$EVALDIR/backups/diski9-phase9-eval-refreshed-$TS.sqlite" "$EVAL" && chmod 444 "$EVAL" && uv run python -I "$EVALDIR/scripts/guard.py" existing "$EVAL" "$ORIG" && echo STEP-OK || echo STEP-FAILED
```

**After R2:** the sealed-store checksum in `reports/sealed-sha256.txt` no longer applies, because
the backup's bytes differ from the sealed file. Record the restored file's checksum as the new
sealed reference (`shasum -a 256 "$EVAL" | tee "$EVALDIR/reports/sealed-sha256.txt"`) and tell
Claude.

**R1: start again from the pristine backup.** After retiring, run step 6 again. It is guarded and
verifies the pristine checksum before copying.

## Separation from Lucy's research runtime (unchanged policy)

- **Lucy cannot reach API-Football.** Lucy, the research service and the C2a runner hold no
  API-Football key and cannot reach the provider. The runner removes any `*API_FOOTBALL*KEY`
  variable and points the provider URL at `127.0.0.1:9`, and its preflight fails without that
  isolation.
- **No silent refresh.** Research preflight and execution only read the store (`mode=ro`). They
  cannot refresh, migrate or calculate, and stale data never triggers a request.
- **Owner-run maintenance only.** Step 8 is owner-run administrative maintenance in a one-command
  subshell. It is separately authorised and logged, and never triggered by Lucy or any user-facing
  tool.

## Limitations

- **State A does not prove data freshness.** Steps 10 and 13 are the controls here;
  P9-FRESHNESS-RUNTIME covers production.
- **Static snapshot.** The baselines age, so use them for the coming matchday only.
- **Provider corrections** to historical results appear in step 10 and need review.
- **No European fixtures stored.** Stored schedule facts lack European fixtures, which is
  disclosed. Lucy researches midweek congestion.
- **The main app keeps the original's stale data.**
- **Not exercised in the dry run:** the two real API-Football requests (prohibited).
