"""Shared football research store (Phase 9 CP9.2-C).

Revision ID: app_0013
Revises: app_0012
Create Date: 2026-12-03

Creates the personality-independent schema ``match_research`` (decisions C1-C8,
``docs/architecture/phase9_cp92_research_framework_design.md`` §19-§20):

* ``runs``: one research run; the market-free research input with its fingerprint,
  the baseline, provider metadata and, once terminal, the sealed record and hash;
  ``revealed_at`` once a market comparison follows a sealed, accepted State A or B
  proposal.
* ``revisions``: append-only, hash-chained revisions of an accepted proposal with a
  set-once owner decision.
* ``usage_ledger``: insert-only counts and estimated costs.

PostgreSQL enforces: valid status/outcome/state combinations; the relational columns
agree with the sealed record; one running research per user, assistant and fixture;
running -> terminal exactly once with every finalisation column together; immutable
terminal content (only ``revealed_at`` may be set, once, under the State A/B rules);
revisions only on accepted runs, contiguous, linked to the previous hash (no forks),
labelled correctly relative to the reveal; decisions once, by the run's owner;
insert-only ledger; no TRUNCATE; DELETE only for rows past retention (13 months from
the run's latest activity), whoever deletes. Row-level security limits each runtime
role to the rows of the user named in the transaction setting
``match_research.user_id`` (set by the repository from the authenticated principal).

Roles are created outside migrations; grants apply only if a role exists. No runtime
role may delete or run the purge function. Downgrade refuses while any research data
exists.
"""

from __future__ import annotations

from alembic import op

revision = "app_0013"
down_revision = "app_0012"
branch_labels = None
depends_on = None

APP_ROLE = "diski9_app"
RESEARCH_ROLE = "diski9_research"
BROWSER_ROLES = ("anon", "authenticated")
RETENTION = "13 months"

UP = rf"""
CREATE SCHEMA match_research;
REVOKE ALL ON SCHEMA match_research FROM PUBLIC;

CREATE FUNCTION match_research.current_user_id() RETURNS uuid
LANGUAGE sql STABLE AS $$
  SELECT nullif(current_setting('match_research.user_id', true), '')::uuid
$$;

CREATE TABLE match_research.runs (
  id                  uuid PRIMARY KEY,
  user_id             uuid NOT NULL REFERENCES app.users (id),
  assistant           text NOT NULL CHECK (assistant IN ('lucy')),
  origin              text NOT NULL CHECK (origin IN ('button', 'text', 'voice')),
  fixture_id          bigint NOT NULL,
  kickoff_at          timestamptz NOT NULL,
  as_of               timestamptz NOT NULL,
  baseline_state      char(1) NOT NULL CHECK (baseline_state IN ('A', 'B', 'C')),
  baseline            jsonb NOT NULL CHECK (jsonb_typeof(baseline) = 'object'),
  research_input      jsonb NOT NULL CHECK (jsonb_typeof(research_input) = 'object'),
  input_fingerprint   char(64) NOT NULL CHECK (input_fingerprint ~ '^[0-9a-f]{{64}}$'),
  methodology_version char(16) NOT NULL,
  policy_version      char(16) NOT NULL,
  provider            jsonb NOT NULL CHECK (jsonb_typeof(provider) = 'object'),
  status              text NOT NULL DEFAULT 'running'
                      CHECK (status IN ('running', 'succeeded', 'rejected', 'failed', 'cancelled')),
  outcome_kind        text CHECK (outcome_kind IN ('proposal_accepted', 'qualitative_accepted',
                      'proposal_rejected', 'output_invalid', 'research_failed')),
  record              jsonb,
  record_hash         char(64) CHECK (record_hash ~ '^[0-9a-f]{{64}}$'),
  requested_at        timestamptz NOT NULL,
  completed_at        timestamptz,
  revealed_at         timestamptz,
  created_at          timestamptz NOT NULL DEFAULT now(),
  CHECK (as_of < kickoff_at AND requested_at < kickoff_at),
  -- terminal columns move together
  CHECK ((status = 'running') = (record IS NULL)
     AND (status = 'running') = (record_hash IS NULL)
     AND (status = 'running') = (completed_at IS NULL)
     AND (status = 'running') = (outcome_kind IS NULL)),
  -- valid status / outcome / state combinations
  CHECK (status = 'running'
     OR (status = 'succeeded' AND outcome_kind = 'proposal_accepted'
         AND baseline_state IN ('A', 'B'))
     OR (status = 'succeeded' AND outcome_kind = 'qualitative_accepted' AND baseline_state = 'C')
     OR (status = 'rejected' AND outcome_kind = 'proposal_rejected')
     OR (status = 'failed' AND outcome_kind IN ('output_invalid', 'research_failed'))
     OR (status = 'cancelled' AND outcome_kind = 'research_failed')),
  -- the relational columns agree with the sealed record
  CHECK (record IS NULL OR (
         record->>'run_id' = id::text
     AND record->>'user_id' = user_id::text
     AND record->>'assistant' = assistant
     AND record->>'origin' = origin
     AND (record->>'fixture_id')::bigint = fixture_id
     AND record->>'status' = status
     AND record->>'outcome_kind' = outcome_kind
     AND record->>'input_fingerprint' = input_fingerprint
     AND record->>'methodology_version' = methodology_version
     AND record->>'policy_version' = policy_version
     AND record->'baseline'->>'state' = baseline_state)),
  -- unsupported numbers never appear outside an accepted State A/B proposal
  CHECK (record IS NULL OR outcome_kind = 'proposal_accepted'
     OR baseline_state = 'C' OR jsonb_typeof(record->'proposal') = 'null'),
  CHECK (record IS NULL OR status <> 'failed' AND status <> 'cancelled'
     OR jsonb_array_length(record->'findings') = 0),
  -- market reveal: once, after a sealed, accepted State A or B proposal
  CHECK (revealed_at IS NULL OR (status = 'succeeded' AND outcome_kind = 'proposal_accepted'
     AND baseline_state IN ('A', 'B') AND revealed_at >= completed_at))
);
CREATE UNIQUE INDEX uq_runs_one_running ON match_research.runs (user_id, assistant, fixture_id)
  WHERE status = 'running';
CREATE INDEX ix_runs_user ON match_research.runs (user_id, assistant, created_at DESC);
CREATE INDEX ix_runs_fixture ON match_research.runs (user_id, assistant, fixture_id);
CREATE INDEX ix_runs_created ON match_research.runs (created_at);

CREATE TABLE match_research.revisions (
  id                   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  run_id               uuid NOT NULL REFERENCES match_research.runs (id),
  seq                  integer NOT NULL CHECK (seq >= 1),
  content              jsonb NOT NULL CHECK (jsonb_typeof(content) = 'object'),
  previous_hash        char(64) NOT NULL CHECK (previous_hash ~ '^[0-9a-f]{{64}}$'),
  revision_hash        char(64) NOT NULL CHECK (revision_hash ~ '^[0-9a-f]{{64}}$'),
  revised_after_reveal boolean NOT NULL,
  created_at           timestamptz NOT NULL,
  decision             text CHECK (decision IN ('approved', 'declined')),
  decided_by           uuid REFERENCES app.users (id),
  decided_at           timestamptz,
  UNIQUE (run_id, seq),
  UNIQUE (run_id, previous_hash),
  UNIQUE (revision_hash),
  CHECK ((decision IS NULL) = (decided_by IS NULL) AND (decision IS NULL) = (decided_at IS NULL)),
  CHECK (decided_at IS NULL OR decided_at >= created_at),
  CHECK (content->>'run_id' = run_id::text AND (content->>'seq')::int = seq
     AND (content->>'revised_after_reveal')::boolean = revised_after_reveal)
);

CREATE TABLE match_research.usage_ledger (
  id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  at               timestamptz NOT NULL DEFAULT now(),
  user_id          uuid NOT NULL REFERENCES app.users (id),
  assistant        text NOT NULL CHECK (assistant IN ('lucy')),
  run_id           uuid REFERENCES match_research.runs (id),
  operation        text NOT NULL
                   CHECK (operation IN ('research', 'lookup', 'conversation', 'stt', 'tts',
                                        'media')),
  provider         text NOT NULL,
  model            text NOT NULL,
  units            jsonb NOT NULL CHECK (jsonb_typeof(units) = 'object'),
  estimated_usd    numeric(10, 6) NOT NULL CHECK (estimated_usd >= 0),
  safety_factor    numeric(4, 2) NOT NULL CHECK (safety_factor >= 1),
  cap_relevant_usd numeric(10, 6) NOT NULL CHECK (cap_relevant_usd >= 0),
  basis            text NOT NULL CHECK (basis IN ('estimated', 'plan_covered'))
);
CREATE INDEX ix_ledger_user ON match_research.usage_ledger (user_id, at);
CREATE INDEX ix_ledger_at ON match_research.usage_ledger (at);
CREATE INDEX ix_ledger_run ON match_research.usage_ledger (run_id);

-- retention: a run's chain (run, revisions, ledger rows) expires as one unit, measured
-- from its latest activity, so a purge never breaks a retained revision chain
CREATE FUNCTION match_research.run_last_activity(p_run uuid) RETURNS timestamptz
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog AS $$
  SELECT greatest(
    r.created_at, r.completed_at, r.revealed_at,
    (SELECT max(greatest(v.created_at, v.decided_at))
       FROM match_research.revisions v WHERE v.run_id = r.id),
    (SELECT max(l.at) FROM match_research.usage_ledger l WHERE l.run_id = r.id))
  FROM match_research.runs r WHERE r.id = p_run
$$;

CREATE FUNCTION match_research.run_expired(p_run uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog AS $$
  SELECT coalesce(match_research.run_last_activity(p_run)
                  < now() - interval '{RETENTION}', false)
$$;

CREATE FUNCTION match_research.forbid_truncate() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'match_research.%: TRUNCATE is not allowed', TG_TABLE_NAME;
END $$;

CREATE FUNCTION match_research.runs_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'INSERT' THEN
    IF NEW.status <> 'running' OR NEW.revealed_at IS NOT NULL THEN
      RAISE EXCEPTION 'match_research.runs: a research run starts as running';
    END IF;
    RETURN NEW;
  ELSIF TG_OP = 'DELETE' THEN
    IF NOT match_research.run_expired(OLD.id) THEN
      RAISE EXCEPTION 'match_research.runs: run % is within its retention period', OLD.id;
    END IF;
    RETURN OLD;
  END IF;
  -- UPDATE
  IF OLD.status = 'running' THEN
    IF NEW.status = 'running' THEN
      RAISE EXCEPTION 'match_research.runs: a running run can only become terminal';
    END IF;
    IF (to_jsonb(NEW) - ARRAY['status', 'outcome_kind', 'record', 'record_hash',
                              'completed_at'])
       IS DISTINCT FROM
       (to_jsonb(OLD) - ARRAY['status', 'outcome_kind', 'record', 'record_hash',
                              'completed_at']) THEN
      RAISE EXCEPTION 'match_research.runs: only the finalisation columns can change';
    END IF;
    RETURN NEW;
  END IF;
  IF (to_jsonb(NEW) - 'revealed_at') IS DISTINCT FROM (to_jsonb(OLD) - 'revealed_at') THEN
    RAISE EXCEPTION 'match_research.runs: a terminal research record cannot be modified';
  END IF;
  IF OLD.revealed_at IS NOT NULL AND NEW.revealed_at IS DISTINCT FROM OLD.revealed_at THEN
    RAISE EXCEPTION 'match_research.runs: the market reveal is recorded once';
  END IF;
  RETURN NEW;
END $$;

CREATE FUNCTION match_research.revisions_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE r match_research.runs%ROWTYPE; prev char(64); expected int;
BEGIN
  IF TG_OP = 'DELETE' THEN
    IF NOT match_research.run_expired(OLD.run_id) THEN
      RAISE EXCEPTION 'match_research.revisions: revision of run % is within retention',
        OLD.run_id;
    END IF;
    RETURN OLD;
  END IF;
  -- serialise against a concurrent reveal or revision of the same run
  SELECT * INTO r FROM match_research.runs WHERE id = NEW.run_id FOR SHARE;
  IF TG_OP = 'INSERT' THEN
    IF r.status IS DISTINCT FROM 'succeeded' OR r.outcome_kind <> 'proposal_accepted' THEN
      RAISE EXCEPTION 'match_research.revisions: only a sealed, accepted proposal is revised';
    END IF;
    IF NEW.decision IS NOT NULL THEN
      RAISE EXCEPTION 'match_research.revisions: a new revision has no decision';
    END IF;
    SELECT coalesce(max(seq), 0) + 1 INTO expected
      FROM match_research.revisions WHERE run_id = NEW.run_id;
    IF NEW.seq <> expected THEN
      RAISE EXCEPTION 'match_research.revisions: expected revision % of run %, got %',
        expected, NEW.run_id, NEW.seq;
    END IF;
    IF NEW.seq = 1 THEN
      prev := r.record_hash;
    ELSE
      SELECT revision_hash INTO prev FROM match_research.revisions
        WHERE run_id = NEW.run_id AND seq = NEW.seq - 1;
    END IF;
    IF NEW.previous_hash <> prev THEN
      RAISE EXCEPTION 'match_research.revisions: revision is not linked to its predecessor';
    END IF;
    IF NEW.revised_after_reveal <> (r.revealed_at IS NOT NULL) THEN
      RAISE EXCEPTION 'match_research.revisions: revised_after_reveal does not match the run';
    END IF;
    RETURN NEW;
  END IF;
  -- UPDATE: only the decision, once, by the run's owner
  IF OLD.decision IS NOT NULL THEN
    RAISE EXCEPTION 'match_research.revisions: revision % was already decided', OLD.seq;
  END IF;
  IF (to_jsonb(NEW) - ARRAY['decision', 'decided_by', 'decided_at'])
     IS DISTINCT FROM (to_jsonb(OLD) - ARRAY['decision', 'decided_by', 'decided_at']) THEN
    RAISE EXCEPTION 'match_research.revisions: an existing revision cannot be modified';
  END IF;
  IF NEW.decided_by IS DISTINCT FROM r.user_id THEN
    RAISE EXCEPTION 'match_research.revisions: only the owner of the research run decides';
  END IF;
  RETURN NEW;
END $$;

CREATE FUNCTION match_research.ledger_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'UPDATE' THEN
    RAISE EXCEPTION 'match_research.usage_ledger: rows are insert-only';
  END IF;
  IF OLD.at >= now() - interval '{RETENTION}'
     OR (OLD.run_id IS NOT NULL AND NOT match_research.run_expired(OLD.run_id)) THEN
    RAISE EXCEPTION 'match_research.usage_ledger: row % is within retention', OLD.id;
  END IF;
  RETURN OLD;
END $$;

CREATE TRIGGER runs_guard BEFORE INSERT OR UPDATE OR DELETE ON match_research.runs
  FOR EACH ROW EXECUTE FUNCTION match_research.runs_guard();
CREATE TRIGGER revisions_guard BEFORE INSERT OR UPDATE OR DELETE ON match_research.revisions
  FOR EACH ROW EXECUTE FUNCTION match_research.revisions_guard();
CREATE TRIGGER ledger_guard BEFORE UPDATE OR DELETE ON match_research.usage_ledger
  FOR EACH ROW EXECUTE FUNCTION match_research.ledger_guard();
CREATE TRIGGER runs_no_truncate BEFORE TRUNCATE ON match_research.runs
  FOR EACH STATEMENT EXECUTE FUNCTION match_research.forbid_truncate();
CREATE TRIGGER revisions_no_truncate BEFORE TRUNCATE ON match_research.revisions
  FOR EACH STATEMENT EXECUTE FUNCTION match_research.forbid_truncate();
CREATE TRIGGER ledger_no_truncate BEFORE TRUNCATE ON match_research.usage_ledger
  FOR EACH STATEMENT EXECUTE FUNCTION match_research.forbid_truncate();

-- manual purge (maintenance only; never scheduled): dry run unless p_execute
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

-- row-level security: each runtime role sees only the authenticated user's rows;
-- the schema owner (migrations, maintenance, SECURITY DEFINER purge) is not subject
ALTER TABLE match_research.runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE match_research.revisions ENABLE ROW LEVEL SECURITY;
ALTER TABLE match_research.usage_ledger ENABLE ROW LEVEL SECURITY;
"""

ROLE_SQL = rf"""
DO $$
DECLARE r text;
BEGIN
  FOREACH r IN ARRAY ARRAY{list(BROWSER_ROLES)!r}::text[] LOOP
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
      EXECUTE format('REVOKE ALL ON SCHEMA match_research FROM %I', r);
      EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA match_research FROM %I', r);
      EXECUTE format('REVOKE ALL ON ALL FUNCTIONS IN SCHEMA match_research FROM %I', r);
    END IF;
  END LOOP;
  FOREACH r IN ARRAY ARRAY['{APP_ROLE}', '{RESEARCH_ROLE}']::text[] LOOP
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
      EXECUTE format('GRANT USAGE ON SCHEMA match_research TO %I', r);
      EXECUTE format('GRANT SELECT ON match_research.runs, match_research.revisions TO %I', r);
      EXECUTE format('CREATE POLICY %I ON match_research.runs TO %I '
        'USING (user_id = match_research.current_user_id()) '
        'WITH CHECK (user_id = match_research.current_user_id())', r || '_own_runs', r);
      EXECUTE format('CREATE POLICY %I ON match_research.revisions TO %I '
        'USING (EXISTS (SELECT 1 FROM match_research.runs x WHERE x.id = run_id)) '
        'WITH CHECK (EXISTS (SELECT 1 FROM match_research.runs x WHERE x.id = run_id))',
        r || '_own_revisions', r);
      EXECUTE format('CREATE POLICY %I ON match_research.usage_ledger TO %I '
        'USING (user_id = match_research.current_user_id()) '
        'WITH CHECK (user_id = match_research.current_user_id())', r || '_own_ledger', r);
    END IF;
  END LOOP;
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{APP_ROLE}') THEN
    -- web: a user's own revisions and decisions, and the market-reveal mark
    GRANT INSERT ON match_research.revisions TO {APP_ROLE};
    GRANT UPDATE (decision, decided_by, decided_at) ON match_research.revisions TO {APP_ROLE};
    GRANT UPDATE (revealed_at) ON match_research.runs TO {APP_ROLE};
  END IF;
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{RESEARCH_ROLE}') THEN
    -- worker: runs, assistant-proposed revisions and usage
    GRANT INSERT ON match_research.runs, match_research.revisions,
      match_research.usage_ledger TO {RESEARCH_ROLE};
    GRANT UPDATE (status, outcome_kind, record, record_hash, completed_at)
      ON match_research.runs TO {RESEARCH_ROLE};
    GRANT SELECT ON match_research.usage_ledger TO {RESEARCH_ROLE};
  END IF;
END $$;
"""

REFUSE_IF_DATA = """
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM match_research.runs)
     OR EXISTS (SELECT 1 FROM match_research.revisions)
     OR EXISTS (SELECT 1 FROM match_research.usage_ledger) THEN
    RAISE EXCEPTION 'match_research holds research data: downgrade refused '
      '(research records are never deleted by a schema rollback)';
  END IF;
END $$;
"""


def upgrade() -> None:
    op.execute(UP)
    op.execute(ROLE_SQL)


def downgrade() -> None:
    op.execute(REFUSE_IF_DATA)
    op.execute("DROP SCHEMA match_research CASCADE")
