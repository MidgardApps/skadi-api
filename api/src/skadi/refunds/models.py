"""Tables of the refunds."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Index, Text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from skadi.models import Base, Key, UserRef


class Refund(Base):
    """What an athlete asks for, in cents, and what the team decided.

    It belongs to the race and not to the enrollment, which can go away.
    """

    __tablename__ = "refunds"
    __table_args__ = (
        CheckConstraint("state in ('requested', 'approved', 'paid', 'refused')", name="state"),
        CheckConstraint("amount_cents > 0", name="amount_cents"),
        CheckConstraint("(state in ('paid', 'refused')) = (closed_at is not null)", name="closed"),
        Index(None, "team_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    team_id: Mapped[UUID] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"))
    user_id: Mapped[UserRef]
    # No cascade: a race with a refund cannot be deleted on its own.
    race_id: Mapped[UUID] = mapped_column(ForeignKey("races.id"), index=True)
    amount_cents: Mapped[int]
    state: Mapped[str]
    # Why the team refused. The athlete reads it.
    reason: Mapped[str]
    created_at: Mapped[datetime]
    closed_at: Mapped[datetime | None]


class RefundDocument(Base):
    """The account number and the receipt, sealed to the team. The row is deleted, never marked."""

    __tablename__ = "refund_documents"

    refund_id: Mapped[Key] = mapped_column(ForeignKey("refunds.id", ondelete="CASCADE"))
    key_version: Mapped[int]
    fields: Mapped[list[str]] = mapped_column(ARRAY(Text))
    sealed: Mapped[str]
    delete_at: Mapped[datetime] = mapped_column(index=True)
