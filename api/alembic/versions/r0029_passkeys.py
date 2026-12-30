"""Add passkeys as a second factor."""

import sqlalchemy as sa
from alembic import op

revision = "0029"
down_revision = "0028"

_TIME = sa.DateTime(timezone=True)


def _user() -> sa.Column[object]:
    """Return the account that a row belongs to and goes with."""
    return sa.Column(
        "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )


def upgrade() -> None:
    """Create the passkeys, and the questions that wait for one."""
    op.create_table(
        "passkeys",
        sa.Column("id", sa.Uuid(), nullable=False),
        _user(),
        sa.Column("credential_id", sa.LargeBinary(), nullable=False),
        sa.Column("credential", sa.LargeBinary(), nullable=False),
        sa.Column("counter", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("created_at", _TIME, nullable=False),
        sa.Column("last_used_at", _TIME, nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("credential_id"),
    )
    op.create_index(op.f("ix_passkeys_user_id"), "passkeys", ["user_id"])
    op.create_table(
        "passkey_challenges",
        sa.Column("digest", sa.LargeBinary(), nullable=False),
        _user(),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("expires_at", _TIME, nullable=False),
        sa.CheckConstraint("purpose in ('add', 'login', 'confirm')", name="purpose"),
        sa.PrimaryKeyConstraint("digest"),
    )
    op.create_index(op.f("ix_passkey_challenges_user_id"), "passkey_challenges", ["user_id"])


def downgrade() -> None:
    """Drop them. An account with only a passkey then signs in with its password alone.

    Its sessions have no second factor, so the rights of an admin stay closed in production.
    """
    op.drop_table("passkey_challenges")
    op.drop_table("passkeys")
