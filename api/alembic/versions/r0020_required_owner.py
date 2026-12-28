"""Require the owner of a team, and keep the labels of accounts apart.

Each step can run again after it stopped halfway (SQL-MIG-003, SQL-MIG-005).
"""

import sqlalchemy as sa
from alembic import op

revision = "0020"
down_revision = "0019"

_BATCH = 500
_CHECK = "ck_teams_owner_id"
_OWNERS = sa.text(
    """
    UPDATE teams SET owner_id = chosen.user_id
    FROM (
        SELECT DISTINCT ON (memberships.team_id) memberships.team_id, memberships.user_id
        FROM memberships JOIN teams ON teams.id = memberships.team_id
        WHERE teams.owner_id IS NULL AND memberships.role = 'admin'
        ORDER BY memberships.team_id, memberships.joined_at, memberships.user_id
        LIMIT :batch
    ) AS chosen
    WHERE teams.id = chosen.team_id
    """
)


def upgrade() -> None:
    """Fill the owners that are missing, and prove that none is left before the column changes."""
    with op.get_context().autocommit_block():
        op.execute("SET lock_timeout = '5s'")
        while op.get_bind().execute(_OWNERS, {"batch": _BATCH}).rowcount:
            pass
        op.execute(f"ALTER TABLE teams DROP CONSTRAINT IF EXISTS {_CHECK}")
        op.execute(
            f"ALTER TABLE teams ADD CONSTRAINT {_CHECK} CHECK (owner_id IS NOT NULL) NOT VALID"
        )
        op.execute(f"ALTER TABLE teams VALIDATE CONSTRAINT {_CHECK}")
        # Postgres reads the constraint instead of the table.
        op.alter_column("teams", "owner_id", nullable=False)
        op.execute(f"ALTER TABLE teams DROP CONSTRAINT {_CHECK}")
        # The index waits for open transactions, and blocks nobody.
        op.execute("RESET lock_timeout")
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS uq_users_label")
        op.create_index(
            "uq_users_label",
            "users",
            ["alias"],
            unique=True,
            postgresql_where=sa.text("NOT alias_chosen"),
            postgresql_concurrently=True,
        )


def downgrade() -> None:
    """Let the owner be empty again."""
    with op.get_context().autocommit_block():
        op.execute("DROP INDEX CONCURRENTLY IF EXISTS uq_users_label")
        op.execute("SET lock_timeout = '5s'")
        op.alter_column("teams", "owner_id", nullable=True)
        op.execute("RESET lock_timeout")
