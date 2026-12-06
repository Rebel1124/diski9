# Phase 9 C2a preparation, runbook 1: local application database backup and migration (app_0006 to app_0014)

**Status:** prepared for owner review. **Nothing in this runbook is authorised yet.** Each gate
below needs the owner's explicit approval before its commands are run.

**Scope:** the owner's normal local development database `diski9` (PostgreSQL 17 in the Docker
container `diski9-postgres-1`, `127.0.0.1:5432`). Never `diski9_test`, `diski9_6c5_acceptance`, the
Supabase instance on port 54322, or any shared, staging, hosted or production database.

**Why:** the C2a runner needs the research usage ledger (`match_research.usage_ledger`, created by
`app_0013`). C2b needs the judgement tables from `app_0014`. CI212 tested the whole chain on fresh
databases, but not on this database with its existing records, so a backup and before-and-after
verification are still required.

## How to use this runbook

- Work in **one terminal**, from the Phase 9 worktree `~/Desktop/diski9-p9`. Run one block at a
  time and compare the output with **Expected** before moving on.
- Stop and report on any unexpected output. Do not improvise repairs.
- **No comments inside command blocks.** macOS zsh treats `#` in pasted commands as a command unless
  `interactive_comments` is set.
- Nothing here prints the database password. All `psql` access goes through `docker exec` as the
  container's database user, over the container's local socket, so no password is needed.
- Every read-only query runs with `default_transaction_read_only=on`, so PostgreSQL itself refuses
  any write.

### Gates

| Gate | Steps | Changes anything? |
|---|---|---|
| G1 | 0 to 6: setup, identification and read-only pre-migration snapshot | No |
| G2 | 7 to 8: backup, and the disposable restore drill | Writes backup files only. The drill creates and then drops a scratch database, `diski9_restorecheck`. |
| G3 | 9 to 11: optional role creation (decision D2), then the two-stage migration | Yes: `diski9` |
| G4 | 12 to 13: post-migration verification | No |
| G5 | 14: owner identity or entitlement changes, only if step 12 shows they are needed | Yes (audited); separate approval |

Recovery (section R) is used only if G3 fails.

## Decisions for the owner before G3

- **D1 — migrate `diski9` directly (your stated preference), or a separate copy?**
  - **Recommendation:** migrate directly, provided step 3 shows that the main checkout
    `~/Desktop/diski9` is at `801c125` (Phase 8 closure) or another Phase 8 commit.
    - That code understands the schema up to `app_0012`.
    - `app_0013` and `app_0014` only add the separate `match_research` schema, which it never
      reads.
    - One side effect: run from the main checkout, `diski9 app-db current` will report an unknown
      revision (`app_0014`). Run migration commands only from the Phase 9 worktree.
  - **If the main checkout is older** (any commit whose newest migration is below `app_0012`), its
    code may not work with the `app_0007`–`app_0012` changes. For example, `app_0007` drops the
    unused `championship_freezes` table.
    - In that case, prefer restoring the step 7 backup into a separate database, `diski9_phase9`,
      and migrating that instead. The original `diski9` is left untouched.
    - Point `DISKI9_APP_DATABASE_URL` at the copy for all C2a and C2b work. The copy then holds
      the authoritative research ledger.
- **D2 — create the `diski9_research` role before migrating (recommended).**
  - The migrations only grant privileges and create row-level-security policies for roles that
    already exist at migration time. The Docker volume was created in Phase 6, before this role
    existed, so it is probably missing (step 5 checks).
  - **Without it:** the C2a runner falls back to the connecting database user (a superuser, which
    bypasses row-level security). The preflight reports this as `connecting user (local owner)`.
  - **With it:** the runner uses the least-privilege research role and its policies, as CI does.
  - **The change:** step 9 creates the role `NOLOGIN`, exactly as the repository's
    `docker/postgres/init/01-roles-and-test-database.sql` does. It is a cluster-wide object with
    no login and no data.
  - **Timing:** it must be done before the migration; creating it afterwards does not add the
    policies.
  - The same applies to `diski9_app`, which the judgement tables (C2b) need.
- **D3 — run the restore drill (step 8)? Recommended: yes.**
  - It takes seconds for a database of this size.
  - It is the only proof that the backup actually restores.
  - It touches only a scratch database, which it drops afterwards.

---

## 0. Terminal setup (repeat at the start of every new terminal session)

```bash
cd ~/Desktop/diski9-p9
```

```bash
git log --oneline -1 && git status --short
```

**Expected:** the final pushed Phase 9 commit (see the update instructions in the preparation
report), and an empty status.

```bash
unset DISKI9_DATABASE_URL OPENAI_API_KEY DISKI9_API_FOOTBALL_KEY OPENAI_BASE_URL OPENAI_ORG_ID OPENAI_PROJECT_ID
```

```bash
export APPDB="$HOME/Diski9-Phase9-eval/appdb" && mkdir -p "$APPDB/sql" "$APPDB/pre" "$APPDB/post" "$APPDB/backups" && chmod -R go-rwx "$HOME/Diski9-Phase9-eval" && ls -ld "$HOME/Diski9-Phase9-eval" "$APPDB"
```

**Expected:** both directories are listed with `drwx------`. They are outside both Git worktrees.

Load **only** the application database URL from the main checkout's `.env`. The rest of that file,
including any API-Football key, is not loaded.

```bash
export DISKI9_APP_DATABASE_URL="$(grep -E '^DISKI9_APP_DATABASE_URL=' "$HOME/Desktop/diski9/.env" | tail -n 1 | cut -d= -f2- | sed -E "s/^[\"']//; s/[\"']\$//")"
```

```bash
export DISKI9_APP_ENVIRONMENT=development
```

```bash
uv run python -c "import os; from sqlalchemy.engine import make_url; u=make_url(os.environ['DISKI9_APP_DATABASE_URL']); print(u.drivername, u.username, u.host, u.port, u.database)"
```

**Expected:** `postgresql+psycopg diski9 127.0.0.1 5432 diski9`. No password is printed. On any
other host, port or database name, **stop**.

Define two helper functions for this terminal. `pg_ro` is read-only, enforced by PostgreSQL;
`pg_ro_on` is the same, against a named database.

```bash
pg_ro() { docker exec -i -e PGOPTIONS='-c default_transaction_read_only=on' diski9-postgres-1 psql -U diski9 -d diski9 -X -v ON_ERROR_STOP=1 -P pager=off "$@"; }
```

```bash
pg_ro_on() { local db="$1"; shift; docker exec -i -e PGOPTIONS='-c default_transaction_read_only=on' diski9-postgres-1 psql -U diski9 -d "$db" -X -v ON_ERROR_STOP=1 -P pager=off "$@"; }
```

## 1. Container and target identification (read-only)

```bash
docker ps --filter name=diski9-postgres-1 --format '{{.Names}} | {{.Status}} | {{.Ports}}'
```

**Expected:** `diski9-postgres-1 | Up ... (healthy) | 127.0.0.1:5432->5432/tcp`.

```bash
docker exec diski9-postgres-1 printenv POSTGRES_USER POSTGRES_DB
```

**Expected:** `diski9`, then `diski9`. Only these two variables are printed, never the password.

Confirm that the URL in `DISKI9_APP_DATABASE_URL` and the container are **the same PostgreSQL
cluster**, by comparing the cluster's unique system identifier both ways:

```bash
pg_ro -Atc "SELECT system_identifier, current_database(), current_setting('server_version') FROM pg_control_system()"
```

```bash
uv run python -c "import os; from sqlalchemy import create_engine, text; e=create_engine(os.environ['DISKI9_APP_DATABASE_URL']); c=e.connect(); print(c.execute(text('SELECT system_identifier, current_database(), inet_server_port() FROM pg_control_system()')).one()); c.close()"
```

**Expected:** the same `system_identifier` in both outputs, database `diski9`, and port 5432. If the
identifiers differ, the URL points at another server (for example Supabase): **stop**.

```bash
uv run diski9 app-db current
```

**Expected:** `current app_0006; head app_0014`.

## 2. Databases on this server (read-only)

```bash
pg_ro -c "SELECT datname FROM pg_database ORDER BY 1"
```

**Expected:** `diski9`, `diski9_6c5_acceptance`, `diski9_test`, `postgres`, `template0`, `template1`.
Only `diski9` is the target. No `diski9_restorecheck` or `diski9_phase9` should exist yet.

## 3. Main checkout position (read-only; decides D1)

```bash
git -C "$HOME/Desktop/diski9" log --oneline -1 && git -C "$HOME/Desktop/diski9" status --short | head -5
```

```bash
ls "$HOME/Desktop/diski9/migrations_app/versions" | grep -E '^app_00' | tail -3
```

Report both outputs. If the newest file is `app_0012_portfolio_sharing.py`, the main checkout is
compatible with direct migration (D1).

## 4. Processes that must be stopped before G2 and G3 (read-only check)

```bash
pg_ro -c "SELECT pid, usename, application_name, client_addr, state, backend_start FROM pg_stat_activity WHERE datname = 'diski9' AND pid <> pg_backend_pid()"
```

```bash
ps aux | grep -E 'diski9 (serve|scheduler|jobs|ops)|gunicorn|waitress|flask' | grep -v grep
```

**Expected:** no rows, and no processes.

- **If anything is listed:** stop the Diski 9 app, scheduler or job runner normally (Ctrl-C in its
  terminal) and run both checks again.
- **Why:** `app_0008` takes an exclusive lock on the schedule tables, with a 10-second lock
  timeout. A running app could make the migration fail, or write after the backup.

## 5. Read-only pre-migration snapshot (G1)

Write the four SQL files. These commands write files only; nothing is run against the database.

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
\echo '== roles'
SELECT rolname, rolsuper, rolcanlogin FROM pg_roles
 WHERE rolname IN ('diski9','diski9_app','diski9_research','anon','authenticated') ORDER BY 1;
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
cat > "$APPDB/sql/post.sql" <<'SQL'
\echo '== migration version'
SELECT version_num FROM public.app_alembic_version;
\echo '== new tables (all must be non-null)'
SELECT to_regclass('app.championships') AS championships,
       to_regclass('app.championship_versions') AS championship_versions,
       to_regclass('app.submission_views') AS submission_views,
       to_regclass('app.celebration_acks') AS celebration_acks,
       to_regclass('match_research.runs') AS runs,
       to_regclass('match_research.revisions') AS revisions,
       to_regclass('match_research.usage_ledger') AS usage_ledger,
       to_regclass('match_research.judgement_threads') AS judgement_threads,
       to_regclass('match_research.judgement_rounds') AS judgement_rounds;
\echo '== dropped (must be null)'
SELECT to_regclass('app.championship_freezes') AS championship_freezes;
\echo '== research tables are empty'
SELECT (SELECT count(*) FROM match_research.runs) AS runs,
       (SELECT count(*) FROM match_research.revisions) AS revisions,
       (SELECT count(*) FROM match_research.usage_ledger) AS ledger,
       (SELECT count(*) FROM match_research.judgement_threads) AS threads,
       (SELECT count(*) FROM match_research.judgement_rounds) AS rounds;
\echo '== row-level security on match_research tables (relrowsecurity true for all five)'
SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity
  FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
 WHERE n.nspname = 'match_research' AND c.relkind = 'r' ORDER BY 1;
\echo '== policies'
SELECT tablename, policyname, roles FROM pg_policies WHERE schemaname = 'match_research' ORDER BY 1, 2;
\echo '== role privileges (only for roles that exist)'
SELECT v.r AS role, v.t AS table_name, v.p AS privilege, has_table_privilege(v.r, v.t, v.p) AS granted
  FROM (VALUES
   ('diski9_research','match_research.runs','INSERT'),
   ('diski9_research','match_research.usage_ledger','INSERT'),
   ('diski9_research','match_research.usage_ledger','SELECT'),
   ('diski9_research','match_research.usage_ledger','DELETE'),
   ('diski9_research','match_research.judgement_threads','SELECT'),
   ('diski9_app','match_research.judgement_threads','SELECT'),
   ('diski9_app','match_research.judgement_threads','INSERT'),
   ('diski9_app','match_research.judgement_rounds','INSERT'),
   ('diski9_app','match_research.judgement_rounds','UPDATE'),
   ('diski9_app','match_research.usage_ledger','DELETE')) v(r, t, p)
 WHERE EXISTS (SELECT 1 FROM pg_roles WHERE rolname = v.r) ORDER BY 1, 2, 3;
\echo '== weekend schedule after app_0009 (v2 closed, v3 a3-432-v1 open)'
SELECT code, version, config_version, active_from, active_to FROM app.round_schedules ORDER BY code, version;
\echo '== constraints not validated (expect none)'
SELECT conrelid::regclass AS table_name, conname FROM pg_constraint
 WHERE connamespace IN ('app'::regnamespace, 'match_research'::regnamespace) AND NOT convalidated;
SQL
```

Run the read-only snapshot and save the output:

```bash
pg_ro -A -F $'\t' < "$APPDB/sql/counts_checksums.sql" > "$APPDB/pre/counts_checksums.tsv" && wc -l "$APPDB/pre/counts_checksums.tsv"
```

**Expected:** 43 lines (a header, 41 tables and the footer `(41 rows)`).

```bash
pg_ro < "$APPDB/sql/preconditions.sql" | tee "$APPDB/pre/preconditions.txt"
```

**Expected:**

- version `app_0006`, and schemas `app` and `public` only;
- `app_0007` counts all 0, and all three `app_0008` audit counts 0;
- exactly one open `weekend` row, which is v2 with `broad60-432-v1`, `settle/v1` and
  `points-150-75-v2`;
- no unvalidated constraints;
- note which roles exist (this decides D2).

```bash
pg_ro < "$APPDB/sql/identity.sql" | tee "$APPDB/pre/identity.txt"
```

**Expected:** your account is listed. Note your `user_id`, and whether it has the `owner` role and
`lucy.research`.

- **Not having them does not block C2a.** The runner only requires that the account exists. It
  does not check the role or entitlement.
- **The interface does need them.** CP9.6's Lucy interface will rely on the owner role and the
  `lucy.research` entitlement. Step 14 covers this.

```bash
cut -f1,2 "$APPDB/pre/counts_checksums.tsv"
```

Send the outputs of steps 1 to 5 to Claude (`pre/preconditions.txt`, `pre/identity.txt`, and the
table and row-count columns shown above). They contain no password, email address or key; the
usernames are your own local accounts. **Stop for review before G2.**

## 6. Preconditions summary (decide before G2)

Every item must be true:

- target identified (step 1);
- no competing processes (step 4);
- `app_0007`, `app_0008` and `app_0009` preconditions satisfied (step 5);
- D1, D2 and D3 decided.

If a precondition fails, **do not migrate**. The migration would refuse at that revision anyway,
but the safe course is to report the problem and decide first.

## 7. Backup (G2)

```bash
export TS="$(date -u +%Y%m%dT%H%M%SZ)" && echo "$TS"
```

Custom-format dump of the `diski9` database, taken with the container's own `pg_dump` (the
server's version):

```bash
docker exec diski9-postgres-1 pg_dump -U diski9 -d diski9 -Fc > "$APPDB/backups/diski9-app_0006-$TS.dump" && chmod 400 "$APPDB/backups/diski9-app_0006-$TS.dump" && ls -l "$APPDB/backups/"
```

Cluster-wide roles, for the record. Role passwords are excluded.

```bash
docker exec diski9-postgres-1 pg_dumpall -U diski9 --globals-only --no-role-passwords > "$APPDB/backups/globals-$TS.sql" && chmod 400 "$APPDB/backups/globals-$TS.sql"
```

```bash
cd "$APPDB/backups" && shasum -a 256 "diski9-app_0006-$TS.dump" "globals-$TS.sql" | tee "SHA256SUMS-$TS" && head -c 5 "diski9-app_0006-$TS.dump" && echo && cd ~/Desktop/diski9-p9
```

**Expected:** two checksums, then `PGDMP` (the custom-format header).

Table of contents check (reads the file only):

```bash
docker exec -i diski9-postgres-1 pg_restore --list < "$APPDB/backups/diski9-app_0006-$TS.dump" > "$APPDB/backups/toc-$TS.txt" && grep -c 'TABLE DATA app ' "$APPDB/backups/toc-$TS.txt"
```

**Expected:** `41`.

**What the backup covers:**

- **Included:** the whole `diski9` database, namely the `app` and `public` schemas, all data, the
  migration version table, functions, triggers, constraints, row-level-security policies,
  ownership and grants.
- **Not included:**
  - cluster-wide roles (`diski9`, `diski9_app`, `diski9_research`), which are recorded separately
    in `globals-*.sql` without passwords;
  - the other databases (`diski9_test`, `diski9_6c5_acceptance`);
  - Supabase Auth's users, sessions and identities, which live in the separate Supabase instance
    (port 54322) and are untouched by this migration;
  - the Docker volume itself.
- **Supabase link:** `app.user_identities` links each account to its Supabase Auth identity by id.
  The link stays valid as long as neither side is changed independently, and nothing here changes
  either side.

## 8. Restore drill (G2; D3; optional, recommended)

```bash
docker exec diski9-postgres-1 createdb -U diski9 diski9_restorecheck
```

```bash
docker exec -i diski9-postgres-1 pg_restore -U diski9 -d diski9_restorecheck --exit-on-error < "$APPDB/backups/diski9-app_0006-$TS.dump" && echo RESTORE-OK
```

```bash
pg_ro_on diski9_restorecheck -A -F $'\t' < "$APPDB/sql/counts_checksums.sql" > "$APPDB/pre/restorecheck_counts_checksums.tsv" && diff "$APPDB/pre/counts_checksums.tsv" "$APPDB/pre/restorecheck_counts_checksums.tsv" && echo IDENTICAL
```

**Expected:** `RESTORE-OK`, then `IDENTICAL`: every table's row count and content checksum match the
live database.

```bash
docker exec diski9-postgres-1 dropdb -U diski9 diski9_restorecheck && pg_ro -Atc "SELECT count(*) FROM pg_database WHERE datname = 'diski9_restorecheck'"
```

**Expected:** `0`. **Stop for review before G3.**

## 9. Roles (G3; only if D2 is approved and step 5 showed a role missing)

Identical to the repository's `docker/postgres/init/01-roles-and-test-database.sql`: both roles are
created `NOLOGIN`, only if absent.

```bash
docker exec -i diski9-postgres-1 psql -U diski9 -d diski9 -X -v ON_ERROR_STOP=1 <<'SQL'
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'diski9_app') THEN
    CREATE ROLE diski9_app NOLOGIN;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'diski9_research') THEN
    CREATE ROLE diski9_research NOLOGIN;
  END IF;
END $$;
SELECT rolname, rolcanlogin FROM pg_roles WHERE rolname IN ('diski9_app','diski9_research') ORDER BY 1;
SQL
```

**Expected:** both roles are listed with `rolcanlogin = f`.

**If `diski9_app` had to be created now**, it lacks the `app`-schema grants from `app_0001`–`0006`.
This does not affect local development, which connects as the owner, or C2a. It is recorded as a
limitation.

## 10. Migration, stage 1: app_0006 to app_0012 (G3)

Stage 1 brings the database to the Phase 8 schema, which the main checkout also understands. A
failure here leaves the database at the last completed revision: each revision runs in its own
transaction.

```bash
uv run diski9 app-db current
```

**Expected:** `current app_0006; head app_0014`.

```bash
uv run diski9 app-db upgrade --revision app_0012 2>&1 | tee "$APPDB/post/upgrade-stage1-$TS.log"
```

**Expected:** a final line `competition schema at app_0012 (...)`, with the URL shown with its
password hidden.

What each revision does:

| Revision | Effect |
|---|---|
| `app_0007` | Results and championship tables; drops the empty `championship_freezes` |
| `app_0008` | Schedule safeguards, plus the `btree_gist` extension |
| `app_0009` | Closes `weekend` v2 and opens v3 (`a3-432-v1`) at the migration instant. This is the only schedule data change. |
| `app_0010` | Price editions; existing snapshots become edition 1 |
| `app_0011` | Celebration acknowledgements, with one baseline row per existing account |
| `app_0012` | Two portfolio-sharing columns, off by default |

```bash
pg_ro -A -F $'\t' < "$APPDB/sql/counts_checksums.sql" > "$APPDB/post/stage1_counts_checksums.tsv" && diff "$APPDB/pre/counts_checksums.tsv" "$APPDB/post/stage1_counts_checksums.tsv"
```

**Expected differences only:**

- **Removed:** `championship_freezes`, which was empty.
- **New tables:** `championships`, `championship_rounds`, `championship_versions`,
  `championship_standings`, `submission_views` and `celebration_acks`.
  - `celebration_acks` holds one row per existing account and stream.
  - The others have 0 rows.
- **`round_schedules`:** one more row, and a new checksum. This is the `app_0009` change.
- **Footer:** `(41 rows)` becomes `(46 rows)`.

Every other table must show the **same** row count and checksum. The checksums leave out the newly
added columns. Any other difference: **stop** (see R).

## 11. Migration, stage 2: app_0012 to app_0014 (G3)

```bash
uv run diski9 app-db upgrade --revision app_0014 2>&1 | tee "$APPDB/post/upgrade-stage2-$TS.log"
```

**Expected:** `competition schema at app_0014 (...)`.

`app_0013` and `app_0014` create the `match_research` schema: runs, revisions, the usage ledger,
judgement threads and judgement rounds. They also create guard triggers and row-level security,
and grant privileges to the roles that exist. No `app` table is changed.

## 12. Post-migration verification (G4; read-only)

```bash
uv run diski9 app-db current && uv run diski9 app-db check
```

**Expected:** `current app_0014; head app_0014`, then JSON with `"up_to_date": true`.

```bash
pg_ro -A -F $'\t' < "$APPDB/sql/counts_checksums.sql" > "$APPDB/post/final_counts_checksums.tsv" && diff "$APPDB/post/stage1_counts_checksums.tsv" "$APPDB/post/final_counts_checksums.tsv" && echo APP-SCHEMA-UNCHANGED-BY-STAGE-2
```

**Expected:** `APP-SCHEMA-UNCHANGED-BY-STAGE-2`.

```bash
pg_ro < "$APPDB/sql/post.sql" | tee "$APPDB/post/post.txt"
```

**Expected:**

- version `app_0014`, and every new table present;
- `championship_freezes` is null;
- all research counts are 0;
- row-level security enabled (`relrowsecurity = t`) on all five `match_research` tables. `relforcerowsecurity` is `f` by design: the schema owner is not subject to it.
- the weekend schedule shows v2 closed and v3 `a3-432-v1` open;
- no unvalidated constraints;
- role privileges, if both roles exist:

| Role | Privilege | Expected |
|---|---|---|
| `diski9_research` | INSERT on `runs` | true |
| `diski9_research` | INSERT and SELECT on `usage_ledger` | true |
| `diski9_research` | DELETE on `usage_ledger` | false |
| `diski9_research` | SELECT on `judgement_threads` | false |
| `diski9_app` | SELECT and INSERT on the judgement tables | true |
| `diski9_app` | UPDATE on `judgement_rounds` | false |
| `diski9_app` | DELETE on `usage_ledger` | false |

```bash
pg_ro < "$APPDB/sql/identity.sql" | tee "$APPDB/post/identity.txt" && diff "$APPDB/pre/identity.txt" "$APPDB/post/identity.txt" && echo IDENTITY-UNCHANGED
```

**Expected:** `IDENTITY-UNCHANGED`. Accounts, roles and entitlements are preserved.

Owner and research ledger, through the C2a runner itself (read-only; no provider call):

```bash
uv run python -m diski9.research_eval.c2a owners
```

**Expected:** your `user_id` and username. Note the `user_id` for the C2a preflight.

**Application functionality** (read-only):

```bash
uv run diski9 account list-privileged
```

This lists owners and operators (role, username and date). Your existing Weekly Challenge,
settlement and portfolio data have been checked by row count and content checksum above.

Send `post/post.txt`, the two `diff` results and the outputs of this step to Claude. **Stop for
review.**

## 13. Readiness

- **C2a:** the application side is ready when step 12 passes. The C2a preflight then also checks:
  - `ledger: migrated to at least app_0013`;
  - that the ledger is readable;
  - your cumulative C2 programme position (US$0.00 expected).
- **C2b:** the judgement tables, triggers and the `diski9_app` grants are in place. C2b execution
  remains separately gated. Its tooling must apply the same cumulative US$8 / US$10 controls
  (P9-CP95C2A-REFINE-ACCEPT).

## 14. Owner identity and Lucy entitlements (G5; only if needed; separate approval)

Step 12 decides whether this step is needed.

- **If you already have the `owner` role and `lucy.research`:** nothing to do.
- **If no owner exists yet**, the supported, audited path is:

  ```bash
  uv run diski9 account bootstrap-owner --email <your sign-in email> --confirm --reason "Phase 9 local owner"
  ```

  - It asks for your password, which is verified by the local Supabase Auth instance. That
    instance must be running.
  - It grants the owner role plus `lucy.research`, `lucy.voice` and `lucy.presenter`.
  - It is recorded in the audit log.
- **If you are already an owner but lack `lucy.research`:**

  ```bash
  uv run diski9 account grant-feature --email <your sign-in email> --feature lucy.research --operator <your sign-in email> --reason "Phase 9 local research"
  ```

Neither command is needed for the C2a runner, and neither should be run without separate approval.

---

## R. Recovery (only if G3 fails or step 10 or 12 shows unexpected differences)

1. **Do not retry, and do not run `downgrade`.** Downgrades refuse once data exists in the new
   tables, and are not a recovery tool here.
2. Capture the state:

   ```bash
   uv run diski9 app-db current
   ```

   Send the log from `$APPDB/post/` to Claude.
3. **A failed revision changed nothing.** Each revision is its own transaction, so a failure rolls
   that revision back. The database stays at the last completed revision, which is consistent.
4. **Owner decision:** either stay at that revision while the cause is investigated, or perform a
   full restore (step 5).
5. **Full restore to the app_0006 backup** (only with owner approval):
   - The failed database is kept for diagnosis under a new name.
   - First stop all application processes (step 4 must show no connections).

   ```bash
   docker exec diski9-postgres-1 psql -U diski9 -d postgres -X -v ON_ERROR_STOP=1 -c "ALTER DATABASE diski9 RENAME TO diski9_failed_$TS"
   ```

   ```bash
   docker exec diski9-postgres-1 createdb -U diski9 diski9
   ```

   ```bash
   docker exec -i diski9-postgres-1 pg_restore -U diski9 -d diski9 --exit-on-error < "$APPDB/backups/diski9-app_0006-$TS.dump" && echo RESTORE-OK
   ```

   ```bash
   pg_ro -A -F $'\t' < "$APPDB/sql/counts_checksums.sql" > "$APPDB/post/recovered_counts_checksums.tsv" && diff "$APPDB/pre/counts_checksums.tsv" "$APPDB/post/recovered_counts_checksums.tsv" && echo RECOVERED-IDENTICAL && uv run diski9 app-db current
   ```

   **Expected:** `RECOVERED-IDENTICAL`, and `current app_0006`.
   - Roles created in step 9 remain. They are harmless and `NOLOGIN`.
   - The `btree_gist` extension exists only in the renamed failed database.
   - Drop `diski9_failed_<TS>` later, only with owner approval.
6. **If the restore itself fails:** stop. The renamed database and the backup file are both intact,
   and nothing is lost.

## Limitations

- **The checksums compare content, not physical layout.** They cover each table's pre-existing
  columns, ordered by row text. Sequences, indexes and statistics are not compared; the migration
  creates new ones.
- **Dump scope:** `pg_dump` covers the `diski9` database only. Roles are cluster-wide (recorded in
  `globals-*.sql`, without passwords), and Supabase Auth is separate.
- **Main checkout:** after migration, migration commands run from the main checkout report an
  unknown revision. Use the Phase 9 worktree for `app-db` commands.
- **Schedule change:** `app_0009` activates the A3 weekend configuration for **new** weekend rounds
  from the migration instant. Existing rounds keep their bindings. This is the intended Phase 8
  behaviour and the only data change outside new tables.
- **Late role creation:** if `diski9_app` is created only now (step 9), it lacks earlier `app`-schema
  grants. Local development and C2a are unaffected.
