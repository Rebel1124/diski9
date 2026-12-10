"""Lucy weekly conversation history (Phase 9 CP9.6-F, decision P9-CP96-WEEKLY, D-3a).

Revision ID: app_0015
Revises: app_0014
Create Date: 2026-12-10

Adds ``match_research.conversation_turns``: the owner's **text** conversation with Lucy,
one thread per match, kept for the current research week only. The research week is the
application's existing definition (``challenge.home.research_week``): Monday 00:00 SAST
to the following Monday 00:00 SAST (South Africa has no daylight saving time).

PostgreSQL enforces:

* every row's ``week_start`` is a Monday 00:00 SAST, and a row can only be inserted into
  the **current** research week (``current_research_week_start()``, database clock), so a
  turn completing after the boundary starts the new week's thread;
* insert-only for the web role (no UPDATE, DELETE or TRUNCATE grants);
* row-level security per user (``match_research.user_id``) **and** per week: a previous
  week's turns are invisible from the boundary on, even before the cleanup has run;
* cleanup ``purge_expired_conversations()`` deletes only conversation turns older than the
  current week. It touches no other table: research runs, revisions, judgement threads and
  rounds (recorded agreements), ledgers, Your View, selections and portfolios keep their
  own retention. The reset does not depend on any fixture refresh.

No audio is ever stored (text only; voice transcripts may join later, CP9.8). Owner Lucy
only; not used for Jenkins without a separate decision. Downgrade drops the table (the
records are a one-week convenience by design).
"""

from __future__ import annotations

from alembic import op

revision = "app_0015"
down_revision = "app_0014"
branch_labels = None
depends_on = None

APP_ROLE = "diski9_app"
BROWSER_ROLES = ("anon", "authenticated", "diski9_research")
TZ = "Africa/Johannesburg"

UP = rf"""
CREATE FUNCTION match_research.research_week_start(t timestamptz) RETURNS timestamptz
LANGUAGE sql IMMUTABLE AS $$
  SELECT date_trunc('week', t AT TIME ZONE '{TZ}') AT TIME ZONE '{TZ}'
$$;

CREATE FUNCTION match_research.current_research_week_start() RETURNS timestamptz
LANGUAGE sql STABLE AS $$
  SELECT match_research.research_week_start(now())
$$;

CREATE TABLE match_research.conversation_turns (
  id           bigserial PRIMARY KEY,
  user_id      uuid NOT NULL REFERENCES app.users (id),
  assistant    text NOT NULL CHECK (assistant IN ('lucy')),
  fixture_id   bigint NOT NULL,
  week_start   timestamptz NOT NULL DEFAULT match_research.current_research_week_start(),
  seq          integer NOT NULL CHECK (seq >= 1),
  role         text NOT NULL CHECK (role IN ('owner', 'lucy', 'notice')),
  body         text NOT NULL CHECK (length(body) BETWEEN 1 AND 8000),
  checked      jsonb NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(checked) = 'array'),
  status       text CHECK (status IS NULL OR status IN ('refused', 'failed')),
  created_at   timestamptz NOT NULL DEFAULT now(),
  CHECK (week_start = match_research.research_week_start(week_start)),
  UNIQUE (user_id, assistant, fixture_id, week_start, seq)
);
CREATE INDEX ix_conversation_turns_owner_week
  ON match_research.conversation_turns (user_id, assistant, week_start);

CREATE FUNCTION match_research.conversation_turn_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.week_start <> match_research.current_research_week_start() THEN
    RAISE EXCEPTION 'match_research.conversation_turns: only the current research week';
  END IF;
  IF NEW.user_id IS DISTINCT FROM match_research.current_user_id() THEN
    RAISE EXCEPTION 'match_research.conversation_turns: a turn belongs to the session user';
  END IF;
  NEW.created_at := now();
  RETURN NEW;
END $$;
CREATE TRIGGER conversation_turn_guard BEFORE INSERT ON match_research.conversation_turns
  FOR EACH ROW EXECUTE FUNCTION match_research.conversation_turn_guard();

CREATE FUNCTION match_research.purge_expired_conversations() RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, match_research AS $$
DECLARE n bigint;
BEGIN
  DELETE FROM match_research.conversation_turns
   WHERE week_start < match_research.current_research_week_start();
  GET DIAGNOSTICS n = ROW_COUNT;
  RETURN n;
END $$;
REVOKE ALL ON FUNCTION match_research.purge_expired_conversations() FROM PUBLIC;

ALTER TABLE match_research.conversation_turns ENABLE ROW LEVEL SECURITY;
"""

ROLE_SQL = rf"""
DO $$
DECLARE r text;
BEGIN
  FOREACH r IN ARRAY ARRAY{list(BROWSER_ROLES)!r}::text[] LOOP
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
      EXECUTE format('REVOKE ALL ON match_research.conversation_turns FROM %I', r);
    END IF;
  END LOOP;
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{APP_ROLE}') THEN
    GRANT SELECT, INSERT ON match_research.conversation_turns TO {APP_ROLE};
    GRANT USAGE ON SEQUENCE match_research.conversation_turns_id_seq TO {APP_ROLE};
    GRANT EXECUTE ON FUNCTION match_research.purge_expired_conversations() TO {APP_ROLE};
    CREATE POLICY {APP_ROLE}_own_current_week ON match_research.conversation_turns
      TO {APP_ROLE}
      USING (user_id = match_research.current_user_id()
             AND week_start = match_research.current_research_week_start())
      WITH CHECK (user_id = match_research.current_user_id()
                  AND week_start = match_research.current_research_week_start());
  END IF;
END $$;
"""

DOWN = """
DROP TABLE match_research.conversation_turns;
DROP FUNCTION match_research.purge_expired_conversations();
DROP FUNCTION match_research.conversation_turn_guard();
DROP FUNCTION match_research.current_research_week_start();
DROP FUNCTION match_research.research_week_start(timestamptz);
"""


def upgrade() -> None:
    op.execute(UP)
    op.execute(ROLE_SQL)


def downgrade() -> None:
    op.execute(DOWN)
