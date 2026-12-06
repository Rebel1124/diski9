# Phase 9 C2a preparation, runbook 1: local application database backup and migration (app_0006 to app_0014)

**Status:** revised after owner review.

- **Approved in principle:** the approach, and decisions D1–D3 (conditionally, see below).
- **Not yet authorised:** execution. Each gate needs the owner's explicit approval before its
  commands are run.
- **Never in one sitting:** gates are run one at a time, with a review between them.

**Scope:** the owner's normal local development database `diski9` (PostgreSQL in the Docker
container `diski9-postgres-1`, `127.0.0.1:5432`). Never `diski9_test`, `diski9_6c5_acceptance`, the
Supabase instance on port 54322, or any shared, staging, hosted or production database.

**Why:**

- The C2a runner needs the research usage ledger (`match_research.usage_ledger`, `app_0013`).
- C2b needs the judgement tables (`app_0014`).
- CI212 tested the chain on fresh databases, not on this database with its records. The backup,
  restore drill and before-and-after verification are therefore required.

## Owner decisions (recorded; P9-CP95C2A-DBPREP-DECISIONS)

### D1 — direct two-stage migration, conditionally approved

The migration goes ahead only if all three are true:

- the main checkout is compatible (step 3);
- every migration precondition passes (step 5);
- the verified backup and restore drill succeed (G2).

**If the main checkout is incompatible:** stop. The recommendation is then an isolated PostgreSQL
evaluation database (a restored copy, for example `diski9_phase9`), migrated instead of `diski9`.

**Whichever database is used, there is exactly one authoritative C2 research ledger:**

- Its identity is recorded at the first C2a preflight, by cluster system identifier and database
  name (step 13).
- Every later C2a and C2b preflight must report the same identity.
- Pointing the runner at another database would start from an empty ledger and so could reset the
  cumulative US$8 / US$10 programme position. This is why the identity is pinned.
- A small runner safeguard that refuses on a different ledger identity is proposed separately
  (refinement R5, not implemented). Until then the check is procedural.

### D2 — create `diski9_research` and `diski9_app` if absent, at gate G3, before the migration

**Why it must happen before the migration:** the migrations grant privileges and create
row-level-security policies only for roles that exist when they run.

**Required outcome:** the live evaluation must exercise the least-privilege research role. The
preflight must report `research_database_role: diski9_research`; a fallback to the connecting
superuser is treated as a failure (step 13).

Step 12 verifies each role's attributes, memberships, privileges and policies against the exact
expected sets. No other grants are introduced.

**Missing earlier `app`-schema grants:** applies only if `diski9_app` is absent today and created at
G3.

- **What is missing:** that role would hold no grants on the 41 `app` tables. The grants from
  `app_0001`–`0006` ran when the role did not exist.
- **C2a:** unaffected. It uses `diski9_research`, and only the `match_research` schema.
- **C2b:** unaffected for the judgement tables.
  - `app_0013` and `app_0014` grant `diski9_app` exactly what the judgement and revision paths
    need, because the role will exist when they run.
  - Local development otherwise connects as the database owner.
  - `diski9_app` is only used where code explicitly switches to it (`SET LOCAL ROLE`).
- **CP9.6:** affected only if the workspace is tested under `diski9_app` against `app` tables.
  - That would need a reviewed grant script reproducing the `app_0001`–`0006` grants exactly, with
    nothing broader.
  - It is recorded as a conditional CP9.6 prerequisite and is not done now.
- **Likelihood:** step 5 is expected to show `diski9_app` already present with grants on all 41
  `app` tables. The Docker init script has created it since Phase 6. In that case nothing is
  missing.

### D3 — restore drill: approved in principle

It runs before the migration, at gate G2, with the safeguards in step 8.

### Gates

| Gate | Steps | Changes anything? |
|---|---|---|
| **G1 (first execution gate)** | 0 to 6: worktree update, repository and Python environment, main-checkout compatibility, database target, read-only pre-migration checks, roles and prerequisites | **No** |
| G2 | 7 to 8: backup, and the restore drill into a uniquely named scratch database | Backup files; the scratch database is created and then dropped |
| G3 | 9 to 11: roles if absent (D2), then the two-stage migration | Yes: `diski9`, plus roles |
| G4 | 12 to 13: post-migration verification and readiness | No |
| G5 | 14: owner or entitlement changes, only if step 12 shows a need | Yes (audited); separate approval |

Recovery (section R) is used only if G3 fails.

## Conventions

- Work in **one terminal**, from `~/Desktop/diski9-p9`. Run one block at a time and compare the
  output with **Expected**. Stop on anything unexpected.
- **No comments inside command blocks.** macOS zsh treats a pasted `#` as a command unless
  `interactive_comments` is set.
- **Failure handling:**
  - Step 0 turns on `pipefail`, so a pipeline (`command | tee … | tail`) fails when the command
    fails, not only when the last part fails.
  - Blocks that change something end with `&& echo STEP-OK || echo STEP-FAILED`. Continue only
    after `STEP-OK`.
- **Read-only access:** queries run through `docker exec` as the container's database user, with
  `default_transaction_read_only=on`, so PostgreSQL itself refuses writes. No password is used or
  printed.

---

## G1 — first execution gate (read-only)

### 0. Terminal, worktree and Python environment

```bash
set -o pipefail && set -o | grep -i pipefail
```

**Expected:** `pipefail on` (in zsh and bash alike).

```bash
cd ~/Desktop/diski9-p9 && git status --short
```

**Expected:** empty. If anything is listed, stop and report. Do not discard anything.

```bash
git fetch origin feature/phase-9-lucy && git merge --ff-only origin/feature/phase-9-lucy && git log --oneline -3 && git status --short
```

**Expected:** `831afc7 CP9.5-C2a runner refinements: formal owner acceptance record [skip ci]` at
the top, and an empty status.

- The runbook commits (`cb9e8e4` and later) are not pushed yet. You work from the downloaded copies
  of the runbooks.
- The code these steps run is all at `831afc7`.

```bash
uv sync --extra server --extra lucy --frozen && uv run python -c "import sys, sqlalchemy, psycopg, openai; print(sys.version.split()[0], sqlalchemy.__version__, psycopg.__version__, openai.__version__)"
```

**Expected:**

- `uv sync` reports nothing to change, or reinstalls from the lock file only. `--frozen` never
  updates the lock.
- Then `3.12.16` and three version numbers.

```bash
unset DISKI9_DATABASE_URL OPENAI_API_KEY DISKI9_API_FOOTBALL_KEY OPENAI_BASE_URL OPENAI_ORG_ID OPENAI_PROJECT_ID
```

```bash
export APPDB="$HOME/Diski9-Phase9-eval/appdb" && mkdir -p "$APPDB/sql" "$APPDB/pre" "$APPDB/post" "$APPDB/backups" && chmod -R go-rwx "$HOME/Diski9-Phase9-eval" && ls -ld "$HOME/Diski9-Phase9-eval" "$APPDB"
```

**Expected:** both directories are `drwx------`, outside both Git worktrees.

Load **only** the application database URL from the main checkout's `.env`:

```bash
export DISKI9_APP_DATABASE_URL="$(grep -E '^DISKI9_APP_DATABASE_URL=' "$HOME/Desktop/diski9/.env" | tail -n 1 | cut -d= -f2- | sed -E "s/^[\"']//; s/[\"']\$//")" && export DISKI9_APP_ENVIRONMENT=development
```

```bash
uv run python -c "import os; from sqlalchemy.engine import make_url; u=make_url(os.environ['DISKI9_APP_DATABASE_URL']); print(u.drivername, u.username, u.host, u.port, u.database)"
```

**Expected:** `postgresql+psycopg diski9 127.0.0.1 5432 diski9`. No password is printed. Anything
else: **stop**.

Read-only helpers for this terminal:

```bash
pg_ro() { docker exec -i -e PGOPTIONS='-c default_transaction_read_only=on' diski9-postgres-1 psql -U diski9 -d diski9 -X -v ON_ERROR_STOP=1 -P pager=off "$@"; }
```

```bash
pg_ro_on() { local db="$1"; shift; docker exec -i -e PGOPTIONS='-c default_transaction_read_only=on' diski9-postgres-1 psql -U diski9 -d "$db" -X -v ON_ERROR_STOP=1 -P pager=off "$@"; }
```

### 1. Database target identification

```bash
docker ps --filter name=diski9-postgres-1 --format '{{.Names}} | {{.Status}} | {{.Ports}}' && docker exec diski9-postgres-1 printenv POSTGRES_USER POSTGRES_DB
```

**Expected:** `diski9-postgres-1 | Up … (healthy) | 127.0.0.1:5432->5432/tcp`, then `diski9` and
`diski9`. Only these two variables are printed, never the password.

Confirm that the URL and the container are the **same cluster**:

```bash
pg_ro -Atc "SELECT system_identifier, current_database(), current_setting('server_version') FROM pg_control_system()"
```

```bash
uv run python -c "import os; from sqlalchemy import create_engine, text; e=create_engine(os.environ['DISKI9_APP_DATABASE_URL']); c=e.connect(); print(c.execute(text('SELECT system_identifier, current_database(), inet_server_port() FROM pg_control_system()')).one()); c.close()"
```

**Expected:** the same `system_identifier` in both, database `diski9`, and port 5432. If they
differ: **stop**.

```bash
uv run diski9 app-db current
```

**Expected:** `current app_0006; head app_0014`.

### 2. Databases on this server

```bash
pg_ro -c "SELECT datname FROM pg_database ORDER BY 1"
```

**Expected:** `diski9`, `diski9_6c5_acceptance`, `diski9_test`, `postgres`, `template0`,
`template1`. No `diski9_restorecheck_*`, `diski9_phase9` or `diski9_failed_*`.

### 3. Main checkout compatibility (decides D1)

```bash
git -C "$HOME/Desktop/diski9" log --oneline -1 && git -C "$HOME/Desktop/diski9" status --short | head -5 && ls "$HOME/Desktop/diski9/migrations_app/versions" | grep -E '^app_00[0-9]{2}_' | sort | tail -1
```

| Newest migration file in the main checkout | Meaning |
|---|---|
| `app_0012_portfolio_sharing.py` | Phase 8 code. **Compatible** with direct migration: `app_0013` and `app_0014` add only the `match_research` schema, which that code never reads. |
| Anything below `app_0012` | **Incompatible.** Stop. Recommend the isolated PostgreSQL evaluation database (D1). |
| Anything above `app_0012` | Unexpected. Report before going further. |

### 4. Processes that must be stopped before G2 and G3

```bash
pg_ro -c "SELECT pid, usename, application_name, client_addr, state, backend_start FROM pg_stat_activity WHERE datname = 'diski9' AND pid <> pg_backend_pid()"
```

```bash
ps aux | grep -E 'diski9 (serve|scheduler|jobs|ops)|gunicorn|waitress|flask' | grep -v grep
```

**Expected:** no rows, and no processes.

- **If anything is listed:** stop it normally (Ctrl-C in its terminal) before G2.
- **Why:** `app_0008` locks the schedule tables, with a 10-second lock timeout. A running app could
  also write after the backup.

### 5. Read-only pre-migration snapshot, roles and prerequisites

Write the SQL files. This writes files only; nothing is run against the database.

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
\echo '== runtime roles: attributes (expected: canlogin, super, createrole, createdb, bypassrls, replication all f)'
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

Run the snapshot, saving every output:

```bash
pg_ro -A -F $'\t' < "$APPDB/sql/counts_checksums.sql" > "$APPDB/pre/counts_checksums.tsv" && wc -l < "$APPDB/pre/counts_checksums.tsv" && tail -1 "$APPDB/pre/counts_checksums.tsv"
```

**Expected:** `43`, then `(41 rows)`: a header, 41 tables and the footer.

```bash
pg_ro < "$APPDB/sql/preconditions.sql" | tee "$APPDB/pre/preconditions.txt"
```

```bash
pg_ro < "$APPDB/sql/roles.sql" | tee "$APPDB/pre/roles.txt"
```

```bash
pg_ro < "$APPDB/sql/identity.sql" | tee "$APPDB/pre/identity.txt"
```

`new_values.sql` and `post.sql` are only for after the migration. Do not run them now.

**Expected in `preconditions.txt`:**

- version `app_0006`, and schemas `app` and `public` only;
- `app_0007` counts all 0, and the three `app_0008` audit counts 0;
- exactly one open `weekend` row, which is v2 with `broad60-432-v1`, `settle/v1` and
  `points-150-75-v2`;
- no unvalidated constraints;
- note `non_deleted_users`, which step 10 uses.

**Reading `roles.txt`:**

| Observation | Meaning |
|---|---|
| `diski9_app` present, all attributes `f`, `app_tables_with_grants` 41 | Expected. No earlier grants are missing. |
| `diski9_research` absent | Expected. Created at G3 (D2). |
| A runtime role with any attribute `t`, or any membership | **Stop.** It is not the expected least-privilege role. |
| `diski9_app` absent | Created at G3. The D2 limitation above applies. |
| `match_research` privileges or policies listed | Impossible at `app_0006`. **Stop.** |

**`identity.txt`:** your account is listed. Note your `user_id`, and whether it has the `owner`
role and `lucy.research`. C2a does not need either; CP9.6 will (step 14).

```bash
cut -f1,2 "$APPDB/pre/counts_checksums.tsv"
```

### 6. End of G1: send and stop

Send Claude:

- the outputs of steps 0–4;
- `pre/preconditions.txt`, `pre/roles.txt` and `pre/identity.txt`;
- the table and row-count listing above.

They contain no password, email address or key.

**Stop. G2 needs separate approval.**

---

## G2 — backup and restore drill (separate approval)

Step 4 must show no connections and no processes first.

### 7. Backup

```bash
export TS="$(date -u +%Y%m%dT%H%M%SZ)" && echo "$TS"
```

```bash
docker exec diski9-postgres-1 pg_dump -U diski9 -d diski9 -Fc > "$APPDB/backups/diski9-app_0006-$TS.dump" && chmod 400 "$APPDB/backups/diski9-app_0006-$TS.dump" && echo STEP-OK || echo STEP-FAILED
```

```bash
docker exec diski9-postgres-1 pg_dumpall -U diski9 --globals-only --no-role-passwords > "$APPDB/backups/globals-$TS.sql" && chmod 400 "$APPDB/backups/globals-$TS.sql" && echo STEP-OK || echo STEP-FAILED
```

```bash
cd "$APPDB/backups" && shasum -a 256 "diski9-app_0006-$TS.dump" "globals-$TS.sql" | tee "SHA256SUMS-$TS" && head -c 5 "diski9-app_0006-$TS.dump" && echo && cd ~/Desktop/diski9-p9
```

**Expected:** two checksums, then `PGDMP`.

```bash
docker exec -i diski9-postgres-1 pg_restore --list < "$APPDB/backups/diski9-app_0006-$TS.dump" > "$APPDB/backups/toc-$TS.txt" && grep -c 'TABLE DATA app ' "$APPDB/backups/toc-$TS.txt"
```

**Expected:** `41`.

**What the backup covers:**

- **Included:** the whole `diski9` database, namely the `app` and `public` schemas, data, the
  migration version table, functions, triggers, constraints, policies, ownership and grants.
- **Not included:**
  - cluster-wide roles, recorded in `globals-*.sql` without passwords;
  - the other databases;
  - Supabase Auth's users, sessions and identities, in the separate instance on port 54322 and
    untouched here;
  - the Docker volume itself.
- **Supabase link:** `app.user_identities` links each account to its Supabase identity by id. The
  link stays valid because neither side is changed independently.

### 8. Restore drill (D3)

The scratch database gets a unique, timestamped name.

- It is created only if no database of that name exists.
- It is dropped only if this drill created it.
- The backup's checksum is verified first.

```bash
export SCRATCH="diski9_restorecheck_$(date -u +%Y%m%d%H%M%S)" && unset SCRATCH_CREATED && echo "$SCRATCH"
```

```bash
(cd "$APPDB/backups" && shasum -a 256 -c "SHA256SUMS-$TS") && echo CHECKSUM-OK || echo CHECKSUM-FAILED
```

**Expected:** both files report `OK`, then `CHECKSUM-OK`. Otherwise **stop**.

```bash
[ "$(pg_ro -Atc "SELECT count(*) FROM pg_database WHERE datname = '$SCRATCH'")" = "0" ] && docker exec diski9-postgres-1 createdb -U diski9 "$SCRATCH" && export SCRATCH_CREATED="$SCRATCH" && echo "CREATED $SCRATCH" || echo "REFUSED: $SCRATCH exists or could not be created"
```

```bash
[ "$SCRATCH_CREATED" = "$SCRATCH" ] && docker exec -i diski9-postgres-1 pg_restore -U diski9 -d "$SCRATCH" --exit-on-error < "$APPDB/backups/diski9-app_0006-$TS.dump" && echo RESTORE-OK || echo RESTORE-FAILED
```

```bash
pg_ro_on "$SCRATCH" -A -F $'\t' < "$APPDB/sql/counts_checksums.sql" > "$APPDB/pre/restorecheck_counts_checksums.tsv" && diff "$APPDB/pre/counts_checksums.tsv" "$APPDB/pre/restorecheck_counts_checksums.tsv" && echo IDENTICAL
```

**Expected:** `RESTORE-OK`, then `IDENTICAL`.

Drop only this drill's scratch database:

```bash
case "$SCRATCH" in diski9_restorecheck_[0-9]*) [ ${#SCRATCH} -eq 34 ] && [ "$SCRATCH_CREATED" = "$SCRATCH" ] && docker exec diski9-postgres-1 dropdb -U diski9 "$SCRATCH" && unset SCRATCH_CREATED && echo "DROPPED $SCRATCH";; *) echo "REFUSED: $SCRATCH is not this drill's scratch database";; esac
```

```bash
pg_ro -Atc "SELECT count(*) FROM pg_database WHERE datname LIKE 'diski9_restorecheck_%'"
```

**Expected:** `DROPPED diski9_restorecheck_<timestamp>`, then `0`.

**Stop. G3 needs separate approval.**

---

## G3 — roles and migration (separate approval)

### 9. Roles (D2), only if step 5 showed one missing

These statements are identical to the repository's `docker/postgres/init/01-roles-and-test-database.sql`.
They create `NOLOGIN` roles with default (non-privileged) attributes, only if absent. Nothing is
granted here.

```bash
docker exec -i diski9-postgres-1 psql -U diski9 -d diski9 -X -v ON_ERROR_STOP=1 <<'SQL' && echo STEP-OK || echo STEP-FAILED
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'diski9_app') THEN
    CREATE ROLE diski9_app NOLOGIN;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'diski9_research') THEN
    CREATE ROLE diski9_research NOLOGIN;
  END IF;
END $$;
SQL
```

```bash
pg_ro < "$APPDB/sql/roles.sql" | tee "$APPDB/pre/roles-after-creation.txt"
```

**Expected:** both roles are present, with every attribute `f` except `rolinherit`, and no
memberships. There are still no `match_research` privileges; those come with the migration.

### 10. Migration, stage 1: app_0006 to app_0012

```bash
uv run diski9 app-db current
```

**Expected:** `current app_0006; head app_0014`.

```bash
uv run diski9 app-db upgrade --revision app_0012 2>&1 | tee "$APPDB/post/upgrade-stage1-$TS.log" | tail -1 && echo STEP-OK || echo STEP-FAILED
```

**Expected:** `competition schema at app_0012 (…)`, then `STEP-OK`.

**If `STEP-FAILED`:** stop and go to R. The failed revision has been rolled back.

**Expected changes after stage 1** (the same table appears in the summary record):

| Change | Detail |
|---|---|
| Tables in `app` | 41 → **46**. Six added (`championships`, `championship_rounds`, `championship_versions`, `championship_standings`, `submission_views`, `celebration_acks`); one dropped (`championship_freezes`, which was empty). |
| New rows | `celebration_acks`: non-deleted users × 3 streams, all `baseline_pending`. `round_schedules`: one row (weekend v3, `a3-432-v1`). |
| Changed rows | `round_schedules` weekend v2: `active_to` set to the migration instant. |
| New columns | `profiles.portfolio_sharing` = false and `portfolio_sharing_changed_at` = NULL for every row; `round_snapshots.edition` = 1 for every row; `snapshot_offers.oldest_observation_at` = NULL; on the empty `score_sets` and `round_scores`, nothing. |
| Everything else | Identical row counts and content checksums (pre-existing columns). |

```bash
pg_ro -A -F $'\t' < "$APPDB/sql/counts_checksums.sql" > "$APPDB/post/stage1_counts_checksums.tsv" && diff "$APPDB/pre/counts_checksums.tsv" "$APPDB/post/stage1_counts_checksums.tsv"
```

**Expected:** `diff` lists only:

- `championship_freezes` removed;
- the six new tables, with `celebration_acks` holding the baseline rows and the others 0;
- `round_schedules`, with one more row and a new checksum;
- the footer, `(41 rows)` → `(46 rows)`.

```bash
pg_ro < "$APPDB/sql/new_values.sql" | tee "$APPDB/post/new_values-stage1.txt"
```

**Expected:**

- `sharing_on 0`, `changed_at_set 0`;
- `not_edition_1 0`, offers `set 0`;
- results tables `0, 0`;
- `celebration_acks`: rows = expected_rows (non-deleted users × 3) = pending, and `non_default 0`;
- `app_0009`: `t | t | a3-432-v1 | t`;
- table counts: `app 46`.

Any other value: **stop** (R).

### 11. Migration, stage 2: app_0012 to app_0014

```bash
uv run diski9 app-db upgrade --revision app_0014 2>&1 | tee "$APPDB/post/upgrade-stage2-$TS.log" | tail -1 && echo STEP-OK || echo STEP-FAILED
```

**Expected:** `competition schema at app_0014 (…)`, then `STEP-OK`.

`app_0013` and `app_0014` create the `match_research` schema (5 tables), with guard triggers,
row-level security and grants for the two runtime roles. No `app` table changes.

---

## G4 — post-migration verification (read-only)

### 12. Verification

```bash
uv run diski9 app-db current && uv run diski9 app-db check
```

**Expected:** `current app_0014; head app_0014`, then JSON with `"up_to_date": true`.

```bash
pg_ro -A -F $'\t' < "$APPDB/sql/counts_checksums.sql" > "$APPDB/post/final_counts_checksums.tsv" && diff "$APPDB/post/stage1_counts_checksums.tsv" "$APPDB/post/final_counts_checksums.tsv" && echo APP-SCHEMA-UNCHANGED-BY-STAGE-2
```

```bash
pg_ro < "$APPDB/sql/new_values.sql" | tee "$APPDB/post/new_values-final.txt" | tail -6
```

**Expected:** table counts `app 46` and `match_research 5`.

```bash
pg_ro < "$APPDB/sql/post.sql" | tee "$APPDB/post/post.txt"
```

**Expected:**

- `app_0014`, and `championship_freezes` null;
- all research counts 0;
- `relrowsecurity` `t` for all five tables;
- no unvalidated constraints.

```bash
pg_ro < "$APPDB/sql/roles.sql" | tee "$APPDB/post/roles.txt"
```

**Expected:** exactly the following. The dry run on a disposable PostgreSQL cluster produced
exactly this.

| Item | Expected value |
|---|---|
| Attributes, both roles | `canlogin`, `super`, `createrole`, `createdb`, `bypassrls`, `replication` all `f` |
| Memberships | none |
| `diski9_app` table privileges | `judgement_rounds` INSERT,SELECT · `judgement_threads` INSERT,SELECT · `revisions` INSERT,SELECT · `runs` SELECT |
| `diski9_research` table privileges | `revisions` INSERT,SELECT · `runs` INSERT,SELECT · `usage_ledger` INSERT,SELECT |
| Column-level UPDATE | `diski9_app`: `revisions` (decided_at, decided_by, decision); `runs` (revealed_at). `diski9_research`: `runs` (completed_at, outcome_kind, record, record_hash, status). |
| DELETE, TRUNCATE, `usage_ledger` UPDATE | none, for either role |
| `app` tables with grants | `diski9_app` 46 (or 5, if it was created at G3); `diski9_research` none |
| Policies | `diski9_app_own_runs`, `_own_revisions`, `_own_ledger`, `_own_threads`, `_own_rounds`; `diski9_research_own_runs`, `_own_revisions`, `_own_ledger` |

Any additional privilege or policy: **stop and report.** No broad grants are introduced.

```bash
pg_ro < "$APPDB/sql/identity.sql" > "$APPDB/post/identity.txt" && diff "$APPDB/pre/identity.txt" "$APPDB/post/identity.txt" && echo IDENTITY-UNCHANGED
```

```bash
uv run python -m diski9.research_eval.c2a owners && uv run diski9 account list-privileged
```

**Expected:** `IDENTITY-UNCHANGED`, your `user_id` and username, and the privileged-role list.
These are read-only.

### 13. Readiness, and the authoritative ledger identity

```bash
pg_ro -Atc "SELECT system_identifier || ' / ' || current_database() FROM pg_control_system()" | tee "$APPDB/post/ledger-identity.txt"
```

This is **the** C2 ledger identity (D1). Record it in the decision register at the first C2a
preflight. Every C2a and C2b preflight must show a database that resolves to the same identity.

**C2a:** the C2a preflight must report all of these:

- `ledger: migrated to at least app_0013`;
- the ledger read;
- `research_database_role: diski9_research` (D2). If it reports `connecting user (local owner)`,
  **stop**: the role or its privileges are missing.
- a cumulative C2 programme position of US$0.00.

**C2b:** the judgement tables, triggers and `diski9_app` grants are in place. C2b execution remains
separately gated. Its tooling must apply the same cumulative US$8 / US$10 controls and the same
ledger identity.

---

## G5 — owner identity and Lucy entitlements (only if needed; separate approval)

Step 12 decides whether this is needed.

- **If no owner exists yet:**

  ```bash
  uv run diski9 account bootstrap-owner --email <your sign-in email> --confirm --reason "Phase 9 local owner"
  ```

  - It asks for your password, which the local Supabase Auth instance verifies; that instance must
    be running.
  - It grants the owner role plus `lucy.research`, `lucy.voice` and `lucy.presenter`.
  - It is audited.
- **If you are already an owner but lack `lucy.research`:**

  ```bash
  uv run diski9 account grant-feature --email <your sign-in email> --feature lucy.research --operator <your sign-in email> --reason "Phase 9 local research"
  ```

Neither is needed for the C2a runner.

---

## R. Recovery (only if G3 fails or a verification shows unexpected differences)

1. **Do not retry, and do not run `downgrade`.**
2. Capture the state with `uv run diski9 app-db current`, and send the logs in `$APPDB/post/`.
3. **A failed revision is rolled back.** The database stays at the last completed revision, which
   is consistent.
4. **Owner decision:** stay at that revision while investigating, or perform a full restore
   (step 5).
5. **Full restore** (owner approval required; step 4 must show no connections):

   ```bash
   (cd "$APPDB/backups" && shasum -a 256 -c "SHA256SUMS-$TS") && echo CHECKSUM-OK || echo CHECKSUM-FAILED
   ```

   ```bash
   [ "$(pg_ro -Atc "SELECT count(*) FROM pg_database WHERE datname = 'diski9_failed_$TS'")" = "0" ] && docker exec diski9-postgres-1 psql -U diski9 -d postgres -X -v ON_ERROR_STOP=1 -c "ALTER DATABASE diski9 RENAME TO \"diski9_failed_$TS\"" && echo STEP-OK || echo STEP-FAILED
   ```

   ```bash
   [ "$(docker exec diski9-postgres-1 psql -U diski9 -d postgres -XAtc "SELECT count(*) FROM pg_database WHERE datname = 'diski9'")" = "0" ] && docker exec diski9-postgres-1 createdb -U diski9 diski9 && docker exec -i diski9-postgres-1 pg_restore -U diski9 -d diski9 --exit-on-error < "$APPDB/backups/diski9-app_0006-$TS.dump" && echo RESTORE-OK || echo RESTORE-FAILED
   ```

   ```bash
   pg_ro -A -F $'\t' < "$APPDB/sql/counts_checksums.sql" > "$APPDB/post/recovered_counts_checksums.tsv" && diff "$APPDB/pre/counts_checksums.tsv" "$APPDB/post/recovered_counts_checksums.tsv" && echo RECOVERED-IDENTICAL && uv run diski9 app-db current
   ```

   **Expected:** `RECOVERED-IDENTICAL`, and `current app_0006`.
   - Roles created at G3 remain. They are harmless `NOLOGIN` roles.
   - Drop `diski9_failed_<TS>` later, only with owner approval.
6. **If the restore itself fails:** stop. The renamed database and the backup are both intact.

## Limitations

- **What the checksums compare:** pre-existing columns, by row text. New columns and generated
  rows are verified explicitly instead (`new_values.sql`). Indexes, sequences and statistics are
  not compared.
- **What `pg_dump` covers:** this database only. Roles are recorded without passwords, and
  Supabase Auth is separate.
- **Main checkout:** after migration, run `app-db` commands from the Phase 9 worktree. The main
  checkout's code does not know `app_0013` or `app_0014`.
- **Schedule change:** `app_0009` activates the A3 weekend configuration for **new** weekend rounds
  from the migration instant. Existing rounds keep their bindings.
- **`diski9_app` created at G3:** the D2 limitation on earlier `app`-schema grants applies (a
  conditional CP9.6 prerequisite).
- **Not exercised in the dry run:** the recovery rename path (standard PostgreSQL).
