"""Give every team its oldest admin as the owner, and index the two new columns.

Each step can run again after it stopped halfway (SQL-MIG-003, SQL-MIG-005).
"""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"

_BATCH = 500
_INDEXES = (
    ("ix_teams_owner_id", "teams", "owner_id"),
    ("ix_team_races_section_id", "team_races", "section_id"),
)
_CHECKS = (("teams", "fk_teams_owner_id"), ("team_races", "fk_team_races_section_id"))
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
    """Fill the owners in batches. A team without one still belongs to its oldest admin."""
    with op.get_context().autocommit_block():
        while op.get_bind().execute(_OWNERS, {"batch": _BATCH}).rowcount:
            pass
        for name, table, column in _INDEXES:
            op.execute(f"DROP INDEX CONCURRENTLY IF EXISTS {name}")
            op.create_index(name, table, [column], postgresql_concurrently=True)
        for table, name in _CHECKS:
            op.execute(f"ALTER TABLE {table} VALIDATE CONSTRAINT {name}")


def downgrade() -> None:
    """Drop the indexes. The next step back drops the columns."""
    with op.get_context().autocommit_block():
        for name, table, _ in _INDEXES:
            op.drop_index(name, table_name=table, postgresql_concurrently=True)
