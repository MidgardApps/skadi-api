"""Say who may create a team. The owner of a team already may."""

import sqlalchemy as sa
from alembic import op

revision = "0023"
down_revision = "0022"


def upgrade() -> None:
    """Add the permission, and give it to everybody who owns a team."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column(
        "users",
        sa.Column("may_create_teams", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.execute("UPDATE users SET may_create_teams = true WHERE id IN (SELECT owner_id FROM teams)")


def downgrade() -> None:
    """Drop it. Everybody with an account can create a team again."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_column("users", "may_create_teams")
