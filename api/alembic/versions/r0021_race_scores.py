"""Store the scores of the races of each team, so that the database sorts and pages them."""

import sqlalchemy as sa
from alembic import op

revision = "0021"
down_revision = "0020"


def upgrade() -> None:
    """Add two empty tables. The first read of a ranking fills them."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.create_table(
        "ranking_states",
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("seen", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["team_id"], ["teams.id"], name=op.f("fk_ranking_states_team_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("team_id", name=op.f("pk_ranking_states")),
    )
    op.create_table(
        "race_scores",
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("race_id", sa.Uuid(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("total", sa.Float(), nullable=False),
        sa.Column("home_km", sa.Float(), nullable=True),
        sa.Column("stage", sa.Text(), nullable=True),
        sa.Column("score", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["team_id"], ["teams.id"], name=op.f("fk_race_scores_team_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("team_id", "race_id", name=op.f("pk_race_scores")),
    )
    op.create_index(
        "ix_race_scores_ranking",
        "race_scores",
        ["team_id", sa.text("total DESC"), "start_date", "race_id"],
        unique=True,
    )


def downgrade() -> None:
    """Drop them. The older release scores the races for every request."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_table("race_scores")
    op.drop_table("ranking_states")
