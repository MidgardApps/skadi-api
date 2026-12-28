"""Add the league: who takes part, and the runs."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0016"
down_revision = "0015"

_BESTS = ("best_1k", "best_5k", "best_10k", "best_half", "best_marathon")


def upgrade() -> None:
    """Add two empty tables. The version that runs now reads neither."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.create_table(
        "league_members",
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("consent_version", sa.Integer(), nullable=False),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["team_id", "user_id"],
            ["memberships.team_id", "memberships.user_id"],
            name=op.f("fk_league_members_team_id_user_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("team_id", "user_id", name=op.f("pk_league_members")),
    )
    op.create_table(
        "runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("race_id", sa.Uuid(), nullable=True),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("surface", sa.Text(), nullable=False),
        sa.Column("distance_m", sa.Integer(), nullable=False),
        sa.Column("course_m", sa.Integer(), nullable=True),
        sa.Column("climb_m", sa.Integer(), nullable=False),
        sa.Column("seconds", sa.Integer(), nullable=False),
        *(sa.Column(name, sa.Integer(), nullable=True) for name in _BESTS),
        sa.Column("track", postgresql.JSONB(none_as_null=True), nullable=True),
        sa.Column("hidden_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("surface in ('road', 'trail', 'other')", name=op.f("ck_runs_surface")),
        sa.CheckConstraint("(race_id is null) = (track is null)", name=op.f("ck_runs_track")),
        sa.ForeignKeyConstraint(["race_id"], ["races.id"], name=op.f("fk_runs_race_id")),
        sa.ForeignKeyConstraint(
            ["team_id", "user_id"],
            ["league_members.team_id", "league_members.user_id"],
            name=op.f("fk_runs_team_id_user_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_runs")),
        sa.UniqueConstraint(
            "team_id", "user_id", "race_id", name=op.f("uq_runs_team_id_user_id_race_id")
        ),
    )
    op.create_index(op.f("ix_runs_race_id"), "runs", ["race_id"])
    op.create_index(op.f("ix_runs_team_id_day"), "runs", ["team_id", "day"])


def downgrade() -> None:
    """Drop them. The older release has no league."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_table("runs")
    op.drop_table("league_members")
