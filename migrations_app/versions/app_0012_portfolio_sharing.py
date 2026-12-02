"""Human portfolio-sharing consent (Phase 8 CP7.2).

Revision ID: app_0012
Revises: app_0011
Create Date: 2026-12-02

Two columns on ``app.profiles``, the only schema change approved for CP7.2
(``docs/architecture/phase8_cp7_design.md`` §9):

* ``portfolio_sharing``: the participant's explicit, revocable consent to show their
  confirmed portfolios to other signed-in participants once a round's entire entry
  window has closed. **Off by default** for every existing and new account; nothing
  in this migration turns it on.
* ``portfolio_sharing_changed_at``: when the participant last changed it (``NULL``
  until they first do). Every change is also written to the audit log by the service.

The consent is read at request time, so turning it off hides current **and** past
portfolios at once. It is independent of the anonymity setting (``privacy_mode``,
``privacy_history``). Computer opponents need no flag: their portfolios are always
shared after the deadline. The table's existing privileges and row-level security
apply to the new columns unchanged. Downgrade drops both columns, which means nobody
shares (the safe direction).
"""

from __future__ import annotations

from alembic import op

revision = "app_0012"
down_revision = "app_0011"
branch_labels = None
depends_on = None

UP = """
ALTER TABLE app.profiles
  ADD COLUMN portfolio_sharing boolean NOT NULL DEFAULT false,
  ADD COLUMN portfolio_sharing_changed_at timestamptz;
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute(
        "ALTER TABLE app.profiles DROP COLUMN portfolio_sharing_changed_at, "
        "DROP COLUMN portfolio_sharing"
    )
