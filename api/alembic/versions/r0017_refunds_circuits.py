"""Add refunds with their sealed documents, and the circuits that a team gives a race."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0017"
down_revision = "0016"


def upgrade() -> None:
    """Add three empty tables. The version that runs now reads none of them."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.create_table(
        "refunds",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("race_id", sa.Uuid(), nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "state in ('requested', 'approved', 'paid', 'refused')", name=op.f("ck_refunds_state")
        ),
        sa.CheckConstraint("amount_cents > 0", name=op.f("ck_refunds_amount_cents")),
        sa.CheckConstraint(
            "(state in ('paid', 'refused')) = (closed_at is not null)",
            name=op.f("ck_refunds_closed"),
        ),
        sa.ForeignKeyConstraint(
            ["team_id"], ["teams.id"], name=op.f("fk_refunds_team_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_refunds_user_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["race_id"], ["races.id"], name=op.f("fk_refunds_race_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refunds")),
    )
    op.create_index(op.f("ix_refunds_race_id"), "refunds", ["race_id"])
    op.create_index(op.f("ix_refunds_user_id"), "refunds", ["user_id"])
    op.create_index(op.f("ix_refunds_team_id_created_at"), "refunds", ["team_id", "created_at"])
    op.create_table(
        "refund_documents",
        sa.Column("refund_id", sa.Uuid(), nullable=False),
        sa.Column("key_version", sa.Integer(), nullable=False),
        sa.Column("fields", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("sealed", sa.Text(), nullable=False),
        sa.Column("delete_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["refund_id"],
            ["refunds.id"],
            name=op.f("fk_refund_documents_refund_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("refund_id", name=op.f("pk_refund_documents")),
    )
    op.create_index(op.f("ix_refund_documents_delete_at"), "refund_documents", ["delete_at"])
    op.create_table(
        "race_circuits",
        sa.Column("team_id", sa.Uuid(), nullable=False),
        sa.Column("race_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["team_id"], ["teams.id"], name=op.f("fk_race_circuits_team_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["race_id"], ["races.id"], name=op.f("fk_race_circuits_race_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("team_id", "race_id", "name", name=op.f("pk_race_circuits")),
    )
    op.create_index(op.f("ix_race_circuits_race_id"), "race_circuits", ["race_id"])


def downgrade() -> None:
    """Drop them. The older release has neither refunds nor circuits."""
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.drop_table("race_circuits")
    op.drop_table("refund_documents")
    op.drop_table("refunds")
