"""Lucy Your View applications and the shared current proposal (CP9.7 Stage 2c+).

Revision ID: app_0016
Revises: app_0015
Create Date: 2026-12-13

Authority: CP9.7 Stage 1 addendum B.1-B.4 (K-1, T-1, T-2, T-5) and Stage 2c decision D-1
(P9-CP97-2C-D1). Adds to schema ``match_research``:

* ``your_view_applications``: the durable, insert-only record of each successful
  application of a Lucy proposal to the owner's live Your View (B.1). It records what the
  owner authorised and what was written: the source (original research, approved
  revision or collaborative judgement) and its integrity hash, the selected slots with
  their before and after values, the preserved Section D values, the Your View versions,
  the live baseline identity, the preview hash, the acknowledgements and the approval
  nonce (UNIQUE: the durable idempotency key). Numbers and identifiers only: no notes,
  no conversation text and no research content.
* ``your_view_proposals``: the shared, mutable pointer to the owner's **current**
  proposal per match (D-1, T-2). One row per owner and match: the current nonce, a
  generation that only increases, a status (open, cancelled, consumed) and an expiry set
  from the database clock (600 s, the confirmation lifetime). Every web worker reads the
  same row, so a superseded, cancelled, consumed or expired proposal cannot be applied in
  any worker, and a restart cannot resurrect one. It is not history: the application
  record above is.

PostgreSQL enforces:

* applications: no UPDATE, no TRUNCATE; DELETE only for a run past retention (the
  ``judgement_rounds_guard`` pattern). A ``BEFORE INSERT`` trigger sets ``created_at`` from
  the database clock, requires the transaction's trusted owner, checks the run belongs
  to that owner and is sealed, checks the source identity against the stored research
  (the run's record hash, an approved revision's hash, or a thread of that run), and
  recomputes ``record_hash`` from the canonical row content;
* proposals: ``expires_at`` comes from the database clock when a nonce is first stored;
  a nonce's expiry cannot be extended; a cancelled or consumed nonce cannot reopen; a new
  nonce must raise the generation;
* row-level security per user (``match_research.user_id``) on both tables.

Grants: the web role ``diski9_app`` may SELECT and INSERT applications, and SELECT,
INSERT and UPDATE proposals. Browser roles and the research worker role get nothing.

Retention (T-5): an application belongs to its run's existing 13-month retention unit and
does **not** extend it (``run_last_activity`` is unchanged). ``purge_expired`` deletes
applications before their runs, and also proposal pointers that expired more than a day
earlier (deleting a pointer never makes anything appliable: no pointer means no current
proposal). Applications are part of the CP9.10 account-erasure unit.

Downgrade refuses while any application exists; proposal pointers are short-lived and
are dropped.
"""

from __future__ import annotations

from alembic import op

revision = "app_0016"
down_revision = "app_0015"
branch_labels = None
depends_on = None

APP_ROLE = "diski9_app"
NO_ACCESS = ("anon", "authenticated", "diski9_research")
RETENTION = "13 months"
PROPOSAL_TTL = "600 seconds"
H64 = "~ '^[0-9a-f]{64}$'"

UP = rf"""
CREATE TABLE match_research.your_view_applications (
  id                               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  user_id                          uuid NOT NULL REFERENCES app.users (id),
  fixture_id                       bigint NOT NULL,
  context_kind                     text NOT NULL CHECK (context_kind = 'live'),
  source_kind                      text NOT NULL
                                   CHECK (source_kind IN ('research', 'revision', 'judgement')),
  run_id                           uuid NOT NULL REFERENCES match_research.runs (id),
  revision_seq                     integer CHECK (revision_seq >= 1),
  thread_id                        uuid REFERENCES match_research.judgement_threads (id),
  source_hash                      char(64) NOT NULL CHECK (source_hash {H64}),
  superseded_original_acknowledged boolean NOT NULL,
  exceptional_acknowledged         boolean NOT NULL,
  slots                            jsonb NOT NULL,
  version_before                   integer NOT NULL CHECK (version_before >= 0),
  version_after                    integer NOT NULL,
  baseline_state                   text NOT NULL CHECK (baseline_state IN ('A', 'B')),
  baseline_stamp                   text NOT NULL CHECK (length(baseline_stamp) BETWEEN 1 AND 200),
  baseline_params                  text CHECK (length(baseline_params) <= 128),
  preview_hash                     char(64) NOT NULL CHECK (preview_hash {H64}),
  nonce                            char(32) NOT NULL UNIQUE CHECK (nonce ~ '^[0-9a-f]{{32}}$'),
  outcome                          text NOT NULL CHECK (outcome = 'applied'),
  created_at                       timestamptz NOT NULL DEFAULT now(),
  record_hash                      char(64) NOT NULL CHECK (record_hash {H64}),
  CHECK (version_after > version_before),
  CHECK ((source_kind = 'revision') = (revision_seq IS NOT NULL)
         OR source_kind = 'judgement'),
  CHECK ((source_kind = 'judgement') = (thread_id IS NOT NULL)),
  CHECK (jsonb_typeof(slots -> 'selected') = 'array'
         AND jsonb_array_length(slots -> 'selected') >= 1
         AND slots -> 'section_d_unchanged' = 'true'::jsonb
         AND jsonb_typeof(slots -> 'section_d') = 'object')
);
CREATE INDEX your_view_applications_run ON match_research.your_view_applications (run_id);
CREATE INDEX your_view_applications_owner_fixture
  ON match_research.your_view_applications (user_id, fixture_id, created_at);

-- the canonical content an application's record_hash covers (the application computes
-- the same text: diski9.backend.repositories.your_view_approvals.canonical)
CREATE FUNCTION match_research.your_view_application_canonical(
  a match_research.your_view_applications) RETURNS text
LANGUAGE sql IMMUTABLE AS $$
  SELECT concat_ws(E'\n',
    'your_view.application/1',
    a.user_id::text, a.fixture_id::text, a.context_kind, a.source_kind, a.run_id::text,
    coalesce(a.revision_seq::text, ''), coalesce(a.thread_id::text, ''), a.source_hash,
    CASE WHEN a.superseded_original_acknowledged THEN 'true' ELSE 'false' END,
    CASE WHEN a.exceptional_acknowledged THEN 'true' ELSE 'false' END,
    coalesce((SELECT string_agg(concat_ws(':', e ->> 'category', e ->> 'side',
                                          e ->> 'before', e ->> 'after'), ';' ORDER BY o)
                FROM jsonb_array_elements(a.slots -> 'selected') WITH ORDINALITY AS x (e, o)),
             ''),
    coalesce(a.slots -> 'section_d' ->> 'home', ''),
    coalesce(a.slots -> 'section_d' ->> 'away', ''),
    a.version_before::text, a.version_after::text,
    a.baseline_state, a.baseline_stamp, coalesce(a.baseline_params, ''),
    a.preview_hash, a.nonce, a.outcome)
$$;

CREATE FUNCTION match_research.your_view_applications_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE r match_research.runs%ROWTYPE; ok boolean;
BEGIN
  IF TG_OP = 'DELETE' THEN
    IF NOT match_research.run_expired(OLD.run_id) THEN
      RAISE EXCEPTION 'match_research.your_view_applications: application % is within retention',
        OLD.id;
    END IF;
    RETURN OLD;
  END IF;
  IF TG_OP = 'UPDATE' THEN
    RAISE EXCEPTION 'match_research.your_view_applications: applications are insert-only';
  END IF;
  IF match_research.current_user_id() IS NULL
     OR NEW.user_id IS DISTINCT FROM match_research.current_user_id() THEN
    RAISE EXCEPTION 'match_research.your_view_applications: the trusted owner records it';
  END IF;
  SELECT * INTO r FROM match_research.runs WHERE id = NEW.run_id;
  IF NOT FOUND OR r.user_id <> NEW.user_id THEN
    RAISE EXCEPTION 'match_research.your_view_applications: the source belongs to the owner';
  END IF;
  IF r.status <> 'succeeded' OR r.record_hash IS NULL THEN
    RAISE EXCEPTION 'match_research.your_view_applications: only sealed, accepted research';
  END IF;
  IF NEW.source_kind = 'research' THEN
    ok := NEW.source_hash = r.record_hash AND NEW.revision_seq IS NULL;
  ELSIF NEW.source_kind = 'revision' THEN
    SELECT EXISTS (SELECT 1 FROM match_research.revisions v
                    WHERE v.run_id = NEW.run_id AND v.seq = NEW.revision_seq
                      AND v.decision = 'approved' AND v.revision_hash = NEW.source_hash)
      INTO ok;
  ELSE
    SELECT EXISTS (SELECT 1 FROM match_research.judgement_threads t
                    WHERE t.id = NEW.thread_id AND t.run_id = NEW.run_id) INTO ok;
  END IF;
  IF NOT coalesce(ok, false) THEN
    RAISE EXCEPTION 'match_research.your_view_applications: source identity does not match';
  END IF;
  NEW.created_at := now();
  IF NEW.record_hash IS DISTINCT FROM encode(sha256(convert_to(
       match_research.your_view_application_canonical(NEW), 'UTF8')), 'hex') THEN
    RAISE EXCEPTION 'match_research.your_view_applications: record_hash does not match';
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER your_view_applications_guard
  BEFORE INSERT OR UPDATE OR DELETE ON match_research.your_view_applications
  FOR EACH ROW EXECUTE FUNCTION match_research.your_view_applications_guard();
CREATE TRIGGER your_view_applications_no_truncate
  BEFORE TRUNCATE ON match_research.your_view_applications
  FOR EACH STATEMENT EXECUTE FUNCTION match_research.forbid_truncate();

CREATE TABLE match_research.your_view_proposals (
  user_id      uuid NOT NULL REFERENCES app.users (id),
  fixture_id   bigint NOT NULL,
  context_kind text NOT NULL CHECK (context_kind = 'live'),
  nonce        char(32) NOT NULL CHECK (nonce ~ '^[0-9a-f]{{32}}$'),
  generation   bigint NOT NULL CHECK (generation >= 1),
  status       text NOT NULL CHECK (status IN ('open', 'cancelled', 'consumed')),
  expires_at   timestamptz NOT NULL,
  updated_at   timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, fixture_id, context_kind)
);
CREATE INDEX your_view_proposals_expiry ON match_research.your_view_proposals (expires_at);

CREATE FUNCTION match_research.your_view_proposals_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  NEW.updated_at := now();
  IF TG_OP = 'INSERT' THEN
    NEW.expires_at := now() + interval '{PROPOSAL_TTL}';
    IF NEW.status <> 'open' THEN
      RAISE EXCEPTION 'match_research.your_view_proposals: a new proposal is open';
    END IF;
    RETURN NEW;
  END IF;
  IF NEW.user_id <> OLD.user_id OR NEW.fixture_id <> OLD.fixture_id
     OR NEW.context_kind <> OLD.context_kind THEN
    RAISE EXCEPTION 'match_research.your_view_proposals: the owner and match are fixed';
  END IF;
  IF NEW.nonce = OLD.nonce THEN
    IF NEW.generation <> OLD.generation OR NEW.expires_at <> OLD.expires_at THEN
      RAISE EXCEPTION 'match_research.your_view_proposals: a proposal keeps its generation '
        'and expiry';
    END IF;
    IF OLD.status <> 'open' AND NEW.status <> OLD.status THEN
      RAISE EXCEPTION 'match_research.your_view_proposals: a % proposal cannot change',
        OLD.status;
    END IF;
  ELSE
    IF NEW.generation <= OLD.generation THEN
      RAISE EXCEPTION 'match_research.your_view_proposals: a new proposal raises the generation';
    END IF;
    IF NEW.status <> 'open' THEN
      RAISE EXCEPTION 'match_research.your_view_proposals: a new proposal is open';
    END IF;
    NEW.expires_at := now() + interval '{PROPOSAL_TTL}';
  END IF;
  RETURN NEW;
END $$;

CREATE TRIGGER your_view_proposals_guard
  BEFORE INSERT OR UPDATE ON match_research.your_view_proposals
  FOR EACH ROW EXECUTE FUNCTION match_research.your_view_proposals_guard();

DROP FUNCTION match_research.purge_expired(boolean);
-- manual purge (maintenance only; never scheduled): dry run unless p_execute. Candidate
-- runs are locked first and the expired set recomputed under the locks. Applications are
-- deleted before their runs (no cascades); stale proposal pointers are removed too.
CREATE FUNCTION match_research.purge_expired(p_execute boolean DEFAULT false)
RETURNS TABLE (runs bigint, revisions bigint, ledger bigint, threads bigint, rounds bigint,
               applications bigint, proposals bigint, executed boolean)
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
  SELECT count(*) INTO applications FROM match_research.your_view_applications a
    WHERE a.run_id = ANY (expired);
  SELECT count(*) INTO proposals FROM match_research.your_view_proposals p
    WHERE p.expires_at < now() - interval '1 day';
  executed := p_execute;
  IF p_execute THEN
    DELETE FROM match_research.your_view_applications a WHERE a.run_id = ANY (expired);
    DELETE FROM match_research.your_view_proposals p
      WHERE p.expires_at < now() - interval '1 day';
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
REVOKE ALL ON FUNCTION match_research.your_view_application_canonical(
  match_research.your_view_applications) FROM PUBLIC;

ALTER TABLE match_research.your_view_applications ENABLE ROW LEVEL SECURITY;
ALTER TABLE match_research.your_view_proposals ENABLE ROW LEVEL SECURITY;
"""

ROLE_SQL = rf"""
DO $$
DECLARE r text;
BEGIN
  FOREACH r IN ARRAY ARRAY{list(NO_ACCESS)!r}::text[] LOOP
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
      EXECUTE format('REVOKE ALL ON match_research.your_view_applications, '
                     'match_research.your_view_proposals FROM %I', r);
    END IF;
  END LOOP;
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{APP_ROLE}') THEN
    GRANT SELECT, INSERT ON match_research.your_view_applications TO {APP_ROLE};
    GRANT SELECT, INSERT, UPDATE ON match_research.your_view_proposals TO {APP_ROLE};
    GRANT EXECUTE ON FUNCTION match_research.your_view_application_canonical(
      match_research.your_view_applications) TO {APP_ROLE};
    CREATE POLICY {APP_ROLE}_own_applications ON match_research.your_view_applications
      TO {APP_ROLE}
      USING (user_id = match_research.current_user_id())
      WITH CHECK (user_id = match_research.current_user_id());
    CREATE POLICY {APP_ROLE}_own_proposals ON match_research.your_view_proposals
      TO {APP_ROLE}
      USING (user_id = match_research.current_user_id())
      WITH CHECK (user_id = match_research.current_user_id());
  END IF;
END $$;
"""

REFUSE_IF_DATA = """
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM match_research.your_view_applications) THEN
    RAISE EXCEPTION 'match_research holds Your View application records: downgrade refused '
      '(approval records are never deleted by a schema rollback)';
  END IF;
END $$;
"""

# the app_0014 purge, restored on downgrade
DOWN = rf"""
DROP TABLE match_research.your_view_proposals;
DROP FUNCTION match_research.your_view_proposals_guard();
DROP FUNCTION match_research.your_view_application_canonical(
  match_research.your_view_applications);
DROP TABLE match_research.your_view_applications;
DROP FUNCTION match_research.your_view_applications_guard();

DROP FUNCTION match_research.purge_expired(boolean);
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
"""


def upgrade() -> None:
    op.execute(UP)
    op.execute(ROLE_SQL)


def downgrade() -> None:
    op.execute(REFUSE_IF_DATA)
    op.execute(DOWN)
