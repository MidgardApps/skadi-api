"""Add sections, the owner of a team, and the name and photo that a member shows."""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"


def upgrade() -> None:
    """Add the tables and the empty columns. The version that runs now reads neither."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.create_table(
        "sections",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("kind in ('road', 'trail', 'other')", name=op.f("ck_sections_kind")),
        sa.ForeignKeyConstraint(
            ["team_id"], ["teams.id"], name=op.f("fk_sections_team_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sections")),
        sa.UniqueConstraint("id", "team_id", name=op.f("uq_sections_id_team_id")),
        sa.UniqueConstraint("team_id", "name", name=op.f("uq_sections_team_id_name")),
    )
    op.create_index(op.f("ix_sections_team_id"), "sections", ["team_id"])
    op.create_table(
        "section_members",
        sa.Column("section_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.CheckConstraint("role in ('admin', 'athlete')", name=op.f("ck_section_members_role")),
        sa.ForeignKeyConstraint(
            ["section_id", "team_id"],
            ["sections.id", "sections.team_id"],
            name=op.f("fk_section_members_section_id_team_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["team_id", "user_id"],
            ["memberships.team_id", "memberships.user_id"],
            name=op.f("fk_section_members_team_id_user_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("section_id", "user_id", name=op.f("pk_section_members")),
    )
    op.create_index(
        op.f("ix_section_members_team_id_user_id"), "section_members", ["team_id", "user_id"]
    )
    op.create_table(
        "team_profiles",
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("photo", sa.LargeBinary(), nullable=True),
        sa.Column("consent_version", sa.Integer(), nullable=False),
        sa.Column("consented_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["team_id", "user_id"],
            ["memberships.team_id", "memberships.user_id"],
            name=op.f("fk_team_profiles_team_id_user_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("team_id", "user_id", name=op.f("pk_team_profiles")),
    )
    op.add_column("team_races", sa.Column("section_id", sa.Uuid(), nullable=True))
    op.add_column("teams", sa.Column("owner_id", sa.Uuid(), nullable=True))
    # The next migration reads the rows that exist, without this lock.
    op.create_foreign_key(
        op.f("fk_team_races_section_id"),
        "team_races",
        "sections",
        ["section_id"],
        ["id"],
        ondelete="SET NULL",
        postgresql_not_valid=True,
    )
    op.create_foreign_key(
        op.f("fk_teams_owner_id"),
        "teams",
        "users",
        ["owner_id"],
        ["id"],
        postgresql_not_valid=True,
    )


def downgrade() -> None:
    """Drop them. Teams have no owner in the older release, and shown names are gone."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_column("teams", "owner_id")
    op.drop_column("team_races", "section_id")
    op.drop_table("team_profiles")
    op.drop_table("section_members")
    op.drop_table("sections")
