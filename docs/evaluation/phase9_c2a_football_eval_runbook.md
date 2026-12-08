# Phase 9 C2a preparation, runbook 2: isolated football evaluation store, controlled refresh and Goal Model 1.1 forecasts

**Status:** revised after owner review, then refined for cycle-based technical validation
(P9-CP95C2A-FOOTBALL-CYCLES, 6 Dec 2026).

- **Timing (owner decision, 6 Dec 2026):** F1 to F5 are run now as **Cycle A technical
  validation**. Completion of the current Premier League matchday is no longer a prerequisite for
  F3 to F5. It remains a requirement for **final research readiness** (step 12b and step 13),
  unless the owner later approves a revised fixture-specific freshness criterion.
- **Allowance framework (approved; not authority to send):**
  - **Cycle A, technical validation:** one fixtures request and one standings request, at most 2.
  - **Cycle B, final research refresh, only if required:** one more of each, at most 2, with its own
    owner authorisation.
  - **Maximum across both cycles:** 4 requests. Every F3 execution still needs its checkpoint
    acceptance and an explicit execution approval.
- **Technical acceptance is not research readiness.** A technically accepted sealed store is not
  approved for C2a until step 12b selects it and step 13 passes (see below).

- **Approach accepted.** Scope approved in principle: one fixtures-and-results request plus one
  standings request **per cycle** (D4, as revised by P9-CP95C2A-FOOTBALL-TIMING): at most 2 in
  Cycle A, at most 2 more in a conditional Cycle B, at most 4 in total. Timing as revised above.
- **Not authorised yet:** execution. Each gate needs explicit approval, and the API-Football
  requests need their own authorisation.
- **What the refresh is:** explicitly authorised **administrative data maintenance**. It is separate
  from Lucy and from all research tooling, which can never request football data.

**Scope:**

- **Read only, never modified:** the original store `~/Desktop/diski9/data/diski9.sqlite`.
- **Created:** one evaluation store per cycle, at exactly
  `~/Diski9-Phase9-eval/football/cycle-A/diski9-phase9-eval.sqlite` (and, only if Cycle B is
  authorised, `…/cycle-B/diski9-phase9-eval.sqlite`), outside both Git worktrees.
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

## Technical acceptance and research readiness (P9-CP95C2A-FOOTBALL-CYCLES)

These are two different decisions, recorded separately.

| | **Technical acceptance** (per cycle) | **Final research readiness** (once, before C2a) |
|---|---|---|
| **Question** | Does the preparation pipeline work correctly on the data available at the refresh? | Is the selected fixture's football data complete and current enough for Lucy's first live investigation? |
| **Judged as of** | The refresh (the fixtures run's finish time) | Now, immediately before the preflight and run |
| **Evidence** | F3 `TECHNICAL-OK` (or `-CONFIRM`, confirmed); F4 `TECHNICAL-OK` with forecasts; F5 seal, backup, fingerprints stable across sealing | Step 12 readiness of the candidates; step 12a preliminary assessment of the intended fixture (before any selection); step 12b final-store selection; step 13 (sealed store unchanged, `pre_run_check.py`, manual official comparison, unchanged fingerprint, future kickoff) |
| **An incomplete current matchday** | Not a failure. Matches still in play, or just kicking off, at the refresh are listed as `unfinished_at_refresh` | A failure for a selected team: `pre_run_check.py` stops on any missing result, unchanged (matchday completion stays required unless the owner approves a revised criterion) |
| **Genuine data problems** | `TECHNICAL-FAIL`: a final status without a score; a match still live more than 4 hours, or still `NS`/`TBD` more than 30 minutes, after kickoff; an unknown status; a changed historical result; the wrong teams; extra or missing requests | Also stop, as before |

- **Rules never weakened:** the production State A rules, the C2a runner's eligibility, the baseline
  fingerprint binding and `pre_run_check.py` are unchanged. If they exclude every candidate, that is
  reported as the result; no fixture is manufactured.
- **Technical check:** `technical_check.py` (step 1) is read-only and judges the data as of the
  refresh. Its research-readiness lines are information only.

## Cycles, file layout and terminal state

```text
~/Diski9-Phase9-eval/football/
  scripts/                    the seven helper scripts (F1)
  reports/                    original-store fingerprint (F1, shared)
  backups/                    pristine backup of the original + its .sha256 (Cycle A, step 4-5)
  cycle-A/                    created once in step 4
    ts.txt                    write-once Cycle A timestamp (mode 0400)
    diski9-phase9-eval.sqlite Cycle A store (writable 0600; sealed 0400 in step 11)
    reports/  backups/  allowance/
  cycle-B/                    only if Cycle B is authorised; same structure, never reused
  final-store.txt             write-once selection of the store for C2a (step 12b)
```

- **Cycle identity:** you type `CYCLE="A"` (or `"B"`). `cycle_load` (step 0) derives every path from
  the cycle's write-once timestamp. Paths, request markers, allowance claims and reports therefore
  stay consistent across terminals, and the cycles never share a file.
- **The pristine backup** is reconstructed, never retyped: `backups/diski9-original-<Cycle A
  timestamp>.sqlite`. `pristine_ok` checks the path, file type, mode and recorded checksum.
- **The guard** accepts only the two cycle store paths. Its new `writable` mode refuses a sealed
  (`0400`) store, so a sealed store is never unsealed or written.
- **Cycle B** starts from a byte-identical copy of the sealed Cycle A store, in its own directory.
  Cycle A's files are only read (section "Cycle B").

## Gates

| Gate | Steps | Changes anything? | API-Football requests |
|---|---|---|---|
| F1 | 0 to 3: exact-HEAD sync, setup, helper scripts, read-only checks of the original | No | 0 |
| F2 | 4 to 7 (Cycle A): cycle record, pristine backup, evaluation copy, local schema upgrade | New files only | 0 |
| F3 | 8: controlled refresh and technical validation (separately authorised) | The cycle's copy only | **Cycle A: expected 2, maximum 2** |
| F4 | 9 to 10: Goal Model 1.1 forecasts, verification, technical check | The cycle's copy only | 0 (blocked) |
| F5 | 11 to 12: seal, post-refresh backup, fingerprints, candidates and their readiness | Permissions and a backup | 0 |
| Cycle B | B1 to B2, then 8 to 12 again (only if required; separately authorised) | Cycle B files only | **maximum 2 more** |
| — | 12a: preliminary research-readiness assessment of the intended fixture (read-only) | No | 0 |
| — | 12b: select the final store (owner decision, only after 12a) | One write-once record | 0 |
| — | 13: freshness and eligibility re-check immediately before the live run | No | 0 |

Recovery is section R. **Never run several gates in one sitting without review.** Recovery acts
only on the loaded cycle; a technically accepted Cycle A store is never retired during Cycle B.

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

  It also enforces four modes:
  - `new` refuses if anything exists at the target or beside it, so an evaluation store is never
    overwritten;
  - `existing` requires a regular, singly linked file;
  - `writable` additionally requires mode `0600`, so a sealed (`0400`) store is refused for every
    write;
  - `retire`, for recovery only, requires `--recovery-approved`, and renames rather than deletes.

  The only accepted targets are the Cycle A and Cycle B store paths.

  An offline test of 13 cases (symbolic link to the original, hard link, symlinked parent
  directory, wrong path, overwrite, a stale `-wal` file, retire with and without approval) behaved
  as specified.
- **API-Football credential:** loaded only in step 8, and exported **only inside the isolated
  one-command administrative subshell** that runs the single request. It is never printed, never
  exported into your parent terminal (step 8 checks this afterwards), and never available to Lucy,
  the research service, the C2a runner or any research command.

---

## F1 — setup and read-only checks

### 0. Terminal setup (repeat in every new terminal session)

```bash
set -o pipefail && set -o | grep -i pipefail
```

**Expected:** `pipefail on`.

**Exact approved HEAD.** Type the full 40-character commit identifier the owner approved for this
session (from the review, never from the remote):

```bash
APPROVED_HEAD="<the approved 40-character commit id>"
```

The sync refuses unless:

- the branch is `feature/phase-9-lucy` and the tree is clean;
- the identifier is well formed;
- the fetched remote head is **exactly** the approved commit;
- it is a fast-forward of the current head.

It then checks that the resulting HEAD is exactly that commit and that the tree is still clean.

```bash
cd ~/Desktop/diski9-p9 && [ "$(git rev-parse --abbrev-ref HEAD)" = "feature/phase-9-lucy" ] && [ -z "$(git status --porcelain)" ] && case "$APPROVED_HEAD" in *[^0-9a-f]*|'') false;; *) [ ${#APPROVED_HEAD} -eq 40 ];; esac && git fetch origin feature/phase-9-lucy && [ "$(git rev-parse FETCH_HEAD)" = "$APPROVED_HEAD" ] && git merge-base --is-ancestor HEAD FETCH_HEAD && git merge --ff-only FETCH_HEAD && [ "$(git rev-parse HEAD)" = "$APPROVED_HEAD" ] && [ -z "$(git status --porcelain)" ] && echo "SYNC-OK $(git log --oneline -1)" || echo "SYNC-REFUSED: wrong branch, unclean tree, malformed approved id, or the remote head is not exactly the approved commit"
```

**Expected:** `SYNC-OK <approved commit> …`. On `SYNC-REFUSED`, stop and report. Do not merge,
reset or check out anything else.

```bash
git diff --quiet 831afc7 HEAD -- uv.lock pyproject.toml && echo LOCK-UNCHANGED || echo "STOP: the dependency lock or project file changed"
```

```bash
uv sync --extra server --extra lucy --frozen && uv run python -c "import sys, sqlalchemy, psycopg, openai; print(sys.version.split()[0], sqlalchemy.__version__, psycopg.__version__, openai.__version__)"
```

**Expected:** `LOCK-UNCHANGED`, then `3.12.16 2.1.8 3.3.9 3.62.2` (the frozen environment used in
G4). Anything else: stop and report.

```bash
unset DISKI9_DATABASE_URL DISKI9_APP_DATABASE_URL DISKI9_API_FOOTBALL_KEY DISKI9_API_FOOTBALL_BASE_URL DISKI9_API_FOOTBALL_REQUEST_BUDGET DISKI9_API_FOOTBALL_MAX_RETRIES OPENAI_API_KEY
```

```bash
export ORIG="$HOME/Desktop/diski9/data/diski9.sqlite" EVALDIR="$HOME/Diski9-Phase9-eval/football" && mkdir -p "$EVALDIR/backups" "$EVALDIR/scripts" "$EVALDIR/reports" && chmod -R go-rwx "$EVALDIR" && ls -ld "$HOME/Diski9-Phase9-eval" "$EVALDIR" && echo "$ORIG"
```

**Expected:** both directories `drwx------`, then the original's path. Permissions are changed only
inside the football folder; the accepted application-database evidence under
`~/Diski9-Phase9-eval/appdb` is not touched. If the parent is not `drwx------`, stop and report
(do not change it).

**Definitions** (define them in every terminal; they only read):

- **`cycle_load`:** loads the typed `CYCLE` from its write-once timestamp record. It refuses a
  missing, malformed or symbolic-link record or directory. It sets `TS`, `EVAL`, `REPORTS`, `ALLOW`,
  `CBACK`, the reconstructed `PRISTINE` and `BASE` (the store this cycle started from).
- **`pristine_ok`:** checks the reconstructed pristine backup: the exact path, a regular file
  (no link), mode `-r--------`, a one-line checksum record naming exactly that file, and the
  checksum itself.
- **`sealed_ok DIR TS`:** checks that a cycle's store is its verified sealed store: mode
  `-r--------`, no side files, the checksum equals the write-once seal record, and the post-refresh
  backup's checksum.
- **`final_load`:** loads the write-once final-store selection (step 12b), checks it with
  `sealed_ok`, and only then sets `DISKI9_DATABASE_URL` to that store.

```bash
cycle_load() { local T A D; case "$CYCLE" in A|B) ;; *) echo "REFUSED: CYCLE must be A or B"; return 1;; esac; D="$EVALDIR/cycle-$CYCLE"; for x in "$D" "$EVALDIR/cycle-A"; do if [ ! -d "$x" ] || [ -L "$x" ] || [ ! -f "$x/ts.txt" ] || [ -L "$x/ts.txt" ] || [ -L "$x/reports" ]; then echo "REFUSED: ${x##*/} is missing, a symbolic link, or has no timestamp record"; return 1; fi; done; T="$(cat "$D/ts.txt")"; A="$(cat "$EVALDIR/cycle-A/ts.txt")"; for v in "$T" "$A"; do case "$v" in [0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]T[0-9][0-9][0-9][0-9][0-9][0-9]Z) ;; *) echo "REFUSED: a cycle timestamp record is malformed"; return 1;; esac; done; export TS="$T" TSA="$A" EVAL="$D/diski9-phase9-eval.sqlite" REPORTS="$D/reports" ALLOW="$D/allowance" CBACK="$D/backups" PRISTINE="$EVALDIR/backups/diski9-original-$A.sqlite"; if [ "$CYCLE" = A ]; then export BASE="$PRISTINE"; else export BASE="$EVALDIR/cycle-A/diski9-phase9-eval.sqlite"; fi; echo "CYCLE $CYCLE LOADED: TS $TS | store $EVAL | pristine ${PRISTINE##*/}"; }
```

```bash
pristine_ok() { local B="$EVALDIR/backups" N="diski9-original-$TSA.sqlite"; [ -n "$TSA" ] && [ "$PRISTINE" = "$B/$N" ] && [ ! -L "$B" ] && [ -f "$PRISTINE" ] && [ ! -L "$PRISTINE" ] && [ "$(ls -l "$PRISTINE" | cut -c1-10)" = "-r--------" ] && [ -f "$B/diski9-original-$TSA.sha256" ] && [ ! -L "$B/diski9-original-$TSA.sha256" ] && [ "$(wc -l < "$B/diski9-original-$TSA.sha256" | tr -d ' ')" = "1" ] && [ "$(awk '{print $2}' "$B/diski9-original-$TSA.sha256")" = "$N" ] && (cd "$B" && shasum -a 256 -c "diski9-original-$TSA.sha256" > /dev/null) && echo "PRISTINE OK: $N" || { echo "REFUSED: the pristine backup is missing, substituted, a symbolic link, has the wrong mode, or fails its recorded checksum"; return 1; }; }
```

```bash
sealed_ok() { local D="$1" T="$2" S="$1/diski9-phase9-eval.sqlite"; [ -n "$T" ] && [ -d "$D" ] && [ ! -L "$D" ] && [ -f "$S" ] && [ ! -L "$S" ] && [ "$(ls -l "$S" | cut -c1-10)" = "-r--------" ] && [ ! -e "$S-wal" ] && [ ! -e "$S-shm" ] && [ ! -e "$S-journal" ] && [ -f "$D/reports/sealed-sha256.txt" ] && [ ! -L "$D/reports/sealed-sha256.txt" ] && [ "$(shasum -a 256 "$S" | cut -d' ' -f1)" = "$(cut -d' ' -f1 "$D/reports/sealed-sha256.txt")" ] && (cd "$D/backups" && shasum -a 256 -c "diski9-phase9-eval-refreshed-$T.sha256" > /dev/null) && echo "SEALED OK: ${D##*/} $(cut -d' ' -f1 "$D/reports/sealed-sha256.txt")" || { echo "REFUSED: the ${D##*/} store is not its verified sealed store (mode, side files, seal checksum or post-refresh backup)"; return 1; }; }
```

```bash
final_load() { local F="$EVALDIR/final-store.txt" C T H; unset DISKI9_DATABASE_URL; [ -f "$F" ] && [ ! -L "$F" ] && read -r C T H < "$F" && CYCLE="$C" && cycle_load && [ "$T" = "$TS" ] && sealed_ok "$EVALDIR/cycle-$C" "$TS" && [ "$(cut -d' ' -f1 "$REPORTS/sealed-sha256.txt")" = "$H" ] && export DISKI9_DATABASE_URL="sqlite:///$EVAL" && echo "FINAL STORE OK: cycle $C | $EVAL | $H" || { unset DISKI9_DATABASE_URL; echo "REFUSED: no valid final-store selection, or the selected store is not its verified sealed store"; return 1; }; }
```

In a later terminal, after step 4 (Cycle A) or B1 (Cycle B), reload the cycle with:

```bash
CYCLE="A"
```

```bash
cycle_load && pristine_ok
```

**Expected:** `CYCLE A LOADED: …`, then `PRISTINE OK: diski9-original-<timestamp>.sqlite`. Any
`REFUSED`: stop and report.

### 1. Write the seven helper scripts (files only; nothing is run)

```bash
cat > "$EVALDIR/scripts/guard.py" <<'PY'
"""Target guard for the Phase 9 football evaluation stores (read-only checks, except
``retire``). Usage: guard.py new|existing|writable|retire EVAL ORIG [--recovery-approved]

* every mode: EVAL must be exactly one of the two cycle stores,
  ~/Diski9-Phase9-eval/football/cycle-A/diski9-phase9-eval.sqlite or .../cycle-B/...,
  its fully resolved path must equal that text (no symbolic link anywhere in the path),
  it must lie outside both Git worktrees and must not resolve to the original;
* new: nothing may exist at EVAL (not even a dangling link) or beside it (-wal, -shm,
  -journal), so an existing evaluation store is never overwritten;
* existing: EVAL is a regular file with one link and is not the original's file (device
  and inode differ);
* writable: the existing checks, and the mode is exactly 0600, so a sealed (0400) store is
  refused for every write and is never unsealed;
* retire (recovery only, needs --recovery-approved): the existing checks, then EVAL and
  its side files are renamed aside with a timestamp. Nothing is deleted."""
import os
import stat
import sys
import time

HOME = os.path.expanduser("~")
BASEDIR = os.path.join(HOME, "Diski9-Phase9-eval", "football")
ALLOWED = {os.path.join(BASEDIR, f"cycle-{c}", "diski9-phase9-eval.sqlite"): c for c in ("A", "B")}
WORKTREES = [os.path.join(HOME, "Desktop", "diski9"), os.path.join(HOME, "Desktop", "diski9-p9")]
SIDES = ("-wal", "-shm", "-journal")


def refuse(msg):
    print(f"REFUSED: {msg}")
    sys.exit(3)


if len(sys.argv) < 4 or sys.argv[1] not in ("new", "existing", "writable", "retire"):
    refuse("usage: guard.py new|existing|writable|retire EVAL ORIG [--recovery-approved]")
mode, ev, orig = sys.argv[1], sys.argv[2], sys.argv[3]
if ev not in ALLOWED:
    refuse("the target is not exactly one of the two cycle store paths")
cycle = ALLOWED[ev]
real = os.path.realpath(ev)
if real != ev:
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
    print(f"TARGET OK (new, cycle {cycle}): {ev}")
    sys.exit(0)

if os.path.islink(ev) or not os.path.isfile(ev):
    refuse("the evaluation store does not exist as a regular file")
st = os.lstat(ev)
if (st.st_dev, st.st_ino) == (o.st_dev, o.st_ino):
    refuse("the target is the same file as the original store")
if st.st_nlink != 1:
    refuse(f"the target has {st.st_nlink} hard links; expected exactly 1")
if mode == "existing":
    print(f"TARGET OK (existing, cycle {cycle}): {ev}")
    sys.exit(0)
if mode == "writable":
    perm = stat.S_IMODE(st.st_mode)
    if perm != 0o600:
        refuse(f"the store is not writable (mode {perm:o}); a sealed store is never unsealed or written")
    print(f"TARGET OK (writable, cycle {cycle}): {ev}")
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
"""Local guard for the owner-authorised API-Football allowance of ONE cycle: one
``fixtures`` request and one ``standings`` request. DIR must be the cycle's own
``.../cycle-A/allowance`` or ``.../cycle-B/allowance`` (no symbolic links), so claims of
one cycle can never be used for another. A slot is claimed exclusively BEFORE its command
runs and is never released, so an unsuccessful, interrupted or uncertain request still
counts. There is no reset: a further request needs a new owner authorisation.
Usage: allowance.py DIR status | claim SLOT | record SLOT succeeded|failed"""
import os
import sys
import time

SLOTS = ("fixtures", "standings")
d, action = sys.argv[1], sys.argv[2]
parent = os.path.dirname(os.path.abspath(d))
if (os.path.basename(os.path.abspath(d)) != "allowance"
        or os.path.basename(parent) not in ("cycle-A", "cycle-B")
        or os.path.islink(parent) or os.path.islink(d)
        or os.path.realpath(d) != os.path.abspath(d)):
    print("REFUSED: the allowance directory must be a cycle's own cycle-A/allowance or cycle-B/allowance")
    sys.exit(2)
CYCLE = os.path.basename(parent)[-1]
os.makedirs(d, mode=0o700, exist_ok=True)


def path(slot):
    return os.path.join(d, f"{slot}.claimed")


def stamp():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


if action == "status":
    print(f"cycle {CYCLE} allowance:")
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
    os.write(fd, f"cycle {CYCLE} attempted {stamp()} (counted from the claim)\n".encode())
    os.close(fd)
    print(f"CLAIMED {slot} (cycle {CYCLE}): counted as one request from now")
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
cat > "$EVALDIR/scripts/technical_check.py" <<'PY'
"""Read-only technical validation of one refresh cycle of the Phase 9 football evaluation
store (P9-CP95C2A-FOOTBALL-CYCLES). It judges the data AS OF THE REFRESH, not now, and
never decides research readiness (steps 12, 12b and 13 do that, unchanged).
Usage: technical_check.py f3|f4 STORE BASE COMPETITION SEASON [PARAMS_HASH]
  BASE: the store this cycle started from (cycle A: the pristine backup; cycle B: the
  sealed cycle A store). New ingestion runs are those this cycle added.
Exit 0 TECHNICAL-OK | 3 TECHNICAL-OK-CONFIRM (postponements to confirm) | 1 TECHNICAL-FAIL"""
import sqlite3
import sys
from datetime import UTC, datetime, timedelta

FINAL = ("FT", "AET", "PEN")
UPCOMING = ("NS", "TBD")
LIVE = ("1H", "HT", "2H", "ET", "BT", "P", "LIVE")
NOT_PLAYED = ("PST", "CANC", "ABD", "AWD", "WO", "SUSP", "INT")
LIVE_WINDOW = timedelta(hours=4)
KICKOFF_GRACE = timedelta(minutes=30)


def ro(path):
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)


def ts(v):
    d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=UTC)


stage, store, base, cid, season = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
want_params = sys.argv[6] if len(sys.argv) > 6 else None
if stage not in ("f3", "f4") or (stage == "f4" and not want_params):
    print("TECHNICAL-FAIL: usage error")
    sys.exit(1)
e, b = ro(store), ro(base)
fails, confirm = [], []
print("stage:", stage, "| now (UTC):", datetime.now(UTC).isoformat(timespec="seconds"))
print("integrity_check:", e.execute("PRAGMA integrity_check").fetchone()[0])
if e.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
    fails.append("integrity check failed")

print("\n== provider requests added in this cycle (ingestion_runs after the base store)")
base_max = b.execute("SELECT coalesce(max(id), 0) FROM ingestion_runs").fetchone()[0]
runs = e.execute("SELECT id, job, competition_id, season, status, requests, finished_at "
                 "FROM ingestion_runs WHERE id > ? ORDER BY id", (base_max,)).fetchall()
for r in runs:
    print("  ", r)
fx_runs = [r for r in runs if r[1] == "ingest_fixtures"]
st_runs = [r for r in runs if r[1] == "sync_standings"]
total = sum(r[5] or 0 for r in runs)
print("total requests recorded:", total)
for name, rs in (("ingest_fixtures", fx_runs), ("sync_standings", st_runs)):
    if len(rs) != 1 or rs[0][2:6] != (cid, season, "complete", 1):
        fails.append(f"{name}: expected exactly one complete run for {cid}/{season} with 1 request")
if total != 2 or any(r[1] not in ("ingest_fixtures", "sync_standings") and (r[5] or 0) for r in runs):
    fails.append("the cycle recorded a provider request other than the two authorised ones")
if any(r[4] != "complete" for r in runs):
    fails.append("an ingestion run in this cycle is not complete")
if not fx_runs or fx_runs[0][6] is None:
    print("TECHNICAL-FAIL: no completed fixtures refresh to judge against")
    sys.exit(1)
R = ts(fx_runs[0][6])
print("refresh time (fixtures run finished):", R.isoformat(timespec="seconds"))

print("\n== teams and standings")
fx = e.execute("SELECT id, kickoff_utc, status_short, home_team_id, away_team_id, ft_home, ft_away "
               "FROM fixtures WHERE competition_id = ? AND season = ?", (cid, season)).fetchall()
teams = {t for r in fx for t in (r[3], r[4])}
snap = e.execute("SELECT max(retrieved_at) FROM standings_snapshots WHERE competition_id = ? "
                 "AND season = ?", (cid, season)).fetchone()[0]
st_teams = {t for (t,) in e.execute("SELECT team_id FROM standings_snapshots WHERE competition_id = ? "
                                    "AND season = ? AND retrieved_at = ?", (cid, season, snap))}
print("season fixtures:", len(fx), "| teams in fixtures:", len(teams),
      "| latest standings:", snap, "| teams in standings:", len(st_teams))
if len(teams) != 20 or len(st_teams) != 20 or st_teams != teams:
    fails.append("expected the same 20 teams in fixtures and in the latest standings")
base_snap = b.execute("SELECT max(retrieved_at) FROM standings_snapshots WHERE competition_id = ? "
                      "AND season = ?", (cid, season)).fetchone()[0]
print("standings snapshot written by this cycle:", "yes" if snap != base_snap else
      "no (provider table unchanged since the base store)")
if snap is None:
    fails.append("no standings snapshot for the competition and season")

print("\n== results and statuses as of the refresh")
cls = {"final": [], "upcoming": [], "unfinished_at_refresh": [], "postponed_confirm": [], "problem": []}
for i, k, s, h, a, gh, ga in fx:
    k = ts(k)
    if s in FINAL:
        key = "final" if gh is not None and ga is not None else "problem"
        why = "final status without a score"
    elif k > R:
        key = "upcoming" if s in UPCOMING + NOT_PLAYED else "problem"
        why = f"status {s} before its kickoff"
    elif s in LIVE:
        key = "unfinished_at_refresh" if R - k <= LIVE_WINDOW else "problem"
        why = f"still {s} more than 4 hours after kickoff (stale)"
    elif s in UPCOMING:
        key = "unfinished_at_refresh" if R - k <= KICKOFF_GRACE else "problem"
        why = f"still {s} more than 30 minutes after kickoff (missing result)"
    elif s in NOT_PLAYED:
        key, why = "postponed_confirm", f"{s}: confirm against the official results"
    else:
        key, why = "problem", f"unknown status {s}"
    cls[key].append((k, i, s, why))
for key in cls:
    print(f"{key}: {len(cls[key])}")
for key in ("unfinished_at_refresh", "postponed_confirm", "problem"):
    for k, i, s, why in sorted(cls[key]):  # complete lists, never truncated
        print(f"   {key}: {i} {k.isoformat()} {s} - {why}")
if cls["problem"]:
    fails.append("missing, inconsistent or stale results (listed as problem)")
confirm += cls["postponed_confirm"]

old = {(i, x, y) for i, x, y in b.execute("SELECT id, ft_home, ft_away FROM fixtures WHERE "
                                          "status_short IN ('FT','AET','PEN')")}
new = {(i, x, y) for i, x, y in e.execute("SELECT id, ft_home, ft_away FROM fixtures WHERE "
                                          "status_short IN ('FT','AET','PEN')")}
print("completed results in the base store changed or missing now:", len(old - new))
if old - new:
    fails.append("completed results changed since the base store (provider correction: review)")

if stage == "f4":
    print("\n== Goal Model forecasts (new in this cycle, and those behind every active baseline)")
    bmax = b.execute("SELECT coalesce(max(id), 0) FROM forecast_snapshots").fetchone()[0]
    fs = e.execute("SELECT goal_model_version, params_hash, count(*) FROM forecast_snapshots WHERE id > ? "
                   "AND competition_id = ? GROUP BY 1, 2", (bmax, cid)).fetchall()
    print("new forecasts in this cycle:", fs or "none (baselines unchanged since the base store)")
    if any((v, p) != ("1.1", want_params) for v, p, _ in fs):
        fails.append(f"new forecasts must all be Goal Model 1.1 with params {want_params}")
    latest = {f: (v, p) for f, v, p in e.execute(
        "SELECT fixture_id, goal_model_version, params_hash FROM forecast_snapshots WHERE id IN "
        "(SELECT max(id) FROM forecast_snapshots GROUP BY fixture_id)")}
    active = [f for f, k in e.execute(
        "SELECT s.fixture_id, f.kickoff_utc FROM screener_results s JOIN fixtures f ON f.id = s.fixture_id "
        "WHERE f.competition_id = ? AND f.season = ? AND s.basis = 'overall' AND s.superseded_at IS NULL",
        (cid, season)) if ts(k) > R]
    good = [f for f in active if latest.get(f) == ("1.1", want_params)]
    print("active upcoming baselines:", len(active), "| with a Goal Model 1.1 forecast and params",
          want_params + ":", len(good))
    if not active or len(good) != len(active):
        fails.append("every active upcoming baseline needs a Goal Model 1.1 forecast with the expected params")
    old_fs = b.execute("SELECT id, forecast_hash FROM forecast_snapshots").fetchall()
    kept = dict(e.execute("SELECT id, forecast_hash FROM forecast_snapshots").fetchall())
    lost = [i for i, h in old_fs if kept.get(i) != h]
    print("base forecast snapshots:", len(old_fs), "| missing or changed:", len(lost))
    if lost:
        fails.append("historical forecast records were not preserved")

print("\n== research readiness (information only; decided in steps 12, 12b and 13)")
now = datetime.now(UTC)
open_now = [r for r in fx if r[2] not in FINAL + NOT_PLAYED and ts(r[1]) < now]
print("kicked off before now without a final result in the store:", len(open_now))
print("no match in play or just kicking off at the refresh:", "yes" if not cls["unfinished_at_refresh"] else "no",
      "(this does not show the matchday is complete; confirm that on the official results)")
for f in fails:
    print("FAIL:", f)
if fails:
    print("TECHNICAL-FAIL")
    sys.exit(1)
if confirm:
    print("TECHNICAL-OK-CONFIRM: confirm each postponed match listed above")
    sys.exit(3)
print("TECHNICAL-OK")
sys.exit(0)
PY
```

```bash
ls -l "$EVALDIR/scripts" && FAIL=0 && for f in guard backup_store compare_stores verify_eval pre_run_check allowance technical_check; do if [ ! -f "$EVALDIR/scripts/$f.py" ] || [ -L "$EVALDIR/scripts/$f.py" ] || ! uv run python -I -m py_compile "$EVALDIR/scripts/$f.py"; then echo "STOP: $f.py is missing, a symbolic link, or does not compile"; FAIL=1; fi; done; [ "$FAIL" = "0" ] && echo SCRIPTS-COMPILE || echo "STOP: not all seven helper scripts compile; do not continue"
```

**Expected:** the seven `.py` files, then `SCRIPTS-COMPILE`, printed only if all seven compile. No store or cycle exists yet; the
guard and allowance are first used in step 4.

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

### 4. Cycle A record, then the pristine backup of the original

Create Cycle A once. Its directory and write-once timestamp record are never reused or
overwritten:

```bash
CYCLE="A"
```

```bash
CDIR="$EVALDIR/cycle-$CYCLE"; if [ "$CYCLE" = A ] || [ "$CYCLE" = B ]; then if [ -e "$CDIR" ] || [ -L "$CDIR" ]; then echo "REFUSED: cycle $CYCLE already exists; it is never reused (reload it with cycle_load)"; else mkdir -m 700 "$CDIR" "$CDIR/reports" "$CDIR/backups" && T="$(date -u +%Y%m%dT%H%M%SZ)" && (umask 077 && set -o noclobber && echo "$T" > "$CDIR/ts.txt") && chmod 400 "$CDIR/ts.txt" && echo "CYCLE $CYCLE CREATED: $T"; fi; else echo "REFUSED: CYCLE must be A or B"; fi
```

```bash
cycle_load
```

**Expected:** `CYCLE A CREATED: <timestamp>`, then `CYCLE A LOADED: …`.

```bash
uv run python -I "$EVALDIR/scripts/allowance.py" "$ALLOW" status && uv run python -I "$EVALDIR/scripts/guard.py" new "$EVAL" "$ORIG"
```

**Expected:** `cycle A allowance:`, `fixtures: unused`, `standings: unused`, then
`TARGET OK (new, cycle A): …`.

```bash
[ ! -e "$PRISTINE" ] && uv run python -I "$EVALDIR/scripts/backup_store.py" "$ORIG" "$PRISTINE" && ls -l "$EVALDIR/backups" && echo STEP-OK || echo STEP-FAILED
```

**Expected:** `BACKUP-CREATED diski9-original-<TS>.sqlite`, with mode `-r--------`, then `STEP-OK`.

### 5. Verify the backup against the original (read-only)

```bash
uv run python -I "$EVALDIR/scripts/compare_stores.py" "$ORIG" "$PRISTINE" | tee "$REPORTS/pristine-compare.txt" | tail -25 && echo STEP-OK || echo STEP-FAILED
```

**Expected:** integrity `ok`, 0 foreign-key violations, versions `0004 0004`, every table `same`,
`ALL-TABLES-IDENTICAL`, then `STEP-OK`.

```bash
shasum -a 256 "$ORIG" && head -1 "$EVALDIR/reports/original-sha256-before.txt" && (cd "$EVALDIR/backups" && set -o noclobber && shasum -a 256 "diski9-original-$TSA.sqlite" > "diski9-original-$TSA.sha256" && chmod 400 "diski9-original-$TSA.sha256" && cat "diski9-original-$TSA.sha256") && pristine_ok
```

**Expected:** the first two checksums are identical (the original is unchanged). The third is the
backup's own checksum, written once with a relative name and kept for recovery. Then
`PRISTINE OK: …`.

### 6. Create the evaluation copy (guarded; never overwrites)

```bash
[ "$CYCLE" = A ] && uv run python -I "$EVALDIR/scripts/guard.py" new "$EVAL" "$ORIG" && pristine_ok && cp "$PRISTINE" "$EVAL" && chmod 600 "$EVAL" && cmp "$PRISTINE" "$EVAL" && uv run python -I "$EVALDIR/scripts/guard.py" writable "$EVAL" "$ORIG" && echo STEP-OK || echo STEP-FAILED
```

**Expected:** `TARGET OK (new, cycle A)`, then `PRISTINE OK`, then `TARGET OK (writable, cycle A)`,
then `STEP-OK`.

### 7. Local schema upgrade of the evaluation copy only: 0004 to 0005

- **Why it's needed:** current Phase 9 code reads `fixture_versions` for fixture identity in every
  research input. Without it, `candidates` and `preflight` fail.
- **What it does:** additive only. It adds one table and its triggers, plus one truthful
  initialisation row per existing fixture.

```bash
uv run python -I "$EVALDIR/scripts/guard.py" writable "$EVAL" "$ORIG" && uv run diski9 --database-url "sqlite:///$EVAL" init-db 2>&1 | tee "$REPORTS/migrate-0005-$TS.log" | tail -2 && echo STEP-OK || echo STEP-FAILED
```

**Expected:** `Running upgrade 0004 -> 0005 …`, then `Database at sqlite:///…/Diski9-Phase9-eval/football/cycle-A/diski9-phase9-eval.sqlite migrated to head`,
then `STEP-OK`.

```bash
pristine_ok && uv run python -I "$EVALDIR/scripts/verify_eval.py" "$EVAL" "$PRISTINE" 39 | tee "$REPORTS/verify-after-0005.txt" && echo STEP-OK || echo STEP-FAILED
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

## F3 — controlled administrative refresh and technical validation (separately authorised; the only API-Football step)

The same blocks serve Cycle A and, if authorised, Cycle B. Load the cycle first (`CYCLE=...`,
`cycle_load`, `pristine_ok`). Every path, marker and allowance claim below comes from the loaded
cycle.

### 8.1 Requests per cycle (D4, as revised by P9-CP95C2A-FOOTBALL-TIMING)

| # | Command | Endpoint | Purpose | Expected | Maximum |
|---|---|---|---|---|---|
| 1 | `ingest-fixtures --competitions 39 --seasons 2026` | `GET /fixtures?league=39&season=2026` | Results since mid-November, postponements and status changes, kickoff updates | 1 | 1 |
| 2 | `sync-standings --competitions 39 --season 2026` | `GET /standings?league=39&season=2026` | The current table, for consistent research facts | 1 | 1 |
| | `screener-refresh` (step 9) | none | Local calculation | 0 | 0 |
| | **Total per cycle** | | | **2** | **2** (Cycle B, if authorised, at most 2 more; at most 4 across both cycles) |

- **No pagination:** each command issues a single request.
- **No retries:** `DISKI9_API_FOOTBALL_MAX_RETRIES=0`.
- **Per-command cap:** `DISKI9_API_FOOTBALL_REQUEST_BUDGET=1`, checked before every send and
  counting retries.
- **Nothing else:** no odds, no other competition, no other endpoint.
- **Daily reserve:** the existing safeguard also refuses when the provider reports fewer than 500
  requests left today. It applies only within a command, and each command makes one request.

### 8.2 Before running: owner checks (no requests)

- **API-Football dashboard (browser):** your plan, daily limit and today's usage.
- **Quota (no request):** from the dashboard, confirm that today's remaining requests comfortably
  cover the cycle's two requests plus the client's 500-request daily reserve. Do not make any
  API-Football request to check.
- **Match completion (D5):** **not required for Cycle A technical validation** (owner decision,
  6 Dec 2026). Matches still in play at the refresh are reported, not failed. For final research
  readiness the requirement stands (step 12b and step 13).
- **Key name** (prints only a count):

```bash
grep -c '^DISKI9_API_FOOTBALL_KEY=' "$HOME/Desktop/diski9/.env"
```

**Expected:** `1`. Otherwise **stop**.

### 8.3 Local allowance guard (prevents accidental repetition)

The authorisation covers **one fixtures request and one standings request per cycle**, across all
sessions. Each cycle has its own allowance directory (`cycle-A/allowance`, `cycle-B/allowance`),
so a claim of one cycle can never satisfy or release another.

- **Claimed first:** each slot is claimed by `allowance.py` **before** its command runs, using an
  exclusive file in the cycle's own `"$ALLOW"` (`cycle-<A or B>/allowance`).
- **Never released:** a failed, interrupted (Ctrl-C, closed terminal, power loss) or uncertain
  attempt therefore still counts.
- **Repetition refused:** running either block a second time refuses before anything is sent.
- **No reset:** there is no reset command. A further request needs a new owner authorisation, and
  the claim files are kept as the record.

```bash
uv run python -I "$EVALDIR/scripts/allowance.py" "$ALLOW" status
```

**Expected:** `cycle <A or B> allowance:`, `fixtures: unused`, `standings: unused`.

### 8.4 Request 1 of 2: fixtures and results

This block does the following, in order:

1. checks the target;
2. claims the `fixtures` slot (refusing if already used);
3. runs the one command in a subshell;
4. records the outcome. A success marker is written **only** if the command succeeded **and**
   logged exactly one request.

```bash
uv run python -I "$EVALDIR/scripts/guard.py" writable "$EVAL" "$ORIG" && uv run python -I "$EVALDIR/scripts/allowance.py" "$ALLOW" claim fixtures && { ( unset OPENAI_API_KEY DISKI9_APP_DATABASE_URL DISKI9_DATABASE_URL; export DISKI9_API_FOOTBALL_KEY="$(grep -E '^DISKI9_API_FOOTBALL_KEY=' "$HOME/Desktop/diski9/.env" | tail -n 1 | cut -d= -f2- | sed -E "s/^[\"']//; s/[\"']\$//")" DISKI9_API_FOOTBALL_REQUEST_BUDGET=1 DISKI9_API_FOOTBALL_MAX_RETRIES=0; uv run diski9 --database-url "sqlite:///$EVAL" ingest-fixtures --competitions 39 --seasons 2026 ) 2>&1 | tee "$REPORTS/refresh-fixtures-$TS.log" | tail -4 && grep -q '^API requests: 1$' "$REPORTS/refresh-fixtures-$TS.log" && touch "$REPORTS/request1-ok-$TS" && uv run python -I "$EVALDIR/scripts/allowance.py" "$ALLOW" record fixtures succeeded && echo REQUEST-1-OK || { uv run python -I "$EVALDIR/scripts/allowance.py" "$ALLOW" record fixtures failed; echo "REQUEST-1-FAILED (counted as used)"; }; }
```

**Expected:**

- `TARGET OK (writable, cycle <A or B>)` and `CLAIMED fixtures (cycle <A or B>)`;
- `39/2026: +0 ~N =M venues=…` and `API requests: 1`;
- `RECORDED fixtures: succeeded`, then `REQUEST-1-OK`.

**If it prints `REFUSED: the fixtures request was already attempted`,** nothing was sent; stop.

**On `REQUEST-1-FAILED`: stop.** The slot stays used. Report the log (8.6).

### 8.5 Request 2 of 2: standings (only after a successful request 1)

```bash
[ -f "$REPORTS/request1-ok-$TS" ] && uv run python -I "$EVALDIR/scripts/guard.py" writable "$EVAL" "$ORIG" && uv run python -I "$EVALDIR/scripts/allowance.py" "$ALLOW" claim standings && { ( unset OPENAI_API_KEY DISKI9_APP_DATABASE_URL DISKI9_DATABASE_URL; export DISKI9_API_FOOTBALL_KEY="$(grep -E '^DISKI9_API_FOOTBALL_KEY=' "$HOME/Desktop/diski9/.env" | tail -n 1 | cut -d= -f2- | sed -E "s/^[\"']//; s/[\"']\$//")" DISKI9_API_FOOTBALL_REQUEST_BUDGET=1 DISKI9_API_FOOTBALL_MAX_RETRIES=0; uv run diski9 --database-url "sqlite:///$EVAL" sync-standings --competitions 39 --season 2026 ) 2>&1 | tee "$REPORTS/refresh-standings-$TS.log" | tail -3 && touch "$REPORTS/request2-ok-$TS" && uv run python -I "$EVALDIR/scripts/allowance.py" "$ALLOW" record standings succeeded && echo REQUEST-2-OK || { uv run python -I "$EVALDIR/scripts/allowance.py" "$ALLOW" record standings failed; echo "REQUEST-2-FAILED (counted as used)"; }; } || echo "REFUSED before any request (request 1 marker missing, target or allowance)"
```

**Expected:** `CLAIMED standings (cycle <A or B>)`, `39/2026: new snapshot` (or `unchanged` if the
provider's table is identical), `RECORDED standings: succeeded`, then `REQUEST-2-OK`.

```bash
uv run python -I "$EVALDIR/scripts/allowance.py" "$ALLOW" status && env | grep -c '^DISKI9_API_FOOTBALL_KEY=' ; echo "(0 means the key is not in this terminal)"
```

**Expected:** both slots show `cycle <A or B> attempted … | outcome succeeded`, then `0`.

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

### 8.7 Technical validation of the refresh (read-only; the F3 to F4 transition)

`technical_check.py` judges the cycle's data **as of the refresh**. It requires all of these:

- **Requests:** exactly one complete `ingest_fixtures` run and one complete `sync_standings` run for
  `39/2026` in this cycle, with one request each, and no other request.
- **Teams:** the same 20 teams in the season's fixtures and in the latest standings.
- **Results:** every final status has a score, and no completed result of the base store changed.
- **Statuses as of the refresh:**
  - `unfinished_at_refresh` (not a failure): in play within 4 hours of kickoff, or `NS`/`TBD`
    within 30 minutes of kickoff;
  - `postponed_confirm`: `PST`, `CANC`, `ABD`, `AWD`, `WO`, `SUSP` or `INT`. Confirm each against
    the official results;
  - `problem` (a failure): a final status without a score, a match still in play more than 4 hours
    or still `NS`/`TBD` more than 30 minutes after kickoff, a status before kickoff that only a
    played match can have, or an unknown status.

```bash
F="$REPORTS/f3-technical-$TS.txt"; if [ -e "$F" ] || [ -L "$F" ]; then echo "REFUSED: the F3 technical report exists"; else [ -f "$REPORTS/request1-ok-$TS" ] && [ -f "$REPORTS/request2-ok-$TS" ] && uv run python -I "$EVALDIR/scripts/technical_check.py" f3 "$EVAL" "$BASE" 39 2026 > "$F"; RC=$?; echo "EXIT $RC" >> "$F"; cat "$F"; if [ "$RC" = "0" ] || [ "$RC" = "3" ]; then (umask 077 && set -o noclobber && echo "$RC" > "$REPORTS/f3-validated-$TS") && echo "F3-TECHNICAL-VALIDATED (exit $RC)"; else echo "STOP: F3 technical validation failed or a request marker is missing; do not run F4"; fi; fi
```

**Expected:** the request, team, status and results sections, then `TECHNICAL-OK` (or
`TECHNICAL-OK-CONFIRM` with each postponed match listed), `EXIT 0` (or `3`), then
`F3-TECHNICAL-VALIDATED`.

- **Exit 3:** confirm every listed postponed match on the official results before F3 acceptance.
- **The research-readiness lines** (kicked off without a final result now; whether any match was in
  play or just kicking off at the refresh) are information only. Neither shows that the matchday is
  complete: matches may not have kicked off yet. Matchday completion is confirmed manually on the
  official results, as a final research-readiness requirement (steps 12a and 13).

**F3 to F4 transition:**

- **Required before F4:** both requests succeeded (`request1-ok`, `request2-ok`),
  `F3-TECHNICAL-VALIDATED`, and owner acceptance of F3. Step 9 checks the markers.
- **A failed, incomplete or uncertain request:** stop. It needs a separately approved recovery plan;
  nothing is retried.
- **An incomplete matchday** is not a failed request.

## F4 — Goal Model 1.1 baselines and verification

### 9. Goal Model 1.1 baselines and official forecasts (local; requests blocked)

```bash
[ -f "$REPORTS/request1-ok-$TS" ] && [ -f "$REPORTS/request2-ok-$TS" ] && [ -f "$REPORTS/f3-validated-$TS" ] && uv run python -I "$EVALDIR/scripts/guard.py" writable "$EVAL" "$ORIG" && ( unset OPENAI_API_KEY DISKI9_APP_DATABASE_URL DISKI9_DATABASE_URL DISKI9_API_FOOTBALL_KEY; export DISKI9_API_FOOTBALL_BASE_URL="http""://127.0.0.1:9/" DISKI9_API_FOOTBALL_REQUEST_BUDGET=0 DISKI9_API_FOOTBALL_MAX_RETRIES=0; uv run diski9 --database-url "sqlite:///$EVAL" screener-refresh --competitions 39 --days 14 ) 2>&1 | tee "$REPORTS/goal-model-$TS.log" | tail -2 && echo STEP-OK || echo STEP-FAILED
```

**Expected:** `N fixtures: {'inserted': N, 'unchanged': 0, …, 'forecasts_recorded': N, 'retired_old_version': M}`,
then `STEP-OK`.

**What it writes, in the copy only:**

- Goal Model 1.1 baseline cache rows, which research reads;
- insert-only official forecast snapshots.

**Order matters.** This step must come after the results refresh. Never run `ingest-fixtures`
again on this cycle's store afterwards: any later change to a Premier League fixture in the copy
makes these baselines stale. A later refresh is only ever Cycle B, in its own store.

### 10. Verification: underlying data freshness, calculation and history (read-only)

```bash
pristine_ok && uv run python -I "$EVALDIR/scripts/verify_eval.py" "$EVAL" "$PRISTINE" 39 | tee "$REPORTS/verify-after-refresh.txt" && echo STEP-OK || echo STEP-FAILED
```

**Cycle B only:** also compare with the sealed Cycle A store, so Cycle A's forecast records and
completed results are shown preserved (its "original" lines then refer to Cycle A):

```bash
[ "$CYCLE" = B ] && sealed_ok "$EVALDIR/cycle-A" "$TSA" && uv run python -I "$EVALDIR/scripts/verify_eval.py" "$EVAL" "$BASE" 39 | tee "$REPORTS/verify-against-cycle-A.txt" && echo STEP-OK || echo "STEP-FAILED (or not Cycle B)"
```

| Item | Expected |
|---|---|
| **Underlying data freshness** | Report it; for technical acceptance the F4 technical check below decides. `kicked off but no final result recorded` is judged **now** here, so a match that finished after the refresh appears in it; that is a research-readiness limitation, not a technical failure. For research readiness the original rule stands: **0**, or only genuinely postponed or abandoned matches confirmed against the official results (steps 12b and 13). |
| **Upcoming fixtures** | The coming matchday(s), with status `NS`/`TBD`. |
| **Standings** | `retrieved_at` is today; 20 teams. |
| **Calculation freshness and provenance** | Active baselines all calculated just now. Forecast snapshots show `Goal Model 1.1 | params …` (expected `d85a3cea30e6bc9d` unless the code's parameters have changed). `cutoff` equals the calculation time. |
| **Immutable history** | Original forecast snapshots `missing or changed: 0`; the 1.0 rows are still present. Original fixtures `absent: 0`. Original completed results `changed or missing: 0`. A non-zero value means a provider correction: report it and do not proceed. |
| **Requests** | The newest `ingestion_runs` rows show `requests` of 1 each. |

**F4 technical check** (read-only): every active upcoming baseline has a Goal Model 1.1 forecast
with the expected parameter hash, any forecasts added in this cycle are all of that version,
historical forecast records are preserved, and there are still exactly the two authorised requests
(none during forecast generation). It also repeats the F3 checks as of the
refresh.

```bash
F="$REPORTS/f4-technical-$TS.txt"; if [ -e "$F" ] || [ -L "$F" ]; then echo "REFUSED: the F4 technical report exists"; else uv run python -I "$EVALDIR/scripts/technical_check.py" f4 "$EVAL" "$BASE" 39 2026 d85a3cea30e6bc9d > "$F"; RC=$?; echo "EXIT $RC" >> "$F"; cat "$F"; [ "$RC" = "0" ] || [ "$RC" = "3" ] && echo "F4-TECHNICAL-OK (exit $RC)" || echo "STOP: F4 technical check failed"; fi
```

**Expected:**

- `new forecasts in this cycle:` all `('1.1', 'd85a3cea30e6bc9d', N)`, or `none` when no new
  completed result changed the inputs (then the carried-forward baselines are still current);
- `active upcoming baselines: N | with a Goal Model 1.1 forecast and params d85a3cea30e6bc9d: N`
  (the same N, at least 1);
- `missing or changed: 0` and `total requests recorded: 2`;
- then `TECHNICAL-OK` (or `-CONFIRM`) and `F4-TECHNICAL-OK`.

**Candidates before sealing** (read-only), kept to show the fingerprints are unchanged by sealing:

```bash
F="$REPORTS/candidates-preseal-$TS.json"; [ ! -e "$F" ] && DISKI9_DATABASE_URL="sqlite:///$EVAL" uv run python -m diski9.research_eval.c2a candidates > "$F" && echo "WROTE ${F##*/}" || echo "REFUSED: the report exists, or the candidates command failed"
```

```bash
shasum -a 256 "$ORIG" && head -1 "$EVALDIR/reports/original-sha256-before.txt"
```

**Expected:** identical. **End of F4: send the reports, logs and checksums, then stop.**

## F5 — seal, backup and candidates

### 11. Seal the evaluation copy read-only and keep a post-refresh backup

```bash
uv run python -I "$EVALDIR/scripts/guard.py" writable "$EVAL" "$ORIG" && [ -f "$REPORTS/f3-validated-$TS" ] && uv run python -I - "$EVAL" <<'PY'
import sqlite3, sys
c = sqlite3.connect(sys.argv[1])
print("checkpoint:", c.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone())
print("journal_mode:", c.execute("PRAGMA journal_mode=DELETE").fetchone()[0])
c.close()
PY
```

```bash
[ ! -e "$REPORTS/sealed-sha256.txt" ] && chmod 400 "$EVAL" && ls -l "$EVAL"* && uv run python -I "$EVALDIR/scripts/backup_store.py" "$EVAL" "$CBACK/diski9-phase9-eval-refreshed-$TS.sqlite" && (set -o noclobber && shasum -a 256 "$EVAL" > "$REPORTS/sealed-sha256.txt") && chmod 400 "$REPORTS/sealed-sha256.txt" && cat "$REPORTS/sealed-sha256.txt" && (cd "$CBACK" && set -o noclobber && shasum -a 256 "diski9-phase9-eval-refreshed-$TS.sqlite" > "diski9-phase9-eval-refreshed-$TS.sha256" && chmod 400 "diski9-phase9-eval-refreshed-$TS.sha256") && sealed_ok "$EVALDIR/cycle-$CYCLE" "$TS" && echo STEP-OK || echo STEP-FAILED
```

**Expected:**

- `journal_mode: delete`;
- the store at `-r--------` (read-only, owner only; step 0's `go-rwx` leaves it unchanged), with no `-wal` or `-shm` files;
- `BACKUP-CREATED`, the seal checksum (written once), `SEALED OK: cycle-<A or B> …`, then
  `STEP-OK`.

The post-refresh backup allows recovery without further requests. From now on the guard's
`writable` mode refuses this store, so nothing can write to it again.

### 12. Candidate State A fixtures (read-only; no request)

```bash
F="$REPORTS/candidates-$TS.json"; sealed_ok "$EVALDIR/cycle-$CYCLE" "$TS" && [ ! -e "$F" ] && DISKI9_DATABASE_URL="sqlite:///$EVAL" uv run python -m diski9.research_eval.c2a candidates > "$F" && cat "$F" && echo "WROTE ${F##*/}" || echo "REFUSED: not the sealed store, the report exists, or the candidates command failed"
```

**Fingerprints unchanged by sealing:** the baseline fingerprint of every candidate after sealing
equals the one before sealing (F4). It exits non-zero if they differ, or if any candidate lacks a
valid `bfp1:` fingerprint. With no candidates before and after, it prints
`NO-CANDIDATES-FOR-FINGERPRINT-VALIDATION`: an acceptable technical outcome, but nothing was
validated.

```bash
uv run python -I -c 'import json,re,sys; a,b=(json.load(open(p)) for p in sys.argv[1:3]); m=lambda x: {r["fixture_id"]: r.get("baseline_fingerprint") for r in x}; A,B=m(a),m(b); print("candidates before/after sealing:", len(A), len(B)); ok=A==B and all(isinstance(v,str) and re.fullmatch("bfp1:[0-9a-f]{64}",v) for v in B.values()); print(("NO-CANDIDATES-FOR-FINGERPRINT-VALIDATION (no fingerprint was validated)" if not B else "FINGERPRINTS-STABLE-ACROSS-SEALING") if ok else "STOP: fingerprints differ across sealing, or a candidate has no valid fingerprint"); sys.exit(0 if ok else 1)' "$REPORTS/candidates-preseal-$TS.json" "$REPORTS/candidates-$TS.json"; echo "exit $?"
```

**Research readiness of each candidate, now** (information only; nothing is weakened). For each
candidate it runs the unchanged `pre_run_check.py`:

```bash
for id in $(uv run python -I -c 'import json,sys; print(" ".join(str(r["fixture_id"]) for r in json.load(open(sys.argv[1]))))' "$REPORTS/candidates-$TS.json"); do uv run python -I "$EVALDIR/scripts/pre_run_check.py" "$EVAL" "$id" > "$REPORTS/readiness-$TS-$id.txt"; RC=$?; case "$RC" in 0) R="READY-NOW";; 3) R="CONFIRM-POSTPONEMENTS";; *) R="NOT-READY";; esac; echo "candidate $id: $R ($(tail -1 "$REPORTS/readiness-$TS-$id.txt"))"; done; echo READINESS-LISTED
```

**Expected:** one line per candidate, then `READINESS-LISTED`. `NOT-READY` is an accurate
research-readiness result (for example, a team's match still unfinished at the refresh), not a
technical failure. **If there are no candidates,** report that outcome: no rule is relaxed.

**Expected:** upcoming Premier League fixtures, each with `"state": "A"`,
`"goal_model_version": "1.1"`, `model_params_hash`, the canonical stamp, a future kickoff and a
`baseline_fingerprint` (`bfp1:…`) with its `forecast_record`. A candidate whose
`baseline_fingerprint` is `null` has a `baseline_binding_problem` and cannot be used.

**State A here means calculation freshness and provenance only.** Data freshness comes from
step 10 and the readiness lines above.

**End of the cycle's F5:** send the seal, backup, fingerprint and candidate outputs. The owner
decides technical acceptance of the cycle, then whether Cycle B is required. **A technically
accepted sealed store is not approved for C2a** until step 12b selects it and step 13 passes.

**Choosing the fixture (owner, with Claude):**

- a kickoff at least 24 hours after the planned preflight;
- not marked TBD or likely to move;
- teams confirmed against the official fixture list;
- optionally, one in which European congestion is less central (see above).

## Cycle B — conditional final research refresh (only if required; separately authorised)

Run only after Cycle A's technical acceptance and an explicit owner decision that Cycle B is
required, with its own authorisation for at most two more requests. **Nothing in Cycle B writes
to, unseals, renames or retires a Cycle A file**; Cycle A is only read and re-verified.

- **Separate identity:** its own directory `cycle-B/`, write-once timestamp, store, reports,
  backups and allowance directory. Cycle A's request markers and claims cannot satisfy Cycle B's
  checks, because every path comes from the loaded cycle.
- **Starting point:** a byte-identical copy of the sealed Cycle A store. Cycle A's results, forecast
  history and fixture versions are therefore carried forward; the new refresh is applied on top.
- **Order:** the two new requests (fixtures, then standings) are ingested before new forecasts are
  generated. Forecast snapshots are insert-only, so Cycle A's records are preserved; recalculated
  baselines supersede Cycle A's in the Cycle B store and get new baseline fingerprints.
- **The authoritative application research ledger is not touched** between cycles.

### B1. Create Cycle B

```bash
CYCLE="B"
```

Then run step 4's cycle-creation block (it refuses if `cycle-B` exists), then:

```bash
cycle_load && pristine_ok && sealed_ok "$EVALDIR/cycle-A" "$TSA" && [ ! -e "$EVALDIR/final-store.txt" ] && echo CYCLE-B-READY || echo "STOP: cycle B is not loaded, the pristine backup or sealed Cycle A store failed verification, or a final store is already selected"
```

**Expected:** `CYCLE B CREATED`, `CYCLE B LOADED`, `PRISTINE OK`, `SEALED OK: cycle-A …`,
`CYCLE-B-READY`.

### B2. Cycle B working copy (guarded; writes only to Cycle B)

```bash
A="$EVALDIR/cycle-A/diski9-phase9-eval.sqlite"; [ "$CYCLE" = B ] && sealed_ok "$EVALDIR/cycle-A" "$TSA" && uv run python -I "$EVALDIR/scripts/guard.py" new "$EVAL" "$ORIG" && cp "$A" "$EVAL" && chmod 600 "$EVAL" && cmp "$A" "$EVAL" && uv run python -I "$EVALDIR/scripts/guard.py" writable "$EVAL" "$ORIG" && sealed_ok "$EVALDIR/cycle-A" "$TSA" && uv run python -I "$EVALDIR/scripts/allowance.py" "$ALLOW" status && echo STEP-OK || echo STEP-FAILED
```

**Expected:** `SEALED OK: cycle-A …`, `TARGET OK (new, cycle B)`, `TARGET OK (writable, cycle B)`,
`SEALED OK: cycle-A …` again (unchanged by the copy), `cycle B allowance:` with both slots
`unused`, then `STEP-OK`.

### B3 to B5. Refresh, forecasts, seal

With `CYCLE="B"` loaded, run steps 8 to 12 exactly as written. They use Cycle B's paths and
allowance, compare with the sealed Cycle A store as the base, and seal the Cycle B store. After
step 12, confirm Cycle A is still intact:

```bash
sealed_ok "$EVALDIR/cycle-A" "$TSA" && echo CYCLE-A-PRESERVED
```

## 12a. Preliminary research-readiness assessment (read-only; required before 12b)

Selecting the final store is write-once, and Cycle B is refused after it. So **before** writing
`final-store.txt`, the owner assesses, against the **proposed** sealed cycle and read-only:

1. **The store** is that cycle's verified sealed store (`SEALED OK`).
2. **The intended fixture** is listed with a valid `bfp1:` fingerprint (step 12 output).
3. **`pre_run_check.py`** for that fixture exits `0`, or `3` with every listed match confirmed.
4. **The manual official comparison** (as in step 13, condition 3): each team's latest completed
   match, no completed match missing, and the fixture's teams, date and kickoff.
5. **Current matchday completion** is confirmed on the official results (or an owner-approved
   revised fixture-specific criterion is recorded).
6. **The decision on Cycle B:** if any of 2 to 5 fails because the data is not yet current, decide
   whether Cycle B is needed. Then do **not** run 12b now.

```bash
PROPOSED_CYCLE="<A or B>"
```

```bash
FID="<the intended fixture id>"
```

```bash
( CYCLE="$PROPOSED_CYCLE" && cycle_load && sealed_ok "$EVALDIR/cycle-$CYCLE" "$TS" && grep -q "\"fixture_id\": $FID," "$REPORTS/candidates-$TS.json" && uv run python -I "$EVALDIR/scripts/pre_run_check.py" "$EVAL" "$FID"; echo "pre_run_check exit: $?" )
```

**Expected:** `SEALED OK: cycle-<A or B> …`, the fixture's readiness lines and
`pre_run_check exit: 0` (or `3`, with each listed match confirmed). This writes nothing and
selects nothing. Step 13 repeats the mandatory checks after selection, immediately before the
preflight and the run.

## 12b. Select the final store for C2a (owner decision; write-once)

Only after step 12a is satisfied for the intended fixture, and the owner has accepted the relevant
cycle technically and decided it is the store for C2a (Cycle A if no Cycle B is needed; normally
Cycle B if it was run), record the selection once. It cannot be changed afterwards without a
separate decision and a new procedure, and Cycle B is refused once it exists.

```bash
FINAL_CYCLE="<A or B>"
```

```bash
F="$EVALDIR/final-store.txt"; if [ -e "$F" ] || [ -L "$F" ]; then echo "REFUSED: a final store is already selected"; else CYCLE="$FINAL_CYCLE" && cycle_load && sealed_ok "$EVALDIR/cycle-$CYCLE" "$TS" && (umask 077 && set -o noclobber && echo "$CYCLE $TS $(cut -d' ' -f1 "$REPORTS/sealed-sha256.txt")" > "$F") && chmod 400 "$F" && cat "$F" && final_load; fi
```

**Expected:** `<cycle> <timestamp> <seal checksum>`, then `FINAL STORE OK: cycle <A or B> | … `.

**Final research readiness** still requires step 13 in full, including matchday completion for the
selected fixture's teams (or an owner-approved revised fixture-specific criterion), the manual
official comparison and the unchanged baseline fingerprint.

## 13. Immediately before the live run: freshness and eligibility re-check (read-only)

Run this in the same session as the C2a preflight and run, right before them.

Load the selected final store (it also sets `DISKI9_DATABASE_URL` for the preflight and run):

```bash
final_load && pristine_ok && uv run python -I "$EVALDIR/scripts/guard.py" existing "$EVAL" "$ORIG" && echo STORE-UNCHANGED-SINCE-SEALING && uv run python -I "$EVALDIR/scripts/verify_eval.py" "$EVAL" "$PRISTINE" 39 | sed -n '1,25p'
```

Complete check of the chosen fixture's two teams. It covers every stored competition and prints
every unresolved match, never truncated. Replace `<fixture_id>`:

```bash
uv run python -I "$EVALDIR/scripts/pre_run_check.py" "$EVAL" <fixture_id> | tee "$REPORTS/pre-run-check.txt"; echo "exit status: $?"
```

**Reading the result (exit status of the script itself):**

| Exit | Meaning |
|---|---|
| `0` | `RESULT: OK`. No unresolved match involves either team. |
| `3` | `RESULT: CONFIRM MANUALLY`. Only postponed, cancelled or abandoned matches. Confirm each listed id against the official results before going on. |
| `1` | `RESULT: STOP`. A selected team has a missing result, or the fixture is not unplayed with a future kickoff. **Do not proceed.** A new refresh needs separate approval. |

With `pipefail` on, `$?` after `tee` is the script's own status.

```bash
uv run python -m diski9.research_eval.c2a candidates | grep -E '"fixture_id"|"home_team"|"away_team"|"kickoff"|"state"|"stamp"|"baseline_fingerprint"'
```

Proceed only if all of these hold:

1. **The store is the selected final store and unchanged since sealing:** `FINAL STORE OK` and
   `STORE-UNCHANGED-SINCE-SEALING` are printed. This is the whole-store procedural control; a store
   of the other cycle, or any changed file, is refused. The C2a runner separately binds the run to the exact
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
| **R1.** Copy unusable before the refresh | Retire it (approved recovery), then repeat step 6 (Cycle A) or B2 (Cycle B). | 0 |
| **R2.** Copy unusable after the refresh | Retire it, then restore the cycle's post-refresh backup (commands below). | 0 |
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
uv run python -I "$EVALDIR/scripts/guard.py" new "$EVAL" "$ORIG" && (cd "$CBACK" && shasum -a 256 -c "diski9-phase9-eval-refreshed-$TS.sha256") && uv run python -I -c "import sqlite3,sys; c=sqlite3.connect('file:'+sys.argv[1]+'?mode=ro',uri=True); r=c.execute('pragma integrity_check').fetchone()[0]; print('backup integrity_check:', r); sys.exit(0 if r=='ok' else 1)" "$CBACK/diski9-phase9-eval-refreshed-$TS.sqlite" && cp "$CBACK/diski9-phase9-eval-refreshed-$TS.sqlite" "$EVAL" && cmp "$CBACK/diski9-phase9-eval-refreshed-$TS.sqlite" "$EVAL" && chmod 400 "$EVAL" && uv run python -I "$EVALDIR/scripts/guard.py" existing "$EVAL" "$ORIG" && echo STEP-OK || echo STEP-FAILED
```

**After R2:** the cycle's seal record (`reports/sealed-sha256.txt`, write-once) no longer applies,
because the backup's bytes differ from the sealed file, so `sealed_ok` refuses the restored store.
Stop and report: re-recording a seal needs a separately approved procedure (the old record is kept,
never overwritten).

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
- **Not exercised in the dry run:** the real API-Football requests (prohibited). The cycle,
  timestamp, pristine, guard, allowance, technical-check and final-store controls were validated
  offline on disposable files only (P9-CP95C2A-FOOTBALL-CYCLES).
- **Technical thresholds** (4 hours in play, 30 minutes past kickoff) are evaluation heuristics for
  judging a refresh, not production rules.
