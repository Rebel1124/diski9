"""Celebration acknowledgements (Phase 8 CP6.1).

Revision ID: app_0011
Revises: app_0010
Create Date: 2026-12-01

One small table, ``app.celebration_acks``: per participant and stream, what that
participant has already been congratulated on. Achievements themselves are never stored
here (they stay calculated from the authoritative published results by the existing
services); a row only records acknowledgements, so it can never override a result.

* ``points_rounds``: rounds whose championship-points celebration was acknowledged.
* ``badges``: ``{round_id: [badge, ...]}``: badge awards acknowledged per round (a
  round awards each badge type at most once, so a (round, badge) pair identifies one
  badge).
* ``level``: the highest level acknowledged.
* ``milestones``: ``{championship_id: n}``: the number of milestones acknowledged in
  that championship (1 = Milestone I, ... ; the championship's own definition).
* ``baseline_pending``: set only for rows written by this migration, for accounts that
  already existed. The service replaces it, silently, with the participant's current
  state at its first evaluation, so nothing earned before CP6 is celebrated. An
  account created later has no row: an empty acknowledgement, and it cannot have
  earned anything before it existed.

The service only ever merges (set union, maximum) under a row lock, so acknowledged
state never decreases. ``ON DELETE CASCADE`` follows ``app.users`` like every other
participant-owned table; soft-deleted accounts cannot sign in, so their rows are never
read. Downgrade drops the table: only acknowledgement state is lost, and a later
upgrade re-baselines every existing account silently (no historical celebrations).
"""

from __future__ import annotations

from alembic import op

revision = "app_0011"
down_revision = "app_0010"
branch_labels = None
depends_on = None

APP_ROLE = "diski9_app"

UP = f"""
CREATE TABLE app.celebration_acks (
  user_id           uuid NOT NULL REFERENCES app.users (id) ON DELETE CASCADE,
  stream            text NOT NULL CHECK (stream IN ('development', 'beta', 'official')),
  baseline_pending  boolean NOT NULL DEFAULT false,
  points_rounds     uuid[] NOT NULL DEFAULT '{{}}',
  badges            jsonb NOT NULL DEFAULT '{{}}'::jsonb CHECK (jsonb_typeof(badges) = 'object'),
  level             text NOT NULL DEFAULT 'Beginner'
                    CHECK (level IN ('Beginner', 'Semi-Pro', 'Pro')),
  milestones        jsonb NOT NULL DEFAULT '{{}}'::jsonb
                    CHECK (jsonb_typeof(milestones) = 'object'),
  updated_at        timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, stream)
);

-- existing accounts: a silent baseline at their first evaluation (no historical celebration)
INSERT INTO app.celebration_acks (user_id, stream, baseline_pending)
SELECT u.id, s.stream, true
  FROM app.users u CROSS JOIN (VALUES ('development'), ('beta'), ('official')) AS s (stream)
 WHERE u.status <> 'deleted';

ALTER TABLE app.celebration_acks ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON app.celebration_acks FROM PUBLIC;
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{APP_ROLE}') THEN
    GRANT SELECT, INSERT, UPDATE ON app.celebration_acks TO {APP_ROLE};
    CREATE POLICY runtime_access ON app.celebration_acks TO {APP_ROLE}
      USING (true) WITH CHECK (true);
  END IF;
END $$;
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute("DROP TABLE app.celebration_acks")
