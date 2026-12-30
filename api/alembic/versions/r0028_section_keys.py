"""Add the optional key of a section, and say for each envelope which key opens it."""

import sqlalchemy as sa
from alembic import op

revision = "0028"
down_revision = "0027"

_TIME = sa.DateTime(timezone=True)


def _ref(name: str, target: str, *, nullable: bool = False) -> sa.Column[object]:
    """Return a column whose row goes with the row that it names."""
    key = sa.ForeignKey(target, ondelete="CASCADE")
    return sa.Column(name, sa.Uuid(), key, nullable=nullable)


def upgrade() -> None:
    """Create the two tables. Every envelope of before is sealed to the key of the team."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.create_table(
        "section_keys",
        sa.Column("section_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("public_key", sa.Text(), nullable=False),
        sa.Column("kem_public_key", sa.Text(), nullable=False),
        sa.Column("created_at", _TIME, nullable=False),
        sa.Column("retired_at", _TIME, nullable=True),
        sa.Column("removed_at", _TIME, nullable=True),
        sa.ForeignKeyConstraint(
            ["section_id", "team_id"], ["sections.id", "sections.team_id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("section_id", "version"),
    )
    op.create_index(op.f("ix_section_keys_team_id"), "section_keys", ["team_id"])
    op.create_table(
        "section_key_wraps",
        sa.Column("section_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        _ref("user_id", "users.id"),
        sa.Column("sealed", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["section_id", "version"],
            ["section_keys.section_id", "section_keys.version"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("section_id", "version", "user_id"),
    )
    op.create_index(op.f("ix_section_key_wraps_user_id"), "section_key_wraps", ["user_id"])
    op.add_column("envelopes", _ref("section_id", "sections.id", nullable=True))
    op.create_index(op.f("ix_envelopes_section_id"), "envelopes", ["section_id"])


def downgrade() -> None:
    """Drop the keys with what is sealed to them. The release before this one cannot open it."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("DELETE FROM envelopes WHERE section_id IS NOT NULL")
    op.drop_column("envelopes", "section_id")
    op.drop_table("section_key_wraps")
    op.drop_table("section_keys")
