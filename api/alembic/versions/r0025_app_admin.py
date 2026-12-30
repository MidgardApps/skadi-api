"""Add the app admin, the own language model, results from an address, and keys of protocol 2."""

import sqlalchemy as sa
from alembic import op

revision = "0025"
down_revision = "0024"

_TIME = sa.DateTime(timezone=True)
# The release before this one cannot read a document of protocol 2. The app writes this text itself,
# without spaces. A cast to JSON would stop the way back at the first row that is not JSON.
_DROP_SEALED = (
    """DELETE FROM envelopes WHERE sealed LIKE '%"kem_ciphertext":"%'""",
    """DELETE FROM refund_documents WHERE sealed LIKE '%"kem_ciphertext":"%'""",
)


def _user(name: str, *, on_delete: str, nullable: bool = False) -> sa.Column[object]:
    """Return a column that names an account."""
    key = sa.ForeignKey("users.id", ondelete=on_delete)
    return sa.Column(name, sa.Uuid(), key, nullable=nullable)


def _admin() -> None:
    """Create what an app admin leaves behind, and the browsers that an account knows."""
    op.add_column(
        "users", sa.Column("app_admin", sa.Boolean(), server_default=sa.false(), nullable=False)
    )
    op.create_table(
        "admin_actions",
        sa.Column("id", sa.Uuid(), nullable=False),
        _user("admin_id", on_delete="SET NULL", nullable=True),
        _user("user_id", on_delete="SET NULL", nullable=True),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("at", _TIME, nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    for name in ("admin_id", "user_id", "at"):
        op.create_index(op.f(f"ix_admin_actions_{name}"), "admin_actions", [name])
    op.create_table(
        "known_devices",
        sa.Column("token_hash", sa.LargeBinary(), nullable=False),
        _user("user_id", on_delete="CASCADE"),
        sa.Column("last_seen_at", _TIME, nullable=False),
        sa.PrimaryKeyConstraint("token_hash"),
    )
    op.create_index(op.f("ix_known_devices_user_id"), "known_devices", ["user_id"])
    # The first sign-in of a new account needs no mail. An account of before this has signed in
    # already, so it gets a row that no browser fits.
    op.execute(
        "INSERT INTO known_devices (token_hash, user_id, last_seen_at) "
        "SELECT decode(replace(gen_random_uuid()::text, '-', ''), 'hex'), id, now() FROM users "
        "WHERE email_verified_at IS NOT NULL"
    )


def _models() -> None:
    """Create the choice of a model, its calls, and what it said about lists."""
    op.create_table(
        "model_choices",
        sa.Column("use", sa.Text(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("daily_calls", sa.Integer(), nullable=False),
        sa.Column("sealed_key", sa.LargeBinary(), nullable=False),
        sa.Column("key_set_at", _TIME, nullable=False),
        sa.Column("tested_at", _TIME, nullable=True),
        sa.Column("test_state", sa.Text(), nullable=False),
        sa.Column("test_note", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "provider in ('anthropic', 'gemini', 'openai')", name=op.f("ck_model_choices_provider")
        ),
        sa.CheckConstraint(
            "test_state in ('none', 'waiting', 'works', 'failed')",
            name=op.f("ck_model_choices_test_state"),
        ),
        sa.PrimaryKeyConstraint("use"),
    )
    op.create_table(
        "model_days",
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("calls", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("day"),
    )
    op.create_table(
        "list_layouts",
        sa.Column("digest", sa.LargeBinary(), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("roles", sa.Text(), nullable=True),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column("asked_at", _TIME, nullable=False),
        sa.CheckConstraint(
            "state in ('waiting', 'known', 'failed')", name=op.f("ck_list_layouts_state")
        ),
        sa.CheckConstraint(
            "(state = 'known') = (roles is not null)", name=op.f("ck_list_layouts_roles")
        ),
        sa.PrimaryKeyConstraint("digest"),
    )


def _pages() -> None:
    """Create the pages that athletes gave for their own result."""
    op.create_table(
        "result_pages",
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("race_id", sa.Uuid(), nullable=False),
        sa.Column("address", sa.Text(), nullable=False),
        # Only until the page was read.
        sa.Column("name", sa.Text(), nullable=True),
        sa.Column("distance_name", sa.Text(), nullable=False),
        sa.Column("distance_km", sa.Float(), nullable=False),
        sa.Column("elevation_gain_m", sa.Integer(), nullable=True),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column("asked_at", _TIME, nullable=False),
        sa.CheckConstraint(
            "state in ('waiting', 'found', 'not_found', 'refused', 'unreadable', 'unreachable')",
            name=op.f("ck_result_pages_state"),
        ),
        sa.ForeignKeyConstraint(
            ["team_id", "user_id"],
            ["memberships.team_id", "memberships.user_id"],
            name=op.f("fk_result_pages_team_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["race_id"], ["races.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("team_id", "user_id", "race_id"),
    )
    op.create_index(op.f("ix_result_pages_race_id"), "result_pages", ["race_id"])


def upgrade() -> None:
    """Add everything. No row changes its meaning."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    _admin()
    _models()
    _pages()
    op.add_column("user_vaults", sa.Column("kem_public_key", sa.Text(), nullable=True))
    op.add_column("team_keys", sa.Column("kem_public_key", sa.Text(), nullable=True))


def downgrade() -> None:
    """Drop it. What was sealed with protocol 2 cannot be opened any more, so people share again."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    for statement in _DROP_SEALED:
        op.execute(statement)
    op.execute("DELETE FROM team_keys WHERE kem_public_key IS NOT NULL")
    op.drop_column("team_keys", "kem_public_key")
    op.drop_column("user_vaults", "kem_public_key")
    for name in (
        "result_pages",
        "list_layouts",
        "model_days",
        "model_choices",
        "known_devices",
        "admin_actions",
    ):
        op.drop_table(name)
    op.drop_column("users", "app_admin")
