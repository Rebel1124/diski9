# Phase 9 C2a preparation, runbook 1: isolated application evaluation database `diski9_phase9`

**Status:** revised after G1 found that the main checkout is incompatible with direct migration.

- **The owner's decision:** use an isolated PostgreSQL evaluation database, `diski9_phase9`, in the
  existing local instance (P9-CP95C2A-ISOLATED-APPDB).
- **Not authorised yet:** execution. Each gate needs explicit owner approval, and gates are never
  run together.

## Why the approach changed (G1 finding)

- **Main checkout:** `~/Desktop/diski9` is on `feature/phase-6c6-operations` at `83ed03d`. Its newest
  migration file is `app_0009_a3_active.py`.
- **Original database:** `diski9` is at `app_0006`.
- **The conflict:** migrating `diski9` to `app_0014` would put it ahead of that checkout's code, and
  that code cannot be assumed to work with the `app_0010`–`app_0014` changes. This fails D1.
- **Offline check of the Phase 8 code:** the Phase 8 code (`801c125`) does tolerate `app_0014`.
  - `build_app`, `/healthz` and `/readyz` returned 200, and the home page and application-database
    reads worked.
  - Only the operator command `diski9 ops check` reported
    `CRITICAL migration_head: schema at app_0014, code expects app_0012`.
  - Your checkout predates that code, so the result does not carry over to it.
- **Decision:** preserve the original checkout and `diski9` unchanged. The Phase 9 evaluation uses
  a restored, migrated copy.

## What stays unchanged, and what is created

| Item | Status |
|---|---|
| `~/Desktop/diski9` (checkout and `.env`) | **Unchanged.** `.env` is only read, for the connection details. |
| Database `diski9` (`app_0006`) | **Unchanged.** It is read for the backup, and verified unchanged after every write gate. |
| Databases `diski9_test`, `diski9_6c5_acceptance`; the Supabase instance (54322) | Untouched |
| Database `diski9_phase9` | **New.** Restored from the verified `diski9` backup, then migrated to `app_0014`. It holds **the one authoritative C2 research ledger.** |
| Roles `diski9_research` (and `diski9_app`, if absent) | **New**, cluster-wide, `NOLOGIN`. They grant nothing in other databases. |
| `~/.config/diski9/phase9-appdb.env` (`0600`) | **New.** The Phase 9 connection to `diski9_phase9` only. Outside every Git worktree. |

## Gates

| Gate | Steps | Writes |
|---|---|---|
| G1-R (read-only; executed by the owner and **formally accepted and closed**, 6 Dec 2026, P9-CP95C2A-G1R-ACCEPT) | 0 to 4: terminal, target identification, original-database snapshot, roles and prerequisites | Local report files only |
| G2 **executed and formally accepted** (P9-CP95C2A-G2-EXEC-ACCEPT, 6 Dec 2026): `diski9_phase9` (cluster `7709758415108948006`, oid `24192`) restored from backup `20261206T121300Z` | 4a to 8: pre-execution recheck, backup, create and restore `diski9_phase9`, verify the copy equals the original, Phase 9 connection file | Backup files, a new database, the connection file |
| G3 **executed and formally accepted** (P9-CP95C2A-G3-EXEC-ACCEPT, 6 Dec 2026): `diski9_research` created (`ROLE-CHANGE-EXACT`); `diski9_phase9` at `app_0014`; original unchanged | 8b to 11: identity guard (name, cluster, oid), pre-checks, `diski9_research` only, two-stage migration of `diski9_phase9` only | `diski9_phase9`, plus one cluster role |
| G4 **executed and formally accepted** (P9-CP95C2A-G4-EXEC-ACCEPT, 6 Dec 2026; G4 timestamp `20261206T132344Z`, PostgreSQL 17.12): all checks passed; ledger identity `pg:7709758415108948006/diski9_phase9` recorded | 11b to 13: identity and roles, migration state, exact schema, RLS, privilege, policy and ownership checks, identity preservation, owner, ledger identity and zero usage, original unchanged | None (read-only; local report files only) |
| G5 **not required** (G4 showed `Rebel_1124` as the active owner with all three Lucy entitlements) | owner and entitlements in the copy, only if G4 12.6 or 13.1 had failed | None |

**Application database preparation is complete** (G1-R, G2, G3 and G4 accepted; G5 not required).
This is not an exhaustive security audit: P9-CP910-RUNEXPIRED-REVIEW and P9-CP910-RLS-REVIEW remain
mandatory CP9.10 items before any external beta access.

**Recovery** is section R.

**Already completed in G1:** the worktree at `831afc7` and clean; the Python environment verified;
the main-checkout compatibility check (which failed D1 and led to this revision).

**G1-R result (accepted 6 Dec 2026, P9-CP95C2A-G1R-ACCEPT):**

- `diski9` is at `app_0006`, and every migration prerequisite passed;
- all 41 application tables were captured in the snapshot;
- three non-deleted users, so nine `celebration_acks` rows are expected after `app_0011`;
- `diski9_app` exists (non-login, not superuser, no RLS bypass, `rolinherit = t`) with its grants on
  41 tables; `diski9_research` is absent and no `match_research` privileges or policies exist;
- **expected in G3:** only `diski9_research` is created; the conditional historical `diski9_app`
  grant replay for CP9.6 should not be needed;
- **G5 is expected to be unnecessary**, subject to the identity and entitlement checks in step 7
  (G2) and G4;
- **cluster identifier recorded:** `pre/cluster-sid.txt`.

Acceptance of G1-R does not authorise G2.

## Conventions

- Use **one terminal**, from `~/Desktop/diski9-p9`. **No comments inside command blocks** (zsh).
- `set -o pipefail` is on.
- Blocks that change anything end with `STEP-OK` or `STEP-FAILED`. Continue only after `STEP-OK`.
- Read-only queries run through `docker exec … psql` with `default_transaction_read_only=on`. No
  password is used or printed.
- **The original's URL is never exported in the Phase 9 terminal.** Only `diski9_phase9`'s
  connection file is loaded, from G2 on. Every migration command is preceded by `appdb_guard`,
  which refuses unless the connection really reaches `diski9_phase9` on the expected cluster.

---

## G1-R — read-only identification and original-database snapshot

### 0. Terminal setup (repeat in every new terminal session)

```bash
set -o pipefail && cd ~/Desktop/diski9-p9 && git log --oneline -1 && git status --short
```

**Expected:** `831afc7 …` in G1-R; `77f6707 …` (or a later, approved commit) from G2 on (step 4a). An empty status.

The Phase 9 worktree must contain no `.env`: the application settings would silently read it. The
check prints nothing from the file and changes nothing.

```bash
if [ -e .env ] || [ -L .env ]; then echo "STOP: a .env exists in the Phase 9 worktree (not printed, not changed)"; else echo "NO .env IN THE PHASE 9 WORKTREE"; fi
```

**Expected:** `NO .env IN THE PHASE 9 WORKTREE`. On `STOP`, report it. Do not open, move or delete the
file.

```bash
unset DISKI9_APP_DATABASE_URL DISKI9_DATABASE_URL OPENAI_API_KEY DISKI9_API_FOOTBALL_KEY OPENAI_BASE_URL OPENAI_ORG_ID OPENAI_PROJECT_ID && export DISKI9_APP_ENVIRONMENT=development
```

```bash
export APPDB="$HOME/Diski9-Phase9-eval/appdb" && mkdir -p "$APPDB/sql" "$APPDB/pre" "$APPDB/post" "$APPDB/backups" && chmod -R go-rwx "$HOME/Diski9-Phase9-eval" && ls -ld "$HOME/Diski9-Phase9-eval" "$APPDB"
```

Read-only helper. The first argument is the database name:

```bash
pg_ro_on() { local db="$1"; shift; docker exec -i -e PGOPTIONS='-c default_transaction_read_only=on' diski9-postgres-1 psql -U diski9 -d "$db" -X -v ON_ERROR_STOP=1 -P pager=off "$@"; }
```

### 1. Container, cluster and databases

```bash
docker ps --filter name=diski9-postgres-1 --format '{{.Names}} | {{.Status}} | {{.Ports}}' && docker exec diski9-postgres-1 printenv POSTGRES_USER POSTGRES_DB
```

**Expected:** `diski9-postgres-1 | Up … (healthy) | 127.0.0.1:5432->5432/tcp`, then `diski9` and
`diski9`.

The identifier is assigned first and validated (non-empty, digits only). Only then is it
exported and recorded, so a failed query cannot be masked by `export`.

```bash
SID_READ="$(pg_ro_on postgres -Atc "SELECT system_identifier FROM pg_control_system()")"; case "$SID_READ" in ''|*[^0-9]*) echo "REFUSED: cluster identifier missing or malformed";; *) export CLUSTER_SID="$SID_READ" && echo "$CLUSTER_SID" | tee "$APPDB/pre/cluster-sid.txt";; esac
```

**Expected:** a long number, not `REFUSED`. In a new terminal, reload it from the record and
validate it again:

```bash
SID_READ="$(cat "$APPDB/pre/cluster-sid.txt")"; case "$SID_READ" in ''|*[^0-9]*) echo "REFUSED: cluster identifier record missing or malformed";; *) [ "$(pg_ro_on postgres -Atc "SELECT system_identifier FROM pg_control_system()")" = "$SID_READ" ] && export CLUSTER_SID="$SID_READ" && echo "CLUSTER OK: $CLUSTER_SID" || echo "REFUSED: this is not the recorded cluster";; esac
```

```bash
pg_ro_on postgres -c "SELECT datname FROM pg_database ORDER BY 1"
```

**Expected:** `diski9`, `diski9_6c5_acceptance`, `diski9_test`, `postgres`, `template0`,
`template1`. **`diski9_phase9` must not exist.** If it does, stop and report.

### 2. Original database state and activity

```bash
pg_ro_on diski9 -Atc "SELECT version_num FROM public.app_alembic_version"
```

**Expected:** `app_0006`.

```bash
pg_ro_on postgres -c "SELECT datname, usename, application_name, state, backend_start FROM pg_stat_activity WHERE datname IN ('diski9','diski9_phase9') AND pid <> pg_backend_pid()"
```

```bash
ps aux | grep -E 'diski9 (serve|scheduler|jobs|ops)|gunicorn|waitress|flask' | grep -v grep
```

**Expected:** no rows, and no processes.

- **If anything is listed:** stop the main app normally before G2, so the backup is taken with no
  writer. The checkout and its configuration are not changed.

### 3. Snapshot of the original (read-only)

Write the SQL files (files only):

```bash
cat > "$APPDB/sql/counts_checksums.sql" <<'SQL'
WITH excl(t, c) AS (VALUES
  ('profiles','portfolio_sharing'), ('profiles','portfolio_sharing_changed_at'),
  ('round_snapshots','edition'), ('snapshot_offers','oldest_observation_at'),
  ('score_sets','settlement_version_id'), ('score_sets','scoring_version'),
  ('score_sets','published_at'), ('score_sets','actor_user_id'),
  ('round_scores','display_order')),
cols AS (
  SELECT c.table_name, string_agg(quote_ident(c.column_name), ', ' ORDER BY c.column_name) AS cl
    FROM information_schema.columns c
    JOIN information_schema.tables tb
      ON tb.table_schema = c.table_schema AND tb.table_name = c.table_name
     AND tb.table_type = 'BASE TABLE'
   WHERE c.table_schema = 'app'
     AND NOT EXISTS (SELECT 1 FROM excl e WHERE e.t = c.table_name AND e.c = c.column_name)
   GROUP BY c.table_name)
SELECT table_name,
  (xpath('/row/n/text()', query_to_xml(format('SELECT count(*) AS n FROM app.%I', table_name),
    false, true, '')))[1]::text AS row_count,
  (xpath('/row/h/text()', query_to_xml(format(
    'SELECT md5(coalesce(string_agg(x::text, ''|'' ORDER BY x::text), '''')) AS h FROM (SELECT %s FROM app.%I) x',
    cl, table_name), false, true, '')))[1]::text AS checksum
FROM cols ORDER BY table_name;
SQL
```

```bash
cat > "$APPDB/sql/preconditions.sql" <<'SQL'
\echo '== migration version'
SELECT version_num FROM public.app_alembic_version;
\echo '== schemas'
SELECT nspname FROM pg_namespace WHERE nspname IN ('app','public','match_research') ORDER BY 1;
\echo '== app_0007 refuses unless all three are 0'
SELECT 'championship_freezes' AS t, count(*) FROM app.championship_freezes
UNION ALL SELECT 'score_sets', count(*) FROM app.score_sets
UNION ALL SELECT 'round_scores', count(*) FROM app.round_scores;
\echo '== app_0008 schedule audit: all three must be 0'
SELECT
 (SELECT count(*) FROM app.round_schedules a JOIN app.round_schedules b
    ON a.code = b.code AND a.version < b.version
   WHERE tstzrange(a.active_from, a.active_to, '[)') && tstzrange(b.active_from, b.active_to, '[)'))
   AS overlapping,
 (WITH o AS (SELECT code, version, active_to, lead(active_from) OVER w AS nf, lead(version) OVER w AS nv
               FROM app.round_schedules WINDOW w AS (PARTITION BY code ORDER BY version))
  SELECT count(*) FROM o WHERE (nv IS NULL AND active_to IS NOT NULL)
                            OR (nv IS NOT NULL AND (active_to IS NULL OR active_to <> nf)))
   AS non_contiguous,
 (SELECT count(*) FROM app.rounds r JOIN app.round_schedules s ON s.id = r.schedule_id
   WHERE NOT (s.active_from <= r.created_at AND (s.active_to IS NULL OR r.created_at < s.active_to)))
   AS rounds_outside_validity;
\echo '== app_0009 needs exactly one open weekend row: v2, broad60-432-v1, settle/v1, points-150-75-v2'
SELECT code, version, config_version, rules_version, scoring_version, active_from, active_to
  FROM app.round_schedules ORDER BY code, version;
\echo '== constraints not validated (expect none)'
SELECT conrelid::regclass AS table_name, conname FROM pg_constraint
 WHERE connamespace = 'app'::regnamespace AND NOT convalidated;
\echo '== extensions'
SELECT extname, extversion FROM pg_extension ORDER BY 1;
\echo '== accounts that app_0011 will baseline (non-deleted users)'
SELECT count(*) AS non_deleted_users FROM app.users WHERE status <> 'deleted';
SQL
```

```bash
cat > "$APPDB/sql/roles.sql" <<'SQL'
\echo '== runtime roles: attributes (expected: canlogin, super, createrole, createdb, bypassrls, replication all f; rolinherit t is the PostgreSQL default and expected)'
SELECT rolname, rolcanlogin, rolsuper, rolcreaterole, rolcreatedb, rolbypassrls, rolreplication, rolinherit
  FROM pg_roles WHERE rolname IN ('diski9_app','diski9_research') ORDER BY 1;
\echo '== memberships of the runtime roles (expected: none)'
SELECT r.rolname AS role, m.rolname AS member_of
  FROM pg_auth_members a JOIN pg_roles r ON r.oid = a.member JOIN pg_roles m ON m.oid = a.roleid
 WHERE r.rolname IN ('diski9_app','diski9_research') ORDER BY 1, 2;
\echo '== table privileges of the runtime roles in match_research'
SELECT grantee, table_name, string_agg(privilege_type, ',' ORDER BY privilege_type) AS privileges
  FROM information_schema.role_table_grants
 WHERE grantee IN ('diski9_app','diski9_research') AND table_schema = 'match_research'
 GROUP BY grantee, table_name ORDER BY 1, 2;
\echo '== column-level UPDATE privileges in match_research'
SELECT grantee, table_name, string_agg(column_name, ',' ORDER BY column_name) AS update_columns
  FROM information_schema.column_privileges
 WHERE grantee IN ('diski9_app','diski9_research') AND table_schema = 'match_research'
   AND privilege_type = 'UPDATE'
   AND NOT EXISTS (SELECT 1 FROM information_schema.role_table_grants g
                    WHERE g.grantee = column_privileges.grantee AND g.table_schema = 'match_research'
                      AND g.table_name = column_privileges.table_name AND g.privilege_type = 'UPDATE')
 GROUP BY grantee, table_name ORDER BY 1, 2;
\echo '== app-schema tables with grants, per runtime role (diski9_research expected 0 / absent)'
SELECT grantee, count(DISTINCT table_name) AS app_tables_with_grants
  FROM information_schema.role_table_grants
 WHERE grantee IN ('diski9_app','diski9_research') AND table_schema = 'app' GROUP BY 1 ORDER BY 1;
\echo '== policies in match_research'
SELECT tablename, policyname, roles FROM pg_policies WHERE schemaname = 'match_research' ORDER BY 1, 2;
SQL
```

```bash
cat > "$APPDB/sql/identity.sql" <<'SQL'
\echo '== active accounts, usernames and roles'
SELECT u.id AS user_id, u.status, p.username, coalesce(string_agg(DISTINCT r.role, ','), '-') AS roles
  FROM app.users u
  LEFT JOIN app.profiles p ON p.user_id = u.id
  LEFT JOIN app.user_roles r ON r.user_id = u.id
 WHERE u.deleted_at IS NULL
 GROUP BY u.id, u.status, p.username ORDER BY p.username;
\echo '== Lucy features defined'
SELECT key FROM app.features WHERE key LIKE 'lucy.%' ORDER BY 1;
\echo '== Lucy entitlements granted'
SELECT p.username, g.feature_key, g.source, g.valid_from, g.valid_to, g.revoked_at
  FROM app.entitlement_grants g LEFT JOIN app.profiles p ON p.user_id = g.user_id
 WHERE g.feature_key LIKE 'lucy.%' ORDER BY 1, 2;
\echo '== Supabase identity links (count only; ids are not printed)'
SELECT count(*) AS identity_links, count(DISTINCT user_id) AS linked_users FROM app.user_identities;
SQL
```

```bash
cat > "$APPDB/sql/new_values.sql" <<'SQL'
\echo '== app_0012: portfolio sharing off for every profile (expected: sharing_on 0, changed_at_set 0)'
SELECT count(*) AS profiles,
       count(*) FILTER (WHERE portfolio_sharing) AS sharing_on,
       count(*) FILTER (WHERE portfolio_sharing_changed_at IS NOT NULL) AS changed_at_set
  FROM app.profiles;
\echo '== app_0010: every existing snapshot is edition 1 (expected: not_edition_1 0)'
SELECT count(*) AS snapshots, count(*) FILTER (WHERE edition <> 1) AS not_edition_1 FROM app.round_snapshots;
\echo '== app_0010: historical offers have no oldest_observation_at (expected: set 0)'
SELECT count(*) AS offers, count(*) FILTER (WHERE oldest_observation_at IS NOT NULL) AS set FROM app.snapshot_offers;
\echo '== app_0007: results tables still empty (expected: 0, 0)'
SELECT (SELECT count(*) FROM app.score_sets) AS score_sets, (SELECT count(*) FROM app.round_scores) AS round_scores;
\echo '== app_0011: one baseline row per non-deleted account and stream (expected: rows = expected_rows = pending; non_default 0)'
SELECT (SELECT count(*) FROM app.users WHERE status <> 'deleted') * 3 AS expected_rows,
       count(*) AS rows,
       count(*) FILTER (WHERE baseline_pending) AS pending,
       count(*) FILTER (WHERE points_rounds <> '{}' OR badges <> '{}'::jsonb OR milestones <> '{}'::jsonb
                          OR level <> 'Beginner') AS non_default
  FROM app.celebration_acks;
\echo '== app_0009: v3 copies v2 except config and validity (expected: t, t, a3-432-v1, t)'
SELECT (v2.timezone, v2.eligible_competitions, v2.window_rule, v2.publish_rule, v2.deadline_buffer_minutes,
        v2.settle_cutoff_hours, v2.correction_window_hours, v2.rules_version, v2.scoring_version, v2.series_id)
     IS NOT DISTINCT FROM
       (v3.timezone, v3.eligible_competitions, v3.window_rule, v3.publish_rule, v3.deadline_buffer_minutes,
        v3.settle_cutoff_hours, v3.correction_window_hours, v3.rules_version, v3.scoring_version, v3.series_id)
       AS same_attributes,
       v2.active_to = v3.active_from AS contiguous, v3.config_version AS v3_config,
       v3.active_to IS NULL AS v3_open
  FROM app.round_schedules v2 JOIN app.round_schedules v3 ON v3.code = v2.code AND v3.version = 3
 WHERE v2.code = 'weekend' AND v2.version = 2;
\echo '== table counts by schema (after stage 1: app 46; after stage 2: app 46, match_research 5)'
SELECT table_schema, count(*) FROM information_schema.tables
 WHERE table_schema IN ('app','match_research') AND table_type = 'BASE TABLE' GROUP BY 1 ORDER BY 1;
SQL
```

```bash
cat > "$APPDB/sql/post.sql" <<'SQL'
\echo '== migration version'
SELECT version_num FROM public.app_alembic_version;
\echo '== dropped (must be null)'
SELECT to_regclass('app.championship_freezes') AS championship_freezes;
\echo '== research tables are empty'
SELECT (SELECT count(*) FROM match_research.runs) AS runs,
       (SELECT count(*) FROM match_research.revisions) AS revisions,
       (SELECT count(*) FROM match_research.usage_ledger) AS ledger,
       (SELECT count(*) FROM match_research.judgement_threads) AS threads,
       (SELECT count(*) FROM match_research.judgement_rounds) AS rounds;
\echo '== row-level security on match_research tables (relrowsecurity t for all five)'
SELECT c.relname, c.relrowsecurity FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
 WHERE n.nspname = 'match_research' AND c.relkind = 'r' ORDER BY 1;
\echo '== constraints not validated (expect none)'
SELECT conrelid::regclass AS table_name, conname FROM pg_constraint
 WHERE connamespace IN ('app'::regnamespace, 'match_research'::regnamespace) AND NOT convalidated;
SQL
```

Run the read-only snapshot of the **original**:

```bash
pg_ro_on diski9 -A -F $'\t' < "$APPDB/sql/counts_checksums.sql" > "$APPDB/pre/original_counts_checksums.tsv" && wc -l < "$APPDB/pre/original_counts_checksums.tsv" && tail -1 "$APPDB/pre/original_counts_checksums.tsv"
```

**Expected:** `43`, then `(41 rows)`.

```bash
pg_ro_on diski9 < "$APPDB/sql/preconditions.sql" | tee "$APPDB/pre/original_preconditions.txt"
```

```bash
pg_ro_on diski9 < "$APPDB/sql/roles.sql" | tee "$APPDB/pre/roles.txt"
```

```bash
pg_ro_on diski9 < "$APPDB/sql/identity.sql" | tee "$APPDB/pre/original_identity.txt"
```

```bash
cut -f1,2 "$APPDB/pre/original_counts_checksums.tsv"
```

**Expected in the preconditions output:** these apply to the copy, which is identical.

- version `app_0006`, and schemas `app` and `public`;
- `app_0007` counts 0, and the three `app_0008` audit counts 0;
- exactly one open `weekend` row, v2 `broad60-432-v1` / `settle/v1` / `points-150-75-v2`;
- no unvalidated constraints;
- note `non_deleted_users`.

**Reading `roles.txt`:**

| Observation | Meaning |
|---|---|
| `diski9_app` present; `canlogin`, `super`, `createrole`, `createdb`, `bypassrls`, `replication` all `f`; `rolinherit` `t`; 41 `app` tables with grants | Expected. `rolinherit = t` is PostgreSQL's default for any role and is expected. |
| `diski9_research` absent | Expected. Created at G3. |
| Any of `canlogin`, `super`, `createrole`, `createdb`, `bypassrls`, `replication` `t`, or any membership | **Stop.** It is not a least-privilege runtime role. |
| `diski9_app` absent | Created at G3. Then it has no `app`-schema grants in the copy (see C2b and CP9.6 below). |

### 4. End of G1-R: send and stop

Send Claude:

- `pre/cluster-sid.txt`;
- the database list;
- the `app_0006` line and the activity checks;
- `pre/original_preconditions.txt`, `pre/roles.txt` and `pre/original_identity.txt`;
- the table and row-count listing.

None contains a password, email address or key. **Stop. G2 needs separate approval.**

---

## G2 — backup, isolated copy, verification, Phase 9 connection (separate approval)

**Source and target.** The original `diski9` is the backup source only: G2 reads it and never
writes it. `diski9_phase9` is the only restore target. No other database is created, restored or
changed.

### 4a. Pre-execution recheck (read-only; immediately before G2, in the same terminal)

**zsh note.** Interactive zsh treats `!` followed by a character as history expansion, so a
pattern like `[!0-9]` makes zsh reject the whole line (`event not found`) without running it.
Every pattern in this runbook uses `[^0-9]` instead. `[ ! -e … ]` (with a space after `!`) is safe.

**A. Worktree: expected branch, clean tree, explicitly approved commit.** Type the full 40-character
commit identifier you approved for G2 (from the review, never from the remote):

```bash
APPROVED_HEAD="<the approved 40-character commit id>"
```

The sync refuses unless the branch is `feature/phase-9-lucy`, the tree is clean (including untracked
files), the approved identifier is well formed, the fetched remote head is **exactly** the approved
commit and a fast-forward of the current head. An unexpected remote commit is refused even when
it would fast-forward.

```bash
set -o pipefail && cd ~/Desktop/diski9-p9 && [ "$(git rev-parse --abbrev-ref HEAD)" = "feature/phase-9-lucy" ] && [ -z "$(git status --porcelain)" ] && case "$APPROVED_HEAD" in *[^0-9a-f]*|'') false;; *) [ ${#APPROVED_HEAD} -eq 40 ];; esac && git fetch origin feature/phase-9-lucy && [ "$(git rev-parse FETCH_HEAD)" = "$APPROVED_HEAD" ] && git merge-base --is-ancestor HEAD FETCH_HEAD && git merge --ff-only FETCH_HEAD && [ "$(git rev-parse HEAD)" = "$APPROVED_HEAD" ] && [ -z "$(git status --porcelain)" ] && echo "SYNC-OK $(git log --oneline -1)" || echo "SYNC-REFUSED: wrong branch, unclean tree, malformed approved id, or the remote head is not exactly the approved commit"
```

**Expected:** `SYNC-OK <approved commit> …`. **On `SYNC-REFUSED`, stop and report;** do not
merge, reset or check out anything else.

**Resuming a paused G2:** a worktree already at an earlier approved commit (for example
`7a08801150e5d74c916698ace89f1e36b51126c8`) is synced with this same block. `APPROVED_HEAD` is the
newly approved commit, which must be a fast-forward of it.

**B. Dependencies.** The lock and project file must be unchanged since the verified `831afc7`, and the
sync keeps the `server` and `lucy` extras already installed (a sync without them would remove them):

```bash
git diff --quiet 831afc7 HEAD -- uv.lock pyproject.toml && echo LOCK-UNCHANGED || echo "STOP: the dependency lock or project file changed"
```

```bash
uv sync --extra server --extra lucy --frozen && uv run python -c "import sys, sqlalchemy, psycopg, openai; print(sys.version.split()[0], sqlalchemy.__version__, psycopg.__version__, openai.__version__)"
```

**Expected:** `LOCK-UNCHANGED`, then `3.12.16 2.1.8 3.3.9 3.62.2`. Anything else: stop and report.

Repeat step 0 in full (the `.env` check, `unset`, `APPDB`, `pg_ro_on`), then reload and validate the
cluster identifier from its record (step 1, second block). **Expected:** `CLUSTER OK: <id>`.

**SQL helper files: approved manifest (exception P9-CP95C2A-G2-SQL-EXCEPTION, owner-approved
6 Dec 2026).**

- **Why an exception:** during the incremental G1-R execution, four helper files were entered with
  formatting and `\echo` heading differences, and `new_values.sql` and `post.sql` were not created.
- **The review:** checks V1 to V6 (design §44) showed that the four files' SQL is token-for-token
  identical to this runbook's, differing only in seven `\echo` heading texts.
- **The headings are labels only.** The expectations stated in this runbook stay authoritative,
  even where a shortened heading omits them.
- **Keep untouched:** the four Mac files and every G1-R report. G2 step 7 and G4 compare
  `original_identity.txt` with fresh output from the **same** `identity.sql`, so replacing it would
  make those comparisons fail falsely.
- **Historical reference:** the hashes this runbook's own file content produces, kept unchanged.
  `new_values.sql` and `post.sql` are still created from that content, so their approved hashes are
  these originals.

```text
1248c460ee5af3b939d36317a8bc1b7c86a9b74b4cb3f1f78550c289ba80bcf2  counts_checksums.sql (runbook text; superseded on the Mac by the exception)
edade9090a97cbac8ccebf193832f2f3ed672ceb726b228f9a03d5aa832a8701  identity.sql (runbook text; superseded on the Mac by the exception)
efa52286d15da9f6674bec2b3606503f6cf3b3e71d5d3c8a454502ec94ede72a  new_values.sql (runbook text; approved)
a2ab8f12abdc88445660817294879951697607e37922f7b6ea0b0a6821fc8453  post.sql (runbook text; approved)
d4e4e9d2224baadf1226de4a9313bc9a8560b2d670ad797489d5052c5dd3f83c  preconditions.sql (runbook text; superseded on the Mac by the exception)
06b92f5a5d67e322a6d3f0f50200e78a7519f8cc2fad5df58a1caa1805489db8  roles.sql (runbook text; superseded on the Mac by the exception)
```

Define the extractor. It prints a helper exactly as written in step 3 of this runbook, read from the
committed file:

```bash
rbsql() { uv run python -I -c 'import re,sys; t=open(sys.argv[1]).read(); m=re.search(r"cat > \"\$APPDB/sql/"+re.escape(sys.argv[2])+r"\" <<.SQL.\n(.*?)\nSQL\n", t, re.S); sys.stdout.write(m.group(1)+"\n") if m else sys.exit("REFUSED: not found in the runbook")' ~/Desktop/diski9-p9/docs/evaluation/phase9_c2a_appdb_migration_runbook.md "$1"; }
```

Create the two missing helpers from the runbook. Each command refuses an existing file or symlink
and never overwrites:

```bash
f="$APPDB/sql/new_values.sql"; if [ -e "$f" ] || [ -L "$f" ]; then echo "REFUSED: new_values.sql exists or is a symlink"; else (umask 077 && set -o noclobber && rbsql new_values.sql > "$f") && echo "CREATED new_values.sql"; fi
```

```bash
f="$APPDB/sql/post.sql"; if [ -e "$f" ] || [ -L "$f" ]; then echo "REFUSED: post.sql exists or is a symlink"; else (umask 077 && set -o noclobber && rbsql post.sql > "$f") && echo "CREATED post.sql"; fi
```

**Expected:** `CREATED new_values.sql`, then `CREATED post.sql`. **On `REFUSED`, stop and report;**
do not remove or replace anything.

Verify all six files against the approved manifest. Four are the G1-R files (exception); two are
from the runbook, with their original approved hashes:

```bash
printf '%s  %s\n' 6277e8faeec21885d1e768b2edc0bd337237cef3702e8c9b03ee04988604ac59 counts_checksums.sql e090857e1d7962711f4c92598023ba016a5fd179a25914fa1ab8d15977f73a42 identity.sql efa52286d15da9f6674bec2b3606503f6cf3b3e71d5d3c8a454502ec94ede72a new_values.sql a2ab8f12abdc88445660817294879951697607e37922f7b6ea0b0a6821fc8453 post.sql 205a2b0f67075d7134e43741e52e645051d75679e825fa3e081bbdb806c9b517 preconditions.sql 828c544410d2b4616eb118a7aaace9d55308cf55840a5d0c94484b91fd919dba roles.sql | (cd "$APPDB/sql" && shasum -a 256 -c -) && echo MANIFEST-OK || echo "STOP: MANIFEST MISMATCH"
```

**Expected:** six `OK` lines, then `MANIFEST-OK`. **On any `FAILED` or missing file, stop and report
the difference.** Never rewrite or replace a file, change an expected hash or accept a file as
functionally equivalent without owner review.

The recorded cluster identifier from G1-R is `7709758415108948006`. Step 4a's reload block
verifies it independently against the live cluster.

No creation or restore record exists (nor a symlink in its place), and no `diski9_phase9`:

```bash
if [ -e "$APPDB/phase9-created.txt" ] || [ -L "$APPDB/phase9-created.txt" ] || [ -e "$APPDB/phase9-restored.txt" ] || [ -L "$APPDB/phase9-restored.txt" ]; then echo "STOP: a creation or restore record exists"; elif [ "$(pg_ro_on postgres -Atc "SELECT count(*) FROM pg_database WHERE datname = 'diski9_phase9'")" = "0" ]; then echo NO-RECORDS-NO-PHASE9-DATABASE; else echo "STOP: diski9_phase9 exists or the check failed"; fi
```

**Expected:** `NO-RECORDS-NO-PHASE9-DATABASE`.

The source is still `app_0006`, with no other session and no application process. The values are
tested, not just shown:

```bash
REV="$(pg_ro_on diski9 -Atc "SELECT version_num FROM public.app_alembic_version")"; SESS="$(pg_ro_on postgres -Atc "SELECT count(*) FROM pg_stat_activity WHERE datname IN ('diski9','diski9_phase9') AND pid <> pg_backend_pid()")"; PROCS="$(ps aux | grep -E 'diski9 (serve|scheduler|jobs|ops)|gunicorn|waitress|flask' | grep -v grep | wc -l | tr -d ' ')"; echo "revision=$REV sessions=$SESS processes=$PROCS"; [ "$REV" = "app_0006" ] && [ "$SESS" = "0" ] && [ "$PROCS" = "0" ] && echo SOURCE-IDLE || echo "STOP: the source is not idle at app_0006"
```

**Expected:** `revision=app_0006 sessions=0 processes=0`, then `SOURCE-IDLE`.

The source's application tables are unchanged since the G1-R snapshot:

```bash
pg_ro_on diski9 -A -F $'\t' < "$APPDB/sql/counts_checksums.sql" > "$APPDB/post/original_pre_g2.tsv" && diff "$APPDB/pre/original_counts_checksums.tsv" "$APPDB/post/original_pre_g2.tsv" && echo SOURCE-UNCHANGED-SINCE-G1R
```

**Expected:** `SOURCE-UNCHANGED-SINCE-G1R`. **On any difference, stop and report.** The copy is
verified against the G1-R snapshot in step 7, so a changed source would fail there; a new snapshot
needs owner approval.

Database-level settings and access on the source. `pg_restore` into a new database does not copy
these, so they are recorded:

```bash
pg_ro_on postgres -c "SELECT datname, datacl FROM pg_database WHERE datname = 'diski9'" -c "SELECT coalesce(r.rolname, '(all roles)') AS role, s.setconfig FROM pg_db_role_setting s LEFT JOIN pg_roles r ON r.oid = s.setrole WHERE s.setdatabase = (SELECT oid FROM pg_database WHERE datname = 'diski9')"
```

**Expected:** `datacl` empty (default access) and no settings rows. **If either is non-empty, report
it before G2**; it is not a blocker by itself, but the copy will not carry it.

Free space for the backup:

```bash
df -h "$APPDB" | tail -1
```

**Expected:** several GB available (the backup is small).

### 5. Verified backup of the original

The timestamp is recorded so a new terminal can reload it. It is created once.

```bash
if [ -e "$APPDB/g2-ts.txt" ] || [ -L "$APPDB/g2-ts.txt" ]; then echo "REFUSED: a G2 timestamp already exists; report it"; else export TS="$(date -u +%Y%m%dT%H%M%SZ)" && (umask 077 && echo "$TS" > "$APPDB/g2-ts.txt") && echo "$TS"; fi
```

In a new terminal only, reload it:

```bash
TS_READ="$(cat "$APPDB/g2-ts.txt")"; case "$TS_READ" in [0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]T[0-9][0-9][0-9][0-9][0-9][0-9]Z) export TS="$TS_READ" && echo "TS OK: $TS";; *) echo "REFUSED: timestamp record missing or malformed";; esac
```

**C. Backup protection.** The backup runs only if all four output paths (dump, globals, checksum
list, table of contents) are absent, including as symlinks, and the source has no other session at
that moment. Existing or partial files are never overwritten or deleted. `pg_dump` takes one
consistent snapshot.

```bash
B="$APPDB/backups"; D="$B/diski9-app_0006-$TS.dump"; G="$B/globals-$TS.sql"; FREE=1; for f in "$D" "$G" "$B/SHA256SUMS-$TS" "$B/toc-$TS.txt"; do if [ -e "$f" ] || [ -L "$f" ]; then FREE=0; fi; done; [ -n "$TS" ] && [ "$FREE" = "1" ] && [ "$(pg_ro_on postgres -Atc "SELECT count(*) FROM pg_stat_activity WHERE datname = 'diski9' AND pid <> pg_backend_pid()")" = "0" ] && docker exec diski9-postgres-1 pg_dump -U diski9 -d diski9 -Fc > "$D" && chmod 400 "$D" && docker exec diski9-postgres-1 pg_dumpall -U diski9 --globals-only --no-role-passwords > "$G" && chmod 400 "$G" && echo STEP-OK || echo "STEP-FAILED: an output path exists, the source has a session, or the backup failed"
```

**On `STEP-FAILED`:** stop and report. Do not delete, move or overwrite any file.

```bash
[ ! -e "$B/SHA256SUMS-$TS" ] && [ ! -L "$B/SHA256SUMS-$TS" ] && (cd "$B" && shasum -a 256 "diski9-app_0006-$TS.dump" "globals-$TS.sql" | tee "SHA256SUMS-$TS") && head -c 5 "$D" && echo || echo "STOP: the checksum list already exists or hashing failed"
```

```bash
[ ! -e "$B/toc-$TS.txt" ] && [ ! -L "$B/toc-$TS.txt" ] && docker exec -i diski9-postgres-1 pg_restore --list < "$D" > "$B/toc-$TS.txt" && grep -c 'TABLE DATA app ' "$B/toc-$TS.txt" || echo "STOP: the table of contents already exists or could not be read"
```

**Expected:** two checksums, `PGDMP`, then `41`.

**D. After the backup.** The source must still have no other session **and** unchanged application
tables. The success marker prints only when the session count is exactly zero and the comparison
matches:

```bash
SESS="$(pg_ro_on postgres -Atc "SELECT count(*) FROM pg_stat_activity WHERE datname = 'diski9' AND pid <> pg_backend_pid()")"; echo "sessions=$SESS"; [ "$SESS" = "0" ] && pg_ro_on diski9 -A -F $'\t' < "$APPDB/sql/counts_checksums.sql" > "$APPDB/post/original_after_dump.tsv" && diff "$APPDB/pre/original_counts_checksums.tsv" "$APPDB/post/original_after_dump.tsv" && echo SOURCE-UNCHANGED-AFTER-BACKUP || echo "STOP: a session appeared or the source changed"
```

**Expected:** `sessions=0`, then `SOURCE-UNCHANGED-AFTER-BACKUP`.

**E. What this shows, and what it does not.** With the check before the backup, it shows the
backup was taken with no other session, from a source whose **application tables** have the same row
counts and content checksums as the G1-R snapshot (the snapshot's columns; the few columns listed in
`counts_checksums.sql`'s exclusion list are not compared). It is **not** a comparison of every
PostgreSQL object: sequences, indexes, functions, triggers, row-level-security policies, grants,
database-level settings and the `public` schema's other objects are not compared here. Roles and
grants are checked separately in G4 (`roles.sql`), and identity and entitlements in step 7.

### 6. Create `diski9_phase9` (only if absent) and restore into it

Creation and restore are bound to **this** preparation.

- **Creation** proceeds only if all of these hold:
  - the cluster is the recorded cluster;
  - no `diski9_phase9` exists;
  - no earlier creation record exists.
- **The creation record:** `$APPDB/phase9-created.txt` holds the cluster identifier, the new
  database's PostgreSQL oid and `$TS`. An oid identifies that database for its whole life; a later
  database of the same name gets a different one.
- **The restore** runs only into the database that record identifies, on the same cluster, for
  the same `$TS`. It also requires that database to be empty (no `app` or `match_research`
  schema) and not already restored, and the backup checksum to be verified.
- **Never** into a pre-existing database merely because of its name.

```bash
(cd "$APPDB/backups" && shasum -a 256 -c "SHA256SUMS-$TS") && echo CHECKSUM-OK || echo CHECKSUM-FAILED
```

```bash
[ -n "$CLUSTER_SID" ] && [ "$(pg_ro_on postgres -Atc "SELECT system_identifier FROM pg_control_system()")" = "$CLUSTER_SID" ] && [ ! -e "$APPDB/phase9-created.txt" ] && [ "$(pg_ro_on postgres -Atc "SELECT count(*) FROM pg_database WHERE datname = 'diski9_phase9'")" = "0" ] && docker exec diski9-postgres-1 createdb -U diski9 diski9_phase9 && P9OID="$(pg_ro_on postgres -Atc "SELECT oid FROM pg_database WHERE datname = 'diski9_phase9'")" && case "$P9OID" in ''|*[^0-9]*) false;; *) true;; esac && (umask 077 && echo "$CLUSTER_SID $P9OID $TS" > "$APPDB/phase9-created.txt") && echo "CREATED diski9_phase9 (cluster $CLUSTER_SID, oid $P9OID)" || echo "REFUSED: other cluster, an earlier creation record, an existing diski9_phase9, or creation failed"
```

**Expected:** `CREATED diski9_phase9 (cluster …, oid …)`.

**If it reports `REFUSED` after `createdb` succeeded** (for example, the record could not be
written), stop and report. The guarded drop (R1) deliberately refuses a database that has no
creation record.

```bash
read -r M_SID M_OID M_TS < "$APPDB/phase9-created.txt" && [ "$M_SID" = "$CLUSTER_SID" ] && [ "$M_TS" = "$TS" ] && [ "$(pg_ro_on postgres -Atc "SELECT system_identifier FROM pg_control_system()")" = "$M_SID" ] && [ "$(pg_ro_on postgres -Atc "SELECT oid FROM pg_database WHERE datname = 'diski9_phase9'")" = "$M_OID" ] && [ "$(pg_ro_on diski9_phase9 -Atc "SELECT count(*) FROM pg_namespace WHERE nspname IN ('app','match_research')")" = "0" ] && [ ! -e "$APPDB/phase9-restored.txt" ] && (cd "$APPDB/backups" && shasum -a 256 -c "SHA256SUMS-$TS") && docker exec -i diski9-postgres-1 pg_restore -U diski9 -d diski9_phase9 --exit-on-error < "$APPDB/backups/diski9-app_0006-$TS.dump" && (umask 077 && echo "$M_SID $M_OID $TS restored" > "$APPDB/phase9-restored.txt") && echo RESTORE-OK || echo "RESTORE-FAILED or REFUSED (not the database created for this preparation, not empty, already restored, or checksum mismatch)"
```

**On `RESTORE-FAILED`:** use R1 to remove only the database this preparation created, then repeat
step 6 (with approval).

### 7. Verify the copy equals the original (before any migration)

```bash
pg_ro_on diski9_phase9 -A -F $'\t' < "$APPDB/sql/counts_checksums.sql" > "$APPDB/pre/copy_counts_checksums.tsv" && diff "$APPDB/pre/original_counts_checksums.tsv" "$APPDB/pre/copy_counts_checksums.tsv" && echo COPY-IDENTICAL
```

```bash
pg_ro_on diski9_phase9 -Atc "SELECT version_num FROM public.app_alembic_version" && pg_ro_on diski9_phase9 < "$APPDB/sql/identity.sql" > "$APPDB/pre/copy_identity.txt" && diff "$APPDB/pre/original_identity.txt" "$APPDB/pre/copy_identity.txt" && echo IDENTITY-IDENTICAL
```

**Expected:** `COPY-IDENTICAL`, then `app_0006`, then `IDENTITY-IDENTICAL`.

`COPY-IDENTICAL` means the copy's application tables have the same row counts and content checksums
as the G1-R snapshot (over the snapshot's columns). It does not compare sequences, indexes,
functions, triggers, policies, grants or database settings; grants and roles are verified in G4.

Original unchanged (repeat at the end of every write gate):

```bash
pg_ro_on diski9 -A -F $'\t' < "$APPDB/sql/counts_checksums.sql" > "$APPDB/post/original_now.tsv" && diff "$APPDB/pre/original_counts_checksums.tsv" "$APPDB/post/original_now.tsv" && pg_ro_on diski9 -Atc "SELECT version_num FROM public.app_alembic_version" && echo ORIGINAL-UNCHANGED
```

### 8. Phase 9 connection file (diski9_phase9 only; secret handling)

The file is derived from the main checkout's URL without printing it.

- The database name is replaced with `diski9_phase9`.
- The file is created exclusively, with mode `0600`, outside every worktree.
- The source URL must name `diski9`, so a wrong source is refused.

```bash
mkdir -p "$HOME/.config/diski9" && chmod 700 "$HOME/.config/diski9" && uv run python -I - "$HOME/Desktop/diski9/.env" "$HOME/.config/diski9/phase9-appdb.env" <<'PY'
import os, sys
from sqlalchemy.engine import make_url
src, dst = sys.argv[1], sys.argv[2]
lines = [l for l in open(src) if l.startswith("DISKI9_APP_DATABASE_URL=")]
if not lines:
    sys.exit("REFUSED: no DISKI9_APP_DATABASE_URL in the main checkout's .env")
u = make_url(lines[-1].split("=", 1)[1].strip().strip('"').strip("'"))
if u.database != "diski9" or u.port not in (None, 5432) or u.host not in ("127.0.0.1", "localhost"):
    sys.exit("REFUSED: the source URL is not the local diski9 database on port 5432")
new = u.set(database="diski9_phase9").render_as_string(hide_password=False)
if "'" in new:
    sys.exit("REFUSED: unexpected quote character in the URL")
fd = os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
os.write(fd, f"DISKI9_APP_DATABASE_URL='{new}'\nDISKI9_APP_ENVIRONMENT=development\n".encode())
os.close(fd)
print("WROTE", dst, "(database diski9_phase9; password not shown)")
PY
```

```bash
ls -l "$HOME/.config/diski9/phase9-appdb.env"
```

**Expected:** `-rw-------`.

**Load it** (in every Phase 9 terminal from now on), and define the target guard:

```bash
set -a && . "$HOME/.config/diski9/phase9-appdb.env" && set +a
```

```bash
appdb_guard() { local got; got="$(uv run python -c 'import os; from sqlalchemy import create_engine, text; from sqlalchemy.engine import make_url; u=make_url(os.environ["DISKI9_APP_DATABASE_URL"]); assert u.database=="diski9_phase9"; c=create_engine(u).connect(); db, sid=c.execute(text("SELECT current_database(), system_identifier FROM pg_control_system()")).one(); print(db, sid); c.close()' 2>/dev/null)" && [ "$got" = "diski9_phase9 $CLUSTER_SID" ] && echo "APPDB TARGET OK: $got" || { echo "REFUSED: the application database target is not diski9_phase9 on this cluster"; return 1; }; }
```

```bash
appdb_guard && uv run diski9 app-db current
```

**Expected:** `APPDB TARGET OK: diski9_phase9 <cluster id>`, then `current app_0006; head app_0014`.

**Why the Phase 9 worktree must not contain a `.env`:** the application settings read `.env` from
the current directory. A `.env` in the worktree would silently apply to every command run there.
The connection file is loaded explicitly instead.

**Stop. G3 needs separate approval.**

---

## G3 — roles and migration of `diski9_phase9` only (separate approval)

**Scope.** G3 creates one cluster role (`diski9_research`) and migrates **only** `diski9_phase9`,
the database created and restored in G2 (cluster `7709758415108948006`, oid `24192`), in two stages:
`app_0006` → `app_0012`, then `app_0012` → `app_0014`. The original `diski9` is never written; it is
verified unchanged before, between and after the stages. G4 (read-only verification) and G5 stay
separately gated.

**Why the role must exist before stage 2.** `app_0013` and `app_0014` grant privileges and create
policies **only for roles that exist at that moment** (`IF EXISTS … pg_roles`). Without
`diski9_research`, its grants and policies would be silently skipped. Stage 2 therefore refuses
unless the role exists.

**Cluster-wide effects of the role, and how they are controlled:**

- A role exists across the whole PostgreSQL instance, not per database. Creating
  `diski9_research` adds one row to `pg_roles` and nothing else. It is `NOLOGIN`, not superuser, and
  cannot create databases or roles, replicate or bypass row-level security; it has no members.
- It receives privileges **only** where they are granted. The migrations grant them only in
  `diski9_phase9`. Like every role, it is implicitly part of `PUBLIC`, but as `NOLOGIN` with no
  members it cannot connect; only a superuser connection (the application's, through
  `SET LOCAL ROLE`, R6) can act as it.
- `diski9_app` already exists (G1-R) and is **not modified**: no G3 role-management statement
  touches it (read-only checks do reference it), and its restored grants stay as they are. The
  migrations add its grants on the new tables in `diski9_phase9` only.
- **Controls:**
  - A snapshot of every cluster role's **name and seven selected attributes** (login, superuser,
    create role, create database, bypass RLS, replication, inherit) is taken before and after. The
    change must be **exactly** one added row, `diski9_research|f|f|f|f|f|f|t`
    (`ROLE-CHANGE-EXACT`). The snapshot is not an exhaustive record of every role property
    (connection limits, password validity and role-level settings are not compared).
  - Before the migration, the new role must hold **no explicit table privileges** (as listed in
    `information_schema.role_table_grants`) in `diski9` and `diski9_phase9`, and have **no
    memberships in either direction**: it is not a member of any role, and no role is a member of
    it. This is not an exhaustive audit of every privilege type (schema, sequence, function,
    database, column or default privileges are not enumerated); the full post-migration privilege
    and policy verification is G4.
  - Immediately before each migration stage, both runtime roles must still have exactly the
    expected attributes and no memberships in either direction (`roles_ok`).
- **Persistence:** the role outlives `diski9_phase9`. Recovery R1 (dropping the database) does not
  remove it; it then holds no privileges anywhere. Dropping the role is not part of any procedure.

**Other expected effects inside `diski9_phase9` only:** `app_0008` creates the `btree_gist`
extension (per database); `app_0013`/`app_0014` create the `match_research` schema, its five tables,
functions, grants and policies. Each revision runs in its own transaction: a failed revision is
rolled back, earlier revisions stay (R2).

### 8b. G3 terminal setup (repeat in every new terminal)

1. Sync the worktree to the commit you approved for G3 with step 4a's sync block (`SYNC-OK`).
2. Repeat step 4a's dependency checks (block B): `LOCK-UNCHANGED`, then the frozen sync with the
   `server` and `lucy` extras and `3.12.16 2.1.8 3.3.9 3.62.2`.
3. Repeat step 0, and reload the cluster identifier (step 1, second block): `CLUSTER OK:
   7709758415108948006`.
4. Check the Phase 9 connection file (a regular file, mode `0600`), then load it and define
   `appdb_guard` (step 8):

```bash
F="$HOME/.config/diski9/phase9-appdb.env"; if [ -f "$F" ] && [ ! -L "$F" ] && [ "$(ls -l "$F" | cut -c1-10)" = "-rw-------" ]; then echo CONNECTION-FILE-OK; else echo "STOP: the connection file is missing, a symlink, or not mode 0600"; fi
```

**Expected:** `CONNECTION-FILE-OK`. Do not change its mode or content; report instead.

Type the oid recorded for `diski9_phase9` in the accepted G2 report:

```bash
P9_OID_EXPECTED="24192"
```

Show the G2 creation and restore records (read-only):

```bash
for f in "$APPDB/phase9-created.txt" "$APPDB/phase9-restored.txt"; do if [ -f "$f" ] && [ ! -L "$f" ]; then printf '%s: %s\n' "${f##*/}" "$(cat "$f")"; else echo "STOP: ${f##*/} is missing or a symlink"; fi; done
```

**Expected:** `phase9-created.txt: 7709758415108948006 24192 20261206T121300Z` and
`phase9-restored.txt: 7709758415108948006 24192 20261206T121300Z restored`. If the format differs
(for example, because of the refined G2 commands), **stop and report**; nothing is changed.

Define the identity guard. Through the **application connection itself** it requires the database
name, the cluster identifier and the oid to equal the G2 records and the typed oid; it also checks
the oid in the catalogue:

```bash
appdb_identity() { local got; [ -f "$APPDB/phase9-created.txt" ] && [ ! -L "$APPDB/phase9-created.txt" ] && [ -f "$APPDB/phase9-restored.txt" ] && [ ! -L "$APPDB/phase9-restored.txt" ] && read -r M_SID M_OID M_TS < "$APPDB/phase9-created.txt" && [ "$M_SID" = "$CLUSTER_SID" ] && [ "$M_OID" = "$P9_OID_EXPECTED" ] && [ "$(cat "$APPDB/phase9-restored.txt")" = "$M_SID $M_OID $M_TS restored" ] && got="$(uv run python -c 'import os; from sqlalchemy import create_engine, text; from sqlalchemy.engine import make_url; u=make_url(os.environ["DISKI9_APP_DATABASE_URL"]); assert u.database=="diski9_phase9"; c=create_engine(u).connect(); print(*c.execute(text("SELECT current_database(), (SELECT system_identifier FROM pg_control_system()), (SELECT oid FROM pg_database WHERE datname = current_database())")).one()); c.close()' 2>/dev/null)" && [ "$got" = "diski9_phase9 $CLUSTER_SID $M_OID" ] && [ "$(pg_ro_on postgres -Atc "SELECT oid FROM pg_database WHERE datname = 'diski9_phase9'")" = "$M_OID" ] && echo "APPDB IDENTITY OK: $got" || { echo "REFUSED: the target is not the diski9_phase9 created and restored in G2 (name, cluster or oid)"; return 1; }; }
```

Define the runtime-role check. It requires both roles to exist with exactly the expected selected
attributes (login, superuser, create role, create database, bypass RLS, replication all off;
inherit on) and **no memberships in either direction**:

```bash
roles_ok() { local a m; a="$(pg_ro_on postgres -Atc "SELECT string_agg(format('%s:%s%s%s%s%s%s%s', rolname, rolcanlogin::int, rolsuper::int, rolcreaterole::int, rolcreatedb::int, rolbypassrls::int, rolreplication::int, rolinherit::int), ',' ORDER BY rolname) FROM pg_roles WHERE rolname IN ('diski9_app','diski9_research')")" && m="$(pg_ro_on postgres -Atc "SELECT count(*) FROM pg_auth_members m JOIN pg_roles r ON r.oid IN (m.member, m.roleid) WHERE r.rolname IN ('diski9_app','diski9_research')")" && [ "$a|$m" = "diski9_app:0000001,diski9_research:0000001|0" ] && echo "ROLES OK: $a|$m" || { echo "REFUSED: runtime roles are missing or have unexpected attributes or memberships (${a:-?}|${m:-?})"; return 1; }; }
```

### 8c. G3 pre-execution checks (read-only)

The six SQL helpers still match the approved G2 manifest. Nothing is created, rewritten or replaced:

```bash
printf '%s  %s\n' 6277e8faeec21885d1e768b2edc0bd337237cef3702e8c9b03ee04988604ac59 counts_checksums.sql e090857e1d7962711f4c92598023ba016a5fd179a25914fa1ab8d15977f73a42 identity.sql efa52286d15da9f6674bec2b3606503f6cf3b3e71d5d3c8a454502ec94ede72a new_values.sql a2ab8f12abdc88445660817294879951697607e37922f7b6ea0b0a6821fc8453 post.sql 205a2b0f67075d7134e43741e52e645051d75679e825fa3e081bbdb806c9b517 preconditions.sql 828c544410d2b4616eb118a7aaace9d55308cf55840a5d0c94484b91fd919dba roles.sql | (cd "$APPDB/sql" && shasum -a 256 -c -) && echo MANIFEST-OK || echo "STOP: MANIFEST MISMATCH"
```

**Expected:** six `OK` lines, then `MANIFEST-OK`. On any `FAILED` or missing file: **stop and
report**.

```bash
appdb_identity && appdb_guard && uv run diski9 app-db current
```

**Expected:** `APPDB IDENTITY OK: diski9_phase9 7709758415108948006 24192`, `APPDB TARGET OK: …`,
then `current app_0006; head app_0014`.

The original is unchanged (the step 7 check):

```bash
pg_ro_on diski9 -A -F $'\t' < "$APPDB/sql/counts_checksums.sql" > "$APPDB/post/original_pre_g3.tsv" && diff "$APPDB/pre/original_counts_checksums.tsv" "$APPDB/post/original_pre_g3.tsv" && [ "$(pg_ro_on diski9 -Atc "SELECT version_num FROM public.app_alembic_version")" = "app_0006" ] && echo ORIGINAL-UNCHANGED || echo "STOP: the original changed"
```

The copy is unchanged since G2:

```bash
pg_ro_on diski9_phase9 -A -F $'\t' < "$APPDB/sql/counts_checksums.sql" > "$APPDB/post/phase9_pre_g3.tsv" && diff "$APPDB/pre/copy_counts_checksums.tsv" "$APPDB/post/phase9_pre_g3.tsv" && echo COPY-UNCHANGED-SINCE-G2 || echo "STOP: diski9_phase9 changed since G2"
```

No other session on either database and no application process:

```bash
SESS="$(pg_ro_on postgres -Atc "SELECT count(*) FROM pg_stat_activity WHERE datname IN ('diski9','diski9_phase9') AND pid <> pg_backend_pid()")"; PROCS="$(ps aux | grep -E 'diski9 (serve|scheduler|jobs|ops)|gunicorn|waitress|flask' | grep -v grep | wc -l | tr -d ' ')"; echo "sessions=$SESS processes=$PROCS"; [ "$SESS" = "0" ] && [ "$PROCS" = "0" ] && echo TARGETS-IDLE || echo "STOP: a session or application process is present"
```

**Expected:** `ORIGINAL-UNCHANGED`, `COPY-UNCHANGED-SINCE-G2`, `sessions=0 processes=0`,
`TARGETS-IDLE`. Anything else: stop.

The G3 timestamp, created once (reload it in a new terminal with the second block):

```bash
if [ -e "$APPDB/g3-ts.txt" ] || [ -L "$APPDB/g3-ts.txt" ]; then echo "REFUSED: a G3 timestamp already exists; report it"; else export G3TS="$(date -u +%Y%m%dT%H%M%SZ)" && (umask 077 && echo "$G3TS" > "$APPDB/g3-ts.txt") && echo "$G3TS"; fi
```

```bash
G3_READ="$(cat "$APPDB/g3-ts.txt")"; case "$G3_READ" in [0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]T[0-9][0-9][0-9][0-9][0-9][0-9]Z) export G3TS="$G3_READ" && echo "G3TS OK: $G3TS";; *) echo "REFUSED: G3 timestamp record missing or malformed";; esac
```

Snapshot every cluster role before the change:

```bash
F="$APPDB/pre/cluster-roles-before-g3-$G3TS.txt"; if [ -z "$G3TS" ] || [ -e "$F" ] || [ -L "$F" ]; then echo "REFUSED: no G3 timestamp, or the snapshot exists"; else pg_ro_on postgres -Atc "SELECT rolname, rolcanlogin, rolsuper, rolcreaterole, rolcreatedb, rolbypassrls, rolreplication, rolinherit FROM pg_roles ORDER BY rolname" > "$F" && grep '^diski9' "$F"; fi
```

**Expected:** a `diski9|t|t|…` line (the cluster's bootstrap superuser; its other attributes depend
on the image) and `diski9_app|f|f|f|f|f|f|t`, and **no** `diski9_research` line. If `diski9_research` already exists,
stop and report.

### 9. Create `diski9_research` (cluster-wide; the only role change)

Only `diski9_research` is created, with every attribute explicit (the same result as the
repository's `docker/postgres/init/01-roles-and-test-database.sql`). The command refuses unless the
target identity holds, `diski9_app` exists and `diski9_research` does not:

```bash
appdb_identity && [ "$(pg_ro_on postgres -Atc "SELECT count(*) FROM pg_roles WHERE rolname = 'diski9_app'")" = "1" ] && [ "$(pg_ro_on postgres -Atc "SELECT count(*) FROM pg_roles WHERE rolname = 'diski9_research'")" = "0" ] && docker exec -i diski9-postgres-1 psql -U diski9 -d diski9_phase9 -X -q -v ON_ERROR_STOP=1 -c "CREATE ROLE diski9_research NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS INHERIT" && echo STEP-OK || echo "STEP-FAILED or REFUSED (identity, diski9_app missing, or diski9_research already exists)"
```

The cluster change must be exactly that one role:

```bash
A="$APPDB/post/cluster-roles-after-g3-$G3TS.txt"; DF="$APPDB/post/cluster-roles-diff-g3-$G3TS.txt"; BF="$APPDB/pre/cluster-roles-before-g3-$G3TS.txt"; if [ -z "$G3TS" ] || [ ! -f "$BF" ] || [ -e "$A" ] || [ -L "$A" ] || [ -e "$DF" ] || [ -L "$DF" ]; then echo "REFUSED: no G3 timestamp, no before-snapshot, or an after-snapshot or diff file exists"; elif pg_ro_on postgres -Atc "SELECT rolname, rolcanlogin, rolsuper, rolcreaterole, rolcreatedb, rolbypassrls, rolreplication, rolinherit FROM pg_roles ORDER BY rolname" > "$A"; then diff "$BF" "$A" > "$DF"; RC=$?; case "$RC" in 0) echo "STOP: no role change was recorded";; 1) RD="$(grep '^[<>]' "$DF")"; echo "$RD"; [ "$RD" = "> diski9_research|f|f|f|f|f|f|t" ] && echo ROLE-CHANGE-EXACT || echo "STOP: the cluster role change is not exactly the new diski9_research";; *) echo "STOP: the snapshot comparison failed (diff status $RC)";; esac; else echo "STOP: the after-snapshot could not be read"; fi
```

It holds no explicit table privileges in either database, and has no memberships in either
direction (member of a role, or a role that is its member):

```bash
for db in diski9 diski9_phase9; do printf '%s %s\n' "$db" "$(pg_ro_on "$db" -Atc "SELECT (SELECT count(*) FROM information_schema.role_table_grants WHERE grantee = 'diski9_research') + (SELECT count(*) FROM pg_auth_members m JOIN pg_roles r ON r.oid IN (m.member, m.roleid) WHERE r.rolname = 'diski9_research')")"; done
```

```bash
F="$APPDB/pre/roles-after-creation.txt"; if [ -e "$F" ] || [ -L "$F" ]; then echo "REFUSED: the report exists"; else pg_ro_on diski9_phase9 < "$APPDB/sql/roles.sql" | tee "$F"; fi
```

**Expected:** `> diski9_research|f|f|f|f|f|f|t`, `ROLE-CHANGE-EXACT` (if `diff` reports no change,
or fails, the block prints a distinct `STOP` line), `diski9 0`, `diski9_phase9 0`;
in the roles report, both roles with `canlogin`, `super`, `createrole`, `createdb`, `bypassrls` and
`replication` all `f` and `rolinherit` `t`, no memberships, no `match_research` privileges or
policies yet, `diski9_app` with grants on 41 `app` tables and `diski9_research` with none.

### 10. Migration stage 1: `diski9_phase9` from app_0006 to app_0012

```bash
L="$APPDB/post/upgrade-stage1-$G3TS.log"; if [ -z "$G3TS" ] || [ -e "$L" ] || [ -L "$L" ]; then echo "REFUSED: no G3 timestamp, or the log exists"; else [ "$(pg_ro_on postgres -Atc "SELECT count(*) FROM pg_stat_activity WHERE datname IN ('diski9','diski9_phase9') AND pid <> pg_backend_pid()")" = "0" ] && appdb_identity && appdb_guard && roles_ok && [ "$(uv run diski9 app-db current)" = "current app_0006; head app_0014" ] && uv run diski9 app-db upgrade --revision app_0012 2>&1 | tee "$L" | tail -1 && echo STEP-OK || echo STEP-FAILED; fi
```

**Expected:** `APPDB IDENTITY OK …`, `APPDB TARGET OK …`,
`ROLES OK: diski9_app:0000001,diski9_research:0000001|0`, then
`competition schema at app_0012 (postgresql+psycopg://diski9:***@127.0.0.1:5432/diski9_phase9)`,
then `STEP-OK`. **On `STEP-FAILED`, stop (R2):** no retry, no downgrade.

```bash
appdb_identity && uv run diski9 app-db current
```

**Expected:** `current app_0012; head app_0014`.

**Expected changes after stage 1:**

| Change | Detail |
|---|---|
| Tables in `app` | 41 → **46**. Six added (`championships`, `championship_rounds`, `championship_versions`, `championship_standings`, `submission_views`, `celebration_acks`); one dropped (`championship_freezes`, empty). |
| New rows | `celebration_acks`: **9** (three non-deleted users × 3), all `baseline_pending`. `round_schedules`: weekend v3 (`a3-432-v1`). |
| Changed rows | `round_schedules` weekend v2: `active_to` set to the migration instant. |
| New columns | `profiles.portfolio_sharing` false and `…_changed_at` NULL; `round_snapshots.edition` 1; `snapshot_offers.oldest_observation_at` NULL; `score_sets` and `round_scores` columns (both tables empty). These are the columns excluded from the checksums. |
| Extension | `btree_gist` |
| Everything else | Identical row counts and content checksums (39 tables). |

The comparison is classified mechanically against that table:

```bash
S1="$APPDB/post/stage1_counts_checksums.tsv"; if [ -e "$S1" ] || [ -L "$S1" ]; then echo "REFUSED: the stage 1 snapshot exists"; else pg_ro_on diski9_phase9 -A -F $'\t' < "$APPDB/sql/counts_checksums.sql" > "$S1" && uv run python -I -c 'import sys
def load(p):
    rows = {}; foot = None
    for i, l in enumerate(open(p).read().splitlines()):
        if i == 0: continue
        if l.startswith("("): foot = l; continue
        t, c, h = l.split("\t"); rows[t] = (int(c), h)
    return rows, foot
a, fa = load(sys.argv[1]); b, fb = load(sys.argv[2])
new = {"championships", "championship_rounds", "championship_versions", "championship_standings", "submission_views", "celebration_acks"}
p = []
if set(a) - set(b) != {"championship_freezes"}: p.append("removed %s" % sorted(set(a) - set(b)))
if set(b) - set(a) != new: p.append("added %s" % sorted(set(b) - set(a)))
if a.get("championship_freezes", (None,))[0] != 0: p.append("championship_freezes was not empty")
for t in sorted(new & set(b)):
    want = 9 if t == "celebration_acks" else 0
    if b[t][0] != want: p.append("%s rows %s, expected %s" % (t, b[t][0], want))
changed = sorted(t for t in set(a) & set(b) if a[t] != b[t])
if changed != ["round_schedules"]: p.append("changed %s" % changed)
elif (a["round_schedules"][0], b["round_schedules"][0]) != (2, 3): p.append("round_schedules rows %s to %s" % (a["round_schedules"][0], b["round_schedules"][0]))
if (fa, fb) != ("(41 rows)", "(46 rows)"): p.append("footer %s to %s" % (fa, fb))
print("unchanged tables: %d" % sum(1 for t in set(a) & set(b) if a[t] == b[t]))
print("STAGE1-CHANGES-AS-EXPECTED" if not p else "STOP: " + "; ".join(p))' "$APPDB/pre/copy_counts_checksums.tsv" "$S1"; fi
```

**Expected:** `unchanged tables: 39`, then `STAGE1-CHANGES-AS-EXPECTED`.

```bash
F="$APPDB/post/new_values-stage1.txt"; if [ -e "$F" ] || [ -L "$F" ]; then echo "REFUSED: the report exists"; else pg_ro_on diski9_phase9 < "$APPDB/sql/new_values.sql" | tee "$F"; fi
```

**Expected** (the runbook's values govern, as labelled in the file): `sharing_on 0`,
`changed_at_set 0`; `not_edition_1 0`; offers `set 0`; results tables `0 | 0`; `expected_rows`,
`rows` and `pending` all `9`, `non_default 0`; v3 `t | t | a3-432-v1 | t`; table count `app | 46`.

Then repeat the **original-unchanged** check from 8c: `ORIGINAL-UNCHANGED`. Anything else: **stop**
(R).

### 11. Migration stage 2: `diski9_phase9` from app_0012 to app_0014

In both stage blocks the session check runs **first**, before the block's own identity, guard and
revision probes connect to `diski9_phase9`: a connection that has just closed can still appear in
`pg_stat_activity` for a moment, so checking afterwards could refuse spuriously.

Stage 2 refuses unless both runtime roles still have exactly the expected attributes and no
memberships (`roles_ok`; the research role's grants and policies depend on it existing), and the
database is at `app_0012`:

```bash
L="$APPDB/post/upgrade-stage2-$G3TS.log"; if [ -z "$G3TS" ] || [ -e "$L" ] || [ -L "$L" ]; then echo "REFUSED: no G3 timestamp, or the log exists"; else [ "$(pg_ro_on postgres -Atc "SELECT count(*) FROM pg_stat_activity WHERE datname IN ('diski9','diski9_phase9') AND pid <> pg_backend_pid()")" = "0" ] && appdb_identity && appdb_guard && roles_ok && [ "$(uv run diski9 app-db current)" = "current app_0012; head app_0014" ] && uv run diski9 app-db upgrade --revision app_0014 2>&1 | tee "$L" | tail -1 && echo STEP-OK || echo STEP-FAILED; fi
```

**Expected:** `APPDB IDENTITY OK …`, `APPDB TARGET OK …`,
`ROLES OK: diski9_app:0000001,diski9_research:0000001|0`, then
`competition schema at app_0014 (postgresql+psycopg://diski9:***@127.0.0.1:5432/diski9_phase9)`,
then `STEP-OK`. **On `STEP-FAILED`, stop (R2).**

```bash
appdb_identity && uv run diski9 app-db current && pg_ro_on diski9_phase9 -Atc "SELECT (SELECT count(*) FROM information_schema.role_table_grants WHERE grantee = 'diski9_research' AND table_schema = 'match_research'), (SELECT count(*) FROM pg_policies WHERE schemaname = 'match_research' AND 'diski9_research' = ANY (roles)), (SELECT count(*) FROM pg_policies WHERE schemaname = 'match_research' AND 'diski9_app' = ANY (roles))"
```

**Expected:** `current app_0014; head app_0014`, then `6|3|5`: the research role's six table
privileges (`revisions`, `runs`, `usage_ledger`: INSERT and SELECT each) and three policies were
created, and the web role's five policies. This only confirms the conditional grants took effect;
the full role, privilege and policy verification is G4.

Then repeat the **original-unchanged** check from 8c: `ORIGINAL-UNCHANGED`, with `diski9` still at
`app_0006`.

**Stop. G3 ends here. G4 (read-only verification and the ledger identity) needs separate approval.**

---

## G4 — verification and the authoritative ledger identity (read-only)

**Scope.** G4 changes nothing.

- **Read-only access, enforced by PostgreSQL on every connection G4 opens:**
  - **`psql` reads** use `pg_ro_on`, which starts each session with
    `default_transaction_read_only=on`.
  - **Application connections** (the identity check, `app-db current` and `app-db check`, the owner
    listing and the ledger probe) run only inside the **G4 read-only helper** (`g4py`, defined
    below). The helper is not part of the application and changes none of it. Through SQLAlchemy's
    pool events, every connection that process opens, through any engine, is set to
    `SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY` when created and re-verified on every
    checkout. The process stops if either fails.
  - **Why a helper:** the application's engine sets its own startup options, which would override a
    `PGOPTIONS` setting, so an environment variable alone would not reliably apply.
  - **Proof on the actual connection:** before doing anything else, every helper run checks through
    the application connection that the session and the transaction are read-only, and that the
    server refuses a harmless write (a temporary table) with SQLSTATE `25006`.
  - **The superseded functions:** `appdb_guard` and `appdb_identity` are not used in G4; `g4_identity`
    replaces both.
- **No overwrites:** every report is written once, under the G4 timestamp; an existing path is
  refused.
- **Fail closed:** every helper run ends its report with `EXIT <code>`. A non-zero exit, a missing
  marker or a `STOP` line stops G4, and nothing is recorded.
- **Idle throughout:** the application and the scheduler stay stopped, and no other administrative
  work runs on either database, from the start of 11b to the end of 13.3. G4 checks this at the start
  and again at the end.
- **Coverage:** the stated invariants, privileges, policies (including their predicates) and
  identity. This is not an exhaustive PostgreSQL security or schema audit.

### 11b. G4 terminal setup (repeat in every new terminal)

1. Sync the worktree to the commit you approved for G4 with step 4a's sync block (`SYNC-OK`).
2. Repeat step 4a's dependency checks (block B): `LOCK-UNCHANGED`, then
   `3.12.16 2.1.8 3.3.9 3.62.2`.
3. Repeat step 0 and reload the cluster identifier: `CLUSTER OK: 7709758415108948006`.
4. Run the connection-file check from 8b (`CONNECTION-FILE-OK`) and load the file (step 8). Do not
   define or use `appdb_guard`.
5. Type `P9_OID_EXPECTED="24192"`, show the G2 records (8b; `24192` on both lines) and define
   `roles_ok` (8b).
6. Revalidate the approved six-file manifest (8c): six `OK` lines, then `MANIFEST-OK`.
7. Check that both databases are idle and no application process runs. Use the 8c block that prints
   `sessions=0 processes=0` and then `TARGETS-IDLE`. Keep them idle until G4 ends.
8. Define the G4 read-only helper and the identity guard (below), and check the helper's integrity:
   `G4-HELPER-OK`.

**The G4 read-only helper.** Its source is the Python block below, in this runbook at the approved
commit. It is read straight from the synced worktree, so you do not type or paste it, and it creates
no file. Every helper run is a fresh process that verifies identity and read-only access first.

<!-- fmt:off -->
<!-- g4-helper -->
```python
"""G4 read-only helper (runbook 1, G4; P9-CP95C2A-G4-REFINE). Not part of the application.

* Every database connection this process opens, through any engine (the application's
  own engine factory, the migration CLI's engine), is forced read-only when it is created
  and verified read-only each time it is checked out; otherwise the process stops.
* Each mode first verifies the target through the application connection: the database
  name, the cluster identifier and the oid, that the session and transaction are
  read-only, and that a harmless write (a temporary table) is refused by the server.
* Any failure prints a STOP line and exits non-zero.
"""

import logging
import sys
import uuid

from sqlalchemy import event, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.pool import Pool

FORCED = []


@event.listens_for(Pool, "connect")
def _force_read_only(dbapi_conn, _record):
    cur = dbapi_conn.cursor()
    cur.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
    cur.execute("SHOW default_transaction_read_only")
    value = cur.fetchone()[0]
    cur.close()
    dbapi_conn.commit()
    if value != "on":
        raise RuntimeError("a connection could not be forced read-only")
    FORCED.append(value)


@event.listens_for(Pool, "checkout")
def _verify_read_only(dbapi_conn, _record, _proxy):
    cur = dbapi_conn.cursor()
    cur.execute("SHOW default_transaction_read_only")
    value = cur.fetchone()[0]
    cur.close()
    dbapi_conn.rollback()
    if value != "on":
        raise RuntimeError("a connection is not read-only")


def stop(message, code=3):
    print("STOP: " + message)
    sys.exit(code)


def app_engine():
    from diski9.backend.db import BackendDatabaseSettings, make_app_engine

    settings = BackendDatabaseSettings()
    if make_url(settings.url()).database != "diski9_phase9":
        stop("the application connection does not name diski9_phase9", 2)
    return make_app_engine(settings)


def verify_identity(engine, sid, oid):
    with engine.connect() as c:
        row = c.execute(text(
            "SELECT current_database(), (SELECT system_identifier FROM pg_control_system())::text, "
            "(SELECT oid FROM pg_database WHERE datname = current_database())::text, "
            "current_setting('default_transaction_read_only'), "
            "current_setting('transaction_read_only')")).one()
        log = logging.getLogger("diski9.backend.db.engine")
        level, log.level = log.level, logging.CRITICAL
        try:
            c.execute(text("CREATE TEMPORARY TABLE g4_write_probe (x int)"))
            refused = "not refused"
        except DBAPIError as exc:
            refused = getattr(exc.orig, "sqlstate", None) or "unknown"
        finally:
            log.level = level
        c.rollback()
    db, got_sid, got_oid, session_ro, tx_ro = row
    if (db, got_sid, got_oid, session_ro, tx_ro, refused) != (
            "diski9_phase9", sid, oid, "on", "on", "25006"):
        stop(f"identity or read-only check failed: {db} {got_sid} {got_oid} "
             f"session {session_ro} transaction {tx_ro} write {refused}", 2)
    print(f"G4 IDENTITY OK: {db} {got_sid} {got_oid} | read-only session {session_ro}, "
          f"transaction {tx_ro} | write refused ({refused})")


def lucy(features):
    return ",".join(sorted(f for f in features if f.startswith("lucy."))) or "-"


def mode_appdb(engine, _args):
    from diski9.cli import main

    rc_current = main(["app-db", "current"])
    rc_check = main(["app-db", "check"])
    print(f"READ-ONLY CONNECTIONS: {len(FORCED)} (each forced and verified)")
    if rc_current != 0 or rc_check != 0:
        stop(f"app-db current exited {rc_current}, app-db check exited {rc_check}")


def mode_owners(engine, _args):
    from diski9.backend.auth.accounts import account

    with engine.execution_options(postgresql_readonly=True).connect() as c:
        ids = c.execute(text("SELECT id FROM app.users WHERE deleted_at IS NULL")).scalars().all()
        views = [account(c, i) for i in ids]
    for v in sorted(views, key=lambda v: v.username or ""):
        print(" | ".join([str(v.user_id), v.username or "-", v.status,
                          ",".join(sorted(v.roles)) or "-", lucy(v.features)]))


def mode_ledger(engine, args):
    from datetime import UTC, datetime
    from decimal import Decimal

    from diski9.backend.auth.accounts import account
    from diski9.backend.auth.permissions import AuthorizationError, Principal, require_feature
    from diski9.backend.auth.settings import AuthSettings
    from diski9.backend.repositories.match_research import PostgresResearchRepository
    from diski9.match_research.budget import BudgetConfig
    from diski9.research_eval import c2a

    sid, typed, want_username = args[0], args[2], args[3]
    try:
        uid = uuid.UUID(typed)
    except ValueError:
        stop("the typed owner id is not a valid user id")
    if str(uid) != typed:
        stop("the typed owner id is not in canonical form")
    ro = engine.execution_options(postgresql_readonly=True)
    with ro.connect() as c:
        deleted = c.execute(text("SELECT deleted_at IS NOT NULL FROM app.users WHERE id = :u"),
                            {"u": uid}).scalar_one_or_none()
        if deleted is None:
            stop("the typed owner id is not an application account")
        view = account(c, uid)
    try:
        require_feature(Principal(user_id=uid, roles=view.roles, features=view.features,
                                  username=view.username), "lucy.research")
        research = True
    except AuthorizationError:
        research = False
    onboarded = view.onboarded(AuthSettings().app_terms_version)
    print(f"account: {view.username} | status {view.status} | deleted {deleted} | "
          f"onboarded {onboarded} (information only)")
    print(f"owner role: {'owner' in view.roles} | lucy.research effective now: {research} | "
          f"active Lucy entitlements: {lucy(view.features)}")
    eligible = (view.username == want_username and view.status == "active" and not deleted
                and "owner" in view.roles and research)
    if not eligible:
        stop(f"the typed id is not the eligible {want_username} owner with an effective "
             "lucy.research entitlement")
    repo = PostgresResearchRepository(ro, user_id=str(uid), db_role=c2a.RESEARCH_ROLE)
    role = c2a.research_role_probe(repo, str(uid))
    print("research role:", role["effective_role"], "|", role["reason"])
    if not role["ok"]:
        stop("the research transaction does not run as diski9_research")
    ident = c2a.ledger_identity_of(repo)
    print("ledger identity:", ident)
    s = repo.usage_summary(datetime.now(UTC), BudgetConfig(monthly_ceiling_usd=Decimal("10")),
                           user_id=str(uid))
    p = c2a.programme_spend(repo, str(uid))
    print("month to date committed:", s["committed_usd"], "| open investigations:",
          s["open_investigation_reservations"]["count"])
    print("C2 programme since", p["programme_start"].isoformat(), ": cumulative",
          p["cumulative_usd"], "| ledger rows", p["ledger_rows"], "| open",
          p["open_reservations"]["count"])
    ok = (ident == f"pg:{sid}/diski9_phase9" and Decimal(s["committed_usd"]) == 0
          and s["open_investigation_reservations"]["count"] == 0
          and Decimal(p["cumulative_usd"]) == 0 and p["ledger_rows"] == 0
          and p["open_reservations"]["count"] == 0)
    if not ok:
        stop("the ledger identity or the starting usage is not as expected")
    print(f"READ-ONLY CONNECTIONS: {len(FORCED)} (each forced and verified)")
    print("LEDGER-READY " + ident)


MODES = {"identity": None, "appdb": mode_appdb, "owners": mode_owners, "ledger": mode_ledger}


def run(argv):
    if len(argv) < 3 or argv[0] not in MODES:
        stop("usage: identity|appdb|owners|ledger SID OID [OWNER_ID USERNAME]", 2)
    if argv[0] == "ledger" and len(argv) != 5:
        stop("the ledger probe needs SID OID OWNER_ID USERNAME", 2)
    engine = app_engine()
    try:
        verify_identity(engine, argv[1], argv[2])
        if MODES[argv[0]] is not None:
            MODES[argv[0]](engine, argv[1:])
    finally:
        engine.dispose()


try:
    run(sys.argv[1:])
except SystemExit:
    raise
except Exception as exc:  # noqa: BLE001 - the type only; never a URL or a value
    print(f"STOP: the G4 helper failed ({type(exc).__name__})")
    sys.exit(2)
```
<!-- fmt:on -->

Define the extractor and the runner, then check the helper's SHA-256:

```bash
rbg4() { uv run python -I -c 'import re,sys; t=open(sys.argv[1]).read(); m=re.findall(r"<!-- g4-helper -->\n```python\n(.*?)\n```\n", t, re.S); sys.stdout.write(m[0]+"\n") if len(m)==1 else sys.exit("REFUSED: the G4 helper is missing or not unique in the runbook")' ~/Desktop/diski9-p9/docs/evaluation/phase9_c2a_appdb_migration_runbook.md; }
```

```bash
g4py() { rbg4 | uv run python -I - "$@"; }
```

```bash
[ "$(rbg4 | shasum -a 256 | cut -d' ' -f1)" = "d856fedc71602634bc9fa9dea8823b53256655e5d968723e1d4076a0953cb3c2" ] && echo G4-HELPER-OK || echo "STOP: the G4 helper differs from the reviewed version"
```

**Expected:** `G4-HELPER-OK`. On `STOP`, report it and do not continue.

Define the G4 identity guard. It requires the G2 records to match the cluster and the typed oid, and
the catalogue oid to match. The helper then verifies, through the application connection, the name,
cluster and oid, the read-only session and transaction, and that a write is refused:

```bash
g4_identity() { [ -f "$APPDB/phase9-created.txt" ] && [ ! -L "$APPDB/phase9-created.txt" ] && [ -f "$APPDB/phase9-restored.txt" ] && [ ! -L "$APPDB/phase9-restored.txt" ] && read -r M_SID M_OID M_TS < "$APPDB/phase9-created.txt" && [ "$M_SID" = "$CLUSTER_SID" ] && [ "$M_OID" = "$P9_OID_EXPECTED" ] && [ "$(cat "$APPDB/phase9-restored.txt")" = "$M_SID $M_OID $M_TS restored" ] && [ "$(pg_ro_on postgres -Atc "SELECT oid FROM pg_database WHERE datname = 'diski9_phase9'")" = "$M_OID" ] && g4py identity "$CLUSTER_SID" "$M_OID" || { echo "REFUSED: the target is not the diski9_phase9 created and restored in G2 (name, cluster, oid or read-only)"; return 1; }; }
```

```bash
g4_identity
```

**Expected:** `G4 IDENTITY OK: diski9_phase9 7709758415108948006 24192 | read-only session on,
transaction on | write refused (25006)`.

Create the G4 timestamp once (in a new terminal, reload it with the second block):

```bash
if [ -e "$APPDB/g4-ts.txt" ] || [ -L "$APPDB/g4-ts.txt" ]; then echo "REFUSED: a G4 timestamp already exists; report it"; else export G4TS="$(date -u +%Y%m%dT%H%M%SZ)" && (umask 077 && echo "$G4TS" > "$APPDB/g4-ts.txt") && echo "$G4TS"; fi
```

```bash
G4_READ="$(cat "$APPDB/g4-ts.txt")"; case "$G4_READ" in [0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]T[0-9][0-9][0-9][0-9][0-9][0-9]Z) export G4TS="$G4_READ" && echo "G4TS OK: $G4TS";; *) echo "REFUSED: G4 timestamp record missing or malformed";; esac
```

The comparison helper prints `OK <name>`, or `STOP <name>` with the value found and the value
expected:

```bash
expect() { if [ "$3" = "$2" ]; then echo "OK $1"; else echo "STOP $1"; echo "  found:    $3"; echo "  expected: $2"; return 1; fi; }
```

### 12. Verification of `diski9_phase9` (read-only)

**12.1 Identity, roles and migration state.** The `app-db current` and `app-db check` commands run
inside the helper, so their connections are read-only too:

```bash
F="$APPDB/post/app-db-check-$G4TS.txt"; if [ -z "$G4TS" ] || [ -e "$F" ] || [ -L "$F" ]; then echo "REFUSED: no G4 timestamp, or the report exists"; else g4_identity && roles_ok && { g4py appdb "$CLUSTER_SID" "$P9_OID_EXPECTED" > "$F" 2>&1; RC=$?; echo "EXIT $RC" >> "$F"; cat "$F"; [ "$RC" = "0" ]; } && grep -q '^G4 IDENTITY OK: diski9_phase9 ' "$F" && grep -qx 'current app_0014; head app_0014' "$F" && grep -q '"schema_revision": "app_0014"' "$F" && grep -q '"up_to_date": true' "$F" && echo APP-DB-CHECK-OK || echo "STOP: identity, roles, read-only access or migration state"; fi
```

**Expected:**

- `G4 IDENTITY OK: diski9_phase9 7709758415108948006 24192 | …` (twice: the guard, then the helper
  run that writes the report);
- `ROLES OK: diski9_app:0000001,diski9_research:0000001|0`;
- `current app_0014; head app_0014`, then the check report with `"schema_revision": "app_0014"`,
  `"head": "app_0014"` and `"up_to_date": true`;
- `READ-ONLY CONNECTIONS: 3 (each forced and verified)`, then `EXIT 0`;
- `APP-DB-CHECK-OK`.

**12.2 Stage 2 left the application tables unchanged.** The final checksums are compared with
stage 1's:

```bash
F="$APPDB/post/final_counts_checksums-$G4TS.tsv"; if [ -z "$G4TS" ] || [ -e "$F" ] || [ -L "$F" ]; then echo "REFUSED: no G4 timestamp, or the report exists"; else pg_ro_on diski9_phase9 -A -F $'\t' < "$APPDB/sql/counts_checksums.sql" > "$F" && diff "$APPDB/post/stage1_counts_checksums.tsv" "$F" && echo APP-SCHEMA-UNCHANGED-BY-STAGE-2 || echo "STOP: the application tables changed after stage 1"; fi
```

**12.3 The new values are unchanged since stage 1.** Every section is compared except the table
counts, which now include `match_research`:

```bash
F="$APPDB/post/new_values-g4-$G4TS.txt"; if [ -z "$G4TS" ] || [ -e "$F" ] || [ -L "$F" ]; then echo "REFUSED: no G4 timestamp, or the report exists"; else pg_ro_on diski9_phase9 < "$APPDB/sql/new_values.sql" > "$F" && diff <(sed '/== table counts by schema/,$d' "$APPDB/post/new_values-stage1.txt") <(sed '/== table counts by schema/,$d' "$F") && sed -n '/== table counts by schema/,$p' "$F" && echo NEW-VALUES-UNCHANGED-SINCE-STAGE-1 || echo "STOP: the new values changed after stage 1"; fi
```

**Expected:** the table counts `app | 46` and `match_research | 5`, then
`NEW-VALUES-UNCHANGED-SINCE-STAGE-1`.

**12.4 Human-readable reports.** These are kept as evidence; the exact checks are in 12.5.

```bash
for n in post roles; do F="$APPDB/post/$n-g4-$G4TS.txt"; if [ -z "$G4TS" ] || [ -e "$F" ] || [ -L "$F" ]; then echo "REFUSED: no G4 timestamp, or ${F##*/} exists"; else pg_ro_on diski9_phase9 < "$APPDB/sql/$n.sql" > "$F" && echo "WROTE ${F##*/}"; fi; done
```

**12.5 Exact checks: schema state, row-level security, privileges, policies and ownership.**

- **How it works:** each line compares one canonical string with the value the migrations produce.
  The expected values come from the migration code and were reproduced on a disposable cluster.
- **Pass condition:** all ten lines must print `OK`, and `roles_ok` must pass.

```bash
F="$APPDB/post/g4-checks-$G4TS.txt"; if [ -z "$G4TS" ] || [ -e "$F" ] || [ -L "$F" ]; then echo "REFUSED: no G4 timestamp, or the checks report exists"; else { expect state "app_0014|1|app:46,match_research:5|00000|0|btree_gist,plpgsql" "$(pg_ro_on diski9_phase9 -Atc "SELECT (SELECT version_num FROM public.app_alembic_version)||'|'||(to_regclass('app.championship_freezes') IS NULL)::int||'|'||(SELECT string_agg(table_schema||':'||n, ',' ORDER BY table_schema) FROM (SELECT table_schema, count(*) AS n FROM information_schema.tables WHERE table_schema IN ('app','match_research') AND table_type = 'BASE TABLE' GROUP BY 1) x)||'|'||(SELECT count(*) FROM match_research.runs)||(SELECT count(*) FROM match_research.revisions)||(SELECT count(*) FROM match_research.usage_ledger)||(SELECT count(*) FROM match_research.judgement_threads)||(SELECT count(*) FROM match_research.judgement_rounds)||'|'||(SELECT count(*) FROM pg_constraint WHERE connamespace IN ('app'::regnamespace, 'match_research'::regnamespace) AND NOT convalidated)||'|'||(SELECT string_agg(extname, ',' ORDER BY extname) FROM pg_extension)")"; expect rls "judgement_rounds:10,judgement_threads:10,revisions:10,runs:10,usage_ledger:10" "$(pg_ro_on diski9_phase9 -Atc "SELECT string_agg(c.relname||':'||c.relrowsecurity::int||c.relforcerowsecurity::int, ',' ORDER BY c.relname) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'match_research' AND c.relkind = 'r'")"; expect grants "diski9_app:judgement_rounds:INSERT,SELECT;diski9_app:judgement_threads:INSERT,SELECT;diski9_app:revisions:INSERT,SELECT;diski9_app:runs:SELECT;diski9_research:revisions:INSERT,SELECT;diski9_research:runs:INSERT,SELECT;diski9_research:usage_ledger:INSERT,SELECT" "$(pg_ro_on diski9_phase9 -Atc "SELECT string_agg(grantee||':'||table_name||':'||privs, ';' ORDER BY grantee, table_name) FROM (SELECT grantee, table_name, string_agg(privilege_type, ',' ORDER BY privilege_type) AS privs FROM information_schema.role_table_grants WHERE grantee IN ('diski9_app','diski9_research') AND table_schema = 'match_research' GROUP BY 1, 2) x")"; expect colupdate "diski9_app:revisions:decided_at,decided_by,decision;diski9_app:runs:revealed_at;diski9_research:runs:completed_at,outcome_kind,record,record_hash,status" "$(pg_ro_on diski9_phase9 -Atc "SELECT string_agg(grantee||':'||table_name||':'||cols, ';' ORDER BY grantee, table_name) FROM (SELECT grantee, table_name, string_agg(column_name, ',' ORDER BY column_name) AS cols FROM information_schema.column_privileges WHERE grantee IN ('diski9_app','diski9_research') AND table_schema = 'match_research' AND privilege_type = 'UPDATE' GROUP BY 1, 2) x")"; expect policies "judgement_rounds:diski9_app_own_rounds:diski9_app;judgement_threads:diski9_app_own_threads:diski9_app;revisions:diski9_app_own_revisions:diski9_app;revisions:diski9_research_own_revisions:diski9_research;runs:diski9_app_own_runs:diski9_app;runs:diski9_research_own_runs:diski9_research;usage_ledger:diski9_app_own_ledger:diski9_app;usage_ledger:diski9_research_own_ledger:diski9_research" "$(pg_ro_on diski9_phase9 -Atc "SELECT string_agg(tablename||':'||policyname||':'||array_to_string(roles, ','), ';' ORDER BY tablename, policyname) FROM pg_policies WHERE schemaname = 'match_research'")"; expect apptables "diski9_app:46" "$(pg_ro_on diski9_phase9 -Atc "SELECT string_agg(grantee||':'||n, ',' ORDER BY grantee) FROM (SELECT grantee, count(DISTINCT table_name) AS n FROM information_schema.role_table_grants WHERE grantee IN ('diski9_app','diski9_research') AND table_schema = 'app' GROUP BY 1) x")"; expect schemas "diski9_app:app:10,diski9_app:match_research:10,diski9_research:app:00,diski9_research:match_research:10" "$(pg_ro_on diski9_phase9 -Atc "SELECT string_agg(r||':'||s||':'||has_schema_privilege(r, s, 'USAGE')::int||has_schema_privilege(r, s, 'CREATE')::int, ',' ORDER BY r, s) FROM unnest(ARRAY['diski9_app','diski9_research']) r, unnest(ARRAY['app','match_research']) s")"; expect secdef "purge_expired:diski9_app:0,purge_expired:diski9_research:0,run_expired:diski9_app:1,run_expired:diski9_research:1,run_last_activity:diski9_app:0,run_last_activity:diski9_research:0" "$(pg_ro_on diski9_phase9 -Atc "SELECT string_agg(p.proname||':'||r||':'||has_function_privilege(r, p.oid, 'EXECUTE')::int, ',' ORDER BY p.proname, r) FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace, unnest(ARRAY['diski9_app','diski9_research']) r WHERE n.nspname = 'match_research' AND p.prosecdef")"; expect owned "0" "$(pg_ro_on diski9_phase9 -Atc "SELECT (SELECT count(*) FROM pg_class c JOIN pg_roles o ON o.oid = c.relowner WHERE o.rolname IN ('diski9_app','diski9_research')) + (SELECT count(*) FROM pg_proc p JOIN pg_roles o ON o.oid = p.proowner WHERE o.rolname IN ('diski9_app','diski9_research')) + (SELECT count(*) FROM pg_namespace s JOIN pg_roles o ON o.oid = s.nspowner WHERE o.rolname IN ('diski9_app','diski9_research'))")"; expect owners "app:diski9,match_research:diski9,db:diski9" "$(pg_ro_on diski9_phase9 -Atc "SELECT (SELECT string_agg(nspname||':'||pg_get_userbyid(nspowner), ',' ORDER BY nspname) FROM pg_namespace WHERE nspname IN ('app','match_research'))||',db:'||(SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = current_database())")"; roles_ok; } > "$F" 2>&1; cat "$F"; [ "$(grep -c '^OK ' "$F")" = "10" ] && grep -q '^ROLES OK: ' "$F" && [ "$(grep -c '^STOP\|^REFUSED' "$F")" = "0" ] && echo G4-SCHEMA-AND-PRIVILEGES-AS-EXPECTED || echo "STOP: a G4 check failed (see the report)"; fi
```

| Check | Expected value | Meaning |
|---|---|---|
| `state` | `app_0014\|1\|app:46,match_research:5\|00000\|0\|btree_gist,plpgsql` | The revision; `championship_freezes` gone; 46 `app` tables and 5 research tables; all five research tables **empty** (runs, revisions, ledger, threads, rounds); no unvalidated constraints in `app` or `match_research`; the extensions. |
| `rls` | every research table `10` | Row-level security enabled but not forced. By design the schema owner (migrations and the restricted purge) is exempt. |
| `grants` | as shown | The runtime roles' table privileges in `match_research`. No DELETE, TRUNCATE or table-level UPDATE. |
| `colupdate` | as shown | The only UPDATE rights are column-level. The web role has `revisions` (decided_at, decided_by, decision) and `runs` (revealed_at). The research role has `runs` (completed_at, outcome_kind, record, record_hash, status). |
| `policies` | eight policies | The web role's own runs, revisions, ledger, threads and rounds; the research role's own runs, revisions and ledger. |
| `apptables` | `diski9_app:46` | The web role's grants cover all 46 `app` tables. The research role has none there. |
| `schemas` | as shown | USAGE without CREATE. The research role has no access to `app`. |
| `secdef` | as shown | Of the `SECURITY DEFINER` functions, neither runtime role can execute `purge_expired` or `run_last_activity`. Both can execute `run_expired`, as the migration defines; it is a boolean retention test used inside the guard triggers that run as those roles. Its cross-owner retention-status disclosure is deferred to CP9.10 (P9-CP910-RUNEXPIRED-REVIEW). |
| `owned` | `0` | No table, function or schema is owned by a runtime role. |
| `owners` | `app:diski9,match_research:diski9,db:diski9` | The schemas and the database are owned by the cluster owner that ran the migrations. |

**12.5b Policy behaviour.** This compares every research policy in full: its table, name and role,
its command scope, permissive or restrictive status, and its `USING` and `WITH CHECK` predicates. It
also compares the definition of `match_research.current_user_id()`, which those predicates call.

- **Comparison format:** whitespace is normalised; one line per policy, then one for the function.
- **Source of the expected text:** the `app_0013` and `app_0014` migration definitions. The text was
  reproduced on a disposable PostgreSQL 16 cluster migrated by the application.
- **Pass condition:** `diff` prints nothing. Any line it prints is a policy or a predicate that
  differs.

```bash
F="$APPDB/post/policies-g4-$G4TS.txt"; if [ -z "$G4TS" ] || [ -e "$F" ] || [ -L "$F" ]; then echo "REFUSED: no G4 timestamp, or the policy report exists"; else pg_ro_on diski9_phase9 -At -c "SELECT tablename||'|'||policyname||'|'||array_to_string(roles, ',')||'|'||cmd||'|'||permissive||'|'||coalesce(regexp_replace(qual, '[[:space:]]+', ' ', 'g'), '-')||'|'||coalesce(regexp_replace(with_check, '[[:space:]]+', ' ', 'g'), '-') FROM pg_policies WHERE schemaname = 'match_research' ORDER BY tablename, policyname" -c "SELECT 'function|'||p.oid::regprocedure::text||'|'||pg_get_function_result(p.oid)||'|'||p.provolatile::text||'|'||p.prosecdef::int||'|'||l.lanname||'|'||btrim(regexp_replace(p.prosrc, '[[:space:]]+', ' ', 'g')) FROM pg_proc p JOIN pg_language l ON l.oid = p.prolang WHERE p.oid = 'match_research.current_user_id()'::regprocedure" > "$F" && diff - "$F" <<'EOF' && echo G4-POLICY-DEFINITIONS-AS-EXPECTED || echo "STOP: a policy or its predicate differs from the migrations (see the diff)"
judgement_rounds|diski9_app_own_rounds|diski9_app|ALL|PERMISSIVE|(EXISTS ( SELECT 1 FROM match_research.judgement_threads x WHERE (x.id = judgement_rounds.thread_id)))|(EXISTS ( SELECT 1 FROM match_research.judgement_threads x WHERE (x.id = judgement_rounds.thread_id)))
judgement_threads|diski9_app_own_threads|diski9_app|ALL|PERMISSIVE|(user_id = match_research.current_user_id())|(user_id = match_research.current_user_id())
revisions|diski9_app_own_revisions|diski9_app|ALL|PERMISSIVE|(EXISTS ( SELECT 1 FROM match_research.runs x WHERE (x.id = revisions.run_id)))|(EXISTS ( SELECT 1 FROM match_research.runs x WHERE (x.id = revisions.run_id)))
revisions|diski9_research_own_revisions|diski9_research|ALL|PERMISSIVE|(EXISTS ( SELECT 1 FROM match_research.runs x WHERE (x.id = revisions.run_id)))|(EXISTS ( SELECT 1 FROM match_research.runs x WHERE (x.id = revisions.run_id)))
runs|diski9_app_own_runs|diski9_app|ALL|PERMISSIVE|(user_id = match_research.current_user_id())|(user_id = match_research.current_user_id())
runs|diski9_research_own_runs|diski9_research|ALL|PERMISSIVE|(user_id = match_research.current_user_id())|(user_id = match_research.current_user_id())
usage_ledger|diski9_app_own_ledger|diski9_app|ALL|PERMISSIVE|(user_id = match_research.current_user_id())|(user_id = match_research.current_user_id())
usage_ledger|diski9_research_own_ledger|diski9_research|ALL|PERMISSIVE|(user_id = match_research.current_user_id())|(user_id = match_research.current_user_id())
function|match_research.current_user_id()|uuid|s|0|sql|SELECT nullif(current_setting('match_research.user_id', true), '')::uuid
EOF
fi
```

**Expected:** no `diff` output, then `G4-POLICY-DEFINITIONS-AS-EXPECTED`. All eight policies are
`ALL` and `PERMISSIVE`. In each, the `USING` and `WITH CHECK` predicates are identical:

- **runs, ledger and threads:** `user_id = match_research.current_user_id()`;
- **revisions:** the parent run is visible to the role;
- **rounds:** the parent thread is visible.

**12.6 Identity, ownership and entitlements are preserved.** This uses the same `identity.sql` as
G1-R, so the comparison is like for like:

```bash
F="$APPDB/post/identity-g4-$G4TS.txt"; if [ -z "$G4TS" ] || [ -e "$F" ] || [ -L "$F" ]; then echo "REFUSED: no G4 timestamp, or the report exists"; else pg_ro_on diski9_phase9 < "$APPDB/sql/identity.sql" > "$F" && diff "$APPDB/pre/original_identity.txt" "$F" && echo IDENTITY-PRESERVED || echo "STOP: identity, roles or entitlements differ from G1-R"; fi
```

**Expected:** `IDENTITY-PRESERVED`. The report holds the three accounts, `Rebel_1124` as owner, the
three Lucy features, the three owner-sourced Lucy entitlements and three identity links.

### 13. Owner, authoritative ledger identity and zero starting usage (read-only)

**13.1 Owner enumeration**, through the helper. Each account is read with the application's
authoritative account function (`diski9.backend.auth.accounts.account`). Its entitlements count as
active only if, at the transaction time, they are:

- not revoked;
- already valid (`valid_from` not in the future);
- not expired.

```bash
F="$APPDB/post/owners-g4-$G4TS.txt"; if [ -z "$G4TS" ] || [ -e "$F" ] || [ -L "$F" ]; then echo "REFUSED: no G4 timestamp, or the report exists"; else g4py owners "$CLUSTER_SID" "$P9_OID_EXPECTED" > "$F" 2>&1; RC=$?; echo "EXIT $RC" >> "$F"; cat "$F"; [ "$RC" = "0" ] && grep -q '^G4 IDENTITY OK: diski9_phase9 ' "$F" && echo OWNERS-LISTED || echo "STOP: the owner listing failed"; fi
```

**Expected:** the identity line, then three lines, each
`user id | username | status | roles | active Lucy entitlements`:

- `Claude_1124 | active | - | -`;
- `Openai_1124 | active | - | -`;
- `Rebel_1124 | active | owner | lucy.presenter,lucy.research,lucy.voice`;

then `EXIT 0` and `OWNERS-LISTED`.

Then copy the owner's user id from the `Rebel_1124` line:

```bash
OWNER_ID="<the user id on the Rebel_1124 line>"
```

**13.2 The authoritative ledger, the research role path and zero starting usage.** The probe runs
in the helper, after its identity and read-only checks. It uses the application's account and
permission logic, and the runner's own functions, on a research repository bound to
`diski9_research`. It checks, in this order, and stops at the first failure:

- **the typed id is the eligible owner:**
  - it is a canonical user id for an existing account;
  - the username is exactly `Rebel_1124`;
  - the status is `active` and the account is not deleted;
  - it has the `owner` role;
  - `lucy.research` is effective now under the application's own `require_feature` check. Revoked,
    expired and future-dated entitlements do not count;
- **R6 role probe:** the transaction really runs as `diski9_research`, not as a superuser, with the
  owner's row-level-security setting and its ledger privileges;
- **R5 ledger identity:** read inside that transaction. It must equal
  `pg:<cluster id>/diski9_phase9`;
- **the owner's month-to-date usage** is zero, with no open investigation;
- **the cumulative C2 programme position** is zero: no ledger rows and no open reservation.

Onboarding (username, age confirmation and current terms) is shown for information only. The C2a
runner acts for the owner through its trusted-owner path, which does not use web capabilities.

```bash
F="$APPDB/post/ledger-probe-g4-$G4TS.txt"; if [ -z "$G4TS" ] || [ -e "$F" ] || [ -L "$F" ]; then echo "REFUSED: no G4 timestamp, or the report exists"; else g4py ledger "$CLUSTER_SID" "$P9_OID_EXPECTED" "$OWNER_ID" Rebel_1124 > "$F" 2>&1; RC=$?; echo "EXIT $RC" >> "$F"; cat "$F"; [ "$RC" = "0" ] && grep -qx "LEDGER-READY pg:$CLUSTER_SID/diski9_phase9" "$F" && echo PROBE-OK || echo "STOP: the probe failed or the ledger is not ready; do not record the ledger identity"; fi
```

**Expected:**

- `G4 IDENTITY OK: diski9_phase9 7709758415108948006 24192 | …`;
- `account: Rebel_1124 | status active | deleted False | onboarded … (information only)`;
- `owner role: True | lucy.research effective now: True | active Lucy entitlements:
  lucy.presenter,lucy.research,lucy.voice`;
- `research role: diski9_research | ok`;
- `ledger identity: pg:7709758415108948006/diski9_phase9`;
- `month to date committed: 0 | open investigations: 0`;
- `C2 programme since 2026-12-05T22:00:00+00:00 : cumulative 0.000000 | ledger rows 0 | open 0`;
- `READ-ONLY CONNECTIONS: …`, then `LEDGER-READY pg:7709758415108948006/diski9_phase9`;
- `EXIT 0` and `PROBE-OK`.

**Recording the identity.** Only after `PROBE-OK`, record the authoritative ledger identity. The
value is **taken from the probe report**, not retyped, and is written once. The record step requires
all of the following:

- the report is a regular file ending in `EXIT 0`;
- it contains exactly one `LEDGER-READY` line;
- that value equals both `pg:$CLUSTER_SID/diski9_phase9` and the gate's pinned
  `pg:7709758415108948006/diski9_phase9`;
- no record exists yet.

```bash
P="$APPDB/post/ledger-probe-g4-$G4TS.txt"; F="$APPDB/post/ledger-identity.txt"; ID="$(grep -x 'LEDGER-READY pg:[0-9]*/diski9_phase9' "$P" 2>/dev/null | cut -d' ' -f2)"; if [ -n "$G4TS" ] && [ -f "$P" ] && [ ! -L "$P" ] && [ "$(tail -1 "$P")" = "EXIT 0" ] && [ "$(grep -c '^LEDGER-READY' "$P")" = "1" ] && [ "$ID" = "pg:$CLUSTER_SID/diski9_phase9" ] && [ "$ID" = "pg:7709758415108948006/diski9_phase9" ] && [ ! -e "$F" ] && [ ! -L "$F" ]; then (umask 077 && set -o noclobber && echo "$ID" > "$F") && cat "$F"; else echo "REFUSED: the probe did not finish ready (EXIT 0 and one LEDGER-READY line with the verified identity), or the identity record exists"; fi
```

**Expected:** `pg:7709758415108948006/diski9_phase9`.

- **The authoritative ledger:** this is the only C2 research ledger for C2a and C2b.
- **Preflight confirmation:** the C2a preflight reads the identity independently, inside the
  research transaction, and shows it as `values_for_run → --expected-ledger-identity`. It must
  equal this line.
- **Enforcement:** the run refuses any other ledger.
- **Changing it:** restoring, resetting, replacing or switching this ledger during C2 requires
  separate owner approval **and** reconciliation of all previous C2 spending (P9-CP95C2A-LEDGER).
- **Residual risk:** a cluster identifier and database name cannot detect every possible restore or
  replacement under the same name, so this rule covers what the identity check cannot.
- **Starting position:** cumulative C2 spending is US$0.00 and the ledger is empty. No live
  investigation has ever run, so nothing earlier needs reconciling.

**13.3 The original is unchanged.** This writes a fresh, separately named report:

```bash
F="$APPDB/post/original_g4_$G4TS.tsv"; if [ -z "$G4TS" ] || [ -e "$F" ] || [ -L "$F" ]; then echo "REFUSED: no G4 timestamp, or the report exists"; else pg_ro_on diski9 -A -F $'\t' < "$APPDB/sql/counts_checksums.sql" > "$F" && diff "$APPDB/pre/original_counts_checksums.tsv" "$F" && [ "$(pg_ro_on diski9 -Atc "SELECT version_num FROM public.app_alembic_version")" = "app_0006" ] && echo ORIGINAL-UNCHANGED || echo "STOP: the original changed"; fi
```

**G4 passes** when all of these are printed:

- `APP-DB-CHECK-OK`;
- `APP-SCHEMA-UNCHANGED-BY-STAGE-2`;
- `NEW-VALUES-UNCHANGED-SINCE-STAGE-1`;
- `G4-SCHEMA-AND-PRIVILEGES-AS-EXPECTED`;
- `G4-POLICY-DEFINITIONS-AS-EXPECTED`;
- `IDENTITY-PRESERVED`;
- the expected owner listing and `OWNERS-LISTED`;
- `LEDGER-READY …` and `PROBE-OK`;
- the recorded ledger identity;
- `ORIGINAL-UNCHANGED`;
- `TARGETS-IDLE` again at the end: run the 8c idle block once more after 13.3.

Anything else: **stop and report**, with no repair and no write.

**G5 is then unnecessary.** `IDENTITY-PRESERVED` and the owner listing already show `Rebel_1124` as
owner with all three Lucy entitlements in the copy. G5 applies only if 12.6 or 13.1 shows otherwise,
and then needs separate approval.

---

## G5 — owner identity and Lucy entitlements in the copy (only if needed; separate approval)

**Not required:** G4 passed, and G5 was not executed (P9-CP95C2A-G4-EXEC-ACCEPT). Do not run it.

These run against `diski9_phase9`, using the loaded Phase 9 connection.

- **Supabase:** password verification uses the existing local Supabase Auth instance.
- **Scope:** any grant is recorded in the copy's audit log and does not affect `diski9`.
- **Not needed for C2a.**

```bash
appdb_guard && uv run diski9 account bootstrap-owner --email <your sign-in email> --confirm --reason "Phase 9 evaluation owner"
```

(Or `grant-feature --feature lucy.research --operator <your sign-in email>` if you are already an
owner in the copy.)

---

## Supabase Auth compatibility

- **What links the two:** the copy's `app.user_identities` links each account to the same local
  Supabase Auth identities as the original. The restore keeps them, and step 12 verifies them by
  count.
- **C2a:** uses no sign-in. The owner identity is the `user_id` you pass, which must exist in the
  copy.
- **If a web app is run against the copy (CP9.6):** the same Supabase users sign in and map to the
  same accounts.
  - Accounts created, suspended or changed through one database **do not** appear in the other.
  - Sessions in the copy's `app_sessions` are those that existed at backup time.
- **Recommendation:** treat Supabase as shared and the two application databases as divergent from
  the backup instant. Never point the main checkout at `diski9_phase9`.

## Implications for C2b and CP9.6

- **C2b:** uses `diski9_phase9` and the same ledger identity.
  - The cumulative US$8 / US$10 controls and the programme start apply unchanged.
  - The judgement tables and `diski9_app` grants are in the copy.
  - C2b tooling must bind to the same ledger identity (R5) and the research role (R6), as the C2a
    runner does.
- **CP9.6 (private workspace):** local development and testing use `diski9_phase9`, through the
  Phase 9 connection file, with the Phase 9 code.
  - **If `diski9_app` already existed** (step 3, 41 `app` tables with grants), the copy has the
    full `app`-schema grants, so least-privilege testing under `diski9_app` works.
  - **If it had to be created at G3**, a reviewed grant replay for the copy would be needed first.
  - The original `diski9` and the main checkout stay as they are, for the older code.
- **Phase 9 closure:** the copy is an evaluation database, not a migration path.
  - Production follows the normal migration chain.
  - At Phase 9 closure, the owner decides whether to retire the copy. Retiring it would end its
    ledger, so C2 spending must be reconciled and archived first.

---

## R. Recovery

- **R1. Restore into `diski9_phase9` failed, or a G3 step failed before any research activity.**
  The guarded drop removes **only the database this preparation created**. It refuses unless all
  of these hold:
  - the cluster is the recorded cluster;
  - `diski9_phase9`'s oid equals the oid in `phase9-created.txt`;
  - its research ledger is absent or empty;
  - you have typed the explicit approval for that creation record.

  First, type the approval yourself, replacing `<TS>` with the timestamp shown in
  `phase9-created.txt`:

  ```bash
  RECOVERY_APPROVAL="drop diski9_phase9 <TS>"
  ```

  ```bash
  read -r M_SID M_OID M_TS < "$APPDB/phase9-created.txt" && [ "$RECOVERY_APPROVAL" = "drop diski9_phase9 $M_TS" ] && [ "$M_SID" = "$CLUSTER_SID" ] && [ "$(pg_ro_on postgres -Atc "SELECT system_identifier FROM pg_control_system()")" = "$M_SID" ] && [ "$(pg_ro_on postgres -Atc "SELECT oid FROM pg_database WHERE datname = 'diski9_phase9'")" = "$M_OID" ] && [ "$(pg_ro_on diski9_phase9 -Atc "SELECT CASE WHEN to_regclass('match_research.usage_ledger') IS NULL THEN '0' ELSE (xpath('/row/n/text()', query_to_xml('SELECT count(*) AS n FROM match_research.usage_ledger', false, true, '')))[1]::text END")" = "0" ] && docker exec diski9-postgres-1 dropdb -U diski9 diski9_phase9 && R="$(date -u +%Y%m%dT%H%M%SZ)" && mv "$APPDB/phase9-created.txt" "$APPDB/phase9-created.txt.retired-$R" && { [ ! -e "$APPDB/phase9-restored.txt" ] || mv "$APPDB/phase9-restored.txt" "$APPDB/phase9-restored.txt.retired-$R"; } && unset RECOVERY_APPROVAL && echo "DROPPED the diski9_phase9 created at $M_TS (oid $M_OID; empty ledger)" || echo "REFUSED: approval, cluster, database identity or empty-ledger check failed; nothing was dropped"
  ```

  - **After the drop:** the creation record is renamed aside, never deleted, and step 6 can be
    repeated (with approval). The original is untouched.
  - **When the drop refuses:** a database that is not the one recorded, including any same-named
    database created some other way, is never dropped by this procedure. Report it instead.

- **R2. A migration revision failed.** That revision was rolled back.
  - Do not retry, and do not downgrade. Report the logs.
  - Before G3 started: either stay at the last completed revision, or use R1 and repeat from step 6
    (with approval). **Once G3 has started, R4 applies instead.**
- **R4. G3 stopped or failed part-way (stop and review; outside G3's authorisation).** After
  `diski9_research` exists, a plain repeat of G3 is refused by design: the role already exists, the
  G3 timestamp and evidence files exist, a recreated evaluation database would have a different
  oid, and the Phase 9 connection file already exists. These refusals are intended. The procedure is:
  - **Stop.** No automatic retry, downgrade, database drop, role drop or role modification.
  - **Preserve everything:** logs, the G3 timestamp, role snapshots and diffs, reports, and the G2
    creation and restore records. Nothing is deleted, renamed or overwritten.
  - **Report** the failing step, its output and the current state (read-only: migration revision,
    `roles_ok`, `appdb_identity`, original unchanged).
  - **Recovery needs a separate, owner-approved, revised execution plan,** reviewed before any
    action. It must:
    - never weaken the identity or ledger safeguards to accommodate recovery;
    - present any new database identity (for example a recreated `diski9_phase9` with a new oid) for
      explicit review and approval before it is used;
    - never reuse an existing role merely because its name matches: its attributes, memberships
      and privileges are reviewed first;
    - write any new evidence under new, timestamped names, never over existing files;
    - never change the original `diski9`.
- **R3. Anything after research activity has started.** No automatic action. The ledger cannot be
  reset or replaced without owner approval and reconciliation (P9-CP95C2A-LEDGER).
- **The original:** never part of recovery. It is verified unchanged at every gate. Its backup also
  restores it if it is ever damaged, which is a separate owner decision.

## Limitations

- **Two diverging databases.** Account, round and settlement changes made in one do not reach the
  other. Supabase Auth is shared.
- **Identity limits.** The cluster identifier and database name cannot detect every same-name
  replacement; the owner rule above covers this.
- **What the checksums compare:** the application tables' row counts and the content of their
  pre-existing columns (minus the exclusion list), not every PostgreSQL object: sequences, indexes,
  functions, triggers, policies, grants and database settings are not compared by them. Grants and
  roles are verified in G4. New columns and generated rows are checked
  explicitly.
- **Phase 8 tolerance does not apply.** The finding that the Phase 8 code tolerates `app_0014` does
  not apply to your older main checkout, which is why this isolated approach is used.
