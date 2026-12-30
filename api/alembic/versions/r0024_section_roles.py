"""Let a section rank races and invite people, and keep whether athletes would come back."""

import sqlalchemy as sa
from alembic import op

revision = "0024"
down_revision = "0023"


def _owner() -> sa.Column[object]:
    """Return the key of a table that has one row for each section."""
    key = sa.ForeignKey("sections.id", ondelete="CASCADE")
    return sa.Column("section_id", sa.Uuid(), key, nullable=False)


def _scores() -> None:
    """Create the settings and the scores of the sections. They start with those of the team."""
    op.create_table(
        "section_scorings",
        _owner(),
        sa.Column("document", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("section_id"),
    )
    op.execute(
        "INSERT INTO section_scorings (section_id, document) "
        "SELECT sections.id, team_scorings.document FROM sections "
        "JOIN team_scorings ON team_scorings.team_id = sections.team_id"
    )
    op.create_table(
        "section_ranking_states",
        _owner(),
        sa.Column("seen", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("section_id"),
    )
    op.create_table(
        "section_race_scores",
        _owner(),
        sa.Column("race_id", sa.Uuid(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("total", sa.Float(), nullable=False),
        sa.Column("home_km", sa.Float(), nullable=True),
        sa.Column("stage", sa.Text(), nullable=True),
        sa.Column("score", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("section_id", "race_id"),
    )
    op.create_index(
        "ix_section_race_scores_ranking",
        "section_race_scores",
        ["section_id", sa.text("total DESC"), "start_date", "race_id"],
        unique=True,
    )


def upgrade() -> None:
    """Add everything. No row changes its meaning."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    _scores()
    op.add_column("invitations", sa.Column("section_id", sa.Uuid(), nullable=True))
    op.add_column("invitations", sa.Column("section_role", sa.Text(), nullable=True))
    op.create_foreign_key(
        op.f("fk_invitations_section_id"),
        "invitations",
        "sections",
        ["section_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(op.f("ix_invitations_section_id"), "invitations", ["section_id"])
    op.create_check_constraint(
        op.f("ck_invitations_section_role"), "invitations", "section_role in ('admin', 'athlete')"
    )
    op.add_column("ratings", sa.Column("again", sa.Integer(), nullable=True))
    op.create_check_constraint(op.f("ck_ratings_again"), "ratings", "again between 0 and 2")
    op.add_column("runs", sa.Column("moving_seconds", sa.Integer(), nullable=True))
    op.add_column("runs", sa.Column("descent_m", sa.Integer(), nullable=True))
    op.create_check_constraint(op.f("ck_runs_moving_seconds"), "runs", "moving_seconds <= seconds")


def downgrade() -> None:
    """Drop it. The sections use the settings of the team again."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_column("runs", "descent_m")
    op.drop_column("runs", "moving_seconds")
    op.drop_column("ratings", "again")
    op.drop_column("invitations", "section_role")
    op.drop_column("invitations", "section_id")
    op.drop_table("section_race_scores")
    op.drop_table("section_ranking_states")
    op.drop_table("section_scorings")
