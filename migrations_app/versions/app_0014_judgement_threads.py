"""Collaborative judgement threads and rounds (Phase 9 CP9.5-F4).

Revision ID: app_0014
Revises: app_0013
Create Date: 2026-12-06

Append-only persistence for collaborative analytical judgement (P9-CP95F-F0 section 10,
refinement 20.9; F3 acceptance P9-CP95F-F3-ACCEPT; design record section 30). Adds to
schema ``match_research``:

* ``judgement_threads``: one collaborative thread anchored to the original sealed
  research or one approved formal revision of a run. Stores the hashed thread header,
  the initial snapshot with its sealed historical analytics, the anchor columns, the
  carry-forward source (thread and snapshot) and an idempotency key.
* ``judgement_rounds``: hash-chained rounds (argument, assessment, agreement,
  agreement withdrawn, carry-forward) with the round's snapshot and sealed analytics in
  the same row, so a round and its snapshot are written together or not at all.

PostgreSQL enforces (in addition to the application's replay verification):

* insert-only rows: no UPDATE; DELETE only for a run past retention (whoever deletes);
  no TRUNCATE; ``created_at`` is the database clock;
* the actor of every thread and round is the trusted actor the repository sets for the
  transaction (``match_research.actor``, from the server-established identity, never
  from round content); threads and owner-only rounds (argument, agreement, agreement
  withdrawal, carry-forward) need the owner, assessments the assistant;
* a thread's owner is its run's owner; the run is sealed and accepted; the anchor is the
  original or an approved revision; ``approved_revision_at_open`` is the run's latest
  approved revision at the moment the thread is inserted;
* contiguous rounds linked to their predecessor (no forks: unique ``seq`` and
  ``previous_hash`` per thread), and idempotency keys unique per thread;
* a thread whose anchor has been superseded by a later approved revision is frozen. The
  check runs inside the insert under a lock on the run row that conflicts with a
  concurrent revision decision, so a round can never be added after (or concurrently
  with) the approval that supersedes its anchor;
* an agreement names the thread's current snapshot;
* carry-forward: owner only, same run and owner, from a superseded source thread onto
  the latest approved revision, at most once per source thread, and the carried thread's
  first round (the carry-forward round) is written in the same transaction (deferred
  check);
* row-level security per user (``match_research.user_id``) for the web role.

Retention: the run, its revisions, ledger rows, threads and rounds form one unit that
expires 13 months after the latest activity of any of them (``run_last_activity`` now
includes judgement activity). Foreign keys never cascade: a run cannot be deleted while a
thread references it and a source thread cannot be deleted while a carried thread
references it, except together, in the manual, dry-run-first ``purge_expired`` (rounds,
then threads, then ledger, revisions and runs).

Grants: the web role ``diski9_app`` may SELECT and INSERT threads and rounds only. The
research worker role gets no access (it has no collaborative function). Browser roles get
nothing. Downgrade refuses while any judgement row exists.
"""

from __future__ import annotations

from alembic import op

revision = "app_0014"
down_revision = "app_0013"
branch_labels = None
depends_on = None

APP_ROLE = "diski9_app"
BROWSER_ROLES = ("anon", "authenticated")
RETENTION = "13 months"
H64 = "~ '^[0-9a-f]{64}$'"

UP = rf"""
CREATE FUNCTION match_research.current_actor() RETURNS text
LANGUAGE sql STABLE AS $$
  SELECT nullif(current_setting('match_research.actor', true), '')
$$;

CREATE TABLE match_research.judgement_threads (
  id                     uuid PRIMARY KEY,
  user_id                uuid NOT NULL REFERENCES app.users (id),
  run_id                 uuid NOT NULL REFERENCES match_research.runs (id),
  assistant              text NOT NULL CHECK (assistant IN ('lucy')),
  schema                 text NOT NULL CHECK (schema = 'judgement.thread/2'),
  collaborative_policy   char(16) NOT NULL,
  header                 jsonb NOT NULL CHECK (jsonb_typeof(header) = 'object'),
  header_hash            char(64) NOT NULL UNIQUE CHECK (header_hash {H64}),
  record_hash            char(64) NOT NULL CHECK (record_hash {H64}),
  anchor_kind            text NOT NULL CHECK (anchor_kind IN ('original', 'revision')),
  anchor_revision_seq    integer CHECK (anchor_revision_seq >= 1),
  anchor_hash            char(64) NOT NULL CHECK (anchor_hash {H64}),
  approved_revision_at_open integer NOT NULL CHECK (approved_revision_at_open >= 0),
  initial_snapshot       jsonb NOT NULL CHECK (jsonb_typeof(initial_snapshot) = 'object'),
  initial_snapshot_hash  char(64) NOT NULL CHECK (initial_snapshot_hash {H64}),
  initial_analytics_hash char(64) CHECK (initial_analytics_hash {H64}),
  carried_from_thread    uuid REFERENCES match_research.judgement_threads (id),
  carried_from_snapshot  char(64) CHECK (carried_from_snapshot {H64}),
  created_by             text NOT NULL CHECK (created_by = 'owner'),
  idempotency_key        text NOT NULL CHECK (length(idempotency_key) BETWEEN 1 AND 128),
  created_at             timestamptz NOT NULL DEFAULT now(),
  UNIQUE (user_id, idempotency_key),
  UNIQUE (carried_from_thread),
  CHECK ((anchor_kind = 'revision') = (anchor_revision_seq IS NOT NULL)),
  CHECK ((carried_from_thread IS NULL) = (carried_from_snapshot IS NULL)),
  CHECK (anchor_kind = 'revision' OR anchor_hash = record_hash),
  -- the relational columns agree with the hashed header and the stored initial snapshot
  CHECK (header->>'schema' = schema
     AND header->>'thread_id' = id::text
     AND header->>'run_id' = run_id::text
     AND header->>'record_hash' = record_hash
     AND header->>'collaborative_policy' = collaborative_policy
     AND header->'anchor'->>'kind' = anchor_kind
     AND (header->'anchor'->>'seq')::int IS NOT DISTINCT FROM anchor_revision_seq
     AND header->'anchor'->>'anchor_hash' = anchor_hash
     AND (header->>'approved_revision_at_open')::int = approved_revision_at_open
     AND header->>'initial_snapshot_hash' = initial_snapshot_hash
     AND header->>'initial_analytics_hash' IS NOT DISTINCT FROM initial_analytics_hash
     AND initial_snapshot->>'snapshot_hash' = initial_snapshot_hash
     AND initial_snapshot->>'analytics_hash' IS NOT DISTINCT FROM initial_analytics_hash
     AND header->'carried_from'->>'snapshot_hash' IS NOT DISTINCT FROM carried_from_snapshot)
);
CREATE INDEX ix_judgement_threads_run ON match_research.judgement_threads (run_id, created_at);
CREATE INDEX ix_judgement_threads_user ON match_research.judgement_threads (user_id, created_at);

CREATE TABLE match_research.judgement_rounds (
  id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  thread_id        uuid NOT NULL REFERENCES match_research.judgement_threads (id),
  seq              integer NOT NULL CHECK (seq >= 1),
  kind             text NOT NULL CHECK (kind IN ('argument', 'assessment', 'agreement',
                                                 'agreement_withdrawn', 'carry_forward')),
  actor            text NOT NULL CHECK (actor IN ('owner', 'assistant')),
  content          jsonb NOT NULL CHECK (jsonb_typeof(content) = 'object'),
  content_hash     char(64) NOT NULL CHECK (content_hash {H64}),
  previous_hash    char(64) NOT NULL CHECK (previous_hash {H64}),
  round_hash       char(64) NOT NULL UNIQUE CHECK (round_hash {H64}),
  snapshot         jsonb CHECK (jsonb_typeof(snapshot) = 'object'),
  snapshot_hash    char(64) CHECK (snapshot_hash {H64}),
  analytics_hash   char(64) CHECK (analytics_hash {H64}),
  idempotency_key  text NOT NULL CHECK (length(idempotency_key) BETWEEN 1 AND 128),
  created_at       timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT uq_judgement_rounds_seq UNIQUE (thread_id, seq),
  CONSTRAINT uq_judgement_rounds_parent UNIQUE (thread_id, previous_hash),
  CONSTRAINT uq_judgement_rounds_idempotency UNIQUE (thread_id, idempotency_key),
  -- assessments are the assistant's; every other round is the owner's
  CHECK (actor = CASE kind WHEN 'assessment' THEN 'assistant' ELSE 'owner' END),
  CHECK (content->>'kind' = kind),
  CHECK ((snapshot IS NULL) = (snapshot_hash IS NULL)),
  CHECK (snapshot IS NOT NULL OR analytics_hash IS NULL),
  CHECK (snapshot IS NULL OR (snapshot->>'snapshot_hash' = snapshot_hash
     AND snapshot->>'analytics_hash' IS NOT DISTINCT FROM analytics_hash))
);

CREATE FUNCTION match_research.latest_approved_revision(p_run uuid) RETURNS integer
LANGUAGE sql STABLE AS $$
  SELECT coalesce(max(seq), 0) FROM match_research.revisions
   WHERE run_id = p_run AND decision = 'approved'
$$;

CREATE FUNCTION match_research.judgement_threads_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE r match_research.runs%ROWTYPE; src match_research.judgement_threads%ROWTYPE;
        latest int;
BEGIN
  IF TG_OP = 'DELETE' THEN
    IF NOT match_research.run_expired(OLD.run_id) THEN
      RAISE EXCEPTION 'match_research.judgement_threads: thread % is within retention', OLD.id;
    END IF;
    RETURN OLD;
  ELSIF TG_OP = 'UPDATE' THEN
    RAISE EXCEPTION 'match_research.judgement_threads: threads are append-only';
  END IF;
  NEW.created_at := now();
  IF match_research.current_actor() IS DISTINCT FROM 'owner' THEN
    RAISE EXCEPTION 'match_research.judgement_threads: only the owner opens a thread';
  END IF;
  -- serialise against a concurrent revision decision on the same run
  SELECT * INTO r FROM match_research.runs WHERE id = NEW.run_id FOR NO KEY UPDATE;
  IF NOT FOUND OR r.user_id <> NEW.user_id THEN
    RAISE EXCEPTION 'match_research.judgement_threads: a thread belongs to its run''s owner';
  END IF;
  IF r.status <> 'succeeded' OR r.record_hash IS DISTINCT FROM NEW.record_hash THEN
    RAISE EXCEPTION 'match_research.judgement_threads: only sealed, accepted research';
  END IF;
  latest := match_research.latest_approved_revision(NEW.run_id);
  IF NEW.approved_revision_at_open <> latest THEN
    RAISE EXCEPTION 'match_research.judgement_threads: stale_anchor (latest approved revision %)',
      latest;
  END IF;
  IF NEW.anchor_kind = 'revision' AND NOT EXISTS (
       SELECT 1 FROM match_research.revisions v WHERE v.run_id = NEW.run_id
          AND v.seq = NEW.anchor_revision_seq AND v.decision = 'approved'
          AND v.revision_hash = NEW.anchor_hash) THEN
    RAISE EXCEPTION 'match_research.judgement_threads: the anchor must be an approved revision';
  END IF;
  IF NEW.carried_from_thread IS NOT NULL THEN
    SELECT * INTO src FROM match_research.judgement_threads WHERE id = NEW.carried_from_thread;
    IF NOT FOUND OR src.run_id <> NEW.run_id OR src.user_id <> NEW.user_id
       OR src.header_hash <> NEW.header->'carried_from'->>'thread' THEN
      RAISE EXCEPTION 'match_research.judgement_threads: carry-forward stays within the '
        'owner''s thread on the same run';
    END IF;
    IF src.approved_revision_at_open >= latest
       OR NEW.anchor_kind <> 'revision' OR NEW.anchor_revision_seq <> latest THEN
      RAISE EXCEPTION 'match_research.judgement_threads: carry-forward moves a superseded '
        'thread onto the latest approved revision';
    END IF;
  ELSIF NEW.header->'carried_from' IS NOT NULL AND jsonb_typeof(NEW.header->'carried_from')
        <> 'null' THEN
    RAISE EXCEPTION 'match_research.judgement_threads: carry-forward source missing';
  END IF;
  RETURN NEW;
END $$;

-- a carried thread is never stored without its carry-forward round (checked at commit)
CREATE FUNCTION match_research.judgement_threads_complete() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.carried_from_thread IS NOT NULL AND NOT EXISTS (
       SELECT 1 FROM match_research.judgement_rounds j
        WHERE j.thread_id = NEW.id AND j.seq = 1 AND j.kind = 'carry_forward') THEN
    RAISE EXCEPTION 'match_research.judgement_threads: carried thread % has no carry-forward '
      'round', NEW.id;
  END IF;
  RETURN NULL;
END $$;

CREATE FUNCTION match_research.judgement_rounds_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE t match_research.judgement_threads%ROWTYPE; last_seq int; prev char(64);
        current_snapshot char(64);
BEGIN
  IF TG_OP = 'DELETE' THEN
    IF NOT match_research.run_expired(
         (SELECT run_id FROM match_research.judgement_threads WHERE id = OLD.thread_id)) THEN
      RAISE EXCEPTION 'match_research.judgement_rounds: round % is within retention', OLD.id;
    END IF;
    RETURN OLD;
  ELSIF TG_OP = 'UPDATE' THEN
    RAISE EXCEPTION 'match_research.judgement_rounds: rounds are append-only';
  END IF;
  NEW.created_at := now();
  IF match_research.current_actor() IS DISTINCT FROM NEW.actor THEN
    RAISE EXCEPTION 'match_research.judgement_rounds: the % round needs the trusted %',
      NEW.kind, NEW.actor;
  END IF;
  SELECT * INTO t FROM match_research.judgement_threads WHERE id = NEW.thread_id;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'match_research.judgement_rounds: unknown thread';
  END IF;
  -- serialise against a concurrent revision decision (which locks the run row too), then
  -- refuse a thread whose anchor has been superseded: frozen
  PERFORM 1 FROM match_research.runs WHERE id = t.run_id FOR NO KEY UPDATE;
  IF match_research.latest_approved_revision(t.run_id) > t.approved_revision_at_open THEN
    RAISE EXCEPTION 'match_research.judgement_rounds: anchor_superseded (thread % is frozen)',
      t.id;
  END IF;
  SELECT max(seq) INTO last_seq FROM match_research.judgement_rounds WHERE thread_id = t.id;
  IF NEW.seq <> coalesce(last_seq, 0) + 1 THEN
    RAISE EXCEPTION 'match_research.judgement_rounds: stale_parent (expected round %, got %)',
      coalesce(last_seq, 0) + 1, NEW.seq;
  END IF;
  IF last_seq IS NULL THEN
    prev := t.header_hash;
  ELSE
    SELECT round_hash INTO prev FROM match_research.judgement_rounds
     WHERE thread_id = t.id AND seq = last_seq;
  END IF;
  IF NEW.previous_hash <> prev THEN
    RAISE EXCEPTION 'match_research.judgement_rounds: stale_parent (not linked to round %)',
      coalesce(last_seq, 0);
  END IF;
  IF NEW.kind = 'carry_forward' AND (NEW.seq <> 1 OR t.carried_from_thread IS NULL) THEN
    RAISE EXCEPTION 'match_research.judgement_rounds: carry-forward is the first round of a '
      'carried thread';
  END IF;
  IF t.carried_from_thread IS NOT NULL AND NEW.seq = 1 AND NEW.kind <> 'carry_forward' THEN
    RAISE EXCEPTION 'match_research.judgement_rounds: a carried thread starts with its '
      'carry-forward round';
  END IF;
  IF NEW.kind = 'agreement' THEN
    SELECT snapshot_hash INTO current_snapshot FROM match_research.judgement_rounds
     WHERE thread_id = t.id AND snapshot_hash IS NOT NULL ORDER BY seq DESC LIMIT 1;
    IF NEW.content->>'snapshot_hash' IS DISTINCT FROM
       coalesce(current_snapshot, t.initial_snapshot_hash) THEN
      RAISE EXCEPTION 'match_research.judgement_rounds: an agreement names the current snapshot';
    END IF;
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER judgement_threads_guard
  BEFORE INSERT OR UPDATE OR DELETE ON match_research.judgement_threads
  FOR EACH ROW EXECUTE FUNCTION match_research.judgement_threads_guard();
CREATE CONSTRAINT TRIGGER judgement_threads_complete
  AFTER INSERT ON match_research.judgement_threads DEFERRABLE INITIALLY DEFERRED
  FOR EACH ROW EXECUTE FUNCTION match_research.judgement_threads_complete();
CREATE TRIGGER judgement_rounds_guard
  BEFORE INSERT OR UPDATE OR DELETE ON match_research.judgement_rounds
  FOR EACH ROW EXECUTE FUNCTION match_research.judgement_rounds_guard();
CREATE TRIGGER judgement_threads_no_truncate BEFORE TRUNCATE ON match_research.judgement_threads
  FOR EACH STATEMENT EXECUTE FUNCTION match_research.forbid_truncate();
CREATE TRIGGER judgement_rounds_no_truncate BEFORE TRUNCATE ON match_research.judgement_rounds
  FOR EACH STATEMENT EXECUTE FUNCTION match_research.forbid_truncate();

-- retention: judgement activity joins the run's single retention unit
CREATE OR REPLACE FUNCTION match_research.run_last_activity(p_run uuid) RETURNS timestamptz
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog AS $$
  SELECT greatest(
    r.created_at, r.completed_at, r.revealed_at,
    (SELECT max(greatest(v.created_at, v.decided_at))
       FROM match_research.revisions v WHERE v.run_id = r.id),
    (SELECT max(l.at) FROM match_research.usage_ledger l WHERE l.run_id = r.id),
    (SELECT max(t.created_at) FROM match_research.judgement_threads t WHERE t.run_id = r.id),
    (SELECT max(j.created_at) FROM match_research.judgement_rounds j
       JOIN match_research.judgement_threads t ON t.id = j.thread_id WHERE t.run_id = r.id))
  FROM match_research.runs r WHERE r.id = p_run
$$;

DROP FUNCTION match_research.purge_expired(boolean);
-- manual purge (maintenance only; never scheduled): dry run unless p_execute. Candidate
-- runs are locked first and the expired set recomputed under the locks, so a concurrent
-- new round (which locks its run) either commits first and keeps its unit, or waits and
-- is refused once the unit is gone.
CREATE FUNCTION match_research.purge_expired(p_execute boolean DEFAULT false)
RETURNS TABLE (runs bigint, revisions bigint, ledger bigint, threads bigint, rounds bigint,
               executed boolean)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
DECLARE expired uuid[];
BEGIN
  IF p_execute THEN
    PERFORM 1 FROM match_research.runs r WHERE match_research.run_expired(r.id)
      ORDER BY r.id FOR UPDATE;
  END IF;
  SELECT coalesce(array_agg(r.id), '{{}}') INTO expired
    FROM match_research.runs r WHERE match_research.run_expired(r.id);
  runs := cardinality(expired);
  SELECT count(*) INTO revisions FROM match_research.revisions v WHERE v.run_id = ANY (expired);
  SELECT count(*) INTO ledger FROM match_research.usage_ledger l
    WHERE l.run_id = ANY (expired)
       OR (l.run_id IS NULL AND l.at < now() - interval '{RETENTION}');
  SELECT count(*) INTO threads FROM match_research.judgement_threads t
    WHERE t.run_id = ANY (expired);
  SELECT count(*) INTO rounds FROM match_research.judgement_rounds j
    JOIN match_research.judgement_threads t ON t.id = j.thread_id
    WHERE t.run_id = ANY (expired);
  executed := p_execute;
  IF p_execute THEN
    DELETE FROM match_research.judgement_rounds j USING match_research.judgement_threads t
      WHERE t.id = j.thread_id AND t.run_id = ANY (expired);
    DELETE FROM match_research.judgement_threads t WHERE t.run_id = ANY (expired);
    DELETE FROM match_research.usage_ledger l
      WHERE l.run_id = ANY (expired)
         OR (l.run_id IS NULL AND l.at < now() - interval '{RETENTION}');
    DELETE FROM match_research.revisions v WHERE v.run_id = ANY (expired);
    DELETE FROM match_research.runs r WHERE r.id = ANY (expired);
  END IF;
  RETURN NEXT;
END $$;
REVOKE ALL ON FUNCTION match_research.purge_expired(boolean) FROM PUBLIC;
REVOKE ALL ON FUNCTION match_research.run_last_activity(uuid) FROM PUBLIC;

ALTER TABLE match_research.judgement_threads ENABLE ROW LEVEL SECURITY;
ALTER TABLE match_research.judgement_rounds ENABLE ROW LEVEL SECURITY;
"""

ROLE_SQL = rf"""
DO $$
DECLARE r text;
BEGIN
  FOREACH r IN ARRAY ARRAY{list(BROWSER_ROLES)!r}::text[] LOOP
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
      EXECUTE format('REVOKE ALL ON match_research.judgement_threads, '
                     'match_research.judgement_rounds FROM %I', r);
    END IF;
  END LOOP;
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{APP_ROLE}') THEN
    GRANT SELECT, INSERT ON match_research.judgement_threads, match_research.judgement_rounds
      TO {APP_ROLE};
    CREATE POLICY {APP_ROLE}_own_threads ON match_research.judgement_threads TO {APP_ROLE}
      USING (user_id = match_research.current_user_id())
      WITH CHECK (user_id = match_research.current_user_id());
    CREATE POLICY {APP_ROLE}_own_rounds ON match_research.judgement_rounds TO {APP_ROLE}
      USING (EXISTS (SELECT 1 FROM match_research.judgement_threads x WHERE x.id = thread_id))
      WITH CHECK (EXISTS (SELECT 1 FROM match_research.judgement_threads x
                           WHERE x.id = thread_id));
  END IF;
END $$;
"""

REFUSE_IF_DATA = """
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM match_research.judgement_threads)
     OR EXISTS (SELECT 1 FROM match_research.judgement_rounds) THEN
    RAISE EXCEPTION 'match_research holds collaborative judgement data: downgrade refused '
      '(judgement records are never deleted by a schema rollback)';
  END IF;
END $$;
"""

# the app_0013 definitions, restored on downgrade
DOWN = rf"""
DROP TABLE match_research.judgement_rounds;
DROP TABLE match_research.judgement_threads;
DROP FUNCTION match_research.judgement_rounds_guard();
DROP FUNCTION match_research.judgement_threads_complete();
DROP FUNCTION match_research.judgement_threads_guard();
DROP FUNCTION match_research.latest_approved_revision(uuid);
DROP FUNCTION match_research.current_actor();

CREATE OR REPLACE FUNCTION match_research.run_last_activity(p_run uuid) RETURNS timestamptz
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog AS $$
  SELECT greatest(
    r.created_at, r.completed_at, r.revealed_at,
    (SELECT max(greatest(v.created_at, v.decided_at))
       FROM match_research.revisions v WHERE v.run_id = r.id),
    (SELECT max(l.at) FROM match_research.usage_ledger l WHERE l.run_id = r.id))
  FROM match_research.runs r WHERE r.id = p_run
$$;

DROP FUNCTION match_research.purge_expired(boolean);
CREATE FUNCTION match_research.purge_expired(p_execute boolean DEFAULT false)
RETURNS TABLE (runs bigint, revisions bigint, ledger bigint, executed boolean)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
DECLARE expired uuid[];
BEGIN
  SELECT coalesce(array_agg(r.id), '{{}}') INTO expired
    FROM match_research.runs r WHERE match_research.run_expired(r.id);
  runs := cardinality(expired);
  SELECT count(*) INTO revisions FROM match_research.revisions v WHERE v.run_id = ANY (expired);
  SELECT count(*) INTO ledger FROM match_research.usage_ledger l
    WHERE l.run_id = ANY (expired)
       OR (l.run_id IS NULL AND l.at < now() - interval '{RETENTION}');
  executed := p_execute;
  IF p_execute THEN
    DELETE FROM match_research.usage_ledger l
      WHERE l.run_id = ANY (expired)
         OR (l.run_id IS NULL AND l.at < now() - interval '{RETENTION}');
    DELETE FROM match_research.revisions v WHERE v.run_id = ANY (expired);
    DELETE FROM match_research.runs r WHERE r.id = ANY (expired);
  END IF;
  RETURN NEXT;
END $$;
REVOKE ALL ON FUNCTION match_research.purge_expired(boolean) FROM PUBLIC;
REVOKE ALL ON FUNCTION match_research.run_last_activity(uuid) FROM PUBLIC;
"""


def upgrade() -> None:
    op.execute(UP)
    op.execute(ROLE_SQL)


def downgrade() -> None:
    op.execute(REFUSE_IF_DATA)
    op.execute(DOWN)
