"""Add what people choose to show: an alias, the address in a team, and a page of a result."""

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"


def upgrade() -> None:
    """Add the columns. Whoever has an alias chose it, and every address starts hidden."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column(
        "users",
        sa.Column("alias_chosen", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.add_column("memberships", sa.Column("address_consent", sa.Integer(), nullable=True))
    op.add_column(
        "memberships", sa.Column("address_shown_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("results", sa.Column("link", sa.Text(), nullable=True))


def downgrade() -> None:
    """Drop them. The older release shows every address to the admins again."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_column("results", "link")
    op.drop_column("memberships", "address_shown_at")
    op.drop_column("memberships", "address_consent")
    op.drop_column("users", "alias_chosen")
