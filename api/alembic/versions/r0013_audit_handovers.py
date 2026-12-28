"""Keep the changes of the audit key."""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"


def upgrade() -> None:
    """Add the table. A log without a row was always signed with one key."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.create_table(
        "audit_handovers",
        sa.Column("athlete_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("old_public_key", sa.Text(), nullable=False),
        sa.Column("public_key", sa.Text(), nullable=False),
        sa.Column("from_sequence", sa.Integer(), nullable=False),
        sa.Column("signature", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["athlete_id"],
            ["users.id"],
            name=op.f("fk_audit_handovers_athlete_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("athlete_id", "position", name=op.f("pk_audit_handovers")),
    )


def downgrade() -> None:
    """Drop the table. A log that was handed over no longer verifies in the older release."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_table("audit_handovers")
