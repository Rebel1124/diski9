"""Phase 8 Option 1B: append-only fixture versions (owner-approved, register P8-OPT1B)

Revision ID: 0005
Revises: 0004

Additive and non-destructive: one new table, its index, two immutability triggers and
two recording triggers on ``fixtures``. No existing row is changed.

Recording: every fixture insert, and every update that changes the provider content
(``content_hash``), writes one version row *inside the same statement* (SQLite
triggers), so a fixture can never change without its version and a failed version
write fails the fixture write. Routine retrievals with unchanged content write
nothing (``store_fixtures`` skips them, and the update trigger requires a changed hash).

Initialisation (truthful, nothing fabricated): one row per existing fixture describing
its *current* details and from when the stored row has held them:

* never changed since first stored (``updated_at <= first_seen_at``):
  ``migration_unchanged`` at ``first_seen_at`` - the row has not been rewritten since
  before any odds for it could be stored, so these details held throughout;
* changed at least once: ``migration_changed`` at ``updated_at`` - the details held
  from the last change only; what held before it was not recorded and is treated as
  unverifiable (``matchup_unverified``), never assigned to the current teams.

Rollback (``alembic downgrade 0004``) drops the triggers and the table; the recorded
history is lost and cannot be reconstructed afterwards.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COLS = (
    "fixture_id, recorded_at, origin, competition_id, season, home_team_id, away_team_id, "
    "kickoff_utc, venue_id, venue_name, status_short, content_hash"
)


def _values(origin: str) -> str:
    return (
        f"VALUES (NEW.id, NEW.updated_at, '{origin}', NEW.competition_id, NEW.season, "
        "NEW.home_team_id, NEW.away_team_id, NEW.kickoff_utc, NEW.venue_id, NEW.venue_name, "
        "NEW.status_short, NEW.content_hash)"
    )


def upgrade() -> None:
    op.create_table(
        "fixture_versions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("fixture_id", sa.Integer(), nullable=False),
        sa.Column("recorded_at", sa.String(length=32), nullable=False, comment="When Diski 9 stored it"),
        sa.Column("origin", sa.String(length=20), nullable=False,
                  comment="insert | change | migration_unchanged | migration_changed"),
        sa.Column("competition_id", sa.Integer(), nullable=False),
        sa.Column("season", sa.Integer(), nullable=False),
        sa.Column("home_team_id", sa.Integer(), nullable=False),
        sa.Column("away_team_id", sa.Integer(), nullable=False),
        sa.Column("kickoff_utc", sa.String(length=32), nullable=False),
        sa.Column("venue_id", sa.Integer(), nullable=True),
        sa.Column("venue_name", sa.String(length=160), nullable=True),
        sa.Column("status_short", sa.String(length=6), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.CheckConstraint(
            "origin IN ('insert','change','migration_unchanged','migration_changed')",
            name=op.f("ck_fixture_versions_valid_origin"),
        ),
        sa.ForeignKeyConstraint(["fixture_id"], ["fixtures.id"],
                                name=op.f("fk_fixture_versions_fixture_id_fixtures")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_fixture_versions")),
    )
    op.create_index("ix_fixture_versions_fixture", "fixture_versions", ["fixture_id", "id"])
    op.execute(
        f"INSERT INTO fixture_versions ({COLS}) "
        "SELECT id, CASE WHEN updated_at > first_seen_at THEN updated_at ELSE first_seen_at END, "
        "CASE WHEN updated_at > first_seen_at THEN 'migration_changed' "
        "ELSE 'migration_unchanged' END, competition_id, season, home_team_id, away_team_id, "
        "kickoff_utc, venue_id, venue_name, status_short, content_hash FROM fixtures ORDER BY id"
    )
    for event in ("UPDATE", "DELETE"):
        op.execute(
            f"CREATE TRIGGER fixture_versions_no_{event.lower()} BEFORE {event} "
            "ON fixture_versions BEGIN "
            "SELECT RAISE(ABORT, 'fixture versions are immutable'); END"
        )
    op.execute(
        "CREATE TRIGGER fixtures_record_insert AFTER INSERT ON fixtures BEGIN "
        f"INSERT INTO fixture_versions ({COLS}) {_values('insert')}; END"
    )
    op.execute(
        "CREATE TRIGGER fixtures_record_change AFTER UPDATE ON fixtures "
        "WHEN OLD.content_hash IS NOT NEW.content_hash BEGIN "
        f"INSERT INTO fixture_versions ({COLS}) {_values('change')}; END"
    )


def downgrade() -> None:
    for name in ("fixtures_record_change", "fixtures_record_insert",
                 "fixture_versions_no_delete", "fixture_versions_no_update"):  # fmt: skip
        op.execute(f"DROP TRIGGER IF EXISTS {name}")
    op.drop_index("ix_fixture_versions_fixture", table_name="fixture_versions")
    op.drop_table("fixture_versions")
