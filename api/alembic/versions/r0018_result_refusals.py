"""Remember which results somebody deleted, so that the lists do not bring them back."""

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"


def upgrade() -> None:
    """Add an empty table. The version that runs now does not read it."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.create_table(
        "result_refusals",
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("race_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["team_id", "user_id"],
            ["memberships.team_id", "memberships.user_id"],
            name=op.f("fk_result_refusals_team_id_user_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["race_id"], ["races.id"], name=op.f("fk_result_refusals_race_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("team_id", "user_id", "race_id", name=op.f("pk_result_refusals")),
    )
    op.create_index(op.f("ix_result_refusals_race_id"), "result_refusals", ["race_id"])


def downgrade() -> None:
    """Drop it. The older release may find a deleted result again."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_table("result_refusals")
