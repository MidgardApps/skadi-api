"""Remember the cursor of the calendar's change feed."""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"


def upgrade() -> None:
    """Add the column. An empty cursor means that the next read goes by time."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column("watermarks", sa.Column("cursor", sa.Text(), server_default="", nullable=False))


def downgrade() -> None:
    """Drop the column. The time next to it is still right."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_column("watermarks", "cursor")
