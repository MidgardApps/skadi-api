"""Index the race list in its sort order, which is also its cursor (SQL-KEY-003)."""

from alembic import op

revision = "0011"
down_revision = "0010"


def upgrade() -> None:
    """Replace the index on the day alone with one that ends in the unique id."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.create_index("ix_races_start_date_id", "races", ["start_date", "id"])
    op.drop_index("ix_races_start_date", table_name="races")


def downgrade() -> None:
    """Bring the old index back."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.create_index("ix_races_start_date", "races", ["start_date"])
    op.drop_index("ix_races_start_date_id", table_name="races")
